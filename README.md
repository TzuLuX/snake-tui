<div align="center">

# 🐍 snake-tui

**Il classico serpente nel tuo terminale** — puro Python 3 con `curses`, zero dipendenze da installare.

![Versione](https://img.shields.io/badge/versione-1.2.0-orange)
![Python](https://img.shields.io/badge/Python-3.8%2B-4b8bbe?logo=python&logoColor=white)
![Dipendenze](https://img.shields.io/badge/dipendenze-nessuna-brightgreen)
![Piattaforme](https://img.shields.io/badge/piattaforme-Linux%20%C2%B7%20macOS%20%C2%B7%20WSL-8a2be2)

</div>

---

## 📸 Anteprima

<div align="center">
<a href="https://www.youtube.com/watch?v=kU8kt3JrYOM" title="Guarda il video su YouTube"><img src="docs/video-copertina.jpg" alt="Guarda il video su YouTube: un bot gioca a snake-tui fino a riempire tutto il campo" width="85%"></a>
<p><a href="https://www.youtube.com/watch?v=kU8kt3JrYOM"><img src="https://img.shields.io/badge/YouTube-guarda%20il%20video%20(1%20min)-FF0000?logo=youtube&logoColor=white" alt="Guarda il video su YouTube"></a>
<br><sub>un minuto di partita giocata da un bot, a velocità ×6, fino a riempire tutto il campo</sub></p>
</div>

Il gioco vive nel terminale (minimo **14×42** caratteri; più è grande, meglio si gioca). Ecco come appare in ogni stato:

<div align="center">
<img src="docs/screenshot-gioco.png" alt="Snake in partita: serpente verde ombreggiato con testa e coda affusolata, mela rossa su prato a scacchiera" width="85%">
</div>

<div align="center">
<img src="docs/screenshot-mirino.png" alt="Mirino laser: linea rossa tenue dalla testa al muro che si accende sul frutto; i bocconi mangiati risaltano lungo il corpo" width="85%">
<br><sub>con il <b>mirino laser</b> (tasto <code>m</code>): la linea si accende quando il frutto è sotto tiro; ogni boccone mangiato resta visibile finché non arriva alla coda</sub>
</div>

<div align="center">
<img src="docs/screenshot-bordi.png" alt="Bordi aperti: muri tratteggiati, il serpente esce a destra e rientra da sinistra; il tachimetro in alto segna una velocità ridotta da una frenata" width="85%">
<br><sub>con i <b>bordi aperti</b> (tasto <code>b</code>) si esce da un lato e si rientra dall'altro; il tachimetro in alto mostra la velocità (qui ridotta <b>frenando</b>: freccia opposta alla marcia)</sub>
</div>

<div align="center">
<img src="docs/screenshot-binge.png" alt="Modalità binge: decine di frutti sparsi per il prato e diversi bocconi lungo il corpo del serpente" width="85%">
<br><sub>in <b>modalità binge</b> (tasto <code>g</code>) compare un frutto nuovo a ogni passo, fino a coprire il 5% del campo: si cresce (e si accelera) in fretta</sub>
</div>

| Pausa | Game over |
|:--:|:--:|
| <img src="docs/screenshot-pausa.png" alt="Schermata di pausa: riquadro con lo stato degli aiuti e serpente con gli occhi chiusi" width="95%"> | <img src="docs/screenshot-gameover.png" alt="Game over: serpente contro il muro con gli occhi a X e punteggio finale" width="95%"> |

<div align="center">
<img src="docs/screenshot-vittoria.png" alt="Vittoria: campo completamente pieno di serpente verde" width="45%">
<br><sub>e se riempi proprio tutto il campo… 🏆</sub>
</div>

> Le immagini non sono "foto": sono generate dalla *vera* funzione `render()` del gioco — [vedi come](#-screenshot-come-sono-fatte).

## 🚀 Come iniziare

Niente da installare, niente venv: il gioco è un solo file, `snake.py`. Scaricalo dall'[ultima release](https://github.com/TzuLuX/snake-tui/releases/latest) e lancialo:

```bash
curl -LO https://github.com/TzuLuX/snake-tui/releases/latest/download/snake.py
python3 snake.py
```

Serve solo **Python 3** e un terminale che sappia mostrare Unicode (Linux, macOS o WSL). Dà il meglio con **256 colori** (praticamente tutti i terminali moderni: kitty, GNOME Terminal, iTerm2, Windows Terminal…); con 8 colori o in bianco e nero resta giocabile.

## 🎮 Controlli

| Tasto | Azione |
|:--:|:--|
| `↑` `↓` `←` `→` oppure `W A S D` | muovi il serpente; tenendo premuta la direzione di marcia scatta in avanti |
| freccia opposta alla marcia | **frena**: tenendola premuta il serpente rallenta sempre di più |
| `m` | aiuto: **mirino laser** on/off, una linea mostra la traiettoria fino al muro |
| `b` | aiuto: **bordi aperti** on/off, si esce da un lato e si rientra da quello opposto |
| `g` | **modalità binge** on/off: un frutto nuovo a ogni passo, invece di uno alla volta |
| `spazio` | pausa / riprendi (il riquadro di pausa mostra aiuti e binge attivi) |
| `r` | nuovo gioco (dopo game over o vittoria) |
| `q` | esci |

## 📜 Regole

- Ogni frutto mangiato (mela, arancia o prugna) vale **+1 punto** e fa crescere il serpente: il boccone lampeggia e poi resta visibile, fermo dove è stato mangiato, finché la coda non lo raggiunge: è lì che il serpente si allunga.
- A ogni frutto il gioco **accelera**: da 130 ms per passo fino a 55 ms (il massimo).
- **Frenare**: ogni pressione della freccia opposta alla marcia rallenta di 5 ms (fino a 250 ms per passo); tenendola premuta si frena progressivamente, ma il serpente non si ferma mai e non fa inversione. La frenata resta: il serpente torna veloce solo mangiando, frutto dopo frutto.
- Muri e proprio corpo = **game over**.
- **Aiuti per chi inizia**, tutti spenti all'avvio e attivabili in qualsiasi momento (anche in pausa):
  - **mirino laser** (`m`): la traiettoria diventa più accesa quando punta dritta sul frutto;
  - **bordi aperti** (`b`): i muri diventano tratteggiati e si possono attraversare; resta solo il proprio corpo da evitare;
- **Modalità binge** (`g`), spenta all'avvio e attivabile in qualsiasi momento: invece di un frutto alla volta ne compare uno nuovo a ogni passo, finché i frutti in campo non arrivano al 5% delle celle; mangiandoli se ne liberano altri. Spegnendola, i frutti rimasti restano lì e si torna a uno alla volta quando li hai mangiati tutti.
- Riempi l'intero campo e vinci — in teoria. 😄
- Il record della sessione è sempre in alto a destra. Ridimensionando il terminale la partita va in pausa e prosegue con punti, velocità, aiuti e binge intatti; se il campo si stringe e il serpente non ci sta più, viene ricentrato (e, se è troppo lungo, perde la parte di coda in eccesso).
- 🥚 C'è un **uovo di Pasqua**: in pausa, prova il codice più famoso della storia dei videogiochi (solo le frecce, niente B e A).

## 🧠 Come è fatto

Un solo file, due mondi separati:

| Pezzo | Ruolo |
|:--|:--|
| `Game` | logica pura (mosse, cibo, punteggio, collisioni) — **senza curses**, facile da testare in headless |
| `snake_cells()` | sceglie i glifi di ogni segmento: testa con occhi, corpo ombreggiato, coda affusolata |
| `render()` / `top_view()` / `main()` | interfaccia TUI: muri, prato, frutti, riquadri di pausa / game over / vittoria |
| `pov()` / `Eye` | 🥚 l'uovo di Pasqua (meglio scoprirlo giocando che leggendolo qui) |
| `make_pen()` | colori xterm-256 → coppie curses, allocate al volo (con ripiego a 8 colori e monocromatico) |
| costanti in testa al file | il "tuning" del gioco (`START_DELAY_MS`, `MIN_DELAY_MS`, `SPEEDUP_MS`, …) e la palette (`BODY`, `HEAD`, `FRUITS`, `ARENA_BG`, …) |

| Costante | Valore | Significato |
|:--|--:|:--|
| `START_DELAY_MS` | 130 | passo iniziale (ms) |
| `MIN_DELAY_MS` | 55 | velocità massima |
| `SPEEDUP_MS` | 4 | accelerazione per ogni cibo |
| `BRAKE_MS` | 5 | rallentamento per ogni pressione della freccia opposta alla marcia |
| `MAX_DELAY_MS` | 250 | velocità minima raggiungibile frenando |
| `BINGE_PCT` | 5 | modalità binge: frutti in campo al massimo (% delle celle) |
| `MIN_H × MIN_W` | 10 × 20 | campo minimo giocabile (in celle) |

### 🎨 La grafica

curses non permette di disegnare glifi propri: i caratteri li disegna il terminale con il suo font. Però Unicode offre già una "tavolozza" ricchissima, e i terminali moderni disegnano **blocchi** (`█ ▀ ▄ ▟ ▕ …`) e **linee** (`─ ━ ╭ …`) da soli, al pixel, senza passare dal font. Il gioco usa solo quelli, più un paio di simboli comuni (`● × ·`):

- **celle quadrate**: ogni cella del campo è larga 2 caratteri (un carattere è alto circa il doppio della larghezza), così il serpente si muove alla stessa velocità in orizzontale e in verticale;
- **2 colori per carattere**: con `▀ ▄ ▟ ▙ …` il colore di primo piano e quello di sfondo diventano "pixel" di mezza cella;
- **corpo a tubo**: metà in luce e metà in ombra (luce dall'alto a sinistra), con una sfumatura dalla testa alla coda; due tratti affiancati restano sempre distinguibili;
- **testa** gialla con gli occhi rivolti verso la direzione di marcia (`-` in pausa, `×` al game over); **coda** che si assottiglia (mezzo tubo, poi una linea);
- **mirino laser**: una linea sottile dalla testa al muro, sotto frutto e serpente; **boccone**: un lampo bianco che sfuma in verde chiaro e resta sul corpo finché non lo raggiunge la coda;
- **tachimetro** a 8 tacche (`▁▂▃▄▅▆▇█`) accanto al titolo; **muri tratteggiati** quando i bordi sono aperti;
- **frutti** a cupola con la foglia, **prato** a scacchiera, **muri** pieni e riquadri arrotondati per pausa / game over / vittoria.

## 📁 Struttura

```
snake-tui/
├── snake.py                     # il gioco: logica + TUI curses
├── scripts/
│   └── generate_screenshots.py  # rigenera le immagini del README
├── docs/                        # screenshot PNG (generate, non foto) e copertina del video
├── .gitignore
└── README.md
```

## 🖼️ Screenshot: come sono fatte

Le immagini in `docs/` (copertina del video a parte, che è un fotogramma del video) sono **fedeli al gioco**: `scripts/generate_screenshots.py` fa passare la vera funzione `snake.render()` attraverso uno schermo simulato che cattura ogni carattere e i suoi colori, poi le ridisegna con Pillow dentro una finestra "stile terminale". Blocchi e linee vengono disegnati come rettangoli e archi, proprio come fanno kitty, VTE o Windows Terminal.

Per rigenerarle (serve solo Pillow):

```bash
pip install pillow
python3 scripts/generate_screenshots.py
```

---

<div align="center">

Fatto con 🐍 e `curses` — buon divertimento!

</div>
