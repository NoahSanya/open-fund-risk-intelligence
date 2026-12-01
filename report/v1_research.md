# Open-Fund Risk Intelligence v1 research note

The experiment uses five SEC Form N-PORT quarterly archives (2025 Q1 through
2026 Q1) and an EDGAR filing-date cutoff of 31 March 2026. It compares two
iShares funds with different asset profiles using their most recent eligible
holdings and explicitly selected share classes. This is a two-fund demonstration
of the methodology. The sampling design does not support generalisation to
the broader open-fund population.

| Output | iShares Core S&P 500 ETF (IVV) | iShares Core U.S. Aggregate Bond ETF (AGG) |
| --- | ---: | ---: |
| Holdings report date | 31 Dec 2025 | 30 Nov 2025 |
| Holdings rows | 507 | 12,954 |
| Top five share of absolute named marks | 30.13% | 69.44% |
| Issuer-name HHI, 0–1 | 0.02329 | 0.21636 |
| Restricted reported mark, % of NAV | 0.00% | 0.00% |
| Short-term investment vehicle marks, % of NAV | 0.36% | 3.40% |
| Annualised realised share-class volatility | 11.35% | 4.30% |
| Partial price shock impact, % of NAV | −19.96% | −5.69% |
| Stress coverage of weighted absolute marks | 99.9987% | 100.0000% |

Holdings and share-class identities are from the [IVV N-PORT filing](https://www.sec.gov/Archives/edgar/data/1100663/000207169126004238/0002071691-26-004238-index.htm)
and [AGG N-PORT filing](https://www.sec.gov/Archives/edgar/data/1100663/000141036826006924/0001410368-26-006924-index.htm).
The common-month IVV–AGG sample covariance is 0.00012184 in monthly
decimal-return squared units, based on 14 overlapping monthly observations
(October 2024 through November 2025). Each individual volatility uses 15
available monthly observations.

## What the holdings support

- AGG's highest issuer mark was grouped under United States Treasury at 45.15%
  of NAV. The higher issuer-name HHI describes concentration within the
  reported names. It gives no direct ordering of credit losses or liquidity risk.
- The hypothetical shocks include −20% to equity, −5% to general debt, −8%
  to mortgage-backed securities and 0% to short-term investment vehicles. IVV
  had 99.81% of NAV in long common equity, giving roughly
  `99.81 × (−20 / 100) = −19.96` percentage points of NAV. AGG's largest
  contributions were debt (−3.63 points) and MBS (−2.02 points). The shocks
  are scenario assumptions and the estimates omit exposures the engine cannot map.
- The restricted-security flags and short-term investment vehicle weights reveal
  reported characteristics only. Bid–ask spreads, sales capacity, cash
  available for redemptions and margin calls require different inputs.
- The document layer paired AGG's stated bond-market objective with 98.20% of NAV
  in directly held long debt-category positions. That is descriptive context.
  It does not test investment-grade status, index membership or tracking.
  It abstained for IVV because the supplied language refers to index constituents
  and the fund’s assets, while the calculation sees reported categories and uses
  NAV weights. Sources are the [AGG summary prospectus](https://www.sec.gov/Archives/edgar/data/1100663/000119312525151199/d927201d497k.htm)
  and [IVV investment strategy](https://www.sec.gov/Archives/edgar/data/1100663/000119312525162603/R687.htm).

## Reproducibility

Use the [repository commands](../README.md#reproduce-the-public-data-example),
the [experiment config](../configs/ishares_2026q1.json), and the archive hashes
below. The first ten rows of each of the six core tables in the 2026 Q1 ZIP
passed validation, including parent lookups. Repeated deterministic analyses
with the archive order reversed produced byte-identical output files. All
13,461 reported holding categories and NAV weights and both filings’ latest
three monthly returns matched the two original EDGAR XML documents. The
off-diagonal covariance was also independently recomputed from the return panel.

| Archive | SHA-256 |
| --- | --- |
| 2025q1_nport.zip | `7593dc6f6eaed347ba21bf0e95bb1c1fb14701de98bdf09410a1e975871d2f1b` |
| 2025q2_nport.zip | `08b90e310da506ae46e8a5b276022861808d61d56ce434ce310f52f31f608ca7` |
| 2025q3_nport.zip | `4cc5c2431bf8997ef0af1cb7b69568255a1d6a1840e41499d9ffd1fc42e030f6` |
| 2025q4_nport.zip | `4ebb169e6cc0745b4cc65de4e83ea4916c7ad39146c383007e078b6223af8dea` |
| 2026q1_nport.zip | `7626e33d21ab48169db412f7370190a9ba8d6a2c921718e59a445b333b23694c` |
