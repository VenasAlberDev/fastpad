# Referência

[English](referencia.en.md)

O que cada tela, opção e botão faz; onde fica gravado; os arquivos e a linha de comando. Para fazer uma tarefa passo a passo,
veja o [guia de uso](guia-de-uso.md). Os nomes das telas estão como aparecem em português; o programa segue o idioma do
sistema ou o escolhido em Comportamento.

## Modos de entrada

O programa acompanha o que foi usado por último: **controle** ou **teclado e mouse**. As legendas no rodapé das telas e os
nomes nos botões mudam junto. Com o controle em uso, o ponteiro do mouse some e não acende nenhum item; mexer o mouse o traz
de volta.

## Launcher

A tela que aparece ao conectar um controle ou ao apertar o atalho global. No alto, a barra com as três abas: [Janelas](#janelas), **Menu rápido**
(os seus aplicativos, como cartões; é nele que o Launcher abre) e [Todos os aplicativos](#todos-os-aplicativos). À direita dela ficam o botão do
Bluetooth e a engrenagem; à esquerda, o do [modo mouse](#modo-mouse). O símbolo do Bluetooth e o do modo mouse ficam azuis com a
função ligada e cinza desbotado com ela desligada.

| Ação | Controle (padrão) | Teclado (padrão) | Efeito |
|---|---|---|---|
| Escolher | direcional ou analógico, esquerda e direita | ← → (Tab também anda para a direita) | anda entre os aplicativos |
| Trocar de aba | LB e RB | Page Up e Page Down | passa para a anterior ou a próxima e para nas pontas; cada aba lembra onde você estava |
| Trocar de categoria | LT e RT (L2 e R2) | Home e End | com alguma categoria criada (ver abaixo): passa para a anterior ou a próxima e para nas pontas, esteja a seleção onde estiver |
| Ir aos botões do canto | para cima, a partir do alto da aba | ↑ | seleciona o Bluetooth; a direita leva à engrenagem e a esquerda ao modo mouse (se não estiver desativado); para baixo volta |
| Confirmar | A | Enter (ou Espaço) | abre o aplicativo escolhido; se ele já está aberto, traz para a frente. Na engrenagem, abre as configurações; no Bluetooth, a janela [Bluetooth](#bluetooth), sem fechar o Launcher; no modo mouse, liga (e fecha o Launcher) ou desliga |
| Iniciar | START | — | o mesmo que Confirmar |
| Voltar | B | Esc | no menu rápido, fecha o Launcher; nas outras abas, volta ao menu rápido; na confirmação, volta à lista |
| Fechar aplicativo | X | X | fecha o aplicativo escolhido, se estiver aberto (ver "Ao fechar um app…") |
| Editar iniciador | Y | Y | abre "Configurar iniciador" para o aplicativo escolhido, sem fechar o Launcher |
| Configurações | SELECT | S | em qualquer aba, fecha o Launcher e abre as configurações |
| Atalho global | HOME + SELECT + START | tecla Nitro | com o Launcher em foco, fecha; fora de foco, volta ao foco; com "Configurar iniciador" aberto pelo Y, fecha só ele (sem salvar) e volta ao Launcher |

- Alt+F4 fecha o Launcher. Alt+Tab solta a captura do teclado: o primeiro Alt+Tab só a solta, o seguinte chega ao gerenciador
  de janelas.
- Cartões: um aplicativo aberto aparece marcado; ao fechar, o cartão mostra "Fechando app..." e depois "Encerrado".
- **Barra de abas e fileira de categorias:** a seleção não entra nelas; o clique no ícone também troca. Se LB, RB, LT ou RT faz parte
  de um atalho, a troca só acontece ao soltá-lo sem ter apertado outro botão; se tem outra função no Remapear, vale essa função.
- **Categorias:** com alguma criada em [Categorias do menu rápido](#categorias-do-menu-rápido), uma fileira de ícones aparece acima
  dos cartões. A primeira é sempre "Todos", com todos os aplicativos. "Launchers", que vem das versões anteriores, também tem os
  que não estão em outra categoria. O Launcher abre em "Launchers"; se ela não existe ou a Opção Inicial está em outra, em "Todos". Cada categoria
  lembra o cartão escolhido enquanto o Launcher está aberto. As ocultas nas configurações não aparecem. Atalhos próprios e
  início automático valem em qualquer categoria e aba.
- Sem nenhum aplicativo configurado, o Launcher avisa; a engrenagem ou SELECT abrem as configurações, e em Todos os aplicativos
  o Y acrescenta o primeiro.

**Confirmação** (só com "Mostrar confirmação antes de iniciar o aplicativo" ligada): "Abrir *nome*?" com SIM e NÃO.
Esquerda e direita alternam; Confirmar escolhe; X marca "Não perguntar novamente", que desliga a opção geral
(`confirm_before_launch`); Voltar volta à lista.

### Todos os aplicativos

Mostra os programas instalados, nas categorias do menu do Mint: em cima, as categorias em linha; embaixo, os programas da
escolhida, em ordem alfabética. A primeira, "Todos os aplicativos", tem todos; os que não estão em nenhuma categoria (atalhos
do Wine, por exemplo) ficam em "Outros". Fora do Cinnamon, as categorias saem do que cada programa declara.

| Ação | Controle (padrão) | Teclado (padrão) | Efeito |
|---|---|---|---|
| Trocar a categoria | esquerda e direita, ou LT e RT | ← →, ou Home e End | mostra os programas da categoria; cada uma lembra o programa em que estava |
| Escolher | cima e baixo; o direcional ou o analógico segurado repete | ↑ ↓ | anda entre os programas; segurar para no primeiro, e um novo toque para cima vai aos botões do canto |
| Abrir | A ou START | Enter (ou Espaço) | abre o programa, com a confirmação se ela estiver ligada; se já está aberto, traz para a frente |
| Pôr no menu rápido | Y | Y | acrescenta o programa ao fim da lista de aplicativos (`applications`) e o marca com "No menu rápido". Com mais de uma categoria à vista, além de "Todos", pergunta antes em qual; com uma só, põe nela |
| Tirar do menu rápido | Y duas vezes | Y duas vezes | num programa já marcado: o primeiro Y pergunta no rodapé e o segundo retira o cartão, com o nome, o ícone e os argumentos que ele tiver. Trocar de programa ou esperar 5 segundos desiste |
| Voltar | B | Esc | volta ao menu rápido |

- "No menu rápido" marca o programa que tem um cartão com o mesmo comando ou, com outros argumentos, com nome parecido
  ("Steam Big Picture" é o Steam). Um cartão de outra coisa aberta por ele, como um site no Firefox, não conta.
- Os programas instalados são lidos uma vez, na primeira visita à aba.
- Com o mouse, clicar numa categoria a escolhe, clicar num programa o abre, e a roda anda na lista.
- Mudar o nome ou os argumentos: nas [configurações](#aplicativos) ou com Y no cartão.

### Janelas

As janelas que aparecem na barra de tarefas, de todas as áreas de trabalho, menos as do FastPad; ao entrar na aba, da usada há
menos tempo para a mais antiga, com as minimizadas no fim. A lista acompanha as que abrem e fecham.

| Ação | Controle (padrão) | Teclado (padrão) | Efeito |
|---|---|---|---|
| Escolher | cima e baixo | ↑ ↓ | anda pela lista; acima da primeira, os botões do canto |
| Ir para ela | A ou START | Enter | fecha o Launcher e vai para a janela, mesmo minimizada ou em outra área de trabalho. O modo mouse continua como estava |
| Fechar | X | X | o mesmo que o X da barra de título, sem confirmação. Se ela não fechar em 3 segundos, a linha avisa: o programa pode estar perguntando algo |
| Posição e tamanho | Y | Y | abre as ações da janela |
| Voltar | B | Esc | volta ao menu rápido; das ações, volta à lista |

**Ações**, dentro da própria aba (LB e RB não trocam de aba nelas) e só as que a janela aceita: maximizar ou restaurar, tela cheia, minimizar, "Mover e redimensionar" e nove posições
prontas (metades, cantos e centro), no monitor em que ela está. Feita a ação, a lista volta, com o Launcher ainda aberto. A
janela minimizada em outra área de trabalho não tem ações: é preciso ir até ela.

**Mover e redimensionar** (só na área de trabalho atual): o Launcher vira uma faixa embaixo. O analógico esquerdo ou o direcional
move, o direito redimensiona; no teclado, as setas movem e Shift + setas redimensionam. Confirmar mantém; Voltar desfaz.

## Configurações

Abertas pela engrenagem do Launcher, pelo SELECT (ou S) ou pelo menu do sistema ("FastPad - Configurações", programa
`fastpad-config`). Pelo controle, o direcional move o foco pela disposição dos itens; A, START ou Y ativam o item;
B ou X voltam. Pelo teclado: setas movem; Tab vai para a direita e, no fim da linha, desce (Shift+Tab faz o inverso);
Enter ou Espaço ativam, Esc volta. **Essas teclas são fixas:** o mapa de teclas do Remapear vale para o Launcher.

**Nas tabelas** (Aplicativos e Controles conhecidos), cima/baixo andam pelas linhas e só saem da tabela nas pontas;
esquerda/direita levam aos botões da tabela sem mudar a linha escolhida (em Aplicativos, a Editar), e voltar deles cai na
mesma linha. Com o foco numa linha, X (ou Delete) remove, com confirmação, e a linha seguinte fica escolhida; em
Aplicativos, Y edita. Os botões seguem o Remapear. Logo abaixo da tabela em foco, uma legenda mostra os atalhos que valem
para a linha (um controle conectado não oferece Remover). Na tabela, X nunca volta ao Launcher; fora das tabelas, continua voltando.

Em **Categorias do menu rápido**, os botões ficam nas próprias linhas: as quatro direções andam entre eles e A aciona o que tem o foco.
X e Y valem de qualquer botão da linha, e a legenda diz também o que A faz.

Voltar na janela principal grava e abre o Launcher. Embaixo:

| Botão | Efeito |
|---|---|
| Sair | grava e fecha. Se a gravação falhar, avisa; Sair de novo fecha sem gravar |
| Abrir Launcher | grava, fecha as configurações e abre o Launcher |

### Aplicativos

Tabela com Nome, Executável e Argumentos de cada aplicativo do Launcher, na ordem dos cartões. "Ajuda" (no canto) mostra os
botões e teclas de cada função.

| Item | Efeito | No `config.json` |
|---|---|---|
| Adicionar opção | abre "Configurar iniciador" para um aplicativo novo | `applications` |
| Editar | abre "Configurar iniciador" do aplicativo selecionado | |
| Remover | tira o aplicativo da lista (gravado ao sair ou abrir o Launcher) | |
| Opção Inicial | o aplicativo selecionado quando o Launcher abre | `default_application` (nome do aplicativo; padrão: o primeiro) |

### Categorias do menu rápido

Tabela com as categorias, na ordem da fileira do Launcher, e quantos aplicativos cada uma tem. Mostra até cinco linhas e, com mais, rola;
sem nenhuma criada, só aparece o **+**. "Todos" é fixa: só tem o olho. Cada aplicativo fica em "Todos" e na que você
escolher; sem categoria, também em "Launchers", se você não a apagou.

| Botão | Efeito | No `config.json` |
|---|---|---|
| Olho | aberto, a categoria aparece no Launcher; fechado, a linha fica desbotada e a categoria sai da fileira, mas os aplicativos dela continuam em "Todos". Com uma só visível, a fileira não aparece; com todas ocultas, o menu rápido mostra todos os aplicativos. "Todos" continua à vista, mesmo oculta, se algum aplicativo sem categoria não estiver em nenhuma outra ("Launchers" apagada) | `hidden_categories` |
| Folha com lápis (Editar) | abre "Configurar categoria": o nome e o ícone (o primeiro da grade é a inicial do nome) | `launcher_tabs` |
| Setas | mudam a ordem; na ponta, a que não serve fica apagada | |
| − (Remover) | pergunta antes; os aplicativos dela ficam sem categoria | |
| + (Adicionar categoria) | abre "Configurar categoria" para uma nova; fica sempre à vista, no pé da tabela | |

### Comportamento

| Opção | Efeito | Chave | Padrão |
|---|---|---|---|
| Idioma (primeira linha) | Sistema, Português ou English. Escolher outro grava as configurações e reabre a janela no novo idioma, de volta a este campo; o serviço passa ao novo idioma sozinho, assim que o Launcher não estiver aberto. Os aplicativos abertos pelo Launcher, a instalação e os atalhos do menu seguem o idioma do sistema | `language` (`system`, `pt_BR`, `en`) | Sistema |
| Abrir launcher com qualquer controle | ligado: qualquer controle abre o Launcher ao conectar; desligado: só os marcados na coluna "Abrir" de Controles conhecidos | `any_controller` | ligado |
| Mostrar confirmação antes de iniciar o aplicativo | pergunta SIM/NÃO antes de abrir | `confirm_before_launch` | ligado |
| Ao fechar um app, fechar também os processos abertos por ele | fechar manda `SIGTERM` ao aplicativo e a tudo o que ele abriu (um jogo aberto pelo Heroic, por exemplo); o que não sair em 2 s leva `SIGKILL`. Desligado, fecha só o aplicativo | `kill_child_processes` | ligado |
| Ativar logs de depuração | registra eventos detalhados nos logs | `debug_logging` | desligado |
| Abrir pasta de logs (última linha) | abre `~/.local/state/fastpad/` no gerenciador de arquivos | — | — |

### Sons

Vale na hora, sem reiniciar nada. Se a `libcanberra` faltar ou não houver saída de áudio, o programa funciona mudo.

| Opção | Efeito | Chave | Padrão |
|---|---|---|---|
| Tocar sons | sons curtos ao andar pelas opções, rolar a página das Configurações (com o analógico, a roda ou o touchpad), confirmar, voltar, abrir e fechar janelas e aplicativos, no Launcher e nas Configurações, e ao ligar e desligar o modo mouse | `sounds_enabled` | ligado |
| Volume | de 10% a 100%, só dos sons do FastPad | `sounds_volume` | 85% |

### Controles conhecidos

Todo controle já detectado fica na lista, conectado ou não. Colunas: Controle, Estado (Conectado/Desconectado),
Identificador e, com "Abrir launcher com qualquer controle" desligado, **Abrir** (marca os que abrem o Launcher ao conectar;
gravados em `autolaunch_devices`). A lista se atualiza sozinha ao conectar e desconectar.

- **Remover:** só controles desconectados, com confirmação. O controle é esquecido junto com o mapeamento de botões salvo para
  ele; se for conectado de novo, volta à lista.
- **Bluetooth…:** abre a janela **Bluetooth** (abaixo) para ligar o adaptador, buscar, parear, conectar, desconectar e
  esquecer controles, fones e outros periféricos sem usar o mouse.

### Seção Modo mouse

- **Ligar e desligar:** a combinação de botões, HOME + Y por padrão. Clique nela, segure os botões novos e solte: de dois a
  quatro, com o HOME entre eles, sem se confundir com o atalho global nem com o de um aplicativo.
- **Velocidade do ponteiro** e **Velocidade da rolagem:** de 25% a 300% da normal, num controle
  deslizante; o traço marca os 100%. Com o foco nele, esquerda e direita mudam de 25 em 25; com o mouse, arraste a bolinha.
- **Funções dos botões:** o que cada botão faz com o modo ligado (ver [Modo mouse](#modo-mouse)).

### Botões e ações

A grade mostra o botão (ou a tecla, no modo teclado) de cada função: Cima, Baixo, Esquerda, Direita, Voltar, Confirmar,
Fechar app, Editar, Configurações e o Atalho Global. Clicar num deles, ou em **Remapear** (no canto), abre o Remapear.

## Configurar iniciador

Editor de um aplicativo, aberto por Adicionar opção, Editar ou pelo Y no Launcher.

| Campo | Efeito | Chave em `applications[]` |
|---|---|---|
| Ícone (à esquerda do nome) | abre "Selecionar ícone": "Ícone automático" (o do programa), "Programas instalados" ou "Procurar arquivo..." | `icon` (vazio = automático) |
| Nome exibido | o nome no cartão | `name` |
| Categoria (só com alguma criada) | a categoria em que o cartão aparece, além de "Todos" | `tab` (identificador da categoria; vazio = sem categoria: "Launchers", se existir) |
| Executável ou comando | o que é executado; pode ter várias palavras (`flatpak run org.exemplo.App`). Rodado sem shell | `command` (obrigatório) |
| Argumentos (opcional) | acrescentados ao comando | `arguments` |
| Atalho no teclado / no controle | atalho próprio do aplicativo (ver abaixo). O campo mostra o do modo em uso; "Remover" apaga só o que está na tela | `shortcut_keys` (códigos de tecla), `shortcut_buttons` (códigos de botão) |
| Iniciar quando qualquer controle for conectado | ao conectar um controle, o Launcher abre já iniciando este aplicativo | `autostart_on_connect`, com `autostart_devices` vazio |
| Iniciar automaticamente quando conectado (tabela) | o mesmo, só para os controles marcados | `autostart_on_connect` e `autostart_devices` (identificadores) |

Cancelar descarta; Salvar grava. Voltar (B, X ou Esc) com mudanças por salvar pergunta antes: Continuar editando, Descartar
ou Salvar; vale também no Remapear e nas janelas do modo mouse. O primeiro aplicativo da lista com início automático para aquele controle é o que abre.

**Atalho próprio de um aplicativo:** abre o aplicativo (ou traz a janela dele para a frente) de qualquer lugar, sem passar
pelo Launcher e sem confirmação. No teclado, uma combinação com ao menos uma tecla que não seja Ctrl, Alt, Shift ou Super (uma
tecla de digitar exige Ctrl, Alt ou Super junto); no controle, de 2 a 4 botões apertados juntos. Atalho igual ao global ou ao
de outro aplicativo é recusado; igual a um atalho do sistema (Cinnamon ou atalhos comuns como Ctrl+C), só avisa. Não funciona
com as configurações abertas.

**Teclado virtual:** num campo de texto, Confirmar pelo controle abre o teclado do programa (X apaga, Y põe espaço, LB e RB
movem o cursor, START conclui, B cancela e devolve o texto de antes; tem Acentos, Símbolos e Maiúsculas). Com o mouse, abre o
teclado do sistema, se houver um (Onboard).

## Remapear

Duas páginas, **Controle** e **Teclado**, com o desenho de um e de outro. Escolha uma função e aperte o botão ou a tecla
desejada.

- **Controle:** Confirmar, Voltar, Fechar aplicativo, Editar iniciador, Configurações, Iniciar, Atalho global (abre o
  Launcher) e as quatro direções do direcional. Cada função precisa de um botão diferente. O direcional só serve às funções
  de direcional. A captura aceita só o controle que está sendo remapeado.
- **Atalho global do controle:** HOME + SELECT + START com os botões atribuídos, ou uma combinação livre de 2 a 4 botões.
- **Teclado:** as mesmas funções do Launcher (Cima, Baixo, Esquerda, Direita, Confirmar, Voltar, Fechar aplicativo, Editar
  iniciador, Configurações) e o atalho global: uma tecla ou uma combinação de até 4 teclas. Modificadoras sozinhas não valem.
- **Restaurar padrões** restaura só a página aberta. Nada vale até Salvar.
- O mapeamento do controle é gravado **para o controle em uso** (`button_mappings[identificador]`); sem controle ativo, vai
  para o padrão de todos (`button_mapping`).

## Bluetooth

Janela aberta pelo botão do Bluetooth no Launcher, por **Bluetooth…** (em Controles conhecidos) ou direto por `fastpad-config --bluetooth`. Gerencia o
adaptador BlueZ pelo D-Bus e desbloqueia *soft-block* em `/dev/rfkill` ao ligar.

- **Barra superior:** **Bluetooth ligado** (liga ou desliga o adaptador), **Buscar** / **Parar busca** (a busca encerra
  sozinha após 30 s e pausa antes de parear ou conectar) e **Mostrar** (*Controles e áudio* [padrão; inclui todo
  dispositivo já pareado], *Só controles*, *Só áudio*, *Todos com nome* e *Todos*).
- **Tabela:** colunas **Dispositivo**, **Tipo** (*Controle*, *Áudio*, *Teclado*, *Mouse*, *Outro*), **Bateria** (`85%`,
  `85% ⚡` carregando, ou `—` quando o aparelho não informa carga) e **Estado** (*Conectado*, *Pareado*, *Disponível*,
  *Pareando…*, *Conectando…*, *Desconectando…*, *Esquecendo…*). A bateria junta `/sys/class/power_supply/` e
  `org.bluez.Battery1`.
- **Ações na linha:** Confirmar (A ou Enter) numa linha *Disponível* pareia, marca como confiável e conecta; numa linha
  *Pareado*, conecta; numa linha *Conectado*, **não desconecta** (evita derrubar o próprio controle por esbarrão). Os
  botões abaixo da tabela são **Conectar / Parear**, **Desconectar** e **Esquecer** (também por X ou Delete com foco na
  tabela, só em aparelhos pareados desconectados, com confirmação).
- **Reconexão automática:** vale para o dispositivo pareado selecionado na tabela. Ligada (o padrão ao parear por esta
  janela), ele reconecta sozinho quando é ligado; desligada, o BlueZ não aceita a conexão sem autorização. É o `Trusted`
  do BlueZ, que o guarda: nada vai para o `config.json`.
- **Esquecer × Remover:** **Esquecer** na janela Bluetooth remove o pareamento do adaptador BlueZ, mas mantém o registro,
  o mapeamento de botões e o início automático do controle em Controles conhecidos.
- **Pedidos de pareamento:** exibe o código na tela para digitar num teclado físico (fecha sozinho ao concluir), pede
  confirmação Sim/Não do código ou solicita PIN/senha de 6 dígitos (com o teclado virtual pelo controle).
- **Contorno do problema de reconexão (PSM 17, issue BlueZ #2380):** chave deslizante desligada por padrão. Quando ligada (pede
  autenticação de administrador uma única vez pelo Polkit/`pkexec`), instala o serviço `fastpad-bt-ssp.service`
  (`After=bluetooth.service`), que mantém o SSP desligado fora de busca para que controles afetados pela falha
  `L2CAP PSM 17` do BlueZ reconectem pelo botão PS/Home, religando o SSP automaticamente durante **Buscar** para não
  atrapalhar novos pareamentos. Desligar a chave remove o serviço e restaura o SSP padrão.
- **Troca em andamento:** a chave **Bluetooth ligado** e a do contorno ficam apagadas, paradas no estado atual, e não aceitam
  outra troca até a atual terminar.

## Modo mouse

O controle funciona como mouse, em qualquer programa. Liga e desliga por HOME + Y ou pelo botão com um mouse no
Launcher, que fica desativado sem controle ou sem o serviço em execução. Um aviso curto aparece na tela.

- **Analógico esquerdo** move o ponteiro; **analógico direito** rola a página.
- **Funções iniciais:** RT, clique esquerdo; LT, clique direito; ← e →, voltar e avançar; L3, minimizar a janela; R3, fechar a
  janela (Alt+F4); RB e LB, próxima janela e janela anterior; SELECT, copiar (Ctrl+C); START, colar (Ctrl+V); X, apagar
  (Backspace); B, desfazer (Ctrl+Z); Y, Enter; HOME, clique do meio. Os outros botões começam sem função.
- **Trocar de janela** é o Alt+Tab do sistema: a lista fica aberta enquanto o botão estiver apertado e mais 0,6 s, para
  outro aperto de RB ou LB seguir nela; depois, a janela escolhida vem para a frente.
- **Funções possíveis**, em **Funções dos botões**, separadas por tipo:
  - **Mouse, janela ou mídia:** um botão do mouse (fica apertado enquanto o do controle estiver, para arrastar), minimizar,
    maximizar ou restaurar e fechar a janela em foco, próxima janela e janela anterior, tocar ou pausar, próxima faixa, faixa
    anterior, ligar ou desligar o som, aumentar e diminuir o volume.
  - **Teclas:** Enter, Backspace, Delete, Esc, Tab, Espaço, copiar, colar, recortar, selecionar tudo e desfazer, numa lista; em
    **Outra combinação**, até quatro teclas, apertadas num teclado.
  - **Script ou comando:** **Escolher arquivo...** abre as pastas, também pelo controle; se o arquivo não puder ser executado, o
    FastPad pergunta antes de permitir. O campo abaixo aceita ainda um comando digitado. Roda sem terminal nem shell (um script sem
    a linha `#!`, pelo `/bin/sh`), na pasta pessoal, com as permissões do usuário.

  As escolhas valem para o controle em uso; sem controle, para todos os que não têm as suas.
- **Funções por programa**, na tabela embaixo de **Funções dos botões**, com o programa, o título e as funções de cada entrada;
  confirmar numa linha a abre, para mudar ou remover. Os botões que ela não muda ficam com a função normal. O programa é escolhido
  entre as janelas abertas. Com um trecho do título preenchido, a entrada só vale nas janelas que o tenham (maiúsculas não
  importam) e vence a que é só do programa: é como se reconhece um site, desde que ele ponha o nome no título. Vale para todos os
  controles.
- **Combinação de botões**, só nas entradas por programa: **Adicionar combinação de botões** a captura no controle, de dois a
  quatro, sem o HOME. Segure os primeiros e aperte o último. Naquele programa, os que se seguram só fazem a sua função ao serem
  soltos sozinhos. "Função normal" retira a combinação. Já vem uma entrada, que pode ser removida: no Firefox, com "YouTube" no
  título, LB + A toca ou pausa o vídeo.
- **O controle fica só com o modo mouse** enquanto ele está ligado: o jogo ou programa em foco não recebe os botões. Os
  atalhos do FastPad continuam valendo, e com o HOME segurado os botões não fazem as suas funções. Os botões de um atalho, o Y do HOME + Y
  entre eles, só fazem a deles ao serem soltos ou depois de 0,4 s, para dar tempo de completar o atalho. O HOME só faz a sua ao ser
  solto, se nenhum outro botão foi apertado junto; por isso ele não arrasta.
- **Um atalho de aplicativo já gravado que se confunde com a combinação** (HOME + Y, por exemplo) continua abrindo o
  aplicativo; o modo mouse liga então pelo botão do Launcher ou por outra combinação.
- **Com uma tela do FastPad aberta** o controle é dela: o modo fica suspenso e volta quando ela fecha, já com os ajustes novos.
  Abrir um aplicativo pelo Launcher ou pelo atalho dele o desliga, porque um jogo precisa do controle. Desconectar o controle também desliga.
- **Rolagem suave:** precisa de acesso a `/dev/uinput`, que o FastPad não configura (a Steam, por exemplo, o libera). Sem
  ele, a página rola passo a passo, como na roda de um mouse comum.

## `config.json`

`~/.config/fastpad/config.json`, formato 16. Chaves que o programa não conhece são preservadas, inclusive as de
dentro de cada aplicativo.

| Chave | Tipo | Padrão | O que é |
|---|---|---|---|
| `config_version` | número | 16 | formato do arquivo |
| `applications` | lista | vazia | os aplicativos (campos em "Configurar iniciador"; `disable_confirmation` é mantido, sem efeito) |
| `launcher_tabs` | lista de `{id, name, icon}` | vazia | as categorias do menu rápido, na ordem; `icon` é um nome do tema, sem `-symbolic` (vazio = a inicial) |
| `hidden_categories` | lista de identificadores | vazia | as categorias ocultas no Launcher; `"*"` é "Todos" |
| `default_application` | texto | o primeiro | Opção Inicial |
| `any_controller` | sim/não | sim | Abrir launcher com qualquer controle |
| `confirm_before_launch` | sim/não | sim | Mostrar confirmação |
| `kill_child_processes` | sim/não | sim | fechar também os processos abertos pelo aplicativo |
| `debug_logging` | sim/não | não | logs de depuração |
| `language` | `system`, `pt_BR` ou `en` | `system` | idioma das telas; outro valor vale `system` |
| `sounds_enabled` | sim/não | sim | tocar sons |
| `sounds_volume` | 10 a 100 | `85` | volume dos sons, em % |
| `autolaunch_devices` | lista de `{id, name}` | vazia | controles marcados em "Abrir" |
| `button_mapping` | função → código evdev | A 304, B 305, X 307, Y 308, SELECT 314, START 315, HOME 316, direcional 544–547 | mapeamento padrão do controle |
| `button_mappings` | identificador → mapeamento | vazio | mapeamento de cada controle |
| `keyboard_mapping` | função → nome de tecla GDK | setas, `Return`, `Escape`, `x`, `y`, `s` | teclas do Launcher |
| `launcher_hotkey_code` | código evdev | 148 (tecla Nitro); 0 = nenhuma | atalho global do teclado, uma tecla |
| `launcher_hotkey_name` | texto | vazio | nome dessa tecla para exibição |
| `launcher_hotkey_combo` | lista de códigos | vazia | atalho global do teclado como combinação |
| `launcher_pad_combo` | lista de códigos | vazia (= HOME + SELECT + START) | combinação livre do atalho global do controle |
| `mouse_pad_combo` | lista de códigos | vazia (= HOME + Y) | combinação que liga e desliga o modo mouse; precisa do HOME |
| `mouse_pointer_speed`, `mouse_scroll_speed` | 25 a 300 | `100` | velocidades do modo mouse, em % da normal |
| `mouse_actions` | código do botão → função | funções iniciais | o que cada botão faz no modo mouse; botão ausente não faz nada |
| `mouse_profiles` | identificador → funções | vazio | as funções de cada controle |
| `mouse_rules` | lista de `{program, title, actions}` | a do YouTube no Firefox | funções por programa: classe da janela, trecho do título (pode ser vazio) e só os botões que mudam; uma combinação é `"310+304"` |

## Arquivos

| Caminho | Conteúdo |
|---|---|
| `~/.config/fastpad/config.json` | a configuração |
| `~/.config/fastpad/known_devices.json` | controles conhecidos: nome, primeira e última vez visto |
| `~/.config/fastpad/config.json.corrupt`, `known_devices.json.corrupt` | cópia de um arquivo ilegível, antes de ser substituído |
| `~/.config/fastpad/config.json.pre-1.0` | cópia da configuração de antes da 1.0, feita uma vez |
| `~/.local/state/fastpad/fastpad.log` | log do serviço e do Launcher, em inglês (até 2 MiB, mais 4 anteriores) |
| `~/.local/state/fastpad/fastpad-config.log` | log das configurações, em inglês (até 1 MiB, mais 3 anteriores) |
| `~/.local/state/fastpad/install.log` | saída da última instalação |

Desinstalar não apaga nenhum desses arquivos.

Até a 1.0.0 o programa se chamava Gamepad Launcher e guardava os dados em `~/.config/controller-launcher/`. Se
`~/.config/fastpad/` não existe, o serviço e as configurações copiam a pasta antiga inteira para ela ao iniciar, com as
mesmas permissões; a pasta antiga fica intacta, como cópia de segurança, e pode ser apagada à mão. Os logs antigos não
são copiados.

## Linha de comando

`fastpad-monitor` (o serviço; normalmente iniciado pelo systemd do usuário):

| Opção | Efeito |
|---|---|
| `--check` | confere dependências, GTK/GDK, biblioteca de som, udev, controles e configuração, sem abrir janela |
| `--debug` | eventos detalhados e rastreamentos de erro no log |
| `--log-file ARQUIVO` | outro arquivo de log |
| `--open-launcher` | abre o Launcher agora (sai com código 3 se já houver um aberto) |
| `--device /dev/input/eventN` | controle a usar com `--open-launcher` |
| `--input-mode keyboard\|gamepad` | modo inicial das legendas |
| `--version` | mostra a versão |

`fastpad-config` (as configurações): `--device`, `--input-mode`, `--debug`, `--edit-app-index N` (abre direto o editor
do aplicativo N, contando de 0) e `--bluetooth` (abre direto a janela de dispositivos Bluetooth).

Serviço: `systemctl --user status fastpad.service`; log do serviço: `journalctl --user -u fastpad.service`.

## Limites conhecidos

- **Identidade do controle:** por Bluetooth, conta o endereço do controle: cada aparelho é distinto. Nos aparelhos da
  8BitDo, conta o modelo (o receptor às vezes troca o número de série e muda de porta): dois aparelhos iguais viram um
  registro só. Nos outros, com número de série, cada aparelho é distinto; sem ele, conta a porta USB, e o mesmo controle
  em outra porta vira outro registro. Sem nenhum dos dois, controles idênticos se confundem. Ao conectar, um controle
  registrado pela regra de antes da 1.0.0 leva consigo o perfil de botões, a marca "Abrir" e o início automático; com
  vários controles por Bluetooth, que antes da 1.0.0 dividiam um registro só, quem leva é o primeiro a conectar.
- **Botões X e Y** seguem a posição: o da esquerda é o X (fechar) e o de cima o Y (editar). O programa conhece a numeração
  do `xpad` (8BitDo, Xbox) e a do padrão do kernel nos drivers `hid-sony` e `hid-playstation` (DualShock, DualSense). Um
  controle de outro driver que numere esses dois botões pelo padrão do kernel aparece com eles trocados. Contorno:
  Remapear, por controle.
- O desenho do Remapear é sempre o de um controle no padrão Xbox; gatilhos analógicos e botões extras não são distinguidos.
- Numa combinação livre do controle, o primeiro botão ainda age sozinho se tiver função na tela (ex.: A em A + LB). Comece pelo
  botão sem função.
- Os botões do atalho global do controle também chegam ao jogo aberto: o serviço não captura o controle.
- **Programas que dividem o executável** (LibreOffice Writer e Calc, módulos das Configurações do sistema, jogos do Wine) não se
  distinguem em execução: em Todos os aplicativos eles sempre abrem de novo; no menu rápido, com um aberto, os outros também
  aparecem abertos. Um programa de terminal também não é reconhecido como aberto.
- O mapa de teclas vale só para teclas que o GTK entrega à janela.
- Captura de tecla só pelo teclado: pelo controle, a tela de captura de tecla só aceita cancelar.
- **Segurança:** a regra udev instalada (`70-fastpad-keyboard.rules`) dá à sessão do usuário acesso de leitura aos
  teclados, para o atalho global funcionar com qualquer janela em foco. Com isso, qualquer programa da sessão pode ler o que
  se digita.
- Só X11 e Cinnamon foram usados de fato; Wayland não é tratado.
