# FastPad

Em português: [README](https://github.com/VenasAlberDev/fastpad/blob/main/README.md) · [CHANGELOG](https://github.com/VenasAlberDev/fastpad/blob/main/CHANGELOG.md)

When a controller is connected, it opens a screen to choose and start applications (Steam, Heroic, an emulator…) using only
the gamepad, or keyboard and mouse. Written in Python and GTK 3 for Linux on X11.

## Before you use it: conditions and purpose

- **Purpose:** this program was made for the developer's **personal use** and is published in case it helps someone else.
  There is no promise of support or of compatibility beyond the environment below.
- **Where it was tested:** only on the developer's computer, with **Linux Mint 22.2, Cinnamon 6.4 and X11**, Python 3.12 and
  GTK 3, mostly with an 8BitDo controller (through its USB receiver), a DualShock 4 (over Bluetooth) and a laptop keyboard.
  Other distributions, other desktop environments, Wayland and other controllers **have not been tested**: they may partly
  work or not work at all.
- **How it was developed:** the code was largely written with an AI programming assistant (Claude Code), under the direction
  of the developer, who decided what to build, tested each version in real use and decided what went in. About two thousand
  automated checks run for every version, with the windows opened on a virtual display (Xvfb), isolated from the system; use
  on Cinnamon and with a physical controller is checked by the developer.

## What it does

- **Application picker:** starts an application, brings an already open one to the front and closes it (including what it
  started, such as a game opened by a launcher).
- **Tabs in the picker:** the quick menu, with categories you create; all the installed applications; and the open windows, to go to
  one, close it or place it.
- **Open on connect:** when a controller is connected, shows the picker or starts an application right away, for any
  controller or only for chosen ones.
- **Global shortcut:** HOME + SELECT + START on the controller (can be changed) and a keyboard key or combination.
- **Per-application shortcut:** keys or buttons of its own to open each application from anywhere.
- **Remapping** of buttons, per controller, and of keys.
- **Known controllers:** the list updates on connect and disconnect and remembers absent controllers.
- **Bluetooth:** turns the adapter on, scans, pairs, connects, disconnects and forgets controllers, headsets and other
  peripherals without using the mouse, with battery readings.
- **Mouse mode:** the controller moves the pointer, clicks and scrolls in any program, and each button's function can be chosen.
- **Settings** that can be navigated with the controller itself, with an on-screen keyboard and hints that follow the input
  mode.
- Short navigation **sounds**, with six sets to choose from, volume and an option to turn them off.
- English and Portuguese, following the system language or the one chosen in the settings.

## Requirements

Linux with an X11 graphical session, Python 3.10 or newer, GTK 3, `python3-gi`, `python3-evdev`, `python3-pyudev`,
`python3-cairo`, `python3-gi-cairo`, `python3-dbus`, `libxtst6`, systemd and udev (`bluez` to manage Bluetooth devices and `libcanberra` for the sounds). On systems
with APT, the installer takes care of the dependencies.

## Install and update

In the source folder, as a regular user:

```bash
./install.sh
```

With APT, it builds and installs a `.deb` package (asking for your password through `sudo`); without APT, it installs into
`/usr/local`. To update, run the same command in the new version. If the installed version is the same or newer, the installer
asks first (`--yes` does not ask). The service starts right away, or at the next login. Installation details:
`~/.local/state/fastpad/install.log`.

**Note:** for the global shortcut to work whatever window has focus, the package installs a udev rule that gives your session
read access to keyboards. As a consequence, any program in your session can read what you type.

## Use

Connect the controller or press the global shortcut. Choose with the D-pad or the stick; A opens, B closes the screen, X closes
the chosen application, Y edits it, SELECT opens the settings (on the keyboard: arrows, Enter, Esc, X, Y and S). The settings
are also in the system menu.

- How to do each task: [docs/user/guia-de-uso.en.md](https://github.com/VenasAlberDev/fastpad/blob/main/docs/user/guia-de-uso.en.md)
- Each screen, option and file: [docs/user/referencia.en.md](https://github.com/VenasAlberDev/fastpad/blob/main/docs/user/referencia.en.md)

Something does not work? `fastpad-monitor --check` checks dependencies, controllers and configuration; logs are in
`~/.local/state/fastpad/`.

## Uninstall

```bash
./uninstall.sh
```

Removes the package or the `/usr/local` installation. The configuration (`~/.config/fastpad/`) and the logs
(`~/.local/state/fastpad/`) **are kept**; to delete them, remove those folders by hand.

## Development

Documentation for working on the code starts at [docs/README.en.md](https://github.com/VenasAlberDev/fastpad/blob/main/docs/README.en.md); the rules for contributing are in
[CONTRIBUTING.en.md](https://github.com/VenasAlberDev/fastpad/blob/main/CONTRIBUTING.en.md). What changed in each version is in the [CHANGELOG.en.md](https://github.com/VenasAlberDev/fastpad/blob/main/CHANGELOG.en.md).

## License

[GPL-3.0-only](https://github.com/VenasAlberDev/fastpad/blob/main/LICENSE): you may use, study, modify and redistribute it under the terms of the GNU General Public License,
version 3. No warranty.

## Credits

FastPad's interface sounds were made from the work of two authors, with changes:

- **Noah Kühne**, *Menu Sounds V2*, under the [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) license.
- **Kenney** ([kenney.nl](https://kenney.nl)), *Interface Sounds*, under
  [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/).

The origin of each sound and what changed in it are in [CREDITS.md](https://github.com/VenasAlberDev/fastpad/blob/main/src/resources/sounds/CREDITS.md).
