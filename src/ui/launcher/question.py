"""Uma pergunta de duas respostas na própria janela do Launcher: uma janela à parte não receberia o controle, que é só dele."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from evdev import ecodes

from input.sounds import navigation_event
from launcher.rules import step_confirmation_selection
from system.sounds import PLAYER
from ui import hints
from ui.common import timers
from ui.components.button import Button
from ui.gtk import GLib, Gtk

TICK_MS = 200


@dataclass
class Question:
    """`detail()` é relido enquanto ela está à vista, para uma contagem. `answer(sim ou não)`; B responde não."""
    title: str
    detail: Callable[[], str]
    no: str
    yes: str
    answer: Callable[[bool], None]
    chosen: int = 0                         # 0: não. Quem não enxerga a tela não confirma sem querer


class QuestionMixin:
    question = None
    question_buttons = ()
    question_detail = question_source = None

    def ask_question(self, question):
        """Toma o lugar do que estiver à vista; com a resposta, volta à aba em que se estava."""
        self.question = question
        self._transition_view(self._build_question)

    def _build_question(self):
        question = self.question
        self.mode = "question"
        self.clear_view()
        self.add_heading(question.title, question.detail())
        self.question_detail = self.body_label
        self.question_detail.set_line_wrap(True)
        self.question_detail.set_max_width_chars(70)
        self.question_detail.set_justify(Gtk.Justification.CENTER)
        choices = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=18)
        choices.set_halign(Gtk.Align.CENTER)
        choices.set_valign(Gtk.Align.CENTER)
        self.question_buttons = tuple(
            Button(label, lambda _button, yes=yes: self.answer_question(yes), style="choice", size=(230, 100), focusable=False)
            for label, yes in ((question.no, False), (question.yes, True)))
        for button, style in zip(self.question_buttons, ("back", "yes")):
            button.get_style_context().add_class(style)
            button.set_relief(Gtk.ReliefStyle.NONE)
            choices.pack_start(button, False, False, 0)
        self.root.pack_start(choices, True, True, 0)
        self.add_hint("question")
        self._mark_question()
        self.question_source = GLib.timeout_add(TICK_MS, self._refresh_question)

    def _refresh_question(self):
        text = self.question.detail()
        if self.question_detail.get_text() != text:         # o GTK redesenharia a janela à toa
            self.question_detail.set_text(text)
        return GLib.SOURCE_CONTINUE

    def forget_question_view(self):
        self.question_source = timers.cancel(self.question_source)
        self.question_buttons, self.question_detail = (), None

    def _mark_question(self):
        for index, button in enumerate(self.question_buttons):
            context = button.get_style_context()
            (context.add_class if index == self.question.chosen else context.remove_class)("selected")

    def step_question(self, direction):
        if self.question is None or direction not in ("left", "right"):
            return
        before = self.question.chosen
        self.question.chosen = step_confirmation_selection(before, 1 if direction == "right" else -1)
        if self.question.chosen != before:
            PLAYER.play(navigation_event(direction))
            self._mark_question()

    def confirm_question(self):
        if self.question is not None and self.question_buttons:
            self.question_buttons[self.question.chosen].confirm()

    def answer_question(self, yes):
        question = self.question
        if self.view_transitioning:          # o clique foi na pergunta que está saindo, e `question` já é a próxima
            return
        if question is not None and not self.closed:
            self.drop_question()
            question.answer(yes)

    def drop_question(self):
        """Já não há o que responder: volta à aba."""
        if self.question is not None:
            self.question = None
            self.question_source = timers.cancel(self.question_source)
            self.render_picker()

    def question_hint_text(self):
        return hints.question_hint(self.input_tracker.mode, self.button_mapping, ecodes, self.keyboard_mapping)
