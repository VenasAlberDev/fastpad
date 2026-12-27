"""Folhas de estilo do tema (`resources/themes/<tema>/*.css`): ler, aplicar e a contingência.

Um arquivo ausente ou com erro de sintaxe não pode impedir a tela de abrir: o erro do parser vai para o
log e entra uma folha mínima, embutida aqui. O tema só define a aparência, sem mudar o funcionamento.
"""
from __future__ import annotations

import logging

import paths
from ..gtk import Gdk, Gtk

LOG = logging.getLogger("fastpad")

CONTINGENCY = {
    "launcher": """
window, .background, menu { background-color: #171a20; color: #f4f5f7; }
.heading { font-size: 27px; font-weight: bold; color: #ffffff; }
button.settings-button { font-size: 25px; color: #e5e7eb; }
.body { font-size: 16px; color: #c8cbd2; }
button.app-card { min-width: 170px; min-height: 180px; padding: 14px 12px; border: 2px solid #788596; }
button.choice { min-height: 64px; padding: 12px 20px; color: #f3f4f6; background-color: #555b66;
    background-image: none; border: 0; box-shadow: none; }
button.choice.selected.yes { color: #ffffff; background-color: #16a34a; }
button.choice.selected.no { color: #ffffff; background-color: #dc2626; }
messagedialog button { color: #f4f7fb; background-color: #303d4d; background-image: none;
    border: 2px solid #64748b; box-shadow: none; text-shadow: none; }
messagedialog button:hover, messagedialog button:focus { background-color: #3c4d62; border-color: #93c5fd; }
checkbutton { color: #e5e7eb; }
check { background-color: #263241; background-image: none; border: 1px solid #8a9bb0; }
check:not(:checked) { -gtk-icon-source: none; }
.hint { font-size: 12px; color: #9ca3af; }
""",
    "config": """
window, .background, menu, headerbar { background-color: #151b24; background-image: none; color: #f1f5f9; }
label, checkbutton { color: #f4f7fb; }
checkbutton:disabled label { color: #8a9bb0; }
check { background-color: #263241; background-image: none; border: 1px solid #8a9bb0; }
check:not(:checked) { -gtk-icon-source: none; }
button { color: #f4f7fb; background-color: #303d4d; background-image: none; border: 2px solid #64748b;
    box-shadow: none; text-shadow: none; min-height: 42px; padding: 7px 14px; }
button:hover, button:focus { background-color: #3c4d62; border-color: #93c5fd; }
button:checked { background-color: #1d4ed8; }
entry, treeview.view { color: #f4f7fb; background-color: #263241; }
entry { border: 2px solid #718096; }
entry:focus { border-color: #93c5fd; }
treeview.view:selected { color: #ffffff; background-color: #245fc4; }
.settings-section.focused { border: 2px solid #60a5fa; }
""",
    "login": """
window, .background, menu { background-color: #0a121c; color: #f2f5f8; }
.login { background-color: #0a121c; color: #f2f5f8; font-size: 22px; }
.login button { color: #f2f5f8; background-color: #1b2430; background-image: none; border: 2px solid #3a4656;
    box-shadow: none; text-shadow: none; }
.login button.selected { background-color: #23883b; }
.login .password { background-color: #0a121c; border: 3px solid #5fd878; }
.login .message.error { color: #ff8a8f; }
""",
}


def sheet_path(sheet: str, theme: str = "default"):
    return paths.themes_dir() / theme / f"{sheet}.css"


def sheet_text(sheet: str, theme: str = "default") -> str:
    """Texto de uma folha que se junta a regras geradas; vazio (com registro no log) se não der para ler."""
    try:
        return sheet_path(sheet, theme).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        LOG.error("Could not read the style sheet %s: %s", sheet_path(sheet, theme), exc)
        return ""


def load(sheet: str, theme: str = "default"):
    """Provider com a folha pedida, a de contingência se ela falhar, ou None se as duas falharem."""
    path = sheet_path(sheet, theme)
    provider = Gtk.CssProvider()
    try:
        provider.load_from_path(str(path))
        LOG.debug("Style sheet loaded: %s", path)
        return provider
    except Exception as exc:
        LOG.error("Failed to load the style sheet %s: %s. Applying the fallback one.", path, exc)
    provider = Gtk.CssProvider()
    try:
        provider.load_from_data(CONTINGENCY[sheet].encode("utf-8"))
        return provider
    except Exception:
        LOG.exception("The fallback style sheet also failed; the window opens with the system GTK theme")
        return None


def load_generated(rules: str, sheet: str, theme: str = "default"):
    """Provider com as regras geradas seguidas da folha; se a folha tiver erro, só com as geradas."""
    extra = sheet_text(sheet, theme)
    provider = Gtk.CssProvider()
    try:
        provider.load_from_data(f"{rules}\n{extra}".encode("utf-8"))
        return provider
    except Exception as exc:
        if not extra:
            raise
        LOG.error("Style sheet %s ignored: %s", sheet_path(sheet, theme), exc)
    provider = Gtk.CssProvider()
    provider.load_from_data(rules.encode("utf-8"))
    return provider


def install(sheet: str, theme: str = "default") -> None:
    """Aplica a folha à tela inteira, acima do tema GTK do sistema."""
    provider = load(sheet, theme)
    if provider is not None:
        Gtk.StyleContext.add_provider_for_screen(
            Gdk.Screen.get_default(), provider, Gtk.STYLE_PROVIDER_PRIORITY_USER)
