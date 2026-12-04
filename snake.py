#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Snake in a TUI — curses, Python 3 (Linux / macOS / WSL).

Usage:
    python3 snake.py

Controls:
    arrows or WASD : steer the snake (holding the current direction makes it
                     dash forward; the opposite direction brakes)
    l              : laser sight on/off (shows where you are heading)
    b              : open borders on/off (leave on one side, come back on the
                     other)
    g              : binge mode on/off (a new fruit at every step, up to 5% of
                     the board)
    space          : pause / resume (and assist status)
    r              : new game (after a crash)
    q              : quit

The snake speeds up with every fruit it eats; braking lasts until fruit
speeds it up again. Walls and body = game over.
"""

import curses
import functools
import itertools
import math
import random
import time

__version__ = "1.4.0"        # keep the README badge in sync

MIN_H, MIN_W = 10, 20        # smallest playing field (in cells)
START_DELAY_MS = 130         # initial step (ms)
MIN_DELAY_MS = 55            # top speed
SPEEDUP_MS = 4               # speed-up per fruit eaten
BRAKE_MS = 5                 # slow-down per press (or key repeat) of the
                             # arrow opposite to the heading
MAX_DELAY_MS = 250           # lowest speed (when braking)
BINGE_PCT = 5                # binge mode: max fruit on the board (% of cells)

UP, DOWN, LEFT, RIGHT = (-1, 0), (1, 0), (0, -1), (0, 1)
# keys come from read_key(): lowercase letters as str, everything else as int
KEYMAP = {curses.KEY_UP: UP, curses.KEY_DOWN: DOWN,
          curses.KEY_LEFT: LEFT, curses.KEY_RIGHT: RIGHT,
          'w': UP, 's': DOWN, 'a': LEFT, 'd': RIGHT}
# beginner assists and binge mode: key -> (name, label in the pause box)
ASSISTS = {'l': ('laser', 'laser sight'),
           'b': ('wrap', 'open borders'),
           'g': ('binge', 'binge mode')}


def toward(a, b):
    """Direction (dr, dc) from cell a to its neighbor b.

    A neighbor across the edge (open borders) is ±(side-1) away: it counts as ∓1.
    """
    return tuple(d if abs(d) <= 1 else (1 if d < 0 else -1)
                 for d in (b[0] - a[0], b[1] - a[1]))


class Game:
    """Pure logic (no curses): easy to test headless."""

    def __init__(self, h, w):
        self.assists = set()         # active assists, names from ASSISTS
        self.reset(h, w)

    @property
    def wrap(self):                  # open borders: re-enter from the other side
        return 'wrap' in self.assists

    def reset(self, h, w):
        self.h, self.w = h, w
        self.snake = [(h // 2, c) for c in (5, 4, 3)]   # head first
        self.direction = self.pending = RIGHT
        self.score = 0
        self.delay_ms = START_DELAY_MS
        self.glow = []               # bites traveling to the tail: the age of
        self.foods = set()           # each one is also its segment's index
        self._feed()

    def resize(self, h, w):
        """New board size, same game (score, speed, assists).

        The snake stays where it is if it fits, otherwise it is centered
        (along the axis that doesn't fit); if it is bigger than the board,
        only the part from the head down that fits is kept.
        """
        def shift(lo, hi, size):
            return 0 if lo >= 0 and hi < size else (size - 1 - hi - lo) // 2

        r, c = self.snake[0]
        cells, rmin, rmax, cmin, cmax = [(r, c)], r, r, c, c
        for a, b in zip(self.snake, self.snake[1:]):
            dr, dc = toward(a, b)      # unrolled: contiguous even if it was
            r, c = r + dr, c + dc      # straddling the edge (open borders)
            if max(rmax, r) - min(rmin, r) >= h or max(cmax, c) - min(cmin, c) >= w:
                break                  # from here to the tail it doesn't fit
            cells.append((r, c))
            rmin, rmax = min(rmin, r), max(rmax, r)
            cmin, cmax = min(cmin, c), max(cmax, c)
        dr, dc = shift(rmin, rmax, h), shift(cmin, cmax, w)
        self.h, self.w = h, w
        self.snake = [(r + dr, c + dc) for r, c in cells]
        self.foods = {(r, c) for r, c in self.foods
                      if r < h and c < w and (r, c) not in self.snake}
        self._feed()

    def _feed(self):
        """A new fruit on a random free cell, if any is missing: one at a
        time, in binge mode up to the cap (binge off, those on the board stay)."""
        cap = self.h * self.w * BINGE_PCT // 100 if 'binge' in self.assists else 1
        if len(self.foods) < max(1, cap):
            taken = set(self.snake) | self.foods
            free = [(r, c) for r in range(self.h) for c in range(self.w)
                    if (r, c) not in taken]
            if free:
                self.foods.add(random.choice(free))

    def steer(self, d):
        """Change direction; True if the snake must move right away.

        The direction opposite to the heading (no U-turns) brakes instead:
        the slow-down lasts until food speeds the snake up again.
        """
        if d == (-self.direction[0], -self.direction[1]):
            self.delay_ms = min(MAX_DELAY_MS, self.delay_ms + BRAKE_MS)
            return False
        self.pending = d
        return True

    def step(self):
        """Move one step and return the new game state:
        'playing', 'gameover' (wall or body) or 'won' (board full)."""
        self.direction = self.pending
        (r, c), (dr, dc) = self.snake[0], self.direction
        head = ((r + dr) % self.h, (c + dc) % self.w) if self.wrap else (r + dr, c + dc)
        eating = head in self.foods
        body = self.snake if eating else self.snake[:-1]
        if not (0 <= head[0] < self.h and 0 <= head[1] < self.w) or head in body:
            return 'gameover'
        self.snake = [head] + body
        # a new head: every bite slides one segment toward the tail
        self.glow = [a + 1 for a in self.glow if a + 1 < len(self.snake)]
        if eating:
            self.glow.append(0)
            self.foods.remove(head)
            self.score += 1
            self.delay_ms = max(MIN_DELAY_MS, self.delay_ms - SPEEDUP_MS)
            if len(self.snake) == self.h * self.w:
                return 'won'
        self._feed()
        return 'playing'


# ------------------------------------------------------------ graphics ---
# Every board cell is 2 columns wide: in a terminal a character is about
# twice as tall as it is wide, so the cells come out square.
# Colors: xterm-256 indices from 16 up (fixed, independent of the theme).
ARENA_BG = (234, 235)        # checkerboard lawn
WALL, PORTAL = 239, 238     # solid wall / open border (dashed)
HEAD, EYE = 191, 232
BODY = [(46, 40), (40, 34), (34, 28), (28, 22)]
#        (light, shade) from the head to the tail
FRUITS = (196, 208, 134)     # apple, orange, plum (depends on the cell)
LEAF = 70
TEXT, DIM, ACCENT, ALERT, PANEL = 252, 244, 113, 203, 236
LASER, LASER_HIT = 52, 131    # laser sight: normal / with a fruit in its sights
GLOW = [(231, 230), (230, 229), (229, 192), (192, 156), (156, 120)]
#        bite: (light, shade) for each step after the meal; after the first
#        flash the last color stays, until the tail reaches it

# body as a tube lit from the top left: fg = light, bg = shade
SHADE = {frozenset((LEFT, RIGHT)): '▀▀', frozenset((UP, DOWN)): '█ ',
         frozenset((UP, LEFT)): '▀ '}            # other bends: '█▀'
# toward the tail the tube tapers: the shaded half is left, then a line
TAPER = {frozenset((LEFT, RIGHT)): '▄▄', frozenset((UP, DOWN)): ' █'}
EYES = {'gameover': '×', 'paused': '-'}          # otherwise '●'

BASIC8 = ((0, 0, 0), (205, 0, 0), (0, 205, 0), (205, 205, 0),
          (0, 0, 238), (205, 0, 205), (0, 205, 205), (229, 229, 229))


def rgb256(n):
    """xterm-256 index (16-255) -> (r, g, b)."""
    if n >= 232:
        v = 8 + 10 * (n - 232)
        return v, v, v
    n -= 16
    return tuple(55 + 40 * x if x else 0 for x in (n // 36, n // 6 % 6, n % 6))


def _to8(n):
    """The nearest of the 8 basic colors (terminals without 256 colors)."""
    if n is None or n < 8:
        return n
    rgb = rgb256(n)
    return min(range(8), key=lambda i: sum((a - b) ** 2
                                           for a, b in zip(BASIC8[i], rgb)))


def make_pen():
    """pen(fg, bg, extra) -> curses attribute (None = default color).

    Color pairs are allocated on first use. With fewer than 256 colors they
    fall back to the 8 basic ones; without colors, to reverse video.
    """
    if not curses.has_colors():
        return lambda fg, bg, extra=0: extra | (
            curses.A_REVERSE if bg not in (None,) + ARENA_BG else 0)
    curses.start_color()
    try:
        curses.use_default_colors()
        dfg = dbg = -1
    except curses.error:
        dfg, dbg = curses.COLOR_WHITE, curses.COLOR_BLACK
    rich = curses.COLORS >= 256
    limit = min(curses.COLOR_PAIRS, 256)
    pairs = {}

    def pen(fg, bg, extra=0):
        key = (fg, bg) if rich else (_to8(fg), _to8(bg))
        if key not in pairs:
            n = len(pairs) + 1
            if n >= limit:
                return extra
            curses.init_pair(n, dfg if key[0] is None else key[0],
                             dbg if key[1] is None else key[1])
            pairs[key] = curses.color_pair(n)
        return pairs[key] | extra

    return pen


def fits(h_term, w_term):
    ph = h_term - 4           # header + walls + footer
    pw = (w_term - 2) // 2    # side walls, 2-column cells
    return ph >= MIN_H and pw >= MIN_W, ph, pw


def put(win, r, c, s, attr=0):
    """addstr that clips whatever runs past the right edge and ignores the
    error curses always raises when writing the bottom-right cell."""
    h, w = win.getmaxyx()
    if 0 <= r < h and 0 <= c < w:
        try:
            win.addstr(r, c, s[:w - c], attr)
        except curses.error:
            pass


def snake_cells(game, state):
    """(row, column, 2 glyphs, fg, bg) for every segment of the snake.

    The segments in game.glow are bites: the index is also the bite's age
    (a new head is born at every step) and picks its color in GLOW.
    """
    snake, n = game.snake, len(game.snake)
    for i, (r, c) in enumerate(snake):
        grass = ARENA_BG[(r + c) % 2]
        if i == 0:                                # head: eyes forward
            eye = EYES.get(state, '●')
            glyphs = {LEFT: ' ' + eye, RIGHT: eye + ' '}.get(toward(snake[0], snake[1]),
                                                              eye * 2)
            yield r, c, glyphs, EYE, GLOW[0][0] if 0 in game.glow else HEAD
            continue
        if i in game.glow:
            light, dark = GLOW[min(i, len(GLOW) - 1)]
        else:
            light, dark = BODY[i * len(BODY) // n]
        if i == n - 1:                            # tip of the tail
            tip = '━━' if toward(snake[i], snake[i - 1])[0] == 0 else '▕▏'
            yield r, c, tip, light, grass
            continue
        bend = frozenset((toward(snake[i], snake[i - 1]), toward(snake[i], snake[i + 1])))
        if i == n - 2 and bend in TAPER:
            yield r, c, TAPER[bend], dark, grass
        else:
            yield r, c, SHADE.get(bend, '█▀'), light, dark


@functools.lru_cache(maxsize=1)
def background(ph, pw, wrap, pen):
    """Walls (dashed if the borders are open) and lawn, in a window that is
    drawn only when one of the arguments changes and then copied every frame."""
    right = 2 * pw + 1
    win = curses.newwin(ph + 2, right + 1, 1, 0)
    wall = pen(PORTAL if wrap else WALL, None)
    top, bottom, side = ('▄ ', '▀ ', '█ ') if wrap else ('▄', '▀', '█')
    put(win, 0, 0, (top * (right + 1))[:right + 1], wall)
    for r in range(ph):
        put(win, 1 + r, 0, side[r % len(side)], wall)
        put(win, 1 + r, right, side[r % len(side)], wall)
        # spaces and no-break spaces (identical on screen) spell out the
        # row index in binary: without them, lawn-only rows come in equal
        # pairs and ncurses, when the tail frees one, thinks the board has
        # scrolled and repaints all of it (flicker when the snake goes down)
        for c in range(pw):
            blank = ''.join('\u00a0' if r >> (2 * c + k) & 1 else ' '
                            for k in range(2))
            put(win, 1 + r, 1 + 2 * c, blank, pen(None, ARENA_BG[(r + c) % 2]))
    put(win, 1 + ph, 0, (bottom * (right + 1))[:right + 1], wall)
    return win


def top_view(stdscr, game, state, pen):
    """The board seen from above: laser sight, fruit and snake on the lawn."""
    def cell(r, c, glyphs, fg, bg, extra=0):
        put(stdscr, 2 + r, 1 + 2 * c, glyphs, pen(fg, bg, extra))

    # laser sight: from the head to the wall (or all the way round, with open borders)
    if 'laser' in game.assists and state in ('playing', 'paused'):
        (r, c), (dr, dc) = game.snake[0], game.pending
        ray = []
        for _ in range((game.w if dr == 0 else game.h) - 1):
            r, c = r + dr, c + dc
            if game.wrap:
                r, c = r % game.h, c % game.w
            elif not (0 <= r < game.h and 0 <= c < game.w):
                break
            ray.append((r, c))
        beam = LASER_HIT if game.foods.intersection(ray) else LASER
        for r, c in ray:
            cell(r, c, '━━' if dr == 0 else '▕▏', beam, ARENA_BG[(r + c) % 2])

    # fruit: a dome of flesh + a green leaf at the top right
    for r, c in game.foods:
        fruit = FRUITS[(r + c) % len(FRUITS)]
        put(stdscr, 2 + r, 1 + 2 * c, '▟', pen(fruit, ARENA_BG[(r + c) % 2]))
        put(stdscr, 2 + r, 2 + 2 * c, '▙', pen(fruit, LEAF))

    for r, c, glyphs, fg, bg in snake_cells(game, state):
        cell(r, c, glyphs, fg, bg, curses.A_BOLD if fg == EYE else 0)


def render(stdscr, game, state, best, pen, eye=None):
    ph, pw = game.h, game.w
    right = 2 * pw + 1                            # column of the right wall
    stdscr.erase()

    # header: title, 8-notch speedometer (from the lowest speed, when
    # braking, to the highest) and score, which lights up at every meal
    put(stdscr, 0, 0, " SNAKE ", pen(16, ACCENT, curses.A_BOLD))
    level = round(8 * (MAX_DELAY_MS - game.delay_ms) / (MAX_DELAY_MS - MIN_DELAY_MS))
    for i, bar in enumerate('▁▂▃▄▅▆▇█'):
        put(stdscr, 0, 8 + i, bar, pen(ACCENT if i < max(1, level) else PANEL, None))
    stats = f"score {game.score}  ·  best {best} "
    flash = min(game.glow, default=len(GLOW)) < len(GLOW) - 1
    put(stdscr, 0, max(17, right + 1 - len(stats)), stats,
        pen(HEAD, None, curses.A_BOLD) if flash else pen(TEXT, None))

    # walls and lawn: a pre-drawn window, copied in C every frame
    background(ph, pw, game.wrap, pen).overwrite(stdscr)

    if state == 'pov':
        pov(stdscr, game, eye, pen)
    else:
        top_view(stdscr, game, state, pen)

    # a box centered on the board: title, rows (text, color), hint
    on = game.assists
    panels = {
        'paused': ("PAUSED", ACCENT, [("", TEXT)] + [
            (f"{key}  {label:<14} {'on' if name in on else 'off':>3}",
             ACCENT if name in on else DIM) for key, (name, label) in ASSISTS.items()],
            "space resume · q quit"),
        'gameover': ("GAME OVER", ALERT, [(f"score {game.score}", TEXT)],
                     "r retry · q quit"),
        'won': ("YOU WIN!", HEAD, [("board full", TEXT),
                                   (f"score {game.score}", TEXT)],
                "r again · q quit"),
    }
    if state in panels:
        title, color, rows, hint = panels[state]
        lines = ([(title, color, curses.A_BOLD)] + [(t, fg, 0) for t, fg in rows]
                 + [("", TEXT, 0), (hint, DIM, 0)])
        inner = max(len(t) for t, _, _ in lines) + 4
        top = 2 + max(0, (ph - len(lines) - 2) // 2)
        left = 1 + max(0, (2 * pw - inner - 2) // 2)
        box = (['╭' + '─' * inner + '╮'] + ['│' + ' ' * inner + '│'] * len(lines)
               + ['╰' + '─' * inner + '╯'])
        for i, row in enumerate(box):
            put(stdscr, top + i, left, row, pen(DIM, PANEL))
        for i, (text, fg, attr) in enumerate(lines, 1):
            put(stdscr, top + i, left + 1, text.center(inner), pen(fg, PANEL, attr))

    # footer: the longest key reminder that fits, the version on the right
    hints = {'playing': ("WASD/arrows · reverse brakes · l laser · b borders · g binge"
                         " · space pause · q quit",
                         "WASD/arrows · space pause & assists · q quit",
                         "arrows · space pause & assists · q quit"),  # ≤ 2 * MIN_W
             'pov': ("←→ look around · ↑↓ walk · space close your eyes",
                     "←→ turn · ↑↓ walk · space exit")}
    footer = next((f for f in hints.get(state, ()) if len(f) <= 2 * pw), '')
    put(stdscr, 3 + ph, 1, footer, pen(DIM, None))
    version = f"v{__version__}"
    if len(footer) + len(version) + 2 <= 2 * pw:        # only if they don't touch
        put(stdscr, 3 + ph, right - len(version), version, pen(DIM, None))

    stdscr.refresh()


# ---------------------------------------------------------- easter egg ---
# While paused, ↑↑↓↓←→←→ (the most famous code in video games, without the B
# and A that are assists here already) opens the snake's eyes: the same game,
# frozen, seen in first person and in 3D. It is a raycaster: one ray for each
# column of pixels, and every '▀' character is two pixels (fg on top, bg
# below), so the board becomes a screen of 2·pw × 2·ph nearly square pixels.
KONAMI = [UP, UP, DOWN, DOWN, LEFT, RIGHT, LEFT, RIGHT]
EYE_Z, BODY_Z, WALL_Z = 0.4, 0.75, 1.2   # heights, in cell sides
FRUIT_Z, FRUIT_R = 0.3, 0.22  # fruit are spheres: height of the center, radius
PLANE = 0.8                   # tangent of half the field of view (~77° in all)
FAR = 24                      # with open borders, it is dark beyond this distance
SKY = (16, 16, 17, 18, 54)    # night, from the zenith to the horizon
BAYER = (0, 8, 2, 10, 12, 4, 14, 6, 3, 11, 1, 9, 15, 7, 13, 5)   # thresholds /16
                              # of the 4×4 ordered dithering that blends the sky
LAWN = ((238, 236), (237, 235), (236, 234), (235, 233), (234, 233))  # fog
MOON, MOON_AZ = 230, -2.2     # color and azimuth (radians) of the crescent moon
_sky = random.Random(1)       # fixed stars: (azimuth in half degrees, row)
STARS = {(k, _sky.randrange(40)): _sky.choice((231, 250, 244))
         for k in range(720) if _sky.random() < 0.3}


class Eye:
    """The snake's gaze: position (in cells) and direction (radians)."""

    def __init__(self, game):
        (r, c), (dr, dc) = game.snake[0], game.direction
        self.angle = math.atan2(dr, dc)
        self.x, self.y = c + 0.5 + 0.3 * dc, r + 0.5 + 0.3 * dr   # eyes forward
        self.born = time.monotonic()             # to open the eyelids

    def move(self, game, d):
        """← → turn the gaze, ↑ ↓ walk (not through walls and body)."""
        self.angle += d[1] * math.pi / 24
        step = -d[0] * 0.2                       # ↑ forward, ↓ back
        dx, dy = step * math.cos(self.angle), step * math.sin(self.angle)
        if self._free(game, self.x + 2 * dx, self.y):  # one axis at a time:
            self.x = (self.x + dx) % game.w            # it slides along walls
        if self._free(game, self.x, self.y + 2 * dy):
            self.y = (self.y + dy) % game.h

    @staticmethod
    def _free(game, x, y):
        r, c = math.floor(y), math.floor(x)
        if game.wrap:
            r, c = r % game.h, c % game.w
        return 0 <= r < game.h and 0 <= c < game.w and (r, c) not in game.snake[1:]


def pov(stdscr, game, eye, pen):
    """The board seen through the snake's eyes, inside the frame of walls."""
    h, w, wrap = game.h, game.w, game.wrap
    far = FAR if wrap else math.inf              # closed borders: always a wall
    W, H, hz = 2 * w, 2 * h, h                   # pixels and horizon row
    scale = W / (2 * PLANE)                      # pixels per cell at distance 1
    dx, dy = math.cos(eye.angle), math.sin(eye.angle)
    rays = [(dx - dy * PLANE * cam, dy + dx * PLANE * cam)        # from left
            for cam in ((2 * x + 1) / W - 1 for x in range(W))]  # to right
    age = time.monotonic() - eye.born

    def disc(cx, cy, radius):
        """The pixels of a circle, with (u, v) coordinates relative to the radius."""
        for y in range(max(0, int(cy - radius)), min(H, int(cy + radius) + 1)):
            for x in range(max(0, int(cx - radius)), min(W, int(cx + radius) + 1)):
                u, v = (x + 0.5 - cx) / radius, (y + 0.5 - cy) / radius
                if u * u + v * v <= 1:
                    yield x, y, u, v

    # background: a starry sky (the stars turn with the gaze) and the lawn
    azimuth = [int(math.degrees(math.atan2(ry, rx)) * 2) % 720 for rx, ry in rays]
    pix = []
    for y in range(hz):                          # blended sky bands: a Bayer
        f = y / hz * (len(SKY) - 1)              # threshold picks between a
        i, f = int(f), 16 * (f - int(f))         # band and the next one
        pix.append([STARS.get((a, y)) or SKY[i + (f > BAYER[y % 4 * 4 + x % 4])]
                    for x, a in enumerate(azimuth)])
    for y in range(hz, H):
        d = EYE_Z * scale / (y + 0.5 - hz)       # distance of the lawn on this row
        fog = LAWN[min(len(LAWN) - 1, int(d / 3))]
        pix.append([fog[(math.floor(eye.x + d * rx) + math.floor(eye.y + d * ry)) & 1]
                    for rx, ry in rays])
    rel = (MOON_AZ - eye.angle + math.pi) % (2 * math.pi) - math.pi
    if abs(rel) < 1.2:
        for x, y, u, v in disc(W / 2 + math.tan(rel) * scale, hz * 0.35, max(3, H / 9)):
            if y < hz and (u - 0.6) ** 2 + (v + 0.2) ** 2 > 0.7:   # crescent
                pix[y][x] = MOON

    # walls and body: follow the ray cell by cell (DDA). The body is lower
    # than the walls but taller than the eyes: behind it only what rises
    # above it shows, so each column fills up from the bottom
    body = {cell: i for i, cell in enumerate(game.snake) if i}   # the head is here
    depth = [[math.inf] * W for _ in range(H)]
    for x, (rx, ry) in enumerate(rays):
        mx, my = math.floor(eye.x), math.floor(eye.y)
        ddx, ddy = abs(1 / rx) if rx else 1e30, abs(1 / ry) if ry else 1e30
        tx = (mx + 1 - eye.x if rx > 0 else eye.x - mx) * ddx
        ty = (my + 1 - eye.y if ry > 0 else eye.y - my) * ddy
        clip = H                                 # from here down it is covered
        while clip > 0:
            if tx < ty:
                d, side, tx, mx = tx, 0, tx + ddx, mx + (1 if rx > 0 else -1)
            else:
                d, side, ty, my = ty, 1, ty + ddy, my + (1 if ry > 0 else -1)
            if d > far:
                break
            r, c = (my % h, mx % w) if wrap else (my, mx)
            inside = 0 <= r < h and 0 <= c < w
            if inside and (r, c) not in body:
                continue
            k = scale / max(d, 0.05)
            u = (eye.y + d * ry if side == 0 else eye.x + d * rx) % 1   # along the face
            top = max(0, math.ceil(hz - ((BODY_Z if inside else WALL_Z) - EYE_Z) * k))
            span = range(top, min(clip, math.ceil(hz + EYE_Z * k)))
            if not inside:               # brick wall: gray, with fog and a
                gray = 250 - 2 * min(6, int(d / 2)) - 2 * side   # shaded side
                for y in span:
                    z = 3 * (EYE_Z + (hz - y - 0.5) / k)         # staggered rows
                    seam = z % 1 < 0.15 or (1.5 * u + 0.5 * (int(z) % 2)) % 1 < 0.1
                    pix[y][x], depth[y][x] = (gray - 4 if seam and d < 10 else gray), d
                break
            i = body[(r, c)]             # segment: light or shade by side, joints
            face = 22 if u < 0.1 else BODY[i * len(BODY) // len(game.snake)][side]
            for y in span:
                pix[y][x], depth[y][x] = face, d
            clip = min(clip, top)

    # fruit: shiny spheres with a leaf, bouncing; the farthest first
    sprites = []
    for fr, fc in game.foods:
        ox, oy = fc + 0.5 - eye.x, fr + 0.5 - eye.y
        if wrap:                                 # the nearest copy
            ox, oy = (ox + w / 2) % w - w / 2, (oy + h / 2) % h - h / 2
        d = ox * dx + oy * dy                    # depth along the gaze
        if 0.3 < d < far:
            sprites.append((d, oy * dx - ox * dy, fr, fc))   # (depth, sideways)
    for d, across, fr, fc in sorted(sprites, reverse=True):
        k = scale / d
        cx = W / 2 + across * k
        cy = hz + (EYE_Z - FRUIT_Z - 0.05 * math.sin(4 * age + fr + fc)) * k
        fruit = FRUITS[(fr + fc) % len(FRUITS)]
        radius = FRUIT_R * k
        for x, y, u, v in disc(cx, cy, radius):
            if d < depth[y][x]:
                pix[y][x] = 231 if (u + 0.4) ** 2 + (v + 0.4) ** 2 < 0.1 else fruit
        for x, y, _, _ in disc(cx + 0.4 * radius, cy - 1.1 * radius, 0.45 * radius):
            if d < depth[y][x]:
                pix[y][x] = LEAF

    # almond-shaped eyelids: they open at first, then blink every 5 s
    lid = min(1, age / 0.6, abs(age % 5 - 4.9) * 10)
    if lid < 1:
        for x in range(W):
            opening = lid * hz * (1.3 - 0.3 * ((2 * x + 1) / W - 1) ** 2)
            for y in range(H):
                if abs(y + 0.5 - hz) > opening:
                    pix[y][x] = 16

    # two pixels per character; '▀' and '▄' with swapped colors are the same
    # character, so (a, b) and (b, a) share one color pair
    for r in range(h):
        x = 1
        for (t, b), run in itertools.groupby(zip(pix[2 * r], pix[2 * r + 1])):
            n = len(list(run))
            glyph, fg, bg = ('▀', t, b) if t <= b else ('▄', b, t)
            put(stdscr, 2 + r, x, glyph * n, pen(fg, bg))
            x += n


# ---------------------------------------------------------------- main ---
def read_key(stdscr):
    """The key pressed (-1 if none): letters as a lowercase str."""
    key = stdscr.getch()
    return chr(key).lower() if 0 < key < 128 else key


def main(stdscr):
    try:
        curses.curs_set(0)
    except curses.error:      # terminals that can't hide the cursor
        pass
    pen = make_pen()
    game, eye, state, best = None, None, 'playing', 0
    code = []                 # the last arrows pressed while paused
    next_tick = time.monotonic() + START_DELAY_MS / 1000   # next step

    def later():
        return time.monotonic() + game.delay_ms / 1000

    while True:
        ok, ph, pw = fits(*stdscr.getmaxyx())
        if game and (game.h, game.w) != (ph, pw):   # terminal resized: pause,
            if state in ('playing', 'pov'):         # resume by hand
                state = 'paused'
            if ok:
                game.resize(ph, pw)                 # same game
        if not ok:
            stdscr.erase()
            put(stdscr, 0, 1, f"Terminal too small: it needs at least "
                              f"{MIN_H + 4}x{2 * MIN_W + 2}. q = quit")
            stdscr.refresh()
            if read_key(stdscr) == 'q':
                return
            continue
        game = game or Game(ph, pw)

        # wait until the next step: keys that don't move the snake
        # (assists, braking) don't restart the countdown
        stdscr.timeout(max(0, math.ceil((next_tick - time.monotonic()) * 1000))
                       if state == 'playing' else 40)
        key = read_key(stdscr)
        if key == 'q':
            return
        if key in ASSISTS:
            game.assists ^= {ASSISTS[key][0]}

        if state == 'playing':
            turned = key in KEYMAP and game.steer(KEYMAP[key])   # reverse brakes
            if key == ' ':
                state = 'paused'
            elif turned or time.monotonic() >= next_tick:
                state = game.step()
                next_tick = later()
                if state != 'playing':
                    best = max(best, game.score)
        elif state == 'paused':
            if key == ' ':
                state = 'playing'
            elif key in KEYMAP:
                code = (code + [KEYMAP[key]])[-len(KONAMI):]
                if code == KONAMI:
                    state, eye = 'pov', Eye(game)
        elif state == 'pov':
            if key in KEYMAP:
                eye.move(game, KEYMAP[key])
            elif key == ' ':
                state = 'paused'
        elif key == 'r':                            # after game over or a win
            game.reset(ph, pw)
            state = 'playing'
        if state != 'playing':                      # standing still, time stops
            next_tick = later()

        render(stdscr, game, state, best, pen, eye)


if __name__ == '__main__':
    try:
        curses.wrapper(main)
    except KeyboardInterrupt:
        pass
