"""A navegação segue a disposição: lado a lado, esquerda/direita; um acima do outro, cima/baixo (beta.8)."""
import unittest

import gui_support

HOME = gui_support.bootstrap()

from ui.config import devices_section  # noqa: E402
from ui.config import window as cg  # noqa: E402
from gi.repository import GLib, Gtk  # noqa: E402

cg.find_gamepad = lambda path=None: None
devices_section.scan_connected_gamepads = lambda: []


class Base(unittest.TestCase):
    def setUp(self):
        gui_support.write_config(HOME, {
            "config_version": 13, "any_controller": True, "default_application": "Filmes",
            "applications": [{"name": "Filmes", "command": "/bin/true", "arguments": ""}]})
        self.e = cg.Editor()
        self.addCleanup(self.e.win.destroy)
        gui_support.pump(200)

    def use(self, dialog):
        """Faz a navegação agir neste diálogo (o Xvfb não tem gerenciador de janelas)."""
        self.e.active_window = lambda: dialog
        self.addCleanup(self.e.__dict__.pop, "active_window", None)

    def walk(self, dialog, start, *directions):
        start.grab_focus()
        for direction in directions:
            self.e.navigate_focus(direction)
        return dialog.get_focus()


class AppDialog(Base):
    def setUp(self):
        super().setUp()
        self.dialog = self.e.build_app_dialog(("Filmes", "/bin/true", ""), {})
        self.addCleanup(self.dialog.destroy)
        parts = self.dialog.app_dialog_parts
        self.e.active_app_dialog = self.dialog
        self.dialog.show_all()
        gui_support.pump(150)
        self.use(self.dialog)
        self.icon, self.name, self.command = parts["widgets"][:3]
        self.keys = parts["shortcuts"]["parts"]["choose"]
        self.cancel, self.save = parts["widgets"][-2:]

    def go(self, start, *directions):
        return self.walk(self.dialog, start, *directions)

    def test_o_icone_fica_a_esquerda_do_nome(self):
        self.assertIs(self.go(self.name, "left"), self.icon)
        self.assertIs(self.go(self.icon, "right"), self.name)

    def test_para_cima_nao_leva_do_nome_ao_icone(self):
        self.assertIs(self.go(self.name, "up"), self.name)
        self.assertIs(self.go(self.icon, "up"), self.icon)

    def test_abaixo_do_icone_e_do_nome_fica_o_comando(self):
        self.assertIs(self.go(self.icon, "down"), self.command)
        self.assertIs(self.go(self.name, "down"), self.command)
        self.assertIs(self.go(self.command, "up"), self.name)

    def test_lados_nao_saem_de_um_campo_sozinho_na_linha(self):
        for direction in ("left", "right"):
            self.assertIs(self.go(self.command, direction), self.command)

    def test_cancelar_e_salvar_so_pelos_lados(self):
        self.assertIs(self.go(self.cancel, "right"), self.save)
        self.assertIs(self.go(self.save, "left"), self.cancel)
        self.assertIs(self.go(self.cancel, "down"), self.cancel)
        self.assertIs(self.go(self.save, "up"), self.keys)


class MessageBox(Base):
    def test_botoes_lado_a_lado_so_pelos_lados(self):
        seen, failures = {}, []

        def probe():
            dialog = self.e.confirm_remove_dialog
            try:
                self.use(dialog)
                cancel = dialog.get_widget_for_response(Gtk.ResponseType.CANCEL)
                remove = dialog.get_widget_for_response(Gtk.ResponseType.OK)
                for start, name in ((cancel, "cancel"), (remove, "remove")):
                    for direction in ("up", "down", "left", "right"):
                        focus = self.walk(dialog, start, direction)
                        seen[name, direction] = "cancel" if focus is cancel else "remove" if focus is remove else "?"
            except Exception as error:
                failures.append(error)
            dialog.response(Gtk.ResponseType.CANCEL)
            return False
        GLib.timeout_add(200, probe)
        self.e.confirm_remove_device("Controle")
        self.assertEqual(failures, [])
        self.assertEqual(seen, {
            ("cancel", "up"): "cancel", ("cancel", "down"): "cancel",
            ("cancel", "left"): "cancel", ("cancel", "right"): "remove",
            ("remove", "up"): "remove", ("remove", "down"): "remove",
            ("remove", "left"): "cancel", ("remove", "right"): "remove"})


class SearchButton(Base):
    def test_buscar_launchers_fora_da_tela(self):
        self.assertEqual([b.get_label() for b in self.e.action_buttons], ["Adicionar opção", "Editar", "Remover"])
