# Controller connected notice

[Português](aviso-de-controle-conectado.md)

Developer's request on 2026-12-23: an on-screen notice, similar to the one of [mouse mode](../user/referencia.en.md#mouse-mode),
when a controller is connected. It shows:

- that the controller was connected;
- how (Bluetooth, for example);
- the battery of that controller;
- which controller it is (1, 2, 3, 4, 5…).

**Investigate before planning** (their request): how the notification system works and how this can be implemented.

## What already exists (checked in the code on 2026-12-23)

- **Mouse mode notice** (`src/ui/launcher/mouse_notice.py`): it does not use the system notifications. It is a window of its own,
  above any program, which goes away by itself, does not take the focus and lets clicks through. It shows only a text, and a new notice
  replaces the previous one.
- **Connection:** the monitor (`src/launcher/monitor.py`) already notices each controller that comes and goes, and tells a new physical
  controller from another node of the same device.
- **Battery** (`src/devices/power_supply.py`): read by the controller's address, and only when the system reports the percentage.

## To investigate

- **Own window or system notification** (`org.freedesktop.Notifications`, handled by Cinnamon): which one appears above a full-screen
  game, which one respects "do not disturb" and which one leaves a history.
- **Battery without a percentage:** the 8BitDo over Bluetooth (`nintendo` driver) reports only a level (`capacity_level`, "Normal" when
  measured), which FastPad ignores today. To be decided: how to show the level, and what to show when there is no data at all.
- **Battery that arrives later:** some drivers report it only some time after the connection. Wait, or show the notice and complete it.
- **Means:** tell Bluetooth, cable and wireless receiver apart. The 2.4G receiver is a USB device: it can be mistaken for a cable.
- **Controller number:** FastPad does not number the controllers. The `nintendo` driver lights the player light on the controller
  (`/sys/class/leds/…player-N`); check the other drivers and whether the number matches the one games use.

## To decide with the developer

- Whether the number follows the light on the controller, the connection order or a fixed number per controller. What happens to it
  when another one leaves.
- Whether the notice also appears on disconnection, on low battery, for controllers already on when the session starts, and when the
  Launcher opens by itself because of the connection.
- Whether there is an option to turn it off, and how long it stays on the screen.
