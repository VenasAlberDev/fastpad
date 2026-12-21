"""1.0.0-beta.3: o monitor usa o store. Os laços reais dos atalhos globais (`watch_global_key` e
`watch_controller`) sobrevivem a gravações simultâneas e seguem a configuração atual (code review da
beta.1)."""
from __future__ import annotations

import json
import multiprocessing
import os
import sys
import threading
import time
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

import monitor_main as cl  # noqa: E402
from launcher import monitor as launcher_monitor  # noqa: E402
from ui.launcher import window as launcher_window  # noqa: E402
from config.store import STORE  # noqa: E402
from evdev import ecodes  # noqa: E402
from config_support import write_config  # noqa: E402
import paths  # noqa: E402
from config import schema  # noqa: E402
from config.store import ConfigStore  # noqa: E402

cl.initialize_runtime_dependencies()
F5, F6 = 63, 64
LB, RB = 310, 311


class FakeInput:
    """Teclado ou controle falso com um pipe de verdade, para o `select` do laço real."""
    name = "falso"

    def __init__(self):
        self.queue, self.held = [], set()
        self.fd, self._w = os.pipe()

    def push(self, code, value):
        (self.held.add if value else self.held.discard)(code)
        self.queue.append(types.SimpleNamespace(type=ecodes.EV_KEY, code=code, value=value))
        os.write(self._w, b"x")

    def read(self):
        os.read(self.fd, 4096)
        events, self.queue[:] = list(self.queue), []
        return events

    def active_keys(self):
        return list(self.held)

    def close(self):
        pass


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    if hasattr(cl, "CONFIG"):       # monitor anterior à 1.0.0-beta.3: caminho fixado na importação
        monkeypatch.setattr(cl, "APP_DIR", paths.config_dir())
        monkeypatch.setattr(cl, "CONFIG", paths.config_file())
    return tmp_path


@pytest.fixture
def watch(home, monkeypatch):
    """Liga um laço real a um dispositivo falso; devolve (dispositivo, aberturas, thread)."""
    device, opened, stop, threads = FakeInput(), [], threading.Event(), []
    monkeypatch.setattr(cl.evdev, "InputDevice", lambda _node: device)
    monkeypatch.setattr(cl.GLib, "idle_add", lambda _func, *args: opened.append(args))
    launcher = object.__new__(launcher_monitor.ControllerLauncher)

    def start(loop, *args):
        thread = threading.Thread(target=getattr(launcher, loop), args=("/dev/falso", *args, stop), daemon=True)
        threads.append(thread)
        thread.start()
        return device, opened, thread
    yield start
    stop.set()
    for thread in threads:
        thread.join(3)


def wait_for(condition, timeout=3.0):
    limit = time.monotonic() + timeout
    while time.monotonic() < limit:
        if condition():
            return True
        time.sleep(0.01)
    return False


def hotkey(code, **extra):
    return {**schema.defaults(), "launcher_hotkey_code": code, **extra}


def test_atalho_do_teclado_sobrevive_quando_a_configuracao_nao_pode_ser_gravada(home, watch):
    """Formato antigo + pasta sem escrita: a leitura antiga tentava migrar o arquivo, o OSError encerrava
    a thread e o atalho daquele teclado parava até reiniciar o serviço."""
    write_config(hotkey(F5, config_version=10))
    folder = paths.config_dir()
    folder.chmod(0o555)
    try:
        device, opened, thread = watch("watch_global_key")
        device.push(F5, 1)
        assert wait_for(lambda: opened), "o atalho não abriu o Launcher"
        assert thread.is_alive()
    finally:
        folder.chmod(0o755)
    assert json.loads(paths.config_file().read_text(encoding="utf-8"))["config_version"] == 10


def _keep_saving(home, start, stop):
    os.environ["HOME"] = home
    config = ConfigStore()
    start.set()
    while not stop.is_set():
        config.update(lambda data: data.update(voltas=data.get("voltas", 0) + 1))


def test_atalhos_sobrevivem_a_outro_processo_gravando_sem_parar(home, watch):
    write_config(hotkey(F5, launcher_pad_combo=[LB, RB]))
    context = multiprocessing.get_context("spawn")
    start, stop = context.Event(), context.Event()
    writer = context.Process(target=_keep_saving, args=(str(home), start, stop))
    writer.start()
    try:
        assert start.wait(20)
        device, opened, thread = watch("watch_global_key")
        for _ in range(150):        # outras teclas: cada uma consulta a configuração
            device.push(F6, 1)
            device.push(F6, 0)
            time.sleep(0.002)
        assert opened == []
        device.push(F5, 1)
        assert wait_for(lambda: len(opened) == 1)
        assert thread.is_alive()
    finally:
        stop.set()
        writer.join(20)
    assert writer.exitcode == 0
    assert json.loads(paths.config_file().read_text(encoding="utf-8"))["voltas"] > 1


def test_atalho_do_teclado_segue_a_tecla_nova_sem_reiniciar(home, watch):
    write_config(hotkey(F5))
    device, opened, _thread = watch("watch_global_key")
    device.push(F6, 1)
    device.push(F6, 0)
    time.sleep(0.1)
    assert opened == []
    ConfigStore().update(lambda data: data.update(launcher_hotkey_code=F6))
    device.push(F6, 1)
    assert wait_for(lambda: len(opened) == 1)


def test_atalho_do_controle_segue_a_combinacao_nova_sem_reiniciar(home, watch):
    write_config(schema.defaults())
    device, opened, _thread = watch("watch_controller", {}, "serial:FALSO")
    for value in (1, 0):
        device.push(LB, value)
        device.push(RB, value)
    time.sleep(0.1)
    assert opened == []
    ConfigStore().update(lambda data: data.update(launcher_pad_combo=[LB, RB]))
    device.push(LB, 1)
    device.push(RB, 1)
    assert wait_for(lambda: len(opened) == 1)


def test_atalho_do_controle_usa_o_perfil_dele(home, watch):
    """HOME + SELECT + START com o START trocado só no perfil deste controle."""
    profile = dict(schema.DEFAULT_BUTTON_MAPPING, start=RB)
    write_config({**schema.defaults(), "button_mappings": {"serial:FALSO": profile}})
    device, opened, _thread = watch("watch_controller", {}, "serial:FALSO")
    select, start, home_button = 314, 315, 316
    for code in (home_button, select, start):
        device.push(code, 1)
    time.sleep(0.15)
    assert opened == []
    device.push(start, 0)
    device.push(RB, 1)
    assert wait_for(lambda: len(opened) == 1)


class Checkbox:
    def __init__(self, active):
        self.active = active

    def get_active(self):
        return self.active


def test_nao_perguntar_novamente_muda_so_essa_opcao(home):
    """O Launcher gravava a cópia inteira que tinha na memória e desfazia o que outro processo salvou."""
    write_config(schema.defaults())
    dialog = object.__new__(launcher_window.ControllerDialog)
    dialog.config = STORE.load()
    new_app = {"name": "Novo", "command": "/bin/true", "arguments": ""}
    ConfigStore().update(lambda data: data.update(applications=[new_app], any_controller=False))
    dialog.on_confirm_checkbox(Checkbox(True))
    stored = json.loads(paths.config_file().read_text(encoding="utf-8"))
    assert stored["confirm_before_launch"] is False
    assert dialog.config["confirm_before_launch"] is False
    assert [app["name"] for app in stored["applications"]] == ["Novo"]
    assert stored["any_controller"] is False


def test_nao_perguntar_novamente_com_o_arquivo_perdido_regrava_o_que_o_launcher_tem(home):
    app = {"name": "Um", "command": "/bin/true", "arguments": ""}
    for breakage in (lambda path: path.unlink(), lambda path: path.write_text("{", encoding="utf-8")):
        write_config(schema.normalize({"config_version": 12, "applications": [app]}))
        dialog = object.__new__(launcher_window.ControllerDialog)
        dialog.config = {**STORE.load(), "_active_device_fingerprint": "serial:A"}
        breakage(paths.config_file())
        dialog.on_confirm_checkbox(Checkbox(True))
        stored = json.loads(paths.config_file().read_text(encoding="utf-8"))
        assert [item["name"] for item in stored["applications"]] == ["Um"]
        assert stored["confirm_before_launch"] is False
        assert "_active_device_fingerprint" not in stored


def test_nao_perguntar_novamente_vale_na_sessao_mesmo_sem_conseguir_gravar(home):
    write_config(schema.defaults())
    dialog = object.__new__(launcher_window.ControllerDialog)
    dialog.config = STORE.load()
    paths.config_dir().chmod(0o555)
    try:
        dialog.on_confirm_checkbox(Checkbox(True))
    finally:
        paths.config_dir().chmod(0o755)
    assert dialog.config["confirm_before_launch"] is False
