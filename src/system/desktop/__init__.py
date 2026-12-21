"""Integração com o desktop em uso. Cada desktop tem `name` e `shortcuts()`; sem integração, vale a nula."""
from __future__ import annotations

import os

from system.desktop.cinnamon import CinnamonDesktop


class UnknownDesktop:
    """Desktop sem integração: nenhum atalho conhecido."""

    name = "unknown"

    def shortcuts(self):
        return {}


def detect(environ=None):
    """Integração do desktop da sessão. Sem nenhuma variável que o identifique, supõe o Cinnamon (o alvo)."""
    environ = os.environ if environ is None else environ
    for variable in ("XDG_CURRENT_DESKTOP", "XDG_SESSION_DESKTOP", "DESKTOP_SESSION"):
        value = environ.get(variable, "").strip().lower()
        if value:
            return CinnamonDesktop() if "cinnamon" in value else UnknownDesktop()
    return CinnamonDesktop()
