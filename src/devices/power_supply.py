"""Leitura de bateria de periféricos em `/sys/class/power_supply/` (1.1.0).

Drivers HID do kernel (`hid-playstation`, `hid-sony`, `hid-nintendo`, `hid-steam` e `hid_battery`
genérico) expõem `capacity` e `status` em `/sys/class/power_supply/` sem criar `org.bluez.Battery1`
em conexões clássicas BR/EDR. Este módulo fica em `src/devices/` (fora de `bluetooth/`, sem GTK/`gi`)
para servir tanto ao `BluetoothService` quanto a futuros indicadores de controles USB/sem fio.
"""
from __future__ import annotations

from pathlib import Path

from .bluetooth.rules import BatteryInfo, extract_address, make_battery_info, normalize_address

SYS_CLASS_POWER_SUPPLY = Path("/sys/class/power_supply")


def _read_trimmed(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace").strip()
    except OSError:
        return ""


def _supply_address(entry: Path) -> str:
    """Descobre o endereço MAC associado a um nó de `power_supply` (nome, `device/uniq` ou `uevent`)."""
    from_name = extract_address(entry.name)
    if from_name:
        return from_name
    uniq = normalize_address(_read_trimmed(entry / "device" / "uniq"))
    if uniq:
        return uniq
    uevent = _read_trimmed(entry / "device" / "uevent")
    for line in uevent.splitlines():
        if line.startswith("HID_UNIQ="):
            addr = normalize_address(line.partition("=")[2])
            if addr:
                return addr
    return ""


def _parse_charging(status_text: str) -> bool | None:
    lowered = "-".join(status_text.lower().split())
    if lowered in ("charging", "full"):
        return True
    if lowered in ("discharging", "not-charging"):
        return False
    return None


def _read_supply_battery(entry: Path) -> BatteryInfo | None:
    supply_type = _read_trimmed(entry / "type")
    if supply_type and supply_type.lower() != "battery":
        return None
    present = _read_trimmed(entry / "present")
    if present == "0":
        return None
    raw_capacity = _read_trimmed(entry / "capacity")
    if not raw_capacity:
        return None
    try:
        percent = int(raw_capacity)
    except ValueError:
        return None
    status = _read_trimmed(entry / "status")
    # Drivers HID antes do primeiro relatório de bateria iniciam com capacity=0 e status=Unknown.
    if percent == 0 and status.strip().lower() == "unknown":
        return None
    return make_battery_info(percent, _parse_charging(status), "sysfs")


def read_batteries_by_address(sys_root: Path | str = SYS_CLASS_POWER_SUPPLY) -> dict[str, BatteryInfo]:
    """Lê todas as baterias associadas a um MAC em `sys_root`, indexadas pelo MAC normalizado."""
    root = Path(sys_root)
    try:
        entries = sorted(root.iterdir(), key=lambda item: item.name)
    except OSError:
        return {}
    found: dict[str, BatteryInfo] = {}
    for entry in entries:
        address = _supply_address(entry)
        if not address:
            continue
        battery = _read_supply_battery(entry)
        if battery is None:
            continue
        existing = found.get(address)
        # Se houver dois nós para o mesmo MAC, prefere o que informa estado de carregamento conhecido.
        if existing is None or (existing.charging is None and battery.charging is not None):
            found[address] = battery
    return found


def read_battery_for_address(
    address: str | None, sys_root: Path | str = SYS_CLASS_POWER_SUPPLY
) -> BatteryInfo | None:
    """Lê a bateria em `sys_root` para um único endereço MAC; `None` se ausente ou inválida."""
    normalized = normalize_address(address)
    if not normalized:
        return None
    return read_batteries_by_address(sys_root).get(normalized)
