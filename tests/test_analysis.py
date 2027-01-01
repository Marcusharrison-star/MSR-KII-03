import io
import os
import sys
import unittest
import pandas as pd

# Ensure project root is importable
current_dir = os.path.dirname(os.path.abspath(__file__))
project_root = os.path.dirname(current_dir)
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from core.analysis import (
    analyze_genetic_bottleneck,
    AnalysisValidationError,
    is_blank_call,
    sanitize_allele,
    validate_csv_headers,
)


class TestEcoGenAnalysis(unittest.TestCase):
    """Unit tests for EcoGen Diagnostics population genetics calculations and validations."""

    def test_blank_call_detection(self):
        """Verify is_blank_call correctly identifies missing vs valid allele calls."""
        self.assertTrue(is_blank_call(None))
        self.assertTrue(is_blank_call(float('nan')))
        self.assertTrue(is_blank_call(""))
        self.assertTrue(is_blank_call("   "))
        self.assertTrue(is_blank_call("NA"))
        self.assertTrue(is_blank_call("na"))
        self.assertTrue(is_blank_call("N/A"))
        self.assertTrue(is_blank_call("n/a"))
        self.assertTrue(is_blank_call("NaN"))
        self.assertTrue(is_blank_call("null"))
        self.assertTrue(is_blank_call("."))
        self.assertTrue(is_blank_call("-9"))

        self.assertFalse(is_blank_call("142"))
        self.assertFalse(is_blank_call("0"))
        self.assertFalse(is_blank_call("A"))

    def test_sanitize_allele(self):
        """Verify allele labels are treated categorically and trailing float artifacts stripped."""
        self.assertEqual(sanitize_allele("142"), "142")
        self.assertEqual(sanitize_allele(" 150 "), "150")
        self.assertEqual(sanitize_allele("142.0"), "142")
        self.assertEqual(sanitize_allele("Allele_A"), "Allele_A")

    def test_reference_acceptance_dataset(self):
        """
        Verify the expected summary for a 30-sample, 5-locus population:
        - Ho: 0.3600
        - He: 0.5396
        - Fis: 0.3328
        - Samples: 30
        - Loci: 5
        - Status: WARNING
        """
        def build_locus1_pairs():
            # 19 homozygotes:
            # 14 '100'x'100' (28 '100'), 3 '102'x'102' (6 '102'), 2 '104'x'104' (4 '104')
            homs = [("100", "100")] * 14 + [("102", "102")] * 3 + [("104", "104")] * 2
            # 11 hets:
            # Remaining: 8 '100', 8 '102', 4 '104', 1 '106', 1 '108' (total 22 alleles)
            hets = [
                ("100", "102"), ("100", "102"), ("100", "102"), ("100", "102"),
                ("100", "102"), ("100", "102"), ("100", "102"), ("100", "104"),
                ("104", "102"), ("104", "106"), ("104", "108")
            ]
            return homs + hets

        def build_locus5_pairs():
            # Partition: 44 of '200', 10 of '202', 4 of '204', 2 of '206'
            # 20 homozygotes: 19 '200'x'200' (38 '200'), 1 '202'x'202' (2 '202')
            homs = [("200", "200")] * 19 + [("202", "202")] * 1
            # 10 hets:
            # Remaining: 6 '200', 8 '202', 4 '204', 2 '206' (total 20 alleles)
            hets = [
                ("200", "202"), ("200", "202"), ("200", "202"), ("200", "202"),
                ("200", "202"), ("200", "202"),
                ("202", "204"), ("202", "204"),
                ("204", "206"), ("204", "206")
            ]
            return homs + hets

        data = {
            "Individual_ID": [f"Ind_{i+1:02d}" for i in range(30)],
            "Locus1_A1": [p[0] for p in build_locus1_pairs()],
            "Locus1_A2": [p[1] for p in build_locus1_pairs()],
            "Locus2_A1": [p[0] for p in build_locus1_pairs()],
            "Locus2_A2": [p[1] for p in build_locus1_pairs()],
            "Locus3_A1": [p[0] for p in build_locus1_pairs()],
            "Locus3_A2": [p[1] for p in build_locus1_pairs()],
            "Locus4_A1": [p[0] for p in build_locus1_pairs()],
            "Locus4_A2": [p[1] for p in build_locus1_pairs()],
            "Locus5_A1": [p[0] for p in build_locus5_pairs()],
            "Locus5_A2": [p[1] for p in build_locus5_pairs()],
        }
        df = pd.DataFrame(data)
        res = analyze_genetic_bottleneck(df)

        self.assertEqual(res["status"], "WARNING")
        self.assertEqual(res["color"], "yellow")
        self.assertEqual(res["summary"]["sample_count"], 30)
        self.assertEqual(res["summary"]["locus_count"], 5)
        self.assertAlmostEqual(res["summary"]["ho"], 0.3600, places=4)
        self.assertAlmostEqual(res["summary"]["he"], 0.5396, places=4)
        self.assertAlmostEqual(res["summary"]["fis"], 0.3328, places=4)

    def test_missing_call_pairwise_omission(self):
        """Verify incomplete genotype pairs are omitted per-locus without dropping valid calls from other loci."""
        csv_data = """Individual_ID,Locus1_A1,Locus1_A2,Locus2_A1,Locus2_A2
Ind_1,100,102,200,200
Ind_2,100,NA,200,202
Ind_3,100,100,200,202
Ind_4,102,102,NA,202
"""
        df = pd.read_csv(io.StringIO(csv_data), dtype=str)
        res = analyze_genetic_bottleneck(df)

        self.assertEqual(res["summary"]["sample_count"], 4)
        self.assertEqual(res["summary"]["locus_count"], 2)
        locus1 = next(l for l in res["loci"] if l["locus"] == "Locus1")
        locus2 = next(l for l in res["loci"] if l["locus"] == "Locus2")
        self.assertEqual(locus1["samples_analyzed"], 3)
        self.assertEqual(locus1["missing_count"], 1)
        self.assertEqual(locus2["samples_analyzed"], 3)
        self.assertEqual(locus2["missing_count"], 1)

    def test_empty_locus_error(self):
        """Verify that a locus with 0 complete genotype calls raises a validation error."""
        csv_data = """Individual_ID,Locus1_A1,Locus1_A2,Locus2_A1,Locus2_A2
Ind_1,100,102,NA,NA
Ind_2,100,100,NA,200
Ind_3,102,102,,
"""
        df = pd.read_csv(io.StringIO(csv_data), dtype=str)
        with self.assertRaises(AnalysisValidationError) as ctx:
            analyze_genetic_bottleneck(df)
        self.assertIn("no complete genotype calls", str(ctx.exception).lower())

    def test_missing_partner_column_error(self):
        """Verify that a missing partner column (e.g. Locus1_A1 without Locus1_A2) is rejected."""
        csv_data = """Individual_ID,Locus1_A1,Locus2_A1,Locus2_A2
Ind_1,100,200,200
Ind_2,102,200,202
"""
        df = pd.read_csv(io.StringIO(csv_data), dtype=str)
        with self.assertRaises(AnalysisValidationError) as ctx:
            analyze_genetic_bottleneck(df)
        self.assertIn("missing required partner column", str(ctx.exception).lower())

    def test_duplicate_locus_columns_error(self):
        """Verify raw header validation catches duplicate locus columns before pandas renames them."""
        with self.assertRaises(AnalysisValidationError) as ctx:
            validate_csv_headers(["Individual_ID", "Locus1_A1", "Locus1_A2", "Locus1_A1", "Locus1_A2"])
        self.assertIn("duplicate column", str(ctx.exception).lower())

    def test_no_locus_columns_error(self):
        """Verify error when no locus pairs exist."""
        csv_data = """Individual_ID,Age,Population
Ind_1,25,North
Ind_2,30,South
"""
        df = pd.read_csv(io.StringIO(csv_data), dtype=str)
        with self.assertRaises(AnalysisValidationError) as ctx:
            analyze_genetic_bottleneck(df)
        self.assertIn("no valid locus columns found", str(ctx.exception).lower())

    def test_empty_dataframe_error(self):
        """Verify empty dataframe is rejected."""
        df = pd.DataFrame()
        with self.assertRaises(AnalysisValidationError):
            analyze_genetic_bottleneck(df)

    def test_bottleneck_critical_classification(self):
        """Verify Ho > He produces CRITICAL status (red)."""
        data = {
            "Individual_ID": [f"Ind_{i}" for i in range(10)],
            "Locus1_A1": ["100"] * 10,
            "Locus1_A2": ["102"] * 10,
        }
        df = pd.DataFrame(data)
        res = analyze_genetic_bottleneck(df)
        self.assertEqual(res["status"], "CRITICAL")
        self.assertEqual(res["color"], "red")
        self.assertIn("Ho > He", res["verdict"])
        self.assertAlmostEqual(res["summary"]["ho"], 1.0, places=4)
        self.assertAlmostEqual(res["summary"]["he"], 0.5, places=4)

    def test_stable_classification(self):
        """Verify HWE population produces STABLE status (green)."""
        pairs = [("100", "100")] * 5 + [("100", "102")] * 10 + [("102", "102")] * 5
        data = {
            "Individual_ID": [f"Ind_{i}" for i in range(20)],
            "Locus1_A1": [p[0] for p in pairs],
            "Locus1_A2": [p[1] for p in pairs],
        }
        df = pd.DataFrame(data)
        res = analyze_genetic_bottleneck(df)
        self.assertEqual(res["status"], "STABLE")
        self.assertEqual(res["color"], "green")
        self.assertAlmostEqual(res["summary"]["fis"], 0.0, places=4)

    def test_exact_hwe_float_tie_not_critical(self):
        """Verify IEEE 754 rounding noise on exact Ho == He (N=25, p=0.2, q=0.8) stays STABLE."""
        # 8 (A,B) + 1 (A,A) + 16 (B,B) => N=25, 10 A & 40 B alleles
        # Exact Ho = 8/25 = 0.32, exact He = 1 - (0.2^2 + 0.8^2) = 0.32 (0.31999999999999984 in IEEE 754 float)
        pairs = [("A", "B")] * 8 + [("A", "A")] * 1 + [("B", "B")] * 16
        data = {
            "Individual_ID": [f"Ind_{i}" for i in range(25)],
            "Locus1_A1": [p[0] for p in pairs],
            "Locus1_A2": [p[1] for p in pairs],
        }
        df = pd.DataFrame(data)
        res = analyze_genetic_bottleneck(df)
        self.assertEqual(res["status"], "STABLE")
        self.assertEqual(res["color"], "green")
        self.assertEqual(res["summary"]["fis"], 0.0)
        self.assertEqual(res["summary"]["fis_display"], "0.0000")

    def test_monomorphic_locus_fis_null(self):
        """Verify that when He == 0, Fis is returned as None (JSON null) and displayed as N/A."""
        data = {
            "Individual_ID": [f"Ind_{i}" for i in range(10)],
            "Locus1_A1": ["100"] * 10,
            "Locus1_A2": ["100"] * 10,
        }
        df = pd.DataFrame(data)
        res = analyze_genetic_bottleneck(df)
        self.assertIsNone(res["summary"]["fis"])
        self.assertEqual(res["summary"]["fis_display"], "N/A")
        self.assertEqual(res["status"], "STABLE")


if __name__ == "__main__":
    unittest.main()
