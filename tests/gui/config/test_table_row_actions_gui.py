"""Agir numa linha das tabelas (Controles e Aplicativos) que não é a última, pelo controle e pelo teclado.

Teste da beta.15: com um controle, só dava para remover o último da lista. Cima/baixo andam pelas linhas e só saem
da tabela nas pontas: os botões, abaixo, só eram alcançados a partir da última linha, que passava a ser a escolhida.
"""
import types
import unittest

import gui_support

HOME = gui_support.bootstrap()

from config_support import sample_config  # noqa: E402
from devices import catalog as device_catalog  # noqa: E402
from devices.identity import ecodes  # noqa: E402
from ui.config import devices_section  # noqa: E402
from ui.config import window as cg  # noqa: E402
from gi.repository import Gdk  # noqa: E402

cg.find_gamepad = lambda path=None: None
CONFIG_DIR = HOME / ".config" / "fastpad"
PADS = [{"id": f"serial:PAD{n}", "name": f"Pad {n}", "detail": f"PAD{n}"} for n in (1, 2, 3)]
APPS = [{"name": f"App {n}", "command": "/bin/true", "arguments": ""} for n in (1, 2, 3)]


class TableBase(unittest.TestCase):
    def setUp(self):
        for name in ("known_devices.json", "known_devices.lock", "known_devices.json.corrupt"):
            (CONFIG_DIR / name).unlink(missing_ok=True)
        device_catalog.record_devices(PADS)
        devices_section.scan_connected_gamepads = lambda: []
        gui_support.write_config(HOME, dict(sample_config(), applications=APPS, default_application="App 1",
                                                  any_controller=False))
        self.e = cg.Editor()
        self.addCleanup(self.e.win.destroy)
        self.e.win.resize(1100, 900)
        gui_support.wait_shown(self.e.win)
        gui_support.pump_until(lambda: not self.e.device_scan_pending, 3000)
        gui_support.pump(100)
        self.asked, self.answer = [], True
        self.e.confirm_remove_device = lambda name: self.asked.append(name) or self.answer
        self.e.confirm_remove_app = lambda name: self.asked.append(name) or self.answer

    def press(self, function):
        """Aperta e solta o botão que faz `function` no mapeamento atual do controle."""
        code = self.e.button_mapping[function]
        for value in (1, 0):
            self.e.handle_controller_event(types.SimpleNamespace(type=ecodes.EV_KEY, code=code, value=value))
        gui_support.pump(80)

    def key(self, keyval):
        self.e.on_keyboard_key(None, types.SimpleNamespace(keyval=keyval, state=Gdk.ModifierType(0)))
        gui_support.pump(80)

    def choose(self, table, row):
        self.e._focus(table, select_tree=True, row_index=row)
        gui_support.pump(80)

    def focus(self):
        return self.e.win.get_focus()

    def device_ids(self):
        return [row[2] for row in self.e.device_store]

    def app_names(self):
        return [row[0] for row in self.e.store]


class DeviceTable(TableBase):
    def test_remover_o_do_meio_pelo_controle(self):
        """O defeito relatado: escolher o 2º e removê-lo indo ao botão Remover."""
        ids = self.device_ids()
        self.assertEqual(len(ids), 3)
        self.choose(self.e.device_view, 1)
        self.press("dpad_right")
        self.assertIs(self.focus(), self.e.remove_device_button)
        self.press("confirm")
        self.assertEqual(self.device_ids(), [ids[0], ids[2]])

    def test_esquerda_tambem_leva_ao_botao(self):
        self.choose(self.e.device_view, 1)
        self.press("dpad_left")
        self.assertIs(self.focus(), self.e.remove_device_button)
        self.assertEqual(self.e.selected_device_index(), 1)

    def test_voltar_do_botao_cai_na_linha_escolhida(self):
        self.choose(self.e.device_view, 0)
        self.press("dpad_right")
        self.press("dpad_up")
        self.assertIs(self.focus(), self.e.device_view)
        self.assertEqual(self.e.selected_device_index(), 0)

    def test_x_remove_a_linha(self):
        ids = self.device_ids()
        self.choose(self.e.device_view, 1)
        self.press("close")
        self.assertEqual(self.device_ids(), [ids[0], ids[2]])
        self.assertIs(self.focus(), self.e.device_view, "continua na tabela")

    def test_delete_remove_a_linha(self):
        ids = self.device_ids()
        self.choose(self.e.device_view, 0)
        self.key(Gdk.KEY_Delete)
        self.assertEqual(self.device_ids(), ids[1:])

    def test_y_continua_marcando_abrir(self):
        self.choose(self.e.device_view, 1)
        before = self.e.device_store[1][0]
        self.press("edit")
        self.assertNotEqual(self.e.device_store[1][0], before)
        self.assertEqual(len(self.device_ids()), 3)

    def test_x_segue_o_remapeamento(self):
        ids = self.device_ids()
        self.e.button_mapping = dict(self.e.button_mapping, close=ecodes.BTN_TR2)
        self.choose(self.e.device_view, 1)
        self.press("close")
        self.assertEqual(self.device_ids(), [ids[0], ids[2]])

    def test_legenda_so_com_a_tabela_em_foco(self):
        self.e.hide_pointer_from_controller()
        self.choose(self.e.device_view, 0)
        self.assertIn("Remover", self.e.device_view.hint.get_text())
        self.assertNotIn("Editar", self.e.device_view.hint.get_text())
        self.assertEqual(self.e.view.hint.get_text(), "", "a da outra tabela fica vazia")
        self.e._focus(self.e.any)
        gui_support.pump(80)
        self.assertEqual(self.e.device_view.hint.get_text(), "")

    def test_legenda_logo_abaixo_de_cada_tabela_sem_mexer_no_resto(self):
        """1.0.0 (beta.15, 2.5): a legenda ficava no rodapé da janela, longe da tabela, e passava despercebida."""
        self.e.hide_pointer_from_controller()
        for table, below in ((self.e.view, self.e.action_buttons[0]), (self.e.device_view, self.e.remove_device_button)):
            with self.subTest(table=table.get_name()):
                section = table.hint.get_parent()       # a página rola: as posições contam dentro da seção

                def y(widget):
                    return widget.translate_coordinates(section, 0, 0)[1]
                self.e._focus(self.e.any)
                gui_support.pump(80)
                before = y(below)
                self.choose(table, 0)
                self.assertNotEqual(table.hint.get_text(), "")
                self.assertTrue(table.hint.get_mapped())
                self.assertGreaterEqual(y(table.hint), y(table.scroller) + table.scroller.get_allocated_height(),
                                        "abaixo da tabela")
                self.assertLess(y(table.hint), y(below), "acima dos botões dela")
                self.assertEqual(y(below), before, "nada se mexe")

    def test_x_seguidos_removem_um_de_cada_vez_sem_fechar(self):
        """Code review: depois de remover, a tabela ficava sem linha e o segundo X salvava e fechava a janela."""
        launched = []
        self.e.open_launcher = lambda: launched.append(True) or False
        ids = self.device_ids()
        self.choose(self.e.device_view, 1)
        self.press("close")
        self.press("close")
        self.assertEqual(self.device_ids(), [ids[0]])
        self.assertEqual(launched, [])
        self.assertIs(self.focus(), self.e.device_view)

    def test_x_sem_linha_nao_fecha(self):
        launched = []
        self.e.open_launcher = lambda: launched.append(True) or False
        self.choose(self.e.device_view, 0)
        self.e.device_view.get_selection().unselect_all()
        gui_support.pump(80)
        self.press("close")
        self.assertEqual(launched, [])
        self.assertEqual(len(self.device_ids()), 3)

    def test_legenda_sem_remover_para_controle_conectado(self):
        self.e.hide_pointer_from_controller()
        self.choose(self.e.device_view, 0)
        self.e.device_store[0][3] = "Conectado"
        self.e.update_table_hint()
        self.assertEqual(self.e.device_view.hint.get_text(), "")

    def test_legenda_no_modo_teclado(self):
        self.e.keyboard_mouse_active = True
        self.choose(self.e.device_view, 0)
        self.assertIn("DEL", self.e.device_view.hint.get_text())


class AppTable(TableBase):
    def test_direita_leva_a_editar_mantendo_a_linha(self):
        self.choose(self.e.view, 1)
        self.press("dpad_right")
        self.assertIs(self.focus(), self.e.action_buttons[1])
        self.assertEqual(self.e.selected_index(), 1)
        self.press("dpad_right")
        self.press("confirm")
        self.assertEqual(self.app_names(), ["App 1", "App 3"], "Remover age sobre a linha escolhida")

    def test_voltar_dos_botoes_cai_na_linha_escolhida(self):
        self.choose(self.e.view, 0)
        self.press("dpad_right")
        self.press("dpad_up")
        self.assertIs(self.focus(), self.e.view)
        self.assertEqual(self.e.selected_index(), 0)

    def test_x_remove_e_y_edita(self):
        edited = []
        self.e.edit_app = lambda *_args: edited.append(self.e.selected_index())
        self.choose(self.e.view, 1)
        self.press("edit")
        self.assertEqual(edited, [1])
        self.press("close")
        self.assertEqual(self.asked, ["App 2"], "pelo atalho, pergunta antes")
        self.assertEqual(self.app_names(), ["App 1", "App 3"])

    def test_x_cancelado_nao_remove(self):
        """Code review: até a beta.15 X na tabela voltava ao Launcher; quem ainda o usa para sair não perde o app."""
        self.answer = False
        self.choose(self.e.view, 0)
        self.press("close")
        self.assertEqual(len(self.app_names()), 3)
        self.assertIs(self.focus(), self.e.view)

    def test_remover_o_ultimo_app_e_apertar_x_de_novo_nao_fecha(self):
        launched = []
        self.e.open_launcher = lambda: launched.append(True) or False
        self.choose(self.e.view, 0)
        for _ in range(4):
            self.press("close")
        self.assertEqual(self.app_names(), [])
        self.assertEqual(launched, [])
        self.assertEqual(self.e.view.hint.get_text(), "", "sem linha, nada a oferecer")

    def test_delete_remove(self):
        self.choose(self.e.view, 2)
        self.key(Gdk.KEY_Delete)
        self.assertEqual(self.app_names(), ["App 1", "App 2"])

    def test_legenda_mostra_remover_e_editar(self):
        self.e.hide_pointer_from_controller()
        self.choose(self.e.view, 0)
        text = self.e.view.hint.get_text()
        self.assertIn("Remover", text)
        self.assertIn("Editar", text)

    def test_x_fora_da_tabela_nao_remove(self):
        self.e._focus(self.e.debug)
        gui_support.pump(80)
        launched = []
        self.e.open_launcher = lambda: launched.append(True) or False
        self.press("close")
        self.assertEqual(len(self.app_names()), 3)
        self.assertEqual(launched, [True], "fora da tabela o X continua salvando e voltando ao Launcher")


if __name__ == "__main__":
    unittest.main()
