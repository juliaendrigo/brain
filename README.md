# brain

A calm to-do list that lives in the terminal. Type `t` to open it.

## Install (Mac)

Open **Terminal** (⌘ Space, type "Terminal", Enter) and paste these two lines, one at a time:

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
```

Close Terminal, open it again, then:

```bash
uv tool install git+https://github.com/juliaendrigo/brain
```

That's it. Type `t` and press Enter.

**To update later:** `uv tool upgrade brain-todo`

## Using it

| Key | What it does |
|---|---|
| `a` | add a to-do |
| `↑` `↓` | move up and down |
| `Enter` | tick it off (again to untick) |
| `→` | start working on it (up to 3 at once) |
| `←` | put it back on the pile |
| `e` | edit |
| `m` then `↑` `↓` | move the to-do: `m` picks it up, the arrows move it, and the next other key puts it down (`esc` puts it back) |
| `⇧↑` `⇧↓` (or `⌥↑` `⌥↓`) | move the to-do one step. In the calendar `⇧` + arrows move it a day / a week |
| `⌫` | delete |
| `u` / `r` | undo / redo (remembered after you quit) |
| `/` | search (`/@garden` finds just that tag) |
| `c` | calendar (`m` then arrows moves the day's to-do by day / week; `tab` picks which) |
| `w` | look back at the week: what you finished, day by day |
| `t` | home: back to the board from anywhere |
| `f` | focus mode: just what you're working on, with a timer for each (red once it runs past its `15m` / `1h` estimate) |
| `?` | all the keys |
| `q` | quit |

### If Shift + arrows don't move things

Most terminals send Shift + arrows to programs as they are. If yours doesn't (nothing
moves when you press `⇧↑`), set it once. In Terminal.app: Terminal → Settings → Profiles →
Keyboard, click `+`, pick **Cursor Up** with the **Shift** modifier, set the action to
**Send Text** and type `\033[1;2A`. Same for **Cursor Down** `\033[1;2B`, **Cursor Left**
`\033[1;2D` and **Cursor Right** `\033[1;2C`. `m` then the arrows works without any setup.

### Shortcuts when adding

Type these anywhere in the text:

| Type | Means |
|---|---|
| `!` `!!` `!!!` | important, more important, most important |
| `@garden` | a tag, so you can search for it |
| `^today` `^tom` `^fri` | due today, tomorrow, Friday |
| `^3d` `^2w` | due in 3 days, 2 weeks |
| `^5/12` | due 5 December (day/month) |
| `^eom` `^eoy` | due end of the month, end of the year |
| `15m` `2h` | how long it'll take |
| `*daily` `*weekly` `*monthly` `*mon` `*2w` | repeats: tick it off and the next one appears |

Example: `call the plumber ! ^fri @house 10m`

While you type, the bottom line shows how it was understood (`→ next  fri 4/12  @house  10m`),
and anything it couldn't read is shown in red with a `?`.

You can also add from the command line without opening it: `t buy milk ^tom`
print the list with `t ls`, and see your week with `t week` (`t week 1` for last week).

Your list is saved on your own computer in `~/.local/share/brain/todos.json`.
Once a day, before the first change, a copy of it is kept as `todos.json.bak` next to it.
