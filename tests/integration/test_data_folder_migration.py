"""Migração da pasta de dados de antes do nome FastPad (`~/.config/controller-launcher` → `~/.config/fastpad`).

Cada teste roda com um `HOME` próprio: nenhuma pasta real é lida ou gravada."""
from __future__ import annotations

import argparse
import logging
import stat
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

import paths  # noqa: E402
from config import store  # noqa: E402

CONFIG = '{"config_version": 13, "applications": [{"name": "Steam"}]}'
DEVICES = '{"devices": {"serial:abc": {"name": "8BitDo"}}}'


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    return tmp_path


def make_legacy(home: Path) -> Path:
    old = home / ".config" / "controller-launcher"
    old.mkdir(parents=True, mode=0o700)
    for name, text in (("config.json", CONFIG), ("known_devices.json", DEVICES)):
        (old / name).write_text(text, encoding="utf-8")
        (old / name).chmod(0o600)
    return old


def snapshot(folder: Path) -> dict:
    return {path.relative_to(folder): (path.read_bytes(), stat.S_IMODE(path.stat().st_mode))
            for path in sorted(folder.rglob("*")) if path.is_file()}


def snapshot_modes(folder: Path) -> dict:
    return {path.relative_to(folder): (path.stat().st_size, stat.S_IMODE(path.stat().st_mode))
            for path in sorted(folder.rglob("*")) if path.is_file()}


def leftovers(home: Path) -> list[str]:
    return [path.name for path in (home / ".config").iterdir() if path.name.startswith(".fastpad-migration-")]


def test_copia_a_pasta_antiga_com_as_mesmas_permissoes_e_a_mantem(home):
    old = make_legacy(home)
    before = snapshot(old)

    level, message = store.migrate_legacy_folder()

    new = home / ".config" / "fastpad"
    assert paths.config_dir() == new
    assert level == logging.INFO and str(new) in message
    assert snapshot(new) == before                                   # conteúdo e modo 0600
    assert stat.S_IMODE(new.stat().st_mode) == 0o700
    assert snapshot(old) == before                                   # a antiga fica intacta
    assert leftovers(home) == []
    assert store.ConfigStore().path == new / "config.json"


def test_nao_sobrescreve_quando_a_pasta_nova_ja_existe(home):
    old = make_legacy(home)
    new = home / ".config" / "fastpad"
    new.mkdir()
    (new / "config.json").write_text('{"applications": []}', encoding="utf-8")
    before_old, before_new = snapshot(old), snapshot(new)

    assert store.migrate_legacy_folder() is None
    assert snapshot(new) == before_new
    assert snapshot(old) == before_old


def test_segunda_partida_nao_copia_de_novo(home):
    make_legacy(home)
    store.migrate_legacy_folder()
    (home / ".config" / "fastpad" / "config.json").write_text('{"applications": []}', encoding="utf-8")

    assert store.migrate_legacy_folder() is None
    assert (home / ".config" / "fastpad" / "config.json").read_text(encoding="utf-8") == '{"applications": []}'


def test_erro_no_meio_da_copia_nao_deixa_pasta_nova_pela_metade(home):
    old = make_legacy(home)
    (old / "known_devices.json").chmod(0)                            # o segundo arquivo não pode ser lido
    before = snapshot_modes(old)

    level, message = store.migrate_legacy_folder()

    assert level == logging.WARNING and "known_devices.json" in message
    assert not (home / ".config" / "fastpad").exists()
    assert leftovers(home) == []
    assert snapshot_modes(old) == before                             # a antiga não foi tocada
    (old / "known_devices.json").chmod(0o600)
    assert store.migrate_legacy_folder()[0] == logging.INFO          # na partida seguinte, copia
    assert snapshot(home / ".config" / "fastpad") == snapshot(old)


def test_sem_a_pasta_antiga_nada_e_criado(home):
    assert store.migrate_legacy_folder() is None
    assert not (home / ".config").exists()


@pytest.mark.parametrize("module_name", ["monitor_main", "config_main"])
def test_monitor_e_configurador_migram_antes_de_ler_a_configuracao(home, monkeypatch, module_name):
    make_legacy(home)
    module = __import__(module_name)
    seen = []

    def stop_at_parse(self, args=None, namespace=None):
        seen.append((home / ".config" / "fastpad" / "config.json").is_file())
        raise SystemExit(0)

    monkeypatch.setattr(argparse.ArgumentParser, "parse_args", stop_at_parse)
    monkeypatch.setattr(sys, "argv", [module_name])
    with pytest.raises(SystemExit):
        module.main()
    assert seen == [True]
