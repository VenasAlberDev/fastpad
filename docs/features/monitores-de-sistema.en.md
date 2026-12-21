# F14 · Showing up as an application in system monitors

[Português](monitores-de-sistema.md)

Noted on 2026-12-20, **not urgent**: in Mission Center, the launcher shows up only as a `python3` process, and not under
"Apps". It is only the display; the behaviour does not change.

- **Cause, read in [Mission Center's code](https://gitlab.com/mission-center-devs/app-detection)** (repository version,
  which may differ from the installed 1.2.0). It recognizes an application in two ways, and ours meets neither:
  - by the `.desktop` executable: ours points to a script in `/usr/bin`, and the real process is `/usr/bin/python3.12`;
  - by the name of the systemd unit, `app-<.desktop id>.service` (or `.scope`): ours is `fastpad.service`.
  Entries with `NoDisplay=true`, such as the autostart one, are ignored.
- **First step, requested by the developer:** study how other programs solve this, especially those written in Python
  and those that run as a service, and how other system monitors recognize applications.
- **Possible path, not tested:** rename the unit to `app-<id>.service`, with the hyphens of the id written as `\x2d`.
- **To be solved:** migrating the old service on installation and update; the displayed name (today there is only the
  "FastPad - Settings" entry); the applications opened by the launcher that stay in the same unit, which would probably
  count as its consumption; and the settings opened from the menu, which run outside the unit.
