"""List the states the site offers in its state pickers: postal code, full name and Census state code.

    python scripts/build_state_list.py

Reads (never changes) data_raw/Census_cb_2025_county_20m_2026-12-10.zip, the county boundary file the map uses, after
checking it against data_raw/manifest.csv. Its attribute table gives STUSPS (postal code), STATE_NAME and STATEFP for
every county. Writes data_clean/states.csv, one row per state, and checks that these are exactly the postal codes in
data_clean/sharkonomics_counties.csv, so the picker offers every state the data has and none it lacks.
"""
import csv
import hashlib
import zipfile
from pathlib import Path

import pandas as pd

from build_map_data import RAW, ROOT, TABLE, read_dbf

OUT = ROOT / 'data_clean' / 'states.csv'


def main() -> None:
    entry = next(r for r in csv.DictReader(open(ROOT / 'data_raw' / 'manifest.csv', encoding='utf-8'))
                 if r['file_name'] == RAW.name)
    if hashlib.sha256(RAW.read_bytes()).hexdigest() != entry['sha256']:
        raise SystemExit(f'{RAW.name} does not match its manifest hash')
    _, counties = read_dbf(zipfile.ZipFile(RAW).read('cb_2025_us_county_20m.dbf'))
    states = (counties[['STUSPS', 'STATE_NAME', 'STATEFP']].drop_duplicates().sort_values('STATE_NAME')
              .rename(columns={'STUSPS': 'USPS'}))
    if states.USPS.duplicated().any() or states.STATE_NAME.duplicated().any():
        raise SystemExit('a postal code or a state name appears twice')
    ours = set(pd.read_csv(TABLE, dtype=str, usecols=['USPS']).USPS)
    if set(states.USPS) != ours:
        raise SystemExit(f'the boundary file and the county table disagree: {sorted(set(states.USPS) ^ ours)}')
    states.to_csv(OUT, index=False, encoding='utf-8')
    print(f'{len(states)} states, DC and Puerto Rico written to {OUT.relative_to(ROOT)}')


if __name__ == '__main__':
    main()
