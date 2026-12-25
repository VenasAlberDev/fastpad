"""Janela Bluetooth (1.1.0) no Xvfb, sobre `FakeBluetoothTransport`: nada toca o Bluetooth real.

Confere o que a pessoa vê e faz: ligar, buscar, filtrar, parear e conectar controle e fone, bateria (com `—` quando
não há leitura), os três pedidos de pareamento, a proteção do botão A numa linha conectada, esquecer e os avisos.
"""
from __future__ import annotations

import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest import mock

import gui_support

HOME = gui_support.bootstrap()

from bluetooth_support import FakeBluetoothTransport, isolated_service  # noqa: E402
from config_support import sample_config  # noqa: E402
from devices.bluetooth.transport import TransportError  # noqa: E402
from sound_support import record_sounds  # noqa: E402
from ui.components.dialog import Dialog, MessageDialog  # noqa: E402
from ui.config import devices_section  # noqa: E402
from ui.config import window as cg  # noqa: E402
from ui.gtk import Gtk  # noqa: E402

cg.find_gamepad = lambda path=None: None

PAD = "0A:1B:2C:3D:4E:5F"
HEADSET = "AA:BB:CC:DD:EE:10"
KEYBOARD = "AA:BB:CC:DD:EE:01"


def devices():
    return [
        FakeBluetoothTransport.make_device(PAD, "DualSense", icon="input-gaming", paired=True, connected=True),
        FakeBluetoothTransport.make_device(HEADSET, "WH-1000XM5", icon="audio-headset", battery_percent=80),
        FakeBluetoothTransport.make_device(KEYBOARD, "Keychron K2", icon="input-keyboard"),
        FakeBluetoothTransport.make_device("AA:BB:CC:DD:EE:20", alias="AA-BB-CC-DD-EE-20"),   # beacon sem nome
    ]


class BluetoothWindow(unittest.TestCase):
    def setUp(self):
        devices_section.scan_connected_gamepads = lambda: []
        gui_support.write_config(HOME, sample_config())
        self.e = cg.Editor()
        self.addCleanup(self.e.win.destroy)
        gui_support.wait_shown(self.e.win)
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)

    def open(self, transport):
        self.transport = transport
        self.service = isolated_service(transport, self.folder)
        dialog = self.e.build_bluetooth_dialog(self.service)
        self.addCleanup(lambda: dialog.get_window() is not None and dialog.destroy())
        dialog.show_all()
        gui_support.wait_shown(dialog)
        return dialog

    @staticmethod
    def rows(dialog):
        return [tuple(row[:4]) for row in dialog.device_store]

    @staticmethod
    def row_of(dialog, address):
        return next(index for index, row in enumerate(dialog.device_store) if row[4] == address)

    def test_as_chaves_soam_como_as_outras_enquanto_o_servico_responde(self):
        transport = FakeBluetoothTransport(devices=devices())
        dialog = self.open(transport)
        dialog.table.set_cursor(Gtk.TreePath.new_from_indices([self.row_of(dialog, PAD)]))
        heard = record_sounds(self)
        transport.defer_operations.update({"set_powered", "set_trusted"})
        for switch in (dialog.auto_reconnect_switch, dialog.power_check):
            for _ in range(2):
                expected = "switch_off" if switch.get_active() else "switch_on"
                switch.confirm()
                self.assertEqual(heard(), [expected], switch.get_label())
                while transport.pending_ops:
                    transport.flush_next_pending()
                gui_support.pump(50)
                self.assertEqual(heard(), [], "a resposta do serviço não soa")

    def test_a_falha_que_chega_depois_toca_erro_uma_vez(self):
        transport = FakeBluetoothTransport(devices=devices())
        dialog = self.open(transport)
        heard = record_sounds(self)
        transport.defer_operations.add("set_powered")
        dialog.power_check.confirm()
        self.assertEqual(heard(), ["switch_off"])
        transport.flush_next_pending(error=TransportError("org.bluez.Error.Failed", "x"))
        gui_support.pump(50)
        self.assertEqual(heard(), ["error"])

    def test_a_chave_que_falha_toca_erro(self):
        transport = FakeBluetoothTransport(devices=devices())
        dialog = self.open(transport)
        heard = record_sounds(self)
        transport.next_errors["set_powered"] = TransportError("org.bluez.Error.Failed", "x")
        dialog.power_check.confirm()
        self.assertEqual(heard(), ["error"])
        self.assertTrue(dialog.power_check.get_active())

    def open_subdialog(self):
        windows = [w for w in Gtk.Window.list_toplevels()
                   if isinstance(w, Dialog) and w.get_visible() and w.get_transient_for() is not None
                   and isinstance(w.get_transient_for(), Dialog)]
        return windows[-1] if windows else None

    # --- adaptador, busca e filtro --------------------------------------------------------------
    def test_ligar_buscar_e_parar(self):
        adapter = replace(FakeBluetoothTransport().adapter, powered=False)
        dialog = self.open(FakeBluetoothTransport(adapter=adapter, devices=devices()))
        self.assertFalse(dialog.power_check.get_active())
        dialog.power_check.confirm()                        # o botão A na opção
        self.assertTrue(self.service.snapshot.adapter.powered)
        self.assertTrue(dialog.power_check.get_active())
        dialog.scan_button.confirm()
        self.assertEqual(dialog.scan_button.get_label(), "Parar busca")
        dialog.scan_button.confirm()
        self.assertEqual(dialog.scan_button.get_label(), "Buscar")
        self.assertIn(("stop_discovery", "/org/bluez/hci0"), self.transport.calls)

    def test_repetir_a_acao_que_falha_mostra_o_aviso_de_novo(self):
        adapter = replace(FakeBluetoothTransport().adapter, powered=False)
        dialog = self.open(FakeBluetoothTransport(adapter=adapter, devices=devices()))
        for _attempt in range(2):
            dialog.scan_button.confirm()
            self.assertIn("desligado", dialog.status_label.get_text())

    def test_filtro_tipo_e_bateria(self):
        dialog = self.open(FakeBluetoothTransport(devices=devices()))
        # padrão "Controles e áudio": o beacon sem nome não aparece
        self.assertEqual(self.rows(dialog), [
            ("DualSense", "Controle", "—", "Conectado"),
            ("WH-1000XM5", "Áudio", "—", "Disponível"),
            ("Keychron K2", "Teclado", "—", "Disponível"),
        ])
        dialog.filter_dropdown.choose(2)                    # "Só áudio"
        self.assertEqual([row[0] for row in self.rows(dialog)], ["WH-1000XM5"])
        dialog.filter_dropdown.choose(4)                    # "Todos": o beacon aparece pelo endereço
        self.assertIn("AA:BB:CC:DD:EE:20", [row[0] for row in self.rows(dialog)])

    def test_bateria_carregando_e_do_fone(self):
        batt = self.folder / "power_supply" / "ps-controller-battery-0a:1b:2c:3d:4e:5f"
        batt.mkdir(parents=True)
        for name, value in (("type", "Battery"), ("capacity", "70"), ("status", "Charging")):
            (batt / name).write_text(value + "\n", encoding="utf-8")
        headset = FakeBluetoothTransport.make_device(HEADSET, "WH-1000XM5", icon="audio-headset", paired=True,
                                                     connected=True, battery_percent=80)
        dialog = self.open(FakeBluetoothTransport(devices=[devices()[0], headset]))
        self.assertEqual([row[2] for row in self.rows(dialog)], ["70% ⚡", "80%"])

    # --- conectar, proteção do A, desconectar e esquecer ----------------------------------------
    def test_botao_a_pareia_e_conecta_mas_nao_derruba_o_conectado(self):
        dialog = self.open(FakeBluetoothTransport(devices=devices()))
        dialog._on_row_confirmed(self.row_of(dialog, PAD))
        self.assertNotIn("disconnect", [call[0] for call in self.transport.calls])
        self.assertIn("já está conectado", dialog.status_label.get_text())

        dialog._on_row_confirmed(self.row_of(dialog, HEADSET))
        calls = [call[0] for call in self.transport.calls]
        self.assertLess(calls.index("pair"), calls.index("set_trusted"))
        self.assertLess(calls.index("set_trusted"), calls.index("connect"))
        self.assertEqual(dialog.device_store[self.row_of(dialog, HEADSET)][3], "Conectado")
        self.assertEqual(dialog.device_store[self.row_of(dialog, HEADSET)][2], "80%")

    def test_estado_intermediario_ao_conectar(self):
        transport = FakeBluetoothTransport(devices=devices())
        transport.defer_operations.add("connect")
        dialog = self.open(transport)
        dialog.table.set_cursor(Gtk.TreePath.new_from_indices([self.row_of(dialog, HEADSET)]))
        dialog.connect_button.confirm()
        self.assertEqual(dialog.device_store[self.row_of(dialog, HEADSET)][3], "Conectando…")
        transport.flush_next_pending()
        self.assertEqual(dialog.device_store[self.row_of(dialog, HEADSET)][3], "Conectado")

    def test_desconectar_e_esquecer_com_confirmacao(self):
        dialog = self.open(FakeBluetoothTransport(devices=devices()))
        dialog.table.set_cursor(Gtk.TreePath.new_from_indices([self.row_of(dialog, PAD)]))
        self.assertFalse(dialog.table.can_remove(self.row_of(dialog, PAD)), "conectado não se esquece")
        dialog.disconnect_button.confirm()
        self.assertEqual(dialog.device_store[self.row_of(dialog, PAD)][3], "Pareado")
        self.assertTrue(dialog.table.can_remove(self.row_of(dialog, PAD)))

        with mock.patch.object(MessageDialog, "ask", lambda _self: Gtk.ResponseType.CANCEL):
            dialog.forget_button.confirm()
        self.assertEqual(dialog.status_label.get_text(), "Esquecer cancelado.")
        self.assertIn(PAD, [row[4] for row in dialog.device_store])
        with mock.patch.object(MessageDialog, "ask", lambda _self: Gtk.ResponseType.OK):
            dialog.forget_button.confirm()
        self.assertNotIn(PAD, [row[4] for row in dialog.device_store])

    def test_legenda_do_atalho_de_esquecer(self):
        pad = replace(devices()[0], connected=False)
        dialog = self.open(FakeBluetoothTransport(devices=[pad]))
        self.e.active_bluetooth_dialog = dialog
        self.addCleanup(setattr, self.e, "active_bluetooth_dialog", None)
        self.e.keyboard_mouse_active = True
        with mock.patch.object(self.e, "active_window", lambda: dialog):
            dialog.table.grab_focus()
            dialog.table.set_cursor(Gtk.TreePath.new_from_indices([0]))
            self.e.update_table_hint()
        self.assertTrue(dialog.table.hint.get_text().endswith(": Esquecer"), dialog.table.hint.get_text())

    # --- os três pedidos de pareamento ----------------------------------------------------------
    def test_confirmar_codigo(self):
        transport = FakeBluetoothTransport(devices=devices())
        transport.set_pairing_prompt(HEADSET, "confirm", secret_kind="passkey", code="123456")
        dialog = self.open(transport)
        dialog._on_row_confirmed(self.row_of(dialog, HEADSET))
        sub = self.open_subdialog()
        self.assertIsNotNone(sub)
        texts = [w.get_text() for w in sub.get_content_area().get_children() if isinstance(w, Gtk.Label)]
        self.assertIn("“WH-1000XM5” mostra o código 123456?", texts)
        sub.response(Gtk.ResponseType.OK)
        self.assertEqual(dialog.device_store[self.row_of(dialog, HEADSET)][3], "Conectado")
        self.assertIsNone(self.open_subdialog())

    def test_digitar_pin_errado_e_certo(self):
        transport = FakeBluetoothTransport(devices=devices())
        transport.set_pairing_prompt(KEYBOARD, "input_secret", secret_kind="pin", expected_secret="0000")
        dialog = self.open(transport)
        dialog._on_row_confirmed(self.row_of(dialog, KEYBOARD))
        sub = self.open_subdialog()
        sub.secret_entry.set_text("9999")
        sub.response(Gtk.ResponseType.OK)
        self.assertEqual(dialog.status_label.get_text(), "O pareamento foi recusado ou o código estava errado.")
        dialog._on_row_confirmed(self.row_of(dialog, KEYBOARD))
        sub = self.open_subdialog()
        sub.secret_entry.set_text("0000")
        sub.response(Gtk.ResponseType.OK)
        self.assertEqual(dialog.device_store[self.row_of(dialog, KEYBOARD)][3], "Conectado")

    def test_codigo_mostrado_fecha_sozinho_ao_concluir(self):
        transport = FakeBluetoothTransport(devices=devices())
        transport.set_pairing_prompt(KEYBOARD, "display_only", secret_kind="pin", code="482910")
        dialog = self.open(transport)
        dialog._on_row_confirmed(self.row_of(dialog, KEYBOARD))
        sub = self.open_subdialog()
        texts = [w.get_text() for w in sub.get_content_area().get_children() if isinstance(w, Gtk.Label)]
        self.assertIn("482910", texts)
        transport.flush_next_pending()                      # a pessoa digitou no teclado físico
        self.assertIsNone(self.open_subdialog())
        self.assertEqual(dialog.device_store[self.row_of(dialog, KEYBOARD)][3], "Conectado")

    def test_cancelar_pedido_de_pareamento_recusa(self):
        transport = FakeBluetoothTransport(devices=devices())
        transport.set_pairing_prompt(HEADSET, "confirm", secret_kind="passkey", code="123456")
        dialog = self.open(transport)
        dialog._on_row_confirmed(self.row_of(dialog, HEADSET))
        self.open_subdialog().response(Gtk.ResponseType.CANCEL)
        self.assertEqual(transport.last_pairing_response[1], False)
        self.assertEqual(dialog.device_store[self.row_of(dialog, HEADSET)][3], "Disponível")

    # --- avisos e fechamento --------------------------------------------------------------------
    def test_sem_servico_e_sem_adaptador(self):
        dialog = self.open(FakeBluetoothTransport(
            start_error=TransportError("org.freedesktop.DBus.Error.ServiceUnknown", "no bluez")))
        self.assertEqual(self.rows(dialog), [("Serviço Bluetooth indisponível", "", "", "")])
        self.assertIn("BlueZ", dialog.status_label.get_text())
        dialog.destroy()
        dialog = self.open(FakeBluetoothTransport(adapter=None))
        self.assertEqual(self.rows(dialog), [("Nenhum adaptador Bluetooth encontrado", "", "", "")])
        dialog.scan_button.confirm()
        self.assertEqual(dialog.status_label.get_text(), "Nenhum adaptador Bluetooth foi encontrado neste computador.")

    def test_fechar_encerra_o_servico(self):
        dialog = self.open(FakeBluetoothTransport(devices=devices()))
        dialog.destroy()
        self.assertTrue(self.transport.closed)

    def test_contorno_de_reconexao_psm17_ativa_desativa_e_reverte_se_recusado(self):
        allow = [True]

        def toggler(enabled):
            if not allow[0]:
                return False, "PERMISSION_DENIED", "dismissed"
            unit = self.folder / "fastpad-bt-ssp.service"
            if enabled:
                unit.write_text("[Unit]\n", encoding="utf-8")
            else:
                unit.unlink(missing_ok=True)
            return True, None, ""

        self.transport = FakeBluetoothTransport(devices=devices())
        self.service = isolated_service(self.transport, self.folder, ssp_toggler=toggler)
        dialog = self.e.build_bluetooth_dialog(self.service)
        self.addCleanup(lambda: dialog.get_window() is not None and dialog.destroy())
        dialog.show_all()
        gui_support.wait_shown(dialog)

        self.assertFalse(dialog.ssp_switch.get_active())
        dialog.ssp_switch.confirm()
        self.assertTrue(gui_support.pump_until(lambda: self.service.snapshot.ssp_workaround_enabled, 2000))
        self.assertTrue(dialog.ssp_switch.get_active())
        self.assertEqual(dialog.status_label.get_text(), "Contorno de reconexão de controles ativado.")

        allow[0] = False
        dialog.ssp_switch.confirm()
        self.assertTrue(
            gui_support.pump_until(
                lambda: not self.service.snapshot.ssp_workaround_busy
                and self.service.snapshot.last_error is not None,
                2000,
            )
        )
        self.assertTrue(dialog.ssp_switch.get_active(), "volta a ligado quando a senha é cancelada")
        self.assertEqual(dialog.status_label.get_text(), "A autenticação foi cancelada ou recusada.")

    def test_chave_ocupada_ate_a_troca_terminar(self):
        transport = FakeBluetoothTransport(devices=devices())
        transport.defer_operations.add("set_powered")
        dialog = self.open(transport)
        dialog.power_check.confirm()
        self.assertTrue(dialog.power_check.get_busy())
        dialog.power_check.confirm()
        gui_support.pump(150)
        self.assertEqual((dialog.power_check.get_active(), dialog.power_check.position), (True, 1.0),
                         "parada no estado real, sem se mover")
        self.assertEqual([c[0] for c in transport.calls].count("set_powered"), 1)
        transport.flush_next_pending(error=TransportError("org.bluez.Error.Failed", "x"))
        self.assertFalse(dialog.power_check.get_busy())
        self.assertTrue(dialog.power_check.get_active(), "a troca falhou: continua como estava")
        dialog.power_check.confirm()
        transport.flush_next_pending()
        self.assertFalse(dialog.power_check.get_busy() or dialog.power_check.get_active(), "terminou: agora muda")

    def test_reconexao_automatica_do_dispositivo_selecionado(self):
        listed = devices()
        listed[0] = replace(listed[0], trusted=True)
        transport = FakeBluetoothTransport(devices=listed)
        dialog = self.open(transport)
        switch, select = dialog.auto_reconnect_switch, lambda address: dialog.table.set_cursor(
            Gtk.TreePath.new_from_indices([self.row_of(dialog, address)]))
        select(PAD)
        self.assertTrue(switch.get_active())
        switch.confirm()
        pad = lambda: next(d for d in self.service.snapshot.devices if d.address == PAD)  # noqa: E731
        self.assertFalse(pad().trusted)
        switch.confirm()
        self.assertTrue(gui_support.pump_until(lambda: switch.position == 1.0, 1000))
        self.assertTrue(pad().trusted)
        select(HEADSET)
        self.assertEqual((switch.get_available(), switch.position), (False, 1.0), "não pareado: só desbota, sem se mover")
        switch.confirm()
        self.assertEqual(switch.position, 1.0, "nem com o clique")
        self.assertIn("WH-1000XM5", dialog.status_label.get_text())
        self.assertEqual([c[0] for c in transport.calls].count("set_trusted"), 2, "só a troca no pareado grava")
        select(PAD)
        switch.confirm()
        self.assertFalse(pad().trusted, "de volta ao pareado, a chave volta a valer")

    def test_modo_direto_abre_so_a_janela_bluetooth_e_fecha_tudo(self):
        transport = FakeBluetoothTransport(devices=devices())
        service = isolated_service(transport, self.folder)
        seen = {}

        def when_shown():
            dialog = editor.active_bluetooth_dialog
            if dialog is None or not dialog.get_mapped():
                return cg.GLib.SOURCE_CONTINUE
            seen.update(
                window_mapped=editor.win.get_mapped(),
                transient=dialog.get_transient_for(),
                rows=self.rows(dialog),
            )
            dialog.response(Gtk.ResponseType.CLOSE)
            return cg.GLib.SOURCE_REMOVE

        with mock.patch.object(devices_section, "BluetoothService", lambda **_kw: service):
            cg.GLib.timeout_add(30, when_shown)
            editor = cg.Editor(open_bluetooth=True)
            destroyed = []
            editor.win.connect("destroy", lambda *_: destroyed.append(True))
            self.assertTrue(gui_support.pump_until(lambda: destroyed, 8000))
        self.assertFalse(seen["window_mapped"], "a janela principal das configurações não aparece atrás")
        self.assertIsNone(seen["transient"])
        self.assertEqual(seen["rows"][0][0], "DualSense")
        self.assertTrue(transport.closed)
