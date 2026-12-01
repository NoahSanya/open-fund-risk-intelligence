# N-PORT v1 data dictionary

The normalized holdings file contains 12 fields. Source names follow the SEC's
[N-PORT data dictionary](https://www.sec.gov/files/nport_readme.pdf), sections 5.1,
5.3 and 5.10. Dates use ISO 8601 in the output. Identifier values remain strings.

| Normalized field | Source table and field | Type | Missing values | Purpose and limitations |
| --- | --- | --- | --- | --- |
| accession_number | SUBMISSION and holdings — ACCESSION_NUMBER | String | Rejected | EDGAR filing key; amendments have different accessions. |
| filing_date | SUBMISSION — FILING_DATE | Date | Rejected for selected filings | Enforces the date cutoff. This records a day and carries no time of day or archive release timestamp. |
| report_date | SUBMISSION — REPORT_DATE | Date | Rejected for selected filings | Date of the observed portfolio, which may differ by fund. |
| series_id | FUND_REPORTED_INFO — SERIES_ID | String | Required for selection | Stable selection key for the series. It differs from a registrant identifier and class ID. |
| series_name | FUND_REPORTED_INFO — SERIES_NAME | String | Rejected for selected filings | Identifies the selected fund for readers. Names can change across filings. |
| holding_id | FUND_REPORTED_HOLDING — HOLDING_ID | String | Rejected | Together with the accession, identifies a row within a release. This is a surrogate key, with no cross-quarter security identity. |
| issuer_name | FUND_REPORTED_HOLDING — ISSUER_NAME | String | Blank retained | Issuer name as filed, grouped case-insensitively with whitespace normalized. Names can be incomplete, inconsistent, or refer to a derivative counterparty rather than its economic reference issuer. |
| nav_percent | FUND_REPORTED_HOLDING — PERCENTAGE | Float, percentage points | Empty in CSV and excluded from weight-based metrics | Relative to reported net assets; signed values and totals above 100% are possible. For derivatives this measures a mark, with different meaning from notional or sensitivity. |
| payoff_profile | FUND_REPORTED_HOLDING — PAYOFF_PROFILE | Uppercase string | Blank retained | LONG and SHORT supply direction for supported non-derivative stress positions. N/A, missing or unknown values leave the stress direction unclassified. |
| asset_category | FUND_REPORTED_HOLDING — ASSET_CAT | Uppercase string | Blank retained | Identifies the form category for stratification and stress mapping. Unmapped categories remain visible and unshocked. |
| derivative_category | FUND_REPORTED_HOLDING — DERIVATIVE_CAT | Uppercase string | Blank retained | Used with ASSET_CAT to isolate derivative marks and exclude them from the linear scenario. |
| restricted | FUND_REPORTED_HOLDING — IS_RESTRICTED_SECURITY | Uppercase Y/N | Blank or unfamiliar code is unknown | Reported restriction, with separate mark coverage. A restriction flag carries no estimate of sale horizon. |

The return panel is a separate analytical input, outside the 12-field holdings
contract. MONTHLY_TOTAL_RETURN uses ACCESSION_NUMBER for the filing join,
CLASS_ID for exact share-class selection and MONTHLY_TOTAL_RETURN1–3 as filed
return percentages. Blank returns remain null. MONTHLY_TOTAL_RETURN_ID is a
source row key. An empty class ID in the config selects an expressly unclassified
row, and a duplicate match raises an error.

The schema manifest also inspects REGISTRANT, IDENTIFIERS and DEBT_SECURITY.
Sample validation checks their join keys and, for debt, the maturity and coupon
rate field formats. The analytics defer security-level joins, enrichment with
maturity or ratings, FX, reported USD values, NAV reconciliation, derivative
notional, collateral, and identifier-based issuer or parent resolution.
