# F18 · Redesign the Launcher's appearance

Request of 2026-12-22: redo the Launcher's appearance and reorganize what is in it. The developer's reason: for now new
features are just being piled up on the screen, and at some point it will have to be reorganized. **A note, not an approved
plan.**

Already done since then, in 1.2.0: the screens became tabs (LB and RB) and the applications got categories (LT and RT); see the
[reference](../user/reference.md).

Best designed together with it (Claude's observation): [hints with drawn buttons](hints-with-drawn-buttons.md) and the
[status bar](status-bar.md).

## Left over from the tabs request (F16)

- A tab the developer gave as an example and that does not exist yet: controllers.
- To be defined: whether tabs can be hidden and reordered, what the controllers tab shows, and whether a tab can be opened directly by
  its own button combination.

To be defined with the developer: when to do it, appearance references, what is always in view and what goes into a tab.

Starting point in the code: `ui/launcher/` (the window, in `window.py`; the tabs, in `tabs.py`; the corner buttons, in
`corner_button.py`) and `resources/themes/default/launcher.css`.
