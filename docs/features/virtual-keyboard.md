# F10 · Virtual keyboard

The internal keyboard of the settings (`src/ui/config/onscreen_keyboard.py`) has been usable with the controller since
beta.7 (typing, deleting, confirming, canceling, capitals, accents, symbols, cursor and shortcuts on the buttons). Left
for later:

- **More accessible special functions** (request of 2026-12-19): capitals and the other special functions in a more
  accessible place, for example a panel **on the left**, opened by **a controller button** and with that button's hint on
  the screen.
- **Buttons** (to decide): on 2026-12-26 the developer called the present scheme bad, and chose another for the login and lock screens. Whether the settings keyboard follows it is still open.
- **Copy and paste** (decided in beta.7: after 1.0).
- **Shortcut menu** (beta.7: after 1.0). To be decided: which actions and whether it applies only in the settings or also
  over other applications (in that case keys need to be sent to the system, a much larger scope; see
  [F13](virtual-keyboard-in-any-program.md)).

**Decided by the developer on 2026-12-27:** the settings use the same keyboard as the login screen, with its buttons, and the present one is deleted. Copy and paste enter
now, on buttons (L3 and R3). The panel on the left and the shortcut menu stay for later. The plan is in the diary of `feature/teclado-virtual`:
`git show feature/teclado-virtual:docs/working/teclado-virtual/diary.md`.

Before redesigning, search for a better keyboard to integrate ([README](README.md#integrate-before-creating)).
