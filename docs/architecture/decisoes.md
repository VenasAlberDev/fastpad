# Decisões que ainda valem

[English](decisoes.en.md)

Uma decisão por item: o que vale, desde quando e por quê. Quando uma decisão deixa de valer, ela sai daqui (a história fica
no diário da versão). Como o programa está organizado: [visao-geral.md](visao-geral.md).

## Dados do usuário

- **Só `config/` toca o `config.json`; ler nunca grava.** Gravar relê, altera e troca o arquivo inteiro sob `flock`.
  *Origem:* beta.3. *Motivo:* havia dois leitores com regras diferentes; o configurador sobrescrevia um arquivo
  corrompido sem cópia, e gravações simultâneas do monitor e do configurador colidiam (reproduzido antes da correção).
- **JSON inválido é copiado para `config.json.corrupt` antes de ser substituído; arquivo que não pôde ser lido nunca é
  substituído.** *Origem:* beta.3. *Motivo:* nunca perder a configuração do usuário.
- **Formato 16.** O 12 tirou as migrações de antes da 1.0 e duas chaves obsoletas; antes da primeira gravação no formato
  novo, o arquivo antigo é copiado uma vez para `config.json.pre-1.0`. O 13 acrescentou os atalhos por aplicativo; o 14, o
  idioma (`language`; quem vem do 13 fica com `system`); o 15 grava "Launchers" em `launcher_tabs`,
  como uma categoria comum que se pode apagar (até o 14 ela aparecia sozinha junto das criadas); o 16 deixa o HOME
  ter função no modo mouse, e os mapas que vêm do 15 recebem a inicial. Mudar o formato ou `CONFIG_VERSION` exige migração e testes.
  Versão anterior que lê um formato mais novo não o rebaixa e preserva as chaves que não conhece; as de dentro
  de cada aplicativo, só a partir da 1.2.0 (até a 1.1.1, perdem-se quando ela grava). *Origem:* beta.3,
  beta.7 e beta.15. *Motivo:* sem compatibilidade com formatos de antes da 1.0, com custo mínimo e sem apagar nada.
- **Desinstalar nunca apaga a configuração, o catálogo de controles nem os logs.** *Origem:* beta.2. *Motivo:* até a
  beta.1 a desinstalação os apagava sem perguntar.
- **Padrões de quem instala do zero:** nenhum aplicativo, log detalhado desligado e a tecla Nitro (código 148) como atalho
  global do teclado. Os padrões pessoais do desenvolvedor ficam em `dev/local-defaults.json`, fora do git, e só valem na
  árvore de código. *Origem:* beta.3; a tecla Nitro voltou na beta.4, "por enquanto", a pedido do desenvolvedor.
- **Identidade do controle** (`devices/identity.py`, chave do catálogo, da lista "Abrir", dos perfis de botões e do
  início automático): Bluetooth com `uniq` é `bluetooth:<endereço>`; todo aparelho da 8BitDo (`ID_VENDOR_ID=2dc8`, pelo
  receptor ou não) é `device:<vid>:<pid>:<nome>`, sem serial nem porta; os outros seguem a regra de antes (serial,
  `ID_PATH`, modelo). Ao conectar um controle cuja identidade mudou, o monitor leva o que foi gravado com a antiga para
  a nova (`ControllerLauncher.migrate_identity`); se as duas existem, viram uma e o perfil da nova fica. O formato do
  JSON não muda. *Origem:* 1.0.0, itens 11 e 12. *Motivo:* o receptor às vezes informa outro serial e muda de porta, e
  todo controle Bluetooth tinha a identidade do adaptador. *Limites aceitos:* dois aparelhos iguais da 8BitDo viram um
  registro só; a migração só acha o que foi gravado com a identidade antiga que o controle informa ao conectar (um
  serial ou porta antigos ficam na tabela); e, como antes todos os controles Bluetooth tinham a mesma identidade, o
  primeiro a conectar depois da 1.0.0 leva o que estava gravado nela, e os outros começam sem nada.
- **Pasta antiga copiada, nunca movida:** ao iniciar, o monitor e as configurações copiam `~/.config/controller-launcher/`
  para `~/.config/fastpad/` só se a nova não existe (`store.migrate_legacy_folder`); a antiga fica como cópia de
  segurança, e os logs começam do zero. *Origem:* 1.0.0, Bloco E. *Motivo:* mudar de nome sem perder nem arriscar os
  dados; quem volta à versão anterior ainda acha a pasta dela.
- **`disable_confirmation` continua no JSON, sem efeito.** Vale só a confirmação geral. *Origem:* beta.4. *Motivo:* duas
  opções de confirmação confundiam; o campo fica para não mexer em dados do usuário.

## Código

- **Sem pacote Python:** os módulos ficam em `src/` e se importam pelo caminho dentro dela; os pontos de entrada rodam pelo
  caminho do arquivo. *Origem:* 2026-12-18 (desfez o `gamepad_launcher/` da beta.3). *Motivo:* um nível a menos sem ganho
  para um programa de uma distribuição só.
- **Camadas conferidas por teste** (regras puras, sistema, interface, pontos de entrada), descritas em
  [visao-geral.md](visao-geral.md#camadas). *Origem:* beta.1.
- **Telas grandes divididas em mixins:** um método muda de arquivo sem ser editado e `self.x` continua valendo. *Origem:*
  beta.6.
- **Só `ui/gtk.py` fixa GTK 3 e GDK 3.** *Origem:* beta.6.
- **Componentes de tela** (`ui/components/`): cada componente é subclasse do widget do GTK, com a base como mixin; o botão A
  chama `confirm()` (não `activate()`, que o GTK já tem); componentes recebem funções, nunca o domínio; só eles criam ou
  herdam widgets do GTK. Um componente novo só nasce com dois usos reais ou para tirar um caso especial de outro lugar.
  *Origem:* beta.10. *Motivo:* defeitos que se repetiam (foco, destaque) porque cada tela tratava cada item à mão.
- **Estilo em base, tipo e variação:** uma regra vale para todo componente, para um tipo ou para um só, e a variação diz o
  motivo; cores e medidas repetidas têm nome. As 15 diferenças de aparência levantadas na beta.10 foram igualadas.
  *Origem:* beta.10 (D1 e D2).
- **Navegação pela disposição visual:** lado a lado é esquerda/direita; um acima do outro é cima/baixo. O
  `FocusNavigator` deduz o vizinho de qualquer janela; exceções só por `navigation_links` da janela. *Origem:* regra do
  desenvolvedor de 2026-12-19, beta.8 e beta.9.
- **Todos os aplicativos usa as categorias do menu do Mint** (nome, ícone e ordem), lidas pelo CMenu na primeira visita à
  aba; sem ele, as que cada programa declara. *Origem:* 2026-12-23, pedido do desenvolvedor. *Motivo:* achar o
  programa onde ele já está no menu do sistema.
- **Abas são telas; categorias ficam dentro do menu rápido:** LB e RB trocam entre Menu rápido, Janelas e Todos os aplicativos; as
  categorias do usuário são uma fileira acima dos cartões, que como a barra não recebe a seleção: LT e RT trocam. O que liga e desliga
  (modo mouse) ou abre janela própria (Bluetooth, Configurações) continua botão. *Origem:* 2026-12-23, plano 2 da `1.2.0-abas`, pedido
  do desenvolvedor; LT e RT, pedido de 2026-12-24.
- **Exceção nas tabelas:** os botões que agem sobre a linha (`row_actions`) ficam abaixo, mas descer anda pelas linhas;
  esquerda/direita numa linha levam a eles sem mudar a linha, e voltar deles cai na linha escolhida, não na ponta. Também
  X/Delete removem e Y edita com o foco na tabela (`Table.on_remove`/`on_edit`). *Origem:* teste da beta.15 (com um
  controle, só dava para remover o último da lista).
- **O Launcher não usa o foco do GTK:** a seleção é feita por classe (`selected`, `focused`), porque o controle escolhe
  cartões sem mover o foco da janela. *Origem:* beta.10 (D7).
- **Ponteiro escondido com o controle:** uma película invisível (`Shield`, `ui/common/pointer.py`) cobre cada janela e
  recebe o mouse no lugar dos itens. **Nunca chamar `destroy()` na película:** o PyGObject solta a referência duas vezes e o
  programa cai. *Origem:* beta.10, correção depois da tag. *Motivo:* esconder só o desenho do cursor deixava os itens
  acesos e as descrições aparecendo.
- **Logs fora da tradução, em inglês;** também o que vai para o journal fora do `_()`. Conferido por
  `tests/system/test_log_language.py`. *Origem:* beta.12 e beta.15. *Motivo:* o log se busca e se compara igual em
  qualquer idioma.
- **Idioma escolhido aplicado no começo do programa, antes de importar as telas;** trocá-lo reinicia o processo em vez de
  retraduzir as telas abertas. O configurador se reabre no campo de idioma; o serviço se reexecuta (`os.execv`, mesmo PID)
  quando o Launcher dele não está aberto. O ambiente não muda: os aplicativos abertos seguem o idioma do sistema, e os
  scripts de instalação e os `.desktop` também. Configuração ausente ou corrompida vale o idioma do sistema.
  *Origem:* beta.15. *Motivo:* os textos fixos das telas são traduzidos na importação; refazê-los em todas as telas abertas
  seria muito código para uma troca rara.
- **Texto de tela em inglês no código e português em `po/pt_BR.po`;** o `.mo` é gerado na instalação e nunca vai para o
  git. O que é gravado no JSON ou serve de chave não é traduzido. *Origem:* beta.12.
- **Backend Bluetooth desacoplado da interface** (`devices/bluetooth/` e `devices/power_supply.py`): sem GTK nem `GLib`
  fixo (usa `python3-dbus` em laço próprio e agendamento injetado), e `devices/bluetooth/rules.py` é camada pura. A
  bateria junta `/sys/class/power_supply/` (controles HID BR/EDR, com estado de carregamento) e `org.bluez.Battery1`
  (fones e BLE), sem `0%` falso quando o hardware não informa carga. A busca para após 30 s e é pausada antes de parear ou
  conectar; o agente `org.bluez.Agent1` não pede `RequestDefaultAgent` global (não disputa com o applet da sessão) e só
  auto-autoriza perfis seguros de entrada e áudio; e "Esquecer" no Bluetooth não apaga o registro nem o mapeamento em
  Controles conhecidos. *Origem:* 1.1.0. *Motivo:* permitir substituir a primeira tela por outras frentes (áudio e
  indicador de bateria) sem tocar no backend.
- **Modo mouse pelo XTEST, na thread que já lê o controle,** e não por `uinput` nem por outro programa. *Origem:* 1.1.0.
  *Motivo:* dispensa permissão e um segundo dispositivo visível aos jogos, e um leitor só mantém os atalhos valendo com o
  controle capturado. O ponteiro anda pelo relógio, nunca pela chegada de eventos; o gatilho que tem eixo é lido só por ele,
  porque muitos controles (o DualShock 4, por exemplo) mandam botão e eixo no mesmo aperto. O passo é de 2 ms: com 8 ms, numa
  tela de 144 Hz, 14% dos quadros não tinham movimento.
- **Funções por programa: a janela em foco é lida no aperto do botão, pela XCB.** *Origem:* 1.2.0. *Motivo:* leva 0,06 ms
  (medido), sem abrir `xdotool` nem acompanhar o foco o tempo todo; e uma janela que fecha no meio da leitura dá uma resposta vazia,
  enquanto na Xlib o erro iria ao tratador global do processo, que é o do GTK. O site só é reconhecido pelo título da janela.
- **Só a rolagem do modo mouse usa `uinput`, e só se já houver acesso.** *Origem:* 1.1.0. *Motivo:* o ponteiro do XTEST não
  tem eixo de rolagem, e por ele só saem passos inteiros da roda. O ponteiro continua no XTEST porque, por um dispositivo
  virtual, passaria pela aceleração do mouse do sistema. A instalação não libera `/dev/uinput`: daria a qualquer programa da
  sessão o poder de simular teclado e mouse.
- **Sons pela `libcanberra`, com três cuidados que não se desfazem:** volume em dB **inteiro**, porque ela lê o número no
  idioma do sistema e em pt_BR recusa `-13.3`; `media.role` próprio (`fastpad`), porque com `event` o volume dos nossos sons
  viraria o das notificações do sistema; e sem o cache dela, que ignora o volume pedido e não adianta o som. *Origem:* sons,
  2026-12-22, medido gravando a saída de áudio.
- **O som de apertar é do botão, e não da ação:** todo botão toca o mesmo clique (`press`), pelo mouse, pelo controle ou por atalho, antes
  da ação e sem saber o que ela fará; a ação só pede o som do que resultou (a janela que abriu, o erro). Quando era a ação que pedia, o
  botão ficava mudo se ela demorasse ou nada fizesse. Cartões do Launcher, linhas e opções de lista são itens, com o som de escolher;
  as janelas da lista e os ícones das abas, a pedido do desenvolvedor, têm o de botão.
  *Origem:* sons, 2026-12-24.
- **Uma passagem, um som:** ir de uma tela à outra toca só o som da que abre ou o da que fecha. Mudar um item pelo código não faz som.
  *Origem:* sons (D6).

## Comportamento

- **Tela nova dentro da mesma janela:** na repaginação da interface, uma tela troca o conteúdo da janela em que está, em vez de
  abrir outra, e B volta à anterior. Vale como direção: as telas de hoje que abrem janela própria ficam como estão até lá.
  *Origem:* pedido do desenvolvedor de 2026-12-23, ao testar a tela "Janelas" (F3), que já funciona assim; confirmado no mesmo dia
  com "Todos os aplicativos" (F4).
- **Quando conectar um controle abre o Launcher:** nenhum aplicativo do Launcher (nem algo aberto por ele) em execução e
  nenhum outro controle conectado; o controle específico de um aplicativo com início automático ainda o inicia com outro
  controle ligado. O atalho global abre sempre. *Origem:* pedido do desenvolvedor, beta.5. Detalhe em
  [ciclo-de-vida.md](ciclo-de-vida.md#2-monitor-o-serviço).
- **Sem filtro de fabricante:** com "qualquer controle" desligado e nenhum controle marcado, nenhum controle abre o Launcher
  ao conectar. *Origem:* beta.6. *Motivo:* antes os 8BitDo abriam mesmo assim, uma regra escondida.
- **Tela em foco captura todos os controles;** a lista de controles marcados vale só para a abertura automática. Cada
  controle usa o próprio mapeamento. *Origem:* beta.7.
- **Atalho por aplicativo:** aplicativo já aberto vem para a frente, sem outra cópia nem confirmação; atalho igual ao global
  ou ao de outro aplicativo é recusado; igual a um do sistema, só avisa. Um campo só na tela, que segue o modo de entrada.
  *Origem:* beta.7 e beta.9.
- **Teclado virtual:** o interno quando a edição vem do controle; o do sistema (Onboard) para mouse e toque. *Origem:*
  beta.7. *Motivo:* o Onboard é outro processo e não recebe o controle.
- **Atalho global com uma tela aberta:** traz a tela de volta ao foco ou, com ela em foco, fecha. *Origem:* beta.4.
- **Atalho global com o editor do Y aberto fecha só o editor** (sem salvar) e volta ao Launcher, como o Cancelar; o
  editor sai com 0. *Origem:* 1.0.0 (teste 3.4 da beta.13; antes fechava o editor e o Launcher juntos).
- **Diálogo pede o foco com o horário de agora** (`ui/components/dialog.py`) e o devolve a quem o abriu ao fechar.
  *Origem:* 1.0.0 (confirmação de remover sem foco visível). *Motivo:* aberto pelo controle, o GTK pede o foco com o
  horário do último evento do X, antigo; o gerenciador recusa, e o botão em foco não se acende (`:focus`).
- **X e Y pela posição, traduzidos na leitura:** o programa inteiro (nomes, padrões, Remapear, desenho, mapeamentos
  gravados) usa os códigos do controle de referência, o 8BitDo pelo `xpad` (307 à esquerda, 308 em cima). Os drivers que
  seguem o padrão do kernel (`hid-sony`, `hid-playstation`: 307 em cima, 308 à esquerda) têm os dois trocados ao ler, no
  `GamepadReader` e no laço do atalho global do monitor. O driver vem do sysfs (`devices/identity.py`, `input_driver`).
  Não desfazer trocando os nomes por driver nas telas: cada legenda e o desenho precisariam saber o controle, e os
  mapeamentos gravados mudariam de sentido. Driver fora da lista fica como chega (controles virtuais pelo `uinput`
  costumam imitar o `xpad`). Limite: um perfil por controle gravado num DualShock antes da 1.0.0 foi capturado sem a troca
  e passa a ter X e Y invertidos; refazer no Remapear. *Origem:* 1.0.0, item 10 (relato de 2026-12-19; confirmado pelo
  `evtest` nos dois controles).

## Instalação e distribuição

- **Só `install.sh` e `uninstall.sh` na raiz;** a instalação manual (`tools/install-manual.sh`) continua só como etapa do
  `install.sh` quando não há APT. *Origem:* beta.2.
- **Versão num lugar só,** `APP_VERSION` em `src/app_info.py`; no `.deb`, as betas usam `~` (`1.0.0~beta.N`) porque, com
  hífen, o `dpkg` as consideraria maiores que a `1.0.0`. *Origem:* beta.1 e beta.2.
- **Fora de uma versão oficial, o pacote leva a branch e o commit no nome** (`tools/build-version.sh`): sem isso não se
  sabia qual versão de desenvolvimento estava instalada. O `+` ordena no `dpkg` depois da versão de partida e antes da
  seguinte, e o número de commits faz a mais nova ser a maior. *Origem:* 1.1.0.
- **Empacotamento sem listas:** todo `.py` de `src/` e todo `src/resources/` entram no pacote. *Origem:* beta.2.
  *Motivo:* a lista de módulos aparecia em 8 lugares.
- **Regra udev `uaccess` em todos os teclados:** o monitor lê os teclados direto (`/dev/input/event*`) para reconhecer o
  atalho global e os atalhos dos aplicativos com qualquer janela em foco, inclusive teclas que o X11 não entrega, como a
  Nitro. Consequência: qualquer programa da sessão do usuário pode ler o que se digita. Fica, e o README avisa.
  *Origem:* 0.10.13; mantida na reestruturação da 1.0.
- **Nome FastPad** (antes, Gamepad Launcher) para o pacote, os comandos, o serviço, as pastas e os textos; a tela
  continua sendo o Launcher, e os nomes internos do código (`ControllerLauncher`, `launcher/`) não mudam. O pacote
  `fastpad` declara `Conflicts`/`Replaces: gamepad-launcher`, e o `install.sh` tira o pacote antigo na mesma operação
  do APT (remoção, nunca purge; recusa até a 1.0.0~beta.1, cujo `prerm` apagava os dados) e uma instalação manual
  antiga pelo desinstalador dela. *Origem:* 1.0.0, Bloco E. *Motivo:* um nome curto e próprio para a publicação; o
  desinstalador só conhece o FastPad.
- **Wayland fora do escopo;** `system/desktop/` é o ponto de entrada de outra integração. *Origem:* reestruturação da 1.0.
- **Licença GPL-3.0-only; só a 1.0 vai para o GitHub,** com o texto sobre as condições de teste e o propósito.
  *Origem:* 2026-12-20.
- **Documentos públicos em português e inglês:** cada `NOME.md` tem um `NOME.en.md` ao lado, mudado junto, e os links de
  um documento inglês apontam para os ingleses; os documentos internos e os comentários do código ficam em português.
  Conferido por `tests/system/test_public_docs_languages.py`. *Origem:* 1.0.0, Bloco E (antes, só o README tinha inglês).

## Funções novas

- **Integrar antes de criar:** para cada função nova, levantar primeiro o que o sistema ou outro projeto já faz (inclusive o
  que não está instalado) e separar o que é só integração do que precisa ser criado. Conferir licença, manutenção, presença
  no Mint 22.2 e dependência nova no pacote. *Origem:* pedido do desenvolvedor, 2026-12-19. As funções ficam em
  `docs/features/`.
