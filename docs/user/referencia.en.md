# Reference

[Português](referencia.md)

What each screen, option and button does; where it is saved; the files and the command line. To do a task step by step,
see the [user guide](guia-de-uso.en.md). The screen names are as they appear in English; the program follows the system
language or the one chosen in Behavior.

## Input modes

The program follows what was used last: **controller** or **keyboard and mouse**. The hints at the bottom of the screens
and the names on the buttons change with it. With the controller in use, the mouse pointer hides and lights up no item;
moving the mouse brings it back.

## Launcher

The screen that appears when a controller connects or when the global shortcut is pressed. It shows the applications side
by side, as cards, and, above them on the right, a gear and, under it, the Bluetooth button; on the left, the [mouse
mode](#mouse-mode) one. The symbol of both is blue with the function on and faded gray with it off.

| Action | Controller (default) | Keyboard (default) | Effect |
|---|---|---|---|
| Choose | D-pad or analog stick, left and right | ← → (Tab also moves right) | moves between the applications |
| Go to Bluetooth and the gear | up | ↑ | selects Bluetooth and, again, the gear; down goes back one at a time |
| Go to mouse mode | left, from Bluetooth or the gear | ← | selects the mouse mode button; right goes to the gear, down goes back to the applications. With the button disabled, left goes back to the applications |
| Confirm | A | Enter (or Space) | opens the chosen application; if it is already open, brings it to the front. On the gear, opens the settings; on Bluetooth, the [Bluetooth](#bluetooth) window, without closing the Launcher; on mouse mode, turns it on (and closes the Launcher) or off |
| Launch | START | — | the same as Confirm |
| Back | B | Esc | closes the Launcher (on the confirmation, goes back to the list) |
| Close application | X | X | closes the chosen application, if it is open (see "When closing an app…") |
| Edit launcher entry | Y | Y | opens "Configure launcher entry" for the chosen application, without closing the Launcher |
| Settings | SELECT | S | closes the Launcher and opens the settings |
| Global shortcut | HOME + SELECT + START | Nitro key | with the Launcher in focus, closes it; out of focus, brings it back into focus; with "Configure launcher entry" opened by Y, closes only that (without saving) and goes back to the Launcher |

- Alt+F4 closes the Launcher. Alt+Tab releases the keyboard grab: the first Alt+Tab only releases it, the next one reaches
  the window manager.
- Cards: an open application appears marked; on closing, the card shows "Closing app..." and then "Closed".
- With no application configured, the Launcher says so; the gear (up) or SELECT open the settings.

**Confirmation** (only with "Show a confirmation before launching the application" on): "Open *name*?" with YES and NO.
Left and right switch; Confirm chooses; X checks "Don't ask again", which turns off the general option
(`confirm_before_launch`); Back goes back to the list.

## Settings

Opened by the Launcher's gear, by SELECT (or S) or from the system menu ("FastPad - Settings", program
`fastpad-config`). With the controller, the D-pad moves the focus by the layout of the items; A, START or Y activate the
item; B or X go back. With the keyboard: arrows move; Tab goes right and, at the end of the row, goes down (Shift+Tab does
the reverse); Enter or Space activate, Esc goes back. **These keys are fixed:** the key map of Remap applies to the
Launcher.

**In the tables** (Applications and Known controllers), up/down move through the rows and only leave the table at the
ends; left/right lead to the table's buttons without changing the chosen row (in Applications, to Edit), and coming back
from them lands on the same row. With the focus on a row, X (or Delete) removes, with confirmation, and the next row
becomes the chosen one; in Applications, Y edits. The buttons follow Remap. Right below the table in focus, a hint shows
the shortcuts that apply to the row (a connected controller does not offer Remove). In the table, X never goes back to
the Launcher; outside the tables, it still does.

Back on the main window saves and opens the Launcher. At the bottom:

| Button | Effect |
|---|---|
| Exit | saves and closes. If saving fails, it warns; Exit again closes without saving |
| Open Launcher | saves, closes the settings and opens the Launcher |

### Applications

Table with the Name, Executable and Arguments of each Launcher application, in the order of the cards. "Help" (in the
corner) shows the buttons and keys of each function.

| Item | Effect | In `config.json` |
|---|---|---|
| Add option | opens "Configure launcher entry" for a new application | `applications` |
| Edit | opens "Configure launcher entry" for the selected application | |
| Remove | takes the application off the list (saved on exiting or opening the Launcher) | |
| Initial Option | the application selected when the Launcher opens | `default_application` (application name; default: the first) |

### Behavior

| Option | Effect | Key | Default |
|---|---|---|---|
| Language (first row) | System, Português or English. Choosing another one saves the settings and reopens the window in the new language, back on this field; the service switches to the new language on its own as soon as the Launcher is not open. The applications opened by the Launcher, the installation and the menu entries follow the system language | `language` (`system`, `pt_BR`, `en`) | System |
| Open the launcher with any controller | on: any controller opens the Launcher on connecting; off: only those checked in the "Open" column of Known controllers | `any_controller` | on |
| Show a confirmation before launching the application | asks YES/NO before opening | `confirm_before_launch` | on |
| When closing an app, also close the processes it opened | closing sends `SIGTERM` to the application and to everything it opened (a game opened by Heroic, for example); whatever has not exited within 2 s gets `SIGKILL`. Off, it closes only the application | `kill_child_processes` | on |
| Enable debug logs | records detailed events in the logs | `debug_logging` | off |
| Open logs folder (last row) | opens `~/.local/state/fastpad/` in the file manager | — | — |

### Known controllers

Every controller ever detected stays on the list, connected or not. Columns: Controller, State
(Connected/Disconnected), Identifier and, with "Open the launcher with any controller" off, **Open** (checks the ones
that open the Launcher on connecting; saved in `autolaunch_devices`). The list updates on its own on connection and
disconnection.

- **Remove:** only disconnected controllers, with confirmation. The controller is forgotten together with the button
  mapping saved for it; if it is connected again, it comes back to the list.
- **Bluetooth…:** opens the **Bluetooth** window (below) to turn the adapter on, scan, pair, connect, disconnect and
  forget controllers, headsets and other peripherals without using the mouse.

### Mouse mode section

- **Turn on and off:** the button combination, HOME + Y by default. Click it, hold the new buttons and release: two to four,
  HOME among them, not clashing with the global shortcut or an application's.
- **Pointer speed** and **Scroll speed:** from 25% to 300% of the normal one, on a slider; the tick marks 100%. With
  the focus on it, left and right change it by 25; with the mouse, drag the knob.
- **Button functions:** what each button does with the mode on (see [Mouse mode](#mouse-mode)).

### Buttons and actions

The grid shows the button (or the key, in keyboard mode) of each function: Up, Down, Left, Right, Back, Confirm, Close
app, Edit, Settings and the Global Shortcut. Clicking one of them, or **Remap** (in the corner), opens Remap.

## Configure launcher entry

The editor of an application, opened by Add option, Edit or by Y in the Launcher.

| Field | Effect | Key in `applications[]` |
|---|---|---|
| Icon (left of the name) | opens "Select icon": "Automatic icon" (the program's), "Installed programs" or "Browse file..." | `icon` (empty = automatic) |
| Display name | the name on the card | `name` |
| Executable or command | what is run; it may have several words (`flatpak run org.example.App`). Run without a shell | `command` (required) |
| Arguments (optional) | added to the command | `arguments` |
| Keyboard shortcut / Controller shortcut | the application's own shortcut (see below). The field shows the one of the mode in use; "Remove" deletes only the one on the screen | `shortcut_keys` (key codes), `shortcut_buttons` (button codes) |
| Launch when any controller is connected | when a controller connects, the Launcher opens already launching this application | `autostart_on_connect`, with `autostart_devices` empty |
| Launch automatically when connected (table) | the same, only for the checked controllers | `autostart_on_connect` and `autostart_devices` (identifiers) |

Cancel discards; Save saves. Going back (B, X or Esc) with unsaved changes asks first: Keep editing, Discard or Save; the
same goes for Remap and the mouse mode windows. The first application on the list with automatic launch for that controller is the one
that opens.

**An application's own shortcut:** opens the application (or brings its window to the front) from anywhere, without
going through the Launcher and without confirmation. On the keyboard, a combination with at least one key that is not
Ctrl, Alt, Shift or Super (a typing key requires Ctrl, Alt or Super with it); on the controller, 2 to 4 buttons pressed
together. A shortcut equal to the global one or to another application's is refused; equal to a system shortcut
(Cinnamon or common shortcuts such as Ctrl+C), it only warns. It does not work with the settings open.

**Virtual keyboard:** in a text field, Confirm with the controller opens the program's keyboard (X deletes, Y adds a
space, LB and RB move the cursor, START finishes, B cancels and brings back the previous text; it has Accents, Symbols
and Caps). With the mouse, it opens the system keyboard, if there is one (Onboard).

## Remap

Two pages, **Controller** and **Keyboard**, with a drawing of each. Choose a function and press the button or the key
you want.

- **Controller:** Confirm, Back, Close application, Edit launcher entry, Settings, Launch, Global shortcut (opens the
  Launcher) and the four D-pad directions. Each function needs a different button. The D-pad only serves the D-pad
  functions. The capture only accepts the controller being remapped.
- **Controller global shortcut:** HOME + SELECT + START with the assigned buttons, or a free combination of 2 to 4
  buttons.
- **Keyboard:** the same Launcher functions (Up, Down, Left, Right, Confirm, Back, Close application, Edit launcher
  entry, Settings) and the global shortcut: one key or a combination of up to 4 keys. Modifiers alone do not count.
- **Restore defaults** restores only the open page. Nothing applies until Save.
- The controller mapping is saved **for the controller in use** (`button_mappings[identifier]`); with no active
  controller, it goes to the default for all (`button_mapping`).

## Bluetooth

Window opened by the Bluetooth button in the Launcher, by **Bluetooth…** (in Known controllers) or directly by `fastpad-config --bluetooth`. It manages the BlueZ
adapter over D-Bus and clears `rfkill` soft-blocks when turning Bluetooth on.

- **Top bar:** **Bluetooth enabled** (turns the adapter on or off), **Scan** / **Stop scan** (scanning stops automatically
  after 30 s and pauses before pairing or connecting) and **Show** (*Controllers and audio* [default; includes every
  already paired device], *Controllers only*, *Audio only*, *All named devices* and *All devices*).
- **Table:** columns **Device**, **Type** (*Controller*, *Audio*, *Keyboard*, *Mouse*, *Other*), **Battery** (`85%`,
  `85% ⚡` charging, or `—` when the device reports no charge) and **State** (*Connected*, *Paired*, *Available*,
  *Pairing…*, *Connecting…*, *Disconnecting…*, *Forgetting…*). Battery readings combine `/sys/class/power_supply/` and
  `org.bluez.Battery1`.
- **Row actions:** Confirm (A or Enter) on an *Available* row pairs, marks as trusted and connects; on a *Paired* row,
  connects; on a *Connected* row, **does not disconnect** (prevents accidentally dropping the controller in use). The
  buttons below the table are **Connect / Pair**, **Disconnect** and **Forget** (also X or Delete with the table focused,
  only on disconnected paired devices, with confirmation).
- **Automatic reconnection:** applies to the paired device selected in the table. On (the default when pairing through
  this window), it reconnects by itself when turned on; off, BlueZ does not accept the connection without authorization.
  It is the BlueZ `Trusted` property, stored by BlueZ: nothing goes into `config.json`.
- **Forget × Remove:** **Forget** in the Bluetooth window removes the pairing from the BlueZ adapter, while keeping the
  controller's record, button mapping and automatic launch in Known controllers.
- **Pairing prompts:** displays a code to type on a physical keyboard (closes on its own when done), asks Yes/No code
  confirmation or asks for a PIN/6-digit passkey (using the on-screen keyboard when on a controller).
- **Fix for the reconnection problem (PSM 17, BlueZ issue #2380):** sliding switch off by default. When turned on (asks for administrator
  authentication once via Polkit/`pkexec`), installs `fastpad-bt-ssp.service` (`After=bluetooth.service`), which keeps
  SSP disabled outside discovery so controllers affected by the BlueZ `L2CAP PSM 17` bug can reconnect via the PS/Home
  button, re-enabling SSP automatically during **Scan** so new pairings keep working. Turning the switch off removes the
  service and restores default SSP.
- **Change in progress:** the **Bluetooth enabled** switch and the reconnection fix one are dimmed, still in the current state, and
  accept no other change until the current one finishes.

## Mouse mode

The controller works as a mouse, in any program. HOME + Y or the button with a mouse on the Launcher turns it on and off; the
button is disabled without a controller or without the service running. A short notice appears on the screen.

- **Left stick** moves the pointer; **right stick** scrolls the page.
- **Initial functions:** RT, left click; LT, right click; ← and →, back and forward; L3, minimize the window; R3, close the
  window (Alt+F4); RB and LB, next and previous window; SELECT, copy (Ctrl+C); START, paste (Ctrl+V). The other buttons
  start with no function.
- **Switching windows** is the system's Alt+Tab: the list stays open while the button is held and for another 0.6 s, so that
  another press of RB or LB continues in it; then the chosen window comes to the front.
- **Possible functions**, in **Button functions**: a mouse button (held while the controller's is, for dragging), minimize,
  maximize or restore and close the focused window, next and previous window, a combination of up to four keys, or a command or script. The command
  runs without a terminal or a shell, in the home folder, with the user's permissions. The choices apply to the controller in
  use; without one, to every controller that has none of its own.
- **The controller belongs to mouse mode only** while it is on: the focused game or program does not receive the buttons.
  FastPad's shortcuts keep working, and with HOME held the buttons do not perform their functions. The buttons of a shortcut
  without HOME, and SELECT and START, only perform theirs when released or after 0.4 s, to give time to complete the shortcut.
- **An application shortcut already saved that clashes with the combination** (HOME + Y, for example) keeps opening the
  application; mouse mode is then turned on by the Launcher button or by another combination.
- **With a FastPad screen open** the controller belongs to it: the mode is suspended and comes back when it closes, already
  with the new settings. Opening an application from the Launcher or with its shortcut turns it off, because a game needs the controller.
  Disconnecting the controller turns it off too.
- **Smooth scrolling:** needs access to `/dev/uinput`, which FastPad does not set up (Steam, for example, grants it).
  Without it, the page scrolls step by step, as with the wheel of an ordinary mouse.

## `config.json`

`~/.config/fastpad/config.json`, format 14. Keys the program does not know are preserved.

| Key | Type | Default | What it is |
|---|---|---|---|
| `config_version` | number | 14 | file format |
| `applications` | list | empty | the applications (fields in "Configure launcher entry"; `disable_confirmation` is kept, with no effect) |
| `default_application` | text | the first | Initial Option |
| `any_controller` | yes/no | yes | Open the launcher with any controller |
| `confirm_before_launch` | yes/no | yes | Show a confirmation |
| `kill_child_processes` | yes/no | yes | also close the processes opened by the application |
| `debug_logging` | yes/no | no | debug logs |
| `language` | `system`, `pt_BR` or `en` | `system` | language of the screens; any other value means `system` |
| `autolaunch_devices` | list of `{id, name}` | empty | controllers checked in "Open" |
| `button_mapping` | function → evdev code | A 304, B 305, X 307, Y 308, SELECT 314, START 315, HOME 316, D-pad 544–547 | default controller mapping |
| `button_mappings` | identifier → mapping | empty | each controller's mapping |
| `keyboard_mapping` | function → GDK key name | arrows, `Return`, `Escape`, `x`, `y`, `s` | Launcher keys |
| `launcher_hotkey_code` | evdev code | 148 (Nitro key); 0 = none | keyboard global shortcut, one key |
| `launcher_hotkey_name` | text | empty | display name of that key |
| `launcher_hotkey_combo` | list of codes | empty | keyboard global shortcut as a combination |
| `launcher_pad_combo` | list of codes | empty (= HOME + SELECT + START) | free combination for the controller global shortcut |
| `mouse_pad_combo` | list of codes | empty (= HOME + Y) | combination that turns mouse mode on and off; needs HOME |
| `mouse_pointer_speed`, `mouse_scroll_speed` | 25 to 300 | `100` | mouse mode speeds, in % of the normal one |
| `mouse_actions` | button code → function | initial functions | what each button does in mouse mode; a missing button does nothing |
| `mouse_profiles` | identifier → functions | empty | each controller's functions |

## Files

| Path | Contents |
|---|---|
| `~/.config/fastpad/config.json` | the configuration |
| `~/.config/fastpad/known_devices.json` | known controllers: name, first and last time seen |
| `~/.config/fastpad/config.json.corrupt`, `known_devices.json.corrupt` | copy of an unreadable file, before it is replaced |
| `~/.config/fastpad/config.json.pre-1.0` | copy of the configuration from before 1.0, made once |
| `~/.local/state/fastpad/fastpad.log` | log of the service and the Launcher, in English (up to 2 MiB, plus 4 previous ones) |
| `~/.local/state/fastpad/fastpad-config.log` | log of the settings, in English (up to 1 MiB, plus 3 previous ones) |
| `~/.local/state/fastpad/install.log` | output of the last installation |

Uninstalling deletes none of these files.

Up to 1.0.0 the program was called Gamepad Launcher and kept its data in `~/.config/controller-launcher/`. If
`~/.config/fastpad/` does not exist, the service and the settings copy the whole old folder into it at startup, with the
same permissions; the old folder stays intact, as a backup, and can be deleted by hand. The old logs are not copied.

## Command line

`fastpad-monitor` (the service; normally started by the user's systemd):

| Option | Effect |
|---|---|
| `--check` | checks dependencies, GTK/GDK, udev, controllers and configuration, without opening a window |
| `--debug` | detailed events and error tracebacks in the log |
| `--log-file FILE` | another log file |
| `--open-launcher` | opens the Launcher now (exits with code 3 if one is already open) |
| `--device /dev/input/eventN` | controller to use with `--open-launcher` |
| `--input-mode keyboard\|gamepad` | initial mode of the hints |
| `--version` | shows the version |

`fastpad-config` (the settings): `--device`, `--input-mode`, `--debug`, `--edit-app-index N` (opens application N's
editor directly, counting from 0) and `--bluetooth` (opens the Bluetooth devices window directly).

Service: `systemctl --user status fastpad.service`; service log: `journalctl --user -u fastpad.service`.

## Known limits

- **Controller identity:** over Bluetooth, the controller's address counts: each device is distinct. On 8BitDo devices,
  the model counts (the receiver sometimes changes the serial number and the port): two identical devices become a
  single record. On the others, with a serial number, each device is distinct; without one, the USB port counts, and the
  same controller on another port becomes another record. With neither, identical controllers are confused. On
  connecting, a controller registered under the rule from before 1.0.0 takes with it the button profile, the "Open"
  mark and the automatic launch; with several Bluetooth controllers, which before 1.0.0 shared a single record, the one
  that takes them is the first to connect.
- **The X and Y buttons** follow the position: the left one is X (close) and the top one is Y (edit). The program knows
  the numbering of `xpad` (8BitDo, Xbox) and that of the kernel standard in the `hid-sony` and `hid-playstation` drivers
  (DualShock, DualSense). A controller with another driver that numbers these two buttons by the kernel standard shows
  them swapped. Workaround: Remap, per controller.
- The Remap drawing is always that of an Xbox-layout controller; analog triggers and extra buttons are not
  distinguished.
- In a free controller combination, the first button still acts alone if it has a function on the screen (e.g. A in
  A + LB). Start with the button that has no function.
- The buttons of the controller global shortcut also reach the open game: the service does not grab the controller.
- The key map only applies to keys that GTK delivers to the window.
- Key capture by keyboard only: with the controller, the key capture screen only accepts canceling.
- **Security:** the installed udev rule (`70-fastpad-keyboard.rules`) gives the user's session read access to the
  keyboards, so that the global shortcut works with any window in focus. Because of this, any program in the session can
  read what is typed.
- Only X11 and Cinnamon were actually used; Wayland is not handled.
