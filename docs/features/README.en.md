# Features for after 1.0

[Português](README.md)

> Developer's request on 2026-12-19. **A note, not an approved plan:** none of this goes into the beta phase, and each
> feature needs its own plan before starting. One file per feature; it leaves in the same commit that implements it.

**First step after the beta:** organize this list with the developer (order, dependencies and what goes into each
version), at their request.

## Next

Chosen by the developer on 2026-12-25 as the next ones to do. Their order and version are not defined.

- [Controller connected notice](aviso-de-controle-conectado.en.md) (requested on 2026-12-23; investigate notifications first)
- [Status bar](barra-de-status.en.md) (requested on 2026-12-24; Wi-Fi, Bluetooth, controllers and windows, with editable items)
- [Screenshots with the controller](captura-de-tela.en.md) (idea of 2026-12-24, confirmed on 2026-12-25)
- [Welcome screen](tela-de-boas-vindas.en.md)
- [Hints with drawn buttons](legendas-com-botoes.en.md) (requested on 2026-12-22)

## Priority

- [F1 · Monitors](monitores.en.md)
- [F2 · Bluetooth](bluetooth.en.md) (scanning, pairing, connection and battery already in 1.1.0; final screen and optional `PSM 17` workaround remain)

## Others

- [F6 and F11 · Power, lock and login](energia-bloqueio-e-login.en.md) (login is certain)
- [F13 · Virtual keyboard in any program](teclado-virtual-no-sistema.en.md)
- [F8 · CEC](cec.en.md)
- [F9 · File manager](gerenciador-de-arquivos.en.md)
- [F10 · Virtual keyboard](teclado-virtual.en.md)
- [F12 · Extra buttons](botoes-extras.en.md)
- [F14 · System monitors](monitores-de-sistema.en.md)
- [F15 · Service without a window](servico-sem-janela.en.md) (a proposal, not a certainty)
- [F16 · Launcher tabs and quick menu categories](abas-do-menu-rapido.en.md) (requested on 2026-12-22)
- [Find launchers](buscar-launchers.en.md) (a feature that exists, with no place on the screen)
- [Choose an installed program in "Configure launcher entry"](escolher-programa-no-iniciador.en.md) (requested on 2026-12-23)
- [Focus returns to the last screen](foco-volta-a-ultima-tela.en.md) (requested in beta.13; to be designed with the
  developer)
- [Always-visible window](janela-sempre-visivel.en.md) (requested on 2026-12-23)
- [Shortcuts the open program does not see](atalho-invisivel-ao-programa.en.md) (requested on 2026-12-24; shelved, to be tested later as experimental)
- [Music player](player-de-musica.en.md) (requested on 2026-12-25, for the future; downloaded playlists or YouTube)
- [Open the Launcher by voice](abrir-por-voz.en.md) (requested on 2026-12-23; very low priority)

## Integrate before creating

Developer's request, 2026-12-19: for each feature, first survey what the system or another project already does and
separate what is only integration from what really needs to be created. Bluetooth, Wi-Fi and monitors, for example,
already have services that manage them; the launcher's part would be the screen usable with the controller.

Candidates for this survey (recalled by Claude, **nothing verified**):

| Subject | What already exists | The launcher's part |
|---|---|---|
| Bluetooth (F2) | BlueZ, over D-Bus | Screen for searching, pairing and connecting |
| Wi-Fi (only mentioned as an example; confirm whether it goes in) | NetworkManager, over D-Bus | Screen for networks and password |
| Monitors (F1) | Cinnamon/Muffin display settings, `xrandr`, `autorandr` | Screen of options and automatic return |
| Applications (F4) | Gio and the `.desktop` categories | Navigation by categories |
| Power (F6) | systemd-logind, over D-Bus | Menu and confirmation |
| CEC (F8) | libCEC | Only the integration |
| Login (F11) | Nothing ready-made found | Own service |

The survey includes **searching the internet for components that are not installed**, also to replace what we already
have. The developer's example: the virtual keyboard (F10) is rudimentary, and there may be a better one; search before
redesigning ours. The result is a **survey plan** of its own, with a recommendation per item (use, adapt or create),
presented to the developer before any code.

Check for each: license, maintenance, presence in Mint 22.2 and any new dependency of the package.
