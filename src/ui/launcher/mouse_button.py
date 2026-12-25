"""Botão do Launcher com um mouse: azul com o modo mouse ligado, cinza desbotado desligado."""
from __future__ import annotations

import logging
import math

import cairo

from i18n import _
from input import mode as input_mode
from launcher.rules import TAB_MODES
from system import mouse_mode
from system.sounds import PLAYER

LOG = logging.getLogger("fastpad")

WIDTH, HEIGHT = 15.0, 22.0          # o corpo do mouse, arredondado em cima e embaixo


def paint_mouse(_area, cr):
    radius, straight = WIDTH / 2, HEIGHT / 2 - WIDTH / 2
    cr.set_line_width(2.0)
    cr.set_line_cap(cairo.LINE_CAP_ROUND)
    cr.arc(0, -straight, radius, math.pi, 0)
    cr.arc(0, straight, radius, 0, math.pi)
    cr.close_path()
    cr.stroke()
    cr.move_to(0, -straight - 2.5)         # a roda
    cr.line_to(0, -straight + 2)
    cr.stroke()


class MouseButtonMixin:
    """O modo é do serviço: aqui só se mostra o estado dele e se pede a troca.

    Enquanto o Launcher está aberto o controle é dele: ligado quer dizer que o modo volta quando a tela fechar."""

    def mouse_mode_available(self):
        """Precisa do serviço, que é quem lê o controle fora daqui, e de um controle."""
        return bool(self.device_path) and mouse_mode.active_device() is not None

    def mouse_mode_on(self):
        return bool(mouse_mode.active_device())

    def show_mouse_mode_state(self, on=None):
        if self.mouse_button is None:
            return
        context = self.mouse_button.get_style_context()
        on = self.mouse_mode_on() if on is None else on
        (context.add_class if on else context.remove_class)("on")
        self.mouse_button.set_sensitive(self.mouse_mode_available())

    def mouse_button_tooltip(self):
        return _("Mouse mode") if self.input_tracker.mode != input_mode.GAMEPAD else None

    def toggle_mouse_mode(self, *_args):
        """Ligar fecha o Launcher, para o controle ficar livre; desligar o deixa aberto."""
        if self.closed or self.mode not in TAB_MODES or self.app_editor_active or not self.mouse_mode_available():
            return
        turning_on = not self.mouse_button.get_style_context().has_class("on")
        LOG.info("Mouse mode button: %s; controller=%s", "on" if turning_on else "off", self.device_path)
        if not mouse_mode.request(self.device_path if turning_on else ""):
            PLAYER.play("error")
            return
        self.show_mouse_mode_state(turning_on)
        if turning_on:
            self.close(to="mouse")          # o som do modo ligado vem do serviço, quando ele liga
        else:
            PLAYER.play("mouse_off")

    def leave_mouse_mode(self):
        """Um aplicativo vai para a frente: se for um jogo, ele precisa do controle."""
        if self.mouse_mode_on():
            mouse_mode.request("")
