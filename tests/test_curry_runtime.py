"""Verification tests for the Curry lexer, parser, type checker, and narrowing engine.
"""

import unittest
from engine.lexer import Lexer
from engine.parser import Parser
from engine.typecheck import TypeChecker
from engine.machine import AbstractMachine
from engine.solver import LogicVariable, ConstraintSolver, Substitution

class TestCurryRuntime(unittest.TestCase):
    def test_lexer_tokenization(self):
        code = "module Test where\ndata Color = Red | Green | Blue\nx = 42"
        tokens = Lexer(code).tokenize()
        token_types = [t.type for t in tokens if t.type not in ('EOF',)]
        self.assertIn("KEYWORD", token_types)
        self.assertIn("PIPE", token_types)
        self.assertIn("NUMBER", token_types)

    def test_lexer_rejects_unterminated_strings(self):
        for source in ('x = "unfinished', 'x = "unfinished\\', 'x = "first\nsecond'):
            with self.subTest(source=source):
                with self.assertRaisesRegex(ValueError, "Unterminated string at 1:5"):
                    Lexer(source).tokenize()

    def test_lexer_tracks_escaped_character_columns(self):
        tokens = Lexer(r'"a\"b" x').tokenize()
        self.assertEqual((tokens[0].type, tokens[0].value, tokens[0].col),
                         ('STRING', 'a"b', 1))
        self.assertEqual((tokens[1].value, tokens[1].line, tokens[1].col), ('x', 1, 8))

    def test_parser_data_declaration(self):
        code = "module Test where\ndata TrafficLight = Stop | Caution | Go"
        tokens = Lexer(code).tokenize()
        mod = Parser(tokens).parse_module()
        self.assertEqual(mod.name, "Test")
        self.assertEqual(len(mod.decls), 1)
        decl = mod.decls[0]
        self.assertEqual(decl.name, "TrafficLight")
        self.assertEqual(len(decl.constructors), 3)

    def test_typechecker_validation(self):
        code = "module Test where\ndata Status = Ok | Error"
        tokens = Lexer(code).tokenize()
        mod = Parser(tokens).parse_module()
        checker = TypeChecker()
        self.assertTrue(checker.check_module(mod))

    def test_abstract_machine_choice_evaluation(self):
        # Non-deterministic choice: (?) 1 2
        machine = AbstractMachine()
        results = machine.evaluate_all(lambda: machine.non_deterministic_choice(1, 2, 3))
        self.assertEqual(sorted(results), [1, 2, 3])

    def test_equational_unification(self):
        var_x = LogicVariable("x")
        subst = ConstraintSolver.unify(var_x, 42)
        self.assertIsNotNone(subst)
        self.assertEqual(subst.apply(var_x), 42)

    def test_cyclic_alias_mapping_is_rejected(self):
        a, b = LogicVariable("a"), LogicVariable("b")
        with self.assertRaisesRegex(ValueError, "Cyclic logical variable substitution"):
            Substitution({a: b, b: a}).apply(a)

    def test_long_variable_alias_chain_resolves_without_recursion(self):
        variables = [LogicVariable(f"alias{i}") for i in range(2500)]
        mapping = dict(zip(variables, variables[1:]))
        mapping[variables[-1]] = 42
        subst = Substitution(mapping)
        self.assertEqual(subst.apply(variables[0]), 42)
        self.assertEqual(subst.apply([variables[0], (variables[1000],)]),
                         [42, (42,)])
        self.assertIsNone(ConstraintSolver.unify(variables[0], 43, subst))

if __name__ == "__main__":
    unittest.main()
