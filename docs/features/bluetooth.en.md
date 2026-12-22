# F2 · Bluetooth (priority)

[Português](bluetooth.md)

Request of 2026-12-19: connect Bluetooth controllers without using the mouse.

**Status after 1.1.0:** turning the adapter on, scanning, pairing, connecting, disconnecting, forgetting, reading
battery levels of controllers, headsets and other peripherals and toggling the optional `PSM 17` / SSP reconnection
workaround (`fastpad-bt-ssp.service`) are already implemented with a decoupled backend and a first window (see
[reference](../user/referencia.en.md#bluetooth)). What remains here is redesigning the screen into the future definitive
interface.

## Optional workaround for BlueZ reconnection failure (`PSM 17` before encryption)

Noted on 2026-12-21 ([bluez/bluez#2380](https://github.com/bluez/bluez/issues/2380),
[comment](https://github.com/bluez/bluez/issues/2380#issuecomment-7641050268)): some DualShock 4-compatible Bluetooth
controllers (and other BR/EDR HID devices) pair the first time, but fail to reconnect via the PS button because they
request the HID channel (`L2CAP PSM 17`) milliseconds before encryption comes up, and the kernel rejects it with
`security block` while **SSP (Secure Simple Pairing)** is enabled on the adapter.

Idea: **do not reinvent**, only offer a temporary, **optional (off by default)** workaround in FastPad for computers
where the issue occurs, until the kernel/BlueZ fixes it:

- Turn adapter SSP off (`btmgmt ssp off`) outside pairing, along the lines of
  [btsspsw](https://github.com/VHSgunzo/btsspsw) (SSP enabled only while `Discovering` is active, so pairing new devices
  still works).
- Because `btmgmt` requires privilege (`CAP_NET_ADMIN`) and `bluetoothd` turns SSP back on whenever it starts, the
  workaround must run as a system service/helper (`After=bluetooth.service`), toggled once from settings (via `pkexec`)
  without asking for a password on every boot.
- **Verify on the machine before implementing (nothing tested):**
  1. the original `btsspsw` runs `bluetoothctl mgmt.ssp off` without selecting the adapter index or cycling power first,
     which may fail to apply on BlueZ 5.72; test directly with `btmgmt` (`power off` → `ssp off` → `power on`, **after**
     `bluetoothd` is already running) and check whether the controller also needs to be re-paired once with SSP off;
  2. the same thread has reports where disabling SSP fixes 100% of reconnections and reports (on another chipset) where
     it is not enough — confirm on the target hardware first that `btmgmt ssp off` actually fixes it.
