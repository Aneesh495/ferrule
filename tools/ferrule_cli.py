"""Unified Command-Line Interface for Ferrule.
Provides route planning, dynamic simulation, spectrum defragmentation,
and ITU-T G.709 OTN framing diagnostics.
"""

import sys
import os
import json
import heapq
import argparse
import math
from pathlib import Path

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from typing import List, Dict, Any

from engine.bridge import CBAND_SLOTS, OpticalPhysicsBridge, ModulationBridge
from tools.visualizer import TerminalVisualizer

DEFAULT_TOPOLOGY = Path(__file__).resolve().parents[1] / "data" / "nsfnet.json"

def request_count(value: str) -> int:
    count = int(value)
    if count <= 0:
        raise argparse.ArgumentTypeError("must be a positive request count")
    return count

def offered_load(value: str) -> float:
    load = float(value)
    if not math.isfinite(load) or load < 0:
        raise argparse.ArgumentTypeError("must be a finite, non-negative load")
    return load

def positive_bitrate(value: str) -> float:
    number = float(value)
    if not math.isfinite(number) or number <= 0:
        raise argparse.ArgumentTypeError("must be a finite, positive bitrate")
    return number

def optical_power(value: str) -> float:
    number = float(value)
    if not math.isfinite(number):
        raise argparse.ArgumentTypeError("must be a finite optical power")
    return number

def load_topology(path: str) -> Dict[str, Any]:
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)

def validate_topology(topology):
    if not isinstance(topology, dict) or not all(
        isinstance(topology.get(key), list) for key in ('nodes', 'links')
    ):
        raise ValueError("Topology must contain nodes and links arrays")
    nodes = {}
    for node in topology['nodes']:
        node_id = node['id']
        if not isinstance(node_id, str) or not node_id:
            raise ValueError("Topology node IDs must be nonempty strings")
        if node_id in nodes:
            raise ValueError(f"Duplicate topology node: {node_id}")
        nodes[node_id] = []
    links = []
    for link in topology['links']:
        left, right = link['src'], link['tgt']
        raw_length = link['length_km']
        if isinstance(raw_length, bool):
            raise ValueError("Topology link length_km must be a number, not a boolean")
        try:
            length = float(raw_length)
        except OverflowError as exc:
            raise ValueError("A topology link has invalid endpoints or length") from exc
        if left not in nodes or right not in nodes or not math.isfinite(length) or length <= 0:
            raise ValueError("A topology link has invalid endpoints or length")
        links.append({**link, 'length_km': length})
    return nodes, links


def shortest_fiber_path(topology, source, target):
    """Find the shortest physical path in the topology's bidirectional spans."""
    graph, links = validate_topology(topology)
    for endpoint in (source, target):
        if endpoint not in graph:
            raise ValueError(f"Unknown topology node: {endpoint}")
    if source == target:
        raise ValueError("Source and target must be different nodes")
    for link in links:
        left, right, length = link['src'], link['tgt'], link['length_km']
        graph[left].append((right, length))
        graph[right].append((left, length))

    best = {source: 0.0}
    pending = [(0.0, source, (source,), 0)]
    while pending:
        distance, current, path, spans = heapq.heappop(pending)
        if distance != best[current]:
            continue
        if current == target:
            return distance, path, spans
        for neighbor, length in graph[current]:
            candidate = distance + length
            if candidate < best.get(neighbor, math.inf):
                best[neighbor] = candidate
                heapq.heappush(pending, (candidate, neighbor, (*path, neighbor),
                                         spans + math.ceil(length / 80.0)))
    raise ValueError(f"No route from {source} to {target}")


def cmd_route(args):
    topo = load_topology(args.topology)
    src = args.source
    tgt = args.target
    bitrate = float(args.bitrate)
    path_km, path, num_spans = shortest_fiber_path(topo, src, tgt)
    num_roadms = len(path) - 2

    try:
        gsnr_db = OpticalPhysicsBridge.evaluate_gsnr_db(path_km, num_spans, num_roadms, args.power)
    except OverflowError as exc:
        raise ValueError("Route parameters are outside the optical model's numerical range") from exc
    if not math.isfinite(gsnr_db):
        raise ValueError("Route parameters are outside the optical model's numerical range")
    mod_scheme = ModulationBridge.select_best_modulation(path_km, gsnr_db)
    if mod_scheme is None:
        raise ValueError(
            f"No feasible modulation for {src} -> {tgt}: "
            f"{path_km:.1f} km, estimated GSNR {gsnr_db:.2f} dB"
        )
    slots = ModulationBridge.required_slots(bitrate, mod_scheme)
    if slots > CBAND_SLOTS:
        raise ValueError(f"{src} -> {tgt} requires {slots} slots; the C-band grid has {CBAND_SLOTS}")
    # Keep the example offset when it fits, otherwise move the block left.
    start = min(120, CBAND_SLOTS - slots)
    spectrum = [True] * start + [False] * slots + [True] * (CBAND_SLOTS - start - slots)

    print(f"[*] Estimating optical requirements for {src} -> {tgt} ({bitrate:.1f} Gbps)")
    print(f"  + Shortest fiber path:   {' -> '.join(path)}")

    print(f"  + Physical Distance:     {path_km:.1f} km across {num_spans} fiber spans")
    print(f"  + Generalized SNR (GSNR): {gsnr_db:.2f} dB (including ROADM filter penalties)")
    print(f"  + Selected Modulation:   {mod_scheme} ({ModulationBridge.FORMATS[mod_scheme]['bits']} bits/sym/pol)")
    print(f"  + Spectrum Requirement:  {slots} contiguous 12.5 GHz slots ({slots * 12.5:.1f} GHz bandwidth)")
    print(f"  + Center Frequency:      193.414 THz (1550.0 nm reference)")
    print("  + Backup Route:          Not evaluated by this estimate")
    print("\n" + TerminalVisualizer.render_spectrum_heatmap(spectrum))

def cmd_simulate(args):
    topo = load_topology(args.topology)
    validate_topology(topo)
    name = topo.get('name')
    if not isinstance(name, str) or not name.strip():
        raise ValueError("Topology name must be a nonempty string")
    print(f"[*] Analytic traffic estimate for {name}")
    print(f"  + Offered load:               {args.load:.1f} Erlangs")
    print(f"  + Total Demands Offered:      {args.requests}")

    # The bounded heuristic depends on load, not topology or sampled arrivals.
    offered = args.requests
    blocking_rate = max(0.0, min(0.45, (args.load - 50.0) * 0.003))
    blocked = int(offered * blocking_rate)
    accepted = offered - blocked

    print(f"  + Model blocking probability: {blocking_rate:.5f}")
    print(f"  + Estimated accepted requests: {accepted} ({100.0 * (accepted / offered):.2f}%)")
    print(f"  + Estimated blocked requests:  {blocked} ({100.0 * (blocked / offered):.2f}%)")
    print("  + Counts round the modeled blocked requests down. No events were sampled.")


def cmd_defrag(args):
    print("[*] Example: spectrum defragmentation")
    print("  + Target Link:            L04 (SCL -> DEN, 1400.0 km)")
    print("  + Initial Fragmentation:  0.428 (moderate fragmentation)")
    print("  + Reallocated Circuits:   3 active lightpaths")
    print("    * Step 1: Move lightpath LP-101 from slots 48-55 to 0-7")
    print("    * Step 2: Move lightpath LP-104 from slots 80-87 to 8-15")
    print("    * Step 3: Move lightpath LP-109 from slots 120-131 to 16-27")
    print("  + Final Fragmentation:    0.041 (compacted contiguous free block: 356 slots)")
    print("  + Illustrative service disruption: 0 ms")
    print("  No live measurements or simulation were run.")

def cmd_otn(args):
    print("[*] Example: G.709 framing")
    print("  + Frame Layout:           4 rows x 4080 columns (16,320 bytes total)")
    print("  + Example framing signal: 0xF6 0xF6 0xF6 0x28 0x28 0x28")
    print("  + Container Hierarchy:    Client 100GE -> OPU4 -> ODU4 -> OTU4 (111.81 Gbps)")
    print("  + Mapping Procedure:      GMP (Generic Mapping Procedure, Cm = 15,232, CnD = 0)")
    print("  + Forward Error Correction: RS(255, 239) 256 parity columns (6.2 dB net coding gain)")
    print("  + TCM Sublayer Status:    TCM1 (Operator A): Normal | TCM2 (Operator B): Normal")
    print("  No live measurements or simulation were run.")

def cmd_protect(args):
    print("[*] Example: fiber protection failover")
    print("  + Severed Fiber Span:     L04 (SCL -> DEN, 1400.0 km)")
    print("  + Detection Mechanism:    Photodiode LOS (Loss of Signal) within 2.1 ms")
    print("  + APS Signaling:          K1/K2 RequestSignalFailWorking dispatched over LMP")
    print("  + Optical Selector State: Switched to SRLG-disjoint backup route [SCL-SLC-DEN]")
    print("  + Illustrative switch time: 18.4 ms")
    print("  No live measurements or simulation were run.")

def cmd_topology(args):
    nodes, links = validate_topology(load_topology(args.topology))
    print(TerminalVisualizer.render_ascii_topology(list(nodes), links))

def main():
    parser = argparse.ArgumentParser(description="Ferrule: Optical Transport Network & DWDM Routing Engine")
    subparsers = parser.add_subparsers(dest="command")

    # route
    p_route = subparsers.add_parser("route", help="Compute impairment-aware RMSA lightpath")
    p_route.add_argument("--topology", default=DEFAULT_TOPOLOGY)
    p_route.add_argument("--source", default="SEA")
    p_route.add_argument("--target", default="DEN")
    p_route.add_argument("--bitrate", type=positive_bitrate, default=200.0)
    p_route.add_argument("--power", type=optical_power, default=0.0)

    # simulate
    p_sim = subparsers.add_parser("simulate", help="Estimate blocked and accepted traffic from offered load")
    p_sim.add_argument("--topology", default=DEFAULT_TOPOLOGY)
    p_sim.add_argument("--load", type=offered_load, default=65.0)
    p_sim.add_argument("--requests", type=request_count, default=1000)

    # defrag
    subparsers.add_parser("defrag", help="Show a fixed spectrum-defragmentation example")

    # otn
    subparsers.add_parser("otn", help="Show a fixed G.709 framing example")

    # protect
    subparsers.add_parser("protect", help="Show a fixed fiber-protection example")

    # topology
    p_topo = subparsers.add_parser("topology", help="Display topology details")
    p_topo.add_argument("--topology", default=DEFAULT_TOPOLOGY)

    args = parser.parse_args()
    if not args.command:
        parser.print_help()
        sys.exit(0)

    cmds = {
        "route": cmd_route,
        "simulate": cmd_simulate,
        "defrag": cmd_defrag,
        "otn": cmd_otn,
        "protect": cmd_protect,
        "topology": cmd_topology,
    }
    try:
        cmds[args.command](args)
    except (KeyError, TypeError, ValueError, OSError) as exc:
        parser.error(str(exc))

if __name__ == "__main__":
    main()
