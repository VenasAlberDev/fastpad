"""0.13.2: ao fechar o "Configurar iniciador", os cartões do Launcher davam um "pulinho".

O Launcher reconstruía o seletor inteiro: os cartões nasciam na posição base (sem a elevação do selecionado nem a do
app em execução) e subiam de novo. Aqui a altura de cada cartão é amostrada a cada quadro depois do retorno."""
import time
import unittest

import gui_support

HOME = gui_support.bootstrap()

from system import processes  # noqa: E402
import monitor_main as cl  # noqa: E402
from ui.launcher import window as launcher_window  # noqa: E402
from config.store import STORE  # noqa: E402
from config_support import sample_config, write_config  # noqa: E402

cl.initialize_runtime_dependencies()

RUNNING = set()
processes.application_process_pids = lambda app: [4242] if app.get("name") in RUNNING else []

CONFIG = {**sample_config(), "confirm_before_launch": True, "applications": [
    {"name": "Um", "command": "/bin/true", "arguments": ""},
    {"name": "Dois", "command": "/bin/true", "arguments": ""},
]}


class FinishedProcess:
    returncode = 0

    def poll(self):
        return 0


class VoltaDoEditor(unittest.TestCase):
    def setUp(self):
        RUNNING.clear()
        write_config(CONFIG)
        self.dialog = launcher_window.ControllerDialog(None, STORE.load(), initial_input_mode="keyboard")
        self.dialog.show()
        gui_support.pump(900)

    def tearDown(self):
        if not self.dialog.closed:
            self.dialog.close()

    def height(self, index):
        d = self.dialog
        return d.card_canvas.child_get_property(d.app_buttons[index], "y") - d.card_base_y

    def close_editor(self, config=None):
        """Simula o editor terminando; devolve as alturas amostradas [(cartão 0, cartão 1), ...]."""
        d = self.dialog
        if config is not None:
            write_config(config)
        d.app_editor_process = FinishedProcess()
        d.app_editor_active = True
        d.app_editor_name = d.apps[d.selection]["name"]
        d._poll_app_editor()
        samples = [(self.height(0), self.height(1))]
        end = time.monotonic() + 0.8
        while time.monotonic() < end:
            gui_support.pump(8)
            samples.append((self.height(0), self.height(1)))
        return samples

    def test_cartao_selecionado_nao_sai_do_lugar(self):
        self.assertEqual(self.height(0), -6, "o selecionado fica elevado")
        samples = self.close_editor()
        self.assertEqual({first for first, _second in samples}, {-6}, "nenhum quadro pode voltar à base")

    def test_sem_mudanca_os_cartoes_nem_sao_recriados(self):
        before = list(self.dialog.app_buttons)
        self.close_editor()
        self.assertEqual(self.dialog.app_buttons, before)

    def test_app_em_execucao_continua_flutuando_sem_cair(self):
        RUNNING.add("Dois")
        self.assertTrue(gui_support.pump_until(lambda: self.height(1) < -4, 8000),
                        "o monitor de execução percebe e o cartão sobe")
        samples = self.close_editor()
        seconds = [second for _first, second in samples]
        self.assertLessEqual(max(seconds), -4, f"caiu até a base: {max(seconds)}")
        self.assertIn(1, self.dialog.running_app_indices)

    def test_nome_alterado_reconstroi_sem_pulo(self):
        changed = {**CONFIG, "applications": [{"name": "Um novo", "command": "/bin/true", "arguments": ""},
                                              CONFIG["applications"][1]]}
        self.dialog.app_editor_process = None
        write_config(changed)
        RUNNING.add("Dois")
        gui_support.pump(1800)
        d = self.dialog
        d.app_editor_process, d.app_editor_active, d.app_editor_name = FinishedProcess(), True, "Um novo"
        d._poll_app_editor()
        samples = [(self.height(0), self.height(1))]
        for _ in range(60):
            gui_support.pump(8)
            samples.append((self.height(0), self.height(1)))
        self.assertEqual(d.app_buttons[0].name_label.get_text(), "Um novo")
        self.assertEqual({first for first, _s in samples}, {-6})
        self.assertLessEqual(max(second for _f, second in samples), -4)

    def test_comando_alterado_passa_a_valer(self):
        changed = {**CONFIG, "applications": [{"name": "Um", "command": "/bin/false", "arguments": "-x"},
                                              CONFIG["applications"][1]]}
        self.close_editor(changed)
        self.assertEqual(self.dialog.apps[0]["command"], "/bin/false")
