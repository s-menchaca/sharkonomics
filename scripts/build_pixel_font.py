"""Build assets/sharkpixel.ttf, the pixel heading font, from 5 x 7 grids drawn for Sharkonomics.

Run on this computer after changing a letter:  .venv\\Scripts\\python.exe scripts\\build_pixel_font.py
It needs fontTools, which only this build step uses. The site just reads the finished font file.
"""
from pathlib import Path

from fontTools.fontBuilder import FontBuilder
from fontTools.pens.ttGlyphPen import TTGlyphPen

OUT = Path(__file__).resolve().parent.parent / 'assets' / 'sharkpixel.ttf'
UNIT = 100  # font units per pixel; a letter is 5 pixels wide, 7 tall, with 1 pixel of space

# each row is 5 pixels, written as one number from 0 to 31 (16 is the left-most pixel)
GRIDS = {
    'A': (14, 17, 17, 31, 17, 17, 17), 'B': (30, 17, 17, 30, 17, 17, 30), 'C': (15, 16, 16, 16, 16, 16, 15),
    'D': (30, 17, 17, 17, 17, 17, 30), 'E': (31, 16, 16, 30, 16, 16, 31), 'F': (31, 16, 16, 30, 16, 16, 16),
    'G': (15, 16, 16, 23, 17, 17, 15), 'H': (17, 17, 17, 31, 17, 17, 17), 'I': (31, 4, 4, 4, 4, 4, 31),
    'J': (7, 2, 2, 2, 2, 18, 12), 'K': (17, 18, 20, 24, 20, 18, 17), 'L': (16, 16, 16, 16, 16, 16, 31),
    'M': (17, 27, 21, 21, 17, 17, 17), 'N': (17, 25, 25, 21, 19, 19, 17), 'O': (14, 17, 17, 17, 17, 17, 14),
    'P': (30, 17, 17, 30, 16, 16, 16), 'Q': (14, 17, 17, 17, 21, 18, 13), 'R': (30, 17, 17, 30, 20, 18, 17),
    'S': (15, 16, 16, 14, 1, 1, 30), 'T': (31, 4, 4, 4, 4, 4, 4), 'U': (17, 17, 17, 17, 17, 17, 14),
    'V': (17, 17, 17, 17, 17, 10, 4), 'W': (17, 17, 17, 21, 21, 27, 17), 'X': (17, 17, 10, 4, 10, 17, 17),
    'Y': (17, 17, 10, 4, 4, 4, 4), 'Z': (31, 1, 2, 4, 8, 16, 31),
    '0': (14, 17, 19, 21, 25, 17, 14), '1': (4, 12, 4, 4, 4, 4, 14), '2': (14, 17, 1, 2, 4, 8, 31),
    '3': (30, 1, 1, 14, 1, 1, 30), '4': (2, 6, 10, 18, 31, 2, 2), '5': (31, 16, 30, 1, 1, 17, 14),
    '6': (6, 8, 16, 30, 17, 17, 14), '7': (31, 1, 2, 4, 8, 8, 8), '8': (14, 17, 17, 14, 17, 17, 14),
    '9': (14, 17, 17, 15, 1, 2, 12),
    ' ': (0, 0, 0, 0, 0, 0, 0), '?': (14, 17, 1, 2, 4, 0, 4), '!': (4, 4, 4, 4, 4, 0, 4),
    ':': (0, 4, 4, 0, 4, 4, 0), '.': (0, 0, 0, 0, 0, 12, 12), ',': (0, 0, 0, 0, 12, 4, 8),
    "'": (4, 4, 8, 0, 0, 0, 0), '’': (4, 4, 8, 0, 0, 0, 0), '-': (0, 0, 0, 14, 0, 0, 0),
    '(': (2, 4, 8, 8, 8, 4, 2), ')': (8, 4, 2, 2, 2, 4, 8), '/': (1, 1, 2, 4, 8, 16, 16),
    '&': (12, 18, 20, 8, 21, 18, 13), '#': (10, 10, 31, 10, 31, 10, 10),
}


def glyph(rows: tuple):
    pen = TTGlyphPen(None)
    for y, bits in enumerate(rows):
        for x in range(5):
            if bits & (16 >> x):
                left, bottom = x * UNIT, (6 - y) * UNIT
                pen.moveTo((left, bottom))
                pen.lineTo((left, bottom + UNIT + 3))  # a hair of overlap hides seams between pixels
                pen.lineTo((left + UNIT + 3, bottom + UNIT + 3))
                pen.lineTo((left + UNIT + 3, bottom))
                pen.closePath()
    return pen.glyph()


def main() -> None:
    names = {char: f'g{ord(char):04x}' for char in GRIDS}
    order = ['.notdef', *names.values()]
    glyphs = {'.notdef': glyph((0,) * 7), **{names[char]: glyph(rows) for char, rows in GRIDS.items()}}
    cmap = {ord(char): name for char, name in names.items()}
    cmap.update({ord(char.lower()): name for char, name in names.items() if char.isalpha()})  # all capitals

    font = FontBuilder(8 * UNIT, isTTF=True)
    font.setupGlyphOrder(order)
    font.setupCharacterMap(cmap)
    font.setupGlyf(glyphs)
    glyf = font.font['glyf']
    font.setupHorizontalMetrics({name: (6 * UNIT, getattr(glyf[name], 'xMin', 0)) for name in order})
    font.setupHorizontalHeader(ascent=7 * UNIT + 50, descent=-UNIT - 50)
    font.setupNameTable({'familyName': 'Sharkpixel', 'styleName': 'Regular'})
    font.setupOS2(sTypoAscender=7 * UNIT + 50, sTypoDescender=-UNIT - 50, usWinAscent=8 * UNIT, usWinDescent=2 * UNIT)
    font.setupPost()
    OUT.parent.mkdir(exist_ok=True)
    font.save(OUT)
    print(f'{OUT.name}: {len(cmap)} characters, {OUT.stat().st_size:,} bytes')


if __name__ == '__main__':
    main()
