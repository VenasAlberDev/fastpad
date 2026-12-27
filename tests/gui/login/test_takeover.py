"""A troca da tela de login original pela nossa: o que a dispara, em que ordem acontece e o que se vê no meio."""
from __future__ import annotations

import os
import signal
import subprocess
import threading
import time

import pytest

import gui_support

gui_support.bootstrap()

from devices.gamepad_reader import EV_ABS, EV_KEY, PadInput  # noqa: E402
from ui.gtk import Gdk, Gtk  # noqa: E402
from ui.login import takeover, window as window_module  # noqa: E402
from ui.login.lightdm_types import Session as DesktopSession, User  # noqa: E402

RED = (255, 0, 0)
PAD = "/dev/input/event99"


class FakeReader:
    name, grabbed = "Controle", False

    def set_grabbed(self, enabled):
        self.grabbed = enabled

    def stop(self):
        self.grabbed = False


class FakeSession:
    def __init__(self, on_change):
        self.active, self.on_change = True, on_change


class FakeService:
    def __init__(self):
        self.log = []

    def users(self): return [User("ana", "Ana", "", "")]
    def allows_other(self): return False
    def suggested_user(self): return ""
    def sessions(self): return [DesktopSession("cinnamon", "Cinnamon")]
    def default_session(self): return "cinnamon"
    def authenticate(self, login): self.log.append(("authenticate", login))
    def cancel(self): self.log.append(("cancel",))

    def start(self, session):
        self.log.append(("start", session))
        return True


def pixel(x=300, y=300):
    return tuple(Gdk.pixbuf_get_from_window(Gdk.get_default_root_window(), x, y, 1, 1).get_pixels()[:3])


@pytest.fixture
def original(monkeypatch, tmp_path):
    """Uma "tela original" vermelha: a janela some quando o processo dela termina."""
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "cache"))
    monkeypatch.setattr(takeover, "Session", FakeSession)
    monkeypatch.setattr(window_module, "Session", FakeSession)
    root = Gdk.get_default_root_window()
    red = Gtk.Window(type=Gtk.WindowType.POPUP)
    red.connect("draw", lambda _window, context: (context.set_source_rgb(1, 0, 0), context.paint()) and True)
    red.resize(root.get_width(), root.get_height())
    red.show()
    assert gui_support.pump_until(lambda: pixel() == RED)
    red.process = subprocess.Popen(["sleep", "30"])
    red.ended = []

    def reap():
        red.ended.append(red.process.wait())
        takeover.GLib.idle_add(red.hide)
    threading.Thread(target=reap, daemon=True).start()
    red.taken = tmp_path / "taken"
    yield red
    red.process.kill()
    red.destroy()
    takeover.leave_behind()


@pytest.fixture
def swap(original):
    swap = takeover.Takeover(original.process.pid, original.taken.touch)
    swap.pad.group._readers[PAD] = FakeReader()         # nenhum controle de verdade
    yield swap
    if swap.curtain is not None:
        swap.curtain.window.destroy()


def send(swap, kind, code, value, **extra):
    swap.pad.receive(PadInput(kind, code, value, time.monotonic(), path=PAD, **extra))


def after(milliseconds, act):
    takeover.GLib.timeout_add(milliseconds, lambda: act() and False)


def test_so_um_botao_ou_o_direcional_dispara(swap, monkeypatch):
    pressed = []
    swap.pad.on_used = lambda: pressed.append(True)
    send(swap, EV_KEY, 304, 0)                                              # solto: quem o apertou foi antes
    send(swap, EV_ABS, 0, 30000, transition=1, normalized=0.9)              # um analógico gasto se mexe sozinho
    assert not pressed
    send(swap, EV_KEY, 304, 1)
    send(swap, EV_ABS, 16, 1)
    assert len(pressed) == 2


def test_com_outra_pessoa_a_frente_o_controle_e_solto(swap):
    after(20, lambda: seen.append(reader.grabbed))
    after(40, lambda: swap.session.on_change(False))
    after(60, lambda: seen.append(reader.grabbed))
    after(80, Gtk.main_quit)
    seen, reader = [], swap.pad.group._readers[PAD]
    swap.run()
    assert seen == [True, False]


def test_a_troca_nao_passa_pelo_preto_e_comeca_com_o_teclado(original, swap):
    colors = []
    after(20, lambda: send(swap, EV_KEY, 304, 1))
    assert swap.run() is swap
    assert original.taken.exists() and original.ended == [-signal.SIGTERM]
    assert gui_support.pump_until(lambda: not original.get_visible())
    assert pixel() == RED, "a foto cobre a original que já fechou"

    ready, service = [], FakeService()
    ours = window_module.LoginWindow(service, on_ready=lambda: ready.append(True), before=swap)
    assert ready and ours.screen.state.family and service.log == [("authenticate", "ana")]
    fade = swap.curtain.fade

    def watch():
        colors.append(pixel())
        return swap.curtain.before is None
    assert gui_support.pump_until(watch, step_ms=5)
    assert (0, 0, 0) not in colors
    assert gui_support.pump_until(lambda: pixel() != RED)
    assert fade.value == 1

    ours.screen.on_action("original", None)
    assert ours.status == window_module.BACK and service.log[-1] == ("cancel",)
    left = pixel()
    swap.curtain.window.hide()
    gui_support.pump(50)
    assert pixel() == left, "a nossa imagem fica no fundo até a original abrir"


def test_entrar_pela_original_depois_de_voltar_a_ela_nao_mostra_a_nossa(original, swap):
    """A nossa imagem cobre a espera até a original abrir, mas não reaparece quando ela fecha ao entrar."""
    takeover.leave_behind(takeover.screen_picture())            # o que "Tela do sistema" deixa; aqui, em vermelho
    original.hide()
    gui_support.pump(50)
    assert pixel() == RED
    seen = []
    after(60, lambda: seen.append(pixel()))
    after(80, Gtk.main_quit)
    swap.run()                                                  # a espera recomeça, com a original ainda abrindo
    assert seen == [RED], "não escurece antes de a original aparecer"
    original.show()
    gui_support.pump(50)
    original.hide()
    assert gui_support.pump_until(lambda: pixel() == (0, 0, 0))


@pytest.fixture
def coming_back(original):
    """A original vai abrir de novo, com a nossa imagem (azul) no fundo; `seen`: as cores que passaram pela tela."""
    root = Gdk.get_default_root_window()
    blue = root.create_similar_surface(takeover.cairo.Content.COLOR, root.get_width(), root.get_height())
    context = takeover.cairo.Context(blue)
    context.set_source_rgb(0, 0, 1)
    context.paint()
    takeover.leave_behind(blue)
    original.hide()
    gui_support.pump(30)
    swap = takeover.Takeover(original.process.pid, original.taken.touch, back=True)
    swap.pad.group._readers[PAD] = FakeReader()
    swap.seen = []
    watch = takeover.GLib.timeout_add(5, lambda: swap.seen.append(pixel()) or True)
    after(150, lambda: original.show())
    yield swap
    takeover.GLib.source_remove(watch)


def run_until(done, swap):
    """Roda a espera até `done()`; False se passar de 10 segundos."""
    met, end = [], time.monotonic() + 10

    def look():
        if done():
            met.append(True)
        if met or time.monotonic() > end:
            Gtk.main_quit()
            return False
        return True
    takeover.GLib.timeout_add(20, look)
    swap.run()
    return bool(met)


def test_na_volta_a_nossa_imagem_se_apaga_sobre_a_original(coming_back):
    reader = coming_back.pad.group._readers[PAD]
    # A original se redesenha quando a cortina sai, e com o computador ocupado isso vem um instante depois do fim da animação.
    assert run_until(lambda: reader.grabbed and pixel() == RED, coming_back)
    seen = coming_back.seen
    assert (0, 0, 0) not in seen
    first = seen.index(next(color for color in seen if color != (0, 0, 255)))
    between = [color for color in seen[first:] if color != RED]
    assert len(set(between)) > 3 and seen[first] != RED, "aos poucos, e a original não aparece antes"
    assert between == sorted(between), "do azul ao vermelho, sem voltar"


@pytest.mark.parametrize("missing", [OSError("sem Composite"), RuntimeError("sem servidor")])
def test_sem_como_animar_a_original_aparece_e_a_espera_comeca(coming_back, monkeypatch, missing):
    def broken():
        raise missing
    monkeypatch.setattr(takeover, "KeepHidden", broken)
    reader = coming_back.pad.group._readers[PAD]
    assert run_until(lambda: reader.grabbed and pixel() == RED, coming_back)


def test_original_que_nunca_abre_nao_prende_a_nossa_imagem(coming_back, original, monkeypatch):
    monkeypatch.setattr(takeover, "OPENING_SECONDS", 0.3)
    original.show = lambda: None
    reader = coming_back.pad.group._readers[PAD]
    assert run_until(lambda: reader.grabbed, coming_back)


def test_depois_de_entrar_a_foto_da_original_nao_volta(original, swap):
    after(20, lambda: send(swap, EV_KEY, 304, 1))
    swap.run()
    ours = window_module.LoginWindow(FakeService(), before=swap)
    assert gui_support.pump_until(lambda: swap.curtain.before is None)
    ours.conversation.act("enter", None)
    ours.conversation.service.on_complete(True)
    assert ours.status == 0
    swap.curtain.window.hide()
    assert gui_support.pump_until(lambda: pixel() == (0, 0, 0))


def test_original_que_nao_fecha_sozinha_e_encerrada(original, swap, monkeypatch):
    monkeypatch.setattr(takeover, "CLOSING_SECONDS", 0.1)
    real = os.kill
    monkeypatch.setattr(takeover.os, "kill", lambda pid, number: number == signal.SIGTERM or real(pid, number))
    after(20, lambda: send(swap, EV_KEY, 304, 1))
    swap.run()
    assert original.ended == [-signal.SIGKILL]


def test_erro_antes_de_fechar_deixa_a_original(original, swap, monkeypatch):
    def broken():
        raise RuntimeError("sem foto")
    monkeypatch.setattr(takeover, "Curtain", broken)
    after(20, lambda: send(swap, EV_KEY, 304, 1))
    with pytest.raises(RuntimeError):
        swap.run()
    assert not original.taken.exists() and not original.ended
