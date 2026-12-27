"""Menu de energia do Launcher: suspender age direto; reiniciar, desligar e encerrar a sessão perguntam antes."""
from __future__ import annotations

import logging
import math
import threading
import time

import cairo
from evdev import ecodes

from i18n import _
from input import mode as input_mode
from launcher.rules import TAB_MODES
from system import power
from ui.components.button import Button
from ui.components.component import clicked_by_mouse
from ui import hints
from ui.gtk import GLib, Gtk, Pango

LOG = logging.getLogger("fastpad")

SPACING = 12
CHOICE_HEIGHT = 124
# O SIM aparece onde estava "Reiniciar": o segundo clique de um clique duplo cairia nele.
DOUBLE_CLICK_SECONDS = 0.5


def paint_power(_area, cr):
    cr.set_line_width(2.4)
    cr.set_line_cap(cairo.LINE_CAP_ROUND)
    cr.arc(0, 1, 8.5, -math.pi / 2 + 0.65, 1.5 * math.pi - 0.65)
    cr.stroke()
    cr.move_to(0, -10)
    cr.line_to(0, -1)
    cr.stroke()


def power_choices():
    """(ação, nome, pergunta), na ordem da tela."""
    return (
        (power.SUSPEND, _("Suspend"), None),
        (power.REBOOT, _("Restart"), _("Restart the computer?")),
        (power.POWER_OFF, _("Shut down"), _("Shut down the computer?")),
        (power.LOG_OUT, _("Log out"), _("Log out of the session?")),
    )


class PowerMenuMixin:
    power_buttons = ()
    power_choice = 0                # a ação escolhida; ao voltar da pergunta, é ela que fica selecionada
    power_in_flight = False
    power_asked_at = 0.0            # quando a pergunta apareceu

    def power_button_tooltip(self):
        return _("Power") if self.input_tracker.mode != input_mode.GAMEPAD else None

    def open_power_menu(self, *_args):
        if self.closed or self.mode not in TAB_MODES or self.app_editor_active or self.view_transitioning:
            return
        if self.changing_displays:      # "Manter?" vai aparecer, e tomaria o lugar do menu
            return
        LOG.info("Power menu opened")
        self.cancel_app_request()       # o que ainda se procurava não abre por cima do menu
        self.screen.hidden()            # a aba para de medir e de reler as janelas; quem a refaz é `render_picker`
        self.power_choice = 0
        self._transition_view(self._build_power_menu)

    def _build_power_menu(self):
        self.mode = "power"
        self.selection = self.power_choice
        self.clear_view()
        self.add_heading(_("Power"), _("What do you want to do?"))
        choices = power_choices()
        # Na tela menor (640 px) os quatro ainda cabem.
        room = self.window_size[0] - 2 * self.root.get_border_width() - (len(choices) - 1) * SPACING
        width = min(190, room // len(choices))
        self.power_buttons = [
            self._power_button(name, lambda _button, i=index: self.choose_power(i), width)
            for index, (_action, name, _question) in enumerate(choices)]
        self._show_power_buttons()

    def _build_power_question(self):
        self.mode = "power-confirm"
        self.selection = 1          # NÃO: um aperto repetido não desliga o computador
        self.clear_view()
        self.add_heading(power_choices()[self.power_choice][2], _("Unsaved work in open programs may be lost."))
        self.power_buttons = [self._power_button(_("YES"), self.run_power_choice, 230, "yes"),
                              self._power_button(_("NO"), self.back_to_power_menu, 230, "no")]
        self._show_power_buttons()
        self.power_asked_at = time.monotonic()

    def power_hint_text(self):
        if self.power_in_flight:
            return _("Waiting for the system…")
        return hints.power_hint(self.input_tracker.mode, self.button_mapping, ecodes, self.keyboard_mapping)

    def _power_button(self, name, on_click, width, style=None):
        button = Button(on_click=on_click, style="choice", size=(width, CHOICE_HEIGHT), focusable=False)
        button.set_relief(Gtk.ReliefStyle.NONE)
        context = button.get_style_context()
        context.add_class(style or "power")
        label = Gtk.Label(label=name)
        label.set_line_wrap(True)
        label.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
        if width < 190:             # "Encerrar sessão" em duas linhas
            label.set_max_width_chars(8)
        label.set_justify(Gtk.Justification.CENTER)
        label.get_style_context().add_class("choice-title" if style else "power-title")
        button.add(label)
        return button

    def _show_power_buttons(self):
        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=SPACING)
        row.set_halign(Gtk.Align.CENTER)
        row.set_valign(Gtk.Align.CENTER)
        for button in self.power_buttons:
            row.pack_start(button, False, False, 0)
        self.root.pack_start(row, True, True, 0)
        self.add_hint("power")
        self.update_power_selection()

    def update_power_selection(self):
        for index, button in enumerate(self.power_buttons):
            context = button.get_style_context()
            selected = index == self.selection
            (context.add_class if selected else context.remove_class)("selected")
            (context.remove_class if selected else context.add_class)("unselected")

    def choose_power(self, index):
        if self.closed or self.mode != "power" or self.view_transitioning or self.power_in_flight:
            return
        self.power_choice = index
        if power_choices()[index][2]:
            self._transition_view(self._build_power_question)
        else:
            self.run_power_choice()

    def activate_power_selection(self):
        if self.mode == "power" and not self.view_transitioning:
            self.power_buttons[self.selection].confirm()

    def answer_power_question(self):
        """A ou START: aperta o SIM ou o NÃO, com o som deles."""
        if self.mode == "power-confirm" and not self.view_transitioning:
            self.power_buttons[self.selection].confirm()

    def back_to_power_menu(self, *_args):
        if not self.closed and not self.power_in_flight:
            self._transition_view(self._build_power_menu)

    def run_power_choice(self, button=None):
        # A tela que está saindo ainda recebe cliques: neles, a pergunta já foi respondida.
        if self.closed or self.power_in_flight or self.view_transitioning:
            return
        if (self.mode == "power-confirm" and time.monotonic() - self.power_asked_at < DOUBLE_CLICK_SECONDS
                and button is not None and clicked_by_mouse(button)):
            LOG.info("Click ignored: the question had just appeared")
            return
        self.power_in_flight = True             # até a resposta, a tela espera: voltar não cancelaria o pedido
        self.hint_label.set_text(self.power_hint_text())
        # O polkit pode pedir a senha, e a janela dele precisa do teclado. Na recusa, `warn` o recaptura.
        self.window.set_keep_above(False)
        self._release_keyboard()
        action = power_choices()[self.power_choice][0]

        def run():
            error = None
            try:
                power.perform(action)
            except RuntimeError as exc:
                error = str(exc)
            GLib.idle_add(self.power_answered, action, error)
        threading.Thread(target=run, name="power-action", daemon=True).start()

    def power_answered(self, action, error):
        self.power_in_flight = False
        if error is not None:
            LOG.warning("Power action %s refused: %s", action, error)
        if self.closed:
            return GLib.SOURCE_REMOVE
        self.hint_label.set_text(self.power_hint_text())
        if error is None:
            self.close()            # ao acordar, o Launcher não fica por cima do que estava aberto
        else:
            self.warn(_("The system refused the request: {error}").format(error=error))
        return GLib.SOURCE_REMOVE
