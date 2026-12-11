"""Sharkonomics scoring rules (FINN 43203 capstone: Where should a finance graduate live?)

Rules approved 2026-12-10; the rent measure changed to Census median gross rent on 2026-12-11, and the optional
Market Size factor (weight 0 unless the visitor raises it) was added the same day, as was the optional Weather Fit
factor.
Change these rules only with the project owner's approval.

DATA
  data_clean/sharkonomics_counties.csv, one row per county, key GEOID as five-character text.
    pay    finance_pay_2025             average annual pay, private Finance and Insurance, 2025   higher is better
    rent   median_gross_rent_2020_2024  median gross rent a month, ACS 2020-2024, B25064      lower is better
    unemp  Unemployment_rate_2023       unemployment rate, 2023, percent                          lower is better
    jobs   finance_insurance_jobs_2025  private Finance and Insurance jobs, 2025 annual average   higher is better
  jobs is Market Size: existing filled jobs at employers in that industry, not job openings. It is optional, starts at
  weight 0 in every preset, and is scored by the same rule as the other factors.
    weather  weather_degrees_off      distance from the visitor's target temperature, deg F        lower is better
  weather is Weather Fit, also optional and 0 in every preset. The data file holds each county's 2016-2025 average for
  every calendar month (NOAA nClimDiv county monthly mean temperature; a month is saved only with all ten years).
  weather_degrees_off = |the chosen month's average - the target|, worked in whole hundredths of a degree, so being the
  same distance above or below the target is an exact tie. The target is a preference, not a filter: no county is left
  out for being too warm or too cool. Changing the target or month changes only Weather Fit scores.

FACTOR SCORES (0 to 100)
  score = 100 x (counties in the pool with the same value as this county or a worse one) / (pool size)
  Worse means lower pay, higher rent, higher unemployment, fewer jobs or farther from the target temperature. Counting "at or worse" is an explicit choice for this
  capstone. These are factor scores, not a percentile that counts only values strictly below.
  Pool: every county with a value for that factor (Puerto Rico included), whether or not it can be ranked.
  Ties: counties with equal values get the same score, and the count includes all of them.
  The best value scores 100. The lowest possible score is 100 x (counties tied at the worst value) / (pool size):
  it is never 0, and it is higher when more counties tie for worst.
  Factor scores do not change when the weights or the state filter change.

WEIGHTS AND FIT SCORE
  Each weight is a whole number from 0 to 5.
  fit = sum(weight x factor score) / sum(weights). A factor's contribution is weight x factor score / sum(weights).
  A factor with weight 0 contributes nothing, and a county missing it is not left out for that reason.
  If every weight is 0 there is no ranking, and the visitor is asked to choose at least one factor.

MISSING VALUES
  A blank is never zero. A county missing any factor that has a positive weight gets no fit score and no rank, and
  is counted as left out for missing data. That is different from being outside the selected state.

RANKS
  Computed on exact fit scores before any rounding. Rounding is for display only, so two counties can show the same
  one-decimal fit and still have different ranks.
  Rank 1 is the highest fit. Exactly equal fits share a rank, and the next rank is skipped (1, 2, 2, 4).
  The state filter never changes a fit score or a nationwide rank. It adds a rank within the selected state.

Run `python scripts/scoring.py` to check these rules against the approved examples. It reads the table and writes
nothing.
"""
import math
import sys
from fractions import Fraction
from itertools import combinations
from pathlib import Path

import numpy as np
import pandas as pd

TABLE = Path(__file__).resolve().parent.parent / 'data_clean' / 'sharkonomics_counties.csv'
FACTORS = {'pay': ('finance_pay_2025', 'higher'),
           'rent': ('median_gross_rent_2020_2024', 'lower'),
           'unemp': ('Unemployment_rate_2023', 'lower'),
           'jobs': ('finance_insurance_jobs_2025', 'higher'),
           'weather': ('weather_degrees_off', 'lower')}
OPTIONAL = ('jobs', 'weather')  # left out of charts and score rows until its weight is above 0
# a new visit starts on the first preset
PRESETS = {'Balanced': {'pay': 3, 'rent': 3, 'unemp': 3, 'jobs': 0, 'weather': 0},
           'Chase the Bag': {'pay': 5, 'rent': 2, 'unemp': 1, 'jobs': 0, 'weather': 0},
           'Save on Rent': {'pay': 2, 'rent': 5, 'unemp': 1, 'jobs': 0, 'weather': 0}}
MONTHS = ('January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November',
          'December')
TEMP_COLUMNS = tuple(f'avg_temp_f_2016_2025_{month[:3].lower()}' for month in MONTHS)
TARGET_RANGE = (-10, 100)  # deg F; the saved county averages run from about -9.5 to 95.2
DEFAULT_TARGET, DEFAULT_MONTH = 65, 7
NO_FACTOR_MESSAGE = 'Choose at least one factor.'


def with_weather(table: pd.DataFrame, target: int = DEFAULT_TARGET, month: int = DEFAULT_MONTH) -> pd.DataFrame:
    """A copy of the table with the chosen month's average temperature and its distance from the target."""
    low, high = TARGET_RANGE
    if type(target) is not int or not low <= target <= high:
        raise ValueError(f'target temperature must be a whole number from {low} to {high}')
    if type(month) is not int or not 1 <= month <= 12:
        raise ValueError('month must be a whole number from 1 to 12')
    average = table[TEMP_COLUMNS[month - 1]]
    # whole hundredths of a degree, so equal distances are exactly equal and tie
    distance = ((average * 100).round() - 100 * target).abs() / 100
    return table.assign(weather_month_average=average, weather_degrees_off=distance)


def load_counties(path=TABLE) -> pd.DataFrame:
    table = pd.read_csv(path, dtype={'GEOID': str, 'weather_noaa_code': str})
    if not (table.GEOID.str.fullmatch(r'\d{5}').all() and table.GEOID.is_unique):
        raise ValueError('GEOID must be unique five-character text')
    rate = table.Unemployment_rate_2023
    if ((rate - rate.round(1)).abs() > 1e-9).any():
        raise ValueError('unemployment rates are expected to have one decimal')
    table['Unemployment_rate_2023'] = rate.round(1)  # removes floating-point noise so equal rates tie
    return with_weather(table)


def shown_factors(weights: dict) -> list:
    """Factors to display: every core factor, plus an optional one only when its weight is above 0."""
    return [f for f in FACTORS if f not in OPTIONAL or weights[f]]


def factor_counts(table: pd.DataFrame):
    """For each factor: each county's count of pool counties at or worse (blank without a value), and the pool size."""
    counts, sizes = {}, {}
    for factor, (column, better) in FACTORS.items():
        values = table[column]
        pool = np.sort(values.dropna().to_numpy())
        if better == 'higher':
            at_or_worse = np.searchsorted(pool, values, side='right')
        else:
            at_or_worse = len(pool) - np.searchsorted(pool, values, side='left')
        counts[factor] = pd.Series(at_or_worse, index=table.index).where(values.notna())
        sizes[factor] = len(pool)
    return counts, sizes


def rank_counties(table: pd.DataFrame, weights: dict, state: str | None = None):
    """Score and rank every county. Returns (one row per county, summary counts)."""
    if set(weights) != set(FACTORS) or any(type(w) is not int or not 0 <= w <= 5 for w in weights.values()):
        raise ValueError(f'weights must give each of {list(FACTORS)} a whole number from 0 to 5')
    if state is not None and state not in set(table.USPS):
        raise ValueError(f'unknown state: {state}')
    counts, sizes = factor_counts(table)
    active = [f for f in FACTORS if weights[f] > 0]
    total = sum(weights.values())

    out = table[['GEOID', 'NAME', 'USPS']].copy()
    for f in FACTORS:
        out[f'score_{f}'] = 100 * counts[f] / sizes[f]
    out['in_area'] = True if state is None else table.USPS == state
    blank = {f: table[FACTORS[f][0]].isna() for f in active}
    out['missing'] = [', '.join(f for f in active if blank[f].iat[i]) for i in range(len(table))]
    out['eligible'] = (out.missing == '') & bool(active)
    eligible = out.eligible
    for f in FACTORS:
        out[f'contribution_{f}'] = (weights[f] * out[f'score_{f}'] / total if weights[f] else 0.0) if total else np.nan
        out[f'contribution_{f}'] = out[f'contribution_{f}'].where(eligible)
    out['fit'] = out['national_rank'] = out['area_rank'] = np.nan

    if active:
        # whole-number key proportional to the exact fit score, so ranking involves no rounding at all
        common = math.lcm(*(sizes[f] for f in active))
        key = sum(weights[f] * counts[f][eligible].astype('int64') * (common // sizes[f]) for f in active)
        out.loc[eligible, 'fit'] = 100 * key / (common * total)
        out.loc[eligible, 'national_rank'] = key.rank(ascending=False, method='min')
        shown = key[out.in_area[eligible]]
        out.loc[shown.index, 'area_rank'] = shown.rank(ascending=False, method='min')

    inside, ranked = out.in_area, eligible
    summary = {'message': '' if active else NO_FACTOR_MESSAGE,
               'ranked_nationwide': int(ranked.sum()),
               'ranked_in_area': int((ranked & inside).sum()),
               'missing_in_area': int((~ranked & inside).sum()) if active else 0,
               'ranked_outside_area': int((ranked & ~inside).sum()),
               'missing_outside_area': int((~ranked & ~inside).sum()) if active else 0}
    return out, summary


def run_checks() -> int:
    """Compare the rules with the approved examples. Returns the number of differences."""
    table = load_counties()
    failures = []
    passed = 0

    def check(name, expected, found):
        nonlocal passed
        if expected == found:
            passed += 1
        else:
            failures.append(f'{name}: expected {expected}, found {found}')

    row = lambda result, geoid: result.loc[result.GEOID == geoid].iloc[0]
    one = lambda value: f'{value:.1f}'
    counts, sizes = factor_counts(table)

    # pools, factor scores and ties
    check('pool sizes', {'pay': 2541, 'rent': 3215, 'unemp': 3212, 'jobs': 2541, 'weather': 3134}, sizes)
    for geoid, raw, count, score in (
            ('05007', (96387, 1277, 2.4), (2123, 448, 2882, 2276, 1107), ('83.5', '13.9', '89.7', '89.6', '35.3')),
            ('48113', (154147, 1565, 3.8), (2476, 210, 1239, 2537, 41), ('97.4', '6.5', '38.6', '99.8', '1.3'))):
        i = table.index[table.GEOID == geoid][0]
        check(f'{geoid} raw values', raw, (round(table.finance_pay_2025[i]), round(table.median_gross_rent_2020_2024[i]),
                                          float(table.Unemployment_rate_2023[i])))
        check(f'{geoid} counties at or worse', count, tuple(int(counts[f][i]) for f in FACTORS))
        check(f'{geoid} factor scores', score, tuple(one(100 * counts[f][i] / sizes[f]) for f in FACTORS))
    ties = []
    for f, (column, better) in FACTORS.items():
        has = table[column].notna()
        values = table.loc[has, column].to_numpy()
        plain = ((values[None, :] <= values[:, None]) if better == 'higher' else (values[None, :] >= values[:, None])).sum(axis=1)
        check(f'{f} counts match the plain definition', True, bool((plain == counts[f][has].to_numpy()).all()))
        check(f'{f} equal values get equal scores', 1, int(counts[f][has].groupby(table.loc[has, column]).nunique().max()))
        worst = values.min() if better == 'higher' else values.max()
        best = values.max() if better == 'higher' else values.min()
        tied_worst = int((values == worst).sum())
        check(f'{f} lowest score is tied-at-worst over pool', tied_worst, int(counts[f][has].min()))
        check(f'{f} best score is 100', sizes[f], int(counts[f][has].max()))
        shared = pd.Series(values).value_counts()
        ties.append(f'  {f}: worst value {worst:,.1f} held by {tied_worst}, lowest score {100 * tied_worst / sizes[f]:.3f}; '
                    f'best value held by {int((values == best).sum())}; largest tie {int(shared.max())} counties at {shared.idxmax():,.1f}')

    # presets, nationwide
    check('a new visit starts on Balanced, 3/3/3 with the optional factors off',
          ('Balanced', [3, 3, 3, 0, 0]), (next(iter(PRESETS)), list(next(iter(PRESETS.values())).values())))
    expected = {'Balanced': {'05007': ('62.4', 367, ('27.8', '4.6', '29.9', '0.0', '0.0')), '48113': ('47.5', 1363, ('32.5', '2.2', '12.9', '0.0', '0.0'))},
                'Chase the Bag': {'05007': ('66.9', 380, ('52.2', '3.5', '11.2', '0.0', '0.0')), '48113': ('67.4', 342, ('60.9', '1.6', '4.8', '0.0', '0.0'))},
                'Save on Rent': {'05007': ('40.8', 1618, ('20.9', '8.7', '11.2', '0.0', '0.0')), '48113': ('33.3', 2147, ('24.4', '4.1', '4.8', '0.0', '0.0'))}}
    results = {}
    for preset, weights in PRESETS.items():
        result, summary = rank_counties(table, weights)
        results[preset] = result
        check(f'{preset} eligible, left out', (2534, 688), (summary['ranked_nationwide'], summary['missing_in_area']))
        for geoid, (fit, rank, parts) in expected[preset].items():
            r = row(result, geoid)
            check(f'{preset} {geoid} fit, rank', (fit, rank), (one(r.fit), int(r.national_rank)))
            check(f'{preset} {geoid} contributions', parts, tuple(one(r[f'contribution_{f}']) for f in FACTORS))
        e = result.eligible
        gap = (result.loc[e, [f'contribution_{f}' for f in FACTORS]].sum(axis=1) - result.fit[e]).abs().max()
        check(f'{preset} contributions add to the fit', True, bool(gap < 1e-9))
        check(f'{preset} unranked counties have no fit or rank', 0, int(result.loc[~e, ['fit', 'national_rank', 'area_rank']].notna().sum().sum()))
        exact = {i: sum(Fraction(weights[f] * int(counts[f][i]), sizes[f]) for f in FACTORS if weights[f]) for i in result.index[e]}
        order = sorted(exact.values(), reverse=True)
        first = {}
        for position, value in enumerate(order, start=1):
            first.setdefault(value, position)
        check(f'{preset} ranks match exact fractions', True, all(first[v] == result.national_rank[i] for i, v in exact.items()))
    check('every preset ranks the same counties', True,
          all(bool((result.eligible == results['Chase the Bag'].eligible).all()) for result in results.values()))

    # Texas only: scores, fits and nationwide ranks stay put
    for preset, rank_tx, rank_us, fit in (('Balanced', 59, 1363, '47.5'), ('Chase the Bag', 16, 342, '67.4'),
                                          ('Save on Rent', 128, 2147, '33.3')):
        result, summary = rank_counties(table, PRESETS[preset], state='TX')
        r = row(result, '48113')
        check(f'{preset} Dallas Texas rank, nationwide rank, fit', (rank_tx, rank_us, fit), (int(r.area_rank), int(r.national_rank), one(r.fit)))
        check(f'{preset} Texas ranked, left out, hidden elsewhere', (193, 61, 2341),
              (summary['ranked_in_area'], summary['missing_in_area'], summary['ranked_outside_area']))
        same = ['fit', 'national_rank'] + [f'score_{f}' for f in FACTORS]
        check(f'{preset} state filter changes no score, fit or nationwide rank', True, result[same].equals(results[preset][same]))
    check('factor scores are the same under every preset', True,
          all(result[[f'score_{f}' for f in FACTORS]].equals(results['Chase the Bag'][[f'score_{f}' for f in FACTORS]])
              for result in results.values()))
    check('areas with no ranked county', ['CT', 'DC'],
          sorted(set(table.USPS) - set(results['Chase the Bag'].USPS[results['Chase the Bag'].eligible])))

    # zero weights and missing values
    pools = {('pay',): 2541, ('rent',): 3215, ('unemp',): 3212, ('jobs',): 2541, ('pay', 'rent'): 2541,
             ('pay', 'unemp'): 2534, ('pay', 'jobs'): 2541, ('rent', 'unemp'): 3205, ('rent', 'jobs'): 2541,
             ('unemp', 'jobs'): 2534, ('pay', 'rent', 'unemp'): 2534, ('pay', 'rent', 'jobs'): 2541,
             ('pay', 'unemp', 'jobs'): 2534, ('rent', 'unemp', 'jobs'): 2534, ('pay', 'rent', 'unemp', 'jobs'): 2534}
    # with Weather Fit: only the three county pairs and triples without pay or jobs keep more than 2,474
    with_temperature = {(): 3134, ('rent',): 3127, ('unemp',): 3133, ('rent', 'unemp'): 3126}
    for size in (1, 2, 3, 4, 5):
        for combo in combinations(FACTORS, size):
            _, summary = rank_counties(table, {f: 1 if f in combo else 0 for f in FACTORS})
            others = tuple(f for f in combo if f != 'weather')
            expected_pool = with_temperature.get(others, 2474) if 'weather' in combo else pools[combo]
            check(f'pool with {"+".join(combo)}', (expected_pool, 3222 - expected_pool),
                  (summary['ranked_nationwide'], summary['missing_in_area']))
    off, summary = rank_counties(table, {'pay': 5, 'rent': 0, 'unemp': 1, 'jobs': 0, 'weather': 0})
    check('rent off pool', 2534, summary['ranked_nationwide'])
    for geoid, fit, rank in (('48113', '87.6', 168), ('05007', '84.6', 268)):
        check(f'rent off {geoid} fit, rank', (fit, rank), (one(row(off, geoid).fit), int(row(off, geoid).national_rank)))
    check('zero-weight factor contributes nothing', 0.0, float(off.contribution_rent[off.eligible].abs().max()))
    no_rent = table.assign(median_gross_rent_2020_2024=np.nan)
    again, _ = rank_counties(no_rent, {'pay': 5, 'rent': 0, 'unemp': 1, 'jobs': 0, 'weather': 0})
    check('blanking a zero-weight column changes no fit or rank', True,
          again[['fit', 'national_rank']].equals(off[['fit', 'national_rank']]))
    dc_on, _ = rank_counties(table, PRESETS['Chase the Bag'])
    dc_off, _ = rank_counties(table, {'pay': 0, 'rent': 2, 'unemp': 1, 'jobs': 0, 'weather': 0})
    check('DC with pay weighted: left out for', (False, 'pay'), (bool(row(dc_on, '11001').eligible), row(dc_on, '11001').missing))
    check('DC with pay at zero: ranked', True, bool(row(dc_off, '11001').eligible))
    none, summary = rank_counties(table, {'pay': 0, 'rent': 0, 'unemp': 0, 'jobs': 0, 'weather': 0}, state='TX')
    check('all weights zero: message', NO_FACTOR_MESSAGE, summary['message'])
    check('all weights zero: nothing ranked or counted as missing', (0, 0, 0),
          (summary['ranked_nationwide'], summary['missing_in_area'], int(none[['fit', 'national_rank', 'area_rank']].notna().sum().sum())))
    for bad in ({'pay': 6, 'rent': 0, 'unemp': 0, 'jobs': 0, 'weather': 0},
                {'pay': -1, 'rent': 1, 'unemp': 1, 'jobs': 0, 'weather': 0},
                {'pay': 2.5, 'rent': 1, 'unemp': 1, 'jobs': 0, 'weather': 0}, {'pay': 1, 'rent': 1, 'unemp': 1}):
        try:
            rank_counties(table, bad)
            check(f'weights {bad} rejected', True, False)
        except ValueError:
            check(f'weights {bad} rejected', True, True)

    # Market Size: expected values were computed separately from the raw files
    check('finance jobs for Benton, Dallas, Cottle', (3056, 113300, 17),
          tuple(int(table.finance_insurance_jobs_2025[table.GEOID == g].iat[0]) for g in ('05007', '48113', '48101')))
    for preset, examples in (('Chase the Bag', {'05007': ('73.1', 229), '48113': ('76.2', 112), '48101': ('62.4', 648)}),
                             ('Save on Rent', {'05007': ('54.1', 674), '48113': ('51.4', 972), '48101': ('67.9', 25)})):
        result, summary = rank_counties(table, {**PRESETS[preset], 'jobs': 3})
        check(f'{preset} with Market Size 3 ranked', 2534, summary['ranked_nationwide'])
        for geoid, (fit, rank) in examples.items():
            r = row(result, geoid)
            check(f'{preset} Market Size 3 {geoid} fit, rank', (fit, rank), (one(r.fit), int(r.national_rank)))
    check('optional factor shown only when weighted',
          (['pay', 'rent', 'unemp'], ['pay', 'rent', 'unemp', 'jobs'], ['pay', 'rent', 'unemp', 'weather']),
          (shown_factors(PRESETS['Chase the Bag']), shown_factors({**PRESETS['Chase the Bag'], 'jobs': 1}),
           shown_factors({**PRESETS['Chase the Bag'], 'weather': 1})))

    # Weather Fit: expected values were computed separately from the raw NOAA file with exact fractions
    chase = {**PRESETS['Chase the Bag'], 'weather': 3}
    check('July 2016-2025 averages for Benton, Dallas', (79.45, 85.92),
          tuple(float(table.avg_temp_f_2016_2025_jul[table.GEOID == g].iat[0]) for g in ('05007', '48113')))
    for target, month, examples in ((65, 7, {'05007': ('14.45', '58.3', 750), '48113': ('20.92', '49.3', 1258)}),
                                    (85, 7, {'05007': ('5.55', '66.4', 236), '48113': ('0.92', '75.1', 36)}),
                                    (65, 1, {'05007': ('28.49', '65.2', 294), '48113': ('18.68', '72.2', 88)})):
        chosen = with_weather(table, target, month)
        result, summary = rank_counties(chosen, chase)
        check(f'{MONTHS[month - 1]} {target}F ranked', 2474, summary['ranked_nationwide'])
        for geoid, (degrees, fit, rank) in examples.items():
            r, c = row(result, geoid), row(chosen, geoid)
            check(f'{MONTHS[month - 1]} {target}F {geoid} degrees, fit, rank', (degrees, fit, rank),
                  (f'{c.weather_degrees_off:.2f}', one(r.fit), int(r.national_rank)))
    # the same distance warmer and cooler is one score
    chosen = with_weather(table, 75, 7)
    result, _ = rank_counties(chosen, chase)
    side = pd.DataFrame({'off': chosen.weather_degrees_off, 'warmer': chosen.weather_month_average > 75,
                         'score': result.score_weather}).dropna()
    both_sides = side.groupby('off').filter(lambda g: g.warmer.nunique() == 2)
    check('some distances occur both warmer and cooler than 75F', True, len(both_sides) > 0)
    check('equal distance above or below the target gets one score', 1, int(both_sides.groupby('off').score.nunique().max()))
    for target, month in ((101, 7), (-11, 7), (65.5, 7), (65, 0), (65, 13)):
        try:
            with_weather(table, target, month)
            check(f'target {target} month {month} rejected', True, False)
        except ValueError:
            check(f'target {target} month {month} rejected', True, True)

    print(f'checks passed: {passed} | differences: {len(failures)}')
    for line in failures:
        print('  DIFFERS', line)
    print('ties by factor:')
    print('\n'.join(ties))
    for preset, result in results.items():
        fit = result.fit[result.eligible]
        shown = fit.map(one)
        print(f'{preset}: counties sharing an exact fit {int(fit.round(12).duplicated(keep=False).sum())} | '
              f'sharing a displayed one-decimal fit {int(shown.duplicated(keep=False).sum())} of {len(fit)}')
    return len(failures)


if __name__ == '__main__':
    sys.exit(1 if run_checks() else 0)
