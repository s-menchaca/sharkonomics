"""Make the county shapes The Feeding Grounds map draws.

    python scripts/build_map_data.py

Reads (never changes) data_raw/Census_cb_2025_county_20m_2026-12-10.zip, the U.S. Census Bureau 2025 cartographic
boundary file for counties at 1:20,000,000, after checking it against data_raw/manifest.csv. Writes
data_clean/county_boundaries.geojson (one shape per county, key GEOID) and a data memo in output/.

Census lets the file be used with acknowledgement, for visual display at small scales only, not for measuring area,
geocoding or precise geographic relationships.

The coordinates written are flat map positions, not longitude and latitude: an equal-area projection of the 48
states, with Alaska, Hawaii and Puerto Rico moved into insets and Alaska shrunk. No inset is enlarged, so a map drawn
at a given scale never shows any shape larger than that scale. The file records the ground size of one map unit, which
the site uses to keep every view within the Census display scale.
"""
import csv
import hashlib
import io
import json
import math
import struct
import zipfile
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / 'data_raw' / 'Census_cb_2025_county_20m_2026-12-10.zip'
TABLE = ROOT / 'data_clean' / 'sharkonomics_counties.csv'
OUT = ROOT / 'data_clean' / 'county_boundaries.geojson'
MEMO = ROOT / 'output' / 'memo_Census_cb_2025_county_20m.md'
EARTH_RADIUS_KM = 6371.0088
INSET_SCALE = {'AK': 0.36}  # drawn smaller than the rest; Hawaii and Puerto Rico are drawn at the common scale
HAWAII_WEST_LIMIT = -161  # rings farther west are remote islets that would shrink the Hawaii inset to dots


def read_dbf(data: bytes):
    count, header, width = struct.unpack('<IHH', data[4:12])
    fields, offset = [], 32
    while data[offset] != 0x0D:
        fields.append((data[offset:offset + 11].split(b'\0')[0].decode('ascii'), chr(data[offset + 11]), data[offset + 16]))
        offset += 32
    rows = []
    for i in range(count):
        record = data[header + i * width: header + (i + 1) * width]
        if record[:1] == b'*':
            raise ValueError('the attribute table has a deleted record')
        position, row = 1, {}
        for name, _, size in fields:
            row[name] = record[position:position + size].decode('utf-8').strip()
            position += size
        rows.append(row)
    return fields, pd.DataFrame(rows)


def read_polygons(data: bytes) -> list:
    """Each record's rings, in file order, as lists of (longitude, latitude)."""
    shapes, offset = [], 100
    while offset < len(data):
        words = struct.unpack('>i', data[offset + 4:offset + 8])[0]
        content = data[offset + 8:offset + 8 + words * 2]
        if struct.unpack('<i', content[:4])[0] != 5:
            raise ValueError('expected polygon records only')
        parts, points = struct.unpack('<2i', content[36:44])
        starts = [*struct.unpack(f'<{parts}i', content[44:44 + 4 * parts]), points]
        flat = struct.unpack(f'<{2 * points}d', content[44 + 4 * parts:44 + 4 * parts + 16 * points])
        shapes.append([[(flat[2 * i], flat[2 * i + 1]) for i in range(a, b)] for a, b in zip(starts, starts[1:])])
        offset += 8 + words * 2
    return shapes


def albers(south: float, north: float, middle: float):
    """Albers equal-area conic on a unit sphere, with standard parallels south and north."""
    p1, p2 = math.radians(south), math.radians(north)
    n = (math.sin(p1) + math.sin(p2)) / 2
    c = math.cos(p1) ** 2 + 2 * n * math.sin(p1)

    def project(point):
        longitude, latitude = point
        radius = math.sqrt(c - 2 * n * math.sin(math.radians(latitude))) / n
        angle = n * math.radians(longitude - middle)
        return radius * math.sin(angle), -radius * math.cos(angle)

    return project


def extent(shapes: list) -> tuple:
    xs = [x for rings in shapes for ring in rings for x, _ in ring]
    ys = [y for rings in shapes for ring in rings for _, y in ring]
    return min(xs), min(ys), max(xs), max(ys)


def signed_area(ring: list) -> float:
    return sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(ring, ring[1:])) / 2


def inside(point, ring) -> bool:
    x, y = point
    hit = False
    for (x1, y1), (x2, y2) in zip(ring, ring[1:]):
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
            hit = not hit
    return hit


def geometry(rings: list) -> dict:
    """GeoJSON geometry. Shapefile outer rings run clockwise and holes run the other way."""
    outers = [[ring] for ring in rings if signed_area(ring) < 0]
    for hole in (ring for ring in rings if signed_area(ring) >= 0):
        home = next((polygon for polygon in outers if inside(hole[0], polygon[0])), None)
        if home is None:
            outers.append([hole])
        else:
            home.append(hole)
    if len(outers) == 1:
        return {'type': 'Polygon', 'coordinates': outers[0]}
    return {'type': 'MultiPolygon', 'coordinates': outers}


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
    print(f'join on GEOID: county table {len(table):,} rows, boundary file {len(attributes):,} rows, matched '
          f'{len(set(table.GEOID) & set(attributes.GEOID)):,}, table without a shape {len(only_table)}, '
          f'shapes without a county {len(only_file)}')
    if only_table or only_file:
        raise SystemExit(f'unmatched: {only_table[:3]} {only_file[:3]}')

    # regions are projected separately, then placed: lower 48 first, insets under its southwest and southeast
    state = dict(zip(attributes.GEOID, attributes.STUSPS))
    raw = dict(zip(attributes.GEOID, shapes))
    region = {g: s if s in ('AK', 'HI', 'PR') else 'lower48' for g, s in state.items()}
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
    MEMO.write_text(f"""# Data memo: {RAW.name}

## Source and pull date
U.S. Census Bureau 2025 cartographic boundary file, counties and equivalents, 1:20,000,000. {entry['url']}
Pulled {entry['pulled_at_utc']}; {int(entry['size_bytes']):,} bytes; SHA-256 {digest} (matches the manifest).
Use terms in the file's own metadata: free to use in a product or publication with acknowledgement of the Census
Bureau; for visual display at small scales only, not for area or perimeter calculation, geocoding or precise
geographic relationships; not to be displayed at scales larger than 1:20,000,000.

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
Shapes are heavily simplified ({vertices:,} vertices). Hawaiian rings west of longitude {HAWAII_WEST_LIMIT} left out to keep
the inset readable: {dropped}. Census says not to display this file larger than 1:20,000,000. The site and the saved
picture draw it at 1:21,000,000 at most (a margin for the projection's stretch of under 3%), assuming 96 CSS pixels
per inch, so small states are small on screen. One map unit is {km_per_unit:.4f} km.

## Cleaning
No values changed. Coordinates are projected to flat map units (Albers equal-area), rounded to 0.01 unit, with Alaska,
Hawaii and Puerto Rico moved into insets and Alaska shrunk. No inset is enlarged.

## Combining
Join to data_clean/sharkonomics_counties.csv on GEOID (text on both sides, unique on both), county table as the spine:
{len(table):,} rows in from the table, {len(attributes):,} from the file, {len(features):,} out, {len(features):,}
matched, unmatched 0 on either side. The county table's names are used on the site.

## Summarizing
No summary table is made from this file; it only supplies shapes.

## Visualizing
County map of fit scores on the site and in output/charts/sharkonomics_map.png (data file sharkonomics_map.csv), drawn
by scripts/make_map_chart.py from the county table joined to these shapes: one mark per county, {len(features):,} marks.
No row is left off: a county without a fit score is drawn gray and labeled "Not ranked", never as zero.
""", encoding='utf-8')
    print(f'wrote {OUT.relative_to(ROOT)}: {len(features):,} shapes, {OUT.stat().st_size:,} bytes; '
          f'remote Hawaiian rings left out: {dropped}')
    print(f'wrote {MEMO.relative_to(ROOT)}')


if __name__ == '__main__':
    main()
