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
| `n` | note: write or edit a note on the to-do (esc saves). To-dos with a note show ✎ |
| `K` `J` (or `⌥↑` `⌥↓`) | move the to-do itself up / down |
| `⌫` | delete |
| `u` / `r` | undo / redo (remembered after you quit) |
| `/` | search (`/@garden` finds just that tag) |
| `c` | calendar (`H` `J` `K` `L` or `⌥` + arrows move the day's to-do, `tab` picks which) |
| `w` | look back at the week: what you finished, day by day |
| `g` | goals: the bigger things you're working towards, and the to-dos moving each one |
| `t` | home: back to the board from anywhere |
| `f` | focus mode: just what you're working on |
| `?` | all the keys |
| `q` | quit |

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

### Goals

Press `g`, then `a` to add a goal with a tag, e.g. `run a marathon @marathon`.
Every to-do tagged `@marathon` then counts towards it. The goals page shows how
many are open and done, when you last moved it, and the next few to-dos.
The same keys as the board work here: `A` adds a to-do inside the selected goal,
`⏎` marks it achieved (it moves to an "achieved" list that stays), `→` shows just its
to-dos, `e` edits it, `⌫` drops it (`u` undoes), and `⌥↑` `⌥↓` reorder.

Your list is saved on your own computer in `~/.local/share/brain/todos.json`.
