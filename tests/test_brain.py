"""brain's logic, its file on disk, and the shell commands. Run: python3 -m unittest"""
import json, os, stat, subprocess, sys, tempfile, time, unittest
from datetime import date
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
os.environ["HOME"] = tempfile.mkdtemp()            # before import: brain never sees your real list
sys.path.insert(0, str(ROOT))
import brain  # noqa: E402

D = date


def frozen(y, m, d):
    """Freeze brain's today()."""
    class Today(date):
        @classmethod
        def today(cls): return cls(y, m, d)
    return mock.patch.object(brain, "date", Today)


def item(text="x", **kw):
    return {"id": text, "created": 0.0, "state": "open", "pri": 0, "tags": [], "due": None, "every": None,
            "text": text, **kw}


class Dates(unittest.TestCase):
    def setUp(self):
        f = frozen(2026, 12, 2); f.start(); self.addCleanup(f.stop)    # a Wednesday

    def test_due(self):
        for tok, want in [("today", D(2026, 12, 2)), ("tom", D(2026, 12, 3)), ("fri", D(2026, 12, 4)),
                          ("wed", D(2026, 12, 9)), ("3d", D(2026, 12, 5)), ("2w", D(2026, 12, 16)),
                          ("eom", D(2026, 12, 31)), ("eoy", D(2026, 12, 31)), ("eojul", D(2027, 7, 31)),
                          ("2", D(2026, 12, 2)), ("1", D(2027, 1, 1)), ("1/12", D(2027, 12, 1)),
                          ("5/12/27", D(2027, 12, 5)), ("29/2", D(2028, 2, 29)), ("2027-03-04", D(2027, 3, 4)),
                          ("wedding", None), ("31/11", None), ("13/13", None), ("0", None)]:
            with self.subTest(tok): self.assertEqual(brain.parse_due(tok), want)

    def test_day_missing_from_this_month(self):
        with frozen(2026, 11, 29):                  # November has no 31st: the next month that does
            self.assertEqual(brain.parse_due("31"), D(2026, 12, 31))
        with frozen(2027, 1, 31):
            self.assertEqual(brain.parse_due("30"), D(2027, 3, 30))

    def test_repeats(self):
        for tok, want in [("weekly", "1w"), ("fortnightly", "2w"), ("Monday", "mon"), ("3d", "3d"),
                          ("0d", None), ("sometimes", None)]:
            with self.subTest(tok): self.assertEqual(brain.parse_every(tok), want)
        for every, base, anchor, want in [
                ("1w", D(2026, 11, 1), None, D(2026, 12, 6)),         # an old one catches up past today
                ("1m", D(2027, 1, 31), 31, D(2027, 2, 28)),           # a 31st in February…
                ("1m", D(2027, 2, 28), 31, D(2027, 3, 31)),           # …and back to the 31st
                ("1y", D(2028, 2, 29), 29, D(2029, 2, 28)),
                ("wed", D(2026, 12, 2), None, D(2026, 12, 9))]:       # never today
            with self.subTest(every): self.assertEqual(brain.next_due(every, base, anchor), want)
        for every in ["1d", "2w", "1m", "1y", "mon", "wed"]:
            self.assertGreater(brain.next_due(every, D(2025, 1, 31)), D(2026, 12, 2))

    def test_weekday_repeat_due_on_another_day(self):
        """^tue *mon: the weeks ahead show on Mondays, where ticking it off puts the next one."""
        it = item("call", every="mon", due="2026-12-01")                  # a Tuesday
        self.assertEqual(brain.repeat_dates(it, D(2026, 12, 21)), [D(2026, 12, 7), D(2026, 12, 14), D(2026, 12, 21)])
        self.assertEqual(brain.first_due("fri", D(2026, 12, 3)), D(2026, 12, 4))   # from a picked day
        self.assertEqual(brain.first_due("1w", D(2026, 12, 3)), D(2026, 12, 3))

    def test_repeat_dates_ahead(self):
        """The calendar shows a repeat's later dates, from its due date on (not only the next one)."""
        end = D(2027, 1, 31)
        weekly = item("bins", every="1w", due="2026-12-04")
        self.assertEqual(brain.repeat_dates(weekly, D(2026, 12, 31)),
                         [D(2026, 12, 11), D(2026, 12, 18), D(2026, 12, 25)])
        mondays = item("gym", every="mon", due="2026-12-07")
        self.assertEqual(brain.repeat_dates(mondays, D(2026, 12, 28))[-1], D(2026, 12, 28))
        fortnight = item("plants", every="2w", due="2026-12-02")
        self.assertEqual(brain.repeat_dates(fortnight, D(2026, 12, 31)), [D(2026, 12, 16), D(2026, 12, 30)])
        rent = item("rent", every="1m", due="2026-12-31", anchor=31)     # a 31st: Feb 28th, back to the 31st
        self.assertEqual(brain.repeat_dates(rent, D(2027, 3, 31)), [D(2027, 1, 31), D(2027, 2, 28), D(2027, 3, 31)])
        late = item("form", every="1w", due="2026-11-25")                # overdue: the weeks after still show
        self.assertIn(D(2026, 12, 9), brain.repeat_dates(late, end))
        self.assertEqual(brain.repeat_dates(item("once", due="2026-12-04"), end), [])
        self.assertEqual(brain.repeat_dates(item("no date", every="1w"), end), [])

    def test_parse(self):
        it = brain.parse("call mum ^fri @Family !!")
        self.assertEqual((it["text"], it["pri"], it["tags"], it["due"]), ("call mum", 2, ["family"], "2026-12-04"))
        self.assertEqual(brain.parse("p3 x")["pri"], 3)
        self.assertEqual(brain.parse("go ^wedding !!!!")["text"], "go ^wedding !!!!")      # unread words stay
        self.assertEqual(brain.parse("bins *mon")["due"], "2026-12-07")                     # repeat starts on its day
        self.assertEqual(brain.unread("a ^wedding *sometimes ^fri"), ["^wedding", "*sometimes"])

    def test_board(self):
        now = time.mktime(brain.date.today().timetuple()) + 9 * 3600    # 9am on the frozen today
        items = [item("idle", due="2026-12-20"), item("tom", due="2026-12-03"), item("late", due="2026-11-30"),
                 item("on", state="now"), item("done", state="done", done_at=now),
                 item("yesterday", state="done", done_at=now - 86400),      # done shows only today's
                 item("old", state="done", done_at=now - 8 * 86400), item("urgent", pri=3),
                 item("kid", parent="idle", tags=["shop"])]
        shape = [(r[1], r[2]) if r[0] == "h" else r[2]["text"] for r in brain.board(items)]
        self.assertEqual(shape, [("now", 1), "on", ("next", 2), "late", "tom",
                                 ("later", 2), "urgent", "idle", "kid", ("done", 1), "done"])
        self.assertEqual([r[2]["text"] for r in brain.board(items, "@shop") if r[0] == "i"], ["idle", "kid"])
        self.assertEqual(brain.board(items, "@sho"), [])                 # @tag: the exact tag only

    def test_tick(self):
        it = item("water", every="1w", due="2026-12-02")
        items = brain.tick([it], it)
        self.assertEqual((it["state"], items[1]["due"]), ("done", "2026-12-09"))
        self.assertEqual(brain.tick(items, it, done=False), [it])          # un-ticking takes the next one back
        p, k = item("trip"), item("pack", parent="trip")
        items = brain.tick([p, k], p)
        self.assertEqual(k["state"], "done")                              # a nest is ticked with it
        brain.tick(items, k, done=False)
        self.assertEqual(p["state"], "open")                              # an open to-do can't sit in a done one

    def test_repeat_inside_a_ticked_nest_stays_visible(self):
        p, k = item("trip"), item("water", parent="trip", every="1w", due="2026-12-02")
        items = brain.tick([p, k], p)
        nxt = items[-1]
        self.assertEqual((nxt["text"], nxt.get("parent")), ("water", None))
        self.assertIn(nxt, [r[2] for r in brain.board(items) if r[0] == "i" and r[1] != "done"])

    def test_text_width(self):
        self.assertEqual(brain.clip("hello world", 6), "hello…")
        self.assertEqual(brain.clip("日本語テキスト", 5), "日本…")          # wide characters count double
        wide = brain.nav_bar("a add", "cal", 80)                                   # keys left, every page right
        self.assertEqual(wide[0], (2, "a add", "hint"))
        self.assertEqual([t for _, t, _ in wide[1:]], ["t home", "f focus", "c cal", "w week", "? keys"])
        self.assertEqual([k for _, t, k in wide if t == "c cal"], ["here"])
        self.assertEqual(wide[-1][0] + len("? keys"), 80 - 3)                     # flush right
        narrow = brain.nav_bar("a add", "home", 30)                               # narrow: the keys go first
        self.assertNotIn("hint", [k for _, _, k in narrow])
        self.assertTrue(all(x + len(t) <= 30 for x, t, _ in narrow))


class Logo(unittest.TestCase):
    def test_dots_drawn_at_their_columns_and_blank_braille_never_sent(self):
        # old ncurses drops blank braille in some terminals (Ghostty), sliding the stem to the left
        drawn = {}
        class Screen:
            def getmaxyx(self): return 40, 100
            def addnstr(self, y, x, text, n, attr=0): drawn.update({(y, x + i): ch for i, ch in enumerate(text)})
            addstr = lambda self, y, x, text, attr=0: self.addnstr(y, x, text, len(text))
        app = object.__new__(brain.App); app.scr, app.C = Screen(), {"pink": 0}
        for art, word in [(brain.LOGO, "brain"), (brain.logo_with("12:34", base=brain.BRAIN_FRAMES[3]), "12:34")]:
            drawn.clear(); app.logo(5, art=art, word=word)
            self.assertNotIn("⠀", drawn.values())
            left = (100 - max(len(l) for l in art)) // 2
            want = {(5 + r, left + c): ch for r, line in enumerate(art) for c, ch in enumerate(line) if ch != "⠀"}
            self.assertEqual(drawn, want)


class Storage(unittest.TestCase):
    def setUp(self):
        self.d = Path(tempfile.mkdtemp()) / "brain"
        for name, f in [("DB", "todos.json"), ("BACKUPS", "backups")]:
            p = mock.patch.object(brain, name, str(self.d / f)); p.start(); self.addCleanup(p.stop)

    def test_round_trip_and_no_temp_files(self):
        self.assertEqual(brain.load(), [])
        items = [item("café ☕", tags=["ü"])]
        brain.save(items); brain.save(items)
        self.assertEqual(brain.load(), items)
        self.assertEqual(sorted(os.listdir(self.d)), ["backups", "todos.json"])

    def test_damaged_list_is_never_touched(self):
        self.d.mkdir()
        for bad in [b"{half", b'{"a": 1}', b"\xff\xfe"]:
            (self.d / "todos.json").write_bytes(bad)
            with self.assertRaises(brain.Damaged): brain.load()
            self.assertEqual((self.d / "todos.json").read_bytes(), bad)

    def test_damaged_while_open_is_not_saved_over(self):
        """A list that breaks while brain is open (a bad hand edit): commit leaves it alone."""
        self.d.mkdir(); (self.d / "todos.json").write_bytes(b"{half")
        app = brain.App.__new__(brain.App)
        app.items, app.undo, app.redo, app.msg, app.flt = [item("new")], [], [], "", ""
        brain.App.commit(app)
        self.assertEqual((self.d / "todos.json").read_bytes(), b"{half")
        self.assertIn("won't save over it", app.msg)

    def test_backups(self):
        (self.d / "backups").mkdir(parents=True)
        for day in range(1, 10): (self.d / "backups" / f"todos-2026-11-{day:02d}.json").write_text("[]")
        with frozen(2026, 12, 2):
            brain.save([item("morning")]); brain.save([item("later")]); brain.save([item("evening")])
        kept = sorted(os.listdir(self.d / "backups"))
        self.assertEqual((len(kept), kept[-1]), (7, "todos-2026-12-02.json"))
        self.assertEqual(json.loads((self.d / "backups" / kept[-1]).read_text())[0]["text"], "morning")


class Shell(unittest.TestCase):
    def setUp(self):
        self.home = Path(tempfile.mkdtemp())
        self.db = self.home / ".local/share/brain/todos.json"

    def t(self, *args):
        env = {**os.environ, "HOME": str(self.home), "TERM_PROGRAM": "test"}
        return subprocess.run([sys.executable, str(ROOT / "brain.py"), *args], capture_output=True, text=True, env=env)

    def test_add_ls_week_help(self):
        r = self.t("call", "mum", "!!", "@family", "^tom", "^wedding")
        self.assertIn("+ call mum ^wedding  → next", r.stdout)
        self.assertIn("couldn't read ^wedding", r.stdout)
        self.assertEqual(stat.S_IMODE(os.stat(self.db).st_mode), 0o600)   # private to you
        self.assertIn("!! call mum ^wedding  @family  tom", self.t("ls").stdout)
        self.assertIn("0 done", self.t("week").stdout)
        self.assertIn("when adding", self.t("help").stdout)

    def test_damaged_list_stops(self):
        self.db.parent.mkdir(parents=True); self.db.write_text("{half")
        r = self.t("new thing")
        self.assertEqual((r.returncode, self.db.read_text()), (1, "{half"))
        self.assertIn("can't read your list", r.stderr)


if __name__ == "__main__":
    unittest.main()
