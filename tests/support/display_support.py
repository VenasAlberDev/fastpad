"""Telas de mentira para os testes de monitores."""
from __future__ import annotations

from dataclasses import replace

from modules.tv_contract import Settings
from system.displays.rules import DisplayState, Mode, Monitor, Placement
from system.displays.tv_service import TvState


def mode(width, height, rate=60.0, **extra):
    return Mode(id=f"{width}x{height}@{rate}", width=width, height=height, rate=rate, **extra)


def laptop(current="1920x1080@144.0", connector="eDP-1-1"):
    return Monitor(connector, "CMN", "0x175c", "0", "Built-in", (
        mode(1920, 1080, 144.0, preferred=True, scales=(1.0, 2.0)), mode(1920, 1080, 60.02, scales=(1.0, 2.0)),
        mode(1280, 720, 144.0), mode(1024, 768, 144.0), mode(1024, 768, 72.0, interlaced=True)),
        builtin=True, current_mode=current)


def tv(current=None, connector="HDMI-0"):
    return Monitor(connector, "GSM", "LG TV", "1", "LG TV", (
        mode(3840, 2160, 60.0, preferred=True, scale=2.0, scales=(1.0, 2.0, 3.0)), mode(3840, 2160, 30.0, scales=(1.0, 2.0)),
        mode(1920, 1080, 60.0, scales=(1.0, 2.0)), mode(1920, 1080, 59.94, scales=(1.0, 2.0)), mode(1280, 720, 60.0)),
        current_mode=current)


def place(connector, mode_id, x=0, y=0, scale=1.0, primary=True, transform=0):
    return Placement(x, y, scale, transform, primary, ((connector, mode_id),))


def state(*monitors, layout, serial=1, **extra):
    return DisplayState(serial, tuple(monitors), tuple(layout), **extra)


def laptop_only(*others, **extra):
    """O notebook ligado e as outras telas conectadas, mas apagadas."""
    return state(laptop(), *others, layout=[place("eDP-1-1", "1920x1080@144.0")], **extra)


class FakeTrial:
    """Uma troca em prova que só responde quando o teste manda."""

    def __init__(self, service, layout, on_event):
        self.service, self.layout, self.on_event, self.asked = service, layout, on_event, []

    def keep(self):
        self.asked.append("keep")
        self.service.settle(self, "kept")

    def revert(self):
        self.asked.append("revert")
        self.service.settle(self, "reverted")


class FakeDisplayService:
    """O `DisplayService` em memória: nada fala com o sistema, e tudo responde na hora."""

    def __init__(self, state, profiles=None):
        """`profiles`: os do autorandr; None = ele não está instalado."""
        self.profiles, self.error = profiles, ""
        self.saved, self.remembered = [], 0
        self.state = state
        self.trials, self.closed = [], False
        self.listener = None

    def start(self, listener):
        self.listener = listener
        self.refresh()

    def refresh(self):
        if not self.closed:
            self.listener(self.state)

    def close(self):
        self.closed = True

    safe = ()                                # o conjunto só com a tela embutida

    def latest(self, _state):
        return self.state

    def safe_layout(self, _state):
        return self.safe

    def try_layout(self, _state, layout, _seconds, on_event, **safety):
        if safety.get("mark"):
            safety["mark"].close()
        self.safety = safety
        self.trials.append(FakeTrial(self, layout, on_event))
        return self.trials[-1]

    def remember(self, on_done):
        self.remembered += 1
        on_done(self.error)

    def has_profiles(self):
        return self.profiles is not None

    def read_profiles(self, on_done):
        on_done(() if self.error else tuple(self.profiles), self.error)

    def keep_in_profile(self, wanted, on_done):
        from system.displays import autorandr
        if self.error:
            on_done(None, self.error)
            return
        last = autorandr.remembered(self.profiles)
        saved = last is None or not last.current or autorandr.is_own(last.name)
        name = last.name if last else ""
        if saved:
            name = autorandr.own_name(wanted, self.profiles)
            self.saved.append(name)
            others = [replace(each, current=False) for each in self.profiles if each.name != name]
            self.profiles = [autorandr.Profile(name, True, True), *others]
        on_done((name, saved), "")

    # automação
    running, scripts, blocked = True, (), ()

    def automation_running(self):
        return self.running

    def script_problem(self, script):
        """`scripts`: os caminhos que existem; `blocked`: os que não têm a permissão de executar."""
        return "missing" if script not in (*self.scripts, *self.blocked) else "refused" if script in self.blocked else ""

    # a seção das configurações
    own_scale = False                        # None: o sistema não tem a opção

    def read_own_scale(self, on_done):
        on_done(self.own_scale)

    def set_own_scale(self, enabled, on_done):
        if not self.error:
            self.own_scale = enabled
        on_done(self.error)

    resets = 0

    def reset(self, on_done):
        if not self.error:
            self.resets += 1
        on_done(self.error)

    def settle(self, trial, event, detail=""):
        """Como a prova terminou; mantida, o conjunto passa a ser o dela."""
        if self.closed:
            return
        if event == "kept":
            self.show(trial.layout)
        trial.on_event(event, detail)

    def show(self, layout):
        modes = dict(output for each in layout for output in each.outputs)
        monitors = tuple(replace(each, current_mode=modes.get(each.connector)) for each in self.state.monitors)
        self.state = replace(self.state, serial=self.state.serial + 1, monitors=monitors, layout=layout)


class FakeTvService:
    """O `TvService` em memória: `hosts` são as TVs da rede; `code`, o que a TV mostra ("" = aceita-se nela)."""

    def __init__(self, paired=False, settings=Settings(), *, hosts=("10.0.0.2",), code="12345678", can_copy=False,
                 brand="LG", copy_from="lgtv"):
        self.state = TvState(paired, "LG TV SSCR2" if paired else "", settings, can_copy, brand, copy_from, len(code))
        self.hosts, self.code, self.error = list(hosts), code, ""
        self.asked, self.saved, self.canceled, self.closed = [], [], 0, False

    def read(self, state):
        monitors = state.monitors if state is not None else ()
        return replace(self.state, connected=next((each.identity for each in monitors if each.connector.startswith("HDMI")), ""))

    def save(self, settings):
        if not self.error:
            self.saved.append(settings)
            self.state = replace(self.state, settings=settings)
        return self.error

    def copy(self):
        if self.state.can_copy:
            self.state = replace(self.state, paired=True, name="LG TV SSCR2")
        return self.state.can_copy

    def find(self, on_done):
        on_done(self.hosts, self.error)

    def start_pairing(self, host, on_done):
        self.asked.append(host)
        on_done(bool(self.code), self.error)

    def finish_pairing(self, code, on_done):
        self.asked.append(code)
        if code == self.code:
            self.state = replace(self.state, paired=True, name="LG TV SSCR2")
        on_done("" if code == self.code else "refused")

    def cancel(self):
        self.canceled += 1

    def close(self):
        self.closed = True
