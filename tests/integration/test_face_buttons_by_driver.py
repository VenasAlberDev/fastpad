"""1.0.0: X e Y seguem a posição em qualquer driver.

O DualShock 4 (`hid-sony`/`hid-playstation`) segue o padrão do kernel: 307 é o botão de cima e 308 o da esquerda. O
8BitDo (`xpad`), controle de referência do programa, manda o contrário. A leitura traz os dois para a mesma posição:
o botão da esquerda é sempre o X (fechar) e o de cima o Y (editar), nas telas e no atalho global.
"""
import os
import sys
import tempfile
import threading
import time
import types
from pathlib import Path
from unittest import mock

import pytest
from evdev import ecodes

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
_TMP = tempfile.TemporaryDirectory(prefix="face-buttons-test-")
os.environ["HOME"] = _TMP.name
os.environ.setdefault("XDG_RUNTIME_DIR", _TMP.name)

from config_support import sample_config, write_config  # noqa: E402
from devices.identity import input_driver  # noqa: E402
from input.buttons import button_label, reference_code  # noqa: E402
from pad_support import make_reader  # noqa: E402

KEY = ecodes.EV_KEY
A, LB, NORTH, WEST = 304, 310, ecodes.BTN_NORTH, ecodes.BTN_WEST     # 307 e 308 no padrão do kernel


@pytest.mark.parametrize("driver", ("sony", "playstation"))
def test_driver_que_segue_o_padrao_do_kernel_troca_x_e_y(driver):
    assert button_label(reference_code(WEST, driver)) == "X", "o da esquerda"
    assert button_label(reference_code(NORTH, driver)) == "Y", "o de cima"
    assert [reference_code(code, driver) for code in (304, 305, 310, 314, 315, 316, 544)] == \
        [304, 305, 310, 314, 315, 316, 544], "só X e Y mudam"


@pytest.mark.parametrize("driver", ("xpad", "", "hid-generic", "uinput"))
def test_xpad_e_desconhecido_ficam_como_chegam(driver):
    assert (reference_code(307, driver), reference_code(308, driver)) == (307, 308)


def test_driver_lido_do_sysfs(tmp_path):
    """/sys/class/input/eventN/device é o dispositivo de entrada; o pai dele (HID ou USB) tem o driver."""
    driver = tmp_path / "bus" / "hid" / "drivers" / "playstation"
    driver.mkdir(parents=True)
    sys_input = tmp_path / "class" / "input"
    parent = sys_input / "event24" / "device" / "device"
    parent.mkdir(parents=True)
    (parent / "driver").symlink_to(driver)
    assert input_driver("/dev/input/event24", sys_root=sys_input) == "playstation"
    assert input_driver("/dev/input/event99", sys_root=sys_input) == "", "sem o nó, nenhum driver"
    assert input_driver("", sys_root=sys_input) == ""


@pytest.mark.parametrize("driver, raw, delivered", (
    ("playstation", WEST, 307), ("playstation", NORTH, 308), ("xpad", 307, 307), ("xpad", 308, 308)))
def test_leitor_entrega_na_posicao_do_controle_de_referencia(driver, raw, delivered):
    items = []
    with mock.patch("devices.gamepad_reader.input_driver", lambda _path: driver):
        reader, _pad = make_reader(items.append)
    reader._translate(types.SimpleNamespace(type=KEY, code=raw, value=1))
    reader.stop()
    assert [(item.code, item.value) for item in items] == [(delivered, 1)]


class FakePad:
    def __init__(self):
        self.queue, (self.fd, self._w) = [], os.pipe()
        self.name = "pad-falso"
        self.held = set()

    def push(self, code, value):
        (self.held.add if value else self.held.discard)(code)
        self.queue.append(types.SimpleNamespace(type=KEY, code=code, value=value))
        os.write(self._w, b"x")

    def read(self):
        os.read(self.fd, 4096)
        events, self.queue[:] = list(self.queue), []
        return events

    def active_keys(self):
        return list(self.held)

    def close(self):
        pass


@pytest.mark.slow
@pytest.mark.parametrize("driver, opens", (("playstation", True), ("xpad", False)))
def test_combinacao_do_atalho_global_com_x_segue_a_posicao(driver, opens):
    """Combinação gravada com o X (307, o da esquerda no 8BitDo): no DualShock, o da esquerda chega como 308."""
    import monitor_main as cl
    from launcher import monitor as launcher_monitor
    cl.initialize_runtime_dependencies()
    write_config({**sample_config(), "launcher_pad_combo": [LB, 307]})
    pad, opened, stop = FakePad(), [], threading.Event()
    launcher = object.__new__(launcher_monitor.ControllerLauncher)
    with mock.patch.object(cl.evdev, "InputDevice", lambda _node: pad), \
            mock.patch.object(cl.GLib, "idle_add", lambda _func, *args: opened.append(args)), \
            mock.patch.object(launcher_monitor, "input_driver", lambda _node: driver):
        thread = threading.Thread(target=launcher.watch_controller,
                                  args=("/dev/null-fake", {}, "serial:FAKE", stop), daemon=True)
        thread.start()
        try:
            time.sleep(0.15)
            for code in (LB, WEST):                     # o botão da esquerda, cru: 308 no padrão do kernel
                pad.push(code, 1)
                time.sleep(0.04)
            time.sleep(0.3)
        finally:
            stop.set()
            thread.join(2)
    assert bool(opened) is opens
