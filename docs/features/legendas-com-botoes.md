# Legendas com botões desenhados

[English](legendas-com-botoes.en.md)

Pedido do desenvolvedor em 2026-12-22: refazer **todas** as legendas (hints). No lugar do texto corrido, desenhos que pareçam
mesmo os botões do controle, com as cores deles no controle de Xbox: A verde, B vermelho, X azul e Y amarelo. O
desenvolvedor acha que serão precisos SVGs. **Anotação, não plano aprovado.**

Reforçado em 2026-12-23, ao testar a tela "Janelas": as legendas são bem ruins desde o começo, e faz tempo que precisam ser
refeitas.

Acrescentado em 2026-12-25, **não urgente**: já que as legendas serão refeitas, criar mais dois esquemas de controle e ter os três: Xbox,
PlayStation e Nintendo.

## Onde há legenda hoje

- `src/ui/hints.py`: os textos do Launcher (lista e confirmação), do teclado virtual, da Ajuda e das dicas.
- Launcher: a linha no rodapé e o símbolo de "Não perguntar novamente" (`_button_glyph`, uma letra num círculo cinza).
- Configurações: a legenda abaixo das tabelas (`update_table_hint` em `src/ui/config/navigation.py`).

## A resolver no desenho

- Um componente único (botão desenhado + texto da ação), usado por todas as telas.
- Botões a cobrir: A, B, X, Y, LB, RB, START, SELECT, HOME e o direcional. O controle da tela Remapear já é lido de um SVG
  (`src/ui/drawing/gamepad.py`): ver o que se aproveita.
- As legendas seguem o remapeamento e trocam entre controle e teclado: falta decidir como desenhar as teclas.
- Tradução: hoje a frase inteira é um texto só, com marcadores; com desenhos no meio, cada ação vira um texto.
- Se usar SVGs prontos, conferir a licença antes.

O selo do SELECT sob a engrenagem do Launcher já saiu na 1.1.0.
