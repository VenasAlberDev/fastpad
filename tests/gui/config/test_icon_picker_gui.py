"""Beta.7: o ícone do aplicativo se escolhe numa grade própria, só com o controle."""
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import gui_support

HOME = gui_support.bootstrap()

from config_support import sample_config  # noqa: E402
from ui.config import icon_picker  # noqa: E402
from ui.config import window as cg  # noqa: E402
from ui.gtk import GdkPixbuf, GLib, Gtk  # noqa: E402

cg.find_gamepad = lambda path=None: None
COLORS = {"Azul": 0x2244FFFF, "Branco": 0xFFFFFFFF, "Verde": 0x22AA44FF}


def image(path, color=0x2244FFFF):
    pixbuf = GdkPixbuf.Pixbuf.new(GdkPixbuf.Colorspace.RGB, True, 8, 32, 32)
    pixbuf.fill(color)
    path.parent.mkdir(parents=True, exist_ok=True)
    pixbuf.savev(str(path), "png", [], [])
    return str(path)


class IconPickerTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(dir=HOME))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.programs = [(f"Programa {n:02}", image(self.tmp / f"icones/{n:02}.png")) for n in range(40)]
        patcher = mock.patch.object(icon_picker, "program_icon_files", lambda: self.programs)
        patcher.start()
        self.addCleanup(patcher.stop)
        gui_support.write_config(HOME, sample_config())
        self.e = cg.Editor()
        self.addCleanup(self.e.win.destroy)

    def use(self, steps, icon=""):
        """Abre o diálogo do iniciador, aperta o ícone e roda `steps(picker)`; devolve o ícone resultante."""
        dialog = self.e.build_app_dialog(("App", "app", ""), {"icon": icon})
        self.addCleanup(dialog.destroy)
        dialog.show_all()
        parts = dialog.app_dialog_parts
        errors = []

        def act():
            picker = self.e.active_window()
            try:
                self.assertIsInstance(picker, icon_picker.IconPicker)
                steps(picker)
            except Exception as exc:      # dentro do laço do GTK a falha não chegaria ao teste
                errors.append(exc)
            if picker is not dialog and getattr(picker, "selected", None) is None:
                picker.response(Gtk.ResponseType.CANCEL)
            return GLib.SOURCE_REMOVE
        GLib.timeout_add(300, act)
        parts["widgets"][0].clicked()
        if errors:
            raise errors[0]
        return parts["icon_path"][0]

    def go(self, *actions):
        for action in actions:
            if action in ("activate", "back"):
                self.e.dispatch_navigation(action)
            else:
                self.e.dispatch_navigation("move", action)
            gui_support.pump(20)

    def test_escolhe_o_icone_de_um_programa(self):
        chosen = self.use(lambda picker: self.go("right", "down", "activate"))
        self.assertEqual(chosen, self.programs[icon_picker.IconPicker.COLUMNS + 1][1])

    def test_cancelar_mantem_o_icone(self):
        self.assertEqual(self.use(lambda _p: self.go("right", "back"), icon="/x/antigo.png"), "/x/antigo.png")

    def test_icone_automatico_limpa_a_escolha(self):
        self.assertEqual(self.use(lambda _p: self.go("up", "activate"), icon="/x/antigo.png"), "")

    def test_foco_comeca_no_icone_atual_e_a_grade_rola_ate_ele(self):
        def steps(picker):
            self.assertIs(picker.get_focus(), picker.cells[37])
            self.assertVisible(picker, picker.cells[37])
            self.go(*["up"] * 6)
            self.assertIs(picker.get_focus(), picker.cells[1])
            self.assertVisible(picker, picker.cells[1])
        self.use(steps, icon=self.programs[37][1])

    def assertVisible(self, picker, cell):
        gui_support.pump(50)
        top = cell.translate_coordinates(picker.scroller, 0, 0)[1]
        self.assertGreaterEqual(top, 0)
        self.assertLessEqual(top + cell.get_allocated_height(), picker.scroller.get_allocated_height())

    def test_pontas_nao_dao_a_volta(self):
        def steps(picker):
            self.go("left")
            self.assertIs(picker.get_focus(), picker.cells[0])
            self.go(*["down"] * 12)
            self.assertIs(picker.get_focus(), picker.buttons[0])
        self.use(steps)

    def test_procura_arquivo_pelas_pastas(self):
        folder = self.tmp / "Imagens"
        chosen = image(folder / "jogos/capa.png")
        (folder / "jogos/leia.txt").write_text("não é imagem")
        (folder / ".oculta").mkdir()

        def steps(picker):
            self.go("up", "right", "right", "activate")
            self.assertEqual([cell.get_tooltip_text() for cell in picker.cells], ["Pasta acima", "jogos"])
            self.go("right", "activate")
            self.assertEqual([cell.get_tooltip_text() for cell in picker.cells], ["Pasta acima", "capa.png"])
            self.go("activate")                                     # volta, com o foco na pasta de onde veio
            self.assertEqual(picker.get_focus().get_tooltip_text(), "jogos")
            self.go("activate", "right", "activate")
        with mock.patch.object(icon_picker.IconPicker, "first_folder", lambda _self: folder):
            self.assertEqual(self.use(steps), chosen)

    def test_pasta_sem_permissao_avisa_e_fica_onde_esta(self):
        def steps(picker):
            before = list(picker.cells)
            with mock.patch.object(icon_picker.os, "scandir", side_effect=PermissionError(13, "Permissão negada")):
                picker.show_folder(self.tmp)
            self.assertEqual(picker.cells, before)
            self.assertIn("Permissão negada", picker.place.get_text())
        self.use(steps)

    def test_contraste_da_celula_com_e_sem_foco(self):
        def luminance(color):
            parts = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
                     for c in (color.red, color.green, color.blue)]
            return 0.2126 * parts[0] + 0.7152 * parts[1] + 0.0722 * parts[2]

        def steps(picker):
            for cell in picker.cells[:2]:                           # a primeira tem o foco
                label = cell.get_child().get_children()[1]
                text = label.get_style_context().get_color(label.get_state_flags())
                context = cell.get_style_context()
                back = context.get_property("background-color", cell.get_state_flags())
                light, dark = sorted((luminance(text), luminance(back)), reverse=True)
                self.assertGreaterEqual((light + 0.05) / (dark + 0.05), 4.5)
        self.use(steps)

    def test_imagem_invalida_nao_derruba_a_grade(self):
        broken = self.tmp / "quebrada.png"
        broken.write_text("não é png")
        self.programs = [("Quebrada", str(broken)), *self.programs[:2]]

        def steps(picker):
            self.assertTrue(gui_support.pump_until(lambda: picker._loader is None))
        self.use(steps)
