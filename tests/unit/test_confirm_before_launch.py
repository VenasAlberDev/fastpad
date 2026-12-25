"""Só a opção geral decide a confirmação; a chave antiga por aplicativo não vale mais."""
import sys
import types
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

import monitor_main as cl  # noqa: E402
from ui.launcher import window as launcher_window  # noqa: E402

cl.initialize_runtime_dependencies()


@pytest.mark.parametrize("general", [True, False])
@pytest.mark.parametrize("per_app", [True, False])
def test_so_a_opcao_geral_decide(general, per_app):
    calls = []
    app = {"name": "A", "command": "x", "disable_confirmation": per_app}
    dialog = types.SimpleNamespace(
        closed=False, apps=[app], running_app_indices=set(), running_known=True, config={"confirm_before_launch": general},
        remember_card=lambda: None, render_confirmation=lambda: calls.append("confirma"), launch=lambda: calls.append("inicia"))
    dialog._open_chosen_program = lambda: launcher_window.ControllerDialog._open_chosen_program(dialog)
    launcher_window.ControllerDialog.choose_app(dialog, 0)
    assert calls == ["confirma" if general else "inicia"]
