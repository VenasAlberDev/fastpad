"""A escala própria de cada tela no X11, que o Muffin traz como experimento: a mesma opção das configurações de tela do Cinnamon.

Só o valor do sistema conta, sem cópia nas configurações do FastPad. Quem muda por fora aparece na próxima leitura das telas:
o Muffin avisa que elas mudaram ao ligar e ao desligar.
"""
from __future__ import annotations

import ast
import logging
import os
import subprocess

LOG = logging.getLogger("fastpad.displays")

SCHEMA, KEY = "org.cinnamon.muffin", "experimental-features"
FEATURE = "x11-randr-fractional-scaling"
TIMEOUT_S = 5


class SettingsError(Exception):
    """O valor não foi gravado; a mensagem é a do `gsettings`."""


def _gsettings(*args) -> str:
    try:
        result = subprocess.run(["gsettings", *args], stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=TIMEOUT_S)
    except (OSError, subprocess.SubprocessError) as exc:
        raise SettingsError(str(exc)) from exc
    if result.returncode:
        raise SettingsError(result.stderr.strip() or f"exit code {result.returncode}")
    return result.stdout.strip()


def _features() -> list[str]:
    text = _gsettings("get", SCHEMA, KEY)
    try:
        found = ast.literal_eval(text.removeprefix("@as "))
    except (ValueError, SyntaxError) as exc:
        raise SettingsError(f"unexpected value: {text}") from exc
    if not isinstance(found, list) or not all(isinstance(each, str) for each in found):
        raise SettingsError(f"unexpected value: {text}")
    return found


def own_scale_enabled() -> bool | None:
    """Cada tela pode ter a escala dela? None: este sistema não tem a opção."""
    if os.environ.get("FASTPAD_NO_GSETTINGS"):
        return None
    try:
        return FEATURE in _features()
    except SettingsError as exc:
        LOG.debug("No experimental features in Muffin: %s", exc)
        return None


def set_own_scale(enabled: bool) -> None:
    """Liga ou desliga, sem mexer nas outras opções da lista."""
    features = _features()
    if (FEATURE in features) == enabled:
        return
    wanted = [*features, FEATURE] if enabled else [each for each in features if each != FEATURE]
    _gsettings("set", SCHEMA, KEY, str(wanted))
    if _features() != wanted:                # sem o dconf, o `gsettings` aceita e nada fica
        raise SettingsError("the value did not stay")
    LOG.info("DISPLAYS %s %s", FEATURE, "on" if enabled else "off")
