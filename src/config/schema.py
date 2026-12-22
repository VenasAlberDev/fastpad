"""Formato do `config.json`: padrões e normalização únicos. Regras puras, sem tocar arquivos.

`normalize` aceita qualquer objeto JSON e devolve a configuração completa; chaves desconhecidas são
preservadas. Formato 12 (1.0): sem as migrações de antes da 1.0; um arquivo antigo é lido pelo que ainda
tem em comum, e o store guarda uma cópia dele antes da primeira gravação. Formato 13: cada aplicativo ganha
`shortcut_keys` e `shortcut_buttons`; o que vem do 12 começa sem atalhos próprios. Formato 14: `language`, o idioma
das telas ("system", "pt_BR" ou "en"); o que vem do 13 começa em "system", o idioma do sistema.
"""
from __future__ import annotations

import copy

from input import app_shortcuts
from input import mouse
from input.gamepad import normalize_pad_combo
from input.keyboard import (
    DEFAULT_KEYBOARD_MAPPING, normalize_combo, normalize_keyboard_mapping,
)

CONFIG_VERSION = 14
LANGUAGES = ("system", "pt_BR", "en")        # "system": o idioma do sistema (LANGUAGE, LANG...)
OBSOLETE_KEYS = ("launcher_hotkey_codes",)      # lista extra de teclas, só do monitor
MAX_KEY_CODE = 0x2ff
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
    data["mouse_actions"] = mouse.actions_to_json(mouse.actions_from_json(data.get("mouse_actions")))
    profiles = data.get("mouse_profiles")
    data["mouse_profiles"] = {
        device_id: mouse.actions_to_json(mouse.actions_from_json(actions))
        for device_id, actions in (profiles.items() if isinstance(profiles, dict) else ())
        if isinstance(device_id, str) and device_id.strip() and isinstance(actions, dict)
    }
    data["config_version"] = max(version, CONFIG_VERSION)
    return data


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


def _application(app: dict, version: int) -> dict:
    if version < 12 and "autostart_devices" not in app:
        # Até a 0.13.0 havia um controle só. Sem ele, o app passaria a abrir com qualquer controle.
        app = {**app, "autostart_devices": [app.get("autostart_device")]}
    return {
        "name": str(app.get("name", "Aplicativo")).strip() or "Aplicativo",
        "command": str(app.get("command", "")).strip(),
        "arguments": str(app.get("arguments", "")),
        "icon": str(app.get("icon", "") or "").strip(),
        "autostart_on_connect": bool(app.get("autostart_on_connect", False)),
        "autostart_devices": app_autostart_devices(app),
        "disable_confirmation": bool(app.get("disable_confirmation", False)),      # sem efeito; só preservado
        "shortcut_keys": app_shortcuts.normalize_keys(app.get("shortcut_keys")),
        "shortcut_buttons": app_shortcuts.normalize_buttons(app.get("shortcut_buttons")),
    }
