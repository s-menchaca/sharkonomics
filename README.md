# Sharkonomics

**Where should a finance graduate live?** A website that ranks US counties by finance pay, median gross rent and
unemployment, weighted by what the visitor says matters. Built for FINN 43203, Financial Data Analytics I.

## What is on the site

Importance sliders with two presets, an optional Market Size slider that starts at 0, a ranking table with a state filter, a two-county comparison, two charts, and a
"How This Works" section with the scoring rules and caveats.

## Data

| Factor | Source | Period |
|---|---|---|
| Finance pay (private Finance and Insurance, county of the job) | U.S. Bureau of Labor Statistics, QCEW annual averages | 2025 |
| Finance and Insurance jobs, the optional Market Size factor: existing jobs, not openings | BLS QCEW annual average employment, from the same file as pay | 2025 |
| Median gross rent (rent plus utilities) | U.S. Census Bureau, American Community Survey five-year estimates, table B25064 | 2020–2024 |
| Unemployment rate | BLS Local Area Unemployment Statistics, as published by the USDA Economic Research Service | 2023 |

County names and codes are from the U.S. Census Bureau 2025 county gazetteer.

## Run it

The website reads only `data_clean/sharkonomics_counties.csv`, which is included. No downloads, accounts or keys are
needed. With Python 3.14 (3.12 or later should also work):

    pip install -r requirements.txt
    streamlit run app.py

## Rebuild the data (optional)

You do not need this to run the website. The data file **cannot** be rebuilt from this repository alone, because
`scripts/build_site_data.py` reads these local files, which are not included:

| Local file | What it is |
|---|---|
| `data_clean/capstone_county_table.csv` | A course county table with 2025 QCEW finance pay already joined. The script uses its columns `GEOID`, `USPS`, `NAME`, `finance_pay_2025`, `finance_pay_status` and `Unemployment_rate_2023`. |
| `data_raw/acsdt5y2024-b25064_2026-12-11.dat` | The Census table B25064 file, downloaded unchanged from the link below |
| `data_raw/2025_annual_by_industry.zip` | The BLS QCEW 2025 annual file, downloaded unchanged from the link below; the script reads the job counts from it |
| `data_raw/manifest.csv` | A download log. The script needs the rows for the Census and BLS files, with columns `file_name`, `url`, `pulled_at_utc`, `size_bytes` and `sha256`. |

Census file: https://www2.census.gov/programs-surveys/acs/summary_file/2024/table-based-SF/data/5YRData/acsdt5y2024-b25064.dat

SHA-256: `b36e6dc1fcef36b8b307d31b37517b64c80d8b9c70d48c9b1894242860f42eb0`

The columns the script uses come from these public files:

- BLS QCEW 2025: https://data.bls.gov/cew/data/files/2025/csv/2025_annual_by_industry.zip
- USDA ERS unemployment: https://ers.usda.gov/sites/default/files/_laserfiche/DataFiles/48747/Unemployment2023.xlsx
- Census 2025 county gazetteer: https://www2.census.gov/geo/docs/maps-data/data/gazetteer/2025_Gazetteer/2025_Gaz_counties_national.zip

The script that first joined the finance pay is not included.

## Files

- `app.py`: the website
- `scripts/scoring.py`: the scoring rules; `python scripts/scoring.py` checks them
- `scripts/chart_data.py`: the numbers behind the charts
- `scripts/make_charts.py`: saves the chart pictures in `output/charts/` (also needs matplotlib)
- `scripts/build_site_data.py`: how the rent and job data were joined by county code (its input files are not in this repository)
- `data_clean/sharkonomics_counties.csv`: one row per county, the only data the website reads
