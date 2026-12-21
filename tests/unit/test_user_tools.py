"""Programas do desktop chamados pelas telas, que saíram do configurador para `system/`."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from system import user_tools  # noqa: E402


@pytest.fixture
def started(monkeypatch):
    calls = []
    monkeypatch.setattr(user_tools.subprocess, "Popen", lambda cmd, **_kw: calls.append(cmd) or "processo")
    return calls


def test_abrir_pasta_cria_a_que_falta(tmp_path, started):
    folder = tmp_path / "estado" / "logs"
    user_tools.open_folder(folder)
    assert folder.is_dir() and started == [["xdg-open", str(folder)]]


def test_abrir_pasta_sem_xdg_open_avisa_quem_chamou(tmp_path, monkeypatch):
    def missing(*_args, **_kw):
        raise FileNotFoundError("xdg-open")
    monkeypatch.setattr(user_tools.subprocess, "Popen", missing)
    with pytest.raises(OSError):
        user_tools.open_folder(tmp_path)


def test_teclado_virtual_usa_o_primeiro_instalado(monkeypatch, started):
    monkeypatch.setattr(user_tools.shutil, "which",
                        lambda name: f"/usr/bin/{name}" if name in ("florence", "squeekboard") else None)
    assert user_tools.start_virtual_keyboard() == ("processo", "florence")
    assert started == [["/usr/bin/florence"]]


def test_teclado_virtual_que_nao_inicia_passa_para_o_proximo(monkeypatch):
    def start(cmd, **_kw):
        if cmd[0].endswith("onboard"):
            raise OSError("quebrado")
        return "processo"
    monkeypatch.setattr(user_tools.shutil, "which", lambda name: f"/usr/bin/{name}")
    monkeypatch.setattr(user_tools.subprocess, "Popen", start)
    assert user_tools.start_virtual_keyboard() == ("processo", "florence")


def test_sem_teclado_virtual_instalado(monkeypatch, started):
    monkeypatch.setattr(user_tools.shutil, "which", lambda _name: None)
    assert user_tools.start_virtual_keyboard() is None and started == []
