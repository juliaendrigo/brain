#!/usr/bin/env python3
"""t: a calm to-do list for the terminal.

  t                 open the board
  t buy oat milk ^fri    add a to-do from the shell (quote it if it has * or !)
  t ls              print the board
  t week            what you finished this week, Monday to Sunday (t week 1: last week)
  t focus           a focus timer right in the shell (t focus 25: a countdown)
                    while it runs: 1 2 3 tick off · ⏎ the first · s pause · q stop
  t setup           make ⌥ + arrows work in Terminal.app
  t welcome         the intro: a hello, what brain is, and a couple of questions
  t help            this, plus every key

When adding (anywhere in the text):
  !  !!  !!!  (p1 p2 p3)     priority
  @word                      tag
  ^today ^tom ^fri ^3d ^2w   due date
  ^5  ^5/12  ^5/12/27        day / month / year (always the next one still to come)
  ^eom ^eoy ^eojul           end of this month / year / a named month
  *daily *weekly *monthly *yearly *mon *2w   repeats: ticking it off makes the next one
"""
import calendar, collections, curses, json, os, random, re, shutil, signal, sys, tempfile, time, unicodedata, uuid, zlib
from datetime import date, timedelta

DB = os.path.expanduser("~/.local/share/brain/todos.json")
GOALS = os.path.join(os.path.dirname(DB), "goals.json")
# Goals are parked: the code and ~/.local/share/brain/goals.json stay, but nothing shows them.
# Set to True to bring them back (g opens them, t goals, goals in the week look-back, keys page).
# How they worked: each goal has a @tag; to-dos with that tag count towards it. On the goals page the
# board's keys apply: a adds a goal, A a to-do inside it, ⏎ achieved, → its to-dos (← back), e, ⌫, K J, u.
GOALS_ON = False

HISTORY = os.path.join(os.path.dirname(DB), "history.json")    # undo / redo, kept between runs
BACKUPS = os.path.join(os.path.dirname(DB), "backups")          # one copy per day, the last 7 kept
CONFIG = os.path.join(os.path.dirname(DB), "config.json")       # what t welcome asked (your name)
NOW_CAP = 3
MIN_W, MIN_H, CAL_H = 44, 10, 16                          # smaller than this: "make the window a bit bigger"
ITALIC = getattr(curses, "A_ITALIC", 0)

def _cursor(v):
    try: curses.curs_set(v)
    except curses.error: pass                             # some terminals can't hide the cursor
QUOTE = "Impatience with actions, patience with results."   # on the empty board
LOGO = ['⠀⠀⠀⠀⠀⠀⠀⣀⣤⠤⠤⣒⡒⠤⡲⡖⠢⠤⡤⠤⡀', '⠀⠀⠀⢀⠔⡙⢍⡀⡀⠸⠀⢹⠉⢻⣖⣂⠰⠀⠓⡲⣝⡶⢄', '⠀⢀⠔⠑⢺⡿⢨⠀⠈⠒⠀⠈⢧⠀⡈⢱⡠⠈⠈⠀⠘⡄⠀⡇', '⠀⠀⢇⠚⠫⣴⣀⣀⡀⢆⠘⢀⠎⣏⠑⠤⢤⡦⠴⠉⢰⣍⡰⡇', '⠀⠀⠸⢶⡠⠬⠀⠊⠙⣹⠗⡺⠷⠦⢤⣮⣈⣉⡞⠀⡀⠯⡷⠃', '⠀⠀⠀⠀⠈⠉⠑⠢⠤⣧⠀⠁⡂⠀⠧⠤⠘⢁⢴⡪⠔⠉', '⠀⠀⠀⠀⠀⠀⠀⠀⠀⠈⠒⢮⣙⣁⣰⡠⠤⠚⠁']
_pad = min(len(l) - len(l.lstrip("\u2800")) for l in LOGO)
LOGO = [l[_pad:].rstrip("\u2800") for l in LOGO]
BRAILLE_BITS = {(0, 0): 0x01, (0, 1): 0x02, (0, 2): 0x04, (1, 0): 0x08,      # (dot column, dot row) in a cell
                (1, 1): 0x10, (1, 2): 0x20, (0, 3): 0x40, (1, 3): 0x80}

def brain_frame(f):
    """Frame f (0-9) of the brain while the stopwatch runs. The outermost outline (every dot within two dots
    of the brain's edge, seen from any side) never moves; the dots inside move to other spots inside, the same
    number in each cell, so it twinkles like neurons firing. Frame 0 is the plain brain."""
    if f == 0: return list(LOGO)
    W = max(len(l) for l in LOGO); cells = [list(l.ljust(W, "\u2800")) for l in LOGO]
    ink = {(c * 2 + dx, r * 4 + dy) for r, row in enumerate(cells) for c, ch in enumerate(row)
           for (dx, dy), bit in BRAILLE_BITS.items() if 0x2800 <= ord(ch) <= 0x28FF and (ord(ch) - 0x2800) & bit}
    rows, cols = {}, {}
    for x, y in ink:
        rows.setdefault(y, []).append(x); cols.setdefault(x, []).append(y)
    span = lambda d, k: (min(d[k]), max(d[k])) if k in d else (1, 0)
    def inside(x, y): (l, r), (t, b) = span(rows, y), span(cols, x); return l <= x <= r and t <= y <= b
    def edge(x, y):
        (l, r), (t, b) = span(rows, y), span(cols, x)
        return x - l <= 2 or r - x <= 2 or y - t <= 2 or b - y <= 2   # just the outermost outline stays
    rng = random.Random(f * 7919)
    for r, row in enumerate(cells):
        for c, ch in enumerate(row):
            spots = [(dx, dy) for (dx, dy) in BRAILLE_BITS if inside(c * 2 + dx, r * 4 + dy) and not edge(c * 2 + dx, r * 4 + dy)]
            moving = [p for p in spots if (c * 2 + p[0], r * 4 + p[1]) in ink]
            if not moving or len(spots) == len(moving): continue
            fixed = sum(bit for p, bit in BRAILLE_BITS.items() if (c * 2 + p[0], r * 4 + p[1]) in ink and p not in spots)
            row[c] = chr(0x2800 + fixed + sum(BRAILLE_BITS[p] for p in rng.sample(spots, len(moving))))
    return ["".join(row).rstrip("\u2800") for row in cells]

BRAIN_FRAMES = [brain_frame(f) for f in range(10)]       # a 10-second loop

def dot_runs(line):
    """The runs of dots in a line of braille art, each with its column. The blank braille (U+2800) between them
    is never drawn: old ncurses (python.org's Pythons on a Mac) takes it for empty space in some terminals
    (Ghostty) and leaves it out, which slides the rest of the line to the left."""
    return [(m.start(), m.group()) for m in re.finditer("[^⠀]+", line)]

_BLEND = {}
def blend_frame(a, b, part):
    """Part of the way (part of 3) from frame a to frame b: a third of the changing characters at a time,
    the same three in the same order each loop, so the dots drift rather than jump."""
    if part >= 3: return BRAIN_FRAMES[b]
    if (a, b) not in _BLEND:
        W = max(len(l) for l in LOGO)
        A = [l.ljust(W, "\u2800") for l in BRAIN_FRAMES[a]]; B = [l.ljust(W, "\u2800") for l in BRAIN_FRAMES[b]]
        diff = [(r, c) for r in range(len(A)) for c in range(W) if A[r][c] != B[r][c]]
        random.Random(a * 10 + b).shuffle(diff)
        _BLEND[(a, b)] = (A, B, diff)
    A, B, diff = _BLEND[(a, b)]
    cells = [list(row) for row in A]
    for r, c in diff[:len(diff) * part // 3]: cells[r][c] = B[r][c]
    return ["".join(row).rstrip("\u2800") for row in cells]

def logo_with(text, row=3, base=None, nudge=0):
    """The brain with `text` in its middle row, in a soft oval clearing: dots near the text go, and at the
    oval's edge only some do, so the clearing has a fuzzy border rather than a box. The fuzz is fixed per
    dot (it doesn't flicker while the brain twinkles)."""
    base = base or LOGO
    W = max(len(l) for l in base); lines = [list(l.ljust(W, "\u2800")) for l in base]
    c0 = (W - len(text)) // 2 + nudge
    cx, cy = (c0 + len(text) / 2) * 2, row * 4 + 1.5      # the oval's centre, in dots
    rx, ry = len(text) + 2.5, 5.0                           # its half-width and half-height, in dots
    for r, cells in enumerate(lines):
        for c, ch in enumerate(cells):
            o = ord(ch) - 0x2800
            if not 0 < o < 256 or (r == row and c0 <= c < c0 + len(text)): continue
            for (dx, dy), bit in BRAILLE_BITS.items():
                if not o & bit: continue
                x, y = c * 2 + dx, r * 4 + dy
                d = (((x - cx) / rx) ** 2 + ((y - cy) / ry) ** 2) ** 0.5
                fuzz = (x * 7 + y * 13) % 10 / 10                  # a fixed 0-1 value per dot
                if d < 0.8 or (d < 1.2 and fuzz < (1.2 - d) / 0.4): o &= ~bit
            cells[c] = chr(0x2800 + o)
    lines[row][c0:c0 + len(text)] = list(text)
    return ["".join(l).rstrip("\u2800") for l in lines]

def clock(secs):
    """00:02, 12:34, 1:02:03: always an odd width, so it sits exactly in the middle of the brain."""
    secs = int(secs); hh, mm, ss = secs // 3600, secs // 60 % 60, secs % 60
    return f"{hh}:{mm:02d}:{ss:02d}" if hh else f"{mm:02d}:{ss:02d}"

DAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
MONTHS = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"]
# only these exact words count (so ^wedding stays text instead of meaning wednesday)
DAY_WORDS = {w: n for n, ws in enumerate([("mon", "monday"), ("tue", "tues", "tuesday"), ("wed", "weds", "wednesday"),
             ("thu", "thur", "thurs", "thursday"), ("fri", "friday"), ("sat", "saturday"), ("sun", "sunday")]) for w in ws}
MONTH_WORDS = {w: n + 1 for n, ws in enumerate([("jan", "january"), ("feb", "february"), ("mar", "march"),
               ("apr", "april"), ("may",), ("jun", "june"), ("jul", "july"), ("aug", "august"),
               ("sep", "sept", "september"), ("oct", "october"), ("nov", "november"), ("dec", "december")]) for w in ws}


# ── storage ───────────────────────────────────────────────────────────
class Damaged(Exception):
    """The list file exists but can't be read. brain never overwrites it."""

def load():
    try:
        with open(DB) as f: items = json.load(f)
    except FileNotFoundError: return []
    except (json.JSONDecodeError, UnicodeDecodeError) as e: raise Damaged(str(e))
    if not isinstance(items, list): raise Damaged("it isn't a list of to-dos")
    for i in items:                                       # to-dos moved before brain kept track of where
        if i.get("rank") is not None and "rank_in" not in i: i["rank_in"] = place(i)
    return items

def mtime():
    try: return os.stat(DB).st_mtime_ns
    except FileNotFoundError: return None

def backup():
    """Before the first change of each day, keep a copy of the list as it was. The last 7 days are kept."""
    if not os.path.exists(DB): return
    try:
        os.makedirs(BACKUPS, exist_ok=True)
        today = os.path.join(BACKUPS, f"todos-{date.today().isoformat()}.json")
        if not os.path.exists(today): shutil.copyfile(DB, today)
        for old in sorted(f for f in os.listdir(BACKUPS) if f.startswith("todos-"))[:-7]:
            os.remove(os.path.join(BACKUPS, old))
    except OSError: pass

def write_json(path, data, **fmt):
    """Write JSON so it's never half-written: a temporary file of its own (so two windows saving at
    once can't collide), then swapped in. The folder and files are private to you (umask in main)."""
    os.makedirs(os.path.dirname(path), mode=0o700, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path), prefix="." + os.path.basename(path) + ".")
    try:
        with os.fdopen(fd, "w") as f: json.dump(data, f, ensure_ascii=False, **fmt)
        os.replace(tmp, path)
    except BaseException:
        try: os.remove(tmp)
        except OSError: pass
        raise

def save(items):
    backup()
    write_json(DB, items, indent=1)


def load_goals():
    """Goals (parked). A damaged goals file gives None, and is then never written over."""
    try:
        with open(GOALS) as f: goals = json.load(f)
    except FileNotFoundError: return []
    except (json.JSONDecodeError, UnicodeDecodeError): return None
    return goals if isinstance(goals, list) else None

def save_goals(goals):
    write_json(GOALS, goals, indent=1)

def parse_goal(text):
    """'walk the camino @camino' → name and tag (no tag: the first word becomes it)."""
    words = text.split()
    tags = [w[1:].lower() for w in words if w.startswith("@") and len(w) > 1]
    name = " ".join(w for w in words if not w.startswith("@"))
    tag = tags[0] if tags else re.sub(r"[^a-z0-9]", "", (name.split() or ["goal"])[0].lower()) or "goal"
    return {"name": name, "tag": tag}

def goal_section(opened):
    """A goal's dot uses the board's colours: the most active section any of its open to-dos is in."""
    secs = {section(i) for i in opened}
    return next((s for s in ("now", "next", "blocked", "later") if s in secs), None)

def goal_stats(items, g):
    """Open to-dos (most pressing first), how many done, and days since the last one was done."""
    mine = [i for i in items if g["tag"] in i["tags"]]
    opened = sorted((i for i in mine if i["state"] != "done"), key=auto_key("next"))
    done = [i for i in mine if i["state"] == "done"]
    last = max((i.get("done_at", 0) for i in done), default=None)
    return opened, len(done), (int((time.time() - last) // 86400) if last else None)


# ── the brain ─────────────────────────────────────────────────────────
def parse_due(tok):
    """A due date from the word after ^, or None. Day and day/month always mean the next one still to come."""
    t, today = tok.lower(), date.today()
    if t in ("today", "tod"): return today
    if t in ("tom", "tmr", "tomorrow"): return today + timedelta(1)
    if t == "eom": return today.replace(day=calendar.monthrange(today.year, today.month)[1])
    if t == "eoy": return date(today.year, 12, 31)
    m = re.fullmatch(r"eo-?([a-z]+)", t)                  # ^eojul: end of that month, next year's if it's passed
    if m and m[1] in MONTH_WORDS:
        mo = MONTH_WORDS[m[1]]
        y = today.year + (mo < today.month)
        return date(y, mo, calendar.monthrange(y, mo)[1])
    if t in DAY_WORDS:                                    # the next one of that weekday (never today)
        return today + timedelta((DAY_WORDS[t] - today.weekday() - 1) % 7 + 1)
    m = re.fullmatch(r"(\d{1,2})(?:/(\d{1,2})(?:/(\d{2}|\d{4}))?)?", t)   # ^5  ^5/12  ^5/12/27: day/month/year
    if m:
        day = int(m[1])
        if m[3]:                                          # a year given: exactly that
            try: return date(int(m[3]) + (2000 if len(m[3]) == 2 else 0), int(m[2]), day)
            except ValueError: return None                # no such day (^31/11/27): the preview flags it
        tries = ((y, int(m[2])) for y in range(today.year, today.year + 5)) if m[2] else \
                ((d.year, d.month) for d in (add_months(today.replace(day=1), k) for k in range(3)))
        for y, mo in tries:                               # the next one still to come that exists (^31 in
            try: d = date(y, mo, day)                     # November: 31 Dec; ^29/2: the next leap year)
            except ValueError: continue
            if d >= today: return d
        return None                                       # no such day (^31/11): the preview flags it
    m = re.fullmatch(r"(\d+)([dw])", t)
    if m: return today + timedelta(int(m[1]) * (7 if m[2] == "w" else 1))
    try: return date.fromisoformat(t)
    except ValueError: return None

REPEAT_WORDS = {"daily": "1d", "day": "1d", "weekly": "1w", "week": "1w", "fortnightly": "2w",
                "monthly": "1m", "month": "1m", "yearly": "1y", "year": "1y"}

def parse_every(tok):
    """*daily *weekly *monthly *yearly *mon *3d *2w *6m → a repeat: 'mon', '1d', '2w', '1m', '1y'."""
    t = tok.lower()
    if t in REPEAT_WORDS: return REPEAT_WORDS[t]
    if t in DAY_WORDS: return DAYS[DAY_WORDS[t]]
    m = re.fullmatch(r"(\d+)([dwmy])", t)
    return f"{int(m[1])}{m[2]}" if m and int(m[1]) > 0 else None

def every_words(e):
    return {"1d": "daily", "1w": "weekly", "2w": "fortnightly", "1m": "monthly", "1y": "yearly"}.get(e, e)

def add_months(d, n):
    y, mo = divmod(d.month - 1 + n, 12)
    y, mo = d.year + y, mo + 1
    return d.replace(year=y, month=mo, day=min(d.day, calendar.monthrange(y, mo)[1]))

def first_due(every):
    """A new repeating to-do with no date starts today (or on the next of that weekday)."""
    today = date.today()
    if every in DAYS: return today + timedelta((DAYS.index(every) - today.weekday()) % 7)
    return today

def next_due(every, base, anchor=None):
    """The next date of a repeat after `base`, never today or earlier. Monthly and yearly repeats keep
    their day (`anchor`): a 31st repeat lands on the 30th in a short month and goes back to the 31st after."""
    today = date.today()
    if every in DAYS:
        start = max(base, today)
        return start + timedelta((DAYS.index(every) - start.weekday() - 1) % 7 + 1)
    n, u = int(every[:-1]), every[-1]
    day = anchor or base.day
    def at(k):
        if u == "d": return base + timedelta(n * k)
        if u == "w": return base + timedelta(7 * n * k)
        d = add_months(base.replace(day=1), k * n * (1 if u == "m" else 12))
        return d.replace(day=min(day, calendar.monthrange(d.year, d.month)[1]))
    k = 1
    while at(k) <= today: k += 1
    return at(k)

def repeat_dates(it, end):
    """The later dates of a repeating to-do, after its current due date and up to `end`: what the
    calendar shows ahead. Same rules as ticking it off (next_due), but from its due date on, so the
    weeks and months ahead fill in even before the current one is done."""
    every, start = it.get("every"), it.get("due")
    if not every or not start: return []
    base = date.fromisoformat(start)
    if every in DAYS: n, u = 7, "d"
    else: n, u = int(every[:-1]), every[-1]
    day = it.get("anchor") or base.day
    out, k = [], 1
    while True:
        if u == "d": d = base + timedelta(n * k)
        elif u == "w": d = base + timedelta(7 * n * k)
        else:
            d = add_months(base.replace(day=1), k * n * (1 if u == "m" else 12))
            d = d.replace(day=min(day, calendar.monthrange(d.year, d.month)[1]))
        if d > end: return out
        out.append(d); k += 1

def parse(text):
    it = {"id": uuid.uuid4().hex[:8], "created": time.time(), "state": "open",
          "pri": 0, "tags": [], "due": None, "every": None}
    words = []
    for w in text.split():
        if re.fullmatch(r"!{1,3}", w): it["pri"] = len(w)
        elif re.fullmatch(r"p[123]", w): it["pri"] = int(w[1])
        elif w.startswith("@") and len(w) > 1: it["tags"].append(w[1:].lower())
        elif w.startswith("^") and parse_due(w[1:]): it["due"] = parse_due(w[1:]).isoformat()
        elif w.startswith("*") and parse_every(w[1:]): it["every"] = parse_every(w[1:])
        else: words.append(w)
    it["text"] = " ".join(words)
    if it["every"] and not it["due"]: it["due"] = first_due(it["every"]).isoformat()
    return it

def unread(text):
    """The ^ and * words brain couldn't read (they stay in the text)."""
    return [w for w in text.split() if len(w) > 1 and
            ((w[0] == "^" and not parse_due(w[1:])) or (w[0] == "*" and not parse_every(w[1:])))]

def short_date(iso):
    """'today', 'tomorrow', 'fri 4/12' or '5/1/27'."""
    d = date.fromisoformat(iso); n = (d - date.today()).days
    if n == 0: return "today"
    if n == 1: return "tomorrow"
    return f"{DAYS[d.weekday()]} {dmy(iso)}" if 0 < n < 60 else dmy(iso)

def preview(text):
    """How a typed to-do will be read, as (text, kind) parts, plus anything not understood."""
    it, out = parse(text), []
    sec = section(it)
    out.append(("→ " + LABEL[sec], sec))
    if it["pri"]: out.append(("!" * it["pri"], "pri"))
    if it["due"]: out.append((short_date(it["due"]), "late" if days_left(it) < 0 else "dim"))
    if it["every"]: out.append(("↻ " + every_words(it["every"]), "dim"))
    out += [("@" + t, "tag") for t in it["tags"]]
    out += [(f"{w}?", "late") for w in unread(text)]      # ^wedding, ^31/11: say so instead of quietly keeping it
    return out

def bar(text, w):
    """A bottom bar that fits the window: hints drop from just before the last one ('? keys'), which stays."""
    parts = text.split("  ")
    while len("  ".join(parts)) > w - 3 and len(parts) > 2: del parts[-2]
    return "  ".join(parts)

def dw(text):
    """How many columns text takes on screen: wide characters (emoji, CJK) take two."""
    return sum(0 if unicodedata.combining(c) else 2 if unicodedata.east_asian_width(c) in "WF" else 1 for c in text)

def clip(text, width):
    """Cut text to fit `width` columns, ending in … if it had to be cut."""
    if dw(text) <= width: return text
    out, used = "", 0
    for c in text:
        cw = dw(c)
        if used + cw > width - 1: break
        out, used = out + c, used + cw
    return out + "…"

def days_left(it):
    return (date.fromisoformat(it["due"]) - date.today()).days if it.get("due") else None

def age(it):
    return (time.time() - it["created"]) / 86400

def section(it):
    """working, blocked and done are what you set; otherwise next if due within 7 days (or overdue), else idle."""
    st = it["state"]
    if st in ("now", "blocked", "done"): return st
    d = days_left(it)
    return "next" if d is not None and d <= 7 else "later"

FAR = "9999-12-31"
def auto_key(sec):
    """The automatic order of a section (to-dos you've placed by hand come before it)."""
    if sec == "next":  return lambda i: (i.get("due") or FAR, -i["pri"], i["created"])    # soonest first, overdue on top
    if sec == "now":   return lambda i: (i.get("now_at", 0), i["created"])               # in the order you started them
    if sec == "done":  return lambda i: -i.get("done_at", 0)                             # newest finished on top
    return lambda i: (-i["pri"], i.get("due") or FAR, i["created"])                     # idle, blocked: priority first

ORDER = ["now", "next", "blocked", "later", "done"]
LABEL = {"now": "working", "next": "next", "blocked": "blocked", "later": "idle", "done": "done"}

KEYS = [                                                  # (group, [(keys, what)]): the keys page and `t help`
    ('move around', [('↑ ↓  j k', 'up / down'), ('PgUp PgDn', 'a page'), ('Home End', 'top / bottom'), ('[ ]', 'previous / next section')]),
    ('status', [('⏎  space', 'done / not done'), ('→', 'into working'), ('←', 'back to the pile'), ('b', 'blocked'), ('1 2 3', 'priority (again to clear)'), ('Tab  ⇧Tab', 'nest / un-nest'), ('⌥↑ ⌥↓', 'move up / down')]),
    ('add & edit', [('a', 'add'), ('A', 'add inside'), ('e', 'edit'), ('⌫  x', 'drop'), ('u  r', 'undo / redo'), ('/', 'find  (@tag: a tag)')]),
    ('when adding', [('! !! !!!', 'priority'), ('@word', 'tag'), ('^fri ^tom ^3d', 'due'), ('^5 ^5/12 ^5/12/27', 'a date'), ('^eom ^eoy ^eojul', 'end of month / year'), ('*weekly *mon *2w', 'repeats')]),
    ('views', [('t', 'home'), ('f', 'focus'), ('c', 'calendar'), ('w', 'this week  (← →)'), ('?', 'keys'), ('esc', 'back'), ('q', 'quit')]),
    ('in focus', [('↑ ↓', 'pick (the pink bar)'), ('⏎ ← b e', 'as on the board'), ('⌥↑ ⌥↓', 'move up / down'), ('s', 'timer: start / pause'), ('25 then s', 'countdown, in minutes'), ('0', 'reset the timer')]),
    ('in calendar', [('← → ↑ ↓', 'a day / a week'), ('Tab', 'pick a to-do'), ('⏎  space', 'done / not done'), ('⌥ + arrows', 'move the to-do'), ('[ ]', 'month'), ('.', 'today'), ('a', 'add on that day')]),
]
if GOALS_ON: KEYS[4][1].insert(4, ("g", "goals"))

def kids(items, it):
    return [i for i in items if i.get("parent") == it["id"]]

def family(items, it):
    """it and every item nested under it."""
    out = [it]
    for k in kids(items, it): out += family(items, k)
    return out

def place(it):
    """Where a to-do's hand order counts: its nest, or its section if it's at the top level."""
    return "nest:" + it["parent"] if it.get("parent") else section(it)

def by_hand(sec):
    """Sort key: to-dos you've moved come first, in your order (only while they stay where you put them);
    the rest follow in the section's automatic order. In done, newly finished ones go on top instead."""
    auto = auto_key(sec)
    def key(i):
        mine = i.get("rank") is not None and i.get("rank_in") == place(i)
        if sec == "done": return (1, i["rank"], 0) if mine else (0, 0, auto(i))
        return (0, i["rank"], 0) if mine else (1, 0, auto(i))
    return key

def board(items, flt=""):
    """Rows: ("h", section, count, 0) headers and ("i", section, item, depth) items."""
    today, ids = time.mktime(date.today().timetuple()), {i["id"] for i in items}   # done shows only today's
    terms = flt.split()
    def hit(f):                                           # every word must match; @word only that exact tag
        text, tags = (f["text"] + " " + " ".join(f["tags"])).lower(), [t.lower() for t in f["tags"]]
        return all(t[1:] in tags if t.startswith("@") and len(t) > 1 else t in text for t in terms)
    match = lambda i: any(hit(f) for f in family(items, i))
    def nest(it, sec, depth):
        rows = [("i", it["state"] if it["state"] in ("done", "now", "blocked") else sec, it, depth)]
        ks = sorted(kids(items, it), key=lambda k: (k["state"] == "done",) + by_hand(sec)(k))
        for k in ks: rows += nest(k, sec, depth + 1)
        return rows
    rows = []
    for sec in ORDER:
        group = [i for i in items if i.get("parent") not in ids and section(i) == sec
                 and (sec != "done" or i.get("done_at", 0) >= today) and (not flt or match(i))]
        group.sort(key=by_hand(sec))
        if group: rows.append(("h", sec, len(group), 0))
        for i in group: rows += nest(i, sec, 0)
    return rows

def progress(items, it):
    ks = kids(items, it)
    return f"{sum(k['state'] == 'done' for k in ks)}/{len(ks)}" if ks else ""

def dmy(iso):
    """'2026-12-03' → '3/12' this year, '3/12/27' another year."""
    d = date.fromisoformat(iso)
    return f"{d.day}/{d.month}" + ("" if d.year == date.today().year else f"/{d.year % 100:02d}")

def hint(it, sec):
    """Tags, repeat, 'drop?', then the due date last so it lines up on the right."""
    d, bits = days_left(it), ["@" + t for t in it["tags"]]
    if it.get("every"): bits.append("↻ " + every_words(it["every"]))
    if sec == "later" and age(it) > 21: bits.append("drop?")
    if d is not None and sec != "done":
        bits.append(f"{-d}d late" if d < 0 else "today" if d == 0 else "tom" if d == 1
                    else DAYS[date.fromisoformat(it["due"]).weekday()] if d < 7 else dmy(it["due"]))
    return "  ".join(bits)


def week_lines(items, back=0, goals=()):
    """The look-back for one week, Monday to Sunday (back=0 this week, 1 last week…): lines of (text, kind) parts."""
    start = date.today() - timedelta(date.today().weekday() + 7 * back); end = start + timedelta(6)
    lo, hi = time.mktime(start.timetuple()), time.mktime((end + timedelta(1)).timetuple())
    done = sorted((i for i in items if i["state"] == "done" and lo <= i.get("done_at", 0) < hi),
                  key=lambda i: i["done_at"])
    added = sum(lo <= i["created"] < hi for i in items)
    name = "this week" if back == 0 else "last week" if back == 1 else f"{back} weeks ago"
    L = [[(name, "title"), (f"   {start.day}/{start.month} – {end.day}/{end.month}", "dim")], [],
         [(f"{len(done)} done", "done"), (f" · {added} added", "dim")]]
    tags = collections.Counter(t for i in done for t in i["tags"]).most_common(6)
    if tags:
        row = []
        for t, n in tags: row += [("@" + t, "tag"), (f" {n}   ", "dim")]
        L.append(row)
    won = [g["name"] for g in goals if lo <= g.get("done_at", 0) < hi]
    if won: L.append([("goal achieved: ", "dim"), (" · ".join(won), "done")])
    moved = [g["name"] for g in goals if g["name"] not in won and any(g["tag"] in i["tags"] for i in done)]
    if moved: L.append([("goals moved: ", "dim"), (" · ".join(moved), "done")])
    if not done:
        L += [[], [("nothing finished. some weeks are like that.", "dim")]]
    day = None
    for i in done:
        d = date.fromtimestamp(i["done_at"])
        if d != day:
            day = d; L += [[], [(f"{DAYS[d.weekday()]} {d.day}/{d.month}", "day")]]
        row = [("  ✓ ", "done"), (i["text"], "")]
        for t in i["tags"]: row += [("  ", ""), ("@" + t, "tag")]
        L.append(row)
    if back == 0:
        opened = [i for i in items if i["state"] != "done"]
        old = max(opened, key=age, default=None)
        if old and age(old) >= 14:
            L += [[], [("longest waiting: ", "dim"), (old["text"], ""), (f"  {int(age(old))} days", "dim")]]
    return L


# ── settings, and Terminal.app's ⌥ keys ─────────────────────────────
def terminal_needs_setup():
    """True in Apple's Terminal when its default profile doesn't send ⌥↑ ⌥↓ yet (t setup fixes that)."""
    if os.environ.get("TERM_PROGRAM") != "Apple_Terminal": return False
    prefs, name = terminal_prefs()
    keys = (prefs or {}).get("Window Settings", {}).get(name, {}).get("keyMapBoundKeys", {})
    return not ("~F700" in keys and "~F701" in keys)

def terminal_prefs():
    import plistlib, subprocess
    try:                                                  # binary, because Terminal's settings hold control characters
        xml = subprocess.run(["defaults", "export", "com.apple.Terminal", "-"], capture_output=True, check=True).stdout
        raw = subprocess.run(["plutil", "-convert", "binary1", "-o", "-", "-"], input=xml, capture_output=True, check=True).stdout
        prefs = plistlib.loads(raw)
        return prefs, prefs.get("Default Window Settings", "Basic")
    except (OSError, ValueError, subprocess.CalledProcessError, plistlib.InvalidFileException):
        return None, None

def terminal_started_at():
    """When Terminal.app was last started (seconds since 1970), or None if it can't be told."""
    import subprocess
    try:
        pid = subprocess.run(["pgrep", "-x", "Terminal"], capture_output=True, text=True).stdout.split()[0]
        started = subprocess.run(["ps", "-o", "lstart=", "-p", pid], capture_output=True, text=True).stdout.strip()
        return time.mktime(time.strptime(started, "%a %b %d %H:%M:%S %Y"))
    except (OSError, IndexError, ValueError):
        return None

def load_config():
    try:
        with open(CONFIG) as f: return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError): return {}

def save_config(cfg):
    write_json(CONFIG, cfg, indent=1)

def restart_still_needed():
    """Terminal's keys were set up, but Terminal hasn't been restarted since (so they don't work yet)."""
    since = load_config().get("terminal_restart_since")
    if not since or os.environ.get("TERM_PROGRAM") != "Apple_Terminal": return False
    started = terminal_started_at()
    if started and started > since:                       # restarted: all done
        cfg = load_config(); cfg.pop("terminal_restart_since", None); save_config(cfg); return False
    return True

def setup_terminal(quiet=False):
    """t setup: make ⌥↑ ⌥↓ send their own codes in Terminal.app's default profile (⌥← ⌥→ already work)."""
    import plistlib, subprocess
    if sys.platform != "darwin": print("\n  t setup is only for Terminal.app on a Mac. Other terminals need nothing.\n"); return
    prefs, name = terminal_prefs()
    if prefs is None: print("\n  couldn't read Terminal's settings. nothing was changed.\n"); return
    profile = prefs.setdefault("Window Settings", {}).setdefault(name, {})
    keys = profile.setdefault("keyMapBoundKeys", {})
    keys["~F700"], keys["~F701"] = "\x1b[1;3A", "\x1b[1;3B"          # option + up / down
    subprocess.run(["defaults", "import", "com.apple.Terminal", "-"], input=plistlib.dumps(prefs, fmt=plistlib.FMT_BINARY), check=True)
    if quiet: return
    print(f"\n  done: ⌥↑ ⌥↓ now move to-dos (Terminal profile “{name}”).")
    print("  quit Terminal (⌘Q) and open it again for it to take effect.\n")


# ── ticking off (shared by the app and t focus) ───────────────────────
def spawn_next(items, it):
    """A repeating to-do was ticked off: its next one appears."""
    base = date.fromisoformat(it["due"]) if it.get("due") else date.today()
    anchor = it.get("anchor") or base.day
    nxt = {"id": uuid.uuid4().hex[:8], "created": time.time(), "state": "open", "text": it["text"],
           "pri": it["pri"], "tags": list(it["tags"]), "every": it["every"], "anchor": anchor,
           "due": next_due(it["every"], base, anchor).isoformat()}
    if it.get("parent"):                                  # never inside a ticked-off nest, where it would hide
        up = next((i for i in items if i["id"] == it["parent"]), {})
        nest = it["parent"] if up.get("state") != "done" else up.get("next_id")   # the nest's own next one
        if nest: nxt["parent"] = nest
    items.append(nxt); it["next_id"] = nxt["id"]
    return nxt

def tick(items, it, done=True):
    """Tick a to-do off (with its nest, and the next one if it repeats), or (done=False) open it again."""
    if done:
        it["state"], it["done_at"] = "done", time.time(); it.pop("now_at", None)
        if it.get("every"): spawn_next(items, it)
        for f in family(items, it)[1:]:
            if f["state"] != "done":
                f["state"], f["done_at"] = "done", it["done_at"]; f.pop("now_at", None)
                if f.get("every"): spawn_next(items, f)
        return items
    it["state"] = "open"; it.pop("done_at", None)
    if it.get("next_id"):                                 # take back the one it made
        items = [i for i in items if not (i["id"] == it["next_id"] and i["state"] == "open")]
        it.pop("next_id")
    up = it                                               # an open to-do can't sit inside a done one
    while up.get("parent"):
        up = next((i for i in items if i["id"] == up["parent"]), {})
        if up.get("state") == "done": up["state"] = "open"; up.pop("done_at", None)
    return items


# ── plain output ──────────────────────────────────────────────────────
def focus_inline(minutes=None):
    """t focus [minutes]: focus right in the shell, no full-screen app. Shows what you're on, numbered, with
    one live line under it: a count-up, or a countdown that beeps (and notifies, on a Mac) when it's done.
    While it runs: a number ticks that to-do off (again: back on), ⏎ the first open one, s pauses, q stops."""
    import select, termios, tty as ttymod
    tty = sys.stdout.isatty() and sys.stdin.isatty()
    col = lambda n, t: f"\x1b[38;5;{n}m{t}\x1b[0m" if tty else t
    PINK, WORK, NEXT, DIM, PRI, DONE = 175, 208, 108, 245, 214, 142
    rows = [r[2] for r in board(load()) if r[0] == "i"]
    on = ([i for i in rows if i["state"] == "now"] or [i for i in rows if section(i) == "next"][:1])[:9]
    ids, ticked = [i["id"] for i in on], set()
    was = {i["id"]: i["state"] for i in on}            # un-ticking puts it back exactly where it was
    def lines():
        out = []
        if not on: out.append("  " + col(PINK, "focus") + "   " + col(DIM, "nothing on. good."))
        for n, i in enumerate(on):
            if i["id"] in ticked:
                body = col(DONE, "✓") + " " + col(DIM, i["text"])
            else:
                dot = col(WORK if i["state"] == "now" else NEXT, "●")
                text = (col(PRI, "!" * i["pri"]) + " " if i["pri"] else "") + i["text"]
                extra = hint(i, "now").replace("  ", " · ")
                body = f"{dot} {text}" + (f"   {col(DIM, extra)}" if extra else "")
            num = col(DIM, str(n + 1)) if len(on) > 1 or tty else ""
            out.append("  " + (col(PINK, "focus") if n == 0 else "     ") + f"   {num} {body}")
        return out
    def toggle(n):                                      # tick off / back on, saved straight away
        if not 0 <= n < len(ids): return
        items = load(); it = next((i for i in items if i["id"] == ids[n]), None)
        if not it: return
        undo = ids[n] in ticked
        items = tick(items, it, done=not undo)
        if undo and was[ids[n]] == "now": it["state"], it["now_at"] = "now", time.time()   # back into working
        save(items)
        ticked.symmetric_difference_update({ids[n]})
    total = (minutes or 0) * 60
    gone, last, paused = 0.0, time.time(), False
    out, fd = sys.stdout, sys.stdin.fileno()
    import re                                           # centre the brain over the to-dos, once (it never shifts)
    widest = max([dw(re.sub(r"\x1b\[[0-9;]*m", "", l)) for l in lines()] or [0])
    pad = " " * max(2, (widest + 2 - dw(LOGO[0])) // 2 - 3)   # a touch left of centre looks centred
    def brain_art(done=False):                          # the twinkling brain, with the time inside it
        tx = clock(max(0, total - gone)) if total else clock(gone)
        sec, frac = int(gone), gone - int(gone)
        frame = blend_frame((sec - 1) % 10, sec % 10, min(3, int(frac / 0.1) + 1)) if sec and not paused \
                else BRAIN_FRAMES[sec % 10]
        tcol = DIM if paused else (175 if done else WORK)
        art = []
        for line in logo_with(tx, base=frame, nudge=1):
            if tx in line:
                a, b = line.split(tx, 1); art.append(pad + col(PINK, a) + col(tcol, "\x1b[1m" + tx) + col(PINK, b))
            else: art.append(pad + col(PINK, line))
        return art
    def screen(status, done=False):                     # the whole block: brain, to-dos, the key line
        return brain_art(done) + [""] + lines() + ["", "  " + status]
    print()
    shown = screen("")
    out.write("\n".join(shown)); out.flush()
    def redraw(status, done=False):
        nonlocal shown
        new = screen(status, done)
        out.write(f"\r\x1b[{len(shown) - 1}A" + "\n".join(l + "\x1b[K" for l in new)); out.flush()
        shown = new
    old = termios.tcgetattr(fd) if tty else None
    if tty: ttymod.setcbreak(fd); out.write("\x1b[?25l")   # read single keys; hide the cursor
    result = None
    try:
        while True:
            now = time.time()
            if not paused: gone += now - last
            last = now
            if total and gone >= total: result = "done"; break
            keys = " ".join(str(n + 1) for n in range(len(on)))
            help_ = (f"{keys} tick off · " if on else "") + ("paused · s resume" if paused else "s pause") + " · q stop"
            redraw(col(DIM, help_))
            if tty and select.select([sys.stdin], [], [], 0.125)[0]:
                k = os.read(fd, 1).decode(errors="ignore")
                if k in ("q", "\x1b"): result = "stopped"; break
                if k == "s": paused = not paused
                elif k.isdigit() and k != "0": toggle(int(k) - 1)
                elif k in ("\n", "\r"):
                    first = next((n for n, i in enumerate(ids) if i not in ticked), None)
                    if first is not None: toggle(first)
            elif not tty: time.sleep(0.125)
    except KeyboardInterrupt:
        result = "stopped"
    finally:
        if tty: termios.tcsetattr(fd, termios.TCSADRAIN, old); out.write("\x1b[?25h")
    if result == "done":
        gone = total; redraw(col(PINK, "✓ ") + col(WORK, clock(total)) + " done.", done=True)
        out.write("\n\a"); out.flush()
        if sys.platform == "darwin":                  # a gentle Mac notification too
            import subprocess
            subprocess.run(["osascript", "-e", f'display notification "{minutes} minutes done" with title "brain"'],
                           capture_output=True)
    else:
        redraw(col(DIM, f"stopped at {clock(gone)}.")); out.write("\n")
    if ticked: out.write("  " + col(DONE, f"✓ {len(ticked)} ticked off.") + "\n")
    out.write("\n"); out.flush()


# ── plain output (the board) ─────────────────────────────────────────
def print_board(items):
    for kind, sec, x, depth in board(items):
        if kind == "h": print(f"\n{LABEL[sec]} {x}")
        else: print(f"  {'  ' * depth}{'✓' if sec == 'done' else '·'} {'!' * x['pri'] + ' ' if x['pri'] else ''}{x['text']}" + "".join("  " + b for b in (progress(items, x), hint(x, sec)) if b))
    print()


# ── TUI ───────────────────────────────────────────────────────────────
class Resized(Exception):
    """The window changed size while t was waiting for a key."""

class Canvas:
    """The screen, painted in gruvbox's own background, with plain text in its text colour.
    (curses' own bkgd() would do this, but macOS's old ncurses mixes it into every colour, turning
    everything sepia; so we paint the page ourselves and only colour text that has no colour of its own.)"""
    def __init__(self, scr, text): self.s, self.text = scr, text
    def __getattr__(self, name): return getattr(self.s, name)
    def _a(self, a): return a if a & curses.A_COLOR else a | self.text
    def addnstr(self, y, x, t, n, a=0): self.s.addnstr(y, x, t, n, self._a(a))
    def addstr(self, *args):
        if len(args) >= 3: y, x, t, *a = args; self.s.addstr(y, x, t, self._a(a[0] if a else 0))
        else: t, *a = args; self.s.addstr(t, self._a(a[0] if a else 0))
    def fill(self, y, x):
        h, w = self.s.getmaxyx()
        n = w - x - (1 if y == h - 1 else 0)               # the very last cell can't be written to directly
        if n > 0: self.s.addnstr(y, x, " " * n, n, self.text)
        if y == h - 1:
            try: self.s.insch(y, w - 1, " ", self.text)
            except curses.error: pass
    def erase(self):
        self.s.erase()
        for y in range(self.s.getmaxyx()[0]): self.fill(y, 0)
        self.s.move(0, 0)
    def clrtoeol(self):
        y, x = self.s.getyx(); self.fill(y, x); self.s.move(y, x)

class App:
    def __init__(self, scr):
        self.scr, self.items, self.mtime = scr, load(), mtime()
        self.cur, self.top, self.flt, self.msg = 0, 0, "", ""
        self.undo, self.redo = [], []                         # snapshots: back / forward
        self.focus, self.wk = False, None                  # wk: which week the look-back shows
        goals = load_goals()
        self.goals_ok = goals is not None                  # a damaged goals file is never written over
        self.goals, self.gview, self.gcur = goals or [], False, 0
        self.cpick = 0                                     # which of the calendar day's to-dos is picked
        self.fcur = 0                                      # which working to-do is picked in focus
        self.sw_on, self.sw_start, self.sw_acc = False, 0.0, 0.0   # focus stopwatch (s), kept while t is open
        self.sw_total, self.sw_entry, self.sw_rang = None, "", False   # a countdown: minutes typed, then s starts it
        self.from_goal = None                              # set while looking at one goal's to-dos (← goes back)
        try:                                               # last time's undo history, if nothing changed since
            with open(HISTORY) as f: hist = json.load(f)
            if hist.get("now") == json.dumps([self.items, self.goals]):
                self.undo, self.redo = hist["undo"], hist["redo"]
        except (FileNotFoundError, json.JSONDecodeError, KeyError): pass
        self.cal, self.day = False, date.today()
        self.waiting = False
        if hasattr(signal, "SIGWINCH"):                   # the window changed size: stop waiting, redraw
            def resized(*_):
                if self.waiting: raise Resized()           # only while waiting for a key, never mid-draw
            signal.signal(signal.SIGWINCH, resized)
        self.quote = QUOTE
        self.name = load_config().get("name", "")         # from t welcome
        _cursor(0)
        try:
            curses.use_default_colors()
            dim = 8 if curses.COLORS >= 16 else 7
            if curses.COLORS >= 256:
                # gruvbox dark, standard (its own 256-colour numbers), on its own background:
                # purple highlights and brand, orange working, red blocked / late, green done,
                # grey hints, aqua next (yellow priority is pair 20)
                pal = [175, 208, 167, 142, 245, 108, 175]
                bg, fg = 235, 223                                      # gruvbox bg0 #282828, fg #ebdbb2
            else:
                pal = [5, 4, 1, 2, dim, 6, 5]
                bg, fg = -1, -1                                        # few colours: the terminal's own
            for n, c in enumerate(pal, 1): curses.init_pair(n, c, bg)
            curses.init_pair(20, 214 if curses.COLORS >= 256 else 3, bg)   # yellow: ! priority
            # tags: gruvbox's faded colours, a step quieter than the ones above and never the same as one
            tints = [66, 72, 106, 172, 132, 166, 109] if curses.COLORS >= 256 else [dim]
            for n, c in enumerate(tints, 8): curses.init_pair(n, c, bg)
            curses.init_pair(30, fg, bg)
            if bg != -1: self.scr = Canvas(scr, curses.color_pair(30))   # paint gruvbox's page ourselves
            self.tints = [curses.color_pair(n) for n in range(8, 8 + len(tints))]
            self.C = {"accent": curses.color_pair(1), "now": curses.color_pair(2),
                      "blocked": curses.color_pair(3), "done": curses.color_pair(4),
                      "dim": curses.color_pair(5), "next": curses.color_pair(6),
                      "later": curses.color_pair(5), "pink": curses.color_pair(7), "pri": curses.color_pair(20)}
        except curses.error:                              # a terminal without colours: plain text, still works
            plain = {k: 0 for k in ("accent", "now", "blocked", "done", "next", "pink", "pri")}
            self.C = {**plain, "dim": curses.A_DIM, "later": curses.A_DIM}
            self.tints = [0]

    def refresh(self):
        """Rebuild the rows from the list, without saving anything."""
        self.rows = board(self.items, self.flt)

    def commit(self):
        """Save the list (and the undo history), then rebuild the rows."""
        save(self.items); self.mtime = mtime(); self.refresh()
        if GOALS_ON and self.goals_ok: save_goals(self.goals)
        write_json(HISTORY, {"now": json.dumps([self.items, self.goals]), "undo": self.undo, "redo": self.redo})

    def sync(self):
        """If the list changed on disk (t from the shell, another window), take that version first,
        so nothing anyone added is lost. Undo starts afresh from it."""
        if mtime() == self.mtime: return
        here = self.sel()
        try: self.items = load()
        except Damaged: return                             # leave it: the next save won't happen over it anyway
        self.mtime, self.undo, self.redo = mtime(), [], []
        self.refresh()
        if here: self.find(here["id"])
        self.msg = "the list changed in another window: showing that."

    def find(self, tid):
        """Put the cursor on the to-do with this id (it may be a fresh copy after undo or re-reading)."""
        for n, row in enumerate(self.rows):
            if row[0] == "i" and row[2]["id"] == tid: self.cur = n; return row[2]
        return None

    def snap(self):
        """Remember the board before a change. A new change forgets anything you could redo."""
        self.undo = (self.undo + [json.dumps([self.items, self.goals])])[-50:]; self.redo = []

    def step(self, back):
        """u steps back through changes, r steps forward again."""
        src, dst = (self.undo, self.redo) if back else (self.redo, self.undo)
        if not src: self.msg = "nothing to undo." if back else "nothing to redo."; return
        here = self.sel()
        dst.append(json.dumps([self.items, self.goals])); self.items, self.goals = json.loads(src.pop())
        self.commit(); self.move(0)
        if here: self.find(here["id"])
        self.msg = (f"undone. r to redo." if back else "redone.") + (f"  ({len(src)} more)" if src else "")

    def sel(self):
        r = self.rows[self.cur] if 0 <= self.cur < len(self.rows) else None
        return r[2] if r and r[0] == "i" else None

    def kattr(self, kind, text=""):
        C = self.C
        if kind == "tag": return self.tag_attr(text[1:])
        return {"title": C["pink"] | curses.A_BOLD, "day": C["accent"] | curses.A_BOLD, "late": C["blocked"],
                "dim": C["dim"], "done": C["done"]}.get(kind, C.get(kind, 0))

    def put_parts(self, y, x, parts, w, sep=""):
        for n, (text, kind) in enumerate(parts):
            if n and sep: self.scr.addnstr(y, x, sep, max(0, w - x - 1), self.C["dim"]); x += len(sep)
            if x >= w - 1: break
            self.scr.addnstr(y, x, text, max(0, w - x - 1), self.kattr(kind, text)); x += len(text)

    def prompt(self, label, init="", show=False):
        """One-line editor: arrows, Home/End, ^A ^E ^U ^K ^W, Tab completes @tags."""
        h, w = self.scr.getmaxyx(); buf, pos = init, len(init)
        if w < MIN_W or h < MIN_H: self.too_small(); return None
        tags = sorted({t for i in self.items for t in i["tags"]})
        _cursor(1)
        while True:
            self.fit(); h, w = self.scr.getmaxyx()
            room = w - len(label) - 5
            off = max(0, pos - room)
            self.scr.move(h - 2, 0); self.scr.clrtoeol()
            self.scr.addnstr(h - 2, 2, label, max(0, w - 3), self.C["accent"] | curses.A_BOLD)
            if 2 + dw(label) < w - 1: self.scr.addnstr(h - 2, 2 + dw(label), buf[off:off + room], max(0, w - 3 - dw(label)))
            self.scr.move(h - 1, 0); self.scr.clrtoeol()
            if show and buf.strip():                       # live: how it will be read
                self.put_parts(h - 1, 2, preview(buf), w, "  ")
            else:
                self.scr.addnstr(h - 1, 2, "enter save  esc cancel  tab complete @tag  ! @ ^fri *weekly", w - 3, self.C["dim"])
            self.scr.move(h - 2, min(w - 1, 2 + dw(label) + dw(buf[off:pos])))
            k = self.key()
            if k in ("\n", "\r", curses.KEY_ENTER): break
            if k == "\x1b": buf = None; break
            if k in ("\x7f", "\b", curses.KEY_BACKSPACE):
                if pos: buf, pos = buf[:pos - 1] + buf[pos:], pos - 1
            elif k == curses.KEY_DC: buf = buf[:pos] + buf[pos + 1:]
            elif k in (curses.KEY_LEFT, "\x02"): pos = max(0, pos - 1)
            elif k in (curses.KEY_RIGHT, "\x06"): pos = min(len(buf), pos + 1)
            elif k in (curses.KEY_HOME, "\x01"): pos = 0
            elif k in (curses.KEY_END, "\x05"): pos = len(buf)
            elif k == "\x15": buf, pos = buf[pos:], 0
            elif k == "\x0b": buf = buf[:pos]
            elif k == "\x17":
                cut = buf[:pos].rstrip(); cut = cut[:cut.rfind(" ") + 1] if " " in cut else ""
                buf, pos = cut + buf[pos:], len(cut)
            elif k == "MOVE_LEFT":                         # ⌥← a word back
                pos = len(buf[:pos].rstrip()) ; pos = buf.rfind(" ", 0, pos) + 1
            elif k == "MOVE_RIGHT":                        # ⌥→ a word on
                nxt = buf.find(" ", len(buf) - len(buf[pos:].lstrip()))
                pos = len(buf) if nxt < 0 else nxt
            elif k == "\t":
                word = buf[:pos].split(" ")[-1]
                if word.startswith("@"):
                    hit = [t for t in tags if t.startswith(word[1:])]
                    if hit:
                        add = hit[0][len(word) - 1:] + " "
                        buf, pos = buf[:pos] + add + buf[pos:], pos + len(add)
            elif isinstance(k, str) and len(k) == 1 and k.isprintable():
                buf, pos = buf[:pos] + k + buf[pos:], pos + 1
        _cursor(0)
        return buf

    ESC_SEQ = {"[A": curses.KEY_UP, "[B": curses.KEY_DOWN, "[C": curses.KEY_RIGHT, "[D": curses.KEY_LEFT,
               "OA": curses.KEY_UP, "OB": curses.KEY_DOWN, "OC": curses.KEY_RIGHT, "OD": curses.KEY_LEFT,
               "[H": curses.KEY_HOME, "[F": curses.KEY_END, "OH": curses.KEY_HOME, "OF": curses.KEY_END,
               "[Z": curses.KEY_BTAB, "[3~": curses.KEY_DC, "[5~": curses.KEY_PPAGE, "[6~": curses.KEY_NPAGE,
               "[1~": curses.KEY_HOME, "[4~": curses.KEY_END}
    # ⌥ + arrows: terminals send [1;3A (Ghostty, herdr, Terminal after t setup), [1;9A (iTerm2),
    # ESC + arrow, or ESC b / ESC f for ⌥← ⌥→ (Terminal.app, shells' word jumps)
    for _c, _k in (("A", "MOVE_UP"), ("B", "MOVE_DOWN"), ("D", "MOVE_LEFT"), ("C", "MOVE_RIGHT")):
        ESC_SEQ.update({f"[1;3{_c}": _k, f"[1;9{_c}": _k, f"\x1b[{_c}": _k, f"\x1bO{_c}": _k})
    ESC_SEQ.update({"b": "MOVE_LEFT", "f": "MOVE_RIGHT"})

    def key(self):
        """get_wch, but also understands raw arrow/page sequences terminals sometimes send undecoded."""
        self.waiting = True
        try: k = self.scr.get_wch()
        except Resized: return curses.KEY_RESIZE          # the window changed size
        except curses.error: return None                  # focus mode's once-a-second tick
        finally: self.waiting = False
        if isinstance(k, int):                            # curses decoded it: catch ⌥ + arrows
            moves = {b"kUP3": "MOVE_UP", b"kDN3": "MOVE_DOWN", b"kLFT3": "MOVE_LEFT", b"kRIT3": "MOVE_RIGHT"}
            return moves.get(curses.keyname(k), k)
        if k != "\x1b": return k
        self.scr.nodelay(True); seq = ""
        try:
            while len(seq) < 6:
                try: c = self.scr.get_wch()
                except curses.error: break
                if not isinstance(c, str): break
                seq += c
                if seq in self.ESC_SEQ: return self.ESC_SEQ[seq]
                if (seq[-1].isalpha() and seq not in ("\x1bO", "O")) or seq[-1] == "~": break
        finally:
            self.scr.nodelay(False)
        if seq:                                           # unknown sequence: swallow it rather than act on the letters
            return None
        return "\x1b"

    def move(self, d):
        """Step d item rows, skipping section headers."""
        idx = [n for n, r in enumerate(self.rows) if r[0] == "i"]
        if not idx: return
        here = min(range(len(idx)), key=lambda j: abs(idx[j] - self.cur))
        self.cur = idx[max(0, min(len(idx) - 1, here + d))]

    def shift(self, it, d):
        """Move a to-do up (-1) or down (+1) among its neighbours: same section, same nest. Done ones too.
        Your order is kept (it wins over the automatic order) until the to-do changes section."""
        if not it: return False
        sec = next(r[1] for r in board(self.items) if r[0] == "i" and r[2] is it)
        sibs = [r[2] for r in board(self.items) if r[0] == "i" and r[1] == sec   # the whole list, even mid-search
                and r[2].get("parent") == it.get("parent")]
        n = sibs.index(it)
        if not 0 <= n + d < len(sibs): return False
        sibs[n], sibs[n + d] = sibs[n + d], sibs[n]
        for j, x in enumerate(sibs): x["rank"], x["rank_in"] = j, place(x)
        return True

    def move_keys(self, it, k):
        """⌥↑ ⌥↓ on the board (and in focus): move the to-do one step."""
        if not it: return
        self.snap()
        if self.shift(it, -1 if k == "MOVE_UP" else 1): self.commit(); self.find(it["id"])
        else: self.undo.pop()                              # at the top or bottom: nothing changed

    def tag_attr(self, tag):
        return self.tints[zlib.crc32(tag.lower().encode()) % len(self.tints)]

    def put_hint(self, put, y, x, text, base):
        """Draw a hint line, giving each @tag its own tint."""
        for n, part in enumerate(text.split("  ")):
            if n: x += 2
            put(y, x, part, self.tag_attr(part[1:]) if part.startswith("@") and len(part) > 1 else base)
            x += dw(part)

    def jump(self, d):
        """Tab / Shift-Tab: first item of the next / previous section."""
        heads = [n for n, r in enumerate(self.rows) if r[0] == "h"]
        if not heads: return
        mine = max([h for h in heads if h < self.cur] or [heads[0]])
        j = heads.index(mine) + d
        self.cur = heads[j % len(heads)] + 1

    def set_state(self, it, st):
        if st == "now" and it["state"] != "now" and sum(i["state"] == "now" for i in self.items) >= NOW_CAP:
            self.msg = f"{NOW_CAP} is plenty. finish or drop one first."; return
        self.snap()
        was_done, was_now = it["state"] == "done", it["state"] == "now"
        new = st if it["state"] != st else "open"
        if new == "done":                                 # ticked off: the shared way (nest, repeats)
            self.items = tick(self.items, it)
            if it.get("next_id"):
                nxt = next(i for i in self.items if i["id"] == it["next_id"]); self.msg = f"↻ next one {short_date(nxt['due'])}."
        elif was_done:                                    # back on: the shared way (takes back its repeat)
            self.items = tick(self.items, it, done=False); it["state"] = new
        else:
            it["state"] = new
            if new == "now" and not was_now: it["now_at"] = time.time()   # the focus timer starts
            elif new != "now": it.pop("now_at", None)
        self.commit(); self.find(it["id"])

    def too_small(self, taller=False):
        """Instead of a cramped (or crashing) page, a calm note until the window is big enough."""
        s = self.scr; h, w = s.getmaxyx(); s.erase()
        msg = "make the window a bit taller" if taller else "make the window a bit bigger"
        try: s.addnstr(h // 2, max(0, (w - len(msg)) // 2), msg, max(0, w - 1), self.C["dim"])
        except curses.error: pass
        s.refresh()

    def fit(self):
        """Match curses to the window's real size (old ncurses can miss a resize and stay small)."""
        try: size = os.get_terminal_size(sys.__stdout__.fileno())
        except (OSError, ValueError): return False
        h, w = size.lines, size.columns
        if h and w and (h, w) != self.scr.getmaxyx():
            curses.resizeterm(h, w); self.scr.clear(); return True
        return False

    def draw(self):
        self.fit()
        h, w = self.scr.getmaxyx()
        if w < MIN_W or h < MIN_H or (self.cal and h < CAL_H): return self.too_small(w >= MIN_W)
        try: self.paint()
        except curses.error: self.too_small()            # anything that still doesn't fit: never crash

    def paint(self):
        s, C = self.scr, self.C; s.erase()
        h, w = s.getmaxyx()
        put = lambda y, x, t, a=0: s.addnstr(y, x, t, max(0, w - x - 1), a) if 0 <= y < h else None
        counts = {k: sum(r[0] == "h" and r[1] == k and r[2] for r in board(self.items)) for k in ORDER}
        put(0, 2, "▍brain", C["pink"] | curses.A_BOLD)
        x = 10
        for k in ("now", "next", "blocked", "later"):
            if counts.get(k):
                put(0, x, "●", C[k]); put(0, x + 2, f"{counts[k]} {LABEL[k]}", C["dim"]); x += len(LABEL[k]) + 6
        if self.flt: put(0, x + 1, f"/{self.flt}", C["accent"])

        if self.cal: return self.draw_cal(put, h, w)
        if self.wk is not None: return self.draw_week(h, w)
        if self.gview: return self.draw_goals(h, w)

        if self.focus: return self.draw_focus(put, h, w)

        view = h - 4
        self.cur = max(0, min(self.cur, len(self.rows) - 1))
        if self.cur < self.top: self.top = self.cur
        if self.cur >= self.top + view: self.top = self.cur - view + 1
        y = 2
        for n, (kind, sec, x, depth) in enumerate(self.rows[self.top:self.top + view], self.top):
            if kind == "h":
                put(y, 2, LABEL[sec], C[sec] | curses.A_BOLD); put(y, 3 + len(LABEL[sec]), str(x), C["dim"])
            else:
                on = n == self.cur
                mark = {"done": "✓", "now": "●", "blocked": "◌"}.get(sec, "·")
                put(y, 2, "▍" if on else " ", C["accent"])
                ind = 4 + 3 * depth
                if depth: put(y, ind - 2, "└", C["dim"])
                put(y, ind, mark, C[sec])
                body = ("!" * x["pri"] + " " if x["pri"] else "") + x["text"]
                hn = "  ".join(b for b in (progress(self.items, x), hint(x, sec)) if b)
                if hn and ind + 2 + 12 + dw(hn) + 4 < w: room = w - dw(hn) - 4 - (ind + 2)
                else: hn, room = "", w - 1 - (ind + 2)        # too narrow: the to-do's words come first
                attr = C["dim"] if sec in ("done", "later") else 0
                if x["pri"] and sec != "done": attr = C["pri"]  # ! to-dos in amber
                put(y, ind + 2, clip(body, room), attr | (curses.A_BOLD if on else 0))
                if x["pri"] and sec != "done":
                    put(y, ind + 2, "!" * x["pri"], C["pri"] | curses.A_BOLD)
                if hn:
                    late = days_left(x) is not None and days_left(x) < 0 and sec != "done"
                    self.put_hint(put, y, w - dw(hn) - 2, hn, C["blocked"] if late else C["dim"])
            y += 1
        if not self.rows and self.flt:
            for n, line in enumerate((f"nothing matches /{self.flt}.", "esc clears the search.")):
                put(h // 2 - 1 + n, max(2, (w - len(line)) // 2), line, C["dim"])
        elif not self.rows:
            block = len(LOGO) + 3 + 4 + (1 if self.name else 0)   # brain, label, hello, the hints and the quote
            y = self.logo(max(2, (h - 2 - block) // 2), "brain")
            if self.name:                                  # a hello, if t welcome learnt their name
                hi = f"hi {self.name.lower()}."; put(y, max(2, (w - len(hi)) // 2), hi, C["pink"]); y += 1
            for line in ("empty. press a to add, or enjoy it.", "? for all the keys"):
                put(y, max(2, (w - len(line)) // 2), line, C["dim"]); y += 1
            put(y + 1, max(2, (w - len(self.quote)) // 2), self.quote, C["dim"] | ITALIC)
        foot = self.msg or ("← goals  a add to it  ⏎ done  → working  e edit  ? all keys" if self.from_goal
                            else "a add  ⏎ done  → working  e edit  / find  f focus  c cal  w week" + ("  g goals" if GOALS_ON else "") + "  ? keys")
        put(h - 1, 2, foot if self.msg else bar(foot, w), C["accent"] if self.msg else C["dim"])
        s.refresh()

    def focus_list(self):
        """What focus shows: the working to-dos in their order, or (if none) the top of next."""
        rows = [r[2] for r in board(self.items) if r[0] == "i"]
        nows = [i for i in rows if i["state"] == "now"]
        return nows or [i for i in rows if section(i) == "next"][:1]

    def draw_focus(self, put, h, w):
        """Just what you're working on. The pink bar marks the selected one; keys act on it. s: stopwatch."""
        C, s = self.C, self.scr
        nows = self.focus_list()
        self.fcur = max(0, min(getattr(self, "fcur", 0), len(nows) - 1))
        body = max(1, len(nows)) * 3 - 1                  # rows the to-dos take
        y = min(max(h // 2 - 4, len(LOGO) + 4), max(2, h - 2 - body))   # a little above the middle, brain still fits
        top = y - len(LOGO) - 2                            # the brain right above it
        t = self.watch()
        if self.sw_entry:                                  # minutes being typed: shown, grey, until s starts them
            tx = clock(int(self.sw_entry) * 60); attr = C["dim"] | curses.A_BOLD
            if top < 2 or self.logo(top, art=logo_with(tx, base=BRAIN_FRAMES[0], nudge=1), word=tx, word_attr=attr) == top:
                if y - 2 >= 2: put(y - 2, max(2, (w - len(tx)) // 2), tx, attr)
        elif t is not None:                                # the timer, inside the brain
            done = False
            if self.sw_total:                              # a countdown: show what's left, stop at zero
                if t >= self.sw_total:
                    t, done, self.sw_on, self.sw_acc = self.sw_total, True, False, self.sw_total
                    if not self.sw_rang:
                        self.sw_rang = True
                        try: curses.beep()
                        except curses.error: pass
                tx = clock(self.sw_total - t)
            else: tx = clock(t)
            attr = (C["blocked"] if done else C["now"] if self.sw_on else C["dim"]) | curses.A_BOLD
            sec, frac = int(t), t - int(t)                 # each second's new frame blends in over ~0.3s
            frame = blend_frame((sec - 1) % 10, sec % 10, min(3, int(frac / 0.1) + 1)) if self.sw_on and sec \
                    else BRAIN_FRAMES[sec % 10]
            if top < 2 or self.logo(top, art=logo_with(tx, base=frame, nudge=1), word=tx, word_attr=attr) == top:
                if y - 2 >= 2: put(y - 2, max(2, (w - len(tx)) // 2), tx, attr)   # no room for the brain: just the time
        elif top >= 2: self.logo(top)
        mid = lambda t: max(2, (w - dw(t)) // 2)
        if not nows:
            idle = f"nothing on, {self.name.lower()}. good." if self.name else "nothing on. good."
            put(y, mid(idle), idle, C["dim"])
        for n, i in enumerate(nows):
            line = "● " + i["text"]; x = mid(line)
            if n == self.fcur: put(y, x - 2, "▍", C["accent"])
            put(y, x, "● ", C["now"] if i["state"] == "now" else C["next"]); put(y, x + 2, i["text"], curses.A_BOLD)
            hn = hint(i, "now")
            if hn: self.put_hint(put, y + 1, mid(hn), hn, C["dim"])
            y += 3
        foot = ("s start the countdown  ⌫ fix  esc cancel" if self.sw_entry
                else "⏎ done  ⌥↑↓ order  s timer  mins+s countdown  t home  c cal  w week  ? keys")
        put(h - 1, 2, self.msg or bar(foot, w), C["accent"] if self.msg else C["dim"])
        s.refresh()

    def draw_cal(self, put, h, w):
        """Month grid. Days with to-dos get a dot; the selected day's to-dos are listed underneath."""
        C, d, today = self.C, self.day, date.today()
        due = {}
        month_end = date(d.year, d.month, calendar.monthrange(d.year, d.month)[1])
        for i in self.items:
            if i.get("due") and i["state"] != "done":
                due.setdefault(i["due"], []).append(i)
                for r in repeat_dates(i, month_end):           # its later repeats this month, from today on
                    if r >= today: due.setdefault(r.isoformat(), []).append(i)
            elif i["state"] == "done" and i.get("done_at"):   # ticked off: on the day it was done
                due.setdefault(date.fromtimestamp(i["done_at"]).isoformat(), []).append(i)
        cw = 5                                              # cell width
        gw = cw * 7; left = max(2, (w - gw) // 2)
        title = f"{calendar.month_name[d.month].lower()} {d.year}"
        weeks = len(calendar.Calendar().monthdatescalendar(d.year, d.month))
        block = 3 + weeks + 2 + min(6, max(1, len(self.day_todos(d))))   # title, days, weeks, the day's list
        y = max(2, min(h // 4, h - 2 - block))             # starts a quarter of the way down the page
        put(y, left + (gw - len(title)) // 2, title, C["pink"] | curses.A_BOLD); y += 2
        for n, wd in enumerate(["mo", "tu", "we", "th", "fr", "sa", "su"]):
            put(y, left + n * cw + 1, wd, C["dim"])
        y += 1
        for week in calendar.Calendar().monthdatescalendar(d.year, d.month):
            for n, day in enumerate(week):
                x = left + n * cw
                if day.month != d.month: put(y, x + 1, f"{day.day:>2}", C["dim"] | curses.A_DIM); continue
                items = due.get(day.isoformat(), [])
                attr = C["pink"] | curses.A_BOLD if day == today else (C["dim"] if n >= 5 else 0)
                if day == d: attr = curses.A_REVERSE | (C["pink"] if day == today else 0)
                put(y, x + 1, f"{day.day:>2}", attr)
                if items:
                    open_ = [i for i in items if i["state"] != "done"]
                    late = day < today and any(i["due"] == day.isoformat() for i in open_)
                    hot = any(i["pri"] for i in open_)
                    colour = C["done"] if not open_ else C["blocked"] if late else C["pri"] if hot else C["next"]
                    put(y, x + 3, "•", colour)
            y += 1
        # the selected day
        y += 1
        label = "today" if d == today else "tomorrow" if d == today + timedelta(1) else f"{DAYS[d.weekday()]} {dmy(d.isoformat())}"
        put(y, left, label, C["accent"] | curses.A_BOLD); y += 1
        todo = self.day_todos(d)
        self.cpick = max(0, min(self.cpick, len(todo) - 1))
        if not todo: put(y, left, "nothing on this day.", C["dim"])
        for n, i in enumerate(todo[:max(1, h - y - 3)]):
            hot = i["pri"] > 0
            if n == self.cpick and len(todo) > 1: put(y, left - 2, "▍", C["accent"])
            ahead = i.get("ghost")                          # a later repeat, not the real one yet
            done = i["state"] == "done"
            late = not ahead and not done and i.get("due") and i["due"] < today.isoformat()
            mark, mark_c = (("↻", C["dim"]) if ahead else ("✓", C["done"]) if done
                            else ("·", C["blocked"]) if late else ("·", C["next"]))
            put(y, left, mark, mark_c)
            put(y, left + 2, ("!" * i["pri"] + " " if hot and not done else "") + i["text"],
                (C["dim"] if ahead or done else C["pri"] if hot else 0) | (curses.A_BOLD if n == self.cpick else 0)); y += 1
        foot = "←→↑↓ day  tab pick  ⏎ done  ⌥←→↑↓ move  [ ] month  t home  f focus  w week  ? keys"
        put(h - 1, 2, self.msg or bar(foot, w), C["accent"] if self.msg else C["dim"])
        self.scr.refresh()

    def draw_week(self, h, w):
        """The look-back: what got done, day by day."""
        lines = week_lines(self.items, self.wk, self.goals if GOALS_ON else ())
        for y, row in enumerate(lines[:h - 4], 2):
            self.put_parts(y, 4, row, w)
        if len(lines) > h - 4: self.scr.addnstr(h - 2, 4, f"… {len(lines) - (h - 4)} more lines", w - 5, self.C["dim"])
        self.scr.addnstr(h - 1, 2, self.msg or bar("← older  → newer  t home  f focus  c cal  ? keys", w), w - 3, self.C["accent"] if self.msg else self.C["dim"])
        self.scr.refresh()

    def goal_order(self):
        """Goals as shown: the ones you're working towards (your order), then the achieved ones (oldest first)."""
        active = [g for g in self.goals if not g.get("done_at")]
        return active + sorted((g for g in self.goals if g.get("done_at")), key=lambda g: g["done_at"])

    def draw_goals(self, h, w):
        """Each goal, its tag, how it's moving, and the next few to-dos for it; achieved ones underneath."""
        s, C = self.scr, self.C
        put = lambda y, x, t, a=0: s.addnstr(y, x, t, max(0, w - x - 1), a) if 2 <= y < h - 1 else None
        if not self.goals:
            for n, line in enumerate(("no goals yet.", "", "a  add one, with a tag:  run a marathon @marathon",
                                      "   every to-do tagged @marathon then counts towards it.")):
                put(4 + n, 4, line, C["dim"])
            put(h - 1, 2, self.msg or "a add goal  u undo  t home", C["accent"] if self.msg else C["dim"]); s.refresh(); return
        order = self.goal_order()
        self.gcur = max(0, min(self.gcur, len(order) - 1))
        rows, n_done = [], sum(1 for g in order if g.get("done_at"))   # (index in order, kind, data)
        for n, g in enumerate(order):
            opened, done, last = goal_stats(self.items, g)
            if g.get("done_at"):
                if n == len(order) - n_done: rows.append((None, "head", n_done))
                rows.append((n, "won", (g, opened, done)))
                continue
            rows.append((n, "goal", (g, opened, done, last)))
            for i in opened[:3]: rows.append((n, "todo", i))
            rows.append((n, "gap", None))
        view = h - 4
        first = next(k for k, r in enumerate(rows) if r[0] == self.gcur)
        last_row = max(k for k, r in enumerate(rows) if r[0] == self.gcur)
        top = getattr(self, "gtop", 0)
        if first < top: top = first
        if last_row >= top + view: top = min(first, last_row - view + 1)
        self.gtop = top
        y = 2
        def right(y, g, info, minx):
            tag = "@" + g["tag"]; x = max(minx, w - len(info) - len(tag) - 5)
            put(y, x, tag, self.tag_attr(g["tag"])); put(y, x + len(tag) + 2, info, C["dim"])
        for n, kind, data in rows[top:top + view]:
            on = n == self.gcur
            if kind == "head":
                put(y, 2, "achieved", C["done"] | curses.A_BOLD); put(y, 11, str(data), C["dim"])
            elif kind == "won":
                g, opened, done = data
                put(y, 2, "▍" if on else " ", C["accent"]); put(y, 4, "✓", C["done"])
                put(y, 6, g["name"], C["dim"] | (curses.A_BOLD if on else 0))
                info = f"achieved {dmy(date.fromtimestamp(g['done_at']).isoformat())} · {done} to-do{'s' * (done != 1)}"
                right(y, g, info + (f" · {len(opened)} still open" if opened else ""), 8 + len(g["name"]))
            elif kind == "goal":
                g, opened, done, last = data
                sec = goal_section(opened)                 # same colours as the board's sections
                mark, attr = ("●", C[sec]) if sec else ("○", C["dim"])
                put(y, 2, "▍" if on else " ", C["accent"]); put(y, 4, mark, attr)
                put(y, 6, g["name"], curses.A_BOLD if on else 0)
                info = f"{len(opened)} open · {done} done" + (f" · last {last}d ago" if last is not None else "")
                right(y, g, info if opened or done else "nothing on it yet", 8 + len(g["name"]))
            elif kind == "todo":
                put(y, 8, "· ", C["next"]); put(y, 10, data["text"], C["dim"])
                hn = hint(data, section(data)).replace("@" + order[n]["tag"], "").strip()
                if hn and 12 + len(data["text"]) + len(hn) < w: put(y, w - len(hn) - 3, hn, C["dim"])
            y += 1
        foot = "a add goal  A add a to-do  ⏎ achieved  → its to-dos  e edit  ⌫ drop  t home"
        s.addnstr(h - 1, 2, self.msg or foot, w - 3, C["accent"] if self.msg else C["dim"])
        s.refresh()

    def goal_keys(self, k):
        """The board's keys, on goals: a adds one, A a to-do inside it, ⏎ achieved, e edits, ⌫ drops (u undoes)."""
        order = self.goal_order()
        g = order[self.gcur] if order and self.gcur < len(order) else None
        last, page = len(order) - 1, max(1, self.scr.getmaxyx()[0] // 4)
        follow = lambda: setattr(self, "gcur", self.goal_order().index(g))   # keep the cursor on this goal
        if k in ("j", curses.KEY_DOWN, "\x0e"): self.gcur = min(last, self.gcur + 1)
        elif k in ("k", curses.KEY_UP, "\x10"): self.gcur = max(0, self.gcur - 1)
        elif k in (curses.KEY_NPAGE, "\x04"): self.gcur = min(last, self.gcur + page)
        elif k in (curses.KEY_PPAGE, "\x15"): self.gcur = max(0, self.gcur - page)
        elif k == curses.KEY_HOME: self.gcur = 0
        elif k == curses.KEY_END: self.gcur = max(0, last)
        elif k in ("u", "r", "\x12"):                      # undo / redo, cursor stays on the same goal
            gid = g["id"] if g else None; self.step(k == "u")
            ids = [x["id"] for x in self.goal_order()]
            if gid in ids: self.gcur = ids.index(gid)
        elif k in ("a", "o"):
            t = self.prompt("add goal  ", "")
            if t and t.strip():
                ng = parse_goal(t); ng["id"], ng["created"] = uuid.uuid4().hex[:8], time.time()
                self.snap(); self.goals.append(ng); self.commit(); g = ng; follow()
                self.msg = f"to-dos tagged @{ng['tag']} now count towards it."
        elif not g: return
        elif k in ("MOVE_UP", "MOVE_DOWN"):                # reorder the goals you're working towards
            j = self.gcur + (-1 if k == "MOVE_UP" else 1)
            if 0 <= j <= last and not g.get("done_at") and not order[j].get("done_at"):
                a, b = self.goals.index(g), self.goals.index(order[j])
                self.snap(); self.goals[a], self.goals[b] = self.goals[b], self.goals[a]
                self.commit(); follow()
        elif k in ("A", "O"):
            t = self.prompt(f"add inside “{g['name'][:30]}”  ", f"@{g['tag']} ", show=True)
            if t and t.strip():
                new = parse(t)
                if g["tag"] not in new["tags"]: new["tags"].append(g["tag"])
                self.snap(); self.items.append(new); self.commit()
        elif k == "e":
            t = self.prompt("edit  ", f"{g['name']} @{g['tag']}")
            if t and t.strip(): self.snap(); g.update(parse_goal(t)); self.commit()
        elif k in ("x", "d", "\x7f", "\b", curses.KEY_BACKSPACE, curses.KEY_DC):
            self.snap(); self.goals.remove(g); self.commit()
            self.msg = "dropped (its to-dos stay). u to undo."
        elif k in ("\n", "\r", curses.KEY_ENTER, " "):    # achieved (again: back to working on it)
            self.snap()
            if g.get("done_at"):
                g.pop("done_at"); self.msg = "back to working on it."
            else:
                g["done_at"] = time.time(); still = len(goal_stats(self.items, g)[0])
                self.msg = "✓ achieved." + (f" {still} to-do{'s' * (still != 1)} still open for it." if still else "") + " u to undo."
            self.commit(); follow()
        elif k in ("l", curses.KEY_RIGHT):                 # into it: the board, just its open to-dos
            if not goal_stats(self.items, g)[0]:
                self.msg = f"nothing open for @{g['tag']}. A to add one."; return
            self.gview = False; self.flt = "@" + g["tag"]; self.from_goal = g["id"]
            self.commit(); self.cur = 0; self.move(0)

    # ── t welcome ─────────────────────────────────────────────────────
    def welcome(self, demo_terminal=False):
        """The intro: the brain draws itself in, what brain is in three lines, a couple of questions.
        Any key skips an animation; esc leaves."""
        s, C = self.scr, self.C
        _cursor(0)
        h, w = s.getmaxyx()
        if w < MIN_W or h < 22: self.too_small(); s.get_wch(); return
        W = max(len(l) for l in LOGO); left, top = (w - W) // 2, max(1, h // 2 - 10)
        mid = lambda t: max(2, (w - dw(t)) // 2)
        def paint(lines, attr=None):
            for k, line in enumerate(lines):
                for c, run in dot_runs(line):
                    if left + c < w - 1: s.addnstr(top + k, left + c, run, w - left - c - 1, attr or C["pink"])
        def wait(sec):
            """Pause, unless a key is pressed (then: skip). Returns the key, or None."""
            s.timeout(int(sec * 1000))
            try: k = s.get_wch()
            except curses.error: k = None
            s.timeout(-1)
            return k
        if not os.path.exists(CONFIG): save_config({})    # seen once: plain t opens the board from now on
        skip = False
        # 1. the brain draws itself in, dot by dot, sweeping left to right
        dots = [(c * 2 + dx, r * 4 + dy, bit) for r, line in enumerate(LOGO) for c, ch in enumerate(line)
                for (dx, dy), bit in BRAILLE_BITS.items() if 0x2800 <= ord(ch) <= 0x28FF and (ord(ch) - 0x2800) & bit]
        rng = random.Random(7); dots.sort(key=lambda d: d[0] + rng.random() * 9)
        s.erase()
        for step in range(1, 31):
            if skip: break
            cells = [[0] * W for _ in LOGO]
            for x, y, bit in dots[:len(dots) * step // 30]: cells[y // 4][x // 2] |= bit
            paint(["".join(chr(0x2800 + c) for c in row) for row in cells]); s.refresh()
            if wait(0.035) is not None: skip = True
        paint(LOGO); s.refresh()
        # the twinkle, straight after: each change blends in over three small steps, so the dots drift
        cur = [list(l.ljust(W, "\u2800")) for l in LOGO]
        for f in (3, 6, 1, 8, 4, 2, 0):
            if skip: break
            goal = [l.ljust(W, "\u2800") for l in BRAIN_FRAMES[f]]
            diff = [(r, c) for r in range(len(LOGO)) for c in range(W) if cur[r][c] != goal[r][c]]
            rng.shuffle(diff)
            for part in range(3):
                for r, c in diff[part::3]: cur[r][c] = goal[r][c]
                paint(["".join(row) for row in cur]); s.refresh()
                if wait(0.09) is not None: skip = True; break
        paint(LOGO)
        for n in range(1, 6):                              # then "brain" types in under it
            s.addnstr(top + len(LOGO) + 1, (w - 5) // 2, "brain"[:n], 5, C["pink"] | curses.A_BOLD); s.refresh()
            if not skip and wait(0.06) is not None: skip = True
        # 2. what brain is, typed out
        y = top + len(LOGO) + 4
        lines = [("a calm to-do list for your terminal.", 0),
                 ("see it. say it. sorted.", C["dim"])]
        for k, (line, attr) in enumerate(lines):
            for n in range(1, len(line) + 1):
                if skip: n = len(line)
                s.addnstr(y + k, mid(line), line[:n], w - 3, attr); s.refresh()
                if skip: break
                if wait(0.035) is not None: skip = True        # a relaxed typing pace
            if not skip and wait(0.35) is not None: skip = True   # a breath between lines
        s.addnstr(h - 2, mid("press any key"), "press any key", w - 3, C["dim"]); s.refresh()
        if wait(600) == "\x1b": return
        # 3. a couple of questions
        cfg = {}
        try:
            with open(CONFIG) as f: cfg = json.load(f)
        except (FileNotFoundError, json.JSONDecodeError): pass
        def ask(question, hint, note=None, live=False, longest=30):
            """A question with a › input. `note`: a tip under it; `live`: once typing, show how it's read."""
            for yy in range(y, h): s.move(yy, 0); s.clrtoeol()
            s.addnstr(y, mid(question), question, w - 3, curses.A_BOLD)
            s.addnstr(h - 2, mid(hint), hint, w - 3, C["dim"])
            buf = ""; _cursor(1)
            while True:
                for yy in (y + 2, y + 4, y + 5): s.move(yy, 0); s.clrtoeol()
                if live and buf.strip():                   # how it will be read: the shortcuts, as you type
                    parts = preview(buf); line = "  ".join(t for t, _ in parts); px = mid(line)
                    for t, kd in parts:
                        s.addnstr(y + 4, px, t, max(0, w - px - 1), self.kattr(kd, t)); px += dw(t) + 2
                elif note:
                    for n, line in enumerate(note if isinstance(note, tuple) else (note,)):
                        s.addnstr(y + 4 + n, mid(line), line, w - 3, C["dim"])
                x = (w - max(12, dw(buf) + 2)) // 2
                s.addnstr(y + 2, x, "› " + buf, w - x - 1, C["pink"]); s.move(y + 2, min(w - 1, x + 2 + dw(buf))); s.refresh()
                k = self.key()
                if k in ("\n", "\r", curses.KEY_ENTER): break
                if k == "\x1b": buf = None; break
                if k in ("\x7f", "\b", curses.KEY_BACKSPACE): buf = buf[:-1]
                elif isinstance(k, str) and len(k) == 1 and k.isprintable() and len(buf) < longest: buf += k
            _cursor(0); return buf
        name = ask("what should I call you?", "type a name and press ⏎  ·  ⏎ to skip  ·  esc to leave")
        if name is None: return
        if name.strip(): cfg["name"] = self.name = name.strip()
        save_config(cfg)
        first = ask(f"what's the first thing on your to-do list, {cfg['name']}?" if cfg.get("name")
                    else "what's the first thing on your to-do list?", "e.g.  call mum ^fri @family   ·   ⏎ to skip  ·  esc to leave",
                    note=("say when with ^   ^today  ^tom  ^fri  ^3d  ^5/12",
                          "tag it with @     @work  @home  @family"), live=True, longest=60)
        if first is None: return
        added = None
        if first.strip():                                  # their first to-do, so the board isn't empty
            self.sync(); added = parse(first); self.snap(); self.items.append(added); self.commit()
        if demo_terminal or terminal_needs_setup():        # only in Terminal.app, and only if it's needed
            for yy in range(y, h): s.move(yy, 0); s.clrtoeol()
            page = [("one quick setting for Terminal", curses.A_BOLD), ("", 0),
                    ("in brain you move to-dos up and down with  ⌥ ↑  and  ⌥ ↓", 0),
                    ("(hold option and press the up or down arrow).", C["dim"]), ("", 0),
                    ("Terminal doesn't pass those keys on to apps yet.", C["dim"]),
                    ("brain can switch them on for you.", C["dim"]), ("", 0),
                    ("switch them on?", C["pink"] | curses.A_BOLD)]
            for k, (line, attr) in enumerate(page): s.addnstr(y - 2 + k, mid(line), line, w - 3, attr)
            choice = "y  yes, switch them on        n  not now"; x = mid(choice)
            for part, attr in (("y", C["pink"] | curses.A_BOLD), ("  yes, switch them on        ", 0),
                               ("n", C["pink"] | curses.A_BOLD), ("  not now", 0)):
                s.addnstr(y - 2 + len(page) + 1, x, part, w - x - 1, attr); x += len(part)
            hint = "it adds two keys to Terminal's settings. nothing else changes."
            s.addnstr(h - 2, mid(hint), hint, w - 3, C["dim"]); s.refresh()
            while True:
                k = self.key()
                if k in ("y", "Y", "n", "N", "\x1b"): break
            if k == "\x1b": return
            if k in ("y", "Y"):
                if not demo_terminal:
                    try: setup_terminal(quiet=True)
                    except Exception: pass
                cfg["terminal_restart_since"] = time.time()
                if not demo_terminal or os.environ.get("BRAIN_DEMO"): save_config(cfg)   # the Terminal demo: its own folder
                self.restart_page(demo=demo_terminal)
                return
        save_config(cfg)
        # 4. off you go
        for yy in range(y, h): s.move(yy, 0); s.clrtoeol()
        hello = f"nice to meet you, {cfg['name']}." if cfg.get("name") else "all set."
        s.addnstr(y, mid(hello), hello, w - 3, curses.A_BOLD)
        if added:                                          # how their first to-do was read: the shortcuts, by example
            parts = [("added  ", "dim"), (added["text"], "")] + [(f"   {t}", kd) for t, kd in preview(first)]
            line = "".join(t for t, _ in parts); x = mid(line)
            for t, kd in parts:
                s.addnstr(y + 1, x, t, max(0, w - x - 1), self.kattr(kd, t.strip())); x += dw(t)

        tips = [("a", "add a to-do"), ("⏎", "done"), ("→", "work on it"), ("?", "all the keys")]
        line = "    ".join(f"{k}  {d}" for k, d in tips); x = mid(line)
        for k, d in tips:
            s.addnstr(y + 3, x, k, w - x - 1, C["pink"] | curses.A_BOLD); x += len(k) + 2
            s.addnstr(y + 3, x, d, w - x - 1, C["dim"]); x += len(d) + 4
        s.addnstr(h - 2, mid("press any key to start"), "press any key to start", w - 3, C["dim"]); s.refresh()
        if wait(600) == "\x1b": return
        self.run()

    def restart_page(self, demo=False):
        """Terminal's new keys only work after it restarts. This page stays until it has (only q leaves)."""
        s, C = self.scr, self.C
        while True:
            s.erase(); h, w = s.getmaxyx()
            mid = lambda t: max(2, (w - dw(t)) // 2)
            top = max(1, h // 2 - 9)
            self.logo(top)
            y = top + len(LOGO) + 2
            for k, (line, attr) in enumerate([("one last step: restart Terminal", curses.A_BOLD),
                                              ("the new keys only work once Terminal has started again.", C["dim"])]):
                s.addnstr(y + k, mid(line), line, w - 3, attr)
            steps = [("1", "press ⌘Q to quit Terminal"), ("2", "open Terminal again"), ("3", "type  t")]
            x = mid("1   press ⌘Q to quit Terminal")
            for k, (n, text) in enumerate(steps):
                s.addnstr(y + 3 + k, x, n, w - x - 1, C["pink"] | curses.A_BOLD)
                s.addnstr(y + 3 + k, x + 4, text, w - x - 5, 0)
            foot = "demo  ·  esc to leave" if demo else "brain will be right here after."
            s.addnstr(h - 2, mid(foot), foot, w - 3, C["dim"]); s.refresh()
            k = self.key()                                 # nothing moves on from here: only quitting does
            if k == "q" or (demo and k == "\x1b"): return

    def back_to_goals(self):
        """From one goal's to-dos back to the goals page, cursor on that goal."""
        gid, self.from_goal = self.from_goal, None
        self.flt = ""; self.commit(); self.gview = True
        ids = [g["id"] for g in self.goal_order()]
        if gid in ids: self.gcur = ids.index(gid)

    def day_todos(self, d):
        """The open to-dos due on day d, most pressing first (the list under the calendar), then any
        repeating to-do whose later repeat falls that day (marked "ghost": shown, not movable), then
        what was ticked off that day."""
        real = sorted((i for i in self.items if i.get("due") == d.isoformat() and i["state"] != "done"),
                      key=lambda i: (-i["pri"], i["created"]))
        ahead = [{**i, "ghost": True} for i in self.items   # (a missed one is just late, on its own date)
                 if d >= date.today() and i["state"] != "done" and d in repeat_dates(i, d)]
        done = [i for i in self.items if i["state"] == "done" and i.get("done_at")
                and date.fromtimestamp(i["done_at"]) == d]       # ticked off that day
        return (real + sorted(ahead, key=lambda i: (-i["pri"], i["created"]))
                + sorted(done, key=lambda i: i["done_at"]))

    def logo(self, top, label=None, art=LOGO, word="brain", word_attr=None):
        """Draw the brain centred at row `top`; returns the row below it, or `top` if it doesn't fit."""
        h, w = self.scr.getmaxyx(); aw = max(len(l) for l in art)
        if top + len(art) >= h - 2 or aw + 4 >= w: return top
        left = (w - aw) // 2
        for k, line in enumerate(art):
            for c, run in dot_runs(line):                 # each run of dots at its own column
                if left + c < w - 1: self.scr.addnstr(top + k, left + c, run, w - left - c - 1, self.C["pink"])
            if word in line:                              # the word (or the time) inside it, a touch stronger
                self.scr.addstr(top + k, left + line.index(word), word,
                                word_attr if word_attr is not None else self.C["pink"] | curses.A_BOLD)
        if label: self.scr.addnstr(top + len(LOGO) + 1, max(0, (w - len(label)) // 2), label, w - 1, self.C["pink"] | curses.A_BOLD)
        return top + len(LOGO) + (3 if label else 1)

    def help(self):
        """The keys: the brain and "keys" on top, the groups in two balanced columns underneath.
        It scrolls (arrows, trackpad, PgUp PgDn) when it doesn't fit; t f c w go to that view.
        Resizing lays it out again in place, keeping where you'd scrolled to."""
        s, C = self.scr, self.C
        s.timeout(400)                                     # short waits, so a resize is noticed
        if not hasattr(self, "setup_note"):                # asks Terminal's settings once, not on every resize
            self.setup_note = " (run t setup first)" if terminal_needs_setup() else ""
        keys = [(g, [(k, d + self.setup_note if "⌥" in k else d) for k, d in rows]) for g, rows in KEYS]
        def block(groups):                                 # one column: (text, attr) pieces per line
            kw = max(len(k) for _, rows in groups for k, _ in rows) + 3
            out = []
            for name, rows in groups:
                out.append([(name, C["pink"] | curses.A_BOLD)])
                out += [[(f"{k:<{kw}}", 0), (d, C["dim"])] for k, d in rows]
                out.append([])
            return out, kw + max(len(d) for _, rows in groups for _, d in rows)
        def layout(w):                                     # the whole page, as lines of (x, pieces)
            sizes = [len(rows) + 2 for _, rows in keys]    # split the groups where the halves are most even
            cut = min(range(1, len(keys)), key=lambda n: abs(sum(sizes[:n]) - sum(sizes[n:])))
            (left, lw), (right, rw) = block(keys[:cut]), block(keys[cut:])
            if lw + 6 + rw <= w - 6:                       # two columns, centred
                x0 = max(2, (w - (lw + 6 + rw)) // 2)
                body = [[(x0, left[n] if n < len(left) else []), (x0 + lw + 6, right[n] if n < len(right) else [])]
                        for n in range(max(len(left), len(right)))]
            else:                                          # narrow: one column
                one, ow = block(keys); x0 = max(2, (w - ow) // 2)
                body = [[(x0, line)] for line in one]
            aw = max(len(l) for l in LOGO)
            return [[]] + [[((w - aw) // 2 + c, [(run, C["pink"])]) for c, run in dot_runs(line)] for line in LOGO] \
                   + [[], [((w - 4) // 2, [("keys", C["pink"] | curses.A_BOLD)])], []] + body
        top, size = 0, None
        while True:
            self.fit(); h, w = s.getmaxyx()
            if (h, w) != size: size, doc = (h, w), layout(w)   # (re)lay out for this size, same scroll
            if w < MIN_W or h < MIN_H: self.too_small()
            else:
                view = h - 2; top = min(top, max(0, len(doc) - view))
                s.erase()
                for y, line in enumerate(doc[top:top + view]):
                    for x, pieces in line:
                        for text, attr in pieces:
                            if x < w - 1: s.addnstr(y, x, text, w - x - 1, attr)
                            x += len(text)
                more, back = top + view < len(doc), top > 0
                foot = "  ·  ".join(t for t, on in (("↓ more", more), ("↑ back", back), ("esc close", True)) if on)
                s.addnstr(h - 1, max(2, (w - len(foot)) // 2), foot, w - 3, C["dim"]); s.refresh()
            k = self.key()
            if k is None or k == curses.KEY_RESIZE: continue   # nothing pressed, or resized: draw again
            if k == "q": return "q"
            if k in ("\x1b", "?"): return
            if k in ("t", "f", "c", "w") or (k == "g" and GOALS_ON): return k   # a view key: go there
            view = h - 2; last = max(0, len(doc) - view)
            if k in (curses.KEY_DOWN, curses.KEY_RIGHT, "j", "l"): top = min(last, top + 1)
            elif k in (curses.KEY_UP, curses.KEY_LEFT, "k", "h"): top = max(0, top - 1)
            elif k in (curses.KEY_NPAGE, " "): top = min(last, top + view - 2)
            elif k == curses.KEY_PPAGE: top = max(0, top - view + 2)
            elif k == curses.KEY_HOME: top = 0
            elif k == curses.KEY_END: top = last

    def run(self, focus=False, minutes=None):
        """The app. focus: open straight into focus mode (t focus); minutes: with that countdown running."""
        self.refresh(); self.move(0)                       # opening t changes nothing on disk
        if focus: self.focus, self.fcur = True, 0
        if minutes:
            self.sw_total, self.sw_acc, self.sw_start, self.sw_on, self.sw_rang = minutes * 60, 0.0, time.time(), True, False
        while True:
            self.draw(); self.msg = ""
            self.scr.timeout(100 if self.focus and self.sw_on else 400)   # look at the window size a few times a second
            k, self.pending = (self.pending, None) if getattr(self, "pending", None) else (self.key(), None)
            if k is None: continue                          # nothing pressed: just redraw (resized? timer?)
            self.sync()                                    # someone else changed the list? use theirs first
            it = self.sel(); page = max(1, self.scr.getmaxyx()[0] - 6)
            if k == "q": return                            # q quits, whatever page you're on
            if k == "\x1b":                                # esc steps back a page
                if self.gview: self.gview = False
                elif self.wk is not None: self.wk = None
                elif self.focus and self.sw_entry: self.sw_entry = ""   # cancel the minutes being typed
                elif self.focus: self.focus = False
                elif self.cal: self.cal = False
                elif self.from_goal: self.back_to_goals()
                elif self.flt: self.flt = ""; self.refresh(); self.move(0)
            elif k == curses.KEY_RESIZE: pass
            elif k == "t":                                 # home: the plain board, from anywhere
                self.focus = self.cal = self.gview = False; self.wk = None; self.from_goal = None
                if self.flt: self.flt = ""; self.refresh(); self.move(0)
            elif k == "?":
                then = self.help()
                if then == "q": return
                if then: self.pending = then               # t f c w pressed on the keys page: go there
            elif k == "f": self.focus = not self.focus; self.cal = self.gview = False; self.wk = None; self.fcur = 0
            elif k == "c": self.cal = not self.cal; self.focus = self.gview = False; self.wk = None
            elif k == "w": self.wk = None if self.wk is not None else 0; self.focus = self.cal = self.gview = False
            elif k == "g" and not GOALS_ON: pass             # goals are parked
            elif k == "g" and self.from_goal and not self.gview: self.back_to_goals(); self.focus = self.cal = False; self.wk = None
            elif k == "g": self.gview = not self.gview; self.focus = self.cal = False; self.wk = None
            elif self.gview: self.goal_keys(k)
            elif self.wk is not None:
                if k == curses.KEY_LEFT: self.wk += 1
                elif k == curses.KEY_RIGHT: self.wk = max(0, self.wk - 1)
            elif self.cal: self.cal_keys(k)
            elif self.focus: self.focus_keys(k)
            elif k in ("MOVE_UP", "MOVE_DOWN"): self.move_keys(it, k)
            elif k in ("j", curses.KEY_DOWN): self.move(1)
            elif k in ("k", curses.KEY_UP): self.move(-1)
            elif k == curses.KEY_NPAGE: self.move(page)
            elif k == curses.KEY_PPAGE: self.move(-page)
            elif k == curses.KEY_HOME: self.cur = 0; self.move(0)
            elif k == curses.KEY_END: self.cur = len(self.rows); self.move(len(self.rows))
            elif k == "]": self.jump(1)
            elif k == "[": self.jump(-1)
            elif k in ("a", "A"):
                if k == "A" and not it: continue
                under = it["id"] if k == "A" else None
                pre = self.flt + " " if self.from_goal and not under else ""        # in a goal: its tag already there
                t = self.prompt(f"add inside “{clip(it['text'], 30)}”  " if under else "add  ", pre, show=True)
                if t and t.strip():
                    self.sync(); new = parse(t)
                    if under: new["parent"] = under
                    self.snap(); self.items.append(new); self.commit(); self.find(new["id"])
            elif k == "/":
                t = self.prompt("find  ", self.flt)
                if t is not None: self.flt = t.lower().strip(); self.from_goal = None; self.refresh(); self.cur = 0; self.move(0)
            elif k == "u": self.step(True)
            elif k == "r": self.step(False)
            elif it is None: continue
            elif k in (" ", "\n", "\r", curses.KEY_ENTER): self.set_state(it, "done")
            elif k == curses.KEY_RIGHT:
                if it["state"] != "now": self.set_state(it, "now")
            elif k == curses.KEY_LEFT and self.from_goal: self.back_to_goals()   # ← out of a goal's to-dos
            elif k == curses.KEY_LEFT:
                if it["state"] != "open": self.set_state(it, it["state"])   # toggling back = open
            elif k == "b": self.set_state(it, "blocked")
            elif k in ("\t", curses.KEY_BTAB): self.nest(it, k == "\t")
            elif isinstance(k, str) and len(k) == 1 and k in "123":   # priority (the same number again clears it)
                self.snap(); it["pri"] = 0 if it["pri"] == int(k) else int(k)
                self.commit(); self.find(it["id"])
            elif k in ("x", "\x7f", "\b", curses.KEY_BACKSPACE, curses.KEY_DC):
                fam = family(self.items, it)
                self.snap(); self.items = [i for i in self.items if i not in fam]
                self.commit(); self.move(0)
                self.msg = f"dropped{f' with {len(fam) - 1} inside' if len(fam) > 1 else ''}. u to undo."
            elif k == "e": self.edit(it)

    def nest(self, it, inward):
        """Tab: nest under the to-do just above it in the same section. ⇧Tab: one level out."""
        me = self.rows[self.cur]
        if inward:
            above = None
            for r in reversed(self.rows[:self.cur]):
                if r[0] != "i" or r[1] != me[1]: break     # only within the same section
                if r[3] < me[3]: break
                if r[3] == me[3]: above = r[2]; break
            if not above: self.msg = "nothing above it in this section to nest under."; return
            self.snap(); it["parent"] = above["id"]
        else:
            if not it.get("parent"): return
            up = next((i for i in self.items if i["id"] == it["parent"]), None)
            self.snap(); it["parent"] = up.get("parent") if up else None
        self.commit(); self.find(it["id"])

    def edit(self, it):
        due = it["due"] and dmy(it["due"])               # ^3/12, unless that reads as another day (overdue): the full date
        if due and parse_due(due) != date.fromisoformat(it["due"]): due = it["due"]
        raw = ("!" * it["pri"] + " " if it["pri"] else "") + it["text"] + "".join(f" @{t}" for t in it["tags"]) \
              + (f" ^{due}" if due else "") + (f" *{every_words(it['every'])}" if it.get("every") else "")
        t = self.prompt("edit  ", raw, show=True)
        if not t or not t.strip() or t == raw: return      # nothing changed: no undo step either
        self.sync(); it = self.find(it["id"])
        if not it: return
        new = parse(t)
        if all(it.get(f) == new[f] for f in ("text", "pri", "tags", "due", "every")): return
        self.snap()
        if new["due"] != it["due"]: it.pop("anchor", None)  # a new date: a monthly repeat keeps the new day
        for f in ("text", "pri", "tags", "due", "every"): it[f] = new[f]
        self.commit(); self.find(it["id"])

    def watch(self):
        """Seconds on the timer, or None if it hasn't been started (or minutes are being typed)."""
        if not getattr(self, "sw_on", False) and not getattr(self, "sw_acc", 0): return None
        return self.sw_acc + (time.time() - self.sw_start if self.sw_on else 0)

    def focus_keys(self, k):
        """Like the board: every key acts on the selected to-do (the one with the pink bar)."""
        if isinstance(k, str) and k.isdigit():             # typing minutes for a countdown (0 alone: reset)
            if k == "0" and not self.sw_entry:
                self.sw_on, self.sw_acc, self.sw_total = False, 0.0, None; return
            if len(self.sw_entry) < 3: self.sw_entry += k
            return
        if self.sw_entry:                                  # while typing: s starts it, ⌫ fixes it, esc cancels
            if k == "s":
                self.sw_total, self.sw_acc, self.sw_start, self.sw_on, self.sw_rang = int(self.sw_entry) * 60, 0.0, time.time(), True, False
                self.sw_entry = ""; return
            if k in ("\x7f", "\b", curses.KEY_BACKSPACE): self.sw_entry = self.sw_entry[:-1]; return
            if k == "\x1b": self.sw_entry = ""; return
        if k == "s":                                       # the timer in the brain: start / pause / carry on
            if self.sw_total and self.sw_acc >= self.sw_total and not self.sw_on:   # a finished countdown: again
                self.sw_acc, self.sw_rang = 0.0, False
            if self.sw_on: self.sw_acc += time.time() - self.sw_start; self.sw_on = False
            else: self.sw_start, self.sw_on = time.time(), True
            return
        nows = self.focus_list()
        it = nows[self.fcur] if nows and self.fcur < len(nows) else None
        if k in (curses.KEY_UP, "k"): self.fcur = max(0, self.fcur - 1); return
        if k in (curses.KEY_DOWN, "j"): self.fcur = min(len(nows) - 1, self.fcur + 1); return
        if k == "u": self.step(True)
        elif k == "r": self.step(False)
        elif not it: return
        elif k in (" ", "\n", "\r", curses.KEY_ENTER): self.set_state(it, "done")
        elif k == curses.KEY_LEFT and it["state"] != "open": self.set_state(it, it["state"])   # back to the pile
        elif k == curses.KEY_RIGHT and it["state"] != "now": self.set_state(it, "now")        # (top of next) into working
        elif k == "b": self.set_state(it, "blocked")
        elif k == "e": self.edit(it)
        elif k in ("MOVE_UP", "MOVE_DOWN") and it["state"] == "now":
            self.snap()
            if self.shift(it, -1 if k == "MOVE_UP" else 1):
                self.commit(); self.fcur = self.focus_list().index(it)
            else: self.undo.pop()
        rest = self.focus_list()                           # keep the bar on it, or the nearest one left
        self.fcur = rest.index(it) if it in rest else max(0, min(self.fcur, len(rest) - 1))

    def cal_keys(self, k):
        d, todo = self.day, self.day_todos(self.day)
        step = {"MOVE_LEFT": -1, "MOVE_RIGHT": 1, "MOVE_UP": -7, "MOVE_DOWN": 7}
        if k in step:                                      # ⌥ + arrow: move the picked to-do a day / a week
            if not todo: self.msg = "nothing due that day to move."; return
            it = todo[min(self.cpick, len(todo) - 1)]
            if it.get("ghost"):
                self.msg = f"that's a later repeat. move the next one, on {short_date(it['due'])}."; return
            self.snap(); self.day = d + timedelta(step[k]); it["due"] = self.day.isoformat()
            if it["state"] == "now": it["state"] = "open"; it.pop("now_at", None)   # a new day: no longer working
            self.commit(); self.cpick = self.day_todos(self.day).index(it)
            self.msg = f"moved to {short_date(it['due'])}. u to undo."
            return
        if k in (" ", "\n", "\r", curses.KEY_ENTER):      # ⏎ space: done / not done, as on the board
            if not todo: self.msg = "nothing on this day."; return
            it = todo[min(self.cpick, len(todo) - 1)]
            if it.get("ghost"):
                self.msg = f"that's a later repeat. tick off the next one, on {short_date(it['due'])}."; return
            week_end = date.today() + timedelta(6 - date.today().weekday())    # this Monday–Sunday week
            if (it.get("every") and it["state"] != "done" and it.get("due")
                    and date.fromisoformat(it["due"]) > week_end):
                self.msg = "a repeat can be ticked off in its own week."; return
            self.set_state(it, "done")
            todo = self.day_todos(d)
            self.cpick = todo.index(it) if it in todo else min(self.cpick, max(0, len(todo) - 1))
            return
        if k in ("\t", curses.KEY_BTAB):                  # pick the next / previous to-do of the day
            if todo: self.cpick = (self.cpick + (1 if k == "\t" else -1)) % len(todo)
            return
        if k == "u": self.step(True); return
        if k == "r": self.step(False); return
        self.cpick = 0
        if k == curses.KEY_RIGHT: self.day = d + timedelta(1)
        elif k == curses.KEY_LEFT: self.day = d - timedelta(1)
        elif k == curses.KEY_DOWN: self.day = d + timedelta(7)
        elif k == curses.KEY_UP: self.day = d - timedelta(7)
        elif k in ("]", curses.KEY_NPAGE):
            nxt = (d.replace(day=1) + timedelta(32)).replace(day=1)
            self.day = nxt.replace(day=min(d.day, calendar.monthrange(nxt.year, nxt.month)[1]))
        elif k in ("[", curses.KEY_PPAGE):
            prv = (d.replace(day=1) - timedelta(1)).replace(day=1)
            self.day = prv.replace(day=min(d.day, calendar.monthrange(prv.year, prv.month)[1]))
        elif k in (".", curses.KEY_HOME): self.day = date.today()
        elif k == "a":
            t = self.prompt(f"add for {dmy(d.isoformat())}  ", show=True)
            if t and t.strip():
                self.sync(); new = parse(t); new["due"] = new["due"] or d.isoformat()
                self.snap(); self.items.append(new); self.commit()


def keys_text():
    """Every key, as plain text (for t help)."""
    out = []
    for group, rows in KEYS:
        out.append(f"\n{group}")
        out += [f"  {k:<22}{d}" for k, d in rows]
    return "\n".join(out)

def main():
    args = sys.argv[1:]
    os.umask(0o077)                                   # everything brain writes is readable by you only
    data = os.path.dirname(DB)
    if os.path.isdir(data):                           # tighten a folder made before brain did this
        for root, dirs, files in os.walk(data):
            for name in dirs + files:
                try: os.chmod(os.path.join(root, name), 0o700 if name in dirs else 0o600)
                except OSError: pass
        try: os.chmod(data, 0o700)
        except OSError: pass
    try:
        if not args:
            os.environ.setdefault("ESCDELAY", "25")  # snappy esc
            load()                                   # a damaged list stops here, before anything is drawn
            first = not os.path.exists(CONFIG) and not os.path.exists(DB)   # a brand-new install
            if restart_still_needed(): curses.wrapper(lambda s: App(s).restart_page())
            elif first: curses.wrapper(lambda s: App(s).welcome())        # the very first time: the welcome
            else: curses.wrapper(lambda s: App(s).run())
        elif args == ["ls"]:
            print_board(load())
        elif args[0] == "week" and len(args) <= 2 and (len(args) == 1 or args[1].isdigit()):
            print()
            for row in week_lines(load(), int(args[1]) if len(args) > 1 else 0, (load_goals() or []) if GOALS_ON else ()):
                print("  " + "".join(t for t, _ in row))
            print()
        elif args[0] == "focus" and len(args) <= 2 and (len(args) == 1 or args[1].isdigit()):
            os.environ.setdefault("ESCDELAY", "25"); load()
            mins = int(args[1]) if len(args) > 1 and 0 < int(args[1]) < 1000 else None
            focus_inline(mins)                         # right in the shell: no full-screen app
        elif args == ["setup"]:
            setup_terminal()
        elif args in (["welcome"], ["welcome", "--terminal"]):   # --terminal: show the Terminal.app question (a demo)
            os.environ.setdefault("ESCDELAY", "25"); load()
            curses.wrapper(lambda s: App(s).welcome(demo_terminal="--terminal" in args))
        elif args == ["goals"] and not GOALS_ON:
            print("\n  goals are parked for now.\n")
        elif args == ["goals"]:
            items, goals = load(), load_goals() or []
            if not goals: print("\n  no goals yet. open t and press g, then a to add one.\n")
            for g in [g for g in goals if not g.get("done_at")]:
                opened, done, last = goal_stats(items, g)
                print(f"\n  {g['name']}  @{g['tag']}  ({len(opened)} open, {done} done"
                      + (f", last {last}d ago)" if last is not None else ")"))
                for i in opened[:3]: print(f"      · {i['text']}")
            for g in [g for g in goals if g.get("done_at")]:
                print(f"\n  ✓ {g['name']}  achieved {dmy(date.fromtimestamp(g['done_at']).isoformat())}")
            print()
        elif args[0] in ("-h", "--help", "help") and len(args) == 1:
            print(__doc__.strip()); print(keys_text()); print()
        else:
            text = " ".join(args)
            items = load(); new = parse(text); items.append(new); save(items)
            print(f"  + {new['text']}  → {LABEL[section(new)]}")
            for w in unread(text): print(f"  couldn't read {w}: kept it in the text.")
    except Damaged as e:
        print(f"\n  brain can't read your list, so it hasn't touched it:\n    {DB}\n    ({e})"
              f"\n  copies from the last few days are in {BACKUPS}\n", file=sys.stderr)
        sys.exit(1)

if __name__ == "__main__":
    main()
