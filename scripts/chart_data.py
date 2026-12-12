"""Numbers behind the two Sharkonomics charts, used by app.py and scripts/make_charts.py.

No scoring happens here. Factor scores, points, fit and ranks all come from scripts/scoring.py.
Each row returned is one bar (or bar segment), except that pair_scores also returns a row with a blank
score for a missing value, so the chart can say "no data" instead of drawing a zero.
"""
import pandas as pd

import scoring

NAMES = {'pay': 'Finance pay', 'rent': 'Median gross rent', 'unemp': 'Unemployment', 'jobs': 'Market Size',
         'weather': 'Weather Fit'}
VALUE_FORMAT = {'pay': '${:,.0f}', 'rent': '${:,.0f}', 'unemp': '{:.1f}%', 'jobs': '{:,.0f}', 'weather': '{:.2f}°F'}
VALUE_WITH_UNIT = {'pay': '${:,.0f} a year (2025)', 'rent': '${:,.0f} a month (2020–2024)', 'unemp': '{:.1f}% (2023)',
                   'jobs': '{:,.0f} Finance and Insurance jobs (2025 average)', 'weather': '{:.2f}°F from your target'}
# One color per factor in both charts: the first five slots of a colorblind-safe categorical palette, in order
COLORS = {'light': {'pay': '#257de0', 'rent': '#f47230', 'unemp': '#00b894', 'jobs': '#f2a600', 'weather': '#ee7fac'},
          'dark': {'pay': '#35D8F2', 'rent': '#FF6277', 'unemp': '#F4CA72', 'jobs': '#5CE0BC', 'weather': '#B6A0FF'}}
SOURCE_NOTE = ('Sources: finance pay, BLS QCEW 2025 annual averages (downloaded 2026-12-10); median gross rent, '
               'U.S. Census Bureau ACS 2020–2024 five-year estimates, table B25064 (downloaded 2026-12-11); unemployment, '
               'BLS LAUS 2023 annual rate via USDA ERS (downloaded 2026-11-12).')


def source_note(weights: dict) -> str:
    """The chart source line; it names job counts and temperatures only when those factors are drawn."""
    note = SOURCE_NOTE
    if weights['jobs']:
        note = note.replace('finance pay, BLS QCEW', 'finance pay and Finance and Insurance jobs, BLS QCEW')
    if weights['weather']:
        note = note[:-1] + '; temperature, NOAA NCEI nClimDiv county monthly averages, 2016–2025 (downloaded 2026-12-11).'
    return note

TOP_COLUMNS = ['position', 'GEOID', 'county', 'state', 'nationwide_rank', 'state_rank', 'results_rank', 'label',
               'factor_key', 'factor', 'weight', 'value', 'value_text', 'factor_score', 'points', 'start', 'end', 'fit']
MIN_JOBS = 100  # the Rankings switch: at least this many private Finance and Insurance jobs (BLS QCEW, 2025)


def displayed(table: pd.DataFrame, result: pd.DataFrame, min_jobs: int = 0) -> pd.DataFrame:
    """The ranked counties of the chosen area, best first, as Rankings shows them.

    With min_jobs, a county needs at least that many Finance and Insurance jobs; a county with no job count (BLS withholds
    it) cannot show it and is left out. Scores and nationwide ranks come from scoring.py and are never changed here.
    results_rank counts only the counties that are shown, and shares a rank where nationwide ranks tie.
    """
    shown = result[result.eligible & result.in_area].sort_values(['national_rank', 'USPS', 'NAME'])
    if min_jobs:
        shown = shown[table.finance_insurance_jobs_2025.loc[shown.index] >= min_jobs]
    return shown.assign(results_rank=shown.national_rank.rank(method='min').astype(int))


def top_counties(table: pd.DataFrame, result: pd.DataFrame, weights: dict, state=None, limit: int = 10,
                 min_jobs: int = 0) -> pd.DataFrame:
    """The first `limit` rows of the ranking table, one row per factor with a weight above 0."""
    shown = displayed(table, result, min_jobs).head(limit)
    rows = []
    for position, (i, county) in enumerate(shown.iterrows(), start=1):
        nationwide = int(county.national_rank)
        in_state = int(county.area_rank) if state else None
        in_results = int(county.results_rank)
        label = (f'Results #{in_results} · US #{nationwide} · {county.NAME}' + ('' if state else f', {county.USPS}')
                 if state or min_jobs else f'#{nationwide} · {county.NAME}, {county.USPS}')
        start = 0.0
        for factor, (column, _) in scoring.FACTORS.items():
            if not weights[factor]:
                continue
            points = float(county[f'contribution_{factor}'])
            value = float(table[column][i])
            rows.append([position, county.GEOID, f'{county.NAME}, {county.USPS}', county.USPS, nationwide, in_state,
                         in_results, label, factor, NAMES[factor], weights[factor], value, VALUE_WITH_UNIT[factor].format(value),
                         float(county[f'score_{factor}']), points, start, start + points, float(county.fit)])
            start += points
    return pd.DataFrame(rows, columns=TOP_COLUMNS)


def pair_scores(table: pd.DataFrame, result: pd.DataFrame, weights: dict, geoids: list, names: dict) -> pd.DataFrame:
    """Factor scores before weighting for two counties: one row per shown factor and county."""
    rows = []
    for factor in scoring.shown_factors(weights):
        column = scoring.FACTORS[factor][0]
        label = (f'{NAMES[factor]} · weight {weights[factor]}' if weights[factor]
                 else f'{NAMES[factor]} · weight 0 (not used)')
        for order, geoid in enumerate(geoids, start=1):
            i = table.index[table.GEOID == geoid][0]
            value = table[column][i]
            missing = pd.isna(value)
            rows.append([factor, NAMES[factor], label, weights[factor], order, geoid, names[geoid],
                         None if missing else float(value),
                         'not available' if missing else VALUE_WITH_UNIT[factor].format(value),
                         None if missing else float(result[f'score_{factor}'][i])])
    data = pd.DataFrame(rows, columns=['factor_key', 'factor', 'factor_label', 'weight', 'order', 'GEOID', 'county',
                                       'value', 'value_text', 'factor_score'])
    return data.astype({'value': float, 'factor_score': float})
