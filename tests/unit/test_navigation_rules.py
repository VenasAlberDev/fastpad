#!/usr/bin/env python3
"""Pure navigation tests that do not require a GTK display."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
from launcher.rules import (
    stick_direction,
    is_confirmation_horizontal_active,
    step_confirmation_selection,
    controller_button_action,
    button_mapping_for_device,
    global_shortcut_pressed,
    should_trigger_autolaunch,
    autostart_application_index,
    view_sizes,
)
from devices.identity import controller_fingerprint
from input.gamepad import right_stick_scroll_speed


def towards(x, y, axis="vertical", value=-1):
    return stick_direction(axis, value, x, y, 0.45)


def test_up_right_reaches_the_gear_in_real_attempts_that_used_to_fail():
    # Posições do log do desenvolvedor (2026-12-19): nenhuma chegava à engrenagem.
    for x, y in ((0.528, -0.482), (0.509, -0.471), (0.906, -0.462), (1.0, -0.454), (0.45, -1.0), (0.178, -0.5)):
        assert towards(x, y) == "up", (x, y)
        assert towards(x, y, "horizontal", 1) == "up", (x, y)


def test_sideways_pushes_with_a_slight_tilt_stay_sideways():
    # Também do log: trocas normais de aplicativo.
    for x, y in ((0.871, -0.181), (0.931, -0.179), (0.471, -0.164), (0.459, -0.203)):
        assert towards(x, y, "horizontal", 1) == "right", (x, y)
    assert towards(-0.495, -0.547, "horizontal", -1) == "left"
    assert towards(-0.495, -0.547) == ""            # o eixo vertical do mesmo empurrão não leva à engrenagem
    assert towards(-0.2, -0.9) == "up"


def test_stick_already_back_to_center_keeps_the_pushed_direction():
    assert towards(0, 0) == "up"
    assert towards(0, 0, "vertical", 1) == "down"
    assert towards(0, 0, "horizontal", -1) == "left"


def test_button_mapping_is_resolved_per_physical_device():
    default = button_mapping_for_device({"button_mapping": {"confirm": 304}}, "device-a")
    profiles = {
        "device-a": {"confirm": 311, "back": 310},
        "device-b": {"confirm": 313, "back": 312},
    }
    first = button_mapping_for_device({"button_mapping": {"confirm": 304}, "button_mappings": profiles}, "device-a")
    second = button_mapping_for_device({"button_mapping": {"confirm": 304}, "button_mappings": profiles}, "device-b")
    assert default["confirm"] == 304
    assert first["confirm"] == 311 and first["back"] == 310
    assert second["confirm"] == 313 and second["back"] == 312


def test_face_button_mapping_matches_current_8bitdo_event_codes():
    # The current controller reports X=307 and Y=308. The logical actions
    # remain X=close and Y=edit; only the physical-code association changed.
    assert controller_button_action(314, "picker") == "settings"
    assert controller_button_action(308, "picker") == "edit-app"
    assert controller_button_action(307, "confirm") == "toggle-confirm"
    assert controller_button_action(307, "picker") == "close-app"
    custom = {"confirm": 300, "back": 301, "close": 302, "edit": 303, "select": 304,
              "start": 305, "home": 306, "dpad_up": 544, "dpad_down": 545,
              "dpad_left": 546, "dpad_right": 547}
    assert controller_button_action(304, "picker", custom) == "settings"
    assert controller_button_action(303, "picker", custom) == "edit-app"
    assert controller_button_action(302, "picker", custom) == "close-app"
    assert controller_button_action(300, "picker", custom) == "confirm"


def test_confirmation_selection_does_not_wrap_at_edges():
    assert step_confirmation_selection(0, -1) == 0
    assert step_confirmation_selection(0, 1) == 1
    assert step_confirmation_selection(1, 1) == 1
    assert step_confirmation_selection(1, -1) == 0


def test_confirmation_analog_uses_deadzone_and_60_degree_horizontal_lane():
    # Normalized values; angle is measured from the horizontal axis.
    assert is_confirmation_horizontal_active({0: 0.8, 1: 0.3}, 0, 1)
    assert is_confirmation_horizontal_active({0: 0.2, 1: 0.34}, 0, 1)
    assert not is_confirmation_horizontal_active({0: 0.2, 1: 0.36}, 0, 1)
    assert not is_confirmation_horizontal_active({0: 0.15, 1: 0.0}, 0, 1)
    assert not is_confirmation_horizontal_active({0: 0.0, 1: 0.9}, 0, 1)


# Até a beta.13 as asserções abaixo ficavam no bloco `__main__`, que o pytest não executa.
def test_global_shortcut_needs_start_select_and_home_or_its_linux_alias():
    assert global_shortcut_pressed({315, 314, 316})
    assert global_shortcut_pressed({315, 314, 172})
    assert not global_shortcut_pressed({315, 314})
    assert not global_shortcut_pressed({315, 316})
    assert global_shortcut_pressed({300, 301, 302}, home_codes={302}, start_code=300, select_code=301)


def test_controller_identity_prefers_serial_then_usb_path():
    assert controller_fingerprint({"ID_SERIAL_SHORT": "ABC123", "ID_PATH": "pci-1"}) == "serial:ABC123"
    assert controller_fingerprint({"ID_PATH": "usb-1-2", "ID_SERIAL": "generic-model"}) == "path:usb-1-2"


def test_open_on_connect_only_on_the_none_to_one_edge():
    assert should_trigger_autolaunch({"serial:A", "serial:B"}, "serial:A", set())
    assert not should_trigger_autolaunch({"serial:A", "serial:B"}, "serial:B", {"serial:A"})
    assert not should_trigger_autolaunch({"serial:A"}, "serial:B", set())


def test_autostart_app_only_for_selected_controllers():
    apps = [
        {"name": "Normal", "autostart_on_connect": False},
        {"name": "Auto", "autostart_on_connect": True},
    ]
    assert autostart_application_index(apps, "serial:A", {"serial:A"}) == 1
    assert autostart_application_index(apps, "serial:B", {"serial:A"}) is None
    assert autostart_application_index(apps, "serial:A", set()) is None


# Vindos de test_stick_scroll_and_nitro_key.py (beta.13), que também procurava texto no código.
def test_right_stick_scroll_deadzone_and_direction():
    assert right_stick_scroll_speed(0.0) == 0.0
    assert right_stick_scroll_speed(0.07) == 0.0
    assert right_stick_scroll_speed(0.5) > 0
    assert right_stick_scroll_speed(-0.5) < 0
    assert right_stick_scroll_speed(1.0) == 13.0
    assert right_stick_scroll_speed(-1.0) == -13.0


def test_select_opens_settings_in_every_tab_but_not_inside_a_step():
    for mode in ("picker", "programs", "windows"):
        assert controller_button_action(314, mode) == "settings"
    for mode in ("confirm", "choose-category", "window-actions", "window-adjust"):
        assert controller_button_action(314, mode) is None


def test_so_a_janela_mais_baixa_que_a_normal_encolhe_o_conteudo():
    assert not view_sizes(550).compact
    assert view_sizes(549).compact and view_sizes(400).compact
