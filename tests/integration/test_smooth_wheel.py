"""A roda virtual do modo mouse: o que vai para o kernel, sem criar o dispositivo (isso é de tests/hardware)."""
from unittest import mock

import pytest
from evdev import ecodes

from system import mouse_emitter


@pytest.fixture
def wheel():
    with mock.patch.object(mouse_emitter, "UInput") as device:
        made = mouse_emitter.SmoothWheel()
        made.sent = lambda code: [call.args[2] for call in device.return_value.write.call_args_list if call.args[1] == code]
        made.syns = device.return_value.syn
        yield made


def test_rola_aos_poucos_e_o_passo_inteiro_acompanha(wheel):
    for _ in range(300):
        wheel.scroll(0.0, 0.01)
    fine, whole = wheel.sent(ecodes.REL_WHEEL_HI_RES), wheel.sent(ecodes.REL_WHEEL)
    assert sum(fine) == pytest.approx(-360, abs=3), "para baixo é negativo no kernel"
    assert min(fine) > -10 and sum(whole) in (-2, -3)
    assert wheel.sent(ecodes.REL_HWHEEL_HI_RES) == []
    assert wheel.syns.call_count == len(fine)


def test_para_a_direita_e_positivo_e_parado_nao_emite(wheel):
    for _ in range(20):
        wheel.scroll(0.1, 0.0)
    assert sum(wheel.sent(ecodes.REL_HWHEEL_HI_RES)) == 240
    wheel.scroll(0.0, 0.0)
    count = wheel.syns.call_count
    for _ in range(10):
        wheel.scroll(0.0, 0.0)
    assert wheel.syns.call_count == count


def test_sem_acesso_ao_uinput_valem_os_cliques(monkeypatch):
    monkeypatch.delenv("FASTPAD_NO_EVDEV_CAPTURE", raising=False)
    with mock.patch.object(mouse_emitter, "UInput", side_effect=PermissionError("/dev/uinput")) as device:
        assert mouse_emitter.open_smooth_wheel() is None
        assert device.called
