"""Os dois processos do aplicativo: locks que os coordenam e como um abre o outro.

O Launcher (serviço ou `--open-launcher`) e o configurador são processos separados. Cada um segura um lock
enquanto sua janela está aberta. Nomes de executável, opções e códigos de saída ficam só aqui.
"""
from __future__ import annotations

import fcntl
import logging
import os
import shutil
import subprocess
import sys
from pathlib import Path

from paths import config_window_lock_path, lock_screen_lock_path, lock_screen_shown_path, prompt_lock_path
from system.open_screen import lock_in_use, request_raise, withdraw

LOG = logging.getLogger("fastpad")

MONITOR_EXECUTABLE = "fastpad-monitor"
CONFIG_EXECUTABLE = "fastpad-config"
BLUETOOTH_OPTION = "--bluetooth"
SETUP_OPTION = "--system-setup"
EXIT_LAUNCHER_ALREADY_OPEN = 3

_config_lock_fd = None


def _command(executable, input_mode, device_path, *options):
    command = [shutil.which(executable) or f"/usr/bin/{executable}", *options, "--input-mode", input_mode]
    if device_path:
        command.extend(["--device", device_path])
    return command


def launcher_command(input_mode, device_path=None):
    """Linha de comando que abre o Launcher num processo avulso."""
    return _command(MONITOR_EXECUTABLE, input_mode, device_path, "--open-launcher")


def config_command(input_mode, device_path=None, edit_app_index=None):
    """Linha de comando do configurador; com `edit_app_index`, só o editor desse aplicativo."""
    command = _command(CONFIG_EXECUTABLE, input_mode, device_path)
    if edit_app_index is not None:
        command.extend(["--edit-app-index", str(edit_app_index)])
    return command


def bluetooth_command(input_mode, device_path=None):
    """Linha de comando que abre direto a janela de dispositivos Bluetooth."""
    return _command(CONFIG_EXECUTABLE, input_mode, device_path, BLUETOOTH_OPTION)


def setup_command(input_mode, device_path=None):
    """Linha de comando que abre direto a janela Preparar o sistema."""
    return _command(CONFIG_EXECUTABLE, input_mode, device_path, SETUP_OPTION)


# Variável de ambiente que o serviço deixa para o processo que o substitui ao trocar o idioma; o novo a apaga na partida.
RESTARTED_FOR_LANGUAGE = "FASTPAD_RESTARTED_FOR_LANGUAGE"


def config_restart_command(input_mode, device_path=None, debug=False, lock_fd=None):
    """O configurador de novo, pelo mesmo Python e arquivo deste processo, aberto no campo de idioma (depois de
    trocar o idioma, que só vale para o que é traduzido na abertura). `lock_fd`: a trava passada adiante
    (`hand_over_config_window_lock`)."""
    command = [sys.executable, os.path.abspath(sys.argv[0]), "--input-mode", input_mode, "--focus", "language"]
    if lock_fd is not None:
        command.extend(["--config-lock-fd", str(lock_fd)])
    if device_path:
        command.extend(["--device", device_path])
    if debug:
        command.append("--debug")
    return command


def replace_current_process(command=None):
    """Troca este processo por `command` (por padrão, o mesmo programa com as mesmas opções), com o mesmo PID: o
    systemd e quem acompanha o processo não o veem terminar. Os descritores (locks, dispositivos) se fecham na troca.
    Só volta se a troca falhar (OSError)."""
    command = list(command or sys.orig_argv)
    for handler in logging.getLogger().handlers:
        handler.flush()
    os.execv(command[0] if os.path.isabs(command[0]) else sys.executable, command)


def start(command):
    """Inicia o processo irmão, independente deste. OSError se não der."""
    return subprocess.Popen(command, start_new_session=True, close_fds=True)


def stop(process):
    """Encerra o processo irmão e espera ele sair (e soltar o lock); à força se não obedecer em 2 s."""
    process.terminate()
    try:
        process.wait(timeout=2.0)
        return True
    except subprocess.TimeoutExpired:
        process.kill()
    try:
        process.wait(timeout=1.0)
        return True
    except subprocess.TimeoutExpired:
        return False


def config_window_is_open():
    """O configurador segura a trava enquanto a janela existe; conferir não a toma (ver `lock_in_use`)."""
    return lock_in_use(config_window_lock_path())


def raise_open_screen():
    """Traz para a frente a tela do FastPad já aberta: a do configurador, que fica por cima, ou o Launcher."""
    return request_raise(config_window_lock_path()) or request_raise(prompt_lock_path())


def acquire_prompt_lock(lock_path=None):
    """Acquire exclusive prompt lock unless the settings window is open."""
    if config_window_is_open():
        LOG.info("PROMPT lock denied reason=config-window-open")
        return None
    path = Path(lock_path) if lock_path is not None else prompt_lock_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor = os.open(path, os.O_CREAT | os.O_RDWR, 0o600)
    try:
        fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
        withdraw(descriptor)
        return descriptor
    except BlockingIOError:
        os.close(descriptor)
        return None


def lock_screen_lock():
    """Só uma tela de bloqueio por sessão: o descritor da trava, que dura o processo, ou None se já houver outra."""
    return _hold(lock_screen_lock_path())


def hold_lock_screen_shown():
    """A tela de bloqueio à vista, até `release_prompt_lock`: enquanto isso o modo mouse lhe cede o controle."""
    return _hold(lock_screen_shown_path())


def lock_screen_is_shown():
    return lock_in_use(lock_screen_shown_path())


def _hold(path):
    descriptor = os.open(path, os.O_CREAT | os.O_RDWR, 0o600)
    try:
        fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return descriptor
    except BlockingIOError:
        os.close(descriptor)
        return None


def release_prompt_lock(descriptor):
    if descriptor is None:
        return
    try:
        fcntl.flock(descriptor, fcntl.LOCK_UN)
    except OSError:
        pass
    try:
        os.close(descriptor)
    except OSError:
        pass


def acquire_config_window_lock():
    """O configurador segura este lock enquanto a janela existe (espera se outro o tiver)."""
    global _config_lock_fd
    path = config_window_lock_path()
    descriptor = os.open(path, os.O_CREAT | os.O_RDWR, 0o600)
    fcntl.flock(descriptor, fcntl.LOCK_EX)
    withdraw(descriptor)
    _config_lock_fd = descriptor
    LOG.debug("CONFIG_WINDOW lock acquired path=%s pid=%s", path, os.getpid())
    return descriptor


def hand_over_config_window_lock():
    """Deixa a trava presa para o processo que vai substituir este pelo exec: o descritor fica aberto e herdável, e
    este processo deixa de cuidar dele. Devolve o descritor (None se não havia trava)."""
    global _config_lock_fd
    descriptor, _config_lock_fd = _config_lock_fd, None
    if descriptor is not None:
        os.set_inheritable(descriptor, True)
    return descriptor


def adopt_config_window_lock(descriptor):
    """Assume a trava herdada pelo exec (`hand_over_config_window_lock`). O `flock` é do descritor aberto, que
    continua o mesmo: a trava não fica solta em nenhum instante. Descritor inválido: toma a trava do jeito comum."""
    global _config_lock_fd
    try:
        fcntl.flock(descriptor, fcntl.LOCK_EX)
        os.set_inheritable(descriptor, False)
    except OSError:
        LOG.warning("The inherited settings window lock (fd %s) is not valid; taking it again", descriptor)
        return acquire_config_window_lock()
    withdraw(descriptor)
    _config_lock_fd = descriptor
    LOG.debug("CONFIG_WINDOW lock inherited pid=%s", os.getpid())
    return descriptor


def release_config_window_lock():
    """Solta o lock sem fechar o descritor (para poder retomá-lo)."""
    if _config_lock_fd is None:
        return
    try:
        fcntl.flock(_config_lock_fd, fcntl.LOCK_UN)
        LOG.debug("CONFIG_WINDOW lock released temporarily pid=%s", os.getpid())
    except OSError:
        LOG.exception("Failed to release the settings window lock")


def reacquire_config_window_lock():
    if _config_lock_fd is None:
        return
    try:
        fcntl.flock(_config_lock_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        LOG.debug("CONFIG_WINDOW lock reacquired pid=%s", os.getpid())
    except OSError:
        LOG.warning("Another process took the lock while the Launcher was starting")


def close_config_window_lock():
    """Solta o lock de vez, ao sair do configurador."""
    global _config_lock_fd
    descriptor, _config_lock_fd = _config_lock_fd, None
    if descriptor is None:
        return
    try:
        fcntl.flock(descriptor, fcntl.LOCK_UN)
        os.close(descriptor)
        LOG.debug("CONFIG_WINDOW lock released")
    except OSError:
        LOG.exception("Failed to free the settings window lock")
