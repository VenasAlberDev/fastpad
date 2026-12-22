# Mouse mode per program

[Português](modo-mouse-por-programa.md)

Developer's request on 2026-12-22: in [mouse mode](../user/referencia.en.md#mouse-mode), some buttons would have different
functions depending on the focused program and, if possible, on the site open in the browser. Their example: on YouTube, A
pauses and resumes the video. If it cannot be done per site, per program is good enough.

## What was checked

- **Program:** X11 reports the focused window (`_NET_ACTIVE_WINDOW`) and its program (`WM_CLASS`, for example `firefox`).
- **Site:** the address is not visible outside the browser, but the window title carries the tab's. In Firefox:
  `… - YouTube — Mozilla Firefox`. Sites that put their name in the title can be recognized; the others cannot.

## Proposed design (not approved)

- A rule has a program, an optional piece of the title and the functions of the buttons that change. A button the rule does
  not mention keeps its normal function.
- When more than one rule fits, the one with a piece of the title wins; with none, the normal functions apply.
- The rule is chosen at the moment the button is pressed, and releasing undoes what was pressed, even if the focus changes.
- On the screen, "Button functions" gains the list of programs; a new one is chosen among the open windows, without typing.
- Suggested initial rule: YouTube, A = K key. By YouTube's shortcuts, Space only pauses with the player focused (otherwise it
  scrolls the page or activates the selected button), and K pauses anywhere on the page. In a text field, both just type.

## To decide

- Whether it goes into 1.2.0 or a later version.
- Other ready-made rules (Netflix, VLC, PDF reader) or only the YouTube one.
