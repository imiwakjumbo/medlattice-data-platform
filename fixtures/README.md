# Synthetic fixtures

Every file in this directory is **synthetic**. It is produced by `generate.py` from seeded
NumPy random draws and fixed base timestamps, so regenerating yields byte-identical files
(recorded in `MANIFEST.json`). No real patient, person or epidemiological information exists
in any fixture, and the values must not be read as clinical or population evidence.

| File | Rows | Purpose |
|---|---|---|
| `csv/fixture_clean.csv` | 100 | Clean import: 20 synthetic patients, 4 synthetic tests, mixed units |
| `csv/fixture_seeded_defects.csv` | 44 | Known defects covering DQ-001 … DQ-010 (oracle: `oracle/seeded_defects.oracle.json`) |
| `csv/fixture_held_out.csv` | 46 | Held-out oracle with a different seed and defect mix (`oracle/held_out.oracle.json`) |
| `csv/fixture_large.csv` | 10 000 | Performance gate input |
| `csv/fixture_bad_schema.csv` | 1 | Missing required columns and a duplicated header (preflight must fail) |
| `csv/fixture_empty.csv` | 0 | Header-only boundary case |
| `csv/fixture_injection.csv` | 4 | Spreadsheet-formula cells and a formula-leading header (security test input) |
| `json/fixture_report.json` | 8 | DiagnosticReport grouping with two synthetic patients |

Schema version for every fixture: `medlattice-lab/1.0`. Oracle files list the expected finding
per 1-based data row and are used only by tests — the validation engine never reads them.

Regenerate: `python3 fixtures/generate.py` (requires NumPy).
