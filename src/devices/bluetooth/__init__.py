"""Backend de Bluetooth desacoplado de interface gráfica (1.1.0).

Camada 1 (`rules.py`): modelos imutáveis, classificação de periféricos, filtros,
fusão de bateria e políticas puras.
Camada 2 (`rfkill.py`, `transport.py`, `bluez_dbus.py`, `service.py`): integração
com BlueZ via `python3-dbus` e `/dev/rfkill`, sem importar GTK/`gi`.
"""
