import csv
import json
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch

from src.cli import run
from src.ingestion.load_sample import DataError
from src.risk_engine.analytics import alerts, return_risk, snapshot_metrics
from src.risk_engine.mandates import Document, assess_document
from tests.test_validation import TABLES, sample_zip


def position(name, weight, category, *, direction="LONG", derivative="", restricted="N"):
    return {"issuer_name": name, "nav_percent": weight, "asset_category": category,
            "payoff_profile": direction, "derivative_category": derivative, "restricted": restricted}


class MetricsTests(unittest.TestCase):
    def test_partial_scenario_and_gross_concentration(self):
        rows = [position("Issuer A", 70, "EC"),
                position(" issuer  a ", -10, "EC", direction="SHORT"),
                position("Issuer B", 20, "DBT", restricted="Y"),
                position("Issuer C", -2, "DE", direction="N/A", derivative="FUT"),
                position("", None, "STIV", restricted="")]
        metrics = snapshot_metrics(rows, {"EC": -20, "DBT": -5})
        self.assertAlmostEqual(metrics["stress"]["partial_impact_percent_of_nav"], -13)
        self.assertAlmostEqual(metrics["stress"]["covered_mark_share_percent"], 100 * 100 / 102)
        self.assertAlmostEqual(metrics["issuer_concentration"]["issuer_hhi"], (80**2 + 20**2 + 2**2) / 102**2)
        self.assertEqual(metrics["liquidity_proxies"]["restricted_mark_percent_of_nav"], 20)
        self.assertEqual(metrics["observable_direct_long_percent_of_nav"]["equity"], 70)
        self.assertEqual(metrics["coverage"]["missing_weight_rows"], 1)
        self.assertEqual(alerts(metrics, {"restricted_mark_percent_of_nav": 20})[0]["status"], "triggered")

    def test_missing_weights_produce_no_stress_or_alert(self):
        metrics = snapshot_metrics([position("A", None, "EC")], {"EC": -20})
        self.assertIsNone(metrics["stress"]["partial_impact_percent_of_nav"])
        self.assertEqual(alerts(metrics, {"restricted_mark_percent_of_nav": 5})[0]["status"],
                         "insufficient_evidence")

    def test_common_months_and_covariance_units(self):
        def observations(values):
            return {month: {"return_decimal": val} for month, val in values.items()}

        records = {"s1": observations({"01": .01, "02": .02, "03": .03}),
                   "s2": observations({"01": .03, "02": .01, "03": None, "04": .02})}
        result = return_risk(records, 2)
        self.assertEqual(result["common_months"], ["01", "02"])
        self.assertAlmostEqual(result["monthly_covariance_decimal_squared"]["s1"]["s2"], -.0001)
        self.assertAlmostEqual(result["annualised_volatility_percent"]["s1"], 12**.5)
        self.assertIsNone(return_risk(records, 3)["monthly_covariance_decimal_squared"])


class DocumentTests(unittest.TestCase):
    def setUp(self):
        self.metrics = snapshot_metrics([position("A", 81, "EC")], {})
        self.quote = "The Fund will invest at least 80% of its net assets in direct holdings of equity securities."
        self.snapshot = date(2025, 12, 31)

    def document(self, *quotes, effective=date(2025, 6, 27)):
        return Document("https://www.sec.gov/fictional-example", "Test document", effective, list(quotes))

    def test_exact_quote_and_threshold(self):
        output = assess_document(self.document(self.quote), self.snapshot, self.metrics)
        self.assertEqual(output["checks"][0]["status"], "observed_floor_reached")
        self.assertEqual(output["checks"][0]["quote"], self.quote)

    def test_declines_qualified_threshold_or_future_document(self):
        self.assertEqual(assess_document(self.document("Normally, " + self.quote), self.snapshot,
                                         self.metrics)["reason"], "no_supported_comparison")
        self.assertEqual(assess_document(self.document(self.quote, effective=date(2026, 1, 1)),
                                         self.snapshot, self.metrics)["reason"], "document_postdates_holdings")

    def test_model_selection_cannot_change_document_math(self):
        with patch("src.risk_engine.mandates.model_candidates", return_value={1}):
            result = assess_document(self.document("No evidence.", self.quote), self.snapshot,
                                     self.metrics, "example-model", "test-key")
        self.assertEqual(result["checks"][0]["excerpt_number"], 2)
        self.assertEqual(result["checks"][0]["observable_percent_of_nav"], 81)
        with patch("src.risk_engine.mandates.model_candidates", side_effect=DataError("test")):
            result = assess_document(self.document(self.quote), self.snapshot,
                                     self.metrics, "example-model", "test-key")
        self.assertEqual(result["reason"], "model_extraction_unavailable")


class PipelineTests(unittest.TestCase):
    def test_repeatable_outputs_and_point_in_time_amendment(self):
        config = {"as_of": "2026-03-31", "share_classes": {"S1": "C1"}, "minimum_months": 2,
                  "scenario_price_shock_percent": {"EC": -20, "DBT": -5}}
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            orig = sample_zip(root / "original.zip")
            later = sample_zip(root / "later.zip", **{
                name: raw.replace("001", "002").replace("25-FEB-2026", "02-APR-2026")
                         .replace("81.5", "90")
                for name, raw in TABLES.items()
            })
            run([orig, later], config, root / "run1")
            run([later, orig], config, root / "run2")
            first = root / "run1"
            for path in first.iterdir():
                self.assertEqual(path.read_bytes(), (root / "run2" / path.name).read_bytes())
            risk = json.loads((first / "risk.json").read_text())
            with (first / "holdings.csv").open(newline="") as stream:
                holdings = list(csv.DictReader(stream))
            self.assertEqual(holdings[0]["holding_id"], "0003")
            self.assertEqual(holdings[0]["nav_percent"], "81.5")
            self.assertEqual(risk["funds"]["S1"]["accession_number"], "001")
            history = json.loads((first / "monthly_returns.json").read_text())
            self.assertEqual(history["S1"]["2025-10"]["return_decimal"], .02)
            self.assertEqual(history["S1"]["2025-12"]["return_decimal"], .03)
            run([orig, later], {**config, "as_of": "2026-04-02"}, root / "run3")
            report = json.loads((root / "run3" / "risk.json").read_text())
            self.assertEqual(report["funds"]["S1"]["accession_number"], "002")
