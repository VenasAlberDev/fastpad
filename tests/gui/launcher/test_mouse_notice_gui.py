"""Modo mouse no X isolado: o emissor XTEST move, clica e digita de verdade; o aviso não toma foco nem clique."""
import gui_support

gui_support.bootstrap()

import pytest  # noqa: E402

from input.mouse import DEFAULT_ACTIONS, SELECT, START  # noqa: E402
from system.mouse_emitter import XTestEmitter  # noqa: E402
from ui.gtk import Gdk, GLib, Gtk  # noqa: E402
from ui.launcher import mouse_notice  # noqa: E402


def pump(condition, seconds=3.0):
    expired = []
    source = GLib.timeout_add(int(seconds * 1000), lambda: expired.append(1) or GLib.SOURCE_CONTINUE)
    while not condition() and not expired:
        Gtk.main_iteration_do(True)
    GLib.source_remove(source)
    assert condition(), "a condição não chegou a tempo"


@pytest.fixture
def target():
    """Uma janela sem gerenciador, no canto da tela, que anota o que recebe."""
    window = Gtk.Window(type=Gtk.WindowType.POPUP)
    window.events = []
    window.add_events(Gdk.EventMask.BUTTON_PRESS_MASK | Gdk.EventMask.BUTTON_RELEASE_MASK |
                      Gdk.EventMask.KEY_PRESS_MASK | Gdk.EventMask.KEY_RELEASE_MASK)

    def on_button(_window, event):
        kind = {Gdk.EventType.BUTTON_PRESS: "down", Gdk.EventType.BUTTON_RELEASE: "up"}.get(event.type)
        if kind:                                # o GTK acrescenta um evento próprio para o duplo clique
            window.events.append((kind, event.button))
    window.connect("button-press-event", on_button)
    window.connect("button-release-event", on_button)
    for signal, kind in (("key-press-event", "key"), ("key-release-event", "key-up")):
        window.connect(signal, lambda _w, event, kind=kind: window.events.append((kind, Gdk.keyval_name(event.keyval))))
    window.set_default_size(1400, 1000)
    window.move(0, 0)
    window.show_all()
    pump(window.get_mapped)
    window.get_window().focus(Gdk.CURRENT_TIME)
    Gdk.Display.get_default().sync()            # o emissor usa outra conexão: a janela já precisa estar no servidor
    yield window
    window.destroy()


def pointer():
    Gdk.Display.get_default().sync()
    return Gdk.Display.get_default().get_default_seat().get_pointer().get_position()[1:]


@pytest.fixture
def emitter():
    made = XTestEmitter(make_wheel=lambda: None)       # nunca a roda virtual: o sistema real a veria
    yield made
    made.close()


def test_move_o_ponteiro(emitter):
    emitter.move(-5000, -5000)
    pump(lambda: pointer() == (0, 0))
    emitter.move(300, 200)
    pump(lambda: pointer() == (300, 200))


def test_segura_solta_e_nao_deixa_nada_preso_ao_fechar(target, emitter):
    emitter.button(1, True)
    emitter.button(1, True)
    emitter.button(1, False)
    emitter.button(8, True)
    emitter.close()
    emitter.close()
    pump(lambda: len(target.events) == 4)
    assert target.events == [("down", 1), ("up", 1), ("down", 8), ("up", 8)]


def test_sem_roda_virtual_rola_por_cliques(target, emitter):
    target.add_events(Gdk.EventMask.SCROLL_MASK)
    seen = []
    target.connect("scroll-event", lambda _window, event: seen.append(event.direction))
    emitter.move(-10000, -10000)
    emitter.move(200, 200)
    for _ in range(10):
        emitter.scroll(0.0, 0.11)
    pump(lambda: len(seen) >= 2)
    assert set(seen) == {Gdk.ScrollDirection.DOWN}


def test_roda_virtual_que_falha_da_lugar_aos_cliques():
    class Broken:
        closed = False

        def scroll(self, _x, _y):
            raise OSError("sumiu")

        def close(self):
            self.closed = True
    broken = Broken()
    made = XTestEmitter(make_wheel=lambda: broken)
    clicks = []
    made.click = clicks.append
    made.scroll(0.0, -0.1)
    made.scroll(0.0, 0.0)
    made.close()
    assert broken.closed and clicks == [4]


def test_combinacao_de_teclas_solta_na_ordem_inversa(target, emitter):
    emitter.tap_keys((56, 62))
    pump(lambda: len(target.events) == 4)
    assert [name for name, _key in target.events] == ["key", "key", "key-up", "key-up"]
    assert target.events[1] == ("key", "F4") and target.events[0][1] == "Alt_L"


def test_select_e_start_copiam_e_colam_num_campo_de_texto(emitter):
    window, box = Gtk.Window(type=Gtk.WindowType.POPUP), Gtk.Box()
    source, destination = Gtk.Entry(text="texto copiado"), Gtk.Entry()
    box.add(source)
    box.add(destination)
    window.add(box)
    window.show_all()
    pump(window.get_mapped)
    window.get_window().focus(Gdk.CURRENT_TIME)
    pump(window.has_toplevel_focus)
    source.grab_focus()
    source.select_region(0, -1)
    clipboard = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
    clipboard.set_text("", -1)
    copied = []
    source.connect_after("copy-clipboard", lambda _entry: copied.append(1))
    emitter.tap_keys(DEFAULT_ACTIONS[SELECT].value)
    pump(lambda: copied)
    destination.grab_focus()
    emitter.tap_keys(DEFAULT_ACTIONS[START].value)
    pump(lambda: destination.get_text() == "texto copiado")
    window.destroy()


def settle(milliseconds=80):
    """Deixa o GTK e o servidor X terminarem de mostrar as janelas: antes disso, o clique passaria por não haver aviso."""
    done = []
    GLib.timeout_add(milliseconds, lambda: done.append(1) and GLib.SOURCE_REMOVE)
    pump(lambda: done)
    Gdk.Display.get_default().sync()


def test_aviso_nao_toma_foco_nem_clique(target, emitter):
    """O GTK refaz a região de entrada ao mostrar a janela: o aviso já engoliu todos os cliques sobre ele."""
    shown = (("on", "Modo mouse ligado"), ("blocked", "Feche a janela do FastPad para usar o modo mouse"),
             ("off", "Modo mouse desligado"))
    for event, text in shown:
        mouse_notice.show_mouse_notice(event)
        settle()
        notice = mouse_notice._notice
        assert notice.window.get_mapped() and notice.label.get_text() == text
        x, y = notice.window.get_position()
        width, height = notice.window.get_size()
        assert x + width // 2 == pytest.approx(700, abs=2) and y + height < 1000
        target.events.clear()
        emitter.move(-5000, -5000)
        emitter.move(x + width // 2, y + height // 2)
        emitter.click(1)
        pump(lambda: len(target.events) >= 2)
        assert target.events == [("down", 1), ("up", 1)]
        assert not notice.window.is_active()
    notice.hide()
    mouse_notice.show_mouse_notice("on")
    settle()
    emitter.click(1)
    pump(lambda: len(target.events) == 4)


def test_aviso_some_sozinho(monkeypatch):
    monkeypatch.setattr(mouse_notice, "SHOWN_MS", 50)
    mouse_notice.show_mouse_notice("on")
    pump(lambda: not mouse_notice._notice.window.get_mapped())


def test_todo_aviso_tem_texto():
    for event in ("on", "off", "lost", "blocked", "busy"):
        assert mouse_notice.notice_text(event)
    assert "sem XTEST" in mouse_notice.notice_text("failed", "sem XTEST")
