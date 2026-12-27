# Decisions still in force

One decision per item: what holds, since when and why. When a decision stops holding, it leaves this file (the history
stays in the version's journal). How the program is organized: [overview.md](overview.md).

## User data

- **Only `config/` touches `config.json`; reading never writes.** Writing re-reads, changes and replaces the whole file
  under `flock`. *Origin:* beta.3. *Reason:* there were two readers with different rules; the settings window overwrote a
  corrupted file without a copy, and simultaneous writes by the monitor and the settings window collided (reproduced
  before the fix).
- **Invalid JSON is copied to `config.json.corrupt` before being replaced; a file that could not be read is never
  replaced.** *Origin:* beta.3. *Reason:* never lose the user's configuration.
- **Format 17.** Format 12 removed the migrations from before 1.0 and two obsolete keys; before the first write in the
  new format, the old file is copied once to `config.json.pre-1.0`. Format 13 added the per-application shortcuts; 14,
  the language (`language`; whoever comes from 13 gets `system`); 15 stores "Launchers" in `launcher_tabs`,
  as an ordinary category that can be deleted (up to 14 it showed up on its own next to the created ones); 16 lets HOME have a
  function in mouse mode, and maps coming from 15 get the initial one; 17 makes A start as Enter there, and maps coming from 16 get it where A had no function. Changing the format or `CONFIG_VERSION` requires a
  migration and tests. An older version that reads a newer format does not downgrade it and keeps the keys it does not
  know; those inside each application, only from 1.2.0 on (up to 1.1.1, they are lost when it saves). *Origin:* beta.3, beta.7 and beta.15.
  *Reason:* no compatibility with formats from before 1.0, at minimal cost and without deleting anything.
- **Uninstalling never deletes the configuration, the controller catalog or the logs.** *Origin:* beta.2. *Reason:* up to
  beta.1 uninstalling deleted them without asking.
- **Defaults for a fresh install:** no application, detailed logging off and the Nitro key (code 148) as the keyboard
  global shortcut. The developer's personal defaults live in `dev/local-defaults.json`, outside git, and only apply in
  the source tree. *Origin:* beta.3; the Nitro key came back in beta.4, "for now", at the developer's request.
- **Controller identity** (`devices/identity.py`, the key of the catalog, of the "Open" list, of the button profiles and
  of the automatic launch): Bluetooth with `uniq` is `bluetooth:<address>`; every 8BitDo device (`ID_VENDOR_ID=2dc8`,
  through the receiver or not) is `device:<vid>:<pid>:<name>`, with no serial or port; the others follow the previous
  rule (serial, `ID_PATH`, model). When a controller whose identity changed connects, the monitor moves what was saved
  under the old one to the new one (`ControllerLauncher.migrate_identity`); if both exist, they become one and the new
  one's profile stays. The JSON format does not change. *Origin:* 1.0.0, items 11 and 12. *Reason:* the receiver
  sometimes reports another serial and changes port, and every Bluetooth controller had the adapter's identity.
  *Accepted limits:* two identical 8BitDo devices become a single record; the migration only finds what was saved under
  the old identity the controller reports when connecting (an old serial or port stays in the table); and, since before
  all Bluetooth controllers had the same identity, the first to connect after 1.0.0 takes what was saved under it, and
  the others start with nothing.
- **Old folder copied, never moved:** at startup, the monitor and the settings window copy `~/.config/controller-launcher/`
  to `~/.config/fastpad/` only if the new one does not exist (`store.migrate_legacy_folder`); the old one stays as a
  backup, and the logs start from scratch. *Origin:* 1.0.0, Block E. *Reason:* change the name without losing or
  risking the data; whoever goes back to the previous version still finds its folder.
- **`disable_confirmation` stays in the JSON, with no effect.** Only the general confirmation applies. *Origin:* beta.4.
  *Reason:* two confirmation options were confusing; the field stays so as not to touch user data.

## Code

- **No Python package:** the modules live in `src/` and import each other by their path inside it; the entry points run by
  the file's path. *Origin:* 2026-12-18 (undid beta.3's `gamepad_launcher/`). *Reason:* one level fewer; it brought no gain
  for a program for a single distribution.
- **Layers checked by a test** (pure rules, system, interface, entry points), described in
  [overview.md](overview.md#layers). *Origin:* beta.1.
- **Large screens split into mixins:** a method moves to another file without being edited and `self.x` still works.
  *Origin:* beta.6.
- **Only `ui/gtk.py` pins GTK 3 and GDK 3.** *Origin:* beta.6.
- **Screen components** (`ui/components/`): each component is a subclass of the GTK widget, with the base as a mixin;
  the A button calls `confirm()` (not `activate()`, which GTK already has); components receive functions, never the
  domain; only they create or subclass GTK widgets. A new component is only born with two real uses or to remove a
  special case from somewhere else. *Origin:* beta.10. *Reason:* recurring defects (focus, highlight) because each screen
  handled each item by hand.
- **Style in base, type and variation:** a rule applies to every component, to one type or to a single one, and the
  variation states the reason; repeated colours and sizes have names. The 15 look differences found in beta.10 were
  evened out. *Origin:* beta.10 (D1 and D2).
- **Navigation deduced from the visual layout,** not written screen by screen. *Origin:* developer's rule of 2026-12-19, beta.8 and
  beta.9. *Reason:* what the user sees and where the controller goes always agree. How to do it:
  [navigation by visual layout](../guidelines/visual-navigation.md).
- **All applications uses the Mint menu categories** (name, icon and order), read through CMenu on the first visit to
  the tab; without it, the ones each program declares. *Origin:* 2026-12-23, developer's request. *Reason:* to
  find the program where it already is in the system menu.
- **Tabs are screens; categories live inside the quick menu:** LB and RB switch between Quick menu, Windows and All applications; the
  user's categories are a row above the cards, which like the bar does not take the selection: LT and RT switch. What turns on and off (mouse mode)
  or opens its own window (Bluetooth, Settings) stays a button. *Origin:* 2026-12-23, plan 2 of `1.2.0-abas`, developer's request; LT and RT,
  requested on 2026-12-24.
- **Exception in tables:** the buttons that act on the row (`row_actions`) are below, but going down moves through the
  rows; left/right on a row lead to them without changing the row, and coming back from them lands on the chosen row,
  not at the end. Also X/Delete remove and Y edits with the focus on the table (`Table.on_remove`/`on_edit`).
  *Origin:* beta.15 test (with a controller, only the last item of the list could be removed).
- **The Launcher does not use GTK focus:** selection is done by class (`selected`, `focused`), because the controller
  chooses cards without moving the window's focus. *Origin:* beta.10 (D7).
- **Pointer hidden with the controller:** an invisible film (`Shield`, `ui/common/pointer.py`) covers each window and
  receives the mouse in place of the items. **Never call `destroy()` on the film:** PyGObject releases the reference
  twice and the program crashes. *Origin:* beta.10, fix after the tag. *Reason:* hiding only the cursor drawing left the
  items lit and the tooltips showing.
- **Logs outside translation, in English;** what goes to the journal also stays outside `_()`. Checked by
  `tests/system/test_log_language.py`. *Origin:* beta.12 and beta.15. *Reason:* a log is searched and compared the same
  way in any language.
- **The chosen language is applied at the start of the program, before importing the screens;** changing it restarts
  the process instead of re-translating the open screens. The settings window reopens on the language field; the service
  re-executes itself (`os.execv`, same PID) when its Launcher is not open. The environment does not change: the open
  applications follow the system language, and so do the install scripts and the `.desktop` files. A missing or
  corrupted configuration means the system language. *Origin:* beta.15. *Reason:* the fixed texts of the screens are
  translated at import; redoing them on every open screen would be a lot of code for a rare change.
- **Screen text in English in the code and Portuguese in `po/pt_BR.po`;** the `.mo` is generated at install time and
  never goes into git. What is saved in the JSON or works as a key is not translated. *Origin:* beta.12.
- **Bluetooth backend decoupled from the interface** (`devices/bluetooth/` and `devices/power_supply.py`): no GTK and no
  hardcoded `GLib` (uses `python3-dbus` on its own loop with injected scheduling), and `devices/bluetooth/rules.py` is in
  the pure layer. Battery telemetry combines `/sys/class/power_supply/` (BR/EDR HID controllers, with charging state) and
  `org.bluez.Battery1` (headsets and BLE), never showing a false `0%` when the hardware reports no charge. Discovery
  stops after 30 s and pauses before pairing or connecting; the `org.bluez.Agent1` agent does not request
  `RequestDefaultAgent` globally (so it does not compete with the desktop applet) and only auto-authorizes safe input and
  audio profiles; and "Forget" in Bluetooth does not delete the record or button mapping in Known controllers.
  *Origin:* 1.1.0. *Reason:* allow replacing the first screen with future views (audio and battery indicator) without
  touching the backend.
- **Mouse mode through XTEST, on the thread that already reads the controller,** not through `uinput` or another program.
  *Origin:* 1.1.0. *Reason:* it needs no permission and no second device visible to games, and a single reader keeps the
  shortcuts working while the controller is grabbed. The pointer moves by the clock, never by the arrival of events; a
  trigger that has an axis is read only through it, because many controllers (the DualShock 4, for example) send both a
  button and an axis on the same press. The step is 2 ms: with 8 ms, on a 144 Hz screen, 14% of the frames had no movement.
- **Functions per program: the focused window is read when the button is pressed, through XCB.** *Origin:* 1.2.0. *Reason:* it
  takes 0.06 ms (measured), without running `xdotool` or following the focus all the time; and a window that closes in the middle of
  the reading gives an empty answer, while in Xlib the error would go to the process-wide handler, which is GTK's. A site is only
  recognized by the window title.
- **Screens through Muffin, over D-Bus, in its temporary mode;** `xrandr` is only the fallback for undoing. *Origin:* 1.2.0. *Reason:* changing the
  screens behind the window manager's back leaves it with a different idea of them, and the mode that saves opens a Cinnamon dialog that the controller does not reach.
- **An unconfirmed screen change is undone by another process.** *Origin:* 1.2.0. *Reason:* the window may hang or close with the screen black.
- **In the Launcher, "Keep this configuration?" is a screen of its own window,** not a dialog. *Origin:* 1.3.0. *Reason:* the Launcher grabs the controller for itself
  and releases it on losing the focus: a separate window of the same process would not receive it.
- **autorandr is optional and, when installed, it is what saves and applies the screens,** only through its commands. *Origin:* 1.2.0. *Reason:* it
  reapplies its own profiles when a monitor is connected; keeping them elsewhere would create two owners.
- **FastPad only writes in the autorandr profiles it created (`fastpad-…`), and what was kept last applies, even if the user has a profile for the same monitors.** *Origin:* 1.3.0.
  *Reason:* the profiles are the memory of how each set of monitors was; nobody should have to think about them. At first nothing was saved if the user had one, so as not
  to stop its `postswitch`: the kept choice was then lost at the next connection. The user's profile is never written nor deleted, and applies until something is kept.
- **The service applies the last profile when the monitors change or the session starts, without rules.** *Origin:* 1.3.0. *Reason:* with the NVIDIA driver, nobody tells
  autorandr that a monitor was connected, and Muffin puts back its own saved layout. A change made with the same monitors is never undone.
- **Automation scripts run from where they are,** and FastPad does not change their permission. *Origin:* 1.3.0. *Reason:* with a copy, editing the
  original changed nothing.
- **The service is what notices the monitor,** through Muffin, and never udev or autorandr's `postswitch`. *Origin:* 1.2.0. *Reason:* the NVIDIA
  driver does not generate the udev event, and a single owner avoids applying or running the script twice.
- **Only mouse mode scrolling uses `uinput`, and only if access already exists.** *Origin:* 1.1.0. *Reason:* the XTEST
  pointer has no scroll axis, and only whole wheel steps come out of it. The pointer stays on XTEST because, through a
  virtual device, it would go through the system's mouse acceleration. The installation does not open `/dev/uinput`: it would
  give any program in the session the power to simulate keyboard and mouse.
- **Sounds through `libcanberra`, with three precautions that must not be undone:** volume in **whole** dB, because the
  library reads the number in the system language and in pt_BR refuses `-13.3`; a `media.role` of our own (`fastpad`),
  because with `event` the volume of our sounds would become that of the system notifications; and without its cache, which
  ignores the requested volume and does not make the sound start earlier. *Origin:* sounds, 2026-12-22, measured by
  recording the audio output.
- **The LG TV is a module of our own, behind one door:** `src/modules/lgtv/` talks to the TV without the `lgtv` program, and nothing outside `modules/` imports it. The parts taken from
  lgtvremote-cli (MIT) are named in the file. *Origin:* LG TV, 2026-12-27, developer's decision, with the light and the input confirmed on the real TV.
- **FastPad knows a contract, not a brand:** the service, the Launcher and the settings use `modules/tv_contract.py`, through `modules/tvs.py`, which chooses the module. Another brand is a folder that implements the contract and a line in
  `tvs.MODULES`; nothing in `system/displays/` or `ui/` changes. A brand without light or volume leaves them out, and the bar is not shown. The contract was tested with a second brand only in memory, never with a real TV of another brand.
  *Origin:* LG TV, 2026-12-27, developer's decision, before the merge.
- **The TV's own light and volume are a second bar, opened by an arrow:** closed until asked for. The arrow of the light only with the laptop and the TV on together; that of the sound also with only the TV on (developer's request, after using it without). The volume lent to the sound bar by a button was tried and refused, and a side
  panel was put aside: the mixer is a feature for later. A reading that fails does not take the bars away for 7 s, so that they do not change under the person's hand. *Origin:* LG TV, 2026-12-27, developer's decision.
- **The scale belongs to Cinnamon:** FastPad only asks Cinnamon for it, never `xrandr`. `autorandr` changes the screens behind Cinnamon, which then chooses the scale again (200% in Duplicate, that of the TV in 4K), so the service asks for the
  last one seen, or the one Cinnamon suggests. The system also runs `autorandr` by itself when the lid opens: a scale that changes together with the screens on, outside FastPad, is put back and not learned; one that changes alone is the person's. That of duplicated screens is kept for the set. With one scale per screen, **Extend** starts at the scale each
  screen has alone, or at 100% if it has none, and not at the one Cinnamon suggests; what the person keeps there has its own file, and never changes the scale of the screen alone. *Origin:* LG TV, 2026-12-27, measured on the real TV.
- **The TV comes before the change, and the built-in screen is the last resort:** a TV that is off usually takes 5 to 8 s to show the computer, and once took about 40 s, more than the 15 s of the question, and its output may be lit with it off. So the Launcher waits for the TV (up to 25 s,
  with the service held back) and only then changes the screens. If the TV did not confirm and nobody keeps the change, or if the screens do not go back, only the built-in screen stays on, unless the lid is closed. *Origin:* LG TV, 2026-12-27, developer's request.
- **HDMI connected is not the TV showing the computer:** only `tv_automation.py` answers that, by asking the TV, and the other screens go off only after a yes. One failure is not enough, because the TV's Wi-Fi fails for an instant; in doubt, a
  screen too many is lit, never one too few. The TV that said it is off, or is in another app, leaves the layout in Extend and Duplicate too, because a window there would not be seen and its scale blurs the notebook; the one that only stopped
  answering keeps its image, because it may be the network. After a suspension the TV may be silent and the notebook lights up for some seconds. *Origin:* LG TV, 2026-12-27, developer's request, after both screens stayed without the computer many times.
- **Reset is only the built-in screen, as it came:** and that layout is kept as FastPad's profile, because without one an older profile of the person, or Cinnamon's saved layout, would bring "only TV" back. *Origin:* LG TV, 2026-12-27, developer's decision.
- **No text on the screen to explain the program or its development:** what the developer has to know is said in the conversation. *Origin:* LG TV, 2026-12-27, developer's request, about the notes of the Monitors section.
- **The press sound belongs to the button, not to the action:** every button plays the same click (`press`), with the mouse, the
  controller or a shortcut, before the action and without knowing what it will do; the action only asks for the sound of its result
  (the window that opened, the error). When the action asked for it, the button was silent if the action was slow or did nothing.
  Launcher cards, rows and list options are items, with the sound of choosing; the windows in the list and the tab icons
  have the button sound, at the developer's request. *Origin:* sounds, 2026-12-24.
- **One transition, one sound:** going from one screen to another plays only the sound of the one opening or of the one closing.
  Changing an item from the code makes no sound. *Origin:* sounds (D6).

## Behaviour

- **When connecting a controller opens the Launcher:** no Launcher application (nor anything opened by it) running and no
  other controller connected; the specific controller of an application with automatic launch still launches it with
  another controller on. The global shortcut always opens it. *Origin:* developer's request, beta.5. Details in
  [lifecycle.md](lifecycle.md#2-monitor-the-service).
- **No vendor filter:** with "any controller" off and no controller checked, no controller opens the Launcher on
  connection. *Origin:* beta.6. *Reason:* before, the 8BitDo ones opened it anyway, a hidden rule.
- **The screen in focus grabs all controllers;** the list of checked controllers only applies to the automatic opening.
  Each controller uses its own mapping. *Origin:* beta.7.
- **Per-application shortcut:** an application already open comes to the front, with no second copy or confirmation; a
  shortcut equal to the global one or to another application's is refused; equal to a system one, it only warns. A
  single field on the screen, which follows the input mode. *Origin:* beta.7 and beta.9.
- **Virtual keyboard:** the internal one when editing comes from the controller; the system's (Onboard) for mouse and
  touch. *Origin:* beta.7. *Reason:* Onboard is another process and does not receive the controller.
- **Global shortcut with a screen open:** brings the screen back into focus or, with it in focus, closes it. *Origin:*
  beta.4.
- **Global shortcut with the Y editor open closes only the editor** (without saving) and goes back to the Launcher, like
  Cancel; the editor exits with 0. *Origin:* 1.0.0 (test 3.4 of beta.13; before, it closed the editor and the Launcher
  together).
- **A dialog asks for focus with the current time** (`ui/components/dialog.py`) and gives it back to whoever opened it
  on closing. *Origin:* 1.0.0 (remove confirmation without visible focus). *Reason:* opened by the controller, GTK asks
  for focus with the time of the last X event, an old one; the window manager refuses, and the focused button does not
  light up (`:focus`).
- **X and Y by position, translated on reading:** the whole program (names, defaults, Remap, drawing, saved mappings)
  uses the codes of the reference controller, the 8BitDo through `xpad` (307 on the left, 308 on top). The drivers that
  follow the kernel standard (`hid-sony`, `hid-playstation`: 307 on top, 308 on the left) have the two swapped on
  reading, in `GamepadReader` and in the monitor's global shortcut loop. The driver comes from sysfs
  (`devices/identity.py`, `input_driver`). Do not undo this by changing the names per driver on the screens: each hint
  and the drawing would need to know the controller, and the saved mappings would change meaning. A driver not on the
  list stays as it comes (virtual controllers through `uinput` usually imitate `xpad`). Limit: a per-controller profile
  saved on a DualShock before 1.0.0 was captured without the swap and now has X and Y inverted; redo it in Remap.
  *Origin:* 1.0.0, item 10 (report of 2026-12-19; confirmed with `evtest` on both controllers).

## Installation and distribution

- **Only `install.sh` and `uninstall.sh` at the root;** the manual installation (`tools/install-manual.sh`) stays only as
  a step of `install.sh` when there is no APT. *Origin:* beta.2.
- **Version in a single place,** `APP_VERSION` in `src/app_info.py`; in the `.deb`, the betas use `~` (`1.0.0~beta.N`)
  because, with a hyphen, `dpkg` would consider them greater than `1.0.0`. *Origin:* beta.1 and beta.2.
- **Outside an official version, the package carries the version in progress, the branch and the commit in its name**
  (`1.3.0~sons.412.241e9e7`, `tools/build-version.sh`):
  without that, there was no telling which development version was installed. In `dpkg`, the `~` sorts before
  that version and after the ones already released, and the number of commits makes the newest the greatest. Until 2026-12-26 it was the last
  released version with `+`, which looked like work on the old one. `1.3.0+…` would sort after `1.3.0` and make the release look like a
  downgrade. *Origin:* 1.1.0; the number, the developer's request of 2026-12-26.
- **Packaging without lists:** every `.py` in `src/` and all of `src/resources/` go into the package. *Origin:* beta.2.
  *Reason:* the list of modules appeared in 8 places.
- **`uaccess` udev rule on all keyboards:** the monitor reads the keyboards directly (`/dev/input/event*`) to recognize
  the global shortcut and the applications' shortcuts with any window in focus, including keys that X11 does not deliver,
  such as the Nitro key. Consequence: any program in the user's session can read what is typed. It stays, and the README
  warns about it. *Origin:* 0.10.13; kept in the 1.0 restructuring.
- **FastPad in the system menu, and the AppImage file, open the Launcher**, not the settings, which are one button away (the
  gear). *Origin:* developer's request of 2026-12-25.
- **Root only runs its own copies** (Prepare the system): the AppImage is on a mount root cannot read, and in a folder the
  user can change. The script and the Bluetooth service code go to `pkexec` through standard input, in a tar, and the service
  runs from `/opt/fastpad-bluetooth`. Pointing the service at the AppImage would give root to any of the user's programs.
  The keyboard rule has a file of its own (`70-fastpad-setup-keyboard.rules`), so undoing does not delete the one from the
  `.deb`. *Origin:* 1.3.0.
- **LightDM opens a file of its own, `/opt/fastpad-login/start`, and not the program:** without FastPad (removed, or in the middle of
  an update) it opens the original login screen. Pointing the configuration at the program would leave no graphical login after
  removing it. Undoing keeps `/usr/share/xgreeters/fastpad-login.desktop`, pointing at the original screen: LightDM only reads its
  configuration when it starts, and, without the file it still asks for, it ends and takes the open sessions with it (seen in the virtual machine). *Origin:* 1.3.0.
- **The login screen comes installed with FastPad, and off:** installing it points LightDM at our start file, which opens the system's screen until
  someone chooses ours. As LightDM only reads its configuration when it starts, this way the choice takes effect at the next login screen, without a
  restart. The mode is in the start file, which belongs to root: it is for the whole computer, and changing it asks for the password.
  Where LightDM is configured with a screen other than `slick-greeter`, the installation does not touch it: our start file, while off, opens only that one.
  *Origin:* developer's request of 2026-12-26.
- **Ours takes the place of the system's login screen behind a picture of it:** LightDM talks to one screen at a time, and without a compositor no window is
  transparent. So the original is covered with its own picture, closed, and the picture fades over ours. *Origin:* 1.3.0.
- **An installed FastPad takes the place of the AppImage's service:** the files the AppImage creates in the user's folder have the same names
  and would win over the installed ones, so the installation removes them (`resources/setup/retire-appimage.sh`). *Origin:* 1.3.0.
- **The service starts anew at each login:** `start-service.sh` always restarts it, because systemd may have brought back the one of the previous
  session, without a screen. The exception is installing the AppImage's service again with everything up to date: a restart would close the programs
  opened by the Launcher, which live in the group of the service. *Origin:* 1.3.0.
- **FastPad name** (before, Gamepad Launcher) for the package, the commands, the service, the folders and the texts; the
  screen is still the Launcher, and the internal names in the code (`ControllerLauncher`, `launcher/`) do not change.
  The `fastpad` package declares `Conflicts`/`Replaces: gamepad-launcher`, and `install.sh` removes the old package in
  the same APT operation (removal, never purge; it refuses up to 1.0.0~beta.1, whose `prerm` deleted the data) and an
  old manual installation through its own uninstaller. *Origin:* 1.0.0, Block E. *Reason:* a short name of its own for
  the publication; the uninstaller only knows FastPad.
- **Wayland out of scope;** `system/desktop/` is the entry point for another integration. *Origin:* 1.0 restructuring.
- **GPL-3.0-only license; only 1.0 goes to GitHub,** with the text about the test conditions and the purpose. *Origin:*
  2026-12-20.
- **Documents in English only, in a single file each;** closed journals and audits stay as they were written, in Portuguese. Code
  comments, commits and the developer's test lists are in Portuguese. *Origin:* 1.3.0, developer's decision (from 1.0.0 to 1.2.0, each
  public document had a Portuguese and an English file). *Reason:* two files per document doubled the merge conflicts between branches.
- **Documentation in the same git repository as the code.** *Origin:* 1.3.0, developer's decision. *Reason:* the document changes in
  the same commit as the code it describes; `tools/export-public.py` already separates what is public.

## New features

- **Integrate before creating:** for each new feature, first survey what already exists. The rule is in
  [features/README.md](../features/README.md#integrate-before-creating). *Origin:* developer's request, 2026-12-19.
