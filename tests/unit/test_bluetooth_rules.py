"""Testes unitários das regras puras de domínio do Bluetooth (`devices.bluetooth.rules`)."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from devices.bluetooth import rules  # noqa: E402


# --- endereços, nomes e identidade FastPad ---------------------------------------------------------
@pytest.mark.parametrize(
    "raw, expected",
    [
        ("0a:1b:2c:3d:4e:5f", "0A:1B:2C:3D:4E:5F"),
        ("0A-1B-2C-3D-4E-5F", "0A:1B:2C:3D:4E:5F"),
        ("0a_1b_2c_3d_4e_5f", "0A:1B:2C:3D:4E:5F"),
        ("  aa:bb:cc:dd:ee:ff ", "AA:BB:CC:DD:EE:FF"),
        ("", ""),
        ("0005:054C:09CC", ""),
        ("not-a-mac", ""),
    ],
)
def test_normaliza_endereco_mac(raw, expected):
    assert rules.normalize_address(raw) == expected


def test_extrai_mac_de_nomes_do_kernel_sem_confundir_ids_hid():
    assert rules.extract_address("ps-controller-battery-0a:1b:2c:3d:4e:5f") == "0A:1B:2C:3D:4E:5F"
    assert rules.extract_address("sony_controller_battery_aa_bb_cc_dd_ee_11") == "AA:BB:CC:DD:EE:11"
    assert rules.extract_address("hid-0005:054C:09CC.0007-battery") == ""


def test_fastpad_id_bate_com_formato_do_identity_so_para_controles():
    assert rules.fastpad_device_id("0A:1B:2C:3D:4E:5F", "gamepad") == "bluetooth:0a:1b:2c:3d:4e:5f"
    assert rules.fastpad_device_id("0A:1B:2C:3D:4E:5F", "audio") is None
    assert rules.fastpad_device_id("0A:1B:2C:3D:4E:5F", "keyboard") is None
    assert rules.fastpad_device_id("invalido", "gamepad") is None


def test_detecta_beacon_anonimo_cujo_alias_e_o_proprio_mac():
    assert rules.has_real_name("", "AA-BB-CC-DD-EE-FF", "AA:BB:CC:DD:EE:FF") is False
    assert rules.has_real_name(None, "AA:BB:CC:DD:EE:FF", "AA:BB:CC:DD:EE:FF") is False
    assert rules.display_name("", "AA-BB-CC-DD-EE-FF", "aa:bb:cc:dd:ee:ff") == "AA:BB:CC:DD:EE:FF"

    assert rules.has_real_name("Wireless Controller", "AA-BB-CC-DD-EE-FF", "AA:BB:CC:DD:EE:FF") is True
    assert rules.display_name("Wireless Controller", "AA-BB-CC-DD-EE-FF", "AA:BB:CC:DD:EE:FF") == "Wireless Controller"

    # Se o usuário renomeou o Alias no BlueZ, o Alias prevalece sobre Name.
    assert rules.display_name("Wireless Controller", "DualSense Sala", "AA:BB:CC:DD:EE:FF") == "DualSense Sala"


# --- classificação multi-periféricos ---------------------------------------------------------------
@pytest.mark.parametrize(
    "kwargs, expected",
    [
        # Ícones explícitos do BlueZ
        ({"icon": "input-gaming"}, "gamepad"),
        ({"icon": "audio-headset"}, "audio"),
        ({"icon": "audio-headphones"}, "audio"),
        ({"icon": "audio-card"}, "audio"),
        ({"icon": "input-keyboard"}, "keyboard"),
        ({"icon": "input-mouse"}, "mouse"),
        # Class of Device (24 bits)
        ({"device_class": 0x002508}, "gamepad"),   # Major 0x05 Peripheral, Minor Gamepad (DS4/DualSense)
        ({"device_class": 0x002504}, "gamepad"),   # Major 0x05 Peripheral, Minor Joystick
        ({"device_class": 0x002540}, "keyboard"),  # Major 0x05 Peripheral, Keyboard
        ({"device_class": 0x002580}, "mouse"),     # Major 0x05 Peripheral, Pointing
        ({"device_class": 0x240404}, "audio"),     # Major 0x04 Audio/Video, Wearable Headset
        ({"device_class": 0x240418}, "audio"),     # Major 0x04 Audio/Video, Headphones
        ({"device_class": 0x240414}, "audio"),     # Major 0x04 Audio/Video, Loudspeaker
        # Appearance BLE (16 bits)
        ({"appearance": 0x03C4}, "gamepad"),
        ({"appearance": 0x03C3}, "gamepad"),
        ({"appearance": 0x03C1}, "keyboard"),
        ({"appearance": 0x03C2}, "mouse"),
        ({"appearance": 0x0942}, "audio"),         # BLE Wearable Headset
        ({"appearance": 0x0841}, "audio"),         # BLE Standalone Speaker
        # UUIDs quando o dispositivo ainda não expôs Icon/Class/Appearance completos
        ({"uuids": ["00001812-0000-1000-8000-00805f9b34fb"], "name": "8BitDo Pro 2"}, "gamepad"),
        ({"uuids": ["00001124-0000-1000-8000-00805f9b34fb"], "name": "Keychron Keyboard"}, "keyboard"),
        ({"uuids": ["00001812-0000-1000-8000-00805f9b34fb"], "name": "MX Master Mouse"}, "mouse"),
        ({"uuids": ["0000110b-0000-1000-8000-00805f9b34fb"]}, "audio"),  # A2DP Sink
        ({"uuids": ["0000111e-0000-1000-8000-00805f9b34fb"]}, "audio"),  # HFP Handsfree
        ({"uuids": ["0000184e-0000-1000-8000-00805f9b34fb"]}, "audio"),  # LE Audio
        # Celular ou computador vizinho anunciando Audio Source/Gateway NÃO vira fone de ouvido
        ({"icon": "phone", "device_class": 0x5A020C,
          "uuids": ["0000110a-0000-1000-8000-00805f9b34fb", "0000111f-0000-1000-8000-00805f9b34fb"]}, "other"),
        ({"uuids": ["0000110a-0000-1000-8000-00805f9b34fb", "0000111f-0000-1000-8000-00805f9b34fb"]}, "other"),
        # Beacon BLE sem pistas
        ({}, "other"),
    ],
)
def test_classifica_perifericos_pelas_quatro_pistas_do_bluez(kwargs, expected):
    assert rules.classify_device(**kwargs) == expected


# --- fusão de bateria sem 0% falso -----------------------------------------------------------------
def test_fusao_de_bateria_prefere_sysfs_e_nunca_inventa_zero_falso():
    sysfs_charging = rules.BatteryInfo(percent=75, charging=True, source="sysfs")
    assert rules.merge_battery(sysfs_charging, 70, connected=True) == sysfs_charging

    # Sem sysfs (ex.: fone Bluetooth via PipeWire/Battery1), usa Battery1.Percentage.
    assert rules.merge_battery(None, 80, connected=True) == rules.BatteryInfo(
        percent=80, charging=None, source="bluez"
    )

    # Sem telemetria em nenhuma fonte -> None (nunca 0%).
    assert rules.merge_battery(None, None, connected=True) is None
    assert rules.merge_battery(None, -1, connected=True) is None
    assert rules.merge_battery(None, 120, connected=True) is None
    assert rules.merge_battery(None, False, connected=True) is None  # bool não conta como 0%

    # Desconectado ignora porcentagem residual cacheada pelo BlueZ.
    assert rules.merge_battery(sysfs_charging, 80, connected=False) is None

    # 0% real quando conectado e explicitamente reportado continua válido.
    assert rules.merge_battery(None, 0, connected=True) == rules.BatteryInfo(
        percent=0, charging=None, source="bluez"
    )


# --- ordenação e os 5 modos de filtro --------------------------------------------------------------
def _sample_devices():
    beacon = rules.build_device(
        path="/org/bluez/hci0/dev_AA_BB_CC_DD_EE_01",
        address="AA:BB:CC:DD:EE:01",
        alias="AA-BB-CC-DD-EE-01",
        rssi=-40,
    )
    clone_named = rules.build_device(
        path="/org/bluez/hci0/dev_AA_BB_CC_DD_EE_02",
        address="AA:BB:CC:DD:EE:02",
        name="Clone GameBox",
        rssi=-55,
    )
    paired_other = rules.build_device(
        path="/org/bluez/hci0/dev_AA_BB_CC_DD_EE_03",
        address="AA:BB:CC:DD:EE:03",
        name="Paired Dongle",
        paired=True,
    )
    avail_speaker = rules.build_device(
        path="/org/bluez/hci0/dev_AA_BB_CC_DD_EE_04",
        address="AA:BB:CC:DD:EE:04",
        name="JBL Go",
        icon="audio-card",
        rssi=-60,
    )
    avail_pad_far = rules.build_device(
        path="/org/bluez/hci0/dev_AA_BB_CC_DD_EE_05",
        address="AA:BB:CC:DD:EE:05",
        name="8BitDo Far",
        icon="input-gaming",
        rssi=-80,
    )
    avail_pad_near = rules.build_device(
        path="/org/bluez/hci0/dev_AA_BB_CC_DD_EE_06",
        address="AA:BB:CC:DD:EE:06",
        name="8BitDo Near",
        icon="input-gaming",
        rssi=-45,
    )
    connected_headset = rules.build_device(
        path="/org/bluez/hci0/dev_AA_BB_CC_DD_EE_07",
        address="AA:BB:CC:DD:EE:07",
        name="WH-1000XM5",
        icon="audio-headset",
        paired=True,
        connected=True,
        bluez_battery_percent=90,
    )
    connected_pad = rules.build_device(
        path="/org/bluez/hci0/dev_AA_BB_CC_DD_EE_08",
        address="AA:BB:CC:DD:EE:08",
        name="DualSense",
        icon="input-gaming",
        paired=True,
        connected=True,
        sysfs_battery=rules.BatteryInfo(65, False, "sysfs"),
    )
    keyboard = rules.build_device(
        path="/org/bluez/hci0/dev_AA_BB_CC_DD_EE_09",
        address="AA:BB:CC:DD:EE:09",
        name="Keychron K2",
        icon="input-keyboard",
        rssi=-50,
    )
    return [
        beacon,
        clone_named,
        paired_other,
        avail_speaker,
        avail_pad_far,
        avail_pad_near,
        connected_headset,
        connected_pad,
        keyboard,
    ]


def test_ordenacao_prioriza_conectados_pareados_tipo_e_rssi():
    ordered = rules.sort_devices(_sample_devices())
    assert [d.name for d in ordered] == [
        "DualSense",         # conectado, controle
        "WH-1000XM5",        # conectado, áudio
        "Paired Dongle",     # pareado (mesmo sendo "other")
        "8BitDo Near",       # disponível, controle, RSSI -45
        "8BitDo Far",        # disponível, controle, RSSI -80
        "JBL Go",            # disponível, áudio
        "Keychron K2",       # disponível, teclado
        "Clone GameBox",     # disponível, outro com nome
        "AA:BB:CC:DD:EE:01", # disponível, beacon sem nome
    ]


def test_cinco_modos_de_filtro():
    devices = _sample_devices()
    assert [d.name for d in rules.filter_devices(devices, "peripherals")] == [
        "DualSense",
        "WH-1000XM5",
        "Paired Dongle",
        "8BitDo Near",
        "8BitDo Far",
        "JBL Go",
        "Keychron K2",
    ]
    assert [d.name for d in rules.filter_devices(devices, "gamepads")] == [
        "DualSense",
        "8BitDo Near",
        "8BitDo Far",
    ]
    assert [d.name for d in rules.filter_devices(devices, "audio")] == [
        "WH-1000XM5",
        "JBL Go",
    ]
    assert [d.name for d in rules.filter_devices(devices, "all_named")] == [
        "DualSense",
        "WH-1000XM5",
        "Paired Dongle",
        "8BitDo Near",
        "8BitDo Far",
        "JBL Go",
        "Keychron K2",
        "Clone GameBox",
    ]
    assert len(rules.filter_devices(devices, "all")) == 9


# --- política de segurança do AuthorizeService e erros D-Bus ---------------------------------------
@pytest.mark.parametrize(
    "uuid, allowed",
    [
        ("00001124-0000-1000-8000-00805f9b34fb", True),   # HID
        ("00001812-0000-1000-8000-00805f9b34fb", True),   # HOGP
        ("0000110b-0000-1000-8000-00805f9b34fb", True),   # A2DP Sink
        ("0000110e-0000-1000-8000-00805f9b34fb", True),   # AVRCP
        ("0000111e-0000-1000-8000-00805f9b34fb", True),   # HFP
        ("0000184e-0000-1000-8000-00805f9b34fb", True),   # LE Audio
        ("00001105-0000-1000-8000-00805f9b34fb", False),  # OBEX Object Push
        ("00001106-0000-1000-8000-00805f9b34fb", False),  # OBEX File Transfer
        ("00001115-0000-1000-8000-00805f9b34fb", False),  # PANU Network
        ("00001103-0000-1000-8000-00805f9b34fb", False),  # DUN
        ("00001101-0000-1000-8000-00805f9b34fb", False),  # SPP serial
    ],
)
def test_authorize_service_so_aprova_perfis_seguros_em_dispositivos_confiaveis_ou_acionados(uuid, allowed):
    assert rules.is_safe_service_uuid(uuid) is allowed
    assert rules.can_auto_authorize_service(uuid, trusted=True, user_initiated=False) is allowed
    assert rules.can_auto_authorize_service(uuid, trusted=False, user_initiated=True) is allowed
    # Dispositivo desconhecido não acionado pelo usuário nunca é auto-autorizado.
    assert rules.can_auto_authorize_service(uuid, trusted=False, user_initiated=False) is False


def test_traduz_erros_do_dbus_e_bluez_em_codigos_semanticos():
    assert rules.classify_dbus_error("org.bluez.Error.Failed", rfkill_hard_blocked=True) == "RFKILL_HARD_BLOCKED"
    assert rules.classify_dbus_error("org.freedesktop.DBus.Error.ServiceUnknown") == "SERVICE_UNAVAILABLE"
    assert rules.classify_dbus_error("org.bluez.Error.NotReady", adapter_powered=False) == "ADAPTER_OFF"
    assert rules.classify_dbus_error("org.bluez.Error.AuthenticationFailed", "PIN wrong") == "AUTH_FAILED"
    assert rules.classify_dbus_error("org.freedesktop.DBus.Error.NoReply") == "TIMEOUT"
    assert rules.classify_dbus_error("org.bluez.Error.InProgress") == "BUSY"
    assert rules.classify_dbus_error("org.bluez.Error.Failed", "Host is down") == "FAILED"


def test_parse_btmgmt_info_extrai_indices_e_flags_ignorando_secao_configuration():
    sample = """\
Index list with 2 items
hci0:\tPrimary controller
\taddr AA:BB:CC:DD:EE:00 version 11 manufacturer 2 class 0x7c010c
\tsupported settings: powered connectable discoverable bondable ssp br/edr le secure-conn
\tcurrent settings: powered bondable ssp br/edr le secure-conn
\tname FastPad-Host
hci0:\tConfiguration options
\tsupported options: public-address
\tmissing options:
hci1:\tPrimary controller
\taddr 0A:1B:2C:3D:4E:5F version 9 manufacturer 10 class 0x000000
\tsupported settings: powered bondable ssp br/edr
\tcurrent settings: bondable br/edr
"""
    parsed = rules.parse_btmgmt_info(sample)
    assert len(parsed) == 2
    assert parsed[0].index == 0 and parsed[0].name == "hci0"
    assert parsed[0].address == "AA:BB:CC:DD:EE:00"
    assert parsed[0].powered is True and parsed[0].ssp_enabled is True and parsed[0].sc_enabled is True
    assert parsed[1].index == 1 and parsed[1].powered is False and parsed[1].ssp_enabled is False
    assert rules.adapter_index_from_path("/org/bluez/hci0") == 0
    assert rules.adapter_index_from_path("hci12") == 12
    assert rules.adapter_index_from_path("/org/bluez/invalid") is None
