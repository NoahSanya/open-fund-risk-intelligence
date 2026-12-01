"""Select filings and normalize holdings and share-class returns."""

from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from zipfile import ZipFile

from src.ingestion.load_sample import CORE, HOLDINGS, RETURNS, RETURN_FIELDS, Archive, DataError
from src.validation.validate_sample import parse_date, parse_number


@dataclass(frozen=True)
class Filing:
    series: str
    name: str
    accession: str
    report_date: date
    filing_date: date
    archive: Path


def select_filings(archive_paths: list[Path], series: set[str], as_of: date) -> list[Filing]:
    by_period = {}
    for path in archive_paths:
        with ZipFile(path) as zf:
            archive = Archive(zf)
            selected = {}
            for row in archive.rows("FUND_REPORTED_INFO", CORE["FUND_REPORTED_INFO"],
                                    key="SERIES_ID", keys=series):
                accession = row["ACCESSION_NUMBER"]
                if not accession or not row["SERIES_NAME"] or accession in selected:
                    raise DataError(f"{path.name}: missing or duplicate fund identity ({accession!r})")
                selected[accession] = row
            submitted = set()
            for row in archive.rows("SUBMISSION", CORE["SUBMISSION"], key="ACCESSION_NUMBER",
                                    keys=selected.keys()):
                accession = row["ACCESSION_NUMBER"]
                if accession in submitted:
                    raise DataError(f"{path.name}: duplicate submission {accession}")
                submitted.add(accession)
                fund = selected[accession]
                filed = parse_date(row["FILING_DATE"])
                reported = parse_date(row["REPORT_DATE"])
                if filed < reported:
                    raise DataError(f"{accession}: filing date precedes portfolio date")
                if filed > as_of:
                    continue
                filing = Filing(fund["SERIES_ID"], fund["SERIES_NAME"], accession, reported, filed, path)
                group = (filing.series, filing.report_date)
                current = by_period.get(group)
                if current is None or filing.filing_date > current.filing_date:
                    by_period[group] = filing
                elif filing.filing_date == current.filing_date and filing.accession != current.accession:
                    raise DataError(f"{group}: ambiguous latest filing date {filed}")
            missing = selected.keys() - submitted
            if missing:
                raise DataError(f"{path.name}: missing submissions for {', '.join(sorted(missing))}")
    return sorted(by_period.values(), key=lambda item: (item.series, item.report_date))


def by_archive(filings: list[Filing]) -> dict:
    groups = defaultdict(dict)
    for item in filings:
        groups[item.archive][item.accession] = item
    return groups


def normalize_holdings(filings: list[Filing]) -> dict[str, list[dict]]:
    result = {filing.series: [] for filing in filings}
    seen = set()
    for path, selected in by_archive(filings).items():
        with ZipFile(path) as zf:
            for row in Archive(zf).rows("FUND_REPORTED_HOLDING", HOLDINGS, key="ACCESSION_NUMBER",
                                        keys=selected.keys()):
                filing = selected[row["ACCESSION_NUMBER"]]
                key = (filing.accession, row["HOLDING_ID"])
                if not key[1] or key in seen:
                    raise DataError(f"{filing.accession}: missing or duplicate holding ID {key[1]!r}")
                seen.add(key)
                result[filing.series].append({
                    "accession_number": filing.accession,
                    "filing_date": filing.filing_date.isoformat(),
                    "report_date": filing.report_date.isoformat(),
                    "series_id": filing.series,
                    "series_name": filing.name,
                    "holding_id": key[1],
                    "issuer_name": row["ISSUER_NAME"],
                    "nav_percent": parse_number(row["PERCENTAGE"]) if row["PERCENTAGE"] else None,
                    "payoff_profile": row["PAYOFF_PROFILE"].upper(),
                    "asset_category": row["ASSET_CAT"].upper(),
                    "derivative_category": row["DERIVATIVE_CAT"].upper(),
                    "restricted": row["IS_RESTRICTED_SECURITY"].upper(),
                })
    for rows in result.values():
        rows.sort(key=lambda row: row["holding_id"])
    return result


def monthly_returns(filings: list[Filing], classes: dict[str, str]) -> dict:
    result = {series: {} for series in classes}
    for path, selected in by_archive(filings).items():
        observed = set()
        with ZipFile(path) as zf:
            for row in Archive(zf).rows("MONTHLY_TOTAL_RETURN", RETURNS, key="ACCESSION_NUMBER",
                                        keys=selected.keys()):
                accession = row["ACCESSION_NUMBER"]
                filing = selected[accession]
                if row["CLASS_ID"] != classes[filing.series]:
                    continue
                if accession in observed:
                    raise DataError(f"{accession}: duplicate share-class return rows")
                observed.add(accession)
                period = filing.report_date.year * 12 + filing.report_date.month - 1
                for offset, field in zip((2, 1, 0), RETURN_FIELDS):
                    year, month = divmod(period - offset, 12)
                    stamp = f"{year:04d}-{month + 1:02d}"
                    value = parse_number(row[field]) / 100 if row[field] else None
                    record = result[filing.series].get(stamp)
                    if record and filing.filing_date.isoformat() == record["filing_date"]:
                        if value != record["return_decimal"]:
                            raise DataError(f"{filing.series}: conflicting returns for {stamp}")
                        continue
                    if record is None or filing.filing_date.isoformat() > record["filing_date"]:
                        result[filing.series][stamp] = {
                            "return_decimal": value,
                            "accession_number": accession,
                            "filing_date": filing.filing_date.isoformat(),
                        }
    return result
