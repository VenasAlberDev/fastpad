# F1 · Monitores (prioritária)

[English](monitores.en.md)

Pedido de 2026-12-19: controlar pelo gamepad a resolução, a taxa de atualização, qual é o monitor principal e o modo (só a
primeira tela, só a segunda, estender ou duplicar). Talvez integrar com o `autorandr`.

Pontos a resolver (observação do Claude, nada verificado): uma resolução ruim pode deixar a tela preta; a mudança precisa
voltar sozinha se não for confirmada em alguns segundos. Decidir como conviver com o que o Cinnamon e o `autorandr` já
aplicam.

Pedido de 2026-12-22: aumentar e diminuir o **brilho** entra aqui. As teclas de brilho existem no X11 e têm atalho no Cinnamon;
falta ver se ele obedece quando é o FastPad que as envia. Conferido no notebook do desenvolvedor: Fn envia 224 (−) e 225 (+)
pelo nó "Video Bus", chegam ao X11 e o brilho desce (24000 → 20472). A de trocar de monitor envia Super+P; a de apagar a tela,
227 pelo nó "Acer WMI hotkeys".
