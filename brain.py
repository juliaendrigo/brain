#!/usr/bin/env python3
"""t — a calm to-do brain for the terminal.

  t                 open the board
  t buy oat milk !  quick-add from the shell
  t ls              print the board

Quick-add syntax (anywhere in the text):
  !  !!  !!!        priority (p1 p2 p3 from the shell)
  @word             tag
  ^today ^tom ^fri ^3d ^2w   due date
  ^5  ^5/12  ^5/12/27       day / month / year (missing month or year = the current one)
  ^eom ^eoy ^eojul  end of this month / year / a named month
  15m 2h            effort
  *daily *weekly *monthly *yearly *mon *2w   repeats: ticking it off makes the next one

  t week            what you finished this week (t week 1: last week)

"""
import calendar, collections, curses, json, os, re, sys, time, uuid, zlib
from datetime import date, timedelta

DB = os.path.expanduser("~/.local/share/brain/todos.json")
GOALS = os.path.join(os.path.dirname(DB), "goals.json")
# Goals are parked: the code and ~/.local/share/brain/goals.json stay, but nothing shows them.
# Set to True to bring them back (g opens them, t goals, goals in the week look-back, keys page).
# How they worked: each goal has a @tag; to-dos with that tag count towards it. On the goals page the
# board's keys apply: a adds a goal, A a to-do inside it, ⏎ achieved, → its to-dos (← back), e, ⌫, K J, u.
GOALS_ON = False

HISTORY = os.path.join(os.path.dirname(DB), "history.json")    # undo / redo, kept between runs
NOW_CAP = 3
ITALIC = getattr(curses, "A_ITALIC", 0)

def _cursor(v):
    try: curses.curs_set(v)
    except curses.error: pass                             # some terminals can't hide the cursor
QUOTES = [
    "Impatience with actions, patience with results.",
    "A calm mind, a fit body, a house full of love.",
    "Desire is a contract you make with yourself to be unhappy until you get what you want.",
    "If you can't decide, the answer is no.",
    "Escape competition through authenticity.",
    "Play long-term games with long-term people.",
]
LOGO = ['⠀⠀⠀⠀⠀⠀⠀⣀⣤⠤⠤⣒⡒⠤⡲⡖⠢⠤⡤⠤⡀', '⠀⠀⠀⢀⠔⡙⢍⡀⡀⠸⠀⢹⠉⢻⣖⣂⠰⠀⠓⡲⣝⡶⢄', '⠀⢀⠔⠑⢺⡿⢨⠀⠈⠒⠀⠈⢧⠀⡈⢱⡠⠈⠈⠀⠘⡄⠀⡇', '⠀⠀⢇⠚⠫⣴⣀⣀⡀⢆⠘⢀⠎⣏⠑⠤⢤⡦⠴⠉⢰⣍⡰⡇', '⠀⠀⠸⢶⡠⠬⠀⠊⠙⣹⠗⡺⠷⠦⢤⣮⣈⣉⡞⠀⡀⠯⡷⠃', '⠀⠀⠀⠀⠈⠉⠑⠢⠤⣧⠀⠁⡂⠀⠧⠤⠘⢁⢴⡪⠔⠉', '⠀⠀⠀⠀⠀⠀⠀⠀⠀⠈⠒⢮⣙⣁⣰⡠⠤⠚⠁']
_pad = min(len(l) - len(l.lstrip("\u2800")) for l in LOGO)
LOGO = [l[_pad:].rstrip("\u2800") for l in LOGO]
# the same brain with its name in the middle (dots around the word thinned so it reads).
# not shown anywhere yet: kept for later (also in logo-with-name.txt). draw it with self.logo(top, art=LOGO_WORD)
LOGO_WORD = ["⠀⠀⠀⠀⠀⠀⣀⣤⠤⠤⣒⡒⠤⡲⡖⠢⠤⡤⠤⡀", "⠀⠀⢀⠔⡙⢍⡀⡀⠸⠀⢹⠉⢻⣖⣂⠰⠀⠓⡲⣝⡶⢄", "⢀⠔⠑⢺⡿⢨⠀⠈⠒⠀⠈⠃⠀⠈⠑⡠⠈⠈⠀⠘⡄⠀⡇", "⠀⢇⠚⠫⣴⣀⣀⡀⠀brain⠀⢤⡦⠴⠉⢰⣍⡰⡇", "⠀⠸⢶⡠⠬⠀⠊⠙⣠⠄⡠⠤⠤⢤⣤⣈⣉⡞⠀⡀⠯⡷⠃", "⠀⠀⠀⠈⠉⠑⠢⠤⣧⠀⠁⡂⠀⠧⠤⠘⢁⢴⡪⠔⠉", "⠀⠀⠀⠀⠀⠀⠀⠀⠈⠒⢮⣙⣁⣰⡠⠤⠚⠁"]
DAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
MONTHS = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"]


# ── storage ───────────────────────────────────────────────────────────
def load():
    try:
        with open(DB) as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return []

def backup():
    """Once a day, before the first change, keep a copy of the list as it was: todos.json.bak."""
    bak = DB + ".bak"
    try:
        if os.path.exists(DB) and (not os.path.exists(bak) or
                                   date.fromtimestamp(os.path.getmtime(bak)) != date.today()):
            with open(DB, "rb") as src, open(bak, "wb") as dst: dst.write(src.read())
    except OSError: pass

def save(items):
    os.makedirs(os.path.dirname(DB), exist_ok=True)
    backup()
    tmp = DB + ".tmp"
    with open(tmp, "w") as f:
        json.dump(items, f, indent=1)
    os.replace(tmp, DB)


def load_goals():
    try:
        with open(GOALS) as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return []

def save_goals(goals):
    os.makedirs(os.path.dirname(GOALS), exist_ok=True)
    with open(GOALS + ".tmp", "w") as f:
        json.dump(goals, f, indent=1, ensure_ascii=False)
    os.replace(GOALS + ".tmp", GOALS)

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
    opened = sorted((i for i in mine if i["state"] != "done"), key=lambda i: -score(i))
    done = [i for i in mine if i["state"] == "done"]
    last = max((i.get("done_at", 0) for i in done), default=None)
    return opened, len(done), (int((time.time() - last) // 86400) if last else None)


# ── the brain ─────────────────────────────────────────────────────────
def parse_due(tok):
    t, today = tok.lower(), date.today()
    if t in ("today", "tod"): return today
    if t in ("tom", "tmr", "tomorrow"): return today + timedelta(1)
    if t == "eom": return today.replace(day=calendar.monthrange(today.year, today.month)[1])
    if t == "eoy": return date(today.year, 12, 31)
    m = re.fullmatch(r"eo-?([a-z]{3})[a-z]*", t)          # ^eojul: end of that month, next one if it's passed
    if m and m[1] in MONTHS:
        mo = MONTHS.index(m[1]) + 1
        y = today.year + (mo < today.month)
        return date(y, mo, calendar.monthrange(y, mo)[1])
    if t[:3] in DAYS:
        return today + timedelta((DAYS.index(t[:3]) - today.weekday() - 1) % 7 + 1)
    m = re.fullmatch(r"(\d{1,2})(?:/(\d{1,2})(?:/(\d{2}|\d{4}))?)?", t)   # ^5  ^5/12  ^5/12/27: day/month/year
    if m:
        y = int(m[3]) if m[3] else today.year
        if y < 100: y += 2000
        try: return date(y, int(m[2]) if m[2] else today.month, int(m[1]))
        except ValueError: return None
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
    if t[:3] in DAYS: return t[:3]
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

def next_due(every, base):
    """The next date of a repeat after `base`, never today or earlier."""
    today = date.today()
    if every in DAYS:
        start = max(base, today)
        return start + timedelta((DAYS.index(every) - start.weekday() - 1) % 7 + 1)
    n, u = int(every[:-1]), every[-1]
    def at(k):                                            # k steps from base (months counted from base, so 31st stays 31st)
        if u == "d": return base + timedelta(n * k)
        if u == "w": return base + timedelta(7 * n * k)
        return add_months(base, k * n * (1 if u == "m" else 12))
    k = 1
    while at(k) <= today: k += 1
    return at(k)

def parse(text):
    it = {"id": uuid.uuid4().hex[:8], "created": time.time(), "state": "open",
          "pri": 0, "tags": [], "due": None, "est": None, "every": None}
    words = []
    for w in text.split():
        if re.fullmatch(r"!{1,3}", w): it["pri"] = len(w)
        elif re.fullmatch(r"p[123]", w): it["pri"] = int(w[1])
        elif w.startswith("@") and len(w) > 1: it["tags"].append(w[1:])
        elif w.startswith("^") and parse_due(w[1:]): it["due"] = parse_due(w[1:]).isoformat()
        elif re.fullmatch(r"~?\d+[mh]", w):
            it["est"] = int(w.lstrip("~")[:-1]) * (60 if w[-1] == "h" else 1)
        elif w.startswith("*") and parse_every(w[1:]): it["every"] = parse_every(w[1:])
        else: words.append(w)
    it["text"] = " ".join(words)
    if it["every"] and not it["due"]: it["due"] = first_due(it["every"]).isoformat()
    return it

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
    if it["est"]: out.append((f"{it['est']}m" if it["est"] < 60 else f"{it['est'] / 60:g}h", "dim"))
    for w in text.split():                                # ^frii, *mondy: say so instead of keeping it as text
        if len(w) > 1 and ((w[0] == "^" and not parse_due(w[1:])) or (w[0] == "*" and not parse_every(w[1:]))):
            out.append((f"{w}?", "late"))
    return out

def days_left(it):
    return (date.fromisoformat(it["due"]) - date.today()).days if it.get("due") else None

def age(it):
    return (time.time() - it["created"]) / 86400

def score(it):
    s, d = it["pri"] * 3, days_left(it)
    if d is not None:
        s += 7 if d < 0 else 5 if d == 0 else 3 if d <= 2 else 1 if d <= 7 else 0
    if it.get("est") and it["est"] <= 15: s += 1          # quick wins float
    s += min(age(it) / 7, 2)                              # old things nag a little
    return s

def section(it):
    st = it["state"]
    if st in ("now", "blocked", "done"): return st
    if it["pri"] and not it.get("parent"): return "next"      # anything marked ! is next
    d = days_left(it)
    return "next" if score(it) >= 4 or (d is not None and d <= 2) else "later"

ORDER = ["now", "next", "blocked", "later", "done"]
LABEL = {"now": "working", "next": "next", "blocked": "blocked", "later": "idle", "done": "done"}

def kids(items, it):
    return [i for i in items if i.get("parent") == it["id"]]

def family(items, it):
    """it and every item nested under it."""
    out = [it]
    for k in kids(items, it): out += family(items, k)
    return out

def by_hand(fallback):
    """Sort key: items you've moved (rank) come first in your order, the rest by `fallback`."""
    return lambda i: (0, i["rank"], 0) if i.get("rank") is not None else (1, 0, fallback(i))

def board(items, flt=""):
    """Rows: ("h", section, count, 0) headers and ("i", section, item, depth) items."""
    week, ids = time.time() - 7 * 86400, {i["id"] for i in items}
    terms = flt.split()
    def hit(f):                                           # every word must match; @word only that exact tag
        text, tags = (f["text"] + " " + " ".join(f["tags"])).lower(), [t.lower() for t in f["tags"]]
        return all(t[1:] in tags if t.startswith("@") and len(t) > 1 else t in text for t in terms)
    match = lambda i: any(hit(f) for f in family(items, i))
    def nest(it, sec, depth):
        rows = [("i", it["state"] if it["state"] in ("done", "now", "blocked") else sec, it, depth)]
        ks = sorted(kids(items, it), key=lambda k: (k["state"] == "done",) + by_hand(lambda x: -score(x))(k))
        for k in ks: rows += nest(k, sec, depth + 1)
        return rows
    rows = []
    for sec in ORDER:
        group = [i for i in items if i.get("parent") not in ids and section(i) == sec
                 and (sec != "done" or i.get("done_at", 0) > week) and (not flt or match(i))]
        group.sort(key=(lambda i: -i.get("done_at", 0)) if sec == "done" else by_hand(lambda i: -score(i)))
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
    """Tags, effort, 'drop?', then the due date last so it lines up on the right."""
    d, bits = days_left(it), ["@" + t for t in it["tags"]]
    if it.get("est"): bits.append(f"{it['est']}m" if it["est"] < 60 else f"{it['est'] // 60}h")
    if it.get("every"): bits.append("↻ " + every_words(it["every"]))
    if sec == "later" and age(it) > 21: bits.append("drop?")
    if d is not None and sec != "done":
        bits.append(f"{-d}d late" if d < 0 else "today" if d == 0 else "tom" if d == 1
                    else DAYS[date.fromisoformat(it["due"]).weekday()] if d < 7 else dmy(it["due"]))
    return "  ".join(bits)


def week_lines(items, back=0, goals=()):
    """The look-back for one week (back=0 this week, 1 last week…): lines of (text, kind) parts."""
    end = date.today() - timedelta(7 * back); start = end - timedelta(6)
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


# ── plain output ──────────────────────────────────────────────────────
def print_board(items):
    for kind, sec, x, depth in board(items):
        if kind == "h": print(f"\n{LABEL[sec]} {x}")
        else: print(f"  {'  ' * depth}{'✓' if sec == 'done' else '·'} {'!' * x['pri'] + ' ' if x['pri'] else ''}{x['text']}" + "".join("  " + b for b in (progress(items, x), hint(x, sec)) if b))
    print()


# ── TUI ───────────────────────────────────────────────────────────────
class App:
    def __init__(self, scr):
        self.scr, self.items = scr, load()
        self.cur, self.top, self.flt, self.msg = 0, 0, "", ""
        self.undo, self.redo = [], []                         # snapshots: back / forward
        self.focus, self.wk = False, None                  # wk: which week the look-back shows
        self.goals, self.gview, self.gcur = load_goals(), False, 0
        self.cpick = 0                                     # which of the calendar day's to-dos is picked
        self.grab, self.grab_moved = None, False           # the to-do picked up with m, being moved
        self.from_goal = None                              # set while looking at one goal's to-dos (← goes back)
        try:                                               # last time's undo history, if nothing changed since
            with open(HISTORY) as f: hist = json.load(f)
            if hist.get("now") == json.dumps([self.items, self.goals]):
                self.undo, self.redo = hist["undo"], hist["redo"]
        except (FileNotFoundError, json.JSONDecodeError, KeyError): pass
        self.cal, self.day = False, date.today()
        self.quote = QUOTES[date.today().toordinal() % len(QUOTES)]
        _cursor(0)
        try:
            curses.use_default_colors()
            dim = 8 if curses.COLORS >= 16 else 7
            if curses.COLORS >= 256:
                # one job per colour: pink highlights, lavender working, rose blocked/late,
                # green done, grey hints, teal next, pink brand (amber priority is pair 20)
                pal = [175, 140, 167, 107, 243, 73, 175]
            else:
                pal = [5, 4, 1, 2, dim, 6, 5]
            for n, c in enumerate(pal, 1): curses.init_pair(n, c, -1)
            curses.init_pair(20, 179 if curses.COLORS >= 256 else 3, -1)   # amber: ! priority
            # tags: their own palette, a step more muted than the colours above and never the same as one
            tints = [67, 108, 138, 143, 103, 66, 137, 96] if curses.COLORS >= 256 else [dim]
            for n, c in enumerate(tints, 8): curses.init_pair(n, c, -1)
            self.tints = [curses.color_pair(n) for n in range(8, 8 + len(tints))]
            self.C = {"accent": curses.color_pair(1), "now": curses.color_pair(2),
                      "blocked": curses.color_pair(3), "done": curses.color_pair(4),
                      "dim": curses.color_pair(5), "next": curses.color_pair(6),
                      "later": curses.color_pair(5), "pink": curses.color_pair(7), "pri": curses.color_pair(20)}
        except curses.error:                              # a terminal without colours: plain text, still works
            plain = {k: 0 for k in ("accent", "now", "blocked", "done", "next", "pink", "pri")}
            self.C = {**plain, "dim": curses.A_DIM, "later": curses.A_DIM}
            self.tints = [0]

    def commit(self):
        save(self.items); self.rows = board(self.items, self.flt)
        if hasattr(self, "goals"): save_goals(self.goals)
        if hasattr(self, "undo"):
            with open(HISTORY + ".tmp", "w") as f:
                json.dump({"now": json.dumps([self.items, self.goals]), "undo": self.undo, "redo": self.redo}, f)
            os.replace(HISTORY + ".tmp", HISTORY)

    def snap(self):
        """Remember the board before a change. A new change forgets anything you could redo."""
        self.undo = (self.undo + [json.dumps([self.items, self.goals])])[-50:]; self.redo = []

    def step(self, back):
        """u steps back through changes, r steps forward again."""
        src, dst = (self.undo, self.redo) if back else (self.redo, self.undo)
        if not src: self.msg = "nothing to undo." if back else "nothing to redo."; return
        dst.append(json.dumps([self.items, self.goals])); self.items, self.goals = json.loads(src.pop())
        self.commit(); self.move(0)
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
        tags = sorted({t for i in self.items for t in i["tags"]})
        _cursor(1)
        while True:
            room = w - len(label) - 5
            off = max(0, pos - room)
            self.scr.move(h - 2, 0); self.scr.clrtoeol()
            self.scr.addstr(h - 2, 2, label, self.C["accent"] | curses.A_BOLD)
            self.scr.addstr(buf[off:off + room])
            self.scr.move(h - 1, 0); self.scr.clrtoeol()
            if show and buf.strip():                       # live: how it will be read
                self.put_parts(h - 1, 2, preview(buf), w, "  ")
            else:
                self.scr.addnstr(h - 1, 2, "enter save  esc cancel  tab complete @tag  ! @ ^fri 15m *weekly", w - 3, self.C["dim"])
            self.scr.move(h - 2, 2 + len(label) + pos - off)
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
    # ⌥↑ ⌥↓ move the to-do itself (terminals send it as [1;3A, or as ESC + arrow)
    ESC_SEQ.update({"[1;3A": "MOVE_UP", "[1;3B": "MOVE_DOWN", "\x1b[A": "MOVE_UP", "\x1b[B": "MOVE_DOWN",
                    "\x1bOA": "MOVE_UP", "\x1bOB": "MOVE_DOWN"})
    # ⇧ + arrows do the same as ⌥ + arrows (most terminals send these without any setup)
    ESC_SEQ.update({"[1;2A": "MOVE_UP", "[1;2B": "MOVE_DOWN", "[1;2D": "MOVE_LEFT", "[1;2C": "MOVE_RIGHT",
                    "[a": "MOVE_UP", "[b": "MOVE_DOWN", "[d": "MOVE_LEFT", "[c": "MOVE_RIGHT"})
    # ⌥← ⌥→ (calendar: move the to-do a day). terminals send [1;3D, ESC + arrow, or ESC b / ESC f
    ESC_SEQ.update({"[1;3D": "MOVE_LEFT", "[1;3C": "MOVE_RIGHT", "\x1b[D": "MOVE_LEFT", "\x1b[C": "MOVE_RIGHT",
                    "\x1bOD": "MOVE_LEFT", "\x1bOC": "MOVE_RIGHT", "b": "MOVE_LEFT", "f": "MOVE_RIGHT"})

    def key(self):
        """get_wch, but also understands raw arrow/page sequences terminals sometimes send undecoded."""
        try: k = self.scr.get_wch()
        except curses.error: return None                  # focus mode's once-a-second tick
        if isinstance(k, int):                            # curses decoded it: catch ⌥↑ ⌥↓
            name = curses.keyname(k)
            moves = {b"kUP3": "MOVE_UP", b"kDN3": "MOVE_DOWN", b"kLFT3": "MOVE_LEFT", b"kRIT3": "MOVE_RIGHT",
                     b"kUP": "MOVE_UP", b"kDN": "MOVE_DOWN", b"kUP2": "MOVE_UP", b"kDN2": "MOVE_DOWN",   # ⇧↑ ⇧↓
                     b"kLFT": "MOVE_LEFT", b"kRIT": "MOVE_RIGHT", b"kLFT2": "MOVE_LEFT", b"kRIT2": "MOVE_RIGHT"}
            if name in moves: return moves[name]
            shifted = {curses.KEY_SR: "MOVE_UP", curses.KEY_SF: "MOVE_DOWN",
                       curses.KEY_SLEFT: "MOVE_LEFT", curses.KEY_SRIGHT: "MOVE_RIGHT"}
            if k in shifted: return shifted[k]
            return k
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

    def shift(self, d):
        """Move the selected to-do up (-1) or down (+1) among its neighbours, and keep that order."""
        it = self.sel()
        if not it: return False
        r = self.rows[self.cur]; sec = r[1]
        sibs = [x[2] for x in self.rows if x[0] == "i" and x[1] == sec and x[2].get("parent") == it.get("parent")]
        n = next(j for j, x in enumerate(sibs) if x is it)
        if not 0 <= n + d < len(sibs): return False
        sibs[n], sibs[n + d] = sibs[n + d], sibs[n]
        for j, x in enumerate(sibs): x["rank"] = j
        self.commit()
        for m, row in enumerate(self.rows):               # cursor follows it
            if row[0] == "i" and row[2] is it: self.cur = m
        return True

    def pick_up(self, it):
        """m: pick the to-do up. Arrows move it, ⏎ (or m) puts it down, esc puts it back."""
        if not it: return
        if not self.cal and self.rows[self.cur][1] == "done":
            self.msg = "done items stay in the order you finished them."; return
        self.snap(); self.grab, self.grab_moved = it, False

    def grab_keys(self, k):
        """While a to-do is picked up: arrows move it, esc puts it back, and any other key puts it down
        and then does its usual thing. Returns True when the key was used up here."""
        it = self.grab
        if k == "m": return True                          # m held down: keep holding
        if k == "\x1b":                                    # put it back where it was
            self.items, self.goals = json.loads(self.undo.pop()); self.grab = None; self.commit()
            ids = [r[2]["id"] if r[0] == "i" else None for r in self.rows]
            if it["id"] in ids: self.cur = ids.index(it["id"])
            self.msg = "put back."; return True
        if self.cal:                                       # calendar: ←→ a day, ↑↓ a week
            d = {curses.KEY_LEFT: -1, "h": -1, curses.KEY_RIGHT: 1, "l": 1,
                 curses.KEY_UP: -7, "k": -7, curses.KEY_DOWN: 7, "j": 7}.get(k)
            if d is not None:
                self.day += timedelta(d); it["due"] = self.day.isoformat(); self.commit()
                self.cpick = self.day_todos(self.day).index(it); self.grab_moved = True
                return True
        else:                                              # board: ↑↓ through its section
            d = {curses.KEY_UP: -1, "k": -1, curses.KEY_DOWN: 1, "j": 1}.get(k)
            if d is not None:
                if self.shift(d): self.grab_moved = True
                return True
        self.grab = None                                   # any other key: put it down, then carry on
        if self.grab_moved: self.msg = "moved. u to undo."
        else: self.undo.pop()                              # nothing changed: no undo step
        return False

    def tag_attr(self, tag):
        return self.tints[zlib.crc32(tag.lower().encode()) % len(self.tints)]

    def put_hint(self, put, y, x, text, base):
        """Draw a hint line, giving each @tag its own tint."""
        for n, part in enumerate(text.split("  ")):
            if n: x += 2
            put(y, x, part, self.tag_attr(part[1:]) if part.startswith("@") and len(part) > 1 else base)
            x += len(part)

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
        was_done = it["state"] == "done"
        if st == "done": it["done_at"] = time.time()
        was_now = it["state"] == "now"
        it["state"] = st if it["state"] != st else "open"
        if it["state"] == "now" and not was_now: it["now_at"] = time.time()   # the focus timer starts
        elif it["state"] != "now": it.pop("now_at", None)
        if it["state"] == "done" and it.get("every"):        # a repeat: the next one appears
            base = date.fromisoformat(it["due"]) if it.get("due") else date.today()
            nxt = {"id": uuid.uuid4().hex[:8], "created": time.time(), "state": "open", "text": it["text"],
                   "pri": it["pri"], "tags": list(it["tags"]), "est": it.get("est"), "every": it["every"],
                   "due": next_due(it["every"], base).isoformat()}
            if it.get("parent"): nxt["parent"] = it["parent"]
            self.items.append(nxt); it["next_id"] = nxt["id"]
            self.msg = f"↻ next one {short_date(nxt['due'])}."
        elif was_done and it.get("next_id"):                  # un-ticked: take back the one it made
            self.items = [i for i in self.items if not (i["id"] == it["next_id"] and i["state"] == "open")]
            it.pop("next_id")
        if it["state"] == "done":                         # ticking a parent ticks what's inside
            for f in family(self.items, it)[1:]:
                if f["state"] != "done": f["state"], f["done_at"] = "done", it["done_at"]
        self.commit()
        for n, r in enumerate(self.rows):                 # keep the cursor on it
            if r[0] == "i" and r[2] is it: self.cur = n

    def draw(self):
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

        if self.focus:
            nows = [i for i in self.items if i["state"] == "now"] or \
                   [r[2] for r in board(self.items) if r[0] == "i" and r[1] == "next"][:1]
            body = max(1, len(nows)) * 3 - 1                  # rows the items take
            need = len(LOGO) + 2 + body
            top = max(2, (h - 2 - need) // 2)                   # centred between header and footer
            y = self.logo(top) + 1 if h - 3 >= need + 2 else max(2, (h - body) // 2)
            mid = lambda t: max(2, (w - len(t)) // 2)
            if not nows: put(y, mid("nothing on. good."), "nothing on. good.", C["dim"])
            for i in nows:
                line = "● " + i["text"]; x = mid(line)
                put(y, x, "● ", C["now"]); put(y, x + 2, i["text"], curses.A_BOLD)
                hn = hint(i, "now")
                if i["state"] == "now":                    # how long you've been on it
                    if not i.get("now_at"): i["now_at"] = time.time(); save(self.items)
                    secs = int(time.time() - i["now_at"]); hh, mm, ss = secs // 3600, secs // 60 % 60, secs % 60
                    clock = f"{hh}:{mm:02d}:{ss:02d}" if hh else f"{mm}:{ss:02d}"
                    est = i.get("est")
                    over = est and secs > est * 60
                    tm = clock + (f" / {est}m" if est and est < 60 else f" / {est / 60:g}h" if est else "")
                    hn = "  ".join(b for b in hn.split("  ") if not (est and b in (f"{est}m", f"{est // 60}h")))
                    full = tm + ("  " + hn if hn else ""); x = mid(full)
                    put(y + 1, x, tm, C["blocked"] if over else C["now"])
                    if hn: self.put_hint(put, y + 1, x + len(tm) + 2, hn, C["dim"])
                elif hn: self.put_hint(put, y + 1, mid(hn), hn, C["dim"])
                y += 3
            put(h - 2, max(2, (w - len(self.quote)) // 2), self.quote, C["dim"] | ITALIC)
            put(h - 1, 2, "⏎ finish the top one  f/esc back", C["dim"]); s.refresh(); return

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
                moving = self.grab is not None and self.grab is x
                put(y, 2, "↕" if moving else "▍" if on else " ", C["accent"])
                ind = 4 + 3 * depth
                if depth: put(y, ind - 2, "└", C["dim"])
                put(y, ind, mark, C[sec])
                body = ("!" * x["pri"] + " " if x["pri"] else "") + x["text"]
                attr = C["dim"] if sec in ("done", "later") else 0
                if x["pri"] and sec != "done":                # ! items get a soft highlighter tint
                    attr = C["pri"]
                put(y, ind + 2, body, attr | (curses.A_BOLD if on else 0))
                if x["pri"] and sec != "done":
                    put(y, ind + 2, "!" * x["pri"], C["pri"] | curses.A_BOLD)
                hn = "  ".join(b for b in (progress(self.items, x), hint(x, sec)) if b)
                if hn and ind + len(body) + len(hn) + 6 < w:
                    late = days_left(x) is not None and days_left(x) < 0 and sec != "done"
                    self.put_hint(put, y, w - len(hn) - 2, hn, C["blocked"] if late else C["dim"])
            y += 1
        if not self.rows and self.flt:
            for n, line in enumerate((f"nothing matches /{self.flt}.", "esc clears the search.")):
                put(h // 2 - 1 + n, max(2, (w - len(line)) // 2), line, C["dim"])
        elif not self.rows:
            block = len(LOGO) + 3 + 4                           # brain, label, the hints and the quote
            y = self.logo(max(2, (h - 2 - block) // 2), "brain")
            for line in ("empty. press a to add, or enjoy it.", "? for all the keys"):
                put(y, max(2, (w - len(line)) // 2), line, C["dim"]); y += 1
            put(y + 1, max(2, (w - len(self.quote)) // 2), self.quote, C["dim"] | ITALIC)
        foot = self.msg or ("moving it:  ↑↓ move  ·  any other key puts it down  ·  esc put back" if self.grab else None) or ("← goals  a add to it  ⏎ done  → working  h back to the pile  e edit  ? all keys" if self.from_goal
                            else "a add  ⏎ done  → working  e edit  / find  c cal  w week" + ("  g goals" if GOALS_ON else "") + "  ? all keys")
        put(h - 1, 2, foot, C["accent"] if self.msg else C["dim"])
        s.refresh()

    KEYS = [                                              # (group, [(keys, what)])
        ("move", [("↑ ↓  j k", "up / down"), ("m  ↑↓", "move it: m, arrows, then carry on"), ("⇧↑ ⇧↓  ⌥↑ ⌥↓", "move it one step"), ("PgUp PgDn", "page"),
                  ("Home End", "top / bottom"), ("] [", "next / previous section")]),
        ("change", [("⏎  space", "done (again to undo)"), ("→  l", "into working (max 3)"), ("←", "back to the pile"),
                    ("b", "blocked"), ("1 2 3  + -", "priority"), ("Tab  ⇧Tab", "nest under / un-nest")]),
        ("add & edit", [("a  A", "add  /  add inside"), ("e", "edit"), ("⌫  x", "drop"), ("u  r", "undo / redo"),
                        ("/", "find  (@tag: just that tag)")]),
        ("views", [("t", "home: back to the board"), ("f", "focus"), ("c", "calendar"), ("w", "the week so far")] + ([("g", "goals (same keys: a A ⏎ → e ⌫ u)")] if GOALS_ON else []) + [("?", "these keys"), ("esc", "back a page"), ("q", "quit, from anywhere")]),
        ("when adding", [("! !! !!!", "priority"), ("@word", "tag"), ("^today ^tom ^fri", "due"),
                         ("^3d ^2w", "in 3 days, 2 weeks"), ("^5/12 ^5/12/27", "day/month(/year)"),
                         ("^eom ^eoy ^eojul", "end of month / year"), ("15m 2h", "how long it takes"),
                         ("*weekly *mon *2w", "repeats")]),
    ]

    def draw_cal(self, put, h, w):
        """Month grid. Days with to-dos get a dot; the selected day's to-dos are listed underneath."""
        C, d, today = self.C, self.day, date.today()
        due = {}
        for i in self.items:
            if i.get("due") and i["state"] != "done": due.setdefault(i["due"], []).append(i)
        cw = 5                                              # cell width
        gw = cw * 7; left = max(2, (w - gw) // 2)
        title = f"{calendar.month_name[d.month].lower()} {d.year}"
        y = 2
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
                    late = day < today
                    hot = any(i["pri"] for i in items)
                    dot = "•"                                     # one size for every day, so nothing touches the highlight
                    put(y, x + 3, dot, C["blocked"] if late else C["pri"] if hot else C["next"])
            y += 1
        # the selected day
        y += 1
        label = "today" if d == today else "tomorrow" if d == today + timedelta(1) else f"{DAYS[d.weekday()]} {dmy(d.isoformat())}"
        put(y, left, label, C["accent"] | curses.A_BOLD); y += 1
        todo = self.day_todos(d)
        self.cpick = max(0, min(self.cpick, len(todo) - 1))
        if not todo: put(y, left, "nothing due.", C["dim"])
        for n, i in enumerate(todo[:max(1, h - y - 3)]):
            hot = i["pri"] > 0
            if n == self.cpick: put(y, left - 2, "↕" if self.grab is i else "▍", C["accent"])
            put(y, left, "·", C["next"])
            put(y, left + 2, ("!" * i["pri"] + " " if hot else "") + i["text"], (C["pri"] if hot else 0) | (curses.A_BOLD if n == self.cpick else 0)); y += 1
        foot = ("moving it:  ←→ a day  ↑↓ a week  ·  any other key puts it down  ·  esc put back" if self.grab
                else "←→↑↓ day/week  m move the to-do  tab pick  [ ] month  . today  t home")
        put(h - 1, 2, self.msg or foot, C["accent"] if self.msg else C["dim"])
        self.scr.refresh()

    def draw_week(self, h, w):
        """The look-back: what got done, day by day."""
        lines = week_lines(self.items, self.wk, self.goals if GOALS_ON else ())
        for y, row in enumerate(lines[:h - 4], 2):
            self.put_parts(y, 4, row, w)
        if len(lines) > h - 4: self.scr.addnstr(h - 2, 4, f"… {len(lines) - (h - 4)} more lines", w - 5, self.C["dim"])
        self.scr.addnstr(h - 1, 2, self.msg or "← older  → newer  w/esc back", w - 3, self.C["accent"] if self.msg else self.C["dim"])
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

    def back_to_goals(self):
        """From one goal's to-dos back to the goals page, cursor on that goal."""
        gid, self.from_goal = self.from_goal, None
        self.flt = ""; self.commit(); self.gview = True
        ids = [g["id"] for g in self.goal_order()]
        if gid in ids: self.gcur = ids.index(gid)

    def day_todos(self, d):
        """The open to-dos due on day d, most pressing first (the list under the calendar)."""
        return sorted((i for i in self.items if i.get("due") == d.isoformat() and i["state"] != "done"),
                      key=lambda i: -score(i))

    def logo(self, top, label=None, art=LOGO):
        """Draw the brain centred at row `top`; returns the row below it, or `top` if it doesn't fit."""
        h, w = self.scr.getmaxyx(); aw = max(len(l) for l in art)
        if top + len(art) >= h - 2 or aw + 4 >= w: return top
        left = (w - aw) // 2
        for k, line in enumerate(art):
            self.scr.addnstr(top + k, left, line, w - left - 1, self.C["pink"])
            if "brain" in line:                           # the word itself a touch stronger
                self.scr.addstr(top + k, left + line.index("brain"), "brain", self.C["pink"] | curses.A_BOLD)
        if label: self.scr.addnstr(top + len(LOGO) + 1, max(0, (w - len(label)) // 2), label, w - 1, self.C["pink"] | curses.A_BOLD)
        return top + len(LOGO) + (3 if label else 1)

    def help(self):
        """The keys, grouped by what you're doing: columns side by side, more pages if they don't fit."""
        s, C = self.scr, self.C; h, w = s.getmaxyx()
        s.timeout(-1)                                      # wait for a key, even if opened from focus
        def put(y, x, t, a=0):
            if 0 <= y < h - 1 and x < w - 1: s.addnstr(y, x, t, w - x - 1, a)
        cols, col, used = [], [], 0
        for name, rows in self.KEYS:                       # pack groups top to bottom, then the next column
            need = len(rows) + 2
            if col and used + need > h - 5: cols.append(col); col, used = [], 0
            col.append((name, rows)); used += need
        cols.append(col)
        widths = []                                        # each column as wide as its own keys and words
        for groups in cols:
            kw = max(len(k) for _, rows in groups for k, _ in rows) + 3
            widths.append((kw, kw + max(len(d) for _, rows in groups for _, d in rows) + 4))
        pages, page, x = [], [], 5
        for c, (kw, cw) in zip(cols, widths):
            if page and x + cw - 4 > w - 2: pages.append(page); page, x = [], 5
            page.append((c, kw, x)); x += cw
        pages.append(page)
        for n, page in enumerate(pages):
            s.erase()
            put(1, 3, "▍keys", C["accent"] | curses.A_BOLD)
            if len(pages) > 1: put(1, 11, f"{n + 1}/{len(pages)}", C["dim"])
            for groups, kw, x in page:
                y = 3
                for name, rows in groups:
                    put(y, x, name, C["pink"] | curses.A_BOLD); y += 1
                    for keys, what in rows:
                        put(y, x, keys); put(y, x + kw, what, C["dim"]); y += 1
                    y += 1
            aw = max(len(l) for l in LOGO); lx = w - aw - 3          # the brain against the right edge, as before
            end = page[-1][2] + dict((id(c), cw) for c, (_, cw) in zip(cols, widths))[id(page[-1][0])] - 4
            if n == len(pages) - 1 and lx >= end + 2 and h > len(LOGO) + 6:
                for k, line in enumerate(LOGO): put(3 + k, lx, line, C["pink"])
            last = n == len(pages) - 1
            s.addnstr(h - 1, 3, "any key to go back" if last else "any key for more  ·  esc back", max(0, w - 4), C["dim"])
            s.refresh()
            k = s.get_wch()
            if k == "q": return "q"
            if k == "\x1b" and not last: break

    def run(self):
        self.commit(); self.move(0)
        while True:
            self.draw(); self.msg = ""
            self.scr.timeout(1000 if self.focus else -1)  # focus: redraw every second for the timer
            k = self.key()
            if k is None: continue
            if self.grab and self.grab_keys(k): continue   # moving a to-do: arrows move it, any other key puts it down
            it = self.sel(); page = max(1, self.scr.getmaxyx()[0] - 6)
            if k == "q": return                            # q quits, whatever page you're on
            if k == "\x1b":                                # esc steps back a page
                if self.gview: self.gview = False
                elif self.wk is not None: self.wk = None
                elif self.focus: self.focus = False
                elif self.cal: self.cal = False
                elif self.from_goal and not (self.focus or self.cal): self.back_to_goals()
                elif self.flt: self.flt = ""; self.commit(); self.move(0)
            elif k == curses.KEY_RESIZE: pass
            elif k == "t":                                 # home: the plain board, from anywhere
                self.focus = self.cal = self.gview = False; self.wk = None; self.from_goal = None
                if self.flt: self.flt = ""; self.commit(); self.move(0)
            elif k == "?":
                if self.help() == "q": return
            elif k == "f": self.focus = not self.focus; self.cal = self.gview = False; self.wk = None
            elif k == "c": self.cal = not self.cal; self.focus = self.gview = False; self.wk = None
            elif k == "w": self.wk = None if self.wk is not None else 0; self.focus = self.cal = self.gview = False
            elif k == "g" and not GOALS_ON: pass             # goals are parked
            elif k == "g" and self.from_goal and not self.gview: self.back_to_goals(); self.focus = self.cal = False; self.wk = None
            elif k == "g": self.gview = not self.gview; self.focus = self.cal = False; self.wk = None
            elif self.gview: self.goal_keys(k)
            elif self.wk is not None:
                if k in (curses.KEY_LEFT, "h", "["): self.wk += 1
                elif k in (curses.KEY_RIGHT, "l", "]"): self.wk = max(0, self.wk - 1)
            elif self.cal:
                d, todo = self.day, self.day_todos(self.day)
                step = {"MOVE_LEFT": -1, "MOVE_RIGHT": 1, "MOVE_UP": -7, "MOVE_DOWN": 7}
                if k in step:                              # ⌥ + arrow: move the picked to-do a day / a week
                    if not todo: self.msg = "nothing due that day to move."; continue
                    it = todo[min(self.cpick, len(todo) - 1)]
                    self.snap(); self.day = d + timedelta(step[k]); it["due"] = self.day.isoformat(); self.commit()
                    self.cpick = self.day_todos(self.day).index(it)
                    continue
                if k == "m":                               # pick the day's to-do up to move it
                    if todo: self.pick_up(todo[min(self.cpick, len(todo) - 1)])
                    else: self.msg = "nothing due that day to move."
                    continue
                if k in ("\t", curses.KEY_BTAB):              # pick the next / previous to-do of the day
                    if todo: self.cpick = (self.cpick + (1 if k == "\t" else -1)) % len(todo)
                    continue
                if k == "u": self.step(True); continue
                if k in ("r", "\x12"): self.step(False); continue
                self.cpick = 0
                if k in (curses.KEY_RIGHT, "l"): self.day = d + timedelta(1)
                elif k in (curses.KEY_LEFT, "h"): self.day = d - timedelta(1)
                elif k in (curses.KEY_DOWN, "j"): self.day = d + timedelta(7)
                elif k in (curses.KEY_UP, "k"): self.day = d - timedelta(7)
                elif k in ("]", curses.KEY_NPAGE):
                    nxt = (d.replace(day=1) + timedelta(32)).replace(day=1)
                    self.day = nxt.replace(day=min(d.day, calendar.monthrange(nxt.year, nxt.month)[1]))
                elif k in ("[", curses.KEY_PPAGE):
                    prv = (d.replace(day=1) - timedelta(1)).replace(day=1)
                    self.day = prv.replace(day=min(d.day, calendar.monthrange(prv.year, prv.month)[1]))
                elif k in (".", curses.KEY_HOME): self.day = date.today()
                elif k in ("a", "o"):
                    t = self.prompt(f"add for {dmy(d.isoformat())}  ", show=True)
                    if t and t.strip():
                        new = parse(t); new["due"] = new["due"] or d.isoformat()
                        self.snap(); self.items.append(new); self.commit()
            elif self.focus:
                if k in (" ", "\n", "\r", curses.KEY_ENTER):
                    nows = [i for i in self.items if i["state"] == "now"]
                    if nows: self.set_state(nows[0], "done")
                elif k == "u": self.step(True)
                elif k in ("r", "\x12"): self.step(False)
            elif k == "m": self.pick_up(it)
            elif k in ("MOVE_UP", "MOVE_DOWN") and it:    # ⌥↑ ⌥↓: move it one step straight away
                if self.rows[self.cur][1] == "done": self.msg = "done items stay in the order you finished them."
                else:
                    self.snap()
                    if not self.shift(-1 if k == "MOVE_UP" else 1): self.undo.pop()
            elif k in ("j", curses.KEY_DOWN, "\x0e"): self.move(1)
            elif k in ("k", curses.KEY_UP, "\x10"): self.move(-1)
            elif k in (curses.KEY_NPAGE, "\x04"): self.move(page)
            elif k in (curses.KEY_PPAGE, "\x15"): self.move(-page)
            elif k == curses.KEY_HOME: self.cur = 0; self.move(0)
            elif k == curses.KEY_END: self.cur = len(self.rows); self.move(len(self.rows))
            elif k == "]": self.jump(1)
            elif k == "[": self.jump(-1)
            elif k in ("a", "o", "A", "O"):
                under = it if k in "AO" else None
                if k in "AO" and not under: continue
                pre = self.flt + " " if self.from_goal and not under else ""        # in a goal: its tag already there
                t = self.prompt(f"add inside “{under['text'][:30]}”  " if under else "add  ", pre, show=True)
                if t and t.strip():
                    new = parse(t)
                    if under: new["parent"] = under["id"]
                    self.snap(); self.items.append(new); self.commit()
                    self.cur = next((n for n, r in enumerate(self.rows) if r[0] == "i" and r[2] is new), self.cur)
            elif k == "/":
                t = self.prompt("find  ", self.flt)
                if t is not None: self.flt = t.lower().strip(); self.from_goal = None; self.commit(); self.cur = 0; self.move(0)
            elif k == "u": self.step(True)
            elif k in ("r", "\x12"): self.step(False)
            elif it is None: continue
            elif k in (" ", "\n", "\r", curses.KEY_ENTER): self.set_state(it, "done")
            elif k in ("l", curses.KEY_RIGHT):
                if it["state"] != "now": self.set_state(it, "now")
            elif k == curses.KEY_LEFT and self.from_goal: self.back_to_goals()   # ← out of a goal's to-dos
            elif k in ("h", curses.KEY_LEFT):
                if it["state"] != "open": self.set_state(it, it["state"])   # toggling back = open
            elif k == "b": self.set_state(it, "blocked")
            elif k in ("\t", curses.KEY_BTAB, ">", "<"):
                me = self.rows[self.cur]
                if k in ("\t", ">"):                           # nest under the item above at my level
                    above = None
                    for r in reversed(self.rows[:self.cur]):
                        if r[0] != "i": continue
                        if r[3] < me[3]: break
                        if r[3] == me[3]: above = r[2]; break
                    if not above: self.msg = "nothing above to nest under."; continue
                    self.snap(); it["parent"] = above["id"]
                else:
                    if not it.get("parent"): continue
                    up = next((i for i in self.items if i["id"] == it["parent"]), None)
                    self.snap(); it["parent"] = up.get("parent") if up else None
                self.commit(); self.cur = next(n for n, r in enumerate(self.rows) if r[0] == "i" and r[2] is it)
            elif isinstance(k, str) and k in "123+=-_" and len(k) == 1:
                self.snap()
                if k in "123": it["pri"] = 0 if it["pri"] == int(k) else int(k)
                else: it["pri"] = max(0, min(3, it["pri"] + (1 if k in "+=" else -1)))
                self.commit(); self.cur = next(n for n, r in enumerate(self.rows) if r[0] == "i" and r[2] is it)
            elif k in ("x", "d", "\x7f", "\b", curses.KEY_BACKSPACE, curses.KEY_DC):
                fam = family(self.items, it)
                self.snap(); self.items = [i for i in self.items if i not in fam]
                self.commit(); self.move(0)
                self.msg = f"dropped{f' with {len(fam) - 1} inside' if len(fam) > 1 else ''}. u to undo."
            elif k == "e":
                raw = ("!" * it["pri"] + " " if it["pri"] else "") + it["text"] + "".join(f" @{t}" for t in it["tags"]) \
                      + (f" ^{dmy(it['due'])}" if it["due"] else "") + (f" {it['est']}m" if it.get("est") else "") \
                      + (f" *{every_words(it['every'])}" if it.get("every") else "")
                t = self.prompt("edit  ", raw, show=True)
                if t and t.strip():
                    self.snap(); new = parse(t)
                    for f in ("text", "pri", "tags", "due", "est", "every"): it[f] = new[f]
                    self.commit()


def main():
    args = sys.argv[1:]
    if not args:
        os.environ.setdefault("ESCDELAY", "25")  # snappy esc
        curses.wrapper(lambda s: App(s).run())
    elif args == ["ls"]:
        print_board(load())
    elif args[0] == "week" and len(args) <= 2 and (len(args) == 1 or args[1].isdigit()):
        print()
        for row in week_lines(load(), int(args[1]) if len(args) > 1 else 0, load_goals() if GOALS_ON else ()):
            print("  " + "".join(t for t, _ in row))
        print()
    elif args == ["goals"] and not GOALS_ON:
        print("\n  goals are parked for now.\n")
    elif args == ["goals"]:
        items, goals = load(), load_goals()
        if not goals: print("\n  no goals yet. open t and press g, then a to add one.\n")
        for g in [g for g in goals if not g.get("done_at")]:
            opened, done, last = goal_stats(items, g)
            print(f"\n  {g['name']}  @{g['tag']}  ({len(opened)} open, {done} done"
                  + (f", last {last}d ago)" if last is not None else ")"))
            for i in opened[:3]: print(f"      · {i['text']}")
        for g in [g for g in goals if g.get("done_at")]:
            print(f"\n  ✓ {g['name']}  achieved {dmy(date.fromtimestamp(g['done_at']).isoformat())}")
        print()
    elif args[0] in ("-h", "--help", "help"):
        print(__doc__.strip())
    else:
        items = load(); new = parse(" ".join(args)); items.append(new); save(items)
        print(f"  + {new['text']}  → {LABEL[section(new)]}")

if __name__ == "__main__":
    main()
