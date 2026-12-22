"""Testes unitários do leitor de bateria `/sys/class/power_supply/` (`devices.power_supply`)."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from devices import power_supply  # noqa: E402
from devices.bluetooth.rules import BatteryInfo  # noqa: E402


def _make_supply(
    root: Path,
    name: str,
    *,
    capacity: str | None = "85",
    status: str | None = "Discharging",
    supply_type: str | None = "Battery",
    present: str | None = None,
    uniq: str | None = None,
    uevent: str | None = None,
) -> Path:
    node = root / name
    node.mkdir(parents=True)
    if capacity is not None:
        (node / "capacity").write_text(f"{capacity}\n", encoding="utf-8")
    if status is not None:
        (node / "status").write_text(f"{status}\n", encoding="utf-8")
    if supply_type is not None:
        (node / "type").write_text(f"{supply_type}\n", encoding="utf-8")
    if present is not None:
        (node / "present").write_text(f"{present}\n", encoding="utf-8")
    if uniq is not None or uevent is not None:
        dev = node / "device"
        dev.mkdir()
        if uniq is not None:
            (dev / "uniq").write_text(f"{uniq}\n", encoding="utf-8")
        if uevent is not None:
            (dev / "uevent").write_text(f"{uevent}\n", encoding="utf-8")
    return node


def test_correlaciona_bateria_pelo_mac_no_nome_uniq_e_uevent(tmp_path):
    # DualSense / DualShock 4 (`hid-playstation`): MAC no nome do diretório
    _make_supply(tmp_path, "ps-controller-battery-0a:1b:2c:3d:4e:5f", capacity="65", status="Discharging")
    # Driver genérico `hid_battery`: ID HID no nome, MAC em `device/uniq`
    _make_supply(
        tmp_path,
        "hid-0005:045E:0B13.0004-battery",
        capacity="90",
        status="Charging",
        uniq="aa:bb:cc:dd:ee:10",
    )
    # Fallback via `device/uevent` (`HID_UNIQ=...`) com status `Full`
    _make_supply(
        tmp_path,
        "nintendo_switch_controller_battery_0",
        capacity="100",
        status="Full",
        uevent="DRIVER=nintendo\nHID_UNIQ=aa:bb:cc:dd:ee:ff\n",
    )
    # Bateria interna do notebook (sem MAC): ignorada
    _make_supply(tmp_path, "BAT0", capacity="50", status="Discharging")

    found = power_supply.read_batteries_by_address(tmp_path)
    assert found == {
        "0A:1B:2C:3D:4E:5F": BatteryInfo(percent=65, charging=False, source="sysfs"),
        "AA:BB:CC:DD:EE:10": BatteryInfo(percent=90, charging=True, source="sysfs"),
        "AA:BB:CC:DD:EE:FF": BatteryInfo(percent=100, charging=True, source="sysfs"),
    }
    assert power_supply.read_battery_for_address("0a-1b-2c-3d-4e-5f", tmp_path) == BatteryInfo(
        percent=65, charging=False, source="sysfs"
    )
    assert power_supply.read_battery_for_address("aa:bb:cc:dd:ee:99", tmp_path) is None


def test_ignora_leituras_invalidas_fontes_nao_bateria_e_zero_nao_inicializado(tmp_path):
    # Struct HID recém-criada antes do primeiro relatório: capacity=0 + status=Unknown -> não gera 0% falso
    _make_supply(tmp_path, "ps-controller-battery-aa:bb:cc:dd:ee:01", capacity="0", status="Unknown")
    # 0% real descarregando é preservado
    _make_supply(tmp_path, "ps-controller-battery-aa:bb:cc:dd:ee:02", capacity="0", status="Discharging")
    # Fonte `USB`/`Mains` ou `present=0` ou capacidade inválida
    _make_supply(tmp_path, "ps-controller-charger-aa:bb:cc:dd:ee:03", capacity="100", supply_type="USB")
    _make_supply(tmp_path, "ps-controller-battery-aa:bb:cc:dd:ee:04", capacity="50", present="0")
    _make_supply(tmp_path, "ps-controller-battery-aa:bb:cc:dd:ee:05", capacity="abc")
    _make_supply(tmp_path, "ps-controller-battery-aa:bb:cc:dd:ee:06", capacity="150")

    found = power_supply.read_batteries_by_address(tmp_path)
    assert found == {
        "AA:BB:CC:DD:EE:02": BatteryInfo(percent=0, charging=False, source="sysfs"),
    }


def test_pasta_inexistente_ou_endereco_invalido_nao_falha(tmp_path):
    missing = tmp_path / "nao_existe"
    assert power_supply.read_batteries_by_address(missing) == {}
    assert power_supply.read_battery_for_address("", tmp_path) is None
    assert power_supply.read_battery_for_address("invalido", tmp_path) is None
