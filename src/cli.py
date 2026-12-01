"""Run the point-in-time N-PORT research pipeline."""

import argparse
import csv
import json
import math
import os
from pathlib import Path
from zipfile import BadZipFile

from src.ingestion.load_sample import DataError, write_json
from src.ingestion.normalize import monthly_returns, normalize_holdings, select_filings
from src.risk_engine.analytics import alerts, return_risk, snapshot_metrics
from src.risk_engine.mandates import Document, assess_document
from src.validation.validate_sample import parse_date


ALERTS = {"top_5_share_of_named_marks_percent", "restricted_mark_percent_of_nav"}


def settings(config: dict) -> tuple:
    classes = config["share_classes"]
    if (not isinstance(classes, dict) or not classes
            or any(not isinstance(key, str) or not key.strip() or not isinstance(value, str)
                   for key, value in classes.items())):
        raise DataError("share_classes must map series IDs to return class IDs")
    minimum = config.get("minimum_months", 12)
    if type(minimum) is not int or minimum < 2:
        raise DataError("minimum_months must be an integer of at least two")
    cutoff = parse_date(config["as_of"])
    thresholds = config.get("alert_thresholds", {})
    shocks = config["scenario_price_shock_percent"]
    if not set(thresholds) <= ALERTS:
        raise DataError(f"Unknown alert metric: {sorted(set(thresholds) - ALERTS)}")
    for values, floor in ((shocks, -100), (thresholds, 0)):
        if any(type(value) not in (int, float) or not math.isfinite(value) or value < floor
               for value in values.values()):
            raise DataError(f"Expected finite shock or alert values of at least {floor}")
    documents = {series: Document.from_config(item)
                 for series, item in config.get("documents", {}).items()}
    if not documents.keys() <= classes.keys():
        raise DataError("Documents must be keyed by a requested series ID")
    return classes, minimum, cutoff, thresholds, shocks, documents


def run(archives: list[Path], config: dict, out: Path, model: str | None = None) -> None:
    classes, minimum, cutoff, thresholds, shocks, documents = settings(config)
    if len({path.name for path in archives}) != len(archives):
        raise DataError("Each input archive must have a distinct filename")
    filings = select_filings(sorted(archives), set(classes), cutoff)
    latest = {filing.series: filing for filing in filings}
    missing = sorted(classes.keys() - latest.keys())
    if missing:
        raise DataError(f"No eligible filing for {', '.join(missing)} as of {cutoff}")
    holdings = normalize_holdings(list(latest.values()))
    returns = monthly_returns(filings, classes)
    funds = {}
    for series, filing in latest.items():
        metrics = snapshot_metrics(holdings[series], shocks)
        funds[series] = {"name": filing.name, "accession_number": filing.accession,
                         "report_date": filing.report_date.isoformat(),
                         "filing_date": filing.filing_date.isoformat(), "archive": filing.archive.name,
                         "share_class_id": classes[series], "metrics": metrics,
                         "alerts": alerts(metrics, thresholds),
                         "document": assess_document(documents.get(series), filing.report_date,
                                                     metrics, model, os.getenv("OPENAI_API_KEY"))}
    out.mkdir(parents=True, exist_ok=True)
    with (out / "holdings.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(["accession_number", "filing_date", "report_date", "series_id", "series_name",
                         "holding_id", "issuer_name", "nav_percent", "payoff_profile", "asset_category",
                         "derivative_category", "restricted"])
        writer.writerows(row.values() for rows in holdings.values() for row in rows)
    write_json(out / "risk.json", {"as_of": cutoff.isoformat(),
                                  "archives": sorted(path.name for path in archives),
                                  "funds": funds, "return_risk": return_risk(returns, minimum)})
    write_json(out / "monthly_returns.json", returns)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--output", type=Path, default=Path("outputs/analysis"))
    parser.add_argument("--openai-model", help="Send configured public excerpts for optional model selection")
    parser.add_argument("archives", type=Path, nargs="+")
    args = parser.parse_args()
    try:
        config = json.loads(args.config.read_text(encoding="utf-8"))
        run(args.archives, config, args.output, args.openai_model)
    except (ValueError, KeyError, TypeError, AttributeError, OSError, BadZipFile) as exc:
        parser.exit(1, f"Could not run N-PORT analysis: {exc}\n")


if __name__ == "__main__":
    main()
