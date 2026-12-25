# Architecture overview

[Português](visao-geral.md)

Python 3.12, GTK 3 (PyGObject), `evdev` and `pyudev`. Target: Linux Mint 22.2, Cinnamon, X11. All the code is in `src/`,
and the modules import each other by their path inside it (`from config.store import STORE`): there is no Python package.
The sequence of each process is in [ciclo-de-vida.en.md](ciclo-de-vida.en.md); the reasons for the choices, in
[decisoes.en.md](decisoes.en.md).

## Processes

| Process | Executable | Entry point | What it does |
|---|---|---|---|
| Monitor (service) | `fastpad-monitor` | `src/monitor_main.py` | systemd user service: follows the controllers through udev, the global shortcuts and the open applications; opens the Launcher **in its own process** |
| Standalone Launcher | `fastpad-monitor --open-launcher` | the same | opens the Launcher now, without being the service (used by the settings window, "Open Launcher" button) |
| Settings | `fastpad-config` | `src/config_main.py` | the settings window, in a separate process |

- The two executables in `/usr/bin` are one-line scripts that run the entry point by the file's path. No module imports
  the entry points.
- The processes coordinate through **locks** (`flock`) in the user's runtime folder (`$XDG_RUNTIME_DIR`): one for the
  Launcher (`fastpad-prompt.lock`) and one for the settings window (`fastpad-config-window.lock`). Whoever opens a
  screen holds its lock and writes its own pid into it; the monitor sends `SIGUSR1` to that pid when the global shortcut
  is pressed (`system/open_screen.py`, `system/instance.py`).
- Executable names, options passed between the processes and exit codes live only in `system/instance.py`.

## Layers

Checked by `tests/system/test_dependency_rules.py`, which reads the code through the AST:

1. **Pure rules** (`input/`, `config/schema.py`, `devices/bluetooth/rules.py` and, in `launcher/`, `rules.py`,
   `window_rules.py`, `tabs.py`, `categories.py`, `catalog.py`, `process_identity.py` and `errors.py`): no GTK, `evdev`,
   `pyudev`, `dbus`, `subprocess`, `fcntl` or files. Tested without a screen.
2. **System integration** (`devices/`, `system/`, `config/store.py`, `launcher/app_actions.py`): no GTK.
3. **Interface** (`ui/`): no `subprocess` and no writing files. `ui/launcher` and `ui/config` do not import each other;
   `ui/components` imports neither.
4. **Service** (`launcher/monitor.py`): coordinates the ones below.
5. **Entry points** (`monitor_main.py`, `config_main.py`): nobody imports them.

No layer imports one above it. A new module in `launcher/` needs a layer in the test's table (`LAYERS`).

Other rules of the same test: only `ui/components/` creates or subclasses GTK screen items (button, option, field,
drop-down list, table, dialog); only `ui/gtk.py` pins GTK 3 and GDK 3, and every screen module imports from it; the root
of `src/` holds only the modules listed below.

## Modules

| File in `src/` | Responsibility |
|---|---|
| `monitor_main.py`, `config_main.py` | entry points: command-line options, log, dependency check |
| `diagnostics.py` | `--check` |
| `app_info.py` | name and version (single source of the version) |
| `i18n.py` | `_()`: translation through gettext; `set_language` applies the chosen language; argparse help and errors |
| `paths.py` | paths of the user data (and of the folder from before the FastPad name), the locks and the resources (installed or in the source tree) |
| `logging_setup.py` | log shared by both programs (rotating file and terminal or journal) |
| `config/schema.py` | defaults and normalization of `config.json` |
| `config/store.py` | read and write `config.json`; no other module touches the file |
| `input/gamepad.py` | analog stick and button latches; controller global shortcut as seen by an open screen (`PadShortcut`) |
| `input/keyboard.py` | key map and keyboard global shortcut |
| `input/mode.py` | input mode: controller × keyboard and mouse |
| `input/buttons.py` | the name of each controller button; X and Y in the same position with any driver |
| `input/spatial.py` | navigation by position: each item's neighbour in a direction |
| `input/mouse.py` | mouse mode, pure rules: role of each controller axis, movement, scrolling, triggers and the action of each button |
| `input/sounds.py` | sounds, pure rules: events, volume, what gets dropped and the sound of each screen transition |
| `input/app_shortcuts.py` | each application's own shortcut: recognizing it and checking conflicts |
| `devices/identity.py` | what a controller is and what its identity is; the rule from before 1.0.0, for the migration |
| `devices/catalog.py` | known controllers (`known_devices.json`) |
| `devices/hotplug.py` | connection and disconnection through udev |
| `devices/gamepad_reader.py` | reader of one controller |
| `devices/gamepad_group.py` | all connected controllers read as one, on both screens |
| `devices/mouse_session.py` | a controller's mouse mode: turning on, grabbing, emitting at the clock's pace and turning off with nothing left held; runs on the controller's thread, in the monitor |
| `devices/key_reader.py` | key reader: global shortcut and remapper |
| `devices/power_supply.py` | battery level and charging state from `/sys/class/power_supply/`, matched by MAC address |
| `devices/bluetooth/` | GTK-free Bluetooth management: `rules.py` (immutable models, peripheral classification, filters, battery fusion and `btmgmt info` parsing), `rfkill.py` (block state and soft-unblock on `/dev/rfkill`), `ssp_helper.py` (optional helper and `fastpad-bt-ssp.service` for the `PSM 17` / SSP reconnection workaround), `power_state.py` (is Bluetooth on? for the Launcher), `transport.py` (transport protocol), `bluez_dbus.py` (`org.bluez` and `Agent1` through `python3-dbus`), `service.py` (`BluetoothService`, passive watching, timed discovery and commands) |
| `system/open_screen.py` | tells the screen open in another process that the global shortcut was pressed |
| `system/instance.py` | locks, starting the sibling process and re-executing the own process (language change) |
| `system/processes.py` | finding and closing applications, with their child processes |
| `system/open_apps.py` | knows whether a Launcher application, or something it opened, is running |
| `system/x11_windows.py` | finding and activating windows; minimizing the focused window |
| `system/mouse_emitter.py` | synthetic movement, buttons and keys for mouse mode, through XTEST (`libXtst`), and smooth scrolling, through a virtual wheel (`uinput`) |
| `system/mouse_mode.py` | mouse mode seen from outside the service: published state and requests from the Launcher |
| `system/x11_focus.py` | program and title of the focused window and of the open ones, read from the X server through `libxcb`; used by mouse mode's functions per program |
| `system/sounds.py` | plays the interface sounds through `libcanberra`, in its own thread; without it, silence |
| `system/window_control.py` | listing the open windows and acting on one of them (activate, close, minimize, maximize, place), through EWMH requests over `libxcb`; extends `x11_focus.py` |
| `system/app_icons.py` | an application's icon, with a cache |
| `system/installed_launchers.py` | known game launchers that are installed (system, Flatpak, AppImage) |
| `system/user_tools.py` | opens the logs folder and the desktop's virtual keyboard; runs the user's commands in mouse mode |
| `system/desktop/` | `detect()` picks the desktop integration; `shortcuts.py` (combinations and conflicts, generic), `cinnamon.py` (Cinnamon shortcuts) |
| `launcher/monitor.py` | the service: controllers (and the identity migration), global shortcuts, when to open |
| `launcher/rules.py` | pure Launcher rules |
| `launcher/tabs.py` | pure rules of switching tabs and categories: the step from one to the other and when LB, RB, LT and RT switch |
| `launcher/categories.py` | pure rules of the quick menu categories: which exist ("All" and the user's) and the applications of each one |
| `launcher/window_rules.py` | pure rules of the "Windows" screen: order, ready-made positions, limits of the adjustment and the actions each window accepts |
| `launcher/app_actions.py` | launching, bringing to the front and closing applications, without GTK |
| `launcher/catalog.py` | installed programs in the quick menu format: `.desktop` command, categories, what is already there and adding |
| `launcher/process_identity.py` | pure rules: what tells an application's processes apart from another's, from the command |
| `launcher/errors.py` | startup errors with a message for the user |
| `ui/gtk.py` | pins GTK 3 and GDK 3; `CMenu`, if installed |
| `ui/hints.py` | hints for each input mode |
| `ui/components/` | each kind of screen item, defined once: `component.py` (base; `confirm()` is what the A button does), `button.py`, `check_option.py`, `switch.py` (sliding on/off switch), `slider.py` (percentage slider), `text_field.py`, `dropdown.py`, `shortcut_field.py`, `table.py`, `section.py`, `dialog.py` |
| `ui/common/` | what both screens use: `app_identity.py`, `installed_programs.py` (installed programs, through Gio, and the Mint menu categories, through CMenu), `dialogs.py`, `bluetooth_dialog.py` (Bluetooth devices window over `BluetoothService`), `widgets.py`, `theme.py` (style sheets and fallback), `pointer.py` (with the controller, the pointer hides and does not touch the items), `focus_navigator.py` (finds the items of any window and moves the focus to the neighbour), `timers.py`, `button_labels.py`, `colors.py`, `tab_icons.py` (category icons) |
| `ui/launcher/` | the Launcher window (`ControllerDialog`), split into mixins: `window.py`, `focus.py` (focus and grab), `gamepads.py` (controllers read, connection and switching), `picker.py`, `confirmation.py`, `navigation.py` (input → action), `app_editor.py`, `mouse_notice.py` (mouse mode notice, over any program), `corner_button.py` (the corner button, shared by the gear, Bluetooth and mouse mode), `bluetooth_button.py` (Bluetooth symbol and state), `mouse_button.py` (mouse mode symbol, state and switching), `windows_view.py` ("Windows" tab: list, actions and free adjustment); `programs.py` (All applications tab: open, move, add) and `programs_view.py` (its drawing); `categories.py` (the quick menu categories and the question of which one to use) and `category_rail.py` (the row of categories, shared by the two tabs); `app_card.py` is an application's card; `tabs.py` holds which tab is in view and switches, `tab_bar.py` is the bar and `screen.py` the base of every tab (`Screen`): a new tab is a subclass and a line in `SCREENS` |
| `ui/config/` | the settings window (`Editor`, in `window.py`) and its mixins: the seven sections (`apps_section.py`, `categories_section.py`, `behavior_section.py`, `sounds_section.py`, `devices_section.py`, `mouse_section.py`, `actions_section.py`), `app_dialog.py` (edit application), `app_shortcuts.py` (its shortcuts), `icon_picker.py`, `file_picker.py`, `launcher_search.py`, `help_dialog.py`, `onscreen_keyboard.py`, `navigation.py`, `scrolling.py`; `remap/` has the Remap screen (`dialog.py`) and the capture (`capture.py`) |
| `ui/drawing/` | cairo drawings of the Remap screen: `gamepad.py`, `keyboard.py` and `shapes.py` |
| `resources/` | `icons/` (controller drawing), `themes/default/*.css` (look of both screens, with named colours) and `sounds/<event>.ogg`, with the credits in `CREDITS.md` (generated by `tools/build-sounds.py`) |

A new file in `src/` needs an area in `SRC_AREAS` (`tools/select_tests.py`); see
[../testing/estrategia.en.md](../testing/estrategia.en.md).

## Data

| File | Who writes it | How |
|---|---|---|
| `~/.config/controller-launcher/` | only `config/store.py` (`migrate_legacy_folder`) | folder from before the FastPad name (1.0.0): only read, never changed. At startup, the monitor and the settings window copy it whole to `~/.config/fastpad/` if the new one does not exist (copy into a temporary folder next to it and `rename`: there is never half a folder) |
| `~/.config/fastpad/config.json` | only `config/store.py` | reading never writes; writing re-reads, changes and replaces the whole file under `flock` on `config.lock`, mode 0600. Invalid JSON is copied to `config.json.corrupt`; a file from before 1.0, to `config.json.pre-1.0` (once). Format and keys: [../user/referencia.en.md](../user/referencia.en.md#configjson) |
| `~/.config/fastpad/known_devices.json` | `devices/catalog.py` (monitor and settings) | catalog of known controllers; same lock, atomic write and `.corrupt` |
| `~/.local/state/fastpad/*.log` | `logging_setup.py` | `fastpad.log` (monitor and Launcher) and `fastpad-config.log`, with rotation |
| `$XDG_RUNTIME_DIR/fastpad-*.lock` | `system/instance.py` | screen locks, with the pid of whoever holds them |

Without `config.json`, the defaults of `config/schema.py` apply. In the source tree, `dev/local-defaults.json` (outside
git; template in `dev/local-defaults.example.json`) adds the developer's personal defaults.

## Translation

Screen text is in English in the code, inside `_()`; Portuguese lives in `po/pt_BR.po`. The language is the one chosen in
the settings (`language` key), applied by `i18n.set_language` at the start of both programs' `main()`, before importing
the screens; with `system`, it comes from the system (`LANGUAGE`, `LC_ALL`, `LC_MESSAGES`, `LANG`). The `.mo` is
generated by `tools/translations.py compile` at install time and in the `.deb`, in `<program folder>/locale/`, and never
goes into git; without it, the program opens in English. What is saved in the JSON (action names, key names) and the
logs stay out of `_()`; the logs are in English. The install and package scripts choose between English and Portuguese
by the same system variables. `tools/translations.py` does not handle `msgctxt`: identical English phrases with
different meanings need different texts.

## Package

`tools/build-deb.sh` builds the `.deb` without lists: every `.py` in `src/` (with subfolders) and every file in
`src/resources/` go to `/usr/lib/fastpad/`; the `Version` comes from `tools/build-version.sh`:
`app_info.APP_VERSION` in an official version (`main`, the tagged commit or a tree without git) and, in other commits,
followed by the branch and the commit (`1.1.0+sons.412.241e9e7`), with `~` in place of the betas' hyphen. What the package installs besides the code is in `debian/` (systemd user service, session autostart, udev
rule, settings launcher, icon). Dependencies in `debian/DEBIAN/control`:

- **Depends:** Python 3, PyGObject and GTK 3, `python3-evdev`, `python3-pyudev`, systemd, udev, `procps`, Python's cairo,
  its bridge to GTK (`python3-cairo` and `python3-gi-cairo`; without them the settings window does not open),
  `python3-dbus` (BlueZ access without `gi`), and `libxtst6` (mouse mode).
- **Recommends:** `xdotool`, `wmctrl` and `x11-utils`, which brings `xwininfo` (bringing an open application's window to
  the front), `onboard` (the system's virtual keyboard, used when editing comes from the mouse), `bluez` (scanning,
  pairing and connecting Bluetooth devices), `libcanberra` (the sounds) and `gir1.2-cmenu-3.0` (the Mint menu categories;
  comes with Cinnamon).
