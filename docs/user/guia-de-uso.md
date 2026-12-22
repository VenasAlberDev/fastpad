# Guia de uso

[English](guia-de-uso.en.md)

Como fazer cada tarefa. O que cada opção faz, em detalhe, está na [referência](referencia.md). Os botões citados são os
padrões; se você os remapeou, valem os seus.

## Primeiro uso

1. Instale (ver o [README](../../README.md)). O serviço começa na hora, ou no próximo login.
2. Abra as configurações pelo menu do sistema ("FastPad - Configurações") ou, no Launcher, pela engrenagem (para
   cima) ou pelo SELECT.
3. Adicione os aplicativos (abaixo) e escolha **Sair** ou **Abrir Launcher**: os dois gravam.

## Adicionar um aplicativo

1. Em **Aplicativos**, **Adicionar opção**.
2. Em "Configurar iniciador", preencha **Nome exibido** e **Executável ou comando** (ex.: `steam`, ou
   `flatpak run com.heroicgameslauncher.hgl`). Argumentos são opcionais.
3. O ícone sai sozinho do programa; para trocar, escolha o ícone à esquerda do nome.
4. **Salvar.** A ordem da tabela é a ordem dos cartões no Launcher.

Para mudar ou tirar um aplicativo: selecione-o na tabela e use **Editar** ou **Remover**. No Launcher, Y abre o editor do
aplicativo escolhido sem fechar o Launcher. **Opção Inicial** escolhe qual aplicativo vem selecionado ao abrir.

## Abrir e fechar aplicativos pelo controle

1. Conecte o controle (o Launcher abre sozinho; ver "Quando o Launcher abre sozinho") ou aperte o atalho global:
   HOME + SELECT + START no controle, ou a tecla global no teclado.
2. Escolha com o direcional ou o analógico e confirme com A. Se o aplicativo já está aberto, a janela dele vem para a frente.
3. Para fechar um aplicativo aberto: escolha-o no Launcher e aperte X. Com "Ao fechar um app, fechar também os processos
   abertos por ele" ligada, um jogo aberto por ele também fecha.
4. B fecha o Launcher.

Para não ver a pergunta SIM/NÃO antes de abrir, desligue "Mostrar confirmação antes de iniciar o aplicativo" em
**Comportamento**, ou aperte X na própria pergunta ("Não perguntar novamente").

## Quando o Launcher abre sozinho

Ao conectar um controle, o Launcher abre se nenhum aplicativo dele (nem um jogo aberto por ele) estiver em execução e se não
houver outro controle conectado.

- Para que só alguns controles o abram: desligue **Abrir launcher com qualquer controle** e marque, em **Controles
  conhecidos**, a coluna **Abrir** dos que devem abrir.
- Para que um controle abra direto um aplicativo: em "Configurar iniciador" do aplicativo, marque **Iniciar quando qualquer
  controle for conectado**, ou marque os controles na tabela **Iniciar automaticamente quando conectado**.

## Atalho próprio para um aplicativo

1. Abra "Configurar iniciador" do aplicativo.
2. No campo de atalho, escolha o botão: com teclado e mouse em uso, ele captura teclas (ex.: Ctrl + Alt + 1); com o controle,
   botões apertados juntos (de 2 a 4).
3. Salve. O atalho abre o aplicativo de qualquer lugar, ou traz a janela dele para a frente. Os dois atalhos (teclado e
   controle) podem coexistir; para definir o outro, use o outro modo de entrada.

## Remapear botões e teclas

1. Em **Botões e ações**, escolha **Remapear** (ou clique numa função da grade).
2. Na página **Controle** ou **Teclado**, escolha a função e aperte o botão ou a tecla nova.
3. **Salvar.** O mapeamento do controle vale para o controle em uso; cada controle pode ter o seu.

O atalho global fica no mesmo lugar: no controle, uma combinação de 2 a 4 botões; no teclado, uma tecla ou uma combinação.
**Restaurar padrões** volta só a página aberta.

## Digitar com o controle

Nos campos de texto, A abre o teclado na tela. X apaga, Y põe espaço, LB e RB movem o cursor, START conclui e B cancela,
devolvendo o texto de antes. Acentos, símbolos e maiúsculas estão nos botões do próprio teclado.

## Parear ou conectar um controle ou fone Bluetooth

1. Abra as configurações (pelo atalho global no teclado, pelo menu do sistema ou por outro controle) e, em **Controles
   conhecidos**, escolha **Bluetooth…** (ou rode `fastpad-config --bluetooth`).
2. Se preciso, marque **Bluetooth ligado**, coloque o aparelho em modo de pareamento e escolha **Buscar** (se ele não
   aparecer em *Controles e áudio*, mude **Mostrar** para *Todos com nome*).
3. Selecione o aparelho na tabela e confirme com A (ou **Conectar / Parear**); responda ao pedido de código se aparecer.
4. Para encerrar a conexão sem perder o pareamento, escolha **Desconectar**. Para remover o pareamento do adaptador,
   desconecte antes e escolha **Esquecer** (ou X / Delete na tabela); o mapeamento de botões salvo no FastPad é mantido.
5. Se um controle compatível com DualShock 4 parear normalmente mas não reconectar sozinho ao apertar o botão PS/Home,
   ligue **Contorno do problema de reconexão (PSM 17, issue BlueZ #2380)** na parte inferior da janela (pede a senha uma vez).

## Usar o controle como mouse

1. Aperte HOME + Y em qualquer programa, ou escolha o botão com um mouse no Launcher. Um aviso confirma na tela.
2. Mova o ponteiro com o analógico esquerdo, role com o direito e clique com RT (esquerdo) e LT (direito).
3. HOME + Y de novo desliga, e o controle volta a funcionar no programa ou jogo.

A combinação, as velocidades e o que cada botão faz mudam em **Configurações → Modo mouse**. As funções iniciais estão na
[referência](referencia.md#modo-mouse).

## Esquecer um controle

Em **Controles conhecidos**, selecione um controle **desconectado** e escolha **Remover**. O mapeamento de botões salvo para
ele também sai. Se ele for conectado de novo, volta à lista.

## Trocar o idioma

Em **Comportamento**, na primeira linha, escolha em **Idioma**: **Sistema** (o idioma do Linux),
**Português** ou **English**. As configurações são salvas e a janela reabre no novo idioma. O Launcher passa ao novo idioma
sozinho, em poucos segundos, se não estiver aberto; aberto, depois que fechar. Os aplicativos abertos pelo Launcher e os
logs não mudam.

## Quando algo não funciona

1. `fastpad-monitor --check` confere dependências, sessão gráfica, controles e configuração.
2. Em **Comportamento**, ligue **Ativar logs de depuração**, repita o problema e use **Abrir pasta de logs**
   (`~/.local/state/fastpad/`).
3. Estado do serviço: `systemctl --user status fastpad.service`.
