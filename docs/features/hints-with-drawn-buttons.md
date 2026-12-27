# Hints with drawn buttons

Requested by the developer on 2026-12-22: redo **all** the hints. Instead of running text, drawings that really look like the
controller buttons, with their colors on the Xbox controller: A green, B red, X blue and Y yellow. The developer thinks SVGs
will be needed. **A note, not an approved plan.**

Stressed again on 2026-12-23, while testing the "Windows" screen: the hints have been quite bad from the start, and the redo is
long overdue.

Added on 2026-12-25, **not urgent**: since the hints will be redone anyway, create two more controller schemes and have all three: Xbox,
PlayStation and Nintendo.

Added on 2026-12-27, testing the monitors: rethink the **messages** too, the texts that say what happened. The developer's idea: a text only when it matters, such as a missing permission; "Rule saved", for example, is not needed.
To settle in the design: which messages stay, where they appear and for how long.

## Where there are hints today

- `src/ui/hints.py`: the texts of the Launcher (list and confirmation), the on-screen keyboard, Help and the tooltips.
- Launcher: the footer line and the "Don't ask again" symbol (`_button_glyph`, a letter in a gray circle).
- Settings: the hint below the tables (`update_table_hint` in `src/ui/config/navigation.py`).

## To settle in the design

- A single component (drawn button + action text), used by every screen.
- Buttons to cover: A, B, X, Y, LB, RB, START, SELECT, HOME and the D-pad. The controller on the Remap screen is already read
  from an SVG (`src/ui/drawing/gamepad.py`): see what can be reused.
- Hints follow the remapping and switch between controller and keyboard: how to draw the keys is still to be decided.
- Translation: today the whole sentence is a single text, with placeholders; with drawings in between, each action becomes a
  text.
- If ready-made SVGs are used, check the license first.

The SELECT badge under the Launcher gear is already gone in 1.1.0.
