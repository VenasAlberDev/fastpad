"""0.10.17: janelas com o ícone de controle (não engrenagem genérica) e WM_CLASS ligado ao .desktop."""
import re
import subprocess
import unittest
from pathlib import Path

import gui_support

HOME = gui_support.bootstrap()

from ui.common import app_identity  # noqa: E402
from ui.config import window as cg  # noqa: E402
from ui.config import devices_section  # noqa: E402
import monitor_main as cl  # noqa: E402
from ui.launcher import window as launcher_window  # noqa: E402
from config_support import sample_config, write_config  # noqa: E402
from gi.repository import GLib, Gtk  # noqa: E402

cl.initialize_runtime_dependencies()
cg.find_gamepad = lambda path=None: None
devices_section.scan_connected_gamepads = lambda: []
ROOT = gui_support.ROOT
BASE = {
    "config_version": 11, "any_controller": True, "confirm_before_launch": True,
    "debug_logging": False, "default_application": "App",
    "applications": [{"name": "App", "command": "/bin/true", "arguments": ""}],
    "autolaunch_devices": [], "button_mapping": {}, "button_mappings": {},
}


def xprop(window, prop):
    from gi.repository import GdkX11
    xid = GdkX11.X11Window.get_xid(window.get_window())
    return subprocess.run(["xprop", "-id", str(xid), prop], capture_output=True, text=True).stdout


class Identity(unittest.TestCase):
    def test_icone_de_controle_existe_na_arvore_do_projeto(self):
        svg = ROOT / "debian/usr/share/icons/hicolor/scalable/apps/fastpad.svg"
        self.assertTrue(svg.is_file())

    def test_apply_app_identity_resolve_o_icone(self):
        # Não vazar estado para os testes das janelas: só o código de produção pode satisfazê-los.
        self.addCleanup(Gtk.Window.set_default_icon_list, [])
        self.addCleanup(GLib.set_prgname, "python3")
        source = app_identity.apply_app_identity(app_identity.PROGRAM_CONFIG, Gtk, GLib)
        self.assertIn(source, ("theme", "source-tree"), "ícone fastpad não encontrado")
        self.assertEqual(Gtk.Window.get_default_icon_name(), "fastpad")
        self.assertEqual(GLib.get_prgname(), "fastpad-config")

    def test_janela_do_configurador_tem_icone_e_classe(self):
        gui_support.write_config(HOME, BASE)
        editor = cg.Editor()
        try:
            gui_support.pump(500)
            self.assertEqual(editor.win.get_icon_name() or Gtk.Window.get_default_icon_name(), "fastpad")
            icon = xprop(editor.win, "_NET_WM_ICON")
            self.assertIn("_NET_WM_ICON(CARDINAL)", icon)
            self.assertNotIn("not found", icon, "o gerenciador de janelas não recebeu ícone")
            self.assertRegex(xprop(editor.win, "WM_CLASS").lower(), r"fastpad-config")
        finally:
            editor.win.destroy()

    def test_janela_do_launcher_tem_icone_e_classe(self):
        d = launcher_window.ControllerDialog(None, dict(sample_config()))
        try:
            d.show()
            gui_support.pump(400)
            self.assertNotIn("not found", xprop(d.window, "_NET_WM_ICON"))
            # exato: a regex antiga também aceitava a classe do configurador ("fastpad-config")
            self.assertEqual(re.findall(r'"([^"]+)"', xprop(d.window, "WM_CLASS"))[0], app_identity.PROGRAM_MONITOR)
        finally:
            d.close()

    def test_dialogos_herdam_o_icone_padrao(self):
        gui_support.write_config(HOME, BASE)
        editor = cg.Editor()
        try:
            dialog = Gtk.Dialog(title="x")
            dialog.show()
            gui_support.pump(300)
            self.assertNotIn("not found", xprop(dialog, "_NET_WM_ICON"))
            dialog.destroy()
        finally:
            editor.win.destroy()

    def test_startup_wm_class_dos_desktop_confere_com_o_wm_class_real(self):
        desktop = (ROOT / "debian/usr/share/applications/fastpad-config.desktop").read_text(encoding="utf-8")
        match = re.search(r"^StartupWMClass=(\S+)", desktop, re.M)
        self.assertIsNotNone(match, "falta StartupWMClass no .desktop: o painel não agrupa a janela no ícone")
        self.assertEqual(match.group(1).lower(), app_identity.PROGRAM_MONITOR)
        self.assertEqual(re.search(r"^Icon=(\S+)", desktop, re.M).group(1), app_identity.ICON_NAME)
