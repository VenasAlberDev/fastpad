# F12 · Botões extras do controle

[English](botoes-extras.en.md)

Reconhecer os botões além do padrão Xbox.

Pedido de 2026-12-19: o 8BitDo do desenvolvedor tem dois botões embaixo e um de estrela, e perfis guardados no próprio
controle. Já constava no plano da primeira beta.

- **Não verificado:** se esses botões chegam ao Linux com código próprio, se repetem um botão comum conforme o perfil ou se
  não enviam nada. Pode mudar com o modo de conexão.
- Primeiro passo: ler os eventos com `evtest`, com o desenvolvedor apertando cada botão, em cada perfil e modo. Se não
  houver código próprio, o launcher não tem como distingui-los.
- **Direção definida pelo desenvolvedor (2026-12-19):** não há como listar todos os controles que existem. Um componente
  único cuida dos botões extras e, na tela que espera o input, aceita **qualquer** botão apertado. Controles conhecidos têm
  um arquivo `.json` próprio com o nome dos botões; os demais funcionam só com o que enviam, com nome genérico.
- Ponto de partida no código: `devices/catalog.py` (controles conhecidos) e `input/buttons.py` (nome dos botões).
