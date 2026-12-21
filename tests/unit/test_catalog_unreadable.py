"""Catálogo de controles conhecidos ilegível ou com estrutura errada nunca é perdido.

Code review da 1.0.0-beta.1: `_read_raw` devolvia ({}, corrompido=False) quando a
leitura falhava com OSError (EACCES, EIO) e quando o JSON era válido mas sem `devices` como objeto.
`record_devices` seguia e regravava o arquivo só com o controle recém-detectado, sem cópia
`.corrupt`: todos os outros controles conhecidos se perdiam.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from devices import catalog as device_catalog  # noqa: E402

PAD_A = {"id": "serial:AAA111", "name": "Pad A"}
PAD_B = {"id": "serial:BBB222", "name": "Pad B"}
NEW = {"id": "serial:NEW999", "name": "Novo"}


@pytest.fixture
def catalog(tmp_path, monkeypatch) -> Path:
    monkeypatch.setenv("HOME", str(tmp_path))
    path = device_catalog.catalog_path()
    assert str(path).startswith(str(tmp_path))
    return path


@pytest.mark.skipif(os.geteuid() == 0, reason="root lê o arquivo mesmo sem permissão")
def test_catalogo_ilegivel_nao_e_regravado(catalog):
    assert device_catalog.record_devices([PAD_A, PAD_B])
    original = catalog.read_bytes()
    catalog.chmod(0)
    try:
        assert device_catalog.record_devices([NEW]) is False
    finally:
        catalog.chmod(0o600)
    assert catalog.read_bytes() == original
    assert set(device_catalog.load_known_devices()) == {"serial:AAA111", "serial:BBB222"}


@pytest.mark.parametrize("content", [
    '[{"id": "serial:AAA111"}]',
    '{"version": 1, "devices": [{"id": "serial:AAA111"}]}',
    '"texto"',
])
def test_estrutura_errada_e_preservada_em_corrupt_antes_de_recriar(catalog, content):
    catalog.parent.mkdir(parents=True, exist_ok=True)
    catalog.write_text(content, encoding="utf-8")
    assert device_catalog.record_devices([NEW]) is True
    backup = catalog.with_name(catalog.name + ".corrupt")
    assert backup.read_text(encoding="utf-8") == content
    assert list(json.loads(catalog.read_text(encoding="utf-8"))["devices"]) == ["serial:NEW999"]


def test_catalogo_valido_vazio_continua_sem_copia(catalog):
    catalog.parent.mkdir(parents=True, exist_ok=True)
    catalog.write_text('{"version": 1, "devices": {}}', encoding="utf-8")
    assert device_catalog.record_devices([NEW]) is True
    assert not catalog.with_name(catalog.name + ".corrupt").exists()


def test_esquecer_com_catalogo_ilegivel_nao_grava(catalog):
    assert device_catalog.record_devices([PAD_A, PAD_B])
    original = catalog.read_bytes()
    if os.geteuid() != 0:
        catalog.chmod(0)
        try:
            assert device_catalog.forget_device("serial:AAA111") is False
        finally:
            catalog.chmod(0o600)
    assert catalog.read_bytes() == original
