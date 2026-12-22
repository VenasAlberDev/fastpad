"""Testes unitários de leitura e desbloqueio `/dev/rfkill` (`devices.bluetooth.rfkill`)."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from devices.bluetooth import rfkill  # noqa: E402

RFKILL_TYPE_WLAN = 1


def _pack(idx: int, rtype: int, op: int, soft: int, hard: int) -> bytes:
    return rfkill.RFKILL_EVENT_STRUCT.pack(idx, rtype, op, soft, hard)


def test_le_estado_soft_e_hard_ignorando_wlan_e_switches_removidos(tmp_path):
    dev = tmp_path / "rfkill"
    dev.write_bytes(
        b"".join(
            [
                # Wi-Fi bloqueado por hardware não afeta Bluetooth
                _pack(0, RFKILL_TYPE_WLAN, rfkill.RFKILL_OP_ADD, 1, 1),
                # Adaptador BT antigo adicionado e depois removido
                _pack(1, rfkill.RFKILL_TYPE_BLUETOOTH, rfkill.RFKILL_OP_ADD, 0, 1),
                _pack(1, rfkill.RFKILL_TYPE_BLUETOOTH, rfkill.RFKILL_OP_DEL, 0, 1),
                # Adaptador BT atual adicionado soft-blocked e depois alterado
                _pack(2, rfkill.RFKILL_TYPE_BLUETOOTH, rfkill.RFKILL_OP_ADD, 1, 0),
            ]
        )
    )
    assert rfkill.read_bluetooth_rfkill(dev) == rfkill.RfkillState(
        soft_blocked=True, hard_blocked=False
    )

    dev.write_bytes(
        b"".join(
            [
                _pack(2, rfkill.RFKILL_TYPE_BLUETOOTH, rfkill.RFKILL_OP_ADD, 1, 0),
                _pack(2, rfkill.RFKILL_TYPE_BLUETOOTH, rfkill.RFKILL_OP_CHANGE, 0, 0),
            ]
        )
    )
    assert rfkill.read_bluetooth_rfkill(dev) == rfkill.RfkillState(
        soft_blocked=False, hard_blocked=False
    )


def test_unblock_bluetooth_soft_escreve_evento_change_all_correto(tmp_path):
    dev = tmp_path / "rfkill"
    dev.write_bytes(b"")
    assert rfkill.unblock_bluetooth_soft(dev) is True

    written = dev.read_bytes()
    assert len(written) == rfkill.RFKILL_EVENT_STRUCT.size
    assert rfkill.RFKILL_EVENT_STRUCT.unpack(written) == (
        0,
        rfkill.RFKILL_TYPE_BLUETOOTH,
        rfkill.RFKILL_OP_CHANGE_ALL,
        0,
        0,
    )


def test_ausencia_de_dev_rfkill_degrada_sem_excecao(tmp_path):
    missing = tmp_path / "nao_existe"
    assert rfkill.read_bluetooth_rfkill(missing) == rfkill.RfkillState()
    assert rfkill.unblock_bluetooth_soft(missing) is False
