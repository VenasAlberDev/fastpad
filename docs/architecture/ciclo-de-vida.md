# Ciclo de vida

[English](ciclo-de-vida.en.md)

A sequência de cada processo, do pacote à remoção. Os módulos citados estão em [visao-geral.md](visao-geral.md); o efeito de
cada opção para quem usa, em [../user/referencia.md](../user/referencia.md).

## 1. Instalação

`./install.sh` (como usuário comum; pede `sudo` quando precisa):

1. Com APT e `dpkg`: monta o `.deb` numa pasta temporária (`tools/build-deb.sh`) e o instala com `apt-get install`.
   - Mesma versão já instalada: pergunta se reinstala (`--reinstall`). Versão superior instalada: pergunta se volta
     (`--allow-downgrades`; o padrão é não). Pacotes do sistema a mais: lista e pergunta. `--yes` responde sim a tudo.
   - Confere o pacote (`dpkg --verify`), roda `fastpad-monitor --check` e inicia o serviço na sessão atual
     (`start-service.sh`), conferindo que ele ficou ativo e habilitado.
2. Sem APT: `tools/install-manual.sh` instala em `/usr/local`, com um manifesto dos arquivos, e copia o `uninstall.sh` para
   `/usr/local/lib/fastpad/`.
3. Programa de antes do nome FastPad (Gamepad Launcher, até a 1.0.0): com o pacote `gamepad-launcher` instalado, avisa,
   pergunta e o tira na mesma operação do APT (o `fastpad` declara `Conflicts`/`Replaces`; remoção, nunca purge). Recusa
   se for até a 1.0.0~beta.1, cujo `prerm` apagava os dados, ou se o APT fosse remover outro pacote. Uma instalação
   manual antiga em `/usr/local` sai antes, pelo `uninstall.sh` dela; se ele falhar, nada é instalado.
4. A saída de cada etapa vai para `~/.local/state/fastpad/install.log`; só o fim de uma etapa que falhou aparece no
   terminal.

O `postinst` do pacote recarrega as regras do udev (regra `uaccess` dos teclados, para a tecla global) e chama
`package-session-hook.sh start`, que roda `start-service.sh` em cada sessão gráfica aberta. Sem sessão aberta, o serviço
começa no próximo login, pelo autostart da sessão (`/etc/xdg/autostart/fastpad-autostart.desktop`).

`start-service.sh` passa ao systemd do usuário as variáveis da sessão gráfica (`DISPLAY`, `XAUTHORITY`…), habilita e inicia
`fastpad.service` e confere que ele continua rodando um segundo depois.

## 2. Monitor (o serviço)

`fastpad.service` (systemd de usuário, `Restart=on-failure`) roda `monitor_main.py`:

1. Copia a pasta de dados de antes do nome FastPad, se for o caso (abaixo); opções, log (`fastpad.log`), conferência de
   dependências e da sessão gráfica.
2. `ControllerLauncher.run()` (`launcher/monitor.py`): começa a escutar o udev, inicia a thread que acompanha os aplicativos
   abertos (`system/open_apps.py`) e varre o que já está conectado. A cada 2 s confere o idioma gravado: se mudou e o
   Launcher dele não está aberto, o serviço se reexecuta (mesmo PID, mesmas opções).
3. Cada dispositivo de entrada é examinado:
   - **teclado:** ganha uma thread que acompanha o atalho global do teclado e os atalhos próprios dos aplicativos;
   - **controle:** entra no catálogo de conhecidos (`known_devices.json`) e ganha uma thread que acompanha o atalho global do
     controle e os atalhos dos aplicativos. Se a identidade dele pela regra de antes da 1.0.0 é outra e está nos dados, o
     catálogo, a lista "Abrir", o perfil de botões e o início automático passam para a identidade atual. Na varredura inicial, todos são registrados antes de decidir se o Launcher abre.
4. **Controle conectado:** o Launcher abre sozinho só se tudo isto valer:
   - "Abrir launcher com qualquer controle" ligado, ou o controle está marcado (ou é o controle específico de um aplicativo
     com início automático);
   - não é a varredura do arranque com "qualquer controle" ligado, nem a do serviço reiniciado pela troca de idioma;
   - é o primeiro controle conectado (por identidade, não por nó `event*`), ou é o controle específico de um aplicativo com
     início automático;
   - nenhum aplicativo do Launcher, nem algo aberto por ele, está em execução (conferido fora da thread da interface, porque
     lê `/proc` e pode chamar `flatpak ps`).
   O mesmo controle não abre duas vezes em menos de 4 s.
5. **Atalho global** (teclado ou controle): se há uma tela do programa aberta, ela volta ao foco ou fecha (a tela de outro
   processo recebe `SIGUSR1`); senão, o Launcher abre, com o primeiro controle conectado ou, sem nenhum, só pelo teclado.
6. **Atalho de um aplicativo:** abre o aplicativo ou traz a janela dele para a frente, sem confirmação; fecha o Launcher se
   estiver aberto. Ignorado com a tela de configurações aberta.
7. **Modo mouse** (HOME + Y): a sessão (`devices/mouse_session.py`) roda na thread do controle. Ao ligar, espera os botões
   serem soltos e os analógicos voltarem ao centro, e só então captura o controle; ao desligar, solta os botões do mouse
   na hora e o controle quando os botões dele forem soltos. Um controle por vez. Suspende-se
   antes de o Launcher abrir e ao abrir uma tela do FastPad em outro processo (conferido a cada 0,1 s), e volta quando ela
   fecha. Desliga na desconexão, em falha do X11, na troca de idioma e ao encerrar o serviço, e aí não religa sozinho. O
   serviço publica o estado em `fastpad-mouse-state` e recebe os pedidos do Launcher por `fastpad-mouse-request`, ambos em
   `$XDG_RUNTIME_DIR` (`system/mouse_mode.py`).
8. Controle desconectado: a thread dele termina; o registro no catálogo fica.

## 3. Launcher

A janela (`ui/launcher/`, `ControllerDialog`) abre no processo do monitor ou num processo avulso (`--open-launcher`):

1. Toma a trava do Launcher; sem ela (outra janela aberta), não abre (código de saída 3 no processo avulso).
2. Fica acima das outras janelas, captura o teclado e todos os controles conectados (`devices/gamepad_group.py`); com o
   controle em uso, o ponteiro some e não toca nos itens (`ui/common/pointer.py`).
3. Aberta pela conexão de um controle que tem um aplicativo com início automático: abre esse aplicativo (ou o traz para a
   frente) sem esperar escolha.
4. Escolher e confirmar: o aplicativo é iniciado (`launcher/app_actions.py`); se já está aberto, vem para a frente. Com
   "Mostrar confirmação" ligada, antes aparece a pergunta SIM/NÃO.
5. Fechar um aplicativo (botão de fechar): `SIGTERM` no aplicativo e, com a opção ligada, nos processos abertos por ele;
   o que não sair em 2 s leva `SIGKILL`. Aplicativo Flatpak: `flatpak kill`.
6. Engrenagem: fecha o Launcher e abre o configurador, passando o controle e o modo de entrada. Editar um aplicativo (Y)
   abre o configurador direto no editor dele, sem fechar o Launcher.
7. Ao fechar, solta a captura, os controles e a trava.

## 4. Configurador

`fastpad-config` (`config_main.py`):

1. Copia a pasta de dados de antes do nome FastPad, se for o caso (seção 5); aplica o idioma gravado, abre a janela e toma a trava da janela de configurações; o monitor a consulta para saber se
   a tela está aberta.
2. Lê a configuração uma vez (`STORE.load()`); lê os controles conectados e acompanha conexões pelo udev, com uma
   reconciliação a cada 60 s.
3. **Sair** grava e fecha. Se gravar falhar, avisa; a segunda vez fecha sem gravar.
4. **Abrir Launcher** grava, solta o controle e a trava, e abre o Launcher num processo avulso. Se ele não abrir em 450 ms,
   retoma a trava e o controle e mostra o motivo.
5. `--edit-app-index N` abre direto o editor do aplicativo N (usado pelo Launcher), e `--bluetooth` abre direto a
   janela de dispositivos Bluetooth, sem mostrar a janela principal por trás; fechar o diálogo encerra o processo.
6. **Trocar o idioma** grava, fecha a janela e troca o processo (`os.execv`) por um configurador novo, com a opção oculta
   `--focus language`, no mesmo modo de entrada e controle. A trava não fica solta: o descritor dela passa pelo exec
   (opção oculta `--config-lock-fd`) e o processo novo o assume; enquanto ele carrega, o atalho global é ignorado.

## 5. Atualização

Pelo mesmo `./install.sh`. O `prerm` do pacote antigo, na atualização, chama `package-session-hook.sh upgrade`, que para o
serviço em cada sessão; o `postinst` do novo o inicia de novo. A configuração não é convertida ao abrir: o formato novo só é
gravado na próxima gravação, e antes dela o arquivo de antes da 1.0 é copiado para `config.json.pre-1.0`.

**Do Gamepad Launcher ao FastPad (1.0.0):** ao iniciar, antes de ler o idioma, o monitor e as configurações chamam
`store.migrate_legacy_folder()`: se `~/.config/fastpad/` não existe e `~/.config/controller-launcher/` existe, copiam a
pasta inteira, com as mesmas permissões, para uma pasta temporária ao lado e a renomeiam para a nova; um erro no meio não
deixa meia pasta, e a próxima partida tenta de novo. A pasta antiga nunca é alterada nem apagada; os logs começam do zero
em `~/.local/state/fastpad/`.

## 6. Remoção

- **Instalação por APT:** `./uninstall.sh` ou a remoção pelo APT. O `prerm` chama `package-session-hook.sh remove`: para o
  serviço e os processos do programa em cada sessão e confere que pararam; se não, interrompe a remoção. O `postrm` recarrega
  o systemd e para as unidades do autostart.
- **Instalação manual:** `uninstall.sh` (o copiado para `/usr/local/lib/fastpad/`) desabilita o serviço, encerra os
  processos e apaga os arquivos do manifesto, conferindo que não sobrou nada.
- **Nos dois casos, ficam** `~/.config/fastpad/` (configuração e catálogo de controles) e
  `~/.local/state/fastpad/` (logs).
