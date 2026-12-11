"""Make the closer county shapes The Feeding Grounds draws when a single state is chosen.

    python scripts/build_map_data_5m.py

Reads (never changes) data_raw/Census_cb_2025_county_5m_2026-12-11.zip, the U.S. Census Bureau 2025 cartographic
boundary file for counties at 1:5,000,000, after checking it against data_raw/manifest.csv. Writes
data_clean/county_boundaries_5m.geojson (one shape per county in data_clean/sharkonomics_counties.csv, key GEOID) and a
data memo in output/.

The file's own metadata says it "should not be displayed at scales larger than 1:5,000,000". Positions are made the
same way as in scripts/build_map_data.py (the same equal-area projections and the same placement of Alaska, Hawaii and
Puerto Rico), but from this file's own outline, and the file records the ground size of one map unit so that the site
can keep every view within that limit. The nationwide map keeps using the 1:20,000,000 shapes.
"""
import csv
import hashlib
import json
import zipfile
from pathlib import Path

import pandas as pd

from build_map_data import (EARTH_RADIUS_KM, HAWAII_WEST_LIMIT, INSET_SCALE, ROOT, TABLE, albers, extent, geometry,
                            read_dbf, read_polygons)

RAW = ROOT / 'data_raw' / 'Census_cb_2025_county_5m_2026-12-11.zip'
OUT = ROOT / 'data_clean' / 'county_boundaries_5m.geojson'
MEMO = ROOT / 'output' / 'memo_Census_cb_2025_county_5m.md'


def main() -> None:
    entry = next(r for r in csv.DictReader(open(ROOT / 'data_raw' / 'manifest.csv', encoding='utf-8'))
                 if r['file_name'] == RAW.name)
    digest = hashlib.sha256(RAW.read_bytes()).hexdigest()
    if digest != entry['sha256']:
        raise SystemExit(f'{RAW.name} does not match its manifest hash')

    with zipfile.ZipFile(RAW) as archive:
        member = {Path(n).suffix: n for n in archive.namelist() if not n.endswith('.xml')}
        fields, attributes = read_dbf(archive.read(member['.dbf']))
        shapes = read_polygons(archive.read(member['.shp']))
    if len(shapes) != len(attributes):
        raise ValueError('shape and attribute counts differ')

    table = pd.read_csv(TABLE, dtype=str, keep_default_na=False)
    if not (attributes.GEOID.str.fullmatch(r'\d{5}').all() and attributes.GEOID.is_unique and table.GEOID.is_unique):
        raise ValueError('GEOID must be unique five-character text on both sides')
    only_table = sorted(set(table.GEOID) - set(attributes.GEOID))
    only_file = sorted(set(attributes.GEOID) - set(table.GEOID))
    if only_table:
        raise SystemExit(f'counties without a shape: {only_table[:3]}')
    print(f'join on GEOID: county table {len(table):,} rows, boundary file {len(attributes):,} rows, matched '
          f'{len(set(table.GEOID) & set(attributes.GEOID)):,}, table without a shape {len(only_table)}, '
          f'shapes without a county {len(only_file)} ({", ".join(sorted(set(attributes.STUSPS[attributes.GEOID.isin(only_file)])))})')

    # regions are projected separately, then placed: lower 48 first, insets under its southwest and southeast
    state = dict(zip(attributes.GEOID, attributes.STUSPS))
    raw = {g: s for g, s in zip(attributes.GEOID, shapes) if g in set(table.GEOID)}
    region = {g: state[g] if state[g] in ('AK', 'HI', 'PR') else 'lower48' for g in raw}
    dropped = 0
    for g in (g for g in raw if region[g] == 'AK'):  # the western Aleutians cross the date line
        raw[g] = [[(x - 360 if x > 0 else x, y) for x, y in ring] for ring in raw[g]]
    for g in (g for g in raw if region[g] == 'HI'):
        kept = [ring for ring in raw[g] if min(x for x, _ in ring) > HAWAII_WEST_LIMIT]
        dropped += len(raw[g]) - len(kept)
        raw[g] = kept
    projections = {'lower48': albers(29.5, 45.5, -96), 'AK': albers(55, 65, -154), 'HI': albers(8, 18, -157),
                   'PR': albers(8, 18, -66.4)}
    flat = {g: [[projections[region[g]](p) for p in ring] for ring in rings] for g, rings in raw.items()}

    box = {name: extent([flat[g] for g in flat if region[g] == name]) for name in projections}
    left, bottom, right, top = box['lower48']
    unit = 1000 / (right - left)  # the lower 48 is 1000 map units wide
    height = (top - bottom) * unit

    def placer(name: str, scale: float, x: float, y: float):
        x0, y0 = box[name][:2]
        return lambda p: (x + (p[0] - x0) * unit * scale, y + (p[1] - y0) * unit * scale)

    km_per_unit = EARTH_RADIUS_KM / unit
    alaska_width = (box['AK'][2] - box['AK'][0]) * unit * INSET_SCALE['AK']
    place = {'lower48': placer('lower48', 1, 0, 0),
             'AK': placer('AK', INSET_SCALE['AK'], 0, -0.14 * height),
             'HI': placer('HI', 1, alaska_width + 20, -0.14 * height),
             'PR': placer('PR', 1, 880, -0.04 * height)}

    features = []
    for g in table.GEOID:
        rings = []
        for ring in flat[g]:
            points = []
            for p in ring:
                q = [round(v, 2) for v in place[region[g]](p)]
                if not points or q != points[-1]:
                    points.append(q)
            if len(points) >= 4:
                rings.append(points)
        if not rings:
            raise ValueError(f'{g} lost all its rings when rounding')
        features.append({'type': 'Feature', 'GEOID': g, 'geometry': geometry(rings)})
    OUT.write_text(json.dumps({'type': 'FeatureCollection', 'km_per_map_unit': round(km_per_unit, 6),
                               'inset_scale': INSET_SCALE, 'features': features}, separators=(',', ':')),
                   encoding='utf-8', newline='\n')

    vertices = sum(len(ring) for rings in raw.values() for ring in rings)
    numbers = {n: pd.to_numeric(attributes[n]) for n, kind, _ in fields if kind == 'N'}
    columns = '\n'.join(f"| {n} | {'whole number' if kind == 'N' else 'text'} | {attributes[n].iloc[0]} |"
                        for n, kind, _ in fields)
    blanks = '; '.join(f'{n} {int((attributes[n] == "").sum())}' for n, _, _ in fields)
    stats = '\n'.join(f'| {n} | {v.min():,.0f} | {v.median():,.0f} | {v.mean():,.0f} | {v.max():,.0f} |'
                      for n, v in numbers.items())
    counts = '\n'.join(f'- {n}: ' + ', '.join(f'{k} {c}' for k, c in attributes[n].value_counts().items())
                       for n, _, _ in fields if attributes[n].nunique() < 60 and n not in numbers)
    extra_states = ', '.join(sorted(set(attributes.STUSPS[attributes.GEOID.isin(only_file)])))
    MEMO.write_text(f"""# Data memo: {RAW.name}

## Source and pull date
U.S. Census Bureau 2025 cartographic boundary file, counties and equivalents, 1:5,000,000. {entry['url']}
Pulled {entry['pulled_at_utc']}; {int(entry['size_bytes']):,} bytes; SHA-256 {digest} (matches the manifest).
Use terms in the file's own metadata (cb_2025_us_county_5m.shp.iso.xml): "The intended display scale for this file is
1:5,000,000. This file should not be displayed at scales larger than 1:5,000,000." Free to use in a product or
publication with acknowledgement of the Census Bureau; for visual display at small scales only, not for area or
perimeter calculation, geocoding or precise geographic relationships.

## Rows and unit of observation
{len(attributes):,} rows and {len(fields)} attribute columns. One row is one county or county equivalent, with its
polygon. Key GEOID: five-character text, unique, leading zeros kept. Wide: one row per county.

| Column | Type | Example |
|---|---|---|
{columns}

## Period
One snapshot: boundaries as of January 1, 2025. No date columns.

## Missing and duplicates
Blank values by column: {blanks}. Exact duplicate rows {int(attributes.duplicated().sum())}; duplicate GEOID
{int(attributes.GEOID.duplicated().sum())}.

| Numeric column | Minimum | Median | Mean | Maximum |
|---|---|---|---|---|
{stats}

Counts for text columns with fewer than 60 distinct values:
{counts}

## Caveats
Shapes are simplified ({vertices:,} vertices for the {len(table):,} counties used). Hawaiian rings west of longitude
{HAWAII_WEST_LIMIT} left out to keep the inset readable: {dropped}. Census says not to display this file larger than
1:5,000,000. The site draws it at 1:5,250,000 at most (the same 5% margin the 1:20,000,000 file gets, for the
projection's stretch), assuming 96 CSS pixels per inch. One map unit is {km_per_unit:.4f} km. The file also holds
{len(only_file)} counties of {extra_states}, which the site's data does not cover; they are not drawn.

## Cleaning
No values changed. Coordinates are projected to flat map units (Albers equal-area), rounded to 0.01 unit, with Alaska,
Hawaii and Puerto Rico moved into insets and Alaska shrunk, the same way as for the 1:20,000,000 file.

## Combining
Join to data_clean/sharkonomics_counties.csv on GEOID (text on both sides, unique on both), county table as the spine:
{len(table):,} rows in from the table, {len(attributes):,} from the file, {len(features):,} out, {len(features):,}
matched, unmatched 0 from the table and {len(only_file)} from the file ({extra_states} counties, left out).

## Summarizing
No summary table is made from this file; it only supplies shapes.

## Visualizing
The Feeding Grounds map on the site draws these shapes when one state is chosen: one mark per county in that state,
gray and labeled "Not ranked" when it has no fit score, never zero. The nationwide map uses the 1:20,000,000 shapes.
""", encoding='utf-8')
    print(f'wrote {OUT.relative_to(ROOT)}: {len(features):,} shapes, {OUT.stat().st_size:,} bytes; '
          f'remote Hawaiian rings left out: {dropped}')
    print(f'wrote {MEMO.relative_to(ROOT)}')


if __name__ == '__main__':
    main()
