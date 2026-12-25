#!/usr/bin/env python3
"""Estado de processos, trava da janela e animação dos cartões em execução."""
import subprocess
import tempfile
import time
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
from launcher import rules  # noqa: E402
from system import instance, processes  # noqa: E402
from ui.launcher import window as launcher_window  # noqa: E402








def _card_offsets_over_time(running, selection, seconds=4.0, step=0.01):
    """Roda ControllerDialog.animate_running_cards (a fórmula que a tela usa) com relógio e GTK falsos.

    Devolve, por instante, o deslocamento vertical de cada cartão (card_motion_offsets).
    Substitui o teste de running_card_offset, que só o teste usava.
    """
    from types import SimpleNamespace

    class Button:
        def set_opacity(self, _value):
            pass

    clock = [0.0]
    dialog = SimpleNamespace(
        card_indices=(0, 1, 2), focus_target="apps", card_entrance=None,
        closed=False, mode="picker", card_animation_state=None, card_positions={}, card_lift_transitions={},
        card_canvas=SimpleNamespace(get_allocated_width=lambda: 900, move=lambda *_a: None),
        card_viewport_width=900, card_base_y=39, card_width=200, card_step=220,
        app_buttons=[Button(), Button(), Button()], running_app_indices=set(running), selection=selection,
        running_float_started=0.0, card_motion_offsets={}, closing_app_indices=set(), closed_flash={},
        CLOSED_FLASH_SECONDS_MS=600, running_monitor_last=float("inf"), refresh_running_apps=lambda: None,
        _card_target_x=lambda index, selection: index * 220,
    )
    for name in ("_resting_offset", "_floating_offset"):
        setattr(dialog, name, getattr(launcher_window.ControllerDialog, name).__get__(dialog))
    module = sys.modules[launcher_window.ControllerDialog.animate_running_cards.__module__]
    real_time, real_glib = module.time, module.GLib
    module.time = SimpleNamespace(monotonic=lambda: clock[0])
    module.GLib = SimpleNamespace(SOURCE_CONTINUE=True, SOURCE_REMOVE=False)
    samples = []
    try:
        for tick in range(int(seconds / step)):
            clock[0] = tick * step
            dialog.running_monitor_last = clock[0]
            launcher_window.ControllerDialog.animate_running_cards(dialog)
            samples.append(dict(dialog.card_motion_offsets))
    finally:
        module.time, module.GLib = real_time, real_glib
    return samples


def test_running_card_float_is_centered_ten_pixels_above_normal():
    import math
    two_periods = 2 * (2 * math.pi / 2.35)      # fase do animate_running_cards: 2.35 rad/s
    samples = _card_offsets_over_time(running={0}, selection=1, seconds=two_periods, step=0.001)
    running = [sample[0] for sample in samples]
    average = sum(running) / len(running)
    assert abs(average + 10.0) < 0.05
    assert min(running) < -14.9
    assert max(running) > -5.1
    # o selecionado sobe a uma altura estável (sem flutuar) e o parado fica no lugar
    assert {round(sample[1], 6) for sample in samples} == {-6.0}
    assert {round(sample[2], 6) for sample in samples} == {0.0}


def test_running_card_does_not_float_while_selected():
    samples = _card_offsets_over_time(running={0}, selection=0)
    assert {round(sample[0], 6) for sample in samples} == {-6.0}


def test_launcher_window_size_respects_monitor_bounds_and_4k_target():
    assert rules.launcher_window_size(3840, 2160) == (900, 550)
    assert rules.launcher_window_size(1920, 1080) == (900, 550)
    assert rules.launcher_window_size(800, 600) == (752, 550)



def test_prompt_window_lock_prevents_duplicates_and_releases_cleanly():
    with tempfile.TemporaryDirectory() as tmp:
        lock_path = Path(tmp) / "launcher.lock"
        first = instance.acquire_prompt_lock(lock_path)
        assert first is not None
        assert instance.acquire_prompt_lock(lock_path) is None
        instance.release_prompt_lock(first)
        third = instance.acquire_prompt_lock(lock_path)
        assert third is not None
        instance.release_prompt_lock(third)


def test_running_process_detection_and_graceful_close():
    child = subprocess.Popen(["bash", "-c", "exec -a fastpad-test-proc sleep 20"])
    app = {"name": "Process test", "command": "fastpad-test-proc", "arguments": ""}
    try:
        deadline = time.monotonic() + 2
        pids = []
        while time.monotonic() < deadline:
            pids = processes.application_process_pids(app)
            if child.pid in pids:
                break
            time.sleep(0.03)
        assert child.pid in pids, f"processo de teste não encontrado: {pids}"
        assert processes.is_application_running(app)
        assert processes.close_application_processes(app)
        child.wait(timeout=3)
    finally:
        if child.poll() is None:
            child.terminate()
            child.wait(timeout=3)
