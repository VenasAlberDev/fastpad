# Captura de tela pelo controle

[English](captura-de-tela.en.md)

Ideia do desenvolvedor em 2026-12-24: talvez uma ferramenta de print seja útil. **Confirmada por ele em 2026-12-25**, entre as
[próximas](README.md#próximas).

**O que já existe:** o Cinnamon captura a tela com Print, a janela com Alt+Print e uma área com Shift+Print. No modo mouse, um botão já pode
receber uma dessas combinações, em **Outra combinação**; falta capturar no meio de um jogo, com o modo mouse desligado.

**A decidir:**

- Como se pede: uma combinação de botões, um botão no Launcher ou os dois. Pelo Launcher, ele precisa sair da tela antes da captura.
- O que capturar: a tela inteira, só o monitor do jogo ou a janela em foco.
- Onde salvar, como avisar que salvou (o aviso não pode sair na imagem) e se há uma tela para ver e apagar as imagens.

**Como começar:** testar se a ferramenta do sistema (`gnome-screenshot`, instalada aqui) captura jogos em tela cheia sem sair imagem preta nem
tirar o foco deles. Se servir, é só integração. A combinação também chega ao jogo: ver
[Atalhos que o programa aberto não vê](atalho-invisivel-ao-programa.md).
