# Atalhos que o programa aberto não vê

[English](atalho-invisivel-ao-programa.en.md)

Pedido do desenvolvedor em 2026-12-24: impedir que o HOME de uma combinação do FastPad (HOME + SELECT + START, por exemplo) seja lido também
pelo programa aberto. Com o PCSX2 ou o Heroic, e talvez a Steam, o Launcher abre e o programa ainda faz a função que tem no HOME.

**Na gaveta**, por decisão do desenvolvedor em 2026-12-24: o controle virtual (caminho 3) será testado depois, como algo experimental.

**Por que acontece:** o Linux entrega cada botão a todos os programas que leem o controle. O FastPad só o captura para si quando a tela dele
abre, ou no modo mouse. Quando a combinação se completa, o HOME já foi entregue.

**No PCSX2 do desenvolvedor, conferido na configuração dele:** o HOME (`Guide`) abre o menu de pausa (`OpenPauseMenu`) e é também o botão
Analog do controle 1. Heroic e Steam: não verificados.

**É possível? Em parte.** Caminhos:

1. **Mudar no programa:** tirar o HOME das funções dele. Não pede código e resolve hoje no PCSX2, mas é um por um.
2. **Outra combinação no FastPad:** o atalho global já aceita de 2 a 4 botões, sem exigir o HOME. Os botões escolhidos continuam chegando ao
   programa.
3. **Controle virtual:** o FastPad captura o controle o tempo todo e repassa tudo a um controle virtual (`uinput`), menos o HOME, que espera:
   se virar combinação, o programa nunca o vê; se for solto sozinho, é repassado. É o único que resolve para todos, com custos:
   - precisa de acesso a `/dev/uinput`, que a instalação não libera de propósito ([decisoes.md](../architecture/decisoes.md));
   - o programa passa a ver dois controles, o real (mudo) e o virtual, o que pode trocar a ordem dos jogadores e o mapeamento;
   - a vibração precisa ser repassada de volta, e todo botão ganha um atraso, a medir;
   - se o FastPad travar, o jogo fica sem controle;
   - quem lê o controle direto pelo `hidraw` escapa da captura (a verificar na Steam).

## Opção na tela

Pedido do desenvolvedor em 2026-12-24: um checkbox ou um switch, para quem achar conveniente ligar o controle virtual. Proposta do Claude:
desligado por padrão, marcado como experimental e, se possível, por programa. A decidir com ele: onde fica e se é geral, por programa ou os
dois. Chave nova no `config.json` pede migração e testes.

## O que outros projetos mostram

Pesquisa de 2026-12-24, só por leitura de código e relatos; **nada foi testado aqui**.

**Quem já faz:**

- **LineXinBar** (`pad_guard.rs`): captura o controle e cria uma cópia com o mesmo nome, identificadores, botões e eixos. O HOME é declarado,
  para não deslocar os outros botões no SDL, mas nunca enviado. Se a cópia falha, solta o controle real.
- **Kasual Desktop** (Python, `evdev`): segura o HOME e, no toque curto que não abriu o menu, o repassa ao soltar.
- **evsieve** (`--withhold`): segura as teclas de uma combinação até saber se ela se completa.
- **InputPlumber:** serviço com root, que também esconde o controle real mudando as permissões dele.

**O que pode dar errado, do mais ao menos provável** (a ordem é avaliação do Claude):

1. **O programa ouvir o controle mudo.** A captura não tira o real da lista, só o cala. O LineXinBar documenta emuladores que ligam o primeiro
   da lista ao jogador 1 e ficam sem resposta. No PCSX2 do desenvolvedor, o jogador 1 usa `SDL-0` e o 2, `SDL-1`: pela ordem do SDL, o real
   tende a ser o 0 e a cópia o 1. Esconder o real exige root.
2. **A vibração travar os botões.** No InputPlumber, pausas de 1 s por envio recusado, 20 s seguidos num caso. No LineXinBar, a vibração
   escrita no real voltava para a cópia, em círculo, e congelava os controles. No evsieve, o envio do efeito trava.
3. **O HOME vazar pelo `hidraw`,** que não tem captura exclusiva e que o SDL prefere em alguns controles. O LineXinBar o contorna com
   `SDL_HIDAPI_IGNORE_DEVICES` no que ele mesmo inicia. O 8BitDo, pelo driver `xpad`, não tem `hidraw` aqui; DualShock 4 e Pro Controller, a
   conferir.
4. **A Steam:** cria o próprio controle virtual, que não pode ser capturado nem copiado.
5. **Reconexão e suspensão:** o dispositivo aparece antes de a permissão valer (evsieve, cerca de 1 s), e o número de um antigo pode ser
   reaproveitado (InputPlumber).
6. **Outro programa com o controle capturado**, como o Kasual Desktop: só um consegue. Também a tela do FastPad e o modo mouse, que hoje o
   capturam, precisam conviver com isso.
7. **O HOME muda no jogo:** só chega ao soltar, e segurá-lo deixa de funcionar.

**Atraso:** mediana de cerca de 1 ms num relato do InputPlumber (em Rust). Em Python, a medir.

## Como começar

1. O desenvolvedor experimenta o caminho 1 no PCSX2 e diz se basta.
2. Se não, protótipo do 3 só com o PCSX2 e o 8BitDo, **sem vibração** no começo. Primeira pergunta: qual controle o PCSX2 escolhe. Se for o
   mudo, a ideia só segue com ajuste em cada programa ou com root.
3. Se a cópia falhar ou fechar, soltar o controle real na hora. Medir o atraso antes de ampliar para Heroic e Steam.

## Fontes

- LineXinBar: [pad_guard.rs](https://github.com/Petexy/LineXinBar/blob/HEAD/crates/lxb-desktop/src/pad_guard.rs) e
  [pads.rs](https://github.com/Petexy/LineXinBar/blob/HEAD/crates/lxb-desktop/src/pads.rs)
- [Kasual Desktop](https://github.com/thanek/kasual-desktop) (código da versão 1.4.0)
- InputPlumber: [vibração](https://github.com/ShadowBlip/InputPlumber/issues/704), [atraso](https://github.com/ShadowBlip/InputPlumber/issues/799),
  [suspensão](https://github.com/ShadowBlip/InputPlumber/issues/769),
  [como esconde o controle](https://github.com/ShadowBlip/InputPlumber/blob/main/src/udev/mod.rs)
- evsieve: [`--withhold`](https://github.com/KarsMulder/evsieve#readme), [vibração](https://github.com/KarsMulder/evsieve/issues/60),
  [reconexão](https://github.com/KarsMulder/evsieve/issues/66)
- SDL: [ordem dos controles](https://github.com/libsdl-org/SDL/blob/main/src/joystick/linux/SDL_sysjoystick.c)
