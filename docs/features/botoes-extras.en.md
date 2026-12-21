# F12 · Extra controller buttons

[Português](botoes-extras.md)

Recognize the buttons beyond the Xbox layout.

Request of 2026-12-19: the developer's 8BitDo has two buttons underneath and a star button, and profiles stored in the
controller itself. It was already in the plan of the first beta.

- **Not verified:** whether these buttons reach Linux with their own code, repeat a common button depending on the
  profile, or send nothing. It may change with the connection mode.
- First step: read the events with `evtest`, with the developer pressing each button, in each profile and mode. If there
  is no code of their own, the launcher has no way to tell them apart.
- **Direction set by the developer (2026-12-19):** there is no way to list every controller that exists. A single
  component handles the extra buttons and, on the screen waiting for input, accepts **any** button pressed. Known
  controllers have a `.json` file of their own with the names of the buttons; the others work only with what they send,
  with a generic name.
- Starting point in the code: `devices/catalog.py` (known controllers) and `input/buttons.py` (button names).
