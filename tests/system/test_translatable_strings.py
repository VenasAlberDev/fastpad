"""Beta.12: nenhum texto de interface fica fora de `_()` (conferido por AST em todo o `src/`).

Um texto "para pessoas" (com acento, com duas palavras ou começando com maiúscula seguida de minúsculas) que não
esteja dentro de `_()`, num log (`LOG.info(...)`), numa docstring ou nas listas abaixo, faz o teste falhar com o
arquivo e a linha. As listas dizem por que cada texto não se traduz. Palavra solta em minúsculas sem acento
(`"copy"`) não é reconhecida como texto: a revisão do código continua valendo para ela.

Também confere que `_` não é usado como nome de variável onde a tradução é chamada (o nome local esconderia a
função) e que quem chama `_()` a importa do `i18n`.
"""
from __future__ import annotations

import ast
import re
import textwrap
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src"
LOG_LEVELS = {"debug", "info", "warning", "error", "exception", "critical"}

# Em qualquer arquivo: nomes que não são texto de interface.
NOT_TEXT = {
    "FastPad",                                     # nome do programa
    "Controle", "Aplicativo",                               # nome padrão gravado em config.json/known_devices.json
    "Gdk", "Gtk", "GLib", "GdkPixbuf", "Gio", "Pango", "PangoCairo", "Sans",      # bibliotecas e fonte
    # nomes de tecla do GDK (gravados no keyboard_mapping do config.json)
    "Up", "Down", "Left", "Right", "Return", "Escape", "Tab", "BackSpace", "Delete", "Home", "End", "Prior", "Next",
    "Insert",
}
# Por arquivo (caminho dentro de src/): texto que não se traduz, e por quê.
NOT_TRANSLATED = {
    "config/schema.py": {"Launchers"},           # nome gravado da categoria que a migração do formato 15 cria; o usuário o edita
    "config/store.py": {"not a JSON object",                        # vai só para o log
                        # vão só para o log: devolvidos por migrate_legacy_folder, que roda antes de o log existir
                        "Data folder copied from ", "Could not copy the data folder "},
    "devices/bluetooth/bluez_dbus.py": {                            # propriedades, métodos e sinais do protocolo D-Bus org.bluez
        "Adapter", "Address", "Alias", "Appearance", "CancelPairing", "Class", "Connect", "Connected",
        "Disconnect", "Discovering", "Icon", "InterfacesAdded", "InterfacesRemoved", "KeyboardDisplay",
        "Name", "NameOwnerChanged", "Pair", "Paired", "Percentage", "Powered", "PropertiesChanged",
        "RemoveDevice", "SetDiscoveryFilter", "StartDiscovery", "StopDiscovery", "Transport", "Trusted",
    },
    "devices/bluetooth/rules.py": {"supported settings:", "current settings:"},   # saída do btmgmt info
    "devices/bluetooth/power_state.py": {"Powered"},                # propriedade D-Bus de org.bluez.Adapter1
    "devices/bluetooth/ssp_helper.py": {                            # protocolo D-Bus org.bluez e arquivo de unidade systemd
        "Adapter", "Connected", "Discovering", "InterfacesAdded", "InterfacesRemoved", "NameOwnerChanged",
        "Powered", "PropertiesChanged",
        "[Unit]\nDescription=FastPad Bluetooth controller reconnection workaround (SSP toggle)\n"
        "After=bluetooth.service\nRequires=bluetooth.service\nPartOf=bluetooth.service\n"
        "ConditionPathIsDirectory=/sys/class/bluetooth\n\n[Service]\nType=simple\n"
        'ExecStart="{python_bin}" "{helper_path}" daemon\nRestart=on-failure\nRestartSec=2\n\n'
        "[Install]\nWantedBy=bluetooth.target multi-user.target\n",
    },
    "diagnostics.py": {"Python: "},                                    # igual nos dois idiomas
    "input/keyboard.py": {"CaptureState("},                            # repr, para depuração
    "monitor_main.py": {
        "already loaded", "Requiring namespace",                       # mensagens do PyGObject procuradas no erro
        "Log: ~/.local/state/fastpad/fastpad.log",   # igual nos dois idiomas
    },
    "system/usage/reader.py": {"Intel"},                               # nome próprio
    "system/usage/rules.py": {"MemTotal", "MemAvailable", "SwapTotal", "SwapFree"},      # campos de /proc/meminfo
    "system/usage/program_rules.py": {"Xorg"},                         # nome de processo
    "system/usage/programs.py": {"Pss:"},                              # campo de /proc/<pid>/smaps_rollup
    "system/installed_launchers.py": {
        "Steam", "Heroic", "Lutris", "Bottles", "RetroArch",           # nomes próprios
        "Applications", "AppImages",                                   # pastas procuradas no disco
        "flatpak run ",                                                # comando
    },
    "launcher/catalog.py": {                                           # categorias do freedesktop.org e do menu do Mint
        "Utility", "Development", "Education", "Science", "Game", "Graphics", "Network", "AudioVideo", "Audio", "Video",
        "Office", "Settings", "System", "Other", "Accessories", "Games", "Internet", "Multimedia", "Preferences",
        "Administration",
    },
    "ui/common/installed_programs.py": {"Icon", "Path", "Terminal"},           # chaves do arquivo .desktop
    "input/mouse.py": {"YouTube"},                                     # nome próprio, procurado no título da janela
    "system/brightness.py": {"GetPercentage", "SetPercentage"},         # métodos D-Bus do Cinnamon
    "modules/tv_contract.py": {"another app", "no answer", "not paired",         # nome do que a TV mostra; só para o log
                               "no light", "no volume"},
    "modules/lgtv/__init__.py": {"NotAuthorized", "Pairing", "Refused", "Result", "Session", "Settings", "Unreachable",
                                 "Volume", "Look", "Watch"},                            # `__all__`
    "modules/lgtv/module.py": {"LG TV"},                               # como o monitor se identifica
    "modules/lgtv/connection.py": {                                    # só para o log: a janela diz pelo tipo do erro
        "no answer in time", "connection closed", "message too large", "closed by the TV", "the TV does not answer: ",
        "the TV asks for pairing", "the TV refused the registration", "the TV refused the pairing",
        "the TV did not accept the pairing", "the TV refused ", "the TV stopped answering: ",
        "\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Key: ", "\r\nSec-WebSocket-Version: 13\r\n\r\n"},
    "modules/lgtv/pairing.py": {"the pairing was closed"},             # só para o log
    "modules/lgtv/prepare.py": {"LG TV on HDMI %s: %s in %.1f s, Wake-on-LAN sent %s times"},     # só para o log
    "modules/lgtv/registration.py": {"LG Remote App", "리모컨 앱", "ЛГ Rэмotэ AПП", "LG Electronics"},   # cadastro assinado
    "modules/lgtv/session.py": {"power off",                           # estado que a TV informa
                                "the TV said an impossible level", "the TV did not say the level",     # só para o log
                                "the TV did not open the alert that changes the light"},
    "system/displays/service.py": {"the lid is closed", "a screen change is waiting for confirmation"},     # a janela diz com o texto dela
    "system/displays/muffin.py": {"GetCurrentState", "ApplyMonitorsConfig", "MonitorsChanged",    # D-Bus do Muffin
                                  "python3-dbus is missing"},          # só para o log
    "system/displays/guard.py": {"the monitors changed since the choice"},      # só para o log
    "system/displays/autorandr.py": {"exit code ", "invalid name: ",
                                     "the screens did not change"},     # como as mensagens do autorandr
    "system/displays/experimental.py": {"exit code ", "unexpected value: ",
                                        "the value did not stay"},     # como as mensagens do gsettings
    "system/displays/rules.py": {" has no modes", " has no ", " has no mode ", " is not connected",      # LayoutError:
                                 "only one monitor is connected", "unknown arrangement ",       # a janela diz com o texto dela
                                 "the monitors have no resolution in common",
                                 "duplicated monitors need the same resolution",
                                 "there is no built-in screen"},
    "system/session_bus.py": {"python3-dbus is missing"},              # só para o log
    "system/x11_focus.py": {"libxcb is not installed", "could not reach the X11 display",      # só para o log
                            "the X11 server did not answer", "window reader already closed"},
    "system/mouse_emitter.py": {"Xtst",                                # nome da biblioteca
                                "FastPad scroll wheel",               # nome do dispositivo no kernel
                                "mouse emitter already closed"},       # erro de programação, não chega à tela
    "system/power.py": {"Suspend", "Reboot", "PowerOff", " is set"},    # métodos D-Bus do logind; trava dos testes
    "system/system_setup.py": {"BlueZ", "Florence", "Onboard"},         # nomes próprios
    "system/lock_stage.py": {"the X server has no Composite"},          # só para o log
    "system/machine_status.py": {"Battery", "Device", "Charging"},                 # valores do kernel em /sys/class/power_supply
    "ui/login/lock_window.py": {"ActiveChanged", "GetActive", "GetConnectionUnixProcessID", "SimulateUserActivity",     # D-Bus
                                "Unknown"},                            # o que o GLib devolve para quem não tem nome
    "ui/login/session.py": {"Get", "PropertiesChanged", "Session", "User", "Display", "Active"},                              # logind
    "ui/login/original_lock.py": {                                     # protocolo da acessibilidade, e erros só para o log
        "TextChanged", "RegisterEvent", "DeregisterEvent",
        "Get", "GetAddress", "GetChildren", "GetRole", "GetState", "GetConnectionUnixProcessID", "Accessible", "Text", "EditableText",
        "Action", "CharacterCount", "Name", "InsertText", "DeleteText", "DoAction",
        "the lock is not in the accessibility tree", "the lock has no password field", "the lock has no messages",
        "the lock is gone", "the lock refused the request"},
    "ui/gtk.py": {"LightDM"},                                          # biblioteca
    "system/open_screen.py": {"SigCgt:"},                              # /proc/<pid>/status
    "system/x11_windows.py": {"Width:", "Height:", "Map State:"},      # saída do xwininfo
    "ui/components/component.py": {" não diz o que confirmar faz"},    # erro de programação, não chega à tela
    "ui/config/behavior_section.py": {"Português", "English"},          # nome de cada idioma no próprio idioma
    # As teclas: cada caractere é o que se digita.
    "input/password_keys.py": {"asdfghjklç", "áàâãäéèêëí", "ìîïóòôõöúù", "ûüñýÿåæ", "ºª´¨¬²³"},
    "ui/login/keyboard_view.py": {"áã", "FastPadKeyFace"},            # e o nome da classe no GTK
    "ui/config/onscreen_keyboard.py": {"asdfghjklç", "áàâãäéèêëí", "ìîïóòôõöúû", "üùñýÿºª§€£"},   # teclas
    "ui/launcher/app_editor.py": {                                     # saída do processo: vai para o journal
        "FastPad: could not open the settings: ",
        "FastPad: could not open the window: ",
    },
}


def looks_like_text(value: str) -> bool:
    if any(ord(char) > 127 and char.isalpha() for char in value):
        return True
    if re.search(r"[A-Za-z]{2,}\s+[A-Za-z]{2,}", value):
        return True
    return bool(re.match(r"\s*[A-Z][a-z]{2,}", value))


def is_technical(value: str) -> bool:
    """Folha de estilo e nomes de tecla do GDK com sublinhado (`Shift_L`, `Caps_Lock`)."""
    if ":" in value and (";" in value or "{" in value) or value.lstrip().startswith(("; ", ")", ".selected")):
        return True
    return bool(re.fullmatch(r"[A-Z][A-Za-z]*(_[A-Za-z0-9]+)+", value))


def _is_log_call(node: ast.Call) -> bool:
    func = node.func
    return (isinstance(func, ast.Attribute) and func.attr in LOG_LEVELS and isinstance(func.value, ast.Name)
            and func.value.id in ("LOG", "logging"))


def untranslated(source: str, rel: str) -> list[str]:
    """`arquivo:linha: texto` de cada texto para pessoas fora de `_()` e das listas."""
    tree = ast.parse(source)
    skip = set()
    for node in ast.walk(tree):
        body = getattr(node, "body", None)
        if isinstance(node, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and body \
                and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant):
            skip.add(id(body[0].value))
        if isinstance(node, ast.Call) and (_is_log_call(node) or (isinstance(node.func, ast.Name)
                                                                  and node.func.id == "_")):
            skip.update(id(inner) for inner in ast.walk(node))
    allowed = NOT_TEXT | NOT_TRANSLATED.get(rel, set())
    return [f"{rel}:{node.lineno}: {node.value!r}" for node in ast.walk(tree)
            if isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in skip
            and node.value not in allowed and looks_like_text(node.value) and not is_technical(node.value)]


def _own_nodes(scope: ast.AST):
    """Os nós do próprio escopo, sem entrar em funções, lambdas, classes e compreensões de dentro."""
    nested = (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda, ast.ClassDef, ast.ListComp, ast.SetComp,
              ast.DictComp, ast.GeneratorExp)
    pending = list(ast.iter_child_nodes(scope))
    while pending:
        node = pending.pop()
        yield node
        if not isinstance(node, nested):
            pending.extend(ast.iter_child_nodes(node))


def hidden_translation(source: str, rel: str) -> list[str]:
    """Funções que chamam `_()` e também têm `_` como parâmetro ou variável (a chamada pegaria a variável)."""
    problems = []
    for scope in ast.walk(ast.parse(source)):
        if not isinstance(scope, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
            continue
        arguments = scope.args
        names = [arg.arg for arg in (*arguments.posonlyargs, *arguments.args, *arguments.kwonlyargs)]
        names += [arg.arg for arg in (arguments.vararg, arguments.kwarg) if arg is not None]
        own = list(_own_nodes(scope))
        binds = "_" in names or any(isinstance(node, ast.Name) and node.id == "_"
                                    and isinstance(node.ctx, ast.Store) for node in own)
        calls = any(isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "_"
                    for node in own)
        if binds and calls:
            problems.append(f"{rel}:{scope.lineno}: `_` como variável numa função que traduz")
    return problems


def imports_translation(source: str) -> bool:
    tree = ast.parse(source)
    calls = any(isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "_"
                for node in ast.walk(tree))
    imported = any(isinstance(node, ast.ImportFrom) and node.module == "i18n"
                   and any(alias.name == "_" and alias.asname is None for alias in node.names)
                   for node in ast.walk(tree))
    return imported or not calls


def sources():
    for path in sorted(SRC.rglob("*.py")):
        yield path.relative_to(SRC).as_posix(), path.read_text(encoding="utf-8")


# --- o código ---------------------------------------------------------------------------------------------------
def test_nenhum_texto_de_interface_fora_de_traducao():
    found = [problem for rel, source in sources() for problem in untranslated(source, rel)]
    assert found == [], "\n".join(found)


def test_a_traducao_nao_fica_escondida_por_uma_variavel_chamada_sublinhado():
    found = [problem for rel, source in sources() for problem in hidden_translation(source, rel)]
    assert found == [], "\n".join(found)


def test_quem_traduz_importa_o_sublinhado_do_i18n():
    # o i18n.py define o `_` (e o usa nos textos do argparse): é o único que não o importa
    assert [rel for rel, source in sources() if rel != "i18n.py" and not imports_translation(source)] == []


def test_as_excecoes_ainda_existem_no_codigo():
    """Uma exceção que o código não usa mais sai da lista (senão ela esconderia um texto novo igual)."""
    stale = []
    for rel, allowed in NOT_TRANSLATED.items():
        constants = {node.value for node in ast.walk(ast.parse((SRC / rel).read_text(encoding="utf-8")))
                     if isinstance(node, ast.Constant) and isinstance(node.value, str)}
        stale += [f"{rel}: {text!r}" for text in sorted(allowed - constants)]
    assert stale == []


# --- o verificador funciona -------------------------------------------------------------------------------------
def check(code: str) -> list[str]:
    return untranslated(textwrap.dedent(code), "ui/exemplo.py")


def test_verificador_acusa_texto_solto_f_string_e_texto_em_tupla():
    found = check('''
        Button("Remap")
        label = f"Abrir {name}"
        BUTTONS = (("Cancel", 1),)
        status.set_text("Nothing was saved.")
    ''')
    assert sorted(line.split(": ", 1)[1] for line in found) == ["'Abrir '", "'Cancel'", "'Nothing was saved.'",
                                                                 "'Remap'"]


def test_verificador_aceita_traducao_log_docstring_e_texto_tecnico():
    assert check('''
        """Docstring do módulo."""
        from i18n import _

        def f():
            """Docstring da função."""
            LOG.info("Mensagem do log em português: %s", 1)
            Button(_("Remap"))
            css = "button { color: #fff; }"
            keys = ("Shift_L", "Caps_Lock", "Up", "x", "ctrl+alt+t", "window-close-symbolic")
            name = "FastPad"
    ''') == []


def test_verificador_acusa_sublinhado_escondendo_a_traducao():
    code = textwrap.dedent('''
        def add(self, *_):
            status.set_text(_("Added."))

        def ok(self, *_args):
            return _("Added.")

        def comprehension(self):
            names = [name for name, _ in pairs]
            return _("Added.")

        def tuple_target(self):
            ready, _, _ = select()
            return _("Added.")

        def lambda_inside(self):
            button = Button(_("Close"), lambda *_: self.close())
    ''')
    assert hidden_translation(code, "a.py") == ["a.py:2: `_` como variável numa função que traduz",
                                                "a.py:12: `_` como variável numa função que traduz"]


def test_verificador_exige_o_import_do_i18n():
    assert imports_translation('from i18n import _\nx = _("Save")\n')
    assert imports_translation('x = "nada traduzido"\n')
    assert not imports_translation('def _(text):\n    return text\nx = _("Save")\n')
    assert not imports_translation('from gettext import gettext as _\nx = _("Save")\n')
