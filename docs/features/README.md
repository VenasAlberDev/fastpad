# Features for later

One file per feature planned for later. **Notes, not approved plans:** each feature needs its own plan before starting. The file
leaves in the merge that brings the feature.

## Next

Chosen by the developer on 2026-12-25 as the next ones to do.

- [Controller connected notice](controller-connected-notice.md) (requested on 2026-12-23; investigate notifications first)
- [Status bar](status-bar.md) (requested on 2026-12-24; Wi-Fi, Bluetooth, controllers and windows, with editable items)
- [Screenshots with the controller](screenshots.md) (idea of 2026-12-24, confirmed on 2026-12-25)
- [Welcome screen](welcome-screen.md)
- [Wake from suspend with the controller](wake-with-controller.md) (F6; for 1.4.0, by the developer's decision of 2026-12-27)
- [Hints with drawn buttons](hints-with-drawn-buttons.md) (requested on 2026-12-22)

## In development

Each one has its own branch, and only the branch says how far it is; the file here keeps the request until the merge.

- [F10 · Virtual keyboard](virtual-keyboard.md) and [F13 · Virtual keyboard in any program](virtual-keyboard-in-any-program.md), in one branch

## Priority

- [Close tray applications](close-tray-applications.md) (requested on 2026-12-24)

## Others

- [Turn on with Bluetooth](turn-on-with-bluetooth.md) (2026-12-26; a Bluetooth controller powers on the PC, with an ESP32; perhaps a separate project; only noted, not to be done now)
- [Projeto console PC Linux, completo](projeto-console-pc-linux-completo.md) (2026-12-26; adds to the one above the TV by CEC and the 8BitDo by its receiver)
- [F9 · File manager](file-manager.md)
- [F12 · Extra buttons](extra-buttons.md)
- [F14 · System monitors](system-monitors.md)
- [F15 · Service without a window](service-without-window.md) (a proposal, not a certainty)
- [F18 · Redesign the Launcher's appearance](launcher-appearance.md) (requested on 2026-12-22)
- [F19 · Packages for other systems](other-package-formats.md): RPM, AUR and others; the AppImage is done, in 1.3.0 (a possibility, requested on 2026-12-23)
- [Settings inside the Launcher](settings-in-the-launcher.md) (requested on 2026-12-26; no other window)
- [Side menu in the Launcher](side-menu.md) (requested on 2026-12-26, for the future; quick settings, like the Steam Deck's)
- [Themes for the login and lock screens](lock-and-login-themes.md) (requested on 2026-12-26, for the future)
- [Find launchers](find-launchers.md) (a feature that exists, with no place on the screen)
- [Focus returns to the last screen](focus-returns-to-last-screen.md) (requested in beta.13; to be designed with the
  developer)
- [Always-visible window](always-visible-window.md) (requested on 2026-12-23)
- [Shortcuts the open program does not see](shortcuts-hidden-from-program.md) (requested on 2026-12-24; shelved, to be tested later as experimental)
- [Sound mixer](sound-mixer.md) (requested on 2026-12-27, for later; the volume of each program)
- [Wayland](wayland.md) (requested on 2026-12-27, for the future; a lot of work, starts from one scale per screen)
- [Music player](music-player.md) (requested on 2026-12-25, for the future; downloaded playlists or YouTube)
- [Open the Launcher by voice](open-by-voice.md) (requested on 2026-12-23; very low priority)

## Integrate before creating

Developer's request, 2026-12-19: for each feature, first survey what the system or another project already does and
separate what is only integration from what really needs to be created. Bluetooth, Wi-Fi and monitors, for example,
already have services that manage them; the launcher's part would be the screen usable with the controller.

Candidates for this survey (recalled by Claude, **nothing verified**):

| Subject | What already exists | The launcher's part |
|---|---|---|
| Wi-Fi (only mentioned as an example; confirm whether it goes in) | NetworkManager, over D-Bus | Screen for networks and password |
| Monitors (F1) | Cinnamon/Muffin display settings, `xrandr`, `autorandr` | Screen of options and automatic return |
| Power (F6) | systemd-logind, over D-Bus | Menu and confirmation |
| Login (F11) | Nothing ready-made found | Own service |

The survey includes **searching the internet for components that are not installed**, also to replace what we already
have. The developer's example: the virtual keyboard (F10) is rudimentary, and there may be a better one; search before
redesigning ours. The result is a **survey plan** of its own, with a recommendation per item (use, adapt or create),
presented to the developer before any code.

Check for each: license, maintenance, presence in Mint 22.2 and any new dependency of the package.
