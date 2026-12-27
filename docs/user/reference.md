# Reference

What each screen, option and button does; where it is saved; the files and the command line. To do a task step by step,
see the [user guide](user-guide.md). The screen names are as they appear in English; the program follows the system
language or the one chosen in Behavior.

## Input modes

The program follows what was used last: **controller** or **keyboard and mouse**. The hints at the bottom of the screens
and the names on the buttons change with it. With the controller in use, the mouse pointer hides and lights up no item;
moving the mouse brings it back.

## Launcher

The screen that appears when a controller connects or when the global shortcut is pressed. At the top, the bar with the five tabs:
[Windows](#windows), [Screen and sound](#screen-and-sound), **Quick menu** (your applications, as cards; the Launcher opens on it), [All applications](#all-applications) and
[System usage](#system-usage). To its right are the Bluetooth button and the gear; to its left, the
[power](#power) and the [mouse mode](#mouse-mode) ones. The Bluetooth and mouse mode symbols are blue with the
function on and faded gray with it off.

| Action | Controller (default) | Keyboard (default) | Effect |
|---|---|---|---|
| Choose | D-pad or analog stick, left and right | ← → (Tab also moves right) | moves between the applications |
| Switch tabs | LB and RB | Page Up and Page Down | goes to the previous or the next one and stops at the ends; each tab remembers where you were |
| Change the category | LT and RT (L2 and R2) | Home and End | with some category created (see below): goes to the previous or the next one and stops at the ends, wherever the selection is |
| Go to the corner buttons | up, from the top of the tab | ↑ | selects Bluetooth; right leads to the gear; left, to mouse mode (skipped while disabled) and then to power; down goes back |
| Confirm | A | Enter (or Space) | opens the chosen application; if it is already open, brings it to the front. On the gear, opens the settings; on Bluetooth, the [Bluetooth](#bluetooth) window, without closing the Launcher; on mouse mode, turns it on (and closes the Launcher) or off; on power, opens the [Power](#power) menu |
| Launch | START | — | the same as Confirm |
| Back | B | Esc | in the quick menu, closes the Launcher; in the other tabs, goes back to the quick menu; on the confirmation, goes back to the list |
| Close application | X | X | closes the chosen application, if it is open (see "When closing an app…") |
| Edit launcher entry | Y | Y | opens "Configure launcher entry" for the chosen application, without closing the Launcher |
| Settings | SELECT | S | in any tab, closes the Launcher and opens the settings |
| Global shortcut | HOME + SELECT + START | Nitro key | with the Launcher in focus, closes it; out of focus, brings it back into focus; with "Configure launcher entry" opened by Y, closes only that (without saving) and goes back to the Launcher |

- Alt+F4 closes the Launcher. Alt+Tab releases the keyboard grab: the first Alt+Tab only releases it, the next one reaches
  the window manager.
- Cards: an open application appears marked; on closing, the card shows "Closing app..." and then "Closed".
- **Tab bar and row of categories:** the selection does not enter them; clicking the icon also switches. If LB, RB, LT or RT is part of
  a shortcut, the switch only happens when it is released without another button having been pressed; if it has another function in
  Remap, that function applies.
- **Categories:** with some created in [Quick menu categories](#quick-menu-categories), a row of icons appears above the cards. The
  first is always "All", with every application. "Launchers", which comes from earlier versions, also has the ones that are in no other
  category. The Launcher opens in "Launchers"; if it does not exist or the Initial Option is in another one, in "All". Each category
  remembers the chosen card while the Launcher is open. The ones hidden in the settings do not appear. Own shortcuts and
  automatic launch apply in any category and tab.
- With no application configured, the Launcher says so; the gear or SELECT open the settings, and in All applications Y adds
  the first one.

**Confirmation** (only with "Show a confirmation before launching the application" on): "Open *name*?" with YES and NO.
Left and right switch; Confirm chooses; X checks "Don't ask again", which turns off the general option
(`confirm_before_launch`); Back goes back to the list.

### Power

The button at the far left, in any tab. Four options side by side: **Suspend** acts at once; **Restart**, **Shut down** and **Log out** ask
first, with NO already chosen. Back (B or Esc) goes back one step, to the tab you were in. The request goes to systemd-logind (or, to log out,
to the Cinnamon session manager); once accepted, the Launcher closes. If it is refused, the reason appears on the screen; Confirm or Back closes the message.
While the system does not answer, the bottom of the screen says "Waiting for the system…" and the menu does not react. A program that blocks the
shutdown makes the system ask for the password, in its own window: it needs the keyboard.

### All applications

Shows the installed programs in the categories of the Mint menu: the categories in a row at the top and, below, the programs of
the chosen one, in alphabetical order. The first one, "All applications", has them all; those in no category (Wine shortcuts,
for example) are in "Others". Outside Cinnamon, the categories come from what each program declares.

| Action | Controller (default) | Keyboard (default) | Effect |
|---|---|---|---|
| Change the category | left and right, or LT and RT | ← →, or Home and End | shows the programs of the category; each one remembers the program it was on |
| Choose | up and down; holding the D-pad or the analog stick repeats | ↑ ↓ | moves between the programs; holding stops at the first one, and a new press up goes to the corner buttons |
| Open | A or START | Enter (or Space) | opens the program, with the confirmation if it is on; if it is already open, brings it to the front |
| Add to the quick menu | Y | Y | adds the program to the end of the application list (`applications`) and marks it with "In the quick menu". With more than one category in view, besides "All", it first asks which one; with a single one, it goes there |
| Remove from the quick menu | Y twice | Y twice | on a program already marked: the first Y asks at the bottom and the second removes the card, with whatever name, icon and arguments it has. Changing program or waiting 5 seconds gives up |
| Back | B | Esc | goes back to the quick menu |

- "In the quick menu" marks a program that has a card with the same command or, with other arguments, a similar name
  ("Steam Big Picture" is Steam). A card for something else opened by it, such as a website in Firefox, does not count.
- The installed programs are read once, on the first visit to the tab.
- With the mouse, clicking a category chooses it, clicking a program opens it, and the wheel moves through the list.
- To change the name or the arguments: in the [settings](#applications) or with Y on the card.

### Windows

The windows shown on the taskbar, from every workspace, except FastPad's own; on entering the tab, from the most recently used to
the oldest, with the minimized ones last. The list follows the ones that open and close.

| Action | Controller (default) | Keyboard (default) | Effect |
|---|---|---|---|
| Choose | up and down | ↑ ↓ | moves along the list; above the first one, the corner buttons |
| Go to it | A or START | Enter | closes the Launcher and goes to the window, even if minimized or in another workspace. Mouse mode stays as it was |
| Close | X | X | the same as the X on the title bar, without confirmation. If it does not close within 3 seconds, the row says so: the program may be asking something |
| Position and size | Y | Y | opens the window's actions |
| Back | B | Esc | goes back to the quick menu; from the actions, to the list |

**Actions**, inside the tab itself (LB and RB do not switch tabs in them) and only the ones the window accepts: maximize or restore, full screen, minimize, "Move and resize" and nine ready-made
positions (halves, corners and center), on the monitor it is on. After the action, the list comes back, with the Launcher still
open. A window minimized in another workspace has no actions: you need to go to it.

**Move and resize** (only in the current workspace): the Launcher becomes a strip at the bottom. The left stick or the D-pad moves,
the right stick resizes; on the keyboard, the arrows move and Shift + arrows resize. Confirm keeps; Back undoes.

### System usage

The last tab. Three cards, **CPU**, **GPU** and **RAM**, each with a gauge, the temperature or the memory in use, and a graph of the last minute;
below, the system's disk and the network. The numbers change every second, and nothing is measured with another tab in view. What has no data on this
machine does not appear.

| Action | Controller (default) | Keyboard (default) | Effect |
|---|---|---|---|
| Open the list of programs | X, A or START | X, Enter (or Space) | the same as clicking "Open programs" |
| Level of detail | Y | Y | switches between simple and detailed, until the Launcher closes |
| Back | B | Esc | with the list open, closes it; otherwise, goes back to the quick menu |

- **Colours:** the gauge and the bar turn orange from 90% on. The temperature turns orange from 75 °C and red from 90 °C.
- **Detailed** adds the swap, the home folder's disk (if it is another one), reading and writing (all the disks added up), the other graphics
  card and the icons of the three programs that use the most CPU, GPU and RAM.
- **RAM** does not count the cache the system gives back when needed.
- **GPU:** with two cards, the gauge shows the dedicated one. NVIDIA needs its own driver. Intel's usage has a "≈": it is estimated from the time the
  card was idle. A suspended card appears as "Asleep" and is not queried, so as not to wake it.

**Open programs:** the ones with a window on the taskbar, except FastPad's own, one row each, with the CPU (share of the whole machine), the GPU
and the memory of everything they opened. A program opened by another one but with a window of its own, such as a game opened by Steam, has its own row.

| Action | Controller (default) | Keyboard (default) | Effect |
|---|---|---|---|
| Choose | up and down | ↑ ↓ | moves along the list; the selection follows the program when the order changes |
| Sort | Y | Y | by CPU, GPU or RAM, always the heaviest first |
| Close | X | X | asks all the windows of the program to close, as in [Windows](#windows). If it has not closed in 3 seconds, the row says so |
| Close the list | B, or up or right to the red ✕ and A | Esc, or ↑ or → to the red ✕ and Enter | with the mouse, click the ✕ |
| Force to close | X again, after the notice | X | ends the program and what it opened. **What was not saved is lost** |

**GPU per program** exists only with an NVIDIA card; without one, the column does not appear. With light use the driver only notes it every few seconds, so
the number may be up to 10 seconds old, or show 0% for a program that uses little. What the desktop draws for a program does not count for it.

A row without numbers ("—") is a program whose process is not known, or that holds up the desktop or FastPad itself: it can only be asked to close.
Programs that share one process, such as those of LibreOffice, show the numbers of the whole process, and they cannot be forced either: the other one would
close too.

## Settings

Opened by the Launcher's gear, by SELECT (or S) or by the program `fastpad-config`. With the controller, the D-pad moves the focus by the layout of the items; A, START or Y activate the
item; B or X go back. With the keyboard: arrows move; Tab goes right and, at the end of the row, goes down (Shift+Tab does
the reverse); Enter or Space activate, Esc goes back. **These keys are fixed:** the key map of Remap applies to the
Launcher.

**In the tables** (Applications and Known controllers), up/down move through the rows and only leave the table at the
ends; left/right lead to the table's buttons without changing the chosen row (in Applications, to Edit), and coming back
from them lands on the same row. With the focus on a row, X (or Delete) removes, with confirmation, and the next row
becomes the chosen one; in Applications, Y edits. The buttons follow Remap. Right below the table in focus, a hint shows
the shortcuts that apply to the row (a connected controller does not offer Remove). In the table, X never goes back to
the Launcher; outside the tables, it still does.

In **Quick menu categories**, the buttons are in the rows themselves: the four directions move between them and A presses the focused one.
X and Y work from any button of the row, and the hint also says what A does.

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

### Quick menu categories

Table with the categories, in the order of the Launcher's row, and how many applications each one has. It shows up to five rows and scrolls
beyond that; with none created, only the **+** appears. "All" is fixed: it only has the eye. Each application is in "All"
and in the one you choose; without a category, also in "Launchers", if you have not deleted it.

| Button | Effect | In `config.json` |
|---|---|---|
| Eye | open, the category appears in the Launcher; closed, the row is faded and the category leaves the Launcher's row, but its applications are still in "All". With a single visible one, the row does not appear; with all hidden, the quick menu shows every application. "All" stays visible, even when hidden, if some application without a category is in no other one ("Launchers" deleted) | `hidden_categories` |
| Sheet with a pencil (Edit) | opens "Configure category": the name and the icon (the first one in the grid is the initial of the name) | `launcher_tabs` |
| Arrows | change the order; at the ends, the one that does nothing is greyed out | |
| − (Remove) | asks first; its applications are left without a category | |
| + (Add category) | opens "Configure category" for a new one; always in view, at the foot of the table | |

### Behavior

| Option | Effect | Key | Default |
|---|---|---|---|
| Language (first row) | System, Português or English. Choosing another one saves the settings and reopens the window in the new language, back on this field; the service switches to the new language on its own as soon as the Launcher is not open. The applications opened by the Launcher, the installation and the menu entries follow the system language | `language` (`system`, `pt_BR`, `en`) | System |
| Open the launcher with any controller | on: any controller opens the Launcher on connecting; off: only those checked in the "Open" column of Known controllers | `any_controller` | on |
| Show a confirmation before launching the application | asks YES/NO before opening | `confirm_before_launch` | on |
| When closing an app, also close the processes it opened | closing sends `SIGTERM` to the application and to everything it opened (a game opened by Heroic, for example); whatever has not exited within 2 s gets `SIGKILL`. Off, it closes only the application | `kill_child_processes` | on |
| Enable debug logs | records detailed events in the logs | `debug_logging` | off |
| Open logs folder (last row) | opens `~/.local/state/fastpad/` in the file manager | — | — |
| Prepare the system (last row) | opens the [Prepare the system](#prepare-the-system) window | — | — |

### Sounds

Changes apply at once, with nothing to restart. If `libcanberra` is missing or there is no audio output, the program works
silently.

| Option | Effect | Key | Default |
|---|---|---|---|
| Play sounds | short sounds when moving through the options, scrolling the settings page (with the stick, the wheel or the touchpad), confirming, going back, and opening and closing windows and applications, in the Launcher and in the settings, and when mouse mode turns on or off. On the FastPad login and lock screens, moving has a sound, and so do the keys of the keyboard and the buttons that stand for them: a click for the characters, and a sound of its own for Delete, Shift, changing the keyboard and showing the password | `sounds_enabled` | on |
| Volume | from 10% to 100%, only for FastPad's sounds | `sounds_volume` | 85% |

### Login and lock screens

| Option | Effect | Key | Default |
|---|---|---|---|
| Use the FastPad lock screen | when the session locks, the FastPad screen appears over Cinnamon's, with a keyboard for the controller. Cinnamon still checks the password; if the FastPad screen fails, the original appears. With **Login screen…** in "when a controller button is pressed", the lock does the same: the original appears first, any button or the D-pad brings FastPad's, and **System screen**, in its corner, goes back; with the other two choices, FastPad's appears at once. It applies a few seconds after the change, with the window still open. Greyed out without `cinnamon-screensaver` | `lock_screen` | off |
| Login screen… | which screen asks for the password when the computer turns on, for the whole computer (asks for the administrator password): **The system's screen**; **Always the FastPad screen**; or **The FastPad screen when a controller button is pressed**: the system's opens first, and any button or the D-pad changes to FastPad's (what was already typed is lost); **System screen**, in its corner, goes back, with the same fade. Using the physical keyboard, the arrows included, hides the keyboard on the screen. An account without a password logs in with Enter. It takes effect the next time the login screen opens; only if chosen before the first restart after installing FastPad, after that restart. Only appears with LightDM and Mint's login screen (`slick-greeter`), `apt` and FastPad installed (not the AppImage alone) | — | the system's |
| Background image… | the image of both screens, up to 40 MB; **Use the original** goes back to FastPad's. Saved as soon as it is chosen, and used from the next lock or login. At login, it is the one of the last user who logged in | `login_background` (path; empty = FastPad's) | FastPad's |

The user's picture is the one from the account settings (`~/.face`). With the FastPad login screen chosen, the service copies it and the background to
`/var/lib/fastpad-login/<user>/`, where the other users of the computer can read them. A user created later only
gets that folder when the login screen is chosen again or FastPad is updated. Going back to the system's screen deletes these copies.

### Known controllers

Every controller ever detected stays on the list, connected or not. Columns: Controller, State
(Connected/Disconnected), Identifier and, with "Open the launcher with any controller" off, **Open** (checks the ones
that open the Launcher on connecting; saved in `autolaunch_devices`). The list updates on its own on connection and
disconnection.

- **Remove:** only disconnected controllers, with confirmation. The controller is forgotten together with the button
  mapping saved for it; if it is connected again, it comes back to the list.
- **Bluetooth…:** opens the **Bluetooth** window (below) to turn the adapter on, scan, pair, connect, disconnect and
  forget controllers, headsets and other peripherals without using the mouse.

### Monitors section

The mode, the resolution, the refresh rate and the scale are in the Launcher's [Screen and sound](#screen-and-sound) tab. The section only
works in Cinnamon.

- **LG TV**, only with an LG TV connected or already paired. FastPad talks to it by the network, without any other program.
  - **Pair:** looks for the TV, which must be on and in the same network. The TV shows a code, to be typed here; an older one only asks whether to accept.
    With more than one found, it asks which. **Pair again** redoes it.
  - **Copy from lgtv**, only before pairing and if the `lgtv` command has an authorization: uses the same one, without a code. The `lgtv` files are only read.
  - **TV input:** the HDMI of the TV in which the computer is connected.
  - **Turn on when connected**, off at first: the service turns the TV on, if needed, and changes it to that input. It also applies
    when the session starts with the TV connected. The TV must be connected when it is turned on for the first time, so as to be recognized. If the TV's address in the network changes, it is found again.
    If the TV does not get there in a minute, the service goes on trying, with growing pauses. Turned off and on again with the cable in place, it goes back to the computer. An app the person opened on it is left alone.
  - **The computer's screen waits for the TV**, with the option above on: in **Second screen**, **Duplicate** and **Extend**, if the TV is off or in another input or app, only the built-in screen stays on, in its own scale.
    When the TV shows the computer again, the layout comes back. If the TV only stops answering, which may be the network, its image is not taken away; in **Second screen** the built-in one comes on too. Choosing another layout in the Launcher
    replaces the one that waits; applying **Built-in screen**, already on, ends the wait. With a third screen connected, the others come on only when the TV was the only one lit. With the lid closed, the built-in screen stays off.
  - While the old script `hdmi-tv-watch` is running, FastPad leaves the TV to it, and saves no `autorandr` profile.
- **Automation:** in **When**, what happens (a monitor is connected or disconnected, or an `autorandr` profile is activated); in **Run script**, the
  path of the file, written, pasted or chosen with the folder button beside it. The path of a file that exists is saved
  shortly after the writing stops; an empty field removes the rule on leaving it. A path with no file changes nothing, and the settings say so on leaving the field. A dot marks, in the list, what already has a rule. The monitors shown are
  the connected ones and those that already have a rule. The service carries the rules out.
  - The monitor is recognized by the device itself, on any port. The rule waits for the connection to stay unchanged for 2 s.
    Logging in with the monitor already on counts as connecting it; restarting the service does not.
  - The script runs from where it is, without being copied, and needs permission to run. Each one runs one
    copy at a time and is stopped after 2 minutes. It receives `FASTPAD_EVENT` (`connected`, `disconnected` or `profile`), `FASTPAD_MONITOR` and
    `FASTPAD_PROFILE`. What it writes goes to `~/.local/state/fastpad/scripts/`; how it ended, to `fastpad.log`.
  - An old rule that also applies a profile goes on doing it, unless it is already active or made for other monitors; **Stop applying** removes
    only that part.
- **Screens: Reset**, with confirmation: only the built-in screen stays on, in its preferred resolution, in the scale the system suggests and without rotation. The layouts, scales and resolutions FastPad remembers are forgotten.
  The pairing and the options of the TV, the rules, **Scale per screen** and the person's own `autorandr` profiles stay. With the lid closed it changes nothing, and says so.
- **Scale per screen (Experimental)**, off at first: with it on, the screens can have different scales, chosen in the tab. It is
  the same option as in Cinnamon's display settings, read and changed in the system; it takes effect at once, with the screens staying as they are
  (turned off, all of them use the main one's scale), and can make programs and games
  slower: the **i** beside it says so, with the mouse over it or when the controller reaches it. It does not appear if the system does not have it.
- **When the screens change,** the settings go to the middle of the main one, in the size that fits it.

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
| Category (only with some created) | the category the card appears in, besides "All" | `tab` (category identifier; empty = no category: "Launchers", if it exists) |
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

## Prepare the system

Installs what some features need outside FastPad, asking for the administrator password only once. It opens from the button in
Behavior, from the **Install** button next to a disabled feature and, in the AppImage, by itself over the Launcher, the first
time it opens with something missing ("Not now" closes it, and it does not open by itself again).

| Item | What it installs | Without it |
|---|---|---|
| Bluetooth devices | BlueZ | the Bluetooth window is disabled |
| System virtual keyboard | Onboard (Florence on Fedora) | FastPad uses its own keyboard |
| Global keyboard shortcut | a udev rule that lets the programs in your session read the keyboard | the keyboard shortcuts of the Launcher and of the applications are disabled; the controller ones work |
| Fix for controllers that do not reconnect | a system service, in `/opt/fastpad-bluetooth` | only its switch, in the Bluetooth window, is disabled |

The login screen is not in this window: it comes installed with FastPad, off, and is chosen in [Login and lock screens](#login-and-lock-screens). If the computer uses a login screen other than Mint's (`slick-greeter`), installing FastPad does not touch it. The system's stays installed and opens if FastPad's fails. If no login screen appears, press Ctrl+Alt+F3,
log in and run `sudo rm /etc/lightdm/lightdm.conf.d/95-fastpad.conf` and `sudo systemctl restart lightdm`.

The fix comes unchecked, because it turns off Simple Pairing (SSP) outside scans. Installed through `install.sh`, it is not
listed here: turn it on directly in the Bluetooth window. After updating the AppImage, the service may ask to be installed again.

- It works with `apt`, `dnf`, `pacman` and `zypper`. Without any of them, the window says what to install.
- If the password window does not open or something fails, the command for a terminal is shown, with **Copy**. Canceling the
  password changes nothing.
- **Undo** removes the keyboard permission and the Bluetooth service; the installed programs stay.

## Mouse mode

The controller works as a mouse, in any program. HOME + Y or the button with a mouse on the Launcher turns it on and off; the
button is disabled without a controller or without the service running. A short notice appears on the screen.

- **Left stick** moves the pointer; **right stick** scrolls the page.
- **Initial functions:** RT, left click; LT, right click; ← and →, back and forward; L3, minimize the window; R3, close the
  window (Alt+F4); RB and LB, next and previous window; SELECT, copy (Ctrl+C); START, paste (Ctrl+V); A, Enter; X, erase
  (Backspace); B, undo (Ctrl+Z); Y, Enter; HOME, middle click. The other buttons start with no function.
- **Switching windows** is the system's Alt+Tab: the list stays open while the button is held and for another 0.6 s, so that
  another press of RB or LB continues in it; then the chosen window comes to the front.
- **Possible functions**, in **Button functions**, separated by type:
  - **Mouse, window or media:** a mouse button (held while the controller's is, for dragging), minimize, maximize or restore and
    close the focused window, next and previous window, play or pause, next track, previous track, mute or unmute, volume up and
    down, screen brightness up and down.
  - **Keys:** Enter, Backspace, Delete, Esc, Tab, Space, copy, paste, cut, select all and undo, in a list; in **Another
    combination**, up to four keys, pressed on a keyboard.
  - **Script or command:** **Choose file...** opens the folders, with the controller too; if the file cannot be run, FastPad asks
    before allowing it. The field below also takes a typed command. It runs without a terminal or a shell (a script without the
    `#!` line, through `/bin/sh`), in the home folder, with the user's permissions.

  The choices apply to the controller in use; without one, to every controller that has none of its own.
- **Functions per program**, in the table at the bottom of **Button functions**, with each entry's program, title and functions;
  confirming on a row opens it, to change or remove it. The buttons it does not change keep the normal function. The program is
  chosen among the open windows. With a piece of the title filled in, the entry only applies to windows that have it (case does
  not matter) and wins over the one for the program alone: that is how a site is recognized, as long as it puts its name in the
  title. It applies to every controller.
- **Button combination**, only in the entries per program: **Add button combination** captures it on the controller, two to four
  buttons, without HOME. Hold the first ones and press the last. In that program, the held ones only perform their own function
  when released alone. "Normal function" takes the combination away. One entry comes ready-made and can be removed: in Firefox,
  with "YouTube" in the title, LB + A plays or pauses the video.
- **The controller belongs to mouse mode only** while it is on: the focused game or program does not receive the buttons.
  FastPad's shortcuts keep working, and with HOME held the buttons do not perform their functions. The buttons of a shortcut,
  including the Y of HOME + Y, only perform theirs when released or after 0.4 s, to give time to complete the shortcut. HOME
  only performs its own when released, if no other button was pressed along with it; so it cannot drag.
- **An application shortcut already saved that clashes with the combination** (HOME + Y, for example) keeps opening the
  application; mouse mode is then turned on by the Launcher button or by another combination.
- **With a FastPad screen open** the controller belongs to it: the mode is suspended and comes back when it closes, already
  with the new settings. Opening an application from the Launcher or with its shortcut turns it off, because a game needs the controller.
  Disconnecting the controller turns it off too.
- **Smooth scrolling:** needs access to `/dev/uinput`, which FastPad does not set up (Steam, for example, grants it).
  Without it, the page scrolls step by step, as with the wheel of an ordinary mouse.

## Screen and sound

Tab of the Launcher, to the left of the quick menu.

- **Brightness** and **Sound,** the two bars on the left: up and down change the level at once, in steps of 10%; left and right go from
  one to the other and to the options; the sound goes up to 150% (the mark shows 100%). A
  (or Enter) on the sound mutes or unmutes it. A bar only appears if the system lets that level be changed. What changes outside FastPad
  shows up within 2 s.
- **With the LG TV paired** ([Monitors](#monitors-section)) and connected, the bars follow the screens that are on: only the TV, one brightness bar, which is the TV's own
  light, and a `›` beside the speaker, which opens the TV's own volume; only the laptop, one, which is the laptop's. With both on (**Extend** or **Duplicate**), a `›` beside the sun and another beside the speaker open a second bar, the TV's: its light, and its own volume, in steps
  of 2%. The bars are then marked with a small **1** (computer) and **2** (TV), and `‹` closes the second one. The arrow is reached with left and right and pressed with A, or clicked. A on the TV's sound mutes it. The arrow of the sound does not appear if the volume is not
  changed by the TV itself (an external sound system). The tab opens with the bars it had the last time the Launcher closed; one whose level was not read again yet does not change, for about a second with the TV.
- **Screens,** to the right of the bars: up and down choose the line, left and right change the value, and nothing changes until **Apply**.
  Left on **Apply**, or on a line with no smaller value, goes to the bars; holding the direction stops at the end of the line. On a
  small screen, or with the screens extended, the tab scrolls. They only appear in Cinnamon: its window manager is what changes the screens.
  - **Screen mode:** **Built-in screen**, **Second screen**, **Extend** or **Duplicate** (with more screens, or without a built-in one, each has its name; Duplicate only offers the
    resolutions they all accept). The mode the screens are in now is filled with blue; the one chosen and not yet applied only has an
    outline. A mode the connected screens do not allow is shown dimmed and cannot be chosen: with a single screen, all of them. A screen that leaves Duplicate goes back to the
    resolution and the scale it had before. With the LG TV off or in another app, the modes that use it are dimmed but can be chosen: applying turns the TV on. With them extended, the main screen can be chosen.
  - **Resolution**, **Refresh rate** and **Scale:** only what the screen accepts, right for more and left for less; with more than one screen on, **Monitor** chooses which
    one to adjust. Cinnamon may require the same scale on every screen: it then changes in all of them. With
    [Scale per screen](#monitors-section) on and the screens extended, each one has its own **Scale** line. A screen that is turned on again comes back with the last scale it had in that
    resolution; extended with one scale each, a screen that was off or duplicated starts at the last scale kept for it in **Extend**, or at the one it has alone, or at 100%; **Duplicate** starts with the scale suggested for the shared resolution.
    When one scale serves every screen, the line says **Scale: all screens**; in **Duplicate** it is that of the shared resolution, so 100% in 1920x1080 looks on a 4K TV like 200% in 4K.
  - **Reset**, in the bottom corner of the tab, below **Apply** with the controller: the same as in the [Monitors](#monitors-section) section, also with a question.
- **Keep this configuration?** takes the place of the tab after each change. Without an answer within 15 s, the screens go back by
  themselves, even if FastPad closes in the meantime. It starts on **Go back**; B also goes back. Closing the Launcher without answering
  undoes the change. If the change uses the LG TV, with **Turn on when connected** on, the TV is first turned on and put on the computer's input: the tab says **Turning on the TV…**, for up to 25 s, and the screens and the 15 s
  only start after that. If the configuration is not kept, the TV goes back to what it was showing, or to its home screen if its image was off. If the TV did not answer, the question says so, and without **Keep** only the built-in screen stays on (with the
  lid closed, the screens go back as they were).
- **If the system refuses the change**, nothing changes, and the tab shows the reason it gave.
- **After Keep**, with `autorandr` installed, FastPad saves the screens by itself in an `autorandr` profile of its own, and updates it the next
  time: `fastpad-` and the first words of the monitor's name (`fastpad-lg-tv`), plus how the screens are when there is more than one connected
  (`fastpad-lg-tv-extend`, in the system's language). When those monitors are connected again, or the session starts
  with them, the service puts the screens back as they were, with their scale; of several profiles for the same monitors, the last one saved
  or applied. A profile of your own for the same monitors serves until you keep something, and FastPad saves nothing and says nothing if yours is the last one
  applied and is already what is on the screens. It never writes in a profile it did not create. A change that is not kept lasts while the monitors stay the same.
- **Without `autorandr`**, the tab asks **Always use it with these monitors?** **Only now** lasts until the session ends; with **Always**,
  Cinnamon keeps the configuration, and asks to confirm once more in a window of its own, which only the mouse and the keyboard reach.
- **When the screens change,** the Launcher goes to the middle of the main one, in the size that fits it, on the same tab.

## `config.json`

`~/.config/fastpad/config.json`, format 17. Keys the program does not know are preserved, including those inside
each application.

| Key | Type | Default | What it is |
|---|---|---|---|
| `config_version` | number | 16 | file format |
| `applications` | list | empty | the applications (fields in "Configure launcher entry"; `disable_confirmation` is kept, with no effect) |
| `launcher_tabs` | list of `{id, name, icon}` | empty | the quick menu categories, in order; `icon` is a theme name, without `-symbolic` (empty = the initial) |
| `hidden_categories` | list of identifiers | empty | the categories hidden in the Launcher; `"*"` is "All" |
| `default_application` | text | the first | Initial Option |
| `any_controller` | yes/no | yes | Open the launcher with any controller |
| `confirm_before_launch` | yes/no | yes | Show a confirmation |
| `kill_child_processes` | yes/no | yes | also close the processes opened by the application |
| `debug_logging` | yes/no | no | debug logs |
| `language` | `system`, `pt_BR` or `en` | `system` | language of the screens; any other value means `system` |
| `sounds_enabled` | yes/no | yes | play sounds |
| `sounds_volume` | 10 to 100 | `85` | volume of the sounds, in % |
| `lock_screen` | yes/no | no | use the FastPad lock screen |
| `login_background` | path of an image | empty (= FastPad's) | background of the login and lock screens |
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
| `mouse_rules` | list of `{program, title, actions}` | YouTube in Firefox | functions per program: window class, piece of the title (may be empty) and only the buttons that change; a combination is `"310+304"` |
| `display_rules` | list of `{event, monitor, monitor_name, profile, load, script}` | empty | monitor automation rules: `event` is `connected`, `disconnected` or `profile`; `script` is the whole path or, in old rules, the name of a file in `~/.config/fastpad/scripts/`; `load` is the profile to apply, only in old rules; only the filled keys are saved |

## Files

| Path | Contents |
|---|---|
| `~/.config/fastpad/config.json` | the configuration |
| `~/.config/fastpad/known_devices.json` | known controllers: name, first and last time seen |
| `~/.config/fastpad/config.json.corrupt`, `known_devices.json.corrupt` | copy of an unreadable file, before it is replaced |
| `~/.config/fastpad/config.json.pre-1.0` | copy of the configuration from before 1.0, made once |
| `~/.local/state/fastpad/lock.log` | log of the lock screen (up to 512 KiB, plus 1 previous one); what is typed never goes into it |
| `~/.config/fastpad/scripts/` | scripts of the monitor automation rules saved with only the name |
| `~/.local/state/fastpad/scripts/*.log` | what each script wrote in its last run |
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
| `--check` | checks dependencies, GTK/GDK, the sound library, udev, controllers and configuration, without opening a window |
| `--debug` | detailed events and error tracebacks in the log |
| `--log-file FILE` | another log file |
| `--open-launcher` | opens the Launcher now (exits with code 3 if one is already open) |
| `--device /dev/input/eventN` | controller to use with `--open-launcher` |
| `--input-mode keyboard\|gamepad` | initial mode of the hints |
| `--version` | shows the version |

`fastpad-config` (the settings): `--device`, `--input-mode`, `--debug`, `--edit-app-index N` (opens application N's
editor directly, counting from 0), `--bluetooth` (opens the Bluetooth devices window directly), `--system-setup` (opens Prepare the system directly), `--prepare ITEMS` (installs
from the terminal what is missing in the system: `bluetooth`, `virtual-keyboard`, `global-shortcut` and `bluetooth-fix`,
comma-separated; and the login screen: `login-screen` (always FastPad's), `login-screen=button` or `login-screen=off`) and `--undo-prepare` (undoes it). In the AppImage, these options come after `config`.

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
- **Programs that share the executable** (LibreOffice Writer and Calc, System Settings modules, Wine games) cannot be told apart
  while running: in All applications they always open again; in the quick menu, with one open, the others also appear open. A
  terminal program is not recognized as open either.
- In a free controller combination, the first button still acts alone if it has a function on the screen (e.g. A in
  A + LB). Start with the button that has no function.
- The buttons of the controller global shortcut also reach the open game: the service does not grab the controller.
- The key map only applies to keys that GTK delivers to the window.
- Key capture by keyboard only: with the controller, the key capture screen only accepts canceling.
- **Security:** the installed udev rule (`70-fastpad-keyboard.rules`) gives the user's session read access to the
  keyboards, so that the global shortcut works with any window in focus. Because of this, any program in the session can
  read what is typed.
- Only X11 and Cinnamon were actually used; Wayland is not handled.
