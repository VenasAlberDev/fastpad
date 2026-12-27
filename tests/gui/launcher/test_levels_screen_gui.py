"""Aba Tela e som do Launcher: o brilho e o som, pelo controle e pelo mouse; o sistema é de mentira. As telas: `test_screens_tab_gui.py`."""
import unittest
from unittest import mock

import gui_support

HOME = gui_support.bootstrap()

import monitor_main as cl  # noqa: E402
from config_support import sample_config  # noqa: E402
from display_support import FakeDisplayService, laptop_only  # noqa: E402
from system import mouse_mode, sound  # noqa: E402
from ui.launcher import levels, screens, window as launcher_window  # noqa: E402

cl.initialize_runtime_dependencies()
PAD = "/dev/input/event-falso"


class LevelsScreen(unittest.TestCase):
    displays = laptop_only()

    def setUp(self):
        memory = mock.patch.dict(levels.LAST_SEEN, clear=True)          # o que outra abertura deixou
        memory.start()
        self.addCleanup(memory.stop)

    def open(self, light=80, volume=sound.Level(60, False), device=PAD, height=None):
        """O sistema é de mentira: `self.sent` guarda o que foi pedido a ele."""
        self.sent = []
        self.system = {"brightness": light, "volume": volume}
        for target, name, value in (
                (levels.brightness, "read", lambda: self.system["brightness"]),
                (levels.sound, "read", lambda: self.system["volume"]),
                (screens, "DisplayService", lambda _call_soon: FakeDisplayService(self.displays)),
                (levels.brightness, "write", lambda percent: self.sent.append(("brightness", percent))),
                (levels.sound, "send", lambda change: self.sent.append(
                    ("muted", change.muted) if change.percent is None else ("volume", change.percent)))):
            patch = mock.patch.object(target, name, value)
            patch.start()
            self.addCleanup(patch.stop)
        mouse_mode.publish("")
        self.addCleanup(mouse_mode.withdraw)
        size = launcher_window.launcher_window_size
        smaller = (lambda _width, _height: size(640, height)) if height else size
        with mock.patch.object(launcher_window.ControllerDialog, "start_gamepads", lambda dialog: None), \
                mock.patch.object(launcher_window, "launcher_window_size", smaller):
            dialog = launcher_window.ControllerDialog(None, sample_config(), initial_input_mode="keyboard")
            dialog.device_path = device
            dialog.show_mouse_mode_state()
            dialog.show()
        self.addCleanup(lambda: dialog.closed or dialog.close())
        gui_support.wait_shown(dialog.window)
        self.dialog = dialog
        self.assertEqual(dialog.levels, {}, "nada é lido antes de a aba aparecer")
        self.show_tab("levels")
        self.assertTrue(gui_support.pump_until(lambda: len(dialog.levels) == 2, 3000))
        gui_support.pump(50)
        return dialog

    def show_tab(self, name):
        self.dialog.show_screen(next(each for each in self.dialog.screens if each.id == name))

    def go(self, *directions):
        """A linha escolhida, ou o botão do canto que tem a seleção."""
        for direction in directions:
            self.dialog.move_toward(direction)
        return self.dialog.level_selected() if self.dialog.focus_target == "apps" else self.dialog.focus_target

    def percents(self):
        """Os das barras à vista."""
        view = self.dialog.levels_view
        return [bar.percent for kind, bar in view.bars.items() if view.rows[kind].get_visible()]

    def sent_soon(self, *expected):
        self.assertTrue(gui_support.pump_until(lambda: self.sent == list(expected), 2000), self.sent)

    def test_fica_logo_antes_do_menu_rapido(self):
        self.open()
        self.assertEqual([each.id for each in self.dialog.screens], ["windows", "levels", "quick-menu", "programs", "usage"])
        self.dialog.change_tab(1)
        self.assertEqual(self.dialog.screen.id, "quick-menu")

    def test_as_barras_ficam_em_pe_a_esquerda_e_as_opcoes_uma_sob_a_outra(self):
        for height in (None, 400):
            with self.subTest(height=height):
                dialog = self.open(height=height)
                places = {}
                for item in dialog.levels_view.usable():
                    row = dialog.levels_view.rows[item]
                    x, y = row.translate_coordinates(dialog.window, 0, 0)
                    places[item] = x, y, x + row.get_allocated_width(), y + row.get_allocated_height()
                light, volume, *options, reset = places.values()
                self.assertTrue(reset[1] >= options[-1][3] and reset[0] > options[-1][0], "Redefinir fica no canto, fora das opções")
                self.assertLessEqual(reset[3], dialog.window.get_allocated_height())
                self.assertTrue(light[2] <= volume[0] and volume[2] <= options[0][0], places)
                self.assertEqual(light[1], volume[1])
                self.assertEqual(len({x for x, *_rest in options}), 1)
                for above, below in zip(options, options[1:]):
                    self.assertGreaterEqual(below[1], above[3])
                self.assertEqual(dialog.levels_view.usable()[:2], ["brightness", "volume"])
                for bar in (dialog.levels_view.bars[kind] for kind in ("brightness", "volume")):
                    area = bar.get_range_rect()
                    self.assertGreater(area.height, 90, "há curso para a bolinha")
                    self.assertGreater(area.height, area.width)
                self.assertEqual(tuple(dialog.window.get_size()), tuple(dialog.window_size), "a aba não aumenta a janela")
                self.assertEqual(self.percents(), [80, 60])
                dialog.close()

    def test_o_controle_alcanca_tudo_e_para_cima_vai_aos_botoes_do_canto(self):
        self.open()
        self.assertEqual(self.go(), "brightness")
        self.assertEqual([self.go("right") for _ in range(2)], ["volume", "size"])
        self.assertEqual([self.go("down") for _ in range(4)], ["rate", "scale", "apply", "reset"])
        self.assertEqual(self.go("down"), "reset")
        self.assertTrue(self.dialog.levels_view.rows["reset"].get_style_context().has_class("selected"))
        self.assertEqual([self.go("left") for _ in range(3)], ["volume", "brightness", "brightness"])
        self.assertEqual([self.go("right") for _ in range(2)], ["volume", "reset"], "volta à linha de onde saiu")
        self.assertEqual([self.go("up") for _ in range(5)], ["apply", "scale", "rate", "size", "bluetooth"])
        self.assertTrue(self.dialog.levels_view.get_style_context().has_class("away"))
        self.assertEqual(self.go("down"), "size")
        self.assertEqual(self.sent, [], "andar não muda nível nenhum")

    def test_cima_e_baixo_mudam_a_barra_e_a_selecao_fica(self):
        self.open()
        self.assertEqual(self.go("down"), "brightness")
        self.sent_soon(("brightness", 70))
        self.assertEqual(self.go("right", "up"), "volume")
        self.sent_soon(("brightness", 70), ("volume", 70))

    def test_segurar_para_cima_para_no_maximo_e_um_toque_novo_sai_da_barra(self):
        self.open(light=90)
        self.assertEqual(self.go("up", "up", "up"), "brightness")
        self.assertEqual(self.percents()[0], 100)
        with mock.patch.object(levels, "HOLD_S", 0):
            self.assertEqual(self.go("up"), "bluetooth")

    def test_um_lado_sem_mais_valores_leva_as_barras_mas_segurar_nao(self):
        self.open()
        self.assertEqual(self.go("right", "right", "left"), "size", "a resolução diminuiu")
        while self.dialog.display_choice.size_index:
            self.go("left")
        self.assertEqual(self.go("left", "left"), "size", "segurando, para na menor")
        with mock.patch.object(levels, "HOLD_S", 0):
            self.assertEqual(self.go("left"), "volume")

    def test_confirmar_no_som_o_tira_e_devolve(self):
        dialog = self.open()
        dialog.perform("open-selected")
        self.assertEqual((dialog.closed, dialog.mode, self.sent), (False, "levels", []), "no brilho, nada a confirmar")
        self.go("right")
        dialog.perform("open-selected")
        self.sent_soon(("muted", True))
        self.assertTrue(dialog.levels_view.muted["volume"])
        dialog.perform("open-selected")
        self.sent_soon(("muted", True), ("muted", False))

    def test_sem_brilho_ou_sem_som_a_linha_some_e_as_telas_ficam(self):
        self.open(light=None)
        self.assertFalse(self.dialog.levels_view.rows["brightness"].get_visible())
        self.assertEqual(self.go(), "volume")
        self.go("down")
        self.dialog.apply_levels({"brightness": None, "volume": None})
        self.assertEqual(self.go(), "size", "a saída de som sumiu com a seleção nela")

    def test_sem_nada_a_mudar_o_controle_nao_se_perde(self):
        self.displays = None
        self.open(light=None, volume=None)
        self.assertEqual(self.dialog.levels_view.usable(), [])
        self.assertIsNone(self.go("down"))
        self.dialog.perform("open-selected")
        self.assertEqual(self.go("up"), "bluetooth")

    def test_o_mouse_na_barra_muda_e_escolhe_a_linha(self):
        dialog = self.open()
        dialog.levels_view.bars["volume"].emit("change-value", 1, 33.0)
        self.sent_soon(("volume", 35))
        self.assertEqual(self.go(), "volume")

    def test_mudar_por_fora_aparece_mas_nao_desfaz_o_que_a_pessoa_acabou_de_mudar(self):
        dialog = self.open()
        dialog.apply_levels({"brightness": 40, "volume": sound.Level(120, True)})
        self.assertEqual(self.percents(), [40, 120])
        self.assertEqual(self.sent, [], "mostrar não é mudar")
        self.go("up")
        dialog.apply_levels({"brightness": 40}, started=levels.time.monotonic())
        self.assertEqual(self.percents()[0], 50)

    def test_fora_da_aba_o_sistema_nao_e_lido(self):
        dialog = self.open()
        self.assertIsNotNone(dialog.level_source)
        self.show_tab("quick-menu")
        self.assertIsNone(dialog.level_source)
        self.show_tab("levels")
        self.assertEqual(self.percents(), [80, 60], "volta com o que já sabia")
        dialog.close()
        self.assertIsNone(dialog.level_source)

    def test_b_volta_ao_menu_rapido(self):
        dialog = self.open()
        dialog.perform("back")
        self.assertEqual((dialog.closed, dialog.screen.id), (False, "quick-menu"))


if __name__ == "__main__":
    unittest.main()
