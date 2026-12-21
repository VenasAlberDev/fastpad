"""0.10.17: nenhum elemento pode mudar de tamanho por estado (janela inativa/backdrop, hover, ativo, foco).

Causa medida: em :backdrop a regra genérica `button:backdrop` vencia `treeview header button` e
`button.app-dropdown` (maior especificidade): o cabeçalho das tabelas ganhava borda/padding e as linhas
desciam ~5 px; o seletor "Opção Inicial" crescia 112x58 -> 122x60 quando outra janela ficava por cima.
"""
import unittest

import gui_support

HOME = gui_support.bootstrap()

from ui.config import window as cg  # noqa: E402
from ui.config import devices_section  # noqa: E402
from gi.repository import Gtk  # noqa: E402

cg.find_gamepad = lambda path=None: None
devices_section.scan_connected_gamepads = lambda: [{"id": "serial:A", "name": "Pad A", "detail": "A"}]
BASE = {
    "config_version": 11, "any_controller": True, "confirm_before_launch": True,
    "debug_logging": False, "default_application": "App",
    "applications": [{"name": "App", "command": "/bin/true", "arguments": ""},
                     {"name": "Outro", "command": "/bin/true", "arguments": ""}],
    "autolaunch_devices": [], "button_mapping": {}, "button_mappings": {},
}


def all_widgets(root):
    """Todos os descendentes, incluindo os botões de cabeçalho das colunas dos TreeViews."""
    found = [root]
    if isinstance(root, Gtk.TreeView):
        for column in root.get_columns():
            found.append(column.get_button())
    if isinstance(root, Gtk.Container):
        for child in root.get_children():
            found.extend(all_widgets(child))
    return found


def label_of(widget):
    text = getattr(widget, "get_label", lambda: "")() if isinstance(widget, (Gtk.Button, Gtk.Label)) else ""
    return f"{type(widget).__name__}[{(text or '')[:16]}]"


def preferred(widget):
    minimum_w, natural_w = widget.get_preferred_width()
    minimum_h, natural_h = widget.get_preferred_height()
    return (minimum_w, natural_w, minimum_h, natural_h)


def snapshot(widgets):
    return [preferred(w) for w in widgets]


class StateGeometry(unittest.TestCase):
    def setUp(self):
        gui_support.write_config(HOME, BASE)
        self.editor = cg.Editor()
        gui_support.pump(600)

    def tearDown(self):
        self.editor.win.destroy()

    def diffs(self, widgets, before, after):
        return [(label_of(w), a, b) for w, a, b in zip(widgets, before, after) if a != b]

    def test_janela_inativa_nao_muda_o_tamanho_de_nenhum_elemento(self):
        widgets = all_widgets(self.editor.win)
        before = snapshot(widgets)
        self.editor.win.set_state_flags(Gtk.StateFlags.BACKDROP, False)
        gui_support.pump(200)
        changed = self.diffs(widgets, before, snapshot(widgets))
        self.assertEqual(changed, [], f"mudaram em backdrop: {changed[:6]}")

    def test_cabecalho_das_tabelas_estavel_em_backdrop(self):
        for view in (self.editor.view, self.editor.device_view):
            buttons = [c.get_button() for c in view.get_columns()]
            before = snapshot(buttons)
            self.editor.win.set_state_flags(Gtk.StateFlags.BACKDROP, False)
            gui_support.pump(100)
            self.assertEqual(snapshot(buttons), before)
            self.editor.win.unset_state_flags(Gtk.StateFlags.BACKDROP)
            gui_support.pump(100)
            self.assertEqual(snapshot(buttons), before)

    def test_hover_ativo_foco_e_combinacoes_nao_mudam_botoes_e_cabecalhos(self):
        buttons = [w for w in all_widgets(self.editor.win) if isinstance(w, (Gtk.Button, Gtk.CheckButton))]
        states = [Gtk.StateFlags.PRELIGHT, Gtk.StateFlags.ACTIVE, Gtk.StateFlags.FOCUSED,
                  Gtk.StateFlags.BACKDROP, Gtk.StateFlags.PRELIGHT | Gtk.StateFlags.BACKDROP,
                  Gtk.StateFlags.ACTIVE | Gtk.StateFlags.BACKDROP, Gtk.StateFlags.INSENSITIVE]
        problems = []
        for widget in buttons:
            baseline = preferred(widget)
            for state in states:
                widget.set_state_flags(state, False)
                if preferred(widget) != baseline:
                    problems.append((label_of(widget), str(state), baseline, preferred(widget)))
                widget.unset_state_flags(state)
        self.assertEqual(problems, [], f"{len(problems)} variações; primeiras: {problems[:5]}")

    def test_linhas_das_tabelas_nao_se_deslocam_em_backdrop(self):
        view = self.editor.view
        before = view.get_cell_area(Gtk.TreePath.new_from_indices([0]), view.get_column(0))
        self.editor.win.set_state_flags(Gtk.StateFlags.BACKDROP, False)
        gui_support.pump(200)
        after = view.get_cell_area(Gtk.TreePath.new_from_indices([0]), view.get_column(0))
        self.assertEqual((before.y, before.height), (after.y, after.height))

    def test_grade_de_botoes_e_acoes_estavel(self):
        grid_widgets = all_widgets(self.editor.button_actions_section)
        before = snapshot(grid_widgets)
        self.editor.button_actions_section.set_state_flags(Gtk.StateFlags.BACKDROP | Gtk.StateFlags.FOCUSED, False)
        gui_support.pump(100)
        self.assertEqual(self.diffs(grid_widgets, before, snapshot(grid_widgets)), [])
