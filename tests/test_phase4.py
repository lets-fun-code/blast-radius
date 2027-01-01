import unittest
from pathlib import Path

from blast_radius.blast import blast_radius
from blast_radius.diff import ignorable_lines
from blast_radius.export import to_dot
from blast_radius.graph import build_graph
from blast_radius.parser import scan_project
from blast_radius.risk import Risk, overall_level, tested_nodes

SAMPLE = Path(__file__).resolve().parent.parent / "sample_project"

SOURCE = '''"""module doc"""

def f():
    """doc line one
    doc line two"""
    # a comment
    return 1
'''


class TestPhase4(unittest.TestCase):
    def setUp(self):
        functions, calls, imports, _ = scan_project(SAMPLE)
        self.graph = build_graph(functions, calls, imports)

    def test_docstrings_comments_and_blanks_are_ignorable(self):
        self.assertEqual(ignorable_lines(SOURCE), {1, 2, 4, 5, 6})

    def test_builtin_call_is_classified(self):
        self.assertEqual(self.graph.unresolved_kinds["builtin"], 1)
        self.assertEqual(self.graph.unresolved_kinds["external"], 0)

    def test_sample_project_has_no_tests(self):
        self.assertEqual(tested_nodes(self.graph), set())

    def test_risk_levels(self):
        self.assertEqual(overall_level([]), "LOW")
        self.assertEqual(overall_level([Risk("a", 1, 0, 0, True, 8.0)]), "HIGH")
        self.assertEqual(overall_level([Risk("a", 1, 0, 0, True, 5.5)]), "MEDIUM")
        self.assertEqual(overall_level([Risk("a", 3, 0, 0, False, 1.5)]), "LOW")

    def test_dot_contains_edges(self):
        dist, _ = blast_radius(self.graph, ["billing.tax.get_rate"])
        dot = to_dot(self.graph, dist)
        self.assertIn('"billing.tax.calculate_tax" -> "billing.tax.get_rate";', dot)
        self.assertIn('"main.main" -> "orders.process_order";', dot)


if __name__ == "__main__":
    unittest.main()