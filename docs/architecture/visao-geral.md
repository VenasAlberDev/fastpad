# Visão geral da arquitetura

[English](visao-geral.en.md)

Python 3.12, GTK 3 (PyGObject), `evdev` e `pyudev`. Alvo: Linux Mint 22.2, Cinnamon, X11. Todo o código está em `src/`, e os
módulos se importam pelo caminho dentro dela (`from config.store import STORE`): não há pacote Python. A sequência de cada
processo está em [ciclo-de-vida.md](ciclo-de-vida.md); o porquê das escolhas, em [decisoes.md](decisoes.md).

## Processos

| Processo | Executável | Ponto de entrada | O que faz |
|---|---|---|---|
| Monitor (serviço) | `fastpad-monitor` | `src/monitor_main.py` | serviço de usuário do systemd: acompanha os controles pelo udev, os atalhos globais e os aplicativos abertos; abre o Launcher **no próprio processo** |
| Launcher avulso | `fastpad-monitor --open-launcher` | o mesmo | abre o Launcher agora, sem ser o serviço (usado pelo configurador, botão "Abrir Launcher") |
| Configurador | `fastpad-config` | `src/config_main.py` | a janela de configurações, em processo separado |

- Os dois executáveis de `/usr/bin` são scripts de uma linha que rodam o ponto de entrada pelo caminho do arquivo. Nenhum
  módulo importa os pontos de entrada.
- Os processos se coordenam por **travas** (`flock`) na pasta de execução do usuário (`$XDG_RUNTIME_DIR`): uma do Launcher
  (`fastpad-prompt.lock`) e uma da janela de configurações (`fastpad-config-window.lock`). Quem abre uma tela
  segura a trava dela e grava nela o próprio pid; o monitor manda `SIGUSR1` a esse pid quando o atalho global é apertado
  (`system/open_screen.py`, `system/instance.py`).
- Nomes de executável, opções passadas entre os processos e códigos de saída ficam só em `system/instance.py`.

## Camadas

Conferidas por `tests/system/test_dependency_rules.py`, que lê o código pela AST:

1. **Regras puras** (`input/`, `config/schema.py`, `devices/bluetooth/rules.py` e, em `launcher/`, `rules.py`,
   `window_rules.py`, `tabs.py`, `categories.py`, `catalog.py`, `process_identity.py` e `errors.py`): sem GTK, `evdev`,
   `pyudev`, `dbus`, `subprocess`, `fcntl` nem arquivos. Testadas sem tela.
2. **Integração com o sistema** (`devices/`, `system/`, `config/store.py`, `launcher/app_actions.py`): sem GTK.
3. **Interface** (`ui/`): sem `subprocess` e sem gravar arquivos. `ui/launcher` e `ui/config` não se importam;
   `ui/components` não importa nenhum dos dois.
4. **Serviço** (`launcher/monitor.py`): coordena as de baixo.
5. **Pontos de entrada** (`monitor_main.py`, `config_main.py`): ninguém os importa.

Nenhuma camada importa uma de cima. Módulo novo em `launcher/` precisa de camada na tabela do teste (`LAYERS`).

Outras regras do mesmo teste: só `ui/components/` cria ou herda os itens de tela do GTK (botão, opção, campo, lista suspensa,
tabela, diálogo); só `ui/gtk.py` fixa GTK 3 e GDK 3, e todo módulo de tela importa dele; na raiz de `src/` só ficam os
módulos listados abaixo.

## Módulos

| Arquivo em `src/` | Responsabilidade |
|---|---|
| `monitor_main.py`, `config_main.py` | pontos de entrada: opções da linha de comando, log, conferência de dependências |
| `diagnostics.py` | `--check` |
| `app_info.py` | nome e versão (fonte única da versão) |
| `i18n.py` | `_()`: tradução pelo gettext; `set_language` aplica o idioma escolhido; a ajuda e os erros do argparse |
| `paths.py` | caminhos dos dados do usuário (e da pasta de antes do nome FastPad), das travas e dos recursos (instalado ou na árvore de código) |
| `logging_setup.py` | log comum aos dois programas (arquivo com rotação e terminal ou journal) |
| `config/schema.py` | padrões e normalização do `config.json` |
| `config/store.py` | ler e gravar o `config.json`; nenhum outro módulo toca o arquivo |
| `input/gamepad.py` | latches do analógico e dos botões; atalho global do controle visto por uma tela aberta (`PadShortcut`) |
| `input/keyboard.py` | mapa de teclas e atalho global do teclado |
| `input/mode.py` | modo de entrada: controle × teclado e mouse |
| `input/buttons.py` | nome de cada botão do controle; X e Y na mesma posição em qualquer driver |
| `input/spatial.py` | navegação por posição: o vizinho de cada item numa direção |
| `input/mouse.py` | modo mouse, regras puras: papel de cada eixo do controle, movimento, rolagem, gatilhos e ação de cada botão |
| `input/sounds.py` | sons, regras puras: eventos, volume, o que se descarta e o som de cada passagem de tela |
| `input/app_shortcuts.py` | atalho próprio de cada aplicativo: reconhecer e conferir conflitos |
| `devices/identity.py` | o que é um controle e qual a identidade dele; a regra de antes da 1.0.0, para a migração |
| `devices/catalog.py` | controles conhecidos (`known_devices.json`) |
| `devices/hotplug.py` | conexão e desconexão pelo udev |
| `devices/gamepad_reader.py` | leitor de um controle |
| `devices/gamepad_group.py` | todos os controles conectados lidos como um só, nas duas telas |
| `devices/mouse_session.py` | o modo mouse de um controle: ligar, capturar, emitir no ritmo do relógio e desligar sem deixar nada preso; roda na thread do controle, no monitor |
| `devices/key_reader.py` | leitor de teclas: atalho global e remapeador |
| `devices/power_supply.py` | bateria e estado de carregamento em `/sys/class/power_supply/`, correlacionados ao endereço MAC |
| `devices/bluetooth/` | gerenciamento Bluetooth sem GTK: `rules.py` (modelos imutáveis, classificação de periféricos, filtros, fusão de bateria e leitura de `btmgmt info`), `rfkill.py` (bloqueio e desbloqueio em `/dev/rfkill`), `ssp_helper.py` (helper e serviço opcional `fastpad-bt-ssp.service` para o contorno de reconexão `PSM 17` / SSP), `power_state.py` (o Bluetooth está ligado? para o Launcher), `transport.py` (protocolo do transporte), `bluez_dbus.py` (`org.bluez` e agente `Agent1` pelo `python3-dbus`), `service.py` (`BluetoothService`, observação passiva, busca com tempo-limite e comandos) |
| `system/open_screen.py` | avisa a tela aberta em outro processo que o atalho global foi apertado |
| `system/instance.py` | travas, abertura do processo irmão e reexecução do próprio processo (troca de idioma) |
| `system/processes.py` | achar e fechar aplicativos, com os processos filhos |
| `system/open_apps.py` | sabe se um aplicativo do Launcher, ou algo aberto por ele, está em execução |
| `system/x11_windows.py` | achar e ativar janelas; minimizar a janela em foco |
| `system/mouse_emitter.py` | movimento, botões e teclas sintéticos do modo mouse, pelo XTEST (`libXtst`), e a rolagem suave, por uma roda virtual (`uinput`) |
| `system/mouse_mode.py` | o modo mouse visto de fora do serviço: estado publicado e pedidos do Launcher |
| `system/x11_focus.py` | programa e título da janela em foco e das abertas, lidos do servidor X pela `libxcb`; servem às funções por programa do modo mouse |
| `system/sounds.py` | toca os sons da interface pela `libcanberra`, numa thread própria; sem ela, silêncio |
| `system/window_control.py` | listar as janelas abertas e agir sobre uma delas (ativar, fechar, minimizar, maximizar, posicionar), por pedidos EWMH pela `libxcb`; estende o `x11_focus.py` |
| `system/app_icons.py` | ícone de um aplicativo, com cache |
| `system/installed_launchers.py` | launchers de jogos conhecidos que estão instalados (sistema, Flatpak, AppImage) |
| `system/user_tools.py` | abre a pasta de logs e o teclado virtual do desktop; roda os comandos do usuário no modo mouse |
| `system/desktop/` | `detect()` escolhe a integração do desktop; `shortcuts.py` (combinações e conflitos, genérico), `cinnamon.py` (atalhos do Cinnamon) |
| `launcher/monitor.py` | o serviço: controles (e a migração da identidade), atalhos globais, quando abrir |
| `launcher/rules.py` | regras puras do Launcher |
| `launcher/tabs.py` | regras puras da troca de aba e de categoria: o passo de uma para a outra e quando LB, RB, LT e RT trocam |
| `launcher/categories.py` | regras puras das categorias do menu rápido: quais existem ("Todos" e as do usuário) e os aplicativos de cada uma |
| `launcher/window_rules.py` | regras puras da tela "Janelas": ordem, posições prontas, limites do ajuste e ações que cada janela aceita |
| `launcher/app_actions.py` | iniciar, trazer para a frente e fechar aplicativos, sem GTK |
| `launcher/catalog.py` | programas instalados no formato do menu rápido: comando do `.desktop`, categorias, o que já está lá e adicionar |
| `launcher/process_identity.py` | regras puras: o que distingue os processos de um aplicativo dos de outro, pelo comando |
| `launcher/errors.py` | erros de inicialização com mensagem para o usuário |
| `ui/gtk.py` | fixa GTK 3 e GDK 3; `CMenu`, se instalado |
| `ui/hints.py` | legendas de cada modo de entrada |
| `ui/components/` | cada tipo de item das telas, definido uma vez: `component.py` (base; `confirm()` é o que o botão A faz), `button.py`, `check_option.py`, `switch.py` (chave deslizante liga/desliga), `slider.py` (controle deslizante de porcentagem), `text_field.py`, `dropdown.py`, `shortcut_field.py`, `table.py`, `section.py`, `dialog.py` |
| `ui/common/` | o que as duas telas usam: `app_identity.py`, `installed_programs.py` (programas instalados, pelo Gio, e as categorias do menu do Mint, pelo CMenu), `dialogs.py`, `bluetooth_dialog.py` (janela de dispositivos Bluetooth sobre `BluetoothService`), `widgets.py`, `theme.py` (folhas de estilo e contingência), `pointer.py` (com o controle, o ponteiro some e não toca nos itens), `focus_navigator.py` (acha os itens de qualquer janela e leva o foco ao vizinho), `timers.py`, `button_labels.py`, `colors.py`, `tab_icons.py` (ícones das categorias) |
| `ui/launcher/` | a janela do Launcher (`ControllerDialog`), dividida em mixins: `window.py`, `focus.py` (foco e captura), `gamepads.py` (controles lidos, conexão e troca), `picker.py`, `confirmation.py`, `navigation.py` (entrada → ação), `app_editor.py`, `mouse_notice.py` (aviso do modo mouse, sobre qualquer programa), `corner_button.py` (o botão do canto, comum à engrenagem, ao Bluetooth e ao modo mouse), `bluetooth_button.py` (símbolo e estado do Bluetooth), `mouse_button.py` (símbolo, estado e troca do modo mouse), `windows_view.py` (aba "Janelas": lista, ações e ajuste livre); `programs.py` (aba Todos os aplicativos: abrir, andar, adicionar) e `programs_view.py` (o desenho dela); `categories.py` (as categorias do menu rápido e a pergunta de em qual pôr) e `category_rail.py` (a fileira de categorias, comum às duas abas); `app_card.py` é o cartão de um aplicativo; `tabs.py` diz qual aba está à vista e troca, `tab_bar.py` é a barra e `screen.py` a base de toda aba (`Screen`): uma aba nova é uma subclasse e uma linha em `SCREENS` |
| `ui/config/` | a janela de configurações (`Editor`, em `window.py`) e seus mixins: as sete seções (`apps_section.py`, `categories_section.py` (a tabela dela em `category_table.py`), `behavior_section.py`, `sounds_section.py`, `devices_section.py`, `mouse_section.py`, `actions_section.py`), `app_dialog.py` (editar aplicativo), `app_shortcuts.py` (atalhos dele), `icon_picker.py`, `file_picker.py`, `launcher_search.py`, `help_dialog.py`, `onscreen_keyboard.py`, `navigation.py`, `scrolling.py`; `remap/` tem a tela Remapear (`dialog.py`) e a captura (`capture.py`) |
| `ui/drawing/` | desenhos em cairo da tela Remapear: `gamepad.py`, `keyboard.py` e `shapes.py` |
| `resources/` | `icons/` (desenho do controle; `actions/`, os símbolos dos botões da tabela de categorias, com os quadros do olho), `themes/default/*.css` (aparência das duas telas, com cores com nome) e `sounds/<evento>.ogg`, com os créditos em `CREDITS.md` (gerados por `tools/build-sounds.py`) |

Arquivo novo em `src/` precisa de área em `SRC_AREAS` (`tools/select_tests.py`); ver
[../testing/estrategia.md](../testing/estrategia.md).

## Dados

| Arquivo | Quem grava | Como |
|---|---|---|
| `~/.config/controller-launcher/` | só `config/store.py` (`migrate_legacy_folder`) | pasta de antes do nome FastPad (1.0.0): só lida, nunca alterada. Ao iniciar, o monitor e as configurações a copiam inteira para `~/.config/fastpad/` se a nova não existe (cópia numa pasta temporária ao lado e `rename`: nunca fica meia pasta) |
| `~/.config/fastpad/config.json` | só `config/store.py` | leitura nunca grava; gravação relê, altera e troca o arquivo inteiro sob `flock` em `config.lock`, modo 0600. JSON inválido é copiado para `config.json.corrupt`; arquivo de antes da 1.0, para `config.json.pre-1.0` (uma vez). Formato e chaves: [../user/referencia.md](../user/referencia.md#configjson) |
| `~/.config/fastpad/known_devices.json` | `devices/catalog.py` (monitor e configurador) | catálogo de controles conhecidos; mesma trava, escrita atômica e `.corrupt` |
| `~/.local/state/fastpad/*.log` | `logging_setup.py` | `fastpad.log` (monitor e Launcher) e `fastpad-config.log`, com rotação |
| `$XDG_RUNTIME_DIR/fastpad-*.lock` | `system/instance.py` | travas das telas, com o pid de quem as segura |

Sem `config.json`, valem os padrões de `config/schema.py`. Na árvore de código-fonte, `dev/local-defaults.json` (fora do
git; modelo em `dev/local-defaults.example.json`) acrescenta os padrões pessoais de quem desenvolve.

## Tradução

O texto de tela está em inglês no código, dentro de `_()`; o português fica em `po/pt_BR.po`. O idioma é o escolhido nas
configurações (chave `language`), aplicado por `i18n.set_language` no começo do `main()` dos dois programas, antes de
importar as telas; com `system`, vem do sistema (`LANGUAGE`, `LC_ALL`, `LC_MESSAGES`, `LANG`). O `.mo` é gerado por
`tools/translations.py compile` na instalação e no `.deb`, em `<pasta do programa>/locale/`, e nunca vai para o git; sem ele, o
programa abre em inglês. O que é gravado no JSON (nomes de ação, nomes de tecla) e os logs ficam fora do `_()`; os logs
são em inglês. Os scripts de instalação e do pacote escolhem entre inglês e português pelas mesmas variáveis do sistema.
`tools/translations.py` não trata `msgctxt`: frases inglesas iguais com sentidos diferentes precisam de textos diferentes.

## Pacote

`tools/build-deb.sh` monta o `.deb` sem listas: todo `.py` de `src/` (com subpastas) e todo arquivo de `src/resources/` vão para
`/usr/lib/fastpad/`; o `Version` sai do `tools/build-version.sh`: a `app_info.APP_VERSION` numa versão oficial (a
`main`, o commit da etiqueta ou uma árvore sem git) e, nos outros commits, seguida da branch e do commit
(`1.1.0+sons.412.241e9e7`), com `~` no lugar do hífen das betas. O que o pacote
instala além do código está em `debian/` (serviço systemd de usuário, autostart da sessão, regra udev, atalho do configurador,
ícone). Dependências em `debian/DEBIAN/control`:

- **Depends:** Python 3, PyGObject e GTK 3, `python3-evdev`, `python3-pyudev`, systemd, udev, `procps`, o cairo do Python,
  a ponte dele com o GTK (`python3-cairo` e `python3-gi-cairo`; sem eles o configurador não abre) `python3-dbus` (acesso
  ao BlueZ sem `gi`) e `libxtst6` (o modo mouse).
- **Recommends:** `xdotool`, `wmctrl` e `x11-utils`, que traz o `xwininfo` (trazer a janela de um aplicativo aberto para a
  frente), `onboard` (teclado virtual do sistema, usado quando a edição vem do mouse), `bluez` (busca, pareamento e conexão
  de dispositivos Bluetooth), `libcanberra` (os sons) e `gir1.2-cmenu-3.0` (as categorias do menu do Mint; já vem com o
  Cinnamon).
