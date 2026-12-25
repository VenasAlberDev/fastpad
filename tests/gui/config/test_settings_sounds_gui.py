"""Os sons das Configurações: um por ação da pessoa, nenhum ao montar a tela; e a seção que os regula."""
import json
import unittest
from unittest import mock

import gui_support

HOME = gui_support.bootstrap()

from config_support import sample_config  # noqa: E402
from sound_support import record_sounds  # noqa: E402
from system.sounds import PLAYER  # noqa: E402
from ui.components.button import Button, ToggleButton  # noqa: E402
from ui.components.check_option import CheckOption  # noqa: E402
from ui.components.dialog import Dialog, MessageDialog  # noqa: E402
from ui.components.slider import Slider  # noqa: E402
from ui.components.switch import Switch  # noqa: E402
from ui.config import devices_section, window as cg  # noqa: E402
from ui.config.onscreen_keyboard import OnScreenKeyboard  # noqa: E402
from ui.gtk import Gdk, GLib, Gtk  # noqa: E402

cg.find_gamepad = lambda path=None: None
devices_section.scan_connected_gamepads = lambda: []
CONFIG = HOME / ".config" / "fastpad" / "config.json"


def event_window(widget):
    """A subjanela em que o GTK recebe o mouse deste item."""
    if isinstance(widget, Gtk.Button):
        return widget.get_event_window()
    for window in widget.get_window().get_children():
        event = Gdk.Event.new(Gdk.EventType.BUTTON_PRESS)
        event.button.window = window
        if Gtk.get_event_widget(event) is widget:
            return window
    raise AssertionError(f"{widget} sem subjanela de eventos")


def mouse_click(widget):
    """Aperta e solta o botão esquerdo no meio do item, pelo caminho dos eventos do GTK."""
    target = event_window(widget)
    seat = Gdk.Display.get_default().get_default_seat()
    for kind in (Gdk.EventType.BUTTON_PRESS, Gdk.EventType.BUTTON_RELEASE):
        event = Gdk.Event.new(kind)
        event.button.window = target
        event.button.button = 1
        event.button.time = Gtk.get_current_event_time()
        event.button.x, event.button.y = widget.get_allocated_width() / 2, widget.get_allocated_height() / 2
        event.set_device(seat.get_pointer())
        Gtk.main_do_event(event)
    gui_support.pump(30)


class Components(unittest.TestCase):
    def setUp(self):
        self.heard = record_sounds(self)

    def show(self, *items):
        window = Gtk.Window()
        self.addCleanup(window.destroy)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        for item in items:
            box.pack_start(item, False, False, 0)
        window.add(box)
        window.show_all()
        gui_support.wait_shown(window)
        return window

    def test_opcao_e_chave_so_soam_quando_a_pessoa_muda(self):
        for item, on, off in ((CheckOption("x"), "check_on", "check_off"), (Switch("x"), "switch_on", "switch_off")):
            self.show(item)
            item.set_active(True)
            item.set_active(False)
            self.assertEqual(self.heard(), [], "mudado pelo código")
            item.confirm()
            self.assertEqual(self.heard(), [on])
            mouse_click(item)
            self.assertFalse(item.get_active(), "o clique de teste chegou ao item")
            self.assertEqual(self.heard(), [off])

    def test_chave_recusada_ou_que_nao_conseguiu(self):
        refused = Switch("x", on_refused=lambda _switch: None)
        refused.set_available(False)
        failed = Switch("x", on_toggle=lambda switch: switch.get_active() and switch.set_active(False))
        busy = Switch("x")
        busy.set_busy(True)
        for item, expected in ((refused, ["error"]), (failed, ["error"]), (busy, [])):
            item.confirm()
            self.assertEqual(self.heard(), expected)

    def test_o_botao_toca_o_seu_som_faca_o_que_fizer(self):
        """O som é do botão: igual pelo controle e pelo mouse, antes da ação, e também quando ela nada faz."""
        idle, opener = Button("a"), Button("b", lambda _button: PLAYER.play("window_open"))
        refused, toggle = Button("c", lambda _button: None), ToggleButton("d")
        self.show(idle, opener, refused, toggle)
        for item, expected in ((idle, ["press"]), (opener, ["press", "window_open"]), (refused, ["press"]),
                               (toggle, ["press"])):
            item.confirm()
            self.assertEqual(self.heard(), expected)
            mouse_click(item)
            self.assertEqual(self.heard(), expected)
        toggle.set_active(not toggle.get_active())
        self.assertEqual(self.heard(), [], "mudado pelo código")

    def test_janelas_abrem_e_fecham_com_um_som_cada(self):
        window = self.show(Gtk.Label(label="x"))

        def answer(dialog):
            GLib.timeout_add(120, lambda: dialog.buttons[0].confirm() and False)
        for make, opening in (
                (lambda: MessageDialog(window, "x", kind=Gtk.MessageType.ERROR), "error"),
                (lambda: MessageDialog(window, "x"), "window_open"),
                (lambda: Dialog(window, "x", (300, 200), (("OK", Gtk.ResponseType.OK),)), "window_open")):
            dialog = make()
            dialog.show_all()
            answer(dialog)
            dialog.run()
            dialog.destroy()
            self.assertEqual(self.heard(), [opening, "press", "window_close"])

    def test_teclado_virtual_e_um_clique_por_tecla(self):
        entry = Gtk.Entry()
        keyboard = OnScreenKeyboard(self.show(entry), entry)
        self.addCleanup(keyboard.destroy)
        self.heard()
        keyboard.key_rows[1][0].confirm()
        keyboard.controller_button("edit")
        self.assertEqual((entry.get_text(), self.heard()), ("q ", ["click", "click"]))


class SettingsWindow(unittest.TestCase):
    def setUp(self):
        gui_support.write_config(HOME, sample_config())
        self.heard = record_sounds(self)
        self.e = cg.Editor()
        self.addCleanup(lambda: self.e.nav_stop.is_set() or self.e.win.destroy())
        self.e.win.resize(1040, 760)
        gui_support.wait_shown(self.e.win)
        gui_support.pump(200)
        self.active = mock.patch.object(self.e, "active_window", return_value=self.e.win)
        self.active.start()
        self.addCleanup(self.active.stop)

    def saved(self):
        self.assertTrue(self.e.persist_changes())
        return json.loads(CONFIG.read_text(encoding="utf-8"))

    def test_abrir_andar_e_sair(self):
        self.assertEqual(self.heard(), ["launcher_open"], "montar a tela não faz outro som")
        for direction, expected in (("down", ["item_down"]), ("up", ["item_up"])):      # linhas da tabela
            self.e.navigate_focus(direction)
            self.assertEqual(self.heard(), expected)
        self.e.win.set_focus(self.e.any)
        self.e.navigate_focus("left")
        self.assertEqual(self.heard(), [], "nada à esquerda")
        self.e.tab_focus()
        self.assertEqual(self.heard(), ["item_side"])
        self.e.exit_editor()
        self.assertEqual(self.heard(), ["launcher_close"])

    def test_o_som_de_abrir_espera_a_janela_ser_desenhada(self):
        self.heard()
        editor = cg.Editor()
        self.addCleanup(lambda: editor.nav_stop.is_set() or editor.win.destroy())
        self.assertEqual(self.heard(), [], "montada, mas ainda não desenhada")
        gui_support.wait_shown(editor.win)
        gui_support.pump(200)
        editor.win.queue_draw()
        gui_support.pump(100)
        self.assertEqual(self.heard(), ["launcher_open"], "uma vez só")

    def test_voltar_ao_launcher_e_so_a_janela_fechando(self):
        self.heard()
        with mock.patch("system.instance.start") as start, mock.patch("system.instance.release_config_window_lock"):
            start.return_value.poll.return_value = None
            self.assertTrue(self.e.open_launcher())
            self.assertEqual(self.heard(), ["launcher_close"])
            self.assertTrue(gui_support.pump_until(self.e.nav_stop.is_set))
            gui_support.pump(600)
        self.assertEqual(self.heard(), [], "nem outro som quando a janela sai")

    def test_rolar_com_o_analogico_soa_enquanto_a_pagina_anda(self):
        self.e.win.resize(1040, 400)
        page = self.e.settings_scroll.get_vadjustment()
        end = lambda: page.get_upper() - page.get_page_size()       # noqa: E731
        self.assertTrue(gui_support.pump_until(lambda: end() - page.get_value() > 400))
        page.set_value(0)
        self.heard()
        self.e.set_right_scroll_axis(1.0)
        self.assertTrue(gui_support.pump_until(lambda: page.get_value() >= end() - 1, 8000))
        played = self.heard()
        self.assertEqual(set(played), {"scroll"})
        self.assertLessEqual(len(played), end() / 120)
        gui_support.pump(300)
        self.assertEqual(self.heard(), [], "na ponta da página, silêncio")
        self.e.set_right_scroll_axis(0.0)

    def test_rolar_soa_igual_venha_de_onde_vier(self):
        self.e.win.resize(1040, 400)
        page = self.e.settings_scroll.get_vadjustment()
        self.assertTrue(gui_support.pump_until(lambda: page.get_upper() - page.get_page_size() > 400))
        self.e.view.get_selection().unselect_all()
        page.set_value(0)
        gui_support.pump(300)
        self.heard()
        wheel = Gdk.Event.new(Gdk.EventType.SCROLL)         # o touchpad, sobre a página
        wheel.scroll.window = self.e.settings_content.get_window()
        wheel.scroll.direction = Gdk.ScrollDirection.SMOOTH
        wheel.scroll.delta_y = 4.0
        wheel.set_device(Gdk.Display.get_default().get_default_seat().get_pointer())
        Gtk.main_do_event(wheel)
        self.assertTrue(gui_support.pump_until(lambda: page.get_value() > 120), "o evento de teste rolou a página")
        self.assertEqual(self.heard(), ["scroll"])
        gui_support.pump(200)
        for value in (140, 280, 0, 280, 0):                 # a barra, arrastada muito depressa
            page.set_value(value)
        self.assertLessEqual(len(self.heard()), 1, "não vira metralhadora")

    def test_rolar_mais_depressa_soa_mais_vezes(self):
        self.e.win.resize(1040, 400)
        page = self.e.settings_scroll.get_vadjustment()
        self.assertTrue(gui_support.pump_until(lambda: page.get_upper() - page.get_page_size() > 200))
        page.set_value(0)
        self.heard()
        played = []
        with mock.patch("ui.config.scrolling.time") as clock:
            now = 1000.0
            for speed in (400, 800, 1600, 8000):            # pixels por segundo, durante 5 s
                for frame in range(312):
                    now += 0.016
                    clock.monotonic.return_value = now
                    page.set_value(0 if frame % 2 else speed * 0.016)
                played.append(len(self.heard()) / 5)
        slow, stick, fast, fling = played
        self.assertAlmostEqual(stick / slow, 2, delta=0.3)
        self.assertAlmostEqual(fast / stick, 2, delta=0.3)
        self.assertGreater(fling, fast)
        self.assertLessEqual(fling, 20, "nem o mais rápido vira um zumbido")

    def test_a_pagina_que_acompanha_o_foco_ou_muda_de_tamanho_nao_soa(self):
        self.e.win.resize(1040, 400)
        page = self.e.settings_scroll.get_vadjustment()
        end = lambda: page.get_upper() - page.get_page_size()       # noqa: E731
        self.assertTrue(gui_support.pump_until(lambda: end() > 400))
        self.heard()
        self.e.animate_scroll_to(end())
        self.assertTrue(gui_support.pump_until(lambda: self.e.scroll_animation_state is None))
        self.assertGreater(page.get_value(), 400)
        self.assertEqual(self.heard(), [], "andar pelas opções já tem o seu som")
        before = page.get_value()
        self.e.device_section.hide()
        self.assertTrue(gui_support.pump_until(lambda: page.get_value() < before - 120))
        self.assertEqual(self.heard(), [], "a página encurtou sozinha")

    def test_sair_e_abrir_o_launcher_soam_como_botoes(self):
        self.heard()
        with mock.patch.object(self.e, "active_window", return_value=self.e.win), \
                mock.patch("system.instance.start", side_effect=OSError("falhou")), \
                mock.patch("system.instance.release_config_window_lock"), \
                mock.patch("system.instance.reacquire_config_window_lock"):
            self.e.save_button.confirm()
        self.assertEqual(self.heard(), ["press", "error"])
        self.e.close_button.confirm()
        self.assertEqual(self.heard(), ["press", "launcher_close"])

    def test_nao_salvou(self):
        self.heard()
        self.e.any.set_active(not self.e.any.get_active())
        with mock.patch.object(cg.STORE, "update", side_effect=OSError("cheio")):
            self.e.exit_editor()
        self.assertEqual(self.heard(), ["error"])

    def test_lista_abre_escolhe_e_volta(self):
        self.heard()
        combo = self.e.default_combo
        self.e.win.set_focus(combo)
        combo.confirm()
        self.assertTrue(gui_support.pump_until(combo.is_popup_open))
        self.assertEqual(self.heard(), ["select"])
        combo.show_options()
        self.e.navigate_focus("down")
        self.assertEqual(self.heard(), ["item_down"])
        self.e.activate_focused()
        self.assertEqual(self.heard(), ["select"])
        self.assertTrue(gui_support.pump_until(lambda: not combo.is_popup_open()))
        combo.confirm()
        self.assertTrue(gui_support.pump_until(combo.is_popup_open))
        self.heard()
        self.e.back_or_close()
        self.assertEqual(self.heard(), ["back"])

    def test_a_secao_vale_na_hora_e_e_gravada(self):
        self.heard()
        self.assertTrue(PLAYER.enabled)
        self.e.win.set_focus(self.e.sounds_volume)
        self.e.navigate_focus("left")
        self.assertEqual((PLAYER.volume, self.heard()), (80, ["item_side"]))
        self.e.sounds_volume.set_value(95)
        self.e.navigate_focus("right")
        self.assertEqual(self.heard(), ["item_side"])
        self.e.navigate_focus("right")
        self.assertEqual((PLAYER.volume, self.heard()), (100, []), "no fim da barra, silêncio")
        self.e.sounds_volume.set_value(40)
        self.e.sounds_enabled.confirm()
        self.assertEqual((PLAYER.enabled, PLAYER.volume), (False, 40))
        saved = self.saved()
        self.assertEqual([saved[key] for key in ("sounds_enabled", "sounds_volume")], [False, 40])

    def test_a_chave_dos_sons_soa_ao_desligar_e_ao_ligar(self):
        asked = []

        def play(event):            # como no tocador: desligado, o pedido conta mas não toca
            PLAYER.requested += 1
            if PLAYER.enabled:
                asked.append(event)
        with mock.patch.object(PLAYER, "play", play):
            self.e.sounds_enabled.confirm()
            self.assertEqual((PLAYER.enabled, asked), (False, ["switch_off"]))
            self.e.any.confirm()
            self.assertEqual(asked, ["switch_off"], "os outros ficam mudos")
            self.e.sounds_enabled.confirm()
            self.assertEqual((PLAYER.enabled, asked), (True, ["switch_off", "switch_on"]))

    def test_arrastar_o_volume_toca_uma_amostra(self):
        self.heard()
        bar = self.e.sounds_volume
        self.assertIsInstance(bar, Slider)
        mouse_click(bar)
        self.assertNotEqual(bar.percent, 85, "o clique no meio da barra mudou o volume")
        self.assertEqual((PLAYER.volume, self.heard()), (bar.percent, ["click"]))


if __name__ == "__main__":
    unittest.main()
