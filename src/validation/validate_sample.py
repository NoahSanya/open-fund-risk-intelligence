"""Validate a bounded sample and resolve its foreign keys against entire source tables."""

import argparse
import math
import re
from contextlib import closing
from datetime import date
from pathlib import Path
from zipfile import BadZipFile, ZipFile

from src.ingestion.load_sample import CORE, Archive, DataError, write_json


MONTHS = {name: n for n, name in enumerate(
    "JAN FEB MAR APR MAY JUN JUL AUG SEP OCT NOV DEC".split(), start=1)}
KEYS = {
    "SUBMISSION": ("ACCESSION_NUMBER",),
    "REGISTRANT": ("ACCESSION_NUMBER",),
    "FUND_REPORTED_INFO": ("ACCESSION_NUMBER",),
    "FUND_REPORTED_HOLDING": ("ACCESSION_NUMBER", "HOLDING_ID"),
    "IDENTIFIERS": ("HOLDING_ID", "IDENTIFIERS_ID"),
    "DEBT_SECURITY": ("HOLDING_ID",),
}
DATES = {"SUBMISSION": ("REPORT_DATE", "FILING_DATE"), "DEBT_SECURITY": ("MATURITY_DATE",)}
NUMBERS = {"FUND_REPORTED_HOLDING": ("PERCENTAGE",), "DEBT_SECURITY": ("ANNUALIZED_RATE",)}


def parse_date(text: str) -> date:
    match = re.fullmatch(r"(\d{2})-([A-Z]{3})-(\d{4})", text.upper())
    try:
        if match is not None:
            day, month, year = match.groups()
            return date(int(year), MONTHS[month], int(day))
        return date.fromisoformat(text)
    except (KeyError, ValueError) as exc:
        raise DataError(f"Invalid date {text!r}") from exc


def parse_number(text: str) -> float:
    try:
        value = float(text)
        if math.isfinite(value):
            return value
    except ValueError:
        pass
    raise DataError(f"Invalid numeric value {text!r}")


def missing_parents(archive: Archive, parent: str, key: str, wanted: set[str]) -> set[str]:
    pending = wanted.copy()
    if pending:
        with closing(archive.rows(parent, (key,), key=key, keys=pending)) as matches:
            for row in matches:
                pending.remove(row[key])
                if not pending:
                    break
    return pending


def validate_sample(archive: Archive, limit: int) -> dict:
    issues = []
    counts = {}
    accession_numbers = set()
    holding_ids = set()
    missing_identity = dict.fromkeys(
        ("REPORT_DATE", "FILING_DATE", "CIK", "REGISTRANT_NAME", "SERIES_ID", "SERIES_NAME",
         "ISSUER_NAME"), 0)
    for table, columns in CORE.items():
        rows = list(archive.rows(table, columns, limit=limit))
        counts[table] = len(rows)
        seen = set()
        for index, row in enumerate(rows, start=1):
            label = f"{table} sampled row {index}"
            key = tuple(row[field] for field in KEYS[table])
            if not all(key):
                issues.append(f"{label}: blank key field")
            if key in seen and table != "DEBT_SECURITY":
                issues.append(f"{label}: duplicate key {key}")
            seen.add(key)
            for fields, parse in ((DATES, parse_date), (NUMBERS, parse_number)):
                for field in fields.get(table, ()):
                    if row[field]:
                        try:
                            parse(row[field])
                        except DataError as exc:
                            issues.append(f"{label} {field}: {exc}")
            for field in missing_identity.keys() & row.keys():
                missing_identity[field] += not row[field]
            if table != "SUBMISSION" and row.get("ACCESSION_NUMBER"):
                accession_numbers.add(row["ACCESSION_NUMBER"])
            if table in {"DEBT_SECURITY", "IDENTIFIERS"} and row["HOLDING_ID"]:
                holding_ids.add(row["HOLDING_ID"])
    for table, key, wanted in (("SUBMISSION", "ACCESSION_NUMBER", accession_numbers),
                               ("FUND_REPORTED_HOLDING", "HOLDING_ID", holding_ids)):
        issues.extend(f"{table}: missing parent {key}={value}"
                      for value in sorted(missing_parents(archive, table, key, wanted)))
    return {"valid": not issues, "sample_limit": limit, "rows_checked": counts,
            "missing_identity": missing_identity, "errors": issues}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--rows", type=int, default=5)
    parser.add_argument("--output", type=Path, default=Path("outputs/validation.json"))
    args = parser.parse_args()
    if args.rows < 1:
        parser.error("--rows must be positive")
    try:
        with ZipFile(args.archive) as zf:
            result = validate_sample(Archive(zf), args.rows)
        write_json(args.output, result)
    except (DataError, OSError, BadZipFile) as exc:
        parser.exit(1, f"{exc}\n")
    if not result["valid"]:
        parser.exit(1, f"Validation failed. See {args.output}\n")


if __name__ == "__main__":
    main()
