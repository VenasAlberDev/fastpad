"""A roda virtual de verdade (uinput). Só com GAMEPAD_TEST_UINPUT=1: o dispositivo é visto por todo o sistema. O teste o
captura antes de rolar, para nenhuma janela do usuário rolar junto."""
import os
import select

import pytest
from evdev import InputDevice, ecodes

import gui_support

gui_support.bootstrap()

from system import mouse_emitter  # noqa: E402

pytestmark = pytest.mark.skipif(
    os.environ.get("GAMEPAD_TEST_UINPUT") != "1" or not os.access("/dev/uinput", os.W_OK),
    reason="opt-in: GAMEPAD_TEST_UINPUT=1, com acesso a /dev/uinput")


def test_o_kernel_entrega_a_rolagem_fina():
    wheel = mouse_emitter.SmoothWheel()
    try:
        reader = InputDevice(wheel._device.device.path)
        reader.grab()
        for _ in range(100):
            wheel.scroll(0.0, 0.02)
        events = []
        while select.select([reader.fd], [], [], 0.2)[0]:
            events += [(event.code, event.value) for event in reader.read() if event.type == ecodes.EV_REL]
        assert sum(value for code, value in events if code == ecodes.REL_WHEEL_HI_RES) == pytest.approx(-240, abs=3)
        assert ecodes.REL_WHEEL in {code for code, _value in events}
        reader.close()
    finally:
        wheel.close()
