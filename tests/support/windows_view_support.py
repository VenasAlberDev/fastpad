"""Base dos testes da tela "Janelas": o Launcher, janelas de outro programa e um gerenciador de janelas real."""
import types
import unittest

import gui_support

gui_support.bootstrap()

import monitor_main as cl  # noqa: E402
import window_support  # noqa: E402
from config_support import sample_config  # noqa: E402
from system.window_control import WindowControl  # noqa: E402
from ui.gtk import Gdk  # noqa: E402
from ui.launcher import window as launcher_window  # noqa: E402

cl.initialize_runtime_dependencies()

wait = gui_support.pump_until


class WindowsViewCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.control = WindowControl()
        window_support.start_window_manager(cls.control)

    @classmethod
    def tearDownClass(cls):
        cls.control.close()

    def setUp(self):
        self.xids = {}
        self.axes = {}

    def window(self, title, **options):
        child, xid = window_support.open_window(self.control, title, **options)
        self.addCleanup(child.stop)
        self.xids[title] = xid
        return child

    def see(self, title):
        return window_support.find(self.control, title)

    def open(self, *titles, **options):
        """Abre as janelas (a última fica selecionada, por ser a mais recente) e o Launcher na tela delas."""
        for title in titles:
            self.window(title, **options)
        dialog = self.dialog = launcher_window.ControllerDialog(
            None, sample_config(), initial_input_mode="keyboard", autostart=False)
        dialog.start_gamepads = lambda: None
        self.addCleanup(lambda: dialog.closed or dialog.close())
        dialog.show()
        gui_support.wait_shown(dialog.window)
        dialog.show_screen(next(each for each in dialog.screens if each.id == "windows"))
        self.settled("windows")
        return dialog

    def settled(self, mode):
        self.assertTrue(wait(lambda: self.dialog.mode == mode and not self.dialog.view_transitioning), self.dialog.mode)
        self.assertTrue(wait(lambda: all(button.get_allocated_width() > 1       # o GTK já deu lugar aos botões
                                         for button in self.dialog.action_buttons.values())))
        gui_support.pump(50)

    def key(self, name, shift=False, held=False):
        """Aperta e solta a tecla; `held`: só aperta, como a repetição da tecla segurada."""
        event = types.SimpleNamespace(
            keyval=Gdk.keyval_from_name(name), state=Gdk.ModifierType.SHIFT_MASK if shift else Gdk.ModifierType(0))
        self.dialog.on_key(None, event)
        if not held:
            self.dialog.on_key_release(None, event)

    def titles(self):
        return [row.title.get_text() for row in self.dialog.windows_box.get_children()]

    def selected(self):
        marked = [row.title.get_text() for row in self.dialog.window_rows.values()
                  if row.get_style_context().has_class("selected")]
        self.assertLessEqual(len(marked), 1)
        return marked[0] if marked else None

    def do(self, action):
        """Abre as ações da janela selecionada e escolhe uma, andando até ela pelas direções."""
        self.key("y")
        self.settled("window-actions")
        self.reach(action)
        self.key("Return")

    def reach(self, action):
        seen, paths = {self.dialog.selected_action}, [(self.dialog.selected_action, ())]
        start = self.dialog.selected_action
        for here, path in paths:
            if here == action:
                break
            for way in ("Up", "Down", "Left", "Right"):
                self.dialog.selected_action = here
                self.key(way)
                if self.dialog.selected_action not in seen:
                    seen.add(self.dialog.selected_action)
                    paths.append((self.dialog.selected_action, (*path, way)))
        else:
            self.fail(f"{action} não é alcançável")
        self.dialog.selected_action = start
        for way in path:
            self.key(way)
        self.assertEqual(self.dialog.selected_action, action)
