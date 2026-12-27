"""A tela de bloqueio inteira, com um bloqueio de mentira (`fake_lock.py`): D-Bus, acessibilidade e servidor X próprios do teste."""
from __future__ import annotations

import atexit
import os
import shutil
import subprocess
import sys
import threading
import time
import types
from pathlib import Path

import pytest

import gui_support

gui_support.bootstrap()
os.environ.update(NO_AT_BRIDGE="1",                 # como no lock_main.py
                  GIO_USE_VFS="local")              # sem o gvfs, que montaria uma pasta no HOME do teste
if not shutil.which("dbus-daemon") or not Path("/usr/libexec/at-spi-bus-launcher").exists():
    pytest.skip("sem dbus-daemon ou at-spi2-core", allow_module_level=True)

# O barramento da sessão, só deste arquivo, antes do GTK: ele se liga ao que achar ao carregar, e o Gio guarda essa ligação.
# Com o de verdade, o teste falaria com o bloqueio de quem desenvolve. O da acessibilidade nasce deste.
DAEMON = subprocess.Popen(["dbus-daemon", "--session", "--nofork", "--print-address=1"], stdout=subprocess.PIPE, text=True,
                          preexec_fn=gui_support._die_with_parent)
atexit.register(DAEMON.terminate)
ADDRESS = os.environ["DBUS_SESSION_BUS_ADDRESS"] = DAEMON.stdout.readline().strip()

from launcher.monitor import ControllerLauncher  # noqa: E402
from ui.gtk import Gdk, GdkPixbuf, Gio, Gtk  # noqa: E402
from ui.login import lock_window  # noqa: E402

FAKE = Path(gui_support.__file__).with_name("fake_lock.py")


class FakePad:
    """Nenhum controle de verdade."""

    def __init__(self, screen, on_connected=None, on_used=None):
        self.screen, self.grabbed, self.stopped = screen, None, False

    def start(self): pass
    def set_grabbed(self, enabled): self.grabbed = enabled
    def stop(self): self.stopped = True


class FakeWaiting:
    """O controle que espera um botão; `press` o aperta."""

    def __init__(self, on_press): self.press, self.grabbed, self.stopped = on_press, None, False

    def start(self): pass
    def set_grabbed(self, enabled): self.grabbed = enabled
    def stop(self): self.stopped = True


class FakeSession:
    active = True

    def __init__(self, on_change): self.on_change = on_change


@pytest.fixture(autouse=True)
def own_bus():
    """Nenhum teste começa se a ligação não for com o barramento daqui."""
    assert ADDRESS.endswith(f"guid={Gio.bus_get_sync(Gio.BusType.SESSION, None).get_guid()}"), "barramento real"


@pytest.fixture
def original():
    env = {name: value for name, value in os.environ.items() if name != "NO_AT_BRIDGE"}
    process = subprocess.Popen([sys.executable, str(FAKE)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True,
                               env=dict(env, GTK_USE_PORTAL="0"), preexec_fn=gui_support._die_with_parent)
    process.said = []
    threading.Thread(target=lambda: [process.said.append(line.strip()) for line in process.stdout], daemon=True).start()
    assert until(lambda: "pronto" in process.said)

    def tell(text):
        process.stdin.write(text + "\n")
        process.stdin.flush()
    process.tell = tell
    yield process
    process.kill()
    process.wait(timeout=5)


@pytest.fixture
def watcher(original, monkeypatch):
    monkeypatch.setattr(lock_window, "Session", FakeSession)
    watcher = lock_window.LockWatcher(make_pad=FakePad)
    yield watcher
    watcher.close()


@pytest.fixture
def patient(original, monkeypatch):
    """O bloqueio com a escolha "quando um botão do controle é apertado"."""
    monkeypatch.setattr(lock_window, "Session", FakeSession)
    watcher = lock_window.LockWatcher(make_pad=FakePad, on_button=lambda: True, make_waiting=FakeWaiting)
    yield watcher
    watcher.close()


def until(condition, seconds=8):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        while Gtk.events_pending():
            Gtk.main_iteration_do(False)
        if condition():
            return True
        time.sleep(0.005)
    return False


def lock(watcher, original):
    original.tell("lock")
    assert until(lambda: watcher.pad is not None), "a nossa tela não entrou no bloqueio"
    return watcher.screen


def write(screen, text):
    for character in text:
        screen.on_action("type", character)


def test_erra_acerta_e_sai(original, watcher):
    screen = lock(watcher, original)
    write(screen, "errada")
    assert until(lambda: screen.state.typed == 6)
    screen.on_action("enter", None)
    assert until(lambda: "senha errada" in original.said)
    assert until(lambda: screen.state.failed) and screen.state.message == "Senha incorreta"
    write(screen, "cer")
    assert until(lambda: screen.state.typed == 3)
    original.tell("type t")
    assert until(lambda: screen.state.typed == 4)
    write(screen, "a")
    screen.on_action("enter", None)
    assert until(lambda: "senha certa" in original.said)
    pad = watcher.pad
    assert until(lambda: watcher.plug is None) and pad.stopped


def test_a_nossa_janela_fica_dentro_da_do_bloqueio_e_a_acompanha_na_troca_de_monitor(original, watcher):
    lock(watcher, original)
    first, plug = watcher.stage.find()[0], watcher.plug
    assert watcher.stage._viewable(plug.get_window().get_xid())
    original.tell("refresh")
    assert until(lambda: watcher.pad is not None and watcher.plug is not plug and watcher.plug is not None)
    assert watcher.stage.find()[0] != first
    write(watcher.screen, "a")
    assert until(lambda: watcher.screen.state.typed == 1)


def test_original_ocupado_nao_tira_a_nossa_tela(original, watcher):
    screen = lock(watcher, original)
    original.tell("slow 1.6")
    until(lambda: False, 2.2)
    assert watcher.screen is screen
    write(screen, "a")
    assert until(lambda: screen.state.typed == 1)


@pytest.mark.parametrize("ready", (True, False), ids=("em uso", "ainda procurando o original"))
def test_o_tempo_parado_ao_suspender_nao_conta_como_silencio_do_original(original, watcher, monkeypatch, ready):
    """Ao suspender, o servidor X e o original param com a nossa tela posta: ao acordar, ela já estaria fora do prazo."""
    monkeypatch.setattr(lock_window, "PATIENCE", 1.2)
    if ready:
        lock(watcher, original)
    else:
        monkeypatch.setattr(watcher, "connect", lambda pid, connect=watcher.connect: time.sleep(0.3) or connect(pid))
        original.tell("lock")
        assert until(lambda: watcher.plug is not None)
    original.tell("slow 2.4")
    plug = watcher.plug
    until(lambda: False, 0.35)                              # já há um pedido sem resposta
    time.sleep(1.8)                                         # este processo também parado
    assert not until(lambda: watcher.plug is not plug, 1.5)
    assert until(lambda: watcher.pad is not None)


def test_em_segundo_plano_o_silencio_do_original_nao_conta(original, watcher, monkeypatch):
    monkeypatch.setattr(lock_window, "PATIENCE", 0.6)
    lock(watcher, original)
    plug, watcher.session.active = watcher.plug, False
    original.tell("slow 2")
    assert not until(lambda: watcher.plug is not plug, 2.5)


def test_original_calado_por_muito_tempo_fica_a_vista(original, watcher, monkeypatch):
    monkeypatch.setattr(lock_window, "PATIENCE", 0.6)
    lock(watcher, original)
    original.tell("slow 3")
    assert until(lambda: watcher.plug is None, 2.5)


@pytest.mark.parametrize("wake", (True, False), ids=("ao voltar à frente", "ao perder a janela antiga"))
def test_a_janela_refeita_e_coberta_antes_do_aviso(original, watcher, wake):
    """Ao acordar, o original põe uma janela nova por cima e só depois avisa: até lá, era ele que se via."""
    lock(watcher, original)
    plug = watcher.plug
    original.tell("refresh 0.8")
    if wake:
        watcher.session.on_change(True)
    assert until(lambda: watcher.plug not in (None, plug), 0.6)
    moved = watcher.plug
    assert until(lambda: watcher.pad is not None)
    assert not until(lambda: watcher.plug is not moved, 1)     # o aviso não refaz o que já está posto
    write(watcher.screen, "a")
    assert until(lambda: watcher.screen.state.typed == 1)


def test_a_letra_do_teclado_fisico_aparece_sem_esperar_a_proxima_leitura(original, watcher, monkeypatch):
    screen = lock(watcher, original)
    monkeypatch.setattr(lock_window, "AWAKE_EVERY", 5000)
    monkeypatch.setattr(lock_window, "ASLEEP_EVERY", 5000)
    until(lambda: False, 0.4)                               # a última leitura com o ritmo de antes já passou
    for count in (1, 2, 3):
        original.tell("type x")
        assert until(lambda: screen.state.typed == count, 2), count
    original.tell("sleep")
    assert until(lambda: screen.state.typed == 0, 2)
    original.tell("type x")
    assert until(lambda: screen.state.typed == 1, 2)


def test_original_lento_nao_para_a_nossa_tela(original, watcher):
    """A tela é desenhada na mesma linha que atende o controle: esperar por ele ali travaria a navegação."""
    screen = lock(watcher, original)
    screen.update(family="xbox")
    original.tell("slow 1.0")
    until(lambda: False, 0.3)
    longest, end = 0.0, time.monotonic() + 0.5
    while time.monotonic() < end:
        before = time.monotonic()
        screen.on_action("type", "a") if not screen.state.typed and watcher.worker.pending < 2 else screen.move("right")
        until(lambda: True)
        longest = max(longest, time.monotonic() - before)
    assert longest < 0.35
    assert until(lambda: screen.state.typed)


def test_original_que_morre_leva_a_nossa_tela_e_a_proxima_vez_funciona(original, watcher):
    lock(watcher, original)
    original.kill()
    assert until(lambda: watcher.plug is None)


def test_quando_o_original_dorme_a_senha_some_e_escrever_o_acorda(original, watcher):
    screen = lock(watcher, original)
    write(screen, "abc")
    assert until(lambda: screen.state.typed == 3)
    original.tell("sleep")
    assert until(lambda: screen.state.typed == 0 and not watcher.talk.reading.awake)
    watcher.used = float("-inf")
    write(screen, "a")
    assert until(lambda: watcher.talk.reading.awake and screen.state.typed == 1)


def test_em_segundo_plano_o_controle_e_solto(original, watcher):
    lock(watcher, original)
    assert watcher.pad.grabbed
    watcher.session.on_change(False)
    assert watcher.pad.grabbed is False


def test_com_a_tela_a_vista_o_modo_mouse_cede_o_controle(original, watcher):
    """O serviço é outro processo: quem lhe diz que há uma tela aberta é uma trava."""
    service = types.SimpleNamespace(active_prompt=None)
    assert not ControllerLauncher.fastpad_screen_open(service)
    lock(watcher, original)
    assert ControllerLauncher.fastpad_screen_open(service)
    watcher.uncover()
    assert not ControllerLauncher.fastpad_screen_open(service)


def test_comecar_com_a_sessao_ja_bloqueada(original, monkeypatch):
    monkeypatch.setattr(lock_window, "Session", FakeSession)
    original.tell("lock")
    time.sleep(0.5)
    watcher = lock_window.LockWatcher(make_pad=FakePad)
    assert until(lambda: watcher.pad is not None)
    watcher.close()


def test_avisa_a_cada_bloqueio_antes_de_a_tela_aparecer(original, watcher):
    """É quando o volume dos sons é relido: a pessoa pode tê-lo mudado desde o último."""
    seen = []
    watcher.on_locked = lambda: seen.append(watcher.screen)
    original.tell("lock")
    assert until(lambda: watcher.pad is not None)
    assert seen == [None]


def test_espera_o_botao_do_controle_com_a_original_a_vista(original, patient):
    service = types.SimpleNamespace(active_prompt=None)
    original.tell("lock")
    assert until(lambda: patient.waiting is not None)
    waiting = patient.waiting
    assert waiting.grabbed and ControllerLauncher.fastpad_screen_open(service)      # no modo mouse, o controle vem para cá
    original.tell("refresh")
    assert not until(lambda: patient.plug is not None, 0.8) and patient.waiting is waiting
    waiting.press()
    waiting.press()                                         # dois botões juntos: uma tela só
    assert until(lambda: patient.pad is not None) and waiting.stopped and patient.waiting is None
    assert patient.screen.state.original and ControllerLauncher.fastpad_screen_open(service)
    plug = patient.plug
    original.tell("refresh")                                # outro monitor: quem já apertou não aperta de novo
    assert until(lambda: patient.plug not in (None, plug) and patient.pad is not None)
    write(patient.screen, "certa")
    patient.screen.on_action("enter", None)
    assert until(lambda: patient.plug is None) and patient.waiting is None
    assert not ControllerLauncher.fastpad_screen_open(service)


def test_a_tela_do_sistema_volta_e_o_botao_traz_a_nossa_de_novo(original, patient):
    original.tell("lock")
    assert until(lambda: patient.waiting is not None)
    for _time in range(2):
        patient.waiting.press()
        assert until(lambda: patient.pad is not None)
        patient.screen.on_action("original", None)
        assert until(lambda: patient.waiting is not None) and patient.plug is None
        assert not until(lambda: patient.plug is not None, 0.5)


def test_desbloquear_pela_original_encerra_a_espera(original, patient):
    service = types.SimpleNamespace(active_prompt=None)
    original.tell("lock")
    assert until(lambda: patient.waiting is not None)
    waiting = patient.waiting
    patient.session.on_change(False)
    assert waiting.grabbed is False
    patient.session.on_change(True)
    original.tell("type certa")
    until(lambda: False, 0.1)                               # duas ordens juntas seriam lidas de uma vez
    original.tell("enter")
    assert until(lambda: patient.waiting is None) and waiting.stopped
    waiting.press()
    assert not until(lambda: patient.plug is not None, 0.3)
    assert not ControllerLauncher.fastpad_screen_open(service)


def test_sem_a_escolha_a_nossa_vem_sozinha_e_nao_oferece_a_do_sistema(original, watcher):
    assert not lock(watcher, original).state.original and watcher.waiting is None


def test_travada_e_encerrada_pelo_kernel(original, tmp_path):
    """Outro processo faz o papel do nosso, trava com a tela posta, e sai sozinho."""
    code = f"""
import sys, time
sys.path[:0] = {[str(FAKE.parents[2] / "src"), str(FAKE.parent), str(FAKE.parents[1] / "gui/login")]!r}
from ui.gtk import Gtk
from ui.login import lock_window
lock_window.HUNG_SECONDS = 1
class Pad:
    def __init__(self, *_a, **_k): pass
    start = stop = lambda self: None
    def set_grabbed(self, _enabled): print("posta", flush=True); time.sleep(20)
watcher = lock_window.LockWatcher(make_pad=Pad)
Gtk.main()
"""
    original.tell("lock")
    ours = subprocess.Popen([sys.executable, "-c", code], stdout=subprocess.PIPE, text=True)
    assert ours.stdout.readline().strip() == "posta"
    assert ours.wait(timeout=6) == -14                              # SIGALRM


def test_o_fundo_escolhido_aparece_e_a_troca_vale_no_proximo_bloqueio(original, monkeypatch, tmp_path):
    monkeypatch.setattr(lock_window, "Session", FakeSession)
    chosen = {"path": ""}

    def picture(name, color):
        image = GdkPixbuf.Pixbuf.new(GdkPixbuf.Colorspace.RGB, False, 8, 64, 36)
        image.fill(color)
        image.savev(str(tmp_path / name), "png", [], [])
        return str(tmp_path / name)

    def corner(screen):
        assert until(lambda: screen.background)
        return tuple(Gdk.pixbuf_get_from_surface(screen.background, 3, 3, 1, 1).get_pixels()[:3])
    chosen["path"] = picture("a.png", 0xC02040FF)
    watcher = lock_window.LockWatcher(make_pad=FakePad, wallpaper=lambda: chosen["path"])
    try:
        assert corner(lock(watcher, original)) == (0xC0, 0x20, 0x40)
        write(watcher.screen, "certa")
        watcher.screen.on_action("enter", None)
        assert until(lambda: watcher.plug is None)
        chosen["path"] = picture("b.png", 0x2040C0FF)
        assert corner(lock(watcher, original)) == (0x20, 0x40, 0xC0)
    finally:
        watcher.close()
