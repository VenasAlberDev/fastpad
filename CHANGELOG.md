# Changelog

[English](CHANGELOG.en.md)

## 1.2.0
O Launcher ganha abas, categorias, a lista dos programas instalados e a das janelas abertas; a interface ganha sons; e o modo mouse, funções
por programa. O formato da configuração passa a 16, e a atual é convertida sozinha.
- **Abas no Launcher:** Janelas, Menu rápido e Todos os aplicativos, trocadas com LB e RB (Page Up e Page Down no teclado). Ele abre no
  Menu rápido, e B volta para lá a partir das outras. O Bluetooth e a engrenagem ficam no canto direito, e o modo mouse, no esquerdo.
- **Categorias no menu rápido:** criadas nas configurações, com nome, ícone e ordem, e trocadas com LT e RT. Cada uma pode ser ocultada
  sem ser apagada. Quem não cria nenhuma continua com a lista única.
- **Todos os aplicativos:** os programas instalados, nas categorias do menu do Mint. A abre, ou traz para a frente o que já está
  aberto; Y põe no menu rápido ou tira dele.
- **Janelas:** as janelas abertas, da mais recente para a mais antiga. A vai para a janela, X a fecha e Y maximiza, minimiza, põe em
  tela cheia, em metades, cantos ou no centro, ou a move e redimensiona com os analógicos.
- **Sons** curtos ao navegar, confirmar, voltar, abrir e fechar, com volume e opção de desligar na seção **Sons** das configurações. O
  pacote passa a recomendar a `libcanberra`; sem ela, o programa funciona mudo.
- **Modo mouse, funções por programa ou site:** um botão, ou uma combinação de botões, pode fazer outra coisa num programa. Já vem uma: no
  YouTube, pelo Firefox, LB + A toca ou pausa.
- **Modo mouse, funções novas:** tocar ou pausar, faixa próxima e anterior, som e volume; uma lista de teclas comuns; e a escolha de um
  script pelo controle. X começa como Backspace, B como Ctrl+Z, Y como Enter e HOME como clique do meio.
- **Correção:** desligar o modo mouse com HOME + Y podia mandar o Y ao programa em foco, e desligá-lo enquanto ele ligava não o desligava.
  Agora os botões de um atalho só agem ao serem soltos ou depois de 0,4 s.
- **Correção:** programas em Flatpak com opções no comando não apareciam como abertos.
- **Correção:** o Launcher parava de responder por instantes enquanto procurava se o aplicativo já estava aberto.
- **Voltar à 1.1.1** e salvar nela apaga a categoria dos aplicativos. Da 1.2.0 em diante, o que uma versão não conhece é preservado.

## 1.1.1
Correções do teste da 1.1.0 com os controles. O formato da configuração não muda.
- **Voltar com mudanças por salvar pergunta antes de fechar:** B, X ou Esc no editor de aplicativo, no Remapear e nas
  janelas do modo mouse descartavam as mudanças sem avisar. Agora oferecem Continuar editando, Descartar ou Salvar. Sem
  mudança, a janela fecha direto; o botão Cancelar continua descartando.
- **Janela que às vezes abria sem responder ao controle:** ao abrir uma tela por cima do Launcher (a janela Bluetooth, por
  exemplo), ela podia pedir o controle antes de o Launcher soltá-lo e ficar sem ele. Agora insiste até conseguir.
- **Salvar um aplicativo sem nome ou sem comando** avisa e mantém o editor aberto; antes, ele fechava e perdia as mudanças.

## 1.1.0
O controle passa a funcionar como mouse em qualquer programa, e os dispositivos Bluetooth são gerenciados sem usar o mouse
(pelo teclado ou por outro controle conectado), com leitura de bateria. O formato da configuração não muda.
- **Modo mouse:** HOME + Y, ou o botão com um mouse no Launcher, liga e desliga; um aviso curto aparece na tela. O analógico
  esquerdo move o ponteiro e o direito rola a página; RT e LT são os cliques, com arrastar; ← e → voltam e avançam; RB e LB
  trocam de janela; SELECT copia e START cola; L3 minimiza e R3 fecha a janela.
- **O controle fica só com o modo mouse** enquanto ele está ligado: o programa em foco não recebe os botões. Uma tela do FastPad
  o suspende até fechar; abrir um aplicativo pelo Launcher ou desconectar o controle o desliga.
- **Configurações do modo mouse:** a combinação, as velocidades do ponteiro e da rolagem (25% a 300%, num controle deslizante) e
  a função de cada botão, por controle: botão do mouse, ação de janela, combinação de teclas, comando ou script.
- **Rolagem suave** quando há acesso a `/dev/uinput`; sem ele, a página rola passo a passo.
- **Janela Bluetooth** (botão **Bluetooth…** em Controles conhecidos e opção `fastpad-config --bluetooth`): ligar ou
  desligar o adaptador (desfazendo bloqueio por software do `rfkill`), buscar dispositivos próximos por 30 s, parear,
  conectar, desconectar e esquecer controles, fones/caixas de som, teclados e outros periféricos.
- **Filtro na lista:** *Controles e áudio* por padrão (mostra também qualquer aparelho já pareado e esconde anúncios
  Bluetooth sem nome), além de *Só controles*, *Só áudio*, *Todos com nome* e *Todos*.
- **Bateria na tabela:** porcentagem de carga, indicador `⚡` enquanto carrega ou `—` quando o aparelho não informa
  bateria, cobrindo controles conectados e fones Bluetooth.
- **Proteção contra desconexão acidental:** confirmar com A numa linha já conectada não derruba a conexão (desconectar
  fica no botão **Desconectar**). **Esquecer** (botão, X ou Delete) só vale para aparelhos desconectados, pede
  confirmação e não apaga o perfil de botões nem a marca "Abrir" salvos no FastPad.
- **Pareamento com código:** janela para código exibido na tela (como em teclados Bluetooth), confirmação Sim/Não e
  digitação de PIN ou chave numérica (com teclado virtual no modo controle).
- **Chave deslizante e contorno de reconexão (PS4 / similares):** novo componente visual de chave liga/desliga nas
  opções da janela Bluetooth e opção **Contorno do problema de reconexão (PSM 17, issue BlueZ #2380)** (desligada por padrão;
  pede senha de administrador uma única vez pelo Polkit para manter o SSP desligado fora de busca, permitindo que
  controles afetados pela falha `L2CAP PSM 17` do BlueZ reconectem pelo botão PS/Home).
  Enquanto a troca não termina, a chave fica apagada e parada, e não aceita clique.
- **Reconexão automática:** chave por dispositivo pareado, na janela Bluetooth. Com um dispositivo não pareado selecionado, ela só
  desbota, sem se mover.
- **Bluetooth no Launcher:** botão sob a engrenagem, azul com o Bluetooth ligado e cinza desligado, que abre a janela por cima do
  Launcher. Os dois botões têm o mesmo contorno, visível só na seleção. O selo com o botão SELECT sob a engrenagem saiu.
  Para cima passa primeiro por ele e depois pela engrenagem.
- **Pacote e diagnóstico:** `python3-dbus` entra nas dependências do pacote, `bluez` entra como recomendado e
  `fastpad-monitor --check` confere a presença do `python3-dbus`.

- **Correção:** conectar um controle com o Remapear ou uma captura de botões abertos causava erro ao atualizar a lista de
  controles.
- **Versão de desenvolvimento identificada:** instalado de um commit que não é uma versão oficial, o programa mostra a branch e o
  commit junto da versão (por exemplo, `1.1.0+sons.412.241e9e7`).

## 1.0.0
Primeira versão estável: fecha as pendências da fase beta, sem funções novas, e o programa passa a se chamar FastPad. O
formato da configuração não muda; os registros dos controles passam sozinhos à identidade nova (abaixo).
- **Novo nome, FastPad** (antes, Gamepad Launcher): pacote `fastpad`, comandos `fastpad-config` e `fastpad-monitor`,
  serviço `fastpad.service`, dados em `~/.config/fastpad/` e logs em `~/.local/state/fastpad/`. A tela continua se
  chamando Launcher.
- **Os dados vêm junto:** ao iniciar, o serviço e as configurações copiam `~/.config/controller-launcher/` para
  `~/.config/fastpad/`, se a pasta nova ainda não existe, com as mesmas permissões. A pasta antiga fica intacta, como
  cópia de segurança. Os logs começam do zero.
- **A instalação troca o programa antigo:** o pacote `fastpad` substitui o `gamepad-launcher` (o APT o remove, sem
  purge), e o `install.sh` tira uma instalação manual antiga pelo próprio desinstalador dela. Configuração e catálogo
  nunca são tocados.
- **Diálogos abertos pelo controle ganham o foco:** a confirmação de remover, Remapear, o editor de aplicativo e a Ajuda
  ficam ativos ao abrir, com o botão destacado, mesmo sem mouse e teclado, e devolvem o foco à janela de trás ao fechar.
- **Atalho global com um diálogo aberto** volta ao Launcher, como sem diálogo. Com o editor aberto pelo Y, fecha só o
  editor (sem salvar) e o Launcher continua aberto.
- **Tab nas configurações:** no fim de uma linha, desce para a seguinte; Shift+Tab faz o caminho inverso.
- **Legenda das tabelas** logo abaixo de cada tabela, visível só na que está em foco.
- **X e Y nos controles PlayStation** (drivers `sony` e `playstation`): quadrado age como X e triângulo como Y, como os
  botões na mesma posição dos outros controles. Um perfil de botões gravado para um DualShock antes desta versão fica
  com X e Y trocados.
- **Um registro por controle:** os aparelhos da 8BitDo são reconhecidos pelo modelo, e não pelo número de série, que
  pode mudar; os controles por Bluetooth, pelo endereço do controle, e não pelo do adaptador. Ao conectar, o serviço
  leva o registro, a marca "Abrir", o perfil de botões e o início automático para a identidade nova.
- **Pacote `.deb`:** os executáveis saem com `0755` e o resto com `0644`, mesmo montado com `umask 0002`.
- **Para quem contribui:** [CONTRIBUTING.md](CONTRIBUTING.md) com as regras de tradução, camadas e testes.
- **Documentos em inglês:** o README, o guia de uso, a referência, a arquitetura, os testes, as funções planejadas, o
  CONTRIBUTING e este CHANGELOG têm a versão inglesa ao lado (`*.en.md`).

## 1.0.0-beta.16
Décima sexta beta da reestruturação para a 1.0 (Marco 7, 6ª parte): as correções feitas depois do teste da beta.15. O
formato da configuração não muda.
- **Idioma numa linha própria:** em Comportamento, "Idioma" fica na primeira linha, com o rótulo junto da lista, e "Abrir
  pasta de logs" fica sozinho na última linha.
- **Agir numa linha das tabelas que não é a última:** em Aplicativos e em Controles conhecidos, esquerda e direita levam
  aos botões da tabela sem mudar a linha escolhida, e voltar deles cai na mesma linha. Com o foco na tabela, X (ou
  Delete) remove com confirmação, mantendo a linha vizinha escolhida, e Y edita o aplicativo; o rodapé mostra os atalhos
  que valem para a linha.

## 1.0.0-beta.15
Décima quinta beta da reestruturação para a 1.0 (Marco 7, 5ª parte): idioma. O formato da configuração passa a 14 (a chave
`language`; quem vem do 13 fica com o idioma do sistema, e a versão anterior lê o formato 14 sem perder nada).
- **Idioma nas configurações:** em Comportamento, ao lado de "Abrir pasta de logs", Sistema, Português ou English.
  Trocar salva as configurações e as reabre no novo idioma, de volta ao campo; o serviço passa ao novo idioma sozinho,
  assim que o Launcher não estiver aberto, sem abri-lo. Os aplicativos abertos pelo Launcher seguem o idioma do sistema.
- **Instalação e desinstalação em inglês ou português,** conforme o idioma do sistema (`install.sh`, `uninstall.sh`,
  instalação manual e os scripts do pacote). Os atalhos do menu têm o nome nos dois idiomas.
- **A ajuda e os erros da linha de comando** (`--help`, opção errada) saem inteiros no idioma do programa, inclusive
  "uso:" e "opções:". O configurador mostra `gamepad-launcher-config` na ajuda.
- **Logs e saída para o journal em inglês,** para serem buscados e comparados igual em qualquer idioma.

## 1.0.0-beta.14
Décima quarta beta da reestruturação para a 1.0 (Marco 7, 4ª parte): documentação, e as correções feitas depois do teste da
beta.13. O formato da configuração não muda.
- **O editor aberto pelo Y mostra o controle conectado** como "Conectado", mesmo quando a busca de controles termina depois
  de o editor abrir.
- **O atalho global apertado de novo logo depois é atendido:** só a repetição do mesmo aperto, que chega em milissegundos,
  é descartada (antes, qualquer atalho até 1,2 s depois do anterior).
- **O atalho global com as configurações em foco volta ao Launcher,** como o B: fecha os diálogos por cima e salva. Fora de
  foco, traz as configurações para a frente, como antes.
- **Os avisos têm a barra de título escura do tema,** e não a branca do sistema.
- **Documentação reorganizada** ([docs/README.md](docs/README.md)): guia de uso e referência de cada tela, arquitetura,
  decisões, estratégia de testes, `todo/` e `features/` (um arquivo por pendência e por função futura) e os diários em
  `docs/versions/`. README em português e em inglês, licença GPL-3.0 (`LICENSE`) e um `CLAUDE.md` que só aponta para os
  documentos.

## 1.0.0-beta.13
Décima terceira beta da reestruturação para a 1.0 (Marco 7, 3ª parte): auditoria e limpeza dos testes, e três correções. O
formato da configuração não muda.
- **Remover um controle da lista não o traz mais de volta:** ele saía do início automático dos aplicativos, mas voltava ao
  salvar (Abrir Launcher ou Sair) e aparecia marcado no editor do iniciador.
- **Abrir o Launcher não falha mais por coincidência:** o monitor, ao conferir se uma tela estava aberta, segurava a trava
  dela por um instante, e quem tentasse abrir a tela nesse instante desistia. O configurador também podia perder a sua.
- **O pacote passa a exigir `python3-gi-cairo`,** que o GTK usa para os desenhos da tela Remapear (no Mint ele já vem com o
  Cinnamon).
- **Testes:** cada teste foi avaliado (relatório e matriz no diário da versão). Saíram os que procuravam texto no
  código, os que conferiam o que não existe mais e os repetidos; no lugar, testes do que a tela faz (posição da
  engrenagem, editor pelo Y, barra de título, foco e captura do controle no configurador, varredura de controles,
  nenhuma tecla no log). Treze conferências que nunca rodavam passaram a rodar. Quebras propositais nas áreas de foco,
  navegação e ponteiro conferiram que os testes as pegam.
- **Suíte:** um teste que trava agora é encerrado e conta como falha, em vez de prender a suíte; `--affected` segue os
  imports relativos. Os testes de pacote geram um `.deb` só.

## 1.0.0-beta.12
Décima segunda beta da reestruturação para a 1.0 (Marco 7, 2ª parte): tradução. Com o sistema em português, o programa
fica como antes; com outro idioma, em inglês. O formato da configuração não muda.
- **Textos em inglês no código, português no arquivo de tradução** (`po/pt_BR.po`, gettext): telas, legendas, diálogos,
  avisos, `--check`, ajuda da linha de comando e erros do terminal. O idioma vem do sistema (`LANGUAGE`, `LANG`...).
- **A tradução é gerada na instalação** (`install.sh`) e no pacote `.deb`, sem dependência nova. Sem ela, o programa
  funciona em inglês.
- **Ficam em português:** os logs (para buscar neles) e os nomes padrão gravados na configuração ("Controle",
  "Aplicativo").
- Testes novos: nenhum texto de tela fica fora da tradução, a tradução cobre todos os textos e as telas em inglês não
  têm nada em português. A suíte roda em português.

## 1.0.0-beta.11
Décima primeira beta da reestruturação para a 1.0 (Marco 7, 1ª parte): só os testes mudam. O programa e o formato da
configuração não mudam.
- **Testes em pastas pelo tipo** (`unit`, `integration`, `system`, `gui/<área>`, `hardware`) e com nomes pela função, não
  pela versão. Os 1954 testes de antes continuam todos lá.
- **Validar uma mudança sem rodar tudo:** `tools/run-tests.py --affected` roda só os testes ligados ao que mudou, e
  `--profile task`, todos os testes sem tela e os de tela da área tocada. A suíte completa continua o padrão.
- **Sem falso verde:** sem o servidor X de teste, os testes de tela contam como falha, e o resumo diz o que não rodou e por quê.
- **Esperas fixas trocadas por "esperar até acontecer"** nos testes mais lentos.
- **Testes que procuravam texto no código** viraram testes de comportamento onde o substituto foi comprovado. Eles
  mostraram que nenhum teste notava se o configurador deixasse de abrir a janela ou de aplicar a própria folha de estilo.

## 1.0.0-beta.10
Décima beta da reestruturação para a 1.0 (Marco 6): botões, campos, listas, tabelas e diálogos passam a ser componentes
únicos, usados pelas duas telas. O formato da configuração não muda.
- **O item em foco aparece igual em todas as telas:** o campo de texto passou a mostrar o foco, que continua visível quando a
  janela fica em segundo plano.
- **Aparência igualada:** cantos, tons de texto e tamanho dos itens, que variavam sem motivo. Nada mais muda de tamanho ao
  receber o foco.
- **Opções:** a caixa desmarcada é escura também nas tabelas, a opção desativada fica esmaecida, e as demais reagem ao
  ponteiro.
- **As quatro seções das configurações ganham o contorno azul** quando o foco está dentro delas, não só "Comportamento". O
  fundo não muda mais, para não se confundir com o item em foco.
- **O botão Ajuda pode ser alcançado** pelo controle e pelo teclado; antes, só pelo mouse.
- **O ponteiro escondido não toca em mais nada:** com o controle em uso, o item sob ele não se acende nem mostra a
  descrição, também nos diálogos e nas listas. Um clique ou a roda só o trazem de volta. A tela aberta pelo controle já
  nasce sem o ponteiro.
- A aparência depende menos do tema do sistema: a margem do SIM e do NÃO e o fundo dos cartões vinham dele.
- Em uma tabela, ir a outra janela e voltar não perde mais a linha escolhida.

## 1.0.0-beta.9
Nona beta da reestruturação para a 1.0 (Marco 5): tema, atalho num campo só e navegação por posição. O formato da
configuração não muda.
- **Caixas de aviso, popovers e menus seguem o tema escuro.** A pergunta de remover controle tinha texto claro em fundo
  branco.
- **Um campo só de atalho em "Configurar iniciador":** com teclado e mouse, mostra e captura as teclas; com o controle, os
  botões. Os dois atalhos continuam valendo.
- **A navegação pelas configurações sai da posição dos itens na tela**, por um componente único, igual para controle e
  teclado. Uma tela nova já nasce navegável.
- No Remapear, "Restaurar padrões" fica acima de Cancelar e Salvar: agora é para baixo que se vai de um aos outros.
- **No Launcher, as setas do teclado fazem o mesmo que o controle:** esquerda e direita trocam de aplicativo; cima e baixo
  não trocam mais. O direcional de alguns controles também trocava de aplicativo com cima e baixo.
- **Mais fácil chegar à engrenagem:** "para cima" leva a ela de qualquer aplicativo, no controle e no teclado. A diagonal
  para cima e para a direita também, sem trocar o aplicativo selecionado. Para baixo ou para a esquerda, volta-se a ele.
- O campo "Opção Inicial" voltou a mostrar quando está selecionado.

## 1.0.0-beta.8
Oitava beta da reestruturação para a 1.0 (Marco 5): navegação e ajustes do teste da beta.7. O formato da configuração não
muda.
- **A navegação segue a disposição da tela:** em "Configurar iniciador", o ícone fica à esquerda do nome, e o nome à
  direita do ícone. "Para cima" não leva mais do nome ao ícone.
- Cancelar e Salvar, e os botões das caixas de aviso, ficam lado a lado: só esquerda e direita andam entre eles.
- O botão "Buscar launchers" saiu da tela. A função fica guardada até ter um lugar novo.

## 1.0.0-beta.7
Sétima beta da reestruturação para a 1.0 (Marco 5, 1ª parte: acabamento). A configuração é convertida para um formato novo
(13) sem perder nada.
- **Atalho próprio para cada aplicativo**, no teclado, no controle ou nos dois, em "Configurar iniciador". Se o
  aplicativo já estiver aberto, vem para a frente. Atalho igual ao global ou ao de outro aplicativo é recusado; igual a
  um do sistema, só avisa.
- **"Buscar launchers"** mostra Steam, Heroic, Lutris, Bottles, RetroArch e ES-DE instalados (também em Flatpak) e
  acrescenta os que você marcar.
- **Qualquer controle conectado funciona** no Launcher e nas configurações, inclusive um que voltou depois de
  desligado, cada um com o próprio mapeamento.
- **Analógico menos sensível:** a direção exige mais curso, e a volta ao centro não conta como movimento.
- **Teclado virtual para o controle:** editar um campo com o controle abre um teclado que obedece a ele, com maiúsculas,
  acentos, símbolos e cursor. "Cancelar" desfaz o que foi digitado. Com mouse ou toque, continua o teclado do sistema.
- **Escolha do ícone em grade**, usável só com o controle, com "Ícone automático" e "Procurar arquivo...".
- START confirma no Launcher também quando o atalho global do controle não usa START.
- O Remapear só aceita, no atalho global do teclado, teclas que o monitor consegue ouvir, e aceita todas as que ele ouve.
- As janelas mostram a versão no canto inferior esquerdo.
- `install.sh` reinstala a mesma versão (antes parecia atualizar e não trocava os arquivos), pergunta antes de
  reinstalar ou de voltar a uma versão anterior e mostra uma saída curta.
- Por dentro: os módulos passaram de `src/gamepad_launcher/` para `src/`.

## 1.0.0-beta.6
Sexta beta da reestruturação para a 1.0 (Marco 4: interface). O formato da configuração não muda.
- **Com "Abrir launcher com qualquer controle" desligado e nenhum controle marcado na lista, conectar um controle não
  abre mais o menu**, seja qual for a marca. Antes, os da 8BitDo ainda abriam. O atalho global continua abrindo com
  qualquer controle.
- Um erro numa folha de estilo não impede mais a janela de configurações de abrir: ela usa uma aparência
  simplificada, e o erro vai para o log.
- Saíram a opção `--debug-scroll` do configurador e o desenho de reserva do controle no Remapear.
- Por dentro: as duas telas foram divididas em módulos menores, a aparência saiu do código para arquivos CSS em
  `resources/themes/`, e os programas passaram a ser `gamepad_launcher/monitor_main.py` e
  `gamepad_launcher/config_main.py`. Os comandos `gamepad-launcher-monitor` e `gamepad-launcher-config` não mudam.

## 1.0.0-beta.5
Quinta beta da reestruturação para a 1.0 (Marco 3: entrada e sistema). O formato da configuração não muda.
- **Conectar um controle só abre o menu quando faz sentido:** nenhum aplicativo do Launcher aberto (nem algo que ele
  abriu, como um jogo do Heroic já fechado) e nenhum outro controle conectado. Um controle escolhido para iniciar um
  aplicativo ainda o inicia com outro controle ligado, se nenhum aplicativo estiver aberto. O atalho global abre sempre.
- Controle sem número de série por Bluetooth: o perfil de botões e o início automático do aplicativo voltam a valer
  quando o menu abre ao conectar ou pelo atalho do controle.
- Pela tecla global e por "Abrir Launcher", o perfil de botões do controle volta a ser usado.
- Com LB, RB, LT, RT, L3 ou R3 remapeados, a legenda do Launcher mostra esses nomes; antes mostrava "TL", "THUMBL"...
- Se o Launcher não abrir a partir do configurador, o configurador volta a capturar o controle. Some também o aviso
  "Não foi possível liberar a captura exclusiva do controle no configurador".
- Texto selecionado e linha de tabela não ficam mais marcados ao sair deles.
- Ícones dos aplicativos são encontrados mais rápido.
- O log não repete mais a posição do analógico parado ou segurado.
- Fora do Cinnamon, a captura do atalho global não aponta mais atalhos que só existem no Cinnamon.
- Por dentro: a leitura do controle e das teclas, a identificação dos controles e a integração com o sistema passam a
  ter um só código, compartilhado pelo monitor, pelo Launcher e pelo configurador.

## 1.0.0-beta.4
Correções pedidas na validação da beta.3.
- **O atalho global agora alterna.** Com uma tela do Launcher aberta sem foco (seletor, configurações ou
  editor de um iniciador), ele a traz de volta ao foco; com ela em foco, fecha. Vale no teclado e no
  controle. Fechar as configurações assim salva; fechar o editor de um iniciador descarta o que não foi salvo.
  Durante a captura de tecla ou botão no Remapear, o atalho é ignorado.
- Nas configurações, START sozinho passa a agir com um pequeno atraso (0,4 s), como já era no Launcher, para
  não agir antes de HOME + SELECT + START se completar.
- **Confirmação só geral.** Saiu "não mostrar confirmação" da tela de cada iniciador; vale a opção das
  configurações, que é a mesma do "Não perguntar novamente".
- Configurar iniciador: o botão do ícone não muda mais de tamanho e nada se move ao mudar o foco. As opções
  mostram qual está selecionada, como na tela de configurações.
- Remapear → "Restaurar padrões" age só na página aberta: controle ou teclado.
- A tecla Nitro volta a ser o atalho global padrão do teclado. Quem tem "nenhuma tecla" gravado continua
  assim até restaurar os padrões do teclado ou escolher outra tecla.

## 1.0.0-beta.3
Terceira beta da reestruturação para a 1.0 (Marco 2: configuração única).
- **Configuração em formato novo (12).** Aplicativos, mapeamentos, atalhos, controles e opções são mantidos.
  Na primeira vez que algo for salvo, o arquivo anterior é copiado para
  `~/.config/controller-launcher/config.json.pre-1.0`. Só abrir o programa não altera o arquivo.
- O monitor e o configurador passam a ler e gravar a configuração pelo mesmo código, com trava entre os
  processos. Com isso:
  - salvar no configurador ou marcar "Não perguntar novamente" no Launcher não desfaz mais o que o outro
    tiver salvo nesse meio-tempo;
  - uma configuração corrompida não é mais substituída sem cópia (fica em `config.json.corrupt`);
  - o atalho global do teclado não para mais quando a configuração não pode ser gravada;
  - um item inválido na lista de aplicativos não impede mais o programa de abrir.
- Se não for possível salvar (disco cheio, permissão), o configurador mostra o motivo, e escolher Sair de
  novo fecha sem salvar.
- **Instalação do zero começa vazia:** nenhum aplicativo, nenhuma tecla global do teclado e log detalhado
  desligado. O Launcher e o configurador avisam que a lista está vazia. Quem já usa não é afetado.
- Remapear → "Restaurar padrões" deixa a tecla global do teclado sem nenhuma, em vez de voltar à NitroSense.
- O desinstalador da instalação manual remove também as subpastas do programa.
- Não são mais convertidas configurações de versões anteriores à 0.10.5; elas são lidas como estão.

## 1.0.0-beta.2
Segunda beta da reestruturação para a 1.0 (Marco 1: distribuição).
- **Desinstalar não apaga mais seus dados.** A configuração, o catálogo de controles e os logs
  (`~/.config/controller-launcher`, `~/.local/state/gamepad-launcher`) ficam no lugar, tanto pelo
  `uninstall.sh` quanto pelo APT ou pela Central de Programas. Para apagá-los, remova as pastas à mão.
  **Atenção:** a 1.0.0-beta.1 e as anteriores ainda apagam ao serem removidas; atualize para esta versão
  antes de desinstalar (o `uninstall.sh` recusa remover uma versão antiga e explica isso).
- Se o Gamepad Launcher continuar em execução durante a remoção do pacote, a remoção agora é interrompida
  de verdade (antes o aviso aparecia, mas o `dpkg` seguia).
- Um desinstalador só, o `uninstall.sh` (pacote ou instalação manual); saem `uninstall-manual.sh` e a
  limpeza de protótipos anteriores ao pacote Debian. Na raiz ficam só `install.sh` e `uninstall.sh`; as
  ferramentas de desenvolvimento foram para `tools/`.
- O pacote passa a exigir `python3-cairo` (sem ele o configurador não abre) e recomenda `xdotool`,
  `wmctrl`, `x11-utils` e `onboard`.
- O log do configurador registra a versão na linha de início.
- Correções do code review da 1.0.0-beta.1:
  - fechar um app de interpretador (ex.: `python3 jogo.py`) não derruba mais outros processos do mesmo
    interpretador, nem o monitor;
  - um controle removido da lista sai também do início automático dos apps;
  - um catálogo de controles ilegível ou com estrutura errada não é mais sobrescrito (vira `.corrupt`);
  - o início automático do app só acontece quando o controle conecta, não ao abrir o Launcher pelo atalho;
  - um controle com permissão atrasada não fica mais "Desconectado" no configurador quando chega outro
    evento de conexão.

## 1.0.0-beta.1
Primeira beta da reestruturação para a 1.0 (Marco 0: rede de segurança). **Nenhuma mudança de uso.**
- Testes passam a rodar pelo pytest, com o ambiente isolado do sistema real; sem servidor X de teste, os testes de interface são marcados como pulados (antes passavam sem rodar). A validação completa caiu de ~10 para ~2,5 minutos.
- Novos testes descrevem como a configuração é lida e gravada hoje, incluindo problemas conhecidos que serão corrigidos nas próximas betas.
- Código sem uso removido. Único efeito visível: no log de depuração, a linha `PAD shortcut-input` registra os botões Start/Select/Home configurados no perfil.
- No pacote Debian a versão é `1.0.0~beta.1`, para o `dpkg` ordená-la antes da `1.0.0`.

## 0.13.2
- **Sem o "pulinho" ao fechar o "Configurar iniciador".** O Launcher reconstruía o seletor inteiro, e os cartões voltavam à altura base antes de subir de novo (o do app em execução caía ~14 px). Agora ele só reconstrói quando o nome, o ícone ou o comando mudam, e mesmo aí os cartões já são desenhados na altura certa.

## 0.13.1
- **"Configurar iniciador": os controles específicos agora são uma tabela**, como "Controles conhecidos" em versão simplificada (Iniciar, Controle, Estado), no lugar do menu. Dá para marcar **mais de um** controle para o mesmo app. Marcar qualquer um desativa "Iniciar quando qualquer controle for conectado". Mostra até 3 linhas (depois rola), alinhada com os campos; setas percorrem as linhas e A/Enter/Espaço marcam.
- Nova chave por app `autostart_devices` (lista); `autostart_device` continua sendo gravada com o primeiro, para versões anteriores, e configurações antigas são lidas sem mudança.

## 0.13.0
- **A configuração só é gravada quando muda.** Antes o configurador regravava o `config.json` a cada leitura, mesmo sem diferença (o que também fazia o monitor recarregar o arquivo).
- **Controles sem número de série:** o marcador `noserial` do udev deixou de ser usado como identificador; esses controles passam a ser distinguidos pela porta USB (ou, sem ela, por fabricante/modelo/nome). Antes todos caíam no mesmo registro.

## 0.12.0
- **Atalho global do controle com combinação livre.** Na linha "Atalho Global" do Remapear, segure de 2 a 4 botões e solte: só essa combinação passa a abrir o Launcher (chave `launcher_pad_combo`). Um botão sozinho continua definindo o HOME do atalho padrão HOME + SELECT + START, e "Restaurar padrões" volta a ele. Com combinação livre, os botões continuam funcionando normalmente dentro do Launcher aberto.
- **Atalhos que o sistema já usa são recusados** na captura do atalho global do teclado (Ctrl+Alt+T, Alt+Tab, Ctrl+Alt+L que trava a tela, Ctrl+C…), com o motivo na tela. Além de uma tabela fixa, são lidas (somente leitura) as teclas configuradas no Cinnamon via `gsettings`, inclusive as personalizadas.
- **Duas teclas comuns** (ex.: F1+F2) agora formam um atalho: segure as duas juntas. Uma tecla sozinha passa a valer ao ser solta ou após 450 ms.
- **D-pad por eixo (hat) é capturável** nas funções de direcional do Remapear; antes a captura ficava esperando para sempre.
- **Reconciliação lenta da lista de controles:** a cada 60 s o configurador confere os controles presentes e só atualiza a tela se a lista divergir (rede de segurança contra eventos udev perdidos).

## 0.11.4
- **"Configurar iniciador": alinhamento e ordem.** O menu do controle específico agora vem **primeiro** na seção "Comportamento deste iniciador" (antes da caixa "Iniciar quando qualquer controle for conectado") e segue o mesmo desenho dos campos de texto: rótulo em cima e menu na largura toda, com as bordas esquerda e direita iguais às dos campos (antes o rótulo ficava ao lado e o menu num degrau, desalinhado). A navegação por controle/teclado segue a nova ordem visual.

## 0.11.3
- **"Configurar iniciador": controle específico num menu.** O botão que alternava os controles virou um menu igual ao da "Opção Inicial" (lista com "Nenhum controle específico" + controles conhecidos, inclusive desconectados), com o rótulo **"Iniciar automaticamente quando conectado"**. A caixa passou a se chamar **"Iniciar quando qualquer controle for conectado"**. Escolher um controle no menu **desmarca e desativa** essa caixa; voltar a "Nenhum" a reativa. O menu aberto navega pelo controle/teclado e o B/Esc fecha primeiro o menu e só depois a janela.
- Pedido feito pelo WhatsApp (primeiro teste do fluxo sob demanda).

## 0.11.2
- **Pulo de rolagem com a roda sobre o cabeçalho das tabelas (Aplicativos e Controles conhecidos):** relato do usuário: só ocorre com a roda do mouse e o ponteiro parado no cabeçalho de uma tabela (com o analógico do controle não acontece). Não consegui reproduzir no Xvfb (valores, geometria e pintura acompanham o scroll), então a correção é estrutural: a roda sobre qualquer parte das tabelas, cabeçalho incluído, **não passa mais pela área rolável aninhada da tabela** — o evento vai direto para a rolagem da página (`scroll-event` repassado, mesmo tratamento e inércia do GTK). Tabela com mais linhas que a área continua rolando por dentro. Não validado no Cinnamon real.
- `--debug-scroll` registra também os eventos repassados das tabelas.

## 0.11.1
- **HOME sozinho abria o Launcher (PCSX2):** o monitor guardava por conta própria quais botões estavam pressionados; START/SELECT soltos enquanto o Launcher segurava o controle (EVIOCGRAB), ou eventos perdidos, nunca chegavam e ficavam "presos", então o HOME seguinte completava a combinação. Agora, a cada botão pressionado, o que o dispositivo diz que **não** está mais pressionado (`active_keys`) é descartado.
- **"Configurar iniciador" ficava atrás do Launcher:** o editor é outro processo e o Launcher fica "sempre acima"; a janela agora também fica acima e é ativada pelo gerenciador de janelas (`present` com o horário do servidor X + `xdotool/wmctrl`).
- **Configurações com o editor do iniciador aberto:** a engrenagem, a tecla S e o botão Select do controle agora **fecham o editor (sem salvar) e abrem as configurações**. Antes o editor segurava o lock do configurador e o novo processo saía sem abrir nada.
- **Launcher preto que só saía com Alt+F4:** log real: o Launcher fechou às 21:39 (abriu as configurações) e às 21:41, quando o editor terminou, o timer de acompanhamento reconstruiu a janela **já fechada**. O timer agora para se o Launcher fechou.
- **Descrição azul sobre o cartão com o ponteiro invisível:** `gtk-enable-tooltips` não bastava; no modo controle os cartões e a engrenagem ficam **sem texto de tooltip** (voltam no modo teclado/mouse).
- **Iniciar app ao conectar um controle específico:** no "Configurar iniciador", ao marcar "Iniciar automaticamente ao conectar um controle" aparece o botão **Controle:** que alterna entre "Qualquer controle" e os controles conhecidos (inclusive desconectados). Campo novo `autostart_device` por app (vazio = qualquer controle; configurações antigas continuam válidas). Um app com controle específico também libera esse controle a abrir o Launcher quando "Abrir launcher com qualquer controle" está desligado.
- **Pulo de rolagem (não reproduzido):** a tabela de controles conhecidos deixou de ser uma área rolável aninhada quando cabe na tela (só rola por dentro acima de ~5 controles). O detector agora também mede a **deriva do conteúdo** (o título "Controles conhecidos" andar além do scroll) e usa limite de salto de 100 px; use `gamepad-launcher-config --debug-scroll` e envie as linhas `SCROLL` se voltar.
- **Fechar um app fecha também o que ele abriu (ex.: PCSX2 aberto pelo Heroic):** o X do Launcher agora fotografa a família do app — descendentes (PPID), processos da mesma sessão (o Launcher inicia cada app numa sessão própria, o que pega até "órfãos" como o `xdg-dbus-proxy` do Flatpak) e do mesmo scope systemd `app-*-PID.scope` —, pede o fim (SIGTERM, filhos primeiro) e, passados 2 s, usa **SIGKILL** em quem sobrou. O Launcher e seus ancestrais nunca entram. Nova opção em Configurações → Comportamento: "Ao fechar um app, fechar também os processos abertos por ele" (ligada por padrão; chave `kill_child_processes`). Evidência: `ps` durante o jogo mostrou `heroic > pcsx2.sh > bwrap > bwrap > pcsx2-qt` na mesma sessão do Heroic; antes só o processo principal do Heroic recebia SIGTERM e o PCSX2 (scope `app-flatpak-net.pcsx2.PCSX2-*.scope`) seguia vivo.
- Testes `tests/test_0111_*`; versão 0.11.1.

## 0.11.0
- **Voltar para a Steam a partir do Heroic:** o log real mostrava `Janela existente ativada: Heroic` (funciona) mas `Solicitada ativação da instância existente: Steam (Big Picture)` (não funciona). A ativação só procurava um **título** contendo o nome configurado; a janela da Steam se chama "Steam", nunca "Steam (Big Picture)", então caía em relançar `steam -bigpicture`, que não traz a janela para a frente. Agora acha a janela também pela **classe** (executável) e pelos **PIDs** do app, descarta janelinhas auxiliares, prefere a visível/maior e a ativa (des-minimizando). Uma segunda ativação 0,35 s depois (processo separado) evita que o gerenciador devolva o foco à janela anterior ao fechar o Launcher.
- **"Fechando app..." no cartão:** ao fechar um app o cartão fica âmbar, mostra "Fechando app..." e pulsa; ao terminar mostra "Encerrado" em verde (apagando suavemente) e volta ao estado normal com o nome do app.
- **Remapear → Controle:** a linha do atalho global agora é "Atalho global (abre o Launcher)" e mostra `HOME + SELECT + START` (com os botões atribuídos no momento; clicar captura o botão HOME). Sumiu o texto "Atalho global: ..." ao lado de "Restaurar padrões" (o botão já mostra o novo valor; o rodapé volta à dica padrão).
- **Opções:** "Aceitar qualquer controle" virou "Abrir launcher com qualquer controle"; o log virou "Ativar logs de depuração".
- **Coluna "Abrir" da tabela de controles:** some enquanto "Abrir launcher com qualquer controle" está ligado (nesse modo ela não filtrava nada); desligando a opção ela volta e só os controles marcados abrem o Launcher. O início automático de um app passa a valer para qualquer controle quando a opção está ligada. A seleção salva é preservada.
- Testes `tests/test_0110_*`; versão 0.11.0 (última do alpha).

## 0.10.21
- **Tecla Nitro (e qualquer outra) no atalho global:** o X11 só enxerga códigos de tecla até 247; a NitroSense chega como `KEY_PRESENTATION` (425) e nunca aparecia na captura (só dava para voltar a ela com "Restaurar padrões"). A captura do atalho global agora lê também o **evdev** (`src/key_capture.py`, sem fazer grab: o sistema continua recebendo as teclas) e aceita qualquer código, sozinho ou em combinação, além do caminho GTK. Teclas que o X11 não nomeia ficam sem nome GDK (o rótulo mostra "TECLA NITRO").
- **Captura simplificada:** todas as telas de captura (botão, tecla e atalho global) mostram só "Aguardando Input...".
- **Clique num botão da grade "Botões e ações"** abre o Remapear **e já a captura daquela ação** (botão do controle ou tecla, conforme o modo em uso). Cancelar a captura deixa o Remapear aberto para salvar/cancelar.
- **Botão "Remapear" de volta** no cabeçalho de "Botões e ações" (abre só o diálogo). Navegação: tabela de controles → Remover → Remapear → grade.
- **B/Esc sai direto:** sumiu a etapa de "desselecionar" no configurador e no Launcher. Em tela secundária (diálogos) o B fecha a janela e volta à anterior; na confirmação do Launcher volta ao seletor; um menu aberto fecha primeiro.
- **Abrir Launcher pelas configurações sem controle conectado** falhava (log real: "Nenhum controle acessível foi encontrado para abrir o Launcher"); agora abre em modo teclado/mouse.
- Testes `tests/test_01021_*`; testes que fixavam o B em duas etapas e a ausência do botão Remapear foram atualizados (requisito mudou). Novo módulo `key_capture.py`.

## 0.10.20
- **Remapear navegável pelo controle:** a navegação do diálogo era uma lista plana (←/→ só funcionavam em Cancelar/Salvar; não dava para trocar Teclado/Controle nem chegar em "Restaurar padrões"). Agora é por linhas (alternador · uma por função · rodapé), sem "dar a volta", com a rolagem da lista acompanhando o foco; A ativa, B cancela. **Causa provável do "não consigo navegar":** nos diálogos o botão focado era idêntico ao não focado (CSS `dialog button:focus` igual ao normal); agora o foco/hover têm borda azul clara em todos os diálogos.
- **Botão "Remapear" removido.** Cada botão da grade "Botões e ações" abre o Remapear já posicionado na função clicada (inclusive o atalho global).
- **Novo ícone do controle** (mesma linguagem do teclado): contorno do corpo e posições vindos do SVG do usuário, com "teclas" para LT/RT/LB/RB, L3/R3, direcional, A/B/X/Y, SELECT/START/HOME. **Azul = botão em uso** (segue o rascunho do Remapear, inclusive gatilhos/para-choques), anel no botão da função em captura; botões mapeados que o desenho não tem viram "chips". Rótulos LB/RB/LT/RT/L3/R3 também na lista.
- **Atalho global com combinação** (ex.: Ctrl+Alt+L): a captura aceita modificadoras + tecla (mostra "CTRL + …" enquanto espera a tecla principal), grava em `launcher_hotkey_combo` e o monitor só abre o Launcher quando a combinação completa é pressionada (Ctrl/Alt/Shift/Super esquerdo ou direito valem o mesmo; a tecla principal sozinha e a Nitro antiga deixam de abrir).
- **Remover controles conhecidos:** botão "Remover" sob a tabela de controles (somente desconectados, com confirmação — Cancelar é o padrão). Apaga do catálogo, de `autolaunch_devices` e o perfil de botões dele, já no disco; ao reconectar volta como controle novo.
- Testes novos `tests/test_01020_*` (inclui o laço real do monitor com teclado falso); testes antigos pinados ao botão Remapear/`issubset`/desenho do SVG foram atualizados (motivos no diário `docs/versoes/0.10.20.md`).

## 0.10.19
- **Atalho global remapeável:** Remapear → Teclado ganhou a linha "Atalho global (abre o Launcher)". A tecla é capturada com o código evdev (o que o monitor em segundo plano realmente escuta) e salva em `launcher_hotkey_code` / `launcher_hotkey_name`. Escolher outra tecla **substitui** a Nitro (antes o monitor sempre aceitava 148/425, então a tecla antiga continuava abrindo o Launcher); conflitos com as teclas do Launcher e teclas modificadoras são recusados com o motivo. A grade mostra a tecla escolhida e clicar no botão abre o Remapear.
- **Grade "Botões e ações":** primeira linha `Voltar | ↑ | Confirmar`, depois `← ↓ →` e `Fechar app | Editar | Configurações`, com o atalho global ocupando a última linha (sem alargar as colunas).
- **Sem tooltips com o ponteiro invisível:** no modo controle o mouse some mas continuava sobre algum widget, e o GTK exibia a descrição (fundo azul). Tooltips agora ficam desligadas no modo controle (e escondidas se já estavam visíveis) e voltam com o mouse/teclado, no Launcher e no configurador.
- **Controle no Remapear:** passa a usar o SVG fornecido (`src/icons/controle_xbox.svg`) sobre um painel; as posições dos botões para o anel de realce são lidas dos `id` do próprio SVG. Há um desenho reserva se o arquivo faltar. A pasta `icons/` entra no pacote `.deb`, na instalação manual e na desinstalação.
- Testes novos `tests/test_01019_*`; pins de testes antigos atualizados à nova grade.

## 0.10.18
- **O Launcher toma o foco ao aparecer e captura teclado e controle.** O pedido de foco usa o horário do servidor X (sem ele o gerenciador de janelas ignora o pedido), é **verificado** e repetido, com ativação externa (`xdotool`/`wmctrl`) como último recurso. Com o foco, o teclado é capturado (grab do `Gdk.Seat`) e o controle segue em captura exclusiva; tudo é liberado ao perder o foco, ao fechar, ao abrir o editor/configurações e no Alt+Tab (para nunca prender o usuário). Continua sem ficar no topo fora de foco.
- **Remapeamento do teclado:** nova chave `keyboard_mapping` no `config.json` (padrão: setas, Enter, Esc, X = fechar, Y = editar, S = configurações). O Launcher executa as teclas **definidas** (inclusive X fecha o app e S abre as configurações) e as legendas do Launcher/configurador mostram essas teclas e os botões do controle definidos na sessão.
- **Remapear:** alternador **Teclado | Controle** (abre no modo em uso); captura de tecla com validação (duplicadas e modificadoras recusadas com o motivo; Esc pode ser atribuído); novo desenho de teclado (corpo arredondado, fileiras de teclas, barra de espaço e cabo) com as teclas mapeadas coloridas e anel no item em captura; desenho do controle refeito em estilo Xbox "flat"; rótulos sem "/ A", "/ B"…
- **Grade "Botões e ações":** 3 colunas fixas com as setas em "T" de teclado; saíram "Parte do atalho (HOME/SUPER)" e "Iniciar app (START)" (continuam em Remapear). Navegação posicional; ↑ na primeira linha da tabela não "dá mais a volta" para Remapear (resto de quando ficava no topo).
- **Margens:** status do rodapé na mesma linha dos botões (24 px até a área rolável); folga inferior na tabela de controles; espaçamento padrão entre descrição e botão; "Opção Inicial" com largura fixa (280 px).
- **Ajuda** reconstruída no tema do aplicativo (contraste medido ≥ 7:1), com teclado e controle.
- Testes: `tests/test_01018_*`; testes antigos atualizados à grade fixa, às legendas por mapeamento e aos novos diálogos. Novo módulo `keyboard_mapping.py`.

## 0.10.17
- **Scroll por foco sem pulo:** o `Gtk.Viewport` tinha *focus adjustment* próprio e rolava instantaneamente até o widget focado (medido: +210 px no mesmo frame), competindo com a animação do configurador. Desligado; a rolagem por foco é suave e chega às pontas (último botão da grade vai até o fim; primeiro bloco volta ao topo). Evidência: `SCROLL anomalia` no log real do usuário (foco em `Button`/`TreeView`).
- **Tamanho estável sem foco:** em `:backdrop` a regra genérica `button:backdrop` vencia `treeview header button`, `button.app-dropdown` e `dialog checkbutton` (cabeçalho das tabelas +2 px, seletor 112×58 → 122×60, caixas 52 → 58). Agora todos os estados têm a mesma geometria (testado).
- **"Opção Inicial"** passa a listar as aplicações ao clicar (o popover abria vazio, 70×46 px).
- **B/Esc em duas etapas** no configurador e no Launcher (1º desseleciona/fecha menu, 2º sai). Na confirmação, B volta ao seletor.
- **B e "Abrir Launcher" do configurador voltaram a funcionar:** o configurador segurava o lock `config-window` e o Launcher filho era recusado (`PROMPT lock denied reason=config-window-open`, visto 12× no log real). O lock é liberado ao iniciar o Launcher e retomado se ele falhar. Também corrigido um `idle_add(cancel)` que repetia para sempre.
- **Tabelas:** colunas não redimensionáveis/reordenáveis, espaçamento entre colunas reduzido (xpad 6), larguras fixas com elipse e sem rolagem lateral; nome de app muito longo não alarga mais a janela (antes 822 → 1697 px).
- **Alinhamento e espaçamento:** seção "Aplicativos" no mesmo padrão das demais; Ajuda alinhada à borda da tabela; escala única (`UI_GAP_XS/S/M/L` = 4/8/12/24, padding de seção 16) para configurações, Remapear, editor de iniciador, captura e ajuda; 24 px entre seções.
- **Remapear:** novo desenho de controle estilo Xbox, com realce azul no botão sendo capturado; lista e botões com o mesmo recuo/espaçamento dos demais diálogos.
- **Grade "Botões e ações":** o foco não se perde mais quando a grade se reorganiza (3↔4 colunas) e ← no atalho global agora navega.
- **Janelas:** ícone de controle (`gamepad-launcher`) e `WM_CLASS` ligado ao `.desktop` (antes: engrenagem genérica); o Launcher não fica mais no topo quando fora de foco e deixou de ser modal.
- `debug_logging` agora é respeitado pelo configurador (`load_config` inexistente mascarava o erro).
- Testes antigos atualizados à especificação atual (`test_01010`–`test_01013`, entre outros); novos testes `tests/test_01017_*`. O teste com gamepad virtual (uinput) agora é opt-in (`GAMEPAD_TEST_UINPUT=1`) porque o monitor real o registrava no catálogo do usuário.

## 0.10.16
- **Controles conhecidos:** todo controle detectado (pelo monitor em segundo plano ou pelo configurador) é registrado em `~/.config/controller-launcher/known_devices.json`, mesmo sem a opção "Abrir" marcada. Ao desconectar, o registro permanece como "Desconectado"; reconexões atualizam o mesmo registro. O `config.json` e o `CONFIG_VERSION` não foram alterados. Limitação: sem serial, o identificador usa `ID_PATH` (depende da porta USB).
- **Detecção imediata de conexão/desconexão** por eventos udev (pyudev) no configurador, com debounce; o botão de atualizar e a varredura de 3 s foram removidos. Sem pyudev há varredura periódica de reserva e aviso no log.
- **Opção Inicial** agora fica na mesma linha de Adicionar opção, Editar e Remover.
- **Legendas seguem o modo de entrada** (teclado/mouse × controle) no Launcher e no configurador: o texto abaixo dos aplicativos mostra só a linha do modo ativo (ex.: A → Enter), o selo "SEL" da engrenagem só aparece com o controle, e as legendas do controle refletem o remapeamento. Tremor do ponteiro e ruído do analógico não trocam de modo. O Launcher repassa o modo ao configurador (`--input-mode`).
- Removido o texto inferior "Nenhum controle encontrado. A configuração continua disponível por teclado/mouse."
- **Rolagem:** o pulo do scroll em "Botões e ações" **não foi reproduzido** em testes sintéticos (roda, rolagem suave, inércia, Muffin). Reduzido o relayout comprovado por movimento do mouse (de 2 relayouts por evento para 0) e adicionada instrumentação: `SCROLL anomalia` no log do configurador (salto, reversão rápida, mudança de altura) e `--debug-scroll` para registrar cada evento de rolagem.
- Corrigidos: a linha "Nenhum controle encontrado" da lista nunca era exibida (`bool(Gtk.ListStore)`); a tabela de controles escondia linhas atrás de uma rolagem interna; o fim do diálogo Remapear usava `Button.set_text` inexistente; movimento deliberado do analógico esquerdo não trocava as legendas para o modo controle.
- Novos testes de regressão (`tests/test_01016_*`), incluindo testes de GUI real (servidor X isolado) e hotplug com gamepad virtual (uinput). Novos módulos: `device_catalog.py`, `device_hotplug.py`, `input_mode.py`.

## 0.10.15
- Substituídos os overlays de borda e a barra de rolagem externa por uma área de rolagem GTK nativa, evitando competição de eventos perto dos títulos das seções e melhorando a continuidade do scroll.
- A troca entre mouse/teclado e controle agora responde somente a ações intencionais do controle (pressionamento, movimento analógico acima da zona morta ou direcional), ignorando ruído analógico e eventos de soltura que causavam alternância/flicker dos controles de janela.
- Os rótulos de teclado são aplicados já na inicialização da seção Botões e ações, sem depender do primeiro movimento do mouse ou tecla pressionada.
- Adicionados testes de regressão para rolagem nativa, detecção de atividade intencional do controle e apresentação inicial dos atalhos de teclado.

## 0.10.14.6
- Aumentado de 18 px para 22 px o espaçamento vertical das células de texto da lista de controles, ampliando a folga visual na primeira linha de controles.
- Reduzido de 18 px para 6 px o espaço após a seção Botões e ações, aproximando sua borda inferior da borda do corpo interno mais claro.

## 0.10.14.5
- Corrigida a geração do ZIP de código-fonte: o empacotador grava explicitamente os atributos Unix (tipo de arquivo e modo 0755) para todos os scripts executáveis e rejeita arquivos executáveis sem modo correto.
- Adicionados testes de regressão que inspecionam os metadados do ZIP, extraem com Info-ZIP e conferem as permissões efetivas dos arquivos.
- O instalador agora invoca o construtor Debian por `/bin/sh`, evitando dependência desnecessária da permissão de execução para a chamada interna; o ZIP continua distribuindo ambos como executáveis.
- Ampliada a validação dos scripts mantenedores Debian e das permissões dos executáveis no pacote.

## 0.10.14.4
- Increased the device table text-cell vertical padding from 16 px to 20 px for a clearer gap between the header and first control.
- Reduced the bottom padding of the light settings-content body from 6 px to 0 px.
- Reduced the Botões e Ações section bottom margin from 18 px to 2 px and removed the scroll viewport's extra 14 px bottom margin.
- Removed the extra 3 px vertical spacing between root content sections.

## 0.10.14.3
- Removed scroll-edge overlay widgets and custom scroll-event interception from the settings viewport; GTK now handles wheel/trackpad scrolling directly to avoid competing scroll updates.
- Disabled kinetic scrolling for predictable native wheel behavior while retaining right-stick scrolling and focus-driven scrolling.
- Reduced the settings content bottom padding from 6 px to 0 px, removed the extra bottom margin, and removed inter-section spacing.
- Increased device-table row vertical padding from 9 px to 16 px to make the gap below the header visibly larger.

## 0.10.14.2
- Fixed Debian package construction by normalizing maintainer-script permissions (`preinst`, `postinst`, `prerm`, `postrm`, `config`) to 0755 in the staging tree before `dpkg-deb --build`.
- Preserved executable permissions for shell scripts in the source ZIP.

## 0.10.14
- Added a cross-process configuration-window lock. Global keyboard and gamepad launch requests are rejected while the settings window is open.
- Added explicit diagnostics when a hotkey is ignored because settings are active.
- Reduced vertical spacing between settings sections and increased the first device-row vertical padding.
- The settings window holds its lock for the full GTK main-loop lifetime and releases it on exit.

## 0.10.13
- Generalized keyboard shortcut discovery through udev keyboard classification; no fixed eventN path.
- Added optional configurable multi-key shortcut via launcher_hotkey_combo and multiple single-key codes via launcher_hotkey_codes.
- Added active-session uaccess rule for keyboard input and udev rule reload during installation.
- Expanded --debug logs for discovery, permission failures, reader lifecycle, pressed keys, combo detection and dispatch.
- Reduced settings body bottom padding from 28 px to 6 px.

## 0.10.12 — 2026-12-16

- Instrumentados os eventos de perda/recuperação de foco do Launcher e do configurador, incluindo duração da captura/liberação exclusiva do controle.
- Instrumentado o fechamento do diálogo e do configurador por etapas: cancelamento de callbacks, liberação do dispositivo, destruição da janela, liberação do lock e callback final, com duração em milissegundos.
- Ampliado o diagnóstico NitroSense: enumeração de capacidades dos dispositivos, eventos EV_MSC/MSC_SCAN, eventos EV_KEY (código, nome e valor), detecção e despacho para a thread GTK.
- Instrumentada a cascata do atalho HOME + START + SELECT para comparar detecção, despacho, oferta e exibição do Launcher.
- Adicionado log próprio do configurador em `~/.local/state/gamepad-launcher/gamepad-launcher-config.log`; o monitor continua em `gamepad-launcher.log`.
- Formato dos logs inclui tempo monotônico relativo (`mono_ms`) para correlacionar duração e ordem dos eventos.
- Ajustada a distância entre o título e a tabela de dispositivos e reduzido o espaço inferior do painel.

## 0.10.11 — 2026-12-16

- Corrigido o destaque azul residual da tabela de aplicativos: o azul fica restrito ao estado em que a tabela está focada; fora de foco, a seleção fica neutra.
- Movida a enumeração de controles conectados para uma thread em segundo plano para evitar bloqueios da interface durante atualizações da lista.
- Aumentada a margem superior e reduzida a margem inferior da seção de dispositivos conectados.
- Adicionado encerramento seguro da atualização assíncrona da lista de controles quando o configurador é fechado.

## 0.10.10 — 2026-12-16

- Reduzido pela metade o padding superior interno acima do título Aplicativos; o botão Ajuda recebeu padding mais compacto.
- Reposicionada a seleção Opção Inicial à direita dos botões de ação, com espaçamento maior entre o rótulo e o seletor; aumentada a distância entre a tabela e o primeiro controle.
- Otimizada a atualização dos indicadores de borda do scroll para alterar opacidade em vez de mostrar/ocultar widgets durante a rolagem; eventos diretos de roda/trackpad cancelam animações de foco pendentes.
- Reforçada a retomada de foco do Launcher após fechar o editor, solicitando ativação e foco à janela além de reapresentá-la.
- Adicionado teste de regressão `test_01010_regressions.py`.

## 0.10.9.3 — 2026-12-16

- Corrigida a navegação para cima a partir do item de atalho global no fim da grade Botões e ações: o foco agora retorna ao vizinho visual da linha anterior, em vez de permanecer preso no próprio botão. A navegação para baixo continua levando aos botões de rodapé.
- Renomeada a descrição do item de atalho interno para **Atalho Global**, distinguindo-o do botão **Abrir Launcher** ao lado de Sair.
- Ajustado o estado visual da última linha selecionada na tabela de Aplicativos: quando a janela perde foco, a seleção usa uma aparência neutra em vez do azul ativo.
- Movidos o título Aplicativos e o botão Ajuda para dentro da área rolável. Ambos acompanham o conteúdo durante a rolagem, em vez de ficarem fixos na janela.
- Adicionados testes de regressão para navegação, rótulo, estado visual da seleção e posicionamento rolável do cabeçalho.

## 0.10.9.2 — 2026-12-16

- Corrigida falha fatal na inicialização do configurador: removida a propriedade CSS `-gtk-icon-size`, não reconhecida pelo parser GTK 3. A declaração impedia `Gtk.CssProvider.load_from_data()` de concluir e encerrava `config_gui.py` antes da criação da janela. O tamanho dos ícones permanece sob controle dos widgets GTK e do tema.
- Adicionado teste de regressão para impedir o retorno de propriedades CSS GTK inválidas no bloco de estilos do configurador.

## 0.10.9 — 2026-12-16

- Reposicionado Ajuda para a linha do título Aplicativos, alinhado à direita; título recebeu margens para não ficar colado à borda superior.
- Reduzida a altura do cabeçalho e padronizados os três controles de janela em dimensões quadradas, com ícones maiores.
- Removido o tratamento de rolagem por saltos fixos; eventos de roda/trackpad passam ao GTK para rolagem contínua e cinética.
- Melhorada a apresentação do popover de Opção Inicial, com dimensões mínimas e exibição explícita das opções.
- Corrigida a perda da seleção da tabela ao focar Editar/Remover; ações agora dão retorno de status.
- Adicionado teste de regressão `test_0109_regressions.py`.

## 0.10.8 — 2026-12-16

- Corrigido o agrupamento dos botões do cabeçalho: Ajuda, minimizar, maximizar e fechar usam larguras naturais compactas, sem células homogêneas que espalhavam os controles.
- Estabilizada a geometria dos botões da seção Botões e ações nos estados normal, hover, foco, pressionado e backdrop, fixando altura, padding e borda.
- Adicionado teste de regressão para os dois problemas visuais.

## 0.10.6 — Captura exclusiva de entrada e correções de navegação

### Corrigido
- O Launcher e o configurador adquirem captura exclusiva do dispositivo evdev enquanto alguma de suas janelas está ativa e liberam a captura quando perdem o foco ou são encerrados. O leitor em segundo plano não despacha eventos enquanto sua janela está inativa. Se a aquisição falhar, o Launcher falha de forma segura e mantém o despacho de gamepad desativado, registrando um aviso.
- Corrigida a associação dos códigos de face button observada no controle utilizado: `307` é X (fechar) e `308` é Y (editar). As ações lógicas continuam associadas às letras X e Y; a correção altera a identificação do evento físico, não o significado das ações.
- Configurações 0.10.4 sem remapeamentos personalizados migram do esquema 10 para o esquema 11. Perfis personalizados por dispositivo são preservados.
- Y abre diretamente o diálogo de edição do iniciador; a janela principal do configurador permanece oculta nesse caminho.
- A navegação em Botões e ações calcula os vizinhos pela linha/coluna visual, corrigindo DOWN que avançava horizontalmente. UP na primeira linha retorna a Remapear; DOWN na última linha alcança os botões de rodapé.
- A seção de configurações mantém a mesma espessura de borda em foco e fora de foco; estados backdrop também reservam dimensões constantes.
- Restaurado o espaçamento de 4 px e a largura reservada de 112 px para os três controles da barra superior.

### Testes e limites
- Acrescentadas nove regressões para captura exclusiva, foco, mapeamento físico X/Y, migração do esquema 10, navegação em grade, edição direta, geometria em foco/inatividade e espaçamento dos controles de janela.
- A captura exclusiva é exercida por `EVIOCGRAB`; em execução real, o kernel precisa aceitar a operação no dispositivo. O teste automatizado usa um dispositivo simulado, não substitui a validação física do controle.
- Testes automatizados e construção de pacote não equivalem a teste visual real de GTK.

### Também nesta versão

- Integrate the global launcher shortcut as a regular Botões e Ações grid entry, with mode-aware labels.
- Move Remapear to the section header’s upper-right corner and route DOWN through the shortcut entry before the footer.
- Anchor the Launcher gear and SEL hint at the upper-right of the header.
- Move the global "Abrir Launcher" shortcut into the Botões e Ações grid.
- Show the controller combination in gamepad mode and "TECLA NITRO" in keyboard/mouse mode without assuming an unverified hardware key code.
- Place Remapear at the upper-right of the Botões e Ações section, aligned with its title.
- Restore the Launcher gear and SEL indicator to the upper-right header position.
- Stabilize grid navigation so the final action leads to Abrir Launcher before the footer controls.

## 0.10.4 — Rolagem pelo analógico direito e atalho NitroSense

### Adicionado
- Atalho global pela tecla NitroSense do notebook Acer, com suporte aos códigos Linux `KEY_PROG1` (148) e `KEY_PRESENTATION` (425), para abrir o Launcher mesmo sem um controle conectado.
- Modo de navegação por teclado quando o Launcher é aberto pelo atalho de teclado e não há gamepad conectado.
- A seção de ações passou a identificar o acionador NitroSense, mantendo `START + SELECT + HOME` como atalho alternativo pelo controle.

### Corrigido e aprimorado
- Analógico direito vertical (`ABS_RY`) passa a controlar a rolagem vertical das configurações; o analógico esquerdo permanece responsável pela navegação de foco.
- Roda do mouse e touchpad aplicam a rolagem sem reiniciar uma animação em cada evento, reduzindo a sensação de arrasto pesado.
- Navegação para baixo a partir da lista de dispositivos passa pelo botão de atualizar e alcança Remapear e Botões e ações.
- Select e o indicador SEL ficam ocultos no diálogo de confirmação; Select só abre as configurações na tela principal do seletor.
- Engrenagem deslocada para a direita e indicador SEL reposicionado para evitar desalinhamento e corte.
- Configuração migrada para o esquema 10, preservando aplicativos e perfis existentes.
- A construção Debian calcula `Installed-Size` e valida que o campo seja positivo.

### Testes e limites
- Incluídos testes para analógico direito, rolagem, Select no diálogo de confirmação, navegação entre seções, acionador NitroSense e metadados do pacote.
- Os códigos NitroSense precisam ser confirmados no hardware Acer específico; os testes automatizados não simulam a tecla física.

## 0.10.3 — Refinamentos de layout, ações e navegação

### Adicionado
- Cartões de Botões e ações organizados dinamicamente em colunas conforme a largura disponível.
- Cartões de ação clicáveis para abrir o remapeador.
- Botão compacto de atualizar controles com ícone de setas curvas.
- Referências de teclado (setas, Enter, Esc, Tab etc.) quando a navegação por teclado/mouse está ativa; referências de gamepad voltam quando o controle é usado.

### Corrigido e aprimorado
- Indicador SEL centralizado horizontalmente em relação à engrenagem, que recebeu maior destaque.
- Ajuda movida para a barra superior; Remapear movido para a seção Botões e ações.
- Aumentado o espaçamento entre seções e reduzida a resistência percebida da rolagem.
- Ajustes no layout para preservar a geometria dos botões e a adaptação à largura da janela.

### Testes e limites
- Testes automatizados de layout responsivo, posição dos elementos, cartões acionáveis e referências de navegação.

## 0.10.2 — Estabilização do configurador e abertura explícita do Launcher

### Corrigido
- Cabeçalho com dimensões reservadas e estáveis quando a janela está ativa ou inativa; botões de minimizar, maximizar/restaurar e fechar mantêm a mesma posição.
- Ordem visual dos controles de janela: minimizar, maximizar/restaurar e fechar.
- Rolagem com animação e indicação visual discreta de conteúdo acima/abaixo; aumentado o padding inferior.
- Foco explícito para permitir entrar na seção Botões e ações com a navegação do controle.
- O botão Abrir Launcher libera o dispositivo de entrada utilizado pelo configurador, solicita a abertura explícita do seletor e aguarda a confirmação de inicialização antes de fechar a janela de configurações.
- A trava de instância única impede que uma segunda janela do Launcher seja criada quando já existe uma instância ativa.

### Testes
- Incluídos testes para foco em Botões e ações, geometria do cabeçalho em estados ativo/inativo, ordem e visibilidade dos botões e abertura/lock de instância única.
- O script de validação constrói um `.deb` temporário e verifica `Installed-Size`; o pacote temporário é removido ao final.

## 0.10.1 — Correção de CSS GTK 3 e mapeamento X/Y

### Corrigido
- Removida a propriedade CSS `text-align`, não suportada pelo GTK 3, que fazia o configurador falhar ao carregar o tema. A mesma falha impedia abrir o editor de iniciadores.
- Corrigido o mapeamento padrão físico: Y (`BTN_NORTH`, código 307) edita o iniciador; X (`BTN_WEST`, código 308) fecha o aplicativo/aciona a função X.
- Perfis que ainda continham exatamente os valores padrão antigos são migrados; remapeamentos personalizados são preservados.
- Texto de ajuda atualizado para `Y: Editar`; referências inferiores deixaram de mencionar o analógico.
- Cabeçalho do diálogo de confirmação e área da engrenagem/SEL ajustados para evitar corte visual.
- `build-deb.sh` passou a calcular `Installed-Size` em KiB e validar a presença de um valor positivo.

### Testes
- Criada/expandida a suíte de regressões para CSS GTK 3, mapeamento, migração e metadados do pacote.

## 0.10.0 — Remapeamento por controle e reorganização do configurador

### Adicionado
- Janela Remapear com identificação do controle, ilustração e lista de funções.
- Captura individual de botão com a mensagem “Aguardando input...”.
- Perfis de remapeamento separados por identidade física do controle; dispositivos sem perfil usam o mapa padrão.
- Ajuda e seção Botões e ações com os botões/funções configurados.
- Tentativa de abrir um teclado virtual do sistema ao focar campos de texto por controle, incluindo Onboard, Florence, Matchbox Keyboard, wvkbd e Squeekboard, mantendo o teclado virtual integrado como alternativa.
- Edição de ícone pelo explorador de arquivos, comando, argumentos e preferências específicas do iniciador, incluindo início automático e desativação individual da confirmação.

### Corrigido e aprimorado
- Botão B na tela principal de configurações salva e retorna ao Launcher; em janelas modais, B fecha somente a janela modal ativa.
- Janela de configurações centralizada e limitada à área útil do monitor.
- Editor de iniciador mantém o Launcher aberto; durante o editor, eventos do controle são drenados sem serem executados duas vezes. Ao fechar, a configuração é recarregada e os cartões são reconstruídos.
- Seletor Opção Inicial com menu escuro e contraste aprimorado.
- Cartão selecionado sobe suavemente e retorna ao normal ao trocar a seleção, sem flutuação contínua.
- Barra de rolagem externa ao corpo rolável; conteúdo e margens reorganizados para telas de diferentes dimensões.
- Configuração migra os dados anteriores e cria perfis de controle sem substituir o mapeamento padrão ou apagar aplicativos e ícones.

### Testes
- Testes de migração, preservação de configurações, perfis por controle, ações de remapeamento, navegação modal e inicialização automática.

## 0.9.5.4 — Preparação de interface (trabalho incorporado à 0.10.0)

Não houve entrega ZIP independente identificada para esta numeração. As mudanças solicitadas durante essa etapa foram incorporadas e consolidadas na 0.10.0:
- Manter o Launcher aberto enquanto o editor do iniciador está aberto.
- Simplificar textos auxiliares e melhorar contraste do formulário.
- Abrir teclado virtual do sistema ao focar campos de texto, sem remover a alternativa integrada.
- Reorganizar o cabeçalho, rolagem e navegação por controle.

## 0.9.5.3 — Editor de iniciadores e ajustes de navegação

### Adicionado
- Edição do iniciador selecionado pelo botão Y: ícone, nome, comando, argumentos e preferências de inicialização automática por controles cadastrados.
- Opção por iniciador para desativar a confirmação antes de iniciar.
- Janela de remapeamento e captura de input, com identificação do dispositivo e indicação de captura.
- Apresentação simplificada das funções e botões na seção Botões e ações.

### Corrigido e aprimorado
- Centralização horizontal do título e do conjunto SIM/NÃO, sem que a engrenagem empurre os demais elementos.
- Engrenagem acionada por Select; Y reservado para editar o iniciador selecionado.
- Animação de seleção integrada à rotina de renderização, evitando conflito com elevação de aplicativos em execução.
- Navegação de foco nas configurações e janelas modais; limpeza do destaque de seleção ao sair de tabelas.
- Formulários com tema escuro e contraste reforçado; menu de Opção Inicial abre abaixo do campo.
- Barra de rolagem posicionada externamente ao corpo de conteúdo.

### Migração
- Esquema de configuração atualizado, preservando iniciadores, ícones e preferências já existentes.

## 0.9.5.2 — Correção de estado de processos e animação

### Corrigido e aprimorado
- Cartão volta ao estado visual normal após o processo associado terminar; processos zumbis não são contados como ativos.
- Monitoramento aguarda o encerramento real antes de retirar o estado de execução.
- Baseline dos aplicativos ativos elevada em 10 px.
- Animação de flutuação ampliada e unificada com a movimentação horizontal da seleção em uma única rotina, evitando tremor causado por duas animações concorrentes.
- Janela principal com altura-alvo de 550 px, limitada à área disponível do monitor.
- Cursor desaparece durante navegação pelo controle e reaparece quando o mouse é movimentado.
- Barra de rolagem mais estreita e posicionada junto à lateral.

## 0.9.5.1 — Correção de numeração e interação com janelas

A primeira entrega desta rodada foi identificada por engano como 0.9.1; a numeração foi corrigida para 0.9.5.1, sem representar uma linha independente 0.9.1.

### Adicionado e corrigido
- Aumentada a altura da janela principal em cerca de 50 px para acomodar a animação dos cartões.
- Ao selecionar um aplicativo já em execução, A tenta ativar sua janela existente em vez de iniciar outra instância.
- Suporte a Alt+F4 para fechar o Launcher.
- Alt+Tab continua disponível ao gerenciador de janelas, apesar do comportamento always-on-top.
- Refinamentos de animação e apresentação dos cartões ativos.

## 0.9.5 — Atalho global, aplicativos em execução e abertura automática

### Adicionado
- Atalho global padrão **Start + Select + Home** para reabrir o Launcher.
- Monitoramento dos processos associados aos iniciadores.
- Aplicativos em execução destacados com fundo vermelho e elevação visual.
- Ação X para fechar o aplicativo selecionado.
- Configuração para escolher quais controles conectados podem disparar a abertura automática do Launcher.
- Regra de transição: conectar um segundo controle selecionado não abre outra instância; a lógica rearma quando todos os controles selecionados são desconectados.
- Opção por iniciador para iniciar automaticamente ao conectar um controle da lista.

### Corrigido e aprimorado
- Analógico gera um passo por inclinação e exige retorno à deadzone antes de gerar outro movimento.
- Engrenagem com ícone próprio e indicação Y reposicionada.
- Preservado o layout horizontal dos cartões.

### Planejado
- O remapeamento detalhado de botões foi documentado como etapa futura e começou a ser implementado nas versões seguintes.

## 0.9.4.3 — Foco visual e semântica de saída

### Corrigido e aprimorado
- Diagonal de acesso à engrenagem reduzida para 45°, mantendo a deadzone.
- Cada checkbox de Comportamento ganhou uma borda individual; a opção em foco recebe destaque.
- **Abrir Launcher** salva, fecha o configurador e abre o fluxo do Launcher.
- **Sair**, B e o fechamento da janela salvam as alterações antes de encerrar o configurador.

## 0.9.4.2 — Limites de seleção e navegação das configurações

### Corrigido e aprimorado
- Seleção SIM/NÃO deixa de ser circular: avançar além de NÃO ou voltar antes de SIM não transporta a seleção para o outro botão.
- Deadzone de 16% e critério angular de 60° para distinguir o movimento horizontal.
- Removidos os textos auxiliares “A Confirmar” e “B Voltar” dos botões SIM/NÃO.
- Corrigida a navegação para baixo depois de Opção Inicial e o retorno à seção Comportamento.
- Adicionado destaque de borda na seção Comportamento durante a navegação.
- Adicionado botão para abrir a pasta de logs (`~/.local/state/gamepad-launcher`).

## 0.9.4 — Flatpak e legibilidade do configurador

### Corrigido
- Comandos compostos como `flatpak run net.pcsx2.PCSX2` passam a ser interpretados como executável e argumentos separados, sem tratar a linha toda como um caminho de arquivo.
- CSS GTK reforçado para cabeçalhos de tabela, botões, controles desativados, caixas de seleção e foco.
- Formulário de configurações reorganizado com controles maiores e melhor contraste.
- Botões SIM/NÃO tiveram texto ampliado e alinhamento vertical ajustado.
- Espaçamento entre cartões e navegação analógica refinados.

## 0.9.3 — Espaçamento, botões e configurador navegável

### Corrigido e aprimorado
- Aumentado o espaçamento entre cartões e refinada a navegação horizontal pelo analógico.
- Ajustado o mapeamento dos botões físicos Y/X a partir do relato de que X abria a configuração; a convenção foi corrigida novamente na 0.10.1 após conferência dos códigos evdev.
- A janela de configurações recebeu tema escuro, controles maiores e sequência explícita de navegação por foco.
- Ajustada a navegação diagonal para a engrenagem.
- Testes adicionados para navegação, mapeamento, layout e estilos.

## 0.9.2 — Revisão geral de navegação e layout

### Corrigido e aprimorado
- Sensibilidade do analógico ajustada para movimentos mais consistentes.
- Navegação diagonal em direção à engrenagem revisada.
- Cartões e área horizontal reorganizados para maior espaçamento e centralização.
- Contraste e cores dos cartões refinados com base nos ícones dos aplicativos.
- Instruções dos botões de confirmação e retorno reorganizadas.
- Primeiros ajustes de animação de troca de aplicativo e transição de tela.

## 0.9.0 — Máquina de estados do analógico e configurações pelo controle

### Adicionado
- Tratamento dos eixos absolutos separado em `src/gamepad_input.py`, com máquina de estados, limiar de ativação, zona neutra e tempo de rearmamento.
- Calibração da origem dos eixos a partir da posição de repouso inicial, com fallback para o ponto médio quando o controle inicia com o stick pressionado.
- Verificação periódica dos eixos para controles que não enviam eventos repetidos depois de cruzar o limiar.
- Engrenagem no cabeçalho do seletor para abrir as configurações, além do atalho direto pelo botão Y.
- Passagem do dispositivo `/dev/input/eventN` para o configurador, permitindo navegar na janela de configurações com o controle conectado.
- Teclado virtual controlável pelo gamepad nos campos de texto.
- Instalação com detecção da distribuição: APT/DPKG quando disponível e instalação manual com manifesto em `/usr/local` como alternativa.

### Corrigido e aprimorado
- O eixo precisa retornar à região neutra antes de aceitar a direção oposta, reduzindo o falso comando causado pelo retorno elástico da mola.
- O retorno à origem precisa permanecer estável por um período configurado (200 ms na implementação documentada) antes de rearmar a direção contrária.
- O configurador encaminha a navegação à thread principal do GTK.
- `uninstall.sh` passa a escolher a rota de remoção compatível com o método de instalação; na rota manual, remove os arquivos listados no manifesto e oferece preservar ou apagar os dados pessoais.

### Testes
- Adicionados testes determinísticos para retorno elástico, cruzamento rápido da origem e simetria dos lados positivo/negativo do analógico.

## 0.8.3 — CSS GTK tolerante a falhas

### Corrigido
- Corrigido o CSS inválido que impedia o GTK 3 de criar a janela depois de detectar o controle: `font-weight: 750` foi substituído por `700`, valor aceito pelo GTK 3.
- O carregamento da folha CSS passou a registrar explicitamente o sucesso no log.
- Se uma folha CSS futura for inválida, o erro completo é registrado e o programa tenta aplicar uma folha de contingência mais simples.
- Se o CSS de contingência também falhar, o programa registra o erro e tenta abrir com o tema GTK padrão, em vez de abandonar a solicitação.
- A versão do pacote Debian e a opção `--version` foram atualizadas para 0.8.3.

### Validação
- `tests-validate.sh` passou a verificar pesos CSS aceitos pelo GTK 3, metadados e conteúdo de um pacote Debian temporário. A renderização real ainda exige teste na sessão gráfica de destino.

## 0.8.2 — Estabilização inicial e diagnóstico

### Corrigido
- Erro de carregamento de CSS GTK (`unknown value for property`) corrigido.
- Serviço systemd de usuário e diagnóstico de inicialização revisados.
- Primeiros ajustes na leitura dos eixos analógicos para evitar que o retorno do analógico fosse interpretado como uma nova direção oposta.

### Testes
- Validação inicial de navegação e direção dos eixos analógicos.

---

## 0.8.1 — Correções adicionais de construção e instalação

### Corrigido
- `build-deb.sh` passou a gerar a listagem de arquivos do pacote uma única vez e consultá-la sem encerrar prematuramente o pipe com `grep -q`, evitando falsos avisos de `dpkg-deb` sobre pipe quebrado.
- `install.sh` ajustou permissões do diretório temporário e do arquivo `.deb` para permitir leitura pelo usuário sandbox `_apt`, evitando a instalação sem sandbox.
- Mantido o modelo de instalação exclusivamente por APT/DPKG, com verificação de propriedade dos arquivos do pacote.

### Contexto operacional
- A remoção pelo Cinnamon/Software Manager passa pelos hooks DPKG do pacote, sem depender de executar o `uninstall.sh` separadamente.
- A política documentada nesta linha do projeto preserva dados pessoais na remoção normal? **Não**: o README 0.8.1 ainda documenta a remoção de configurações e logs pessoais durante `remove`/`purge`, seguindo a decisão introduzida na 0.8.0. Faça backup antes de remover se desejar conservá-los.

## 0.8.0 — Ciclo de vida e propriedade integral pelo DPKG

### Alterado
- Executável, configurador, unidade systemd de usuário, autostart e entrada de menu passaram a ser instalados como arquivos registrados pelo pacote Debian.
- `install.sh` constrói um `.deb` temporário, valida metadados/arquivos obrigatórios e instala com APT; não mantém uma cópia paralela em `~/.local/share`.
- `dpkg-query -S` é usado para confirmar que os executáveis, a unidade systemd, o autostart e a entrada de menu pertencem ao pacote `gamepad-launcher`.
- O `postinst` migra e encerra os protótipos antigos (`controller-launcher` e diretórios antigos em `~/.local/share`) antes de iniciar a versão empacotada.
- O autostart global fornecido pelo pacote inicia o serviço em logins gráficos posteriores, caso não haja uma sessão gráfica acessível durante a instalação.

### Desinstalação e limpeza
- Os hooks `prerm`/`postrm` passaram a interromper e desabilitar serviços, parar unidades geradas por autostart, encerrar processos conhecidos e limpar restos dos protótipos antigos em todas as contas locais relevantes.
- A remoção pelo Cinnamon/Software Manager usa os mesmos hooks DPKG da remoção pelo terminal.
- **Decisão importante desta versão:** a remoção normal/purge também apaga configurações e logs do Gamepad Launcher em `~/.config/controller-launcher` e `~/.local/state/gamepad-launcher`, conforme descrito no README 0.8.0. É necessário fazer backup antes de remover para preservar esses dados.
- `uninstall.sh` passou a usar APT/DPKG quando o pacote está instalado e chama a limpeza legada quando o pacote já foi removido.

## 0.7.0 — Diagnóstico padrão e desinstalação robusta

### Adicionado e alterado
- Logs detalhados passaram a vir ativados por padrão em instalações novas.
- Na migração de configurações antigas (schema 3 ou anterior), o debug é ativado uma vez; depois disso, a opção escolhida pelo usuário no configurador é respeitada, inclusive quando desativada.
- O configurador manteve o controle para ligar/desligar os logs detalhados.
- O arquivo de log rotativo permanece em `~/.local/state/gamepad-launcher/gamepad-launcher.log`.

### Corrigido
- A rotina de remoção passou a parar o serviço antes de remover arquivos, inclusive quando a remoção é iniciada pelo Gerenciador de Aplicativos/Cinnamon via `pkexec`.
- O hook percorre contas locais, tenta parar/desabilitar a unidade `systemd --user`, encerra processos remanescentes e remove overrides e autostarts conhecidos do protótipo 0.2.
- DPKG remove os binários, scripts, unidade, autostart, entrada de menu e ícone pertencentes ao pacote.
- A remoção normal preserva configurações e logs pessoais; o `uninstall.sh` oferece explicitamente a opção de apagá-los (`--purge-user-data`) ou preservá-los (`--keep-user-data`).

## 0.6.0 — Janela sem decoração e maior compatibilidade com direcionais

### Corrigido e aprimorado
- Removida a decoração padrão da janela GTK, eliminando a barra de título branca do gerenciador de janelas.
- Estilo de seleção refinado: somente a opção ativa recebe cor sólida (verde para Sim/aplicativo selecionado e vermelho para Não); a alternativa permanece cinza mesmo sem foco.
- Na confirmação, o analógico esquerdo alterna entre Sim e Não na horizontal; cima/baixo também permite escolher as duas opções.
- Na lista de aplicativos, os eixos horizontal e vertical do analógico navegam entre opções.
- O direcional passou a reconhecer tanto os eventos de botão (`BTN_DPAD`) quanto os eventos de chapéu (`ABS_HAT`).
- Zona morta e histerese continuam reduzindo drift, com repetição enquanto o analógico é mantido inclinado.
- Mantidos os logs de eventos `EV_KEY`/`EV_ABS`, normalização e transições do analógico, seleção e execução.

## 0.5.0 — Diagnóstico detalhado e navegação analógica inicial

### Adicionado
- Opção **Ativar logs detalhados de depuração (eventos do controle)** no configurador; salvar tenta reiniciar o serviço para aplicar a preferência.
- Opções `--debug` e `--log-file` em `gamepad-launcher-monitor`.
- Log rotativo em `~/.local/state/gamepad-launcher/gamepad-launcher.log`, além de saída para terminal/journal.
- Registro de eventos `EV_KEY`/`EV_ABS`, valor bruto e normalizado dos eixos, transições, seleção e execução de aplicativos.

### Corrigido e aprimorado
- Estilo dos botões de confirmação: apenas a opção selecionada recebe cor; a opção não selecionada permanece cinza inclusive em `hover`, `active`, `focus` e `backdrop` do tema GTK.
- Na confirmação, o analógico esquerdo alterna horizontalmente entre **Sim** (esquerda) e **Não** (direita); cima/baixo também seleciona Sim/Não.
- O eixo vertical do analógico navega pela lista de aplicativos.
- A navegação analógica usa repetição ao manter o stick inclinado, zona morta e histerese para reduzir drift.

### Instalação e diagnóstico
- O `install.sh` constrói um `.deb` temporário com `build-deb.sh` e instala usando APT, resolvendo as dependências declaradas no pacote.
- Adicionados exemplos de diagnóstico via configurador, `gamepad-launcher-monitor --debug`, `tail -f` no arquivo de log e `journalctl --user`.

## Convenções e observações (do histórico até a 0.10.6)

Este documento reúne o histórico conhecido do projeto, reconstruído a partir das solicitações, correções, entregas e testes registrados durante o desenvolvimento. As versões abaixo são as versões de entrega identificadas neste histórico. Não são inventadas versões intermediárias que não chegaram a ser entregues.

- **Código-fonte:** as entregas compartilhadas neste projeto foram distribuídas em ZIP. O instalador pode construir um pacote Debian temporário e instalá-lo por APT/DPKG; isso não significa que o ZIP contenha um `.deb`.
- **Testes:** “testes automatizados” significa testes de código, scripts, migração ou construção do pacote. Não equivale a um teste visual de GTK nem a um teste físico em todos os modelos de controle.
- **Hardware:** o mapeamento evdev indicado é o padrão observado no 8BitDo Ultimate Wireless / Pro 2 Wired Controller usado durante o desenvolvimento. Outros controles podem exigir remapeamento.
- **Histórico:** alguns ajustes foram refinados em versões posteriores. Quando uma correção anterior foi substituída ou complementada, isso é indicado na versão posterior.

## Itens conhecidos e limites de validação

- A interface deve ser validada em sessão gráfica GTK 3 real; testes automatizados não verificam integralmente aparência, foco, animações ou comportamento de cada tema GTK.
- O comportamento físico de botões, analógicos e tecla NitroSense depende do dispositivo e do mapeamento evdev/hwdb do sistema.
- A ativação de uma janela de aplicativo já aberto depende das informações de janela disponíveis no ambiente gráfico e das ferramentas auxiliares instaladas.
- A invocação de teclado virtual depende de um teclado virtual compatível instalado; o teclado integrado permanece como alternativa.
- O tamanho final do ZIP pode variar conforme a inclusão de documentação e testes. Arquivos `__pycache__` e `.pyc` não fazem parte da distribuição de código-fonte.
