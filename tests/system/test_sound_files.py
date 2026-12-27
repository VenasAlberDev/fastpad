"""Os sons: todos os eventos e nada a mais, e crédito para cada arquivo."""
from __future__ import annotations

import importlib.util
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

import paths  # noqa: E402
from input import sounds  # noqa: E402

EXPECTED = {f"{event}.ogg" for event in sounds.EVENTS}


def test_ha_um_som_para_cada_evento_e_nada_a_mais():
    folder = paths.sounds_dir()
    found = {str(path.relative_to(folder)) for path in folder.rglob("*") if path.is_file()}
    assert found == EXPECTED | {"CREDITS.md"}


def test_todo_arquivo_e_um_ogg_curto():
    for name in EXPECTED:
        data = (paths.sounds_dir() / name).read_bytes()
        assert data.startswith(b"OggS"), name
        # A última página do Ogg traz o total de amostras, a 48 kHz.
        last = data.rfind(b"OggS")
        assert 0 < int.from_bytes(data[last + 6:last + 14], "little") / 48000 <= 0.75, name


def test_todo_arquivo_tem_credito():
    text = (paths.sounds_dir() / "CREDITS.md").read_text(encoding="utf-8")
    rows = re.findall(r"^\| `([^`]+)` \| (Kenney|Noah Kühne) \| `[^`]+` \|", text, re.MULTILINE)
    assert {name for name, _author in rows} == EXPECTED and len(rows) == len(EXPECTED)
    assert "https://creativecommons.org/licenses/by/4.0/" in text       # exigido pela licença dos sons do Noah Kühne


def load_tool(monkeypatch):
    spec = importlib.util.spec_from_file_location("build_sounds", ROOT / "tools" / "build-sounds.py")
    tool = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, "build_sounds", tool)
    spec.loader.exec_module(tool)
    return tool


def test_abrir_e_fechar_um_programa_sao_as_mesmas_duas_notas_em_ordem_trocada(monkeypatch):
    takes = load_tool(monkeypatch).TAKES
    opening, closing = takes["app_open"], takes["app_close"]
    assert len(closing.two_notes) == 2 and opening == closing._replace(two_notes=closing.two_notes[::-1])
    assert (paths.sounds_dir() / "app_open.ogg").read_bytes() != (paths.sounds_dir() / "app_close.ogg").read_bytes()


def test_gerador_cobre_os_mesmos_eventos_e_os_creditos_estao_em_dia(monkeypatch):
    tool = load_tool(monkeypatch)
    assert set(tool.LEVELS) == set(sounds.EVENTS)
    assert tuple(tool.TAKES) == tuple(tool.LEVELS)
    assert (paths.sounds_dir() / "CREDITS.md").read_text(encoding="utf-8") == tool.credits()


def test_descer_soa_como_subir_e_ligar_difere_de_desligar():
    sound = {event: (paths.sounds_dir() / f"{event}.ogg").read_bytes() for event in sounds.EVENTS}
    assert sound["navigate_down"] == sound["navigate_up"] and sound["item_down"] == sound["item_up"]
    assert sound["switch_on"] != sound["switch_off"]


def test_as_teclas_especiais_do_login_soam_todas_diferentes():
    names = ("click", "erase", "reveal_on", "reveal_off", "page", "shift_on", "shift_lock", "shift_off")
    assert len({(paths.sounds_dir() / f"{name}.ogg").read_bytes() for name in names}) == len(names)
