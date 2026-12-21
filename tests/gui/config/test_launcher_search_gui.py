"""O "Buscar launchers" mostra os instalados e só acrescenta os que forem marcados."""
import unittest

import gui_support

HOME = gui_support.bootstrap()

from ui.config import devices_section, launcher_search  # noqa: E402
from ui.config import window as cg  # noqa: E402
from gi.repository import GLib, Gtk  # noqa: E402

cg.find_gamepad = lambda path=None: None
devices_section.scan_connected_gamepads = lambda: []
STEAM = {"name": "Steam", "command": "/usr/bin/steam", "arguments": "-bigpicture"}
LUTRIS = {"name": "Lutris", "command": "/usr/games/lutris", "arguments": ""}
RETROARCH = {"name": "RetroArch", "command": "flatpak run org.libretro.RetroArch", "arguments": ""}


class Base(unittest.TestCase):
    found = [STEAM, LUTRIS, RETROARCH]

    def setUp(self):
        gui_support.write_config(HOME, {
            "config_version": 13, "any_controller": True, "default_application": "Lutris",
            "applications": [{"name": "Minha Steam", "command": "steam", "arguments": ""},
                             {"name": "Lutris", "command": "/bin/true", "arguments": ""}]})
        real = launcher_search.installed_launchers
        self.addCleanup(setattr, launcher_search, "installed_launchers", real)
        launcher_search.installed_launchers = lambda: list(self.found)
        self.e = cg.Editor()
        self.addCleanup(self.e.win.destroy)
        gui_support.pump(200)

    def run_search(self, *steps, response=Gtk.ResponseType.OK):
        """Abre a janela, faz os passos e responde; o erro de um passo não a deixa aberta."""
        failures = []

        def run():
            dialog = self.e.active_app_dialog
            try:
                for step in steps:
                    step(dialog)
                    gui_support.pump(60)
            except Exception as error:
                failures.append(error)
            dialog.response(Gtk.ResponseType.CANCEL if failures else response)
            return False
        GLib.timeout_add(200, run)
        self.e.search_launchers()       # sem botão na tela desde a beta.8
        if failures:
            raise failures[0]

    def apps(self):
        return [(a["name"], a["command"], a["arguments"]) for a in self.e.collect_config()["applications"]]


class Search(Base):
    def test_so_o_marcado_entra_e_nome_repetido_ganha_numero(self):
        before = self.apps()
        self.run_search(lambda d: d.choices[0][0].set_active(True))
        self.assertEqual(self.apps(), [*before, ("Lutris (2)", "/usr/games/lutris", "")])
        self.assertEqual(self.e.collect_config()["default_application"], "Lutris")

    def test_nada_vem_marcado_e_sem_escolha_nao_da_para_adicionar(self):
        before, seen = self.apps(), []
        self.run_search(lambda d: seen.extend(
            [any(c.get_active() for c, _ in d.choices), d.focus_widgets[-1].get_sensitive()]))
        self.assertEqual(seen, [False, False])
        self.assertEqual(self.apps(), before)

    def test_cancelar_nao_acrescenta(self):
        before = self.apps()
        self.run_search(lambda d: d.choices[0][0].set_active(True), response=Gtk.ResponseType.CANCEL)
        self.assertEqual(self.apps(), before)
        self.assertIsNone(self.e.active_app_dialog)

    def test_o_que_ja_esta_na_lista_e_so_informado(self):
        seen = []
        self.run_search(lambda d: seen.extend([[item["name"] for _, item in d.choices], d.listed]))
        self.assertEqual(seen, [["Lutris", "RetroArch"], ["Steam"]])

    def test_so_com_o_controle(self):
        def go(direction):
            return lambda _d: self.e.navigate_focus(direction)

        def activate(_d):
            self.e.activate_focused()
        seen = []
        self.run_search(go("down"), activate, go("down"), go("right"),
                        lambda d: seen.append(d.get_focus() is d.focus_widgets[-1]))
        self.assertEqual(seen, [True])
        self.assertEqual(self.apps()[-1], ("RetroArch", "flatpak run org.libretro.RetroArch", ""))


class NothingFound(Base):
    found = []

    def test_explica_e_fecha(self):
        seen = []
        self.run_search(lambda d: seen.extend([d.choices, d.get_focus().get_label()]))
        self.assertEqual(seen, [[], "Cancelar"])
