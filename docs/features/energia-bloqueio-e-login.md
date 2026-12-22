# F6 e F11 · Energia, bloqueio e login

[English](energia-bloqueio-e-login.en.md)

Pedido de 2026-12-19. F6: ligar, desligar, suspender e outras funções básicas. F11: usar a tela de bloqueio do Cinnamon
e a de login (LightDM) pelo controle; **o login é certeza** (2026-12-20).

Ordem aprovada pelo desenvolvedor em 2026-12-19:

1. **Suspender e acordar pelo controle.** O launcher suspende em vez de desligar, e ligar o controle acorda o computador.
   Ligar com o computador desligado dependeria do firmware: fora do alcance do launcher.
2. **Bloqueio do Cinnamon pelo controle:** é ele, e não o LightDM, que aparece ao acordar.
3. **Login no LightDM por um serviço próprio** (decidido; o login automático foi descartado). O serviço converteria o
   controle em teclado e mouse só nessa tela.
   **Confirmado como certeza em 2026-12-20**, por ser muito útil: o essencial é conseguir digitar a senha pelo controle.
   Talvez com um ponteiro de mouse (modo mouse) só para essa tela, sem depender do modo mouse completo.
   Requisitos do desenvolvedor (2026-12-20):
   - leve e rápido;
   - sai de cena depois de cumprir o papel (a sessão começou) e solta o controle;
   - volta quando for necessário, por exemplo ao encerrar a sessão ou trocar de usuário. Na troca, a sessão anterior
     continua aberta com o monitor dela rodando: definir quem lê o controle em cada momento;
   - só LightDM por enquanto. Outras telas de login são possíveis em teoria, mas **não estão planejadas**.

   Pontos levantados pelo Claude em 2026-12-20, **nada testado**:
   - **Quando agir:** o systemd-logind informa qual sessão está ativa na tela e se ela é de login ou de usuário. Regra única:
     com a tela de login ativa, o serviço lê o controle; com uma sessão de usuário ativa, solta o controle e fica parado (ou
     nem continua rodando). Cobriria ligar, encerrar a sessão e trocar de usuário, e não depende do LightDM.
   - **Troca de usuário:** os botões apertados na tela de login podem chegar também ao monitor da sessão escondida, que
     poderia abrir o Launcher ou um aplicativo nela. O monitor ignoraria o controle enquanto a sessão dele não for a ativa.
   - **Conferir no código atual:** esse efeito pode já existir hoje, ao trocar de usuário com o launcher rodando.

Levantamento em 2026-12-19, só leitura, **nada testado**:

- Nitro AN517-52, suspensão S3 (`deep`); o controlador USB (`XHC`) já está autorizado a acordar.
- Receptor 2.4G do 8BitDo (`2dc8:3106`): não anuncia que acorda o computador (`bmAttributes=80`). Há
  [relatos](https://www.answeroverflow.com/m/1361070399311319172) de que funciona ativando `power/wakeup` na raiz USB
  (`usb1`, hoje `disabled`), porque o receptor se reconecta quando o controle liga; há também
  [relatos de falha](https://answeroverflow.com/m/1320873947344015523).
- Adaptador Bluetooth (`8087:0026`): tem suporte (`bmAttributes=e0`), mas está `disabled`; os relatos são mistos.
- Primeiro teste: ativar o `wakeup` de `usb1`, suspender e ligar o controle. Precisa de `sudo` e suspende o computador: só
  com o desenvolvedor presente. Conferir também se ele acorda sozinho, por exemplo quando o controle desliga.
- Login: a tela usa o `slick-greeter`, e nenhuma solução pronta para o LightDM foi encontrada. O mais próximo é um
  [relato com antimicro no LXDM](https://bbs.archlinux.org/viewtopic.php?id=229283).
- A resolver: o serviço de login roda fora da sessão do usuário e com privilégios (segurança, permissões, instalação e
  remoção); como digitar a senha (talvez o Onboard, já instalado); como parar quando a sessão começa, para não disputar o
  controle com o monitor.
