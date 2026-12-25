# Choose an installed program in "Configure launcher entry"

[Português](escolher-programa-no-iniciador.md)

Request of 2026-12-23: in "Configure launcher entry", be able to search the installed programs, because writing the command
and the arguments by hand is tedious. The chosen program would fill in the fields, which would remain editable.

To be defined: where the button goes, whether the list has a text search, and what to do with fields already filled in.

Starting point in the code: `ui/common/installed_programs.py` already lists the programs through Gio, with name, executable
and icon, but without the arguments, which are also in the command line of the `.desktop` file. The dialog is built in
`ui/config/app_dialog.py`. See also [F4 · All applications](../user/referencia.en.md#all-applications) and
[Find launchers](buscar-launchers.en.md), so that a single list is used.

**"Select icon" screen:** on the same day, the developer said that it ended up jumbled and that its purpose is not clear.
Today (`ui/config/icon_picker.py`) it puts three buttons of different kinds side by side: "Automatic icon" applies and
closes, while "Installed programs" and "Browse file..." change the contents of the grid. Choosing a program there changes
only the icon, not the command. To be redesigned together with this feature, separating "choose the program"
from "change only the icon".

What is bothersome, in the developer's words: everything mixed together, and a large, practically disorganized grid where
each icon is hard to find. It is a single list in alphabetical order, with no categories and no search. What the redesign
has to meet:

- **preserve the categorization of the applications** (important): programs grouped by the system categories, as in F4;
- not bring back the problem the grid came to solve: the previous file chooser had poor contrast and could not be navigated
  with the controller.
