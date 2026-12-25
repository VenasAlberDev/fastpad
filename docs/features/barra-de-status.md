# Barra de status

[English](barra-de-status.en.md)

Pedido do desenvolvedor em 2026-12-24: uma barra de status que mostre, por exemplo:

- o Wi-Fi;
- o Bluetooth;
- os controles e a bateria de cada um;
- as janelas abertas.

Ela deve poder ser **editada**, para colocar ou retirar itens.

## O que já existe (conferido no código em 2026-12-24)

- **Bluetooth** (`src/devices/bluetooth/`): estado do adaptador e dos aparelhos.
- **Bateria** (`src/devices/power_supply.py`): só quando o sistema informa a porcentagem; os casos sem ela estão no
  [aviso de controle conectado](aviso-de-controle-conectado.md), que mostra parte dos mesmos dados.
- **Janelas abertas:** a tela Janelas do Launcher (`src/ui/launcher/windows_view.py`) já as lista.
- **Wi-Fi:** nada no programa. Ver "Integrar antes de criar" na [lista de funções](README.md#integrar-antes-de-criar).

## A decidir com o desenvolvedor

- Onde ela fica: dentro do Launcher ou sempre visível sobre os outros programas.
- Se os itens só informam ou também abrem algo ao serem escolhidos (a tela do Bluetooth, a janela), e como o controle chega a eles.
- Quais outros itens oferecer, e se a ordem também se edita.
- Onde se edita: na própria barra ou nas Configurações. Guardar a escolha acrescenta um campo ao `config.json`.
