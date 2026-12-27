"""Uma troca de telas em prova, na interface: a pergunta "Manter esta configuração?" e o que dizer quando ela termina."""
from __future__ import annotations

import time

from i18n import _
from system.displays import guard, muffin

CONFIRM_SECONDS = 15


def countdown_text(ends, distrust=False) -> str:
    """`ends`: quando a prova acaba, em `time.monotonic()`. `distrust`: sem resposta, fica só a tela embutida (`guard.py`)."""
    if distrust:
        return _("The TV did not answer. Without an answer here, only the built-in screen stays on in {seconds} s.").format(
            seconds=max(0, round(ends - time.monotonic())))
    return _("Without an answer, the screens go back by themselves in {seconds} s.").format(
        seconds=max(0, round(ends - time.monotonic())))


def outcome_text(event, detail):
    if event == guard.KEPT:
        return _("Configuration kept.")
    if event == guard.REVERTED:
        return _("The screens went back to the previous configuration.")
    if event == guard.ABANDONED:
        return _("A monitor was disconnected; Cinnamon rearranged the others.")
    if event == guard.SAFE:
        return _("The configuration was not confirmed: only the built-in screen stays on.")
    if event == guard.STUCK:
        return _("The screens could not go back to the previous configuration. Open the system display settings.")
    kind, _separator, reason = detail.partition(": ")
    if kind == muffin.STALE:
        return _("The monitors changed in the meantime. Check the choice and apply again.")
    refused = _("The system refused this configuration; nothing changed.")
    return f"{refused} ({reason})" if reason else refused


class TrialPrompt:
    """Uma prova por vez na janela `window`. `tell(texto)` mostra o andamento; `on_end(evento)`, como terminou. A
    janela dá o seu jeito de perguntar, em `open_question` e `close_question`."""

    def __init__(self, window, tell, on_end):
        self._tell, self._on_end = tell, on_end
        self._trial = None
        self._closed = False
        window.connect("destroy", self._on_destroy)

    @property
    def busy(self) -> bool:
        return self._trial is not None

    def start(self, begin):
        """`begin(on_event)` começa a troca e devolve o `Trial`."""
        if self.busy:
            return
        self._tell(_("Changing the screens…"))
        try:
            self._trial = begin(self._on_event)
        except OSError as exc:
            self._tell(_("Could not change the screens: {error}").format(error=exc.strerror or exc))

    def _on_event(self, event, detail):
        if self._closed:
            return
        if event == guard.APPLIED:
            trial = self._trial
            self.open_question(lambda keep: self._answer(trial, keep))
            return
        self._trial = None
        self.close_question()
        self._tell(outcome_text(event, detail))
        self._on_end(event)

    def _answer(self, trial, keep):
        if trial is None or trial is not self._trial:        # as telas já voltaram, ou a janela fechou
            return
        if keep:
            trial.keep()
        else:
            trial.revert()

    def open_question(self, answer):
        """Pergunta se é para manter e chama `answer(sim ou não)`."""
        raise NotImplementedError

    def close_question(self):
        """A prova terminou sem resposta."""
        raise NotImplementedError

    def _on_destroy(self, *_args):
        trial, self._trial, self._closed = self._trial, None, True
        if trial is not None:
            trial.revert()


class AlwaysUse:
    """Depois de "Manter": com o autorandr, guarda sozinho num perfil do FastPad; sem ele, pergunta e fica com o Cinnamon.

    `tell(texto)`; `ask(texto, detalhe, não, sim, on_yes)`; `on_saved()` quando os perfis podem ter mudado."""

    def __init__(self, service, tell, ask, on_saved=lambda: None):
        self._service, self._tell, self._ask, self._on_saved = service, tell, ask, on_saved

    def after_keep(self, profile):
        if self._service.has_profiles():
            self._service.keep_in_profile(profile, self._on_kept)
        else:
            self._ask(_("Always use it with these monitors?"),
                      _("Cinnamon keeps it, and asks to confirm once more in a window of its own, which only the mouse "
                        "and the keyboard reach."), _("Only now"), _("Always"),
                      lambda: self._service.remember(self._on_remembered))

    def _on_kept(self, result, error):
        if error:
            self._tell(_("autorandr could not save this configuration: {error}").format(error=error))
            return
        if result is None:                   # o `hdmi-tv-watch` cuida das telas
            return
        self._tell("")                       # guardar é o esperado: não há o que dizer
        self._on_saved()

    def _on_remembered(self, error):
        self._tell(_("Could not save it: {error}").format(error=error) if error else _("Cinnamon will ask to confirm it."))
