# Projeto console PC Linux, completo

The computer in the living room behaves like a console: turning on any known controller powers on the PC and the TV, and the TV goes to the PC's image. Requested by the developer on 2026-12-26.

**It starts with the reduced version, [turn-on-with-bluetooth](turn-on-with-bluetooth.md),** which is the developer's preference and has phases 0 to 3: how the board works, the service, the box, the TV by the
script that exists, risks and decisions. This file has only what comes on top of it, both optional and independent:

- **Phase 4:** the TV by CEC, by an HDMI cable, for a TV that the network does not control.
- **Phase 5:** the 8BitDo by its 2.4 GHz receiver, with a second radio.

**State: a study.** Nothing was tried or bought. What follows was read in pages and code, or is reasoning, where it says so.

```
the reduced version, plus:
  ESP32 --CEC, by an HDMI cable--> TV turns on and shows the PC
  8BitDo in 2.4G --its own link--> nRF24L01+ --wires--> ESP32
```

Decided by the developer: Bluetooth first and the receiver afterwards, with an nRF24L01+ module; the controller's receiver is **not** connected to the board.

## What to buy, besides the reduced version

| Full name | For | Phase | Where, seen on 2026-12-26 |
|---|---|---|---|
| **HDMI female connector, type A, 19 pins, with screw terminals, panel mount** | CEC, preferred: fixed to the box | 4 | [Adafruit 3120](https://www.adafruit.com/product/3120), US$ 5.95; no shop in Brazil found with terminals. [Boards of 19 pins, 2.54 mm](https://www.amazon.com.br/OTOTEC-soquete-breakout-conector-reparo/dp/B0D91KHZJM), on Amazon Brazil: to check, and probably to solder |
| **HDMI cable, type A male on both ends**, ordinary, long enough to reach the TV | CEC, with the female connector | 4 | any |
| Instead of the two above: **HDMI male connector, type A, 19 pins, with screw terminals**, or an old HDMI cable to cut | CEC | 4 | [EDCabos](https://www.edcabos.com/adaptadores/conector/conector-hdmi-macho-parafuso-19-pinos-p) (price and stock to confirm); [Adafruit 3118](https://www.adafruit.com/product/3118), US$ 7.50; [Muzion](https://www.muzion.com.br/video-hdmi/conector-plug-macho-hdmi-borne), unavailable |
| **27 kΩ resistor, 1/4 W** | CEC wire to 3.3 V, used by one project | 4 | any; [reason](https://github.com/TjepkemaTechniek/esphome-cec-rmt) |
| **nRF24L01+ module with amplifier and SMA antenna** ("with antenna") | the 8BitDo by the receiver | 5 | [AliExpress](https://pt.aliexpress.com/item/1005007324484134.html), R$ 14,59 plus about R$ 3,71 of tax; **only after knowing the chip** |
| **Socket adapter for nRF24L01, 8 pins, with 3.3 V regulator** (or a 2x4 female header and a 10 µF capacitor) | the module's place in the box | 5 | the listing above, first option |
| **Female jumper wires (Dupont)** | the wires | 4 and 5 | any |

Tools: a small screwdriver, of less than 2 mm, and a multimeter if an old HDMI cable is used. Program: ESPHome's [HDMI-CEC](https://esphome.io/components/hdmi_cec/) part.

## In the box

When the box is built, the developer's idea is to leave ready the module's socket, its wires and a hole of about 6.5 mm for the antenna (measure it first), away from the ESP32's own antenna; and, for CEC, the
HDMI outlet.

| Use | ESP32 pin |
|---|---|
| nRF24L01+: SCK, MISO, MOSI, CSN, CE, IRQ | GPIO 18, 19, 23, 5, 4, 27 |
| CEC | GPIO 25 |
| Module straight on the board | 3V3, **never 5 V** |
| Module on the socket adapter; pin 18 of the HDMI | 5 V (VIN) |

## Phase 4: the TV, by CEC

Not needed with an LG on the network, [by the script](turn-on-with-bluetooth.md#the-tv-by-the-script-that-exists). libCEC does not talk to the ESP32: it is for USB adapters such as the Pulse-Eight and for hardware with CEC of its own.

- **Possible:** CEC is a single slow 3.3 V wire, pin 13 of the HDMI connector, shared by all the TV's ports. [ESPHome](https://esphome.io/components/hdmi_cec/) already does it: turn the TV on and off, volume, choose
  the input. The ESP32 carries no image: only these few wires are connected.
- **Wiring:** a free GPIO to pin 13, ground to pin 17 and, recommended, the board's 5 V to pin 18, so that the TV notices it; one project adds a 27 kΩ resistor from the CEC wire to 3.3 V
  ([esphome-cec-rmt](https://github.com/TjepkemaTechniek/esphome-cec-rmt)). An HDMI breakout connector, in a free port of the TV.
- **Two HDMI connections in the TV:** the PC's cable, unchanged, for image and sound; and the board's plug in another port, only for CEC. It works because the TV's ports share the CEC wire. Without a
  free port, the CEC wire could be taken from the PC's own cable, through an adapter in the middle: not studied.
- **The connector, preferred (the developer's idea, 2026-12-26):** an HDMI **female** connector fixed to the box, with the same three wires (13, 17 and 18), and an ordinary HDMI cable from it to the
  TV. No cable is cut, it can be unplugged and changed, and its length is chosen freely. The cable has to carry the CEC wire: the usual ones do, some cheap ones do not; a TV that ignores everything is tested
  first with another cable. **Mark this outlet "CEC only":** it gives no image, and the PC must not be plugged into it. "Com parafuso", in shops, may mean only the screws that fix it: it has to have
  **terminals** for the wires, or be soldered.
- **Or a plug straight in the TV:** an HDMI **male** connector with screw terminals, 19 pins, without solder. Search for "conector HDMI macho borne parafuso 19 pinos". Seen on
  2026-12-26: [EDCabos](https://www.edcabos.com/adaptadores/conector/conector-hdmi-macho-parafuso-19-pinos-p) (price and stock to confirm), [Adafruit 3118](https://www.adafruit.com/product/3118) (US$ 7.50, United
  States), [Muzion](https://www.muzion.com.br/video-hdmi/conector-plug-macho-hdmi-borne) (unavailable). It takes a screwdriver of less than 2 mm.
- **The plug, from an old HDMI cable:** cut it and use only the wires of pins 13, 17 and 18, each one insulated from the others and from the shield. The colours change between makers: find the pins with a
  multimeter, by continuity with the plug. Cheaper, but some cables do not have every wire.
- **Care:** follow the numbers printed on the board, not the order of the screws; check the 5 V wire twice, since on the wrong pin it may damage the TV or the ESP32.
- **Showing the PC's image:** the board announces as active the address of the port where the **PC** is (port 2 is `2.0.0.0`), not its own. Whether the TV accepts it from another device is to be tested.
- **Depends on the TV:** CEC enabled in its settings, and not every TV obeys every command.
- **Distance:** the board is by the PC, by USB, and needs a cable to the TV; or it stays by the TV, on a charger, and talks to the PC by Wi-Fi.
- **The only part that could belong to FastPad:** with the PC on and the board connected, buttons in the launcher that ask the service, and it the board, for volume, input and turning the TV off. It takes the place
  of the old CEC feature (F8, requested on 2026-12-19, removed on 2026-12-26 by the developer), and only makes sense after this project exists.
- **Test:** turn on, turn off, volume and input, one by one, before joining it to the powering on.

## Phase 5: the 8BitDo by its 2.4 GHz receiver

Only needed not to move the controller's switch to Bluetooth, and for the analog triggers, which the Pro Controller identity should not have (to check). **It is research, without a guarantee.**

- The ESP32 only decodes Wi-Fi and Bluetooth, whatever its program. The second radio only listens and tells it, by wires, "controller X called"; the rest is not redone.
- **Which radio:** an nRF24L01+ module with antenna, of about 15 reais ([listing](https://pt.aliexpress.com/item/1005007324484134.html)), if the link is compatible (GFSK of 250 kbit/s, 1 or
  2 Mbit/s); otherwise an nRF52840 board, or one of the same maker as the receiver's chip. **Do not buy before knowing the chip.**
- **What to discover:** speed, channels and address in the controller's call, and whether it goes on calling when no receiver answers. Not the buttons.
- **What is known, of another model:** the receiver of the Ultimate 2C is probably a Telink, with an idle radio close to a 1 Mbit/s mode of that chip
  ([study](https://github.com/Halhadus/ultimate2c-dongle)); it exchanges an address in pairing ([notes](https://github.com/jgus-org/8bitdo-2c-re-flake/blob/main/NOTES.md)) and has a USB command that
  reads its memory ([findings](https://github.com/GalaxyXYZ888/8bitdo-ultimate-2c-battery/blob/main/docs/01-findings.md)). If the developer's (`2dc8:3109` idle, `3106` with the controller on) has it too, the service could
  read the address and teach the board. No published protocol of the link was found.
- **Order:** the chip, by its marking or the FCC photographs; the firmware 8BitDo distributes; the memory command, only reading; then the module, with the receiver out. **Never write to the
  receiver:** those projects warn that it may be lost.

Until then, the way around: power on with the switch in Bluetooth and change to 2.4G to play.

## Studied and set aside

| Idea | Why |
|---|---|
| Ready USB-CEC adapter | does not notice controllers and depends on the PC being on: the [Pulse-Eight USB-CEC](https://www.pulse-eight.com/p/104/usb-hdmi-cec-adapter), used through libCEC (`cec-utils` in Mint). It would serve only to control the TV with the PC on, without building anything. Price not found |
| Raspberry Pi Pico 2 W as a USB controller | only needed if the board also passes the controller along. [ds5-linux-bridge](https://github.com/kungaa/ds5-linux-bridge) does all of it, only for the DualSense |
| Receiver connected to the board, or shared by a USB switch | refused by the developer: the receiver stays in the PC |
| [SC Wake](https://github.com/LXK-98/sc-wake) (AGPL-3.0) | speaks only the Steam Controller's protocol, and needs Home Assistant. A reference for phase 5: an nRF52840 that listens to a controller |

## Sources

All seen on 2026-12-26. "Sent" are the ones the developer found.

| Source | What it gives | How far it was read |
|---|---|---|
| [LXK-98/sc-wake](https://github.com/LXK-98/sc-wake) (sent), on [OpenPuck](https://github.com/safijari/openpuck); [PC Gamer](https://www.pcgamer.com/hardware/controllers/redditor-builds-usd5-board-that-wakes-their-pc-and-tv-with-just-the-steam-controller-and-you-can-build-it-too/) | nRF52840 that listens to the Steam Controller | README; the article |
| [kungaa/ds5-linux-bridge](https://github.com/kungaa/ds5-linux-bridge), [loteran/DS5Dongle](https://github.com/loteran/DS5Dongle) | passing the DualSense along; the Wine/Proton warning about remote wakeup | parts of the README |
| [LukeZGD/OGX-Mini](https://github.com/LukeZGD/OGX-Mini), [OGX-Mini-2026](https://github.com/MegaCadeDev/OGX-Mini-2026) | controllers to USB on a Pico | parts of the README |
| [nonoo/esp-remote-wakeup](https://github.com/nonoo/esp-remote-wakeup), [huaban28/esp32-usb-waker](https://github.com/huaban28/esp32-usb-waker) | ESP32-S3 as a USB keyboard that wakes; the second says it does not wake a PC that is off | README |
| [arduino-esp32, issue 10831](https://github.com/espressif/arduino-esp32/issues/10831) | failure of USB waking on the ESP32-S3 | search summary |
| [shivanshBTW/esp32-pc-controller](https://github.com/shivanshBTW/esp32-pc-controller) | wires on the power button | search summary |
| [Halhadus/ultimate2c-dongle](https://github.com/Halhadus/ultimate2c-dongle), [hardware](https://github.com/Halhadus/ultimate2c-dongle/blob/main/docs/hardware.md) | chip and radio of the Ultimate 2C receiver | README and parts of the hardware notes |
| [jgus-org/8bitdo-2c-re-flake](https://github.com/jgus-org/8bitdo-2c-re-flake) | firmware of the 2C, tools to study it | README and parts of the notes |
| [GalaxyXYZ888/8bitdo-ultimate-2c-battery](https://github.com/GalaxyXYZ888/8bitdo-ultimate-2c-battery) | reading the receiver's memory by USB; risk of losing it | README and parts of the findings |
| [Pizza4Free97/8bitdo-ultimate-24g-switch-bluetooth](https://github.com/Pizza4Free97/8bitdo-ultimate-24g-switch-bluetooth) | tells the Ultimate Bluetooth from the Ultimate 2.4G, by the switch | README and technical notes |
| [Telink TLSR8369 datasheet](https://www.mouser.com/datasheet/2/1039/DS_TLSR8369_E1_Datasheet_for_Telink_2_4GHz_RF_Syst-3070487.pdf) | its own 2.4 GHz modes | search summary |
| nRF24L01+: [pins](https://deepbluembedded.com/nrf24l01-pinout-datasheet-schematic/), [SparkFun](https://learn.sparkfun.com/tutorials/nrf24l01-transceiver-hookup-guide) | wiring, voltage, capacitor | search summary |
| [ESPHome HDMI-CEC](https://esphome.io/components/hdmi_cec/), [esphome-cec-rmt](https://github.com/TjepkemaTechniek/esphome-cec-rmt) | CEC by an ESP32 | documentation in parts; search summary |
| [Pulse-Eight USB-CEC](https://www.pulse-eight.com/p/104/usb-hdmi-cec-adapter), [libCEC](https://github.com/Pulse-Eight/libcec) | ready adapter; graphics cards almost never have CEC | product page; search summary |
| HDMI connectors: [Adafruit 3120](https://www.adafruit.com/product/3120) (female), [boards on Amazon](https://www.amazon.com.br/OTOTEC-soquete-breakout-conector-reparo/dp/B0D91KHZJM), [EDCabos](https://www.edcabos.com/adaptadores/conector/conector-hdmi-macho-parafuso-19-pinos-p), [Adafruit 3118](https://www.adafruit.com/product/3118), [Muzion](https://www.muzion.com.br/video-hdmi/conector-plug-macho-hdmi-borne) | the CEC connector | the first two by search summary; the others in parts |
| [nRF24L01+ listing](https://pt.aliexpress.com/item/1005007324484134.html) (sent) | the module chosen | a screenshot |
