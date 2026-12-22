# Funções para depois da 1.0

[English](README.en.md)

> Pedido do desenvolvedor em 2026-12-19. **Anotação, não plano aprovado:** nada disto entra na fase beta, e cada função
> precisa de plano próprio antes de começar. Um arquivo por função; sai no mesmo commit que a implementa.

**Primeiro passo depois da beta:** organizar esta lista com o desenvolvedor (ordem, dependências e o que entra em cada
versão), a pedido dele.

## Prioritárias

- [F1 · Monitores](monitores.md)
- [F2 · Bluetooth](bluetooth.md) (busca, pareamento, conexão e bateria já na 1.1.0; restam a tela definitiva e o contorno opcional `PSM 17`)
- [F3 · Janelas](janelas.md)

## Demais

- [F4 · Todos os aplicativos](todos-os-aplicativos.md)
- [Modo mouse por programa](modo-mouse-por-programa.md) (pedido em 2026-12-22)
- [F6 e F11 · Energia, bloqueio e login](energia-bloqueio-e-login.md) (o login é certeza)
- [F13 · Teclado virtual em qualquer programa](teclado-virtual-no-sistema.md)
- [F7 · Sons](sons.md)
- [F8 · CEC](cec.md)
- [F9 · Gerenciador de arquivos](gerenciador-de-arquivos.md)
- [F10 · Teclado virtual](teclado-virtual.md)
- [F12 · Botões extras](botoes-extras.md)
- [F14 · Monitores de sistema](monitores-de-sistema.md)
- [F15 · Serviço sem janela](servico-sem-janela.md) (proposta, não certeza)
- [Buscar launchers](buscar-launchers.md) (função que existe, sem lugar na tela)
- [Tela de boas-vindas](tela-de-boas-vindas.md)
- [Legendas com botões desenhados](legendas-com-botoes.md) (pedido em 2026-12-22)
- [Foco volta à última tela](foco-volta-a-ultima-tela.md) (pedido na beta.13; desenhar com o desenvolvedor)

## Integrar antes de criar

Pedido do desenvolvedor, 2026-12-19: para cada função, levantar primeiro o que o sistema ou outro projeto já faz e separar o
que é só integração do que precisa mesmo ser criado. Bluetooth, Wi-Fi e monitores, por exemplo, já têm serviços que os
gerenciam; ao launcher caberia a tela usável pelo controle.

Candidatos para esse levantamento (lembrados pelo Claude, **nada verificado**):

| Assunto | O que já existe | Caberia ao launcher |
|---|---|---|
| Bluetooth (F2) | BlueZ, por D-Bus | Tela de busca, pareamento e conexão |
| Wi-Fi (só citado como exemplo; confirmar se entra) | NetworkManager, por D-Bus | Tela de redes e senha |
| Monitores (F1) | Configuração de telas do Cinnamon/Muffin, `xrandr`, `autorandr` | Tela de opções e volta automática |
| Janelas (F3) | Padrão EWMH do X11, atendido pelo Muffin | Tela e atalhos |
| Aplicativos (F4) | Gio e categorias dos `.desktop` | Navegação por categorias |
| Energia (F6) | systemd-logind, por D-Bus | Menu e confirmação |
| CEC (F8) | libCEC | Só a integração |
| Login (F11) | Nada pronto encontrado | Serviço próprio |

O levantamento inclui **pesquisar na internet componentes que não estão instalados**, também para substituir o que já
temos. Exemplo do desenvolvedor: o teclado virtual (F10) é rudimentar, e talvez exista um melhor; pesquisar antes de
redesenhar o nosso. O resultado é um **plano de levantamento** próprio, com uma recomendação por item (usar, adaptar ou
criar), apresentado ao desenvolvedor antes de qualquer código.

Conferir em cada um: licença, manutenção, presença no Mint 22.2 e dependência nova no pacote.
