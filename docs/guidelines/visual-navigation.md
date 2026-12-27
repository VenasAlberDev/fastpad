# Navigation by visual layout

With the controller and with the keyboard, the focus moves the way the screen looks: side by side is left/right; one above the
other is up/down.

- **Do not write navigation per screen.** `FocusNavigator` deduces the neighbour in any window.
- An exception goes only through the window's `navigation_links`.
- A new dialog joins the pointer handling through `pointer.follow`.
- A new screen goes into `tests/gui/common/test_focus_navigator_gui.py`, which checks that everything can be reached.

*Origin:* developer's rule of 2026-12-19.
