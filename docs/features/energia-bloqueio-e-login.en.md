# F6 and F11 · Power, lock and login

[Português](energia-bloqueio-e-login.md)

Request of 2026-12-19. F6: power on, power off, suspend and other basic functions. F11: use the Cinnamon lock screen
and the login screen (LightDM) with the controller; **login is certain** (2026-12-20).

Order approved by the developer on 2026-12-19:

1. **Suspend and wake up with the controller.** The launcher suspends instead of powering off, and turning the
   controller on wakes the computer up. Powering on with the computer off would depend on the firmware: out of the
   launcher's reach.
2. **Cinnamon lock with the controller:** it is the lock screen, not LightDM, that appears on waking up.
3. **Login in LightDM through a service of its own** (decided; automatic login was ruled out). The service would turn
   the controller into keyboard and mouse only on that screen.
   **Confirmed as a certainty on 2026-12-20**, for being very useful: the essential part is being able to type the
   password with the controller. Perhaps with a mouse pointer (mouse mode) only for that screen, without depending on the
   full mouse mode.
   Developer's requirements (2026-12-20):
   - light and fast;
   - steps aside after doing its job (the session started) and releases the controller;
   - comes back when needed, for example when ending the session or switching users. When switching, the previous
     session stays open with its monitor running: define who reads the controller at each moment;
   - only LightDM for now. Other login screens are possible in theory, but **are not planned**.

   Points raised by Claude on 2026-12-20, **nothing tested**:
   - **When to act:** systemd-logind reports which session is active on the screen and whether it is a login or a user
     session. A single rule: with the login screen active, the service reads the controller; with a user session
     active, it releases the controller and stays idle (or does not even keep running). It would cover powering on,
     ending the session and switching users, and does not depend on LightDM.
   - **Switching users:** the buttons pressed on the login screen may also reach the monitor of the hidden session,
     which could open the Launcher or an application in it. The monitor would ignore the controller while its session is
     not the active one.
   - **Check in the current code:** this effect may already exist today, when switching users with the launcher running.

Survey on 2026-12-19, read-only, **nothing tested**:

- Nitro AN517-52, S3 suspend (`deep`); the USB controller (`XHC`) is already allowed to wake the computer.
- 8BitDo 2.4G receiver (`2dc8:3106`): does not announce that it wakes the computer (`bmAttributes=80`). There are
  [reports](https://www.answeroverflow.com/m/1361070399311319172) that it works by enabling `power/wakeup` on the USB root
  (`usb1`, `disabled` today), because the receiver reconnects when the controller turns on; there are also
  [reports of failure](https://answeroverflow.com/m/1320873947344015523).
- Bluetooth adapter (`8087:0026`): it has support (`bmAttributes=e0`), but it is `disabled`; the reports are mixed.
- First test: enable the `wakeup` of `usb1`, suspend and turn the controller on. It needs `sudo` and suspends the
  computer: only with the developer present. Also check whether it wakes up on its own, for example when the controller
  turns off.
- Login: the screen uses `slick-greeter`, and no ready-made solution for LightDM was found. The closest is a
  [report with antimicro on LXDM](https://bbs.archlinux.org/viewtopic.php?id=229283).
- To be solved: the login service runs outside the user's session and with privileges (security, permissions,
  installation and removal); how to type the password (perhaps Onboard, already installed); how to stop when the session
  starts, so as not to compete for the controller with the monitor.
