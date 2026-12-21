"""Com o controle em uso, o ponteiro escondido não toca em nada: sem realce, descrição ou clique (ponteiro real no Xvfb)."""
import unittest

import gui_support

HOME = gui_support.bootstrap()

import monitor_main  # noqa: E402
from config_support import sample_config  # noqa: E402
from ui.common.pointer import PointerVisibility  # noqa: E402
from ui.components.button import Button  # noqa: E402
from ui.components.dialog import Dialog  # noqa: E402
from ui.components.dropdown import Dropdown  # noqa: E402
from ui.config import devices_section  # noqa: E402
from ui.config import window as config_window  # noqa: E402
from ui.launcher import window as launcher_window  # noqa: E402
from ui.gtk import Gdk, GLib, Gtk  # noqa: E402

monitor_main.initialize_runtime_dependencies()
config_window.find_gamepad = lambda path=None: None
devices_section.scan_connected_gamepads = lambda: []


def device():
    return Gdk.Display.get_default().get_default_seat().get_pointer()


def move_to(widget, dx=0):
    """Leva o ponteiro real ao meio do item, mais `dx`."""
    window = widget.get_window()
    area = widget.get_allocation()
    _, x, y = window.get_origin()
    if widget.get_has_window():
        area.x = area.y = 0
    device().warp(Gdk.Screen.get_default(), x + area.x + area.width // 2 + dx, y + area.y + area.height // 2)
    gui_support.pump(150)


def lit(widget):
    return bool(widget.get_state_flags() & Gtk.StateFlags.PRELIGHT)


def tooltip_visible():
    return any(window.get_visible() and window.get_type_hint() == Gdk.WindowTypeHint.TOOLTIP
               for window in Gtk.Window.list_toplevels())


def click(widget):
    """Clique no que está de fato sob o ponteiro, como o servidor X faria."""
    under, x, y = device().get_window_at_position()
    event = Gdk.Event.new(Gdk.EventType.BUTTON_PRESS)
    event.button.window, event.button.x, event.button.y, event.button.button = under, x, y, 1
    event.set_device(device())
    Gtk.main_do_event(event)
    gui_support.pump(60)


class OneWindow(unittest.TestCase):
    def setUp(self):
        self.moved, self.used = [], []
        self.window = Gtk.Window()
        self.box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=30)
        self.button = Button("Um", tooltip="Descrição", size=(200, 60))
        self.box.pack_start(self.button, False, False, 0)
        self.window.add(self.box)
        self.pointer = PointerVisibility(self.window, lambda: True, on_motion=lambda *_: self.moved.append(1),
                                         on_use=lambda: self.used.append(1))
        self.window.show_all()
        gui_support.pump(150)
        device().warp(Gdk.Screen.get_default(), 1390, 990)
        gui_support.pump(60)

    def tearDown(self):
        self.window.destroy()
        gui_support.pump(60)

    def hide(self):
        self.pointer.hide()
        gui_support.pump(150)

    def test_realce_some_e_volta_com_o_ponteiro(self):
        move_to(self.button)
        self.assertTrue(lit(self.button), "o teste precisa do ponteiro sobre o botão")
        self.hide()
        self.assertFalse(lit(self.button))
        self.pointer.show()
        gui_support.pump(150)
        self.assertTrue(lit(self.button))

    def test_descricao_nao_aparece_nem_com_o_ponteiro_tremendo(self):
        move_to(self.button)
        gui_support.pump(900)
        self.assertTrue(tooltip_visible(), "com o mouse em uso a descrição aparece")
        self.hide()
        self.assertFalse(tooltip_visible())
        move_to(self.button, 1)
        gui_support.pump(900)
        self.assertTrue(self.moved, "a tela continua sabendo que o mouse se mexeu")
        self.assertFalse(tooltip_visible())

    def test_item_que_aparece_depois_tambem_fica_coberto(self):
        self.hide()
        later = Button("Dois", size=(200, 60))
        self.box.pack_start(later, False, False, 0)
        later.show()
        gui_support.pump(150)
        move_to(later)
        self.assertFalse(lit(later))

    def test_lista_aberta_pelo_controle_fica_coberta(self):
        dropdown = Dropdown()
        for name in ("A", "B", "C"):
            dropdown.append_text(name)
        self.box.pack_start(dropdown, False, False, 0)
        dropdown.show()
        self.window.resize(400, 500)
        self.hide()
        dropdown.show_options()
        gui_support.pump(400)
        move_to(dropdown.option_buttons[2])
        self.assertFalse(lit(dropdown.option_buttons[2]))
        self.pointer.show()
        gui_support.pump(150)
        self.assertTrue(lit(dropdown.option_buttons[2]), "o ponteiro estava mesmo sobre a opção")

    def test_janela_que_cresce_continua_toda_coberta(self):
        self.hide()
        self.button.set_size_request(700, 500)
        gui_support.pump(250)
        move_to(self.button, 300)
        self.assertFalse(lit(self.button))

    def test_clique_com_o_ponteiro_escondido_so_o_traz_de_volta(self):
        pressed = []
        self.button.connect("button-press-event", lambda *_: pressed.append(1))
        move_to(self.button)
        self.hide()
        click(self.button)
        self.assertEqual((pressed, self.used, self.pointer.hidden), ([], [1], False))
        click(self.button)
        self.assertEqual(pressed, [1], "com o ponteiro à vista o clique vale")

    def test_dialogo_aberto_com_o_ponteiro_escondido_nasce_coberto(self):
        self.hide()
        dialog = Dialog(self.window, "Teste", (300, 200), (("OK", Gtk.ResponseType.OK),), track=self.pointer.follow)
        self.addCleanup(dialog.destroy)      # se falhar no meio, não pode sobrar para o próximo teste
        dialog.show_all()
        gui_support.pump(250)
        button = dialog.buttons[0]
        move_to(button)
        self.assertFalse(lit(button))
        self.assertTrue(self.moved, "o movimento sobre o diálogo também é percebido")
        self.pointer.show()
        gui_support.pump(150)
        self.assertTrue(lit(button))
        dialog.destroy()
        self.assertEqual(self.pointer.windows, [self.window])

    def test_fechar_com_o_ponteiro_escondido_nao_deixa_nada_para_tras(self):
        self.hide()
        self.window.destroy()
        gui_support.pump(100)
        self.assertEqual((self.pointer.windows, self.pointer.shields), ([], {}))


class Screens(unittest.TestCase):
    """As duas telas usam a mesma regra, desde a abertura."""

    def test_launcher_aberto_pelo_controle(self):
        launcher = launcher_window.ControllerDialog(None, sample_config(), initial_input_mode="gamepad")
        launcher.show()
        gui_support.pump(500)
        try:
            self.assertTrue(launcher.pointer.hidden)
            card = launcher.app_buttons[0]
            move_to(card)
            self.assertFalse(lit(card))
            move_to(card, 20)
            gui_support.pump(150)
            self.assertFalse(launcher.pointer.hidden, "o movimento real devolve o ponteiro")
            self.assertTrue(lit(card))
        finally:
            launcher.close()

    def test_configuracoes_e_ajuda_abertas_pelo_controle(self):
        gui_support.write_config(HOME, sample_config())
        editor = config_window.Editor(input_mode="gamepad")
        gui_support.pump(500)
        seen = []
        before = set(Gtk.Window.list_toplevels())

        def in_help():
            """Sempre fecha a Ajuda: se algo falhar aqui dentro, o `run()` dela não pode ficar esperando."""
            dialogs = [w for w in Gtk.Window.list_toplevels()
                       if isinstance(w, Dialog) and w.get_visible() and w not in before]
            try:
                button = dialogs[0].buttons[0]
                move_to(button)
                seen.append((editor.pointer.hidden, lit(button)))
                move_to(button, 20)
                gui_support.pump(150)
                seen.append((editor.pointer.hidden, lit(button)))
            finally:
                for dialog in dialogs:
                    dialog.response(Gtk.ResponseType.CLOSE)
            return GLib.SOURCE_REMOVE
        try:
            self.assertTrue(editor.pointer.hidden)
            move_to(editor.close_button)
            self.assertFalse(lit(editor.close_button))
            editor.hide_pointer_from_controller()
            GLib.timeout_add(400, in_help)
            editor.show_help()
            self.assertEqual(seen, [(True, False), (False, True)])
        finally:
            editor.win.destroy()
