"""Build the website's data file by joining Census median gross rent, BLS finance job counts and NOAA monthly
temperatures onto the county table.

Reads data_clean/capstone_county_table.csv (the spine, left unchanged; county codes and names, 2025 finance pay and
2023 unemployment), the 2020-2024 American Community Survey five-year file for table B25064, and the 2025 BLS QCEW
annual averages by industry, and NOAA's nClimDiv county average temperature file with its county crosswalk and county
readme, all as logged in data_raw/manifest.csv. Writes data_clean/sharkonomics_counties.csv with only the columns the
website needs, plus output/memo_ACS_B25064_2020_2024.md, output/memo_QCEW_finance_jobs_2025.md and
output/memo_NOAA_climdiv_tmpccy.md. Nothing is saved unless every check passes.

A Census special code (a large negative number) becomes a blank, never zero and never a rent.
BLS withholds employment and wages together (disclosure_code N) and writes zero in both; those become blanks.
A temperature month is saved only with a usable value in all ten years, 2016-2025; otherwise it is blank.
NOAA numbers states its own way. Counties are matched with NOAA's county-to-climdivs crosswalk; for the 38 counties
listed in VERIFIED_BY_CODE_RULE, which the crosswalk omits, with the county readme's rule (NOAA state code followed by
the Census county code). Each of the 38 was checked on 2026-12-11 against NOAA's Climate at a Glance page for that
county: the name equals the Census name and all ten July values equal the file's. No other county is matched.
The inputs are local project files, so this script documents the join; the website needs only its output.
"""
import csv
import hashlib
import io
import re
import sys
import zipfile
from pathlib import Path

import pandas as pd

import scoring

ROOT = Path(__file__).resolve().parent.parent
BASE = ROOT / 'data_clean' / 'capstone_county_table.csv'
RAW = ROOT / 'data_raw' / 'acsdt5y2024-b25064_2026-12-11.dat'
OUT = ROOT / 'data_clean' / 'sharkonomics_counties.csv'
MEMO = ROOT / 'output' / 'memo_ACS_B25064_2020_2024.md'
QCEW_ZIP = ROOT / 'data_raw' / '2025_annual_by_industry.zip'
QCEW_MEMBER = '2025.annual.by_industry/2025.annual 52 NAICS 52 Finance and insurance.csv'
JOBS_MEMO = ROOT / 'output' / 'memo_QCEW_finance_jobs_2025.md'
JOBS = 'finance_insurance_jobs_2025'
RENT = 'median_gross_rent_2020_2024'
NOAA = ROOT / 'data_raw' / 'climdiv-tmpccy-v1.0.0-20261207_2026-12-11.txt'
CROSSWALK = ROOT / 'data_raw' / 'NOAA_county-to-climdivs_2026-12-11.txt'
README = ROOT / 'data_raw' / 'NOAA_county-readme_2026-12-11.txt'
NOAA_MEMO = ROOT / 'output' / 'memo_NOAA_climdiv_tmpccy.md'
YEARS = range(2016, 2026)
SHORT_MONTHS = [month[:3] for month in scoring.MONTHS]
TEMPS = list(scoring.TEMP_COLUMNS)
STATE_NAMES = {'02': 'Alaska', '15': 'Hawaii', '22': 'Louisiana', '51': 'Virginia', '53': 'Washington'}
VERIFIED_BY_CODE_RULE = [
    '02013', '02016', '02020', '02050', '02060', '02063', '02066', '02068', '02070', '02090', '02100', '02105', '02110',
    '02122', '02130', '02150', '02158', '02164', '02170', '02180', '02185', '02188', '02195', '02198', '02220', '02230',
    '02240', '02275', '02282', '02290', '15001', '15003', '15005', '15007', '15009', '22087', '51735', '53029']
KEEP = ['GEOID', 'USPS', 'NAME', 'finance_pay_2025', 'finance_pay_status', JOBS, RENT, 'Unemployment_rate_2023',
        'weather_noaa_code', 'weather_match', *TEMPS]
COUNTY = '0500000US'          # summary level 050, followed by the five-character county code
NOT_COMPUTED = -666666666     # Census: not enough sample observations to compute the estimate
TOP_CODE, BOTTOM_CODE = 3501, 99
EXPECTED = {'rows out': 3222, 'matched': 3222, 'special codes': 7, 'rent 05007': '1277', 'rent 48113': '1565',
            'jobs matched': 3203, 'jobs usable': 2541, 'jobs suppressed': 662, 'jobs no row': 19,
            'jobs 05007': '3056', 'jobs 48113': '113300', 'jobs 48101': '17',
            'weather matched': 3134, 'weather by crosswalk': 3096, 'weather by code rule': 38, 'weather all months': 3134,
            'weather and three factors': 2474, 'july 05007': '79.45', 'july 48113': '85.92'}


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

# finance and insurance jobs: private (own_code 5) county (agglvl_code 74) rows of the QCEW sector file
qman = next(r for r in csv.DictReader(open(ROOT / 'data_raw' / 'manifest.csv', newline='')) if r['file_name'] == QCEW_ZIP.name)
if sha(QCEW_ZIP) != qman['sha256']:
    stop('the QCEW file does not match the hash in the manifest.')
with zipfile.ZipFile(QCEW_ZIP) as archive:
    sector = pd.read_csv(io.BytesIO(archive.read(QCEW_MEMBER)), dtype=str, keep_default_na=False)
qcew = sector[(sector.agglvl_code == '74') & (sector.own_code == '5')]
if not (qcew.area_fips.str.fullmatch(r'\d{5}').all() and qcew.area_fips.is_unique):
    stop('QCEW area_fips is not unique five-character text.')
if not set(qcew.disclosure_code) <= {'', 'N'}:
    stop('unfamiliar disclosure code.')
withheld = qcew.disclosure_code == 'N'
if (pd.to_numeric(qcew.annual_avg_emplvl[withheld]) != 0).any() or (pd.to_numeric(qcew.annual_avg_emplvl[~withheld]) <= 0).any():
    stop('withheld rows should hold zero employment and disclosed rows should not.')
job_side = joined[['GEOID', 'finance_pay_2025', 'finance_pay_status']].merge(
    qcew[['area_fips', 'disclosure_code', 'annual_avg_emplvl', 'avg_annual_pay']], left_on='GEOID', right_on='area_fips',
    how='left', validate='one_to_one', indicator=True)
job_matched = job_side._merge == 'both'
usable = job_matched & (job_side.disclosure_code == '')
suppressed = job_matched & (job_side.disclosure_code == 'N')
# the same rows must reproduce the pay already in the county table
if not ((pd.to_numeric(job_side.avg_annual_pay[usable]) == pd.to_numeric(job_side.finance_pay_2025[usable])).all()
        and (usable == (job_side.finance_pay_2025 != '')).all()
        and (suppressed == (job_side.finance_pay_status == 'suppressed')).all()):
    stop('the QCEW rows do not agree with the pay already in the county table.')
joined[JOBS] = job_side.annual_avg_emplvl.where(usable, '').values
unused = qcew[~qcew.area_fips.isin(base.GEOID)]

# temperatures: NOAA county monthly averages, one row per county and year, reduced to one 2016-2025 average per county
logged = {r['file_name']: r for r in csv.DictReader(open(ROOT / 'data_raw' / 'manifest.csv', newline=''))}
for source in (NOAA, CROSSWALK, README):
    if sha(source) != logged[source.name]['sha256']:
        stop(f'{source.name} does not match the hash in the manifest.')
lines = NOAA.read_text(encoding='ascii').splitlines()
if not all(re.fullmatch(r'\d{5}02\d{4}', line[:11]) for line in lines):
    stop('a NOAA row is not a county average-temperature row.')
climate = pd.DataFrame([[line[:5], int(line[7:11]), *(line[11 + 7 * i:18 + 7 * i] for i in range(12))] for line in lines],
                       columns=['noaa', 'year', *SHORT_MONTHS])
climate[SHORT_MONTHS] = climate[SHORT_MONTHS].astype(float)
if climate.duplicated(['noaa', 'year']).any():
    stop('a NOAA county has two rows for one year.')
recent = climate[climate.year.isin(YEARS)]
# NOAA writes -99.99 or -99.90 where a month has no value
tenths = (recent[SHORT_MONTHS] * 10).round().where(recent[SHORT_MONTHS] > -99)
counted = tenths.groupby(recent.noaa).count()
sums = tenths.groupby(recent.noaa).sum().where(counted == len(YEARS))  # ten tenths = the average in hundredths

pairs = [line.split() for line in CROSSWALK.read_text(encoding='ascii').splitlines() if re.match(r'^\d{5}\s+\d{5}\s+\d{4}', line)]
walk = pd.DataFrame(pairs, columns=['fips', 'noaa', 'division'])
if not (walk.fips.is_unique and walk.noaa.is_unique):
    stop('the NOAA crosswalk does not pair counties one-to-one.')
guide = README.read_text(encoding='ascii', errors='replace')
state_block = guide[guide.index('STATE CODE TABLE'):guide.index('FILE FORMAT:', guide.index('STATE CODE TABLE'))]
noaa_state = {name.strip(): code for code, name in re.findall(r'\b(\d{2}) ([A-Z][a-z]+(?: [A-Z][a-z]+)?)', state_block)}

listed = dict(zip(walk.fips, walk.noaa))
by_rule = {geoid: noaa_state[STATE_NAMES[geoid[:2]]] + geoid[2:] for geoid in VERIFIED_BY_CODE_RULE}
if set(by_rule) & set(listed):
    stop('a code-rule county is already in the crosswalk.')
codes, methods = [], []
for geoid in joined.GEOID:
    noaa, method = (listed[geoid], 'NOAA crosswalk') if geoid in listed else (by_rule.get(geoid), 'NOAA county code rule')
    if noaa not in sums.index:
        noaa, method = '', ''
    codes.append(noaa)
    methods.append(method)
joined['weather_noaa_code'], joined['weather_match'] = codes, methods
if not joined.weather_noaa_code[joined.weather_noaa_code != ''].is_unique:
    stop('two counties were matched to one NOAA code.')
for month, column in zip(SHORT_MONTHS, TEMPS):
    joined[column] = ['' if not code or pd.isna(sums.at[code, month]) else f'{sums.at[code, month] / 100:.2f}' for code in codes]
site = joined[KEEP]
outside = acs[~acs.fips.isin(base.GEOID)]
rent_of = lambda g: site.loc[site.GEOID == g, RENT].iat[0]
jobs_of = lambda g: site.loc[site.GEOID == g, JOBS].iat[0]
found = {'jobs matched': int(job_matched.sum()), 'jobs usable': int(usable.sum()), 'jobs suppressed': int(suppressed.sum()),
         'jobs no row': int((~job_matched).sum()), 'jobs 05007': jobs_of('05007'), 'jobs 48113': jobs_of('48113'),
         'jobs 48101': jobs_of('48101'), 'rows out': len(site), 'matched': int(matched.sum()), 'special codes': int((estimate == NOT_COMPUTED).sum()),
         'rent 05007': rent_of('05007'), 'rent 48113': rent_of('48113')}
has_weather = (site[TEMPS] != '').all(axis=1)
three = (site.finance_pay_2025 != '') & (site[RENT] != '') & (site.Unemployment_rate_2023 != '')
found.update({'weather matched': int((site.weather_noaa_code != '').sum()),
              'weather by crosswalk': int((site.weather_match == 'NOAA crosswalk').sum()),
              'weather by code rule': int((site.weather_match == 'NOAA county code rule').sum()),
              'weather all months': int(has_weather.sum()), 'weather and three factors': int((has_weather & three).sum()),
              'july 05007': site.loc[site.GEOID == '05007', TEMPS[6]].iat[0],
              'july 48113': site.loc[site.GEOID == '48113', TEMPS[6]].iat[0]})
differ = {k: (EXPECTED[k], found[k]) for k in EXPECTED if EXPECTED[k] != found[k]}
if differ:
    stop(f'expected and found differ {differ}.')

site.to_csv(OUT, index=False, encoding='utf-8')
saved = pd.read_csv(OUT, dtype=str, keep_default_na=False)
carried = [c for c in KEEP if c in base.columns]
if not (saved.equals(site.reset_index(drop=True)) and saved[carried].equals(base[carried]) and sha(BASE) == base_hash):
    OUT.unlink()
    stop('the saved file does not preserve the carried columns.')

has_pay, has_rent = saved.finance_pay_2025 != '', saved[RENT] != ''
has_rate = saved.Unemployment_rate_2023 != ''
has_jobs = saved[JOBS] != ''
jobs = pd.to_numeric(saved[JOBS][has_jobs])
rent = pd.to_numeric(saved[RENT][has_rent])
blank_names = '; '.join(f'{r.NAME}, {r.USPS} ({r.GEOID})' for r in saved[~has_rent].itertuples())
coverage = {'pay': int(has_pay.sum()), 'rent': int(has_rent.sum()), 'unemployment': int(has_rate.sum()),
            'all three': int((has_pay & has_rent & has_rate).sum()), 'jobs': int(has_jobs.sum()),
            'all four': int((has_pay & has_rent & has_rate & has_jobs).sum())}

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

examples = lambda names: '; '.join(list(names)[:3])
no_row = saved.NAME[~job_matched.values] + ', ' + saved.USPS[~job_matched.values]
jobs_memo = f"""# Data memo: QCEW 2025 Finance and Insurance jobs

## Source and pull date
BLS Quarterly Census of Employment and Wages, 2025 annual averages by industry, {qman['url']}
`data_raw/{QCEW_ZIP.name}`, pulled {qman['pulled_at_utc']}, SHA-256 `{qman['sha256']}`. File read from the ZIP:
`{QCEW_MEMBER}`. No new download.

## Rows and unit of observation
{len(sector):,} rows and {sector.shape[1]} columns. One row is one area and ownership type. The ten checks for this file
are in `output/checks_BLS_QCEW_2025_annual_NAICS52.md`.

## Period
Calendar year 2025. `annual_avg_emplvl` is the annual average of monthly employment levels: filled jobs, full or part
time, counted where the job is located. It is not job openings.

## Missing and duplicates
0 repeated county keys. Of {len(saved):,} counties, {found['jobs usable']:,} have a usable job count, {found['jobs suppressed']:,} are
withheld by BLS (`disclosure_code` N, written as zero in the file) and {found['jobs no row']} have no row. Both are blank.

## Caveats
- Jobs are counted by the employer's industry: non-finance roles at finance employers are in, finance roles at other
  employers are out. Private ownership only; the self-employed are not covered.
- A person with two jobs can be counted twice.
- It comes from the same BLS file as finance pay, so it is not an independent source.

## Cleaning
Withheld and absent values were saved as blanks. No value was filled in or capped.

## Combining
Rows kept before the join: `agglvl_code` 74 and `own_code` 5, {len(sector):,} to {len(qcew):,} rows.
Left join onto the county table (spine), one-to-one, `GEOID` to `area_fips`, text and unique on both sides.
Rows in: {len(base):,} and {len(qcew):,}. Rows out: {len(site):,}. Matched: {found['jobs matched']:,}.
Unmatched counties: {found['jobs no row']} ({examples(no_row)}).
Unmatched QCEW rows: {len(unused)} ({examples(unused.area_title)}).
In all {found['jobs usable']:,} disclosed counties, pay on the same row equals the pay already in the county table.

## Summarizing
`{JOBS}` (n = {len(jobs):,}, {len(saved) - len(jobs)} blank rows left out): minimum {jobs.min():,.0f}, median {jobs.median():,.0f},
mean {jobs.mean():,.2f}, maximum {jobs.max():,.0f} jobs. Counties with all four factors: {coverage['all four']:,} of {len(saved):,}.

## Visualizing
The saved website charts use Market Size weight 0, so they do not draw it. `scripts/make_charts.py --market-size 3`
saves local copies with it: `output/charts/sharkonomics_top10_marketsize3` and `sharkonomics_compare_marketsize3`.
"""
JOBS_MEMO.write_text(jobs_memo, encoding='utf-8')
# ---- temperature memo ----
named = saved.NAME + ', ' + saved.USPS
blank_weather = ~has_weather.values
blank_by_state = saved.USPS[blank_weather].value_counts()
unused_codes = sorted(set(sums.index) - set(saved.weather_noaa_code))
missing_codes = int((climate[SHORT_MONTHS] <= -99).sum().sum())
spread = lambda column: pd.to_numeric(saved[column][saved[column] != ''])
january, july = spread(TEMPS[0]), spread(TEMPS[6])
noaa_man = logged[NOAA.name]
other_blank = '; '.join(named[blank_weather & ~saved.USPS.isin(['PR', 'CT']).values])
noaa_memo = f"""# Data memo: NOAA nClimDiv county average temperature

## Source and pull date
NOAA National Centers for Environmental Information, {noaa_man['url']}
`data_raw/{NOAA.name}`, pulled {noaa_man['pulled_at_utc']} (UTC), {int(noaa_man['size_bytes']):,} bytes, SHA-256 `{noaa_man['sha256']}`.
With it: `{CROSSWALK.name}` (county crosswalk, {len(walk):,} rows) and `{README.name}` (record layout and state codes).

## Rows and unit of observation
{len(climate):,} fixed-width rows. One row is one county in one year with 12 monthly average temperatures, deg F.
Codes are NOAA's state number plus the county number, text. {climate.noaa.nunique():,} county codes.

## Period
{climate.year.min()} to {climate.year.max()}. Used: {YEARS.start} to {YEARS.stop - 1}.

## Missing and duplicates
{missing_codes:,} cells hold a missing code (-99.90, months not yet observed); none in {YEARS.start}-{YEARS.stop - 1}. No duplicate county-year keys.

## Caveats
- A value is a countywide area-weighted monthly mean, not a daytime high or a town's temperature.
- A ten-year average is not NOAA's official 30-year normal. NOAA can revise the latest two years.
- No Puerto Rico. Connecticut is reported by its former counties, not the planning regions this table uses.

## Cleaning
A month's average was saved only with all ten yearly values, rounded to two decimals (exact for ten tenths).

## Combining
{len(recent):,} county-year rows ({YEARS.start}-{YEARS.stop - 1}) aggregated to {len(sums):,} rows, one per county.
Left join onto the county table (spine), one-to-one: `GEOID` to the NOAA code through the crosswalk, or the county code
rule for {found['weather by code rule']} verified counties (record: `output/noaa_county_matches_by_code_rule.csv`). Text and unique on both sides.
Rows in: {len(base):,} and {len(sums):,}. Rows out: {len(site):,}. Matched: {found['weather matched']:,} ({found['weather by crosswalk']:,} crosswalk, {found['weather by code rule']} code rule).
Unmatched counties: {int(blank_weather.sum())} ({', '.join(f'{n} {s}' for s, n in blank_by_state.items())}); outside Puerto Rico and Connecticut: {other_blank}.
Examples: {examples(named[blank_weather])}.
Unused NOAA codes: {len(unused_codes)}, Connecticut's former counties ({examples(unused_codes)}).
Spot checks, July: Benton County, AR {found['july 05007']}; Dallas County, TX {found['july 48113']}.

## Summarizing
`{TEMPS[0]}` (n = {len(january):,}, {len(saved) - len(january)} blank rows left out): minimum {january.min():.2f}, median {january.median():.2f}, mean {january.mean():.2f}, maximum {january.max():.2f}.
`{TEMPS[6]}` (n = {len(july):,}, {len(saved) - len(july)} blank rows left out): minimum {july.min():.2f}, median {july.median():.2f}, mean {july.mean():.2f}, maximum {july.max():.2f}.
Counties with all twelve months: {found['weather all months']:,}. With pay, rent, unemployment and temperature: {found['weather and three factors']:,}.

## Visualizing
The saved website charts use Weather Fit weight 0. `scripts/make_charts.py --weather 3 --target 65 --month 7` saves local
copies with it: `output/charts/sharkonomics_top10_weather3_65F_07` and `sharkonomics_compare_weather3_65F_07`.
"""
NOAA_MEMO.write_text(noaa_memo, encoding='utf-8')
print(f'noaa rows {len(climate):,} -> 2016-2025 {len(recent):,} -> one per county {len(sums):,} | crosswalk {len(walk):,} | rows in {len(base):,} '
      f'| rows out {len(site):,} | matched {found["weather matched"]:,} ({found["weather by crosswalk"]:,} + {found["weather by code rule"]}) '
      f'| unmatched counties {int(blank_weather.sum())} ({examples(named[blank_weather])}) | unused noaa {len(unused_codes)} ({examples(unused_codes)})')
print('all twelve months', found['weather all months'], '| with the three core factors', found['weather and three factors'],
      '| July 05007', found['july 05007'], '48113', found['july 48113'])

print(f'qcew rows {len(sector):,} -> private county rows {len(qcew):,} | matched {found["jobs matched"]:,} | counties without a row '
      f'{found["jobs no row"]} ({examples(no_row)}) | qcew rows unused {len(unused)} ({examples(unused.area_title)})')
print('jobs usable', found['jobs usable'], '| suppressed', found['jobs suppressed'], '| n', len(jobs), 'min', jobs.min(), 'median', jobs.median(),
      'mean', round(jobs.mean(), 2), 'max', jobs.max())
for g in ('05007', '48113', '48101'):
    print('jobs', g, '| source', qcew.loc[qcew.area_fips == g, 'annual_avg_emplvl'].iat[0], '| saved', jobs_of(g))

print(f'census rows {len(raw):,} -> county rows {len(acs):,} | rows out {len(site):,} | matched {found["matched"]:,} | '
      f'unmatched counties {int((~matched).sum())} | unmatched census {len(outside)}')
print('special codes blanked', found['special codes'], '|', blank_names)
print('coverage', coverage, '| rent n', len(rent), 'min', rent.min(), 'median', rent.median(), 'mean', round(rent.mean(), 2), 'max', rent.max())
for g in ('05007', '48113'):
    print('spot', g, '| source', acs.loc[acs.fips == g, 'B25064_E001'].iat[0], '| saved', rent_of(g))
print('columns', list(saved.columns), '| capstone table unchanged', sha(BASE) == base_hash)
