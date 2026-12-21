"""`tools/screens.py`: a comparação acusa o que mudou, e a fotografia sai mesmo com a disposição pendente."""
from __future__ import annotations

import importlib.util
import json

import pytest

import gui_support

gui_support.bootstrap()

import cairo  # noqa: E402
from ui.gtk import Gtk  # noqa: E402

SPEC = importlib.util.spec_from_file_location("screens", gui_support.SRC.parent / "tools/screens.py")
screens = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(screens)

STYLE = {"texto": "#ffffff", "fundo": "#000000", "borda": "#111111", "espessura": 1, "canto": 8,
         "margem interna": 2, "altura mínima": 30}


def collection(folder, red=0.0, corner=8, size=(6, 4)):
    folder.mkdir()
    surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, *size)
    context = cairo.Context(surface)
    context.set_source_rgb(red, 0, 0)
    context.rectangle(2, 1, 1, 1)
    context.fill()
    surface.write_to_png(str(folder / "tela.png"))
    measures = {"tela": [{"tipo": "button", "estados": {"normal": {**STYLE, "canto": corner}}}]}
    (folder / "config.json").write_text(json.dumps(measures), encoding="utf-8")
    return folder


def test_colecoes_iguais_nao_tem_diferenca(tmp_path):
    assert screens.compare(collection(tmp_path / "a"), collection(tmp_path / "b")) == []


def test_comparacao_acusa_um_ponto_e_uma_medida(tmp_path):
    found = screens.compare(collection(tmp_path / "a"), collection(tmp_path / "b", red=1.0, corner=7))
    assert found == ["tela.png: 1 pontos (4.17%), de (2, 1) a (2, 1)", "tela, item 0 (button), normal: canto 8 -> 7"]


def test_comparacao_acusa_tamanho_e_tela_que_falta(tmp_path):
    before, after = collection(tmp_path / "a"), collection(tmp_path / "b", size=(6, 5))
    (after / "nova.png").write_bytes((after / "tela.png").read_bytes())
    assert screens.compare(before, after) == ["nova.png: só em uma das coleções", "tela.png: tamanho 6x4 -> 6x5"]


def test_captura_nao_mistura_colecoes(tmp_path):
    folder = collection(tmp_path / "a")
    with pytest.raises(SystemExit):
        screens.capture(folder, screens.THEME, programs=())


def test_resumo_traz_tipo_estado_e_telas(tmp_path):
    line = screens.kinds(collection(tmp_path / "a")).splitlines()[-1]
    assert line == "| `button` | normal | #ffffff | #000000 | #111111 | 1 | 8 | 2 | 30 | tela |"


def painted(surface):
    return any(bytes(surface.get_data()))


def test_janela_com_disposicao_pendente_nao_sai_vazia(tmp_path):
    window = Gtk.Window()
    button = Gtk.Button(label="Um")
    window.add(button)
    window.show_all()
    gui_support.pump(100)
    button.set_label("Um texto bem maior, que muda a disposição")
    button.queue_resize()
    assert painted(screens.Camera(tmp_path).picture(window))
    window.destroy()


def test_cada_estado_e_medido_e_o_item_volta_ao_que_era(tmp_path):
    window, camera = Gtk.Window(), screens.Camera(tmp_path)
    option = Gtk.CheckButton(label="Opção")
    window.add(option)
    window.show_all()
    gui_support.pump(100)
    before = option.get_state_flags()
    camera.shoot_states("tela", window, [option])
    (item,) = camera.measures["tela"]
    assert tuple(item["estados"]) == screens.STATES
    assert option.get_state_flags() == before
    assert (tmp_path / "tela.estados.png").exists()
    window.destroy()


def test_cada_tela_e_fotografada_por_um_processo_so(tmp_path):
    cameras = [screens.Camera(tmp_path, part, 3) for part in range(3)]
    for _screen in range(7):
        assert [camera.is_mine() for camera in cameras].count(True) == 1
