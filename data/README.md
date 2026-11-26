# Data: GBD COPD extract (you download this yourself)

The tool needs one file, `data/gbd_copd_v1.csv`. It is **not** in this repository. IHME
makes its data free for non-commercial use, under an agreement you accept when you register,
and that agreement restricts passing the data to others. So each participant downloads their
own copy. Treat it as the first real-world step of the work: finding, licensing and
checking data is rarely trivial.

Allow time for this before the workshop. Registration and the download can take a while.

## 1. Register and read the terms

1. Go to the GBD Results Tool: https://vizhub.healthdata.org/gbd-results/
2. Register for a free account when asked, and read IHME's Free-of-Charge Non-commercial
   User Agreement before you accept it: https://healthdata.org/node/9373
   The terms of use are summarised at https://www.healthdata.org/node/822
3. The free agreement is for non-commercial users. If you work for a commercial or
   for-profit organisation, ask IHME about a licence before you continue.
4. Do not commit the data file to Git or share it with others. `.gitignore` already stops
   Git picking it up.

## 2. Make exactly these selections

| Field | Select |
|---|---|
| GBD estimate | Cause of death or injury (the Tool may call this "Cause") |
| Measure | Deaths; DALYs (Disability-Adjusted Life Years); Prevalence |
| Metric | Number; Rate |
| Cause | Chronic obstructive pulmonary disease |
| Location | Australia, Canada, Denmark, England, France, Germany, Ireland, Italy, Japan, Netherlands, Northern Ireland, Norway, Scotland, Spain, Sweden, United Kingdom, United States of America, Wales (18) |
| Age | All ages; Age-standardized |
| Sex | Both |
| Year | 1990 to 2023 (every year) |
| GBD round | GBD 2023 |

The Tool's screens change from time to time, so your menus may differ a little from this
list. Match the values, not the layout. Download the result as **CSV**. The Tool may
prepare it and send a link by email, as a zip file.

## 3. Save and check the file

1. Unzip the download. Rename the CSV to `gbd_copd_v1.csv` and put it in this `data` folder.
2. Check the row count. It must be **5,508** data rows (plus one header row).

   Windows (PowerShell):

   ```powershell
   (Import-Csv data\gbd_copd_v1.csv).Count
   ```

   macOS (Terminal, untested by the author):

   ```bash
   python3 -c "import csv; print(sum(1 for _ in csv.DictReader(open('data/gbd_copd_v1.csv', encoding='utf-8-sig'))))"
   ```

3. Run the data test. It checks that the real file loads and has the expected 5,508 rows:

   ```powershell
   pytest tests/test_data.py
   ```

If the count or the test is wrong, a selection above is probably different. Go back to the Tool and compare.
Do not edit the file by hand. The file's checksum may differ from the author's copy because
of line endings or a fresh download, so rely on the row count and the test.

## What the file contains

Things to note:

- **Rates are per 100,000 population.** The file does not state this. It was confirmed by
  the project owner on 2026-11-06.
- **There are no "Age-standardized Number" rows.** GBD only age-standardises rates, so there
  are 3 age/metric combinations per measure, location and year.
- **The United Kingdom and its four nations are all included.** Do not add locations
  together, or the UK is counted twice.
- `val` is the estimate. `lower` and `upper` are the 95% uncertainty interval.
- **In the app**, `briefing/data.py` renames the DALYs measure to `DALYs`. The CSV itself
  keeps the full label.

`gbd_copd_v1.json` (included) describes the file for the app: its source, GBD round,
version and citation, and `"synthetic": false`. If it were missing or not `false`, the app
would show a synthetic-data warning.

## Citation and attribution

As given in `citation.txt`, supplied with the download:

> Global Burden of Disease Collaborative Network. Global Burden of Disease Study 2023
> (GBD 2023) Results. Seattle, United States: Institute for Health Metrics and Evaluation
> (IHME), 2024. Available from https://vizhub.healthdata.org/gbd-results/.

IHME's agreement asks for a source identifier when a publication includes IHME data:
"Source: Institute for Health Metrics and Evaluation. Used with permission. All rights
reserved." Check the current wording in the agreement before you publish anything.
