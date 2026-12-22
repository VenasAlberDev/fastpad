# Modo mouse por programa

[English](modo-mouse-por-programa.en.md)

Pedido do desenvolvedor em 2026-12-22: no [modo mouse](../user/referencia.md#modo-mouse), alguns botões teriam funções
diferentes conforme o programa em foco e, se possível, conforme o site aberto no navegador. Exemplo dele: no YouTube, o A
pausa e continua o vídeo. Se não der por site, por programa já serve.

## O que foi conferido

- **Programa:** o X11 informa a janela em foco (`_NET_ACTIVE_WINDOW`) e o programa dela (`WM_CLASS`, por exemplo `firefox`).
- **Site:** o endereço não aparece fora do navegador, mas o título da janela traz o da aba. No Firefox:
  `… - YouTube — Mozilla Firefox`. Dá para reconhecer os sites que põem o nome no título; os outros, não.

## Desenho proposto (não aprovado)

- Uma regra tem um programa, um trecho opcional do título e as funções dos botões que mudam. Botão que a regra não cita
  continua com a função normal.
- Com mais de uma regra possível, vale a que tem trecho do título; sem nenhuma, valem as funções normais.
- A regra é escolhida no momento em que o botão é apertado, e soltar desfaz o que foi apertado, mesmo que o foco mude.
- Na tela, "Funções dos botões" ganha a lista de programas; o novo é escolhido entre as janelas abertas, sem digitar.
- Regra inicial sugerida: YouTube, A = tecla K. Pelos atalhos do YouTube, o Espaço só pausa com o player em foco (senão
  rola a página ou aciona o botão selecionado), e o K pausa na página toda. Num campo de texto, os dois só digitam.

## A decidir

- Entra na 1.2.0 ou numa versão seguinte.
- Outras regras prontas (Netflix, VLC, leitor de PDF) ou só a do YouTube.
