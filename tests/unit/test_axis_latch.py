#!/usr/bin/env python3
"""Regression tests for spring-return / opposite-direction false navigation."""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
from input.gamepad import AxisLatch


def test_return_does_not_become_opposite_direction():
    base = time.monotonic()
    axis = AxisLatch(-32768, 32767, initial_value=0)

    # Intentional push down/right (positive half) is accepted once stable.
    assert axis.update(22000, base + 0.01) is None
    assert axis.update(22000, base + 0.12) == 1

    # Spring returns through origin and briefly overshoots the opposite side.
    assert axis.update(0, base + 0.20) == 0
    assert axis.update(-14000, base + 0.23) is None
    assert axis.update(0, base + 0.28) is None
    assert axis.update(0, base + 0.45) is None

    # A deliberate opposite movement after a stable neutral interval works.
    assert axis.update(-22000, base + 0.50) is None
    assert axis.update(-22000, base + 0.60) == -1


def test_direct_crossing_while_latched_is_ignored():
    base = time.monotonic()
    axis = AxisLatch(-32768, 32767, initial_value=0)
    assert axis.update(-24000, base + 0.01) is None
    assert axis.update(-24000, base + 0.12) == -1
    # A skipped/rapid center sample must not flip the latch while held.
    assert axis.update(24000, base + 0.15) is None
    assert axis.direction == -1


def test_both_sides_are_symmetric():
    base = time.monotonic()
    axis = AxisLatch(-32768, 32767, initial_value=0)
    assert axis.update(25000, base + 0.01) is None
    assert axis.update(25000, base + 0.12) == 1
    assert axis.update(0, base + 0.15) == 0
    assert axis.update(0, base + 0.40) is None
    assert axis.update(-25000, base + 0.45) is None
    assert axis.update(-25000, base + 0.56) == -1


def test_first_opposite_stroke_works_after_two_repeated_moves():
    base = time.monotonic()
    axis = AxisLatch(-32768, 32767, initial_value=0)

    # Two deliberate movements in the positive/down direction.
    assert axis.update(24000, base + 0.01) is None
    assert axis.update(24000, base + 0.12) == 1
    assert axis.update(0, base + 0.14) == 0
    assert axis.update(24000, base + 0.20) is None
    assert axis.update(24000, base + 0.31) == 1
    assert axis.update(0, base + 0.33) == 0

    # The first deliberate up stroke should be accepted; no second push needed.
    assert axis.update(-24000, base + 0.35) is None
    assert axis.update(-24000, base + 0.47) == -1


def test_spring_overshoot_shorter_than_candidate_window_is_ignored():
    base = time.monotonic()
    axis = AxisLatch(-32768, 32767, initial_value=0)
    assert axis.update(24000, base + 0.01) is None
    assert axis.update(24000, base + 0.12) == 1
    assert axis.update(0, base + 0.13) == 0
    assert axis.update(-24000, base + 0.15) is None
    assert axis.update(0, base + 0.20) is None
    assert axis.direction == 0


def test_responsive_navigation_accepts_short_stroke_after_neutral():
    base = time.monotonic()
    axis = AxisLatch(0, 255, initial_value=128, activation=0.16, release=0.075,
                     rearm_seconds=0.035, candidate_seconds=0.0)
    # First quick flick should emit without waiting for the stick to remain held.
    assert axis.update(230, base + 0.05) == 1
    assert axis.update(128, base + 0.10) == 0
    # Spring-return overshoot to the other side before neutral has settled is ignored.
    assert axis.update(20, base + 0.12) is None
    assert axis.update(128, base + 0.14) is None
    # Once the stick has rested through the re-arm interval, the opposite flick works.
    assert axis.update(20, base + 0.19) == -1


def test_held_stick_emits_only_once_until_return_to_deadzone():
    base = time.monotonic()
    axis = AxisLatch(-32768, 32767, initial_value=0, activation=0.16,
                     release=0.075, rearm_seconds=0.035, candidate_seconds=0.0)
    assert axis.update(-24000, base + 0.01) == -1
    # Holding the stick at its maximum for multiple samples must not repeat.
    for offset in (0.10, 0.30, 0.60, 1.00, 1.50):
        assert axis.update(-32768, base + offset) is None
    # The neutral-zone return rearms the latch; one new stroke means one step.
    assert axis.update(0, base + 1.60) == 0
    assert axis.update(0, base + 1.70) is None
    assert axis.update(-24000, base + 1.75) == -1
    assert axis.update(-32768, base + 1.90) is None
