"""Quando conectar um controle abre o menu (regra em docs/architecture/decisions.md).

Só abre sozinho sem aplicativo do Launcher (nem programa iniciado por ele) em execução e quando os controles
conectados passam de nenhum para um. O atalho global abre sempre. Cada caso decidido na beta.5 tem um teste.
"""
from __future__ import annotations

import sys
import threading
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

import monitor_main as cl  # noqa: E402
from launcher import monitor as launcher_monitor  # noqa: E402
from evdev import ecodes  # noqa: E402
import monitor_support  # noqa: E402
from config_support import sample_config, write_config  # noqa: E402

cl.initialize_runtime_dependencies()

SPECIFIC = {"name": "Jogo", "command": "/bin/true", "autostart_on_connect": True, "autostart_devices": ["serial:B"]}


class FakePad:
    name = "Pad falso"

    def __init__(self, path):
        self.path = path

    def capabilities(self, **_kwargs):
        return {ecodes.EV_KEY: [ecodes.BTN_SOUTH]}

    def close(self):
        pass


class Monitor:
    """O monitor de verdade, sem udev, janelas nem threads de leitura; `running` é o que está aberto."""

    def __init__(self):
        self.running, self.check_threads, self.offered = "", [], []
        self.launcher = launcher = launcher_monitor.ControllerLauncher.__new__(launcher_monitor.ControllerLauncher)
        launcher.watchers, launcher.recent_devices = {}, {}
        launcher.device_fingerprints, launcher.fingerprint_nodes = {}, {}
        launcher.active_prompt, launcher.last_global_shortcut = None, 0.0
        launcher.watch_controller = lambda *_a, **_k: None
        launcher.open_apps = SimpleNamespace(running=self._running, is_open=lambda _app: False)
        launcher.offer = lambda node, _properties, **options: self.offered.append((node, options))

    def _running(self, _apps):
        self.check_threads.append(threading.current_thread())
        if isinstance(self.running, Exception):
            raise self.running
        return self.running

    def connect(self, serial, node, initial=False, settle=True):
        """Conecta e devolve os nós que pediram para abrir o menu."""
        self.offered.clear()
        self.launcher.register_gamepad(
            f"/dev/input/event{node}", {"ID_SERIAL_SHORT": serial, "ID_VENDOR": "8BitDo"}, initial)
        if settle:
            self.settle()
        return [node for node, _options in self.offered]

    def settle(self):
        monitor_support.settle()

    def disconnect(self, node):
        self.launcher.remove_gamepad(f"/dev/input/event{node}", {})


@pytest.fixture
def monitor(monkeypatch, tmp_path):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setattr(cl.evdev, "InputDevice", FakePad)
    return Monitor()


def configure(any_controller=True, listed=(), apps=None):
    write_config({**sample_config(), "any_controller": any_controller,
                  "autolaunch_devices": [{"id": item, "name": item} for item in listed],
                  **({"applications": apps} if apps is not None else {})})


FILTERS = pytest.mark.parametrize("options", [
    {"any_controller": True}, {"any_controller": False, "listed": ("serial:A", "serial:B")}],
    ids=["qualquer", "marcados"])


@FILTERS
def test_primeiro_controle_sem_aplicativo_aberto_abre(monitor, options):
    configure(**options)
    assert monitor.connect("A", 7) == ["/dev/input/event7"]


@pytest.mark.parametrize("vendor", ["8BitDo", "Microsoft"])
def test_sem_controle_escolhido_nenhum_abre_ao_conectar(monitor, vendor):
    """Até a beta.5, com "qualquer controle" desligado e nada marcado, os 8BitDo ainda abriam."""
    configure(any_controller=False)
    monitor.launcher.register_gamepad("/dev/input/event7", {"ID_SERIAL_SHORT": "A", "ID_VENDOR": vendor}, False)
    monitor.settle()
    assert monitor.offered == []


@FILTERS
def test_com_outro_controle_conectado_nao_abre(monitor, options):
    configure(**options)
    monitor.connect("A", 7)
    assert monitor.connect("B", 8) == []


@FILTERS
def test_com_aplicativo_aberto_nao_abre(monitor, options):
    configure(**options)
    monitor.running = "Heroic"
    assert monitor.connect("A", 7) == []
    monitor.disconnect(7)                              # caiu e voltou
    assert monitor.connect("A", 7) == []


def test_aplicativo_fechado_depois_com_um_controle_ainda_conectado_nao_abre(monitor):
    configure()
    monitor.running = "Heroic"
    monitor.connect("A", 7)
    monitor.running = ""
    assert monitor.connect("B", 8) == []


def test_aplicativo_fechado_depois_sem_controle_conectado_abre(monitor):
    configure()
    monitor.running = "Heroic"
    monitor.connect("A", 7)
    monitor.running = ""
    monitor.disconnect(7)
    assert monitor.connect("B", 8) == ["/dev/input/event8"]


def test_controle_fora_da_lista_tambem_conta_como_conectado(monitor):
    configure(any_controller=False, listed=("serial:A",))
    assert monitor.connect("FORA", 6) == []
    assert monitor.connect("A", 7) == []


def test_controle_ja_ligado_quando_o_monitor_iniciou_conta(monitor):
    configure()
    assert monitor.connect("A", 7, initial=True) == []
    assert monitor.connect("B", 8) == []


def test_varios_nos_do_mesmo_controle_sao_um_controle(monitor):
    configure()
    assert monitor.connect("A", 7) == ["/dev/input/event7"]
    assert monitor.connect("A", 8) == []               # segundo nó do mesmo controle
    monitor.disconnect(7)
    assert monitor.connect("B", 9) == []               # o nó 8 ainda está ligado
    monitor.disconnect(8)
    monitor.disconnect(9)
    assert monitor.connect("B", 9) == ["/dev/input/event9"]


@pytest.mark.parametrize("any_controller", [True, False])
def test_inicio_automatico_especifico_vale_com_outro_controle_conectado(monitor, any_controller):
    configure(any_controller=any_controller, apps=[SPECIFIC])
    monitor.connect("A", 7)
    assert monitor.connect("B", 8) == ["/dev/input/event8"]
    assert monitor.offered[0][1]["autostart"] is True


def test_inicio_automatico_para_qualquer_controle_nao_e_excecao(monitor):
    configure(apps=[{**SPECIFIC, "autostart_devices": []}])
    monitor.connect("A", 7)
    assert monitor.connect("B", 8) == []


def test_inicio_automatico_especifico_com_outro_aplicativo_aberto_nao_inicia(monitor):
    configure(apps=[SPECIFIC])
    monitor.running = "Heroic"
    assert monitor.connect("B", 8) == []


def test_atalho_global_abre_sempre(monitor):
    configure()
    monitor.running = "Heroic"
    monitor.connect("A", 7)
    monitor.connect("B", 8)
    monitor.launcher.toggle_open_screen = lambda: False
    monitor.launcher.open_from_global_shortcut("/dev/input/event7", {}, "serial:A")
    assert monitor.offered == [("/dev/input/event7", {"force": True})]


def test_atalho_global_apertado_de_novo_logo_depois_e_atendido(monitor, monkeypatch):
    """Teste da beta.13: apertos rápidos (0,4 s entre eles) eram ignorados por 1,2 s depois do anterior; só a duplicata
    do mesmo aperto, que chega em milissegundos por outro caminho, deve ser descartada."""
    configure()
    clock, toggles = [100.0], []
    monkeypatch.setattr(launcher_monitor, "time", SimpleNamespace(monotonic=lambda: clock[0]))
    monitor.launcher.toggle_open_screen = lambda: toggles.append(clock[0]) or True
    for moment in (100.0, 100.01, 100.4, 100.8):
        clock[0] = moment
        monitor.launcher.open_from_global_shortcut("/dev/input/event7", {}, "serial:A")
    assert toggles == [100.0, 100.4, 100.8]


def test_atalho_global_abre_sem_controle_escolhido(monitor, monkeypatch):
    """Sem o filtro de fabricante, o atalho segue abrindo a janela de qualquer controle."""
    configure(any_controller=False)
    opened = []
    monkeypatch.setattr(launcher_monitor, "acquire_prompt_lock", lambda: 99)
    monkeypatch.setattr(launcher_monitor, "ControllerDialog",
                        lambda node, *_a, **_k: opened.append(node) or SimpleNamespace(show=lambda: None))
    del monitor.launcher.offer                          # o `offer` de verdade
    monitor.launcher.toggle_open_screen = lambda: False
    monitor.launcher.open_from_global_shortcut("/dev/input/event7", {"ID_VENDOR": "Microsoft"}, "serial:A")
    assert opened == ["/dev/input/event7"]


def test_a_consulta_de_processos_nao_roda_no_laco_principal(monitor):
    """`flatpak ps` pode levar 1 s por aplicativo."""
    configure()
    monitor.connect("A", 7)
    assert monitor.check_threads and threading.main_thread() not in monitor.check_threads


def test_controle_que_caiu_durante_a_consulta_nao_abre(monitor):
    configure()
    monitor.connect("A", 7, settle=False)
    monitor.disconnect(7)
    monitor.settle()
    assert monitor.offered == []


def test_falha_na_consulta_nao_impede_a_abertura(monitor):
    configure()
    monitor.running = RuntimeError("proc ilegível")
    assert monitor.connect("A", 7) == ["/dev/input/event7"]


def scan_at_startup(monitor, serials):
    """O monitor inicia com estes controles já ligados, na ordem em que o udev os lista."""
    devices = [SimpleNamespace(device_node=f"/dev/input/event{node}",
                               properties={"ID_INPUT_JOYSTICK": "1", "ID_SERIAL_SHORT": serial, "ID_VENDOR": "8BitDo"})
               for node, serial in serials]
    monitor.launcher.context = SimpleNamespace(list_devices=lambda **_k: list(devices))
    monitor.launcher.register_global_key_device = lambda _node: None
    monitor.offered.clear()
    monitor.launcher.scan_existing_gamepads()
    monitor.settle()
    return [node for node, _options in monitor.offered]


def test_controle_marcado_sozinho_no_arranque_abre(monitor):
    configure(any_controller=False, listed=("serial:A",))
    assert scan_at_startup(monitor, [(7, "A")]) == ["/dev/input/event7"]


@pytest.mark.parametrize("order", [[(7, "A"), (8, "B")], [(8, "B"), (7, "A")]], ids=["A-primeiro", "B-primeiro"])
def test_dois_controles_no_arranque_nao_dependem_da_ordem_do_udev(monitor, order):
    """Code review: com A marcado e B fora da lista, abria ou não conforme a ordem da enumeração."""
    configure(any_controller=False, listed=("serial:A",))
    assert scan_at_startup(monitor, order) == []
