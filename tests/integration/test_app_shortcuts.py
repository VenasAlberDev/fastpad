"""1.0.0-beta.7: atalho próprio de cada aplicativo. Regras, formato 13 do JSON e o monitor."""
import threading
import time
import types
from unittest import mock

import pytest

import test_keyboard_combo_monitor as keyboard_base      # isola o HOME e põe `src/` no caminho
import test_pad_combo_monitor as pad_base
from config import schema  # noqa: E402
from devices.key_reader import PressedKeys  # noqa: E402
from input import app_shortcuts as rules  # noqa: E402
from launcher import app_actions, monitor as launcher_monitor  # noqa: E402

CTRL, CTRL_R, ALT, SHIFT, KEY_0, L, F1, F2, F9 = 29, 97, 56, 42, 11, 38, 59, 60, 67
NITRO, NITRO_OLD = 148, 425
A, X, LB, RB, SELECT, START, HOME, HOMEPAGE = 304, 307, 310, 311, 314, 315, 316, 172
HOMES = {HOME, HOMEPAGE}


def app(name, keys=(), buttons=()):
    return {"name": name, "command": f"/bin/{name}", "arguments": "",
            "shortcut_keys": list(keys), "shortcut_buttons": list(buttons)}


# --- regras ------------------------------------------------------------------------------------------
@pytest.mark.parametrize("value, expected", [
    ([CTRL, ALT, KEY_0], [CTRL, ALT, KEY_0]), ([F9], [F9]), (["67"], [F9]), ([F1, F1], [F1]),
    ([CTRL], []), ([CTRL, ALT], []), ([1, 2, 3, 4, 5], []), ([0, 9999], []), ("F9", []), (None, []),
])
def test_teclas_validas(value, expected):
    assert rules.normalize_keys(value) == expected


def test_dispara_so_quando_a_tecla_completa_a_combinacao():
    apps = [app("a", [CTRL, ALT, KEY_0])]
    assert rules.app_for_keys(apps, {CTRL, ALT, KEY_0}, KEY_0) == 0
    assert rules.app_for_keys(apps, {CTRL_R, ALT, KEY_0}, KEY_0) == 0
    assert rules.app_for_keys(apps, {CTRL, KEY_0}, KEY_0) is None
    assert rules.app_for_keys(apps, {CTRL, ALT, KEY_0, L}, L) is None


def test_modificadoras_a_mais_sao_outro_atalho():
    apps = [app("a", [F9]), app("b", [CTRL, F9])]
    assert rules.app_for_keys(apps, {F9}, F9) == 0
    assert rules.app_for_keys(apps, {CTRL, F9}, F9) == 1
    assert rules.app_for_keys(apps, {CTRL, SHIFT, F9}, F9) is None


def test_tecla_nitro_vale_pelos_dois_codigos():
    assert rules.app_for_keys([app("a", [NITRO])], {NITRO_OLD}, NITRO_OLD) == 0
    assert rules.keys_clash([NITRO], [NITRO_OLD])


@pytest.mark.parametrize("one, other, clash", [
    ([F9], [F9], True), ([CTRL, F9], [CTRL_R, F9], True), ([F1, F2], [F2, F1], True),
    ([F1], [F1, F2], True), ([CTRL, F1], [CTRL, F1, F2], True),      # dispararia no caminho
    ([F9], [CTRL, F9], False), ([F9], [F1], False), ([], [], False), ([F9], [], False),
])
def test_atalhos_de_teclado_que_se_confundem(one, other, clash):
    assert rules.keys_clash(one, other) is clash
    assert rules.keys_clash(other, one) is clash


def test_global_de_uma_tecla_dispara_com_modificadora():
    """O global F1 abre o Launcher também em Ctrl+F1: um aplicativo em Ctrl+F1+F2 nunca seria alcançado."""
    assert rules.clashes_with_global([CTRL, F1, F2], [F1])
    assert not rules.clashes_with_global([CTRL, F1], [F1])           # o do aplicativo, mais específico, ganha
    assert rules.clashes_with_global([F1], [F1])


@pytest.mark.parametrize("one, other, clash", [
    ([LB, RB], [RB, LB], True), ([LB, RB], [LB, RB, A], True), ([HOME, A], [HOMEPAGE, A], True),
    ([LB, RB], [LB, A], False), ([], [LB, A], False),
])
def test_atalhos_de_controle_que_se_confundem(one, other, clash):
    assert rules.buttons_clash(one, other, HOMES) is clash
    assert rules.buttons_clash(other, one, HOMES) is clash


def test_botoes_disparam_ao_completar():
    apps = [app("a", buttons=[LB, RB]), app("b", buttons=[HOME, X])]
    assert rules.app_for_buttons(apps, {LB, RB}, RB, HOMES) == 0
    assert rules.app_for_buttons(apps, {HOMEPAGE, X}, X, HOMES) == 1
    assert rules.app_for_buttons(apps, {LB, RB, A}, A, HOMES) is None
    assert rules.app_for_buttons(apps, {LB}, LB, HOMES) is None


# --- formato 13 --------------------------------------------------------------------------------------
def test_formato_12_ganha_os_campos_vazios_e_nao_perde_nada():
    old = schema.normalize({"config_version": 12, "applications": [
        {"name": "Steam", "command": "steam", "arguments": "-x", "autostart_devices": ["serial:A"]}]})
    assert old["config_version"] == schema.CONFIG_VERSION
    entry = old["applications"][0]
    assert (entry["shortcut_keys"], entry["shortcut_buttons"]) == ([], [])
    assert (entry["name"], entry["command"], entry["arguments"], entry["autostart_devices"]) == (
        "Steam", "steam", "-x", ["serial:A"])


def test_atalhos_sao_preservados_e_os_invalidos_descartados():
    data = schema.normalize({"config_version": 13, "applications": [
        app("a", [CTRL, ALT, KEY_0], [LB, RB]), app("b", [CTRL], [LB]), {**app("c"), "shortcut_keys": "x"}]})
    found = [(item["shortcut_keys"], item["shortcut_buttons"]) for item in data["applications"]]
    assert found == [([CTRL, ALT, KEY_0], [LB, RB]), ([], []), ([], [])]
    assert schema.normalize(data) == data


# --- teclas de dispositivos diferentes ---------------------------------------------------------------
def test_teclas_seguradas_somam_os_dispositivos():
    keys = PressedKeys()
    keys.press("/a", CTRL)
    assert keys.press("/b", NITRO) == {CTRL, NITRO}
    keys.release("/a", CTRL)
    assert keys.press("/b", F1) == {NITRO, F1}
    keys.forget("/b")
    assert keys.press("/a", F9) == {F9}


# --- monitor: os laços reais, com dispositivos falsos ------------------------------------------------
def run_keys(apps, sequence, **config):
    return keyboard_base.MonitorLoop().run_events({"applications": apps, **config}, sequence)


def test_teclado_abre_o_aplicativo_e_nao_o_launcher():
    opened = run_keys([app("a"), app("b", [CTRL, ALT, KEY_0])],
                      [(CTRL, 1), (ALT, 1), (KEY_0, 1), (KEY_0, 0), (ALT, 0), (CTRL, 0)])
    assert [args[0]["name"] for args in opened] == ["b"]


def test_aplicativo_ganha_do_global_de_uma_tecla():
    opened = run_keys([app("a", [CTRL, F9])], [(CTRL, 1), (F9, 1), (F9, 0), (CTRL, 0)],
                      launcher_hotkey_code=F9, launcher_hotkey_name="F9")
    assert [args[0]["name"] for args in opened] == ["a"]


def test_controle_abre_o_aplicativo():
    write = pad_base.write_config
    apps = [app("a", buttons=[LB, A])]
    pad_base.write_config = lambda data: write({**data, "applications": apps})
    try:
        loop = pad_base.MonitorLoop()
        opened = loop.run_pad([], lambda pad: loop.press(pad, LB, A))
        assert [args[0]["name"] for args in opened] == ["a"]
        opened = loop.run_pad([], lambda pad: loop.press(pad, HOME, SELECT, START))
        assert len(opened) == 1 and len(opened[0]) == 3          # o global continua abrindo o Launcher
    finally:
        pad_base.write_config = write


# --- monitor: o que o atalho faz ---------------------------------------------------------------------
@pytest.fixture
def launcher(monkeypatch):
    item = object.__new__(launcher_monitor.ControllerLauncher)
    item.active_prompt = None
    item.opened = []
    done = threading.Event()

    def open_app(entry):
        item.opened.append(entry["name"])
        done.set()
        return True
    monkeypatch.setattr(launcher_monitor.app_actions, "open_or_bring_to_front", open_app)
    monkeypatch.setattr(launcher_monitor, "config_window_is_open", lambda: False)
    item.wait = lambda: done.wait(2)
    return item


def test_atalho_abre_sem_perguntar_e_nao_repete_em_seguida(launcher):
    launcher.open_app_from_shortcut(app("a"))
    assert launcher.wait()
    launcher.open_app_from_shortcut(app("a"))
    time.sleep(0.1)
    assert launcher.opened == ["a"]


def test_configurador_aberto_ignora_o_atalho(launcher, monkeypatch):
    monkeypatch.setattr(launcher_monitor, "config_window_is_open", lambda: True)
    launcher.open_app_from_shortcut(app("a"))
    time.sleep(0.1)
    assert launcher.opened == []


def test_launcher_aberto_fecha_e_o_aplicativo_abre(launcher):
    closed = []
    launcher.active_prompt = types.SimpleNamespace(closed=False, close=lambda to="": closed.append(to))
    launcher.open_app_from_shortcut(app("a"))
    assert launcher.wait() and closed == ["app"] and launcher.opened == ["a"]


def test_som_do_atalho_e_so_o_do_aplicativo(launcher, monkeypatch):
    played, done = [], threading.Event()
    monkeypatch.setattr(launcher_monitor.PLAYER, "play", lambda event: (played.append(event), done.set()))
    launcher.open_app_from_shortcut(app("a"))
    assert done.wait(2) and played == ["app_open"]

    def fail(_app):
        raise FileNotFoundError("não existe")
    monkeypatch.setattr(launcher_monitor.app_actions, "open_or_bring_to_front", fail)
    done.clear()
    launcher.open_app_from_shortcut(app("sumiu"))
    assert done.wait(2) and played == ["app_open", "error"]
    for number, (result, expected) in enumerate(((False, "error"), (None, None))):      # não veio para a frente; ainda abrindo
        monkeypatch.setattr(launcher_monitor.app_actions, "open_or_bring_to_front", lambda _app, found=result: found)
        done.clear()
        launcher.open_app_from_shortcut(app(f"outro{number}"))
        assert done.wait(2) and played[-1] == expected


def test_erro_ao_iniciar_nao_derruba_o_servico(launcher, monkeypatch, caplog):
    def fail(_app):
        raise FileNotFoundError("não existe")
    monkeypatch.setattr(launcher_monitor.app_actions, "open_or_bring_to_front", fail)
    launcher.open_app_from_shortcut(app("sumiu"))
    time.sleep(0.2)
    assert "sumiu" in caplog.text


# --- abrir ou trazer para a frente -------------------------------------------------------------------
@pytest.fixture
def system(monkeypatch):
    state = types.SimpleNamespace(running=False, windows=[], started=[], activated=[])
    monkeypatch.setattr(app_actions.processes, "is_application_running", lambda _app: state.running)
    monkeypatch.setattr(app_actions.processes, "application_process_pids", lambda _app: [])
    monkeypatch.setattr(app_actions.x11_windows, "find_app_window_ids", lambda *_a: list(state.windows))
    monkeypatch.setattr(app_actions.x11_windows, "activate_window_id",
                        lambda window: state.activated.append(window) or True)
    monkeypatch.setattr(app_actions.x11_windows, "activate_window_id_later", lambda _window: None)
    monkeypatch.setattr(app_actions.x11_windows, "activate_window_by_title", lambda _title: False)
    monkeypatch.setattr(app_actions, "_popen",
                        lambda argv: state.started.append(argv) or types.SimpleNamespace(pid=1))
    monkeypatch.setattr(app_actions, "_launched_at", {})
    return state


def test_fechado_inicia(system):
    assert app_actions.open_or_bring_to_front(app("a")) is True
    assert (len(system.started), system.activated) == (1, [])


def test_aberto_vem_para_a_frente_sem_outra_copia(system):
    system.running, system.windows = True, [7]
    app_actions.open_or_bring_to_front(app("a"))
    assert (system.started, system.activated) == ([], [7])


def test_ainda_abrindo_sem_janela_nao_inicia_outra_copia(system):
    app_actions.open_or_bring_to_front(app("a"))
    system.running = True
    assert app_actions.open_or_bring_to_front(app("a")) is None
    assert len(system.started) == 1


def test_aberto_sem_janela_e_sem_como_pedir_diz_que_nao_conseguiu(system, monkeypatch):
    system.running = True
    monkeypatch.setattr(app_actions, "_popen", mock.Mock(side_effect=OSError("sumiu")))
    assert app_actions.open_or_bring_to_front(app("a")) is False


def test_aberto_ha_tempos_e_sem_janela_pede_ao_proprio_aplicativo(system):
    """Steam na bandeja: não há janela; repetir o comando faz a instância aberta mostrar a dela."""
    system.running = True
    app_actions.open_or_bring_to_front(app("a"))
    assert len(system.started) == 1
