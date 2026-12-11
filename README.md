# Sharkonomics

**Where should a finance graduate live?** A website that ranks US counties by finance pay, median gross rent and
unemployment, plus optional job-market size and weather, weighted by what the visitor says matters. Built for FINN 43203, Financial Data Analytics I.

## What is on the site

A "What matters most to you?" section with importance sliders and three presets (Balanced, Chase the Bag and Save on
Rent; the page opens on Balanced, nationwide), optional Market Size and Weather Fit sliders that start at 0, a target temperature
and month for Weather Fit, a ranking table with a state filter, a two-county comparison, two charts, "The Feeding
Grounds" county map colored by fit score, with a searchable state picker that frames one state at a time (the
nationwide map is made from data_clean/county_boundaries.geojson, which scripts/build_map_data.py builds from the U.S.
Census Bureau 2025 county cartographic boundary file at 1:20,000,000; a single state is drawn from the more detailed
data_clean/county_boundaries_5m.geojson, which scripts/build_map_data_5m.py builds from the 2025 file at 1:5,000,000),
a "What If?"
section that sets one county's results under the current choices beside a trial copy with its own weights, temperature
and month, and a "How This Works" section with the scoring rules and caveats.

## Data

| Factor | Source | Period |
|---|---|---|
| Finance pay (private Finance and Insurance, county of the job) | U.S. Bureau of Labor Statistics, QCEW annual averages | 2025 |
| Finance and Insurance jobs, the optional Market Size factor: existing jobs, not openings | BLS QCEW annual average employment, from the same file as pay | 2025 |
| Median gross rent (rent plus utilities) | U.S. Census Bureau, American Community Survey five-year estimates, table B25064 | 2020–2024 |
| Unemployment rate | BLS Local Area Unemployment Statistics, as published by the USDA Economic Research Service | 2023 |
| Temperature, the optional Weather Fit factor: countywide monthly mean | NOAA National Centers for Environmental Information, nClimDiv county data | 2016–2025, averaged by month |

County names and codes are from the U.S. Census Bureau 2025 county gazetteer.

**Weather Fit.** A county's score is the percent of counties whose 2016–2025 average for the chosen month is the same
distance from the visitor's target temperature or farther. NOAA numbers states its own way, so counties are matched with
NOAA's county crosswalk (3,096 counties) and, for 38 counties it omits, NOAA's documented county code rule; each of those
was checked against NOAA's county web page. 88 counties have no temperature (Puerto Rico, Connecticut's planning regions
and Lexington city, VA). The data file records the code and method used in `weather_noaa_code` and `weather_match`.

## Run it

The website reads only the data files in this repository, so no downloads, accounts or keys are needed:

- `data_clean/sharkonomics_counties.csv`: the county data (rent, pay, unemployment, jobs and temperature)
- `data_clean/states.csv`: the state list the two state pickers offer (postal code, name and Census state code)
- `data_clean/county_boundaries.geojson`: the county shapes for the nationwide map (Census 2025 boundary file at 1:20,000,000)
- `data_clean/county_boundaries_5m.geojson`: the closer county shapes used when one state is chosen (Census 2025 boundary file at 1:5,000,000)

It also loads the heading font `assets/sharkpixel.ttf`. With Python 3.14 (3.12 or later should also work):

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
| `data_raw/climdiv-tmpccy-v1.0.0-20261207_2026-12-11.txt` | NOAA county monthly average temperatures, saved unchanged (SHA-256 `69183a4493a51af39f9b977c21ac4fa550ecba38c9f8ac3d0ec37c2eab8958ca`) |
| `data_raw/NOAA_county-to-climdivs_2026-12-11.txt` | NOAA's county code crosswalk, saved unchanged |
| `data_raw/NOAA_county-readme_2026-12-11.txt` | NOAA's record layout and state codes, saved unchanged |
| `data_raw/manifest.csv` | A download log. The script needs the rows for the Census, BLS and NOAA files, with columns `file_name`, `url`, `pulled_at_utc`, `size_bytes` and `sha256`. |

Census file: https://www2.census.gov/programs-surveys/acs/summary_file/2024/table-based-SF/data/5YRData/acsdt5y2024-b25064.dat

SHA-256: `b36e6dc1fcef36b8b307d31b37517b64c80d8b9c70d48c9b1894242860f42eb0`

The columns the script uses come from these public files:

- BLS QCEW 2025: https://data.bls.gov/cew/data/files/2025/csv/2025_annual_by_industry.zip
- USDA ERS unemployment: https://ers.usda.gov/sites/default/files/_laserfiche/DataFiles/48747/Unemployment2023.xlsx
- Census 2025 county gazetteer: https://www2.census.gov/geo/docs/maps-data/data/gazetteer/2025_Gazetteer/2025_Gaz_counties_national.zip
- NOAA county temperatures, crosswalk and readme: https://www.ncei.noaa.gov/pub/data/cirs/climdiv/ (NOAA replaces the
  temperature file with a newer version each month, so a later download will not match the hash above)

The script that first joined the finance pay is not included.

## Files

- `app.py`: the website
- `scripts/design.py`: the look and layout (banner, depth rail, page styles and pixel artwork)
- `scripts/scoring.py`: the scoring rules; `python scripts/scoring.py` checks them
- `scripts/chart_data.py`: the numbers behind the charts
- `scripts/make_charts.py`: saves the chart pictures in `output/charts/` (also needs matplotlib)
- `scripts/build_site_data.py`: how the rent, job and temperature data were joined by county code (its input files are not in this repository)
- `scripts/build_state_list.py`, `scripts/build_map_data.py` and `scripts/build_map_data_5m.py`: how the state list and the two boundary files were made from the Census Bureau boundary files (their input files are not in this repository)
- `scripts/build_pixel_font.py`: how `assets/sharkpixel.ttf` was made (needs fontTools)
- `data_clean/sharkonomics_counties.csv`: one row per county, the county data the website reads
- `data_clean/states.csv`: one row per state, DC and Puerto Rico, for the state pickers
- `data_clean/county_boundaries.geojson`: one shape per county, drawn on the nationwide map
- `data_clean/county_boundaries_5m.geojson`: one shape per county, drawn when one state is chosen
- `assets/sharkpixel.ttf`: the pixel heading font
- `output/charts/`: the chart pictures and the numbers behind them
