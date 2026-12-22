"""Leitor único do controle (`devices/gamepad_reader.py`), sem GTK e com um controle falso."""
import os
import sys
import time
from pathlib import Path
from unittest import mock

import pytest
from evdev import ecodes

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from pad_support import FakePad, make_reader, translate  # noqa: E402

KEY, ABS = ecodes.EV_KEY, ecodes.EV_ABS
X, RY, HAT_X = ecodes.ABS_X, ecodes.ABS_RY, ecodes.ABS_HAT0X


@pytest.fixture
def reading():
    """(leitor, controle, entradas) já lendo, com a captura ativa."""
    items = []
    reader, pad = make_reader(items.append)
    reader.set_grabbed(True)
    reader.start()
    yield reader, pad, items
    reader.stop()


def wait(predicate, seconds=2.0):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if predicate():
            return True
        time.sleep(0.005)
    return False


def test_constantes_sao_as_do_evdev():
    from devices import gamepad_reader as gr
    assert (gr.EV_SYN, gr.EV_KEY, gr.EV_ABS, gr.SYN_DROPPED) == (
        ecodes.EV_SYN, ecodes.EV_KEY, ecodes.EV_ABS, ecodes.SYN_DROPPED)
    assert all(getattr(ecodes, name) == code for code, name in gr.STICK_AXES.items())
    assert (gr.HAT_AXES[0], gr.HAT_AXES[-1]) == (ecodes.ABS_HAT0X, ecodes.ABS_HAT3Y)


def test_direcional_por_eixo_so_entrega_mudanca_de_direcao():
    got = translate((ABS, HAT_X, -1), (ABS, HAT_X, -1), (ABS, HAT_X, 0), (ABS, HAT_X, 127))
    assert [(i.code, i.value) for i in got] == [(HAT_X, -1), (HAT_X, 0), (HAT_X, 1)]


def test_analogico_entrega_posicao_e_direcao():
    noise, push, center = translate((ABS, X, 300), (ABS, X, 32767), (ABS, X, 0))
    assert noise.transition is None and abs(noise.normalized) < 0.02
    assert (push.transition, push.normalized) == (1, 1.0)
    assert center.transition == 0


def feel(*samples):
    """Transições do analógico, com a calibração real do leitor, para amostras (segundos, curso de -1 a 1)."""
    items = []
    reader, _pad = make_reader(items.append)
    base = time.monotonic()
    for at, travel in samples:
        with mock.patch("devices.gamepad_reader.time.monotonic", lambda now=base + at: now):
            reader._axis(X, int(travel * 32767))
    reader.stop()
    return [item.transition for item in items if item.transition]


@pytest.mark.parametrize("peak", (0.16, 0.24, 0.35, -0.35))
def test_toque_leve_nao_move(peak):
    """Beta.7: nos logs reais a seleção andava com 16% a 24% do curso."""
    assert feel((1.0, peak / 2), (1.02, peak), (1.2, peak), (1.3, 0)) == []


def test_movimento_decidido_responde_na_mesma_leitura():
    assert feel((1.0, 0.5)) == [1]
    assert feel((1.0, -0.5)) == [-1]


def test_toques_seguidos_na_mesma_direcao_valem_todos():
    assert feel((1.0, 1), (1.08, 0), (1.14, 1), (1.22, 0), (1.28, 1)) == [1, 1, 1]


@pytest.mark.parametrize("overshoot", (0.2, 0.45, 0.7))
def test_volta_ao_centro_nao_conta_como_direcao_contraria(overshoot):
    """A mola passa do centro por um instante, logo depois de soltar."""
    assert feel((1.0, 1), (1.2, 0.1), (1.24, -overshoot), (1.27, -overshoot), (1.30, 0), (1.5, 0)) == [1]


def test_inverter_a_direcao_de_proposito_vale():
    assert feel((1.0, 1), (1.2, 0), (1.35, -1)) == [1, -1], "depois de um instante parado"
    assert feel((1.0, 1), (1.2, 0), (1.22, -1), (1.28, -1), (1.34, -1)) == [1, -1], "segurado logo após o centro"


def test_folga_entre_acionar_e_soltar_evita_repeticao_no_limite():
    assert feel((1.0, 0.5), (1.1, 0.4), (1.2, 0.5), (1.3, 0.4), (1.4, 0.5)) == [1]


def test_eixo_ou_tipo_desconhecido_e_ignorado():
    assert translate((ABS, ecodes.ABS_Z, 200), (ecodes.EV_MSC, 4, 1)) == []


def test_parado_ou_segurado_nao_repete_entrega(reading):
    _reader, pad, items = reading
    pad.move(X, 30000)
    assert wait(lambda: items)
    time.sleep(0.3)
    assert len(items) == 1


def test_sem_captura_nada_e_entregue_e_a_posicao_segurada_vale_ao_voltar(reading):
    reader, pad, items = reading
    reader.set_grabbed(False)
    pad.press(304)
    pad.move(X, 30000)
    time.sleep(0.2)
    assert items == []
    reader.set_grabbed(True)
    assert wait(lambda: items)
    assert (items[0].code, items[0].transition) == (X, 1)


def test_falha_ao_soltar_mantem_o_estado_para_tentar_de_novo():
    reader, pad = make_reader()
    assert reader.set_grabbed(True) is True
    ungrab, pad.ungrab = pad.ungrab, lambda: (_ for _ in ()).throw(OSError("falhou"))
    assert reader.set_grabbed(False) is True
    pad.ungrab = ungrab
    assert reader.set_grabbed(False) is False
    reader.stop()


def busy(pad):
    """Outro programa segura o controle: `grab` falha até chamar o que esta função devolve."""
    grab, pad.grab = pad.grab, lambda: (_ for _ in ()).throw(OSError(16, "Device or resource busy"))
    return lambda: setattr(pad, "grab", grab)


def test_captura_recusada_e_repetida_ate_o_outro_programa_soltar():
    """Log real de 2026-12-22: o Launcher soltou o controle 14 ms depois de a janela Bluetooth pedi-lo, e ela ficou
    aberta, em foco, sem responder a ele."""
    items = []
    reader, pad = make_reader(items.append)
    release = busy(pad)
    reader.start()
    try:
        assert reader.set_grabbed(True) is False
        pad.press(304)
        time.sleep(0.15)
        assert items == [] and not reader.grabbed
        release()
        assert wait(lambda: reader.grabbed) and pad.grabbed
        pad.press(305)
        assert wait(lambda: len(items) == 2)
        assert [(item.code, item.value) for item in items] == [(305, 1), (305, 0)]
    finally:
        reader.stop()


def test_captura_e_repetida_mesmo_com_o_analogico_em_movimento():
    """Sem silêncio do controle, a releitura periódica não acontece: a repetição não pode depender dela."""
    reader, pad = make_reader()
    release = busy(pad)
    reader.start()
    try:
        reader.set_grabbed(True)
        release()
        end = time.monotonic() + 0.6
        while time.monotonic() < end and not reader.grabbed:
            pad.move(X, int(time.monotonic() * 1000) % 2000)
            time.sleep(0.005)
        assert reader.grabbed
    finally:
        reader.stop()


def test_captura_atrasada_avisa_a_tela():
    from devices.gamepad_group import GamepadGroup
    pad, told = FakePad(), []
    release = busy(pad)
    group = GamepadGroup(lambda _item: None, lambda call, *args: call(*args), on_grabbed=lambda: told.append(group.grabbed))
    with mock.patch("evdev.InputDevice", lambda _path: pad):
        group.open(pad.path)
    try:
        assert group.set_grabbed(True) is False and told == []
        release()
        assert wait(lambda: told)
        assert told == [True]
    finally:
        group.stop()


def test_captura_recusada_nao_e_repetida_depois_de_a_tela_perder_o_foco():
    reader, pad = make_reader()
    release = busy(pad)
    reader.start()
    try:
        reader.set_grabbed(True)
        reader.set_grabbed(False)
        release()
        time.sleep(0.2)
        assert not reader.grabbed and pad.calls == []
    finally:
        reader.stop()


def test_desconexao_avisa_uma_vez_e_parar_depois_nao_falha(reading):
    reader, pad, _items = reading
    errors = []
    reader._on_error = errors.append
    pad.read = lambda: (_ for _ in ()).throw(OSError(19, "No such device"))
    pad.press(304)
    assert wait(lambda: errors)
    reader.stop()
    assert len(errors) == 1


def test_perda_de_eventos_do_kernel_nao_para_a_leitura(reading):
    _reader, pad, items = reading
    pad.send((ecodes.EV_SYN, ecodes.SYN_DROPPED, 0), (KEY, 304, 1))
    assert wait(lambda: items)
    assert items[0][:3] == (KEY, 304, 1)


def test_parar_e_rapido_repetivel_e_nao_vaza_descritores():
    before = len(os.listdir("/proc/self/fd"))
    for _ in range(5):
        reader, pad = make_reader()
        reader.set_grabbed(True)
        reader.start()
        started = time.monotonic()
        reader.stop()
        reader.stop()
        assert time.monotonic() - started < 0.04, "parar não espera o intervalo de releitura"
        assert pad.calls == ["grab", "ungrab", "close"]
        assert not reader._thread.is_alive()
    assert len(os.listdir("/proc/self/fd")) == before


def test_parar_sem_ter_iniciado_fecha_o_dispositivo():
    pad = FakePad()
    reader, _pad = make_reader(pad=pad)
    reader.stop()
    assert pad.calls == ["close"]
