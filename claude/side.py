#!/usr/bin/env python3
"""Claude Code side panel — a tall column of this session's info, in a terminal split left of it.

The side-panel mod's /side opens it (Ghostty: a split to the left, sized to WIDTH columns):
    python3 ~/.claude/side.py <key>
<key> names the feed the mod keeps at ~/.claude/side/<key>.json: the session id, its transcript, the
Ghostty terminal id of this split, the session's Claude Code pid, and the agents and background tasks
the engine lists. The
title, artifacts, PRs and skills come from statusline.py's own readers and caches, so the two agree.
The panel exits (and Ghostty closes the split) when the feed says the session ended or /side
closed it, when that Claude Code process is gone (killed, crashed: no end was written), or when the
feed has stood still for QUIET seconds (the mod was turned off). Ctrl+C closes it too.
A saved change to this file or statusline.py restarts the panel in place, so open panels draw the new code.
In Ghostty the last section shows every Claude Code session open in any Ghostty window, read from the
terminals' titles, as a grid (SESS_GRID): a cell per session of its own animal (CRITTERS), drawn as an 8x3
pixel picture (PIXELS) where the panel has the lines, a short title under it, and an orange line under that
while it works. Under the grid, the full title of the session the mouse
is over (mode 1003 reports the moves), else of this panel's own. A click on a cell or that title brings the
session's window to the front, on whichever display it is. This panel's own session comes first, on
HERE_BG: the terminal the panel split from, which the feed names, else the one session in the
panel's own Ghostty tab, else the one whose title is this session's title.
The 접기 button at the right of the session id folds the panel as narrow as Ghostty lets a split go (a tenth
of it and its neighbour): a strip of the sessions' animals and short titles, each still a click to its
window; a click anywhere else on the strip unfolds it.
"""
import fcntl, importlib.util, json, os, re, select, signal, struct, subprocess, sys, termios, time

# ---------- user knobs ----------
WIDTH = 34                # columns the split is sized to when it opens
FOLDED = 1                # columns asked for when folded; Ghostty stops at a tenth of the split and its neighbour
TICK = 1.0                # seconds between redraws
ART_MAX = 6               # artifacts listed, newest first
PR_MAX = 6                # PRs listed, newest first
SKILL_MAX = 8             # skills listed, most recently used first
STALE = 30                # seconds without a feed update before the panel says the session stopped answering
QUIET = 120               # seconds without a feed update before the panel closes itself
SESSIONS_EVERY = 2        # seconds between asking Ghostty for its terminals (the open panels share one answer)
IDLE_MARK = "\u2733"      # ✳ the mark Claude Code puts before its title while it waits for you
# the critter before each session in the 세션 list: handed out in this order as sessions show up, kept till the
# session closes, and from the start again past the last. [] puts back Claude Code's own marks (✳, spinner)
CRITTERS = "🐻 🐰 🐱 🐶 🐹 🐥 🐼 🐨 🦊 🐸 🐧 🐯 🦁 🐷 🐮 🐵 🐭 🦄 🦦 🦝 🦔 🐙 🐳 🦉 🐢".split()
BUSY_SIGN, IDLE_SIGN = "💦", "💤"   # beside a critter: its session works / waits for you
CRITTER_HOLD = 30         # seconds a session may be missing from Ghostty's list and still keep its critter
HERE_BG = 23              # behind this panel's own session, first in the 세션 list (xterm-256)
SESS_GRID = True          # the 세션 section as a grid of animals with short titles; False: a row per session
GRID_CELL = 10            # columns a session's cell takes in the grid; as many cells as fit make a row
HOVER_HOLD = 10           # seconds the title under the grid stays on the session the mouse last went over
SESS_PIXELS = True        # the grid draws each animal as its PIXELS picture when every row fits; False: the emoji
INK = "1c1c1c"            # eyes and noses in the pictures
# each critter's picture: 6 rows of 8 pixels, "." see-through, each letter a color (RGB hex). Drawn with half
# blocks, a cell's top and bottom pixel, so a picture takes 8 columns and 3 lines. A critter without one: its emoji.
PIXELS = {
    "🐻": ("BB....BB BBBBBBBB BkBBBBkB BBmmmmBB BBmkkmBB .BBBBBB.", dict(B="9a6532", m="d9b48a", k=INK)),
    "🐰": (".Wp..pW. .Wp..pW. WWWWWWWW WkWWWWkW WWWppWWW .WWWWWW.", dict(W="f2f2f2", p="f4a6b8", k=INK)),
    "🐱": ("Y......Y YY....YY YsYsYsYY YkYYYYkY YYYppYYY .YYYYYY.", dict(Y="f5b041", s="d68910", p="f1948a", k=INK)),
    "🐶": ("DD....DD DTTTTTTD DTkTTkTD DTTwwTTD .TwkkwT. ..TTTT..", dict(T="d4a26a", D="7b4a1e", w="f3e5d0", k=INK)),
    "🐹": (".p....p. HHHHHHHH HkHHHHkH wwHppHww wwwwwwww .wwwwww.", dict(H="e8a85c", w="fbeee0", p="f4a6b8", k=INK)),
    "🐥": ("...YY... ..YYYY.. .YkYYkY. .YYooYY. YYYYYYYY .YYYYYY.", dict(Y="ffd93b", o="f39c12", k=INK)),
    "🐼": ("KK....KK KWWWWWWK WKKWWKKW WWWWWWWW WWWKKWWW .WWWWWW.", dict(W="f5f5f5", K="3a3a3a")),
    "🐨": ("GGG..GGG GlGGGGlG GGkGGkGG GGGkkGGG GGGkkGGG .GGGGGG.", dict(G="9e9e9e", l="dcdcdc", k=INK)),
    "🦊": ("O......O OO....OO OOOOOOOO wkOOOOkw .wwOOww. ...kk...", dict(O="e67e22", w="fbeee0", k=INK)),
    "🐸": (".FF..FF. FWkFFWkF FFFFFFFF FFFFFFFF FrrrrrrF .FFFFFF.", dict(F="5dbb63", W="f5f5f5", r="a83232", k=INK)),
    "🐧": ("..KKKK.. .KWWWWK. KWkWWkWK KWWooWWK KKWWWWKK .KKKKKK.", dict(K="455a64", W="f5f5f5", o="f39c12", k=INK)),
    "🐯": ("TT....TT TTkTTkTT TkTTTTkT TTwwwwTT kTwkkwTk .TTwwTT.", dict(T="f39c12", w="fbeee0", k=INK)),
    "🦁": (".MMMMMM. MMYYYYMM MYkYYkYM MYYkkYYM MMYYYYMM .MMMMMM.", dict(M="b9770e", Y="f7c873", k=INK)),
    "🐷": ("PP....PP PPPPPPPP PkPPPPkP PPssssPP PPskksPP .PPPPPP.", dict(P="f5a9b8", s="e07a93", k=INK)),
    "🐮": ("y......y WWWWWKKW WkWWWKkW WWWWWWWW .pppppp. .pkppkp.", dict(W="f5f5f5", K="3a3a3a", p="f4a6b8", y="e0c068", k=INK)),
    "🐵": ("..BBBB.. .BffffB. fBkffkBf fBffffBf .BfkkfB. ..BBBB..", dict(B="8b5a2b", f="e8c39e", k=INK)),
    "🐭": ("GG....GG GpG..GpG .GGGGGG. .GkGGkG. ..GppG.. ...GG...", dict(G="b0b0b0", p="f4a6b8", k=INK)),
    "🦄": ("...yy... ...yy... mWWWWWWm mWkWWkWm .WWppWW. ..WWWW..", dict(W="f5f5f5", y="f7dc6f", m="bb8fce", p="f4a6b8", k=INK)),
    "🦦": (".O....O. OOOOOOOO OkOOOOkO OllkkllO .llllll. ..OOOO..", dict(O="8d6e63", l="d7ccc8", k=INK)),
    "🦝": ("GG....GG GGGGGGGG KKKGGKKK KwKwwKwK .GwkkwG. ..GGGG..", dict(G="9e9e9e", K="3a3a3a", w="eeeeee", k=INK)),
    "🦔": (".SSSSSS. SSSSSSSS SSttttSS StkttktS .ttkktt. ..tttt..", dict(S="6d4c41", t="d7b98e", k=INK)),
    "🐙": ("..OOOO.. .OOOOOO. .OkOOkO. .OOOOOO. OOOOOOOO O.O..O.O", dict(O="e57399", k=INK)),
    "🐳": ("...c.c.. ....c... .BBBBB.B BBBBkBBB Bllllll. .BBBBB..", dict(B="4fa3e0", l="d6eaf8", c="aed6f1", k=INK)),
    "🦉": ("B......B BB....BB BWWBBWWB BWkBBkWB BBBooBBB .BBBBBB.", dict(B="8d6e63", W="f5f5f5", o="f39c12", k=INK)),
    "🐢": (".GGGG... GgGgGG.. GGgGgGll GgGgGGlk GGGGGGll .l..l...", dict(G="2e7d32", g="66bb6a", l="9ccc65", k=INK)),
}
# each section's colors (xterm-256): ACCENT for the bar beside its rows, counts, links; PILL behind its header
ACCENT = dict(art=74, pr=141, skill=179, agent=176, shell=108, sess=152)
PILL = dict(art=24, pr=61, skill=94, agent=96, shell=65, sess=30)
BAR = "\u258e"            # ▎ the bar beside a section's rows
RULE = 238                # the line under the title
BUTTON_BG, BUTTON_FG = 238, 252   # the 접기 / 펼치기 buttons

FEED_DIR = os.path.expanduser("~/.claude/side")
HERE = os.path.dirname(os.path.realpath(__file__))

spec = importlib.util.spec_from_file_location("statusline", os.path.join(HERE, "statusline.py"))
sl = importlib.util.module_from_spec(spec); spec.loader.exec_module(sl)
R, C, fg, vlen, render = sl.R, sl.C, sl.fg, sl.vlen, sl.render
ICON = dict(title=sl.I_TITLE, sid=sl.I_SID, art=sl.I_ART, pr=sl.I_PR, agent=sl.I_AGENT, shell="\uf120", skill="\uf0d0",
            sess="\uf2d0",
            running="\uf110", done="\uf00c", failed="\uf00d", idle="\uf28b")


def read_feed(key):
    try:
        with open(os.path.join(FEED_DIR, f"{key}.json"), encoding="utf-8") as f: return json.load(f)
    except Exception: return None


def term_size():
    """(columns, rows, pixel width) of this terminal; pixels 0 where the terminal does not say."""
    try:
        rows, cols, xpix, _ = struct.unpack("HHHH", fcntl.ioctl(sys.stdout.fileno(), termios.TIOCGWINSZ, b"\0" * 8))
        return cols, rows, xpix
    except Exception:
        s = os.get_terminal_size(); return s.columns, s.lines, 0


def osa(script):
    try: return subprocess.run(["osascript", "-e", script], capture_output=True, text=True, timeout=5).returncode == 0
    except Exception: return False


def fit_width(term_id, width=WIDTH):
    """Move the divider on our right until this split is `width` columns. Ghostty resizes by pixels, so
    measure what one step did and correct; a few steps land within a column."""
    if not re.fullmatch(r"[\w-]+", term_id or ""): return
    per_col = None
    for _ in range(6):
        cols, _, xpix = term_size()
        diff = cols - width
        if abs(diff) <= 1: return
        if per_col is None: per_col = (xpix / cols / 2) if xpix and cols else 4.0   # pixels to points, first guess
        amount = max(1, min(4000, round(abs(diff) * per_col)))
        way = "left" if diff > 0 else "right"
        if not osa(f'tell application "Ghostty" to perform action "resize_split:{way},{amount}" on terminal id "{term_id}"'): return
        time.sleep(0.25)
        moved = abs(cols - term_size()[0])
        if moved == 0: return
        per_col = amount / moved


def set_echo(is_on):
    """Turn the keyboard's echo and line editing on or off. Off, a key or a wheel turn in the panel
    prints nothing over it. Ctrl+C still closes the panel. Echo goes back on as the panel leaves,
    even after a restart on new code (exec keeps the tty's settings, not what we saved)."""
    try:
        fd = sys.stdin.fileno()
        if not os.isatty(fd): return
        attrs = termios.tcgetattr(fd)
        flags = termios.ECHO | termios.ICANON
        attrs[3] = attrs[3] | flags if is_on else attrs[3] & ~flags
        termios.tcsetattr(fd, termios.TCSANOW, attrs)
    except Exception: pass


MOUSE = re.compile(rb"\033\[<(\d+);(\d+);(\d+)([Mm])")      # the mouse as the terminal reports it (SGR, mode 1006)


def mouse(timeout, buf):
    """Wait up to `timeout` seconds for input and return [(kind, column, row)] (1 = left, top): "up" where the
    left button was let go, "move" where the mouse went with no button down. Keys, wheel turns and drags are
    read and dropped. `buf` keeps a report cut in two between reads."""
    fd = sys.stdin.fileno()
    try:
        if not os.isatty(fd): time.sleep(timeout); return []
        if not select.select([fd], [], [], timeout)[0]: return []
        data = buf.pop() + os.read(fd, 4096) if buf else os.read(fd, 4096)
    except Exception:
        time.sleep(timeout); return []
    found, end = [], 0
    for m in MOUSE.finditer(data):
        button, end = int(m.group(1)), m.end()
        x, y = int(m.group(2)), int(m.group(3))
        if m.group(4) == b"m" and button & 0xE3 == 0: found.append(("up", x, y))   # left button let go, not a wheel or a drag
        elif button & 0xE3 == 35: found.append(("move", x, y))                     # moved (32) with no button (3)
    rest = data[end:]
    at = rest.rfind(b"\033")
    if at >= 0 and len(rest) - at < 32: buf.append(rest[at:])
    return found


# Every Ghostty terminal: window id, tab id, terminal id, title. Unit separators, so a title can hold anything else.
LIST_SCRIPT = "\n".join([
    "set sep to character id 31",
    'set out to ""',
    'tell application "Ghostty"',
    "  repeat with w in every window",
    "    set wid to id of w",
    "    repeat with b in every tab of w",
    "      set bid to id of b",
    "      repeat with t in every terminal of b",
    "        set out to out & wid & sep & bid & sep & (id of t) & sep & (name of t) & linefeed",
    "      end repeat",
    "    end repeat",
    "  end repeat",
    "end tell",
    "return out",
])


def ghostty_terms():
    """[(window id, tab id, terminal id, title)] of every Ghostty terminal; [] outside Ghostty. Asked at most every
    SESSIONS_EVERY seconds: the open panels share one answer in FEED_DIR."""
    if os.environ.get("TERM_PROGRAM") != "ghostty": return []   # asking Ghostty would launch it
    path = os.path.join(FEED_DIR, "ghostty-tabs.txt")            # not ghostty-terms.txt: that one has no tab
    text = None
    try:
        if time.time() - os.stat(path).st_mtime < SESSIONS_EVERY:
            with open(path, encoding="utf-8") as f: text = f.read()
    except Exception: pass
    if text is None:
        try:
            ran = subprocess.run(["osascript", "-e", LIST_SCRIPT], capture_output=True, text=True, timeout=5)
            text = ran.stdout if ran.returncode == 0 else ""
        except Exception: text = ""
        try:
            tmp = f"{path}.{os.getpid()}"
            with open(tmp, "w", encoding="utf-8") as f: f.write(text)
            os.replace(tmp, path)
        except Exception: pass
    return [tuple(p) for p in (line.split("\x1f") for line in text.splitlines()) if len(p) == 4]


def session_rows(terms):
    """The Claude Code sessions among Ghostty's terminals: a title that opens with a mark (✳ waiting for
    you, a spinner while it works) and a space. Grouped by window, each window's in Ghostty's order."""
    out = []
    for window, tab, term_id, title in terms:
        if len(title) < 3 or title[1] != " " or title[0].isalnum() or title[0] in "~/.": continue
        out.append(dict(window=window, tab=tab, id=term_id, mark=title[0], title=title[2:].strip()))
    return sorted(out, key=lambda s: s["window"])             # stable: a window's own order is kept


def own_first(sessions, terms, feed, own_title):
    """Find this panel's own session, mark it "is_here" and move it to the front. It is the terminal the panel
    split from (the feed names it); else the one session in the panel's own tab; else the one whose title is
    this session's title. Claude Code's terminal title and the session's title often differ, so the last is
    a fallback only. None found: the list stays as it was."""
    want = feed.get("sessionTermId")
    found = [s for s in sessions if want and s["id"] == want]
    if not found:
        tab = next((t[1] for t in terms if feed.get("termId") and t[2] == feed["termId"]), None)
        found = [s for s in sessions if tab and s["tab"] == tab]
    if len(found) != 1:
        found = [s for s in sessions if own_title and s["title"] == own_title]
    if len(found) != 1: return sessions
    found[0]["is_here"] = True
    return found + [s for s in sessions if s is not found[0]]


def give_critters(sessions):
    """Set each session's "critter" from CRITTERS. A session, known by its Ghostty terminal, keeps its place
    while it is open; a new one takes the first place no other holds. The places live in FEED_DIR, so every
    open panel gives a session the same critter. One missing from the list (its title swapped for a moment,
    a failed ask) keeps its place for CRITTER_HOLD seconds, so a blip does not shuffle them."""
    if not CRITTERS: return
    path = os.path.join(FEED_DIR, "critters.json")
    try:
        with open(path, encoding="utf-8") as f: saved = json.load(f)
        held = {k: int(v) for k, v in saved["held"].items()}
        gone = {k: float(v) for k, v in saved["gone"].items() if k in held}
    except Exception: saved, held, gone = None, {}, {}
    now, open_ids = time.time(), {s["id"] for s in sessions}
    for tid in list(held):
        if tid in open_ids: gone.pop(tid, None)
        elif now - gone.setdefault(tid, now) > CRITTER_HOLD: del held[tid], gone[tid]
    taken, place = set(held.values()), 0
    for s in sessions:
        if s["id"] not in held:
            while place in taken: place += 1
            held[s["id"]] = place; taken.add(place)
        s["critter"] = CRITTERS[held[s["id"]] % len(CRITTERS)]
    if {"held": held, "gone": gone} != saved:
        try:
            tmp = f"{path}.{os.getpid()}"
            with open(tmp, "w", encoding="utf-8") as f: json.dump({"held": held, "gone": gone}, f)
            os.replace(tmp, path)
        except Exception: pass


def badge(s, room=99):
    """What stands before a session's title: its critter with 💦 while it works or 💤 while it waits for you;
    Claude Code's own mark (spinner orange, ✳ dim) when it has no critter or `room` columns are too few."""
    is_idle = s["mark"] == IDLE_MARK
    if s.get("critter"):
        b = s["critter"] + (IDLE_SIGN if is_idle else BUSY_SIGN)
        if vlen(b) <= room: return b
    return fg(C["dim"] if is_idle else C["warn"]) + s["mark"] + R


def title_look(s):
    """A session title's style: bold for this panel's own session. Beside a critter, a waiting session's title
    is dimmer, since 💤 and 💦 do not tell apart by color the way the orange spinner did."""
    if s.get("is_here"): return f"\033[1m{fg(C['title_fg'])}"
    return fg(C["stat_label"] if s.get("critter") and s["mark"] == IDLE_MARK else C["stat_fg"])


def lit(text, width):
    """`text` on HERE_BG, filled out to `width` columns. A reset inside it puts the background back."""
    on = f"\033[48;5;{HERE_BG}m"
    return on + text.replace(R, R + on) + " " * max(0, width - vlen(text)) + R


def hit(targets, x, line):
    """What the mouse at column `x` of `line` (0 = top) answers to: an action from `targets`, or None."""
    for lo, hi, action in targets.get(line, ()):
        if lo <= x <= hi: return action
    return None


def hovered(hover):
    """The terminal id of the session the mouse went over in the grid, until HOVER_HOLD seconds without a move."""
    return hover["id"] if time.time() - hover["at"] < HOVER_HOLD else None


def center(text, width):
    pad = max(0, width - vlen(text))
    return " " * (pad // 2) + text + " " * (pad - pad // 2)


def short(text, width):
    """`text` cut to `width` columns with "…", no space left before the "…"."""
    if vlen(text) <= width: return text
    while text and vlen(text.rstrip() + "…") > width: text = text[:-1]
    return text.rstrip() + "…"


def rgb(hex6, ground=38):
    """The escape for color `hex6` (RRGGBB) as foreground (38) or background (48)."""
    return f"\033[{ground};2;{int(hex6[0:2], 16)};{int(hex6[2:4], 16)};{int(hex6[4:6], 16)}m"


def picture(critter):
    """The critter's PIXELS picture as 3 lines of 8 columns, or None. Each cell draws its top pixel as the color
    of an upper half block and its bottom pixel as the block's background (or a lower half block alone)."""
    if critter not in PIXELS: return None
    art, colors = PIXELS[critter]
    px = [[colors.get(ch) for ch in row] for row in art.split()]
    out = []
    for top, bottom in zip(px[0::2], px[1::2]):
        line = ""
        for up, down in zip(top, bottom):
            if up and down: line += f"{rgb(up)}{rgb(down, 48)}\u2580{R}"
            elif up: line += f"{rgb(up)}\u2580{R}"
            elif down: line += f"{rgb(down)}\u2584{R}"
            else: line += " "
        out.append(line)
    return out


def grid(sessions, width, room, targets, top, hover):
    """The 세션 section as a grid, in at most `room` lines: a cell per session of its animal, a short title under it,
    and an orange line under that while it works; this panel's own session first, its cell on HERE_BG. The animals
    are PIXELS pictures when every row fits that way (5 lines a row), else their emoji (3 lines a row). Under the
    grid, the full title of the session the mouse is over (`hover`, its terminal id), else of this panel's own.
    `top` is the panel line the grid starts at, for `targets` as in frame()."""
    a, w = ACCENT["sess"], width - 3
    per = max(1, w // GRID_CELL)
    cell = w // per
    rows = [sessions[i:i + per] for i in range(0, len(sessions), per)]
    tall = 5 if SESS_PIXELS and cell >= 8 and len(rows) * 5 + 3 <= room and any(s.get("critter") in PIXELS for s in sessions) else 3
    shown = rows[:max(0, (room - 3) // tall)]                  # the rule and 2 lines of title go under the rows
    out = []
    for cells in shown:
        lines = [[] for _ in range(tall)]
        for s in cells:
            face = (picture(s.get("critter")) or ["", s.get("critter") or badge(s), ""]) if tall == 5 else [s.get("critter") or badge(s)]
            parts = [center(f, cell) for f in face] + [
                     title_look(s) + center(short(s["title"], cell - 1), cell) + R,
                     fg(C["warn"]) + center("━━" if s["mark"] != IDLE_MARK else "", cell) + R]
            for i, part in enumerate(parts): lines[i].append(lit(part, cell) if s.get("is_here") else part)
        for parts in lines:
            targets[top + len(out)] = [(4 + j * cell, 3 + (j + 1) * cell, ("focus", s["id"])) for j, s in enumerate(cells)]
            out.append(f" {fg(a)}{BAR}{R} " + "".join(parts))
    left = sum(len(cells) for cells in rows[len(shown):])
    if room - len(out) < 1: return out
    tail = f" +{left}" if left else ""
    out.append(f" {fg(a)}{BAR}{R} {fg(RULE)}{'─' * max(0, w - vlen(tail))}{fg(C['stat_label'])}{tail}{R}")
    s = next((x for x in sessions if hover and x["id"] == hover), None) or next((x for x in sessions if x.get("is_here")), None)
    if not s: return out
    mark = badge(s)
    for i, text in enumerate(wrap(s["title"], max(1, w - vlen(mark) - 1), 2)[:max(0, room - len(out))]):
        text = f"{mark if i == 0 else ' ' * vlen(mark)} \033[1m{fg(C['title_fg'])}{text}{R}"
        targets[top + len(out)] = [(4, width, ("focus", s["id"]))]
        out.append(f" {fg(a)}{BAR}{R} " + (lit(text, w) if s.get("is_here") else text))
    return out


def focus_terminal(term_id):
    """Bring the Ghostty window holding `term_id` to the front, on whichever display it is, that split focused."""
    if not re.fullmatch(r"[\w-]+", term_id or ""): return
    script = f'tell application "Ghostty"\nactivate\nfocus terminal id "{term_id}"\nend tell'
    try:
        subprocess.Popen(["osascript", "-e", script], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, start_new_session=True)
    except Exception: pass


def is_gone(pid):
    """Whether the Claude Code process `pid` has ended. Unknown (no pid) is not gone."""
    if not isinstance(pid, int) or pid <= 1: return False
    try: os.kill(pid, 0)
    except ProcessLookupError: return True
    except Exception: pass                                     # exists, someone else's: not ours to judge
    return False


def close_split(term_id):
    """Ghostty keeps a split whose command ended, empty; close ours once this process is gone (so
    Ghostty has nothing running to ask about). Detached, so it outlives us."""
    if not re.fullmatch(r"[\w-]+", term_id or ""): return
    script = f'tell application "Ghostty" to if exists terminal id "{term_id}" then close terminal id "{term_id}"'
    try:
        subprocess.Popen(["/bin/sh", "-c", 'sleep 0.5; exec osascript -e "$0"', script],
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    except Exception: pass


def wrap(text, width, max_lines):
    """Lines of `text` no wider than `width` display columns, the last cut with "…"."""
    lines, cur = [], ""
    for ch in text:
        if vlen(cur + ch) > width:
            lines.append(cur); cur = ch
        else: cur += ch
    if cur: lines.append(cur)
    if len(lines) > max_lines:
        lines = lines[:max_lines]
        last = lines[-1]
        while last and vlen(last + "…") > width: last = last[:-1]
        lines[-1] = last + "…"
    return lines


def cut(text, width):
    if vlen(text) <= width: return text
    while text and vlen(text + "…") > width: text = text[:-1]
    return text + "…"


def header(kind, label, count, is_lit):
    """A section's pill in its color, or dim when the section is empty."""
    icon = f"{ICON[kind]} " if sl.RIGHT_ICONS else ""
    if not is_lit: return render([(235, C["dim"], f"{icon}{label} {count}")])
    return render([(PILL[kind], 255, f"{icon}{label} \033[1m{count}")])


def row(accent, text):
    """One row of a section: its colored bar, then `text` (width - 3 columns)."""
    return f" {fg(accent)}{BAR}{R} {text}{R}"


def more(accent, n):
    return row(accent, f"{fg(C['stat_label'])}+{n}")


def frame(feed, width, rows, sessions=None, targets=None, hover=None):
    """The panel's lines. `sessions` (Ghostty's, from session_rows) adds the last section and the fold
    button; `hover`, the terminal id of the session the mouse is over, picks the title under the grid.
    `targets` gets what the mouse answers to per line index: [(first column, last column, action)]."""
    if targets is None: targets = {}
    sid = feed.get("sessionId") or ""
    out = []
    if not sid:
        return [f"{fg(C['dim'])}세션 정보를 기다리는 중…{R}"]
    own = sl.session_title(sid)                                # kept: `title` is reused below
    title = own or "(제목 아직 없음)"
    for line in wrap(f"{ICON['title']} {title}" if sl.RIGHT_ICONS else title, width, 3):
        out.append(f"\033[1m{fg(C['title_fg'])}{line}{R}")
    pill = render([(C["model_bg"], C["model_fg"], (f"{ICON['sid']} " if sl.RIGHT_ICONS else "sid ") + sid[:8])])
    if sessions is not None:                                   # clicks reach us: the 접기 button at the right
        button = render([(BUTTON_BG, BUTTON_FG, "‹ 접기")])   # plain ‹, not a font icon: shows in any font
        targets[len(out)] = [(width - vlen(button) + 1, width, ("fold",))]
        pill += " " * max(1, width - vlen(pill) - vlen(button)) + button
    out.append(pill)
    out.append(f"{fg(RULE)}{'─' * width}{R}")
    if feed.get("ended"):
        out.append(f"{fg(C['dim'])}세션이 끝났어요.{R}")
        return out
    if time.time() - (feed.get("at") or 0) / 1000 > STALE:
        out += [f"{fg(C['warn'])}세션이 {STALE}초 넘게 응답이 없어요{R}", ""]

    try: prs, arts, skills = sl.session_outputs(sid, feed.get("transcript") or "")
    except Exception: prs, arts, skills = [], [], []
    w = width - 3                                              # what a row leaves for its text

    a = ACCENT["art"]
    out.append(header("art", "아티팩트", len(arts), bool(arts)))
    for url, title in list(reversed(arts))[:ART_MAX]:
        out.append(row(a, f"{fg(a)}{sl.art_link(url, title, w)}"))
    if len(arts) > ART_MAX: out.append(more(a, len(arts) - ART_MAX))
    out.append("")

    a = ACCENT["pr"]
    out.append(header("pr", "PR", len(prs), bool(prs)))
    for url, num in list(reversed(prs))[:PR_MAX]:
        out.append(row(a, sl.pr_badge(url, num)))
    if len(prs) > PR_MAX: out.append(more(a, len(prs) - PR_MAX))
    out.append("")

    a = ACCENT["skill"]
    out.append(header("skill", "스킬", len(skills), bool(skills)))
    for name, uses in list(reversed(skills))[:SKILL_MAX]:
        times = f" ×{uses}" if uses > 1 else ""
        out.append(row(a, f"{fg(C['stat_fg'])}{cut(name, w - len(times))}{fg(a)}{times}"))
    if len(skills) > SKILL_MAX: out.append(more(a, len(skills) - SKILL_MAX))
    out.append("")

    a = ACCENT["agent"]
    agents = feed.get("agents") or []
    active = [x for x in agents if x.get("status") in ("pending", "running", "waiting")]
    out.append(header("agent", "에이전트", len(active), bool(agents)))
    for x in agents:
        st = x.get("status")
        mark, color = ((ICON["running"], C["warn"]) if x in active else (ICON["done"], C["ok"]) if st == "completed"
                       else (ICON["failed"], C["bad"]) if st in ("failed", "killed") else (ICON["idle"], C["dim"]))
        text = cut(f"{x.get('type') or ''} {x.get('label') or ''}".strip(), w - 2)
        out.append(row(a, f"{fg(color)}{mark}{R} {fg(C['stat_fg'] if x in active else C['stat_label'])}{text}"))
    out.append("")

    a = ACCENT["shell"]
    tasks = feed.get("tasks") or []
    running = [t for t in tasks if t.get("isRunning")]
    out.append(header("shell", "백그라운드", len(running), bool(tasks)))
    for t in tasks:
        on = t.get("isRunning")
        text = cut(t.get("label") or "", w - 2)
        out.append(row(a, f"{fg(C['warn'] if on else C['ok'])}{ICON['running'] if on else ICON['done']}{R} "
                          f"{fg(C['stat_fg'] if on else C['stat_label'])}{text}"))

    if sessions is not None:
        out.append("")
        a = ACCENT["sess"]
        head = header("sess", "세션", len(sessions), bool(sessions))
        busy = sum(s["mark"] != IDLE_MARK for s in sessions)
        counts = f"  {fg(C['stat_label'])}{BUSY_SIGN} {busy} · {IDLE_SIGN} {len(sessions) - busy}{R}"
        out.append(head + counts if SESS_GRID and sessions and vlen(head + counts) <= width else head)
        if SESS_GRID:
            out += grid(sessions, width, rows - len(out), targets, len(out), hover)
            return out[:rows]
        room = rows - len(out)
        shown = sessions if len(sessions) <= room else sessions[:max(0, room - 1)]
        for s in shown:
            mark = badge(s)
            text = f"{mark} {title_look(s)}{cut(s['title'], w - vlen(mark) - 1)}"
            targets[len(out)] = [(1, width, ("focus", s["id"]))]
            out.append(f" {fg(a)}{BAR}{R}{lit(' ' + text, width - 2)}" if s.get("is_here") else row(a, text))
        if len(shown) < len(sessions): out.append(more(a, len(sessions) - len(shown)))
    return out[:rows]


def strip(feed, width, rows, sessions, targets):
    """The folded panel: the 펼치기 button, then each session's mark and as much of its title as fits,
    this panel's session first, behind a bar, on HERE_BG. A row is a click to that session; `targets` as in frame()."""
    out = [render([(BUTTON_BG, BUTTON_FG, "› 펼치기" if width >= 10 else "›")]), f"{fg(RULE)}{'─' * width}{R}"]
    shown = sessions if len(sessions) <= rows - 2 else sessions[:max(0, rows - 3)]
    for s in shown:
        mark = badge(s, width - 1)                             # the first column is the bar
        room = width - 2 - vlen(mark)
        name = f" {title_look(s)}{cut(s['title'], room)}" if room >= 2 else ""
        targets[len(out)] = [(1, width, ("focus", s["id"]))]
        if s.get("is_here"): out.append(f"{fg(ACCENT['sess'])}{BAR}{R}{lit(mark + name, width - 1)}")
        else: out.append(f" {R}{mark}{name}{R}")
    if len(shown) < len(sessions): out.append(f"{fg(C['stat_label'])}+{min(99, len(sessions) - len(shown))}{R}")
    return out[:rows]


def code_stamp():
    """When this file and statusline.py were last saved."""
    try: return tuple(os.stat(os.path.join(HERE, f)).st_mtime for f in ("side.py", "statusline.py"))
    except Exception: return None


def compiles():
    try:
        for f in ("side.py", "statusline.py"):
            path = os.path.join(HERE, f)
            with open(path, encoding="utf-8") as fh: compile(fh.read(), path, "exec")
        return True
    except Exception: return False


def main():
    if len(sys.argv) < 2 or not re.fullmatch(r"[\w-]+", sys.argv[1]):
        sys.stdout.write("usage: side.py <key>   (the side-panel mod's /side starts it)\n"); return 2
    key = sys.argv[1]
    in_ghostty = os.environ.get("TERM_PROGRAM") == "ghostty"
    # title, alternate screen, no cursor, the wheel no longer turned into arrow keys there (mode 1007),
    # and in Ghostty clicks and moves reported to us (1000, 1003, as SGR 1006) for the session grid
    sys.stdout.write("\033]2;side\007\033[?1049h\033[?25l\033[?1007l" + ("\033[?1000h\033[?1003h\033[?1006h" if in_ghostty else ""))
    sys.stdout.flush()
    set_echo(False)

    term = {"id": ""}

    def leave(*_):
        for ext in ("json", "alive"):                          # the feed is done with once the panel is
            try: os.unlink(os.path.join(FEED_DIR, f"{key}.{ext}"))
            except Exception: pass
        set_echo(True)
        sys.stdout.write("\033[?1006l\033[?1003l\033[?1000l\033[?1007h\033[?25h\033[?1049l"); sys.stdout.flush()
        close_split(term["id"])
        sys.exit(0)
    signal.signal(signal.SIGINT, leave); signal.signal(signal.SIGTERM, leave); signal.signal(signal.SIGHUP, leave)
    redraw = {"force": True}
    signal.signal(signal.SIGWINCH, lambda *_: redraw.update(force=True))

    fitted, last, ended_at = "--fitted" in sys.argv, None, None
    folded = "--folded" in sys.argv
    stamp = code_stamp()
    fed, fed_at, woke = None, time.time(), time.time()
    alive = os.path.join(FEED_DIR, f"{key}.alive")
    targets, pending = {}, []                                  # what the mouse answers to per line; a cut report
    hover = {"id": None, "at": 0.0}                            # the session the mouse last went over in the grid, and when
    while True:
        try: open(alive, "a").close(); os.utime(alive)       # heartbeat: the mod stops feeding once this goes quiet
        except Exception: pass
        feed = read_feed(key) or {}
        term["id"] = feed.get("termId") or term["id"]
        if feed.get("closed") or is_gone(feed.get("pid")): leave()
        now = time.time()
        if now - woke > 10 * TICK: fed_at = now                # the Mac slept: give the session time to write again
        woke = now
        if feed.get("at") != fed: fed, fed_at = feed.get("at"), now
        if now - fed_at > QUIET: leave()
        if not fitted and feed.get("termId"):
            fit_width(feed["termId"], FOLDED if folded else WIDTH); fitted = True
        cols, rows, _ = term_size()
        terms = ghostty_terms() if in_ghostty else []
        sessions = session_rows(terms) if in_ghostty else None
        if sessions is not None:
            give_critters(sessions)
            sessions = own_first(sessions, terms, feed, sl.session_title(feed.get("sessionId") or ""))
        targets = {}
        if folded and sessions is not None: lines = strip(feed, max(1, cols), max(1, rows), sessions, targets)
        else: lines = frame(feed, max(10, cols), max(1, rows), sessions, targets, hovered(hover))
        text = "\033[H" + "\n".join(line + "\033[K" for line in lines) + "\033[J"
        if text != last or redraw["force"]:
            sys.stdout.write(text); sys.stdout.flush()
            last, redraw["force"] = text, False
        if feed.get("ended"):
            ended_at = ended_at or time.time()
            if time.time() - ended_at > 3: leave()
        if code_stamp() != stamp:                              # saved: start again on the new code, same screen and split
            stamp = code_stamp()
            if compiles():
                sys.stdout.flush()
                os.execv(sys.executable, [sys.executable, os.path.realpath(__file__), key]
                         + (["--fitted"] if fitted else []) + (["--folded"] if folded else []))
        until = time.time() + TICK                             # till the next redraw, answer the mouse as it comes
        while (wait := until - time.time()) > 0:
            for kind, x, y in mouse(wait, pending):
                action = hit(targets, x, y - 1)
                if kind == "move":
                    over = action[1] if action and action[0] == "focus" and not folded else None
                    if over != hovered(hover): until = 0          # draw the title under the grid now
                    hover.update(id=over, at=time.time())
                    continue
                action = action or (("unfold",) if folded else None)
                if not action: continue
                if action[0] == "focus": focus_terminal(action[1])
                elif action[0] in ("fold", "unfold"):           # a click on the strip, but on a mark, unfolds it
                    folded = action[0] == "fold"
                    fit_width(term["id"], FOLDED if folded else WIDTH)
                    until = 0                                  # draw the new shape now


if __name__ == "__main__":
    sys.exit(main())
