"""0.11.0: o cartão do app mostra "Fechando app..." enquanto fecha, "Encerrado" ao terminar e volta ao normal."""
import threading
import unittest

import gui_support

HOME = gui_support.bootstrap()

from system import processes  # noqa: E402
import monitor_main as cl  # noqa: E402
from ui.launcher import window as launcher_window  # noqa: E402
from config_support import sample_config  # noqa: E402

cl.initialize_runtime_dependencies()

CONFIG = {**sample_config(), "confirm_before_launch": True}
CONFIG["applications"] = [
    {"name": "Um", "command": "/bin/true", "arguments": ""},
    {"name": "Dois", "command": "/bin/true", "arguments": ""},
]


def classes(button):
    return {name for name in ("running", "closing", "closed") if button.get_style_context().has_class(name)}


class CloseAnimation(unittest.TestCase):
    def setUp(self):
        # Os dublês entram antes da janela: ela consulta os processos ao abrir, e uma consulta real ainda em
        # andamento apagava depois o estado "em execução" montado aqui (falha com a máquina carregada).
        self.alive = threading.Event()      # enquanto setado o "processo" continua rodando
        self.alive.set()
        self.saved = (processes.is_application_running, processes.close_application_processes)
        processes.is_application_running = lambda app: self.alive.is_set()
        processes.close_application_processes = lambda app, **kwargs: True  # 0.11.1: ganhou kill_children/grace
        self.dialog = launcher_window.ControllerDialog(None, dict(CONFIG), initial_input_mode="keyboard")
        self.dialog.show()
        gui_support.pump(300)
        self.dialog.window_has_focus = True
        # app 0 em execução (cartão vermelho)
        self.dialog.apply_running_app_states({0})
        gui_support.pump(400)
        self.dialog.selection = 0

    def tearDown(self):
        processes.is_application_running, processes.close_application_processes = self.saved
        self.alive.set()
        if not self.dialog.closed:
            self.dialog.close()

    def label(self, index=0):
        return self.dialog.app_buttons[index].name_label.get_text()

    def test_estado_inicial_mostra_o_nome(self):
        self.assertEqual(self.label(0), "Um")
        self.assertEqual(classes(self.dialog.app_buttons[0]), {"running"})

    def test_fechando_app_aparece_enquanto_o_processo_vive(self):
        self.dialog.close_selected_app()
        gui_support.pump(300)
        self.assertEqual(self.label(0), "Fechando app...")
        self.assertIn("closing", classes(self.dialog.app_buttons[0]))
        self.assertEqual(self.label(1), "Dois", "o outro cartão não muda")
        self.alive.clear()                     # o app termina

    def test_encerrado_depois_volta_ao_normal(self):
        self.dialog.close_selected_app()
        gui_support.pump(200)
        self.alive.clear()
        self.assertTrue(gui_support.pump_until(lambda: self.label(0) == "Encerrado", 3000))
        self.assertEqual(classes(self.dialog.app_buttons[0]) - {"running"}, {"closed"})
        self.assertNotIn(0, self.dialog.running_app_indices)
        self.assertTrue(gui_support.pump_until(lambda: self.label(0) == "Um", 3000), "tem que voltar ao nome")
        self.assertEqual(classes(self.dialog.app_buttons[0]), set(), "sem running/closing/closed no fim")
        self.assertEqual(self.dialog.closed_flash, {})

    def test_refresh_periodico_nao_derruba_o_cartao_antes_do_fim(self):
        self.dialog.close_selected_app()
        gui_support.pump(150)
        self.dialog.apply_running_app_states(set())      # o varredor viu o processo sumir primeiro
        self.assertIn(0, self.dialog.running_app_indices, "só finish_app_close muda o estado")
        self.assertEqual(self.label(0), "Fechando app...")
        self.alive.clear()

    def test_fechamento_que_falha_restaura_o_cartao(self):
        self.dialog.close_selected_app()
        gui_support.pump(150)
        self.dialog.finish_app_close(0, True, True)      # ainda rodando após o prazo
        self.assertEqual(self.label(0), "Um")
        self.assertNotIn("closing", classes(self.dialog.app_buttons[0]))
        self.alive.clear()

    def test_o_cartao_pulsa_enquanto_fecha(self):
        self.dialog.close_selected_app()
        samples = []
        for _ in range(30):
            gui_support.pump(40)
            samples.append(self.dialog.app_buttons[0].get_opacity())
        self.alive.clear()
        self.assertGreater(max(samples) - min(samples), 0.08, f"sem pulsação: {samples}")

    def test_reabrir_a_lista_limpa_o_estado(self):
        self.dialog.close_selected_app()
        gui_support.pump(150)
        self.alive.clear()
        self.assertTrue(gui_support.pump_until(lambda: self.label(0) == "Encerrado", 3000))
        self.dialog.close()                                # fechar o Launcher no meio do "Encerrado"
        gui_support.pump(1400)                             # o timer pendente não pode quebrar nada
        self.assertTrue(self.dialog.closed)
