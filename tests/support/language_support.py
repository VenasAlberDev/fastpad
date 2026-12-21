"""Beta.12: os textos das telas num idioma escolhido.

A suíte roda em português (`tests/conftest.py` fixa `LANGUAGE=pt_BR`), e o idioma é lido uma vez, quando o
`i18n` é importado. Para ver as telas em outro idioma, `screen_texts(idioma)` abre as telas num processo filho
com `LANGUAGE` trocado, no mesmo servidor X de teste, e devolve cada texto visível: rótulos, botões, dicas,
títulos de janela e de coluna e textos de exemplo dos campos.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

SUPPORT = Path(__file__).resolve().parent
SRC = SUPPORT.parents[1] / "src"


def screen_texts(language: str) -> dict[str, list[str]]:
    """Tela → textos, com as telas abertas num processo com `LANGUAGE=language`."""
    import gui_support
    display = gui_support.start_display()
    env = dict(os.environ, LANGUAGE=language, GAMEPAD_TEST_DISPLAY=display, PYTHONDONTWRITEBYTECODE="1",
               PYTHONPATH=os.pathsep.join([str(SUPPORT), str(SRC)]))
    result = subprocess.run([sys.executable, "-c", "import language_support; language_support._print_texts()"],
                            capture_output=True, text=True, env=env, timeout=120)
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout.splitlines()[-1])


# --- no processo filho ------------------------------------------------------------------------------------------
def _texts(widget, Gtk) -> list[str]:
    found = []

    def add(text):
        if text and text.strip():
            found.append(text.strip())

    def walk(item):
        add(item.get_tooltip_text())
        if isinstance(item, Gtk.Window):
            add(item.get_title())
            if item.get_titlebar() is not None:
                walk(item.get_titlebar())
        if isinstance(item, Gtk.HeaderBar):
            add(item.get_title())
            add(item.get_subtitle())
        if isinstance(item, Gtk.Label):
            add(item.get_text())
        elif isinstance(item, Gtk.Button) and not isinstance(item.get_child(), Gtk.Container):
            add(item.get_label())
        elif isinstance(item, Gtk.Entry):
            add(item.get_placeholder_text())
        elif isinstance(item, Gtk.TreeView):
            for column in item.get_columns():
                add(column.get_title())
        if isinstance(item, Gtk.Container):
            for child in item.get_children():
                walk(child)
    walk(widget)
    return found


def _print_texts():
    import gui_support
    gui_support.bootstrap()
    from config import schema
    from config_support import sample_config, write_config
    import monitor_main
    from ui.config import devices_section
    from ui.config import window as config_window
    from ui.config.onscreen_keyboard import OnScreenKeyboard
    from ui.gtk import Gtk
    config_window.find_gamepad = lambda path=None: None
    devices_section.scan_connected_gamepads = lambda: []
    screens = {}

    def dialog(name, built):
        built.show_all()
        gui_support.pump(150)
        screens[name] = _texts(built, Gtk)
        built.destroy()

    data = sample_config()
    data["autolaunch_devices"] = [{"id": "serial:A", "name": "Controle A"}]
    write_config(schema.normalize(data))
    editor = config_window.Editor()
    gui_support.pump(400)
    screens["config"] = _texts(editor.win, Gtk)
    dialog("ajuda", editor.build_help_dialog())
    dialog("iniciador", editor.build_app_dialog(("App", "/usr/bin/app", ""), {}))
    dialog("buscar-launchers", editor.build_launcher_search([]))
    dialog("teclado-virtual", OnScreenKeyboard(editor.win, Gtk.Entry()))
    for page in ("gamepad", "keyboard"):
        dialog(f"remapear-{page}", editor.build_remap_dialog(page))
    editor.win.destroy()

    monitor_main.initialize_runtime_dependencies()
    Dialog = monitor_main.ControllerDialog
    Dialog.refresh_running_apps = lambda self, *_args: False
    for mode in ("gamepad", "keyboard"):
        launcher = Dialog(None, schema.normalize(data), initial_input_mode=mode)
        launcher.show()
        gui_support.pump(1200)
        screens[f"launcher-{mode}"] = _texts(launcher.window, Gtk)
        if mode == "gamepad":
            launcher.current_app = launcher.apps[0]
            launcher.render_confirmation()
            gui_support.pump(1000)
            screens["launcher-confirmar"] = _texts(launcher.window, Gtk)
        launcher.close()
        gui_support.pump(300)
    print(json.dumps(screens, ensure_ascii=False))
