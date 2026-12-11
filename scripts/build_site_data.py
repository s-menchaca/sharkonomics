"""Build the website's data file by joining Census median gross rent onto the county table.

Reads data_clean/capstone_county_table.csv (the spine, left unchanged; county codes and names, 2025 finance pay and
2023 unemployment) and the 2020-2024 American Community Survey five-year file for table B25064, as logged in
data_raw/manifest.csv. Writes data_clean/sharkonomics_counties.csv with only the columns the website needs, plus
output/memo_ACS_B25064_2020_2024.md. Nothing is saved unless every check passes.

A Census special code (a large negative number) becomes a blank, never zero and never a rent.
The inputs are local project files, so this script documents the join; the website needs only its output.
"""
import csv
import hashlib
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
BASE = ROOT / 'data_clean' / 'capstone_county_table.csv'
RAW = ROOT / 'data_raw' / 'acsdt5y2024-b25064_2026-12-11.dat'
OUT = ROOT / 'data_clean' / 'sharkonomics_counties.csv'
MEMO = ROOT / 'output' / 'memo_ACS_B25064_2020_2024.md'
RENT = 'median_gross_rent_2020_2024'
KEEP = ['GEOID', 'USPS', 'NAME', 'finance_pay_2025', 'finance_pay_status', RENT, 'Unemployment_rate_2023']
COUNTY = '0500000US'          # summary level 050, followed by the five-character county code
NOT_COMPUTED = -666666666     # Census: not enough sample observations to compute the estimate
TOP_CODE, BOTTOM_CODE = 3501, 99
EXPECTED = {'rows out': 3222, 'matched': 3222, 'special codes': 7, 'rent 05007': '1277', 'rent 48113': '1565'}


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def stop(message: str):
    sys.exit(f'STOPPED: {message} Nothing saved.')


man = next(r for r in csv.DictReader(open(ROOT / 'data_raw' / 'manifest.csv', newline='')) if r['file_name'] == RAW.name)
if sha(RAW) != man['sha256']:
    stop('the Census file does not match the hash in the manifest.')
base_hash = sha(BASE)

# every value is read as text, so codes keep leading zeros and carried columns are written back unchanged
base = pd.read_csv(BASE, dtype=str, keep_default_na=False)
raw = pd.read_csv(RAW, sep='|', dtype=str, keep_default_na=False)
acs = raw[raw.GEO_ID.str.startswith(COUNTY)].copy()
acs['fips'] = acs.GEO_ID.str[len(COUNTY):]
for side, key in (('county table GEOID', base.GEOID), ('Census county code', acs.fips)):
    if not (key.str.fullmatch(r'\d{5}').all() and key.is_unique):
        stop(f'{side} is not unique five-character text.')

estimate = pd.to_numeric(acs.B25064_E001, errors='coerce')
if estimate.isna().any():
    stop('a county estimate is not a number.')
other = sorted(set(estimate[(estimate < 0) & (estimate != NOT_COMPUTED)]))
if other:
    stop(f'unfamiliar special codes {other}.')
capped = int(((estimate >= TOP_CODE) | estimate.between(0, BOTTOM_CODE)).sum())
if capped:
    stop(f'{capped} county estimates are top or bottom coded; a decision is needed.')
acs['rent'] = acs.B25064_E001.where(estimate > 0, '')

joined = base.merge(acs[['fips', 'rent']], left_on='GEOID', right_on='fips', how='left', validate='one_to_one',
                    indicator=True)
matched = joined._merge == 'both'
joined[RENT] = joined.rent.fillna('')
site = joined[KEEP]
outside = acs[~acs.fips.isin(base.GEOID)]
rent_of = lambda g: site.loc[site.GEOID == g, RENT].iat[0]
found = {'rows out': len(site), 'matched': int(matched.sum()), 'special codes': int((estimate == NOT_COMPUTED).sum()),
         'rent 05007': rent_of('05007'), 'rent 48113': rent_of('48113')}
differ = {k: (EXPECTED[k], found[k]) for k in EXPECTED if EXPECTED[k] != found[k]}
if differ:
    stop(f'expected and found differ {differ}.')

site.to_csv(OUT, index=False, encoding='utf-8')
saved = pd.read_csv(OUT, dtype=str, keep_default_na=False)
carried = [c for c in KEEP if c != RENT]
if not (saved.equals(site.reset_index(drop=True)) and saved[carried].equals(base[carried]) and sha(BASE) == base_hash):
    OUT.unlink()
    stop('the saved file does not preserve the carried columns.')

has_pay, has_rent = saved.finance_pay_2025 != '', saved[RENT] != ''
has_rate = saved.Unemployment_rate_2023 != ''
rent = pd.to_numeric(saved[RENT][has_rent])
blank_names = '; '.join(f'{r.NAME}, {r.USPS} ({r.GEOID})' for r in saved[~has_rent].itertuples())
coverage = {'pay': int(has_pay.sum()), 'rent': int(has_rent.sum()), 'unemployment': int(has_rate.sum()),
            'all three': int((has_pay & has_rent & has_rate).sum())}

memo = f"""# Data memo: ACS 2020-2024 median gross rent (table B25064)

## Source and pull date
U.S. Census Bureau, American Community Survey 2020-2024 five-year estimates, table-based summary file.
`data_raw/{RAW.name}`, from {man['url']}
Pulled {man['pulled_at_utc']} (UTC), {int(man['size_bytes']):,} bytes, SHA-256 `{man['sha256']}`.

## Rows and unit of observation
{len(raw):,} rows and {raw.shape[1] - 0} columns. One row is one geography at any level (nation, state, county, tract and so on).
The key `GEO_ID` is text and unique.

| Column | Type | Example |
|---|---|---|
| GEO_ID | text | {raw.GEO_ID.iat[0]} |
| B25064_E001 (median gross rent, dollars a month) | whole number | {raw.B25064_E001.iat[0]} |
| B25064_M001 (margin of error) | whole number | {raw.B25064_M001.iat[0]} |

## Period
One five-year period, 2020 to 2024. The file has no date column, so nothing is stored as a date.

## Missing and duplicates
No blank cells, no duplicate rows, no duplicate keys. Missing estimates are written as the special code {NOT_COMPUTED}:
{int((raw.B25064_E001 == str(NOT_COMPUTED)).sum()):,} of all rows and {found['special codes']} of {len(acs):,} county rows.
The margin-of-error column also uses -222222222 and -333333333.

## Cleaning
County special codes became blanks: {blank_names}.
No county estimate was top coded ({TOP_CODE}) or bottom coded ({BOTTOM_CODE}).

## Caveats
- Gross rent is contract rent plus utilities and fuels paid by the renter. It describes current renters over five
  years, not today's asking rents.
- It is a survey estimate. The margin of error is larger in small counties and is not used by the website.
- County rents (column `{RENT}`, n = {len(rent):,}, {len(saved) - len(rent)} blank rows left out): minimum
  {rent.min():,.0f}, median {rent.median():,.0f}, mean {rent.mean():,.2f}, maximum {rent.max():,.0f} dollars a month.

## Combining
Left join onto the county table (spine), one-to-one, `GEOID` to the five characters of `GEO_ID` after `{COUNTY}`,
text and unique on both sides. Census rows before and after keeping summary level 050: {len(raw):,} and {len(acs):,}.
Rows in: {len(base):,} and {len(acs):,}. Rows out: {len(site):,}. Matched: {found['matched']:,}.
Unmatched counties: {int((~matched).sum())}. Unmatched Census county rows: {len(outside)}.
Saved as `data_clean/{OUT.name}` with {len(KEEP)} columns: {', '.join(KEEP)}.
Counties with a value: pay {coverage['pay']:,}, rent {coverage['rent']:,}, unemployment {coverage['unemployment']:,},
all three {coverage['all three']:,} of {len(saved):,}.
Spot checks: Benton County, AR (05007) {found['rent 05007']} and Dallas County, TX (48113) {found['rent 48113']}, the same as the raw file.

## Summarizing
No summary table.

## Visualizing
Both charts are drawn from `data_clean/{OUT.name}`, scored by `scripts/scoring.py`.
To reproduce: `.venv\\Scripts\\python.exe scripts\\make_charts.py`.
Settings: Chase the Bag (pay 5, rent 2, unemployment 1), nationwide, comparing Benton County, AR (05007) with
Dallas County, TX (48113). Both value axes run from 0 to 112; the space past 100 holds the labels.

- `output/charts/sharkonomics_top10.png` and `.csv`: 30 marks (10 counties, 3 segments each).
- `output/charts/sharkonomics_compare.png` and `.csv`: 6 marks (2 counties, 3 factor scores before weighting).
"""
MEMO.write_text(memo, encoding='utf-8')

print(f'census rows {len(raw):,} -> county rows {len(acs):,} | rows out {len(site):,} | matched {found["matched"]:,} | '
      f'unmatched counties {int((~matched).sum())} | unmatched census {len(outside)}')
print('special codes blanked', found['special codes'], '|', blank_names)
print('coverage', coverage, '| rent n', len(rent), 'min', rent.min(), 'median', rent.median(), 'mean', round(rent.mean(), 2), 'max', rent.max())
for g in ('05007', '48113'):
    print('spot', g, '| source', acs.loc[acs.fips == g, 'B25064_E001'].iat[0], '| saved', rent_of(g))
print('columns', list(saved.columns), '| capstone table unchanged', sha(BASE) == base_hash)
