"""Consulta curta e só de leitura: o Bluetooth está ligado? (indicador do Launcher)

Não registra agente nem inicia o `bluetoothd`. Bloqueia por até alguns segundos: chame fora do laço da tela.
"""
from __future__ import annotations

from .ssp_helper import ADAPTER_IFACE, BLUEZ_BUS_NAME, DBUS_OBJ_MANAGER_IFACE, dbus

QUERY_TIMEOUT_S = 2.0


def any_adapter_powered(managed: dict) -> bool:
    """True se algum adaptador do resultado de `GetManagedObjects` está ligado."""
    return any(bool(ifaces[ADAPTER_IFACE].get("Powered", False))
               for ifaces in managed.values() if ADAPTER_IFACE in ifaces)


def read_bluetooth_powered() -> bool:
    """False também quando não há adaptador, BlueZ em execução ou `python3-dbus`."""
    if dbus is None:
        return False
    conn = None
    try:
        conn = dbus.bus.BusConnection(dbus.bus.BUS_SYSTEM)
        if not conn.name_has_owner(BLUEZ_BUS_NAME):
            return False
        manager = dbus.Interface(conn.get_object(BLUEZ_BUS_NAME, "/", introspect=False), DBUS_OBJ_MANAGER_IFACE)
        return any_adapter_powered(manager.GetManagedObjects(timeout=QUERY_TIMEOUT_S))
    except Exception:
        return False
    finally:
        if conn is not None:
            conn.close()
