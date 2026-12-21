"""Mapeamento de teclas do teclado (remapeável) para o Launcher e o configurador (0.10.18).

Persistido em ``config.json`` na chave ``keyboard_mapping`` ({ação: nome da tecla GDK}). É puro (sem GTK):
as teclas são nomes GDK (``Return``, ``Escape``, ``Up``, ``y`` ...), comparados em minúsculas quando são letras.
O que a grade "Botões e ações" mostra é exatamente o que o Launcher executa.
"""
from __future__ import annotations

from i18n import _

# Ações do teclado, na ordem usada na tela Remapear
KEYBOARD_ACTION_NAMES = ("up", "down", "left", "right", "confirm", "back", "close", "edit", "settings")
GLOBAL_ACTION = "global"                    # atalho global (abre o Launcher); guardado à parte, em evdev


def keyboard_actions() -> list[tuple[str, str]]:
    """(ação, rótulo exibido) na ordem da tela Remapear. Traduzido a cada chamada, não na importação: este módulo é
    carregado (pela configuração) antes de o programa aplicar o idioma escolhido."""
    return [(action, action_label(action)) for action in KEYBOARD_ACTION_NAMES]


def action_label(action) -> str:
    """Rótulo de uma ação do teclado (ou do atalho global); a própria ação, se desconhecida."""
    labels = {
        "up": _("Up"), "down": _("Down"), "left": _("Left"), "right": _("Right"),
        "confirm": _("Confirm"), "back": _("Back"), "close": _("Close application"),
        "edit": _("Edit launcher entry"), "settings": _("Settings"), GLOBAL_ACTION: _("Global shortcut"),
    }
    return labels.get(action, action)

NITRO_ALIAS_CODES = (148, 425)              # KEY_PROG1 / KEY_PRESENTATION: a mesma tecla em hwdb antigo

DEFAULT_KEYBOARD_MAPPING = {
    "up": "Up", "down": "Down", "left": "Left", "right": "Right",
    "confirm": "Return", "back": "Escape", "close": "x", "edit": "y", "settings": "s",
}

# Ações da grade do configurador (chave do controle) -> ação de teclado correspondente
GRID_TO_KEYBOARD_ACTION = {
    "dpad_up": "up", "dpad_down": "down", "dpad_left": "left", "dpad_right": "right",
    "confirm": "confirm", "back": "back", "close": "close", "edit": "edit", "select": "settings",
}

_LABELS = {
    "Up": "↑", "Down": "↓", "Left": "←", "Right": "→", "Return": "ENTER", "KP_Enter": "ENTER",
    "Escape": "ESC", "Tab": "TAB", "BackSpace": "⌫", "Delete": "DEL",
    "Home": "HOME", "End": "END", "Prior": "PGUP", "Next": "PGDN", "Insert": "INS",
}
_MODIFIERS = {
    "Shift_L", "Shift_R", "Control_L", "Control_R", "Alt_L", "Alt_R", "Meta_L", "Meta_R",
    "Super_L", "Super_R", "Hyper_L", "Hyper_R", "Caps_Lock", "Num_Lock", "Scroll_Lock",
    "ISO_Level3_Shift", "ISO_Level5_Shift", "Mode_switch",
}


def canonical(name) -> str:
    """Nome canônico: espaços removidos; letras (uma só) em minúsculas."""
    name = str(name or "").strip()
    return name.lower() if len(name) == 1 else name


def normalize_keyboard_mapping(raw=None) -> dict:
    """Mapeamento completo e válido; inválidos e duplicatas voltam ao padrão da ação."""
    result = {}
    used = set()
    source = raw if isinstance(raw, dict) else {}
    for action in KEYBOARD_ACTION_NAMES:
        value = source.get(action)
        key = canonical(value) if isinstance(value, str) else ""
        if not key or key in _MODIFIERS or key in used:
            key = DEFAULT_KEYBOARD_MAPPING[action]
            if key in used:                      # padrão já tomado por outra ação do usuário
                key = next(k for k in _fallback_keys() if k not in used)
        result[action] = key
        used.add(key)
    return result


def _fallback_keys():
    yield from "abcdefghijklmnopqrstuvwxyz"


def key_label(name) -> str:
    name = str(name or "").strip()
    if not name:
        return "—"
    if name == "space":
        return _("SPACE")
    if name in _LABELS:
        return _LABELS[name]
    return name.upper() if len(name) == 1 else name.upper().replace("_", " ")


def action_for_key(mapping, name):
    """Ação associada a uma tecla (ou None)."""
    key = canonical(name)
    for action, mapped in (mapping or {}).items():
        if canonical(mapped) == key:
            return action
    return None


def validate_assignment(mapping, action, name, global_name=None):
    """Mensagem de erro se `name` não pode ser atribuída a `action`; None se pode."""
    key = canonical(name)
    if not key:
        return _("Invalid key.")
    if key in _MODIFIERS:
        return _("Modifier keys (Shift, Ctrl, Alt, Super...) cannot be used alone.")
    if global_name and canonical(global_name) == key:
        return _("This key is already the “{action}” (opens the Launcher).").format(action=action_label(GLOBAL_ACTION))
    owner = action_for_key(mapping, key)
    if owner is not None and owner != action:
        return _("This key is already used by “{action}”.").format(action=action_label(owner))
    return None


def assign(mapping, action, name) -> dict:
    """Cópia do mapeamento com `action` atribuída a `name` (o original não é alterado)."""
    result = dict(mapping)
    result[action] = canonical(name)
    return result


# --- atalho global (tecla que abre o Launcher) ------------------------------------------------
def _valid_code(value):
    try:
        code = int(value)
    except (TypeError, ValueError):
        return None
    return code if 0 < code <= 0x2ff else None


def global_hotkey_codes(config=None):
    """Códigos evdev que o monitor escuta para abrir o Launcher.

    A tecla configurada (`launcher_hotkey_code`; 0 = nenhuma). A tecla Nitro carrega junto o alias
    antigo (KEY_PRESENTATION).
    """
    config = config if isinstance(config, dict) else {}
    configured = _valid_code(config.get("launcher_hotkey_code"))
    codes = set() if configured is None else {configured}
    if configured in NITRO_ALIAS_CODES:
        codes.update(NITRO_ALIAS_CODES)
    if is_real_combo(config.get("launcher_hotkey_combo")):
        # Com uma combinação (ex.: Ctrl+Alt+L) a tecla principal SOZINHA não pode abrir o Launcher.
        codes = set()
    return codes


# --- combinação (modificadoras + tecla) como atalho global ------------------------------------
# (esquerda, direita) de cada modificadora, em códigos evdev; o rótulo e a ordem de exibição vêm daqui.
MODIFIER_GROUPS = (
    ("CTRL", (29, 97)),        # KEY_LEFTCTRL / KEY_RIGHTCTRL
    ("ALT", (56, 100)),        # KEY_LEFTALT / KEY_RIGHTALT
    ("SHIFT", (42, 54)),       # KEY_LEFTSHIFT / KEY_RIGHTSHIFT
    ("SUPER", (125, 126)),     # KEY_LEFTMETA / KEY_RIGHTMETA
)
_MODIFIER_OF = {code: group for group, codes in MODIFIER_GROUPS for code in codes}


# nome GDK da tecla -> qual modificadora ela é (para o retorno visual durante a captura)
MODIFIER_KEYVAL_NAMES = {
    "Control_L": "ctrl", "Control_R": "ctrl", "Alt_L": "alt", "Alt_R": "alt",
    "Shift_L": "shift", "Shift_R": "shift", "Super_L": "meta", "Super_R": "meta",
    "Meta_L": "meta", "Meta_R": "meta", "Hyper_L": "meta", "Hyper_R": "meta",
}


def is_modifier_code(code) -> bool:
    return _valid_code(code) in _MODIFIER_OF


def normalize_combo(value) -> list:
    """Lista de códigos evdev válidos e sem repetição (a ordem é preservada); inválido -> []."""
    if not isinstance(value, (list, tuple)):
        return []
    result = []
    for item in value:
        code = _valid_code(item)
        if code is None or code in result:
            continue
        result.append(code)
    return result


valid_code = _valid_code      # público: o configurador valida códigos evdev capturados


def combo_from_capture(key_code, ctrl=False, alt=False, shift=False, meta=False, extra_keys=()) -> list:
    """Combinação capturada: modificadoras seguradas (ordem CTRL, ALT, SHIFT, SUPER), as outras teclas comuns
    já seguradas (`extra_keys`, na ordem em que foram pressionadas) e por fim a tecla principal."""
    held = {"CTRL": ctrl, "ALT": alt, "SHIFT": shift, "SUPER": meta}
    codes = [codes[0] for group, codes in MODIFIER_GROUPS if held[group]]
    for extra in extra_keys or ():
        extra = _valid_code(extra)
        if extra is not None and extra not in _MODIFIER_OF and extra not in codes:
            codes.append(extra)
    key = _valid_code(key_code)
    if key is not None and key not in _MODIFIER_OF and key not in codes:
        codes.append(key)
    return codes


def combo_main_key(combo):
    """A primeira tecla que não é modificadora (None se não houver)."""
    return next((code for code in normalize_combo(combo) if code not in _MODIFIER_OF), None)


def combo_ordinary_keys(combo) -> list:
    """As teclas comuns (não modificadoras) da combinação, na ordem em que foram pressionadas."""
    return [code for code in normalize_combo(combo) if code not in _MODIFIER_OF]


MAX_COMBO_KEYS = 4        # modificadoras + teclas comuns; mais que isso é impraticável de segurar


def is_real_combo(combo) -> bool:
    """Combinação de verdade (0.12.0): ao menos duas teclas e ao menos uma delas comum.

    Vale "modificadora + tecla" (Ctrl+Alt+L) e "duas teclas comuns" (F1+F2). Só modificadoras (Ctrl+Alt)
    não vale: não há como saber quando o usuário terminou nem como disparar sem uma tecla comum.
    """
    codes = normalize_combo(combo)
    return len(codes) >= 2 and combo_main_key(codes) is not None


def validate_combo(combo):
    """Erro se `combo` não serve de atalho global; None se serve."""
    if not is_real_combo(combo):
        return _("Use at least two keys at the same time, at least one of them other than Ctrl, Alt, Shift and Super.")
    if len(normalize_combo(combo)) > MAX_COMBO_KEYS:
        return _("Use at most {count} keys in the combination.").format(count=MAX_COMBO_KEYS)
    return None


def combo_from_held(held, key_code) -> list:
    """Combinação a partir das teclas seguradas (em ordem de pressão) mais a recém-pressionada.

    Modificadoras primeiro (ordem CTRL, ALT, SHIFT, SUPER; esquerda/direita contam igual), depois as teclas
    comuns na ordem em que foram pressionadas.
    """
    codes = [code for code in normalize_combo(list(held or ()) + [key_code])]
    groups = [group for group, group_codes in MODIFIER_GROUPS if any(c in group_codes for c in codes)]
    result = [dict(MODIFIER_GROUPS)[group][0] for group in groups]
    result += [code for code in codes if code not in _MODIFIER_OF]
    return result


class CaptureState:
    """Resultado de `ComboCapture.press/release`: `kind` e a combinação até agora."""
    __slots__ = ("kind", "combo")

    def __init__(self, kind, combo):
        self.kind, self.combo = kind, list(combo)

    def __repr__(self):
        return f"CaptureState({self.kind!r}, {self.combo!r})"


class ComboCapture:
    """Captura do atalho global por teclado: o que está segurado agora decide o que fazer.

    `kind`: "modifiers" (só Ctrl/Alt/Shift/Super: espera a tecla), "single" (uma tecla comum sozinha: o
    chamador espera um instante por uma segunda tecla e, soltando-a, usa só ela) ou "combo" (pronta).
    Recebe os mesmos eventos do GTK e do evdev: repetir um evento não muda nada.
    """

    def __init__(self):
        self._held = []
        self._consumed = set()

    def mark_consumed(self):
        """Depois de tentar usar o que está segurado, soltar essas teclas não deve tentar de novo."""
        self._consumed = {c for c in self._held if c not in _MODIFIER_OF}

    @property
    def held(self):
        return list(self._held)

    def _state(self):
        ordinary = [c for c in self._held if c not in _MODIFIER_OF]
        modifiers = [c for c in self._held if c in _MODIFIER_OF]
        combo = combo_from_held(self._held[:-1], self._held[-1]) if self._held else []
        if not ordinary:
            return CaptureState("modifiers" if modifiers else "empty", combo)
        if len(ordinary) == 1 and not modifiers:
            return CaptureState("single", combo)
        return CaptureState("combo", combo)

    def press(self, code):
        code = _valid_code(code)
        if code is None:
            return None
        if code not in self._held:
            self._held.append(code)
        return self._state()

    def release(self, code):
        """Solta a tecla. Se era a única tecla comum, ainda sozinha, devolve o estado de antes ("single")."""
        code = _valid_code(code)
        if code is None or code not in self._held:
            return None
        before = self._state()
        self._held.remove(code)
        if code in self._consumed:
            self._consumed.discard(code)
            return None
        if before.kind == "single" and code not in _MODIFIER_OF:
            return before
        return None


def combo_matches(combo, pressed) -> bool:
    """True se todas as teclas da combinação estão pressionadas (Ctrl esquerdo/direito valem o mesmo)."""
    codes = normalize_combo(combo)
    pressed = set(pressed or ())
    if not codes:
        return False
    for code in codes:
        group = _MODIFIER_OF.get(code)
        if group is None:
            if code not in pressed:
                return False
        elif not pressed & set(dict(MODIFIER_GROUPS)[group]):
            return False
    return True


def combo_triggered(combo, pressed, event_code) -> bool:
    """A tecla que acabou de ser pressionada completa a combinação? (soltar/segurar não dispara de novo)"""
    codes = normalize_combo(combo)
    if not combo_matches(codes, pressed):
        return False
    event_code = _valid_code(event_code)
    if event_code is None:
        return False
    for code in codes:
        group = _MODIFIER_OF.get(code)
        if event_code == code or (group is not None and event_code in dict(MODIFIER_GROUPS)[group]):
            return True
    return False


def hotkey_label(code, name=None, ecodes=None, combo=None):
    """Rótulo exibido para o atalho global (combinação: "CTRL + ALT + L", "F1 + F2")."""
    combo = normalize_combo(combo)
    if is_real_combo(combo):
        parts = [group for group, codes in MODIFIER_GROUPS if any(c in codes for c in combo)]
        for key in combo_ordinary_keys(combo):
            if str(name or "").strip() and _valid_code(code) == key:
                parts.append(key_label(name))
            else:
                parts.append(hotkey_label(key, None, ecodes))
        return " + ".join(parts)
    name = str(name or "").strip()
    if name:
        return key_label(name)
    code = _valid_code(code)
    if code in NITRO_ALIAS_CODES:
        return _("NITRO KEY")
    if ecodes is not None and code is not None:
        value = getattr(ecodes, "KEY", {}).get(code)
        if isinstance(value, (list, tuple)):
            value = value[0] if value else None
        if value:
            return str(value).replace("KEY_", "").replace("_", " ")
    return _("KEY {code}").format(code=code) if code is not None else "—"


def evdev_code_from_hardware_keycode(hardware_keycode):
    """Código evdev a partir do keycode do X11/XKB (que é o código evdev + 8)."""
    try:
        code = int(hardware_keycode) - 8
    except (TypeError, ValueError):
        return None
    return code if 0 < code <= 0x2ff else None


def validate_global_hotkey(mapping, name):
    """Erro se `name` não pode ser o atalho global (modificadora ou já usada por uma ação do Launcher)."""
    key = canonical(name)
    if not key:
        return _("Invalid key.")
    if key in _MODIFIERS:
        return _("Modifier keys (Shift, Ctrl, Alt, Super...) cannot be used alone.")
    owner = action_for_key(mapping, key)
    if owner is not None:
        return _("This key is already used by “{action}” inside the Launcher.").format(
            action=action_label(owner))
    return None
