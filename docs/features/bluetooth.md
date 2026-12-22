# F2 · Bluetooth (prioritária)

[English](bluetooth.en.md)

Pedido de 2026-12-19: conectar controles Bluetooth sem usar o mouse.

**Estado após a 1.1.0:** ligar o adaptador, buscar, parear, conectar, desconectar, esquecer, ler bateria de controles,
fones e outros periféricos e ativar o contorno opcional de reconexão `PSM 17` / SSP (`fastpad-bt-ssp.service`) já estão
implementados com backend desacoplado e primeira janela (ver [referência](../user/referencia.md#bluetooth)). Seguimos
aqui apenas com o redesenho da tela na interface definitiva futura.

## Contorno opcional para falha de reconexão no BlueZ (`PSM 17` antes da criptografia)

Anotado em 2026-12-21 ([bluez/bluez#2380](https://github.com/bluez/bluez/issues/2380),
[comentário](https://github.com/bluez/bluez/issues/2380#issuecomment-7641050268)): alguns controles Bluetooth compatíveis
com DualShock 4 (e outros BR/EDR HID) pareiam na primeira vez, mas não reconectam pelo botão PS porque pedem o canal HID
(`L2CAP PSM 17`) milissegundos antes de a criptografia subir, e o kernel recusa com `security block` enquanto o **SSP
(Secure Simple Pairing)** está ativo no adaptador.

Ideia: **não reinventar**, só oferecer no FastPad um contorno temporário e **opcional (desligado por padrão)** para os
computadores em que o problema ocorre, enquanto o kernel/BlueZ não corrige:

- Desligar o SSP do adaptador (`btmgmt ssp off`) fora do momento de pareamento, na linha do
  [btsspsw](https://github.com/VHSgunzo/btsspsw) (SSP ligado só enquanto `Discovering` está ativo, para não atrapalhar o
  pareamento de dispositivos novos).
- Como `btmgmt` exige privilégio (`CAP_NET_ADMIN`) e o `bluetoothd` religa o SSP toda vez que inicia, o contorno precisa
  rodar como serviço/helper de sistema (`After=bluetooth.service`), ativado ou desativado uma vez nas configurações (por
  `pkexec`), sem pedir senha a cada inicialização.
- **Conferir na máquina antes de implementar (nada testado):**
  1. o `btsspsw` original usa `bluetoothctl mgmt.ssp off` sem selecionar o índice do adaptador e sem desligar a energia
     antes, o que pode não aplicar no BlueZ 5.72; testar direto com `btmgmt` (`power off` → `ssp off` → `power on`,
     **depois** de o `bluetoothd` já estar rodando) e conferir se também é preciso reparear o controle uma vez com o SSP
     desligado;
  2. há relatos na mesma discussão em que desligar o SSP resolve 100% das reconexões e relatos (outro chipset) em que não
     basta — validar primeiro no hardware alvo se o `btmgmt ssp off` resolve de fato.
