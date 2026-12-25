# FastPad

[English](README.en.md)

Ao conectar um controle, abre uma tela para escolher e abrir aplicativos (Steam, Heroic, um emulador…) usando só o
gamepad, ou teclado e mouse. Feito em Python e GTK 3 para Linux com X11.

## Antes de usar: condições e propósito

- **Propósito:** é um programa feito para o **uso pessoal** do desenvolvedor, publicado caso seja útil a mais alguém. Não há
  garantia de suporte nem de compatibilidade além do ambiente abaixo.
- **Onde foi testado:** só no computador do desenvolvedor, com **Linux Mint 22.2, Cinnamon 6.4 e X11**, Python 3.12 e GTK 3,
  usando sobretudo um controle 8BitDo (pelo receptor USB), um DualShock 4 (por Bluetooth) e o teclado de um notebook. Outras
  distribuições, outros ambientes de desktop, Wayland e outros controles **não foram testados**: podem funcionar em parte ou
  não funcionar.
- **Como foi desenvolvido:** o código foi escrito em grande parte com um assistente de programação por IA (Claude Code), sob a
  direção do desenvolvedor, que definiu o que fazer, testou cada versão no uso real e decidiu o que entrava. Cerca de duas mil
  verificações automáticas rodam a cada versão, com as telas abertas num servidor gráfico virtual (Xvfb), isolado do sistema;
  o uso no Cinnamon e com o controle físico é conferido pelo desenvolvedor.

## O que faz

- **Seletor de aplicativos:** abre um aplicativo, traz para a frente o que já está aberto e fecha (inclusive o que ele abriu,
  como um jogo aberto por um launcher).
- **Abas no seletor:** o menu rápido, com categorias criadas por você; todos os aplicativos instalados; e as janelas abertas, para ir a
  uma, fechá-la ou posicioná-la.
- **Abertura ao conectar:** ao conectar um controle, mostra o seletor ou já inicia um aplicativo, para qualquer controle ou só
  para os escolhidos.
- **Atalho global:** HOME + SELECT + START no controle (pode ser trocado) e uma tecla ou combinação do teclado.
- **Atalho por aplicativo:** teclas ou botões próprios para abrir cada aplicativo de qualquer lugar.
- **Remapeamento** dos botões, por controle, e das teclas.
- **Controles conhecidos:** a lista se atualiza ao conectar e desconectar e lembra os controles ausentes.
- **Bluetooth:** liga o adaptador, busca, pareia, conecta, desconecta e esquece controles, fones e outros periféricos sem
  usar o mouse, com leitura de bateria.
- **Modo mouse:** o controle move o ponteiro, clica e rola em qualquer programa, com a função de cada botão à escolha.
- **Configurações** navegáveis pelo próprio controle, com teclado na tela e legendas que acompanham o modo de entrada.
- **Sons** curtos na navegação, com volume e opção de desligar.
- Português e inglês, conforme o idioma do sistema ou o escolhido nas configurações.

## Requisitos

Linux com sessão gráfica X11, Python 3.10 ou mais novo, GTK 3, `python3-gi`, `python3-evdev`, `python3-pyudev`,
`python3-cairo`, `python3-gi-cairo`, `python3-dbus`, `libxtst6`, systemd e udev (`bluez` para gerenciar dispositivos Bluetooth e `libcanberra` para os sons). Em
sistemas com APT, o instalador resolve as dependências.

## Instalar e atualizar

Na pasta do código-fonte, como usuário comum:

```bash
./install.sh
```

Com APT, monta e instala um pacote `.deb` (pede a senha pelo `sudo`); sem APT, instala em `/usr/local`. Para atualizar, rode o
mesmo comando na versão nova. Se a versão instalada for igual ou mais nova, o instalador pergunta antes (`--yes` não
pergunta). O serviço começa na hora, ou no próximo login. Detalhes da instalação: `~/.local/state/fastpad/install.log`.

**Atenção:** para o atalho global funcionar com qualquer janela em foco, o pacote instala uma regra do udev que dá à sua sessão
acesso de leitura aos teclados. Com isso, qualquer programa da sua sessão pode ler o que você digita.

## Usar

Conecte o controle ou aperte o atalho global. Escolha com o direcional ou o analógico, A abre, B fecha a tela, X fecha o
aplicativo escolhido, Y edita, SELECT abre as configurações (no teclado: setas, Enter, Esc, X, Y e S). As configurações também
estão no menu do sistema ("FastPad - Configurações").

- Como fazer cada tarefa: [docs/user/guia-de-uso.md](docs/user/guia-de-uso.md)
- Cada tela, opção e arquivo: [docs/user/referencia.md](docs/user/referencia.md)

Algo não funciona? `fastpad-monitor --check` confere dependências, controles e configuração; os logs ficam em
`~/.local/state/fastpad/`.

## Desinstalar

```bash
./uninstall.sh
```

Remove o pacote ou a instalação em `/usr/local`. A configuração (`~/.config/fastpad/`) e os logs
(`~/.local/state/fastpad/`) **são mantidos**; para apagá-los, remova essas pastas à mão.

## Desenvolvimento

A documentação para quem mexe no código começa em [docs/README.md](docs/README.md); as regras para contribuir, em
[CONTRIBUTING.md](CONTRIBUTING.md). O que mudou em cada versão está no [CHANGELOG.md](CHANGELOG.md).

## Licença

[GPL-3.0-only](LICENSE): você pode usar, estudar, modificar e redistribuir, sob os termos da GNU General Public License,
versão 3. Sem garantia.

## Créditos

Os sons da interface do FastPad foram feitos a partir do trabalho de dois autores, com modificações:

- **Noah Kühne**, *Menu Sounds V2*, sob a licença [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
- **Kenney** ([kenney.nl](https://kenney.nl)), *Interface Sounds*, sob a
  [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/).

A origem de cada som e o que mudou nele estão em [CREDITS.md](src/resources/sounds/CREDITS.md).
