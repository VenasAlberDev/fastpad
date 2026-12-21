#!/usr/bin/env python3
"""Pure tests for centered horizontal cards and automatic text contrast."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
from ui.common import colors
from launcher.rules import card_slot_x


def test_selected_card_is_centered_for_any_selection():
    viewport, width, step = 800, 174, 192
    for selected in range(6):
        x = card_slot_x(selected, selected, viewport, width, step)
        assert x + width / 2 == viewport / 2


def test_neighbors_shift_symmetrically():
    viewport, width, step, selected = 800, 174, 192, 2
    center = card_slot_x(selected, selected, viewport, width, step)
    left = card_slot_x(selected - 1, selected, viewport, width, step)
    right = card_slot_x(selected + 1, selected, viewport, width, step)
    assert center - left == step
    assert right - center == step


def test_text_color_uses_light_on_dark_and_dark_on_light():
    assert colors.contrast_text_color("#171a20") == "#ffffff"
    assert colors.contrast_text_color("#f4f4f4") == "#17191d"
    assert colors.contrast_text_color("#16a34a") in ("#ffffff", "#17191d")
