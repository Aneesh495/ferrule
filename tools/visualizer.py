"""ASCII terminal visualizer for optical spectrum occupancy and network topology.
Generates link utilization heatmaps and constellation diagrams.
"""

from typing import List, Dict, Any

class TerminalVisualizer:
    @staticmethod
    def render_spectrum_heatmap(slots: List[bool], width: int = 64) -> str:
        """Renders 384 C-band 12.5 GHz slots as an ASCII block heatmap."""
        if len(slots) != 384:
            raise ValueError("C-band heatmap requires exactly 384 slots")
        if not isinstance(width, int) or isinstance(width, bool) or not 1 <= width <= 96:
            raise ValueError("Heatmap width must be an integer from 1 to 96")
        lines = []
        lines.append("  [Optical C-Band Flexible Grid: 191.325 THz to 196.100 THz (384 x 12.5 GHz slots)]")
        lines.append("  " + "=" * (width + 2))
        
        for row in range(4):
            start = row * 96
            end = start + 96
            row_slots = slots[start:end]
            row_chars = []
            # Compress 96 slots into width characters
            for i in range(width):
                s_idx = i * 96 // width
                e_idx = (i + 1) * 96 // width
                slice_slots = row_slots[s_idx:e_idx]
                free_ratio = sum(slice_slots) / max(len(slice_slots), 1)
                if free_ratio == 1.0:
                    row_chars.append(".")  # 100% free
                elif free_ratio > 0.5:
                    row_chars.append(":")  # Moderately allocated
                elif free_ratio > 0.0:
                    row_chars.append("#")  # Heavily allocated
                else:
                    row_chars.append("@")  # 100% occupied
            
            f_start = 191.325 + (start * 0.0125)
            f_end = 191.325 + (end * 0.0125)
            lines.append(f"  |{''.join(row_chars)}| {f_start:.3f}-{f_end:.3f} THz")

        lines.append("  " + "=" * (width + 2))
        lines.append("  Legend: [.] Free  [:] Light Load  [#] Heavy Load  [@] Fully Occupied")
        return "\n".join(lines)

    @staticmethod
    def render_link_utilization_bar(link_id: str, src: str, tgt: str, used_slots: int, total_slots: int = 384) -> str:
        if (type(used_slots) is not int or type(total_slots) is not int
                or total_slots <= 0 or not 0 <= used_slots <= total_slots):
            raise ValueError("Slot counts must satisfy 0 <= used_slots <= total_slots, with positive total_slots")
        ratio = used_slots / total_slots
        bar_len = 30
        filled = int(ratio * bar_len)
        bar = "#" * filled + "-" * (bar_len - filled)
        return f"{link_id:4s} ({src} -> {tgt}): [{bar}] {ratio*100.0:5.1f}% ({used_slots:3d}/{total_slots:3d} slots)"

    @staticmethod
    def render_ascii_topology(nodes: List[str], links: List[Dict[str, Any]]) -> str:
        lines = []
        lines.append("  Optical Mesh Topology Overview:")
        lines.append(f"  ROADM Nodes: {len(nodes)} | Fiber Spans: {len(links)}")
        lines.append("  Link Interconnects:")
        for l in links[:12]:
            lines.append(f"    * {l['src']:4s} <---> {l['tgt']:4s}  [{l['length_km']:6.1f} km, SRLGs: {l.get('srlgs', [])}]")
        if len(links) > 12:
            lines.append(f"    * ... and {len(links) - 12} additional bidirectional spans")
        return "\n".join(lines)
