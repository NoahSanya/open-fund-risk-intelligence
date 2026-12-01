import io
import unittest
from zipfile import ZipFile

from src.ingestion.load_sample import Archive, DataError
from src.validation.validate_sample import parse_date, parse_number, validate_sample


TABLES = {
    "SUBMISSION": "ACCESSION_NUMBER\tFILING_DATE\tREPORT_DATE\n001\t25-FEB-2026\t31-DEC-2025\n",
    "REGISTRANT": "ACCESSION_NUMBER\tCIK\tREGISTRANT_NAME\n001\t00009\tFund trust\n",
    "FUND_REPORTED_INFO": "ACCESSION_NUMBER\tSERIES_ID\tSERIES_NAME\n001\tS1\tFund A\n",
    "FUND_REPORTED_HOLDING": (
        "ACCESSION_NUMBER\tHOLDING_ID\tISSUER_NAME\tPERCENTAGE\tPAYOFF_PROFILE\t"
        "ASSET_CAT\tDERIVATIVE_CAT\tIS_RESTRICTED_SECURITY\n"
        "001\t0003\tIssuer A\t81.5\tLong\tEC\t\tN\n"
        "001\t0004\tIssuer B\t18.5\tLong\tDBT\t\tY\n"
    ),
    "IDENTIFIERS": "HOLDING_ID\tIDENTIFIERS_ID\n0004\t00020\n",
    "DEBT_SECURITY": "HOLDING_ID\tMATURITY_DATE\tANNUALIZED_RATE\n0004\t01-MAR-2029\t.50\n",
    "MONTHLY_TOTAL_RETURN": (
        "ACCESSION_NUMBER\tMONTHLY_TOTAL_RETURN_ID\tCLASS_ID\t"
        "MONTHLY_TOTAL_RETURN1\tMONTHLY_TOTAL_RETURN2\tMONTHLY_TOTAL_RETURN3\n"
        "001\t05\tC1\t2\t-1\t3\n001\t06\tC2\t92\t94\t99\n"
    ),
}


def sample_zip(destination=None, **overrides):
    buffer = destination if destination is not None else io.BytesIO()
    with ZipFile(buffer, "w") as zf:
        for name, raw in (TABLES | overrides).items():
            if raw is not None:
                zf.writestr(f"{name}.tsv", raw)
    return buffer


class ValidationTests(unittest.TestCase):
    def test_bounded_manifest_and_cross_table_sample(self):
        with ZipFile(sample_zip()) as zf:
            archive = Archive(zf)
            self.assertEqual(archive.sample(1)["tables"]["FUND_REPORTED_HOLDING"]["sample_rows"], 1)
            self.assertTrue(validate_sample(archive, 1)["valid"])
            row = next(archive.rows("REGISTRANT", ("CIK",)))
            self.assertEqual(row["CIK"], "00009")

    def test_missing_table_duplicate_and_blank_header(self):
        for broken in (None, "ACCESSION_NUMBER\tACCESSION_NUMBER\n", "ACCESSION_NUMBER\t\n"):
            with self.subTest(broken=broken), ZipFile(sample_zip(REGISTRANT=broken)) as zf:
                with self.assertRaisesRegex(DataError, "Missing REGISTRANT|invalid header"):
                    Archive(zf).sample(1)

    def test_orphan_and_invalid_values(self):
        with ZipFile(sample_zip(DEBT_SECURITY=(
            "HOLDING_ID\tMATURITY_DATE\tANNUALIZED_RATE\n9999\t31-FEB-2029\tNaN\n"
        ))) as zf:
            result = validate_sample(Archive(zf), 1)
        self.assertFalse(result["valid"])
        self.assertEqual(len(result["errors"]), 3)
        self.assertTrue(any("missing parent HOLDING_ID=9999" in e for e in result["errors"]))

    def test_quoted_tab_and_invalid_row_width(self):
        with ZipFile(sample_zip(REGISTRANT=(
            'ACCESSION_NUMBER\tCIK\tREGISTRANT_NAME\n001\t00009\t"Quoted\ttext"\n'
        ))) as zf:
            self.assertEqual(next(Archive(zf).rows("REGISTRANT", ("REGISTRANT_NAME",)))["REGISTRANT_NAME"],
                             "Quoted\ttext")
        with ZipFile(sample_zip(REGISTRANT="ACCESSION_NUMBER\tCIK\n001\n")) as zf:
            with self.assertRaisesRegex(DataError, "expected 2 columns"):
                list(Archive(zf).rows("REGISTRANT", ("CIK",)))

    def test_types(self):
        self.assertEqual(parse_date("29-FEB-2024").isoformat(), "2024-02-29")
        self.assertEqual(parse_number("-.25"), -0.25)
        for nonfinite in ("Inf", "-Inf", "NaN"):
            with self.assertRaises(DataError):
                parse_number(nonfinite)
