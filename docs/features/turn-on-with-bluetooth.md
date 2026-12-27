# Turn on with Bluetooth

Turning on a Bluetooth controller powers on the computer, with an ESP32 connected to its USB port, in a small box. Asked by the developer on 2026-12-26, who chose the name (`turn-on-with-bluetooth` since 2026-12-27): the **reduced version**, the
cheapest and most reachable, of the [full console PC project](projeto-console-pc-linux-completo.md). Everything about it is here; the full project only adds to it.

**State: a proposed plan, not approved, and not to be done now, phase 0 included** (developer, 2026-12-27). Nothing was tried or bought. What follows was read in pages and code, or is reasoning, where it says so.

| In | Out: in the full project |
|---|---|
| powering on the PC with Bluetooth controllers | the 8BitDo by its 2.4 GHz receiver |
| the TV by the script that already exists, over the network | the TV by CEC |
| a small box | the place of the second radio, the antenna and the HDMI outlet |

## What was decided

By the developer, on 2026-12-26:

- An **original ESP32** (ESP32-WROOM-32, 30 pins), connected to the PC by USB, taught by a service on the PC, powers it on by Wake-on-LAN.
- The controller stays paired with the PC: the board only notices the attempt to connect.
- The input of the TV is left to the script he already has. **The ESP32 also sends the packet that turns the TV on,** when it notices the controller.
- **The PC turns the TV off when it powers off or suspends, and on when it wakes:** [how](#the-tv-follows-the-pc).

## How it works

```
PC on:    service --USB cable--> ESP32 (keeps the addresses, stays silent)
PC off:   controller --Bluetooth--> ESP32 --Wi-Fi--> router --network cable--> PC powers on
                                      +--second packet--> TV turns on (LG, by the network)
PC up:    the script, with lgtv --network--> TV goes to the PC's input
PC off or suspending: a service on the PC --network--> TV turns off
```

1. With the PC on, the service sends the PC's Bluetooth address, those of the paired controllers, that of the network card, and "I am on" every few seconds. No pairing key.
2. With the PC off, the board answers in the PC's Bluetooth address. The controller calls it when turned on; the board recognizes the controller and refuses the connection before any authentication.
3. It sends Wake-on-LAN to the PC and another to the [TV](#the-tv-by-the-script-that-exists). Then it goes silent, so as not to compete with the PC's Bluetooth.
4. The controller gives up while the PC starts: its button is pressed again when the system is up.

### When the board listens

| Situation | The board |
|---|---|
| "I am on" arriving | silent |
| Service says it will power off or suspend | waits about 30 s, since the controllers keep trying to reconnect; then listens |
| Service says it will restart | silent for a few minutes |
| Messages stop without warning (service stopped, cable, another system started) | asks the network whether the PC answers (ping); listens only if it does not |
| It has just sent the packet | silent for about 90 s; listens again if the PC did not come up |

Without the last two lines it would take the controllers from a PC that is on. **Another system on the same PC** (Windows) has the same Bluetooth address and no service: the ping has to be answered
there too.

### Which controllers

The DualShock 4, the DualSense and the Switch Pro Controller use Bluetooth Classic, which only the original ESP32 has. The developer's 8BitDo Ultimate Bluetooth works **with its switch in Bluetooth**, where it
identifies itself as a Pro Controller; to play by the receiver, power on in Bluetooth and then change the switch to 2.4G. Bluetooth LE controllers (Xbox Series) need another mechanism, for later:
[PC-wake-dongle](https://github.com/kungaa/PC-wake-dongle) (GPL-3.0) does it.

## The TV, by the script that exists

Read on the developer's computer on 2026-12-26. The TV is an LG with webOS, controlled over the network, without CEC and without any purchase:

- `hdmi-tv-watch`, started with the session, notices the TV on the HDMI port and calls autorandr; the profile's `postswitch` turns the TV on by Wake-on-LAN, with
  `lgtv` (package `lgtvremote-cli`), goes to HDMI 1 and checks it.
- **It works:** in its log, the 7 times the TV did not answer it was turned on and reached HDMI 1, in 7 to 67 s; no error.
- **What is missing:** it only runs **after the login**. Until then the TV may be off, and the password has to be typed on the notebook's screen. So, when the controller is noticed, the ESP32 sends a second
  packet, to the TV. It costs nothing and needs only the TV's address, which the service can teach; changing the input stays with the script, which has the TV's key.
- **To check:** whether the PC notices the HDMI while the TV is still turning on; whether the login screen appears on the TV.
- With another brand, or without the network, CEC is the way: the [full project](projeto-console-pc-linux-completo.md#phase-4-the-tv-by-cec).

## The TV follows the PC

Asked by the developer on 2026-12-26. **It does not depend on the ESP32,** and could be done first. Nothing tried.

| The PC | The TV |
|---|---|
| powers off or suspends | turns off, **only if** it is on and showing the PC's input |
| restarts | stays on |
| wakes | turns on and goes to the PC's input, **only if** it was the PC that turned it off, or the controller woke it |
| powers on | **only if** the TV is found: the service turns it on and goes to the PC's input, before the login. The ESP32's packet only makes it earlier |

- **When the PC powers on (the developer's design, 2026-12-26):** the service first only looks for an LG TV. If there is none, it ends without doing anything. If there is, it tries to turn it on and change the
  input, which is part of what his `postswitch` does today.
- **How to look for it:** by the HDMI, not by the network, where a TV that is off does not answer. The developer's says maker `GSM` and name `LG TV…` in its identification (EDID); in his logs, the HDMI was
  noticed 7 times with the TV still silent on the network. To try: reading it in `/sys/class/drm/` **before the login**, with the NVIDIA driver. A TV of another maker, as the Samsung he uses elsewhere, is left alone.
- **With the scripts of today:** the service takes over turning on and the input; `hdmi-tv-watch` and autorandr keep the screens' layout. The `postswitch` is only removed after the service is proved.
- **Why the conditions:** the computer is a notebook, also used without the TV, and someone may be watching something else. A TV already off must not receive the command either: in some models it is a
  toggle, and would turn it on (lgtv_companion_linux).
- **How:** a system service, as the login has not happened yet or is already over. It holds a *delay* lock of logind, which makes the PC wait for it before powering off or suspending; logind also tells a restart from a
  power off since systemd 255, the version in Mint 22. The wait is limited to a few seconds, and without the TV's network nearby it must give up at once.
- **The difficult point: the network goes down first.** In this PC's log, NetworkManager drops the network at the same warning that a suspend is coming, about one second before it. The command may be lost. To try: the
  cable with Wake-on-LAN armed, which NetworkManager should keep up, although there is a [report](https://gitlab.freedesktop.org/NetworkManager/NetworkManager/-/issues/844) that it did not; its `pre-down` hook, used by a version of LG Buddy; or suspending by FastPad's menu, which could turn the TV off before asking.
- **When it wakes, today:** `hdmi-tv-watch` only acts when the HDMI port changes, so with the TV always connected it may do nothing. The service calls the TV after the network is back.
- **Ready programs, none tried:** [lgtv_companion_linux](https://github.com/anmolschauhan/lgtv_companion_linux) (Python, MIT) does almost everything, before the login too, with
  the option of only turning off in the PC's input; but it turns the TV on at **every** boot, even with the notebook away from it, and is new, with hardly any users.
  [LG Buddy](https://github.com/Faceless3882/LG_Buddy) is larger, with a window of its own and Ubuntu 24.04 supported.
- **Test:** 5 times each: power off, restart, suspend by the menu and by the lid, wake; with the TV in another input; with the TV off; with the notebook away from home.

## What to buy

| Full name | For | Phase | Where, seen on 2026-12-26 |
|---|---|---|---|
| **ESP32 DevKit, 30 pins, ESP32-WROOM-32 module** (Wi-Fi, Bluetooth Classic and BLE). **Not** ESP32-S2, S3, C3, C6 or H2 | the board | 1 | [Shopee](https://shopee.com.br/product/457636598/58257641037) (page not readable; model told by the developer) |
| **USB cable with data** (not only charging), with the board's connector (Micro-USB or USB-C, check) | power and the service | 1 | any |
| **Network cable (Ethernet, RJ45, Cat5e or better)**, from the PC to the router | Wake-on-LAN | 0 | any |
| **5 V USB charger, 1 A or more** | only if the PC's USB port has no power when off | 1 | any |
| **Plastic box**, a little larger than the board | assembly | 3 | any |

Programs, free: [ESPHome](https://esphome.io/) with its [Wake-on-LAN](https://esphome.io/components/button/wake_on_lan/) part, and
[esphome-gamepad-wake](https://github.com/lNikazzzl/esphome-gamepad-wake) (MIT).

## Plan proposed

Each phase is useful alone and can end the project. [The TV following the PC](#the-tv-follows-the-pc) is outside them: it can be done at any time.

### Phase 0: is it possible? Without buying anything

1. **Wake-on-LAN from off.** Network cable; `Wake on LAN` enabled in the BIOS; card armed in Linux (NetworkManager has `802-3-ethernet.wake-on-lan magic`; on the developer's notebook the card was
   `disabled`); PC off; packet sent from a phone. *Passes:* 3 times out of 3, and also some hours later. Try on the charger and on battery.
2. **USB port with the PC off:** does it feed a phone or a light? If not, the board goes on a charger and the service reaches it by Wi-Fi.
   In the BIOS of the developer's notebook, `Wake on LAN` and `USB Wake from S4 Support` exist and are Disabled (2026-12-26).
3. **USB keyboard with the PC off:** does a key power it on? Only information: the firmware of the notebook declares USB waking up to S3.

**If 1 fails, the project ends for this notebook** as far as powering on from off goes; the same test can be done on another PC.

### Phase 1: prototype with ready parts

Read in the code of esphome-gamepad-wake: it has an `on_press` trigger, so **Home Assistant is not needed**: the ESPHome configuration can press the Wake-on-LAN button by itself. ESPHome restarts the board
from time to time when Home Assistant does not connect: `reboot_timeout: 0s`, in `api` and, if used, in `mqtt`.

1. The board only sends the packet, by a button on its page. 2. Add the detection, with the addresses typed by hand and the PC's IP for the ping;
   and the packet to the TV.
3. Try each controller: DualShock 4, 8BitDo Ultimate Bluetooth in Bluetooth mode (it identifies itself as a Pro Controller).

*Passes:* 10 times out of 10 with each; no controller fails to connect to the PC when it is on; the board does not power the PC on by itself in one night, nor right after shutdown.

### Phase 2: the service that teaches the board

- Reads the addresses from BlueZ and the system, and sends them by the serial port of the USB cable (or by Wi-Fi); tells "on", "powering off", "suspending" and "restarting", which systemd announces.
- A firmware of our own, or an ESPHome component, that understands these messages and accepts **only the controllers of the list**: the ready one accepts any gamepad.
- Care: opening the serial port may restart the board, so the data goes to its permanent memory; the user needs permission for the port.
- *Passes:* pairing a new controller is enough for it to power the PC on, without touching the board.

### Phase 3: the box

Not built yet. Plastic, since metal blocks the radio, with an opening for the USB cable. **One 5 V source at a time:** do not feed the VIN pin from a charger with the USB of the PC connected. If the full project
is wanted later, [what to leave ready](projeto-console-pc-linux-completo.md#in-the-box).

## Risks

- **A board that keeps the Wi-Fi password and can power on the PC:** no open page on the internet, no port forwarded in the router, passwords on ESPHome's `api` and `ota`.
- The router has to be on, the ESP32 only speaks 2.4 GHz Wi-Fi, and the board and the PC must be on the same network. A guest network may separate them.
- Wi-Fi and Bluetooth share one radio in the ESP32: with weak Wi-Fi, a press may be lost.
- The network card armed uses some battery with the notebook off. Powering on closed, in a bag, heats: the board only does it at home, near the router.
- The notebook's lid closed, with the TV as the only screen, is to be tested.
- After powering on there is still the login: the password with the controller, on FastPad's [login screen](../user/reference.md#login-and-lock-screens).

## To decide by the developer

| Question | Recommendation |
|---|---|
| A separate project? | yes: firmware, wiring and service are not FastPad's |
| TV following the PC: a ready program or a small service of our own? | our own, with the rules below and `lgtv`, reading lgtv_companion_linux as a model. Agreed by the developer on 2026-12-26 |
| TV following the PC: before the board? | yes: it does not depend on it and is useful at once |
| Firmware of our own or ESPHome? | ESPHome in the prototype; decide after phase 1 |
| Where the board goes if the USB port has no power with the PC off? | on a charger, still by the PC, with the service reaching it by Wi-Fi |

## Studied and set aside

| Idea | Why |
|---|---|
| Phone in the place of the board | an app cannot answer in the PC's Bluetooth address nor hear the receiver's link (general knowledge). As a button that sends Wake-on-LAN it works, with ready apps, and serves in phase 0 |
| ESP32-S3 | appears as a USB device, but has no Bluetooth Classic |
| Powering on by USB, as a keyboard | from off, only a few motherboards, says PC-wake-dongle |
| Wires on the power button | works on a desktop ([example](https://github.com/shivanshBTW/esp32-pc-controller)); on a notebook it means opening it |
| [wol_esp](https://github.com/memst/wol_esp) and the [XDA article](https://www.xda-developers.com/i-built-an-esp32-wake-on-lan-button-and-i-stopped-leaving-my-gaming-pc-on-all-day/) | only send the packet, from a web page and a push button; no controller |

## Sources

All seen on 2026-12-26. "Sent" are the ones the developer found.

| Source | What it gives | How far it was read |
|---|---|---|
| [memst/wol_esp](https://github.com/memst/wol_esp) (sent) | ESP32 that sends Wake-on-LAN from a web page | README and code |
| [XDA: ESP32 Wake-on-LAN button](https://www.xda-developers.com/i-built-an-esp32-wake-on-lan-button-and-i-stopped-leaving-my-gaming-pc-on-all-day/) (sent) | the same by a push button | article |
| [lNikazzzl/esphome-gamepad-wake](https://github.com/lNikazzzl/esphome-gamepad-wake) | **the base of phase 1**: answering in the PC's Bluetooth address | README and [main code](https://github.com/lNikazzzl/esphome-gamepad-wake/blob/main/components/dualsense_wake/dualsense_wake.cpp) |
| [kungaa/PC-wake-dongle](https://github.com/kungaa/PC-wake-dongle) and its [guide](https://github.com/kungaa/PC-wake-dongle/blob/main/USER_GUIDE.md) | Bluetooth LE; limits of USB from off; Wake-on-LAN requirements | README; parts of the guide |
| [Bluepad32](https://github.com/ricardoquesada/bluepad32), [supported controllers](https://bluepad32.readthedocs.io/en/latest/supported_gamepads/) | which board speaks to which controller | parts of the README; the page by search summary |
| [ESPHome Wake-on-LAN](https://esphome.io/components/button/wake_on_lan/), [ESPHome API](https://esphome.io/components/api/) | sending the packet; `reboot_timeout` | documentation, in parts |
| [lgtvremote-cli](https://pypi.org/project/lgtvremote-cli/), and the developer's scripts `hdmi-tv-watch` and `postswitch` | the TV over the network | scripts, their log and the command's help |
| [anmolschauhan/lgtv_companion_linux](https://github.com/anmolschauhan/lgtv_companion_linux), port of [LGTV Companion](https://github.com/JPersson77/LGTVCompanion) | TV on and off with the PC | README |
| [Faceless3882/LG_Buddy](https://github.com/Faceless3882/LG_Buddy), its [OpenRC version](https://github.com/83raiders/LG_Buddy-openrc) | the same; the `pre-down` hook | README in parts; search summary |
| [Service for power off only](https://gist.github.com/bassidus/31935c81429650a1cff2a9367f744c9e), [BazziteLGTV](https://github.com/quickbits910/BazziteLGTV) | simpler systemd services | search summary |
| [NetworkManager, issue 844](https://gitlab.freedesktop.org/NetworkManager/NetworkManager/-/issues/844) | the network going down on suspend, even with Wake-on-LAN | search summary |
| [griches/lgtvremote-cli](https://github.com/griches/lgtvremote-cli) (MIT) | source of the `lgtv` command | package page and the command's help |
| [Home Assistant, LG webOS](https://www.home-assistant.io/integrations/webostv/) | what the TV needs for Wake-on-LAN | search summary |
| [ESP32-WROOM-32 listing](https://shopee.com.br/product/457636598/58257641037) (sent) | the board chosen | could not be read; model told by the developer |

Waking from suspend, which is not this file's subject: [8bitdo-sleep-fix](https://github.com/jasonewall/8bitdo-sleep-fix), the post that
[presents it](https://www.reddit.com/r/Bazzite/comments/1us6j8x/sleeponwake_with_8bitdo_controller_update/) and the [one before it](https://www.reddit.com/r/Bazzite/comments/1mb7aug/i_think_i_have_controller_wake_from_sleep/)
(sent). They work with the 8BitDo's receiver: the controller is turned off before suspending, and turning it on, or taking it off the dock, wakes the PC.
