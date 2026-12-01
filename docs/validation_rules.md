# Archive and sample validation

Download a release from the [SEC Form N-PORT data sets](https://www.sec.gov/data-research/sec-markets-data/form-n-port-data-sets).

```bash
python -m src.ingestion.load_sample data/raw/2026q1_nport.zip --rows 5
python -m src.validation.validate_sample data/raw/2026q1_nport.zip --rows 10
```

- The loader opens files within the ZIP and records the sorted TSV manifest,
  sizes, headers and number of sample rows inspected per core table.
- Reader checks cover missing files, duplicate member names, empty, duplicate
  or missing headers, incorrect row widths, UTF-8 decoding, and malformed TSV
  quoting. Embedded tabs and newlines in properly quoted values are supported.
- Sample validation checks nonblank keys and duplicate keys where a table has
  a documented primary key. Date and numeric values are parsed when present.
  Blank identity counts are recorded separately for SEC fields that allow nulls.
  Identifier strings keep leading zeros.
- For sampled child rows, a bounded set of accession or holding IDs is checked
  against a streaming scan of the corresponding parent table. A parent can
  appear beyond the sampled rows. The validator exits nonzero on errors and
  writes a JSON summary when it can read the archive.
- The normalized pipeline validates requested fund and filing joins and the
  selected holding identities. Sample validation covers the sampled rows and
  their referenced keys. It does not certify every source row in the archive.

The committed [schema manifest](../outputs/schema_manifest.json) describes the
official 2026 Q1 download. No holdings, return records or downloaded ZIPs are
tracked in Git. Each sample command keeps only a small number of data rows in
memory, though foreign key checks can scan large parent tables.
