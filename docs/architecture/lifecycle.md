# Lifecycle

The sequence of each process, from the package to the removal. The modules mentioned are in
[overview.md](overview.md); the effect of each option for the user, in
[../user/reference.md](../user/reference.md).

## 1. Installation

`./install.sh` (as a regular user; it asks for `sudo` when needed):

1. With APT and `dpkg`: builds the `.deb` in a temporary folder (`tools/build-deb.sh`) and installs it with
   `apt-get install`.
   - Same version already installed: asks whether to reinstall (`--reinstall`). Higher version installed: asks whether
     to go back (`--allow-downgrades`; the default is no). Extra system packages: lists them and asks. `--yes` answers
     yes to everything.
   - Checks the package (`dpkg --verify`), runs `fastpad-monitor --check` and starts the service in the current session
     (`start-service.sh`), checking that it is active and enabled.
2. Without APT: `tools/install-manual.sh` installs into `/usr/local`, with a manifest of the files, and copies
   `uninstall.sh` to `/usr/local/lib/fastpad/`.
3. Program from before the FastPad name (Gamepad Launcher, up to 1.0.0): with the `gamepad-launcher` package installed,
   it warns, asks and removes it in the same APT operation (`fastpad` declares `Conflicts`/`Replaces`; removal, never
   purge). It refuses if it is up to 1.0.0~beta.1, whose `prerm` deleted the data, or if APT would remove another
   package. An old manual installation in `/usr/local` goes first, through its own `uninstall.sh`; if that fails,
   nothing is installed.
4. The output of each step goes to `~/.local/state/fastpad/install.log`; only the end of a step that failed shows in the
   terminal.

The package's `postinst` reloads the udev rules (`uaccess` rule for keyboards, for the global key) and calls
`package-session-hook.sh start`, which runs `start-service.sh` in each open graphical session. With no open session, the
service starts at the next login, through the session autostart (`/etc/xdg/autostart/fastpad-autostart.desktop`).

`start-service.sh` passes the graphical session variables (`DISPLAY`, `XAUTHORITY`…) to the user's systemd, enables and
restarts `fastpad.service` and checks that it is still running a second later. It always restarts: between two sessions systemd
brings back the monitor that fell with the previous one, before the new session gives it the screen and the reading of the devices.

## 2. Monitor (the service)

`fastpad.service` (systemd user service, `Restart=on-failure`) runs `monitor_main.py`:

1. Copies the data folder from before the FastPad name, if needed (below); options, log (`fastpad.log`), check of the
   dependencies and of the graphical session. If the screen refuses the connection, it exits with an error.
2. `ControllerLauncher.run()` (`launcher/monitor.py`): starts listening to udev, starts the thread that follows the open
   applications (`system/open_apps.py`) and scans what is already connected. Every 2 s it checks the saved language: if
   it changed and its Launcher is not open, the service re-executes itself (same PID, same options).
   In the same interval it opens, reopens or ends the lock screen process, according to `lock_screen`
   (`system/lock_service.py`), and copies the chosen background, `~/.face` and the volume of the sounds to the login screen's folder when they change
   (`system/login_files.py`).
3. Each input device is examined:
   - **keyboard:** gets a thread that follows the keyboard global shortcut and the applications' own shortcuts;
   - **controller:** goes into the catalog of known ones (`known_devices.json`) and gets a thread that follows the
     controller global shortcut and the applications' shortcuts. If its identity under the rule from before 1.0.0 is
     different and is in the data, the catalog, the "Open" list, the button profile and the automatic launch move to the
     current identity. In the initial scan, all of them are registered before deciding whether the Launcher opens.
4. **Controller connected:** the Launcher opens on its own only if all of this holds:
   - "Open the launcher with any controller" on, or the controller is checked (or is the specific controller of an
     application with automatic launch);
   - it is not the startup scan with "any controller" on, nor the scan of the service restarted by a language change;
   - it is the first controller connected (by identity, not by `event*` node), or it is the specific controller of an
     application with automatic launch;
   - no Launcher application, nor anything opened by it, is running (checked outside the interface thread, because it
     reads `/proc` and may call `flatpak ps`).
   The same controller does not open it twice in less than 4 s.
5. **Global shortcut** (keyboard or controller): if a screen of the program is open, it comes back into focus or closes
   (the screen of another process receives `SIGUSR1`); otherwise the Launcher opens, with the first connected
   controller or, with none, by the keyboard only.
6. **An application's shortcut:** opens the application or brings its window to the front, without confirmation; closes
   the Launcher if it is open. Ignored while the settings screen is open.
7. **Mouse mode** (HOME + Y): the session (`devices/mouse_session.py`) runs on the controller's thread. When turning on, it
   waits for the buttons to be released and the sticks to return to the centre, and only then grabs the controller; when
   turning off, it releases the mouse buttons at once and the controller when its own buttons are released. One
   controller at a time. It is suspended before the Launcher opens and when a FastPad screen opens in another process
   (checked every 0.1 s), and comes back when that closes. It turns off on disconnection, on an X11 failure, on a language
   change and when the service ends, and then does not turn itself back on. The service publishes the state in
   `fastpad-mouse-state` and receives the Launcher's requests through `fastpad-mouse-request`, both in `$XDG_RUNTIME_DIR`
   (`system/mouse_mode.py`).
8. Controller disconnected: its thread ends; its record in the catalog stays.
9. **Monitor automation** (`system/displays/automation.py`), on a thread, only with `autorandr` installed or saved rules: it wakes up on Muffin's notice or
   every 5 s. With the screens unchanged for 2 s, it compares the monitors with what it has already handled
   (`fastpad-display-automation`, in `$XDG_RUNTIME_DIR`, which lasts the session) and records the new state. If the monitors changed, even
   if one left and came back in the meantime, or the session has just started, it applies the last profile kept for them (the one of a rule
   goes first), if it is not already on the screens, and puts back the scale. Then it runs the scripts of the rules. With no profile, Cinnamon
   decides. Nothing acts while the old script `hdmi-tv-watch` runs. Beside it, on a thread of its own, **the LG TV**
   (`system/displays/tv_automation.py`), only when turned on in the module's settings: with the TV connected and settled for 1 s, or
   connected when the session starts, it switches the TV's input, waking the TV if it does not answer, and goes on trying with
   growing pauses. Removing the cable cancels it. While the cable is in place it also asks the TV what it shows, every 1 s after a change and then every 5 s, and wakes up the monitor automation when the answer changes: while the
   TV is off or in another app, `system/displays/tv_screens.py` leaves only the other screen on, whatever the layout, and gives the layout back afterwards; a profile that would light the TV waits. If the TV only stopped answering, its image is
   never taken away. These screens are temporary: `fastpad-display-waiting.lock` tells the
   windows not to keep them as the person's choice.

## 3. Launcher

The window (`ui/launcher/`, `ControllerDialog`) opens in the monitor's process or in a standalone process
(`--open-launcher`):

1. Takes the Launcher lock; without it (another window open), it does not open (exit code 3 in the standalone process).
2. Stays above the other windows, grabs the keyboard and all connected controllers (`devices/gamepad_group.py`); with the
   controller in use, the pointer hides and does not touch the items (`ui/common/pointer.py`).
3. Opened by the connection of a controller that has an application with automatic launch: opens that application (or
   brings it to the front) without waiting for a choice.
4. Choose and confirm: the application is launched (`launcher/app_actions.py`); if it is already open, it comes to the
   front. With "Show a confirmation" on, the YES/NO question appears first.
5. Closing an application (close button): `SIGTERM` to the application and, with the option on, to the processes it
   opened; whatever has not exited within 2 s gets `SIGKILL`. Flatpak application: `flatpak kill`.
6. Gear: closes the Launcher and opens the settings window, passing the controller and the input mode. Editing an
   application (Y) opens the settings window straight in its editor, without closing the Launcher.
7. On closing, it releases the grab, the controllers and the lock.

## 4. Settings

`fastpad-config` (`config_main.py`):

1. Copies the data folder from before the FastPad name, if needed (section 5); applies the saved language, opens the
   window and takes the settings window lock; the monitor checks it to know whether the screen is open.
2. Reads the configuration once (`STORE.load()`); reads the connected controllers and follows connections through udev,
   with a reconciliation every 60 s.
3. **Exit** saves and closes. If saving fails, it warns; the second time it closes without saving.
4. **Open Launcher** saves, releases the controller and the lock, and opens the Launcher in a standalone process. If it
   does not open within 450 ms, it takes the lock and the controller back and shows the reason.
5. `--edit-app-index N` opens application N's editor directly (used by the Launcher) and `--bluetooth` the Bluetooth
   devices window, without showing the main window behind it; closing the dialog ends the process.
6. **Changing the language** saves, closes the window and replaces the process (`os.execv`) with a new settings window,
   with the hidden option `--focus language`, in the same input mode and controller. The lock is never released: its
   descriptor goes through the exec (hidden option `--config-lock-fd`) and the new process takes it over; while it
   loads, the global shortcut is ignored.
7. **Applying a screen change** starts a separate process (`system/displays/guard.py`), which changes the screens and waits for the
   answer. Without one in time, or if the window or the program closes, it is the one that puts them back;
   if it cannot, or if the LG TV did not confirm that it shows the computer, it leaves only the built-in screen on.

## 5. Update

With the same `./install.sh`. The old package's `prerm`, on update, calls `package-session-hook.sh upgrade`, which stops
the service in each session; the new one's `postinst` starts it again. The configuration is not converted on opening: the
new format is only written at the next save, and before that the file from before 1.0 is copied to
`config.json.pre-1.0`.

**From Gamepad Launcher to FastPad (1.0.0):** at startup, before reading the language, the monitor and the settings
window call `store.migrate_legacy_folder()`: if `~/.config/fastpad/` does not exist and `~/.config/controller-launcher/`
exists, they copy the whole folder, with the same permissions, into a temporary folder next to it and rename it to the
new one; an error midway leaves no half folder, and the next start tries again. The old folder is never changed or
deleted; the logs start from scratch in `~/.local/state/fastpad/`.

## 6. Removal

- **APT installation:** `./uninstall.sh` or removal through APT. The `prerm` calls `package-session-hook.sh remove`: it
  stops the service and the program's processes in each session and checks that they stopped; if not, it aborts the
  removal. The `postrm` reloads systemd and stops the autostart units.
- **Manual installation:** `uninstall.sh` (the one copied to `/usr/local/lib/fastpad/`) disables the service, ends the
  processes and deletes the files in the manifest, checking that nothing is left.
- **In both cases, what stays** is `~/.config/fastpad/` (configuration and controller catalog) and
  `~/.local/state/fastpad/` (logs).
