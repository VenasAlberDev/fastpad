# Changelog

## 1.3.0b
**Beta: it may contain bugs.** The features were tested one by one, but not all together, and some of the latest fixes have not been
checked by hand. 1.3.0 is still in development. The configuration format becomes 17, and the current one is converted automatically.
- **AppImage** (x86_64), updated by Gear Lever and similar tools, and the **Prepare the system** window, which installs what is missing
  with one password and undoes it. FastPad in the system menu opens the Launcher.
- **System usage** tab: CPU, GPU, memory, disk and network, and the open programs, which can be closed or forced to close.
- **Screen and sound** tab: which screens are on, resolution, refresh rate, scale, brightness and volume; a change that is not confirmed
  is undone. **Monitors** section in the settings: `autorandr` profiles and scripts when a monitor connects.
- **LG TV:** FastPad pairs with it, turns it on, puts it on the computer's input and changes its light and volume.
- **Power menu** in the Launcher: suspend, restart, shut down and log out.
- **Login and lock screens** of FastPad, with a keyboard for the controller. Both are off by default.
- **Mouse mode:** A starts as Enter.
- **Fix:** after logging in again, the global shortcut did not open the Launcher.
- **Fix:** choosing a program again before its window appeared started it twice.

## 1.2.0
The Launcher gains tabs, categories, the list of installed programs and the list of open windows; the interface gains sounds; and mouse
mode gains functions per program. The configuration format becomes 16, and the current one is converted automatically.
- **Tabs in the Launcher:** Windows, Quick menu and All applications, switched with LB and RB (Page Up and Page Down on the keyboard). It
  opens on the Quick menu, and B returns there from the others. Bluetooth and the gear are in the right corner, and mouse mode in the left.
- **Categories in the quick menu:** created in the settings, with a name, an icon and an order, and switched with LT and RT. Each one can be
  hidden without being deleted. If you create none, you keep the single list.
- **All applications:** the installed programs, in the categories of the Mint menu. A opens one, or brings it to the front if it is already
  open; Y adds it to the quick menu or removes it.
- **Windows:** the open windows, from the most recent to the oldest. A goes to the window, X closes it and Y maximizes, minimizes, makes it
  full screen, places it in halves, corners or the center, or moves and resizes it with the sticks.
- **Sounds,** short ones, when navigating, confirming, going back, opening and closing, with a volume and an option to turn them off in the
  **Sounds** section of the settings. The package now recommends `libcanberra`; without it, the program works silently.
- **Mouse mode, functions per program or site:** a button, or a combination of buttons, can do something else in a program. One is included:
  on YouTube, in Firefox, LB + A plays or pauses.
- **Mouse mode, new functions:** play or pause, next and previous track, mute and volume; a list of common keys; and choosing a script with
  the controller. X starts as Backspace, B as Ctrl+Z, Y as Enter and HOME as middle click.
- **Fix:** turning mouse mode off with HOME + Y could send the Y to the focused program, and turning it off while it was still turning on did
  not turn it off. Now the buttons of a shortcut only act when released or after 0.4 s.
- **Fix:** Flatpak programs with options in the command did not show as open.
- **Fix:** the Launcher stopped responding for moments while it checked whether the application was already open.
- **Going back to 1.1.1** and saving there deletes the category of the applications. From 1.2.0 on, what a version does not know is preserved.

## 1.1.1
Fixes from testing 1.1.0 with the controllers. The configuration format does not change.
- **Going back with unsaved changes asks before closing:** B, X or Esc in the application editor, in Remap and in the mouse
  mode windows discarded the changes without warning. Now they offer Keep editing, Discard or Save. With no change, the
  window closes right away; the Cancel button still discards.
- **Window that sometimes opened without responding to the controller:** when a screen opened over the Launcher (the
  Bluetooth window, for example), it could ask for the controller before the Launcher released it and be left without it.
  Now it keeps trying until it succeeds.
- **Saving an application without a name or a command** warns and keeps the editor open; before, it closed and lost the
  changes.

## 1.1.0
The controller can now work as a mouse in any program, and Bluetooth devices are managed without a mouse (by keyboard or
another connected controller), with battery level readout. The configuration format does not change.
- **Mouse mode:** HOME + Y, or the button with a mouse in the Launcher, turns it on and off; a short notice appears on the
  screen. The left stick moves the pointer and the right one scrolls; RT and LT are the clicks, with dragging; ← and → go
  back and forward; RB and LB switch windows; SELECT copies and START pastes; L3 minimizes and R3 closes the window.
- **The controller belongs to mouse mode only** while it is on: the focused program does not receive the buttons. A FastPad
  screen suspends it until it closes; opening an application from the Launcher or disconnecting the controller turns it off.
- **Mouse mode settings:** the combination, the pointer and scrolling speeds (25% to 300%, on a slider) and what each button
  does, per controller: mouse button, window action, key combination, command or script.
- **Smooth scrolling** when there is access to `/dev/uinput`; without it, the page scrolls step by step.
- **Bluetooth window** (**Bluetooth…** button under Known controllers and `fastpad-config --bluetooth` option): turn
  the adapter on or off (clearing `rfkill` software blocks automatically), scan for nearby devices for 30 s, pair,
  connect, disconnect and forget controllers, headphones/speakers, keyboards and other peripherals.
- **Device filter:** *Controllers and audio* by default (also showing any already-paired device while hiding unnamed
  Bluetooth beacons), plus *Controllers only*, *Audio only*, *All named devices* and *All devices*.
- **Battery column:** charge percentage, `⚡` indicator while charging or `—` when the device does not report battery,
  covering connected controllers and Bluetooth audio devices.
- **Accidental-disconnect protection:** pressing A on an already-connected row never drops the connection (disconnecting
  uses the **Disconnect** button). **Forget** (button, X or Delete) only applies to disconnected devices, asks for
  confirmation and keeps the button mapping and "Open" mark saved in FastPad.
- **Code-based pairing:** prompts for codes shown on screen (such as Bluetooth keyboards), Yes/No code confirmation and
  PIN or passkey entry (with the on-screen keyboard in controller mode).
- **Sliding switch and reconnection fix (PS4 / clones):** new sliding on/off switch component in the Bluetooth window
  and **Fix for the reconnection problem (PSM 17, BlueZ issue #2380)** option (off by default; asks for administrator authentication once
  via Polkit to keep SSP disabled outside discovery so controllers affected by the BlueZ `L2CAP PSM 17` bug can
  reconnect via the PS/Home button).
  Until the change finishes, the switch is dimmed and still, and accepts no click.
- **Automatic reconnection:** a switch per paired device, in the Bluetooth window. With an unpaired device selected, it only
  fades, without moving.
- **Bluetooth in the Launcher:** a button under the gear, blue with Bluetooth on and gray with it off, that opens the
  window over the Launcher. Both buttons have the same outline, shown only when selected. The badge with the SELECT button under the gear is gone. Up goes through it first and then to the gear.
- **Package and diagnostics:** `python3-dbus` is added to the package dependencies, `bluez` is added to `Recommends`
  and `fastpad-monitor --check` checks for `python3-dbus`.

- **Fix:** connecting a controller with Remap or a button capture open caused an error when updating the controller list.
- **Development versions identified:** installed from a commit that is not an official version, the program shows the branch
  and the commit next to the version (for example, `1.1.0+sons.412.241e9e7`).

## 1.0.0
First stable version: it closes the pending items of the beta phase, with no new features, and the program is now called
FastPad. The configuration format does not change; the controller records move on their own to the new identity
(below).
- **New name, FastPad** (before, Gamepad Launcher): package `fastpad`, commands `fastpad-config` and `fastpad-monitor`,
  service `fastpad.service`, data in `~/.config/fastpad/` and logs in `~/.local/state/fastpad/`. The screen is still
  called Launcher.
- **The data comes along:** at startup, the service and the settings copy `~/.config/controller-launcher/` to
  `~/.config/fastpad/`, if the new folder does not exist yet, with the same permissions. The old folder stays intact, as
  a backup. The logs start from scratch.
- **The installation replaces the old program:** the `fastpad` package replaces `gamepad-launcher` (APT removes it,
  without purge), and `install.sh` removes an old manual installation through its own uninstaller. Configuration and
  catalog are never touched.
- **Dialogs opened by the controller get the focus:** the remove confirmation, Remap, the application editor and Help
  are active when they open, with the button highlighted, even without mouse and keyboard, and give the focus back to the
  window behind when they close.
- **Global shortcut with a dialog open** goes back to the Launcher, as without a dialog. With the editor opened by Y, it
  closes only the editor (without saving) and the Launcher stays open.
- **Tab in the settings:** at the end of a row, it goes down to the next one; Shift+Tab goes the reverse way.
- **Table hints** right below each table, visible only on the one in focus.
- **X and Y on PlayStation controllers** (`sony` and `playstation` drivers): square acts as X and triangle as Y, like the
  buttons in the same position on the other controllers. A button profile saved for a DualShock before this version has
  X and Y swapped.
- **One record per controller:** 8BitDo devices are recognized by the model, and not by the serial number, which may
  change; Bluetooth controllers, by the controller's address, and not by the adapter's. On connecting, the service moves
  the record, the "Open" mark, the button profile and the automatic launch to the new identity.
- **`.deb` package:** the executables come out with `0755` and the rest with `0644`, even when built with `umask 0002`.
- **For contributors:** [CONTRIBUTING.md](CONTRIBUTING.md) with the rules for translation, layers and tests.
- **Documents in English:** the README, the user guide, the reference, the architecture, the tests, the planned
  features, CONTRIBUTING and this CHANGELOG have the English version next to them (`*.en.md`).

## 1.0.0-beta.16
Sixteenth beta of the restructuring for 1.0 (Milestone 7, part 6): the fixes made after the beta.15 test. The
configuration format does not change.
- **Language on a row of its own:** in Behavior, "Language" is on the first row, with the label next to the list, and
  "Open logs folder" is alone on the last row.
- **Acting on a table row that is not the last one:** in Applications and in Known controllers, left and right lead to
  the table's buttons without changing the chosen row, and coming back from them lands on the same row. With the focus
  on the table, X (or Delete) removes with confirmation, keeping the neighbouring row chosen, and Y edits the
  application; the footer shows the shortcuts that apply to the row.

## 1.0.0-beta.15
Fifteenth beta of the restructuring for 1.0 (Milestone 7, part 5): language. The configuration format becomes 14 (the
`language` key; whoever comes from 13 gets the system language, and the previous version reads format 14 without losing
anything).
- **Language in the settings:** in Behavior, next to "Open logs folder", System, Português or English. Changing it
  saves the settings and reopens them in the new language, back on the field; the service switches to the new language
  on its own, as soon as the Launcher is not open, without opening it. The applications opened by the Launcher follow the
  system language.
- **Installation and uninstallation in English or Portuguese,** according to the system language (`install.sh`,
  `uninstall.sh`, manual installation and the package scripts). The menu entries have their name in both languages.
- **The command-line help and errors** (`--help`, wrong option) come out entirely in the program's language, including
  "usage:" and "options:". The settings program shows `gamepad-launcher-config` in the help.
- **Logs and output to the journal in English,** so that they are searched and compared the same way in any language.

## 1.0.0-beta.14
Fourteenth beta of the restructuring for 1.0 (Milestone 7, part 4): documentation, and the fixes made after the beta.13
test. The configuration format does not change.
- **The editor opened by Y shows the connected controller** as "Connected", even when the controller search finishes
  after the editor opens.
- **The global shortcut pressed again right after is honoured:** only the repetition of the same press, which arrives
  within milliseconds, is discarded (before, any shortcut up to 1.2 s after the previous one).
- **The global shortcut with the settings in focus goes back to the Launcher,** like B: it closes the dialogs on top and
  saves. Out of focus, it brings the settings to the front, as before.
- **The warnings have the theme's dark title bar,** and not the system's white one.
- **Documentation reorganized** ([docs/README.md](docs/README.md)): user guide and reference for each screen,
  architecture, decisions, testing strategy, `todo/` and `features/` (one file per pending item and per future feature)
  and the journals in `docs/versions/`. README in Portuguese and in English, GPL-3.0 license (`LICENSE`) and a
  `CLAUDE.md` that only points to the documents.

## 1.0.0-beta.13
Thirteenth beta of the restructuring for 1.0 (Milestone 7, part 3): audit and cleanup of the tests, and three fixes. The
configuration format does not change.
- **Removing a controller from the list no longer brings it back:** it left the applications' automatic launch, but
  came back on saving (Open Launcher or Exit) and appeared checked in the launcher entry editor.
- **Opening the Launcher no longer fails by coincidence:** the monitor, when checking whether a screen was open, held
  its lock for an instant, and whoever tried to open the screen at that instant gave up. The settings window could also
  lose its own.
- **The package now requires `python3-gi-cairo`,** which GTK uses for the drawings of the Remap screen (on Mint it
  already comes with Cinnamon).
- **Tests:** each test was evaluated (report and matrix in the version's journal). Those that searched for text in the
  code, those that checked what no longer exists and the repeated ones were removed; in their place, tests of what the
  screen does (position of the gear, editor by Y, title bar, focus and controller grab in the settings, controller scan,
  no key in the log). Thirteen checks that never ran now run. Deliberate breakages in the focus, navigation and pointer
  areas confirmed that the tests catch them.
- **Suite:** a test that hangs is now ended and counts as a failure, instead of holding up the suite; `--affected`
  follows relative imports. The package tests build a single `.deb`.

## 1.0.0-beta.12
Twelfth beta of the restructuring for 1.0 (Milestone 7, part 2): translation. With the system in Portuguese, the program
stays as before; with another language, in English. The configuration format does not change.
- **Texts in English in the code, Portuguese in the translation file** (`po/pt_BR.po`, gettext): screens, hints,
  dialogs, warnings, `--check`, command-line help and terminal errors. The language comes from the system (`LANGUAGE`,
  `LANG`...).
- **The translation is generated at install time** (`install.sh`) and in the `.deb` package, with no new dependency.
  Without it, the program works in English.
- **What stays in Portuguese:** the logs (to search in them) and the default names saved in the configuration
  ("Controle", "Aplicativo").
- New tests: no screen text is left out of the translation, the translation covers all the texts and the screens in
  English have nothing in Portuguese. The suite runs in Portuguese.

## 1.0.0-beta.11
Eleventh beta of the restructuring for 1.0 (Milestone 7, part 1): only the tests change. The program and the
configuration format do not change.
- **Tests in folders by type** (`unit`, `integration`, `system`, `gui/<area>`, `hardware`) and with names by feature, not
  by version. The 1954 tests from before are all still there.
- **Validating a change without running everything:** `tools/run-tests.py --affected` runs only the tests linked to what
  changed, and `--profile task`, all the screenless tests and the screen tests of the area touched. The full suite is
  still the default.
- **No false green:** without the test X server, the screen tests count as failures, and the summary says what did not
  run and why.
- **Fixed waits replaced with "wait until it happens"** in the slowest tests.
- **Tests that searched for text in the code** became behaviour tests where the replacement was proven. They showed that
  no test noticed if the settings program stopped opening the window or applying its own style sheet.

## 1.0.0-beta.10
Tenth beta of the restructuring for 1.0 (Milestone 6): buttons, fields, lists, tables and dialogs become single
components, used by both screens. The configuration format does not change.
- **The item in focus looks the same on all screens:** the text field now shows the focus, which stays visible when the
  window goes to the background.
- **Look evened out:** corners, text tones and item sizes, which varied for no reason. Nothing changes size any more on
  receiving the focus.
- **Options:** the unchecked box is dark in the tables too, the disabled option is dimmed, and the others react to the
  pointer.
- **The four sections of the settings get the blue outline** when the focus is inside them, not only "Behavior". The
  background no longer changes, so as not to be confused with the item in focus.
- **The Help button can be reached** with the controller and the keyboard; before, only with the mouse.
- **The hidden pointer no longer touches anything:** with the controller in use, the item under it does not light up or
  show its tooltip, in dialogs and lists too. A click or the wheel only bring it back. A screen opened by the controller
  starts without the pointer.
- The look depends less on the system theme: the margin of YES and NO and the background of the cards came from it.
- In a table, going to another window and coming back no longer loses the chosen row.

## 1.0.0-beta.9
Ninth beta of the restructuring for 1.0 (Milestone 5): theme, shortcut in a single field and navigation by position. The
configuration format does not change.
- **Warning boxes, popovers and menus follow the dark theme.** The remove-controller question had light text on a white
  background.
- **A single shortcut field in "Configure launcher entry":** with keyboard and mouse, it shows and captures the keys;
  with the controller, the buttons. Both shortcuts still apply.
- **Navigation through the settings comes from the position of the items on the screen**, through a single component,
  the same for controller and keyboard. A new screen is navigable from the start.
- In Remap, "Restore defaults" is above Cancel and Save: now you go down to move from one to the others.
- **In the Launcher, the keyboard arrows do the same as the controller:** left and right switch applications; up and down
  no longer switch. Some controllers' D-pad also switched applications with up and down.
- **Easier to reach the gear:** "up" leads to it from any application, on the controller and the keyboard. The up-right
  diagonal too, without changing the selected application. Down or left goes back to it.
- The "Initial Option" field shows again when it is selected.

## 1.0.0-beta.8
Eighth beta of the restructuring for 1.0 (Milestone 5): navigation and adjustments from the beta.7 test. The
configuration format does not change.
- **Navigation follows the layout of the screen:** in "Configure launcher entry", the icon is to the left of the name, and
  the name to the right of the icon. "Up" no longer leads from the name to the icon.
- Cancel and Save, and the buttons of the warning boxes, are side by side: only left and right move between them.
- The "Find launchers" button left the screen. The feature is kept until it has a new place.

## 1.0.0-beta.7
Seventh beta of the restructuring for 1.0 (Milestone 5, part 1: finishing). The configuration is converted to a new
format (13) without losing anything.
- **A shortcut of its own for each application**, on the keyboard, on the controller or both, in "Configure launcher
  entry". If the application is already open, it comes to the front. A shortcut equal to the global one or to another
  application's is refused; equal to a system one, it only warns.
- **"Find launchers"** shows installed Steam, Heroic, Lutris, Bottles, RetroArch and ES-DE (also as Flatpak) and adds the
  ones you check.
- **Any connected controller works** in the Launcher and in the settings, including one that came back after being
  turned off, each with its own mapping.
- **Less sensitive analog stick:** a direction requires more travel, and the return to the centre does not count as
  movement.
- **Virtual keyboard for the controller:** editing a field with the controller opens a keyboard that obeys it, with
  capitals, accents, symbols and cursor. "Cancel" undoes what was typed. With mouse or touch, it is still the system
  keyboard.
- **Icon choice in a grid**, usable with the controller alone, with "Automatic icon" and "Browse file...".
- START confirms in the Launcher also when the controller global shortcut does not use START.
- Remap only accepts, for the keyboard global shortcut, keys that the monitor can hear, and accepts all the ones it
  hears.
- The windows show the version in the bottom-left corner.
- `install.sh` reinstalls the same version (before, it seemed to update and did not replace the files), asks before
  reinstalling or going back to a previous version and shows a short output.
- Under the hood: the modules moved from `src/gamepad_launcher/` to `src/`.

## 1.0.0-beta.6
Sixth beta of the restructuring for 1.0 (Milestone 4: interface). The configuration format does not change.
- **With "Open the launcher with any controller" off and no controller checked on the list, connecting a controller no
  longer opens the menu**, whatever the brand. Before, the 8BitDo ones still opened it. The global shortcut still opens
  it with any controller.
- An error in a style sheet no longer prevents the settings window from opening: it uses a simplified look, and the
  error goes to the log.
- The settings program's `--debug-scroll` option and the fallback controller drawing in Remap were removed.
- Under the hood: both screens were split into smaller modules, the look left the code for CSS files in
  `resources/themes/`, and the programs became `gamepad_launcher/monitor_main.py` and
  `gamepad_launcher/config_main.py`. The `gamepad-launcher-monitor` and `gamepad-launcher-config` commands do not change.

## 1.0.0-beta.5
Fifth beta of the restructuring for 1.0 (Milestone 3: input and system). The configuration format does not change.
- **Connecting a controller only opens the menu when it makes sense:** no Launcher application open (nor something it
  opened, such as a Heroic game already closed) and no other controller connected. A controller chosen to launch an
  application still launches it with another controller on, if no application is open. The global shortcut always opens
  it.
- Controller without a serial number over Bluetooth: the button profile and the application's automatic launch apply
  again when the menu opens on connection or by the controller shortcut.
- With the global key and with "Open Launcher", the controller's button profile is used again.
- With LB, RB, LT, RT, L3 or R3 remapped, the Launcher hint shows those names; before it showed "TL", "THUMBL"...
- If the Launcher does not open from the settings, the settings grab the controller again. The warning "Could not release
  the exclusive controller grab in the settings" is also gone.
- Selected text and a table row no longer stay marked when leaving them.
- Application icons are found faster.
- The log no longer repeats the position of the analog stick at rest or held.
- Outside Cinnamon, the capture of the global shortcut no longer points to shortcuts that only exist in Cinnamon.
- Under the hood: reading the controller and the keys, identifying the controllers and the integration with the system
  now have a single code, shared by the monitor, the Launcher and the settings.

## 1.0.0-beta.4
Fixes requested in the validation of beta.3.
- **The global shortcut now toggles.** With a Launcher screen open without focus (picker, settings or the editor of a
  launcher entry), it brings it back into focus; with it in focus, it closes it. It works on the keyboard and the
  controller. Closing the settings this way saves; closing the editor of a launcher entry discards what was not saved.
  During the capture of a key or button in Remap, the shortcut is ignored.
- In the settings, START alone now acts with a small delay (0.4 s), as it already did in the Launcher, so as not to act
  before HOME + SELECT + START is complete.
- **General confirmation only.** "Don't show confirmation" was removed from each launcher entry's screen; the option in
  the settings applies, which is the same as "Don't ask again".
- Configure launcher entry: the icon button no longer changes size and nothing moves when the focus changes. The options
  show which one is selected, as on the settings screen.
- Remap → "Restore defaults" acts only on the open page: controller or keyboard.
- The Nitro key is again the default keyboard global shortcut. Whoever has "no key" saved keeps it until restoring the
  keyboard defaults or choosing another key.

## 1.0.0-beta.3
Third beta of the restructuring for 1.0 (Milestone 2: single configuration).
- **Configuration in a new format (12).** Applications, mappings, shortcuts, controllers and options are kept. The first
  time something is saved, the previous file is copied to `~/.config/controller-launcher/config.json.pre-1.0`. Just
  opening the program does not change the file.
- The monitor and the settings now read and write the configuration through the same code, with a lock between the
  processes. Because of this:
  - saving in the settings or checking "Don't ask again" in the Launcher no longer undoes what the other one saved in the
    meantime;
  - a corrupted configuration is no longer replaced without a copy (it stays in `config.json.corrupt`);
  - the keyboard global shortcut no longer stops when the configuration cannot be saved;
  - an invalid item in the application list no longer prevents the program from opening.
- If saving is not possible (full disk, permission), the settings show the reason, and choosing Exit again closes
  without saving.
- **A fresh install starts empty:** no application, no keyboard global key and detailed logging off. The Launcher and the
  settings say that the list is empty. Existing users are not affected.
- Remap → "Restore defaults" leaves the keyboard global key with none, instead of going back to NitroSense.
- The manual installation's uninstaller also removes the program's subfolders.
- Configurations from versions before 0.10.5 are no longer converted; they are read as they are.

## 1.0.0-beta.2
Second beta of the restructuring for 1.0 (Milestone 1: distribution).
- **Uninstalling no longer deletes your data.** The configuration, the controller catalog and the logs
  (`~/.config/controller-launcher`, `~/.local/state/gamepad-launcher`) stay in place, whether through `uninstall.sh`,
  APT or the Software Manager. To delete them, remove the folders by hand. **Attention:** 1.0.0-beta.1 and earlier still
  delete them when removed; update to this version before uninstalling (`uninstall.sh` refuses to remove an old version
  and explains this).
- If Gamepad Launcher keeps running during the package removal, the removal is now really aborted (before, the warning
  appeared, but `dpkg` went on).
- A single uninstaller, `uninstall.sh` (package or manual installation); `uninstall-manual.sh` and the cleanup of
  prototypes from before the Debian package are gone. Only `install.sh` and `uninstall.sh` stay at the root; the
  development tools went to `tools/`.
- The package now requires `python3-cairo` (without it the settings window does not open) and recommends `xdotool`,
  `wmctrl`, `x11-utils` and `onboard`.
- The settings log records the version on the start line.
- Fixes from the code review of 1.0.0-beta.1:
  - closing an interpreter app (e.g. `python3 game.py`) no longer brings down other processes of the same interpreter,
    nor the monitor;
  - a controller removed from the list also leaves the apps' automatic launch;
  - an unreadable controller catalog, or one with the wrong structure, is no longer overwritten (it becomes `.corrupt`);
  - the app's automatic launch only happens when the controller connects, not when opening the Launcher by the shortcut;
  - a controller with delayed permission no longer stays "Disconnected" in the settings when another connection event
    arrives.

## 1.0.0-beta.1
First beta of the restructuring for 1.0 (Milestone 0: safety net). **No change in use.**
- Tests now run through pytest, with the environment isolated from the real system; without a test X server, the
  interface tests are marked as skipped (before, they passed without running). The full validation went down from ~10
  to ~2.5 minutes.
- New tests describe how the configuration is read and written today, including known problems that will be fixed in
  the next betas.
- Unused code removed. The only visible effect: in the debug log, the `PAD shortcut-input` line records the Start/Select/
  Home buttons configured in the profile.
- In the Debian package the version is `1.0.0~beta.1`, so that `dpkg` orders it before `1.0.0`.

## 0.13.2
- **No "little jump" when closing "Configure launcher entry".** The Launcher rebuilt the whole picker, and the cards went back to the base height before rising again (the running app's card dropped ~14 px). Now it only rebuilds when the name, the icon or the command change, and even then the cards are already drawn at the right height.

## 0.13.1
- **"Configure launcher entry": the specific controllers are now a table**, like "Known controllers" in a simplified version (Launch, Controller, State), instead of the menu. You can check **more than one** controller for the same app. Checking any of them disables "Launch when any controller is connected". It shows up to 3 rows (then it scrolls), aligned with the fields; arrows go through the rows and A/Enter/Space check them.
- New per-app key `autostart_devices` (list); `autostart_device` is still saved with the first one, for previous versions, and old configurations are read without change.

## 0.13.0
- **The configuration is only saved when it changes.** Before, the settings program rewrote `config.json` on every read, even with no difference (which also made the monitor reload the file).
- **Controllers without a serial number:** udev's `noserial` marker is no longer used as an identifier; these controllers are now told apart by the USB port (or, without it, by vendor/model/name). Before, they all fell into the same record.

## 0.12.0
- **Controller global shortcut with a free combination.** On the "Global Shortcut" row of Remap, hold 2 to 4 buttons and release: only that combination then opens the Launcher (key `launcher_pad_combo`). A single button still defines the HOME of the default HOME + SELECT + START shortcut, and "Restore defaults" goes back to it. With a free combination, the buttons keep working normally inside the open Launcher.
- **Shortcuts the system already uses are refused** when capturing the keyboard global shortcut (Ctrl+Alt+T, Alt+Tab, Ctrl+Alt+L which locks the screen, Ctrl+C…), with the reason on the screen. Besides a fixed table, the keys configured in Cinnamon are read (read-only) via `gsettings`, including custom ones.
- **Two ordinary keys** (e.g. F1+F2) now form a shortcut: hold both together. A single key now counts when released or after 450 ms.
- **A D-pad reported as an axis (hat) can be captured** in the D-pad functions of Remap; before, the capture waited forever.
- **Slow reconciliation of the controller list:** every 60 s the settings program checks the controllers present and only updates the screen if the list differs (safety net against lost udev events).

## 0.11.4
- **"Configure launcher entry": alignment and order.** The specific-controller menu now comes **first** in the "Behavior of this launcher entry" section (before the "Launch when any controller is connected" box) and follows the same design as the text fields: label on top and menu at full width, with left and right edges equal to those of the fields (before, the label was at the side and the menu on a step, misaligned). Controller/keyboard navigation follows the new visual order.

## 0.11.3
- **"Configure launcher entry": specific controller in a menu.** The button that cycled through the controllers became a menu like the "Initial Option" one (list with "No specific controller" + known controllers, including disconnected ones), with the label **"Launch automatically when connected"**. The box is now called **"Launch when any controller is connected"**. Choosing a controller in the menu **unchecks and disables** that box; going back to "None" re-enables it. The open menu is navigated by controller/keyboard and B/Esc first closes the menu and only then the window.
- Request made over WhatsApp (first test of the on-demand flow).

## 0.11.2
- **Scroll jump with the wheel over the header of the tables (Applications and Known controllers):** user report: it only happens with the mouse wheel and the pointer resting on a table header (with the controller's analog stick it does not happen). I could not reproduce it in Xvfb (values, geometry and painting follow the scroll), so the fix is structural: the wheel over any part of the tables, header included, **no longer goes through the table's nested scrollable area** — the event goes straight to the page scroll (`scroll-event` forwarded, same handling and GTK inertia). A table with more rows than the area still scrolls inside. Not validated on real Cinnamon.
- `--debug-scroll` also logs the events forwarded from the tables.

## 0.11.1
- **HOME alone opened the Launcher (PCSX2):** the monitor kept track on its own of which buttons were pressed; START/SELECT released while the Launcher held the controller (EVIOCGRAB), or lost events, never arrived and stayed "stuck", so the next HOME completed the combination. Now, on each button press, whatever the device says is **no longer** pressed (`active_keys`) is discarded.
- **"Configure launcher entry" stayed behind the Launcher:** the editor is another process and the Launcher is "always on top"; the window now also stays on top and is activated by the window manager (`present` with the X server time + `xdotool/wmctrl`).
- **Settings with the launcher entry editor open:** the gear, the S key and the controller's Select button now **close the editor (without saving) and open the settings**. Before, the editor held the settings lock and the new process exited without opening anything.
- **Black Launcher that only went away with Alt+F4:** real log: the Launcher closed at 21:39 (it opened the settings) and at 21:41, when the editor ended, the follow-up timer rebuilt the **already closed** window. The timer now stops if the Launcher has closed.
- **Blue tooltip over the card with the invisible pointer:** `gtk-enable-tooltips` was not enough; in controller mode the cards and the gear have **no tooltip text** (it comes back in keyboard/mouse mode).
- **Launch an app when a specific controller connects:** in "Configure launcher entry", when "Launch automatically when a controller connects" is checked, the **Controller:** button appears, cycling between "Any controller" and the known controllers (including disconnected ones). New per-app field `autostart_device` (empty = any controller; old configurations stay valid). An app with a specific controller also allows that controller to open the Launcher when "Open the launcher with any controller" is off.
- **Scroll jump (not reproduced):** the known controllers table is no longer a nested scrollable area when it fits on the screen (it only scrolls inside above ~5 controllers). The detector now also measures the **content drift** (the "Known controllers" title moving beyond the scroll) and uses a 100 px jump threshold; use `gamepad-launcher-config --debug-scroll` and send the `SCROLL` lines if it comes back.
- **Closing an app also closes what it opened (e.g. PCSX2 opened by Heroic):** the Launcher's X now takes a snapshot of the app's family — descendants (PPID), processes of the same session (the Launcher starts each app in a session of its own, which catches even "orphans" such as Flatpak's `xdg-dbus-proxy`) and of the same systemd scope `app-*-PID.scope` —, asks them to end (SIGTERM, children first) and, after 2 s, uses **SIGKILL** on whatever is left. The Launcher and its ancestors are never included. New option in Settings → Behavior: "When closing an app, also close the processes it opened" (on by default; key `kill_child_processes`). Evidence: `ps` during the game showed `heroic > pcsx2.sh > bwrap > bwrap > pcsx2-qt` in the same session as Heroic; before, only Heroic's main process got SIGTERM and PCSX2 (scope `app-flatpak-net.pcsx2.PCSX2-*.scope`) stayed alive.
- Tests `tests/test_0111_*`; version 0.11.1.

## 0.11.0
- **Going back to Steam from Heroic:** the real log showed `Janela existente ativada: Heroic` (works) but `Solicitada ativação da instância existente: Steam (Big Picture)` (does not work). Activation only looked for a **title** containing the configured name; Steam's window is called "Steam", never "Steam (Big Picture)", so it fell back to relaunching `steam -bigpicture`, which does not bring the window to the front. Now it also finds the window by **class** (executable) and by the app's **PIDs**, discards small helper windows, prefers the visible/largest one and activates it (un-minimizing it). A second activation 0.35 s later (separate process) prevents the window manager from giving the focus back to the previous window when the Launcher closes.
- **"Closing app..." on the card:** when closing an app the card turns amber, shows "Closing app..." and pulses; when it ends it shows "Closed" in green (fading out smoothly) and goes back to the normal state with the app's name.
- **Remap → Controller:** the global shortcut row is now "Global shortcut (opens the Launcher)" and shows `HOME + SELECT + START` (with the buttons currently assigned; clicking captures the HOME button). The text "Global shortcut: ..." next to "Restore defaults" is gone (the button already shows the new value; the footer goes back to the default hint).
- **Options:** "Accept any controller" became "Open the launcher with any controller"; the log option became "Enable debug logs".
- **"Open" column of the controllers table:** it disappears while "Open the launcher with any controller" is on (in that mode it filtered nothing); turning the option off brings it back and only the checked controllers open the Launcher. An app's automatic launch now applies to any controller when the option is on. The saved selection is kept.
- Tests `tests/test_0110_*`; version 0.11.0 (last of the alpha).

## 0.10.21
- **Nitro key (and any other) in the global shortcut:** X11 only sees key codes up to 247; NitroSense arrives as `KEY_PRESENTATION` (425) and never showed up in the capture (you could only go back to it with "Restore defaults"). The global shortcut capture now also reads **evdev** (`src/key_capture.py`, without grabbing: the system keeps receiving the keys) and accepts any code, alone or in combination, besides the GTK path. Keys that X11 does not name have no GDK name (the label shows "NITRO KEY").
- **Simplified capture:** all the capture screens (button, key and global shortcut) show only "Waiting for input...".
- **Clicking a button of the "Buttons and actions" grid** opens Remap **and already starts the capture for that action** (controller button or key, according to the mode in use). Cancelling the capture leaves Remap open to save/cancel.
- **"Remap" button back** in the "Buttons and actions" header (it only opens the dialog). Navigation: controllers table → Remove → Remap → grid.
- **B/Esc exits directly:** the "deselect" step in the settings and in the Launcher is gone. On a secondary screen (dialogs) B closes the window and goes back to the previous one; in the Launcher's confirmation it goes back to the picker; an open menu closes first.
- **Opening the Launcher from the settings without a controller connected** failed (real log: "Nenhum controle acessível foi encontrado para abrir o Launcher"); now it opens in keyboard/mouse mode.
- Tests `tests/test_01021_*`; tests that pinned the two-step B and the absence of the Remap button were updated (the requirement changed). New module `key_capture.py`.

## 0.10.20
- **Remap navigable with the controller:** the dialog's navigation was a flat list (←/→ only worked on Cancel/Save; you could not switch Keyboard/Controller or reach "Restore defaults"). Now it goes by rows (switcher · one per function · footer), without "wrapping around", with the list scroll following the focus; A activates, B cancels. **Likely cause of "I can't navigate":** in the dialogs the focused button was identical to the unfocused one (CSS `dialog button:focus` equal to the normal one); now focus/hover have a light blue border in all dialogs.
- **"Remap" button removed.** Each button of the "Buttons and actions" grid opens Remap already positioned on the clicked function (including the global shortcut).
- **New controller icon** (same language as the keyboard): body outline and positions taken from the user's SVG, with "keys" for LT/RT/LB/RB, L3/R3, D-pad, A/B/X/Y, SELECT/START/HOME. **Blue = button in use** (follows the Remap draft, including triggers/bumpers), ring on the button of the function being captured; mapped buttons the drawing does not have become "chips". LB/RB/LT/RT/L3/R3 labels on the list too.
- **Global shortcut with a combination** (e.g. Ctrl+Alt+L): the capture accepts modifiers + key (shows "CTRL + …" while waiting for the main key), saves it in `launcher_hotkey_combo` and the monitor only opens the Launcher when the full combination is pressed (left or right Ctrl/Alt/Shift/Super count the same; the main key alone and the old Nitro no longer open it).
- **Removing known controllers:** "Remove" button under the controllers table (disconnected ones only, with confirmation — Cancel is the default). It deletes from the catalog, from `autolaunch_devices` and its button profile, right away on disk; on reconnecting it comes back as a new controller.
- New tests `tests/test_01020_*` (including the monitor's real loop with a fake keyboard); old tests pinned to the Remap button/`issubset`/SVG drawing were updated (reasons in the journal `docs/versoes/0.10.20.md`).

## 0.10.19
- **Remappable global shortcut:** Remap → Keyboard got the row "Global shortcut (opens the Launcher)". The key is captured with the evdev code (what the background monitor really listens to) and saved in `launcher_hotkey_code` / `launcher_hotkey_name`. Choosing another key **replaces** Nitro (before, the monitor always accepted 148/425, so the old key kept opening the Launcher); conflicts with the Launcher keys and modifier keys are refused with the reason. The grid shows the chosen key and clicking the button opens Remap.
- **"Buttons and actions" grid:** first row `Back | ↑ | Confirm`, then `← ↓ →` and `Close app | Edit | Settings`, with the global shortcut taking the last row (without widening the columns).
- **No tooltips with the invisible pointer:** in controller mode the mouse disappeared but stayed over some widget, and GTK showed the tooltip (blue background). Tooltips are now off in controller mode (and hidden if they were already visible) and come back with mouse/keyboard, in the Launcher and in the settings.
- **Controller in Remap:** now uses the supplied SVG (`src/icons/controle_xbox.svg`) on a panel; the button positions for the highlight ring are read from the SVG's own `id`s. There is a fallback drawing if the file is missing. The `icons/` folder goes into the `.deb` package, the manual installation and the uninstallation.
- New tests `tests/test_01019_*`; pins of old tests updated to the new grid.

## 0.10.18
- **The Launcher takes the focus when it appears and grabs keyboard and controller.** The focus request uses the X server time (without it the window manager ignores the request), is **checked** and repeated, with external activation (`xdotool`/`wmctrl`) as a last resort. With the focus, the keyboard is grabbed (`Gdk.Seat` grab) and the controller stays in exclusive grab; everything is released on losing the focus, on closing, on opening the editor/settings and on Alt+Tab (so as never to trap the user). It still does not stay on top when out of focus.
- **Keyboard remapping:** new key `keyboard_mapping` in `config.json` (default: arrows, Enter, Esc, X = close, Y = edit, S = settings). The Launcher executes the **defined** keys (including X closing the app and S opening the settings) and the Launcher/settings hints show those keys and the controller buttons defined in the session.
- **Remap:** **Keyboard | Controller** switcher (opens in the mode in use); key capture with validation (duplicates and modifiers refused with the reason; Esc can be assigned); new keyboard drawing (rounded body, rows of keys, space bar and cable) with the mapped keys coloured and a ring on the item being captured; controller drawing redone in "flat" Xbox style; labels without "/ A", "/ B"…
- **"Buttons and actions" grid:** 3 fixed columns with the arrows in a keyboard "T"; "Part of the shortcut (HOME/SUPER)" and "Launch app (START)" were removed (they are still in Remap). Positional navigation; ↑ on the first row of the table no longer "wraps around" to Remap (leftover from when it was at the top).
- **Margins:** footer status on the same line as the buttons (24 px to the scrollable area); bottom gap in the controllers table; standard spacing between description and button; "Initial Option" with a fixed width (280 px).
- **Help** rebuilt in the application theme (measured contrast ≥ 7:1), with keyboard and controller.
- Tests: `tests/test_01018_*`; old tests updated to the fixed grid, the hints by mapping and the new dialogs. New module `keyboard_mapping.py`.

## 0.10.17
- **Focus scrolling without jumps:** the `Gtk.Viewport` had its own *focus adjustment* and scrolled instantly to the focused widget (measured: +210 px in the same frame), competing with the settings animation. Turned off; focus scrolling is smooth and reaches the ends (the last button of the grid goes to the end; the first block goes back to the top). Evidence: `SCROLL anomalia` in the user's real log (focus on `Button`/`TreeView`).
- **Stable size without focus:** in `:backdrop` the generic `button:backdrop` rule beat `treeview header button`, `button.app-dropdown` and `dialog checkbutton` (table header +2 px, picker 112×58 → 122×60, boxes 52 → 58). Now all states have the same geometry (tested).
- **"Initial Option"** now lists the applications on click (the popover opened empty, 70×46 px).
- **Two-step B/Esc** in the settings and in the Launcher (1st deselects/closes the menu, 2nd exits). In the confirmation, B goes back to the picker.
- **B and the settings' "Open Launcher" work again:** the settings held the `config-window` lock and the child Launcher was refused (`PROMPT lock denied reason=config-window-open`, seen 12× in the real log). The lock is released when starting the Launcher and taken back if it fails. Also fixed an `idle_add(cancel)` that repeated forever.
- **Tables:** columns not resizable/reorderable, spacing between columns reduced (xpad 6), fixed widths with ellipsis and no horizontal scroll; a very long app name no longer widens the window (before 822 → 1697 px).
- **Alignment and spacing:** "Applications" section in the same pattern as the others; Help aligned to the table edge; single scale (`UI_GAP_XS/S/M/L` = 4/8/12/24, section padding 16) for settings, Remap, launcher entry editor, capture and help; 24 px between sections.
- **Remap:** new Xbox-style controller drawing, with blue highlight on the button being captured; list and buttons with the same indent/spacing as the other dialogs.
- **"Buttons and actions" grid:** the focus is no longer lost when the grid rearranges (3↔4 columns) and ← on the global shortcut now navigates.
- **Windows:** controller icon (`gamepad-launcher`) and `WM_CLASS` tied to the `.desktop` (before: generic gear); the Launcher no longer stays on top when out of focus and is no longer modal.
- `debug_logging` is now honoured by the settings (a non-existent `load_config` masked the error).
- Old tests updated to the current specification (`test_01010`–`test_01013`, among others); new tests `tests/test_01017_*`. The test with a virtual gamepad (uinput) is now opt-in (`GAMEPAD_TEST_UINPUT=1`) because the real monitor registered it in the user's catalog.

## 0.10.16
- **Known controllers:** every controller detected (by the background monitor or by the settings) is registered in `~/.config/controller-launcher/known_devices.json`, even without the "Open" option checked. On disconnecting, the record stays as "Disconnected"; reconnections update the same record. `config.json` and `CONFIG_VERSION` were not changed. Limitation: without a serial, the identifier uses `ID_PATH` (depends on the USB port).
- **Immediate detection of connection/disconnection** through udev events (pyudev) in the settings, with debounce; the refresh button and the 3 s scan were removed. Without pyudev there is a fallback periodic scan and a warning in the log.
- **Initial Option** is now on the same line as Add option, Edit and Remove.
- **Hints follow the input mode** (keyboard/mouse × controller) in the Launcher and in the settings: the text below the applications shows only the line for the active mode (e.g. A → Enter), the gear's "SEL" badge only appears with the controller, and the controller hints reflect the remapping. Pointer jitter and analog stick noise do not switch modes. The Launcher passes the mode on to the settings (`--input-mode`).
- Removed the bottom text "No controller found. The configuration is still available by keyboard/mouse."
- **Scrolling:** the scroll jump in "Buttons and actions" **was not reproduced** in synthetic tests (wheel, smooth scrolling, inertia, Muffin). Reduced the relayout proven to be caused by mouse movement (from 2 relayouts per event to 0) and added instrumentation: `SCROLL anomalia` in the settings log (jump, quick reversal, height change) and `--debug-scroll` to log every scroll event.
- Fixed: the "No controller found" row of the list was never shown (`bool(Gtk.ListStore)`); the controllers table hid rows behind an inner scroll; the end of the Remap dialog used a non-existent `Button.set_text`; deliberate movement of the left analog stick did not switch the hints to controller mode.
- New regression tests (`tests/test_01016_*`), including real GUI tests (isolated X server) and hotplug with a virtual gamepad (uinput). New modules: `device_catalog.py`, `device_hotplug.py`, `input_mode.py`.

## 0.10.15
- Replaced the edge overlays and the external scroll bar with a native GTK scrolling area, avoiding competing events near the section titles and improving scroll continuity.
- Switching between mouse/keyboard and controller now responds only to intentional controller actions (press, analog movement above the dead zone or D-pad), ignoring analog noise and release events that caused toggling/flicker of the window controls.
- Keyboard labels are applied right when the Buttons and actions section is initialized, without depending on the first mouse movement or key press.
- Added regression tests for native scrolling, detection of intentional controller activity and initial presentation of the keyboard shortcuts.

## 0.10.14.6
- Increased the vertical spacing of the controller list's text cells from 18 px to 22 px, enlarging the visual gap in the first row of controllers.
- Reduced the space after the Buttons and actions section from 18 px to 6 px, bringing its bottom edge closer to the edge of the lighter inner body.

## 0.10.14.5
- Fixed the generation of the source code ZIP: the packer explicitly writes the Unix attributes (file type and mode 0755) for all executable scripts and rejects executable files without the correct mode.
- Added regression tests that inspect the ZIP metadata, extract with Info-ZIP and check the effective permissions of the files.
- The installer now invokes the Debian builder through `/bin/sh`, avoiding an unnecessary dependency on the execute permission for the internal call; the ZIP still distributes both as executables.
- Extended the validation of the Debian maintainer scripts and of the executables' permissions in the package.

## 0.10.14.4
- Increased the device table text-cell vertical padding from 16 px to 20 px for a clearer gap between the header and first control.
- Reduced the bottom padding of the light settings-content body from 6 px to 0 px.
- Reduced the Botões e Ações section bottom margin from 18 px to 2 px and removed the scroll viewport's extra 14 px bottom margin.
- Removed the extra 3 px vertical spacing between root content sections.

## 0.10.14.3
- Removed scroll-edge overlay widgets and custom scroll-event interception from the settings viewport; GTK now handles wheel/trackpad scrolling directly to avoid competing scroll updates.
- Disabled kinetic scrolling for predictable native wheel behavior while retaining right-stick scrolling and focus-driven scrolling.
- Reduced the settings content bottom padding from 6 px to 0 px, removed the extra bottom margin, and removed inter-section spacing.
- Increased device-table row vertical padding from 9 px to 16 px to make the gap below the header visibly larger.

## 0.10.14.2
- Fixed Debian package construction by normalizing maintainer-script permissions (`preinst`, `postinst`, `prerm`, `postrm`, `config`) to 0755 in the staging tree before `dpkg-deb --build`.
- Preserved executable permissions for shell scripts in the source ZIP.

## 0.10.14
- Added a cross-process configuration-window lock. Global keyboard and gamepad launch requests are rejected while the settings window is open.
- Added explicit diagnostics when a hotkey is ignored because settings are active.
- Reduced vertical spacing between settings sections and increased the first device-row vertical padding.
- The settings window holds its lock for the full GTK main-loop lifetime and releases it on exit.

## 0.10.13
- Generalized keyboard shortcut discovery through udev keyboard classification; no fixed eventN path.
- Added optional configurable multi-key shortcut via launcher_hotkey_combo and multiple single-key codes via launcher_hotkey_codes.
- Added active-session uaccess rule for keyboard input and udev rule reload during installation.
- Expanded --debug logs for discovery, permission failures, reader lifecycle, pressed keys, combo detection and dispatch.
- Reduced settings body bottom padding from 28 px to 6 px.

## 0.10.12 — 2026-12-16

- Instrumented the focus loss/recovery events of the Launcher and the settings, including the duration of the exclusive controller grab/release.
- Instrumented the closing of the dialog and of the settings step by step: cancelling callbacks, releasing the device, destroying the window, releasing the lock and final callback, with the duration in milliseconds.
- Extended the NitroSense diagnostics: enumeration of device capabilities, EV_MSC/MSC_SCAN events, EV_KEY events (code, name and value), detection and dispatch to the GTK thread.
- Instrumented the cascade of the HOME + START + SELECT shortcut to compare detection, dispatch, offer and display of the Launcher.
- Added a log of its own for the settings in `~/.local/state/gamepad-launcher/gamepad-launcher-config.log`; the monitor stays in `gamepad-launcher.log`.
- The log format includes relative monotonic time (`mono_ms`) to correlate the duration and order of events.
- Adjusted the distance between the title and the devices table and reduced the bottom space of the panel.

## 0.10.11 — 2026-12-16

- Fixed the leftover blue highlight of the applications table: blue is restricted to the state in which the table is focused; out of focus, the selection is neutral.
- Moved the enumeration of connected controllers to a background thread to avoid interface freezes during list updates.
- Increased the top margin and reduced the bottom margin of the connected devices section.
- Added safe shutdown of the asynchronous controller list update when the settings are closed.

## 0.10.10 — 2026-12-16

- Halved the inner top padding above the Applications title; the Help button got more compact padding.
- Moved the Initial Option selection to the right of the action buttons, with more spacing between the label and the selector; increased the distance between the table and the first control.
- Optimized the update of the scroll edge indicators to change opacity instead of showing/hiding widgets during scrolling; direct wheel/trackpad events cancel pending focus animations.
- Strengthened the Launcher's focus recovery after closing the editor, asking the window for activation and focus besides presenting it again.
- Added regression test `test_01010_regressions.py`.

## 0.10.9.3 — 2026-12-16

- Fixed upward navigation from the global shortcut item at the end of the Buttons and actions grid: the focus now goes back to the visual neighbour on the previous row, instead of staying stuck on the button itself. Downward navigation still leads to the footer buttons.
- Renamed the description of the internal shortcut item to **Global Shortcut**, distinguishing it from the **Open Launcher** button next to Exit.
- Adjusted the visual state of the last selected row in the Applications table: when the window loses focus, the selection uses a neutral look instead of the active blue.
- Moved the Applications title and the Help button into the scrollable area. Both follow the content while scrolling, instead of staying fixed in the window.
- Added regression tests for navigation, label, visual state of the selection and scrollable placement of the header.

## 0.10.9.2 — 2026-12-16

- Fixed a fatal failure when starting the settings: removed the CSS property `-gtk-icon-size`, not recognized by the GTK 3 parser. The declaration prevented `Gtk.CssProvider.load_from_data()` from completing and ended `config_gui.py` before the window was created. The icon size stays under the control of the GTK widgets and the theme.
- Added a regression test to prevent invalid GTK CSS properties from coming back in the settings style block.

## 0.10.9 — 2026-12-16

- Moved Help to the line of the Applications title, aligned to the right; the title got margins so as not to stick to the top edge.
- Reduced the header height and standardized the three window controls with square dimensions, with larger icons.
- Removed the fixed-step scroll handling; wheel/trackpad events go to GTK for continuous and kinetic scrolling.
- Improved the presentation of the Initial Option popover, with minimum dimensions and explicit display of the options.
- Fixed the loss of the table selection when focusing Edit/Remove; actions now give status feedback.
- Added regression test `test_0109_regressions.py`.

## 0.10.8 — 2026-12-16

- Fixed the grouping of the header buttons: Help, minimize, maximize and close use compact natural widths, without homogeneous cells that spread the controls apart.
- Stabilized the geometry of the Buttons and actions section buttons in the normal, hover, focus, pressed and backdrop states, fixing height, padding and border.
- Added a regression test for both visual problems.

## 0.10.6 — Exclusive input grab and navigation fixes

### Fixed
- The Launcher and the settings take an exclusive grab of the evdev device while one of their windows is active and release the grab when they lose the focus or end. The background reader does not dispatch events while its window is inactive. If taking the grab fails, the Launcher fails safely and keeps gamepad dispatch off, logging a warning.
- Fixed the association of the face button codes observed on the controller in use: `307` is X (close) and `308` is Y (edit). The logical actions stay associated with the letters X and Y; the fix changes the identification of the physical event, not the meaning of the actions.
- 0.10.4 configurations without custom remappings migrate from schema 10 to schema 11. Custom per-device profiles are kept.
- Y opens the launcher entry edit dialog directly; the settings main window stays hidden on that path.
- Navigation in Buttons and actions computes the neighbours by visual row/column, fixing DOWN that moved horizontally. UP on the first row goes back to Remap; DOWN on the last row reaches the footer buttons.
- The settings section keeps the same border thickness in and out of focus; backdrop states also reserve constant dimensions.
- Restored the 4 px spacing and the 112 px width reserved for the three controls of the top bar.

### Tests and limits
- Added nine regressions for exclusive grab, focus, physical X/Y mapping, schema 10 migration, grid navigation, direct editing, geometry in focus/inactivity and spacing of the window controls.
- The exclusive grab is done through `EVIOCGRAB`; in a real run, the kernel must accept the operation on the device. The automated test uses a simulated device and does not replace the physical validation of the controller.
- Automated tests and package building are not equivalent to a real visual GTK test.

### Also in this version

- Integrate the global launcher shortcut as a regular Botões e Ações grid entry, with mode-aware labels.
- Move Remapear to the section header’s upper-right corner and route DOWN through the shortcut entry before the footer.
- Anchor the Launcher gear and SEL hint at the upper-right of the header.
- Move the global "Abrir Launcher" shortcut into the Botões e Ações grid.
- Show the controller combination in gamepad mode and "TECLA NITRO" in keyboard/mouse mode without assuming an unverified hardware key code.
- Place Remapear at the upper-right of the Botões e Ações section, aligned with its title.
- Restore the Launcher gear and SEL indicator to the upper-right header position.
- Stabilize grid navigation so the final action leads to Abrir Launcher before the footer controls.

## 0.10.4 — Right analog scrolling and NitroSense shortcut

### Added
- Global shortcut through the Acer laptop's NitroSense key, supporting the Linux codes `KEY_PROG1` (148) and `KEY_PRESENTATION` (425), to open the Launcher even without a controller connected.
- Keyboard navigation mode when the Launcher is opened by the keyboard shortcut and there is no gamepad connected.
- The actions section now identifies the NitroSense trigger, keeping `START + SELECT + HOME` as an alternative shortcut through the controller.

### Fixed and improved
- The vertical right analog stick (`ABS_RY`) now controls the vertical scrolling of the settings; the left analog stick stays responsible for focus navigation.
- Mouse wheel and touchpad apply the scrolling without restarting an animation on each event, reducing the feeling of heavy dragging.
- Navigating down from the devices list goes through the refresh button and reaches Remap and Buttons and actions.
- Select and the SEL indicator are hidden in the confirmation dialog; Select only opens the settings on the picker's main screen.
- Gear moved to the right and SEL indicator repositioned to avoid misalignment and clipping.
- Configuration migrated to schema 10, keeping the existing applications and profiles.
- The Debian build computes `Installed-Size` and checks that the field is positive.

### Tests and limits
- Included tests for the right analog stick, scrolling, Select in the confirmation dialog, navigation between sections, the NitroSense trigger and the package metadata.
- The NitroSense codes need to be confirmed on the specific Acer hardware; the automated tests do not simulate the physical key.

## 0.10.3 — Layout, actions and navigation refinements

### Added
- Buttons and actions cards arranged dynamically in columns according to the available width.
- Clickable action cards to open the remapper.
- Compact refresh-controllers button with a curved-arrows icon.
- Keyboard references (arrows, Enter, Esc, Tab etc.) when keyboard/mouse navigation is active; gamepad references come back when the controller is used.

### Fixed and improved
- SEL indicator horizontally centred on the gear, which got more prominence.
- Help moved to the top bar; Remap moved to the Buttons and actions section.
- Increased the spacing between sections and reduced the perceived resistance of scrolling.
- Layout adjustments to keep the geometry of the buttons and the adaptation to the window width.

### Tests and limits
- Automated tests of responsive layout, element positions, actionable cards and navigation references.

## 0.10.2 — Settings stabilization and explicit opening of the Launcher

### Fixed
- Header with reserved and stable dimensions when the window is active or inactive; minimize, maximize/restore and close buttons keep the same position.
- Visual order of the window controls: minimize, maximize/restore and close.
- Animated scrolling and a discreet visual indication of content above/below; increased the bottom padding.
- Explicit focus to allow entering the Buttons and actions section with controller navigation.
- The Open Launcher button releases the input device used by the settings, requests the explicit opening of the picker and waits for the startup confirmation before closing the settings window.
- The single-instance lock prevents a second Launcher window from being created when there is already an active instance.

### Tests
- Included tests for focus in Buttons and actions, header geometry in active/inactive states, order and visibility of the buttons and single-instance opening/lock.
- The validation script builds a temporary `.deb` and checks `Installed-Size`; the temporary package is removed at the end.

## 0.10.1 — GTK 3 CSS fix and X/Y mapping

### Fixed
- Removed the CSS property `text-align`, not supported by GTK 3, which made the settings fail when loading the theme. The same failure prevented opening the launcher entry editor.
- Fixed the physical default mapping: Y (`BTN_NORTH`, code 307) edits the launcher entry; X (`BTN_WEST`, code 308) closes the application/triggers the X function.
- Profiles that still had exactly the old default values are migrated; custom remappings are kept.
- Help text updated to `Y: Edit`; the bottom references no longer mention the analog stick.
- Header of the confirmation dialog and gear/SEL area adjusted to avoid visual clipping.
- `build-deb.sh` now computes `Installed-Size` in KiB and checks that a positive value is present.

### Tests
- Created/extended the regression suite for GTK 3 CSS, mapping, migration and package metadata.

## 0.10.0 — Per-controller remapping and reorganization of the settings

### Added
- Remap window with controller identification, illustration and list of functions.
- Individual button capture with the message “Waiting for input...”.
- Remapping profiles separated by the physical identity of the controller; devices without a profile use the default map.
- Help and Buttons and actions section with the configured buttons/functions.
- Attempt to open a system virtual keyboard when focusing text fields with the controller, including Onboard, Florence, Matchbox Keyboard, wvkbd and Squeekboard, keeping the built-in virtual keyboard as an alternative.
- Editing of the icon through the file browser, command, arguments and launcher-entry-specific preferences, including automatic launch and individual disabling of the confirmation.

### Fixed and improved
- The B button on the settings main screen saves and goes back to the Launcher; in modal windows, B closes only the active modal window.
- Settings window centred and limited to the monitor's usable area.
- The launcher entry editor keeps the Launcher open; while the editor is open, controller events are drained without being executed twice. On closing, the configuration is reloaded and the cards are rebuilt.
- Initial Option selector with a dark menu and improved contrast.
- The selected card rises smoothly and goes back to normal when the selection changes, without continuous floating.
- Scroll bar outside the scrollable body; content and margins reorganized for screens of different sizes.
- The configuration migrates the previous data and creates controller profiles without replacing the default mapping or deleting applications and icons.

### Tests
- Tests of migration, preservation of settings, per-controller profiles, remapping actions, modal navigation and automatic launch.

## 0.9.5.4 — Interface preparation (work merged into 0.10.0)

No independent ZIP delivery was identified for this number. The changes requested during this stage were merged and consolidated into 0.10.0:
- Keep the Launcher open while the launcher entry editor is open.
- Simplify helper texts and improve the contrast of the form.
- Open the system virtual keyboard when focusing text fields, without removing the built-in alternative.
- Reorganize the header, scrolling and controller navigation.

## 0.9.5.3 — Launcher entry editor and navigation adjustments

### Added
- Editing of the selected launcher entry with the Y button: icon, name, command, arguments and automatic launch preferences for registered controllers.
- Per-entry option to disable the confirmation before launching.
- Remapping and input capture window, with device identification and capture indication.
- Simplified presentation of the functions and buttons in the Buttons and actions section.

### Fixed and improved
- Horizontal centring of the title and of the YES/NO group, without the gear pushing the other elements.
- Gear triggered by Select; Y reserved for editing the selected launcher entry.
- Selection animation integrated into the rendering routine, avoiding conflict with the raising of running applications.
- Focus navigation in the settings and modal windows; clearing of the selection highlight when leaving tables.
- Forms with a dark theme and reinforced contrast; the Initial Option menu opens below the field.
- Scroll bar placed outside the content body.

### Migration
- Configuration schema updated, keeping existing launcher entries, icons and preferences.

## 0.9.5.2 — Process state and animation fix

### Fixed and improved
- The card goes back to the normal visual state after the associated process ends; zombie processes are not counted as active.
- Monitoring waits for the real end before removing the running state.
- Baseline of active applications raised by 10 px.
- Floating animation enlarged and unified with the horizontal movement of the selection in a single routine, avoiding the jitter caused by two competing animations.
- Main window with a target height of 550 px, limited to the monitor's available area.
- The cursor disappears during controller navigation and reappears when the mouse is moved.
- Narrower scroll bar placed along the side.

## 0.9.5.1 — Numbering fix and interaction with windows

The first delivery of this round was mistakenly identified as 0.9.1; the numbering was corrected to 0.9.5.1, without representing an independent 0.9.1 line.

### Added and fixed
- Increased the height of the main window by about 50 px to fit the card animation.
- When selecting an application that is already running, A tries to activate its existing window instead of starting another instance.
- Support for Alt+F4 to close the Launcher.
- Alt+Tab stays available to the window manager, despite the always-on-top behaviour.
- Refinements to the animation and presentation of the active cards.

## 0.9.5 — Global shortcut, running applications and automatic opening

### Added
- Default global shortcut **Start + Select + Home** to reopen the Launcher.
- Monitoring of the processes associated with the launcher entries.
- Running applications highlighted with a red background and visual raising.
- X action to close the selected application.
- Setting to choose which connected controllers can trigger the automatic opening of the Launcher.
- Transition rule: connecting a second selected controller does not open another instance; the logic re-arms when all the selected controllers are disconnected.
- Per-entry option to launch automatically when a controller from the list connects.

### Fixed and improved
- The analog stick generates one step per tilt and requires a return to the deadzone before generating another movement.
- Gear with its own icon and repositioned Y indication.
- Kept the horizontal layout of the cards.

### Planned
- Detailed button remapping was documented as a future stage and started being implemented in the following versions.

## 0.9.4.3 — Visual focus and exit semantics

### Fixed and improved
- Diagonal access to the gear reduced to 45°, keeping the deadzone.
- Each Behavior checkbox got an individual border; the option in focus is highlighted.
- **Open Launcher** saves, closes the settings and opens the Launcher flow.
- **Exit**, B and closing the window save the changes before ending the settings.

## 0.9.4.2 — Selection limits and settings navigation

### Fixed and improved
- The YES/NO selection is no longer circular: moving past NO or back before YES does not carry the selection to the other button.
- 16% deadzone and a 60° angular criterion to tell horizontal movement apart.
- Removed the helper texts “A Confirm” and “B Back” from the YES/NO buttons.
- Fixed navigating down after Initial Option and the return to the Behavior section.
- Added a border highlight on the Behavior section during navigation.
- Added a button to open the logs folder (`~/.local/state/gamepad-launcher`).

## 0.9.4 — Flatpak and readability of the settings

### Fixed
- Compound commands such as `flatpak run net.pcsx2.PCSX2` are now interpreted as separate executable and arguments, without treating the whole line as a file path.
- GTK CSS reinforced for table headers, buttons, disabled controls, check boxes and focus.
- Settings form reorganized with larger controls and better contrast.
- YES/NO buttons got larger text and adjusted vertical alignment.
- Spacing between cards and analog navigation refined.

## 0.9.3 — Spacing, buttons and navigable settings

### Fixed and improved
- Increased the spacing between cards and refined horizontal navigation with the analog stick.
- Adjusted the mapping of the physical Y/X buttons following the report that X opened the settings; the convention was corrected again in 0.10.1 after checking the evdev codes.
- The settings window got a dark theme, larger controls and an explicit focus navigation sequence.
- Adjusted the diagonal navigation to the gear.
- Tests added for navigation, mapping, layout and styles.

## 0.9.2 — General review of navigation and layout

### Fixed and improved
- Analog sensitivity adjusted for more consistent movements.
- Diagonal navigation towards the gear revised.
- Cards and horizontal area reorganized for more spacing and centring.
- Contrast and colours of the cards refined based on the application icons.
- Instructions of the confirm and back buttons reorganized.
- First adjustments to the application switch animation and screen transition.

## 0.9.0 — Analog state machine and settings through the controller

### Added
- Handling of the absolute axes separated into `src/gamepad_input.py`, with a state machine, activation threshold, neutral zone and re-arm time.
- Calibration of the axes' origin from the initial rest position, with a fallback to the midpoint when the controller starts with the stick pressed.
- Periodic check of the axes for controllers that do not send repeated events after crossing the threshold.
- Gear in the picker header to open the settings, besides the direct shortcut through the Y button.
- Passing of the `/dev/input/eventN` device to the settings, allowing navigation in the settings window with the connected controller.
- Virtual keyboard controllable by the gamepad in text fields.
- Installation with distribution detection: APT/DPKG when available and manual installation with a manifest in `/usr/local` as an alternative.

### Fixed and improved
- The axis must return to the neutral region before accepting the opposite direction, reducing the false command caused by the spring's elastic return.
- The return to the origin must stay stable for a configured period (200 ms in the documented implementation) before re-arming the opposite direction.
- The settings forward navigation to the GTK main thread.
- `uninstall.sh` now picks the removal route that matches the installation method; on the manual route, it removes the files listed in the manifest and offers to keep or delete the personal data.

### Tests
- Added deterministic tests for elastic return, fast crossing of the origin and symmetry of the positive/negative sides of the analog stick.

## 0.8.3 — Fault-tolerant GTK CSS

### Fixed
- Fixed the invalid CSS that prevented GTK 3 from creating the window after detecting the controller: `font-weight: 750` was replaced with `700`, a value accepted by GTK 3.
- Loading the CSS sheet now explicitly logs the success.
- If a future CSS sheet is invalid, the full error is logged and the program tries to apply a simpler fallback sheet.
- If the fallback CSS also fails, the program logs the error and tries to open with the default GTK theme, instead of abandoning the request.
- The Debian package version and the `--version` option were updated to 0.8.3.

### Validation
- `tests-validate.sh` now checks the CSS weights accepted by GTK 3, the metadata and the content of a temporary Debian package. The real rendering still requires a test in the target graphical session.

## 0.8.2 — Initial stabilization and diagnostics

### Fixed
- GTK CSS loading error (`unknown value for property`) fixed.
- systemd user service and startup diagnostics revised.
- First adjustments to the reading of the analog axes to prevent the return of the analog stick from being interpreted as a new opposite direction.

### Tests
- Initial validation of navigation and direction of the analog axes.

---

## 0.8.1 — Additional build and installation fixes

### Fixed
- `build-deb.sh` now generates the package's file listing a single time and queries it without prematurely closing the pipe with `grep -q`, avoiding false `dpkg-deb` warnings about a broken pipe.
- `install.sh` adjusted the permissions of the temporary directory and of the `.deb` file to allow reading by the `_apt` sandbox user, avoiding installation without the sandbox.
- Kept the installation model exclusively through APT/DPKG, with a check of the ownership of the package's files.

### Operational context
- Removal through Cinnamon/Software Manager goes through the package's DPKG hooks, without depending on running `uninstall.sh` separately.
- Does the policy documented in this line of the project keep personal data on normal removal? **No**: the 0.8.1 README still documents the removal of personal settings and logs during `remove`/`purge`, following the decision introduced in 0.8.0. Back them up before removing if you want to keep them.

## 0.8.0 — Life cycle and full ownership by DPKG

### Changed
- Executable, settings, systemd user unit, autostart and menu entry are now installed as files registered by the Debian package.
- `install.sh` builds a temporary `.deb`, validates the required metadata/files and installs with APT; it does not keep a parallel copy in `~/.local/share`.
- `dpkg-query -S` is used to confirm that the executables, the systemd unit, the autostart and the menu entry belong to the `gamepad-launcher` package.
- The `postinst` migrates and ends the old prototypes (`controller-launcher` and old directories in `~/.local/share`) before starting the packaged version.
- The global autostart provided by the package starts the service on later graphical logins, if there is no graphical session reachable during installation.

### Uninstallation and cleanup
- The `prerm`/`postrm` hooks now stop and disable services, stop units generated by autostart, end known processes and clean leftovers of the old prototypes in all relevant local accounts.
- Removal through Cinnamon/Software Manager uses the same DPKG hooks as removal from the terminal.
- **Important decision of this version:** normal removal/purge also deletes Gamepad Launcher's settings and logs in `~/.config/controller-launcher` and `~/.local/state/gamepad-launcher`, as described in the 0.8.0 README. A backup is needed before removing to keep this data.
- `uninstall.sh` now uses APT/DPKG when the package is installed and calls the legacy cleanup when the package has already been removed.

## 0.7.0 — Default diagnostics and robust uninstallation

### Added and changed
- Detailed logs now come on by default in new installations.
- When migrating old configurations (schema 3 or earlier), debug is turned on once; after that, the option chosen by the user in the settings is respected, including when off.
- The settings kept the control to turn detailed logs on/off.
- The rotating log file stays in `~/.local/state/gamepad-launcher/gamepad-launcher.log`.

### Fixed
- The removal routine now stops the service before removing files, including when the removal is started from the Software Manager/Cinnamon via `pkexec`.
- The hook goes through local accounts, tries to stop/disable the `systemd --user` unit, ends remaining processes and removes known overrides and autostarts of the 0.2 prototype.
- DPKG removes the binaries, scripts, unit, autostart, menu entry and icon belonging to the package.
- Normal removal keeps personal settings and logs; `uninstall.sh` explicitly offers the option to delete them (`--purge-user-data`) or keep them (`--keep-user-data`).

## 0.6.0 — Undecorated window and better compatibility with D-pads

### Fixed and improved
- Removed the default decoration of the GTK window, eliminating the window manager's white title bar.
- Refined selection style: only the active option gets a solid colour (green for Yes/selected application and red for No); the alternative stays grey even without focus.
- In the confirmation, the left analog stick switches between Yes and No horizontally; up/down also allows choosing the two options.
- In the application list, the horizontal and vertical axes of the analog stick navigate between options.
- The D-pad now recognizes both button events (`BTN_DPAD`) and hat events (`ABS_HAT`).
- Dead zone and hysteresis keep reducing drift, with repetition while the analog stick is held tilted.
- Kept the logs of `EV_KEY`/`EV_ABS` events, analog normalization and transitions, selection and execution.

## 0.5.0 — Detailed diagnostics and initial analog navigation

### Added
- **Enable detailed debug logs (controller events)** option in the settings; saving tries to restart the service to apply the preference.
- `--debug` and `--log-file` options in `gamepad-launcher-monitor`.
- Rotating log in `~/.local/state/gamepad-launcher/gamepad-launcher.log`, besides output to terminal/journal.
- Logging of `EV_KEY`/`EV_ABS` events, raw and normalized axis values, transitions, selection and execution of applications.

### Fixed and improved
- Style of the confirmation buttons: only the selected option gets a colour; the unselected option stays grey also in the GTK theme's `hover`, `active`, `focus` and `backdrop`.
- In the confirmation, the left analog stick switches horizontally between **Yes** (left) and **No** (right); up/down also selects Yes/No.
- The vertical axis of the analog stick navigates the application list.
- Analog navigation uses repetition while the stick is held tilted, dead zone and hysteresis to reduce drift.

### Installation and diagnostics
- `install.sh` builds a temporary `.deb` with `build-deb.sh` and installs it with APT, resolving the dependencies declared in the package.
- Added diagnostic examples through the settings, `gamepad-launcher-monitor --debug`, `tail -f` on the log file and `journalctl --user`.

## Conventions and notes (from the history up to 0.10.6)

This document gathers the known history of the project, rebuilt from the requests, fixes, deliveries and tests recorded during development. The versions below are the delivery versions identified in this history. No intermediate versions that were never delivered are made up.

- **Source code:** the deliveries shared in this project were distributed as ZIP. The installer can build a temporary Debian package and install it through APT/DPKG; this does not mean the ZIP contains a `.deb`.
- **Tests:** “automated tests” means tests of code, scripts, migration or package building. It is not equivalent to a visual GTK test nor to a physical test on every controller model.
- **Hardware:** the evdev mapping given is the default observed on the 8BitDo Ultimate Wireless / Pro 2 Wired Controller used during development. Other controllers may require remapping.
- **History:** some adjustments were refined in later versions. When an earlier fix was replaced or complemented, this is stated in the later version.

## Known items and validation limits

- The interface must be validated in a real GTK 3 graphical session; automated tests do not fully check appearance, focus, animations or the behaviour of each GTK theme.
- The physical behaviour of buttons, analog sticks and the NitroSense key depends on the device and on the system's evdev/hwdb mapping.
- Activating the window of an application already open depends on the window information available in the graphical environment and on the helper tools installed.
- Invoking a virtual keyboard depends on a compatible virtual keyboard being installed; the built-in keyboard stays as an alternative.
- The final size of the ZIP may vary according to the inclusion of documentation and tests. `__pycache__` and `.pyc` files are not part of the source code distribution.
