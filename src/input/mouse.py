"""Modo mouse: do estado do controle ao que o mouse e o teclado fazem. Regras puras, sem controle, X11 nem relógio.

`pad_layout` diz qual eixo é o quê; `MouseEngine` recebe botões, eixos e o tempo decorrido e devolve movimento, rolagem
e ações a apertar ou soltar. Quem lê o controle e quem emite estão em `devices/mouse_session.py` e
`system/mouse_emitter.py`.
"""
from __future__ import annotations

import math
from typing import NamedTuple

from input.app_shortcuts import normalize_keys
from input.gamepad import normalize_pad_combo

ABS_X, ABS_Y, ABS_Z, ABS_RX, ABS_RY, ABS_RZ, ABS_GAS, ABS_BRAKE = 0, 1, 2, 3, 4, 5, 9, 10
HAT_BUTTONS = {16: (546, 547), 17: (544, 545)}      # direcional por eixo: (negativo, positivo) como botões
LT, RT, L3, R3, A, B, X, Y, HOME = 312, 313, 317, 318, 304, 305, 307, 308, 316
LEFT, RIGHT = 546, 547
LB, RB, SELECT, START = 310, 311, 314, 315

HOME_ALIASES = frozenset((HOME, 172))                 # BTN_MODE, KEY_HOMEPAGE
TOGGLE_COMBO = (HOME, Y)

# Botões do mouse no X11
LEFT_CLICK, MIDDLE_CLICK, RIGHT_CLICK, BACK, FORWARD = 1, 2, 3, 8, 9
WHEEL_UP, WHEEL_DOWN, WHEEL_LEFT, WHEEL_RIGHT = 4, 5, 6, 7

# Sensação do ponteiro e da rolagem, para o conjunto do analógico (não por eixo)
DEADZONE = 0.14
POINTER_SPEED, POINTER_CURVE = 1500.0, 2.0          # pixels por segundo no fim do curso
WHEEL_SPEED, WHEEL_CURVE = 28.0, 1.7                # passos por segundo no fim do curso
SHORTCUT_WAIT_SECONDS = 0.4                         # como nas telas (`PadShortcut.DEFER_MS`)
MAX_STEP_SECONDS = 0.05                             # um atraso do sistema não vira um salto do ponteiro
# Gatilho: aperta e solta em pontos diferentes, para não tremer no meio do curso
TRIGGER_PRESS, TRIGGER_RELEASE = 0.45, 0.30


class Action(NamedTuple):
    """O que um botão faz. `kind`: "button" (botão do mouse, segurado junto com o do controle), "keys" (combinação de
    teclas evdev), "system" (função do sistema) ou "command" (comando ou script do usuário); os três últimos, uma vez
    por aperto. "none", só nas regras por programa: o botão não faz nada ali (`NOTHING`)."""
    kind: str
    value: object


NOTHING = Action("none", "")
# Teclas de mídia, que o Cinnamon obedece também quando é o XTEST que as envia (conferido em 2026-12-22)
MUTE, VOLUME_DOWN, VOLUME_UP, NEXT_TRACK, PLAY_PAUSE, PREVIOUS_TRACK = MEDIA_ACTIONS = tuple(
    Action("keys", (code,)) for code in (113, 114, 115, 163, 164, 165))
ENTER, BACKSPACE, DELETE, ESCAPE, TAB, SPACE = (Action("keys", (code,)) for code in (28, 14, 111, 1, 15, 57))
COPY, PASTE, CUT, SELECT_ALL, UNDO = (Action("keys", (29, code)) for code in (46, 47, 45, 30, 44))     # Ctrl + C, V, X, A, Z

MINIMIZE, MAXIMIZE, CLOSE_WINDOW, NEXT_WINDOW, PREVIOUS_WINDOW, BRIGHTER, DARKER = SYSTEM_ACTIONS = (
    "minimize", "maximize", "close", "next_window", "previous_window", "brightness_up", "brightness_down")
# Trocar de janela é Alt+Tab, com o Alt segurado entre um aperto e o outro (`devices/mouse_session.py`)
ALT_KEY = 56
SWITCH_KEYS = {NEXT_WINDOW: (15,), PREVIOUS_WINDOW: (42, 15)}       # Tab; Shift+Tab
MOUSE_BUTTONS = (LEFT_CLICK, MIDDLE_CLICK, RIGHT_CLICK, BACK, FORWARD)
# Os botões que podem receber uma função, na ordem da tela. O HOME, que começa os atalhos, só age solto sozinho e não entra em
# combinação de regra.
ASSIGNABLE = (RT, LT, RB, LB, A, B, X, Y, LEFT, RIGHT, 544, 545, L3, R3, SELECT, START, HOME)
DEFAULT_ACTIONS = {
    RT: Action("button", LEFT_CLICK),
    LT: Action("button", RIGHT_CLICK),
    LEFT: Action("button", BACK),
    RIGHT: Action("button", FORWARD),
    R3: Action("keys", (56, 62)),                   # Alt+F4
    L3: Action("system", MINIMIZE),
    RB: Action("system", NEXT_WINDOW),
    LB: Action("system", PREVIOUS_WINDOW),
    SELECT: COPY,
    START: PASTE,
    A: ENTER,
    X: BACKSPACE,
    B: UNDO,
    Y: ENTER,
    HOME: Action("button", MIDDLE_CLICK),
}

# Limites das velocidades, em % da normal. "DPI" e velocidade são a mesma coisa para um analógico.
MIN_SPEED, MAX_SPEED = 25, 300


class Rule(NamedTuple):
    """Funções próprias num programa (a classe da janela, WM_CLASS) e, se `title` não for vazio, só nas janelas com esse
    trecho no título. Botão fora de `actions` fica com a função normal. Além de um botão, a chave pode ser uma combinação
    (LB, A): com os primeiros segurados, apertar o último faz a função."""
    program: str
    title: str
    actions: dict

    def fits(self, program, title) -> bool:
        return self.program.casefold() == program.casefold() and self.title.casefold() in title.casefold()


DEFAULT_RULES = (Rule("firefox", "YouTube", {(LB, A): PLAY_PAUSE}),)


class MouseSettings(NamedTuple):
    """O que o usuário ajusta, já normalizado."""
    actions: dict = DEFAULT_ACTIONS
    pointer_speed: int = 100
    scroll_speed: int = 100
    rules: tuple = ()
    shortcuts: tuple = ()           # conjuntos de botões que podem ser o começo de um atalho (`MouseEngine.tick`)


def rule_for(rules, program, title):
    """A regra que vale nesta janela, ou None: a que tem trecho do título vence; entre iguais, a primeira."""
    fitting = [rule for rule in rules if rule.fits(program, title)]
    return next((rule for rule in fitting if rule.title), fitting[0] if fitting else None)


def normalize_speed(value) -> int:
    try:
        return max(MIN_SPEED, min(MAX_SPEED, int(value)))
    except (TypeError, ValueError, OverflowError):
        return 100


def normalize_combo(value) -> list:
    """Combinação que liga e desliga: 2 a 4 botões com o HOME entre eles; outra coisa vira [] (HOME + Y).

    O HOME é obrigatório porque é ele que suspende as funções: sem ele, desligar com L3 + R3 minimizaria e fecharia."""
    combo = normalize_pad_combo(value)
    return combo if HOME_ALIASES & set(combo) else []


def toggle_combo(config) -> tuple:
    return tuple(normalize_combo(config.get("mouse_pad_combo"))) or TOGGLE_COMBO


def _action(raw):
    """A ação gravada, ou None se não for válida."""
    if not isinstance(raw, dict):
        return None
    kind, value = raw.get("kind"), raw.get("value")
    if kind == "button" and value in MOUSE_BUTTONS or kind == "system" and value in SYSTEM_ACTIONS:
        return Action(kind, value)
    if kind == "none":
        return NOTHING
    if kind == "keys":
        keys = tuple(normalize_keys(value))
        return Action(kind, keys) if keys else None
    if kind == "command" and isinstance(value, str) and value.strip():
        return Action(kind, value.strip())
    return None


def actions_from_json(raw) -> dict:
    """Mapa gravado -> {botão: Action}. O que não é um mapa vale o padrão; num mapa, botão ausente não faz nada."""
    if not isinstance(raw, dict):
        return dict(DEFAULT_ACTIONS)
    return {code: action for code, action in _actions(raw).items() if action != NOTHING}


def with_new_defaults(raw):
    """Mapa gravado por uma versão sem X, B e Y nas funções iniciais (até a 1.1.1). Se ele ainda é o inicial de então, ninguém
    o personalizou: vale o de agora. Outro mapa fica como está."""
    before = {code: action for code, action in DEFAULT_ACTIONS.items() if code not in (A, X, B, Y, HOME)}
    return actions_to_json(DEFAULT_ACTIONS) if actions_from_json(raw) == before else raw


def with_default(raw, code):
    """Mapa gravado antes de o botão ter função inicial (HOME no formato 16, A no 17): recebe-a, se não tiver outra. O vazio
    fica vazio."""
    return {**actions_to_json({code: DEFAULT_ACTIONS[code]}), **raw} if isinstance(raw, dict) and raw else raw


def _actions(raw) -> dict:
    found = ((code, _action(raw.get(str(code)))) for code in ASSIGNABLE)
    return {code: action for code, action in found if action is not None}


def _rule_actions(raw) -> dict:
    """Como `_actions`, e as combinações ("310+304")."""
    combos = {}
    for key, value in raw.items():
        parts = str(key).split("+")
        combo = normalize_rule_combo([int(part) for part in parts if part.isdecimal()])
        action = _action(value)
        if combo and len(combo) == len(parts) and action is not None:
            combos[combo] = action
    return {**combos, **_actions(raw)}


def normalize_rule_combo(codes) -> tuple:
    """Combinação de uma regra: 2 a 4 botões diferentes que possam ter função, na ordem; outra coisa vira ()."""
    good = 2 <= len(codes) <= 4 and len(set(codes)) == len(codes) and set(codes) <= set(ASSIGNABLE) - {HOME}
    return tuple(codes) if good else ()


def _json_key(code) -> str:
    return "+".join(map(str, code)) if isinstance(code, tuple) else str(code)


def actions_to_json(actions) -> dict:
    return {_json_key(code): {"kind": action.kind, "value": list(action.value) if action.kind == "keys" else action.value}
            for code, action in actions.items()}


def rules_from_json(raw) -> tuple:
    """Lista gravada -> regras. O que não é uma lista vale as iniciais; uma lista vazia é de quem as removeu."""
    if not isinstance(raw, list):
        return DEFAULT_RULES
    rules = []
    for item in raw:
        if not isinstance(item, dict):
            continue
        program, title, actions = item.get("program"), item.get("title"), item.get("actions")
        if isinstance(program, str) and program.strip():
            rules.append(Rule(program.strip(), title.strip() if isinstance(title, str) else "",
                              _rule_actions(actions if isinstance(actions, dict) else {})))
    return tuple(rules)


def rules_to_json(rules) -> list:
    return [{"program": rule.program, "title": rule.title, "actions": actions_to_json(rule.actions)} for rule in rules]


def settings_for(config, fingerprint="") -> MouseSettings:
    """Os ajustes para um controle: o mapa dele ou, sem um, o geral."""
    profile = (config.get("mouse_profiles") or {}).get(fingerprint)
    return MouseSettings(actions_from_json(config.get("mouse_actions") if profile is None else profile),
                         normalize_speed(config.get("mouse_pointer_speed")),
                         normalize_speed(config.get("mouse_scroll_speed")),
                         rules_from_json(config.get("mouse_rules")))


class PadLayout(NamedTuple):
    pointer: tuple                  # eixos (x, y) do analógico esquerdo; vazio se não há
    wheel: tuple                    # eixos (x, y) do direito
    triggers: dict                  # eixo -> botão (LT ou RT)


def pad_layout(axes) -> PadLayout:
    """O papel de cada eixo, pelos eixos que o controle tem.

    Z e RZ são os gatilhos nos controles com RX/RY, e o analógico direito nos que não os têm. GAS e BRAKE, quando
    existem, são sempre os gatilhos. O gatilho que não tem eixo é lido como botão."""
    axes = set(axes)
    pointer = (ABS_X, ABS_Y) if {ABS_X, ABS_Y} <= axes else ()
    has_pedals = {ABS_GAS, ABS_BRAKE} <= axes
    if {ABS_RX, ABS_RY} <= axes:
        wheel = (ABS_RX, ABS_RY)
    elif {ABS_Z, ABS_RZ} <= axes:
        wheel = (ABS_Z, ABS_RZ)
    else:
        wheel = ()
    if has_pedals:
        triggers = {ABS_BRAKE: LT, ABS_GAS: RT}
    elif {ABS_Z, ABS_RZ} <= axes and wheel != (ABS_Z, ABS_RZ):
        triggers = {ABS_Z: LT, ABS_RZ: RT}
    else:
        triggers = {}
    return PadLayout(pointer, wheel, triggers)


def stick_vector(x, y, deadzone=DEADZONE, curve=POINTER_CURVE) -> tuple:
    """Direção e intensidade (0 a 1) de um analógico, medidas no círculo: a velocidade é a mesma em qualquer direção."""
    size = math.hypot(x, y)
    if size <= deadzone:
        return 0.0, 0.0
    strength = ((min(size, 1.0) - deadzone) / (1.0 - deadzone)) ** curve
    return x / size * strength, y / size * strength


class PointerMotion:
    """Pixels inteiros a cada passo; a fração que sobra vale para o próximo, senão o movimento lento não anda."""

    def __init__(self, speed=100):
        self._speed = POINTER_SPEED * speed / 100
        self._rest = [0.0, 0.0]

    def step(self, x, y, seconds) -> tuple:
        vector = stick_vector(x, y)
        if vector == (0.0, 0.0):
            self._rest = [0.0, 0.0]
            return 0, 0
        moved = []
        for index, part in enumerate(vector):
            total = self._rest[index] + part * self._speed * seconds
            whole = int(total)
            self._rest[index] = total - whole
            moved.append(whole)
        return tuple(moved)


def wheel_travel(x, y, seconds, speed=100) -> tuple:
    """Passos da roda (fração) em cada eixo para o tempo decorrido. Só o eixo mais inclinado rola; o centro dá (0, 0)."""
    x, y = stick_vector(x, y, curve=WHEEL_CURVE)
    distance = WHEEL_SPEED * speed / 100 * seconds
    return (x * distance, 0.0) if abs(x) > abs(y) else (0.0, y * distance)


class WheelClicks:
    """Fração de passo -> cliques inteiros da roda, para onde não há rolagem suave. O primeiro sai na hora."""

    def __init__(self):
        self._direction = None
        self._rest = 0.0

    def add(self, x, y) -> list:
        if not x and not y:
            self._direction = None
            return []
        value, buttons = (x, (WHEEL_LEFT, WHEEL_RIGHT)) if x else (y, (WHEEL_UP, WHEEL_DOWN))
        button = buttons[value > 0]
        if button != self._direction:
            self._direction, self._rest = button, 1.0
        self._rest += abs(value)
        steps = int(self._rest)
        self._rest -= steps
        return [button] * steps


class WheelUnits:
    """Fração de passo -> unidades de 1/120 de passo (a rolagem de alta resolução do Linux), sem perder a sobra."""
    PER_STEP = 120

    def __init__(self):
        self._rest = [0.0, 0.0]

    def add(self, x, y) -> tuple:
        if not x and not y:
            self._rest = [0.0, 0.0]
            return 0, 0
        units = []
        for index, part in enumerate((x, y)):
            total = self._rest[index] + part * self.PER_STEP
            whole = int(total)
            self._rest[index] = total - whole
            units.append(whole)
        return tuple(units)


class MouseEngine:
    """Estado do controle no modo mouse. `ranges`: eixo -> (mínimo, máximo). `focused_window()`: (programa, título) da
    janela em foco, ou None se não der para saber; só é chamada ao apertar um botão que alguma regra muda.

    `key`, `axis`, `tick` e `release_all` devolvem a lista de (ação, apertar?) a emitir, na ordem.

    O botão que pode ser o começo de um atalho (`settings.shortcuts`) só age quando é solto ou passa do tempo de
    `tick` sem o atalho se completar; senão, abrir o Launcher por L3 + R3 minimizaria uma janela e fecharia outra. O que se segura numa combinação da
    regra em foco só age ao ser solto, e se nenhum outro botão foi apertado enquanto isso. O HOME, que começa os
    atalhos, também."""

    def __init__(self, ranges, home_codes=(HOME,), settings=MouseSettings(), focused_window=lambda: None):
        self.layout = pad_layout(ranges)
        self.actions = settings.actions
        self._rules = settings.rules
        self._ruled = {code for rule in settings.rules for each in rule.actions
                       for code in (each if isinstance(each, tuple) else (each,))}
        self._focused_window = focused_window
        self.homes = frozenset(home_codes)
        self._ranges = dict(ranges)
        self._sticks = {code: 0.0 for code in (*self.layout.pointer, *self.layout.wheel)}
        self._triggers = {}             # eixo -> apertado?; sem entrada, ainda não foi visto solto
        self._hats = {}
        self._down = set()              # botões fisicamente apertados
        self._home_alone = False        # HOME apertado, e nenhum outro botão desde então
        self._acting = {}               # botão do controle -> ação segurada
        self._shortcuts = settings.shortcuts
        self._waiting = {}              # botão que espera um atalho -> quando começou; None até o próximo `tick`
        self._pointer, self._scroll_speed = PointerMotion(settings.pointer_speed), settings.scroll_speed

    # --- entradas
    def key(self, code, pressed) -> list:
        """Botão do controle. O gatilho que tem eixo é lido só por ele: muitos controles mandam os dois."""
        if code in self.layout.triggers.values():
            return []
        return self._button(code, pressed)

    def axis(self, code, value) -> list:
        if code in self._sticks:
            low, high = self._ranges[code]
            middle, half = (low + high) / 2, max((high - low) / 2, 1)
            self._sticks[code] = max(-1.0, min(1.0, (value - middle) / half))
            return []
        if code in self.layout.triggers:
            return self._trigger(code, value)
        if code in HAT_BUTTONS:
            return self._hat(code, value)
        return []

    def tick(self, now) -> list:
        """O tempo passou: os botões que esperaram demais por um atalho agem, e ficam segurados."""
        due = []
        for code, since in self._waiting.items():
            if since is None:
                self._waiting[code] = now
            elif now - since >= SHORTCUT_WAIT_SECONDS:
                due.append(code)
        return [each for code in due for each in self._act(code)]

    def ignore_until_released(self, codes):
        """Botões já apertados quando o modo começou: não agem, e a soltura deles também não."""
        self._down.update(codes)

    def step(self, seconds) -> tuple:
        """(dx, dy, (passos da roda na horizontal, na vertical)) para o tempo decorrido."""
        seconds = max(0.0, min(seconds, MAX_STEP_SECONDS))
        dx, dy = self._pointer.step(*self._stick(self.layout.pointer), seconds)
        return dx, dy, wheel_travel(*self._stick(self.layout.wheel), seconds, self._scroll_speed)

    def release_all(self) -> list:
        self._waiting.clear()
        self._home_alone = False
        released = [each for code in list(self._acting) for each in self._end(code)]
        return released

    @property
    def at_rest(self) -> bool:
        """Analógicos no centro e gatilhos soltos."""
        return not self.moving and not any(self._triggers.values()) \
            and len(self._triggers) == len(self.layout.triggers)

    @property
    def moving(self) -> bool:
        """Algum analógico fora do centro: há o que mover a cada passo."""
        return any(math.hypot(*self._stick(axes)) > DEADZONE for axes in (self.layout.pointer, self.layout.wheel))

    # --- por dentro
    def _stick(self, axes) -> tuple:
        return tuple(self._sticks[code] for code in axes) or (0.0, 0.0)

    def _trigger(self, axis, value) -> list:
        low, high = self._ranges[axis]
        pull = (value - low) / max(high - low, 1)           # o repouso é o mínimo do eixo, não o valor na abertura
        before = self._triggers.get(axis)
        if before is None:
            if pull < TRIGGER_RELEASE:                      # apertado ao conectar: só vale depois de solto
                self._triggers[axis] = False
            return []
        now = pull > TRIGGER_RELEASE if before else pull >= TRIGGER_PRESS
        self._triggers[axis] = now
        return self._button(self.layout.triggers[axis], now) if now != before else []

    def _hat(self, code, value) -> list:
        now = None if not value else HAT_BUTTONS[code][value > 0]
        before = self._hats.get(code)
        if now == before:
            return []
        self._hats[code] = now
        return (self._button(before, False) if before else []) + (self._button(now, True) if now else [])

    def _button(self, code, pressed) -> list:
        if not pressed:
            self._down.discard(code)
            if code in self.homes:
                return self._release_home()
            return (self._act(code) if code in self._waiting else []) + self._end(code)
        if code in self._down:
            return []
        suppressed = bool(self._down & self.homes)          # HOME segurado: é combinação, não ação
        self._down.add(code)
        self._home_alone = code in self.homes and self._down <= self.homes     # um controle pode mandar dois códigos de HOME
        if code in self.homes or any(code in combo and combo <= self._down for combo in self._shortcuts):
            self._waiting.clear()                           # era um atalho: nenhum dos botões dele age
            return []
        if suppressed:
            return []
        # O segurado para uma combinação foi usado com outro botão: solto, não age mais (ela ainda pode se completar).
        self._waiting = {held: since for held, since in self._waiting.items() if since != math.inf}
        changes = self._rule_now(code)
        combos = [combo for combo in changes if isinstance(combo, tuple)]
        done = max((combo for combo in combos if combo[-1] == code and self._down.issuperset(combo)), key=len, default=None)
        if done:
            for held in done:
                self._waiting.pop(held, None)               # era da combinação: a função dele não age
            return self._press(code, changes[done])
        if any(code in combo[:-1] for combo in combos):
            self._waiting[code] = math.inf                  # nunca passa do tempo em `tick`
            return []
        if any(code in combo for combo in self._shortcuts):
            self._waiting[code] = None
            return []
        return [each for waiting in list(self._waiting) for each in self._act(waiting)] \
            + self._press(code, changes.get(code, self.actions.get(code)))

    def _release_home(self) -> list:
        if not self._home_alone or self._down & self.homes:
            return []
        self._home_alone = False
        return self._act(HOME) + self._end(HOME)

    def _act(self, code) -> list:
        self._waiting.pop(code, None)
        return self._press(code, self._rule_now(code).get(code, self.actions.get(code)))

    def _press(self, code, action) -> list:
        """Começa a função; quem a termina é a soltura de `code`, mesmo que o foco mude antes."""
        if action is None or action == NOTHING:
            return []
        held = action in self._acting.values()
        self._acting[code] = action
        return [] if held and action.kind == "button" else [(action, True)]

    def _rule_now(self, code) -> dict:
        """O que a regra da janela em foco muda; {} se nenhuma cita o botão."""
        window = self._focused_window() if code in self._ruled else None
        rule = rule_for(self._rules, *window) if window else None
        return rule.actions if rule is not None else {}

    def _end(self, code) -> list:
        action = self._acting.pop(code, None)
        if action is None or action in self._acting.values():       # outro botão ainda segura a mesma ação
            return []
        return [(action, False)]
