"""Confirmação de remover (controle e aplicativo) escolhida só pelo controle: aberta pelo botão Remover e pelo X."""
import json
import unittest

import gui_support

HOME = gui_support.bootstrap()

from devices import catalog as device_catalog  # noqa: E402
from devices.gamepad_reader import PadInput  # noqa: E402
from evdev import ecodes  # noqa: E402
from ui.config import devices_section  # noqa: E402
from ui.config import window as cg  # noqa: E402
from ui.gtk import GLib, Gtk  # noqa: E402

cg.find_gamepad = lambda path=None: None

CONFIG_DIR = HOME / ".config" / "fastpad"
CONFIG = CONFIG_DIR / "config.json"
PADS = [{"id": "serial:AAA111", "name": "Pad A", "detail": "AAA111"},
        {"id": "serial:BBB222", "name": "Pad B", "detail": "BBB222"}]
BASE = {
    "config_version": 11, "any_controller": True, "confirm_before_launch": True,
    "debug_logging": False, "default_application": "Um",
    "applications": [{"name": "Um", "command": "/bin/true", "arguments": ""},
                     {"name": "Dois", "command": "/bin/true", "arguments": ""}],
    "autolaunch_devices": [{"id": pad["id"], "name": pad["name"]} for pad in PADS],
    "button_mapping": {}, "button_mappings": {},
}


class RemoveConfirmationByController(unittest.TestCase):
    def setUp(self):
        for name in ("known_devices.json", "known_devices.lock", "known_devices.json.corrupt"):
            (CONFIG_DIR / name).unlink(missing_ok=True)
        device_catalog.record_devices(PADS)
        devices_section.scan_connected_gamepads = lambda: []
        gui_support.write_config(HOME, BASE)
        self.e = cg.Editor()
        self.addCleanup(self.e.win.destroy)
        self.e.win.resize(1100, 900)
        self.e.win.present()
        gui_support.wait_shown(self.e.win)
        gui_support.pump_until(lambda: not self.e.device_scan_pending, 3000)
        gui_support.pump(150)
        self.seen = {}

    def press(self, name):
        code = self.e.button_mapping[name]
        for value in (1, 0):
            self.e.handle_controller_event(PadInput(ecodes.EV_KEY, code, value, 0.0))

    def answer_by_controller(self, dialog_of, moves):
        """Quando a confirmação aparecer, anota o foco visível a cada passo e aperta `moves` (direções e botões) pelo
        controle; um passo depois do último, anota em `final` se ela continua aberta (e a fecha)."""
        state = {"step": 0, "dialog": None, "ticks": 0}
        self.assertTrue(moves)

        def tick():
            state["ticks"] += 1
            dialog = state["dialog"]
            if dialog is not None and state["step"] == len(moves):
                self.seen["final"] = dialog.get_visible()
                if dialog.get_visible():
                    dialog.response(Gtk.ResponseType.DELETE_EVENT)      # preso: fecha para o teste acabar
                return False
            dialog = dialog or dialog_of()
            if dialog is None or not gui_support.shown(dialog):
                return state["ticks"] < 50
            if state["step"] == 0 and not dialog.is_active():     # espera ganhar o foco
                if state["ticks"] < 50:
                    return True
                self.seen["inactive"] = True
                dialog.response(Gtk.ResponseType.DELETE_EVENT)      # não travar: `finish` acusa
                return False
            state["dialog"] = dialog
            self.seen.setdefault("trail", []).append(self._shown_focus(dialog))
            if state["step"] == 0:
                self.seen["initial"] = self._focus_label(dialog)
            self.press(moves[state["step"]])
            state["step"] += 1
            return True
        GLib.timeout_add(120, tick)

    def finish(self):
        """Espera a confirmação responder; falha se ela não abriu ou ficou aberta depois do último botão."""
        self.assertTrue(gui_support.pump_until(lambda: {"final", "inactive"} & set(self.seen), 9000),
                        "a confirmação não abriu")
        self.assertNotIn("inactive", self.seen, "a confirmação não ganhou o foco")
        self.assertFalse(self.seen["final"], "a confirmação continuou aberta")

    @staticmethod
    def _shown_focus(dialog):
        """O botão que o usuário vê em foco: o do GTK, com o estado que o tema desenha (`button:focus`)."""
        focus = dialog.get_focus() if dialog.get_visible() else None
        if not isinstance(focus, Gtk.Button) or not focus.get_state_flags() & Gtk.StateFlags.FOCUSED:
            return None
        return focus.get_label()

    @staticmethod
    def _focus_label(dialog):
        focus = dialog.get_focus() if dialog.get_visible() else None
        return focus.get_label() if isinstance(focus, Gtk.Button) else None

    # --- controles ------------------------------------------------------------------------------------------
    def device_ids(self):
        return [row[2] for row in self.e.device_store]

    def focus_device_row(self, identifier):
        self.e._focus(self.e.device_view, select_tree=True, row_index=self.device_ids().index(identifier))
        gui_support.pump(100)

    def device_dialog(self):
        return self.e.confirm_remove_dialog

    def test_controle_pelo_botao_remover_direita_e_a_remove(self):
        self.focus_device_row("serial:AAA111")
        self.e._focus(self.e.remove_device_button)
        gui_support.pump(100)
        self.answer_by_controller(self.device_dialog, ["dpad_right", "confirm"])
        self.press("confirm")
        self.finish()
        self.assertEqual(self.seen.get("initial"), "Cancelar")
        self.assertEqual(self.seen["trail"][:2], ["Cancelar", "Remover"], "o foco tem de aparecer, sem o mouse")
        self.assertEqual(self.device_ids(), ["serial:BBB222"])

    def test_controle_pelo_x_direita_e_a_remove(self):
        self.focus_device_row("serial:AAA111")
        self.answer_by_controller(self.device_dialog, ["dpad_right", "confirm"])
        self.press("close")
        self.finish()
        self.assertEqual(self.seen.get("initial"), "Cancelar")
        self.assertEqual(self.seen["trail"][:2], ["Cancelar", "Remover"], "o foco tem de aparecer, sem o mouse")
        self.assertEqual(self.device_ids(), ["serial:BBB222"])

    def test_controle_pelo_x_a_no_foco_inicial_cancela(self):
        self.focus_device_row("serial:AAA111")
        self.answer_by_controller(self.device_dialog, ["confirm"])
        self.press("close")
        self.finish()
        self.assertEqual(sorted(self.device_ids()), ["serial:AAA111", "serial:BBB222"])

    def test_ao_fechar_o_foco_volta_a_janela_de_configuracoes(self):
        self.focus_device_row("serial:AAA111")
        self.answer_by_controller(self.device_dialog, ["confirm"])
        self.press("close")
        self.finish()
        self.assertTrue(gui_support.pump_until(self.e.win.is_active, 2000))
        self.assertIs(self.e.win.get_focus(), self.e.device_view)

    def test_controle_pelo_x_direita_e_esquerda_volta_a_cancelar(self):
        self.focus_device_row("serial:AAA111")
        self.answer_by_controller(self.device_dialog, ["dpad_right", "dpad_left", "confirm"])
        self.press("close")
        self.finish()
        self.assertEqual(self.seen["trail"][:3], ["Cancelar", "Remover", "Cancelar"])
        self.assertEqual(sorted(self.device_ids()), ["serial:AAA111", "serial:BBB222"])

    # --- aplicativos ----------------------------------------------------------------------------------------
    def app_dialog(self):
        return next((window for window in Gtk.Window.list_toplevels()
                     if isinstance(window, Gtk.MessageDialog) and window.get_visible()), None)

    def app_names(self):
        return [row[0] for row in self.e.store]

    def test_aplicativo_pelo_x_direita_e_a_remove(self):
        self.e._focus(self.e.view, select_tree=True, row_index=0)
        gui_support.pump(100)
        self.answer_by_controller(self.app_dialog, ["dpad_right", "confirm"])
        self.press("close")
        self.finish()
        self.assertEqual(self.seen.get("initial"), "Cancelar")
        self.assertEqual(self.seen["trail"][:2], ["Cancelar", "Remover"], "o foco tem de aparecer, sem o mouse")
        self.assertEqual(self.app_names(), ["Dois"])

    def test_aplicativo_pelo_x_a_no_foco_inicial_cancela(self):
        self.e._focus(self.e.view, select_tree=True, row_index=0)
        gui_support.pump(100)
        self.answer_by_controller(self.app_dialog, ["confirm"])
        self.press("close")
        self.finish()
        self.assertEqual(self.app_names(), ["Um", "Dois"])
        self.assertEqual(json.loads(CONFIG.read_text())["applications"][0]["name"], "Um")


if __name__ == "__main__":
    unittest.main()
