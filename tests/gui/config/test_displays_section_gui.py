"""Seção "Monitores" das configurações, no Xvfb: automação e escala por tela. As telas e o autorandr são de mentira, e nada
real é executado."""
from __future__ import annotations

import unittest
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import gui_support

HOME = gui_support.bootstrap()

from config.store import STORE  # noqa: E402
from config_support import sample_config  # noqa: E402
from display_support import FakeDisplayService, laptop_only, tv  # noqa: E402
from system.displays.automation_rules import (  # noqa: E402
    CONNECTED, DISCONNECTED, PROFILE, Rule, rules_from_json, rules_to_json,
)
from system.displays.autorandr import Profile  # noqa: E402
from system.displays.rules import NO_BUILT_IN  # noqa: E402
from system.displays.service import LID_CLOSED  # noqa: E402
from ui.common import screen_follow  # noqa: E402
from ui.config import devices_section, displays_section  # noqa: E402
from ui.config import window as cg  # noqa: E402

cg.find_gamepad = lambda path=None: None
PROFILES = [Profile("notebook", True, True), Profile("tvpai", False, False)]
TV_ON = Rule(CONNECTED, monitor=tv().identity, monitor_name="LG TV", load="tvpai", script="/x/tv.sh")
AWAY = Rule(CONNECTED, monitor="DEL|X|1", monitor_name="Dell", script="sumiu.sh")
OLD_FOLDER = f"{HOME}/.config/fastpad/scripts"


class SectionCase(unittest.TestCase):
    """As configurações abertas com um serviço de mentira."""

    def open_page(self, rules=(), profiles=PROFILES, monitors=None, **extra):
        devices_section.scan_connected_gamepads = lambda: []
        gui_support.write_config(HOME, {**sample_config(), "display_rules": rules_to_json(rules)})
        self.service = FakeDisplayService(monitors or laptop_only(tv()), profiles=profiles)
        self.service.scripts = ("/x/som.sh", "/x/tv.sh")
        for key, value in extra.items():
            setattr(self.service, key, value)
        with mock.patch.object(displays_section, "DisplayService", lambda _call_soon: self.service):
            self.e = cg.Editor()
        self.addCleanup(self.close)
        gui_support.wait_shown(self.e.win)
        return self.e.displays_section

    def close(self):
        if self.e.win.get_window() is not None:
            self.e.win.destroy()

    @staticmethod
    def pick(dropdown, text):
        dropdown.choose(dropdown.items.index(text))

    def status(self):
        return self.e.status.get_text()


class Automation(SectionCase):
    def open(self, *args, **options):
        return self.open_page(*args, **options).automation

    @staticmethod
    def saved():
        return rules_from_json(STORE.load()["display_rules"])

    @staticmethod
    def shown(section):
        return [section.event_dropdown.value_label.get_text(), section.script_field.get_text()]

    @staticmethod
    def paste(section, text):
        """Cola no campo e sai dele."""
        section.script_field.grab_focus()
        section.script_field.set_text(text)
        section.event_dropdown.grab_focus()

    def test_script_quando_a_tv_conecta(self):
        section = self.open()
        self.assertEqual(self.shown(section), ["LG TV conectado", ""])
        self.paste(section, "/x/tv.sh")
        self.assertEqual(self.saved(), (Rule(CONNECTED, TV_ON.monitor, "LG TV", script="/x/tv.sh"),))
        self.assertEqual(self.status(), "", "o que deu certo não precisa de aviso")
        self.assertEqual(self.shown(section), ["● LG TV conectado", "/x/tv.sh"])
        self.assertFalse(section.load_row.get_visible())

    def test_os_acontecimentos_sao_os_monitores_de_fora_e_os_perfis(self):
        section = self.open()
        self.assertEqual(section.event_dropdown.items, [
            "LG TV conectado", "LG TV desconectado", "Perfil “notebook” ativado", "Perfil “tvpai” ativado"])

    def test_abre_no_que_ja_tem_regra_e_cada_um_mostra_o_seu(self):
        off = Rule(DISCONNECTED, monitor=TV_ON.monitor, monitor_name="LG TV", script="/x/som.sh")
        section = self.open((TV_ON, off))
        self.assertEqual(self.shown(section), ["● LG TV conectado", "/x/tv.sh"])
        self.pick(section.event_dropdown, "● LG TV desconectado")
        self.assertEqual(self.shown(section)[1:], ["/x/som.sh"])
        self.assertEqual(self.saved(), (TV_ON, off), "olhar não muda nada")

    def test_duas_regras_do_mesmo_acontecimento_nao_se_misturam(self):
        second = Rule(CONNECTED, monitor=TV_ON.monitor, monitor_name="LG TV", script="/x/som.sh")
        section = self.open((TV_ON, second))
        section.event_dropdown.choose(1)
        section.script_field.grab_focus()
        section.script_field.set_text("/x/ou")
        self.service.show(self.service.state.layout)
        self.service.refresh()
        section.refresh(self.service.state)
        self.assertEqual((section.event_dropdown.get_active(), section.script_field.get_text()), (1, "/x/ou"))
        self.service.scripts += ("/x/outro.sh",)
        self.paste(section, "/x/outro.sh")
        self.assertEqual([each.script for each in self.saved()], ["/x/tv.sh", "/x/outro.sh"])
        self.assertEqual(section.event_dropdown.get_active(), 1)

    def test_tirar_o_script_retira_a_regra(self):
        section = self.open((Rule(CONNECTED, TV_ON.monitor, "LG TV", script="/x/tv.sh"),))
        self.paste(section, "")
        self.assertEqual(self.saved(), ())
        self.assertEqual((self.status(), self.shown(section)[0]), ("", "LG TV conectado"))

    def test_regra_antiga_com_perfil_continua_e_da_para_tira_lo(self):
        section = self.open((TV_ON,))
        self.assertTrue(section.load_row.get_visible())
        self.assertIn("“tvpai”", section.load_label.get_text())
        self.paste(section, "/x/som.sh")
        self.assertEqual(self.saved(), (replace(TV_ON, script="/x/som.sh"),), "trocar o script não tira o perfil")
        section.unload_button.grab_focus()
        section.unload_button.confirm()
        self.assertEqual(self.saved(), (replace(TV_ON, script="/x/som.sh", load=""),))
        self.assertFalse(section.load_row.get_visible())
        self.assertIs(self.e.win.get_focus(), section.browse_button)

    def test_perfil_ativado_so_executa_script(self):
        section = self.open()
        self.pick(section.event_dropdown, "Perfil “tvpai” ativado")
        self.paste(section, "/x/som.sh")
        self.assertEqual(self.saved(), (Rule(PROFILE, profile="tvpai", script="/x/som.sh"),))

    def test_so_o_notebook_sem_perfis_pede_um_monitor(self):
        section = self.open(profiles=None, monitors=laptop_only())
        self.assertEqual(section.event_dropdown.items, [])
        for item in (section.event_dropdown, section.script_field, section.browse_button):
            self.assertFalse(item.get_sensitive())
        self.service.state = laptop_only(tv())
        self.service.refresh()
        self.assertEqual(self.shown(section)[0], "LG TV conectado", "conectar com a página aberta já o oferece")

    def test_sem_o_autorandr_o_script_vale(self):
        section = self.open(profiles=None)
        self.assertEqual(section.event_dropdown.items, ["LG TV conectado", "LG TV desconectado"])
        self.paste(section, "/x/tv.sh")
        self.assertEqual(len(self.saved()), 1)

    def test_monitor_desconectado_e_script_apagado_continuam_na_regra(self):
        section = self.open((AWAY,), monitors=laptop_only())
        self.assertEqual(self.shown(section)[:2], ["● Dell conectado", f"{OLD_FOLDER}/sumiu.sh"])

    def test_aviso_de_que_falta_o_servico(self):
        self.assertFalse(self.open().notice.get_visible())
        self.e.win.destroy()
        self.assertTrue(self.open(running=False).notice.get_visible())

    def test_a_pasta_ao_lado_escolhe_o_arquivo_e_abre_onde_o_atual_esta(self):
        section, folders = self.open(), []
        answers = [Path("/x/tv.sh"), None]
        section._host = section._host._replace(pick_script=lambda folder: folders.append(folder) or answers.pop(0))
        section.browse_button.confirm()
        self.assertEqual((self.saved()[0].script, self.shown(section)[1]), ("/x/tv.sh", "/x/tv.sh"))
        self.paste(section, f"{HOME}/.config/sumiu.sh")
        section.browse_button.confirm()
        self.assertEqual(folders, [Path.home(), Path(f"{HOME}/.config")])
        self.assertEqual(self.saved()[0].script, "/x/tv.sh", "desistir não muda nada")

    def test_caminho_que_nao_existe_avisa_e_a_regra_fica_como_estava(self):
        section = self.open((TV_ON,))
        self.paste(section, "/x/outro.sh")
        self.assertIn("/x/outro.sh", self.status())
        self.assertEqual((self.saved(), self.shown(section)[1]), ((TV_ON,), "/x/outro.sh"), "fica no campo, para corrigir")
        self.paste(section, "/x/som.sh")
        self.assertEqual((self.status(), self.saved()[0].script), ("", "/x/som.sh"), "o aviso sai com o problema")

    def test_arquivo_sem_permissao_e_gravado_com_o_aviso(self):
        section = self.open(blocked=("/x/novo.sh",))
        self.paste(section, "/x/novo.sh")
        self.assertEqual(self.saved()[0].script, "/x/novo.sh")
        self.assertIn("permissão", self.status())

    def test_regra_antiga_so_com_o_nome_mostra_a_pasta_e_nao_e_reescrita(self):
        old = Rule(CONNECTED, monitor=TV_ON.monitor, monitor_name="LG TV", script="tv.sh")
        section = self.open((old,))
        self.assertEqual(self.shown(section)[1], f"{OLD_FOLDER}/tv.sh")
        self.paste(section, self.shown(section)[1])
        self.e.win.destroy()
        self.assertEqual(self.saved(), (old,))

    def test_colar_e_fechar_a_janela_grava(self):
        section = self.open()
        section.script_field.grab_focus()
        section.script_field.set_text("/x/tv.sh")
        self.e.win.destroy()
        self.assertEqual(self.saved()[0].script, "/x/tv.sh")

    def test_colar_e_ficar_no_campo_grava(self):
        """Clicar num lugar vazio da janela não tira o foco do campo: gravar não pode depender disso."""
        section = self.open()
        section.script_field.grab_focus()
        section.script_field.set_text("/x/tv.sh")
        self.assertTrue(gui_support.pump_until(lambda: self.shown(section)[0].startswith("●")), self.shown(section))
        self.assertEqual(self.saved()[0].script, "/x/tv.sh")
        self.assertIs(self.e.win.get_focus(), section.script_field)

    def test_escrever_pela_metade_ou_apagar_espera_a_pessoa_sair_do_campo(self):
        section = self.open((TV_ON,))
        section.script_field.grab_focus()
        for text in ("/x/pela meta", ""):
            section.script_field.set_text(text)
            gui_support.pump(1200)
            self.assertEqual((self.saved(), self.status(), self.shown(section)[1]), ((TV_ON,), "", text))
        section.event_dropdown.grab_focus()
        self.assertEqual(self.saved(), (replace(TV_ON, script=""),))

    def test_confirmar_grava_o_colado_e_sem_novidade_abre_o_teclado(self):
        section, opened = self.open(), []
        section._host = section._host._replace(edit_text=lambda field: opened.append(field) or field.set_text("/x/som.sh"))
        section.script_field.set_text("/x/tv.sh")
        section.script_field.confirm()
        self.assertEqual((self.saved()[0].script, opened), ("/x/tv.sh", []))
        section.script_field.confirm()
        self.assertEqual((self.saved()[0].script, len(opened)), ("/x/som.sh", 1))
        section.script_field.set_text("/x/errado")
        section.script_field.confirm()
        section.script_field.confirm()
        self.assertEqual(len(opened), 2, "o que não serviu se corrige no teclado")

    def test_uma_tela_que_muda_nao_apaga_o_que_esta_sendo_escrito(self):
        section = self.open()
        section.script_field.grab_focus()
        section.script_field.set_text("/x/pela meta")
        before = len(section.event_dropdown.items)
        self.service.state = laptop_only(tv(), replace(tv(connector="HDMI-1-1"), product="Outra", name="Outra"))
        self.service.refresh()
        self.assertGreater(len(section.event_dropdown.items), before)
        self.assertEqual(self.shown(section)[1], "/x/pela meta")

    def test_erro_ao_gravar_aparece_e_a_escolha_volta(self):
        section = self.open()
        section._host = section._host._replace(save=lambda _rules: "disco cheio")
        self.paste(section, "/x/tv.sh")
        self.assertIn("disco cheio", self.status())
        self.assertEqual(self.shown(section)[1], "")

    def test_salvar_as_configuracoes_depois_nao_apaga_as_regras(self):
        self.paste(self.open(), "/x/tv.sh")
        self.e._save({**self.e.data, "debug_logging": not self.e.data["debug_logging"]})
        self.assertEqual(len(self.saved()), 1)


class OwnScale(SectionCase):
    def test_liga_e_desliga_a_opcao_do_sistema(self):
        section = self.open_page()
        self.assertFalse(section.scale_switch.get_active())
        section.scale_switch.confirm()
        self.assertEqual((self.service.own_scale, self.status()), (True, ""))
        section.scale_switch.confirm()
        self.assertFalse(self.service.own_scale)

    def test_o_aviso_fica_no_i_e_aparece_com_o_foco_do_controle(self):
        section = self.open_page()
        self.assertFalse(section.scale_info.popover.get_visible())
        section.scale_switch.grab_focus()
        self.e.dispatch_navigation("move", "right")
        self.assertIs(self.e.win.get_focus(), section.scale_info)
        self.assertTrue(section.scale_info.popover.get_visible())
        self.assertIn("mais lentos", section.scale_info.popover.get_child().get_text())
        self.e.dispatch_navigation("move", "left")
        self.assertIs(self.e.win.get_focus(), section.scale_switch)
        self.assertTrue(gui_support.pump_until(lambda: not section.scale_info.popover.get_visible(), 2000))

    def test_segue_quem_a_mudou_por_fora(self):
        section = self.open_page()
        self.service.own_scale = True
        self.service.state = replace(self.service.state, layout_mode=3, same_scale=False)     # o que o Muffin passa a dizer
        self.service.refresh()
        self.assertTrue(section.scale_switch.get_active())

    def test_sem_a_opcao_no_sistema_nao_aparece(self):
        self.assertFalse(self.open_page(own_scale=None).scale_row.get_visible())

    def test_o_que_nao_foi_gravado_volta_e_diz_por_que(self):
        section = self.open_page()
        self.service.error = "o valor não ficou"
        section.scale_switch.confirm()
        self.assertIn("o valor não ficou", self.status())
        self.assertFalse(section.scale_switch.get_active())
        self.assertFalse(section.scale_switch.get_busy())


class Reset(SectionCase):
    def press(self, answer):
        asked = []

        def ask(dialog):
            asked.append(dialog)
            return answer
        with mock.patch.object(displays_section.MessageDialog, "ask", ask):
            self.e.displays_section.reset_button.clicked()
        self.assertEqual(len(asked), 1)
        return self.service.resets

    def test_so_redefine_depois_de_confirmar(self):
        self.open_page()
        self.assertEqual(self.press(displays_section.Gtk.ResponseType.CANCEL), 0)
        self.assertEqual(self.press(displays_section.Gtk.ResponseType.OK), 1)
        self.assertTrue(self.e.displays_section.reset_button.get_sensitive())

    def test_o_motivo_de_nao_ter_dado_aparece(self):
        self.open_page()
        for error in ("quebrado", LID_CLOSED, NO_BUILT_IN):
            self.service.error = error
            self.press(displays_section.Gtk.ResponseType.OK)
            self.assertTrue(self.status())
            self.assertEqual(error in self.status(), error == "quebrado")


class Page(SectionCase):
    def test_o_autorandr_quebrado_aparece(self):
        self.open_page(error="quebrado")
        self.assertIn("quebrado", self.status())

    def test_fora_do_cinnamon_so_a_explicacao(self):
        section = self.open_page()
        section.automation.event_dropdown.grab_focus()
        self.service.state = None
        self.service.refresh()
        self.assertFalse(section.rows.get_visible())
        self.assertTrue(section.note.get_mapped())
        self.assertIn("Cinnamon", section.note.get_text())
        self.assertTrue(self.e.win.get_focus().get_mapped(), "o controle não pode ficar num item escondido")

    def test_no_cinnamon_sem_explicacao_e_com_os_controles_na_mesma_coluna(self):
        section = self.open_page()
        self.assertFalse(section.note.get_visible())
        items = (section.automation.event_dropdown, section.automation.script_field, section.scale_switch)
        self.assertEqual(len({item.translate_coordinates(section, 0, 0)[0] for item in items}), 1)

    def test_o_aviso_de_outra_secao_fica(self):
        section = self.open_page()
        self.e.status.set_text("Outro aviso")
        section.scale_switch.confirm()
        self.assertEqual(self.status(), "Outro aviso")

    def fits(self, area):
        window = self.e.win
        (x, y), (width, height) = window.get_position(), window.get_size()
        height += window.get_titlebar().get_allocated_height()
        return (abs(x + width / 2 - area.x - area.width / 2) <= 2 and y >= area.y and y + height <= area.y + area.height
                and width <= area.width)

    def test_as_configuracoes_acompanham_a_troca_de_telas(self):
        self.open_page()
        window, area = self.e.win, screen_follow.work_area()
        small = SimpleNamespace(x=area.x, y=area.y, width=1120, height=600)        # mais estreita, a página já não cabe
        before = window.get_size()
        for now in (small, area):
            with self.subTest(width=now.width), mock.patch.object(screen_follow, "work_area", lambda now=now: now):
                window.move(0, 0)
                gui_support.pump(50)
                window.get_screen().emit("monitors-changed")
                self.assertTrue(gui_support.pump_until(lambda: self.fits(now) and window.get_size() == self.e._size_for(now), 4000),
                                (window.get_position(), window.get_size(), self.e._size_for(now)))
        self.assertEqual(window.get_size(), before, "de volta à tela de antes, o tamanho de antes")


if __name__ == "__main__":
    unittest.main()
