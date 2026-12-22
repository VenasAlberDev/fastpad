"""Captura exclusiva do controle pelo Launcher: só com o foco, e nada é entregue sem ele (0.10.5)."""
from pathlib import Path
import sys
import time
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from pad_support import FakePad, make_reader
from input.gamepad import PadShortcut, set_exclusive_device_grab
from ui.launcher.window import ControllerDialog


class FakeInputDevice:
    name, path = "Controle de teste", "/dev/input/event-test"

    def absinfo(self, _code):
        raise OSError("sem eixos")

    def __init__(self, fail_grab=False, fail_ungrab=False):
        self.grab_calls = 0
        self.ungrab_calls = 0
        self.fail_grab = fail_grab
        self.fail_ungrab = fail_ungrab

    def grab(self):
        self.grab_calls += 1
        if self.fail_grab:
            raise OSError("EVIOCGRAB failed")

    def ungrab(self):
        self.ungrab_calls += 1
        if self.fail_ungrab:
            raise OSError("EVIOCGRAB release failed")


def test_exclusive_input_grab_calls_grab_and_ungrab_and_reports_failure():
    device = FakeInputDevice()
    assert set_exclusive_device_grab(device, True) is True
    assert set_exclusive_device_grab(device, False) is True
    assert device.grab_calls == 1
    assert device.ungrab_calls == 1
    assert set_exclusive_device_grab(FakeInputDevice(fail_grab=True), True) is False
    assert set_exclusive_device_grab(FakeInputDevice(fail_ungrab=True), False) is False
    assert set_exclusive_device_grab(None, True) is False


class StubWindow:
    """0.10.17: os handlers de foco também ligam/desligam 'acima das outras' na janela."""
    def __init__(self):
        self.keep_above_calls = []

    def set_keep_above(self, value):
        self.keep_above_calls.append(bool(value))

    def get_window(self):
        return None      # sem GdkWindow real: a captura de teclado não se aplica a este stub


def test_launcher_grabs_when_focused_and_releases_when_focus_leaves():
    dialog = ControllerDialog.__new__(ControllerDialog)
    dialog.window = StubWindow()
    dialog.keyboard_grabbed = False
    device = FakeInputDevice()
    dialog.reader, _pad = make_reader(pad=device)
    dialog.device_path = "/dev/input/event-test"
    dialog.window_has_focus = False
    dialog.closed = False
    dialog.mode = "picker"
    dialog.pad_shortcut = PadShortcut()

    dialog.on_window_focus_in()
    assert dialog.window_has_focus is True
    assert dialog.device_grabbed is True
    assert device.grab_calls == 1

    dialog.on_window_focus_out()
    assert dialog.window_has_focus is False
    assert dialog.device_grabbed is False
    assert device.ungrab_calls == 1


def test_launcher_fails_closed_when_exclusive_grab_cannot_be_acquired():
    dialog = ControllerDialog.__new__(ControllerDialog)
    dialog.window = StubWindow()
    dialog.keyboard_grabbed = False
    dialog.reader, _pad = make_reader(pad=FakeInputDevice(fail_grab=True))
    dialog.device_path = "/dev/input/event-test"
    dialog.window_has_focus = False
    dialog.closed = False
    dialog.mode = "picker"

    dialog.on_window_focus_in()
    assert dialog.device_grabbed is False
    assert dialog.window_has_focus is False


def test_launcher_obeys_the_controller_once_a_late_grab_succeeds():
    dialog = ControllerDialog.__new__(ControllerDialog)
    dialog.window = StubWindow()
    dialog.window.is_active = lambda: True
    dialog.keyboard_grabbed = False
    device = FakePad()
    grab, device.grab = device.grab, mock.Mock(side_effect=OSError(16, "busy"))
    dialog.device_path = dialog.hotplug = None
    dialog.closed = False
    dialog.mode = "picker"
    dialog.watch_gamepads = lambda: None
    with mock.patch("ui.launcher.gamepads.GLib.idle_add", lambda call, *args: call(*args)), \
            mock.patch("evdev.InputDevice", lambda _path: device):
        dialog.start_gamepads()
        dialog.reader.open("/dev/input/event-test")
        try:
            dialog.on_window_focus_in()
            assert dialog.window_has_focus is False
            device.grab = grab
            end = time.monotonic() + 2
            while not dialog.window_has_focus and time.monotonic() < end:
                time.sleep(0.01)
            assert dialog.window_has_focus is True
        finally:
            dialog.stop_gamepads()


def test_launcher_does_not_dispatch_controller_events_without_window_focus():
    dialog = ControllerDialog.__new__(ControllerDialog)
    dialog.window_has_focus = False
    dialog.app_editor_active = False
    # The early focus guard must return before touching an event or GTK state.
    assert dialog.process_event(None) is None
