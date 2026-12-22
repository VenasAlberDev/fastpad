"""0.10.17/0.10.18: navegação e estabilidade da grade "Botões e ações" (3 colunas fixas, setas em T de teclado)."""
import unittest

import gui_support

HOME = gui_support.bootstrap()

from ui.config import window as cg  # noqa: E402
from ui.config import devices_section  # noqa: E402

cg.find_gamepad = lambda path=None: None
devices_section.scan_connected_gamepads = lambda: []
BASE = {
    "config_version": 11, "any_controller": True, "confirm_before_launch": True,
    "debug_logging": False, "default_application": "App",
    "applications": [{"name": "App", "command": "/bin/true", "arguments": ""}],
    "autolaunch_devices": [], "button_mapping": {}, "button_mappings": {},
}


# A regra da grade até a beta.8, por linha e coluna: confere a navegação por posição que a substituiu.
def positioned_grid_neighbor(cells, current, direction):
    """Vizinho em uma grade com células vazias (ex.: setas em formato de teclado).

    ``cells`` mapeia chave -> (linha, coluna). Esquerda/direita andam na mesma linha; cima/baixo vão
    para a linha mais próxima naquele sentido que tenha itens, escolhendo a coluna mais próxima
    (empate: a menor coluna). Retorna a chave vizinha ou None (sem wrap).
    """
    if current not in cells:
        return None
    direction = str(direction).lower()
    row, column = cells[current]
    if direction in ("left", "right"):
        step = -1 if direction == "left" else 1
        candidates = [(c, k) for k, (r, c) in cells.items() if r == row and (c - column) * step > 0]
        if not candidates:
            return None
        return min(candidates, key=lambda item: abs(item[0] - column))[1]
    if direction in ("up", "down"):
        step = -1 if direction == "up" else 1
        rows = sorted({r for r, _c in cells.values() if (r - row) * step > 0}, key=lambda r: abs(r - row))
        if not rows:
            return None
        target_row = rows[0]
        candidates = [(abs(c - column), c, k) for k, (r, c) in cells.items() if r == target_row]
        return min(candidates)[2]
    return None


class GridNavigation(unittest.TestCase):
    def setUp(self):
        gui_support.write_config(HOME, BASE)
        self.e = cg.Editor()
        self.e.win.resize(1100, 800)
        gui_support.pump(500)
        self.buttons = self.e.button_action_key_labels
        self.cells = self.e.button_action_cells

    def tearDown(self):
        self.e.win.destroy()

    def focused_key(self):
        focus = self.e.win.get_focus()
        for key, button in self.buttons.items():
            if focus is button:
                return key
        return None

    def test_vizinhos_em_todas_as_direcoes(self):
        e = self.e
        for key in self.buttons:
            for direction in ("left", "right", "up", "down"):
                e._focus(self.buttons[key])
                gui_support.pump(30)
                e.navigate_focus(direction)
                gui_support.pump(30)
                expected = positioned_grid_neighbor(self.cells, key, direction)
                where = f"{key} {direction}"
                if expected is not None:
                    self.assertEqual(self.focused_key(), expected, where)
                elif direction == "up":
                    self.assertIs(e.win.get_focus(), e.remap_button, where)   # 0.10.21: o Remapear voltou
                elif direction == "down":
                    self.assertIs(e.win.get_focus(), e.close_button, where)
                else:
                    self.assertEqual(self.focused_key(), key, where + " (sem vizinho: não perde o foco)")

    def test_remapear_desce_para_a_seta_de_cima(self):
        e = self.e
        e._focus(e.remap_button)
        e.navigate_focus("down")
        gui_support.pump(50)
        self.assertEqual(self.focused_key(), "dpad_up")

    def test_remover_controle_desce_pelo_modo_mouse_ate_remapear(self):
        e = self.e
        e._focus(e.remove_device_button)
        for expected in (e.mouse_buttons_button, e.mouse_combo_button, e.mouse_pointer_speed, e.mouse_scroll_speed,
                         e.remap_button):
            e.navigate_focus("down")
            gui_support.pump(50)
            self.assertIs(e.win.get_focus(), expected)

    def test_descer_a_partir_de_remapear_percorre_a_grade_e_chega_ao_rodape(self):
        e = self.e
        e._focus(e.remap_button)
        seen = []
        for _ in range(20):
            e.navigate_focus("down")
            gui_support.pump(20)
            if e.win.get_focus() in (e.close_button, e.save_button):
                break
            seen.append(self.focused_key())
        self.assertIn(e.win.get_focus(), (e.close_button, e.save_button))
        self.assertEqual(seen[0], "dpad_up")
        self.assertIn(seen[-1], ("edit", "select", "launcher_shortcut"))

    def test_cima_a_partir_da_primeira_linha_vai_para_remapear(self):
        e = self.e
        e._focus(self.buttons["dpad_up"])
        e.navigate_focus("up")
        gui_support.pump(50)
        self.assertIs(e.win.get_focus(), e.remap_button)

    def test_foco_e_tamanho_estaveis_ao_redimensionar_a_janela(self):
        e = self.e
        e._focus(self.buttons["close"])
        gui_support.pump(100)
        before = {k: (b.get_allocated_width(), b.get_allocated_height()) for k, b in self.buttons.items()}
        for width in (900, 1300, 1100):
            e.win.resize(width, 800)
            gui_support.pump(400)
            self.assertEqual(self.focused_key(), "close", f"foco perdido em {width}px")
        after = {k: (b.get_allocated_width(), b.get_allocated_height()) for k, b in self.buttons.items()}
        self.assertEqual(before, after)

    def test_todos_os_botoes_visiveis(self):
        self.assertTrue(all(b.get_mapped() for b in self.buttons.values()))
        self.assertEqual(len(self.e.button_action_grid.get_children()), 10)
