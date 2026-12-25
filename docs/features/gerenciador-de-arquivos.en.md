# F9 · File manager

[Português](gerenciador-de-arquivos.md)

Redo the design of the "Browse file..." screen.

Report of 2026-12-19, in beta.7: "Parent folder" appears as an icon like the others and gets mixed up with them. The
screen is the same grid as the icon choice (`src/ui/config/icon_picker.py`).

- First step, requested by the developer: search the internet for design references and save the images in
  `.claude/imagens_claude/` (outside git). **Not done yet.**
- "Parent folder" needs to be separate from the grid and visually different from the files and folders.

Report of 2026-12-22, in mouse mode: the "Choose script" window (`src/ui/config/file_picker.py`), a plain list of name and type,
"is really bad and needs to be reworked". The redesign covers both screens, preferably with a single component that works with
the controller and with the mouse.
