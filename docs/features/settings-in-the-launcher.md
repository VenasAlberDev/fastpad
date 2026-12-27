# Settings inside the Launcher

Developer's request of 2026-12-26: move the settings to the Launcher's screen, instead of opening another window. **A note, not an approved plan.** The idea was first written the same day in the
[side menu](side-menu.md), which may be the way to reach them: settings divided into categories, and every screen moved to this format little by little.

**What is known:**

- Today the settings are another process (`src/config_main.py`) and another window (`Editor`, in `src/ui/config/window.py`): a single page, with seven sections one below the other. The process starts from scratch at each
  opening, which is why they are slow to open. Inside the Launcher this cost disappears for who comes from it.
- The settings also open from the menu of the system, without the Launcher.
- The editor of an entry (Y) and Remap belong to the settings too. While the settings are open, they hold a lock, and the Launcher does not open over them (`src/system/instance.py`).
- The Launcher is 900x550 and the settings 1040x760: the sections have to be laid out again.

**To decide with the developer:** a tab, the side menu or another place; whether the window of its own ends or remains for the menu of the system; whether everything migrates, or only the common settings
at first; the order in relation to the related items below.

**Related, they reorganize the same things** (the ones without a link are in `todo/`): [side menu](side-menu.md), organize the Settings, Bluetooth as a tab,
category table as the standard, [the Launcher's appearance](launcher-appearance.md).

**How to start:** in a worktree of its own, one section at a time: separate its content from the window, with the current tests passing, and only then show it in the Launcher.
