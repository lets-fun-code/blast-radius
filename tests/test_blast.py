import unittest
from pathlib import Path

from blast_radius.blast import blast_radius
from blast_radius.graph import build_graph
from blast_radius.parser import scan_project

SAMPLE = Path(__file__).resolve().parent.parent / "sample_project"


class TestBlastRadius(unittest.TestCase):
    def setUp(self):
        functions, calls, imports, _ = scan_project(SAMPLE)
        self.graph = build_graph(functions, calls, imports)

    def test_cross_file_import_is_resolved(self):
        callees = self.graph.callees["orders.send_invoice"]
        self.assertIn("billing.tax.calculate_tax", callees)

    def test_blast_radius_depths(self):
        dist, _ = blast_radius(self.graph, ["billing.tax.get_rate"])
        self.assertEqual(dist["billing.tax.calculate_tax"], 1)
        self.assertEqual(dist["orders.process_order"], 2)
        self.assertEqual(dist["main.main"], 3)

    def test_top_level_function_has_small_radius(self):
        dist, _ = blast_radius(self.graph, ["main.main"])
        self.assertEqual(set(dist), {"main.main", "main.<module>"})


if __name__ == "__main__":
    unittest.main()