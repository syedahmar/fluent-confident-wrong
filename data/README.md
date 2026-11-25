# Data: GBD COPD extract

## File

| | |
|---|---|
| File | `gbd_copd_v1.csv` (renamed from the IHME default `gbd-results.csv`; contents unchanged) |
| Size | 1,000,628 bytes, 5,508 data rows plus a header row (LF line endings, as committed in Git) |
| SHA-256 checksum | `256fe87de2e3fb9c9b13b71c3fb2f1baf081441075dfec1d701f82c49364985e` (of the file as committed in Git, LF line endings) |
| Source | IHME GBD Results Tool, https://vizhub.healthdata.org/gbd-results/ |
| GBD round | GBD 2023 (from the citation supplied with the download) |
| Download date | ____________ (the file's timestamp is 2026-11-05; please confirm) |
| Downloaded by | ____________ |
| Results Tool permalink | ____________ (optional: the Tool's link to this exact query) |

`gbd_copd_v1.json` describes this file for the app: its source, version,
citation, and `"synthetic": false`. The app's footer shows these details. If
the flag is missing or not `false`, the app shows a synthetic-data warning.

The checksum lets you confirm the file hasn't changed. The size and checksum
above are for the file exactly as stored in Git, which uses LF line endings.

- Windows (PowerShell): `Get-FileHash data\gbd_copd_v1.csv` (PowerShell prints
  capitals; compare ignoring case).
- Linux or macOS: `sha256sum data/gbd_copd_v1.csv` (macOS: `shasum -a 256 data/gbd_copd_v1.csv`).

**Line endings.** If Git on Windows converts line endings when you clone
(`core.autocrlf=true`, the Git for Windows default), your copy will have CRLF
line endings. It is then 1,006,137 bytes (one extra byte for each of the
5,509 lines) and its checksum is
`C7B1CB2707ADFE0AC6DEAC7882F48F3177252678D77859C00E2D488DEB6EB4BB`. The numbers
in the data are identical; only the line endings differ. The app reads either
form. The checksum recorded in earlier versions of this file was the CRLF one.
The repository's `.gitattributes` marks this file as binary-like (`-text`) so
that new clones keep the LF form on every system, and the values above apply.

## Selections (as seen in the file)

| Field | Values |
|---|---|
| Measure | Deaths; DALYs (Disability-Adjusted Life Years); Prevalence |
| Metric | Number; Rate |
| Cause | Chronic obstructive pulmonary disease |
| Location | Australia, Canada, Denmark, England, France, Germany, Ireland, Italy, Japan, Netherlands, Northern Ireland, Norway, Scotland, Spain, Sweden, United Kingdom, United States of America, Wales (18) |
| Age | All ages; Age-standardized |
| Sex | Both |
| Year | 1990 to 2023 (every year) |
| Population group | All Population |

Things to note:

- **Rates are per 100,000 population.** The file doesn't state this. It was
  confirmed by the project owner on 2026-11-06.
- **There are no "Age-standardized Number" rows.** GBD only age-standardises
  rates, so there are 3 age/metric combinations per measure, location and year.
- **The United Kingdom and its four nations are all included.** Don't add
  locations together, or the UK is counted twice.
- `val` is the estimate. `lower` and `upper` are the 95% uncertainty interval.
- **In the app**, `briefing/data.py` renames the DALYs measure to `DALYs`. The
  CSV itself still has the full label.

## Citation

As given in `citation.txt`, supplied with the download:

> Global Burden of Disease Collaborative Network. Global Burden of Disease Study
> 2023 (GBD 2023) Results. Seattle, United States: Institute for Health Metrics
> and Evaluation (IHME), 2024. Available from https://vizhub.healthdata.org/gbd-results/.

IHME's terms of use for the Results Tool data: ____________ (please check and
note the licence, e.g. https://www.healthdata.org/data-tools-practices/data-practices/terms-and-conditions).
