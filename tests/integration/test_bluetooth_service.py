"""Testes de integração do `BluetoothService` com `FakeBluetoothTransport` e sysfs/rfkill isolados."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tests" / "support"))

from bluetooth_support import FakeBluetoothTransport, ManualScheduler  # noqa: E402
from devices.bluetooth import rfkill  # noqa: E402
from devices.bluetooth.rules import BatteryInfo, BluetoothSnapshot  # noqa: E402
from devices.bluetooth.service import BluetoothService  # noqa: E402
from devices.bluetooth.transport import TransportError  # noqa: E402


def _make_service(
    tmp_path: Path,
    transport: FakeBluetoothTransport,
    scheduler: ManualScheduler | None = None,
    *,
    rfkill_events: bytes = b"",
):
    sched = scheduler or ManualScheduler()
    sys_root = tmp_path / "power_supply"
    sys_root.mkdir(exist_ok=True)
    rfkill_file = tmp_path / "rfkill"
    rfkill_file.write_bytes(rfkill_events)
    snapshots: list[BluetoothSnapshot] = []
    service = BluetoothService(
        transport,
        on_change=snapshots.append,
        call_soon=sched.call_soon,
        set_timer=sched.set_timer,
        cancel_timer=sched.cancel_timer,
        sys_root=sys_root,
        rfkill_path=rfkill_file,
    )
    return service, sched, snapshots, sys_root, rfkill_file


def test_modo_passivo_nao_inicia_busca_e_timeout_de_30s_encerra_busca(tmp_path):
    pad = FakeBluetoothTransport.make_device(
        "0A:1B:2C:3D:4E:5F", "DualSense", icon="input-gaming", paired=True
    )
    transport = FakeBluetoothTransport(devices=[pad])
    service, sched, _snapshots, _sys_root, _rfkill = _make_service(tmp_path, transport)

    snap = service.start()
    assert snap.available is True
    assert snap.adapter is not None and not snap.adapter.discovering
    assert ("start_discovery", "/org/bluez/hci0") not in transport.calls
    assert [d.fastpad_id for d in snap.devices] == ["bluetooth:0a:1b:2c:3d:4e:5f"]

    service.start_discovery()
    assert service.snapshot.adapter.discovering is True

    # Após 29,9 s ainda está buscando; aos 30,0 s encerra automaticamente.
    sched.advance(29_900)
    assert service.snapshot.adapter.discovering is True
    sched.advance(100)
    assert service.snapshot.adapter.discovering is False
    assert ("stop_discovery", "/org/bluez/hci0") in transport.calls

    service.close()
    assert sched.active_timer_count == 0
    assert transport.closed is True


def test_pair_and_connect_pausa_busca_marca_trusted_e_rele_bateria_sysfs_apos_1500ms(tmp_path):
    pad = FakeBluetoothTransport.make_device(
        "0A:1B:2C:3D:4E:5F", "DualSense Wireless Controller", icon="input-gaming"
    )
    headset = FakeBluetoothTransport.make_device(
        "AA:BB:CC:DD:EE:10", "WH-1000XM5", icon="audio-headset", paired=True, battery_percent=80
    )
    transport = FakeBluetoothTransport(devices=[pad, headset])
    transport.defer_operations.add("connect")
    service, sched, _snapshots, sys_root, _rfkill = _make_service(tmp_path, transport)
    service.start()
    service.start_discovery()
    assert service.snapshot.adapter.discovering is True

    # Inicia pareamento+conexão do controle enquanto a busca estava ativa:
    # deve parar a busca ANTES de Pair/Trusted/Connect e marcar busy_action="connecting".
    service.pair_and_connect("0A:1B:2C:3D:4E:5F")
    op_names = [call[0] for call in transport.calls]
    stop_idx = op_names.index("stop_discovery")
    pair_idx = op_names.index("pair")
    trust_idx = op_names.index("set_trusted")
    assert stop_idx < pair_idx < trust_idx
    pad_snap = next(d for d in service.snapshot.devices if d.address == "0A:1B:2C:3D:4E:5F")
    assert pad_snap.busy_action == "connecting"

    # Connect conclui, mas o driver HID do kernel só cria o nó power_supply 800 ms depois.
    transport.flush_next_pending()
    pad_snap = next(d for d in service.snapshot.devices if d.address == "0A:1B:2C:3D:4E:5F")
    assert pad_snap.connected is True and pad_snap.trusted is True and pad_snap.paired is True
    assert pad_snap.busy_action is None
    assert pad_snap.battery is None  # sem 0% falso antes do nó existir!

    sched.advance(800)
    batt_dir = sys_root / "ps-controller-battery-0a:1b:2c:3d:4e:5f"
    batt_dir.mkdir()
    (batt_dir / "type").write_text("Battery\n", encoding="utf-8")
    (batt_dir / "capacity").write_text("70\n", encoding="utf-8")
    (batt_dir / "status").write_text("Charging\n", encoding="utf-8")

    # Aos 1.500 ms pós-conexão, o timer de retry lê a bateria recém-criada no sysfs.
    sched.advance(700)
    pad_snap = next(d for d in service.snapshot.devices if d.address == "0A:1B:2C:3D:4E:5F")
    assert pad_snap.battery == BatteryInfo(percent=70, charging=True, source="sysfs")

    # Fone Bluetooth conectado usa Battery1.Percentage quando não tem nó no sysfs.
    transport.defer_operations.clear()
    service.connect("AA:BB:CC:DD:EE:10")
    audio_snap = next(d for d in service.devices("audio") if d.address == "AA:BB:CC:DD:EE:10")
    assert audio_snap.connected is True
    assert audio_snap.battery == BatteryInfo(percent=80, charging=None, source="bluez")
    service.close()


def test_tres_modos_de_pairing_request_confirm_pin_e_display_only(tmp_path):
    kbd = FakeBluetoothTransport.make_device("AA:BB:CC:DD:EE:01", "Keychron K2", icon="input-keyboard")
    pad_pin = FakeBluetoothTransport.make_device("AA:BB:CC:DD:EE:02", "Retro Pad", icon="input-gaming")
    pad_ssp = FakeBluetoothTransport.make_device("AA:BB:CC:DD:EE:03", "Modern Pad", icon="input-gaming")
    transport = FakeBluetoothTransport(devices=[kbd, pad_pin, pad_ssp])
    transport.set_pairing_prompt("AA:BB:CC:DD:EE:01", "display_only", secret_kind="pin", code="482910")
    transport.set_pairing_prompt(
        "AA:BB:CC:DD:EE:02", "input_secret", secret_kind="pin", expected_secret="0000"
    )
    transport.set_pairing_prompt("AA:BB:CC:DD:EE:03", "confirm", secret_kind="passkey", code="123456")

    service, _sched, _snapshots, _sys_root, _rfkill = _make_service(tmp_path, transport)
    service.start()

    # 1. display_only: cancelar chama CancelPairing e libera o dispositivo; digitar no teclado conclui
    service.pair_and_connect("AA:BB:CC:DD:EE:01")
    req = service.snapshot.pairing_request
    assert req is not None and req.mode == "display_only" and req.code == "482910"
    service.respond_pairing(req.request_id, accepted=False)
    assert ("cancel_pairing", "/org/bluez/hci0/dev_AA_BB_CC_DD_EE_01") in transport.calls
    assert service.snapshot.pairing_request is None
    assert next(d for d in service.snapshot.devices if d.address == "AA:BB:CC:DD:EE:01").busy_action is None
    transport.pending_ops.clear()

    service.pair_and_connect("AA:BB:CC:DD:EE:01")
    req = service.snapshot.pairing_request
    assert req is not None and req.mode == "display_only" and req.code == "482910"
    transport.flush_next_pending()
    assert service.snapshot.pairing_request is None
    assert next(d for d in service.snapshot.devices if d.address == "AA:BB:CC:DD:EE:01").connected

    # 2. input_secret: PIN errado gera AUTH_FAILED; PIN certo pareia e conecta
    service.pair_and_connect("AA:BB:CC:DD:EE:02")
    req = service.snapshot.pairing_request
    assert req is not None and req.mode == "input_secret" and req.secret_kind == "pin"
    service.respond_pairing(req.request_id, accepted=True, secret="9999")
    assert service.snapshot.last_error is not None
    assert service.snapshot.last_error.code == "AUTH_FAILED"

    service.pair_and_connect("AA:BB:CC:DD:EE:02")
    req = service.snapshot.pairing_request
    service.respond_pairing(req.request_id, accepted=True, secret="0000")
    assert service.snapshot.last_error is None
    assert next(d for d in service.snapshot.devices if d.address == "AA:BB:CC:DD:EE:02").connected

    # 3. confirm: aceitar conclui pareamento e conexão
    service.pair_and_connect("AA:BB:CC:DD:EE:03")
    req = service.snapshot.pairing_request
    assert req is not None and req.mode == "confirm" and req.code == "123456"
    service.respond_pairing(req.request_id, accepted=True)
    assert next(d for d in service.snapshot.devices if d.address == "AA:BB:CC:DD:EE:03").connected
    service.close()


def test_rfkill_hard_block_soft_block_sem_adaptador_e_servico_indisponivel(tmp_path):
    # 1. Serviço D-Bus indisponível -> degradação limpa sem levantar exceção
    unavailable_transport = FakeBluetoothTransport(
        start_error=TransportError("org.freedesktop.DBus.Error.ServiceUnknown", "no bluez")
    )
    service, _sched, _snaps, _sys, _rf = _make_service(tmp_path, unavailable_transport)
    snap = service.start()
    assert snap.available is False and snap.unavailable_code == "SERVICE_UNAVAILABLE"
    service.close()

    # 2. Sem adaptador Bluetooth na máquina
    no_adapter_transport = FakeBluetoothTransport(adapter=None)
    service, _sched, _snaps, _sys, _rf = _make_service(tmp_path, no_adapter_transport)
    snap = service.start()
    assert snap.available is True and snap.adapter is None and snap.unavailable_code == "NO_ADAPTER"
    service.start_discovery()
    assert service.snapshot.last_error.code == "NO_ADAPTER"
    service.close()

    # 3. Hard-block em /dev/rfkill impede ligar o adaptador com erro específico
    off_adapter = FakeBluetoothTransport().adapter
    off_adapter = off_adapter.__class__(
        path=off_adapter.path,
        address=off_adapter.address,
        name=off_adapter.name,
        powered=False,
        discovering=False,
    )
    hard_bytes = rfkill.RFKILL_EVENT_STRUCT.pack(0, rfkill.RFKILL_TYPE_BLUETOOTH, rfkill.RFKILL_OP_ADD, 0, 1)
    hard_transport = FakeBluetoothTransport(adapter=off_adapter)
    service, _sched, _snaps, _sys, rfkill_file = _make_service(
        tmp_path, hard_transport, rfkill_events=hard_bytes
    )
    service.start()
    service.set_powered(True)
    assert service.snapshot.last_error.code == "RFKILL_HARD_BLOCKED"
    assert ("set_powered", "/org/bluez/hci0", True) not in hard_transport.calls

    # 4. Soft-block é desbloqueado antes de enviar Powered=True ao BlueZ
    rfkill_file.write_bytes(
        rfkill.RFKILL_EVENT_STRUCT.pack(0, rfkill.RFKILL_TYPE_BLUETOOTH, rfkill.RFKILL_OP_ADD, 1, 0)
    )
    service.set_powered(True)
    assert service.snapshot.adapter.powered is True
    assert ("set_powered", "/org/bluez/hci0", True) in hard_transport.calls
    service.close()


def test_disconnect_e_remove_device(tmp_path):
    pad = FakeBluetoothTransport.make_device(
        "0A:1B:2C:3D:4E:5F", "DualSense", icon="input-gaming", paired=True, trusted=True, connected=True
    )
    transport = FakeBluetoothTransport(devices=[pad])
    service, _sched, _snaps, _sys, _rf = _make_service(tmp_path, transport)
    service.start()

    service.disconnect("0A:1B:2C:3D:4E:5F")
    dev = service.snapshot.devices[0]
    assert dev.connected is False and dev.paired is True

    service.remove_device("0A:1B:2C:3D:4E:5F")
    assert service.snapshot.devices == ()
    service.close()


def test_set_ssp_workaround_atualiza_snapshot_e_trata_recusa_de_autenticacao(tmp_path):
    import time

    unit_file = tmp_path / "fastpad-bt-ssp.service"
    allow = True

    def _toggler(enabled: bool):
        if not allow:
            return False, "PERMISSION_DENIED", "dismissed"
        if enabled:
            unit_file.write_text("[Unit]\n", encoding="utf-8")
        else:
            unit_file.unlink(missing_ok=True)
        return True, None, ""

    transport = FakeBluetoothTransport()
    sched = ManualScheduler()
    service = BluetoothService(
        transport,
        call_soon=sched.call_soon,
        set_timer=sched.set_timer,
        cancel_timer=sched.cancel_timer,
        sys_root=tmp_path / "power_supply",
        rfkill_path=tmp_path / "rfkill",
        ssp_unit_path=unit_file,
        ssp_toggler=_toggler,
    )
    (tmp_path / "power_supply").mkdir()
    (tmp_path / "rfkill").write_bytes(b"")

    snap = service.start()
    assert snap.ssp_workaround_enabled is False

    service.set_ssp_workaround(True)
    deadline = time.monotonic() + 2.0
    while service.snapshot.ssp_workaround_busy and time.monotonic() < deadline:
        time.sleep(0.01)
    assert service.snapshot.ssp_workaround_enabled is True
    assert unit_file.is_file()

    # Se o usuário cancelar a senha do Polkit ao tentar desligar, mantém o estado anterior e expõe o erro.
    allow = False
    service.set_ssp_workaround(False)
    deadline = time.monotonic() + 2.0
    while service.snapshot.ssp_workaround_busy and time.monotonic() < deadline:
        time.sleep(0.01)
    assert service.snapshot.ssp_workaround_enabled is True
    assert service.snapshot.last_error is not None
    assert service.snapshot.last_error.code == "PERMISSION_DENIED"
    service.close()


def test_buscar_duas_vezes_seguidas_mantem_uma_busca_com_prazo(tmp_path):
    transport = FakeBluetoothTransport()
    transport.defer_operations.add("start_discovery")
    service, sched, _snapshots, _sys_root, _rfkill = _make_service(tmp_path, transport)
    service.start()
    service.start_discovery()
    service.start_discovery()                       # antes de o BlueZ responder
    assert [call[0] for call in transport.calls].count("start_discovery") == 1
    transport.flush_next_pending()
    assert service.snapshot.adapter.discovering and service.snapshot.last_error is None
    sched.advance(30_000)
    assert not service.snapshot.adapter.discovering
    service.close()


def test_busca_ja_em_andamento_nao_perde_o_prazo_nem_mostra_erro(tmp_path):
    transport = FakeBluetoothTransport()
    service, sched, _snapshots, _sys_root, _rfkill = _make_service(tmp_path, transport)
    service.start()
    service.start_discovery()
    transport.next_errors["start_discovery"] = TransportError("org.bluez.Error.InProgress", "")
    service.start_discovery()
    assert service.snapshot.last_error is None
    sched.advance(30_000)
    assert not service.snapshot.adapter.discovering
    service.close()
