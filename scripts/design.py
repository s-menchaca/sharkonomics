"""Look and layout of Sharkonomics: the banner, the depth rail, the page styles and the What If? rank board.

The lettering and the shark are drawn here from small pixel grids. No data or scoring happens in this file.
"""
import base64
import math
from html import escape
from pathlib import Path

import streamlit as st

CYAN, CORAL = '#22d3ee', '#ff6f61'  # CORAL is also the shadow under the title
FONT = Path(__file__).resolve().parent.parent / 'assets' / 'sharkpixel.ttf'  # made by scripts/build_pixel_font.py

LETTERS = {
    'S': ['.####', '#....', '#....', '.###.', '....#', '....#', '####.'],
    'H': ['#...#', '#...#', '#...#', '#####', '#...#', '#...#', '#...#'],
    'A': ['.###.', '#...#', '#...#', '#####', '#...#', '#...#', '#...#'],
    'R': ['####.', '#...#', '#...#', '####.', '#.#..', '#..#.', '#...#'],
    'K': ['#...#', '#..#.', '#.#..', '##...', '#.#..', '#..#.', '#...#'],
    'O': ['.###.', '#...#', '#...#', '#...#', '#...#', '#...#', '.###.'],
    'N': ['#...#', '##..#', '##..#', '#.#.#', '#..##', '#..##', '#...#'],
    'M': ['#...#', '##.##', '#.#.#', '#.#.#', '#...#', '#...#', '#...#'],
    'I': ['#####', '..#..', '..#..', '..#..', '..#..', '..#..', '#####'],
    'C': ['.####', '#....', '#....', '#....', '#....', '#....', '.####'],
}
# facing left; # body, o belly, e eye
SHARK = [
    '...................##...................',
    '..................###...................',
    '.................####.................##',
    '................#####................##.',
    '..............########..............###.',
    '.........###################.......###..',
    '.....############################.####..',
    '..####e###############################..',
    '##################################.###.',
    '.ooo##########################.......###',
    '...ooooooooooo########ooooooo..........#',
    '......oooooooo####oooo..................',
    '...............####.....................',
    '................###.....................',
]


def _svg(width: float, height: float, body: str) -> str:
    """An SVG as an image address, so the page needs no extra files."""
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width * 10}" '
           f'height="{height * 10}" shape-rendering="crispEdges">{body}</svg>')
    return 'data:image/svg+xml;base64,' + base64.b64encode(svg.encode()).decode()


def _cells(rows: list, colors: dict, left: float = 0, top: float = 0) -> str:
    return ''.join(f'<rect x="{left + x}" y="{top + y}" width="1.02" height="1.02" fill="{colors[cell]}"/>'
                   for y, row in enumerate(rows) for x, cell in enumerate(row) if cell in colors)


CLOUD = [
    '......####..........',
    '....########..##....',
    '..##############....',
    '.##################.',
    '####################',
    'oooooooooooooooooooo',
]
BUOY = [
    '.....y.....',
    '.....m.....',
    '....mmm....',
    '...ccccc...',
    '...cwwwc...',
    '..ccccccc..',
    '..wwwwwww..',
    '.ccccccccc.',
    'ddddddddddd',
]
SHRIMP = [
    '..........a...a.',
    '.....cccc..a.a..',
    '...cccccccc.a...',
    '..ccpccpcccc....',
    '.ccpccpccpccec..',
    '.cpc.....ccccc..',
    '.ccc....l.l.l...',
    '..cc............',
    '.cccc...........',
    '.c..c...........',
]


FIN = [  # dorsal fin cutting the surface
    '.......#......',
    '.......##.....',
    '......###.....',
    '......####....',
    '.....#####....',
    '.....######...',
    '....#######...',
    '....########..',
    '...##########.',
    '..############',
    'wwwwwwwwwwwwww',
    '.ww..ww..ww..w',
]
TOOTH = [  # shark tooth, point up
    '....##....',
    '....##....',
    '...####...',
    '...####...',
    '..######..',
    '..######..',
    '.########.',
    '.########.',
    '.###..###.',
]
SHARK_SMALL = [
    '.......#......',
    '.....####....#',
    '..#e#######.##',
    '##############',
    '.oooooooooo##.',
    '.....##.......',
]


SQUID = [  # an original squid, mantle up; # body, f fins, p light spots, e eyes
    '.....##.....',
    '....#pp#....',
    '...######...',
    '..########..',
    '.f#p####p#f.',
    '.ff######ff.',
    '...######...',
    '...#e##e#...',
    '...######...',
    '..#.#..#.#..',
    '..#.#..#.#..',
    '.#..#..#..#.',
    '.#.#....#.#.',
    '#..#....#..#',
]
BUBBLES = [  # a trail rising from the squid toward the heading; o ring, i dot
    '.................',
    '..........ooo....',
    '.i.......o...o...',
    '.........o...o...',
    '..........ooo....',
    '......oo.........',
    '......oo.........',
    '.................',
    '.......i.....ooo.',
    '.............o.o.',
    '..i...........ooo',
    '.................',
    '.................',
    '.................',
]


def _squid_scene() -> str:
    """Bubbles on the left, the squid on the right: one picture drawn beside The Feeding Grounds heading."""
    rows = [bubbles + '.' + squid for bubbles, squid in zip(BUBBLES, SQUID)]
    colors = {'#': '#b69cf0', 'f': '#8a6fd6', 'p': '#e3d6ff', 'e': '#07111f', 'o': '#bdf2ff', 'i': '#bdf2ff'}
    return _svg(len(rows[0]), len(rows), _cells(rows, colors))


def _sonar_shark() -> list:
    """A small shark inside a ring, drawn on a 21 by 21 grid."""
    grid = [['.'] * 21 for _ in range(21)]
    for y in range(21):
        for x in range(21):
            if 9 <= math.hypot(x - 10, y - 10) < 10.3:
                grid[y][x] = '+'
    for dy, row in enumerate(SHARK_SMALL):
        for dx, cell in enumerate(row):
            if cell != '.':
                grid[7 + dy][3 + dx] = cell
    return [''.join(row) for row in grid]


def _art(rows: list, colors: dict) -> str:
    return _svg(len(rows[0]), len(rows), _cells(rows, colors))


def _steps(fill: str, foam: str) -> str:
    """One tile of a stepped pixel waterline; the page repeats it sideways."""
    steps = [(0, 8), (8, 4), (16, 0), (32, 4), (40, 8), (48, 12)]
    body = ''.join(f'<rect x="{x}" y="{y}" width="{next_x - x}" height="{20 - y}" fill="{fill}"/>'
                   f'<rect x="{x}" y="{y}" width="{next_x - x}" height="3" fill="{foam}"/>'
                   for (x, y), next_x in zip(steps, [x for x, _ in steps[1:]] + [64]))
    return _svg(64, 20, body)

def _title() -> str:
    word = 'SHARKONOMICS'
    layers = ''.join(_cells(LETTERS[letter], {'#': color}, 6 * i + shift, shift)
                     for color, shift in ((CORAL, 0.5), (CYAN, 0)) for i, letter in enumerate(word))
    return _svg(6 * len(word), 8, layers)


def _shark() -> str:
    return _svg(len(SHARK[0]), len(SHARK), _cells(SHARK, {'#': '#2b6f95', 'o': '#b9dbe8', 'e': CORAL}))


# the water behind each view, from the top of the screen to the bottom: shallow teal to blue-black
VIEWS = ['Home', 'Preferences', 'Rankings', 'The Feeding Grounds', 'Compare', 'What If?', 'How This Works']
WATER = {'Home': ('#0e6074', '#07293f'), 'Preferences': ('#0e6074', '#07293f'), 'Rankings': ('#0b5468', '#06283d'),
         'The Feeding Grounds': ('#06182c', '#041224'), 'Compare': ('#05162a', '#041020'),
         'What If?': ('#030d1d', '#020914'), 'How This Works': ('#04101f', '#01060d')}
HOME_TEXT = ('Sharkonomics ranks U.S. counties for a finance graduate by finance pay, rent and unemployment, plus '
             'optional job-market size and weather, weighted by what you care about.')
DITHER ='repeating-conic-gradient(rgba(190,240,255,.045) 0 25%, transparent 0 50%) 0 0 / 6px 6px'
SCANLINES = 'repeating-linear-gradient(0deg, rgba(255,255,255,.16) 0 1px, transparent 1px 4px)'
# square corners cut in two pixel steps
NOTCHED = ('polygon(0 8px, 4px 8px, 4px 4px, 8px 4px, 8px 0, calc(100% - 8px) 0, calc(100% - 8px) 4px, '
           'calc(100% - 4px) 4px, calc(100% - 4px) 8px, 100% 8px, 100% calc(100% - 8px), '
           'calc(100% - 4px) calc(100% - 8px), calc(100% - 4px) calc(100% - 4px), calc(100% - 8px) calc(100% - 4px), '
           'calc(100% - 8px) 100%, 8px 100%, 8px calc(100% - 4px), 4px calc(100% - 4px), 4px calc(100% - 8px), '
           '0 calc(100% - 8px))')


def _style(view: str) -> str:
    top, bottom = WATER[view]
    font = base64.b64encode(FONT.read_bytes()).decode()
    squid = _squid_scene()
    shrimp = _art(SHRIMP,{'c': CORAL, 'p': '#ffa79d', 'e': '#07111f', 'a': '#ffa79d', 'l': CORAL})
    headings = '[data-testid="stHeading"] h2, [data-testid="stHeading"] h3[id^="chart-"]'
    icons = ''.join(
        f'[data-testid="stHeading"] h2#{name} {{ padding-left: 5.6rem !important; background-image: url({art}); '
        f'background-repeat: no-repeat; background-position: 1.25rem 50%; background-size: {size} auto; '
        'image-rendering: pixelated; }\n'
        for name, art, size in (
            ('feeding-grounds', _art(FIN, {'#': '#8fd3ea', 'w': '#35D8F2'}), '3.3rem'),
            ('compare-counties', _art(TOOTH, {'#': '#fff4d6'}), '2.6rem'),
            ('what-if', _art(_sonar_shark(), {'+': '#35D8F2', '#': '#8fd3ea', 'o': '#e6f6fb', 'e': CORAL}), '3.4rem')))
    return f"""
@font-face {{ font-family: 'Sharkpixel'; src: url(data:font/ttf;base64,{font}) format('truetype'); }}
:root {{ --padl: 14rem; --padr: 4rem; }}
@media (max-width: 899px) {{ :root {{ --padl: 1.2rem; --padr: 1.2rem; }} }}
@media (max-width: 640px) {{ :root {{ --padl: .9rem; --padr: .9rem; }} }}
.stApp {{ background: {DITHER}, linear-gradient(180deg, {top}, {bottom}); }}
[data-testid="stHeader"], [data-testid="stToolbar"] {{ background: transparent; pointer-events: none; }}
[data-testid="stHeader"] button, [data-testid="stHeader"] a {{ pointer-events: auto; }}
[data-testid="stToolbarActions"], [data-testid="stMainMenu"], [data-testid="stAppDeployButton"] {{
  background: rgba(7,17,31,.85); border-radius: 4px; }}
[data-testid="stMainBlockContainer"] {{ padding: 0 var(--padr) 6rem var(--padl) !important; }}
[data-testid="stMain"] {{ overflow-x: hidden; }}
.sk-top {{ position: relative; isolation: isolate; padding: 58px 0 38px; }}
.sk-sky {{ position: absolute; z-index: -1; top: 0; bottom: 0; left: calc(-1 * var(--padl)); right: calc(-1 * var(--padr));
  background: {SCANLINES}, {DITHER}, linear-gradient(180deg, #8fd8e8, #d4f3f2); }}
.sk-sky img {{ position: absolute; image-rendering: pixelated; }}
.sk-cloud1 {{ left: 5%; top: 14px; width: 120px; }}
.sk-cloud2 {{ left: 36%; top: 26px; width: 70px; }}
.sk-cloud3 {{ left: 63%; top: 9px; width: 140px; }}
.sk-cloud4 {{ left: -30px; top: 120px; width: 100px; }}
.sk-cloud5 {{ right: -24px; top: 82px; width: 110px; }}
.sk-buoy {{ right: 7%; bottom: 12px; width: 44px; z-index: 2; }}
.sk-wave {{ position: absolute; left: 0; right: 0; bottom: 0; height: 20px;
  background: url({_steps('#0e6074', '#effcff')}) repeat-x bottom left / 64px 20px; }}
.sk-hero {{ display: flex; align-items: center; justify-content: space-between; gap: 1rem; padding: .6rem 1.4rem .9rem;
  border: 2px solid {CYAN}; border-radius: 4px; box-shadow: 6px 6px 0 rgba(4,20,40,.35);
  background: repeating-linear-gradient(0deg, rgba(255,255,255,.04) 0 1px, transparent 1px 4px),
              linear-gradient(180deg, #0f3357, #040b16); }}
.sk-copy {{ flex: 1; min-width: 0; }}
.sk-hero .sk-kicker {{ margin: 0 0 .4rem; color: {CORAL}; font: 700 .95rem monospace; letter-spacing: .1em; }}
.sk-hero h1 {{ margin: 0; padding: 0; line-height: 0; }}
.sk-hero h1 img {{ width: min(34rem, 100%); }}
.sk-hero .sk-tag {{ margin: .7rem 0 0; color: #fff; font-size: 1.35rem; font-weight: 600; line-height: 1.3; }}
.sk-shark {{ width: min(18rem, 30%); }}
.sk-hero .sk-desc {{ margin: .6rem 0 0; max-width: 40rem; color: #dcecf5; font-size: 1.05rem; line-height: 1.5; }}
.sk-top.compact {{ padding-bottom: 32px; }}
.sk-top.compact .sk-kicker, .sk-top.compact .sk-tag, .sk-top.compact .sk-desc {{ display: none; }}
.sk-top.compact .sk-hero {{ padding: .5rem 1rem .6rem; }}
.sk-top.compact .sk-hero h1 img {{ width: min(20rem, 100%); }}
.sk-top.compact .sk-shark {{ width: min(9rem, 28%); }}
.st-key-home_actions {{ max-width: 40rem; margin-top: 1.6rem; }}
.st-key-to_rankings button, .st-key-to_rankings button:hover, .st-key-to_rankings button:focus,
.st-key-to_rankings button:active {{ background: {CORAL} !important; border-color: {CORAL} !important;
  color: #0b1220 !important; }}
.st-key-home_priorities button, .st-key-home_priorities button:hover, .st-key-home_priorities button:focus,
.st-key-home_priorities button:active {{ background: {CORAL} !important; border: 2px solid {CORAL} !important;
  color: #0b1220 !important; }}
.st-key-home_map button, .st-key-home_map button:hover, .st-key-home_map button:focus, .st-key-home_map button:active {{
  background: rgba(4,18,32,.75) !important; border: 2px solid {CYAN} !important; color: #fff !important; }}
.st-key-home_priorities button, .st-key-home_map button {{ min-height: 3.6rem; }}
.st-key-home_priorities button p, .st-key-home_map button p {{ font-size: 1.15rem; font-weight: 700; }}
.st-key-home_priorities button:hover, .st-key-home_map button:hover {{ filter: brightness(1.12); }}
.st-key-home_priorities button:focus-visible, .st-key-home_map button:focus-visible {{ outline: 3px solid #fff; }}
.st-key-nav_rail_box {{ position: fixed; z-index: 100; top: 4.2rem; left: 1rem; width: 11.8rem; padding: .6rem .6rem .7rem;
  background: rgba(5,13,26,.95); border: 2px solid {CYAN}; clip-path: {NOTCHED}; }}
.st-key-nav_rail_box::before {{ content: 'DEPTH'; display: block; padding: .2rem .8rem .5rem; color: {CORAL};
  font: 400 16px 'Sharkpixel', monospace; letter-spacing: .12em; }}
.st-key-nav_rail_box [role="radiogroup"] {{ flex-direction: column; gap: .25rem; }}
.st-key-nav_rail_box label {{ width: 100%; min-height: 2.9rem; margin: 0; padding: .5rem .8rem; cursor: pointer;
  border-left: 6px solid transparent; border-radius: 2px; align-items: center; }}
.st-key-nav_rail_box label > div > div:first-child {{ display: none; }}
.st-key-nav_rail_box label p {{ color: #c8dbe8; font-size: 1.05rem; line-height: 1.25; }}
.st-key-nav_rail_box label:hover {{ background: #0d2a44; }}
.st-key-nav_rail_box label[data-selected="true"], .st-key-nav_rail_box label:has(input:checked) {{
  background: #123f5c; border-left-color: {CORAL}; }}
.st-key-nav_rail_box label[data-selected="true"] p, .st-key-nav_rail_box label:has(input:checked) p {{
  color: #fff4d6; font-weight: 700; }}
.st-key-nav_rail_box label:has(input:focus-visible) {{ outline: 2px solid #fff; outline-offset: -2px; }}
.st-key-nav_menu_box {{ display: none; }}
@media (max-width: 899px) {{
  .st-key-nav_rail_box {{ display: none; }}
  .st-key-nav_menu_box {{ display: block; position: fixed; z-index: 100; top: .55rem; left: .7rem; width: min(17rem, calc(100vw - 9rem));
    padding: .3rem .45rem; background: rgba(5,13,26,.95); border: 2px solid {CYAN}; clip-path: {NOTCHED}; }}
  .st-key-nav_menu_box [data-baseweb="select"] {{ min-height: 2.6rem; }}
  .st-key-nav_menu_box [data-baseweb="select"] * {{ font-weight: 700; font-size: 1.05rem; }}
}}{headings}, [data-testid="stHeading"] h2 *, [data-testid="stHeading"] h3[id^="chart-"] * {{
  font-family: 'Sharkpixel', monospace !important; font-weight: 400 !important; letter-spacing: 0;
  color: #fff4d6 !important; }}
{headings} {{ display: inline-block; width: auto; background: #08111f; padding: .6rem 1.1rem !important;
  margin: .2rem 0; clip-path: {NOTCHED}; }}
[data-testid="stHeading"]:has(h2), [data-testid="stHeading"]:has(h3[id^="chart-"]) {{
  filter: drop-shadow(5px 5px 0 {CORAL}); }}
[data-testid="stHeading"] {{ margin-bottom: .6rem; }}
{icons}[data-testid="stHeading"] h2 {{ font-size: 2rem; line-height: 1.4; }}
[data-testid="stHeading"] h3[id^="chart-"] {{ font-size: 1.5rem; line-height: 1.5; }}
[data-testid="stCaptionContainer"], [data-testid="stCaptionContainer"] p {{ color: #c3d9e8 !important; opacity: 1; }}
[data-testid="stTable"] table {{ background: #0a1830; }}
.st-key-weather_box {{ background: rgba(4,18,32,.62); }}
.st-key-preset [role="radiogroup"] {{ gap: .5rem; }}
.st-key-preset [role="radiogroup"] label {{ border: 1px solid #2b5f80; border-radius: 4px; background: #0b1a30;
  padding: .45rem .9rem; margin: 0; }}
.st-key-preset [role="radiogroup"] label:has(input:checked) {{ border-color: {CYAN}; background: #103a52;
  box-shadow: 0 0 10px rgba(34,211,238,.35); }}
.st-key-feeding_head {{ flex-direction: row !important; flex-wrap: nowrap; align-items: center; justify-content: flex-start;
  gap: .9rem; }}
.st-key-feeding_head > [data-testid="stElementContainer"] {{ width: auto; flex: 0 1 auto; min-width: 0; }}
.st-key-feeding_head::after {{ content: ''; flex: 0 0 auto; width: 9.375rem; height: 4.375rem; pointer-events: none;
  image-rendering: pixelated; background: url({squid}) no-repeat left center / contain; }}
.st-key-feeding_box {{ position: relative; border: 1px solid {CYAN}; border-radius: 6px; padding: .6rem;
  background: linear-gradient(90deg, transparent calc(50% - 1px), rgba(34,211,238,.14) 50%, transparent calc(50% + 1px)),
    linear-gradient(0deg, transparent calc(50% - 1px), rgba(34,211,238,.14) 50%, transparent calc(50% + 1px)),
    repeating-radial-gradient(circle at 50% 50%, transparent 0 69px, rgba(34,211,238,.16) 70px 71px),
    radial-gradient(circle at 50% 50%, #0b2942, #040c18 75%); }}
.st-key-feeding_box::after {{ content: ''; display: none; position: absolute; right: 1.1rem; bottom: .6rem; width: 48px;
  height: 30px; pointer-events: none; image-rendering: pixelated; background: url({shrimp}) no-repeat center / contain; }}
@media (min-width: 1200px) {{ .st-key-feeding_box {{ padding-bottom: 2.9rem; }}
  .st-key-feeding_box::after {{ display: block; }} }}  /* the shrimp swims in a strip under the map, never over a county */
.st-key-open_whatif button, .st-key-open_whatif button:hover, .st-key-open_whatif button:focus,
.st-key-open_whatif button:active {{ background: {CORAL} !important; border-color: {CORAL} !important;
  color: #0b1220 !important; }}
.st-key-open_whatif button:hover {{ filter: brightness(1.1); }}
.st-key-open_whatif button:focus-visible {{ outline: 3px solid #fff; }}
.st-key-open_whatif button p {{ font-weight: 700; }}
.sk-board {{ border: 2px solid {CYAN}; border-radius: 6px; background: #0a1a2f; padding: .8rem 1.1rem; }}
.sk-row {{ display: flex; flex-wrap: wrap; align-items: flex-end; gap: .3rem 1.4rem; padding: .35rem 0; }}
.sk-scope {{ flex: 0 0 100%; color: {CORAL}; font: 700 .78rem monospace; letter-spacing: .2em;
  text-transform: uppercase; }}
.sk-rank small {{ display: block; color: #9db8cc; font-size: .8rem; }}
.sk-rank b {{ font-size: 2.1rem; line-height: 1.15; color: #fff; }}
.sk-trial b {{ color: {CORAL}; }}
.sk-move {{ padding-bottom: .5rem; }}
.sk-arrow {{ padding-bottom: .4rem; font-size: 1.6rem; color: {CYAN}; }}
.sk-move {{ font-weight: 700; font-size: 1.05rem; }}
.sk-up {{ color: {CYAN}; }} .sk-down {{ color: {CORAL}; }} .sk-flat {{ color: #b7c9d9; }}
.sk-swipe {{ display: none; }}
@media (max-width: 640px) {{
  [data-testid="stMainBlockContainer"] {{ padding-left: .9rem; padding-right: .9rem; }}
  .sk-top {{ padding: 52px 0 40px; }}
  .sk-hero {{ flex-direction: column; align-items: stretch; padding: .4rem .8rem .6rem; gap: .2rem; }}
  .sk-hero .sk-tag {{ font-size: 1.1rem; margin-top: .5rem; }}
  .sk-hero .sk-kicker {{ font-size: .85rem; letter-spacing: .04em; }}
  .st-key-feeding_head {{ gap: .5rem; }}
  .st-key-feeding_head::after {{ width: 5.625rem; height: 2.625rem; }}
  .sk-shark {{ width: 7rem; align-self: flex-end; margin-top: -.4rem; }}
  .sk-cloud2, .sk-cloud4, .sk-cloud5 {{ display: none; }}
  .sk-cloud1 {{ width: 80px; }}
  .sk-cloud3 {{ left: 44%; width: 90px; }}
  .sk-buoy {{ width: 34px; }}
  [data-testid="stHeading"] h2 {{ font-size: 1.5rem; }}
  [data-testid="stHeading"] h2#feeding-grounds, [data-testid="stHeading"] h2#compare-counties,
  [data-testid="stHeading"] h2#what-if {{ padding-left: 3.8rem !important; background-position: .8rem 50%;
    background-size: 2.4rem auto; }}
  [data-testid="stHeading"] h3[id^="chart-"] {{ font-size: 1rem; line-height: 1.7; }}
  {headings} {{ padding: .5rem .7rem !important; }}
  .sk-swipe {{ display: block; margin: 0; color: #5ee2f5; font-size: .85rem; font-weight: 600; }}
  [data-testid="stTable"] {{ overflow-x: auto; }}
  [data-testid="stTable"] table {{ min-width: 34rem; }}
  .sk-rank b {{ font-size: 1.7rem; }}
}}
"""


def page_header(view: str) -> None:
    """Page styles and the banner: the full welcome on Home, a slimmer one on every other view."""
    st.html(f'<style>{_style(view)}</style>')
    home = view == 'Home'
    cloud = _art(CLOUD, {'#': '#ffffff', 'o': '#c4e9f1'})
    buoy = _art(BUOY, {'y': '#ffd66b', 'm': '#33506b', 'c': CORAL, 'w': '#ffffff', 'd': '#8f3b3b'})
    sky = ''.join(f'<img class="sk-cloud{i}" src="{cloud}" alt="">' for i in range(1, 6))
    st.html(f'<div class="sk-top{"" if home else " compact"}"><div class="sk-sky">{sky}'
            f'<img class="sk-buoy" src="{buoy}" alt=""><div class="sk-wave"></div></div><div class="sk-hero">'
            '<div class="sk-copy"><p class="sk-kicker">Dive into life after graduation.</p>'
            f'<h1><img src="{_title()}" alt="Sharkonomics"></h1>'
            '<p class="sk-tag">Where should a finance graduate live?</p>'
            f'<p class="sk-desc">{HOME_TEXT}</p></div>'
            f'<img class="sk-shark" src="{_shark()}" alt=""></div></div>')


def scroll_to_top() -> None:
    """Start a newly chosen view at its top."""
    st.html('<script>document.querySelector(\'[data-testid="stMain"]\').scrollTo(0, 0);</script>',
            unsafe_allow_javascript=True)

def swipe_hint() -> None:
    """Shown only on narrow screens, above a table that is wider than they are."""
    st.html('<p class="sk-swipe">Swipe the table sideways to see more &#8594;</p>')


def rank_board(rows: list) -> None:
    """Before-and-after ranks in large type. Each row is (scope, current, trial, change, 'up', 'down' or 'flat')."""
    arrows = {'up': '&#9650; ', 'down': '&#9660; ', 'flat': ''}
    st.html('<div class="sk-board">' + ''.join(
        f'<div class="sk-row"><span class="sk-scope">{escape(scope)}</span>'
        f'<span class="sk-rank"><small>Current</small><b>{escape(before)}</b></span><span class="sk-arrow">&#8594;</span>'
        f'<span class="sk-rank sk-trial"><small>Your change</small><b>{escape(after)}</b></span>'
        f'<span class="sk-move sk-{way}">{arrows[way]}{escape(change)}</span></div>'
        for scope, before, after, change, way in rows) + '</div>')