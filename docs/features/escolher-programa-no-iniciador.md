# Escolher um programa instalado no "Configurar iniciador"

[English](escolher-programa-no-iniciador.en.md)

Pedido de 2026-12-23: no "Configurar iniciador", poder buscar entre os programas instalados, porque escrever o comando e os
argumentos à mão é trabalhoso. O programa escolhido preencheria os campos, que continuariam editáveis.

A definir: onde fica o botão, se a lista tem busca por texto e o que fazer com os campos já preenchidos.

Ponto de partida no código: `ui/common/installed_programs.py` já lista os programas pelo Gio, com nome, executável e ícone,
mas sem os argumentos, que também estão na linha de comando do `.desktop`. O diálogo é montado em `ui/config/app_dialog.py`.
Ver também [F4 · Todos os aplicativos](../user/referencia.md#todos-os-aplicativos) e [Buscar launchers](buscar-launchers.md), para usar uma
lista só.

**Tela "Selecionar ícone":** no mesmo dia, o desenvolvedor disse que ela ficou misturada e que não dá para entender o seu
propósito. Hoje (`ui/config/icon_picker.py`) ela põe lado a lado três botões de natureza diferente: "Ícone automático"
aplica e fecha, "Programas instalados" e "Procurar arquivo..." trocam o conteúdo da grade. Escolher um programa ali muda só
o ícone, não o comando. Redesenhar junto com esta função,
separando "escolher o programa" de "trocar só o ícone".

O que incomoda, nas palavras do desenvolvedor: a mistura de tudo e uma grade grande, praticamente desorganizada, em que é
difícil achar cada ícone. Ela é uma lista única em ordem alfabética, sem categorias nem busca. O que o redesenho precisa
atender:

- **preservar a categorização dos aplicativos** (importante): programas agrupados pelas categorias do sistema, como no F4;
- não voltar ao problema que a grade veio resolver: o seletor de arquivos anterior tinha contraste ruim e não era navegável
  pelo controle.
