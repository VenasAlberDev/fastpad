# Architecture overview

Python 3.12, GTK 3 (PyGObject), `evdev` and `pyudev`. Target: Linux Mint 22.2, Cinnamon, X11. All the code is in `src/`,
and the modules import each other by their path inside it (`from config.store import STORE`): there is no Python package.
The sequence of each process is in [lifecycle.md](lifecycle.md); the reasons for the choices, in
[decisions.md](decisions.md).

## Processes

| Process | Executable | Entry point | What it does |
|---|---|---|---|
| Monitor (service) | `fastpad-monitor` | `src/monitor_main.py` | systemd user service: follows the controllers through udev, the global shortcuts and the open applications; opens the Launcher **in its own process** |
| Standalone Launcher | `fastpad-monitor --open-launcher` | the same | opens the Launcher now, without being the service (used by the settings window, "Open Launcher" button) |
| Lock screen | none | `src/lock_main.py` | child of the monitor while `lock_screen` is on: stays in the user's session and puts our screen inside Cinnamon's lock whenever it appears, or, if that is the login choice (`login_choice`), when a controller button is pressed |
| Login screen | none | `src/login_main.py` | run by LightDM, as its own user, if chosen in the settings |
| Settings | `fastpad-config` | `src/config_main.py` | the settings window, in a separate process |

- The two executables in `/usr/bin` are one-line scripts that run the entry point by the file's path. No module imports
  the entry points.
- The processes coordinate through **locks** (`flock`) in the user's runtime folder (`$XDG_RUNTIME_DIR`): one for the
  Launcher (`fastpad-prompt.lock`) and one for the settings window (`fastpad-config-window.lock`). Whoever opens a
  screen holds its lock and writes its own pid into it; the monitor sends `SIGUSR1` to that pid when the global shortcut
  is pressed, and FastPad opened again from the system menu sends `SIGUSR2`, which only brings the screen to the front
  (`system/open_screen.py`, `system/instance.py`).
- Executable names, options passed between the processes and exit codes live only in `system/instance.py`.

## Layers

Checked by `tests/system/test_dependency_rules.py`, which reads the code through the AST:

1. **Pure rules** (`input/`, `config/schema.py`, `devices/bluetooth/rules.py`, `system/displays/rules.py`, `system/displays/automation_rules.py`, `system/usage/rules.py`, `system/usage/program_rules.py` and, in `launcher/`, `rules.py`,
   `window_rules.py`, `tabs.py`, `categories.py`, `catalog.py`, `process_identity.py` and `errors.py`): no GTK, `evdev`,
   `pyudev`, `dbus`, `subprocess`, `fcntl` or files. Tested without a screen.
2. **System integration** (`devices/`, `system/`, `modules/`, `config/store.py`, `launcher/app_actions.py`): no GTK.
3. **Interface** (`ui/`): no `subprocess` and no writing files. `ui/launcher` and `ui/config` do not import each other;
   `ui/components` imports neither.
4. **Service** (`launcher/monitor.py`): coordinates the ones below.
5. **Entry points** (`monitor_main.py`, `config_main.py`, `login_main.py`, `lock_main.py`): nobody imports them.

No layer imports one above it. A new module in `launcher/` needs a layer in the test's table (`LAYERS`).

Other rules of the same test: only `ui/components/` creates or subclasses GTK screen items (button, option, field,
drop-down list, table, dialog); only `ui/gtk.py` pins GTK 3 and GDK 3, and every screen module imports from it; the root
of `src/` holds only the modules listed below.

## Modules

| File in `src/` | Responsibility |
|---|---|
| `monitor_main.py`, `config_main.py` | entry points: command-line options, log, dependency check |
| `login_main.py` | entry point of the login screen, run by LightDM through `resources/setup/login-screen.sh`, which opens the original one if this fails. With `--over`, it waits beside the original for a controller button and takes its place |
| `lock_main.py` | entry point of the lock screen, in the user's session |
| `diagnostics.py` | `--check` |
| `app_info.py` | name, version and version in progress (single source of both) |
| `i18n.py` | `_()`: translation through gettext; `set_language` applies the chosen language; argparse help and errors |
| `paths.py` | paths of the user data (and of the folder from before the FastPad name), the locks and the resources (installed or in the source tree) |
| `logging_setup.py` | log shared by both programs (rotating file and terminal or journal) |
| `config/schema.py` | defaults and normalization of `config.json` |
| `config/store.py` | read and write `config.json`; no other module touches the file |
| `input/gamepad.py` | analog stick and button latches; controller global shortcut as seen by an open screen (`PadShortcut`) |
| `input/keyboard.py` | key map and keyboard global shortcut |
| `input/mode.py` | input mode: controller × keyboard and mouse |
| `input/buttons.py` | the name of each controller button; X and Y in the same position with any driver |
| `input/spatial.py` | navigation by position: each item's neighbour in a direction, and the way back (`Trail`) |
| `input/mouse.py` | mouse mode, pure rules: role of each controller axis, movement, scrolling, triggers and the action of each button |
| `input/sounds.py` | sounds, pure rules: events, volume, what gets dropped and the sound of each screen transition |
| `input/password_keys.py` | the keyboard of the login and lock screens: pages, capitals and what each controller button does |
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
| `system/lock_service.py` | keeps the lock screen process open while the option is on, and reopens it if it falls (used by the monitor) |
| `system/login_files.py` | the background, the `~/.face` picture and the volume of the sounds, copied by the monitor to `/var/lib/fastpad-login/<user>`, which the login screen can read; there it accepts only an ordinary file of that user |
| `system/machine_status.py` | battery of the computer and network, read from the kernel, for the login screen |
| `system/last_login.py` | who logged in last, in the login screen's own folder; when it takes the original's place, also the person selected there, in the original's state file |
| `system/open_screen.py` | tells the screen open in another process that the global shortcut was pressed, or that FastPad was opened again from the menu |
| `system/instance.py` | locks, starting the sibling process and re-executing the own process (language change) |
| `system/processes.py` | finding and closing applications, with their child processes |
| `system/open_apps.py` | knows whether a Launcher application, or something it opened, is running |
| `system/usage/` | system usage: `rules.py` (pure sums between two readings), `reader.py` (`/proc` and `/sys`), `nvidia.py` (the driver's library, NVML) `programs.py` (CPU, GPU and memory of each program with a window, by `program_rules.py`, pure: which program each process belongs to) and `sampler.py` (measures from time to time, in a thread, only with the tab in view; both measurings pause with another tab in view, and the programs' one also in the simple level) |
| `system/x11_windows.py` | finding and activating windows; minimizing the focused window |
| `system/mouse_emitter.py` | synthetic movement, buttons and keys for mouse mode, through XTEST (`libXtst`), and smooth scrolling, through a virtual wheel (`uinput`) |
| `system/mouse_mode.py` | mouse mode seen from outside the service: published state and requests from the Launcher |
| `system/lock_stage.py` | finds the window of Cinnamon's lock in the X server and shows the one we put inside it; finds the window of the original login screen, and keeps what it draws while covered (`KeepHidden`, X Composite) |
| `system/power.py` | suspend, restart, shut down and log out, through D-Bus; `FASTPAD_NO_POWER` blocks it in the tests |
| `system/x11_focus.py` | program and title of the focused window and of the open ones, read from the X server through `libxcb`; used by mouse mode's functions per program |
| `system/session_bus.py` | calls to the D-Bus session bus, without `gi` |
| `system/brightness.py` | screen brightness, through Cinnamon's power service |
| `system/sound.py` | volume and mute of the sound output, through `pactl` |
| `system/latest_value.py` | writes, in a thread, only the last value asked for (brightness and volume, while dragging a bar) |
| `system/displays/` | monitors, without GTK: `rules.py` (screens, modes and layouts, pure), `muffin.py` (read, apply and watch through Muffin), `guard.py` (separate process that undoes an unconfirmed change; `xrandr` as fallback) and `trial.py` (which starts it), `service.py` (`DisplayService`, what the windows ask for), `scales.py` (the last scale of each monitor, kept in a file), `autorandr.py` (profiles, only through its commands; writes only in the ones FastPad created), `automation_rules.py` (rules, pure), `automation.py` (in the service: puts the screens back as they were with these monitors, and carries out the rules), `experimental.py` (Cinnamon's own option of a scale for each screen, read and written in the system) and `scripts.py` (where the scripts are and their execution) |
| `system/sounds.py` | plays the interface sounds through `libcanberra`, in its own thread; without it, silence |
| `system/window_control.py` | listing the open windows and acting on one of them (activate, close, minimize, maximize, place), through EWMH requests over `libxcb`; extends `x11_focus.py` |
| `system/app_icons.py` | an application's icon, with a cache |
| `system/installed_launchers.py` | known game launchers that are installed (system, Flatpak, AppImage) |
| `system/user_tools.py` | opens the logs folder and the desktop's virtual keyboard; runs the user's commands in mouse mode |
| `system/system_setup.py` | "Prepare the system": what is missing outside FastPad (BlueZ, virtual keyboard, keyboard permission, Bluetooth service) and installing or removing it as root, through `pkexec` or, in the terminal, `sudo`; also which login screen is in use, and changing it |
| `system/desktop/` | `detect()` picks the desktop integration; `shortcuts.py` (combinations and conflicts, generic), `cinnamon.py` (Cinnamon shortcuts) |
| `system/displays/tv_service.py` | what the settings ask of the TV: search, pairing and its choices, off the window's thread |
| `system/displays/tv_automation.py` | in the service: prepares the TV when it connects, when the session starts with it connected or when it is turned on again, and is the one owner of whether it shows the computer; steps aside, with the monitor rules, while the old script `hdmi-tv-watch` runs |
| `system/displays/tv_screens.py` | in the service, on the thread of `automation.py`: while the TV is off or in another app, leaves only the other screen on, and gives the layout back when the TV shows the computer |
| `system/displays/tv_trial.py` | the TV during "Keep this configuration?": makes it show the computer before the screens change, and gives it back if the change is not kept |
| `system/displays/tv_levels.py` | the light and the volume of the TV itself, for the Screen and sound tab; waits for the network, never on the window's thread |
| `modules/tv_contract.py` | what FastPad expects from a TV of any brand, with no brand in it: the neutral types and errors, and the interfaces a module implements (`TvModule`, `TvSession` with light and volume, `TvWatch`, `TvPairing`) |
| `modules/tvs.py` | the list of the TV modules, and which one holds now, by the paired and the connected TV; the only file that imports them by name |
| `modules/lgtv/` | LG TV (webOS) over the network: `__init__.py` (the door), `module.py` (implements the contract: how the monitor of an LG is recognised, the length of its code, the copy from `lgtv`), `connection.py` (WebSocket and registration), `registration.py` (what the TV asks for; contains material from lgtvremote-cli, MIT), `pairing.py` (the known TV; pairs by the code the TV shows, or copies the authorization of the `lgtv` command), `discovery.py` (finds the TV on the home network, and its new address by the MAC), `settings.py` (the user's choices), `files.py` (reading and writing the module's files), `session.py` (input, light, volume), `wake.py` (Wake-on-LAN), `prepare.py` (switches the input, turning the TV on if needed), `watch.py` (what the TV shows now) |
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
| `ui/components/` | each kind of screen item, defined once: `component.py` (base; `confirm()` is what the A button does), `button.py`, `check_option.py`, `radio_option.py` (one choice of a group), `switch.py` (sliding on/off switch), `slider.py` (percentage slider), `text_field.py`, `dropdown.py`, `info_button.py` (the "i" that shows an explanation on hover or focus), `shortcut_field.py`, `table.py`, `section.py`, `dialog.py` |
| `ui/common/` | what both screens use: `app_identity.py`, `setup_dialog.py` (the Prepare the system window and the notice with "Install"), `installed_programs.py` (installed programs, through Gio, and the Mint menu categories, through CMenu), `dialogs.py`, `bluetooth_dialog.py` (Bluetooth devices window over `BluetoothService`), `display_choice.py` (what is being chosen for the screens in the Launcher's tab, without GTK), `display_trial.py` (a change on trial, the question that keeps it and what comes after Keep), `display_reset.py` (the texts of Reset, the same in the settings and in the Launcher), `screen_follow.py` (keeps a window in the middle when the screens change), `widgets.py`, `theme.py` (style sheets and fallback), `pointer.py` (with the controller, the pointer hides and does not touch the items), `focus_navigator.py` (finds the items of any window and moves the focus to the neighbour), `timers.py`, `button_labels.py`, `colors.py`, `tab_icons.py` (category icons) |
| `ui/launcher/` | the Launcher window (`ControllerDialog`), split into mixins: `window.py`, `focus.py` (focus and grab), `gamepads.py` (controllers read, connection and switching), `picker.py`, `confirmation.py`, `navigation.py` (input → action), `app_editor.py`, `mouse_notice.py` (mouse mode notice, over any program), `corner_button.py` (the corner button, shared by the gear, Bluetooth and mouse mode), `bluetooth_button.py` (Bluetooth symbol and state), `mouse_button.py` (mouse mode symbol, state and switching), `power_menu.py` (power button and menu), `windows_view.py` ("Windows" tab: list, actions and free adjustment); `programs.py` (All applications tab: open, move, add) and `programs_view.py` (its drawing); `categories.py` (the quick menu categories and the question of which one to use) and `category_rail.py` (the row of categories, shared by the two tabs), `levels.py` (Screen and sound tab: the selection, brightness and sound), `screens.py` (the screens in it) and `levels_view.py` (its drawing, which does not know the Launcher); `question.py` (a question with two answers in the Launcher's own window); `app_card.py` is an application's card; `tabs.py` holds which tab is in view and switches, `tab_bar.py` is the bar and `screen.py` the base of every tab (`Screen`): a new tab is a subclass and a line in `SCREENS`; `usage.py` (System usage tab: measuring, level of detail, list of programs and closing them) and `usage_view.py` (its drawing, which does not know the Launcher) |
| `ui/config/` | the settings window (`Editor`, in `window.py`) and its mixins: the ten sections (`apps_section.py`, `categories_section.py` (its table is `category_table.py`), `behavior_section.py`, `sounds_section.py`, `screens_section.py` (login and lock screens), `devices_section.py`, `displays_section.py` (monitors: the scale of each screen; its automation fields are `display_automation.py` and the TV is `tv_part.py`), `mouse_section.py`, `actions_section.py`), `app_dialog.py` (edit application), `app_shortcuts.py` (its shortcuts), `icon_picker.py`, `file_picker.py`, `launcher_search.py`, `help_dialog.py`, `onscreen_keyboard.py`, `system_setup.py` (opens Prepare the system and refreshes the notices of the features that depend on it), `login_setup.py` (chooses the login screen), `navigation.py`, `scrolling.py`; `remap/` has the Remap screen (`dialog.py`) and the capture (`capture.py`) |
| `ui/login/` | login and lock screens. The look does not authenticate: `screen.py` (`LoginScreen`: `update` receives what to show, `on_action` returns what the person asked for), `keyboard_view.py`, `button_hints.py` (hints with drawn buttons), `typed_view.py` (dots, or the text, and the cursor), `battery_view.py`, `motion.py` (transitions, drawn from ready pictures; none if the system turns animations off), `worker.py` (the conversation with the original lock, off the drawing thread), `pad.py` (the controllers on these screens, with repetition while held), `physical_keyboard.py` and `scale.py` (drawn in 1920x1080 and multiplied for the real screen). The login: `window.py`, `takeover.py` (waits for a controller button beside the system's screen, covers it with its own picture, closes it and fades to ours; on the way back, `Return` fades our picture over the original once it is drawn), `conversation.py` (user, password, session and power, over a service) and `lightdm.py` (that service; LightDM checks the password), with its types in `lightdm_types.py`. The lock: `lock_window.py` (`LockWatcher`: waits for the lock, puts our window inside its window and takes it out; if anything fails, the original stays), `lock_conversation.py` and `original_lock.py` (reads and fills in the original's field through accessibility, over D-Bus; the original checks the password). Both: `machine.py` (system, battery, network) and `session.py` (is this session in front? if not, the controller is released) |
| `ui/drawing/` | cairo drawings of the Remap screen: `gamepad.py`, `keyboard.py` and `shapes.py` |
| `resources/` | `icons/` (controller drawing; `buttons/<family>/`, each controller button; `login/`), `backgrounds/` (with the credits in `CREDITS.md`), `themes/default/*.css` (look of both screens, with named colours) and `sounds/<event>.ogg`, with the credits in `CREDITS.md` (generated by `tools/build-sounds.py`) |

A new file in `src/` needs an area in `SRC_AREAS` (`tools/select_tests.py`); see
[../testing/strategy.md](../testing/strategy.md).

## Subjects that cross the modules

Who answers for what more than one screen or module does. **None yet** is a valid answer: it says that each place does it in its own way, and that a
defect there tends to come back in another one. A new subject gets its line in the same commit as the fix or the function that showed it.

| Subject | Owner | Guideline | Test |
|---|---|---|---|
| drawing | none yet: each screen redraws and animates in its own way | none | none |
| direction and repetition of the controller | none yet: the reader delivers axes, and each screen makes the direction and the repetition | none | none |
| time limits and waits | none yet: each module counts its own | none | none |
| place of a window on the screen | `ui/common/screen_follow.py`, used by the Launcher, the settings and the question about the screens; the dialogs of the settings do not use it yet | none | `tests/gui/launcher/test_launcher_screen_change_gui.py`, `tests/gui/config/test_displays_section_gui.py` |
| changes to the screens | `system/displays/muffin.py`, with `guard.py`, which undoes what is not confirmed | [decisions](decisions.md) | `tests/integration/test_displays.py` |
| controller reading | `devices/gamepad_group.py`, with the rules of `input/gamepad.py` | none | `tests/integration/test_gamepad_reader.py` |
| navigation between items | `ui/common/focus_navigator.py`, with the rules of `input/spatial.py` | [visual navigation](../guidelines/visual-navigation.md) | `tests/gui/common/test_focus_navigator_gui.py` |
| look and behaviour of the screen items | `ui/components/` | [new screen](../guidelines/new-screen-same-window.md) | `tests/system/test_dependency_rules.py` |
| windows of other programs | `system/x11_windows.py` and `system/window_control.py` | none | `tests/gui/common/test_window_control_gui.py` |
| user data | `config/store.py` | [decisions](decisions.md#user-data) | `tests/integration/test_config_store.py` |
| texts and language | `i18n.py` | [translation](../../CONTRIBUTING.md#translation) | `tests/system/test_translatable_strings.py` |
| life of the service between sessions | `debian/usr/lib/fastpad/start-service.sh`, run at each login | [lifecycle](lifecycle.md) | `tests/system/test_session_service.py` |
| exclusive input of the Launcher | `ui/launcher/focus.py`; messages through `warn()`, in `ui/launcher/window.py` | none | `tests/gui/launcher/test_warning_gui.py` |
| isolation of the tests | `tests/conftest.py` | [strategy](../testing/strategy.md) | the check in the file itself, before each test |
| contents of the packages | `tools/build-deb.sh` and `tools/build-appimage.sh` | none | `tests/system/test_packaging_modules.py`, `tests/system/test_appimage.py` |
| talk to a TV | `modules/tv_contract.py`, reached through `modules/tvs.py` | none | `tests/integration/test_tv_contract.py`, `tests/system/test_dependency_rules.py` |

## Data

| File | Who writes it | How |
|---|---|---|
| `~/.config/controller-launcher/` | only `config/store.py` (`migrate_legacy_folder`) | folder from before the FastPad name (1.0.0): only read, never changed. At startup, the monitor and the settings window copy it whole to `~/.config/fastpad/` if the new one does not exist (copy into a temporary folder next to it and `rename`: there is never half a folder) |
| `~/.config/fastpad/config.json` | only `config/store.py` | reading never writes; writing re-reads, changes and replaces the whole file under `flock` on `config.lock`, mode 0600. Invalid JSON is copied to `config.json.corrupt`; a file from before 1.0, to `config.json.pre-1.0` (once). Format and keys: [../user/reference.md](../user/reference.md#configjson) |
| `~/.config/fastpad/known_devices.json` | `devices/catalog.py` (monitor and settings) | catalog of known controllers; same lock, atomic write and `.corrupt` |
| `~/.config/fastpad/modules/lgtv/tv.json` | `modules/lgtv/pairing.py` | the paired TV: address, MACs and the key it gave; folder 0700, file 0600, atomic write. The key never goes to a log or to `config.json` |
| `~/.config/fastpad/modules/lgtv/settings.json` | `modules/lgtv/settings.py` | whether the TV is prepared on its own (off by default), which monitor it is and the HDMI input; same folder and modes |
| `~/.local/state/fastpad/*.log` | `logging_setup.py` | `fastpad.log` (monitor and Launcher) and `fastpad-config.log`, with rotation |
| `~/.local/state/fastpad/display-scales.json` | `system/displays/scales.py` | the last scale of each monitor in each resolution; without it, the one Muffin suggests |
| `~/.local/state/fastpad/display-extend-scales.json` | `system/displays/scales.py` | the scale the person kept for each monitor in Extend, with one scale per screen, when it is not the one it has alone; without it, that one, and without both, 100% |
| `~/.local/state/fastpad/display-modes.json` | `system/displays/scales.py` | the last resolution each monitor had when not duplicated; without it, the one in use, or the preferred one |
| `~/.config/fastpad/scripts/` | `system/displays/scripts.py` | scripts of the old automation rules, saved with only the name; nothing is written there anymore |
| `$XDG_RUNTIME_DIR/fastpad-display-automation` | `system/displays/automation.py` | which monitors the automation has already handled in the session, how the scripts ended and the layout that waits for the TV |
| `$XDG_RUNTIME_DIR/fastpad-tv-automation` | `system/displays/tv_automation.py` | exists when the connected TV was already prepared in the session, so that restarting the service does not switch its input again |
| `$XDG_RUNTIME_DIR/fastpad-tv-view` | `system/displays/tv_automation.py` | what the service knows of the TV now, read by the Launcher's tab; it holds the number of the process, and is ignored if that has ended |
| `$XDG_RUNTIME_DIR/fastpad-display-waiting.lock` | `system/displays/tv_screens.py` | held while the screens are temporary, waiting for the TV; Reset, or choosing the temporary screens, writes in it to end the wait |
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
`NEXT_VERSION`, the one in progress, followed by the branch and the commit (`1.3.0~sons.412.241e9e7`), with `~` in place of the betas' hyphen. What the package installs besides the code is in `debian/` (systemd user service, session autostart, udev
rule, settings launcher, icon). Dependencies in `debian/DEBIAN/control`:

- **Depends:** Python 3, PyGObject and GTK 3, `python3-evdev`, `python3-pyudev`, systemd, udev, `procps`, Python's cairo,
  its bridge to GTK (`python3-cairo` and `python3-gi-cairo`; without them the settings window does not open),
  `python3-dbus` (access to BlueZ, Muffin and the brightness without `gi`), `libxtst6` (mouse mode) and `gir1.2-lightdm-1` (the login screen, which comes installed and off).
- **Recommends:** `xdotool`, `wmctrl` and `x11-utils`, which brings `xwininfo` (bringing an open application's window to
  the front), `onboard` (the system's virtual keyboard, used when editing comes from the mouse), `bluez` (scanning,
  pairing and connecting Bluetooth devices), `libcanberra` (the sounds), `libxcb-res0` (which process owns a window, in System usage) and `gir1.2-cmenu-3.0` (the Mint menu categories;
  comes with Cinnamon).

`tools/build-appimage.sh` builds the AppImage (x86_64) from the contents of the `.deb` and, in a container, Python and GTK 3
from Ubuntu 22.04. The parts are in `tools/appimage/`: `opened_libraries.py` finds in the code the libraries opened by `ctypes`, so that they go along; `AppRun` prepares the environment and, without
arguments, opens the Launcher, `sitecustomize.py` removes it from
the programs FastPad opens, and `service.sh` creates the service in the user's folder, unless a FastPad is installed on the
system. Those files would take the place of an installed FastPad's: `resources/setup/retire-appimage.sh`, called by the installed
`start-service.sh` and by `service.sh` itself, removes them. The keyboard udev rule and the Bluetooth service, which the AppImage does not install by itself, come from the Prepare
the system window, whose root script is `resources/setup/setup.sh`. The login screen is not offered from an AppImage alone: it needs
a FastPad installed on the system.
