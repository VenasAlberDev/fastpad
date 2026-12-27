# F15 · Background service without a window

**A proposal, not a certainty** (developer, 2026-12-20): try it **on another branch** and only adopt it if the trade-off
is worth it, because today the launcher is very responsive.

- **Today:** the monitor runs from login, detects the controllers, listens to the shortcuts and also draws the Launcher
  window. The settings are another process.
- **Experiment:** the service has no GTK, and the Launcher window opens in a separate process.
- **Expected gain:** a lighter service (today about 79 MB of resident memory, measured once), a window that does not
  bring the service down if it hangs, and an application with an identity of its own (helps
  [F14](system-monitors.md)).
- **Expected cost:** slower opening, because Python and GTK would load on each opening.
- **What decides:** measure, before and after, the time between the shortcut (or the controller connection) and the
  window ready for use, besides the memory. Agree with the developer on the acceptable delay before starting.
- **Relation to the login screen (F11), done in `1.3.0`:** it is another process, which runs before the user's session exists, and already uses the same controller-reading code
  (`devices/` and `input/`).
