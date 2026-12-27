# Status bar

Developer's request on 2026-12-24: a status bar that shows, for example:

- Wi-Fi;
- Bluetooth;
- the controllers and the battery of each one;
- the open windows.

It must be **editable**, to add or remove items.

## What already exists (checked in the code on 2026-12-24)

- **Bluetooth** (`src/devices/bluetooth/`): state of the adapter and of the devices.
- **Battery** (`src/devices/power_supply.py`): only when the system reports the percentage; the cases without it are in the
  [controller connected notice](controller-connected-notice.md), which shows part of the same data.
- **The computer's battery:** a reader with a test existed and left the code; recover `read_system_battery` from the commit `35f2e4b`.
- **Open windows:** the Launcher's Windows screen (`src/ui/launcher/windows_view.py`) already lists them.
- **Wi-Fi:** nothing in the program. See "Integrate before creating" in the [feature list](README.md#integrate-before-creating).

## To decide with the developer

- Where it goes: inside the Launcher or always visible over the other programs.
- Whether the items only inform or also open something when chosen (the Bluetooth screen, the window), and how the controller
  reaches them.
- Which other items to offer, and whether the order can be edited too.
- Where it is edited: on the bar itself or in Settings. Saving the choice adds a field to `config.json`.
