#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Generate the game "screenshots" for the README.

The trick: the *real* `snake.render()` function runs on a fake screen that
captures every `addstr()` call, then each cell is redrawn as a PNG with Pillow
inside a "terminal-style" window. Blocks (█ ▀ ▄ ▟ …) and lines (─ ━ ╭ …) are
drawn as rectangles and arcs, exactly like modern terminals do (kitty, VTE,
Windows Terminal), instead of relying on the font's glyphs.

Usage:
    python3 scripts/generate_screenshots.py

Dependency: Pillow (only to generate the images, the game doesn't need it).
"""

import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import curses  # only for the A_BOLD / A_REVERSE / A_COLOR constants
from PIL import Image, ImageDraw, ImageFont

import snake

# --------------------------------------------------------------- theme ---
BG = (18, 19, 24)            # terminal background (the "default" color)
FG = (205, 211, 217)         # default text
BAR_BG = (38, 43, 51)        # title bar of the "window"
TITLE_FG = (148, 156, 167)
DOTS = ((255, 95, 87), (254, 188, 46), (40, 200, 64))

HERE = os.path.dirname(os.path.abspath(__file__))
OUT_DIR = os.path.normpath(os.path.join(HERE, "..", "docs"))

# quadrants: bit 1 = top left, 2 = top right, 4 = bottom left, 8 = bottom right
QUADS = {'▘': 1, '▝': 2, '▖': 4, '▗': 8, '▀': 3, '▄': 12, '▌': 5, '▐': 10,
         '▚': 9, '▞': 6, '▙': 13, '▛': 7, '▜': 11, '▟': 14, '█': 15}
# lines from the center to the sides (L R U D); last digit: 1 light, 2 heavy
LINES = {'─': 'LR1', '━': 'LR2', '│': 'UD1', '┃': 'UD2', '╴': 'L1', '╶': 'R1',
         '╵': 'U1', '╷': 'D1', '╸': 'L2', '╺': 'R2', '╹': 'U2', '╻': 'D2'}
ARCS = {'╭': 'DR', '╮': 'DL', '╯': 'UL', '╰': 'UR'}


def load_fonts(size):
    """Monospace fonts (regular + bold) for text and symbols (• × · …)."""
    candidates = [
        ("/usr/share/fonts/adwaita-mono-fonts/AdwaitaMono-Regular.ttf",
         "/usr/share/fonts/adwaita-mono-fonts/AdwaitaMono-Bold.ttf"),
        ("/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
         "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf"),
        ("/usr/share/fonts/google-noto-vf/NotoSansMono[wght].ttf", None),
    ]
    for reg, bold in candidates:
        if os.path.exists(reg):
            f = ImageFont.truetype(reg, size)
            b = ImageFont.truetype(bold, size) if bold and os.path.exists(bold) else f
            return f, b
    try:
        f = ImageFont.load_default(size=size)
    except TypeError:  # very old Pillow
        f = ImageFont.load_default()
    return f, f


class FakeScreen:
    """A fake screen: captures the addstr() calls of the real snake.render()."""

    def __init__(self, h, w, y=0, x=0):
        self.h, self.w = h, w
        self.y, self.x = y, x      # position on the screen (as in newwin)
        self.cells = {}

    def getmaxyx(self):
        return self.h, self.w

    def erase(self):
        self.cells.clear()

    def addstr(self, r, c, s, attr=0):
        for i, ch in enumerate(s):
            cc = c + i
            if 0 <= r < self.h and 0 <= cc < self.w:
                self.cells[(r, cc)] = (ch, attr)

    def overwrite(self, dst):
        for (r, c), cell in self.cells.items():
            dst.cells[(self.y + r, self.x + c)] = cell

    def refresh(self):
        pass


snake.curses.newwin = FakeScreen   # the pre-drawn background of render()


class FakePen:
    """Like snake.make_pen() on a 256-color terminal, but it remembers the
    (fg, bg) pairs so they can be redrawn."""

    def __init__(self):
        self.ids = {}          # (fg, bg) -> pair number
        self.colors = {}       # pair number -> (fg, bg)

    def __call__(self, fg, bg, extra=0):
        n = self.ids.setdefault((fg, bg), len(self.ids) + 1)
        self.colors[n] = (fg, bg)
        return (n << 8) | extra            # like curses.color_pair(n)

    def rgb(self, attr):
        fg, bg = self.colors.get((attr & curses.A_COLOR) >> 8, (None, None))
        fg = FG if fg is None else snake.rgb256(fg)
        bg = BG if bg is None else snake.rgb256(bg)
        return (bg, fg) if attr & curses.A_REVERSE else (fg, bg)


def capture(state, game, best=0, eye=None):
    """Render the state with the game's real render() function."""
    scr = FakeScreen(game.h + 4, 2 * game.w + 2)
    pen = FakePen()
    snake.render(scr, game, state, best, pen, eye)
    return scr, pen


def draw_cell(d, x, y, cw, ch, glyph, fg, font):
    """Draw one character: blocks and lines by hand, the rest with the font."""
    hw, hh = cw // 2, ch // 2
    if glyph in QUADS:
        m = QUADS[glyph]
        for bit, qx, qy in ((1, 0, 0), (2, 1, 0), (4, 0, 1), (8, 1, 1)):
            if m & bit:
                d.rectangle([x + qx * hw, y + qy * hh,
                             x + (cw if qx else hw) - 1, y + (ch if qy else hh) - 1],
                            fill=fg)
    elif glyph in '▏▕':                      # left / right vertical eighths
        t = max(1, cw // 8)
        x0 = x if glyph == '▏' else x + cw - t
        d.rectangle([x0, y, x0 + t - 1, y + ch - 1], fill=fg)
    elif glyph in LINES:
        spec = LINES[glyph]
        t = max(1, round(cw / 9)) * (2 if spec[-1] == '2' else 1)
        cx, cy = x + hw - t // 2, y + hh - t // 2   # top-left corner of the stroke
        for side in spec[:-1]:
            box = {'L': [x, cy, cx + t - 1, cy + t - 1],
                   'R': [cx, cy, x + cw - 1, cy + t - 1],
                   'U': [cx, y, cx + t - 1, cy + t - 1],
                   'D': [cx, cy, cx + t - 1, y + ch - 1]}[side]
            d.rectangle(box, fill=fg)
    elif glyph in ARCS:                       # a quarter ellipse between two sides
        sides = ARCS[glyph]
        t = max(1, round(cw / 9))
        ox = x + cw if 'R' in sides else x
        oy = y + ch if 'D' in sides else y
        start = {'DR': 180, 'DL': 270, 'UL': 0, 'UR': 90}[sides]
        d.arc([ox - hw - t / 2, oy - hh - t / 2, ox + hw + t / 2 - 1, oy + hh + t / 2 - 1],
              start, start + 90, fill=fg, width=t)
    elif not glyph.isspace():
        d.text((x + hw, y + font.getmetrics()[0]), glyph, font=font, fill=fg,
               anchor="ms")


def draw_terminal(scr, pen, title, path, size=26):
    font, bold_font = load_fonts(size)
    ascent, descent = font.getmetrics()
    cw = max(int(round(font.getlength("M"))), 8)
    ch = ascent + descent
    pad, bar = 16, 40

    img = Image.new("RGB", (scr.w * cw + 2 * pad, bar + scr.h * ch + 2 * pad), BG)
    d = ImageDraw.Draw(img)

    # title bar of the "terminal window"
    d.rectangle([0, 0, img.width - 1, bar - 1], fill=BAR_BG)
    for i, col in enumerate(DOTS):
        x = pad + i * 24
        d.ellipse([x, bar // 2 - 8, x + 16, bar // 2 + 8], fill=col)
    d.text((img.width / 2, bar / 2), title, font=font, fill=TITLE_FG, anchor="mm")

    # character grid: all the backgrounds first, then the glyphs
    for (r, c), (_, attr) in scr.cells.items():
        x, y = pad + c * cw, bar + pad + r * ch
        d.rectangle([x, y, x + cw - 1, y + ch - 1], fill=pen.rgb(attr)[1])
    for (r, c), (glyph, attr) in scr.cells.items():
        f = bold_font if attr & curses.A_BOLD else font
        draw_cell(d, pad + c * cw, bar + pad + r * ch, cw, ch, glyph,
                  pen.rgb(attr)[0], f)

    img.save(path)
    print(f"  ok: {path} ({img.width}x{img.height})")


# ----------------------------------------------------------- scenarios ---
def game_playing():
    """A snake with a hairpin (adjacent rows) on an 18x30 board."""
    g = snake.Game(18, 30)
    g.snake = ([(5, c) for c in range(22, 7, -1)]     # row 5: head -> col 8
               + [(6, c) for c in range(8, 19)]       # hairpin: row 6 -> col 18
               + [(r, 18) for r in range(7, 12)]      # column 18: down to row 11
               + [(11, c) for c in range(17, 9, -1)])  # row 11: leftward (tail)
    g.direction = g.pending = snake.RIGHT
    g.score = len(g.snake) - 3
    g.foods = {(13, 25)}
    return g


def game_aiming():
    """Like game_playing, but with the fruit in the line of fire (for the laser)."""
    g = game_playing()
    g.foods = {(5, 27)}
    return g


def game_wrapping():
    """Open borders: the snake went out on the right and came back on the left."""
    g = snake.Game(18, 30)
    g.snake = ([(14, c) for c in range(3, -1, -1)]     # head at col 3, heading right
               + [(14, c) for c in range(29, 21, -1)]  # ... coming from the right edge
               + [(r, 22) for r in range(13, 1, -1)]   # column 22, going up
               + [(2, c) for c in range(23, 28)])      # row 2 (tail)
    g.direction = g.pending = snake.RIGHT
    g.score = len(g.snake) - 3
    g.delay_ms = 160                                   # braked
    g.foods = {(14, 9)}
    return g


def game_binge():
    """Binge mode: the board at the fruit cap (5% of the cells)."""
    g = game_playing()
    free = [(r, c) for r in range(g.h) for c in range(g.w)
            if (r, c) not in g.snake and r != 5]        # nothing in the line of fire
    g.foods = set(random.Random(7).sample(free, g.h * g.w * snake.BINGE_PCT // 100))
    return g


def game_gameover():
    """Head against the top wall, score 19."""
    g = snake.Game(18, 30)
    g.snake = ([(r, 14) for r in range(0, 8)]
               + [(7, c) for c in range(13, 4, -1)]
               + [(r, 5) for r in range(8, 13)])
    g.direction = g.pending = snake.UP
    g.score = len(g.snake) - 3
    g.foods = {(12, 22)}
    return g


def game_won():
    """A 10x20 board completely full (a win)."""
    g = snake.Game(10, 20)
    path = []
    for r in range(g.h):
        cols = range(g.w) if r % 2 == 0 else range(g.w - 1, -1, -1)
        path.extend((r, c) for c in cols)
    g.snake = list(reversed(path))          # head first
    g.score = len(g.snake) - 3
    g.foods = set()
    return g


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    jobs = [  # file, state, game, best, bites, assists
        ("screenshot-game.png", "playing", game_playing(), 41, [17], set()),
        ("screenshot-laser.png", "playing", game_aiming(), 41, [1, 24], {"laser"}),
        ("screenshot-borders.png", "playing", game_wrapping(), 41, [10],
         {"laser", "wrap"}),
        ("screenshot-binge.png", "playing", game_binge(), 41, [1, 6, 17], {"binge"}),
        ("screenshot-paused.png", "paused", game_playing(), 41, [17], {"wrap"}),
        ("screenshot-gameover.png", "gameover", game_gameover(), 36, [], set()),
        ("screenshot-won.png", "won", game_won(), 197, [], set()),
    ]
    print("Generating the screenshots in docs/")
    for name, state, g, best, glow, assists in jobs:
        g.glow, g.assists = glow, assists
        scr, pen = capture(state, g, best)
        draw_terminal(scr, pen, "snake.py - terminal", os.path.join(OUT_DIR, name))


if __name__ == "__main__":
    main()
