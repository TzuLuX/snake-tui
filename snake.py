#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Snake in TUI — curses, Python 3 (Linux / macOS / WSL).

Uso:
    python3 snake.py

Controlli:
    frecce o WASD : muovi il serpente (tenendo premuta la direzione di
                    marcia scatta in avanti; la direzione opposta frena)
    m             : mirino laser on/off (mostra dove stai andando)
    b             : bordi aperti on/off (si esce da un lato, si rientra dall'altro)
    g             : modalità binge on/off (un frutto nuovo a ogni passo, fino
                    al 5% del campo)
    spazio        : pausa / riprendi (e stato degli aiuti)
    r             : nuovo gioco (dopo lo scontro)
    q             : esci

Il serpente accelera a ogni frutto mangiato; la frenata dura finché i frutti
non lo riaccelerano. Muri e corpo = game over.
"""

import curses
import functools
import itertools
import math
import random
import time

__version__ = "1.2.0"        # da aggiornare anche nel badge del README

MIN_H, MIN_W = 10, 20        # area di gioco minima (in celle)
START_DELAY_MS = 130         # passo iniziale (ms)
MIN_DELAY_MS = 55            # velocità massima
SPEEDUP_MS = 4               # accelerazione per cibo mangiato
BRAKE_MS = 5                 # rallentamento per ogni pressione (o ripetizione)
                             # della freccia opposta alla marcia
MAX_DELAY_MS = 250           # velocità minima (frenando)
BINGE_PCT = 5                # modalità binge: frutti in campo al massimo (% celle)

UP, DOWN, LEFT, RIGHT = (-1, 0), (1, 0), (0, -1), (0, 1)
# i tasti arrivano da read_key(): lettere minuscole come str, il resto come int
KEYMAP = {curses.KEY_UP: UP, curses.KEY_DOWN: DOWN,
          curses.KEY_LEFT: LEFT, curses.KEY_RIGHT: RIGHT,
          'w': UP, 's': DOWN, 'a': LEFT, 'd': RIGHT}
# aiuti per chi inizia e modalità binge: tasto -> (nome, etichetta in pausa)
ASSISTS = {'m': ('mirino', 'mirino laser'),
           'b': ('bordi', 'bordi aperti'),
           'g': ('binge', 'modalità binge')}


def toward(a, b):
    """Direzione (dr, dc) dalla cella a alla cella vicina b.

    Un vicino oltre il bordo (bordi aperti) dista ±(lato-1): vale ∓1.
    """
    return tuple(d if abs(d) <= 1 else (1 if d < 0 else -1)
                 for d in (b[0] - a[0], b[1] - a[1]))


class Game:
    """Logica pura (senza curses): facile da testare in headless."""

    def __init__(self, h, w):
        self.assists = set()         # aiuti attivi, nomi da ASSISTS
        self.reset(h, w)

    @property
    def wrap(self):                  # bordi aperti: si rientra dal lato opposto
        return 'bordi' in self.assists

    def reset(self, h, w):
        self.h, self.w = h, w
        self.snake = [(h // 2, c) for c in (5, 4, 3)]   # testa per prima
        self.direction = self.pending = RIGHT
        self.score = 0
        self.delay_ms = START_DELAY_MS
        self.glow = []               # bocconi in viaggio verso la coda: l'età di
        self.foods = set()           # ognuno è anche l'indice del suo segmento
        self._feed()

    def resize(self, h, w):
        """Nuove dimensioni del campo, stessa partita (punti, velocità, aiuti).

        Il serpente resta dov'è se entra nel campo, altrimenti va al centro
        (lungo l'asse che non entra); se è più grande del campo, resta la
        parte dalla testa in giù che ci sta.
        """
        def shift(lo, hi, size):
            return 0 if lo >= 0 and hi < size else (size - 1 - hi - lo) // 2

        r, c = self.snake[0]
        cells, rmin, rmax, cmin, cmax = [(r, c)], r, r, c, c
        for a, b in zip(self.snake, self.snake[1:]):
            dr, dc = toward(a, b)      # srotolato: contiguo anche se era a
            r, c = r + dr, c + dc      # cavallo del bordo (bordi aperti)
            if max(rmax, r) - min(rmin, r) >= h or max(cmax, c) - min(cmin, c) >= w:
                break                  # da qui alla coda non entra più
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
        """Un frutto nuovo in una cella libera a caso, se ne mancano: uno alla
        volta, in binge fino al tetto (spento il binge, restano quelli in campo)."""
        cap = self.h * self.w * BINGE_PCT // 100 if 'binge' in self.assists else 1
        if len(self.foods) < max(1, cap):
            taken = set(self.snake) | self.foods
            free = [(r, c) for r in range(self.h) for c in range(self.w)
                    if (r, c) not in taken]
            if free:
                self.foods.add(random.choice(free))

    def steer(self, d):
        """Cambia direzione; True se il serpente deve scattare subito.

        La direzione opposta alla marcia (il giro a U è proibito) frena invece:
        il rallentamento resta finché il cibo non lo riaccelera.
        """
        if d == (-self.direction[0], -self.direction[1]):
            self.delay_ms = min(MAX_DELAY_MS, self.delay_ms + BRAKE_MS)
            return False
        self.pending = d
        return True

    def step(self):
        """Avanza di un passo e restituisce il nuovo stato del gioco:
        'playing', 'gameover' (muro o corpo) o 'won' (campo pieno)."""
        self.direction = self.pending
        (r, c), (dr, dc) = self.snake[0], self.direction
        head = ((r + dr) % self.h, (c + dc) % self.w) if self.wrap else (r + dr, c + dc)
        eating = head in self.foods
        body = self.snake if eating else self.snake[:-1]
        if not (0 <= head[0] < self.h and 0 <= head[1] < self.w) or head in body:
            return 'gameover'
        self.snake = [head] + body
        # nuova testa: ogni boccone scivola di un segmento verso la coda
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


# ------------------------------------------------------------- grafica ---
# Ogni cella del campo è larga 2 colonne: nel terminale un carattere è alto
# circa il doppio di quanto è largo, così le celle risultano quadrate.
# Colori: indici xterm-256 dal 16 in su (fissi, non dipendono dal tema).
ARENA_BG = (234, 235)        # prato a scacchiera
WALL, PORTAL = 239, 238     # muro pieno / bordo aperto (tratteggiato)
HEAD, EYE = 191, 232
BODY = [(46, 40), (40, 34), (34, 28), (28, 22)]
#        (luce, ombra) dalla testa verso la coda
FRUITS = (196, 208, 134)     # mela, arancia, prugna (dipende dalla cella)
LEAF = 70
TEXT, DIM, ACCENT, ALERT, PANEL = 252, 244, 113, 203, 236
LASER, LASER_HIT = 52, 131    # mirino: normale / con il frutto sotto tiro
GLOW = [(231, 230), (230, 229), (229, 192), (192, 156), (156, 120)]
#        boccone: (luce, ombra) per ogni passo dopo il pasto; dopo il lampo
#        iniziale resta l'ultimo colore, finché la coda non lo raggiunge

# corpo come tubo illuminato dall'alto a sinistra: fg = luce, bg = ombra
SHADE = {frozenset((LEFT, RIGHT)): '▀▀', frozenset((UP, DOWN)): '█ ',
         frozenset((UP, LEFT)): '▀ '}            # altre curve: '█▀'
# verso la coda il tubo si assottiglia: resta la metà in ombra, poi una linea
TAPER = {frozenset((LEFT, RIGHT)): '▄▄', frozenset((UP, DOWN)): ' █'}
EYES = {'gameover': '×', 'paused': '-'}          # altrimenti '●'

BASIC8 = ((0, 0, 0), (205, 0, 0), (0, 205, 0), (205, 205, 0),
          (0, 0, 238), (205, 0, 205), (0, 205, 205), (229, 229, 229))


def rgb256(n):
    """Indice xterm-256 (16-255) -> (r, g, b)."""
    if n >= 232:
        v = 8 + 10 * (n - 232)
        return v, v, v
    n -= 16
    return tuple(55 + 40 * x if x else 0 for x in (n // 36, n // 6 % 6, n % 6))


def _to8(n):
    """Colore più vicino tra gli 8 base (terminali senza 256 colori)."""
    if n is None or n < 8:
        return n
    rgb = rgb256(n)
    return min(range(8), key=lambda i: sum((a - b) ** 2
                                           for a, b in zip(BASIC8[i], rgb)))


def make_pen():
    """pen(fg, bg, extra) -> attributo curses (None = colore di default).

    Le coppie colore vengono allocate al primo uso. Con meno di 256 colori si
    approssima agli 8 base; senza colori si ripiega sul video inverso.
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
    ph = h_term - 4           # intestazione + muri + piè di pagina
    pw = (w_term - 2) // 2    # muri laterali, celle da 2 colonne
    return ph >= MIN_H and pw >= MIN_W, ph, pw


def put(win, r, c, s, attr=0):
    """addstr che taglia quel che esce a destra e ignora l'errore che curses
    solleva sempre scrivendo l'ultima cella in basso a destra."""
    h, w = win.getmaxyx()
    if 0 <= r < h and 0 <= c < w:
        try:
            win.addstr(r, c, s[:w - c], attr)
        except curses.error:
            pass


def snake_cells(game, state):
    """(riga, colonna, 2 glifi, fg, bg) per ogni segmento del serpente.

    I segmenti in game.glow sono bocconi: l'indice è anche l'età del boccone
    (a ogni passo nasce una nuova testa) e sceglie il colore in GLOW.
    """
    snake, n = game.snake, len(game.snake)
    for i, (r, c) in enumerate(snake):
        grass = ARENA_BG[(r + c) % 2]
        if i == 0:                                # testa: occhi in avanti
            eye = EYES.get(state, '●')
            glyphs = {LEFT: ' ' + eye, RIGHT: eye + ' '}.get(toward(snake[0], snake[1]),
                                                              eye * 2)
            yield r, c, glyphs, EYE, GLOW[0][0] if 0 in game.glow else HEAD
            continue
        if i in game.glow:
            light, dark = GLOW[min(i, len(GLOW) - 1)]
        else:
            light, dark = BODY[i * len(BODY) // n]
        if i == n - 1:                            # punta della coda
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
    """Muri (tratteggiati se i bordi sono aperti) e prato, in una finestra
    disegnata solo quando cambia uno degli argomenti e poi copiata a ogni frame."""
    right = 2 * pw + 1
    win = curses.newwin(ph + 2, right + 1, 1, 0)
    wall = pen(PORTAL if wrap else WALL, None)
    top, bottom, side = ('▄ ', '▀ ', '█ ') if wrap else ('▄', '▀', '█')
    put(win, 0, 0, (top * (right + 1))[:right + 1], wall)
    for r in range(ph):
        put(win, 1 + r, 0, side[r % len(side)], wall)
        put(win, 1 + r, right, side[r % len(side)], wall)
        # spazio o spazio non separabile (identici a video) scrivono in
        # binario l'indice di riga: senza, le righe di solo prato sono
        # uguali a due a due e ncurses, quando la coda ne libera una, crede
        # che il campo sia scorso e lo ridipinge tutto (sfarfallio quando
        # il serpente scende)
        for c in range(pw):
            blank = ''.join('\u00a0' if r >> (2 * c + k) & 1 else ' '
                            for k in range(2))
            put(win, 1 + r, 1 + 2 * c, blank, pen(None, ARENA_BG[(r + c) % 2]))
    put(win, 1 + ph, 0, (bottom * (right + 1))[:right + 1], wall)
    return win


def top_view(stdscr, game, state, pen):
    """Il campo visto dall'alto: mirino, frutti e serpente sul prato."""
    def cell(r, c, glyphs, fg, bg, extra=0):
        put(stdscr, 2 + r, 1 + 2 * c, glyphs, pen(fg, bg, extra))

    # mirino laser: dalla testa fino al muro (o tutto il giro, a bordi aperti)
    if 'mirino' in game.assists and state in ('playing', 'paused'):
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

    # frutti: polpa a cupola + foglia verde in alto a destra
    for r, c in game.foods:
        fruit = FRUITS[(r + c) % len(FRUITS)]
        put(stdscr, 2 + r, 1 + 2 * c, '▟', pen(fruit, ARENA_BG[(r + c) % 2]))
        put(stdscr, 2 + r, 2 + 2 * c, '▙', pen(fruit, LEAF))

    for r, c, glyphs, fg, bg in snake_cells(game, state):
        cell(r, c, glyphs, fg, bg, curses.A_BOLD if fg == EYE else 0)


def render(stdscr, game, state, best, pen, eye=None):
    ph, pw = game.h, game.w
    right = 2 * pw + 1                            # colonna del muro destro
    stdscr.erase()

    # intestazione: titolo, tachimetro a 8 tacche (dalla velocità minima,
    # frenando, alla massima) e punti, che si illuminano a ogni pasto
    put(stdscr, 0, 0, " SNAKE ", pen(16, ACCENT, curses.A_BOLD))
    level = round(8 * (MAX_DELAY_MS - game.delay_ms) / (MAX_DELAY_MS - MIN_DELAY_MS))
    for i, bar in enumerate('▁▂▃▄▅▆▇█'):
        put(stdscr, 0, 8 + i, bar, pen(ACCENT if i < max(1, level) else PANEL, None))
    stats = f"punti {game.score}  ·  record {best} "
    flash = min(game.glow, default=len(GLOW)) < len(GLOW) - 1
    put(stdscr, 0, max(17, right + 1 - len(stats)), stats,
        pen(HEAD, None, curses.A_BOLD) if flash else pen(TEXT, None))

    # muri e prato: finestra pre-disegnata, copiata in C a ogni frame
    background(ph, pw, game.wrap, pen).overwrite(stdscr)

    if state == 'pov':
        pov(stdscr, game, eye, pen)
    else:
        top_view(stdscr, game, state, pen)

    # riquadro centrato sul campo: titolo, righe (testo, colore), suggerimento
    on = game.assists
    panels = {
        'paused': ("PAUSA", ACCENT, [("", TEXT)] + [
            (f"{key}  {label:<18} {'on' if name in on else 'off':>3}",
             ACCENT if name in on else DIM) for key, (name, label) in ASSISTS.items()],
            "spazio riprendi · q esci"),
        'gameover': ("GAME OVER", ALERT, [(f"punteggio {game.score}", TEXT)],
                     "r riprova · q esci"),
        'won': ("VITTORIA!", HEAD, [("campo pieno", TEXT),
                                    (f"punteggio {game.score}", TEXT)],
                "r ancora · q esci"),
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

    # piè di pagina: il richiamo comandi più lungo che entra, versione a destra
    hints = {'playing': ("WASD/frecce · indietro frena · m mirino · b bordi · g binge"
                         " · spazio pausa · q esci",
                         "WASD/frecce · spazio pausa e aiuti · q esci",
                         "frecce · spazio pausa e aiuti · q esci"),  # ≤ 2 * MIN_W
             'pov': ("←→ gira lo sguardo · ↑↓ cammina · spazio chiudi gli occhi",
                     "←→ gira · ↑↓ cammina · spazio esci")}
    footer = next((f for f in hints.get(state, ()) if len(f) <= 2 * pw), '')
    put(stdscr, 3 + ph, 1, footer, pen(DIM, None))
    version = f"v{__version__}"
    if len(footer) + len(version) + 2 <= 2 * pw:        # solo se non si tocca
        put(stdscr, 3 + ph, right - len(version), version, pen(DIM, None))

    stdscr.refresh()


# ------------------------------------------------------- uovo di Pasqua ---
# In pausa, ↑↑↓↓←→←→ (il codice più famoso dei videogiochi, senza B e A che
# qui sono già aiuti) apre gli occhi al serpente: la stessa partita, ferma,
# vista in prima persona e in 3D. È un raycaster: un raggio per ogni colonna
# di pixel, e ogni carattere '▀' vale due pixel (fg sopra, bg sotto), così il
# campo diventa uno schermo di 2·pw × 2·ph pixel quasi quadrati.
KONAMI = [UP, UP, DOWN, DOWN, LEFT, RIGHT, LEFT, RIGHT]
EYE_Z, BODY_Z, WALL_Z = 0.4, 0.75, 1.2   # altezze, in lati di cella
FRUIT_Z, FRUIT_R = 0.3, 0.22  # i frutti sono sfere: altezza del centro e raggio
PLANE = 0.8                   # tangente di metà campo visivo (~77° in tutto)
FAR = 24                      # a bordi aperti, oltre questa distanza è buio
SKY = (16, 16, 17, 18, 54)    # notte, dallo zenit all'orizzonte
BAYER = (0, 8, 2, 10, 12, 4, 14, 6, 3, 11, 1, 9, 15, 7, 13, 5)   # soglie /16 del
                              # dithering ordinato 4×4 che sfuma le fasce del cielo
LAWN = ((238, 236), (237, 235), (236, 234), (235, 233), (234, 233))  # nebbia
MOON, MOON_AZ = 230, -2.2     # colore e azimut (radianti) della falce di luna
_sky = random.Random(1)       # stelle fisse: (azimut in mezzi gradi, riga)
STARS = {(k, _sky.randrange(40)): _sky.choice((231, 250, 244))
         for k in range(720) if _sky.random() < 0.3}


class Eye:
    """Lo sguardo del serpente: posizione (in celle) e direzione (radianti)."""

    def __init__(self, game):
        (r, c), (dr, dc) = game.snake[0], game.direction
        self.angle = math.atan2(dr, dc)
        self.x, self.y = c + 0.5 + 0.3 * dc, r + 0.5 + 0.3 * dr   # occhi in avanti
        self.born = time.monotonic()             # per aprire le palpebre

    def move(self, game, d):
        """← → girano lo sguardo, ↑ ↓ camminano (non attraverso muri e corpo)."""
        self.angle += d[1] * math.pi / 24
        step = -d[0] * 0.2                       # ↑ avanti, ↓ indietro
        dx, dy = step * math.cos(self.angle), step * math.sin(self.angle)
        if self._free(game, self.x + 2 * dx, self.y):  # un asse alla volta:
            self.x = (self.x + dx) % game.w            # contro un muro si scivola
        if self._free(game, self.x, self.y + 2 * dy):
            self.y = (self.y + dy) % game.h

    @staticmethod
    def _free(game, x, y):
        r, c = math.floor(y), math.floor(x)
        if game.wrap:
            r, c = r % game.h, c % game.w
        return 0 <= r < game.h and 0 <= c < game.w and (r, c) not in game.snake[1:]


def pov(stdscr, game, eye, pen):
    """Il campo visto dagli occhi del serpente, dentro la cornice dei muri."""
    h, w, wrap = game.h, game.w, game.wrap
    far = FAR if wrap else math.inf              # a bordi chiusi c'è sempre un muro
    W, H, hz = 2 * w, 2 * h, h                   # pixel e riga dell'orizzonte
    scale = W / (2 * PLANE)                      # pixel per cella a distanza 1
    dx, dy = math.cos(eye.angle), math.sin(eye.angle)
    rays = [(dx - dy * PLANE * cam, dy + dx * PLANE * cam)        # da sinistra
            for cam in ((2 * x + 1) / W - 1 for x in range(W))]  # a destra
    age = time.monotonic() - eye.born

    def disc(cx, cy, radius):
        """I pixel di un cerchio, con le coordinate (u, v) relative al raggio."""
        for y in range(max(0, int(cy - radius)), min(H, int(cy + radius) + 1)):
            for x in range(max(0, int(cx - radius)), min(W, int(cx + radius) + 1)):
                u, v = (x + 0.5 - cx) / radius, (y + 0.5 - cy) / radius
                if u * u + v * v <= 1:
                    yield x, y, u, v

    # sfondo: cielo stellato (le stelle girano con lo sguardo) e prato
    azimuth = [int(math.degrees(math.atan2(ry, rx)) * 2) % 720 for rx, ry in rays]
    pix = []
    for y in range(hz):                          # fasce del cielo sfumate: soglia
        f = y / hz * (len(SKY) - 1)              # di Bayer per scegliere tra la
        i, f = int(f), 16 * (f - int(f))         # fascia e la successiva
        pix.append([STARS.get((a, y)) or SKY[i + (f > BAYER[y % 4 * 4 + x % 4])]
                    for x, a in enumerate(azimuth)])
    for y in range(hz, H):
        d = EYE_Z * scale / (y + 0.5 - hz)       # distanza del prato in questa riga
        fog = LAWN[min(len(LAWN) - 1, int(d / 3))]
        pix.append([fog[(math.floor(eye.x + d * rx) + math.floor(eye.y + d * ry)) & 1]
                    for rx, ry in rays])
    rel = (MOON_AZ - eye.angle + math.pi) % (2 * math.pi) - math.pi
    if abs(rel) < 1.2:
        for x, y, u, v in disc(W / 2 + math.tan(rel) * scale, hz * 0.35, max(3, H / 9)):
            if y < hz and (u - 0.6) ** 2 + (v + 0.2) ** 2 > 0.7:   # falce
                pix[y][x] = MOON

    # muri e corpo: si segue il raggio cella per cella (DDA). Il corpo è più
    # basso dei muri ma più alto degli occhi: dietro si vede solo ciò che lo
    # supera in altezza, quindi ogni colonna si riempie dal basso verso l'alto
    body = {cell: i for i, cell in enumerate(game.snake) if i}   # la testa è qui
    depth = [[math.inf] * W for _ in range(H)]
    for x, (rx, ry) in enumerate(rays):
        mx, my = math.floor(eye.x), math.floor(eye.y)
        ddx, ddy = abs(1 / rx) if rx else 1e30, abs(1 / ry) if ry else 1e30
        tx = (mx + 1 - eye.x if rx > 0 else eye.x - mx) * ddx
        ty = (my + 1 - eye.y if ry > 0 else eye.y - my) * ddy
        clip = H                                 # da qui in giù è già coperto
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
            u = (eye.y + d * ry if side == 0 else eye.x + d * rx) % 1   # lungo la faccia
            top = max(0, math.ceil(hz - ((BODY_Z if inside else WALL_Z) - EYE_Z) * k))
            span = range(top, min(clip, math.ceil(hz + EYE_Z * k)))
            if not inside:               # muro di mattoni: grigio con nebbia e
                gray = 250 - 2 * min(6, int(d / 2)) - 2 * side   # lato in ombra
                for y in span:
                    z = 3 * (EYE_Z + (hz - y - 0.5) / k)         # file sfalsate
                    seam = z % 1 < 0.15 or (1.5 * u + 0.5 * (int(z) % 2)) % 1 < 0.1
                    pix[y][x], depth[y][x] = (gray - 4 if seam and d < 10 else gray), d
                break
            i = body[(r, c)]             # segmento: luce o ombra per lato, giunture
            face = 22 if u < 0.1 else BODY[i * len(BODY) // len(game.snake)][side]
            for y in span:
                pix[y][x], depth[y][x] = face, d
            clip = min(clip, top)

    # frutti: sfere lucide con la foglia, che saltellano; dal più lontano
    sprites = []
    for fr, fc in game.foods:
        ox, oy = fc + 0.5 - eye.x, fr + 0.5 - eye.y
        if wrap:                                 # la copia più vicina
            ox, oy = (ox + w / 2) % w - w / 2, (oy + h / 2) % h - h / 2
        d = ox * dx + oy * dy                    # profondità lungo lo sguardo
        if 0.3 < d < far:
            sprites.append((d, oy * dx - ox * dy, fr, fc))   # (profondità, di lato)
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

    # palpebre a mandorla: si aprono all'inizio, poi un battito ogni 5 s
    lid = min(1, age / 0.6, abs(age % 5 - 4.9) * 10)
    if lid < 1:
        for x in range(W):
            opening = lid * hz * (1.3 - 0.3 * ((2 * x + 1) / W - 1) ** 2)
            for y in range(H):
                if abs(y + 0.5 - hz) > opening:
                    pix[y][x] = 16

    # due pixel per carattere; '▀' e '▄' a colori scambiati sono lo stesso
    # carattere, così (a, b) e (b, a) usano la stessa coppia colore
    for r in range(h):
        x = 1
        for (t, b), run in itertools.groupby(zip(pix[2 * r], pix[2 * r + 1])):
            n = len(list(run))
            glyph, fg, bg = ('▀', t, b) if t <= b else ('▄', b, t)
            put(stdscr, 2 + r, x, glyph * n, pen(fg, bg))
            x += n


# ---------------------------------------------------------------- main ---
def read_key(stdscr):
    """Il tasto premuto (-1 se nessuno): le lettere come str minuscola."""
    key = stdscr.getch()
    return chr(key).lower() if 0 < key < 128 else key


def main(stdscr):
    try:
        curses.curs_set(0)
    except curses.error:      # terminali che non sanno nascondere il cursore
        pass
    pen = make_pen()
    game, eye, state, best = None, None, 'playing', 0
    code = []                 # le ultime frecce premute in pausa
    next_tick = time.monotonic() + START_DELAY_MS / 1000   # prossimo passo

    def later():
        return time.monotonic() + game.delay_ms / 1000

    while True:
        ok, ph, pw = fits(*stdscr.getmaxyx())
        if game and (game.h, game.w) != (ph, pw):   # terminale ridimensionato:
            if state in ('playing', 'pov'):         # pausa, si riprende a mano
                state = 'paused'
            if ok:
                game.resize(ph, pw)                 # stessa partita
        if not ok:
            stdscr.erase()
            put(stdscr, 0, 1, f"Terminale troppo piccolo: serve almeno "
                              f"{MIN_H + 4}x{2 * MIN_W + 2}. q = esci")
            stdscr.refresh()
            if read_key(stdscr) == 'q':
                return
            continue
        game = game or Game(ph, pw)

        # attesa fino al prossimo passo: i tasti che non muovono il serpente
        # (aiuti, frenata) non fanno ripartire il conto alla rovescia
        stdscr.timeout(max(0, math.ceil((next_tick - time.monotonic()) * 1000))
                       if state == 'playing' else 40)
        key = read_key(stdscr)
        if key == 'q':
            return
        if key in ASSISTS:
            game.assists ^= {ASSISTS[key][0]}

        if state == 'playing':
            turned = key in KEYMAP and game.steer(KEYMAP[key])   # indietro frena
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
        elif key == 'r':                            # dopo game over o vittoria
            game.reset(ph, pw)
            state = 'playing'
        if state != 'playing':                      # da fermi il tempo non scorre
            next_tick = later()

        render(stdscr, game, state, best, pen, eye)


if __name__ == '__main__':
    try:
        curses.wrapper(main)
    except KeyboardInterrupt:
        pass
