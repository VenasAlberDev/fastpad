"""Beta.15: o idioma escolhido nas configurações vale nos dois programas.

Os textos fixos das telas são traduzidos na importação, então trocar o idioma pede um processo novo: o serviço se
reexecuta sozinho (mesmo PID) quando o Launcher dele não está aberto, e o configurador se reabre no campo de idioma.
"""
from __future__ import annotations

import os
import subprocess
import sys
import types
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

import i18n  # noqa: E402
import monitor_main  # noqa: E402
from config_support import sample_config, write_config  # noqa: E402
from launcher import monitor as launcher_monitor  # noqa: E402
from system import instance  # noqa: E402

monitor_main.initialize_runtime_dependencies()
SOURCE_CONTINUE, SOURCE_REMOVE = True, False


def service(active_prompt=None):
    return types.SimpleNamespace(active_prompt=active_prompt, stop_mouse_mode=mock.Mock(), stop_lock_screen=mock.Mock())


def configure(language):
    write_config(dict(sample_config(), language=language))


def check(fake, applied, saved):
    configure(saved)
    previous = i18n.current_language()
    i18n.set_language(applied)
    try:
        with mock.patch.object(launcher_monitor, "replace_current_process") as replace:
            result = launcher_monitor.ControllerLauncher.check_language(fake)
    finally:
        i18n.set_language(previous)
    return result, replace


def test_servico_com_o_idioma_gravado_segue_rodando():
    result, replace = check(service(), "pt_BR", "pt_BR")
    assert result is SOURCE_CONTINUE
    replace.assert_not_called()


def test_servico_se_reinicia_quando_o_idioma_muda():
    fake = service()
    result, replace = check(fake, "pt_BR", "en")
    replace.assert_called_once_with()
    fake.stop_mouse_mode.assert_called_once_with()       # senão um clique do modo mouse ficaria preso na troca
    assert result is SOURCE_REMOVE


def test_servico_com_o_launcher_aberto_espera_ele_fechar():
    result, replace = check(service(active_prompt=object()), "pt_BR", "en")
    replace.assert_not_called()
    assert result is SOURCE_CONTINUE, "confere de novo depois"


def test_falha_ao_reiniciar_nao_derruba_o_servico():
    configure("en")
    with mock.patch.object(launcher_monitor, "replace_current_process", side_effect=OSError("exec")):
        assert launcher_monitor.ControllerLauncher.check_language(service()) is SOURCE_REMOVE


def test_configuracao_sem_idioma_ou_corrompida_vale_o_sistema():
    configure("en")
    path = Path(os.environ["XDG_CONFIG_HOME"]) / "fastpad" / "config.json"
    path.write_text("{ corrompido", encoding="utf-8")
    assert monitor_main.configured_language() == "system"
    path.unlink()
    assert monitor_main.configured_language() == "system"


def test_reexecucao_mantem_o_pid_e_os_argumentos(tmp_path):
    """Pelo systemd, o serviço não termina: o processo é trocado no lugar, com as mesmas opções."""
    script = tmp_path / "programa.py"
    script.write_text(
        "import os, sys\n"
        f"sys.path.insert(0, {str(ROOT / 'src')!r})\n"
        "from system import instance\n"
        "print(os.getpid(), sys.argv[1:], flush=True)\n"
        "if 'GL_SECOND' not in os.environ:\n"
        "    os.environ['GL_SECOND'] = '1'\n"
        "    instance.replace_current_process()\n", encoding="utf-8")
    result = subprocess.run([sys.executable, str(script), "--debug", "x"], capture_output=True, text=True, timeout=30)
    assert result.returncode == 0, result.stderr
    first, second = result.stdout.splitlines()
    assert first == second
    assert first.endswith("['--debug', 'x']")


def test_configurador_reabre_no_campo_de_idioma_com_o_mesmo_controle():
    command = instance.config_restart_command("gamepad", "/dev/input/event7", debug=True)
    assert command[0] == sys.executable
    assert command[2:] == ["--input-mode", "gamepad", "--focus", "language", "--device", "/dev/input/event7", "--debug"]
    assert "--edit-app-index" not in instance.config_restart_command("keyboard")


def test_os_dois_programas_abrem_no_idioma_gravado():
    """A ajuda sai no idioma das configurações, com o sistema em outro."""
    env = {key: value for key, value in os.environ.items()
           if key not in ("LANGUAGE", "LC_ALL", "LC_MESSAGES", "LANG", "DISPLAY", "WAYLAND_DISPLAY")}
    env.update(PYTHONDONTWRITEBYTECODE="1")
    expected = {("en", "pt_BR"): "options", ("pt_BR", "en_US.UTF-8"): "opções", ("system", "pt_BR"): "opções",
                ("system", "en_US.UTF-8"): "options"}
    for program in ("monitor_main.py", "config_main.py"):
        for (language, system), word in expected.items():
            configure(language)
            lang = {"LANGUAGE": system} if system == "pt_BR" else {"LANG": system}
            result = subprocess.run([sys.executable, str(ROOT / "src" / program), "--help"], capture_output=True,
                                    text=True, env=dict(env, **lang), timeout=60)
            assert result.returncode == 0, result.stderr
            assert f"\n{word}:" in result.stdout, (program, language, system, result.stdout)


# --- reiniciado pela troca de idioma, o serviço não abre o Launcher sozinho -------------------------------------
NODE = "/dev/input/event7"
PAD = {"ID_SERIAL_SHORT": "5fc368d817e4", "ID_INPUT_JOYSTICK": "1"}
PAD_ID = "serial:5fc368d817e4"


class FakePad:
    name = "Pad falso"

    def __init__(self, path):
        self.path = path

    def capabilities(self, **_kwargs):
        from evdev import ecodes
        return {ecodes.EV_KEY: [ecodes.BTN_SOUTH]}

    def close(self):
        pass


def started_service(monkeypatch, environment):
    """O serviço recém-iniciado, com o controle já conectado e só ele marcado para abrir o Launcher."""
    import evdev
    import monitor_support
    write_config(dict(sample_config(), any_controller=False, autolaunch_devices=[{"id": PAD_ID, "name": "Pad"}]))
    opened = []

    class RecordingDialog:
        def __init__(self, _path, config, **_kwargs):
            opened.append(config.get("_active_device_fingerprint"))

        def show(self):
            pass
    monkeypatch.setattr(launcher_monitor, "ControllerDialog", RecordingDialog)
    monkeypatch.setattr(launcher_monitor, "acquire_prompt_lock", lambda: 42)
    monkeypatch.setattr(evdev, "InputDevice", FakePad)
    for key, value in environment.items():
        monkeypatch.setenv(key, value)
    launcher = launcher_monitor.ControllerLauncher()
    launcher.open_apps = monitor_support.open_apps()
    launcher.context = types.SimpleNamespace(
        list_devices=lambda **_k: [types.SimpleNamespace(device_node=NODE, properties=PAD)])
    launcher.register_global_key_device = lambda *_a, **_k: None
    launcher.watch_controller = lambda *_a, **_k: None
    launcher.scan_existing_gamepads()
    monitor_support.settle()
    return opened


def test_no_arranque_comum_o_controle_marcado_abre_o_launcher(monkeypatch):
    monkeypatch.delenv(instance.RESTARTED_FOR_LANGUAGE, raising=False)
    assert started_service(monkeypatch, {}) == [PAD_ID]


def test_reiniciado_pelo_idioma_nao_abre_o_launcher_e_nao_passa_a_marca_adiante(monkeypatch):
    assert started_service(monkeypatch, {instance.RESTARTED_FOR_LANGUAGE: "1"}) == []
    assert instance.RESTARTED_FOR_LANGUAGE not in os.environ, "os aplicativos abertos depois não herdam a marca"


def test_ao_se_reiniciar_o_servico_deixa_a_marca_para_o_processo_novo(monkeypatch):
    monkeypatch.delenv(instance.RESTARTED_FOR_LANGUAGE, raising=False)
    seen = []
    configure("en")
    with mock.patch.object(launcher_monitor, "replace_current_process",
                           side_effect=lambda: seen.append(os.environ.get(instance.RESTARTED_FOR_LANGUAGE))):
        launcher_monitor.ControllerLauncher.check_language(service())
    assert seen == ["1"]


# --- as configurações reabrem sem soltar a trava (code review da beta.15) ----------------------------------------
def test_configuracoes_reabrem_sem_soltar_a_trava(monkeypatch):
    """Sem a trava, por cerca de 1 s (o processo novo carregando o GTK), o atalho global abria o Launcher e as
    configurações reabertas apareciam junto com ele."""
    import config_main
    # main() aplica o idioma gravado (o teste anterior deixou "en"): sem restaurar, os testes seguintes do mesmo
    # processo viam os textos em inglês.
    monkeypatch.setattr(i18n, "_translation", i18n._translation)
    monkeypatch.setattr(i18n, "_language", i18n._language)
    seen = []

    class FakeEditor:
        def __init__(self, **_kwargs):
            self.restart_for_language, self.closed_by_shortcut = True, False
            self.input_tracker = types.SimpleNamespace(mode="gamepad")
            self.toggle_by_shortcut = self.bring_back = None

    monkeypatch.setattr(config_main, "load_editor", lambda: FakeEditor)
    monkeypatch.setattr(config_main, "Gtk", types.SimpleNamespace(main=lambda: None))
    monkeypatch.setattr(config_main, "GLib", types.SimpleNamespace(unix_signal_add=lambda *_a: None,
                                                                   PRIORITY_DEFAULT=0))
    monkeypatch.setattr(config_main, "configure_logging", lambda **_k: None)
    monkeypatch.setattr(instance, "replace_current_process",
                        lambda command: seen.append((instance.config_window_is_open(), list(command))))
    monkeypatch.setattr(sys, "argv", ["fastpad-config", "--input-mode", "gamepad"])
    config_main.main()
    (held, command), = seen
    if "--config-lock-fd" in command:
        os.close(int(command[command.index("--config-lock-fd") + 1]))
    assert held, "a trava das configurações segue presa na troca de processo"
    assert not instance.config_window_is_open()


def test_processo_novo_assume_a_trava_herdada(tmp_path):
    """Pelo exec de verdade: a trava passa ao processo novo sem ficar solta, e ele a solta ao sair."""
    script = tmp_path / "configurador.py"
    script.write_text(
        "import os, sys\n"
        f"sys.path.insert(0, {str(ROOT / 'src')!r})\n"
        "from system import instance\n"
        "if len(sys.argv) == 1:\n"
        "    instance.acquire_config_window_lock()\n"
        "    fd = instance.hand_over_config_window_lock()\n"
        "    os.execv(sys.executable, [sys.executable, sys.argv[0], str(fd)])\n"
        "print('herdada', instance.config_window_is_open(), flush=True)\n"
        "instance.adopt_config_window_lock(int(sys.argv[1]))\n"
        "print('assumida', instance.config_window_is_open(), flush=True)\n"
        "instance.close_config_window_lock()\n"
        "print('solta', instance.config_window_is_open(), flush=True)\n", encoding="utf-8")
    result = subprocess.run([sys.executable, str(script)], capture_output=True, text=True, timeout=30)
    assert result.returncode == 0, result.stderr
    assert result.stdout.split("\n")[:3] == ["herdada True", "assumida True", "solta False"]
