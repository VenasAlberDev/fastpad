# Wake from suspend with the controller

Turning the controller on wakes the suspended computer. Part of F6, planned for **1.4.0** by the developer on 2026-12-27; the power menu goes into 1.3.0 without it.

**State: not started, plan to be approved.** No code, and nothing tried on the computer. Powering on from off is another project, with an ESP32: [Turn on with Bluetooth](turn-on-with-bluetooth.md).

The full research, with sources, is in the diary of `feature/energia` (section "Plan: waking and powering on with the controller").

## What is known

- The notebook (Acer Nitro AN517-52) suspends in S3. The USB controller (`XHC`) may wake it; `usb1` and the Bluetooth adapter (`8087:0026`) can, but are `disabled` in `power/wakeup`.
- `Wake on USB while lid closed` was enabled in the BIOS by the developer on 2026-12-26. Effect not tried.
- **8BitDo by its receiver:** on another computer, waking worked by enabling `power/wakeup` of the USB roots, not of the receiver itself.
- **False waking:** turning that controller off also wakes the computer, because the receiver reconnects. [8bitdo-sleep-fix](https://github.com/jasonewall/8bitdo-sleep-fix) (MIT) avoids it: it turns the
  controller off before suspending, waits for the receiver to become idle, and only then enables waking.
- **Bluetooth:** in the report read, the controllers did not wake the computer. To be tried here.

## Steps

1. **Proof with the developer, before any code:** the script `prova-acordar.sh`, in the folder `miscellaneous` of the developer's computer (outside git). It needs `sudo` and suspends the computer. *Passes:* wakes 3 times out of 3 by the receiver, and not alone in 2 minutes.
2. The false waking: suspend with the controller on, and turn it off afterwards. If it wakes, try the order of 8bitdo-sleep-fix.
3. The same proof by Bluetooth.
4. **Decide.** What works becomes an option in the settings, off by default, undone when turned off or uninstalled.
5. Idea requested by the developer: FastPad finding out by itself whether waking works. Recommended: suspend, ask for a button and see what woke it, with an alarm in case it fails. **Never write to the BIOS variables.**

**Risk:** the computer waking alone in a bag (heat, battery).
