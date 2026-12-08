# Data: GBD COPD extract (you download this yourself)

The tool needs one file, `data/gbd_copd_v1.csv`. It is **not** in this repository. IHME
makes its data free for non-commercial use, under an agreement you accept when you register,
and that agreement restricts passing the data to others. So each participant downloads their
own copy. Treat it as the first real-world step of the work: finding, understanding licensing and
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
| Cause | Chronic obstructive pulmonary disease (you will find it under non-communicable diseases/chronic respiratory diseases)|
| Location | Australia, Canada, Denmark, England, France, Germany, Ireland, Italy, Japan, Netherlands, Northern Ireland, Norway, Scotland, Spain, Sweden, United Kingdom, United States of America, Wales (18) |
| Age | All ages; Age-standardized |
| Sex | Both |
| Year | 1990 to 2023 (every year) |
| GBD round | GBD 2023 |

The Tool's screens change from time to time, so your menus may differ a little from this
list. Match the values, not the layout. Download the result as **CSV**. The Tool may
prepare it and send a link by email, as a zip file.

## 3. Save and check the file

1. Unzip the downloaded file and rename the CSV file to
   `gbd_copd_v1.csv`. Keep it somewhere you can easily find it,
   such as your Downloads folder. You will move it into the
   appropriate project folders later during the workshop setup.

2. Check that the file contains **5,508 data rows** (plus one
   header row, giving 5,509 rows in total).

   You can check this in several ways:

   - **Microsoft Excel:** Open the CSV file and scroll to
     the bottom. The last populated row should be 5,509.

   - **Notepad++:** Open the CSV file and scroll to the
     bottom. The last populated line should be 5,509.

   - **Windows (PowerShell):** Right-click inside the folder
     containing the CSV file and select "Open in Terminal".
     Make sure the terminal is running PowerShell.
     Type `(Import-Csv gbd_copd_v1.csv).Count` and press
     Enter. The expected result is 5508.

   - **macOS (Terminal):** Open Terminal in the folder
     containing the CSV file. Type
     `awk 'END {print NR}' gbd_copd_v1.csv` and press
     Enter. The expected result is 5509.

   You only need to use one of these methods. PowerShell
   counts data rows only, whereas the other methods also
   count the header row.

If the number of rows is different, check your selections in
the GBD Results Tool against the table above.

Do not edit or resave the CSV file in Excel or a text editor.
Keep the original downloaded data unchanged.

Further checks will be performed during the application setup.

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
