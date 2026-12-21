#!/usr/bin/env python3
"""Tests for deriving an accent color from a themed icon pixbuf."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
from ui.common import colors


class FakePixbuf:
    def __init__(self):
        self.width = 4
        self.height = 4
        self.channels = 4
        self.rowstride = 16
        # Most sampled pixels are saturated blue, like a launcher icon.
        pixel = bytes((28, 118, 220, 255))
        self.data = pixel * (self.width * self.height)

    def get_pixels(self):
        return self.data

    def get_width(self):
        return self.width

    def get_height(self):
        return self.height

    def get_n_channels(self):
        return self.channels

    def get_rowstride(self):
        return self.rowstride


def test_icon_accent_is_derived_as_hex_color():
    accent = colors.sample_icon_accent(FakePixbuf())
    assert accent.startswith("#") and len(accent) == 7
    assert accent.lower() != "#788596"


def test_card_highlight_mixes_accent_with_white():
    brighter = colors.mix_color("#1c76dc", "#ffffff", 0.16)
    assert brighter.startswith("#") and len(brighter) == 7
    assert brighter != "#1c76dc"
