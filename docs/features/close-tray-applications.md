# Close applications left in the system tray

Developer's request of 2026-12-24: FastPad should be able to close the applications left open in the system tray.

**What is known:**

- The Launcher's X closes a launcher entry through its processes, not through the window (`close_application_processes`, in
  `src/system/processes.py`), if it shows as running. An entry that went to the tray may already close that way: **not tested**.
- The Windows screen lists windows; a program that is only in the tray has none and should not show up there.
- A tray program that is not a launcher entry has nowhere to be closed from today.

**To be decided with the developer:** whether it is only the Launcher's entries or any tray program; where they show up (Windows screen, for example); and
which are protected, because the system's sound, network and Bluetooth are there too.

**How to start:** with a program that hides in the tray (Steam, Discord), see what X does today. Then check in Cinnamon how to list the tray (old X11
icons and the StatusNotifier protocol) and link each icon to its process.
