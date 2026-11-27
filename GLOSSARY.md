# brain

A calm to-do list for one person, used in the terminal.

## Language

**To-do**:
One thing to do, written as a line on the board.
_Avoid_: task, item, thing

**Section**:
One of the groups a **To-do** sits in on the board: **Working**, **Next**, blocked, **Idle** or done.

**Working**:
The **Section** for the **To-dos** you're on right now. It never holds more than three.
_Avoid_: now

**Focus**:
The view showing only the **Working** **To-dos**, in order: the first one is the one you finish next.
_Avoid_: zen mode

**Next**:
The **Section** for open **To-dos** due within the next 7 days, or already overdue.

**Idle**:
The **Section** for open **To-dos** that aren't due within the next 7 days: they're at peace.
_Avoid_: later

**Nest**:
The **To-dos** placed under the same parent **To-do**, shown indented beneath it.
_Avoid_: subtasks, children

**Move**:
Changing a **To-do**'s place. On the board that's its place among its neighbours: within its own **Section**, or within its **Nest** if it has a parent, never into another one, and a moved parent carries its whole **Nest**. In the calendar it's moving the **To-do** to another day: a **To-do** in **Working** leaves it and goes wherever its new day puts it, while a blocked one stays blocked until you unblock it.
_Avoid_: reorder, reschedule, shift, drag, pick up

**Hand order**:
The order you've set by **Move**s. Within a **Section** or **Nest**, **To-dos** in hand order come before the **Automatic order**. A **To-do** loses its place in hand order when it changes **Section**.

**Automatic order**:
The order brain gives **To-dos** you haven't placed by hand: **Next** by due date, **Idle** by priority, and done with the newest finished on top.
_Avoid_: score, ranking
