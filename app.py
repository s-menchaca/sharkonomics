"""Sharkonomics: Where should a finance graduate live? (FINN 43203 capstone)

Run on this computer:
    .venv\\Scripts\\python.exe -m streamlit run app.py

All scoring comes from scripts/scoring.py. This file only collects the visitor's choices and shows the results.
"""
import hashlib
import json
import sys
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / 'scripts'))
import chart_data  # noqa: E402
import design  # noqa: E402
import scoring  # noqa: E402
from chart_data import MIN_JOBS, NAMES, VALUE_FORMAT  # noqa: E402

DATA = ROOT / 'data_clean' / 'sharkonomics_counties.csv'
BOUNDARIES = ROOT / 'data_clean' / 'county_boundaries.geojson'  # made by scripts/build_map_data.py
BOUNDARIES_5M = ROOT / 'data_clean' / 'county_boundaries_5m.geojson'  # made by scripts/build_map_data_5m.py, for one state
# map classes from best to worst fit, then the colors for the visitor's light or dark theme (one blue ramp and a gray)
MAP_CLASSES = [(70, '70 and up'), (60, '60 to under 70'), (50, '50 to under 60'), (40, '40 to under 50'),
               (30, '30 to under 40'), (0, 'under 30')]
UNRANKED = 'Not ranked'
# Census: the boundary file "should not be displayed at scales larger than 1:20,000,000". Views are drawn at 1:21,000,000
# at most, a margin for the projection's stretch (under 3%). Screen size assumes 96 CSS pixels per inch.
MAP_SCALE = 21_000_000
# One state is drawn from the 1:5,000,000 file, which Census says not to display larger than 1:5,000,000: the same 5% margin.
STATE_MAP_SCALE = 5_250_000
MAP_PAD = 16  # pixels of water around the map on every side
MAP_MIN_WIDTH = 120  # a tiny state gets this much room; the map inside stays at its own small size
MAP_COLORS = {'light': ['#0e3d7e', '#1b64be', '#338ced', '#6aabf1', '#9dc8f7', '#cce3fd', '#b0b0b0'],
              'dark': ['#e3f1ff', '#9dc8f7', '#6aabf1', '#338ced', '#1b64be', '#0e3d7e', '#474d5e']}
STATES = ROOT / 'data_clean' / 'states.csv'  # made by scripts/build_state_list.py
NATIONWIDE = 'Nationwide'  # what is stored when no state is chosen; people see ALL_AREAS
ALL_AREAS = 'All states, DC and Puerto Rico'  # the data has no other territory
CUSTOM = 'Custom'
DEFAULT_COUNTIES = {'county_a': '05007', 'county_b': '48113',  # Benton County, AR and Dallas County, TX
                    'whatif_county': '48113'}
SLIDER_HELP = {'pay': 'Higher average pay in private finance and insurance jobs scores better.',
               'rent': 'A lower median gross rent (rent plus utilities) scores better.',
               'unemp': 'A lower unemployment rate scores better.',
               'jobs': 'More existing private Finance and Insurance jobs in the county scores better. These are filled '
                       'jobs, not job openings. Starts at 0 (not used).',
               'weather': 'A county whose 2016–2025 average for your month is closer to your target temperature scores '
                          'better. Starts at 0 (not used).'}
PAY = 'Finance pay 2025 ($ a year)'
RENT = 'Median gross rent 2020–2024 ($ a month)'
UNEMP = 'Unemployment 2023 (%)'
JOBS = 'Finance and Insurance jobs (2025 average)'
FIT = 'Fit score (0–100)'
# the weather label and AVERAGE are filled in once the visitor's target and month are known
VALUE_LABEL = {'pay': PAY, 'rent': RENT, 'unemp': UNEMP, 'jobs': JOBS, 'weather': 'Degrees from target (°F)'}
AVERAGE = 'Average temperature, 2016–2025 (°F)'
NOT_AVAILABLE = 'not available'

st.set_page_config(page_title='Sharkonomics', layout='wide')


def data_version() -> str:
    """Fingerprint of the data file and of the code that loads it."""
    return hashlib.sha256(DATA.read_bytes() + Path(scoring.__file__).read_bytes()).hexdigest()


@st.cache_data
def load_table(version: str) -> pd.DataFrame:
    """version changes with the data or the loader, so an updated app is never handed the old cached table."""
    return scoring.load_counties(DATA)


@st.cache_data
def load_state_names() -> dict:
    """Postal code to full name, from the Census boundary file's own attribute table."""
    states = pd.read_csv(STATES, dtype=str)
    return dict(zip(states.USPS, states.STATE_NAME))


STATE_NAMES = load_state_names()


def state_label(code: str) -> str:
    """How a state reads in a picker; typing either the name or the postal code finds it."""
    return ALL_AREAS if code == NATIONWIDE else f'{STATE_NAMES[code]} ({code})'


def pick_state(widget: str) -> None:
    """Preferences and the map each have a state picker; both write the one state the whole site uses."""
    st.session_state.state = st.session_state[widget]


def show_all_states() -> None:
    st.session_state.state = NATIONWIDE


def state_picker(widget: str, label: str = 'State') -> None:
    st.session_state[widget] = st.session_state.state
    st.selectbox(label, [NATIONWIDE, *sorted(STATE_NAMES, key=STATE_NAMES.get)], key=widget, format_func=state_label,
                 on_change=pick_state, args=(widget,), placeholder='Type a state name or code')


def apply_preset() -> None:
    """Move the sliders to the chosen preset."""
    for factor, weight in scoring.PRESETS.get(st.session_state.preset, {}).items():
        st.session_state[f'weight_{factor}'] = weight


def mark_custom() -> None:
    st.session_state.preset = CUSTOM


def missing_reason(county: pd.Series, factor: str) -> str:
    if factor in ('pay', 'jobs'):
        return 'suppressed by BLS' if county.finance_pay_status == 'suppressed' else 'BLS has no row for this county'
    if factor == 'rent':
        return 'the Census Bureau could not compute a median for this county'
    if factor == 'weather':
        if county.USPS == 'PR':
            return 'NOAA’s county file does not cover Puerto Rico'
        if county.USPS == 'CT':
            return 'NOAA reports Connecticut by its former counties, not today’s planning regions'
        return 'NOAA’s file has no temperature series for it'
    return 'no 2023 rate for this county'


def why_nothing_ranks(table: pd.DataFrame, state: str, active: list) -> list:
    rows = table[table.USPS == state]
    reasons = []
    for factor in active:
        column = scoring.FACTORS[factor][0]
        blank = rows[column].isna()
        if not blank.any():
            continue
        detail = ''
        if factor in ('pay', 'jobs'):
            status = rows.finance_pay_status[blank].value_counts()
            detail = ' (' + ', '.join(f'{count} {"suppressed by BLS" if name == "suppressed" else "with no BLS row"}'
                                      for name, count in status.items()) + ')'
        noun = 'county has' if len(rows) == 1 else 'counties have'
        what = 'temperature' if factor == 'weather' else NAMES[factor].lower()
        reasons.append(f'{int(blank.sum())} of {len(rows)} {noun} no {what} data{detail}.')
    return reasons


def show_ranking(table: pd.DataFrame, weights: dict, state, result: pd.DataFrame, summary: dict, min_jobs: int = 0) -> None:
    if summary['message']:
        st.warning(summary['message'])
        return
    if state is None:
        st.markdown(f"**{summary['ranked_nationwide']:,} counties ranked.** {summary['missing_in_area']:,} of "
                    f'{len(table):,} left out because they lack data for a factor you are using.')
    else:
        in_state = int((table.USPS == state).sum())
        st.markdown(f"**{state}: {summary['ranked_in_area']:,} of {in_state:,} "
                    f"{'county' if in_state == 1 else 'counties'} ranked.** "
                    f"{summary['missing_in_area']:,} left out for missing data. "
                    f"{summary['ranked_outside_area']:,} ranked counties elsewhere are hidden by your state filter.")

    if not summary['ranked_in_area']:
        reasons = why_nothing_ranks(table, state, [f for f, w in weights.items() if w])
        st.warning(f'No county in {state} can be ranked with these weights. ' + ' '.join(reasons)
                   + ' Set that importance to 0 or choose another state.')
        return

    # the order comes from scoring.py's ranks, which are computed before any rounding
    shown = chart_data.displayed(table, result, min_jobs)
    in_area = result[result.eligible & result.in_area]
    where = f' in {STATE_NAMES[state]}' if state else ''
    if min_jobs:
        jobs = table.finance_insurance_jobs_2025.loc[in_area.index]
        no_count = int(jobs.isna().sum())
        hidden = f'{len(in_area) - len(shown):,}: counties with fewer than {min_jobs} finance and insurance jobs' + (
            f', or with no job count because BLS withholds it ({no_count:,})' if no_count else '')
        if not len(shown):
            st.warning(f'No ranked county{where} has at least {min_jobs} finance and insurance jobs. The switch hides all '
                       f'{len(in_area):,}; turn it off to see them.')
            return
        st.markdown(f'**Showing {len(shown):,} of {len(in_area):,} ranked '
                    f"{'county' if len(in_area) == 1 else 'counties'}{where}.** "
                    + (f'The switch hides {hidden}. Turn it off to see them.' if len(shown) < len(in_area)
                       else f'The switch hides none of them: every one has at least {min_jobs} jobs.'))
    else:
        st.markdown(f'**Showing {len(shown):,} ranked {"county" if len(shown) == 1 else "counties"}{where}.** '
                    f'The jobs switch is off, so counties with few finance and insurance jobs are included.')
    values = table.loc[shown.index]
    temperature = {AVERAGE: values.weather_month_average, VALUE_LABEL['weather']: values.weather_degrees_off}
    ranking = pd.DataFrame({
        **({'Rank in results': shown.results_rank} if state or min_jobs else {}),
        'Nationwide rank': shown.national_rank.astype(int),
        'County': shown.NAME,
        'State': shown.USPS,
        FIT: shown.fit,
        **(temperature if weights['weather'] else {}),  # beside the fit score while it counts, otherwise at the end
        PAY: values.finance_pay_2025,
        **({JOBS: values.finance_insurance_jobs_2025} if weights['jobs'] else {}),
        RENT: values.median_gross_rent_2020_2024,
        UNEMP: values.Unemployment_rate_2023,
        **({} if weights['weather'] else temperature),
    })
    formats = {FIT: '{:.2f}', **{VALUE_LABEL[f]: VALUE_FORMAT[f] for f in scoring.shown_factors(weights)},
               AVERAGE: '{:.2f}', VALUE_LABEL['weather']: '{:.2f}'}
    design.swipe_hint()
    st.dataframe(ranking.style.format(formats, na_rep='no data'), hide_index=True, width='stretch', height=560)
    scope = ' and '.join([*([f'in {STATE_NAMES[state]}'] if state else []),
                          *([f'with at least {min_jobs} finance and insurance jobs'] if min_jobs else [])])
    st.caption((f'Rank in results counts only the {len(shown):,} counties shown here ({scope}). Nationwide rank counts all '
                f"{summary['ranked_nationwide']:,} ranked counties and does not change, and neither does the fit score. "
                if scope else '') +
               'Rank 1 is the best fit. The order uses unrounded scores, so two counties can show the same fit and '
               'differ in rank. Finance pay: average annual pay of all private finance and insurance jobs in the '
               'county, 2025 (BLS QCEW), not an entry-level salary. Rent: median gross rent a month (rent plus utilities), 2020–2024 '
               'five-year estimate (U.S. Census Bureau ACS). '
               'Unemployment: annual rate, 2023 (BLS, from USDA Economic Research Service). Temperature: the countywide '
               'monthly mean for your month, averaged over 2016–2025 (NOAA).'
               + (' Finance and Insurance jobs: existing jobs at employers in that industry, 2025 average (BLS QCEW), not '
                  'job openings.' if weights['jobs'] else ''))


def chart_style() -> tuple:
    """Factor colors, text color and chart background. The page is always dark (.streamlit/config.toml), so the charts
    never fall back to light colors, whatever theme the visitor's browser reports."""
    return chart_data.COLORS['dark'], '#ecf7ff', '#07111f'

def weather_note(weights: dict) -> str:
    """Names the temperature settings under a chart that draws Weather Fit."""
    if not weights['weather']:
        return ''
    return f'Weather Fit uses your {scoring.MONTHS[month - 1]} target of {target}°F. '


def show_top_chart(table: pd.DataFrame, weights: dict, state, result: pd.DataFrame, min_jobs: int = 0) -> None:
    data = chart_data.top_counties(table, result, weights, state, min_jobs=min_jobs)
    where = f' in {state}' if state else ''
    needing = f' with at least {min_jobs} finance and insurance jobs' if min_jobs else ''
    if data.empty:
        st.subheader(f'Top counties{where}{needing}: where the fit score comes from', anchor='chart-top')
        st.info(f'No chart: no ranked county{where} has at least {min_jobs} finance and insurance jobs. Turn the switch off '
                'to see them.' if min_jobs and (result.eligible & result.in_area).any()
                else 'No chart: no county can be ranked with these choices.')
        return

    colors, ink, surface = chart_style()
    counties = data.drop_duplicates('GEOID')
    count = len(counties)
    eligible = len(chart_data.displayed(table, result, min_jobs))
    heading = (f'Top {count} counties{where}{needing}' if eligible > count
               else f"{'Only' if count < 10 else 'All'} {count} ranked {'county' if count == 1 else 'counties'}{where}{needing}")
    scoped = bool(state or min_jobs)
    st.subheader(f'{heading}: where the fit score comes from', anchor='chart-top')

    used = [f for f, w in weights.items() if w]
    labels = list(counties.label)
    y = alt.Y('label:N', sort=labels, title='County (rank in results · US rank)' if scoped else 'County (rank)',
              axis=alt.Axis(labelLimit=340, labelOverlap=False))
    scale = alt.Scale(domain=[0, 122])  # room past 100 for the fit score at the end of each bar
    tips = [alt.Tooltip('county:N', title='County'),
            alt.Tooltip('nationwide_rank:Q', title='Nationwide rank'),
            *([alt.Tooltip('results_rank:Q', title='Rank in results')] if scoped else []),
            alt.Tooltip('factor:N', title='Factor'),
            alt.Tooltip('value_text:N', title='Value'),
            alt.Tooltip('factor_score:Q', title='Factor score (0–100)', format='.2f'),
            alt.Tooltip('weight:Q', title='Weight'),
            alt.Tooltip('points:Q', title='Points toward fit', format='.2f'),
            alt.Tooltip('fit:Q', title='Fit score', format='.2f')]
    bars = alt.Chart(data).mark_bar(stroke=surface, strokeWidth=1).encode(
        y=y,
        x=alt.X('start:Q', scale=scale, title=['Fit score', '(points out of 100)'],
                axis=alt.Axis(values=list(range(0, 101, 20)))),
        x2='end:Q',
        color=alt.Color('factor:N', title='Points from',
                        scale=alt.Scale(domain=[NAMES[f] for f in used], range=[colors[f] for f in used]),
                        legend=alt.Legend(orient='top', columns=1)),
        tooltip=tips)
    totals = alt.Chart(counties).mark_text(align='left', dx=6, color='#ffffff', fontSize=12, fontWeight='bold').encode(
        y=y, x=alt.X('fit:Q', scale=scale), text=alt.Text('fit:Q', format='.2f'))
    st.altair_chart((bars + totals).properties(height=34 * count + 150).configure(background=surface, padding=14),
                    width='stretch')
    st.caption('Bar length is the fit score; each segment is weight × factor score ÷ sum of weights. Same order and ranks '
               f'as the table. Hover a segment for the raw value. {int(result.eligible.sum()):,} of {len(table):,} '
               f'counties have all values needed for these weights. {weather_note(weights)}'
               f'{chart_data.source_note(weights)}')
    with st.expander('Numbers behind this chart'):
        points = data.pivot(index='position', columns='factor', values='points')[[NAMES[f] for f in used]]
        shown = counties.set_index('position')
        numbers = pd.concat([shown[['label']].rename(columns={'label': 'County (rank)'}),
                             points.add_suffix(' points'), shown[['fit']].rename(columns={'fit': 'Fit score'})], axis=1)
        design.swipe_hint()
        st.table(numbers.set_index('County (rank)').style.format('{:.2f}'))


def show_pair_chart(table: pd.DataFrame, weights: dict, result: pd.DataFrame, picked: list, names: dict) -> None:
    data = chart_data.pair_scores(table, result, weights, picked, names)
    drawn = data.dropna(subset=['factor_score'])
    blank = data[data.factor_score.isna()]
    colors, ink, surface = chart_style()
    first, second = (names[geoid] for geoid in picked)
    factors = list(data.factor_label.unique())

    st.subheader('Factor scores before weighting', anchor='chart-pair')
    y = alt.Y('factor_label:N', sort=factors, scale=alt.Scale(domain=factors), title='Factor (weight)',
              axis=alt.Axis(labelLimit=260))
    offset = alt.YOffset('county:N', sort=[first, second], scale=alt.Scale(domain=[first, second]))
    x = alt.X('factor_score:Q', scale=alt.Scale(domain=[0, 112]), title=['Factor score (0–100)', 'before weighting'],
              axis=alt.Axis(values=list(range(0, 101, 20))))
    tips = [alt.Tooltip('county:N', title='County'),
            alt.Tooltip('factor:N', title='Factor'),
            alt.Tooltip('value_text:N', title='Value'),
            alt.Tooltip('factor_score:Q', title='Factor score (0–100)', format='.2f'),
            alt.Tooltip('weight:Q', title='Weight')]
    bars = alt.Chart(drawn).mark_bar().encode(
        y=y, yOffset=offset, x=x, tooltip=tips,
        color=alt.Color('factor:N', title='Factor',
                        scale=alt.Scale(domain=[NAMES[f] for f in scoring.shown_factors(weights)],
                                        range=[colors[f] for f in scoring.shown_factors(weights)]),
                        legend=alt.Legend(orient='top', columns=1)),
        opacity=alt.Opacity('county:N', title='County', scale=alt.Scale(domain=[first, second], range=[1.0, 0.45]),
                            legend=alt.Legend(orient='bottom', columns=1, symbolFillColor=ink, symbolStrokeColor=ink, labelLimit=280)))
    layers = [bars, alt.Chart(drawn).mark_text(align='left', dx=5, color='#ffffff', fontWeight='bold').encode(
        y=y, yOffset=offset, x=x, text=alt.Text('factor_score:Q', format='.2f'))]
    if not blank.empty:
        notes = blank.assign(note=blank.county + ': no data')
        layers.append(alt.Chart(notes).mark_text(align='left', dx=4, fontStyle='italic', color=ink).encode(
            y=y, yOffset=offset, x=alt.value(0), text='note:N'))
    st.altair_chart(alt.layer(*layers).properties(height=max(480, 120 * len(factors)))
                    .configure(background=surface, padding=14), width='stretch')
    no_fit = ' Every weight is 0, so there is no overall fit score or rank.' if not any(weights.values()) else ''
    st.caption(f'In each pair the top, solid bar is {first} and the faded bar is {second}. Higher is better on every '
               f'factor. {len(drawn)} of {len(data)} values are available; a missing value has no bar. Raw values and '
               f'units are in the table above and in the hover details.{no_fit} {weather_note(weights)}'
               f'{chart_data.source_note(weights)}')


def better_on(factor: str, values: list, names: list) -> str:
    """Which county has the better raw value, in the factor's direction."""
    if any(pd.isna(v) for v in values):
        return 'cannot compare'
    first, second = values
    if first == second:
        return 'Tie'
    higher_wins = scoring.FACTORS[factor][1] == 'higher'
    winner = names[0] if (first > second) == higher_wins else names[1]
    if VALUE_FORMAT[factor].format(first) == VALUE_FORMAT[factor].format(second):
        winner += ' (by less than the rounding shown)'
    return winner


def show_comparison(table: pd.DataFrame, weights: dict, state, result: pd.DataFrame, names: dict) -> None:
    st.header('Compare Counties', anchor='compare-counties')
    st.caption('Uses your weights from Preferences. The state filter does not limit which counties you can compare. '
               'Click a box and type to search.')
    options = sorted(names, key=names.get)
    left, right = st.columns(2)
    picked = [left.selectbox('First county', options, format_func=names.get, key='county_a'),
              right.selectbox('Second county', options, format_func=names.get, key='county_b')]
    if picked[0] == picked[1]:
        st.info('Choose two different counties to compare.')
        return

    index = [table.index[table.GEOID == geoid][0] for geoid in picked]
    county = [table.loc[i] for i in index]
    scored = [result.loc[i] for i in index]
    heading = [names[geoid] for geoid in picked]
    ranked_total = int(result.eligible.sum())
    rows = []

    def add(measure: str, cells: list, leader: str = '') -> None:
        rows.append([measure, *cells, leader])

    if state:
        add('State filter', [f'in {state}' if s.in_area else f'outside your {state} filter' for s in scored])
    def add_value(factor: str) -> None:
        values = [c[scoring.FACTORS[factor][0]] for c in county]
        add(VALUE_LABEL[factor], [NOT_AVAILABLE if pd.isna(v) else VALUE_FORMAT[factor].format(v) for v in values],
            better_on(factor, values, heading))

    def add_scores(factor: str) -> None:
        add(f'{NAMES[factor]} score (0–100)',
            [NOT_AVAILABLE if pd.isna(s[f'score_{factor}']) else f"{s[f'score_{factor}']:.2f}" for s in scored])
        add(f'{NAMES[factor]} points toward fit (weight {weights[factor]})',
            [NOT_AVAILABLE if pd.isna(s[f'contribution_{factor}']) else f"{s[f'contribution_{factor}']:.2f}"
             for s in scored])

    for factor in [f for f in scoring.FACTORS if f not in scoring.OPTIONAL]:
        add_value(factor)
        if factor == 'pay':
            add_value('jobs')
        add_scores(factor)
        if factor == 'pay' and weights['jobs']:
            add_scores('jobs')

    add(AVERAGE, [NOT_AVAILABLE if pd.isna(c.weather_month_average) else f'{c.weather_month_average:.2f}°F' for c in county])
    add_value('weather')
    if weights['weather']:
        add_scores('weather')

    both_ranked = all(s.eligible for s in scored)
    leader = 'cannot compare'
    if both_ranked:  # exact ranks, so equal ranks mean exactly equal fit scores
        first, second = (s.national_rank for s in scored)
        leader = 'Tie' if first == second else heading[0 if first < second else 1]
    add(FIT, [f'{s.fit:.2f}' if s.eligible else NOT_AVAILABLE for s in scored], leader)
    add('Nationwide rank',
        [f'{int(s.national_rank):,} of {ranked_total:,}' if s.eligible else NOT_AVAILABLE for s in scored])
    status = []
    for s in scored:
        if not any(weights.values()):
            status.append('no factor chosen')
        elif s.eligible:
            status.append('ranked')
        else:
            status.append('not ranked: missing ' + ', '.join(NAMES[f].lower() for f in s.missing.split(', ')))
    add('Eligibility', status)
    design.swipe_hint()
    st.table(pd.DataFrame(rows, columns=['Measure', *heading, 'Better on this']).set_index('Measure'))

    for c, name in zip(county, heading):
        for factor, (column, _) in scoring.FACTORS.items():
            if pd.isna(c[column]):
                effect = (f'Its weight is {weights[factor]}, so this county has no fit score or rank.' if weights[factor]
                          else 'Its weight is 0, so this does not affect eligibility.')
                what = {'jobs': 'finance job count', 'weather': 'average temperature'}.get(factor, NAMES[factor].lower())
                st.info(f'{name}: {what} is not available ({missing_reason(c, factor)}). {effect}')
    st.caption('Points are weight × factor score ÷ sum of weights and add up to the fit score, apart from rounding. '
               'Finance pay is the 2025 average for all private finance and insurance jobs in the county (BLS QCEW). '
               'Rent is the median gross rent a month, 2020–2024 (U.S. Census Bureau ACS). Unemployment is the 2023 annual rate '
               '(BLS, from USDA Economic Research Service). Finance and Insurance jobs is existing employment at employers in that '
               'industry, 2025 annual average (BLS QCEW), not job openings. Temperature is the countywide monthly mean for '
               'your month, averaged over 2016–2025 (NOAA); “Better” on degrees from target means closer to your target.')
    show_pair_chart(table, weights, result, picked, names)


def not_ranked_reason(county: pd.Series, row: pd.Series, weights: dict) -> str:
    """Why scripts/scoring.py gave this county no fit score or rank."""
    if not any(weights.values()):
        return 'every importance is 0'
    reasons = []
    for factor in row.missing.split(', '):
        what = {'jobs': 'finance job count', 'weather': 'average temperature'}.get(factor, NAMES[factor].lower())
        reasons.append(f'no {what} data ({missing_reason(county, factor)})')
    return ' and '.join(reasons)


@st.cache_resource
def load_shapes(path: str, version: str) -> tuple:
    """County shapes, their bounding boxes and the map's units. version changes with the file, so an updated app reads
    the new one."""
    collection = json.loads(Path(path).read_text(encoding='utf-8'))
    shapes, boxes = {}, {}
    for feature in collection['features']:
        geometry = feature['geometry']
        polygons = geometry['coordinates'] if geometry['type'] == 'MultiPolygon' else [geometry['coordinates']]
        xs, ys = zip(*(point for polygon in polygons for ring in polygon for point in ring))
        shapes[feature['GEOID']], boxes[feature['GEOID']] = geometry, (min(xs), min(ys), max(xs), max(ys))
    return shapes, boxes, collection['km_per_map_unit'], collection['inset_scale']


def map_view(boxes: list, km_per_unit: float, display_scale: int) -> tuple:
    """Place these counties at the largest scale allowed, or smaller if the screen is narrower than that.

    Returns the chart's width in pixels; its height and the projection's scale and translation, as Vega expressions of
    the width the chart actually gets; and the longer side of the map in pixels at the allowed scale.
    """
    left, bottom, right, top = (pick(side) for pick, side in zip((min, min, max, max), zip(*boxes)))
    km_per_pixel = display_scale * 0.0254 / 96 / 1000  # the ground one pixel covers at the largest scale allowed
    wide, tall, most = right - left, top - bottom, km_per_unit / km_per_pixel  # most: pixels per map unit
    # the whole area, with MAP_PAD pixels clear on every side, in the width the chart actually gets; the height follows
    scale = f'min({most:.6f}, (width - {2 * MAP_PAD}) / {wide:.2f})'
    height = f'{tall:.2f} * {scale} + {2 * MAP_PAD}'
    translate = f'[width / 2 - {(left + right) / 2:.2f} * {scale}, {MAP_PAD} + {top:.2f} * {scale}]'
    return max(MAP_MIN_WIDTH, int(wide * most) + 2 * MAP_PAD), height, scale, translate, max(wide, tall) * most


def map_class(fit: float) -> str:
    return next(label for floor, label in MAP_CLASSES if fit >= floor)


def pick_from_map(key: str) -> None:
    """A click or tap on the map fills the county picker."""
    chosen = st.session_state[key].selection.get('county') or []
    if chosen:
        st.session_state.map_county = chosen[0]['GEOID']
        # A new chart key empties the chart's selection, so clicking the same county later still counts.
        st.session_state.map_clicks = st.session_state.get('map_clicks', 0) + 1


def go(view: str) -> None:
    st.session_state.view = view


def pick_view(widget: str) -> None:
    """The depth rail (wide screens) and the menu (narrow screens) both land here."""
    st.session_state.view = st.session_state[widget]


def open_in_what_if(geoid: str) -> None:
    st.session_state.whatif_county = geoid
    go('What If?')


def compare_county(geoid: str) -> None:
    """Make it the first county. If it was the second, the old first county moves there."""
    if st.session_state.county_b == geoid:
        st.session_state.county_b = st.session_state.county_a
    st.session_state.county_a = geoid
    go('Compare')


def show_feeding_grounds(table: pd.DataFrame, weights: dict, state, result: pd.DataFrame, summary: dict,
                         names: dict) -> None:
    with st.container(key='feeding_head'):  # the squid and bubbles are drawn beside the heading, clear of the controls
        st.header('The Feeding Grounds', anchor='feeding-grounds')
    with st.container(key='state_bar'):  # the same state as in Preferences; the map frames it
        pick, reset = st.columns([4, 1], vertical_alignment='bottom')
        with pick:
            state_picker('state_map', 'State')
        reset.button('Show all', key='show_all', on_click=show_all_states, width='stretch')
    in_area = int(result.in_area.sum())
    if state is None:
        st.markdown(f'**Viewing:** {ALL_AREAS}. {summary["ranked_nationwide"]:,} of {in_area:,} counties ranked.')
    else:
        st.markdown(f'**Viewing:** {STATE_NAMES[state]} ({state}). {summary["ranked_in_area"]:,} of {in_area:,} '
                    f'{"county" if in_area == 1 else "counties"} ranked. Fit scores and nationwide ranks do not change '
                    f'with the state; the rank in {STATE_NAMES[state]} is shown separately.')
    st.caption(f"{'Every county' if state is None else f'Counties in {STATE_NAMES[state]}'}, colored by fit score under "
               'your choices in Preferences. Hover for details. Click or tap a county, or search for one under the map.')
    if summary['message']:
        st.info(f"{summary['message']} Until then every county is gray.")
    elif state and not summary['ranked_in_area']:
        reasons = why_nothing_ranks(table, state, [f for f, w in weights.items() if w])
        st.warning(f'No county in {STATE_NAMES[state]} can be ranked with these weights, so every county here is gray. '
                   + ' '.join(reasons) + ' Set that importance to 0 or choose another state.')

    picked = st.session_state.get('map_county')
    source = BOUNDARIES if state is None else BOUNDARIES_5M  # a single state is drawn closer, from the 1:5,000,000 file
    shapes, boxes, km_per_unit, insets = load_shapes(str(source), hashlib.sha256(source.read_bytes()).hexdigest())
    ranked_total = summary['ranked_nationwide']
    in_view = result[result.in_area]
    features = []
    for i, row in zip(in_view.index, in_view.itertuples()):
        ranked = bool(row.eligible)
        feature = {'type': 'Feature', 'geometry': shapes[row.GEOID], 'GEOID': row.GEOID,
                   'county': names[row.GEOID], 'level': map_class(row.fit) if ranked else UNRANKED,
                   'fit': f'{row.fit:.2f}' if ranked else 'none',
                   'rank': f'#{int(row.national_rank):,} of {ranked_total:,}' if ranked else 'not ranked',
                   'status': 'ranked' if ranked else not_ranked_reason(table.loc[i], result.loc[i], weights),
                   'picked': row.GEOID == picked}
        if state:
            feature['state_rank'] = f"#{int(row.area_rank):,} of {summary['ranked_in_area']:,}" if ranked else 'not ranked'
        features.append(feature)
    features.sort(key=lambda feature: feature['picked'])  # drawn last, so its outline is on top

    mode = 'dark'  # see chart_style
    surface = chart_style()[2]
    labels = [label for _, label in MAP_CLASSES] + [UNRANKED]
    swatch = '<span style="display:inline-block;width:0.8em;height:0.8em;margin-right:0.35em;background:{}"></span>'
    st.markdown('**Fit score (0–100):** ' + ' '.join(f'<span style="white-space:nowrap;margin-right:0.9em">{swatch.format(color)}{label}</span>'
                                                    for label, color in zip(labels, MAP_COLORS[mode])), unsafe_allow_html=True)
    data = alt.Data(values={'type': 'FeatureCollection', 'features': features},
                    format=alt.DataFormat(property='features', type='json'))
    tips = [alt.Tooltip('county:N', title='County'), alt.Tooltip('fit:N', title='Fit score'),
            alt.Tooltip('rank:N', title='Nationwide rank'),
            *([alt.Tooltip('state_rank:N', title=f'Rank in {state}')] if state else []),
            alt.Tooltip('status:N', title='Status')]
    # a shrunk inset (Alaska) shown by itself may be drawn larger by the same factor and stay within the scale
    # every county of the area frames the view, ranked or gray
    width, height, scale, translate, longest = map_view([boxes[g] for g in in_view.GEOID], km_per_unit / insets.get(state, 1),
                                                        MAP_SCALE if state is None else STATE_MAP_SCALE)
    chart = (alt.Chart(data).mark_geoshape()
             .encode(color=alt.Color('level:N', scale=alt.Scale(domain=labels, range=MAP_COLORS[mode]), legend=None),
                     stroke=alt.condition('datum.picked', alt.value(design.CORAL), alt.value(surface)),
                     strokeWidth=alt.condition('datum.picked', alt.value(3), alt.value(0.6 if state else 0.15)),
                     tooltip=tips)
             .project(type='identity', reflectY=True, scale={'expr': scale}, translate={'expr': translate})
             .add_params(alt.param(name='height', expr=height),
                         alt.selection_point(name='county', fields=['GEOID'], on='click', empty=False))
             .configure(background='transparent'))
    key = f"feeding_map_{st.session_state.get('map_clicks', 0)}"
    # a fixed width, shrinking on narrow screens, and no full-screen button: either could enlarge the map past its scale
    st.html('<style>.st-key-feeding_box [data-testid="stElementToolbar"] {display: none}</style>')
    with st.container(key='feeding_box', horizontal_alignment='center'):
        st.altair_chart(chart, width=width, key=key, on_select=lambda: pick_from_map(key), selection_mode='county')
    if longest < 40:
        st.caption(f'At the allowed scale, {state} is drawn very small. Use the search box below to pick a county.')

    chooser = st.container()  # the search box and county card sit right under the map; filled in below
    gray = in_view[~in_view.eligible]
    if len(gray) and not summary['message']:
        parts = []
        for factor in (f for f, w in weights.items() if w):
            blank = int(table.loc[gray.index, scoring.FACTORS[factor][0]].isna().sum())
            if blank:
                what = {'jobs': 'finance job count', 'weather': 'temperature'}.get(factor, NAMES[factor].lower())
                parts.append(f"{blank:,} {'lacks' if blank == 1 else 'lack'} {what} data")
        st.markdown(f"**{len(gray):,} gray {'county is' if len(gray) == 1 else 'counties are'} not ranked:** "
                    f"{', '.join(parts)}. A county can lack more than one. Hover or search one for its reason.")
    if state is None:
        scale_note = (f'the 1:20,000,000 file, drawn no larger than 1:{MAP_SCALE:,}, within the 1:20,000,000 limit Census sets '
                      'for it. Alaska, Hawaii and Puerto Rico are moved into insets and Alaska is shrunk')
    else:
        scale_note = (f'the 1:5,000,000 file for one state, drawn no larger than 1:{STATE_MAP_SCALE:,}, within the '
                      '1:5,000,000 limit Census sets for it')
    st.caption(f'Boundaries: U.S. Census Bureau 2025 cartographic boundary files; this view uses {scale_note}. Shapes are '
               'simplified for display only, so small counties are small: use the search box. '
               f'{chart_data.source_note(weights)}')

    with chooser:
        show_county_card(table, weights, state, result, summary, names)


def show_county_card(table: pd.DataFrame, weights: dict, state, result: pd.DataFrame, summary: dict,
                     names: dict) -> None:
    """The county search box and, once a county is picked, its card with the two hand-offs."""
    ranked_total = summary['ranked_nationwide']
    geoid = st.selectbox('Find a county', sorted(names, key=names.get), index=None, format_func=names.get,
                         key='map_county', placeholder='Type a county name')
    if geoid is None:
        return
    i = table.index[table.GEOID == geoid][0]
    row = result.loc[i]
    with st.container(border=True):
        st.markdown(f'**{names[geoid]}**')
        if row.eligible:
            line = f'Fit score **{row.fit:.2f}** · Nationwide rank **#{int(row.national_rank):,} of {ranked_total:,}**'
            if state and row.in_area:
                line += f" · Rank in {state} **#{int(row.area_rank):,} of {summary['ranked_in_area']:,}**"
            st.markdown(line)
        else:
            st.markdown(f'**Not ranked:** {not_ranked_reason(table.loc[i], row, weights)}.')
        if not row.in_area:
            st.caption(f'It is outside your {state} filter, so it is not drawn on the map.')
        left, right = st.columns(2)
        left.button('Open in What If?', key='open_whatif', on_click=open_in_what_if, args=(geoid,), width='stretch')
        right.button('Compare this county', on_click=compare_county, args=(geoid,), width='stretch')
        st.caption('Either button opens that view with this county chosen. Your preferences do not change.')


def reset_what_if() -> None:
    """Make the What If? trial a fresh copy of the current choices."""
    *weights, target, month = st.session_state.whatif_basis
    for factor, weight in zip(scoring.FACTORS, weights):
        st.session_state[f'whatif_weight_{factor}'] = weight
    st.session_state.whatif_target = target
    st.session_state.whatif_month = month


def scenario(table: pd.DataFrame, weights: dict, target: int, month: int, state, geoid: str) -> dict:
    """One side of What If?: the county's results under one set of choices, all from scripts/scoring.py."""
    scored = scoring.with_weather(table, target, month)
    result, _ = scoring.rank_counties(scored, weights, state)
    i = scored.index[scored.GEOID == geoid][0]
    return {'weights': weights, 'target': target, 'month': month, 'county': scored.loc[i], 'row': result.loc[i],
            'nationwide': set(result.GEOID[result.eligible]),
            'area': set(result.GEOID[result.eligible & result.in_area])}


def movement(before: float, after: float) -> str:
    places = int(before - after)
    if not places:
        return 'no change'
    return f"{'up' if places > 0 else 'down'} {abs(places):,} {'place' if abs(places) == 1 else 'places'}"


def show_what_if(table: pd.DataFrame, weights: dict, target: int, month: int, state, names: dict) -> None:
    """Current choices beside a trial copy. The trial has its own widgets and changes nothing else on the page."""
    st.header('What If?', anchor='what-if')
    st.caption('Pick a county and try different importance weights, target temperature or month. Nothing here changes '
               'your preferences or your Compare Counties picks.')
    geoid = st.selectbox('County to test', sorted(names, key=names.get), format_func=names.get, key='whatif_county')
    name = names[geoid]

    # the trial starts as a copy of the current choices, and starts over when they change
    basis = (*weights.values(), target, month)
    if st.session_state.get('whatif_basis') != basis:
        st.session_state.whatif_basis = basis
        reset_what_if()

    board = st.container()  # before-and-after ranks come first; filled in once the trial is scored
    left, right = st.columns(2)
    with left.container(border=True):
        st.markdown('**Current choices**')
        st.markdown('\n'.join(f'- {NAMES[f]} importance: **{w}**' for f, w in weights.items())
                    + f'\n- Target temperature: **{target}°F**\n- Month: **{scoring.MONTHS[month - 1]}**'
                    + f'\n- Area: **{state_label(state or NATIONWIDE)}** (used on both sides)')
        st.caption('Change these in Preferences.')
    with right.container(border=True):
        st.markdown('**Try a change**')
        trial_weights = {f: st.slider(f'{NAMES[f]} importance (trial)', 0, 5, key=f'whatif_weight_{f}')
                         for f in scoring.FACTORS}
        trial_target = st.slider('Target average temperature (°F, trial)', *scoring.TARGET_RANGE, key='whatif_target')
        trial_month = st.select_slider('Month (trial)', options=list(range(1, 13)),
                                       format_func=lambda m: scoring.MONTHS[m - 1], key='whatif_month')
        st.button('Reset to current choices', on_click=reset_what_if)

    sides = {'Current choices': scenario(table, weights, target, month, state, geoid),
             'Try a change': scenario(table, trial_weights, trial_target, trial_month, state, geoid)}
    now, trial = sides.values()
    both_ranked = bool(now['row'].eligible and trial['row'].eligible)

    for label, side in sides.items():
        if not any(side['weights'].values()):
            st.warning(f'{label}: every importance is 0, so no county is ranked. Choose at least one factor.')
        elif not side['row'].eligible:
            reasons = []
            for factor in side['row'].missing.split(', '):
                what = {'jobs': 'finance job count', 'weather': 'average temperature'}.get(factor, NAMES[factor].lower())
                reasons.append(f'no {what} data ({missing_reason(side["county"], factor)}) while its importance is '
                               f'{side["weights"][factor]}')
            st.warning(f'{label}: {name} is not ranked. It has ' + ' and '.join(reasons) + '.')

    # each scope is a pool of its own: nationwide, and the filtered state when the county is in it
    scopes = [('nationwide', 'nationwide', 'national_rank')]
    if state and now['row'].in_area:
        scopes.insert(0, (f'in {state}', 'area', 'area_rank'))
    elif state:
        st.info(f'{name} is outside your {state} filter, so it has no rank in {state}. The nationwide rank is shown.')
    for where, pool, column in scopes:
        a, b = now[pool], trial[pool]
        if a == b:
            if both_ranked:
                before, after = int(now['row'][column]), int(trial['row'][column])
                moved = (f'stays at #{before:,} {where}' if before == after
                         else f'moves {movement(before, after)} {where}, from #{before:,} to #{after:,}')
                st.markdown(f'**{name} {moved}**, among the same {len(a):,} counties.')
        elif any(now['weights'].values()) and any(trial['weights'].values()):
            ranks = (f' {name} is #{int(now["row"][column]):,} of {len(a):,} with current choices and '
                     f'#{int(trial["row"][column]):,} of {len(b):,} with your change.' if both_ranked else '')
            st.info(f'**The pool of ranked counties changed {where}:** {len(a):,} with current choices and {len(b):,} '
                    f'with your change ({len(a - b):,} drop out, {len(b - a):,} come in).{ranks} A county is ranked only '
                    'if it has data for every factor with an importance above 0. The two ranks are positions in '
                    'different groups, so no rank movement is shown.')

    tiles = []
    for where, pool, column in scopes:
        ranks = [f'#{int(s["row"][column]):,}' if s['row'].eligible else 'not ranked' for s in (now, trial)]
        moved, way = '', 'flat'
        if now[pool] != trial[pool]:
            moved = 'different counties ranked, so no movement is shown'
        elif both_ranked:
            moved = movement(now['row'][column], trial['row'][column])
            way = {'u': 'up', 'd': 'down'}.get(moved[0], 'flat')
        title = 'Nationwide rank' if pool == 'nationwide' else f'Rank in {state}'
        tiles.append((f'{name}: {title}', *ranks, moved, way))
    with board:
        design.rank_board(tiles)

    rows = []

    def add(measure: str, cells: list, change: str = '') -> None:
        rows.append([measure, *cells, change])

    def change(values: list, ok: bool) -> str:
        if not ok:
            return ''
        # the difference between the two numbers as shown, so the row adds up for the reader
        difference = round(float(values[1]), 2) - round(float(values[0]), 2)
        return 'no change' if abs(difference) < 0.005 else f'{difference:+.2f}'

    def add_rank(title: str, pool: str, column: str) -> None:
        cells = []
        for side in sides.values():
            row = side['row']
            cells.append(f'outside your {state} filter' if pool == 'area' and not row.in_area
                         else f'#{int(row[column]):,}' if row.eligible else 'not ranked')
        comparable = both_ranked and now[pool] == trial[pool] and (pool != 'area' or now['row'].in_area)
        moved = (movement(now['row'][column], trial['row'][column]) if comparable
                 else 'pool changed' if now[pool] != trial[pool] else '')
        add(title, cells, moved)
        counted = 'Counties ranked in ' + state if pool == 'area' else 'Counties ranked nationwide'
        add(counted, [f'{len(side[pool]):,}' for side in sides.values()],
            'same counties' if now[pool] == trial[pool] else 'different counties')

    add('Month and target',
        [f'{scoring.MONTHS[side["month"] - 1]}, {side["target"]}°F' for side in sides.values()])
    fits = [side['row'].fit for side in sides.values()]
    add(FIT, [f'{side["row"].fit:.2f}' if side['row'].eligible else 'not ranked' for side in sides.values()],
        change(fits, both_ranked))
    if state:
        add_rank(f'Rank in {state}', 'area', 'area_rank')
    add_rank('Nationwide rank', 'nationwide', 'national_rank')
    for factor in scoring.FACTORS:
        points = [side['row'][f'contribution_{factor}'] for side in sides.values()]
        add(f'{NAMES[factor]} points toward fit',
            [f'{value:.2f} (importance {side["weights"][factor]})' if side['row'].eligible
             else f'not ranked (importance {side["weights"][factor]})' for value, side in zip(points, sides.values())],
            change(points, both_ranked))
    for title, field in (('Average temperature that month', 'weather_month_average'),
                         ('Degrees from target', 'weather_degrees_off')):
        values = [side['county'][field] for side in sides.values()]
        add(title, [NOT_AVAILABLE if pd.isna(v) else f'{v:.2f}°F' for v in values],
            change(values, not any(pd.isna(v) for v in values)))

    design.swipe_hint()
    st.table(pd.DataFrame(rows, columns=['Measure', *sides, 'Change']).set_index('Measure'))
    st.caption(f'Results for {name}. Points are importance × factor score ÷ the sum of the importances, and add up to '
               'the fit score apart from rounding. Changing a weight, the temperature or the month in Preferences '
               'starts the trial again from your new choices.')


def look_alike(result: pd.DataFrame) -> str:
    """One example of two neighbors in the ranking that show the same fit but have different ranks."""
    ranked = result[result.eligible].sort_values('national_rank')
    shown = ranked.fit.map('{:.2f}'.format)
    first = ranked[(shown == shown.shift(-1)) & (ranked.national_rank != ranked.national_rank.shift(-1))]
    if first.empty:
        return ''
    a = first.iloc[0]
    b = ranked.iloc[ranked.index.get_loc(first.index[0]) + 1]
    return (f' With Chase the Bag, {a.NAME}, {a.USPS} (#{int(a.national_rank):,}) and {b.NAME}, {b.USPS} '
            f'(#{int(b.national_rank):,}) both show {a.fit:.2f}.')


def show_methodology(table: pd.DataFrame, weights: dict) -> None:
    """How This Works. Every count, score and fit below is computed with scripts/scoring.py."""
    counts, sizes = scoring.factor_counts(table)
    shown, size, heat = scoring.shown_factors(weights), weights['jobs'], weights['weather']
    # the worked example follows the two optional sliders
    chase = {**scoring.PRESETS['Chase the Bag'], 'jobs': size, 'weather': heat}
    no_temperature = table.weather_noaa_code.isna()
    temperature_gaps = table.USPS[no_temperature].value_counts()
    elsewhere = table[no_temperature & ~table.USPS.isin(['PR', 'CT'])]
    matched = table.weather_match.value_counts()
    example, _ = scoring.rank_counties(table, chase)
    base_example, _ = scoring.rank_counties(table, scoring.PRESETS['Chase the Bag'])
    _, all_active = scoring.rank_counties(table, {factor: int(factor in shown) for factor in scoring.FACTORS})
    dallas = table.index[table.GEOID == '48113'][0]
    benton = table.index[table.GEOID == '05007'][0]
    job_ratio = table.finance_insurance_jobs_2025[dallas] / table.finance_insurance_jobs_2025[benton]
    job_gap = 100 * (counts['jobs'][dallas] - counts['jobs'][benton]) / sizes['jobs']
    blanks = {factor: int(table[column].isna().sum()) for factor, (column, _) in scoring.FACTORS.items()}
    pay_status = table.finance_pay_status.value_counts()
    rates = table.Unemployment_rate_2023.value_counts()

    st.header('How This Works')

    st.subheader('Data sources')
    design.swipe_hint()
    st.table(pd.DataFrame(
        [['Finance pay', 'U.S. Bureau of Labor Statistics (BLS), Quarterly Census of Employment and Wages (QCEW), annual '
          'averages, private Finance and Insurance', '2025', 'Average pay, US dollars a year', 'Higher', '2026-12-10'],
         ['Market Size (optional)', 'BLS QCEW annual averages, private Finance and Insurance (same file as finance pay)',
          '2025', 'Finance and Insurance jobs, annual average of monthly employment', 'Higher', '2026-12-10'],
         ['Median gross rent', 'U.S. Census Bureau, American Community Survey (ACS) five-year estimates, table B25064',
          '2020–2024', 'Median rent plus utilities, US dollars a month', 'Lower', '2026-12-11'],
         ['Unemployment', 'BLS Local Area Unemployment Statistics (LAUS), as published by the USDA Economic Research '
          'Service', '2023 annual', 'Percent of the civilian labor force', 'Lower', '2026-11-12'],
         ['Weather Fit (optional)', 'NOAA National Centers for Environmental Information, nClimDiv county monthly average '
          'temperature', '2016–2025, average of ten years for each month', 'Degrees Fahrenheit from your target',
          'Closer to your target', '2026-12-11']],
        columns=['Factor', 'Publisher and dataset', 'Data period', 'Units', 'Better when', 'Downloaded']).set_index('Factor'))
    st.markdown(
        '- Finance pay and job counts: [QCEW data files](https://www.bls.gov/cew/downloadable-data-files.htm), '
        '[field definitions](https://www.bls.gov/cew/about-data/downloadable-file-layouts/annual/naics-based-annual-layout.htm), '
        '[what QCEW counts](https://www.bls.gov/opub/hom/cew/concepts.htm), '
        '[why some values are withheld](https://www.bls.gov/cew/questions-and-answers.htm)\n'
        '- Median gross rent: [table B25064 on data.census.gov](https://data.census.gov/table/ACSDT5Y2024.B25064), '
        '[the file used](https://www2.census.gov/programs-surveys/acs/summary_file/2024/table-based-SF/data/5YRData/), '
        '[Census article on gross rent](https://www.census.gov/library/stories/2026/01/housing-costs.html)\n'
        '- Unemployment: [USDA county data downloads](https://www.ers.usda.gov/data-products/county-level-data-sets/county-level-data-sets-download-data) '
        '(file data as of January 31, 2025), '
        '[USDA documentation](https://www.ers.usda.gov/data-products/county-level-data-sets/documentation), '
        '[BLS definition of the unemployment rate](https://www.bls.gov/opub/hom/lau/concepts.htm)\n'
        '- Temperature: [NOAA county data files](https://www.ncei.noaa.gov/pub/data/cirs/climdiv/) '
        '(`climdiv-tmpccy-v1.0.0-20261207`), '
        '[record layout and state codes](https://www.ncei.noaa.gov/pub/data/cirs/climdiv/county-readme.txt), '
        '[county code crosswalk](https://www.ncei.noaa.gov/pub/data/cirs/climdiv/county-to-climdivs.txt)\n'
        '- County names and codes: U.S. Census Bureau 2025 county gazetteer\n'
        '- Map boundaries: U.S. Census Bureau [2025 county cartographic boundary file]'
        '(https://www2.census.gov/geo/tiger/GENZ2025/shp/cb_2025_us_county_20m.zip), 1:20,000,000, boundaries as of '
        'January 1, 2025, downloaded 2026-12-10. For display only, not for measuring areas or locating addresses.')
    st.markdown(
        'Finance pay is the average annual pay of private Finance and Insurance jobs **located in the county**. It covers '
        'workers at all experience levels, full and part time, so it is **not an entry-level salary**.')
    st.markdown(
        '**Finance and Insurance jobs** counts existing employment at employers in that industry, located in the county: '
        'filled jobs, full or part time, averaged over 2025. It is **not job openings**. It includes non-finance roles at '
        'those employers and leaves out finance roles at other employers. Compare Counties always shows the count. The '
        '**Market Size** slider starts at 0; turn it up to let the count affect the ranking.')

    st.markdown(
        '**Weather Fit** compares your target temperature with each county’s **2016–2025 average** for the month you pick. '
        'Each year’s value is one **countywide monthly mean**: a single figure for the whole county and month, covering '
        'days and nights. It is not an afternoon high, and towns or hills inside a county can differ. The ten values are '
        'averaged only when all ten exist. This is not NOAA’s official 30-year normal.\n\n'
        'How distance becomes a score:\n'
        '1. **Degrees from target** = the county’s average minus your target, ignoring the sign.\n'
        f"2. **Weather score** = the percent of the {sizes['weather']:,} counties with temperature data that are the same "
        'distance from your target or farther.\n'
        '3. Equal distances get equal scores, so 3° too warm and 3° too cool tie.\n\n'
        'It is a preference, not a filter: no county is removed for being too hot or too cold. The **Weather Fit** '
        'importance starts at 0. Above 0, changing the target or the month changes fit scores and ranks.')

    st.subheader('Your weights and the fit score')
    presets = '; '.join(f"**{name}** sets pay {w['pay']}, rent {w['rent']}, unemployment {w['unemp']}"
                        for name, w in scoring.PRESETS.items())
    jobs_line = f"- Market Size: counties with that many jobs or fewer, out of the {sizes['jobs']:,} with a job count.\n"
    heat_line = (f"- Weather Fit: counties at least that far from your target, out of the {sizes['weather']:,} with "
                 'temperature data.\n')
    formula = ' + '.join(f'{name} weight × {name} score' for name in
                         [{'pay': 'pay', 'rent': 'rent', 'unemp': 'unemployment', 'jobs': 'market size',
                           'weather': 'weather'}[f] for f in shown])
    st.markdown(
        'Each slider says how much a factor matters, from 0 (not used) to 5. A factor’s share of the result is its weight '
        f'divided by the sum of the weights. {presets}. All three leave Market Size and Weather Fit at 0. A new visit starts '
        f'on **{next(iter(scoring.PRESETS))}**, nationwide. Moving any importance slider switches the preset to Custom.\n\n'
        'Each county first gets a **factor score** from 0 to 100: the percent of counties whose value is the same as the '
        'county’s **or worse**.\n'
        f"- Pay: counties with pay at or below it, out of the {sizes['pay']:,} with pay data.\n"
        f"- Rent: counties with rent at or above it, out of the {sizes['rent']:,} with rent data.\n"
        f"- Unemployment: counties with a rate at or above it, out of the {sizes['unemp']:,} with a rate.\n"
        f"{jobs_line if size else ''}{heat_line if heat else ''}\n"
        'Each factor uses its own group of counties, including some that cannot be ranked because another value is '
        'missing. Counties with equal values get equal scores, and all of them are counted. For example, '
        f'{int(rates.max()):,} counties share an unemployment rate of {rates.idxmax():.1f}%. The best value scores 100. The '
        'lowest score is the percent of counties tied for worst, so it is never 0. Factor scores do not change when you '
        'move an importance slider or pick a state. Only the weather score changes with your target temperature and '
        'month.\n\n'
        f'**Fit score = ({formula}) ÷ sum of the weights.** If every weight is 0, there is no ranking.')

    extras = ([f'Market Size {size}'] if size else []) + (
        [f'Weather Fit {heat} ({scoring.MONTHS[month - 1]}, {target}°F)'] if heat else [])
    st.markdown('**Worked example: Dallas County, TX with Chase the Bag' + (f" plus {' and '.join(extras)}" if extras else '')
                + '**')
    rows, parts, total = [], [], 0.0
    for factor in shown:
        column, better = scoring.FACTORS[factor]
        score = round(100 * counts[factor][dallas] / sizes[factor], 2)
        side = 'at or below' if better == 'higher' else 'at or above'
        rows.append([NAMES[factor], VALUE_FORMAT[factor].format(table[column][dallas]),
                     f'{int(counts[factor][dallas]):,} of {sizes[factor]:,} are {side} it', f'{score:.2f}',
                     str(chase[factor]), f'{chase[factor] * score:.2f}'])
        parts.append(f'{chase[factor]} × {score:.2f}')
        total += chase[factor] * score
    design.swipe_hint()
    st.table(pd.DataFrame(rows, columns=['Factor', 'Value', 'Counties', 'Score', 'Weight', 'Weight × score'])
             .set_index('Factor'))
    st.markdown(f"{' + '.join(parts)} = {total:.2f}, and {total:.2f} ÷ {sum(chase.values())} = "
                f'**{example.fit[dallas]:.2f}**, the fit score. It ranks #{int(example.national_rank[dallas]):,} of '
                f'{int(example.eligible.sum()):,} counties nationwide.')

    st.subheader('Missing data')
    st.markdown(
        'A missing value is never treated as zero. A county is left out only when it lacks a value for a factor you gave a '
        'weight above 0. A factor set to 0 leaves no one out.\n\n'
        f"**Example, with all {({3: 'three', 4: 'four', 5: 'five'})[len(shown)]} factors active:** "
        f"{all_active['ranked_nationwide']:,} of {len(table):,} counties can be "
        'ranked. The count changes when you turn a factor on or off.\n\n'
        f"**Temperature coverage:** {int(no_temperature.sum())} of {len(table):,} counties have none: "
        f"{int(temperature_gaps.get('PR', 0))} in Puerto Rico (NOAA’s county file does not cover it), "
        f"{int(temperature_gaps.get('CT', 0))} Connecticut planning regions (NOAA uses the former counties) and "
        f"{', '.join(elsewhere.NAME + ', ' + elsewhere.USPS)}. With Weather Fit above 0 they are left out; at 0 nothing "
        f"changes. Counties are matched by code: {int(matched.get('NOAA crosswalk', 0)):,} with NOAA’s crosswalk and "
        f"{int(matched.get('NOAA county code rule', 0))} with NOAA’s county code rule (30 in Alaska, 5 in Hawaii, and one "
        'each in Louisiana, Virginia and Washington).')

    st.subheader('Nationwide rank and state rank')
    st.markdown(
        '**Nationwide rank** compares a county with every county that can be ranked under your weights. **Rank in a state** '
        'compares it only with the ranked counties there. Picking a state narrows what the table shows; fit scores and '
        'nationwide ranks stay the same. Rank 1 is the best fit.\n\n'
        'Ranks use the unrounded scores, so two counties can show the same fit and still have different ranks.'
        + look_alike(base_example))

    st.subheader('Read the results with care')
    st.markdown(
        '- **The years differ.** Pay is from 2025, rent is a 2020–2024 five-year estimate, unemployment is from 2023 and '
        'temperature is a 2016–2025 average. '
        'Later revisions by the publishers are not included.\n'
        '- **Pay is an industry average.** It includes bonuses and similar pay, and a few very high earners can raise it. '
        'It leaves out government and self-employed work, and finance roles at companies in other industries.\n'
        '- **Small counties can rank high.** A county with only a handful of private Finance and Insurance jobs can '
        'score well. Rankings (the table and the Top 10 chart) therefore lists only counties with at least '
        f'{MIN_JOBS} such jobs unless you turn that switch off. The switch changes neither fit scores nor nationwide '
        'ranks, and the map, Compare Counties and What If? still include every ranked county. Compare Counties shows the '
        'job count, and the Market Size slider can give it weight.\n'
        f"- **Pay and job counts are often unavailable.** BLS withholds both for {int(pay_status.get('suppressed', 0)):,} counties to protect "
        f"employers’ confidentiality, including Washington, DC, and has no row for {int(pay_status.get('no BLS row', 0)):,} "
        'more.\n'
        '- **Rent is a survey estimate.** It is the median that renters paid, including utilities, over 2020–2024. It can '
        'differ from today’s asking rents and is not the price of a one-bedroom. The Census Bureau could not compute it '
        f"for {blanks['rent']:,} of {len(table):,} counties.\n"
        '- **Rent is less certain in small counties.** The survey’s margin of error can be large and is not used in the '
        'score. For example, Cottle County, TX shows \\$264 with a margin of plus or minus \\$171.\n'
        f"- **Unemployment is missing for {blanks['unemp']:,} counties,** including Connecticut’s planning regions.\n"
        '- **Scores show order, not distance.** A score says how many counties are the same or worse, not how large the '
        f'difference is. Dallas County has about {job_ratio:.0f} times Benton County’s finance jobs, but its Market Size '
        f'score is only {job_gap:.0f} points higher.\n'
        '- **Much is not measured.** Taxes, home prices, other living costs, commuting and safety are not included.')


table = load_table(data_version())
county_names = dict(zip(table.GEOID, table.NAME + ', ' + table.USPS))
if 'preset' not in st.session_state:
    st.session_state.preset = next(iter(scoring.PRESETS))
    apply_preset()
for key, geoid in DEFAULT_COUNTIES.items():
    st.session_state.setdefault(key, geoid)
st.session_state.setdefault('weather_target', scoring.DEFAULT_TARGET)
st.session_state.setdefault('weather_month', scoring.DEFAULT_MONTH)

st.session_state.setdefault('state', NATIONWIDE)
st.session_state.setdefault('view', 'Home')
st.session_state.setdefault('min_jobs', True)  # the Rankings jobs switch starts on
# A control that is not drawn in the current view would lose its value. Writing each one back keeps it, so
# preferences, county picks and trial settings survive moving between views.
for key in list(st.session_state):
    if key.startswith(('weight_', 'whatif_', 'weather_')) or key in ('preset', 'state', 'county_a', 'county_b',
                                                                       'map_county', 'map_clicks', 'min_jobs'):
        st.session_state[key] = st.session_state[key]

# the visitor's choices, read before any view is drawn so every view scores the same way
weights = {factor: st.session_state[f'weight_{factor}'] for factor in scoring.FACTORS}
target, month = st.session_state.weather_target, st.session_state.weather_month
state = None if st.session_state.state == NATIONWIDE else st.session_state.state
table = scoring.with_weather(table, target, month)
VALUE_LABEL['weather'] = f'Degrees from {target}°F'
AVERAGE = f'{scoring.MONTHS[month - 1]} average, 2016–2025 (°F)'
result, summary = scoring.rank_counties(table, weights, state)


def weights_line() -> str:
    total = sum(weights.values())
    if not total:
        return '**Weights in use:** none, so no county is ranked.'
    return '**Weights in use:** ' + ' · '.join(
        f'{NAMES[f]} {w} ({w / total:.1%})' if w else f'{NAMES[f]} 0 (not used)' for f, w in weights.items())


def show_home() -> None:
    with st.container(key='home_actions'):
        left, right = st.columns(2)
        left.button('Set my priorities', key='home_priorities', on_click=go, args=('Preferences',), width='stretch')
        right.button('Explore the map', key='home_map', on_click=go, args=('The Feeding Grounds',), width='stretch')
        st.caption(f"The {st.session_state.preset} preset is on to start. You can change it in Preferences at any time.")


def show_preferences() -> None:
    st.header('What matters most to you?', anchor='preferences')
    st.radio('Preset', [*scoring.PRESETS, CUSTOM], key='preset', on_change=apply_preset, horizontal=True)
    st.markdown(f'Active preset: **{st.session_state.preset}**. The sliders show its weights, from 0 (not used) to 5. '
                'Move any of them to make your own.')
    for column, factor in zip(st.columns(len(scoring.FACTORS)), scoring.FACTORS):
        column.slider(f'{NAMES[factor]} importance', 0, 5, key=f'weight_{factor}', on_change=mark_custom,
                      help=SLIDER_HELP[factor])
    with st.container(border=True, key='weather_box'):
        st.markdown('**Weather Fit**: your ideal temperature. Raise **Weather Fit importance** above to let it affect the '
                    'ranking.')
        st.slider('Target average temperature (°F)', *scoring.TARGET_RANGE, key='weather_target')
        st.select_slider('Month', options=list(range(1, 13)), format_func=lambda m: scoring.MONTHS[m - 1],
                         key='weather_month')
    state_picker('state_prefs')
    st.markdown(weights_line())
    st.button('See my rankings', key='to_rankings', on_click=go, args=('Rankings',))


def show_rankings() -> None:
    st.header('Rankings', anchor='rankings')
    st.caption(f"{weights_line().replace('**', '')}. Change the weights in Preferences.")
    with st.container(key='rank_bar'):  # the same state as in Preferences and The Feeding Grounds
        pick, reset, jobs = st.columns([3, 1.2, 3.4], vertical_alignment='bottom')
        with pick:
            state_picker('state_rankings', 'State')
        reset.button('Show all', key='show_all_rankings', on_click=show_all_states, width='stretch')
        jobs.toggle(f'At least {MIN_JOBS} finance and insurance jobs', key='min_jobs',
                    help='Hides counties with fewer private Finance and Insurance jobs (BLS QCEW, 2025 average) than this, and '
                         'counties where BLS withholds the count. It changes only this Rankings table and the Top 10 chart. '
                         'Fit scores and nationwide ranks stay the same, and the map, Compare Counties and What If? still '
                         'include every ranked county.')
    min_jobs = MIN_JOBS if st.session_state.min_jobs else 0
    st.caption(f"The switch applies to Rankings only (the table and the Top 10 chart). {'On: ' if min_jobs else 'Off: '}"
               + (f'counties need at least {MIN_JOBS} private finance and insurance jobs to be listed. '
                  if min_jobs else 'every ranked county is listed. ')
               + 'Fit scores and nationwide ranks never change with it or with the state.')
    show_ranking(table, weights, state, result, summary, min_jobs)
    show_top_chart(table, weights, state, result, min_jobs)


view = st.session_state.view
# the rail (wide screens) and the menu (narrow screens) always show the current view
st.session_state.nav_rail = st.session_state.nav_menu = view
design.page_header(view)
with st.container(key='nav_rail_box'):
    st.radio('Depth', design.VIEWS, key='nav_rail', on_change=pick_view, args=('nav_rail',), label_visibility='collapsed')
with st.container(key='nav_menu_box'):
    st.selectbox('Go to', design.VIEWS, key='nav_menu', on_change=pick_view, args=('nav_menu',),
                 label_visibility='collapsed')

if view == 'Home':
    show_home()
elif view == 'Preferences':
    show_preferences()
elif view == 'Rankings':
    show_rankings()
elif view == 'The Feeding Grounds':
    show_feeding_grounds(table, weights, state, result, summary, county_names)
elif view == 'Compare':
    show_comparison(table, weights, state, result, county_names)
elif view == 'What If?':
    show_what_if(table, weights, target, month, state, county_names)
else:
    show_methodology(table, weights)

if st.session_state.get('shown_view') != view:  # a newly chosen view starts at its top
    st.session_state.shown_view = view
    design.scroll_to_top()
