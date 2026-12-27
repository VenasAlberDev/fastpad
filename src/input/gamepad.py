"""Shared, direction-latched analogue input handling for FastPad.

An axis must return to its neutral zone and remain there briefly before the
opposite direction can be accepted. This prevents a spring-returning stick
from being interpreted as a deliberate movement in the opposite direction.
"""
from __future__ import annotations

import time

MAX_PAD_COMBO = 4         # botões do atalho global do controle; mais que isso é impraticável de segurar


def normalize_pad_combo(value) -> list:
    """Atalho global livre do controle (0.12.0): 2 a 4 códigos evdev de botões (0..0x2ff), sem repetição.

    Qualquer coisa diferente disso vira [] (= o padrão HOME + SELECT + START). Um botão só nunca vale: qualquer
    toque nele abriria o Launcher no meio do jogo.
    """
    if not isinstance(value, (list, tuple)):
        return []
    codes = []
    for item in value:
        try:
            code = int(item)
        except (TypeError, ValueError):
            continue
        if 0 <= code <= 0x2ff and code not in codes:
            codes.append(code)
    return codes if 2 <= len(codes) <= MAX_PAD_COMBO else []


def pad_combo_pressed(combo, pressed, home_codes=()) -> bool:
    """True se todos os botões da combinação estão pressionados.

    `home_codes` são os apelidos do botão HOME (BTN_MODE, KEY_HOMEPAGE): qualquer um vale pelo HOME configurado.
    """
    codes = list(combo or ())
    if not codes:
        return False
    pressed = set(pressed or ())
    aliases = set(home_codes or ())
    for code in codes:
        if code in pressed:
            continue
        if code in aliases and pressed & aliases:
            continue
        return False
    return True


class PadShortcut:
    """Atalho global do controle visto por uma tela ABERTA, que captura o controle só para si.

    `press` diz o que fazer com o botão recém-apertado: FIRE, o atalho se completou; HOLD, faz parte dele
    e não age sozinho; DEFER, START ou SELECT, que só agem se o atalho não se completar logo; FREE, vale
    normalmente.
    """

    FREE, DEFER, HOLD, FIRE = "free", "defer", "hold", "fire"
    DEFER_MS = 400
    HOME_ALIASES = frozenset((316, 172))        # BTN_MODE, KEY_HOMEPAGE

    def __init__(self):
        self.reset()

    def reset(self) -> None:
        """Esquece os botões segurados: sem o foco, a tela não vê quando são soltos."""
        self.held = set()

    def release(self, code: int) -> None:
        self.held.discard(code)

    def press(self, code: int, mapping: dict, combo=()) -> str:
        homes = self.HOME_ALIASES | {mapping["home"]}
        menu = {mapping["start"], mapping["select"]}
        combo = normalize_pad_combo(combo) or [mapping["home"], mapping["select"], mapping["start"]]
        members = set(combo)
        if members & homes:
            members |= homes
        self.held.add(code)
        if code not in members:
            return self.FREE
        if pad_combo_pressed(combo, self.held, homes):
            return self.FIRE
        if code in menu:
            return self.DEFER
        return self.HOLD if code in homes or len(self.held & members) > 1 else self.FREE


CENTRE_SEEN_SECONDS = 0.015


def leading_axis(code, values) -> bool:
    """O eixo `code` é o que o analógico dele mais empurra? A diagonal não anda nos dois. `values`: {eixo: posição}."""
    other = {0: 1, 1: 0, 3: 4, 4: 3}.get(code)          # ABS_X e ABS_Y; ABS_RX e ABS_RY
    return abs(values.get(code, 0.0)) >= abs(values.get(other, 0.0))


class AxisLatch:
    """Convert an absolute joystick axis into deliberate -1/0/+1 transitions.

    ``update`` returns -1 or +1 only when a new direction is accepted, 0 when
    an active direction is released, and None when no state transition occurs.
    A fresh opposite direction is accepted only after observing the neutral
    zone briefly for ``rearm_seconds`` and holding the candidate beyond the
    activation threshold for ``candidate_seconds``. The short re-arm interval
    avoids requiring a second stick stroke when changing direction.
    ``opposite_seconds`` is the same interval for the direction contrary to the
    last one: a released spring overshoots the centre for an instant. A push
    past ``deliberate`` skips that interval when the stick was seen resting in
    the neutral zone (``CENTRE_SEEN_SECONDS``) or once it has been held for
    ``deliberate_seconds``: some springs reach the opposite end, but they cross
    the centre at once and stay there for less than that.
    """

    def __init__(
        self,
        minimum: int,
        maximum: int,
        flat: int = 0,
        initial_value: int | None = None,
        activation: float = 0.24,
        release: float = 0.11,
        rearm_seconds: float = 0.045,
        candidate_seconds: float = 0.095,
        opposite_seconds: float | None = None,
        deliberate: float | None = None,
        deliberate_seconds: float = 0.04,
    ):
        self.minimum = float(minimum)
        self.maximum = float(maximum)
        self.midpoint = (self.minimum + self.maximum) / 2.0
        half_span = max((self.maximum - self.minimum) / 2.0, 1.0)
        self.center = self.midpoint
        if initial_value is not None:
            initial_offset = (float(initial_value) - self.midpoint) / half_span
            # Use the live value as the physical origin only when it looks like
            # a resting stick. If held while the dialog opens, retain the
            # advertised range midpoint and wait for a neutral return.
            if abs(initial_offset) <= 0.14:
                self.center = float(initial_value)
        self.flat = max(float(flat or 0), 0.0)
        self.activation = max(activation, min(0.34, self.flat / half_span * 1.8))
        self.release = min(release, self.activation * 0.55)
        self.rearm_seconds = rearm_seconds
        self.candidate_seconds = candidate_seconds
        self.opposite_seconds = rearm_seconds if opposite_seconds is None else opposite_seconds
        self.deliberate = float("inf") if deliberate is None else deliberate
        self.deliberate_seconds = deliberate_seconds
        self.deliberate_since = None
        self.neutral_left = None    # first sample out of the neutral zone
        self.direction = 0
        self.last_direction = 0
        self.peak = 0.0             # maior curso da última direção aceita; só para o log
        initial_is_neutral = initial_value is None or abs(self.normalize(initial_value)) <= self.release
        # The device has already been sitting at rest while the prompt opens;
        # pre-qualify that initial neutral period so the first intentional move
        # does not need an artificial 200 ms pause after the dialog appears.
        self.neutral_since = (
            time.monotonic() - self.rearm_seconds if initial_is_neutral else None
        )
        self.candidate_direction = 0
        self.candidate_since = None
        self.last_normalized = 0.0

    def normalize(self, value: int | float) -> float:
        value = float(value)
        if value >= self.center:
            span = max(self.maximum - self.center, 1.0)
        else:
            span = max(self.center - self.minimum, 1.0)
        return max(-1.0, min(1.0, (value - self.center) / span))

    def _rearm_interval(self, candidate: int) -> float:
        return self.opposite_seconds if candidate == -self.last_direction else self.rearm_seconds

    def _accept(self, candidate: int, normalized: float) -> int:
        self.direction = self.last_direction = candidate
        self.deliberate_since = None
        self.peak = abs(normalized)
        self.neutral_since = None
        self.candidate_direction = 0
        self.candidate_since = None
        return candidate

    def update(self, value: int | float, now: float | None = None) -> int | None:
        """Return a direction transition, or None when there is no new action."""
        now = time.monotonic() if now is None else now
        normalized = self.normalize(value)
        self.last_normalized = normalized

        if abs(normalized) <= self.release:
            self.neutral_left = None
        elif self.neutral_left is None:
            self.neutral_left = now

        # Checked before looking at this sample: a full push may be silent until the one that releases it.
        if self.deliberate_since is not None and now - self.deliberate_since >= self.deliberate_seconds:
            return self._accept(-self.last_direction, normalized)
        if abs(normalized) >= self.deliberate and normalized * self.last_direction < 0 \
                and self.direction != -self.last_direction and (self.direction or self.neutral_since is not None):
            if self.direction == 0 and self.neutral_left - self.neutral_since >= CENTRE_SEEN_SECONDS:
                return self._accept(-self.last_direction, normalized)
            if self.deliberate_since is None:
                self.deliberate_since = now
        else:
            self.deliberate_since = None

        # A held direction remains latched until the stick is physically near
        # its origin. Crossing directly into the opposite half without a
        # sampled neutral interval is deliberately ignored.
        if self.direction != 0:
            self.peak = max(self.peak, abs(normalized))
            if abs(normalized) <= self.release:
                self.direction = 0
                self.neutral_since = now
                self.candidate_direction = 0
                self.candidate_since = None
                return 0
            return None

        if abs(normalized) <= self.release:
            if self.neutral_since is None:
                self.neutral_since = now
            self.candidate_direction = 0
            self.candidate_since = None
            return None

        candidate = -1 if normalized < -self.activation else 1 if normalized > self.activation else 0
        if candidate == 0 or self.neutral_since is None:
            self.candidate_direction = 0
            self.candidate_since = None
            return None

        if candidate != self.candidate_direction:
            # Fast-navigation mode emits on the threshold-crossing sample as
            # soon as the stick has had a clean neutral/re-arm interval.
            if self.candidate_seconds <= 0:
                neutral_age = now - self.neutral_since
                if neutral_age >= self._rearm_interval(candidate):
                    return self._accept(candidate, normalized)
            self.candidate_direction = candidate
            self.candidate_since = now
            return None

        neutral_age = now - self.neutral_since
        candidate_age = now - (self.candidate_since if self.candidate_since is not None else now)
        if neutral_age < self._rearm_interval(candidate):
            return None
        # A zero candidate window is the responsive-navigation mode: once a
        # fresh deflection crosses the activation threshold after neutral, emit
        # immediately. The neutral/re-arm guard above still rejects spring-back
        # overshoot immediately following the previous direction.
        if self.candidate_seconds > 0 and candidate_age < self.candidate_seconds:
            return None

        return self._accept(candidate, normalized)

    def describe(self) -> str:
        return (
            f"center={self.center:.1f} normalized={self.last_normalized:+.3f} "
            f"activation={self.activation:.3f} release={self.release:.3f} "
            f"direction={self.direction} candidate={self.candidate_direction} peak={self.peak:.3f}"
        )


class AxisPush:
    """What one push of a stick axis did, for the log: also the ones that caused nothing, which leave no transition."""

    WORTH_LOGGING = 0.30        # below the activation: a weak push is one of the reasons to be ignored

    def __init__(self, release: float):
        self.release = release
        self._clear()

    def _clear(self):
        self.started = self.accepted_at = None
        self.peak = 0.0
        self.samples = 0

    def _finish(self, now: float) -> tuple | None:
        done = None
        if self.started is not None and abs(self.peak) >= self.WORTH_LOGGING:
            waited = None if self.accepted_at is None else (self.accepted_at - self.started) * 1000
            done = (self.peak, (now - self.started) * 1000, self.samples, waited)
        self._clear()
        return done

    def update(self, normalized: float, transition: int | None, now: float) -> tuple | None:
        """Follow one sample; returns the push that ended in it, if any: peak, milliseconds, samples and the
        milliseconds until it was accepted (None: ignored)."""
        neutral = abs(normalized) <= self.release
        done = None
        if neutral or normalized * self.peak < 0:
            if neutral and transition and self.started is not None:
                self.accepted_at = now          # accepted by the very sample that released it
            done = self._finish(now)
        if not neutral:
            if self.started is None:
                self.started = now
            self.samples += 1
            if abs(normalized) > abs(self.peak):
                self.peak = normalized
            if transition and self.accepted_at is None:
                self.accepted_at = now
        return done


def right_stick_scroll_speed(normalized: float, deadzone: float = 0.075, pixels_per_frame: float = 13.0) -> float:
    """Map the right stick Y axis to a smooth, dead-zoned scroll speed."""
    value = max(-1.0, min(1.0, float(normalized)))
    if abs(value) <= deadzone:
        return 0.0
    scaled = (abs(value) - deadzone) / (1.0 - deadzone)
    return (1.0 if value > 0 else -1.0) * scaled * pixels_per_frame


def set_exclusive_device_grab(device, enabled: bool) -> bool:
    """Acquire/release an evdev exclusive grab, returning whether it succeeded."""
    if device is None:
        return False
    operation = getattr(device, "grab" if enabled else "ungrab", None)
    if not callable(operation):
        return False
    try:
        operation()
    except (OSError, PermissionError, AttributeError):
        return False
    return True
