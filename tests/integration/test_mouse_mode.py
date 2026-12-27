"""Modo mouse no serviço: o laço de verdade do monitor (`watch_controller`), com controle e emissor falsos."""
import os
import sys
import tempfile
import threading
import time
from pathlib import Path
from unittest import mock

import pytest
from evdev import AbsInfo, ecodes

pytestmark = pytest.mark.slow   # laço real do monitor, com esperas

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
_TMP = tempfile.TemporaryDirectory(prefix="mouse-mode-test-")
os.environ["HOME"] = _TMP.name
os.environ.setdefault("XDG_RUNTIME_DIR", _TMP.name)

import monitor_main as cl  # noqa: E402
from config_support import sample_config, write_config  # noqa: E402
from input.mouse import POINTER_SPEED, WHEEL_SPEED, Action  # noqa: E402
from launcher import monitor as launcher_monitor  # noqa: E402
from pad_support import FakePad  # noqa: E402
from system import mouse_mode  # noqa: E402

cl.initialize_runtime_dependencies()
KEY, ABS, SYN = ecodes.EV_KEY, ecodes.EV_ABS, ecodes.EV_SYN
A, Y, SELECT, START, HOME, L3, R3 = 304, 308, 314, 315, 316, 317, 318
KEY_HOMEPAGE, RT = 172, 313
LB, RB, ALT, TAB, SHIFT = 310, 311, 56, 15, 42
AXES = {0: (0, 255), 1: (0, 255), 2: (0, 255), 3: (0, 255), 4: (0, 255), 5: (0, 255)}
RT_AXIS = 5


class MousePad(FakePad):
    """Como o DualShock 4: analógicos com o centro em 128 e gatilhos em Z/RZ com o repouso em 0."""

    def __init__(self, path="/dev/input/event-falso"):
        super().__init__(path, AXES)
        self.values.update({0: 128, 1: 128, 3: 128, 4: 128})
        self.held = set()
        self.grab_fails = False

    def capabilities(self, **_kwargs):
        return {KEY: [A], ABS: [(code, self.absinfo(code)) for code in self.values]}

    def absinfo(self, code):
        super().absinfo(code)
        return AbsInfo(self.values[code], *AXES[code], 0, 0, 0)

    def active_keys(self):
        if self.closed:
            raise OSError("controle desconectado")
        return list(self.held)

    def grab(self):
        if self.grab_fails:
            raise OSError("ocupado")
        super().grab()

    def key(self, code, value):
        (self.held.add if value else self.held.discard)(code)
        self.send((KEY, code, value))

    def chord(self, *codes):
        """Como uma mão: o monitor confere o estado real do controle a cada botão, e entre um aperto e o seguinte há
        pelo menos 0,3 s (os mais rápidos do registro real levaram 0,5 s)."""
        time.sleep(max(0.0, getattr(self, "last_chord", 0.0) + 0.3 - time.monotonic()))
        self.last_chord = time.monotonic()
        for code, value in [(code, 1) for code in codes] + [(code, 0) for code in reversed(codes)]:
            self.key(code, value)
            time.sleep(0.02)


class FakeEmitter:
    def __init__(self):
        self.calls, self.moved, self.closed, self.held = [], [0, 0], 0, set()
        self.scrolled = [0.0, 0.0]
        self.fail = False

    def move(self, dx, dy):
        if self.fail:
            raise RuntimeError("servidor X recusou")
        self.moved[0] += dx
        self.moved[1] += dy

    def button(self, code, pressed):
        self.calls.append((code, pressed))
        (self.held.add if pressed else self.held.discard)(code)

    def key(self, code, pressed):
        self.calls.append(("key", code, pressed))
        (self.held.add if pressed else self.held.discard)(("key", code))

    def scroll(self, x, y):
        self.scrolled[0] += x
        self.scrolled[1] += y

    def tap_keys(self, codes):
        self.calls.append(("keys", tuple(codes)))

    def close(self):
        self.closed += 1
        self.held.clear()


class FakeWindows:
    """A janela em foco que o teste escolhe, no lugar da leitura do X11."""
    focus, fails, opened, closed = None, False, 0, 0

    def __call__(self):
        self.opened += 1
        return self

    def focused(self):
        if self.fails:
            raise RuntimeError("sem servidor X")
        return self.focus

    def close(self):
        self.closed += 1


class Service:
    """O monitor com os controles falsos de `pads` e o que ele pediu: avisos, telas abertas, ações do sistema."""

    def __init__(self, *pads):
        self.pads = {pad.path: pad for pad in pads}
        self.emitters, self.notices, self.opened, self.system = [], [], [], []
        self.screen_open = False
        self.windows = FakeWindows()
        self.launcher = object.__new__(launcher_monitor.ControllerLauncher)
        self.launcher.fastpad_screen_open = lambda: self.screen_open
        self.launcher.run_mouse_action = lambda action: self.system.append(tuple(action))
        self.stop = threading.Event()
        self.threads = [threading.Thread(target=self.launcher.watch_controller, daemon=True,
                                         args=(path, {}, "serial:FAKE", self.stop)) for path in self.pads]

    def idle_add(self, function, *args):
        if function is launcher_monitor.show_mouse_notice:
            self.notices.append(args[0])
        else:
            self.opened.append(function.__name__)

    def make_emitter(self):
        self.emitters.append(FakeEmitter())
        return self.emitters[-1]

    def __enter__(self):
        self.patches = [
            mock.patch.object(cl.evdev, "InputDevice", self.pads.__getitem__),
            mock.patch.object(launcher_monitor.GLib, "idle_add", self.idle_add),
            mock.patch.object(launcher_monitor, "XTestEmitter", self.make_emitter),
            mock.patch.object(launcher_monitor, "WindowReader", self.windows)]
        for patch in self.patches:
            patch.start()
        for thread in self.threads:
            thread.start()
        wait(lambda: len(self.launcher.mouse_sessions) == len(self.pads))
        return self

    def __exit__(self, *_exc):
        self.stop.set()
        for thread in self.threads:
            thread.join(2)
        for patch in self.patches:
            patch.stop()

    @property
    def emitter(self):
        return self.emitters[-1]


def wait(predicate, seconds=2.0):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if predicate():
            return
        time.sleep(0.003)
    raise AssertionError("a condição não chegou a tempo")


@pytest.fixture
def config():
    write_config(sample_config())


@pytest.fixture
def service(config):
    with Service(MousePad()) as made:
        yield made


def pad_of(service):
    return next(iter(service.pads.values()))


def turn_on(service, pad=None, home=HOME):
    pad = pad or pad_of(service)
    count = service.notices.count("on")
    pad.chord(home, Y)
    wait(lambda: service.notices.count("on") == count + 1)
    return pad


@pytest.mark.parametrize("home", (HOME, KEY_HOMEPAGE))
def test_home_y_liga_e_desliga(service, home):
    pad = turn_on(service, home=home)
    assert pad.grabbed
    pad.chord(home, Y)
    wait(lambda: not pad.grabbed)
    assert service.notices == ["on", "off"] and service.emitter.closed == 1 and service.opened == []


def bouncing_chord(pad, gap=0.012):
    """HOME + Y com o contato do Y tremendo: fecha, abre e fecha de novo, como no registro real (2 a 16 ms)."""
    pad.key(HOME, 1)
    time.sleep(0.02)
    for value in (1, 0, 1):
        pad.key(Y, value)
        time.sleep(gap)
    pad.key(Y, 0)
    time.sleep(0.02)
    pad.key(HOME, 0)


def test_botao_que_treme_conta_como_um_aperto_so(service):
    pad = pad_of(service)
    bouncing_chord(pad)
    wait(lambda: pad.grabbed)
    time.sleep(0.3)
    bouncing_chord(pad)
    wait(lambda: not pad.grabbed)
    time.sleep(0.3)
    assert not pad.grabbed and service.notices == ["on", "off"]


def test_captura_so_depois_de_soltar_a_combinacao(service):
    pad = pad_of(service)
    pad.key(HOME, 1)
    time.sleep(0.02)
    pad.key(Y, 1)
    time.sleep(0.02)
    pad.key(Y, 0)
    time.sleep(0.15)
    assert not pad.grabbed, "o jogo ainda precisa ver o HOME ser solto"
    pad.key(HOME, 0)
    wait(lambda: pad.grabbed)


def test_analogico_inclinado_adia_a_captura(service):
    """O jogo ficaria com a última posição do analógico para sempre: espera ele voltar ao centro."""
    pad = pad_of(service)
    pad.move(0, 255)
    pad.chord(HOME, Y)
    time.sleep(0.15)
    assert not pad.grabbed
    pad.move(0, 128)
    wait(lambda: pad.grabbed)


def test_ao_desligar_o_controle_so_volta_depois_de_solto(service):
    pad = turn_on(service)
    time.sleep(0.3)                 # um aperto novo, e não o contato tremendo
    pad.key(HOME, 1)
    time.sleep(0.02)
    pad.key(Y, 1)
    time.sleep(0.02)
    wait(lambda: service.notices[-1] == "off")
    time.sleep(0.1)
    assert pad.grabbed and service.emitter.closed == 1, "nada mais é emitido, mas o jogo não vê a combinação"
    pad.key(Y, 0)
    pad.key(HOME, 0)
    wait(lambda: not pad.grabbed)


@pytest.mark.parametrize("interval", (0.001, 0.004, 0.008, None))
def test_ponteiro_continuo_com_qualquer_ritmo_de_eventos(service, interval):
    """Defeito da primeira implementação: com eventos seguidos, o ponteiro parava."""
    pad = turn_on(service)
    pad.move(0, 255)
    started, before = time.monotonic(), service.emitter.moved[0]
    while time.monotonic() - started < 0.5:
        if interval:
            pad.send((ABS, 0, 254 + int(time.monotonic() * 1000) % 2), (SYN, 0, 0))
        time.sleep(interval or 0.05)
    moved, elapsed = service.emitter.moved[0] - before, time.monotonic() - started
    assert moved == pytest.approx(POINTER_SPEED * elapsed, rel=0.2)
    pad.move(0, 128)
    time.sleep(0.05)
    still = service.emitter.moved[0]
    time.sleep(0.05)
    assert service.emitter.moved[0] == still, "solto, para"


def test_ponteiro_e_rolagem_andam_em_todo_quadro_da_tela(service):
    """Numa tela de 144 Hz, um passo de 8 ms deixava 1 quadro em 7 sem movimento: o ponteiro parecia agarrar."""
    pad = turn_on(service)
    steps, move = [], service.emitter.move
    service.emitter.move = lambda dx, dy: (steps.append(time.monotonic()), move(dx, dy))
    pad.move(0, 255)
    pad.move(4, 255)
    time.sleep(0.6)
    gaps = sorted(after - before for before, after in zip(steps, steps[1:]) if before > steps[-1] - 0.5)
    assert gaps[len(gaps) // 2] < 1 / 144 / 2, "ao menos dois passos por quadro"
    assert service.emitter.scrolled[1] == pytest.approx(WHEEL_SPEED * (steps[-1] - steps[0]), rel=0.25)


def test_parado_nao_gasta_processador(service):
    turn_on(service)
    steps, move = [], service.emitter.move
    service.emitter.move = lambda dx, dy: (steps.append((dx, dy)), move(dx, dy))
    time.sleep(0.4)
    assert len(steps) < 40 and set(steps) <= {(0, 0)}


def test_segurar_mover_e_soltar_arrasta(service):
    pad = turn_on(service)
    pad.send((KEY, RT, 1), (ABS, RT_AXIS, 255))
    wait(lambda: service.emitter.held == {1})
    pad.move(0, 255)
    wait(lambda: service.emitter.moved[0] > 50)
    assert service.emitter.calls == [(1, True)], "um clique só, e o botão continua apertado"
    pad.send((ABS, RT_AXIS, 0), (KEY, RT, 0))
    wait(lambda: service.emitter.calls == [(1, True), (1, False)])


def test_funcoes_uma_vez_por_aperto(service):
    pad = turn_on(service)
    pad.key(R3, 1)
    for _ in range(5):
        pad.send((KEY, R3, 2))
    pad.key(R3, 0)
    pad.chord(L3)
    wait(lambda: service.system == [("system", "minimize")])
    assert service.emitter.calls == [("keys", (56, 62))]


def test_select_copia_e_start_cola(service):
    pad = turn_on(service)
    pad.chord(SELECT)
    pad.chord(START)
    wait(lambda: service.emitter.calls == [("keys", (29, 46)), ("keys", (29, 47))])


def test_x_apaga_e_b_desfaz(service):
    turn_on(service)
    pad_of(service).chord(307)
    pad_of(service).chord(305)
    wait(lambda: service.emitter.calls == [("keys", (14,)), ("keys", (29, 44))])


def test_rb_e_lb_andam_na_mesma_lista_de_janelas(service):
    """O Alt fica apertado entre os apertos; solto, o gerenciador ativa a janela escolhida."""
    pad = turn_on(service)
    pad.chord(RB)
    pad.chord(RB)
    pad.chord(LB)
    steps = [("key", ALT, True), ("keys", (TAB,)), ("key", ALT, True), ("keys", (TAB,)),
             ("key", ALT, True), ("keys", (SHIFT, TAB))]
    wait(lambda: service.emitter.calls == steps)
    time.sleep(0.2)
    assert service.emitter.held == {("key", ALT)}, "a lista do Cinnamon só aparece depois de 0,1 s"
    wait(lambda: service.emitter.calls == [*steps, ("key", ALT, False)])
    assert service.system == []


def test_segurar_rb_mantem_a_lista_aberta(service):
    pad = turn_on(service)
    pad.key(RB, 1)
    time.sleep(0.9)
    assert service.emitter.held == {("key", ALT)}
    pad.key(RB, 0)
    wait(lambda: not service.emitter.held)


def test_clicar_trocando_de_janela_solta_o_alt_antes(service):
    pad = turn_on(service)
    pad.chord(LB)
    pad.move(RT_AXIS, 255)
    wait(lambda: service.emitter.calls[-2:] == [("key", ALT, False), (1, True)])


def test_desligar_trocando_de_janela_solta_o_alt(service):
    pad = turn_on(service)
    pad.key(RB, 1)
    wait(lambda: service.emitter.held)
    service.launcher.stop_mouse_mode()
    assert not service.emitter.held and service.emitter.closed == 1


def test_atalho_do_launcher_continua_valendo(service):
    pad = turn_on(service)
    pad.chord(HOME, SELECT, START)
    wait(lambda: service.opened == ["open_from_global_shortcut"])


def with_config(**changes):
    data = sample_config()
    app_shortcut = changes.pop("app_shortcut", None)
    if app_shortcut:
        data["applications"][0]["shortcut_buttons"] = list(app_shortcut)
    data.update(changes)
    write_config(data)
    return Service(MousePad())


def test_atalho_de_aplicativo_gravado_antes_do_modo_mouse_continua_valendo(config):
    """HOME + Y era livre até a 1.0.0; quem o deu a um aplicativo não pode perdê-lo para o modo mouse."""
    for shortcut in ((HOME, Y), (HOME, Y, A)):
        with with_config(app_shortcut=shortcut) as service:
            pad = pad_of(service)
            pad.chord(*shortcut)
            wait(lambda: service.opened == ["open_app_from_shortcut"])
            time.sleep(0.1)
            assert not pad.grabbed and service.notices == []


def test_abrir_aplicativo_pelo_atalho_devolve_o_controle(service):
    pad = turn_on(service)
    service.launcher.last_app_shortcut = (None, 0.0)
    service.launcher.active_prompt = None
    with mock.patch.object(launcher_monitor.app_actions, "open_or_bring_to_front"), \
            mock.patch.object(launcher_monitor, "config_window_is_open", return_value=False):
        service.launcher.open_app_from_shortcut({"name": "Jogo", "command": "jogo"})
    assert not pad.grabbed and not service.launcher.mouse_sessions[pad.path].wanted


def test_atalho_do_launcher_sem_home_nao_mexe_nas_janelas(config):
    with with_config(launcher_pad_combo=[L3, R3]) as service:
        pad = turn_on(service)
        pad.chord(L3, R3)
        wait(lambda: service.opened == ["open_from_global_shortcut"])
        time.sleep(0.1)
        assert service.system == [] and service.emitter.calls == []


def test_desligar_com_o_y_chegando_antes_do_home_nao_aperta_enter(service):
    """No registro real de 2026-12-25, os dois desligamentos chegaram nesta ordem."""
    pad = turn_on(service)
    pad.chord(Y, HOME)
    wait(lambda: not pad.grabbed)
    assert service.notices == ["on", "off"] and service.emitter.calls == []


def test_home_sozinho_e_o_clique_do_meio_e_nos_atalhos_nao_clica(service):
    pad = turn_on(service)
    pad.chord(HOME)
    wait(lambda: service.emitter.calls == [(2, True), (2, False)])
    pad.chord(HOME, Y)
    wait(lambda: not pad.grabbed)
    assert len(service.emitter.calls) == 2 and not service.emitter.held


def test_y_sozinho_continua_sendo_enter(service):
    pad = turn_on(service)
    pad.key(Y, 1)
    pad.key(Y, 0)
    wait(lambda: service.emitter.calls == [("keys", (28,))])


def test_atalho_de_aplicativo_com_o_home_por_ultimo_nao_dispara_a_funcao_do_botao(config):
    with with_config(app_shortcut=(HOME, L3)) as service:
        pad = turn_on(service)
        pad.chord(L3, HOME)
        wait(lambda: service.opened == ["open_app_from_shortcut"])
        time.sleep(0.1)
        assert service.system == [] and service.emitter.calls == []


@pytest.mark.parametrize("moment", ("ao criar o emissor", "ao capturar", "ao decidir religar"))
def test_desligar_enquanto_o_modo_liga_desliga_de_verdade(service, moment):
    """O pedido vem de outra thread, no meio do caminho: o modo ficava ligado, e o jogo aberto, sem o controle."""
    pad = pad_of(service)
    session = service.launcher.mouse_sessions[pad.path]
    asked = []

    def ask():
        if not asked:
            thread = threading.Thread(target=service.launcher.stop_mouse_mode)
            thread.start()                  # antes de anotá-la: o teste a espera assim que a vê
            asked.append(thread)
            time.sleep(0.05)                # o pedido chega antes de o passo terminar

    if moment == "ao decidir religar":      # suspenso por uma tela, que fecha no instante do pedido
        turn_on(service, pad)
        service.screen_open = True
        wait(lambda: session.state == "off")
        is_blocked = session._is_blocked
        def closing():
            blocked = is_blocked()
            if not blocked:
                ask()
            return blocked
        session._is_blocked = closing
        service.screen_open = False
    else:
        name = "_make_emitter" if moment == "ao criar o emissor" else "_ignore_held_buttons"
        step = getattr(session, name)
        def asking():
            ask()
            return step()
        setattr(session, name, asking)
        pad.chord(HOME, Y)
    wait(lambda: asked)
    asked[0].join(2)
    time.sleep(0.6)                         # não religa: desligado, a sessão confere a cada 0,25 s
    assert not pad.grabbed and not session.wanted and mouse_mode.active_device() == ""


def test_suspender_enquanto_o_modo_liga_o_deixa_voltar(service):
    """Uma tela que abre no meio do caminho só o suspende."""
    pad = pad_of(service)
    session = service.launcher.mouse_sessions[pad.path]
    make, asked = session._make_emitter, []

    def asking():
        if not asked:
            asked.append(threading.Thread(target=session.stop, kwargs={"suspend": True}))
            service.screen_open = True
            asked[0].start()
            time.sleep(0.05)
        return make()
    session._make_emitter = asking
    pad.chord(HOME, Y)
    wait(lambda: asked and not asked[0].is_alive() and session.state == "off")
    assert not pad.grabbed
    service.screen_open = False
    wait(lambda: pad.grabbed)


def test_abrir_uma_tela_solta_tudo_antes(service):
    pad = turn_on(service)
    pad.move(RT_AXIS, 255)
    wait(lambda: service.emitter.held == {1})
    service.launcher.stop_mouse_mode()
    assert not pad.grabbed and service.emitter.closed == 1 and not service.emitter.held


def test_tela_aberta_em_outro_processo_suspende_e_o_modo_volta(service):
    pad = turn_on(service)
    service.screen_open = True
    wait(lambda: not pad.grabbed, 0.5)
    time.sleep(0.4)
    assert not pad.grabbed and mouse_mode.active_device() == pad.path, "o Launcher o mostra ligado"
    service.screen_open = False
    wait(lambda: pad.grabbed)
    wait(lambda: service.notices == ["on", "on"])


def test_ligar_e_desligar_o_modo_soam_uma_vez_e_voltar_dele_nao(service):
    played = []
    with mock.patch.object(launcher_monitor.PLAYER, "play", played.append):
        pad = turn_on(service)
        assert played == ["mouse_on"]
        service.screen_open = True
        wait(lambda: not pad.grabbed)
        service.screen_open = False
        wait(lambda: service.notices == ["on", "on"])
        pad.chord(HOME, Y)
        wait(lambda: mouse_mode.active_device() == "")
        wait(lambda: len(played) > 1)
    assert played == ["mouse_on", "mouse_off"], "voltar da suspensão não soa"


def test_desligado_para_abrir_um_aplicativo_nao_soa_por_cima(service):
    pad = turn_on(service)
    with mock.patch.object(launcher_monitor.PLAYER, "play") as play:
        service.launcher.stop_mouse_mode()
        wait(lambda: not pad.grabbed)
    play.assert_not_called()


def test_o_modo_que_nao_liga_ou_para_por_erro_soa_como_erro(service):
    """Pelo botão, o Launcher fecha calado, à espera do som do modo: sem este, a falha só aparecia no aviso."""
    for event, expected in (("busy", ["error"]), ("failed", ["error"]), ("lost", []), ("on", [])):
        played = []
        with mock.patch.object(launcher_monitor.PLAYER, "play", played.append):
            service.launcher.mouse_notice(event, "")
        assert played == expected, event


def test_com_uma_tela_aberta_a_combinacao_so_avisa(service):
    pad = pad_of(service)
    service.screen_open = True
    pad.chord(HOME, Y)
    wait(lambda: service.notices == ["blocked"])
    service.screen_open = False
    time.sleep(0.4)
    assert not pad.grabbed, "não liga sozinho depois"


def test_suspenso_ao_abrir_uma_tela_deste_processo(service):
    pad = turn_on(service)
    service.screen_open = True
    service.launcher.stop_mouse_mode(suspend=True)
    assert not pad.grabbed and service.emitter.closed == 1
    service.screen_open = False
    wait(lambda: pad.grabbed)


def test_pedido_do_launcher_liga_so_quando_ele_fecha_e_desliga_na_hora(service):
    pad = pad_of(service)
    service.screen_open = True
    mouse_mode.request(pad.path)
    service.launcher.on_mouse_request()
    time.sleep(0.4)
    assert not pad.grabbed
    service.screen_open = False
    wait(lambda: pad.grabbed)
    assert mouse_mode.take_request() is None, "o pedido só vale uma vez"
    service.launcher.on_mouse_request()
    assert pad.grabbed
    service.screen_open = True
    wait(lambda: not pad.grabbed)
    mouse_mode.request("")
    service.launcher.on_mouse_request()
    assert mouse_mode.active_device() == ""
    service.screen_open = False
    time.sleep(0.4)
    assert not pad.grabbed


def test_estado_acompanha_a_combinacao(service):
    pad = turn_on(service)
    assert mouse_mode.active_device() == pad.path
    pad.chord(HOME, Y)
    wait(lambda: mouse_mode.active_device() == "")


def test_ajustes_gravados_valem_na_proxima_vez_que_liga(config):
    write_config({**sample_config(), "mouse_pad_combo": [HOME, SELECT], "mouse_pointer_speed": 50, "mouse_profiles": {
        "serial:FAKE": {str(A): {"kind": "command", "value": "~/meu.sh"}}}})
    pad = MousePad()
    with Service(pad) as service:
        pad.chord(HOME, Y)
        time.sleep(0.1)
        assert not pad.grabbed, "a combinação padrão foi trocada"
        pad.chord(HOME, SELECT)
        wait(lambda: service.notices == ["on"])
        pad.chord(A)
        pad.chord(R3)
        wait(lambda: service.system == [("command", "~/meu.sh")])
        assert service.emitter.calls == []
        pad.move(0, 255)
        started, before = time.monotonic(), service.emitter.moved[0]
        time.sleep(0.4)
        moved = service.emitter.moved[0] - before
        assert moved == pytest.approx(POINTER_SPEED / 2 * (time.monotonic() - started), rel=0.2)


def test_lb_e_a_pausam_o_youtube_e_noutra_janela_volta_a_funcao_normal(config):
    write_config({**sample_config(), "mouse_actions": {str(A): {"kind": "keys", "value": [28]}}})
    with Service(MousePad()) as service:
        pad = pad_of(service)
        turn_on(service)
        service.windows.focus = ("firefox", "Vídeo - YouTube — Mozilla Firefox")
        pad.chord(LB, A)
        service.windows.focus = ("firefox", "Notícias — Mozilla Firefox")
        pad.chord(A)
        service.windows.focus, service.windows.fails = ("firefox", "YouTube"), True
        pad.chord(A)
        wait(lambda: len(service.emitter.calls) == 3)
        assert service.emitter.calls == [("keys", (164,)), ("keys", (28,)), ("keys", (28,))]
        service.windows.fails = False
        pad.chord(A)
        pad.chord(HOME, Y)
        wait(lambda: service.windows.closed == service.windows.opened == 2)


def test_comando_lento_ou_com_erro_nao_para_quem_chama(tmp_path, caplog):
    done = tmp_path / "feito"
    script = tmp_path / "meu script.sh"
    script.write_text(f"#!/bin/sh\nsleep 0.3\necho \"$1\" > '{done}'\nexit 3\n")
    script.chmod(0o755)
    run = launcher_monitor.ControllerLauncher.run_mouse_action
    started = time.monotonic()
    run(Action("command", f"'{script}' 'a b'"))
    run(Action("command", "/nao/existe"))
    run(Action("command", "aspas 'abertas"))
    assert time.monotonic() - started < 0.2
    wait(lambda: "ended with code 3" in caplog.text and caplog.text.count("could not start") == 2)
    assert done.read_text() == "a b\n"


def test_desconectar_solta_tudo_e_avisa(service):
    pad = turn_on(service)
    pad.move(RT_AXIS, 255)
    wait(lambda: service.emitter.held == {1})
    with mock.patch.object(pad, "read", side_effect=OSError("sem dispositivo")):
        pad.send((SYN, 0, 0))
        wait(lambda: service.notices == ["on", "lost"])
    assert service.emitter.closed == 1 and service.launcher.mouse_sessions == {}


def test_falha_do_emissor_desliga_solta_e_nao_religa(service):
    pad = turn_on(service)
    service.emitter.fail = True
    wait(lambda: service.notices == ["on", "failed"])
    assert not pad.grabbed and service.emitter.closed == 1
    turn_on(service)


def test_sem_xtest_ou_sem_captura_o_modo_nao_liga(service):
    pad = pad_of(service)
    with mock.patch.object(launcher_monitor, "XTestEmitter", side_effect=RuntimeError("sem XTEST")):
        service.launcher.mouse_sessions[pad.path]._make_emitter = launcher_monitor.XTestEmitter
        pad.chord(HOME, Y)
        wait(lambda: service.notices == ["failed"])
    assert not pad.grabbed
    service.launcher.mouse_sessions[pad.path]._make_emitter = service.make_emitter
    pad.grab_fails = True
    pad.chord(HOME, Y)
    wait(lambda: service.notices == ["failed", "busy"])
    assert service.emitter.closed == 1


def test_eventos_perdidos_soltam_o_que_estava_apertado(service):
    pad = turn_on(service)
    pad.move(RT_AXIS, 255)
    wait(lambda: service.emitter.held == {1})
    pad.values[RT_AXIS] = 0
    pad.send((SYN, 3, 0))
    wait(lambda: not service.emitter.held)
    pad.move(RT_AXIS, 255)
    wait(lambda: service.emitter.held == {1})


def test_desligado_eventos_de_analogico_nao_leem_a_configuracao(service):
    pad = pad_of(service)
    with mock.patch.object(launcher_monitor.STORE, "load", wraps=launcher_monitor.STORE.load) as load:
        for value in range(200):
            pad.move(0, value)
        time.sleep(0.2)
        assert load.call_count == 0
        pad.chord(A)
        wait(lambda: load.call_count == 2)
    assert service.emitters == []


def test_outro_controle_assume_e_o_espelho_nao_conta(config):
    first, second = MousePad("/dev/input/event-1"), MousePad("/dev/input/event-2")
    with Service(first, second) as service:
        first.chord(HOME, Y)
        time.sleep(0.03)
        second.chord(HOME, Y)
        wait(lambda: first.grabbed)
        time.sleep(0.3)
        assert first.grabbed and not second.grabbed, "o espelho (Steam Input) repetiu a mesma combinação"
        turn_on(service, second)
        assert second.grabbed and not first.grabbed


def test_botoes_de_brilho_mudam_o_brilho():
    called = []
    with mock.patch.object(launcher_monitor.brightness, "up", lambda: called.append("up") or True), \
            mock.patch.object(launcher_monitor.brightness, "down", lambda: called.append("down") or True):
        launcher_monitor.ControllerLauncher.run_mouse_action(Action("system", "brightness_up"))
        launcher_monitor.ControllerLauncher.run_mouse_action(Action("system", "brightness_down"))
        wait(lambda: sorted(called) == ["down", "up"])
