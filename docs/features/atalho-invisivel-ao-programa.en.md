# Shortcuts the open program does not see

[Português](atalho-invisivel-ao-programa.md)

Developer's request on 2026-12-24: keep the HOME of a FastPad combination (HOME + SELECT + START, for example) from also being read by the
open program. With PCSX2 or Heroic, and perhaps Steam, the Launcher opens and the program still runs whatever it has on HOME.

**Shelved**, by the developer's decision on 2026-12-24: the virtual controller (path 3) will be tested later, as something experimental.

**Why it happens:** Linux delivers each button to every program reading the controller. FastPad only takes it for itself when its screen
opens, or in mouse mode. By the time the combination is complete, HOME has already been delivered.

**In the developer's PCSX2, checked in their configuration:** HOME (`Guide`) opens the pause menu (`OpenPauseMenu`) and is also the Analog
button of controller 1. Heroic and Steam: not verified.

**Is it possible? Partly.** Paths:

1. **Change it in the program:** remove HOME from its functions. Needs no code and solves PCSX2 today, but it is one program at a time.
2. **Another combination in FastPad:** the global shortcut already accepts 2 to 4 buttons, without requiring HOME. The chosen buttons still
   reach the program.
3. **Virtual controller:** FastPad holds the controller all the time and forwards everything to a virtual one (`uinput`), except HOME, which
   waits: if it becomes a combination, the program never sees it; if released alone, it is forwarded. It is the only one that works for
   everything, at a cost:
   - it needs access to `/dev/uinput`, which the installation deliberately does not grant ([decisoes.en.md](../architecture/decisoes.en.md));
   - the program now sees two controllers, the real one (silent) and the virtual one, which may change player order and mapping;
   - vibration has to be forwarded back, and every button gets a delay, to be measured;
   - if FastPad hangs, the game is left without a controller;
   - whatever reads the controller directly through `hidraw` escapes the capture (to be checked with Steam).

## Option on the screen

Developer's request on 2026-12-24: a checkbox or a switch, for whoever finds it convenient to turn the virtual controller on. Claude's
proposal: off by default, marked as experimental and, if possible, per program. To decide with the developer: where it goes and whether it is
global, per program or both. A new key in `config.json` needs a migration and tests.

## What other projects show

Research of 2026-12-24, only by reading code and reports; **nothing was tested here**.

**Who already does it:**

- **LineXinBar** (`pad_guard.rs`): grabs the controller and creates a copy with the same name, identifiers, buttons and axes. HOME is declared,
  so that the other buttons do not shift in SDL, but never sent. If the copy fails, it releases the real controller.
- **Kasual Desktop** (Python, `evdev`): holds HOME back and, on a short tap that did not open the menu, forwards it on release.
- **evsieve** (`--withhold`): holds the keys of a combination until it knows whether it completes.
- **InputPlumber:** a service running as root, which also hides the real controller by changing its permissions.

**What can go wrong, from most to least likely** (the order is Claude's assessment):

1. **The program listening to the silent controller.** The grab does not remove the real one from the list, it only silences it. LineXinBar
   documents emulators that bind the first on the list to player 1 and get no response. In the developer's PCSX2, player 1 uses `SDL-0` and
   player 2 `SDL-1`: by SDL's order, the real one tends to be 0 and the copy 1. Hiding the real one requires root.
2. **Vibration freezing the buttons.** In InputPlumber, 1 s pauses per refused upload, 20 s in a row in one case. In LineXinBar, vibration
   written to the real one came back to the copy, in a circle, and froze the controllers. In evsieve, the effect upload hangs.
3. **HOME leaking through `hidraw`,** which has no exclusive grab and which SDL prefers for some controllers. LineXinBar works around it with
   `SDL_HIDAPI_IGNORE_DEVICES` in what it starts itself. The 8BitDo, on the `xpad` driver, has no `hidraw` here; DualShock 4 and Pro Controller
   to be checked.
4. **Steam:** it creates its own virtual controller, which must be neither grabbed nor copied.
5. **Reconnecting and suspending:** the device appears before its permission applies (evsieve, about 1 s), and the number of an old one may be
   reused (InputPlumber).
6. **Another program holding the controller**, such as Kasual Desktop: only one can. The FastPad screen and mouse mode, which grab it today,
   also have to live with this.
7. **HOME changes in the game:** it only arrives on release, and holding it stops working.

**Delay:** a median of about 1 ms in one InputPlumber report (in Rust). In Python, to be measured.

## How to start

1. The developer tries path 1 in PCSX2 and says whether it is enough.
2. If not, a prototype of path 3 with only PCSX2 and the 8BitDo, **without vibration** at first. First question: which controller PCSX2 picks.
   If it is the silent one, the idea only goes on with an adjustment in each program or with root.
3. If the copy fails or closes, release the real controller at once. Measure the delay before extending it to Heroic and Steam.

## Sources

- LineXinBar: [pad_guard.rs](https://github.com/Petexy/LineXinBar/blob/HEAD/crates/lxb-desktop/src/pad_guard.rs) and
  [pads.rs](https://github.com/Petexy/LineXinBar/blob/HEAD/crates/lxb-desktop/src/pads.rs)
- [Kasual Desktop](https://github.com/thanek/kasual-desktop) (code of version 1.4.0)
- InputPlumber: [vibration](https://github.com/ShadowBlip/InputPlumber/issues/704), [delay](https://github.com/ShadowBlip/InputPlumber/issues/799),
  [suspend](https://github.com/ShadowBlip/InputPlumber/issues/769),
  [how it hides the controller](https://github.com/ShadowBlip/InputPlumber/blob/main/src/udev/mod.rs)
- evsieve: [`--withhold`](https://github.com/KarsMulder/evsieve#readme), [vibration](https://github.com/KarsMulder/evsieve/issues/60),
  [reconnecting](https://github.com/KarsMulder/evsieve/issues/66)
- SDL: [controller order](https://github.com/libsdl-org/SDL/blob/main/src/joystick/linux/SDL_sysjoystick.c)
