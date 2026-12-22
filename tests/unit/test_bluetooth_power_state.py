"""Indicador do Launcher: o que conta como Bluetooth ligado."""
from devices.bluetooth.power_state import any_adapter_powered

ADAPTER, DEVICE = "org.bluez.Adapter1", "org.bluez.Device1"


def test_ligado_se_algum_adaptador_estiver_ligado():
    off, on = {ADAPTER: {"Powered": False}}, {ADAPTER: {"Powered": True}}
    assert any_adapter_powered({"/org/bluez/hci0": off, "/org/bluez/hci1": on}) is True
    assert any_adapter_powered({"/org/bluez/hci0": off, "/org/bluez/hci0/dev_1": {DEVICE: {"Connected": True}}}) is False
    assert any_adapter_powered({}) is False
