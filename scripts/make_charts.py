"""Save the two Sharkonomics charts as pictures, each with a data file of the numbers drawn.

Run from the project folder (needs matplotlib, which the website itself does not use):
    .venv\\Scripts\\python.exe scripts\\make_charts.py
Add --market-size N (1 to 5) to save a second pair, with that Market Size weight, named *_marketsizeN.
Add --weather N (1 to 5) for a pair with Weather Fit at that weight, with --target F (default 65) and --month M
(1 to 12, default 7), named *_weatherN_<target>F_<month>.

Fixed settings, so the files can be reproduced:
    preset    Chase the Bag (pay 5, rent 2, unemployment 1)
    state     Nationwide (no state filter)
    compare   Benton County, AR (05007) and Dallas County, TX (48113)

Writes output/charts/sharkonomics_top10.png/.csv and output/charts/sharkonomics_compare.png/.csv.
"""
import sys
import textwrap
from pathlib import Path

import matplotlib

matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Patch

import chart_data
import scoring

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'output' / 'charts'
PRESET = 'Chase the Bag'
COMPARE = ['05007', '48113']
COLORS = chart_data.COLORS['light']
TARGET, MONTH = scoring.DEFAULT_TARGET, scoring.DEFAULT_MONTH


def option(name: str, default: int) -> int:
    return int(sys.argv[sys.argv.index(name) + 1]) if name in sys.argv else default


def settings(weights: dict) -> str:
    extra = f", Market Size {weights['jobs']}" if weights['jobs'] else ''
    if weights['weather']:
        extra += f", Weather Fit {weights['weather']} for {scoring.MONTHS[MONTH - 1]} with a {TARGET}°F target"
    return f'Settings: {PRESET} (pay 5, rent 2, unemployment 1{extra}), nationwide.'


def suffix(weights: dict) -> str:
    size = f"_marketsize{weights['jobs']}" if weights['jobs'] else ''
    return size + (f"_weather{weights['weather']}_{TARGET}F_{MONTH:02d}" if weights['weather'] else '')


def finish(fig, ax, caption: str, path: Path) -> None:
    ax.set_xlim(0, 112)
    ax.set_xticks(range(0, 101, 20))
    ax.spines[['top', 'right']].set_visible(False)
    ax.xaxis.grid(True, color='#e5e5e5', linewidth=0.8)
    ax.set_axisbelow(True)
    wrapped = textwrap.fill(caption, 160)
    fig.text(0.01, 0.01, wrapped, fontsize=8, color='#555555', va='bottom', parse_math=False)  # dollar signs are money
    bottom = (len(wrapped.splitlines()) * 0.135 + 0.2) / fig.get_figheight()
    fig.tight_layout(rect=(0, bottom, 1, 1))
    fig.savefig(path, dpi=160)
    plt.close(fig)


def report(name: str, data, value: str, note: str) -> None:
    print(f'{name}: {len(data)} marks, smallest {data[value].min():.4f}, largest {data[value].max():.4f}; '
          f'value axis 0 to 112; {note}')


def top_chart(table, result, weights) -> None:
    data = chart_data.top_counties(table, result, weights)
    counties = data.drop_duplicates('GEOID')
    gap = (data.groupby('GEOID').points.sum() - counties.set_index('GEOID').fit).abs().max()
    if gap > 1e-9:
        raise SystemExit(f'Stopped: segments do not add up to the fit score (largest gap {gap}).')

    fig, ax = plt.subplots(figsize=(11, 6.6))
    for factor, part in data.groupby('factor_key', sort=False):
        ax.barh(part.position, part.points, left=part.start, color=COLORS[factor], height=0.68, edgecolor='white',
                linewidth=1.5, label=chart_data.NAMES[factor])
    for _, row in counties.iterrows():
        ax.text(row.fit + 0.8, row.position, f'{row.fit:.2f}', va='center', fontsize=9)
    ax.set_yticks(counties.position, counties.label)
    ax.invert_yaxis()
    ax.set_xlabel('Fit score (points out of 100)')
    ax.set_ylabel('County (nationwide rank)')
    ax.set_title(f'Top {len(counties)} counties: where the fit score comes from', loc='left', pad=28)
    ax.legend(title=None, loc='lower left', bbox_to_anchor=(0, 1.0), ncols=5, frameon=False)
    finish(fig, ax, f'{settings(weights)} Bar length is the fit score; each segment is weight × factor score ÷ sum of weights. '
                    f'{int(result.eligible.sum()):,} of {len(table):,} counties have all values needed. '
                    f'{chart_data.source_note(weights)}', OUT / f'sharkonomics_top10{suffix(weights)}.png')
    data.drop(columns=['factor_key', 'label', 'state_rank', 'results_rank']).to_csv(OUT / f'sharkonomics_top10{suffix(weights)}.csv', index=False)
    report('top10', data, 'points', f'category axis {counties.label.iloc[0]} to {counties.label.iloc[-1]}')
    print(f'       bar totals {counties.fit.min():.4f} to {counties.fit.max():.4f}; largest gap to fit {gap:.1e}')


def compare_chart(table, result, weights) -> None:
    names = dict(zip(table.GEOID, table.NAME + ', ' + table.USPS))
    data = chart_data.pair_scores(table, result, weights, COMPARE, names)
    drawn = data.dropna(subset=['factor_score'])
    factors = list(data.factor_label.unique())

    fig, ax = plt.subplots(figsize=(11, 5.6))
    for _, row in data.iterrows():
        y = factors.index(row.factor_label) + (-0.2 if row.order == 1 else 0.2)
        if row.notna().factor_score:
            ax.barh(y, row.factor_score, height=0.36, color=COLORS[row.factor_key], alpha=1.0 if row.order == 1 else 0.45)
            ax.text(row.factor_score + 0.8, y, f'{row.factor_score:.2f}', va='center', fontsize=9)
        else:
            ax.text(1, y, f'{row.county}: no data', va='center', fontsize=9, style='italic')
    ax.set_yticks(range(len(factors)), factors)
    ax.invert_yaxis()
    ax.set_xlabel('Factor score (0–100, before weighting)')
    ax.set_ylabel('Factor (weight)')
    ax.set_title(f'Factor scores before weighting: {names[COMPARE[0]]} and {names[COMPARE[1]]}', loc='left', pad=46)
    handles = [Patch(color=COLORS[f], label=chart_data.NAMES[f]) for f in scoring.shown_factors(weights)]
    first = ax.legend(handles=handles, loc='lower left', bbox_to_anchor=(0, 1.065), ncols=len(handles), frameon=False)
    ax.add_artist(first)
    ax.legend(handles=[Patch(color='#555555', alpha=a, label=names[g]) for g, a in zip(COMPARE, (1.0, 0.45))],
              loc='lower left', bbox_to_anchor=(0, 1.0), ncols=2, frameon=False)
    values = '; '.join(f'{names[g]}: ' + ', '.join(
        r.value_text if r.factor_key == 'jobs' else f'{r.factor.lower()} {r.value_text}' for r in data[data.GEOID == g].itertuples()) for g in COMPARE)
    finish(fig, ax, f'{settings(weights)} Higher is better on every factor. {len(drawn)} of {len(data)} values available. '
                    f'Raw values — {values}. {chart_data.source_note(weights)}', OUT / f'sharkonomics_compare{suffix(weights)}.png')
    drawn.drop(columns=['factor_key', 'factor_label']).to_csv(OUT / f'sharkonomics_compare{suffix(weights)}.csv', index=False)
    report('compare', drawn, 'factor_score', f'category axis {factors[0]} to {factors[-1]}')


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    global TARGET, MONTH
    TARGET, MONTH = option('--target', scoring.DEFAULT_TARGET), option('--month', scoring.DEFAULT_MONTH)
    table = scoring.with_weather(scoring.load_counties(ROOT / 'data_clean' / 'sharkonomics_counties.csv'), TARGET, MONTH)
    weights = {**scoring.PRESETS[PRESET], 'jobs': option('--market-size', 0), 'weather': option('--weather', 0)}
    result, _ = scoring.rank_counties(table, weights)
    top_chart(table, result, weights)
    compare_chart(table, result, weights)


if __name__ == '__main__':
    main()
