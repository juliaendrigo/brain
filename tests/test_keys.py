"""The full-screen app, driven with real keys in a pretend terminal; then we read what it saved."""
import fcntl, json, os, pty, select, struct, sys, tempfile, termios, time, unittest
from datetime import date, timedelta
from pathlib import Path

BRAIN = Path(__file__).resolve().parent.parent / "brain.py"
UP, DOWN, RIGHT, LEFT, ESC, ENTER = "\x1b[A", "\x1b[B", "\x1b[C", "\x1b[D", "\x1b", "\r"
OPT_DOWN, OPT_RIGHT, TAB, SHIFT_TAB, CTRL_U = "\x1b[1;3B", "\x1b[1;3C", "\t", "\x1b[Z", "\x15"
TODAY = date.today()


def item(text, **kw):
    return {"id": text[:8], "created": time.time(), "state": "open", "pri": 0, "tags": [], "due": None,
            "every": None, "text": text, **kw}


class Keys(unittest.TestCase):
    def setUp(self):
        self.home = tempfile.mkdtemp()
        self.db = Path(self.home, ".local/share/brain/todos.json")
        self.db.parent.mkdir(parents=True)

    def todos(self, *items):
        """Write a list to start from (or, with nothing given, read back what brain saved, by text)."""
        if items: self.db.write_text(json.dumps(list(items))); return
        return {i["text"]: i for i in json.loads(self.db.read_text())}

    def press(self, *keys, args=(), size=(30, 100)):
        """Open brain, press each key (a short pause after each, as a person would), then q."""
        pid, fd = pty.fork()
        if pid == 0:
            fcntl.ioctl(0, termios.TIOCSWINSZ, struct.pack("HHHH", *size, 0, 0))
            os.environ.update(HOME=self.home, TERM="xterm-256color", TERM_PROGRAM="test")
            os.execv(sys.executable, [sys.executable, str(BRAIN), *args])
        out = b""
        def pump(secs):
            nonlocal out
            end = time.time() + secs
            while time.time() < end:
                if select.select([fd], [], [], 0.02)[0]:
                    try: out += os.read(fd, 65536)
                    except OSError: return
        for _ in range(150):                               # wait for the first screen
            pump(0.02)
            if out: break
        pump(0.1)
        for k in (*keys, "q"):
            os.write(fd, k.encode()); pump(0.3 if k == ESC else 0.05)   # a lone esc, then a key at once, reads as ⌥+key
        for _ in range(250):                               # q should quit promptly
            if os.waitpid(pid, os.WNOHANG)[0]: break
            pump(0.02)
        else:
            os.kill(pid, 9); os.waitpid(pid, 0); self.fail("brain didn't quit on q")
        self.assertNotIn(b"Traceback", out, out.decode(errors="replace")[-2000:])
        return out

    def test_add_edit_cancel_complete(self):
        self.todos(item("seed", tags=["family"]))
        self.press("a", "call mum !! @family ^tom" + ENTER,
                   "a", "never mind", ESC,
                   "a", "visit @fa" + TAB + ENTER)
        t = self.todos()
        self.assertEqual(sorted(t), ["call mum", "seed", "visit"])                  # esc added nothing
        self.assertEqual((t["call mum"]["pri"], t["call mum"]["tags"]), (2, ["family"]))
        self.assertEqual(t["call mum"]["due"], (TODAY + timedelta(1)).isoformat())
        self.assertEqual(t["visit"]["tags"], ["family"])                            # tab completed the tag
        self.press("e", CTRL_U + "ring mum @family" + ENTER)                        # cursor is on call mum
        self.assertEqual(self.todos()["ring mum"]["due"], None)

    def test_edit_keeps_an_overdue_date_and_resets_a_repeats_day(self):
        late = (TODAY - timedelta(10)).isoformat()
        self.todos(item("late", due=late), item("rent", due=(TODAY + timedelta(40)).isoformat(), every="1m", anchor=31))
        self.press("e", " x" + ENTER)
        self.assertEqual(self.todos()["late x"]["due"], late)                       # not a year later
        self.press(DOWN, "e", CTRL_U + "rent ^15 *monthly" + ENTER)
        self.assertNotIn("anchor", self.todos()["rent"])                            # repeats on the 15th now

    def test_working_cap_blocked_priority(self):
        self.todos(*[item(n) for n in "abcd"])
        self.press(RIGHT, DOWN, RIGHT, DOWN, RIGHT, DOWN, RIGHT, "b", "2", "2", "3")
        t = self.todos()
        self.assertEqual([t[n]["state"] for n in "abcd"], ["now", "now", "now", "blocked"])   # 3 is plenty
        self.assertEqual(t["d"]["pri"], 3)                                                  # 2 again cleared it
        self.press(LEFT)                                                            # ← back to the pile
        self.assertEqual(self.todos()["a"]["state"], "open")

    def test_tick_undo_redo_drop_across_runs(self):
        self.todos(item("trip"), item("pack", parent="trip"))
        self.press(ENTER)
        self.assertEqual({i["state"] for i in self.todos().values()}, {"done"})       # the nest with it
        self.press("u", "r", "u", "\x7f")                                           # undo history survives a restart; ⌫ drops
        self.assertEqual(self.todos(), {})
        self.press("u")
        self.assertEqual({i["state"] for i in self.todos().values()}, {"open"})

    def test_nest_unnest_move(self):
        self.todos(item("a"), item("b"), item("c"))
        self.press(DOWN, TAB)
        self.assertEqual(self.todos()["b"].get("parent"), "a")
        self.press(DOWN, SHIFT_TAB, OPT_DOWN)
        t = self.todos()
        self.assertIsNone(t["b"].get("parent"))
        self.assertEqual(sorted(t, key=lambda n: t[n]["rank"]), ["a", "c", "b"])

    def test_search_then_tick(self):
        self.todos(item("milk @shop"), item("taxes"))
        self.press("/", "tax" + ENTER, ENTER)
        self.assertEqual(self.todos()["taxes"]["state"], "done")
        self.assertEqual(self.todos()["milk @shop"]["state"], "open")

    def test_focus_and_calendar(self):
        self.todos(item("essay", state="now", now_at=1), item("bins", due=TODAY.isoformat()))
        self.press("f", ENTER, ESC, "c", OPT_RIGHT, "a", "dentist" + ENTER)
        t, tom = self.todos(), (TODAY + timedelta(1)).isoformat()
        self.assertEqual(t["essay"]["state"], "done")                               # ⏎ in focus
        self.assertEqual((t["bins"]["due"], t["dentist"]["due"]), (tom, tom))       # ⌥→ moved it; a added there

    def test_tick_off_from_the_calendar(self):
        self.todos(item("bins", due=TODAY.isoformat(), every="1w"), item("form", due=TODAY.isoformat()))
        saved = lambda: json.loads(self.db.read_text())
        done = lambda: [i["text"] for i in saved() if i["state"] == "done"]
        self.press("c", ENTER)                                                       # ⏎ ticks off the picked one
        self.assertEqual(len(done()), 1)
        self.press("c", ENTER, ENTER)                                                # ⏎ again: back on, then off
        self.assertEqual(len(done()), 1)
        before = len(saved())
        self.press("c", RIGHT * 14, ENTER)                                           # a later repeat: left alone
        self.assertEqual((len(saved()), len(done())), (before, 1))

    def test_tick_off_ahead_from_the_calendar(self):
        sunday = TODAY + timedelta(6 - TODAY.weekday())
        far = TODAY + timedelta(30)
        self.todos(item("vacuum", due=sunday.isoformat(), every="sun"),
                   item("rent", due=far.isoformat(), every="1m"), item("dentist", due=far.isoformat()))
        saved = lambda: {i["text"]: i for i in json.loads(self.db.read_text()) if i["state"] == "done"}
        self.press("c", RIGHT * (sunday - TODAY).days, ENTER)                      # this week's repeat: yes
        self.assertIn("vacuum", saved())
        self.press("c", *[RIGHT] * 30, ENTER)                                       # a month off: the monthly
        self.assertNotIn("rent", saved())                                           # repeat (listed first) can't
        self.press("c", *[RIGHT] * 30, TAB, ENTER)                                  # but the one-off can
        self.assertIn("dentist", saved())

    def test_calendar_add_on_a_day_and_done_stays_put(self):
        self.todos(item("ran", state="done", done_at=time.time(), due=TODAY.isoformat()))
        self.press("c", OPT_RIGHT)                                                  # a ticked-off one: stays (no crash)
        self.assertEqual(self.todos()["ran"]["due"], TODAY.isoformat())
        later = TODAY + timedelta(3)
        self.press("c", *[RIGHT] * 3, "a", "bins *weekly" + ENTER, "a", "rent ^tom *monthly" + ENTER)
        t = self.todos()
        self.assertEqual(t["bins"]["due"], later.isoformat())                       # a repeat starts on the picked day
        self.assertEqual(t["rent"]["due"], (TODAY + timedelta(1)).isoformat())       # unless a date was typed

    def test_focus_in_the_shell(self):
        self.todos(item("essay", state="now"))
        self.press("1", args=["focus"])
        self.assertEqual(self.todos()["essay"]["state"], "done")

    def test_exact_colours_and_the_terminals_own_back_after(self):
        self.todos(item("a"))
        out = self.press()
        self.assertIn(b"\x1b]4;235;rgb:28/28/28;", out)                             # gruvbox, whatever the theme
        self.assertGreater(out.rfind(b"\x1b]104;235;"), out.rfind(b"\x1b]4;"))        # handed back on the way out

    def test_every_page_and_a_tiny_window(self):
        self.todos(item("a", due=TODAY.isoformat()), item("b", state="done", done_at=time.time()))
        self.press("?", ESC, "w", LEFT, RIGHT, "c", "]", "[", ".", "f", "s", "s", "t", "j", "k")
        self.press("a", "j", "c", size=(8, 30))                                   # too small: a calm note, no crash


if __name__ == "__main__":
    unittest.main()
