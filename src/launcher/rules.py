"""Regras puras do Launcher: botões, seleção, início automático e linha de comando dos aplicativos."""
from __future__ import annotations

import math
import shlex
from dataclasses import dataclass

from i18n import _
from input import app_shortcuts
from input.gamepad import normalize_pad_combo
from input.mouse import toggle_combo
from launcher.window_rules import MODES as WINDOW_MODES
from config.schema import (
    DEFAULT_BUTTON_MAPPING, app_autostart_devices, normalize_button_mapping,
)

# Códigos evdev (linux/input-event-codes.h) que os controles comuns usam para o botão HOME.
BTN_MODE = 316
KEY_HOMEPAGE = 172
TAB_MODES = ("picker", "programs", "windows", "usage", "levels")      # as abas: o menu rápido, todos os aplicativos, janelas, uso do sistema e tela e som
PROFILE_KEYS = ("button_mappings", "mouse_profiles")        # o que a configuração guarda por controle


def stick_direction(axis, value, x, y, pushed):
    """Direção de um analógico que acabou de passar do limite em um eixo, ou "" se o movimento não conta.

    `x` e `y` são a posição atual; `pushed`, o curso que vale como empurrão. Para cima e para a direita é "up" em
    qualquer ângulo: é onde ficam o Bluetooth e a engrenagem. Para a esquerda, só é "up" se for quase na vertical.
    """
    leaning_left = x < 0 and abs(y) < -x * math.tan(math.radians(60))
    if y <= -pushed and not leaning_left:
        return "up"
    direction = direction_name(axis, value)
    return "" if direction == "up" and leaning_left else direction


def window_stick_direction(mode, axis, value, x, y):
    """O mesmo nas telas de janelas, onde não há canto a alcançar na diagonal: cada empurrão vale por um eixo só.

    A lista só anda na vertical; nas ações, vale o eixo mais empurrado.
    """
    if mode == "windows":
        counts = axis == "vertical"
    else:
        counts = abs(x) > abs(y) if axis == "horizontal" else abs(y) >= abs(x)
    return direction_name(axis, value) if counts else ""


def direction_name(axis, value):
    """Nome da direção de um eixo ("horizontal" ou "vertical"), como o teclado a chama."""
    names = ("left", "right") if axis == "horizontal" else ("up", "down")
    return names[value > 0]


def navigation_step(mode, focus, direction, content=True):
    """O que uma direção faz no Launcher, igual para o controle e o teclado.

    -1 ou 1 anda entre os itens, que ficam lado a lado ("apps"). As abas e as categorias não recebem a seleção: trocam
    por botões próprios (`launcher/tabs.py`). No alto, numa linha só, os botões de energia ("power"), do modo
    mouse ("mouse"), do Bluetooth ("bluetooth") e a engrenagem ("settings"). `content`: há item a selecionar. 0 não faz nada.
    """
    if mode == "picker" and focus == "none":
        return 1                                    # depois do B, qualquer direção só restaura a seleção
    sideways = {"left": -1, "right": 1}.get(direction, 0)
    if mode != "picker" or sideways and focus == "apps":
        return sideways
    if focus == "apps":
        return "bluetooth" if direction == "up" else 0
    if direction == "down":
        return "apps" if content else 0
    return {("bluetooth", "left"): "mouse", ("bluetooth", "right"): "settings", ("settings", "left"): "bluetooth",
            ("mouse", "right"): "bluetooth", ("mouse", "left"): "power", ("power", "right"): "mouse"}.get((focus, direction), 0)


def step_confirmation_selection(current, direction):
    """Move between SIM (0) and NÃO (1) without wrapping at either edge."""
    return max(0, min(1, int(current) + (1 if direction > 0 else -1)))


def is_confirmation_horizontal_active(
    axis_values, x_code, y_code, deadzone=0.16, max_angle_degrees=60
):
    """Accept left/right confirmation input inside a horizontal angular lane.

    The angle is measured from the horizontal axis. The magnitude threshold
    mirrors the navigation deadzone (16%); near-vertical stick movement is
    ignored so it cannot accidentally change SIM/NÃO.
    """
    x_value = abs(float(axis_values.get(x_code, 0.0)))
    y_value = abs(float(axis_values.get(y_code, 0.0)))
    if x_value < deadzone:
        return False
    angle = math.degrees(math.atan2(y_value, x_value))
    return angle <= max_angle_degrees


def button_mapping_for_device(config: dict, device_fingerprint: str = "") -> dict:
    """Resolve a device-specific mapping, falling back to the global defaults."""
    profiles = (config or {}).get("button_mappings", {})
    profile = profiles.get(device_fingerprint) if device_fingerprint and isinstance(profiles, dict) else None
    return normalize_button_mapping(profile or (config or {}).get("button_mapping"))


def controller_button_action(code: int, mode: str, mapping=None) -> str | None:
    """Translate a physical key code into a logical FastPad action."""
    buttons = normalize_button_mapping(mapping)
    if code == buttons["confirm"]:
        return "confirm"
    if code == buttons["back"]:
        return "back"
    if code == buttons["select"] and mode in TAB_MODES:
        return "settings"
    if code == buttons["edit"] and mode in ("picker", "usage"):
        return "edit-app"
    if code == buttons["edit"] and mode == "programs":
        return "toggle-quick-menu"
    if code == buttons["close"] and mode == "confirm":
        return "toggle-confirm"
    if code == buttons["close"] and mode in ("picker", "usage"):
        return "close-app"
    if mode == "windows" and code in (buttons["close"], buttons["edit"]):
        return "close-window" if code == buttons["close"] else "window-actions"
    if code == buttons["start"]:
        return "start"
    return None


def keyboard_key_action(key_action: str | None, mode: str) -> str | None:
    """O equivalente de `controller_button_action` para uma ação do mapa de teclas."""
    if key_action in ("confirm", "back") or key_action == "settings" and mode in TAB_MODES:
        return key_action
    if mode in WINDOW_MODES:
        return {"close": "close-window", "edit": "window-actions"}.get(key_action) if mode == "windows" else None
    if key_action == "close":
        return {"confirm": "toggle-confirm", "picker": "close-app", "usage": "close-app"}.get(mode)
    if mode == "programs":
        return "toggle-quick-menu" if key_action == "edit" else None
    if mode in ("picker", "usage"):
        return "edit-app" if key_action == "edit" else None
    return None


def action_intent(action: str | None, mode: str, selection: int) -> str | None:
    """O que a ação pede nesta tela. Confirmar e START dependem de onde está a seleção (0 é SIM)."""
    if action not in ("confirm", "start"):
        return action
    if mode in ("picker", "usage", "levels"):        # as abas de uso e de tela e som atendem às próprias (`Screen.perform`)
        return "open-selected"
    if mode == "power":
        return "choose-power"
    if mode == "power-confirm":
        return "run-power" if selection == 0 else "return-to-power"
    if mode == "programs":
        return "open-program"
    if mode in WINDOW_MODES:
        return "window-confirm"
    if mode == "choose-category":
        return "add-to-category"
    if mode == "question":
        return "answer"
    return "launch" if selection == 0 else "return-to-picker"


def build_launch_argv(command: str, arguments: str = "") -> list[str]:
    """Split both configured fields into argv tokens without invoking a shell.

    The Executable field may contain a multi-token command such as
    ``flatpak run org.example.App``.  Treating that whole string as argv[0]
    makes Popen look for a file whose name contains spaces (ENOENT).
    """
    command_tokens = shlex.split(str(command or "").strip())
    argument_tokens = shlex.split(str(arguments or ""))
    if not command_tokens:
        raise ValueError(_("The Executable field is empty"))
    return [*command_tokens, *argument_tokens]


def card_slot_x(index, selection, viewport_width, card_width, step):
    """Return the horizontal position that keeps the selected card centered."""
    return int((viewport_width / 2.0) - (card_width / 2.0) + (index - selection) * step)


def launcher_window_size(screen_width, screen_height):
    """Fit the launcher within the active display while retaining a 900x550 target."""
    width = max(640, min(900, int(screen_width) - 48))
    height = max(400, min(550, int(screen_height) - 48))
    return width, height


@dataclass(frozen=True)
class ViewSizes:
    """Medidas das abas, em pixels. Na janela normal, de 900x550, tudo cabe sem aumentá-la."""
    spacing: int = 12
    tab_icon: int = 28
    rail_cell: tuple = (128, 92)
    rail_icon: int = 56
    menu_rail_cell: tuple = (104, 58)       # no menu rápido, menor: os cartões ficam na altura em que estariam sem ela
    menu_rail_icon: int = 28
    card: int = 184
    card_step: int = 236
    card_icon: int = 78
    card_area: int = 268
    card_base_y: int = 39
    row: int = 46
    row_icon: int = 40
    rows: int = 5
    compact: bool = False


def view_sizes(window_height) -> ViewSizes:
    """Numa janela mais baixa que a normal (tela pequena), tudo encolhe, até caber nos 400 do mínimo."""
    if window_height >= 550:
        return ViewSizes()
    return ViewSizes(spacing=6, tab_icon=22, rail_cell=(104, 62), rail_icon=34, menu_rail_cell=(88, 42), menu_rail_icon=20, card=132, card_step=170, card_icon=52,
                     card_area=164, card_base_y=18, row=34, row_icon=28, rows=5, compact=True)


def should_trigger_autolaunch(configured_ids, device_id, connected_ids):
    """Trigger only for configured devices and only on the zero-to-one edge."""
    configured = set(configured_ids or ())
    return bool(device_id in configured and not connected_ids)


def global_shortcut_home_codes(mapping=None):
    """Return configured HOME plus Linux aliases emitted by common gamepads."""
    mapping = mapping or DEFAULT_BUTTON_MAPPING
    return {mapping.get("home", BTN_MODE), BTN_MODE, KEY_HOMEPAGE}


def global_shortcut_pressed(pressed_codes, home_codes=(316, 172), start_code=315, select_code=314):
    """Start + Select + Home shortcut using the configured physical buttons."""
    pressed = set(pressed_codes)
    return start_code in pressed and select_code in pressed and bool(pressed.intersection(home_codes))


def mouse_toggle_combo(config, home_codes=(BTN_MODE, KEY_HOMEPAGE)) -> tuple:
    """A combinação do modo mouse, ou () se um atalho já gravado se confunde com ela.

    As configurações recusam o conflito na captura; ele só existe com um atalho gravado antes do modo mouse, que
    continua fazendo o que fazia (o botão do Launcher ainda liga o modo).
    """
    combo = toggle_combo(config)
    others = [config.get("launcher_pad_combo"), *(app.get("shortcut_buttons") for app in config.get("applications") or ()
                                                  if isinstance(app, dict))]
    return () if any(app_shortcuts.buttons_clash(combo, other, home_codes) for other in others) else combo


def shortcuts_to_await(config, device_fingerprint="") -> tuple:
    """Conjuntos de botões cujas funções no modo mouse esperam para ver se o atalho se completa.

    São todos, também os que têm HOME: com ele segurado os botões já não agem, mas quem aperta os dois juntos às vezes
    manda o outro antes (HOME + Y, ao desligar o modo, apertava Enter).
    """
    mapping = button_mapping_for_device(config, device_fingerprint)
    main = normalize_pad_combo(config.get("launcher_pad_combo")) or (mapping["start"], mapping["select"])
    toggle = mouse_toggle_combo(config, global_shortcut_home_codes(mapping))
    found = [main, toggle, *(app.get("shortcut_buttons") or () for app in config.get("applications") or () if isinstance(app, dict))]
    return tuple(frozenset(combo) for combo in found if combo)


def drop_stale_pressed(pressed, held_now, just_pressed):
    """Remove de `pressed` os códigos que o dispositivo diz que NÃO estão mais pressionados.

    `just_pressed` (o evento em curso) fica. Devolve o conjunto removido.
    """
    held = set(held_now or ())
    stale = {code for code in pressed if code != just_pressed and code not in held}
    pressed.difference_update(stale)
    return stale


def autostart_application_index(applications, device_fingerprint, configured_device_ids):
    """Primeiro app com início automático para este controle.

    Com controles específicos o app só vale para eles (mesmo que não estejam na lista "Abrir"); sem nenhum
    vale para os controles selecionados (`configured_device_ids`).
    """
    if not device_fingerprint:
        return None
    configured = set(configured_device_ids or ())
    for index, app in enumerate(applications or []):
        if not isinstance(app, dict) or not bool(app.get("autostart_on_connect", False)):
            continue
        targets = app_autostart_devices(app)
        if targets:
            if device_fingerprint in targets:
                return index
        elif device_fingerprint in configured:
            return index
    return None


def autostart_device_ids(applications):
    """Controles específicos citados por apps com início automático (podem abrir o Launcher)."""
    return {
        identifier
        for app in applications or []
        if isinstance(app, dict) and app.get("autostart_on_connect")
        for identifier in app_autostart_devices(app)
    }


def device_identity_in_use(config, identifier) -> bool:
    """A configuração cita o controle `identifier` (lista "Abrir", perfil de botões ou início automático)."""
    config = config or {}
    return (
        any(isinstance(item, dict) and item.get("id") == identifier for item in config.get("autolaunch_devices") or [])
        or any(isinstance(config.get(key), dict) and identifier in config[key] for key in PROFILE_KEYS)
        or any(isinstance(app, dict) and identifier in app_autostart_devices(app)
               for app in config.get("applications") or [])
    )


def rename_device_identity(config, old, new):
    """Troca a identidade `old` por `new` na configuração, sem repetir o controle.

    Se `new` já tem perfil, ele fica (é o mais recente); senão herda o de `old`.
    """
    devices, seen = [], set()
    for item in config.get("autolaunch_devices") or []:
        if isinstance(item, dict) and item.get("id") == old:
            item = {**item, "id": new}
        identifier = item.get("id") if isinstance(item, dict) else None
        if identifier in seen:
            continue
        seen.add(identifier)
        devices.append(item)
    config["autolaunch_devices"] = devices
    for key in PROFILE_KEYS:
        profiles = config.get(key)
        if isinstance(profiles, dict) and old in profiles:
            profiles.setdefault(new, profiles.pop(old))
    for app in config.get("applications") or []:
        targets = app_autostart_devices(app)
        if old in targets:
            app["autostart_devices"] = list(dict.fromkeys(new if item == old else item for item in targets))
    return config
