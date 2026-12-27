"""A TV LG na seção "Monitores" das configurações, no Xvfb: parear, a entrada e o preparo automático. A TV e as telas são de mentira."""
from __future__ import annotations

import unittest
from unittest import mock

import gui_support

HOME = gui_support.bootstrap()

from config_support import sample_config  # noqa: E402
from display_support import FakeDisplayService, FakeTvService, laptop_only, tv  # noqa: E402
from modules.tv_contract import Settings  # noqa: E402
from ui.config import devices_section, displays_section, tv_part  # noqa: E402
from ui.config import window as cg  # noqa: E402
from ui.gtk import GLib, Gtk  # noqa: E402

cg.find_gamepad = lambda path=None: None
LG = tv().identity


class TvPart(unittest.TestCase):
    def open(self, *monitors, **options):
        """As configurações, com estes monitores conectados e uma `FakeTvService(**options)`."""
        devices_section.scan_connected_gamepads = lambda: []
        gui_support.write_config(HOME, sample_config())
        self.screens, self.service = FakeDisplayService(laptop_only(*monitors)), FakeTvService(**options)
        with mock.patch.object(displays_section, "DisplayService", lambda _call_soon: self.screens), \
                mock.patch.object(displays_section, "TvService", lambda _call_soon: self.service):
            self.e = cg.Editor()
        self.addCleanup(lambda: self.e.win.get_window() is None or self.e.win.destroy())
        gui_support.wait_shown(self.e.win)
        self.part = self.e.displays_section.tv
        return self.part

    def status(self):
        return self.e.status.get_text()

    def answer(self, kind, act):
        """O próximo diálogo `kind` abre de verdade, e `act(diálogo)` o responde."""
        seen, run = [], kind.run

        def running(dialog):
            def respond():
                seen.append(dialog)
                act(dialog)
                return GLib.SOURCE_REMOVE
            GLib.timeout_add(100, respond)
            return run(dialog)
        patch = mock.patch.object(kind, "run", running)
        patch.start()
        self.addCleanup(patch.stop)
        return seen

    def typed(self, code, response=Gtk.ResponseType.OK):
        def act(dialog):
            self.assertIs(dialog.get_focus(), dialog.field)
            dialog.field.set_text(code)
            dialog.response(response)
        return self.answer(tv_part.CodeDialog, act)

    def rows(self):
        return [item.get_mapped() for item in (self.part, self.part.input_dropdown, self.part.switch)]

    def test_sem_tv_da_lg_nao_aparece(self):
        self.assertEqual(self.open().get_visible(), False)

    def test_uma_tv_conectada_e_nao_pareada_so_oferece_parear(self):
        part = self.open(tv())
        self.assertEqual((self.rows(), part.name_label.get_text()), ([True, False, False], "Não pareada"))
        self.assertFalse(part.copy_button.get_visible())

    def test_pareia_pelo_codigo_e_reconhece_o_monitor(self):
        part = self.open(tv())
        self.typed("1234 5678")
        part.pair_button.confirm()
        self.assertEqual(self.service.asked, ["10.0.0.2", "12345678"])
        self.assertEqual(self.service.saved, [Settings(False, LG, 1)], "o preparo automático começa desligado")
        self.assertEqual((self.rows(), part.name_label.get_text(), self.status()), ([True] * 3, "LG TV SSCR2", ""))

    def test_os_textos_e_o_codigo_sao_os_da_marca(self):
        part, seen = self.open(tv(), brand="Acme", copy_from="acmectl", can_copy=True, code="4321", hosts=()), []
        self.assertEqual((part.brand_label.get_text(), part.copy_button.get_label()), ("TV Acme", "Copiar do acmectl"))
        self.assertIn("acmectl", part.copy_button.get_tooltip_text())
        part.pair_button.confirm()
        self.assertIn("Nenhuma TV Acme", self.status())

        def act(dialog):
            seen.append(dialog.get_title())
            for text in ("432", "4321", "43210"):
                dialog.field.set_text(text)
                seen.append(dialog.buttons[1].get_sensitive())
            dialog.response(Gtk.ResponseType.CANCEL)
        self.answer(tv_part.CodeDialog, act)
        self.service.hosts = ["10.0.0.9"]
        part.pair_button.confirm()
        self.assertEqual(seen, ["Parear a TV Acme", False, True, False])

    def test_o_codigo_so_vai_completo(self):
        part, seen = self.open(tv()), []

        def act(dialog):
            for text in ("", "1234567", "1234567a", "12345678"):
                dialog.field.set_text(text)
                seen.append(dialog.buttons[1].get_sensitive())
            dialog.response(Gtk.ResponseType.CANCEL)
        self.answer(tv_part.CodeDialog, act)
        part.pair_button.confirm()
        self.assertEqual(seen, [False, False, False, True])

    def test_codigo_errado_avisa_e_deixa_tentar_de_novo(self):
        part = self.open(tv())
        self.typed("00000000")
        part.pair_button.confirm()
        self.assertIn("não aceitou", self.status())
        part.pair_button.confirm()
        self.assertEqual(len(self.service.asked), 4)

    def test_desistir_do_codigo_cancela_na_tv(self):
        part = self.open(tv())
        self.typed("12345678", Gtk.ResponseType.CANCEL)
        part.pair_button.confirm()
        self.assertEqual((self.service.asked, self.service.canceled, self.status()), (["10.0.0.2"], 1, ""))

    def test_tv_que_nao_mostra_codigo_e_aceita_nela(self):
        part = self.open(tv(), code="")
        part.pair_button.confirm()
        self.assertEqual((self.service.asked, part.name_label.get_text()), (["10.0.0.2", ""], "LG TV SSCR2"))

    def test_nenhuma_tv_na_rede_diz_o_que_fazer(self):
        part = self.open(tv(), hosts=())
        part.pair_button.confirm()
        self.assertIn("mesma rede", self.status())

    def test_tv_ou_rede_que_nao_responde_tem_texto_proprio(self):
        part = self.open(tv())
        self.service.error = "failed"
        part.pair_button.confirm()
        self.assertIn("não respondeu", self.status())
        self.service.hosts = []
        part.pair_button.confirm()
        self.assertIn("rede do computador", self.status())

    def test_varias_tvs_pergunta_qual(self):
        part = self.open(tv(), hosts=("10.0.0.2", "10.0.0.3"), code="")
        asked = self.answer(tv_part.MessageDialog, lambda dialog: dialog.response(2))
        part.pair_button.confirm()
        self.assertEqual((len(asked), self.service.asked[0]), (1, "10.0.0.3"))

    def test_copia_a_autorizacao_do_lgtv(self):
        part = self.open(tv(), can_copy=True)
        part.copy_button.grab_focus()
        part.copy_button.confirm()
        self.assertEqual((self.rows(), part.copy_button.get_visible()), ([True] * 3, False))
        self.assertIs(self.e.win.get_focus(), part.pair_button, "o botão que tinha o foco sumiu")

    def test_entrada_e_preparo_automatico_sao_gravados_na_hora(self):
        part = self.open(tv(), paired=True)
        part.input_dropdown.choose(2)
        part.switch.confirm()
        self.assertEqual(self.service.saved, [Settings(False, "", 3), Settings(True, LG, 3)])
        part.switch.confirm()
        self.assertFalse(self.service.saved[-1].automatic)

    def test_sem_a_tv_conectada_vale_o_monitor_que_ja_se_conhecia(self):
        part = self.open(paired=True, settings=Settings(False, LG, 1))
        part.switch.confirm()
        self.assertEqual(self.service.saved, [Settings(True, LG, 1)])

    def test_sem_saber_qual_e_o_monitor_nao_liga_e_diz_por_que(self):
        part = self.open(paired=True)
        part.switch.confirm()
        self.assertEqual((self.service.saved, part.switch.get_active()), ([], False))
        self.assertIn("HDMI", self.status())

    def test_o_que_nao_foi_gravado_volta_e_diz_por_que(self):
        part = self.open(tv(), paired=True)
        self.service.error = "disco cheio"
        part.switch.confirm()
        self.assertIn("disco cheio", self.status())
        self.assertFalse(part.switch.get_active())

    def test_desconectar_a_tv_com_o_foco_nela_nao_perde_o_controle(self):
        self.open(tv()).pair_button.grab_focus()
        self.screens.state = laptop_only()
        self.screens.refresh()
        self.assertFalse(self.part.get_visible())
        self.assertTrue(self.e.win.get_focus().get_mapped())

    def test_fechar_as_configuracoes_encerra_o_pareamento(self):
        self.open(tv())
        self.e.win.destroy()
        self.assertTrue(self.service.closed)


if __name__ == "__main__":
    unittest.main()
