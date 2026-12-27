"""Formato do `config.json`: padrões e normalização únicos. Regras puras, sem tocar arquivos.

`normalize` aceita qualquer objeto JSON e devolve a configuração completa; chaves desconhecidas são
preservadas. Formato 12 (1.0): sem as migrações de antes da 1.0; um arquivo antigo é lido pelo que ainda
tem em comum, e o store guarda uma cópia dele antes da primeira gravação. Formato 13: cada aplicativo ganha
`shortcut_keys` e `shortcut_buttons`; o que vem do 12 começa sem atalhos próprios. Formato 14: `language`, o idioma
das telas ("system", "pt_BR" ou "en"); o que vem do 13 começa em "system", o idioma do sistema. Formato 16: o HOME pode ter
função no modo mouse; os mapas que vêm do 15 recebem a inicial, o clique do meio. Formato 17: o A começa como
Enter no modo mouse; os mapas que vêm do 16 em que ele não tem função recebem o Enter.
"""
from __future__ import annotations

import copy

from input import app_shortcuts
from input import mouse
from input import sounds
from input.gamepad import normalize_pad_combo
from input.keyboard import (
    DEFAULT_KEYBOARD_MAPPING, normalize_combo, normalize_keyboard_mapping,
)
from system.displays.automation_rules import rules_from_json, rules_to_json

CONFIG_VERSION = 17
LANGUAGES = ("system", "pt_BR", "en")        # "system": o idioma do sistema (LANGUAGE, LANG...)
OBSOLETE_KEYS = ("launcher_hotkey_codes",)      # lista extra de teclas, só do monitor
MAX_KEY_CODE = 0x2ff
LAUNCHERS_CATEGORY = {"id": "launchers", "name": "Launchers", "icon": "input-gaming"}
DEFAULT_HOTKEY_CODE = 148       # tecla Nitro; 0 gravado = nenhuma tecla
DEFAULT_BUTTON_MAPPING = {
    "confirm": 304, "back": 305, "close": 307, "edit": 308,
    "select": 314, "start": 315, "home": 316,
    "dpad_up": 544, "dpad_down": 545, "dpad_left": 546, "dpad_right": 547,
}


def defaults(local: dict | None = None) -> dict:
    """Configuração de quem ainda não tem arquivo, já no formato completo: sem aplicativos e com a
    tecla Nitro como atalho global. `local` são os padrões pessoais de quem desenvolve."""
    return normalize({**(local or {}), "config_version": CONFIG_VERSION})


def format_version(raw: dict) -> int:
    return _int(raw.get("config_version"), 0)


def is_valid_structure(raw) -> bool:
    """O mínimo para o conteúdo ser uma configuração; sem isso o arquivo conta como corrompido."""
    return isinstance(raw, dict) and isinstance(raw.get("applications"), list)


def normalize(raw: dict) -> dict:
    """Devolve uma configuração completa e válida; não altera `raw`."""
    data = {key: copy.deepcopy(value) for key, value in raw.items() if key not in OBSOLETE_KEYS}
    version = format_version(raw)
    if version < 12:
        data.setdefault("debug_logging", True)      # até a beta.2, a ausência valia o log ligado
    for key in ("any_controller", "confirm_before_launch", "kill_child_processes"):
        data[key] = bool(data.get(key, True))
    data["debug_logging"] = bool(data.get("debug_logging", False))
    data["language"] = data.get("language") if data.get("language") in LANGUAGES else "system"

    data["applications"] = [
        _application(app, version) for app in _list(data.get("applications"))
        if isinstance(app, dict) and str(app.get("command", "")).strip()
    ]
    data["launcher_tabs"] = normalize_categories(data.get("launcher_tabs"))
    hidden = _list(data.get("hidden_categories"))
    if version < 15 and data["launcher_tabs"]:
        # Até o 14, "Launchers" aparecia sozinha assim que se criava outra, e o identificador dela era "".
        others = [each for each in data["launcher_tabs"] if each["id"] != LAUNCHERS_CATEGORY["id"]]
        data["launcher_tabs"] = [dict(LAUNCHERS_CATEGORY), *others]
        hidden = [LAUNCHERS_CATEGORY["id"] if each == "" else each for each in hidden]
    known = [category["id"] for category in data["launcher_tabs"]]
    data["hidden_categories"] = [each for each in ("*", *known) if each in hidden]      # "*": "Todos" (launcher/categories.py)
    for app in data["applications"]:        # vazio: sem categoria; aparece em "Launchers", se ela existe
        app["tab"] = app["tab"] if app["tab"] in known and app["tab"] != LAUNCHERS_CATEGORY["id"] else ""
    names = [app["name"] for app in data["applications"]]
    if data.get("default_application") not in names:
        data["default_application"] = names[0] if names else ""

    data["autolaunch_devices"] = [
        {"id": str(item.get("id", "")).strip(), "name": str(item.get("name", "Controle")).strip() or "Controle"}
        for item in _list(data.get("autolaunch_devices"))
        if isinstance(item, dict) and str(item.get("id", "")).strip()
    ]

    data["button_mapping"] = normalize_button_mapping(data.get("button_mapping"))
    profiles = data.get("button_mappings")
    data["button_mappings"] = {
        device_id: normalize_button_mapping(mapping)
        for device_id, mapping in (profiles.items() if isinstance(profiles, dict) else ())
        if isinstance(device_id, str) and device_id.strip() and isinstance(mapping, dict)
    }
    data["keyboard_mapping"] = normalize_keyboard_mapping(data.get("keyboard_mapping", DEFAULT_KEYBOARD_MAPPING))

    code = _int(data.get("launcher_hotkey_code"), DEFAULT_HOTKEY_CODE)
    data["launcher_hotkey_code"] = code if 0 <= code <= MAX_KEY_CODE else DEFAULT_HOTKEY_CODE
    data["launcher_hotkey_name"] = str(data.get("launcher_hotkey_name", "") or "")
    data["launcher_hotkey_combo"] = normalize_combo(data.get("launcher_hotkey_combo"))
    data["launcher_pad_combo"] = normalize_pad_combo(data.get("launcher_pad_combo"))
    # Modo mouse (1.2.0): chaves novas, com padrão; um arquivo anterior continua valendo sem migração.
    data["mouse_pad_combo"] = mouse.normalize_combo(data.get("mouse_pad_combo"))
    for key in ("mouse_pointer_speed", "mouse_scroll_speed"):
        data[key] = mouse.normalize_speed(data.get(key))
    if "mouse_rules" not in data:                   # gravado até a 1.1.1: a chave é da versão que trouxe X, B e Y
        data["mouse_actions"] = mouse.with_new_defaults(data.get("mouse_actions"))
        if isinstance(data.get("mouse_profiles"), dict):
            data["mouse_profiles"] = {device_id: mouse.with_new_defaults(actions)
                                      for device_id, actions in data["mouse_profiles"].items()}
    for since, code in ((16, mouse.HOME), (17, mouse.A)):       # botões que ganharam função inicial
        if version < since:
            data["mouse_actions"] = mouse.with_default(data.get("mouse_actions"), code)
            if isinstance(data.get("mouse_profiles"), dict):
                data["mouse_profiles"] = {device_id: mouse.with_default(actions, code)
                                          for device_id, actions in data["mouse_profiles"].items()}
    data["mouse_actions"] = mouse.actions_to_json(mouse.actions_from_json(data.get("mouse_actions")))
    profiles = data.get("mouse_profiles")
    data["mouse_profiles"] = {
        device_id: mouse.actions_to_json(mouse.actions_from_json(actions))
        for device_id, actions in (profiles.items() if isinstance(profiles, dict) else ())
        if isinstance(device_id, str) and device_id.strip() and isinstance(actions, dict)
    }
    data["mouse_rules"] = mouse.rules_to_json(mouse.rules_from_json(data.get("mouse_rules")))
    # Regras dos monitores (1.2.0): chave nova; a ausência é não ter regras.
    data["display_rules"] = rules_to_json(rules_from_json(data.get("display_rules")))
    # Sons: como no modo mouse, chaves novas com padrão, sem migração.
    data["sounds_enabled"] = bool(data.get("sounds_enabled", True))
    data["sounds_volume"] = sounds.normalize_volume(data.get("sounds_volume"))
    # Telas de login e bloqueio: também só chaves novas. O fundo vazio é o do FastPad.
    data["lock_screen"] = data.get("lock_screen") is True
    background = data.get("login_background")
    data["login_background"] = background if isinstance(background, str) else ""
    data["config_version"] = max(version, CONFIG_VERSION)
    return data


def normalize_categories(raw) -> list:
    """Categorias do menu rápido criadas pelo usuário, na ordem da fileira. Sem nome não vale; "Todos" não é gravada.

    No arquivo elas são `launcher_tabs`, e a de cada aplicativo é `tab` ("" se nenhuma): nasceram como abas."""
    found = {}
    for item in _list(raw):
        identifier = str(item.get("id") or "").strip() if isinstance(item, dict) else ""
        name = str(item.get("name") or "").strip() if identifier else ""
        if name:
            found.setdefault(identifier, {"id": identifier, "name": name, "icon": str(item.get("icon") or "").strip()})
    return list(found.values())


def normalize_button_mapping(raw=None) -> dict:
    """Mapa completo do controle: código inválido ou ausente vira o padrão daquela função."""
    raw = raw if isinstance(raw, dict) else {}
    result = {}
    for key, default in DEFAULT_BUTTON_MAPPING.items():
        value = _int(raw.get(key), default)
        result[key] = value if 0 <= value <= MAX_KEY_CODE else default
    return result


def app_autostart_devices(app) -> list:
    """Controles específicos de um app (`autostart_devices`), sem vazios nem repetidos."""
    raw = app.get("autostart_devices") if isinstance(app, dict) else None
    devices = []
    for item in raw if isinstance(raw, (list, tuple)) else ():
        text = str(item or "").strip()
        if text and text not in devices:
            devices.append(text)
    return devices


def _int(value, default: int) -> int:
    try:
        return int(value)
    except (TypeError, ValueError, OverflowError):
        return default


def _list(value) -> list:
    return value if isinstance(value, list) else []


APPLICATION_KEYS = ("name", "command", "arguments", "icon", "autostart_on_connect", "autostart_devices",
                    "disable_confirmation", "shortcut_keys", "shortcut_buttons", "tab")
OBSOLETE_APPLICATION_KEYS = ("autostart_device",)       # até a 0.13.0; vira `autostart_devices`


def unknown_application_fields(app: dict) -> dict:
    """O que outra versão gravou num aplicativo e esta não conhece: é preservado, como as chaves de fora dele."""
    return {key: value for key, value in app.items() if key not in APPLICATION_KEYS + OBSOLETE_APPLICATION_KEYS}


def _application(app: dict, version: int) -> dict:
    if version < 12 and "autostart_devices" not in app:
        # Até a 0.13.0 havia um controle só. Sem ele, o app passaria a abrir com qualquer controle.
        app = {**app, "autostart_devices": [app.get("autostart_device")]}
    return {
        **unknown_application_fields(app),
        "name": str(app.get("name", "Aplicativo")).strip() or "Aplicativo",
        "command": str(app.get("command", "")).strip(),
        "arguments": str(app.get("arguments", "")),
        "icon": str(app.get("icon", "") or "").strip(),
        "autostart_on_connect": bool(app.get("autostart_on_connect", False)),
        "autostart_devices": app_autostart_devices(app),
        "disable_confirmation": bool(app.get("disable_confirmation", False)),      # sem efeito; só preservado
        "shortcut_keys": app_shortcuts.normalize_keys(app.get("shortcut_keys")),
        "shortcut_buttons": app_shortcuts.normalize_buttons(app.get("shortcut_buttons")),
        "tab": str(app.get("tab") or "").strip(),
    }
