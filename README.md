# Open-Fund Risk Intelligence

A reproducible research pipeline for SEC Form N-PORT holdings. It measures
issuer concentration and realised share-class risk, applies a transparent price
shock to covered holdings, and checks whether public prospectus excerpts can
be meaningfully compared with a reported snapshot.

The [v1 research note](report/v1_research.md) compares two iShares funds using
five SEC releases and gives the results, inputs and limitations.

## Reproduce the public data example

Run from the cloned repository with Python 3.10 or later. The default analysis
uses the standard library and needs no API key.

1. Save the five ZIP files from 2025 Q1 to 2026 Q1 to `data/raw/`, using the
   filenames from the [SEC Form N-PORT data sets](https://www.sec.gov/data-research/sec-markets-data/form-n-port-data-sets).
   The downloads total approximately 2.1 GB. Keep the files zipped.
2. Inspect and validate the sample, then run the two-fund experiment.

   ```bash
   python -m src.ingestion.load_sample data/raw/2026q1_nport.zip
   python -m src.validation.validate_sample data/raw/2026q1_nport.zip --rows 10
   python -m src.cli --config configs/ishares_2026q1.json --output outputs/analysis \
     data/raw/2025q1_nport.zip data/raw/2025q2_nport.zip data/raw/2025q3_nport.zip \
     data/raw/2025q4_nport.zip data/raw/2026q1_nport.zip
   python -m unittest discover -v
   ```

| Output | What it contains |
| --- | --- |
| `outputs/schema_manifest.json` | Core TSV sizes, headers and sample row counts |
| `outputs/validation.json` | Sample checks, missing identity counts and errors |
| `outputs/analysis/holdings.csv` | Normalized holdings for each series' most recent eligible filing |
| `outputs/analysis/monthly_returns.json` | Share-class returns and their filing provenance |
| `outputs/analysis/risk.json` | Concentration, liquidity proxies, stress, volatility, covariance, alerts and prospectus evidence |

Use the example config as a template for another series. Set the series ID,
share-class ID and cutoff, supply ZIPs spanning the desired return history,
and rerun into a new output directory for each monitoring date. Alerts use
the thresholds in the config and include the exact input metric. The CLI emits
alerts on demand as part of each run.

## Methodology and scope

- **Filing selection.** The latest eligible filing for each series and report
  date is selected by filing date within the supplied ZIPs. A missing parent
  or ambiguous latest-day filing fails validation. The holdings snapshot uses
  the most recent eligible report per series. This date can differ across funds.
  The cutoff works at EDGAR filing-day resolution. It does not reconstruct
  the date a quarterly bulk archive was first available.
- **Concentration.** Issuer names are grouped across holdings after case and
  whitespace normalization. The HHI is the sum of squared issuer shares of
  named absolute mark value. The top-five metric uses the same denominator.
  Missing names are excluded with coverage reported separately. This is an
  issuer-name heuristic and has no parent-group or reference-entity look-through.
- **Realised risk.** Each selected return class uses its three reported monthly
  returns ending in the report month. The most recently filed eligible record
  takes precedence for overlaps. Each covariance entry uses the same shared
  non-null months and the sample denominator `n − 1`, with returns in decimal
  units. Each fund's annualised volatility is its monthly sample standard
  deviation multiplied by `sqrt(12)` and expressed as a percentage. The sample
  size threshold in the config applies separately to shared covariance and
  individual volatility. These are historical share-class estimates.
- **Stress.** Sum direction × absolute NAV weight × price shock across mapped
  non-derivative long and short positions. Explicit zero shocks count as
  covered. Derivatives, unfamiliar asset categories, and unclear direction
  reduce reported coverage. This is a partial mark-to-market scenario.
- **Liquidity.** Report restricted and short-term investment vehicle marks,
  with restriction flag coverage and derivative marks as context. Neither
  a small derivative mark nor the absence of a reported restriction provides
  a measure of gross exposure or immediate cash availability. A holdings
  schedule can total more than 100% of NAV.
- **Documents.** Compare an attributed excerpt only when it uses a supported
  formulation. An explicit numerical minimum for direct equity or debt holdings
  against NAV produces a screening result. A supported investment objective
  gives context only. The system abstains when evidence is missing, postdates
  the snapshot, or depends on qualifications the holdings cannot test.
  The person assembling excerpts is responsible for source attribution and context.

An optional `--openai-model MODEL` flag lets the OpenAI Responses API propose
excerpt indexes from the public text configured for the run. Supply
`OPENAI_API_KEY` in the environment. The local checks still validate the quoted
text, dates and observed metrics. Missing credentials or a failed model call
produce an abstention. Local testing covers the extraction interface with
mocked model behaviour. [Responses API documentation](https://developers.openai.com/api/reference/python/resources/responses/methods/create)

See the [data dictionary](docs/data_dictionary.md), [validation rules](docs/validation_rules.md),
[project charter](docs/project_charter.md) and [SEC technical readme](https://www.sec.gov/files/nport_readme.pdf).
The project uses public filings and original code for research.
