"""0.10.16 itens 3 e 4 na GUI real: catálogo de conhecidos e hotplug por eventos, com a varredura fora da tela."""
import json
import os
import time
import unittest

import gui_support

HOME = gui_support.bootstrap()

from ui.config import window as cg  # noqa: E402
from ui.config import devices_section  # noqa: E402
from devices import catalog as device_catalog  # noqa: E402
from gi.repository import Gtk  # noqa: E402

cg.find_gamepad = lambda path=None: None

PAD_A = {"id": "serial:AAA111", "name": "Pad A", "detail": "AAA111"}
PAD_B = {"id": "serial:BBB222", "name": "Pad B", "detail": "BBB222"}
BASE = {
    "config_version": 11, "any_controller": True, "confirm_before_launch": True,
    "debug_logging": False, "default_application": "App",
    "applications": [{"name": "App", "command": "/bin/true", "arguments": ""}],
    "autolaunch_devices": [], "button_mapping": {}, "button_mappings": {},
}


def rows(editor):
    return [tuple(r) for r in editor.device_store]


def widgets_of(container):
    out = []
    for child in container.get_children():
        out.append(child)
        if isinstance(child, Gtk.Container):
            out.extend(widgets_of(child))
    return out


class DeviceListBase(unittest.TestCase):
    connected = []

    def setUp(self):
        for name in ("known_devices.json", "known_devices.lock", "known_devices.json.corrupt"):
            (HOME / ".config" / "fastpad" / name).unlink(missing_ok=True)
        self.connected = []
        devices_section.scan_connected_gamepads = lambda: list(self.connected)
        self.editors = []

    def tearDown(self):
        for editor in self.editors:
            editor.win.destroy()

    def open(self, config=None):
        gui_support.write_config(HOME, config or BASE)
        editor = cg.Editor()
        self.editors.append(editor)
        gui_support.pump_until(lambda: not editor.device_scan_pending, 3000)
        return editor

    def refresh(self, editor):
        editor.refresh_device_list()
        gui_support.pump_until(lambda: not editor.device_scan_pending, 3000)
        gui_support.pump(50)


class KnownDevices(DeviceListBase):
    def test_conectado_sem_autolaunch_e_registrado_e_continua_apos_desconectar(self):
        editor = self.open()
        self.connected = [PAD_A]
        self.refresh(editor)
        self.assertEqual([(r[0], r[1], r[3]) for r in rows(editor)], [(False, "Pad A", "Conectado")])
        self.assertIn("serial:AAA111", device_catalog.load_known_devices(), "deve ser persistido sem marcar 'Abrir'")
        self.connected = []
        self.refresh(editor)
        self.assertEqual([(r[0], r[1], r[2], r[3]) for r in rows(editor)],
                         [(False, "Pad A", "serial:AAA111", "Desconectado")])

    def test_catalogo_sobrevive_a_reabrir_a_janela(self):
        editor = self.open()
        self.connected = [PAD_A, PAD_B]
        self.refresh(editor)
        editor.win.destroy()
        self.connected = []
        second = self.open()
        self.assertEqual(sorted(r[2] for r in rows(second)), ["serial:AAA111", "serial:BBB222"])
        self.assertTrue(all(r[3] == "Desconectado" for r in rows(second)))

    def test_reconexao_nao_duplica_e_preserva_marcacao_abrir(self):
        editor = self.open()
        self.connected = [PAD_A]
        self.refresh(editor)
        editor.device_store[0][0] = True        # usuário marca "Abrir"
        for _ in range(3):
            self.connected = []
            self.refresh(editor)
            self.connected = [PAD_A]
            self.refresh(editor)
        self.assertEqual([(r[0], r[2], r[3]) for r in rows(editor)], [(True, "serial:AAA111", "Conectado")])
        self.assertEqual(len(device_catalog.load_known_devices()), 1)

    def test_mesmo_modelo_com_seriais_diferentes_sao_duas_linhas(self):
        editor = self.open()
        self.connected = [{**PAD_A, "name": "8BitDo"}, {**PAD_B, "name": "8BitDo"}]
        self.refresh(editor)
        self.assertEqual(len(rows(editor)), 2)

    def test_autolaunch_antigo_entra_no_catalogo(self):
        cfg = dict(BASE, autolaunch_devices=[{"id": "serial:OLD", "name": "Pad antigo"}])
        editor = self.open(cfg)
        self.refresh(editor)
        self.assertEqual([(r[0], r[1], r[3]) for r in rows(editor)], [(True, "Pad antigo", "Desconectado")])
        self.assertIn("serial:OLD", device_catalog.load_known_devices())

    def test_config_json_nao_ganha_catalogo(self):
        editor = self.open()
        self.connected = [PAD_A]
        self.refresh(editor)
        editor.persist_changes()
        saved = json.loads((HOME / ".config" / "fastpad" / "config.json").read_text())
        self.assertNotIn("known_devices", saved)
        self.assertEqual(saved["autolaunch_devices"], [])

    def test_varios_controles_conhecidos_ficam_visiveis_sem_rolagem_interna(self):
        """Uma rolagem aninhada na tabela disputaria a roda com a rolagem principal."""
        editor = self.open()
        self.connected = [PAD_A, PAD_B, {"id": "serial:CCC333", "name": "Pad C", "detail": "CCC333"}]
        self.refresh(editor)
        gui_support.pump(300)
        inner = editor.device_view.get_parent()
        self.assertIsInstance(inner, Gtk.ScrolledWindow)
        adjustment = inner.get_vadjustment()
        self.assertLessEqual(adjustment.get_upper(), adjustment.get_page_size() + 1,
                             f"linhas cortadas: conteúdo={adjustment.get_upper()} visível={adjustment.get_page_size()}")

    def test_lista_vazia_diz_que_nao_ha_controle_e_o_que_fazer(self):
        editor = self.open()
        self.assertEqual(rows(editor), [(False, "Nenhum controle encontrado", "", "Conecte um controle")])


class Hotplug(DeviceListBase):
    def test_sem_polling_de_3s_quando_udev_funciona(self):
        editor = self.open()
        if not editor.hotplug_active:
            self.skipTest("pyudev indisponível neste ambiente")
        self.assertIsNone(editor.device_refresh_source)

    def test_evento_de_hotplug_atualiza_a_lista_sem_clique_e_sem_esperar_3s(self):
        editor = self.open()
        started = time.monotonic()
        self.connected = [PAD_A]
        editor.hotplug.handle_event("connect")
        ok = gui_support.pump_until(lambda: any(r[2] == "serial:AAA111" and r[3] == "Conectado" for r in rows(editor)), 2500)
        elapsed = time.monotonic() - started
        self.assertTrue(ok, "lista não atualizou após o evento de conexão")
        self.assertLess(elapsed, 1.5, f"atualização demorou {elapsed:.2f}s")
        started = time.monotonic()
        self.connected = []
        editor.hotplug.handle_event("disconnect")
        ok = gui_support.pump_until(lambda: any(r[2] == "serial:AAA111" and r[3] == "Desconectado" for r in rows(editor)), 2500)
        self.assertTrue(ok)
        self.assertLess(time.monotonic() - started, 1.5)
        self.assertEqual(len(rows(editor)), 1, "registro deve permanecer, sem duplicar")

    def test_varredura_fora_da_thread_da_tela_e_a_janela_responde_enquanto_ela_dura(self):
        """Beta.13: substitui a busca de `threading.Thread` e `GLib.idle_add` no código (test_source_device_scan)."""
        import threading
        editor = self.open()
        gate, threads, ticks = threading.Event(), [], []

        def slow_scan():
            threads.append(threading.current_thread())
            gate.wait(3)
            return [PAD_A]
        devices_section.scan_connected_gamepads = slow_scan
        started = time.monotonic()
        editor.refresh_device_list()
        self.assertLess(time.monotonic() - started, 0.5, "pedir a varredura não espera por ela")
        cg.GLib.timeout_add(20, lambda: ticks.append(1) or len(ticks) < 5)
        self.assertTrue(gui_support.pump_until(lambda: len(ticks) >= 5, 2000), "a tela continua rodando")
        self.assertTrue(threads and threads[0] is not threading.main_thread())
        self.assertFalse(any(r[2] == "serial:AAA111" for r in rows(editor)))
        gate.set()
        self.assertTrue(gui_support.pump_until(lambda: any(r[2] == "serial:AAA111" for r in rows(editor)), 3000),
                        "o resultado chega à tabela pela thread da tela")

    def test_resultado_que_chega_depois_de_fechar_nao_mexe_na_tela(self):
        import threading
        editor = self.open()
        gate, done = threading.Event(), threading.Event()

        def slow_scan():
            gate.wait(3)
            done.set()
            return [PAD_A]
        devices_section.scan_connected_gamepads = slow_scan
        editor.refresh_device_list()
        editor.win.destroy()
        self.editors.remove(editor)
        rebuilt = []
        editor._rebuild_device_table = lambda connected: rebuilt.append(connected)
        gate.set()
        self.assertTrue(done.wait(3))
        gui_support.pump(200)
        self.assertEqual(rebuilt, [], "o resultado não pode mexer na tabela de uma janela fechada")

    def test_evento_durante_varredura_em_andamento_nao_e_perdido(self):
        editor = self.open()
        import threading
        gate = threading.Event()
        first = [True]

        def slow_scan():
            if first[0]:
                first[0] = False
                gate.wait(2)
                return []
            return list(self.connected)
        devices_section.scan_connected_gamepads = slow_scan
        editor.refresh_device_list()                 # varredura lenta em andamento
        self.connected = [PAD_A]
        editor.refresh_device_list()                 # pedido durante a varredura
        gate.set()
        ok = gui_support.pump_until(lambda: any(r[2] == "serial:AAA111" for r in rows(editor)), 3000)
        self.assertTrue(ok, "o pedido feito durante a varredura foi descartado")

    def test_fallback_com_polling_quando_udev_indisponivel(self):
        original = devices_section.HotplugWatcher.start
        devices_section.HotplugWatcher.start = lambda self: False
        try:
            editor = self.open()
        finally:
            devices_section.HotplugWatcher.start = original
        self.assertFalse(editor.hotplug_active)
        self.assertIsNotNone(editor.device_refresh_source, "sem udev deve haver varredura periódica de reserva")

    def test_fechar_a_janela_para_o_monitor(self):
        editor = self.open()
        watcher = editor.hotplug
        editor.win.destroy()
        self.assertTrue(watcher._stopped)
        self.assertIsNone(watcher._observer)
        self.assertIsNone(editor.device_refresh_source)
