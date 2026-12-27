"""As telas na aba "Tela e som": escolher, aplicar em prova e guardar, com as regras de `ui/common/display_choice.py`."""
from __future__ import annotations

import logging
import time

from i18n import _
from system.displays import guard
from system.displays.service import DisplayService
from system.displays.tv_automation import AWAY, MUTE, published
from system.displays.tv_trial import TvTrial
from ui.common import display_reset
from ui.common.display_choice import DisplayChoice
from ui.common.display_trial import CONFIRM_SECONDS, AlwaysUse, TrialPrompt, countdown_text, outcome_text
from ui.gtk import GLib
from ui.launcher.levels_view import scale_row
from ui.launcher.question import Question

LOG = logging.getLogger("fastpad")


class LauncherTrial(TrialPrompt):
    """A prova, com "Manter?" na janela do Launcher. Ele fechado sem resposta, as telas voltam (`TrialPrompt`)."""

    def __init__(self, launcher):
        super().__init__(launcher.window, launcher.tell_displays, launcher.on_display_trial_end)
        self._launcher = launcher
        self.distrust = False                   # a TV não confirmou: não mantida, fica só a tela embutida

    def open_question(self, answer):
        ends, distrust = time.monotonic() + CONFIRM_SECONDS, self.distrust
        self._launcher.ask_question(Question(_("Keep this configuration?"), lambda: countdown_text(ends, distrust), _("Go back"), _("Keep"), answer))
        self._launcher.bring_back()             # a troca pode ter dado o foco a outra janela

    def close_question(self):
        self._launcher.drop_question()


class ScreensMixin:
    """O serviço começa quando a aba aparece pela primeira vez e só para com o Launcher: uma troca em prova depende dele."""
    display_service = None
    display_choice = None
    display_trial = display_always = None
    tv_trial = None                         # a TV acompanha a troca em prova
    preparing_tv = None                     # enquanto a TV liga, antes da troca: um objeto por pedido
    preparing_mark = None                   # e a trava que segura o serviço, que mexeria nas telas ao ver a TV
    display_status = ""
    resetting_displays = False
    display_profile = ""                    # o nome do perfil do que está em prova

    def start_displays(self):
        if self.display_service is not None:
            self.display_service.refresh()
            return
        self.display_choice = DisplayChoice()
        self.display_service = DisplayService(GLib.idle_add)
        self.display_trial, self.tv_trial = LauncherTrial(self), TvTrial()
        self.display_always = AlwaysUse(self.display_service, self.tell_displays, self._ask_always)
        self.display_service.start(self._take_displays)

    def stop_displays(self):
        if self.display_service is not None:
            self.tv_trial.end(kept=False)       # fechado sem resposta, as telas também voltam
            mark = self._drop_preparation()
            if mark is not None:
                mark.close()
            self.display_service.close()

    @property
    def changing_displays(self):
        """Da troca até a resposta: a aba não muda, porque a pergunta vai tomar o lugar dela."""
        return self.preparing_tv is not None or self.display_trial is not None and self.display_trial.busy

    def _drop_preparation(self):
        """Devolve a trava, que agora é de quem chamou."""
        mark, self.preparing_mark, self.preparing_tv = self.preparing_mark, None, None
        return mark

    def _take_displays(self, state):
        self.display_choice.take(state)
        self._show_displays()
        first, self.displays_read = not self.displays_read, True
        if first:
            self._query_tv()                    # sem esperar a próxima leitura dos níveis
        else:
            self.find_tv()
        self._show_levels()                     # qual tela está acesa decide as barras da luz

    def _show_displays(self):
        if self.levels_view is None:
            return
        choice = self.display_choice
        self.levels_view.show_displays(choice)
        self._show_display_status()
        self._mark_level()

    def _show_display_status(self):
        choice = self.display_choice
        if choice is not None and choice.impossible:
            text = _("These screens do not accept this configuration.")
        else:
            text = self.display_status
        self.levels_view.show_status(text)

    def find_tv_answer(self):
        """O serviço é quem pergunta à TV. Muda, ela só conta como fora de uso se a saída dela já está apagada."""
        choice = self.display_choice
        view = published() if choice is not None and choice.state is not None else None
        monitor = next((each for each in choice.state.monitors if view and each.identity == view.monitor), None) if view else None
        away = monitor is not None and (view.answer == AWAY or view.answer == MUTE and monitor.current_mode is None)
        found = monitor.connector if away else None
        provisional = choice is not None and choice.state is not None and guard.waiting()
        if choice is not None and (found, provisional) != (choice.tv_away, choice.provisional):
            choice.tv_away, choice.provisional = found, provisional
            self._show_displays()

    def tell_displays(self, text):
        self.display_status = text
        if self.levels_view is not None:
            self._show_display_status()

    # --- a pessoa
    def step_display(self, item, step):
        """`step`: -1 ou 1. True se mudou: nas pontas da lista, não."""
        choice = self.display_choice
        if self.changing_displays or choice.state is None:
            return False
        if item == "primary":
            if choice.is_primary:               # sempre há uma principal
                self.tell_displays(_("To change the main monitor, choose the other one and turn this on in it."))
                return False
            choose, target = lambda _index: choice.make_primary(), 0
        else:
            options, index, choose = {
                "modes": (choice.arrangements(), None, lambda place: choice.choose_arrangement(choice.arrangements()[place])),
                "monitor": (choice.active(), None, choice.choose_monitor),
                "size": (choice.sizes, choice.size_index, choice.choose_size),
                "rate": (choice.modes, choice.rate_index, choice.choose_rate),
                "scale": (choice.scales, choice.scale_index, choice.choose_scale),
                **{scale_row(each): (*choice.scales_of(each), lambda place, each=each: choice.choose_scale(place, each))
                   for each in choice.own_scales}}[item]
            if index is None:
                current = choice.arrangement if item == "modes" else choice.editing
                index = options.index(current) if current in options else -1 if step > 0 else len(options)
            target = index + step
            if not 0 <= target < len(options):
                return False
        choose(target)
        self.display_status = ""
        self._show_displays()
        return True

    def click_display(self, item, value):
        """O mouse: uma seta (`value` é -1 ou 1), um dos modos (`value` é ele), Aplicar ou Redefinir."""
        self.level_chosen = item
        self._mark_level()
        if item == "apply":
            self.apply_displays()
        elif item == "reset":
            self.ask_reset_displays()
        elif item == "modes":
            if not self.changing_displays:
                self.display_choice.choose_arrangement(value)
                self.display_status = ""
                self._show_displays()
        else:
            self.step_display(item, value)

    def apply_displays(self):
        choice = self.display_choice
        if not choice.can_apply or self.changing_displays or self.resetting_displays:
            return
        self.display_profile = choice.profile_name()
        if choice.is_in_use:                    # provisórias, e a pessoa quer ficar com elas: nada muda para se perguntar
            LOG.info("The provisional screens were chosen in the Launcher")
            guard.cancel_waiting()
            choice.provisional = False
            self.tell_displays(outcome_text(guard.KEPT, ""))
            self._show_displays()
            self.display_always.after_keep(self.display_profile)
            return
        LOG.info("Applying the screens from the Launcher")
        state, target, service = choice.state, choice.target, self.display_service
        # Do estado de agora: o relido ao fim do preparo não traz as escalas de cada tela.
        turn, safe = object(), service.safe_layout(state)

        def tv_ready(shows):                    # na thread da TV: reler as telas não segura a janela
            GLib.idle_add(self._after_tv, turn, service.latest(state), target, safe, not shows)
        if self.tv_trial.start(state, target, tv_ready):
            self.preparing_tv, self.preparing_mark = turn, guard.hold()
            self.tell_displays(_("Turning on the TV…"))
        else:
            self._try_displays(state, target, safe=safe)

    def _after_tv(self, turn, state, target, safe, distrust):
        if turn is self.preparing_tv:           # senão, o Launcher fechou no meio
            self._try_displays(state, target, safe=safe, distrust=distrust, mark=self._drop_preparation())
        return False

    def _try_displays(self, state, target, **safety):
        self.display_trial.distrust = bool(safety["safe"] and safety.get("distrust"))
        self.display_trial.start(lambda on_event: self.display_service.try_layout(state, target, CONFIRM_SECONDS, on_event, **safety))
        if not self.changing_displays:          # a troca nem começou
            self.tv_trial.end(kept=False)

    def ask_reset_displays(self):
        if self.changing_displays or self.resetting_displays:
            return
        title, detail = display_reset.question_texts()
        self.ask_question(Question(title, lambda: detail, _("Cancel"), _("Reset"), lambda yes: self._reset_displays() if yes else None))

    def _reset_displays(self):
        def done(error):
            self.resetting_displays = False
            self.tell_displays(display_reset.problem_text(error))
        self.resetting_displays = True
        self.tell_displays(_("Changing the screens…"))
        self.display_service.reset(done)

    def on_display_trial_end(self, event):
        self.tv_trial.end(kept=event == guard.KEPT)
        self.display_service.refresh()
        if event == guard.KEPT:
            self.display_always.after_keep(self.display_profile)

    def _ask_always(self, title, detail, no, yes, on_yes):
        self.ask_question(Question(title, lambda: detail, no, yes, lambda accepted: on_yes() if accepted else None))
