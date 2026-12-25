# Janela sempre visível

[English](janela-sempre-visivel.en.md)

Pedido do desenvolvedor em 2026-12-23, ao testar o ajuste das janelas: deixar uma janela como pop-up, travada na tela por cima das
outras.

**Ponto de partida:** o X11 tem um estado próprio para isso (`_NET_WM_STATE_ABOVE`), e a tela de ações das janelas já muda outros
estados do mesmo jeito (`src/system/window_control.py`). Caberia como mais uma ação do Y, que liga e desliga.

**A conferir:** se o Muffin obedece ao pedido, se a janela continua por cima de um jogo em tela cheia e se ela deve aparecer em todas
as áreas de trabalho.
