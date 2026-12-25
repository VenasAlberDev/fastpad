"""A roda virtual de verdade (uinput). Só com GAMEPAD_TEST_UINPUT=1: o dispositivo é visto por todo o sistema. O teste o
captura antes de rolar, para nenhuma janela do usuário rolar junto."""
import os
import select
from pathlib import Path

import pytest
from evdev import InputDevice, _uinput, ecodes

import gui_support

gui_support.bootstrap()

from system import mouse_emitter  # noqa: E402

pytestmark = pytest.mark.skipif(
    os.environ.get("GAMEPAD_TEST_UINPUT") != "1" or not os.access("/dev/uinput", os.W_OK),
    reason="opt-in: GAMEPAD_TEST_UINPUT=1, com acesso a /dev/uinput")


def readable_node(wheel):
    """O dispositivo da roda, quando este usuário já pode lê-lo. O udev o entrega ao grupo `input` uns 300 ms depois de
    criado, e o evdev desiste aos 100 ms (`UInput.device` fica None)."""
    folder = Path("/sys/devices/virtual/input") / _uinput.get_sysname(wheel._device.fd)
    node = f"/dev/input/{next(folder.glob('event*')).name}"
    assert gui_support.wait_for(lambda: os.access(node, os.R_OK | os.W_OK)), f"sem leitura de {node}: rode com o grupo input"
    return node


def test_o_kernel_entrega_a_rolagem_fina():
    wheel = mouse_emitter.SmoothWheel()
    try:
        reader = InputDevice(readable_node(wheel))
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
