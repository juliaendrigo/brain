<p align="center"><img src=".github/brain.svg" alt="brain: a calm to-do list for your terminal" width="100%"></p>

# brain

A calm to-do list for your terminal.

Type `t` and your list is there: what you're working on, what's coming up this week, and
everything else resting until it's due. Add things in plain words (`call mum ^fri @family`),
work on up to three at a time, and when you need to concentrate, work on them in focus mode 
with a timer or countdown.

```
▍brain  ● 1 working  ● 3 next  ● 2 idle

working 1
▍ ● write the report                                @work  today
next 3
  · !! call mum                                     @family  tom
  · send the form                                @money  2d late
  · dentist appt                                    @health  wed
idle 2
  · plan hike 
  · buy new ssd                                         @homelab
```

## Install

It's a single Python file with no dependencies, works on macOS and Linux.

**Homebrew** (Mac). Ready-built, so no dev tools needed:

```bash
brew tap juliaendrigo/brain https://github.com/juliaendrigo/brain
brew trust juliaendrigo/brain
brew install brain
```

**[uv](https://docs.astral.sh/uv/)** (Mac or Linux):

```bash
uv tool install git+https://github.com/juliaendrigo/brain
```

**[pipx](https://pipx.pypa.io)** (Mac or Linux):

```bash
pipx install git+https://github.com/juliaendrigo/brain
```

**No installer**: download the one file and make it a command:

```bash
mkdir -p ~/.local/bin
curl -fsSL https://raw.githubusercontent.com/juliaendrigo/brain/main/brain.py -o ~/.local/bin/t
chmod +x ~/.local/bin/t
```

Then type `t` (or `brain`, except with the no-installer way). brain greets you and helps you add your first to-do.

**Updating:** `brew upgrade brain`, `uv tool upgrade brain`, `pipx upgrade brain`, or run the `curl` line
again. **Uninstalling** leaves your list where it is, in `~/.local/share/brain`.

## How it works

Your to-dos sit in a 5 sections:

- **working**: what you're on right now. Never more than three.
- **next**: anything due in the next 7 days, or overdue.
- **blocked**: waiting on something.
- **idle**: everything else, at peace until it's due.
- **done**: ticked off this week.

`a` adds, `⏎` ticks off, `→` starts working on it, `⌥↑` `⌥↓` move it, `/` searches,
`c` opens the calendar, `f` is focus mode, `w` looks back at the last 7 days.
`?` shows every key (scroll it with the arrows); every page's bottom bar shows the keys to the others.

### Adding

Type these anywhere in a to-do:

| Type | Means |
|---|---|
| `!` `!!` `!!!` | priority |
| `@garden` | a tag (`/@garden` finds just that tag) |
| `^today` `^tom` `^fri` `^3d` `^2w` | due date |
| `^5` `^5/12` `^5/12/27` | day / month / year, always the next one to come |
| `^eom` `^eoy` `^eojul` | end of this month / year / July |
| `*daily` `*weekly` `*monthly` `*mon` `*2w` | repeats: tick it off and the next one appears |

The line under what you're typing shows how it was read, so a typo never quietly becomes
part of the text.

### Focus

`f` shows only what you're working on. `s` starts and stops a timer. 
Type a number of minutes and press `s` for a countdown.

### From the shell

```bash
t 'water plants *weekly'     # add (quote it if it has * or !)
t ls                         # print the board
t week                       # what you finished in the last 7 days
t focus 25                   # a focus timer right in the shell (t focus: counts up);
                             # press 1 2 3 to tick off, s to pause, q to stop
t help                       # every command and key
t focus                      # start focus mode w/ timer
t focus 25                   # start focus mode w/ 25' countdown 
```

## Option + arrows in Terminal.app

brain moves to-dos with `⌥↑` and `⌥↓`. Most terminals send those keys as they are.
Apple's Terminal needs one small setting: brain offers to switch it on the first time you
open it there, or run `t setup` any time.

## Your data

Your list lives in `~/.local/share/brain/todos.json`, on your own computer.

- **Backups:** before the first change of each day, brain keeps a copy in `backups/` next to
  it, and keeps the last 7.
- **Damaged list:** if the file can't be read, brain stops and points you to those backups.
  It never overwrites the file.
- **Two windows:** you can have brain open in two windows, or add from the shell while it's
  open, without losing anything.

## Licence

MIT
