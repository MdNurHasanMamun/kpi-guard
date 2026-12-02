import copy
import unittest
from pathlib import Path

import pandas as pd

from kpi_guard import (check_registry, compare_sites, compute_kpi, fingerprint, load_registry, lock_registry,
                       shift_check, threshold_check)

EX = Path(__file__).resolve().parents[1] / "examples"


class RegistryTests(unittest.TestCase):
    def setUp(self):
        self.kpis = load_registry(EX / "kpis.yaml")
        self.lock = lock_registry(self.kpis)

    def test_clean_registry_passes(self):
        results = check_registry(self.kpis, self.lock)
        self.assertTrue(all(r.status == "pass" for r in results), [r.detail for r in results if r.status != "pass"])

    def test_whitespace_and_case_do_not_change_fingerprint(self):
        k = copy.deepcopy(self.kpis[0])
        k["formula"] = "  SCRAP_UNITS /   units_produced "
        self.assertEqual(fingerprint(k), fingerprint(self.kpis[0]))

    def test_unapproved_change_is_caught(self):
        changed = copy.deepcopy(self.kpis)
        changed[0]["formula"] = "(scrap_units + rework_units) / units_produced"
        fails = [r for r in check_registry(changed, self.lock) if r.status == "fail"]
        self.assertEqual(len(fails), 1)
        self.assertIn("unapproved change", fails[0].detail)

    def test_version_bump_without_relock_is_caught(self):
        changed = copy.deepcopy(self.kpis)
        changed[0]["source"] = "mes.production_shift"
        changed[0]["version"] = 3
        fails = [r for r in check_registry(changed, self.lock) if r.status == "fail"]
        self.assertIn("not been approved", fails[0].detail)

    def test_missing_owner_fails(self):
        changed = copy.deepcopy(self.kpis)
        del changed[1]["owner"]
        fails = [r for r in check_registry(changed) if r.status == "fail"]
        self.assertTrue(any("owner" in r.detail for r in fails))

    def test_sites_with_different_definitions_are_flagged(self):
        res = compare_sites({"plant_a": self.kpis, "plant_b": load_registry(EX / "plant_b_kpis.yaml")})
        self.assertEqual([r.status for r in res if r.subject == "scrap_rate"], ["fail"])


class ComputeTests(unittest.TestCase):
    def setUp(self):
        self.kpis = {k["id"]: k for k in load_registry(EX / "kpis.yaml")}
        self.df = pd.read_csv(EX / "production.csv")

    def test_ratio_is_sum_over_sum(self):
        v = compute_kpi(self.kpis["scrap_rate"], self.df, "plant")
        self.assertAlmostEqual(v["plant_a"], (31 + 35 + 30) / (1200 + 1180 + 1220))

    def test_threshold(self):
        k = self.kpis["scrap_rate"]
        self.assertEqual(threshold_check(k, 0.08).status, "fail")
        self.assertEqual(threshold_check(k, 0.02).status, "pass")
        self.assertEqual(threshold_check(self.kpis["on_time_delivery"], 0.85).status, "fail")

    def test_unsafe_formula_rejected(self):
        bad = dict(self.kpis["supplier_lead_time"], formula="__import__('os')")
        with self.assertRaises(ValueError):
            compute_kpi(bad, self.df)

    def test_shift_check(self):
        hist = pd.Series([0.026, 0.027, 0.025, 0.028, 0.026, 0.027, 0.025, 0.026, 0.027, 0.026, 0.028])
        self.assertEqual(shift_check(hist, 0.027).status, "pass")
        self.assertEqual(shift_check(hist, 0.060).status, "fail")


if __name__ == "__main__":
    unittest.main()
