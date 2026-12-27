"""Redefinir as telas: os textos da pergunta e do que deu errado, os mesmos nas configurações e no Launcher."""
from __future__ import annotations

from i18n import _
from system.displays.rules import NO_BUILT_IN
from system.displays.service import LID_CLOSED, TRIAL_RUNNING


def question_texts() -> tuple[str, str]:
    """O título e o detalhe."""
    return _("Reset the screens?"), _("Only the built-in screen stays on, with its original settings. "
                                      "What FastPad remembers of the screens is forgotten.")


def problem_text(error: str) -> str:
    """`error`: o que `DisplayService.reset` disse; "" se deu certo."""
    if error == LID_CLOSED:
        return _("Open the lid of the computer to reset the screens.")
    if error == TRIAL_RUNNING:
        return _("Answer the question about the screens first, in the other FastPad window.")
    if error == NO_BUILT_IN:
        return _("This computer has no built-in screen.")
    return _("Could not reset the screens: {error}").format(error=error) if error else ""
