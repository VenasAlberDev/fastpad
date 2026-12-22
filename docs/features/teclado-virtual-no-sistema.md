# F13 · Teclado virtual em qualquer programa

[English](teclado-virtual-no-sistema.en.md)

No modo mouse, entrar num campo de texto de qualquer programa abre o teclado virtual.

Pedido de 2026-12-19, para o controle ter uso fora do launcher. Depende do [modo mouse](../user/referencia.md#modo-mouse). Exemplos do desenvolvedor: um
campo de texto no Firefox e renomear um arquivo no Nemo.

- **Preferência:** solução integrada ao sistema, em que o teclado **aparece sozinho** ao entrar num campo de texto.
- **Também útil:** uma combinação de botões do controle para abri-lo.
- Levantar antes de criar (lembrado pelo Claude, **nada verificado**): o Onboard e o teclado do próprio Cinnamon têm modo de
  aparecer sozinho, que depende da acessibilidade (AT-SPI) e pode não funcionar em todo programa; testar no Firefox e no Nemo.
- Ponto de partida no código: `system/user_tools.py` já abre o teclado virtual do desktop. Resolver junto com o [F10](teclado-virtual.md).
