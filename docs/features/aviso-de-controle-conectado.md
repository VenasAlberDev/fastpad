# Aviso de controle conectado

[English](aviso-de-controle-conectado.en.md)

Pedido do desenvolvedor em 2026-12-23: um aviso na tela, parecido com o do [modo mouse](../user/referencia.md#modo-mouse),
quando um controle é conectado. Ele mostra:

- que o controle foi conectado;
- por qual meio (Bluetooth, por exemplo);
- a bateria daquele controle;
- qual controle ele é (1, 2, 3, 4, 5…).

**Investigar antes de planejar** (pedido dele): como funciona o sistema de notificação e como isto pode ser implementado.

## O que já existe (conferido no código em 2026-12-23)

- **Aviso do modo mouse** (`src/ui/launcher/mouse_notice.py`): não usa as notificações do sistema. É uma janela própria, sobre
  qualquer programa, que some sozinha, não toma o foco e deixa o clique passar. Mostra só um texto, e um aviso novo troca o anterior.
- **Conexão:** o monitor (`src/launcher/monitor.py`) já percebe cada controle que entra e sai, e separa o controle físico novo de
  outro nó do mesmo aparelho.
- **Bateria** (`src/devices/power_supply.py`): lida pelo endereço do controle e só quando o sistema informa a porcentagem.

## A investigar

- **Janela própria ou notificação do sistema** (`org.freedesktop.Notifications`, atendida pelo Cinnamon): qual aparece sobre jogo em
  tela cheia, qual respeita o "não perturbe" e qual deixa histórico.
- **Bateria sem porcentagem:** o 8BitDo por Bluetooth (driver `nintendo`) só informa um nível (`capacity_level`, "Normal" na
  medição), que o FastPad hoje ignora. Falta decidir como mostrar o nível, e o que mostrar quando não há dado nenhum.
- **Bateria que chega depois:** alguns drivers só a informam um tempo após a conexão. Esperar, ou mostrar o aviso e completá-lo.
- **Meio:** separar Bluetooth, cabo e receptor sem fio. O receptor 2.4G é um aparelho USB: pode ser confundido com cabo.
- **Número do controle:** o FastPad não numera os controles. O driver `nintendo` acende no controle a luz do jogador
  (`/sys/class/leds/…player-N`); conferir os outros drivers e se o número bate com o que os jogos usam.

## A decidir com o desenvolvedor

- O número segue a luz do controle, a ordem de conexão ou um número fixo por controle. O que acontece com ele quando outro sai.
- Se o aviso aparece também ao desconectar, com bateria fraca, para os controles já ligados quando a sessão começa, e quando o
  Launcher abre sozinho pela conexão.
- Se há opção para desligá-lo, e quanto tempo fica na tela.
