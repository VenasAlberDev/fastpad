"""Cores dos cartões: contraste do texto, mistura e cor de destaque tirada do ícone."""
from __future__ import annotations

import logging

LOG = logging.getLogger("fastpad")


def relative_luminance(hex_color):
    """Calculate WCAG relative luminance for an RGB hex color."""
    try:
        channels = [int(hex_color[i:i + 2], 16) / 255.0 for i in (1, 3, 5)]
        linear = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
        return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]
    except (TypeError, ValueError, IndexError):
        return 0.0


def contrast_text_color(background):
    """Return light text on dark surfaces and dark text on light surfaces."""
    luminance = relative_luminance(background)
    white_contrast = 1.05 / (luminance + 0.05)
    black_contrast = (luminance + 0.05) / 0.05
    return "#ffffff" if white_contrast >= black_contrast else "#17191d"


def mix_color(hex_color, target="#ffffff", amount=0.10):
    try:
        rgb = [int(hex_color[index:index + 2], 16) for index in (1, 3, 5)]
        other = [int(target[index:index + 2], 16) for index in (1, 3, 5)]
        mixed = [round(a * (1 - amount) + b * amount) for a, b in zip(rgb, other)]
        return "#%02x%02x%02x" % tuple(mixed)
    except (ValueError, TypeError):
        return "#303844"


def sample_icon_accent(pixbuf):
    """Pick a saturated, recurring icon color for the card's accent border."""
    try:
        pixels = bytes(pixbuf.get_pixels())
        width, height = pixbuf.get_width(), pixbuf.get_height()
        channels, rowstride = pixbuf.get_n_channels(), pixbuf.get_rowstride()
        histogram = {}
        step = max(1, min(width, height) // 24)
        for y in range(step, height, step):
            for x in range(step, width, step):
                offset = y * rowstride + x * channels
                r, g, b = pixels[offset:offset + 3]
                alpha = pixels[offset + 3] if channels >= 4 else 255
                high, low = max(r, g, b), min(r, g, b)
                if alpha < 160 or high < 45 or high > 245 or high - low < 38:
                    continue
                bucket = (r // 16, g // 16, b // 16)
                histogram[bucket] = histogram.get(bucket, 0) + (high - low)
        if histogram:
            bucket = max(histogram, key=histogram.get)
            return "#%02x%02x%02x" % tuple(min(255, value * 16 + 8) for value in bucket)
    except Exception:
        LOG.debug("Could not extract the icon color", exc_info=True)
    return "#788596"
