"""Ler, trocar e desfazer a troca das telas, contra um Muffin de mentira num barramento privado (processos reais)."""
from __future__ import annotations

import os
import shutil
import signal
import subprocess
import sys
import textwrap

import pytest

pytest.importorskip("dbus")
if shutil.which("dbus-daemon") is None:
    pytest.skip("dbus-daemon ausente no sistema", allow_module_level=True)

from fake_muffin import FAST, LAPTOP, SLOW, TV, FakeMuffin, wait_for  # noqa: E402
from system.displays import guard, muffin, rules  # noqa: E402
from system.displays.rules import EXTEND, ONLY, Arrangement  # noqa: E402
from system.displays.trial import Trial  # noqa: E402


@pytest.fixture
def screen(tmp_path, monkeypatch):
    fake = FakeMuffin(tmp_path / "muffin")
    monkeypatch.setenv("DBUS_SESSION_BUS_ADDRESS", fake.address)
    yield fake
    fake.close()


def slower(state):
    return rules.build(state, Arrangement(ONLY, LAPTOP), chosen={LAPTOP: SLOW})


class Run:
    """Uma prova em andamento e os eventos dela."""

    def __init__(self, layout=None, state=None, seconds=30.0, **safety):
        state = state or muffin.read()
        self.events = []
        self.trial = Trial(state, layout or slower(state), seconds, lambda name, detail: self.events.append((name, detail)), **safety)

    def wait(self, event):
        assert wait_for(lambda: event in [name for name, _detail in self.events]), self.events
        return self


# --- ler e aplicar ----------------------------------------------------------------------------------
def test_le_as_telas_os_modos_e_o_conjunto(screen):
    state = muffin.read()
    laptop, tv = state.monitor(LAPTOP), state.monitor(TV)
    assert (laptop.builtin, laptop.current_mode, laptop.name) == (True, FAST, f"Tela {LAPTOP}")
    assert (tv.builtin, tv.current_mode, tv.modes[0].preferred) == (False, None, True)
    assert (state.primary, state.same_scale, state.layout_mode) == (LAPTOP, True, rules.LAYOUT_PHYSICAL)


def test_aplica_no_modo_temporario_que_nao_abre_o_dialogo_do_cinnamon(screen):
    state = muffin.read()
    layout = rules.build(state, Arrangement(EXTEND))
    muffin.apply(layout, state.serial)
    assert rules.same_layout(muffin.read().layout, layout)
    assert [method for method, _layout in screen.applied] == [muffin.TEMPORARY]


def test_verificar_nao_muda_nada(screen):
    state = muffin.read()
    muffin.apply(slower(state), state.serial, muffin.VERIFY)
    assert screen.applied == []


def test_estado_vencido_recusa_e_servico_ausente_tem_nomes_diferentes(screen):
    state = muffin.read()
    with pytest.raises(muffin.DisplayError) as stale:
        muffin.apply(slower(state), state.serial + 7)
    screen.order(refuse=1)
    with pytest.raises(muffin.DisplayError) as refused:
        muffin.apply(slower(state), state.serial)
    screen.stop_service()
    with pytest.raises(muffin.DisplayError) as gone:
        muffin.read()
    assert [each.value.kind for each in (stale, refused, gone)] == [muffin.STALE, muffin.REFUSED, muffin.UNAVAILABLE]


def test_sem_barramento_e_indisponivel_e_vigiar_nao_quebra(tmp_path, monkeypatch):
    monkeypatch.setenv("DBUS_SESSION_BUS_ADDRESS", f"unix:path={tmp_path}/nada")
    with pytest.raises(muffin.DisplayError) as gone:
        muffin.read()
    assert gone.value.kind == muffin.UNAVAILABLE
    muffin.watch(lambda: None)()


def test_avisa_quando_uma_tela_e_conectada_e_para_de_avisar(screen):
    from gi.repository import GLib
    screen.order(connected=(LAPTOP,))
    seen = []
    stop = muffin.watch(lambda: seen.append(len(muffin.read().monitors)))

    def pump():
        while GLib.MainContext.default().iteration(False):
            pass
        return bool(seen)
    screen.plug(LAPTOP, TV)
    assert wait_for(pump)
    assert seen == [2]
    stop()
    screen.plug(LAPTOP)
    assert not wait_for(lambda: pump() and len(seen) > 1, seconds=0.5)


# --- a volta automática -----------------------------------------------------------------------------
def test_confirmada_fica(screen):
    run = Run().wait(guard.APPLIED)
    assert screen.mode_of(LAPTOP) == SLOW
    run.trial.keep()
    run.wait(guard.KEPT)
    assert screen.mode_of(LAPTOP) == SLOW


def test_sem_resposta_volta_sozinha(screen):
    Run(seconds=0.5).wait(guard.APPLIED).wait(guard.REVERTED)
    assert screen.mode_of(LAPTOP) == FAST


def test_voltar_nao_espera_a_contagem(screen):
    run = Run(seconds=60).wait(guard.APPLIED)
    run.trial.revert()
    run.wait(guard.REVERTED)
    assert screen.mode_of(LAPTOP) == FAST


def test_confirmar_tarde_demais_nao_diz_que_ficou(screen):
    run = Run(seconds=0.3).wait(guard.REVERTED)
    run.trial.keep()
    assert [name for name, _detail in run.events] == [guard.APPLIED, guard.REVERTED]


WINDOW = textwrap.dedent("""
    import sys, time
    sys.path.insert(0, sys.argv[1])
    from system.displays import muffin, rules
    from system.displays.trial import Trial
    state = muffin.read()
    layout = rules.build(state, rules.Arrangement(rules.ONLY, sys.argv[2]), chosen={sys.argv[2]: sys.argv[3]})
    trial = Trial(state, layout, float(sys.argv[4]), lambda name, detail: print(name, flush=True))
    time.sleep(120)
""")


def open_window(seconds):
    source = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "src")
    window = subprocess.Popen([sys.executable, "-c", WINDOW, source, LAPTOP, SLOW, str(seconds)],
                              stdout=subprocess.PIPE, text=True)
    assert window.stdout.readline().strip() == guard.APPLIED
    return window


def test_janela_morta_no_meio_da_contagem_volta(screen):
    window = open_window(60)
    assert screen.mode_of(LAPTOP) == SLOW
    window.kill()
    window.wait()
    assert wait_for(lambda: screen.mode_of(LAPTOP) == FAST)


def test_janela_travada_no_meio_da_contagem_volta(screen):
    window = open_window(1)
    window.send_signal(signal.SIGSTOP)
    try:
        assert wait_for(lambda: screen.mode_of(LAPTOP) == FAST)
    finally:
        window.kill()
        window.wait()


def test_encerrar_o_processo_da_volta_tambem_desfaz(screen):
    run = Run(seconds=60).wait(guard.APPLIED)
    run.trial._process.send_signal(signal.SIGTERM)
    run.wait(guard.REVERTED)
    assert screen.mode_of(LAPTOP) == FAST


def test_troca_recusada_nao_muda_nada_e_diz_por_que(screen):
    screen.order(refuse=1)
    assert Run().wait(guard.FAILED).events == [(guard.FAILED, f"{muffin.REFUSED}: Logical monitors not adjacent")]
    assert screen.applied == []


def test_tela_conectada_depois_da_escolha_recusa_por_estado_vencido(screen):
    state = muffin.read()
    layout = slower(state)
    screen.plug(LAPTOP)
    assert wait_for(lambda: muffin.read().serial != state.serial)
    [(event, detail)] = Run(layout, state).wait(guard.FAILED).events
    assert (event, detail.partition(": ")[0]) == (guard.FAILED, muffin.STALE)


def test_volta_recusada_uma_vez_tenta_de_novo(screen):
    run = Run(seconds=60).wait(guard.APPLIED)
    screen.order(refuse=1)
    run.trial.revert()
    run.wait(guard.REVERTED)
    assert screen.mode_of(LAPTOP) == FAST


def test_sem_confianca_no_que_havia_fica_so_a_tela_embutida(screen):
    state = muffin.read()
    muffin.apply(rules.build(state, Arrangement(EXTEND)), state.serial)
    state = muffin.read()
    safe = rules.build(state, Arrangement(ONLY, LAPTOP))
    Run(rules.build(state, Arrangement(ONLY, TV)), state, seconds=0.3, safe=safe, distrust=True).wait(guard.SAFE)
    assert (screen.mode_of(LAPTOP), screen.mode_of(TV)) == (FAST, None)
    state = muffin.read()
    Run(rules.build(state, Arrangement(EXTEND)), state, seconds=60, safe=safe, distrust=True).wait(guard.APPLIED).trial.keep()
    assert wait_for(lambda: not guard.trial_running()) and screen.mode_of(TV), "mantida, fica como a pessoa quis"


def test_se_as_telas_nao_voltam_fica_so_a_embutida(screen, monkeypatch):
    state = muffin.read()
    safe = rules.build(state, Arrangement(ONLY, LAPTOP))
    monkeypatch.setattr(guard, "restore", lambda _before: guard.STUCK)
    muffin.apply(rules.build(state, Arrangement(EXTEND)), state.serial)
    assert guard._undo(state, safe, False) == guard.SAFE
    assert screen.mode_of(TV) is None
    assert guard._undo(state, (), False) == guard.STUCK


def test_a_trava_de_quem_pediu_segue_com_a_prova_sem_ficar_solta(screen):
    run = Run(seconds=60, mark=guard.hold())
    for _look in range(20):
        assert guard.trial_running()
    run.wait(guard.APPLIED)
    assert guard.trial_running()
    run.trial.revert()
    run.wait(guard.REVERTED)
    assert not guard.trial_running()


def scales_of(layout):
    return [each[2] for each in layout]


def test_a_escala_que_o_muffin_dobra_depois_da_volta_e_pedida_de_novo(screen):
    screen.order(own_scales=True)
    run = Run(seconds=60).wait(guard.APPLIED)
    screen.order(own_scales=True, double=1)
    run.trial.revert()
    run.wait(guard.REVERTED)
    assert (screen.mode_of(LAPTOP), scales_of(screen.layout)) == (FAST, [1.0])
    assert [scales_of(layout) for _method, layout in screen.applied] == [[1.0]] * 3, "a troca, a volta e o segundo pedido"


def test_a_escala_que_o_muffin_dobra_depois_da_troca_e_pedida_de_novo_com_a_pergunta_aberta(screen):
    screen.order(own_scales=True, double=1)
    run = Run(seconds=60).wait(guard.APPLIED)
    assert wait_for(lambda: len(screen.applied) == 2)
    assert (screen.mode_of(LAPTOP), scales_of(screen.layout)) == (SLOW, [1.0])
    run.trial.keep()
    run.wait(guard.KEPT)
    assert scales_of(screen.layout) == [1.0]


def test_se_o_muffin_nao_aceita_a_escala_desiste_e_responde(screen):
    screen.order(own_scales=True)
    run = Run(seconds=60).wait(guard.APPLIED)
    screen.order(own_scales=True, double=99)
    run.trial.revert()
    run.wait(guard.REVERTED)
    assert screen.mode_of(LAPTOP) == FAST


def test_tela_anterior_desconectada_deixa_como_o_cinnamon_arrumou(screen):
    state = muffin.read()
    muffin.apply(rules.build(state, Arrangement(ONLY, TV)), state.serial)
    now = muffin.read()
    run = Run(slower(now), now, seconds=60).wait(guard.APPLIED)
    screen.plug(LAPTOP)
    run.trial.revert()
    run.wait(guard.ABANDONED)
    assert screen.mode_of(LAPTOP) == SLOW


def fake_xrandr(folder, monkeypatch, code):
    folder.mkdir()
    program = folder / "xrandr"
    program.write_text("#!/bin/sh\n"
                       f'[ "$1" = --current ] && {{ echo "{LAPTOP} connected"; echo "{TV} connected"; echo "DP-9 disconnected"; exit 0; }}\n'
                       f'echo "$@" > {folder}/called\nexit {code}\n')
    program.chmod(0o755)
    monkeypatch.setenv("PATH", f"{folder}:{os.environ['PATH']}")
    return folder / "called"


@pytest.mark.parametrize("code, event", [(0, guard.REVERTED), (1, guard.STUCK)])
def test_muffin_morto_na_volta_usa_o_xrandr(screen, tmp_path, monkeypatch, code, event):
    called = fake_xrandr(tmp_path / "bin", monkeypatch, code)
    run = Run(seconds=60).wait(guard.APPLIED)
    screen.stop_service()
    run.trial.revert()
    run.wait(event)
    assert called.read_text().split() == [
        "--output", LAPTOP, "--mode", "1920x1080", "--rate", "144.00", "--pos", "0x0",
        "--rotate", "normal", "--reflect", "normal", "--primary", "--output", TV, "--off"]


def test_o_xrandr_devolve_a_tela_de_lado_e_a_escala_dela():
    layout = (rules.Placement(0, 0, 1.0, 1, True, ((LAPTOP, FAST),)), rules.Placement(2160, 0, 2.0, 6, False, ((TV, FAST),)))
    before = rules.DisplayState(1, (), layout, rules.LAYOUT_ENLARGED, False)
    words = " ".join(guard.xrandr_command(before, [LAPTOP, TV]))
    assert "--rotate left --reflect normal --scale 2x2 --primary" in words
    assert "--rotate inverted --reflect x --scale 1x1" in words


def test_a_prova_e_vista_pelos_outros_processos_ate_terminar(screen):
    run = Run(seconds=60).wait(guard.APPLIED)
    assert guard.trial_running()
    seen = []
    run.trial._on_event = lambda name, _detail: seen.append((name, guard.trial_running()))
    run.trial.keep()
    assert wait_for(lambda: seen == [(guard.KEPT, False)]), seen


def test_a_troca_em_prova_noutra_janela_nao_vira_a_da_tela(screen, monkeypatch):
    from system.displays import scales
    from system.displays.service import DisplayService
    learned = []
    monkeypatch.setattr(scales, "remember", lambda state, learn, *_args, **_named: learned.append(learn) or state)
    seen = []
    other = DisplayService(lambda function: function())
    other.start(seen.append)
    assert wait_for(lambda: len(seen) == 1)
    run = Run(seconds=60).wait(guard.APPLIED)
    other.refresh()
    assert wait_for(lambda: len(seen) == 2)
    run.trial.revert()
    run.wait(guard.REVERTED)
    other.refresh()
    assert wait_for(lambda: len(seen) == 3)
    other.close()
    assert learned == [True, False, True]


# --- o serviço da janela ------------------------------------------------------------------------------
def test_servico_le_ao_comecar_avisa_a_mudanca_e_cala_depois_de_fechar(screen):
    from gi.repository import GLib
    from system.displays.service import DisplayService
    screen.order(connected=(LAPTOP,))
    service, seen = DisplayService(GLib.idle_add), []

    def pump():
        while GLib.MainContext.default().iteration(False):
            pass

    def until(condition):
        return wait_for(lambda: pump() or condition())
    service.start(lambda state: seen.append(len(state.monitors)))
    assert until(lambda: seen == [1])
    screen.plug(LAPTOP, TV)
    assert until(lambda: seen[-1] == 2)
    events = []
    state = muffin.read()
    trial = service.try_layout(state, slower(state), 30, lambda event, _detail: events.append(event))
    assert until(lambda: events == [guard.APPLIED])
    trial.keep()
    assert until(lambda: events == [guard.APPLIED, guard.KEPT])
    service.close()
    before = len(seen)
    service.refresh()
    assert not wait_for(lambda: pump() or len(seen) > before, seconds=0.4)


@pytest.mark.parametrize("kept", [True, False])
def test_uma_troca_em_prova_so_se_guarda_se_for_mantida(screen, tmp_path, monkeypatch, kept):
    from gi.repository import GLib
    from system.displays import scales
    from system.displays.service import DisplayService
    for name in ("scales", "modes"):
        monkeypatch.setattr(scales.paths, f"display_{name}_file", lambda name=name: tmp_path / f"{name}.json")

    def until(condition, **limit):
        return wait_for(lambda: GLib.MainContext.default().iteration(False) and False or condition(), **limit)

    def saved():
        return scales.remember(muffin.read(), learn=False).last_modes.get(muffin.read().monitor(LAPTOP).identity)
    service, seen, events = DisplayService(GLib.idle_add), [], []
    service.start(seen.append)
    assert until(lambda: saved() == FAST)
    state = muffin.read()
    trial = service.try_layout(state, slower(state), 30, lambda event, _detail: events.append(event))
    assert until(lambda: guard.APPLIED in events and seen[-1].monitor(LAPTOP).current_mode == SLOW)
    assert saved() == FAST
    trial.keep() if kept else trial.revert()
    assert until(lambda: saved() == (SLOW if kept else FAST) and len(events) == 2)
    assert not until(lambda: saved() != (SLOW if kept else FAST), seconds=0.4)
    service.close()


@pytest.mark.parametrize("kept", [True, False])
def test_so_a_troca_mantida_e_escolha_da_pessoa(screen, monkeypatch, kept):
    from system.displays import scales
    from system.displays.service import DisplayService
    learned = []
    monkeypatch.setattr(scales.Learner, "take", lambda _self, state, learn, chosen=False: learned.append((learn, chosen)) or state)
    service, seen, events = DisplayService(lambda function: function()), [], []
    service.start(seen.append)
    assert wait_for(lambda: seen)
    state = muffin.read()
    trial = service.try_layout(state, slower(state), 30, lambda event, _detail: events.append(event))
    assert wait_for(lambda: guard.APPLIED in events)
    learned.clear()
    trial.keep() if kept else trial.revert()
    assert wait_for(lambda: any(learn for learn, _chosen in learned))
    service.close()
    assert next(chosen for learn, chosen in learned if learn) == kept


def test_a_escala_de_cada_tela_fica_guardada_e_volta_com_ela(tmp_path, monkeypatch):
    from display_support import laptop, place, state, tv
    from system.displays import scales
    target = tmp_path / "pasta" / "display-scales.json"
    monkeypatch.setattr(scales.paths, "display_scales_file", lambda: target)
    modes = tmp_path / "pasta" / "display-modes.json"
    monkeypatch.setattr(scales.paths, "display_modes_file", lambda: modes)
    big, key = "3840x2160@60.0", (tv().identity, (3840, 2160))
    scales.remember(state(laptop(None), tv(big), layout=[place("HDMI-0", big, scale=2.0)]))
    alone = scales.remember(state(laptop(), layout=[place("eDP-1-1", "1920x1080@144.0")]))
    assert alone.remembered[key] == 2.0
    assert alone.remembered[laptop().identity, (1920, 1080)] == 1.0
    assert alone.last_modes == {tv().identity: big, laptop().identity: "1920x1080@144.0"}
    trying = scales.remember(state(laptop("1280x720@144.0"), layout=[place("eDP-1-1", "1280x720@144.0", scale=2.0)]), learn=False)
    assert (trying.last_modes, trying.remembered) == (alone.last_modes, alone.remembered), "uma troca em prova não se guarda"
    written = target.stat().st_mtime_ns
    scales.remember(alone)
    assert target.stat().st_mtime_ns == written, "sem novidade, não grava"
    for broken in ("{", "[]", '{"a": {"x": 1}}'):
        target.write_text(broken)
        assert scales.load() == {}
        modes.write_text(broken)
        assert scales.remember(state(laptop(None), tv(), layout=[])).last_modes == {}


# --- redefinir --------------------------------------------------------------------------------------
@pytest.fixture
def reset(screen, tmp_path, monkeypatch):
    """`reset()` devolve o motivo de não ter dado. Autorandr e arquivos de mentira."""
    from fake_autorandr import FakeAutorandr
    from system.displays import service
    (tmp_path / "home").mkdir()
    (tmp_path / "run").mkdir()
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path / "run"))
    monkeypatch.setattr(service, "lid_closed", lambda: False)
    made = FakeAutorandr(tmp_path / "autorandr", monkeypatch)
    answers = []

    def run():
        opened = service.DisplayService(lambda function, *args: function(*args))
        opened.start(lambda _state: None)
        opened.reset(answers.append)
        assert wait_for(lambda: answers)
        opened.close()
        return answers.pop()
    run.autorandr = made
    return run


def test_redefinir_deixa_so_a_tela_embutida_como_veio_e_esquece_o_resto(screen, reset):
    from system.displays import scales
    fake = reset.autorandr
    fake.add("tvpai")
    fake.add("fastpad-lg-tv")
    state = muffin.read()
    muffin.apply(rules.build(state, Arrangement(EXTEND), chosen={LAPTOP: SLOW}), state.serial)
    scales.remember(muffin.read())
    assert scales.paths.display_modes_file().exists()
    assert reset() == ""
    assert (screen.mode_of(LAPTOP), screen.mode_of(TV)) == (FAST, None)
    assert {each.name for each in fake.profiles.iterdir()} == {"tvpai", "fastpad-original"}
    assert not guard.temporary()


def test_redefinir_sem_a_tela_embutida_ou_de_tampa_fechada_nao_muda_nada(screen, reset, monkeypatch):
    from system.displays import service
    reset.autorandr.add("fastpad-lg-tv")
    before = screen.layout
    monkeypatch.setattr(service, "lid_closed", lambda: True)
    assert reset() == service.LID_CLOSED
    monkeypatch.setattr(service, "lid_closed", lambda: False)
    screen.plug(TV)
    assert wait_for(lambda: len(muffin.read().monitors) == 1)
    before = screen.layout
    assert reset() == rules.NO_BUILT_IN
    assert screen.layout == before and (reset.autorandr.profiles / "fastpad-lg-tv").exists()


def test_redefinir_com_uma_troca_em_prova_noutra_janela_nao_muda_nada(screen, reset):
    from system.displays import service
    reset.autorandr.add("fastpad-lg-tv")
    run = Run(seconds=60).wait(guard.APPLIED)
    before = screen.layout
    assert reset() == service.TRIAL_RUNNING
    assert screen.layout == before and (reset.autorandr.profiles / "fastpad-lg-tv").exists()
    run.trial.revert()
    run.wait(guard.REVERTED)
    assert reset() == ""
