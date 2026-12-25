# Player de música

[English](player-de-musica.en.md)

Pedido do desenvolvedor em 2026-12-25, para o futuro: integrar ao Launcher, de alguma forma, música tocando em segundo plano, de playlists
baixadas ou do YouTube. **Anotação, não plano aprovado.**

**O que ele quer fazer pelo Launcher:**

- pesquisar uma música ou uma playlist;
- definir a ordem em que vão tocar, no aleatório ou repetindo;
- pular, pausar, continuar e parar;
- as outras funções de um player básico de música.

**O que já existe:** no modo mouse, um botão pode receber tocar ou pausar, próxima faixa, faixa anterior e volume, que agem no player que
estiver aberto. O Launcher não toca nem pesquisa música.

**A decidir:**

- Se são as duas fontes ou uma primeiro: arquivos do computador ou YouTube.
- Onde fica: uma aba do Launcher, um item da [barra de status](barra-de-status.md) ou os dois.
- O que acontece com a música ao abrir um jogo: continua, baixa o volume ou pausa.
- Se há atalhos no controle para pular e pausar com o jogo aberto.

**Como começar:** pela regra de [integrar antes de criar](README.md#integrar-antes-de-criar). Candidatos, lembrados pelo Claude e **não
verificados**: controlar um player já instalado pelo MPRIS (D-Bus), ou tocar com o `mpv` sem janela. Para o YouTube, conferir antes o que os
termos de uso permitem e quanto a solução depende de ferramentas que param de funcionar quando o site muda.
