"""1.0.0, itens 11 e 12: o que foi gravado com a identidade antiga acompanha o controle na identidade nova.

Dongle da 8BitDo: era `serial:<serial>` (o dongle às vezes troca o serial), passa a `device:<vid>:<pid>:<nome>`.
DualShock por Bluetooth: era `path:<adaptador>` (igual para todo controle Bluetooth), passa a `bluetooth:<endereço>`.
Ao conectar, o monitor leva o registro do catálogo, a lista "Abrir", o perfil de botões e o início automático.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import evdev
import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

import monitor_main as cl  # noqa: E402
import paths  # noqa: E402
from config.schema import DEFAULT_BUTTON_MAPPING  # noqa: E402
from config.store import STORE  # noqa: E402
from config_support import sample_config, write_config  # noqa: E402
from devices import catalog as device_catalog  # noqa: E402
from launcher import monitor as launcher_monitor  # noqa: E402
from launcher.rules import rename_device_identity  # noqa: E402

cl.initialize_runtime_dependencies()

NODE = "/dev/input/event24"
DONGLE_NAME = "8BitDo Ultimate Wireless / Pro 2 Wired Controller"
DONGLE = {"ID_INPUT_JOYSTICK": "1", "ID_BUS": "usb", "ID_VENDOR_ID": "2dc8", "ID_MODEL_ID": "3106",
          "ID_SERIAL_SHORT": "a1b2c3d4e5f6", "ID_PATH": "pci-0000:00:14.0-usb-0:2:1.0"}
DONGLE_OLD, DONGLE_NEW = "serial:a1b2c3d4e5f6", f"device:2dc8:3106:{DONGLE_NAME}"
BT = {"ID_INPUT_JOYSTICK": "1", "ID_BUS": "bluetooth", "ID_PATH": "pci-0000:00:14.0-usb-0:14:1.0"}
BT_OLD, BT_NEW = "path:pci-0000:00:14.0-usb-0:14:1.0", "bluetooth:0a:1b:2c:3d:4e:5f"
SWAPPED = {**DEFAULT_BUTTON_MAPPING, "confirm": 305, "back": 304}
OTHER = "serial:OUTRO"


def pad(name, uniq=""):
    class FakePad:
        def __init__(self, path):
            self.path, self.name, self.uniq = path, name, uniq

        def capabilities(self, **_kwargs):
            return {evdev.ecodes.EV_KEY: [evdev.ecodes.BTN_SOUTH]}

        def close(self):
            pass
    return FakePad


@pytest.fixture(autouse=True)
def home(monkeypatch, tmp_path):
    monkeypatch.setenv("HOME", str(tmp_path))
    return tmp_path


def monitor():
    launcher = launcher_monitor.ControllerLauncher.__new__(launcher_monitor.ControllerLauncher)
    launcher.watchers, launcher.device_fingerprints, launcher.fingerprint_nodes = {}, {}, {}
    launcher.recent_devices, launcher.active_prompt = {}, None
    launcher.watch_controller = lambda *_a, **_k: None
    launcher._decide_open_on_connect = lambda *_a, **_k: None
    return launcher


def write_catalog(devices):
    path = paths.known_devices_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"version": 1, "devices": devices}), encoding="utf-8")


def record(name, first="2026-12-17T10:00:00Z", last="2026-12-20T20:00:00Z", detail=""):
    return {"name": name, "detail": detail, "first_seen": first, "last_seen": last}


def config_citing(*identifiers):
    """Configuração que cita cada identidade nos três lugares: lista "Abrir", perfil e início automático."""
    config = sample_config()
    config["autolaunch_devices"] = [{"id": identifier, "name": "Controle"} for identifier in identifiers]
    config["button_mappings"] = {identifier: SWAPPED for identifier in identifiers}
    config["applications"][0].update(autostart_on_connect=True, autostart_devices=list(identifiers))
    return config


def connect(properties, name, uniq=""):
    launcher = monitor()
    original = evdev.InputDevice
    evdev.InputDevice = pad(name, uniq)
    try:
        launcher.register_gamepad(NODE, properties, initial=True)
    finally:
        evdev.InputDevice = original
    return launcher


@pytest.mark.parametrize("properties, name, uniq, old, new", [
    (DONGLE, DONGLE_NAME, "", DONGLE_OLD, DONGLE_NEW),
    (BT, "Wireless Controller", "0a:1b:2c:3d:4e:5f", BT_OLD, BT_NEW),
], ids=["dongle-8bitdo", "bluetooth"])
def test_dados_gravados_acompanham_a_identidade_nova(properties, name, uniq, old, new):
    write_catalog({old: record(name), OTHER: record("Outro")})
    write_config(config_citing(old, OTHER))

    launcher = connect(properties, name, uniq)

    assert launcher.device_fingerprints == {NODE: new}
    known = device_catalog.load_known_devices()
    assert set(known) == {new, OTHER}
    assert known[new]["first_seen"] == "2026-12-17T10:00:00Z"
    assert known[new]["detail"] == device_catalog.fingerprint_detail(new)
    config = STORE.load()
    assert [item["id"] for item in config["autolaunch_devices"]] == [new, OTHER]
    assert config["button_mappings"] == {new: SWAPPED, OTHER: SWAPPED}
    assert config["applications"][0]["autostart_devices"] == [new, OTHER]
    assert config["applications"][0]["autostart_on_connect"] is True


def test_registro_novo_ja_gravado_junta_com_o_antigo():
    """O configurador pode ter gravado a identidade nova antes do monitor: fica um registro só."""
    write_catalog({DONGLE_OLD: record(DONGLE_NAME, first="2026-12-17T10:00:00Z", last="2026-12-20T20:00:00Z"),
                   DONGLE_NEW: record(DONGLE_NAME, first="2026-12-21T10:00:00Z", last="2026-12-21T10:00:00Z")})
    config = config_citing(DONGLE_OLD, DONGLE_NEW)
    config["button_mappings"][DONGLE_NEW] = DEFAULT_BUTTON_MAPPING
    write_config(config)

    connect(DONGLE, DONGLE_NAME)

    known = device_catalog.load_known_devices()
    assert set(known) == {DONGLE_NEW}
    assert known[DONGLE_NEW]["first_seen"] == "2026-12-17T10:00:00Z"
    config = STORE.load()
    assert [item["id"] for item in config["autolaunch_devices"]] == [DONGLE_NEW]
    assert config["button_mappings"] == {DONGLE_NEW: DEFAULT_BUTTON_MAPPING}, "o perfil da identidade nova fica"
    assert config["applications"][0]["autostart_devices"] == [DONGLE_NEW]


def test_sem_dados_antigos_a_configuracao_nao_e_regravada():
    write_config(config_citing(OTHER))
    before = paths.config_file().read_bytes()

    connect(BT, "Wireless Controller", "0a:1b:2c:3d:4e:5f")

    assert paths.config_file().read_bytes() == before
    assert set(device_catalog.load_known_devices()) == {BT_NEW}


def test_controle_de_regra_igual_nao_migra_nada():
    """Um controle USB com serial de outro fabricante continua com a identidade de antes."""
    write_catalog({OTHER: record("Outro")})
    write_config(config_citing(OTHER))
    before = paths.config_file().read_bytes()

    connect({"ID_INPUT_JOYSTICK": "1", "ID_BUS": "usb", "ID_VENDOR_ID": "045e", "ID_SERIAL_SHORT": "OUTRO"}, "Xbox")

    assert paths.config_file().read_bytes() == before
    assert set(device_catalog.load_known_devices()) == {OTHER}


def test_falha_ao_migrar_nao_derruba_o_monitor(monkeypatch):
    write_config(config_citing(DONGLE_OLD))

    def broken(*_args, **_kwargs):
        raise OSError("disco cheio")
    monkeypatch.setattr(STORE, "update", broken)

    launcher = connect(DONGLE, DONGLE_NAME)

    assert launcher.device_fingerprints == {NODE: DONGLE_NEW}


def test_juntar_no_catalogo_guarda_a_primeira_e_a_ultima_vez():
    write_catalog({DONGLE_OLD: record("Antigo", first="2026-12-17T10:00:00Z", last="2026-12-21T12:00:00Z"),
                   DONGLE_NEW: record(DONGLE_NAME, first="2026-12-21T10:00:00Z", last="2026-12-21T11:00:00Z")})
    assert device_catalog.rename_device(DONGLE_OLD, DONGLE_NEW) is True
    assert device_catalog.load_known_devices() == {DONGLE_NEW: record(
        DONGLE_NAME, first="2026-12-17T10:00:00Z", last="2026-12-21T12:00:00Z",
        detail=device_catalog.fingerprint_detail(DONGLE_NEW))}


def test_catalogo_corrompido_nao_e_tocado_pela_migracao():
    path = paths.known_devices_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("{quebrado", encoding="utf-8")
    assert device_catalog.rename_device(DONGLE_OLD, DONGLE_NEW) is False
    assert path.read_text(encoding="utf-8") == "{quebrado"


def test_troca_na_configuracao_nao_repete_o_controle():
    config = {"autolaunch_devices": [{"id": "a", "name": "A"}, {"id": "b", "name": "B"}],
              "button_mappings": {"a": SWAPPED},
              "applications": [{"name": "X", "autostart_devices": ["a", "b"]}]}
    rename_device_identity(config, "a", "b")
    assert config == {"autolaunch_devices": [{"id": "b", "name": "A"}],
                      "button_mappings": {"b": SWAPPED},
                      "applications": [{"name": "X", "autostart_devices": ["b"]}]}
