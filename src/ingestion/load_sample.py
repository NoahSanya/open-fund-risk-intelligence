"""Inspect an SEC N-PORT archive without extracting it or loading all holdings."""

import argparse
import csv
import io
import itertools
import json
from collections import Counter
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path, PurePosixPath
from zipfile import BadZipFile, ZipFile


CORE = {
    "SUBMISSION": ("ACCESSION_NUMBER", "FILING_DATE", "REPORT_DATE"),
    "REGISTRANT": ("ACCESSION_NUMBER", "CIK", "REGISTRANT_NAME"),
    "FUND_REPORTED_INFO": ("ACCESSION_NUMBER", "SERIES_ID", "SERIES_NAME"),
    "FUND_REPORTED_HOLDING": (
        "ACCESSION_NUMBER", "HOLDING_ID", "ISSUER_NAME", "PERCENTAGE", "PAYOFF_PROFILE",
        "ASSET_CAT", "DERIVATIVE_CAT", "IS_RESTRICTED_SECURITY",
    ),
    "IDENTIFIERS": ("HOLDING_ID", "IDENTIFIERS_ID"),
    "DEBT_SECURITY": ("HOLDING_ID", "MATURITY_DATE", "ANNUALIZED_RATE"),
}
RETURN_FIELDS = tuple(f"MONTHLY_TOTAL_RETURN{i}" for i in range(1, 4))
RETURNS = ("ACCESSION_NUMBER", "MONTHLY_TOTAL_RETURN_ID", "CLASS_ID", *RETURN_FIELDS)
HOLDINGS = CORE["FUND_REPORTED_HOLDING"]


class DataError(ValueError):
    """A malformed or unsupported input."""


class Archive:
    def __init__(self, zf: ZipFile):
        self.zf = zf
        self.members = {}
        for item in zf.infolist():
            name = PurePosixPath(item.filename).name
            if item.is_dir() or not name.endswith(".tsv"):
                continue
            if name in self.members:
                raise DataError(f"Duplicate archive member {name}")
            self.members[name] = item

    @contextmanager
    def read(self, table: str, required: tuple[str, ...]):
        name = f"{table}.tsv"
        if name not in self.members:
            raise DataError(f"Missing {name}")
        with self.zf.open(self.members[name]) as raw:
            with io.TextIOWrapper(raw, encoding="utf-8-sig", newline="") as stream:
                # The SEC TSV uses quoting for free-text cells with embedded tabs/newlines.
                reader = csv.reader(stream, delimiter="\t", strict=True)
                try:
                    header = next(reader, [])
                    duplicates = sorted(col for col, n in Counter(header).items() if n > 1)
                    missing = sorted(set(required) - set(header))
                    if not header or any(not col.strip() for col in header) or duplicates or missing:
                        raise DataError(
                            f"{name}: invalid header (blank columns or empty header: "
                            f"{not header or any(not col.strip() for col in header)}, "
                            f"duplicates: {duplicates}, missing: {missing})"
                        )
                    yield header, reader
                except (UnicodeError, csv.Error, BadZipFile) as exc:
                    raise DataError(f"{name}: invalid TSV near line {reader.line_num}: {exc}") from exc

    def rows(self, table: str, columns: tuple[str, ...], *, limit: int | None = None,
             key: str | None = None, keys: set[str] | None = None) -> Iterator[dict]:
        required = (*columns, key) if key and key not in columns else columns
        with self.read(table, required) as (header, reader):
            indexes = [header.index(col) for col in columns]
            key_index = header.index(key) if key else None
            for values in itertools.islice(reader, limit):
                if len(values) != len(header):
                    raise DataError(f"{table}:{reader.line_num}: expected {len(header)} columns, "
                                    f"found {len(values)}")
                if key_index is not None and values[key_index].strip() not in keys:
                    continue
                yield {col: values[index].strip() for col, index in zip(columns, indexes)}

    def sample(self, limit: int) -> dict:
        tables = {}
        for table, fields in CORE.items():
            name = f"{table}.tsv"
            with self.read(table, fields) as (header, _):
                item = self.members[name]
                tables[table] = {
                    "file": item.filename,
                    "bytes": item.file_size,
                    "compressed_bytes": item.compress_size,
                    "columns": header,
                    "sample_rows": len(list(self.rows(table, fields, limit=limit))),
                }
        members = [
            {"file": item.filename, "bytes": item.file_size, "compressed_bytes": item.compress_size}
            for item in sorted(self.zf.infolist(), key=lambda item: item.filename)
            if not item.is_dir()
        ]
        return {"archive": Path(self.zf.filename).name if self.zf.filename else None,
                "sample_limit": limit, "members": members, "tables": tables}


def write_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, sort_keys=True, allow_nan=False) + "\n",
                    encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--rows", type=int, default=5)
    parser.add_argument("--output", type=Path, default=Path("outputs/schema_manifest.json"))
    args = parser.parse_args()
    if args.rows < 1:
        parser.error("--rows must be positive")
    try:
        with ZipFile(args.archive) as zf:
            write_json(args.output, Archive(zf).sample(args.rows))
    except (DataError, OSError, BadZipFile) as exc:
        parser.exit(1, f"{exc}\n")


if __name__ == "__main__":
    main()
