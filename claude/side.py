#!/usr/bin/env python3
"""Claude Code side panel — a tall column of this session's info, in a terminal split left of it.

The side-panel mod's /side opens it (Ghostty: a split to the left, sized to WIDTH columns):
    python3 ~/.claude/side.py <key>
<key> names the feed the mod keeps at ~/.claude/side/<key>.json: the session id, its transcript, the
Ghostty terminal id of this split, the session's Claude Code pid, and the agents and background tasks
the engine lists. The
title, artifacts, PRs and skills come from statusline.py's own readers and caches, so the two agree. Until
session-title.py writes the title, once the first turn ends, the title is this session's Ghostty title
(Claude Code names it soon after the first prompt).
The top line is the email of the Claude account logged in on this machine (ACCOUNT_LINE), from ACCOUNT_FILE.
Under the session id, what the status line showed for this session: the model and effort with the cost and time,
the repository and branch, and the context window's gauge; above the 세션 section, 사용량, the 5h, 7d and per-model
weekly limits: statusline.py keeps what Claude Code hands it in ~/.claude/side/status/<session>.json.
The panel exits (and Ghostty closes the split) when the feed says the session ended or /side
closed it, when that Claude Code process is gone (killed, crashed: no end was written), or when the
feed has stood still for QUIET seconds (the mod was turned off). Ctrl+C closes it too.
A saved change to this file or statusline.py restarts the panel in place, so open panels draw the new code.
In Ghostty the last section shows every Claude Code session open in any Ghostty window, read from the
terminals' titles, as a grid (SESS_GRID): a cell per session of its own Chiikawa character (as big as
PORTRAIT_BOX when every row fits so, else two columns), a short title under it, and an orange line under that while it works, a red "❗확인" while it waits on your
permission, or a blue "？선택" while it waits on your pick (a question, a picker such as /model): the mod writes
FEED_DIR/waiting/<pid>.json then, with what it waits on. A session whose turn ended with background work in
flight (a shell, a monitor, a background agent) is titled ✳ as a done one, yet draws as working: the mod writes
FEED_DIR/background/<pid>.json until a turn ends with none. Under the grid, the full title of the session the mouse
is over (mode 1003 reports the moves), else of this panel's own. A click on a cell or that title brings the
session's window to the front, on whichever display it is. This panel's own session comes first, on
HERE_BG: the terminal the panel split from, which the feed names, else the one session in the
panel's own Ghostty tab, else the one whose title is this session's title.
The sessions come grouped by repository (SESS_REPOS), each group under a line with the repository's name: the
repository of the folder Ghostty says the session's terminal is in, a worktree's or a subfolder's counted as
the repository it belongs to. This panel's own session's repository comes first, the rest in Ghostty's order.
The 접기 button at the right of the session id folds the panel as narrow as Ghostty lets a split go (a tenth
of it and its neighbour): a strip of the sessions' characters and short titles, each still a click to its
window; a click anywhere else on the strip unfolds it.
In Ghostty a plain click on an artifact's or a PR's row opens it in the browser (clicks come to the panel
there, so a link's Cmd+click never reaches Ghostty).
In Ghostty a click on the session id pill copies the whole session id (the pill shows its first 8 characters),
and "✓ 복사됨" stands beside it for COPIED_HOLD seconds.
"""
import base64, fcntl, functools, importlib.util, itertools, json, os, re, select, signal, struct, subprocess, sys, termios, time

# ---------- user knobs ----------
WIDTH = 34                # columns the split is sized to when it opens
FOLDED = 1                # columns asked for when folded; Ghostty stops at a tenth of the split and its neighbour
TICK = 1.0                # seconds between redraws
ACCOUNT_LINE = True       # the top line: the email of the Claude account logged in on this machine
ART_MAX = 6               # artifacts listed, newest first
PR_MAX = 6                # PRs listed, newest first
SKILL_MAX = 8             # skills listed, most recently used first
STALE = 30                # seconds without a feed update before the panel says the session stopped answering
QUIET = 120               # seconds without a feed update before the panel closes itself
STATUS_KEEP = 7 * 86400   # seconds a session's status file (statusline.py writes one per session) outlives its last write
GAUGE = "\u2501"          # ━ a gauge's line: the used part green, orange from 50%, red from 80%; the rest GAUGE_OFF
GAUGE_OFF = 238           # a gauge's unused part (xterm-256)
# the colors under the session id (xterm-256); the model and effort pills take statusline.py's (C, EFFORT_BG)
BRANCH_FG = dict(clean=71, dirty=172)   # the branch: green with nothing to commit, orange with changes, as the status line
FIGURE_FG = 252           # the cost, the time, and the labels before a gauge
COST_FG, TIME_FG = 179, 110   # the icons before the cost and the time
SESSIONS_EVERY = 2        # seconds between asking Ghostty for its terminals (the open panels share one answer)
IDLE_MARK = "\u2733"      # ✳ the mark Claude Code puts before its title while it waits for you
UNNAMED = "Claude Code"   # the terminal title Claude Code shows before it names the session
# the critter before each session in the 세션 list: handed out in this order as sessions show up, kept till the
# session closes, and from the start again past the last. [] puts back Claude Code's own marks (✳, spinner)
CRITTERS = "🐻 🐰 🐱 🐶 🐹 🐥 🐼 🐨 🦊 🐸 🐧 🐯 🦁 🐷 🐮 🐵 🐭 🦄 🦦 🦝 🦔 🐙 🐳 🦉 🐢".split()
CHARACTER_ICONS = True    # Ghostty: draw character pictures in the same two columns; False keeps the animals
# Personal preference order; Hitohafutaba stays one paired icon. Sources: assets/chiikawa/README.md.
CHARACTERS = ("chiikawa hachiware usagi rakko shisa momonga kani kurimanju pajamas anoko dekatsuyo "
              "goblin pochette labor ramen hitohafutaba siren mermaid shimajiro ode").split()
# Trim transparent margins around the shop faces; keep ears and manes. Movie crops focus on heads,
# retaining both characters in the pairs. Armor and pajama portraits use their complete image.
CHARACTER_CROPS = dict(chiikawa=(16, 16, 144, 144), hachiware=(17, 17, 141, 141),
                      usagi=(7, 7, 161, 161), momonga=(7, 7, 161, 161),
                      kurimanju=(18, 18, 139, 139), rakko=(16, 17, 143, 143),
                      shisa=(9, 10, 157, 157), kani=(18, 19, 138, 138),
                      anoko=(8, 8, 159, 159), dekatsuyo=(2, 2, 171, 171),
                      ode=(16, 17, 143, 143), goblin=(6, 8, 159, 159),
                      shimajiro=(62, 0, 126, 104), siren=(0, 0, 190, 136),
                      hitohafutaba=(0, 56, 252, 132), mermaid=(0, 84, 252, 100))
BUSY_SIGN, IDLE_SIGN = "💦", "💤"   # beside a critter: its session works / is done and waits for your next message
WAIT_SIGN = "❗"           # beside a critter: its session stopped mid-task till you allow something (a permission prompt)
CHOICE_SIGN = "？"         # beside a critter: its session waits on your pick (a question, a picker such as /model).
CHOICE_COLOR = 75         # The sign is full-width, unlike ❓ it takes a color, in two columns as an emoji; this one (xterm-256)
CHOICE_WAITS = ("input needed", "dialog open", "goal proposal")   # what the mod says a session waits on that is a pick
CRITTER_HOLD = 30         # seconds a session may be missing from Ghostty's list and still keep its critter
HERE_BG = 23              # behind this panel's own session, first in the 세션 list (xterm-256)
SESS_GRID = True          # the 세션 section as a grid of characters with short titles; False: a row per session
SESS_REPOS = True         # the 세션 section grouped by repository, a line with its name over each; False: one list
GRID_CELL = 10            # columns a session's cell takes in the grid; as many cells as fit make a row
HOVER_HOLD = 10           # seconds the title under the grid stays on the session the mouse last went over
PORTRAIT_BOX = (8, 3)     # columns and lines a character's picture may take in the grid, its own shape kept, when
                          # every row fits that way (2 lines more a row for the title and the state); (2, 1): small
# each section's colors (xterm-256): ACCENT for the bar beside its rows, counts, links; PILL behind its header
ACCENT = dict(art=74, pr=141, skill=179, agent=176, shell=108, usage=144, sess=152)
PILL = dict(art=24, pr=61, skill=94, agent=96, shell=65, usage=58, sess=30)
BAR = "\u258e"            # ▎ the bar beside a section's rows
RULE = 238                # the line under the title
BUTTON_BG, BUTTON_FG = 238, 252   # the 접기 / 펼치기 buttons
COPIED_HOLD = 2           # seconds "✓ 복사됨" stays beside the session id after a click copied it

FEED_DIR = os.path.expanduser("~/.claude/side")
ACCOUNT_FILE = os.path.expanduser("~/.claude.json")     # Claude Code's own settings: oauthAccount is who is logged in
HERE = os.path.dirname(os.path.realpath(__file__))

spec = importlib.util.spec_from_file_location("statusline", os.path.join(HERE, "statusline.py"))
sl = importlib.util.module_from_spec(spec); spec.loader.exec_module(sl)
R, C, fg, vlen, render = sl.R, sl.C, sl.fg, sl.vlen, sl.render
ICON = dict(title=sl.I_TITLE, sid=sl.I_SID, art=sl.I_ART, pr=sl.I_PR, agent=sl.I_AGENT, shell="\uf120", skill="\uf0d0",
            sess="\uf2d0", usage=sl.I_USAGE, dir=sl.I_DIR, branch=sl.I_BRANCH,
            running="\uf110", done="\uf00c", failed="\uf00d", idle="\uf28b", account="\uf007")


def read_feed(key):
    try:
        with open(os.path.join(FEED_DIR, f"{key}.json"), encoding="utf-8") as f: return json.load(f)
    except Exception: return None


_account = {"at": None, "email": ""}


def account_email():
    """The email of the Claude account logged in on this machine, from ACCOUNT_FILE; "" when there is none.
    Read again only when the file changes: Claude Code rewrites it often and it holds every project's history."""
    try: at = os.stat(ACCOUNT_FILE).st_mtime_ns
    except OSError: return ""
    if at == _account["at"]: return _account["email"]
    try:
        with open(ACCOUNT_FILE, encoding="utf-8") as f: data = json.load(f)
    except Exception: return _account["email"]               # caught mid-write: the last one, and read again next time
    who = data.get("oauthAccount") if isinstance(data, dict) else None
    email = who.get("emailAddress") if isinstance(who, dict) else None
    _account.update(at=at, email=email if isinstance(email, str) else "")
    return _account["email"]


def term_size():
    """(columns, rows, pixel width) of this terminal; pixels 0 where the terminal does not say."""
    try:
        rows, cols, xpix, _ = struct.unpack("HHHH", fcntl.ioctl(sys.stdout.fileno(), termios.TIOCGWINSZ, b"\0" * 8))
        return cols, rows, xpix
    except Exception:
        s = os.get_terminal_size(); return s.columns, s.lines, 0


def ghostty_above(procs, pid):
    """The first of `pid` and its ancestors that is the Ghostty app; None where none is. `procs`: {pid: (ppid, command)}."""
    for _ in range(64):
        if pid not in procs: return None
        ppid, command = procs[pid]
        if command.endswith("/MacOS/ghostty"): return pid
        if ppid in (0, 1, pid): return None
        pid = ppid
    return None


@functools.cache
def ghostty_pid():
    """The pid of the Ghostty this panel runs in, the first of its ancestors that is Ghostty; 0 where none is (tmux).
    Asked once: a split stays in the Ghostty that made it."""
    procs = {}
    try:
        ran = subprocess.run(["ps", "-axo", "pid=,ppid=,comm="], capture_output=True, text=True, timeout=5)
        for line in ran.stdout.splitlines():
            pid, ppid, command = (line.split(None, 2) + ["", "", ""])[:3]
            if pid.isdigit() and ppid.isdigit(): procs[int(pid)] = (int(ppid), command)
    except Exception: pass
    return ghostty_above(procs, os.getpid()) or 0


# The start of every Ghostty script: Apple events sent to the Ghostty with process id `pid`, the one this panel
# runs in. A script addressed by name (`tell application "Ghostty"`, even `Application(pid)` in JavaScript) reaches
# whichever Ghostty macOS picks: a second one (a check run with `ghostty -e …`, left with no window) answers with no
# terminals, so the panel lists no sessions. Only where the pid is unknown (0) do they go by Ghostty's bundle id.
# The side-panel mod starts its scripts with the same helpers (ghosttyJs in mods/side-panel/hooks/side.ts).
# The codes are Ghostty's own, from Ghostty.app/Contents/Resources/Ghostty.sdef.
GHOSTTY_JS = """ObjC.import('Foundation')
const D = $.NSAppleEventDescriptor
const code = s => [...s].reduce((n, c) => n * 256 + c.charCodeAt(0), 0)
const TARGET = %s
function obj(want, from, form, seld) {
  const r = D.recordDescriptor
  r.setDescriptorForKeyword(D.descriptorWithTypeCode(code(want)), code('want'))
  r.setDescriptorForKeyword(from || D.nullDescriptor, code('from'))
  r.setDescriptorForKeyword(D.descriptorWithEnumCode(code(form)), code('form'))
  r.setDescriptorForKeyword(seld, code('seld'))
  return r.coerceToDescriptorType(code('obj '))
}
const ALL = D.descriptorWithDescriptorTypeData(code('abso'), D.descriptorWithTypeCode(code('all ')).data)
const every = (cls, from) => obj(cls, from, 'indx', ALL)
const prop = (p, of) => obj('prop', of, 'prop', D.descriptorWithTypeCode(code(p)))
const terminal = id => obj('Gtrm', null, 'ID  ', D.descriptorWithString(id))
function send(event, direct, params) {
  const ev = D.appleEventWithEventClassEventIDTargetDescriptorReturnIDTransactionID(
    code(event.slice(0, 4)), code(event.slice(4)), TARGET, -1, 0)
  if (direct) ev.setParamDescriptorForKeyword(direct, code('----'))
  for (const k in params || {}) ev.setParamDescriptorForKeyword(params[k], code(k))
  const reply = ev.sendEventWithOptionsTimeoutError(0x13, 5, Ref()) // wait for the reply, never interact
  if (reply.isNil()) throw new Error('no reply')
  const errn = reply.paramDescriptorForKeyword(code('errn'))
  if (!errn.isNil() && errn.int32Value) throw new Error('Ghostty error ' + errn.int32Value)
  return reply.paramDescriptorForKeyword(code('----'))
}
function value(d) {
  if (d.isNil()) return ''
  const t = d.descriptorType
  if (t === code('list')) {
    const out = []
    for (let i = 1; i <= d.numberOfItems; i++) out.push(value(d.descriptorAtIndex(i)))
    return out
  }
  if (t === code('true') || t === code('fals') || t === code('bool')) return d.booleanValue
  if (t === code('type')) return '' // missing value
  const s = d.stringValue
  return s.isNil() ? '' : ObjC.unwrap(s)
}
const get = of => value(send('coregetd', of))"""


def ghostty_js(pid, body):
    """A script for Ghostty `pid` (0: the one Ghostty's bundle id finds): the helpers above, then `body`."""
    target = (f"D.descriptorWithProcessIdentifier({pid})" if isinstance(pid, int) and pid > 1
              else "D.descriptorWithBundleIdentifier('com.mitchellh.ghostty')")
    return GHOSTTY_JS % target + "\n" + body


def osa(script):
    """Run a JavaScript for Automation script: unlike AppleScript, it can send Apple events to one Ghostty by its pid."""
    try: return subprocess.run(["osascript", "-l", "JavaScript", "-e", script], capture_output=True, text=True, timeout=5).returncode == 0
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
        action = f"send('GhstPfAc', D.descriptorWithString('resize_split:{way},{amount}'), {{ GonT: terminal('{term_id}') }})"
        if not osa(ghostty_js(ghostty_pid(), action)): return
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


# Every Ghostty terminal: window id, tab id, terminal id, title, working directory ("" where Ghostty has none).
# Unit separators, so a title can hold anything else.
def list_script(pid):
    """The script that prints every terminal of Ghostty `pid`, a line each."""
    return ghostty_js(pid, "\n".join([
        "const W = every('Gwnd', null), B = every('Gtab', W), T = every('Gtrm', B)",
        "const wids = get(prop('ID  ', W)), bids = get(prop('ID  ', B)), tids = get(prop('ID  ', T))",
        "const names = get(prop('pnam', T))",
        "let wds = []",
        "try { wds = get(prop('Gwdr', T)) } catch (e) {}",
        "const sep = String.fromCharCode(31)",
        "let out = ''",
        "wids.forEach((w, i) => (bids[i] || []).forEach((b, j) => ((tids[i] || [])[j] || []).forEach((t, k) => {",
        "  const at = all => ((all[i] || [])[j] || [])[k] || ''",
        "  out += [w, b, t, at(names), at(wds)].join(sep) + '\\n'",
        "})))",
        "out",
    ]))


def ghostty_terms():
    """[(window id, tab id, terminal id, title, working directory)] of every Ghostty terminal; [] outside Ghostty.
    Asked at most every SESSIONS_EVERY seconds: the open panels share one answer in FEED_DIR, its first line the
    Ghostty that gave it, so a panel never takes another Ghostty's answer for its own."""
    if os.environ.get("TERM_PROGRAM") != "ghostty": return []   # asking Ghostty would launch it
    app = f"ghostty {ghostty_pid()}"                               # the first line of the shared answer
    path = os.path.join(FEED_DIR, "ghostty-dirs.txt")            # not ghostty-tabs.txt: that one has no folder
    text = None
    try:
        if time.time() - os.stat(path).st_mtime < SESSIONS_EVERY:
            with open(path, encoding="utf-8") as f: asked, _, kept = f.read().partition("\n")
            if asked == app: text = kept
    except Exception: pass
    if text is None:
        try:
            ran = subprocess.run(["osascript", "-l", "JavaScript", "-e", list_script(ghostty_pid())],
                                 capture_output=True, text=True, timeout=5)
            text = ran.stdout if ran.returncode == 0 else ""
        except Exception: text = ""
        try:
            tmp = f"{path}.{os.getpid()}"
            with open(tmp, "w", encoding="utf-8") as f: f.write(f"{app}\n{text}")
            os.replace(tmp, path)
        except Exception: pass
    return [tuple(p) for p in (line.split("\x1f") for line in text.splitlines()) if len(p) == 5]


def session_rows(terms):
    """The Claude Code sessions among Ghostty's terminals: a title that opens with a mark (✳ waiting for
    you, a spinner while it works) and a space. Grouped by window, each window's in Ghostty's order."""
    out = []
    for window, tab, term_id, title, folder in terms:
        if len(title) < 3 or title[1] != " " or title[0].isalnum() or title[0] in "~/.": continue
        out.append(dict(window=window, tab=tab, id=term_id, mark=title[0], title=title[2:].strip(), dir=folder))
    return sorted(out, key=lambda s: s["window"])             # stable: a window's own order is kept


@functools.cache
def repo_root(path):
    """The repository folder `path` is in, as its main checkout: a worktree, under .claude/worktrees or
    anywhere, and a subfolder come out as the repository they belong to. A folder in no repository stands for
    itself; "" stays "". Kept per folder for the panel's life: a folder seldom changes repository."""
    if not path: return ""
    at = os.path.normpath(path)
    while True:
        dot = os.path.join(at, ".git")
        if os.path.isdir(dot): return at
        if os.path.isfile(dot):                                 # a worktree: "gitdir: <main>/.git/worktrees/<name>"
            try:
                with open(dot, encoding="utf-8") as f: gitdir = f.read().strip().removeprefix("gitdir:").strip()
            except OSError: return at
            main = re.fullmatch(r"(.+)/\.git/worktrees/[^/]+", os.path.normpath(os.path.join(at, gitdir)))
            return main.group(1) if main else at                # else a submodule: a repository of its own
        up = os.path.dirname(at)
        if up == at: return os.path.normpath(path)
        at = up


def repo_label(root):
    """What the line over a repository's sessions calls it: its folder's name, ~ for the home folder."""
    if not root: return "폴더 모름"
    if root == os.path.expanduser("~"): return "~"
    return os.path.basename(root) or root


def group_repos(sessions):
    """Set each session's "repo", the repository (repo_root) of the folder Ghostty says its terminal is in, and
    bring each repository's sessions together. Repositories keep the order they first show up in, so this
    panel's own session's (first, from own_first) leads; sessions Ghostty names no folder for go last. Within
    a repository, sessions keep their order. SESS_REPOS off: the list stays as it is."""
    if not SESS_REPOS: return sessions
    place = {}
    for s in sessions:
        s["repo"] = repo_root(s.get("dir") or "")
        place.setdefault(s["repo"], len(place))
    return sorted(sessions, key=lambda s: (s["repo"] == "", place[s["repo"]]))


def repo_runs(sessions):
    """`sessions` cut where the repository changes: [(repository, [sessions])]. Repository None: not grouped."""
    return [(repo, list(run)) for repo, run in itertools.groupby(sessions, key=lambda s: s.get("repo"))]


def repo_line(root, count, width):
    """The line over a repository's sessions, `width` columns: its name, how many sessions, and a rule."""
    n = f" {count} "
    name = short(repo_label(root), max(1, width - len(n) - 1))
    return (f"\033[1m{fg(ACCENT['sess'])}{name}{R}{fg(C['stat_label'])}{n}"
            f"{fg(RULE)}{'─' * max(0, width - vlen(name) - len(n))}{R}")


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


def terminal_title(sessions):
    """The Ghostty title of this panel's own session (own_first marks it), "" for none. Claude Code names its
    terminal soon after the first prompt; session-title.py's title comes only once the first turn ends."""
    here = next((s for s in sessions or [] if s.get("is_here")), None)
    return "" if not here or here["title"] == UNNAMED else here["title"]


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
        if CHARACTER_ICONS and CHARACTERS and os.environ.get("TERM_PROGRAM") == "ghostty":
            character = CHARACTERS[held[s["id"]] % len(CHARACTERS)]
            if character_image(character): s["portrait"] = character
    if {"held": held, "gone": gone} != saved:
        try:
            tmp = f"{path}.{os.getpid()}"
            with open(tmp, "w", encoding="utf-8") as f: json.dump({"held": held, "gone": gone}, f)
            os.replace(tmp, path)
        except Exception: pass


@functools.cache
def character_image(name):
    """A bundled PNG, encoded once per process. A missing asset leaves the animal visible."""
    if name not in CHARACTERS: return ""
    try:
        with open(os.path.join(HERE, "assets", "chiikawa", name + ".png"), "rb") as f: data = f.read()
        if data[:8] == b"\x89PNG\r\n\x1a\n": return base64.b64encode(data).decode("ascii")
    except OSError: pass
    return ""


MOTION_STATES = ("work", "sleep", "wait", "permission")
MOTION_FPS = 16


def is_working(s):
    """Whether a session works: a turn runs (Claude Code's spinner before its title), or the turn ended with
    background work in flight that will wake it ("in_background", though the title says ✳ as for a done
    one). One that waits on you does not."""
    return not s.get("is_waiting") and (s["mark"] != IDLE_MARK or bool(s.get("in_background")))


def motion_state(session):
    if session.get("is_waiting"):
        return "wait" if session.get("is_choosing") else "permission"
    return "work" if is_working(session) else "sleep"


@functools.cache
def motion_sheet(name, state):
    """Fixed-height Retina frames in a PNG atlas. Read clip geometry once per state."""
    if name not in CHARACTERS or state not in MOTION_STATES: return None
    folder = os.path.join(HERE, "assets", "chiikawa", "motion", name)
    try:
        with open(os.path.join(folder, "clips.json"), encoding="utf-8") as file:
            count, cols = json.load(file)[state]
        if not (isinstance(count, int) and isinstance(cols, int) and 1 <= cols <= count <= 512): return None
        rows = (count + cols - 1) // cols
        with open(os.path.join(folder, state + ".png"), "rb") as file: data = file.read()
        if len(data) < 24 or data[:8] != b"\x89PNG\r\n\x1a\n": return None
        width, height = struct.unpack(">II", data[16:24])
        if not width or not height or width % cols or height % rows: return None
        image_id = 531000 + CHARACTERS.index(name) * len(MOTION_STATES) + MOTION_STATES.index(state)
        return image_id, base64.b64encode(data).decode("ascii"), width // cols, height // rows, count, cols
    except (OSError, ValueError, TypeError, KeyError): return None


def cell_pixels():
    """(width, height) of one terminal cell in pixels; (1, 2) where the terminal does not say."""
    try:
        rows, cols, xpix, ypix = struct.unpack("HHHH", fcntl.ioctl(sys.stdout.fileno(), termios.TIOCGWINSZ, b"\0" * 8))
        if rows and cols and xpix and ypix: return xpix / cols, ypix / rows
    except Exception: pass
    return 1, 2


@functools.cache
def picture_size(name):
    """(width, height) in pixels of what shows of a character's PNG: its CHARACTER_CROPS area, else the whole."""
    crop = CHARACTER_CROPS.get(name)
    if crop: return crop[2], crop[3]
    try:
        with open(os.path.join(HERE, "assets", "chiikawa", name + ".png"), "rb") as f: head = f.read(24)
        return struct.unpack(">II", head[16:24])
    except Exception: return 1, 1


def picture_box(name, cols, lines, *, frame_size=None):
    """The columns and lines a character's picture takes inside `cols` x `lines` cells, keeping its shape."""
    w, h = frame_size or picture_size(name)
    cw, ch = cell_pixels()
    scale = min(cols * cw / max(1, w), lines * ch / max(1, h))
    return max(1, min(cols, round(w * scale / cw))), max(1, min(lines, round(h * scale / ch)))


def portrait_layer(portraits, uploaded, tick=0, motion_only=False):
    """A layout change replaces all placements. A motion tick only replaces visible animated placements."""
    out = [] if motion_only else ["\033_Ga=d,d=a,q=2;\033\\"]
    for placement, (line, column, name, *size) in enumerate(portraits, 1):
        cols, lines = size[:2] or (2, 1)
        if len(size) == 3:
            image_id, data, width, height, count, columns = motion_sheet(name, size[2])
            row, col = divmod(tick % count, columns)
            crop = (col * width, row * height, width, height)
        else:
            if motion_only: continue
            data = character_image(name)
            if not data: continue
            image_id = 530000 + CHARACTERS.index(name)
            crop = CHARACTER_CROPS.get(name)
        if image_id not in uploaded:
            for offset in range(0, len(data), 4096):
                chunk = data[offset:offset + 4096]
                keys = f"a=t,f=100,i={image_id},q=2," if offset == 0 else ""
                out.append(f"\033_G{keys}m={int(offset + 4096 < len(data))};{chunk}\033\\")
            uploaded.add(image_id)
        area = ",".join(f"{key}={value}" for key, value in zip("xywh", crop)) + "," if crop else ""
        out.append(f"\033[{line + 1};{column}H"
                   f"\033_Ga=p,i={image_id},p={placement},c={cols},r={lines},{area}C=1,q=2;\033\\")
    return "\0337" + "".join(out) + "\0338" if out else ""


def read_marks(kind):
    """{Ghostty terminal id: mark} from FEED_DIR/<kind>/<pid>.json, the files the mod keeps per session. A file
    whose Claude Code process is gone (killed, crashed) is removed here; one being written, or unreadable, is skipped."""
    folder, marks = os.path.join(FEED_DIR, kind), {}
    try: names = os.listdir(folder)
    except OSError: names = []
    for name in names:
        if not name.endswith(".json"): continue
        path = os.path.join(folder, name)
        try:
            with open(path, encoding="utf-8") as f: mark = json.load(f)
        except Exception: continue
        pid = mark.get("pid") if isinstance(mark, dict) else None
        if not isinstance(pid, int) or pid <= 1: continue
        if is_gone(pid):
            try: os.unlink(path)
            except OSError: pass
            continue
        marks[mark.get("termId")] = mark
    return marks


def mark_waiting(sessions):
    """Set "is_waiting" on each session that waits on you to answer: the mod writes FEED_DIR/waiting/<pid>.json,
    naming the session's Ghostty terminal and what it waits on, while its session waits, and removes it after.
    "is_choosing" too where that is a pick (CHOICE_WAITS) rather than a permission."""
    waiting = read_marks("waiting")
    for s in sessions:
        s["is_waiting"] = s["id"] in waiting
        s["is_choosing"] = s["is_waiting"] and waiting[s["id"]].get("waitingFor") in CHOICE_WAITS


def mark_background(sessions):
    """Set "in_background" on each session whose last turn ended with background work in flight (a shell, a
    monitor, a workflow, a background agent): the mod writes FEED_DIR/background/<pid>.json, naming the session's
    Ghostty terminal, until a turn ends with none."""
    running = read_marks("background")
    for s in sessions:
        s["in_background"] = s["id"] in running


def wait_sign(s):
    """The sign of a session that waits on you: ？ in CHOICE_COLOR for a pick, ❗ for a permission."""
    return f"\033[1m{fg(CHOICE_COLOR)}{CHOICE_SIGN}{R}" if s.get("is_choosing") else WAIT_SIGN


def badge(s, room=99):
    """What stands before a session's title: its critter with 💦 while it works (is_working), ❗ while it waits
    on your permission, ？ while it waits on your pick, 💤 while it is done; Claude Code's own mark (orange while
    it works, ✳ dim when done, red or CHOICE_COLOR while it waits on you) when it has no critter or `room`
    columns are too few."""
    is_busy = is_working(s)
    if s.get("critter"):
        sign = wait_sign(s) if s.get("is_waiting") else BUSY_SIGN if is_busy else IDLE_SIGN
        b = ("  " if s.get("portrait") else s["critter"]) + sign
        if vlen(b) <= room: return b
    color = (CHOICE_COLOR if s.get("is_choosing") else C["bad"]) if s.get("is_waiting") else C["warn"] if is_busy else C["dim"]
    return fg(color) + s["mark"] + R


def title_look(s):
    """A session title's style: bold for this panel's own session. Beside a critter, a done session's title
    is dimmer, since 💤 and 💦 do not tell apart by color the way the orange spinner did; one that waits on you is not."""
    if s.get("is_here"): return f"\033[1m{fg(C['title_fg'])}"
    is_done = not is_working(s) and not s.get("is_waiting")
    return fg(C["stat_label"] if s.get("critter") and is_done else C["stat_fg"])


def under_line(s, cell):
    """The line under a session's short title in the grid: red ❗확인 while it waits on your permission, ？선택 in
    CHOICE_COLOR while it waits on your pick, orange ━━ while it works."""
    if s.get("is_choosing"): return f"\033[1m{fg(CHOICE_COLOR)}" + center(short(CHOICE_SIGN + "선택", cell), cell) + R
    if s.get("is_waiting"): return fg(C["bad"]) + center(short(WAIT_SIGN + "확인", cell), cell) + R
    return fg(C["warn"]) + center("━━" if is_working(s) else "", cell) + R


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


def grid(sessions, width, room, targets, top, hover, portraits=None):
    """The 세션 section as a grid, in at most `room` lines: a cell per session of its character, a short title under it,
    and an orange line under that while it works (under_line); this panel's own session first, its cell on HERE_BG. Under the
    grid, the full title of the session the mouse is over (`hover`, its terminal id), else of this panel's own.
    The pictures take up to PORTRAIT_BOX when every row fits so, else two columns of one line.
    Sessions grouped by group_repos sit under their repository's line (repo_line), each group from a new row.
    `top` is the panel line the grid starts at, for `targets` as in frame()."""
    if portraits is None: portraits = []
    a, w = ACCENT["sess"], width - 3
    per = max(1, w // GRID_CELL)
    cell = w // per
    groups = [([] if repo is None else [repo_line(repo, len(group), w)], [group[i:i + per] for i in range(0, len(group), per)])
              for repo, group in repo_runs(sessions)]                 # (its repository's line, its rows of cells)
    box_cols, box_lines = PORTRAIT_BOX
    big = (box_lines > 1 and cell >= box_cols and any(s.get("portrait") for s in sessions)
           and sum(len(head) + len(rows) * (box_lines + 2) for head, rows in groups) + 3 <= room)
    tall = box_lines + 2 if big else 3                         # lines a row: picture, short title, state
    out, left = [], 0
    for head, rows in groups:
        fits = 0 if left else max(0, (room - 3 - len(out) - len(head)) // tall)   # the rule and 2 lines of title go under the rows
        if not fits:                                           # from the first group that misses, all go to +N
            left += sum(len(cells) for cells in rows); continue
        out += [f" {fg(a)}{BAR}{R} {line}" for line in head]
        for cells in rows[:fits]:
            lines = [[] for _ in range(tall)]
            for j, s in enumerate(cells):
                face = [""] * (tall - 2)
                if big and s.get("portrait"):
                    state = s.get("motion")
                    sheet = motion_sheet(s["portrait"], state) if state else None
                    animation = (state,) if sheet else ()
                    cols, height = picture_box(s["portrait"], box_cols, box_lines, frame_size=sheet[2:4] if sheet else None)
                    portraits.append((top + len(out) + (box_lines - height) // 2, 4 + j * cell + (cell - cols) // 2,
                                      s["portrait"], cols, height, *animation))
                elif s.get("portrait"):
                    face[0] = "  "
                    portraits.append((top + len(out), 4 + j * cell + (cell - 2) // 2, s["portrait"]))
                else: face[(tall - 2) // 2] = s.get("critter") or badge(s)
                parts = [center(f, cell) for f in face] + [
                         title_look(s) + center(short(s["title"], cell - 1), cell) + R,
                         under_line(s, cell)]
                for i, part in enumerate(parts): lines[i].append(lit(part, cell) if s.get("is_here") else part)
            for parts in lines:
                targets[top + len(out)] = [(4 + j * cell, 3 + (j + 1) * cell, ("focus", s["id"])) for j, s in enumerate(cells)]
                out.append(f" {fg(a)}{BAR}{R} " + "".join(parts))
        left += sum(len(cells) for cells in rows[fits:])
    if room - len(out) < 1: return out
    tail = f" +{left}" if left else ""
    out.append(f" {fg(a)}{BAR}{R} {fg(RULE)}{'─' * max(0, w - vlen(tail))}{fg(C['stat_label'])}{tail}{R}")
    s = next((x for x in sessions if hover and x["id"] == hover), None) or next((x for x in sessions if x.get("is_here")), None)
    if not s: return out
    mark = badge(s)
    for i, text in enumerate(wrap(s["title"], max(1, w - vlen(mark) - 1), 2)[:max(0, room - len(out))]):
        text = f"{mark if i == 0 else ' ' * vlen(mark)} \033[1m{fg(C['title_fg'])}{text}{R}"
        targets[top + len(out)] = [(4, width, ("focus", s["id"]))]
        if i == 0 and s.get("portrait"): portraits.append((top + len(out), 4, s["portrait"]))
        out.append(f" {fg(a)}{BAR}{R} " + (lit(text, w) if s.get("is_here") else text))
    return out


def focus_terminal(term_id):
    """Bring the Ghostty window holding `term_id` to the front, on whichever display it is, that split focused."""
    if not re.fullmatch(r"[\w-]+", term_id or ""): return
    script = ghostty_js(ghostty_pid(), f"send('miscactv')\nsend('GhstFcus', terminal('{term_id}'))")
    try:
        subprocess.Popen(["osascript", "-l", "JavaScript", "-e", script], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, start_new_session=True)
    except Exception: pass


def open_url(url):
    """Open `url` in the default browser (macOS `open`), which comes to the front. Only an https address:
    nothing else gets handed to `open`."""
    if not re.fullmatch(r"https://[^\s\"'\\]+", url or ""): return
    try:
        subprocess.Popen(["open", url], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, start_new_session=True)
    except Exception: pass


def copy_text(text):
    """Put `text` on the clipboard: macOS `pbcopy`, else OSC 52 to this terminal (Ghostty takes it by default)."""
    try:
        if subprocess.run(["pbcopy"], input=text, text=True, timeout=2,
                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode == 0: return
    except Exception: pass
    sys.stdout.write(f"\033]52;c;{base64.b64encode(text.encode()).decode()}\007"); sys.stdout.flush()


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
    script = ghostty_js(ghostty_pid(), f"const t = terminal('{term_id}')\nif (value(send('coredoex', t))) send('GhstClos', t)")
    try:
        subprocess.Popen(["/bin/sh", "-c", 'sleep 0.5; exec osascript -l JavaScript -e "$0"', script],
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


def read_status(sid):
    """What statusline.py last got from Claude Code for this session, and when (epoch seconds); ({}, 0) for none."""
    try:
        with open(os.path.join(sl.STATUS_DIR, f"{sid}.json"), encoding="utf-8") as f: saved = json.load(f)
        return saved.get("d") or {}, float(saved.get("at") or 0)
    except Exception: return {}, 0.0


def prune_status(now=None):
    """Remove the status files of sessions quiet for STATUS_KEEP seconds: statusline.py leaves one per session."""
    now = now or time.time()
    try: names = os.listdir(sl.STATUS_DIR)
    except Exception: return
    for name in names:
        path = os.path.join(sl.STATUS_DIR, name)
        try:
            if now - os.path.getmtime(path) > STATUS_KEEP: os.unlink(path)
        except Exception: pass


def level_fg(pct):
    """A figure's color, as the status line's: green under 50%, orange from 50%, red from 80%."""
    return C["bad"] if pct >= 80 else C["warn"] if pct >= 50 else C["ok"]


def gauge(pct, width):
    """A line `width` columns long, used up to `pct`."""
    pct = max(0.0, min(100.0, float(pct)))
    n = round(pct / 100 * width)
    return f"{fg(level_fg(pct))}{GAUGE * n}{fg(GAUGE_OFF)}{GAUGE * (width - n)}{R}"


def percent(pct):
    """`pct` in four columns, bold, colored as its gauge."""
    return f"\033[1m{fg(level_fg(float(pct)))}{float(pct):>3.0f}%{R}"


def changes(g):
    """The working tree in words: conflicts, files changed, commits ahead (⇡) and behind (⇣) its upstream."""
    bits, n = [], g["staged"] + g["mod"] + g["untr"]
    if g["conf"]: bits.append(f"{fg(C['bad'])}충돌 {g['conf']}")
    if n: bits.append(f"{fg(BRANCH_FG['dirty'])}변경 {n}")
    if g["ahead"]: bits.append(f"{fg(FIGURE_FG)}{sl.I_AHEAD}{g['ahead']}")
    if g["behind"]: bits.append(f"{fg(FIGURE_FG)}{sl.I_BEHIND}{g['behind']}")
    return " ".join(bits) + R if bits else ""


def figures(st, at, width):
    """The cost, the time and the lines this session added and removed, on one line: the lines go first where it is
    short of room. The time counts on from `at`: statusline.py runs only as Claude Code redraws."""
    cost, bits = st.get("cost") or {}, []
    def icon(glyph, hue): return f"{fg(hue)}{glyph} " if sl.RIGHT_ICONS else ""
    if cost.get("total_cost_usd") is not None:
        bits.append(f"{icon(sl.I_COST, COST_FG)}{fg(FIGURE_FG)}${float(cost['total_cost_usd']):.2f}")
    if cost.get("total_duration_ms"):
        spent = sl.fmt_duration(cost["total_duration_ms"] + max(0.0, time.time() - at) * 1000)
        bits.append(f"{icon(sl.I_TIME, TIME_FG)}{fg(FIGURE_FG)}{spent}")
    added, removed = cost.get("total_lines_added") or 0, cost.get("total_lines_removed") or 0
    if added or removed: bits.append(f"{fg(C['ok'])}+{added} {fg(C['bad'])}\u2212{removed}")
    while bits:
        line = next((gap.join(bits) + R for gap in ("   ", "  ") if vlen(gap.join(bits)) <= width), "")
        if line: return line
        bits.pop()
    return ""


def session_block(st, at, width):
    """This session's lines under its id, from what statusline.py got (`st`, at `at`): a blank line, the model and
    effort pills, the branch, the context window's gauge, then the cost, time and lines. [] while there is none.
    Each stops a column short of `width`: the erase after a line that fills the last column takes that column."""
    if not st: return []
    width -= 1
    out = [""]
    m = st.get("model") or {}
    model = re.sub(r"\s*\(1M context\)", "", m.get("display_name") or m.get("id") or "", flags=re.I).strip()
    effort = (st.get("effort") or {}).get("level") or st.get("effort_level") or ""
    pills = render(([(C["model_bg"], C["model_fg"], f"\033[1m{model}")] if model else [])
                   + ([(sl.EFFORT_BG.get(effort, 246), C["effort_fg"], effort)] if effort else []))
    if pills: out.append(pills)

    cwd = (st.get("workspace") or {}).get("current_dir") or st.get("cwd") or ""
    g = sl.git_info(cwd) if cwd else None
    if g:
        twig = f"{ICON['branch']} " if sl.RIGHT_ICONS else ""
        hue = fg(BRANCH_FG["dirty" if g["staged"] or g["mod"] or g["untr"] or g["conf"] else "clean"])
        tree = changes(g)
        tail = f" {tree}" if tree else ""
        out.append(f"{hue}{twig}{cut(g['branch'], max(4, width - vlen(twig) - vlen(tail)))}{tail}{R}")

    ctx = st.get("context_window") or {}
    used, size = ctx.get("used_percentage"), ctx.get("context_window_size")
    now = ctx.get("current_usage") or {}
    tokens = sum(now.get(k) or 0 for k in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens"))
    if used is None and size and tokens: used = tokens * 100 / size
    if used is not None:
        out.append(f"{fg(FIGURE_FG)}ctx{R} {gauge(used, max(4, width - 9))} {percent(used)}")

    line = figures(st, at, width)
    if line: out.append(line)
    return out if len(out) > 1 else []


def usage_block(st, width):
    """The 사용량 section: a gauge per usage window, 5h, 7d and the per-model weekly ones, and when each resets.
    The 5h and 7d come with what statusline.py got (`st`), the per-model ones from its cache. [] with none.
    A row stops a column short of `width`, as session_block's lines do."""
    rl = sl.rate_windows(st)
    rows = [(label, rl[k], FIGURE_FG) for k, label in (("five_hour", "5h"), ("seven_day", "7d"))
            if isinstance(rl.get(k), dict) and rl[k].get("used_percentage") is not None]
    rows += [(name, w, C["scoped_label"]) for name, w in sl.scoped_windows(rl)]   # pink, as on the status line
    if not rows: return []
    icon = f"{ICON['usage']} " if sl.RIGHT_ICONS else ""
    out = [render([(PILL["usage"], 255, f"{icon}사용량")])]
    w = width - 4                                              # what a row leaves for its text, the last column kept
    label_w = max(vlen(label) for label, _, _ in rows) + 1
    resets = [sl.fmt_reset(x.get("resets_at")) for _, x, _ in rows]
    reset_w = max(vlen(r) for r in resets)
    gauge_w = max(4, w - label_w - 5 - (reset_w + 1 if reset_w else 0))
    for (label, x, hue), reset in zip(rows, resets):
        pct = float(x["used_percentage"])
        text = f"{fg(hue)}{label}{' ' * (label_w - vlen(label))}{gauge(pct, gauge_w)} {percent(pct)}"
        if reset_w: text += f" {fg(C['stat_label'])}{reset:>{reset_w}}"
        out.append(row(ACCENT["usage"], text))
    return out


def frame(feed, width, rows, sessions=None, targets=None, hover=None, portraits=None, copied=False):
    """The panel's lines. `sessions` (Ghostty's, from session_rows) adds the last section, the fold
    button and the click that copies the session id; `copied` puts "✓ 복사됨" beside the id. `hover`,
    the terminal id of the session the mouse is over, picks the title under the grid.
    `targets` gets what the mouse answers to per line index: [(first column, last column, action)]."""
    if targets is None: targets = {}
    if portraits is None: portraits = []
    sid = feed.get("sessionId") or ""
    out = []
    email = account_email() if ACCOUNT_LINE else ""
    if email:                                                  # the very top: which account this machine is logged in as
        text = f"{ICON['account']} {email}" if sl.RIGHT_ICONS else email
        out.append(f"{fg(C['stat_label'])}{cut(text, width)}{R}")
    if not sid:
        return out + [f"{fg(C['dim'])}세션 정보를 기다리는 중…{R}"]
    title = sl.session_title(sid) or terminal_title(sessions) or "(제목 아직 없음)"
    for line in wrap(f"{ICON['title']} {title}" if sl.RIGHT_ICONS else title, width, 3):
        out.append(f"\033[1m{fg(C['title_fg'])}{line}{R}")
    pill = render([(C["model_bg"], C["model_fg"], (f"{ICON['sid']} " if sl.RIGHT_ICONS else "sid ") + sid[:8])])
    if sessions is not None:                                   # clicks reach us: the id copies, the 접기 button at the right
        button = render([(BUTTON_BG, BUTTON_FG, "‹ 접기")])   # plain ‹, not a font icon: shows in any font
        targets[len(out)] = [(1, vlen(pill), ("copy", sid)), (width - vlen(button) + 1, width, ("fold",))]
        note = f" {fg(C['ok'])}✓ 복사됨{R}"
        if copied and vlen(pill + note) + 1 + vlen(button) <= width: pill += note
        pill += " " * max(1, width - vlen(pill) - vlen(button)) + button
    out.append(pill)
    status, status_at = read_status(sid)
    out += session_block(status, status_at, width)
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
        targets[len(out)] = [(1, width, ("open", url))]      # a click on the row opens the artifact in the browser
        out.append(row(a, f"{fg(a)}{sl.art_link(url, title, w)}"))
    if len(arts) > ART_MAX: out.append(more(a, len(arts) - ART_MAX))
    out.append("")

    a = ACCENT["pr"]
    out.append(header("pr", "PR", len(prs), bool(prs)))
    for url, num in list(reversed(prs))[:PR_MAX]:
        targets[len(out)] = [(1, width, ("open", url))]      # a click on the row opens the PR in the browser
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

    usage = usage_block(status, width)
    if usage: out += [""] + usage

    if sessions is not None:
        out.append("")
        a = ACCENT["sess"]
        head = header("sess", "세션", len(sessions), bool(sessions))
        waiting = sum(bool(s.get("is_waiting")) for s in sessions)
        picks = sum(bool(s.get("is_waiting") and s.get("is_choosing")) for s in sessions)
        busy = sum(is_working(s) for s in sessions)
        tally = [(None, BUSY_SIGN, busy), (C["bad"], WAIT_SIGN, waiting - picks), (CHOICE_COLOR, CHOICE_SIGN, picks),
                 (None, IDLE_SIGN, len(sessions) - busy - waiting)]
        tally = [(f"{fg(c)}{sign} {n}{fg(C['stat_label'])}" if c else f"{sign} {n}")
                 for c, sign, n in tally if n or sign in (BUSY_SIGN, IDLE_SIGN)]   # ❗ and ？ only when some wait
        joined = (f"  {fg(C['stat_label'])}{gap.join(tally)}{R}" for gap in (" · ", " "))   # no dots where they don't fit
        counts = next((c for c in joined if vlen(head + c) <= width), "")
        out.append(head + counts if SESS_GRID and sessions else head)
        if SESS_GRID:
            out += grid(sessions, width, rows - len(out), targets, len(out), hover, portraits)
            return out[:rows]
        room = rows - len(out)
        items = []                                             # a repository's line, then its sessions' rows
        for repo, group in repo_runs(sessions):
            if repo is not None: items.append((repo, len(group)))
            items += group
        shown = items if len(items) <= room else items[:max(0, room - 1)]
        while shown and isinstance(shown[-1], tuple): shown = shown[:-1]   # no repository line with none of its rows
        for s in shown:
            if isinstance(s, tuple):
                out.append(row(a, repo_line(*s, w))); continue
            mark = badge(s)
            text = f"{mark} {title_look(s)}{cut(s['title'], w - vlen(mark) - 1)}"
            targets[len(out)] = [(1, width, ("focus", s["id"]))]
            if s.get("portrait"): portraits.append((len(out), 4, s["portrait"]))
            out.append(f" {fg(a)}{BAR}{R}{lit(' ' + text, width - 2)}" if s.get("is_here") else row(a, text))
        hidden = len(sessions) - sum(isinstance(s, dict) for s in shown)
        if hidden: out.append(more(a, hidden))
    return out[:rows]


def strip(feed, width, rows, sessions, targets, portraits=None):
    """The folded panel: the 펼치기 button, then each session's mark and as much of its title as fits,
    this panel's session first, behind a bar, on HERE_BG. A row is a click to that session; `targets` as in frame()."""
    if portraits is None: portraits = []
    out = [render([(BUTTON_BG, BUTTON_FG, "› 펼치기" if width >= 10 else "›")]), f"{fg(RULE)}{'─' * width}{R}"]
    shown = sessions if len(sessions) <= rows - 2 else sessions[:max(0, rows - 3)]
    for s in shown:
        mark = badge(s, width - 1)                             # the first column is the bar
        room = width - 2 - vlen(mark)
        name = f" {title_look(s)}{cut(s['title'], room)}" if room >= 2 else ""
        targets[len(out)] = [(1, width, ("focus", s["id"]))]
        if width >= 5 and s.get("portrait"): portraits.append((len(out), 2, s["portrait"]))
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
    # and in Ghostty clicks and moves reported to us (1000, 1003, as SGR 1006) for the session grid, artifact and PR rows
    sys.stdout.write("\033]2;side\007\033[?1049h\033[?25l\033[?1007l" + ("\033[?1000h\033[?1003h\033[?1006h" if in_ghostty else ""))
    sys.stdout.flush()
    set_echo(False)

    term = {"id": ""}

    def leave(*_):
        for ext in ("json", "alive"):                          # the feed is done with once the panel is
            try: os.unlink(os.path.join(FEED_DIR, f"{key}.{ext}"))
            except Exception: pass
        set_echo(True)
        sys.stdout.write(("\033_Ga=d,d=A,q=2;\033\\" if in_ghostty else "")
                         + "\033[?1006l\033[?1003l\033[?1000l\033[?1007h\033[?25h\033[?1049l"); sys.stdout.flush()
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
    uploaded = set()                                          # character PNGs already stored in this terminal
    hover = {"id": None, "at": 0.0}                            # the session the mouse last went over in the grid, and when
    copied_at = 0.0                                            # when a click last copied the session id
    prune_status()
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
            mark_waiting(sessions)
            mark_background(sessions)
            for session in sessions:
                session["motion"] = motion_state(session)
            sessions = group_repos(own_first(sessions, terms, feed, sl.session_title(feed.get("sessionId") or "")))
        targets, portraits = {}, []
        if folded and sessions is not None: lines = strip(feed, max(1, cols), max(1, rows), sessions, targets, portraits)
        else: lines = frame(feed, max(10, cols), max(1, rows), sessions, targets, hovered(hover), portraits,
                            time.time() - copied_at < COPIED_HOLD)
        text = "\033[H" + "\n".join(line + "\033[K" for line in lines) + "\033[J"
        snapshot = (text, tuple(portraits))
        animated = any(len(p) == 6 for p in portraits)
        tick = int(time.monotonic() * MOTION_FPS)
        if snapshot != last or redraw["force"]:
            pictures = portrait_layer(portraits, uploaded, tick) if in_ghostty else ""
            sys.stdout.write("\033[?2026h" + text + pictures + "\033[?2026l"); sys.stdout.flush()
            last, redraw["force"] = snapshot, False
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
            if animated:
                clock = time.monotonic() * MOTION_FPS
                if int(clock) != tick:
                    tick = int(clock)
                    sys.stdout.write(portrait_layer(portraits, uploaded, tick, motion_only=True))
                    sys.stdout.flush()
                wait = min(wait, (tick + 1 - clock) / MOTION_FPS)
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
                elif action[0] == "open": open_url(action[1])
                elif action[0] == "copy":
                    copy_text(action[1])
                    copied_at, until = time.time(), 0          # show "✓ 복사됨" now
                elif action[0] in ("fold", "unfold"):           # a click on the strip, but on a mark, unfolds it
                    folded = action[0] == "fold"
                    fit_width(term["id"], FOLDED if folded else WIDTH)
                    until = 0                                  # draw the new shape now


if __name__ == "__main__":
    sys.exit(main())
