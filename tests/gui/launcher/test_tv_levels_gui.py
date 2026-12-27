"""Aba Tela e som com a TV LG pareada: a luz de cada tela e a TV na troca em prova. A TV e o sistema são de mentira."""
import threading
import unittest
from dataclasses import replace
from unittest import mock

import gui_support

HOME = gui_support.bootstrap()

import monitor_main as cl  # noqa: E402
from config_support import sample_config  # noqa: E402
from display_support import FakeDisplayService, laptop, laptop_only, place, state, tv  # noqa: E402
from modules import lgtv  # noqa: E402
from system import sound  # noqa: E402
from system.displays import guard  # noqa: E402
from ui.launcher import levels, levels_view, screens, window as launcher_window  # noqa: E402

cl.initialize_runtime_dependencies()
TV_ON = tv("3840x2160@60.0")
ONLY_TV = state(laptop(None), TV_ON, layout=[place("HDMI-0", "3840x2160@60.0")])
BOTH = state(laptop(), TV_ON, layout=[place("eDP-1-1", "1920x1080@144.0"), place("HDMI-0", "3840x2160@60.0", x=1920, primary=False)])


SAME = state(laptop("1920x1080@144.0"), tv("1920x1080@60.0"), layout=[
    replace(place("eDP-1-1", "1920x1080@144.0"), outputs=(("eDP-1-1", "1920x1080@144.0"), ("HDMI-0", "1920x1080@60.0")))])


class FakeTvLevels:
    def __init__(self, sent, found):
        self.sent, self.found, self.closed = sent, found, False

    def read(self, _monitor):
        return dict(self.found)

    def write_light(self, percent):
        self.sent.append(("tv-light", percent))

    def send_volume(self, change):
        self.sent.append(("tv-volume", change.percent, change.muted))

    def close(self):
        self.closed = True


class TvInTab(unittest.TestCase):
    def setUp(self):
        memory = mock.patch.dict(levels.LAST_SEEN, clear=True)
        memory.start()
        self.addCleanup(memory.stop)

    def open(self, displays=ONLY_TV, light=96, paired=True, size=(900, 550)):
        self.sent, self.trials = [], mock.Mock(**{"start.return_value": False})
        self.lg = FakeTvLevels(self.sent, {"tv-light": light, "tv-volume": sound.Level(21, False)})
        self.service = FakeDisplayService(displays, [])
        for target, name, value in (
                (levels.brightness, "read", lambda: 80), (levels.sound, "read", lambda: sound.Level(60, False)),
                (levels.brightness, "write", lambda percent: self.sent.append(("brightness", percent))),
                (levels.sound, "send", lambda change: self.sent.append(("volume", change.percent, change.muted))),
                (levels, "TvLevels", lambda: self.lg), (screens, "TvTrial", lambda: self.trials),
                (lgtv.MODULE, "known", lambda: lgtv.Tv("10.0.0.2", "chave") if paired else None),
                (screens, "DisplayService", lambda _call_soon: self.service),
                (launcher_window, "launcher_window_size", lambda *_screen: size),
                (launcher_window.ControllerDialog, "start_gamepads", lambda dialog: None)):
            patch = mock.patch.object(target, name, value)
            patch.start()
            self.addCleanup(patch.stop)
        self.dialog = launcher_window.ControllerDialog(None, sample_config(), initial_input_mode="gamepad")
        self.dialog.show()
        self.addCleanup(lambda: self.dialog.closed or self.dialog.close())
        gui_support.wait_shown(self.dialog.window)
        self.show_tab("levels")
        self.view = self.dialog.levels_view
        self.assertTrue(gui_support.pump_until(lambda: "volume" in self.dialog.levels, 3000))
        self.dialog._query_levels()                     # com as telas já conhecidas
        self.assertTrue(gui_support.pump_until(lambda: "tv-light" in self.dialog.levels or not paired, 3000))
        gui_support.pump(50)
        return self.dialog

    def show_tab(self, name):
        self.dialog.show_screen(next(each for each in self.dialog.screens if each.id == name))
        self.view = self.dialog.levels_view

    def go(self, *directions):
        for direction in directions:
            self.dialog.move_toward(direction)
        return self.dialog.level_selected()

    def shown(self):
        return [item for item in levels_view.ASIDE if self.view.rows[item].get_visible()]

    def sent_soon(self, *expected):
        self.assertTrue(gui_support.pump_until(lambda: self.sent == list(expected), 2000), self.sent)

    def test_as_barras_e_as_setas_seguem_as_telas_acesas(self):
        for displays, wanted in ((ONLY_TV, ["tv-light", "volume", "more-sound"]), (laptop_only(tv()), ["brightness", "volume"]),
                                 (BOTH, ["brightness", "more-light", "volume", "more-sound"]),
                                 (SAME, ["brightness", "more-light", "volume", "more-sound"])):
            with self.subTest(wanted=wanted):
                self.open(displays)
                self.assertEqual(self.shown(), wanted)
                self.dialog.close()

    def test_a_seta_abre_e_fecha_a_segunda_barra_com_o_controle(self):
        self.open(BOTH)
        self.assertEqual(self.go("right"), "more-light")
        self.dialog.perform("open-selected")
        self.assertEqual(self.shown(), ["brightness", "tv-light", "more-light", "volume", "more-sound"])
        self.assertEqual(self.dialog.level_selected(), "more-light")
        self.assertEqual(self.go("left"), "tv-light")
        self.go("right")
        self.dialog.perform("open-selected")
        self.assertEqual(self.shown(), ["brightness", "more-light", "volume", "more-sound"])

    def test_a_seta_abre_com_o_mouse(self):
        self.open(BOTH)
        self.view.rows["more-sound"].clicked()
        self.assertEqual(self.shown(), ["brightness", "more-light", "volume", "tv-volume", "more-sound"])

    def test_trocar_as_telas_troca_as_barras_na_hora(self):
        self.open(BOTH)
        self.dialog.toggle_more("more-light")
        self.service.state = ONLY_TV
        self.service.refresh()
        self.assertEqual(self.shown(), ["tv-light", "volume", "more-sound"])

    def test_so_com_a_tv_a_seta_do_som_abre_o_volume_dela(self):
        """Pedido do desenvolvedor: em Segunda Tela só havia o som do computador."""
        self.open(ONLY_TV)
        self.assertEqual([self.go()] + [self.go("right") for _ in range(2)], ["tv-light", "volume", "more-sound"])
        self.dialog.perform("open-selected")
        self.assertEqual(self.shown(), ["tv-light", "volume", "tv-volume", "more-sound"])
        self.assertEqual(self.go("left", "up"), "tv-volume")
        self.sent_soon(("tv-volume", 22, False))
        self.go("right")
        self.dialog.perform("open-selected")
        self.assertEqual(self.shown(), ["tv-light", "volume", "more-sound"])

    def test_abertas_a_dica_diz_de_quem_e_a_barra(self):
        self.open(BOTH)
        tips = lambda *kinds: [self.view.rows[kind].get_tooltip_text() for kind in kinds]
        self.assertEqual(tips("brightness", "volume"), ["Brilho", "Som"])
        self.dialog.toggle_more("more-light")
        self.dialog.toggle_more("more-sound")
        self.assertEqual(tips("brightness", "tv-light", "volume", "tv-volume"), ["Brilho do notebook", "Brilho da TV", "Som do computador", "Som da TV"])

    def test_sem_tv_pareada_a_aba_e_a_de_sempre(self):
        self.open(BOTH, paired=False)
        self.assertEqual(self.shown(), ["brightness", "volume"])

    def test_a_barra_da_tv_muda_a_luz_dela(self):
        self.open(BOTH)
        self.dialog.toggle_more("more-light")
        self.assertEqual(self.go("left", "down"), "tv-light")
        self.sent_soon(("tv-light", 90))

    def test_a_barra_da_tv_muda_o_som_dela_aos_poucos_e_o_tira(self):
        self.open(BOTH)
        self.dialog.toggle_more("more-sound")
        self.assertEqual(self.go("left", "up"), "tv-volume")
        self.sent_soon(("tv-volume", 22, False))
        self.dialog.perform("open-selected")
        self.sent_soon(("tv-volume", 22, False), ("tv-volume", None, True))
        self.assertEqual(self.view.muted, {"volume": False, "tv-volume": True})

    def test_o_controle_passa_por_tudo_na_ordem_da_tela(self):
        self.open(BOTH)
        self.dialog.toggle_more("more-light")
        self.dialog.toggle_more("more-sound")
        self.dialog.level_chosen = "brightness"
        self.assertEqual([self.go()] + [self.go("right") for _ in range(6)], [*levels_view.ASIDE, "modes"])
        self.dialog.level_chosen = "apply"              # nele, os lados não mudam valor
        self.assertEqual(self.go("left"), "more-sound")

    def test_a_barra_do_som_e_so_a_do_computador(self):
        self.open()
        self.go("right", "up")
        self.sent_soon(("volume", 70, False))
        self.dialog.perform("open-selected")
        self.sent_soon(("volume", 70, False), ("volume", None, True))

    def reopen(self, displays=ONLY_TV):
        """Outra abertura, com a TV sem responder até `answer.set()`. Devolve `answer` e as barras vistas, em ordem."""
        answer, seen, read, show = threading.Event(), [], self.lg.read, levels_view.LevelsView.show_levels

        def record(view, *args):
            show(view, *args)
            now = [item for item in levels_view.ASIDE if view.rows[item].get_visible()]
            if seen[-1:] != [now]:
                seen.append(now)
        self.lg.read = lambda monitor: answer.wait(5) and read(monitor)
        self.addCleanup(answer.set)
        patch = mock.patch.object(levels_view.LevelsView, "show_levels", record)
        patch.start()
        self.addCleanup(patch.stop)
        self.service = FakeDisplayService(displays, [])
        self.dialog = launcher_window.ControllerDialog(None, sample_config(), initial_input_mode="gamepad")
        self.dialog.show()
        self.addCleanup(lambda dialog=self.dialog: dialog.closed or dialog.close())
        gui_support.wait_shown(self.dialog.window)
        self.show_tab("levels")
        self.assertTrue(gui_support.pump_until(lambda: "volume" in self.dialog.levels and not self.dialog._levels_reading, 3000))
        return answer, seen

    def test_ao_reabrir_as_barras_da_tv_nao_somem_nem_piscam(self):
        self.open(ONLY_TV)
        self.dialog.close()
        answer, seen = self.reopen()
        self.assertEqual(self.go(), "tv-light")
        self.go("up")
        self.dialog._on_level_changed("tv-light", 10)           # o mouse
        self.assertEqual((self.sent, self.view.bars["tv-light"].percent), ([], 96), "um nível antigo não vai para a TV")
        answer.set()
        self.assertTrue(gui_support.pump_until(lambda: not self.dialog.level_recalled, 1000))
        self.go("down")
        self.sent_soon(("tv-light", 90))
        self.assertEqual(seen, [["tv-light", "volume", "more-sound"]])

    def test_na_primeira_vez_a_luz_do_notebook_nao_aparece_e_a_tv_e_lida_na_hora(self):
        self.open(ONLY_TV)
        self.dialog.close()
        levels.LAST_SEEN.clear()
        with mock.patch.object(levels, "POLL_MS", 60000):
            answer, seen = self.reopen()
            answer.set()
            self.assertTrue(gui_support.pump_until(lambda: "tv-light" in self.dialog.levels, 1000))
        self.assertEqual([each for each in seen if each], [["volume"], ["tv-light", "volume", "more-sound"]])

    def test_com_outras_telas_a_lembranca_cede_ao_que_ha(self):
        self.open(ONLY_TV)
        self.dialog.close()
        self.reopen(laptop_only(tv()))
        self.assertEqual(self.shown(), ["brightness", "volume"])

    def test_uma_leitura_que_falha_nao_troca_a_barra_na_hora(self):
        self.open()
        self.dialog._apply_tv_levels({"tv-light": None}, float("inf"))
        self.assertEqual(self.shown(), ["tv-light", "volume", "more-sound"])
        self.dialog.tv_seen["tv-light"] -= levels.TV_LOST_S
        self.dialog._apply_tv_levels({"tv-light": None}, float("inf"))
        self.assertEqual(self.shown(), ["volume", "more-sound"])

    def test_cabe_nas_duas_janelas(self):
        for size in ((900, 550), (640, 400)):
            with self.subTest(size=size):
                self.open(BOTH, size=size)
                for arrow in ("more-light", "more-sound"):
                    self.dialog.toggle_more(arrow)
                    gui_support.pump(100)
                self.assertEqual(tuple(self.dialog.window.get_size()), size, "a aba não aumenta a janela")
                edges = []
                for item in (*levels_view.ASIDE, "size"):
                    x, _y = self.view.rows[item].translate_coordinates(self.dialog.window, 0, 0)
                    edges += [x, x + self.view.rows[item].get_allocated_width()]
                self.assertEqual(edges, sorted(edges))
                self.assertTrue(0 <= edges[0] and edges[-1] <= size[0], edges)
                self.dialog.close()

    def test_a_tv_acompanha_a_prova_ate_a_resposta(self):
        for event, kept in ((guard.KEPT, True), (guard.REVERTED, False), (guard.FAILED, False)):
            with self.subTest(event=event):
                self.open(laptop_only(tv()))
                self.dialog.display_choice.choose_arrangement(self.dialog.display_choice.arrangements()[-1])
                self.dialog.apply_displays()
                self.assertEqual(self.trials.start.call_args.args[1], self.service.trials[-1].layout)
                self.trials.end.assert_not_called()
                self.service.trials[-1].on_event(event, "")
                self.trials.end.assert_called_once_with(kept=kept)
                self.dialog.close()

    def wait_for_tv(self):
        """Pede as duas telas com a TV desligada; devolve por onde ela avisa que está pronta."""
        self.open(laptop_only(tv()))
        self.trials.start.return_value = True
        self.service.safe = ("só a embutida",)
        self.dialog.display_choice.choose_arrangement(self.dialog.display_choice.arrangements()[-1])
        self.dialog.apply_displays()
        return self.trials.start.call_args.args[2]

    def test_a_troca_e_a_contagem_so_comecam_com_a_tv_pronta(self):
        for shows, text in ((True, "voltam"), (False, "tela embutida")):
            with self.subTest(shows=shows):
                ready = self.wait_for_tv()
                gui_support.pump(50)
                self.assertEqual((self.service.trials, self.dialog.changing_displays), ([], True))
                self.assertTrue(guard.trial_running(), "o serviço não mexe nas telas enquanto isso")
                self.dialog.apply_displays()
                self.trials.start.assert_called_once()
                ready(shows)
                self.assertTrue(gui_support.pump_until(lambda: self.service.trials, 2000))
                self.assertEqual((self.service.safety["distrust"], self.service.safety["safe"]), (not shows, self.service.safe))
                self.service.trials[-1].on_event(guard.APPLIED, "")
                self.assertTrue(gui_support.pump_until(lambda: self.dialog.question_detail is not None, 2000))
                self.assertIn(text, self.dialog.question_detail.get_text())
                self.service.trials[-1].on_event(guard.REVERTED if shows else guard.SAFE, "")
                self.assertFalse(self.dialog.changing_displays)
                self.dialog.close()

    def test_fechar_o_launcher_enquanto_a_tv_liga_nao_troca_as_telas(self):
        ready = self.wait_for_tv()
        self.dialog.close()
        ready(True)
        gui_support.pump(100)
        self.assertEqual(self.service.trials, [])
        self.assertFalse(guard.trial_running())

    def test_fechar_o_launcher_sem_responder_devolve_a_tv(self):
        self.open()
        self.dialog.close()
        self.trials.end.assert_called_with(kept=False)
        self.assertTrue(self.lg.closed)


if __name__ == "__main__":
    unittest.main()
