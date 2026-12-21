"""0.10.20: a tela Remapear é navegável pelo controle (e teclado) por linhas; o botão Remapear não existe mais."""
import shutil
import subprocess
import types
import unittest

import gui_support

HOME = gui_support.bootstrap()

from ui.common.button_labels import BUTTON_FUNCTIONS  # noqa: E402
from config.schema import DEFAULT_BUTTON_MAPPING  # noqa: E402
from devices.identity import ecodes  # noqa: E402
from ui.config import window as cg  # noqa: E402
from ui.config import devices_section  # noqa: E402
from input import keyboard as km  # noqa: E402
from gi.repository import GLib, Gdk, Gtk  # noqa: E402

cg.find_gamepad = lambda path=None: None
devices_section.scan_connected_gamepads = lambda: []
BASE = {
    "config_version": 11, "any_controller": True, "confirm_before_launch": True,
    "debug_logging": False, "default_application": "App",
    "applications": [{"name": "App", "command": "/bin/true", "arguments": ""}],
    "autolaunch_devices": [], "button_mapping": {}, "button_mappings": {},
}
EV_KEY = ecodes.EV_KEY


class Base(unittest.TestCase):
    def setUp(self):
        gui_support.write_config(HOME, BASE)
        self.e = cg.Editor()
        self.e.win.resize(1100, 800)
        gui_support.wait_shown(self.e.win)
        self.dialog = None

    def tearDown(self):
        if self.dialog is not None:
            self.dialog.destroy()
        self.e.active_remap_dialog = self.e.active_app_dialog = None
        self.e.win.destroy()

    def open(self, page, focus="confirm"):
        self.e.keyboard_mouse_active = page == "keyboard"
        self.dialog = self.e.prepare_remap_dialog(focus)
        gui_support.wait_shown(self.dialog)
        gui_support.pump_until(lambda: self.dialog.get_focus() is not None, 500)
        return self.dialog

    def names(self):
        e = self.e
        mapping = {}
        for key, button in e.remap_switch_buttons.items():
            mapping[button] = f"switch:{key}"
        for key, button in e.remap_capture_buttons.items():
            mapping[button] = f"pad:{key}"
        for key, button in e.keyboard_capture_buttons.items():
            mapping[button] = f"kb:{key}"
        for key, button in self.dialog.remap_extra.items():
            mapping[button] = f"foot:{key}"
        return mapping

    def where(self):
        return self.names().get(self.dialog.get_focus(), str(self.dialog.get_focus()))

    def go(self, *directions):
        trail = []
        for direction in directions:
            self.e.navigate_focus(direction)
            gui_support.pump(60)
            trail.append(self.where())
        return trail


class NoRemapButton(Base):
    def test_botao_remapear_existe_e_abre_o_dialogo_sem_captura_automatica(self):
        # 0.10.20 o removeu; 0.10.21 o devolveu a pedido do usuário
        self.assertTrue(hasattr(self.e, "remap_button"))
        calls = []
        self.e.open_remap_dialog = lambda *a, **kw: calls.append(kw.get("focus_function"))
        self.e.remap_button.clicked()
        self.assertEqual(calls, [None])
        labels = []

        def walk(widget):
            if isinstance(widget, Gtk.Button):
                labels.append(widget.get_label())
            if isinstance(widget, Gtk.Container):
                for child in widget.get_children():
                    walk(child)
        walk(self.e.win)
        self.assertIn("Remapear", labels)

    def test_clicar_num_botao_da_grade_abre_o_remapear_nessa_funcao(self):
        calls = []
        self.e.open_remap_dialog = lambda *a, **kw: calls.append(kw.get("focus_function"))
        for key in ("back", "dpad_left", "select", "launcher_shortcut"):
            self.e.button_action_key_labels[key].clicked()
        self.assertEqual(calls, ["back", "dpad_left", "select", "launcher_shortcut"])

    def test_o_dialogo_abre_com_o_foco_na_linha_da_funcao_clicada(self):
        self.open("gamepad", focus="back")
        self.assertEqual(self.where(), "pad:back")
        self.dialog.destroy()
        self.e.active_remap_dialog = self.e.active_app_dialog = None
        self.open("gamepad", focus="launcher_shortcut")
        self.assertEqual(self.where(), "pad:home")
        self.dialog.destroy()
        self.e.active_remap_dialog = self.e.active_app_dialog = None
        self.open("keyboard", focus="select")
        self.assertEqual(self.where(), "kb:settings")
        self.dialog.destroy()
        self.e.active_remap_dialog = self.e.active_app_dialog = None
        self.open("keyboard", focus="launcher_shortcut")
        self.assertEqual(self.where(), "kb:global")


class RowNavigation(Base):
    def test_descer_passa_por_tudo_do_alternador_ao_rodape(self):
        self.open("gamepad", focus="confirm")
        self.go("up")
        trail = self.go(*["down"] * (len(BUTTON_FUNCTIONS) + 3))
        self.assertEqual(trail[:len(BUTTON_FUNCTIONS)], [f"pad:{key}" for key in self.e.remap_capture_buttons])
        self.assertEqual(trail[len(BUTTON_FUNCTIONS):], ["foot:reset", "foot:cancel", "foot:cancel"])

    def test_setas_andam_pela_lista_sem_dar_a_volta(self):
        self.open("gamepad", focus="confirm")
        trail = self.go("down", "down", "up", "up", "up", "up")
        self.assertEqual(trail[:2], ["pad:back", "pad:close"])
        self.assertEqual(trail[2:4], ["pad:back", "pad:confirm"])
        self.assertTrue(trail[4].startswith("switch:"), "↑ da 1ª função sobe ao alternador")
        self.assertTrue(trail[5].startswith("switch:"), "não dá a volta no topo")

    def test_esquerda_direita_trocam_entre_teclado_e_controle(self):
        self.open("gamepad", focus="confirm")
        self.go("up")
        first = self.where()
        other = self.go("left" if first == "switch:gamepad" else "right")[0]
        self.assertNotEqual(first, other)
        self.assertEqual({first, other}, {"switch:keyboard", "switch:gamepad"})

    def test_ativar_o_alternador_muda_de_pagina_e_as_linhas_acompanham(self):
        self.open("gamepad", focus="confirm")
        self.go("up")
        if self.where() != "switch:keyboard":
            self.go("left")
        self.assertEqual(self.where(), "switch:keyboard")
        self.e.activate_focused()
        gui_support.pump_until(lambda: self.e.remap_stack.get_visible_child_name() == "keyboard", 150)
        self.assertEqual(self.e.remap_stack.get_visible_child_name(), "keyboard")
        trail = self.go(*["down"] * (len(km.KEYBOARD_ACTION_NAMES) + 2))
        self.assertEqual(trail[0], "kb:up")
        self.assertEqual(len([name for name in trail if name.startswith("kb:")]), len(km.KEYBOARD_ACTION_NAMES) + 1)
        self.assertEqual(trail[-1], "foot:reset")

    def test_rodape_segue_a_disposicao(self):
        """Restaurar padrões fica numa linha; Cancelar e Salvar, lado a lado, na de baixo (beta.9)."""
        self.open("gamepad", focus="dpad_right")
        self.assertEqual(self.go("down", "right", "left"), ["foot:reset"] * 3, "nada ao lado de Restaurar")
        self.assertEqual(self.go("down", "right", "right", "left"),
                         ["foot:cancel", "foot:save", "foot:save", "foot:cancel"])
        self.assertEqual(self.go("up", "up"), ["foot:reset", "pad:dpad_right"])

    def test_do_rodape_volta_a_ultima_funcao_com_cima(self):
        self.open("gamepad", focus="dpad_right")
        self.go("down")
        self.assertEqual(self.go("up")[0], "pad:dpad_right")

    def test_lista_longa_acompanha_o_foco_com_rolagem(self):
        self.open("gamepad", focus="confirm")
        scroll = self.e.remap_capture_buttons["confirm"].get_ancestor(Gtk.ScrolledWindow)
        adjustment = scroll.get_vadjustment()
        self.assertEqual(adjustment.get_value(), 0)
        last = self.e.remap_capture_buttons["dpad_right"]
        self.go(*(["down"] * (len(BUTTON_FUNCTIONS) - 1)))
        self.assertEqual(self.where(), "pad:dpad_right")
        gui_support.pump_until(lambda: 0 <= last.translate_coordinates(scroll, 0, 0)[1] and
                               last.translate_coordinates(scroll, 0, 0)[1] + last.get_allocated_height()
                               <= scroll.get_allocated_height() + 1, 300)
        _x, y = last.translate_coordinates(scroll, 0, 0)
        self.assertGreaterEqual(y, 0, "a última função precisa estar visível na lista")
        self.assertLessEqual(y + last.get_allocated_height(), scroll.get_allocated_height() + 1)

    def test_funciona_tambem_na_pagina_do_teclado(self):
        self.open("keyboard", focus="dpad_up")
        trail = self.go("down", "down")
        self.assertEqual(trail, ["kb:down", "kb:left"])

    def test_cima_baixo_escolhem_o_widget_mais_proximo_na_horizontal(self):
        self.open("gamepad", focus="dpad_right")
        self.go("down")                                # Restaurar padrões (esquerda)
        self.assertEqual(self.where(), "foot:reset")
        self.go("up")                                  # a lista só tem uma coluna
        self.assertEqual(self.where(), "pad:dpad_right")


class ControllerEvents(Base):
    """Eventos reais do controle (thread do leitor) -> navegação no diálogo."""

    def press(self, code):
        self.e.handle_controller_event(types.SimpleNamespace(type=EV_KEY, code=code, value=1))
        gui_support.pump(120)

    def test_dpad_navega_e_a_ativa_o_alternador(self):
        self.open("gamepad", focus="confirm")
        self.press(DEFAULT_BUTTON_MAPPING["dpad_down"])
        self.assertEqual(self.where(), "pad:back")
        self.press(DEFAULT_BUTTON_MAPPING["dpad_up"])
        self.press(DEFAULT_BUTTON_MAPPING["dpad_up"])
        self.assertTrue(self.where().startswith("switch:"))
        if self.where() != "switch:keyboard":
            self.press(DEFAULT_BUTTON_MAPPING["dpad_left"])
        self.assertEqual(self.where(), "switch:keyboard")
        self.press(DEFAULT_BUTTON_MAPPING["confirm"])
        self.assertEqual(self.e.remap_stack.get_visible_child_name(), "keyboard")

    def test_a_na_linha_da_funcao_abre_a_captura_e_b_cancela(self):
        opened = []
        self.e._begin_button_capture = lambda key: opened.append(key)   # antes de montar: o botão guarda o método
        self.open("gamepad", focus="confirm")
        self.press(DEFAULT_BUTTON_MAPPING["confirm"])
        self.assertEqual(opened, ["confirm"])

    def test_b_cancela_o_remapear(self):
        self.open("gamepad", focus="confirm")
        responses = []
        self.dialog.connect("response", lambda _d, r: responses.append(r))
        self.press(DEFAULT_BUTTON_MAPPING["back"])
        self.assertEqual(responses, [Gtk.ResponseType.CANCEL])

    def test_salvar_pelo_controle(self):
        self.open("gamepad", focus="dpad_right")
        responses = []
        self.dialog.connect("response", lambda _d, r: responses.append(r))
        for step in ("dpad_down", "dpad_down", "dpad_right"):      # Restaurar padrões, Cancelar, Salvar
            self.press(DEFAULT_BUTTON_MAPPING[step])
        self.assertEqual(self.where(), "foot:save")
        self.press(DEFAULT_BUTTON_MAPPING["confirm"])
        self.assertEqual(responses, [Gtk.ResponseType.OK])

    def test_nao_vaza_navegacao_para_a_janela_principal(self):
        self.open("gamepad", focus="confirm")
        before = self.e.win.get_focus()
        self.press(DEFAULT_BUTTON_MAPPING["dpad_down"])
        self.assertIs(self.e.win.get_focus(), before)


@unittest.skipUnless(shutil.which("xdotool"), "xdotool indisponível")
class FocusIsVisible(Base):
    """Causa provável do "não consigo navegar": nos diálogos o botão focado ficava igual ao não focado."""

    def border_pixel(self, widget):
        window = self.dialog.get_window()
        pixbuf = Gdk.pixbuf_get_from_window(window, 0, 0, window.get_width(), window.get_height())
        x, y = widget.translate_coordinates(self.dialog, 1, widget.get_allocated_height() // 2)
        data, stride, channels = pixbuf.get_pixels(), pixbuf.get_rowstride(), pixbuf.get_n_channels()
        offset = int(y) * stride + int(x) * channels
        return tuple(data[offset:offset + 3])

    def focus_window(self):
        subprocess.run(["xdotool", "search", "--name", "Remapear", "windowfocus"])
        gui_support.pump(500)

    def test_botao_focado_da_lista_tem_borda_azul_clara(self):
        self.open("gamepad", focus="back")
        self.focus_window()
        target = self.e.remap_capture_buttons["back"]
        self.assertTrue(target.has_focus())
        focused = self.border_pixel(target)
        self.e.remap_capture_buttons["close"].grab_focus()
        gui_support.pump(200)
        unfocused = self.border_pixel(target)
        self.assertNotEqual(focused, unfocused)
        r, g, b = focused
        self.assertTrue(b > r + 60 and b > 200, focused)

    def test_rodape_e_alternador_tambem_mostram_o_foco(self):
        self.open("gamepad", focus="back")
        self.focus_window()
        save = self.dialog.remap_extra["save"]
        save.grab_focus()
        gui_support.pump(200)
        focused = self.border_pixel(save)
        self.e.remap_capture_buttons["back"].grab_focus()
        gui_support.pump(200)
        self.assertNotEqual(focused, self.border_pixel(save))
        self.assertGreater(focused[2], focused[0] + 60)
