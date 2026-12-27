#!/usr/bin/env python3
"""Contorno privilegiado opcional para falha de reconexão Bluetooth (`L2CAP PSM 17` / SSP, 1.1.0).

Alguns controles BR/EDR compatíveis com DualShock 4 falham ao reconectar pelo botão PS/Home porque
abrem o canal HID (`PSM 17`) antes da criptografia, sendo barrados pelo kernel enquanto o **SSP**
está ativo no adaptador (`bluez/bluez#2380`).

Quando ativado pelo usuário na janela Bluetooth (uma vez, via `pkexec`), este módulo instala e
mantém o serviço `fastpad-bt-ssp.service` (`After=bluetooth.service`, `PartOf=bluetooth.service`):
- desliga `secure-conn` e `ssp` fora de pareamento (usando ciclo rápido `power off -> sc off ->
  ssp off -> power on` apenas se o firmware recusar a troca ao vivo e não houver dispositivo
  conectado no adaptador);
- religa `ssp` automaticamente enquanto `Adapter1.Discovering` estiver ativo (para não atrapalhar o
  pareamento de controles, fones ou teclados novos) e aguarda 15 s após o fim da busca antes de
  voltar a desligar `ssp` (preservando o handshake `Pair()` + `Connect()`);
- ao ser desativado (ou na remoção do FastPad), remove a unidade e restaura `ssp on` + `sc on`.
"""
from __future__ import annotations

import ctypes
import logging
import os
import re
import signal
import subprocess
import sys
import tempfile
import threading
from pathlib import Path
from typing import Callable

if not __package__:
    # Roda como root a partir da pasta do pacote: um __pycache__ ali não é do dpkg e sobraria na remoção.
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from devices.bluetooth.rules import (  # noqa: E402
    BtmgmtAdapterInfo,
    ErrorCode,
    adapter_index_from_path,
    parse_btmgmt_info,
)

try:
    import dbus
    import dbus.bus
    import dbus.mainloop.glib
except Exception:  # pragma: no cover
    dbus = None

LOG = logging.getLogger("fastpad.bluetooth.ssp")

UNIT_NAME = "fastpad-bt-ssp.service"
DEFAULT_UNIT_PATH = Path("/etc/systemd/system") / UNIT_NAME
DEFAULT_BTMGMT_BIN = "/usr/bin/btmgmt"
DEFAULT_SYSTEMCTL_BIN = "/usr/bin/systemctl"
POST_DISCOVERY_DELAY_S = 15.0
# O `btmgmt` 5.72 só termina quando o `--timeout` dele vence: cada comando leva esse tempo.
BTMGMT_TIMEOUT_S = 1
BTMGMT_KILL_AFTER_S = 5
# Código de saída de `disable`: o serviço saiu, mas algum adaptador não voltou ao padrão.
EXIT_NOT_RESTORED = 3
# Cópia do root deste módulo, para o AppImage e o código-fonte, cujos arquivos o usuário pode mudar. Quem a cria e a remove
# é "Preparar o sistema" (`system/system_setup.py`, `resources/setup/setup.sh`).
ROOT_COPY = Path("/opt/fastpad-bluetooth")
COPIED_FILES = ("devices/__init__.py", "devices/bluetooth/__init__.py", "devices/bluetooth/rules.py",
                "devices/bluetooth/ssp_helper.py")

BLUEZ_BUS_NAME = "org.bluez"
DBUS_BUS_NAME = "org.freedesktop.DBus"
DBUS_OBJ_MANAGER_IFACE = "org.freedesktop.DBus.ObjectManager"
DBUS_PROPERTIES_IFACE = "org.freedesktop.DBus.Properties"
ADAPTER_IFACE = "org.bluez.Adapter1"
DEVICE_IFACE = "org.bluez.Device1"


def is_ssp_workaround_enabled(unit_path: Path | str = DEFAULT_UNIT_PATH) -> bool:
    """True quando o serviço `fastpad-bt-ssp.service` está instalado em `/etc/systemd/system/`."""
    try:
        return Path(unit_path).is_file()
    except OSError:
        return False


def helper_script_path() -> Path:
    return Path(__file__).resolve()


def only_root_can_change(script: Path) -> bool:
    """O script, o código que ele importa e as pastas acima só podem ser mudados pelo root.

    O serviço roda este arquivo como root em toda partida: a partir de uma pasta do usuário (o código-fonte, por
    exemplo), qualquer programa dele ganharia o root sem senha.
    """
    try:
        paths = [script, *script.parents, *script.parents[1].rglob("*")]
        return all(info.st_uid == 0 and not info.st_mode & 0o022 for info in (path.stat() for path in paths))
    except (OSError, IndexError):
        return False


def root_copy_state(copy: Path = ROOT_COPY) -> str:
    """"missing", "outdated" (de outra versão do FastPad) ou "current"."""
    source = helper_script_path().parents[2]
    try:
        if not (copy / COPIED_FILES[-1]).is_file():
            return "missing"
        same = all((copy / name).read_bytes() == (source / name).read_bytes() for name in COPIED_FILES)
    except OSError:
        return "outdated"
    return "current" if same else "outdated"


def unit_helper(unit_path: Path | str) -> Path | None:
    """O módulo que o serviço instalado roda, lido da unidade."""
    try:
        text = Path(unit_path).read_text(encoding="utf-8")
    except OSError:
        return None
    found = re.search(r'^ExecStart="[^"]*" "([^"]*)" daemon$', text, re.MULTILINE)
    return Path(found.group(1)) if found else None


def privileged_helper(enabled: bool, *, copy: Path = ROOT_COPY, unit_path: Path | str = DEFAULT_UNIT_PATH) -> Path | None:
    """O módulo que o `pkexec` pode rodar: este, se só o root o muda; senão a cópia do root. None se é preciso preparar o
    sistema antes. Para desligar serve também o que o serviço já usa, mesmo de outra versão."""
    own = helper_script_path()
    if only_root_can_change(own):
        return own
    helper = copy / COPIED_FILES[-1]
    if root_copy_state(copy) == "current" and only_root_can_change(helper):
        return helper
    if not enabled:
        helper = unit_helper(unit_path)
        if helper is not None and only_root_can_change(helper):
            return helper
    return None


def set_ssp_workaround_privileged(
    enabled: bool,
    *,
    helper_path: Path | str | None = None,
    pkexec_bin: str = "pkexec",
    runner: Callable[..., subprocess.CompletedProcess] = subprocess.run,
) -> tuple[bool, ErrorCode | None, str]:
    """Ativa ou desativa o serviço de sistema pedindo autorização única ao Polkit (`pkexec`)."""
    script = Path(helper_path) if helper_path is not None else privileged_helper(enabled) or helper_script_path()
    action = "enable" if enabled else "disable"
    try:
        result = runner(
            [pkexec_bin, str(script), action],
            capture_output=True,
            text=True,
            check=False,
        )
    except OSError as exc:
        return False, "FAILED", str(exc)

    if result.returncode == 0:
        return True, None, ""
    detail = (result.stderr or result.stdout or "").strip()
    # Códigos padrão do pkexec(1): 126 = diálogo cancelado pelo usuário; 127 = não autorizado.
    if result.returncode in (126, 127):
        return False, "PERMISSION_DENIED", detail
    if result.returncode == EXIT_NOT_RESTORED and not enabled:
        return False, "SSP_NOT_RESTORED", detail
    return False, "FAILED", detail


def _run_btmgmt(
    runner: Callable[..., subprocess.CompletedProcess], btmgmt_bin: str, *args: str
) -> subprocess.CompletedProcess | None:
    """Executa o `btmgmt`; `None` se não abriu ou não terminou.

    A entrada precisa ser um pipe (`input=""`): com `/dev/null`, que é a entrada de um serviço do
    systemd, o `btmgmt` trava para sempre sem executar nada.
    """
    try:
        return runner(
            [btmgmt_bin, "--timeout", str(BTMGMT_TIMEOUT_S), *args],
            input="",
            capture_output=True,
            text=True,
            check=False,
            timeout=BTMGMT_KILL_AFTER_S,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        LOG.error("btmgmt %s failed: %s", " ".join(args), exc)
        return None


def read_btmgmt_adapters(
    *,
    btmgmt_bin: str = DEFAULT_BTMGMT_BIN,
    runner: Callable[..., subprocess.CompletedProcess] = subprocess.run,
) -> dict[int, BtmgmtAdapterInfo] | None:
    """Lê os adaptadores e flags atuais via `btmgmt info`; `None` se a leitura falhou."""
    result = _run_btmgmt(runner, btmgmt_bin, "info")
    if result is None:
        return None
    output = (result.stdout or "") + "\n" + (result.stderr or "")
    if not output.strip():
        return None
    return {item.index: item for item in parse_btmgmt_info(output)}


def apply_adapter_ssp(
    index: int,
    *,
    enable_ssp: bool,
    allow_power_cycle: bool,
    btmgmt_bin: str = DEFAULT_BTMGMT_BIN,
    runner: Callable[..., subprocess.CompletedProcess] = subprocess.run,
) -> bool:
    """Ajusta o modo SSP de `hci<index>` e confere o resultado em `btmgmt info`.

    Tenta primeiro com o adaptador ligado (sem derrubar conexões ativas). Se o kernel/firmware
    exigir desligar a energia antes (`power off`) ou desligar `secure-conn` (`sc off`), só faz o
    ciclo de energia quando `allow_power_cycle=True` (nenhum dispositivo conectado no adaptador).
    """
    def _read() -> BtmgmtAdapterInfo | None:
        return (read_btmgmt_adapters(btmgmt_bin=btmgmt_bin, runner=runner) or {}).get(index)

    info = _read()
    if info is None:
        return False
    if not info.ssp_supported:
        return True
    if info.ssp_enabled == enable_ssp and (not enable_ssp or not info.sc_supported or info.sc_enabled):
        return True

    def _btmgmt(*args: str) -> None:
        _run_btmgmt(runner, btmgmt_bin, "--index", str(index), *args)

    def _apply_flags(current: BtmgmtAdapterInfo) -> None:
        if not enable_ssp:
            if current.sc_supported and current.sc_enabled:
                _btmgmt("sc", "off")
            _btmgmt("ssp", "off")
        else:
            _btmgmt("ssp", "on")
            if current.sc_supported:
                _btmgmt("sc", "on")

    # 1. Tentativa ao vivo (sem ciclo de energia).
    _apply_flags(info)
    after = _read()
    if after is not None and after.ssp_enabled == enable_ssp:
        return True

    # 2. Fallback com ciclo rápido de energia, somente sem periféricos conectados.
    if not allow_power_cycle:
        return False

    ref = after if after is not None else info
    was_powered = ref.powered
    if was_powered:
        _btmgmt("power", "off")
    if not enable_ssp:
        if ref.sc_supported:
            _btmgmt("sc", "off")
        _btmgmt("ssp", "off")
    else:
        _btmgmt("ssp", "on")
        if ref.sc_supported:
            _btmgmt("sc", "on")
    if was_powered:
        _btmgmt("power", "on")

    final = _read()
    return bool(final is not None and final.ssp_enabled == enable_ssp)


def query_bluez_adapter_usage() -> dict[int, tuple[bool, int]]:
    """Devolve `{index: (discovering, connected_devices)}` lido do `org.bluez` no barramento de sistema."""
    if dbus is None:
        return {}
    conn = None
    try:
        conn = dbus.bus.BusConnection(dbus.bus.BUS_SYSTEM)
        proxy = conn.get_object(BLUEZ_BUS_NAME, "/")
        managed = dbus.Interface(proxy, DBUS_OBJ_MANAGER_IFACE).GetManagedObjects()
    except Exception:
        return {}
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass
    return summarize_managed_objects(managed)


def summarize_managed_objects(managed: dict) -> dict[int, tuple[bool, int]]:
    """Resume `{index: (discovering, connected_devices)}` a partir do dicionário `GetManagedObjects`."""
    discovering_by_path: dict[str, bool] = {}
    connected_by_path: dict[str, int] = {}

    for raw_path, raw_ifaces in dict(managed or {}).items():
        path = str(raw_path)
        ifaces = dict(raw_ifaces)
        if ADAPTER_IFACE in ifaces:
            props = dict(ifaces[ADAPTER_IFACE])
            discovering_by_path[path] = bool(props.get("Discovering", False))
            connected_by_path.setdefault(path, 0)
        if DEVICE_IFACE in ifaces:
            props = dict(ifaces[DEVICE_IFACE])
            if bool(props.get("Connected", False)):
                adapter_path = str(props.get("Adapter") or "")
                if adapter_path:
                    connected_by_path[adapter_path] = connected_by_path.get(adapter_path, 0) + 1

    summary: dict[int, tuple[bool, int]] = {}
    for adapter_path, disc in discovering_by_path.items():
        idx = adapter_index_from_path(adapter_path)
        if idx is not None:
            summary[idx] = (disc, connected_by_path.get(adapter_path, 0))
    return summary


def sync_all_adapters_once(
    *,
    restore_default: bool = False,
    btmgmt_bin: str = DEFAULT_BTMGMT_BIN,
    runner: Callable[..., subprocess.CompletedProcess] = subprocess.run,
    adapter_usage: dict[int, tuple[bool, int]] | None = None,
) -> bool:
    """Sincroniza todos os adaptadores `hci*` presentes no sistema."""
    adapters = read_btmgmt_adapters(btmgmt_bin=btmgmt_bin, runner=runner)
    if adapters is None:
        return False
    if not adapters:
        return True
    usage = query_bluez_adapter_usage() if adapter_usage is None else adapter_usage
    all_ok = True
    for idx in sorted(adapters):
        # Sem resposta do BlueZ não se sabe o que está conectado: nada de ciclo de energia, que derrubaria tudo.
        discovering, connected_count = usage.get(idx, (False, None))
        want_ssp = True if restore_default else bool(discovering)
        ok = apply_adapter_ssp(
            idx,
            enable_ssp=want_ssp,
            allow_power_cycle=(connected_count == 0),
            btmgmt_bin=btmgmt_bin,
            runner=runner,
        )
        all_ok = all_ok and ok
    return all_ok


UNIT_TEMPLATE = """\
[Unit]
Description=FastPad Bluetooth controller reconnection workaround (SSP toggle)
After=bluetooth.service
Requires=bluetooth.service
PartOf=bluetooth.service
ConditionPathIsDirectory=/sys/class/bluetooth

[Service]
Type=simple
ExecStart="{python_bin}" "{helper_path}" daemon
Restart=on-failure
RestartSec=2

[Install]
WantedBy=bluetooth.target multi-user.target
"""


def render_systemd_unit(
    helper_path: Path | str | None = None, python_bin: str = "/usr/bin/python3"
) -> str:
    """Gera o conteúdo da unidade `/etc/systemd/system/fastpad-bt-ssp.service`."""
    script = str(Path(helper_path) if helper_path is not None else helper_script_path())
    escaped_script = script.replace("\\", "\\\\").replace('"', '\\"')
    escaped_python = python_bin.replace("\\", "\\\\").replace('"', '\\"')
    return UNIT_TEMPLATE.format(python_bin=escaped_python, helper_path=escaped_script)


def enable_service(
    *,
    unit_path: Path | str = DEFAULT_UNIT_PATH,
    helper_path: Path | str | None = None,
    python_bin: str = sys.executable or "/usr/bin/python3",
    btmgmt_bin: str = DEFAULT_BTMGMT_BIN,
    systemctl_bin: str = DEFAULT_SYSTEMCTL_BIN,
    runner: Callable[..., subprocess.CompletedProcess] = subprocess.run,
    adapter_usage: dict[int, tuple[bool, int]] | None = None,
) -> int:
    """Grava e habilita `fastpad-bt-ssp.service` e já aplica `ssp off` nos adaptadores ociosos."""
    target = Path(unit_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    content = render_systemd_unit(helper_path=helper_path, python_bin=python_bin)
    fd, tmp_name = tempfile.mkstemp(prefix=".fastpad-bt-ssp-", dir=str(target.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(content)
        os.chmod(tmp_name, 0o644)
        os.replace(tmp_name, target)
    except Exception:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise

    for command in (["daemon-reload"], ["enable", "--now", target.name]):
        result = runner([systemctl_bin, *command], capture_output=True, text=True, check=False)
        if result.returncode != 0:
            # A unidade gravada é o que diz que o contorno está ligado: sem serviço, ela não pode ficar.
            LOG.error("systemctl %s failed: %s", " ".join(command), (result.stderr or "").strip())
            disable_service(unit_path=target, btmgmt_bin=btmgmt_bin, systemctl_bin=systemctl_bin, runner=runner,
                            adapter_usage=adapter_usage)
            return result.returncode
    sync_all_adapters_once(
        restore_default=False,
        btmgmt_bin=btmgmt_bin,
        runner=runner,
        adapter_usage=adapter_usage,
    )
    return 0


def disable_service(
    *,
    unit_path: Path | str = DEFAULT_UNIT_PATH,
    btmgmt_bin: str = DEFAULT_BTMGMT_BIN,
    systemctl_bin: str = DEFAULT_SYSTEMCTL_BIN,
    runner: Callable[..., subprocess.CompletedProcess] = subprocess.run,
    adapter_usage: dict[int, tuple[bool, int]] | None = None,
) -> int:
    """Para e remove `fastpad-bt-ssp.service` e restaura `ssp on` + `sc on` nos adaptadores.

    `EXIT_NOT_RESTORED` quando o serviço saiu, mas um adaptador recusou voltar (há dispositivo conectado, por exemplo):
    ninguém tentará de novo, e quem pediu precisa saber.
    """
    target = Path(unit_path)
    runner([systemctl_bin, "disable", "--now", target.name], capture_output=True, text=True, check=False)
    try:
        target.unlink(missing_ok=True)
    except OSError as exc:
        LOG.error("Could not remove %s: %s", target, exc)
        return 1
    runner([systemctl_bin, "daemon-reload"], capture_output=True, text=True, check=False)
    restored = sync_all_adapters_once(
        restore_default=True,
        btmgmt_bin=btmgmt_bin,
        runner=runner,
        adapter_usage=adapter_usage,
    )
    return 0 if restored else EXIT_NOT_RESTORED


class SspWorkaroundCoordinator:
    """Coordena `ssp on` durante `Discovering` e `ssp off` 15 s após o término da busca."""

    def __init__(
        self,
        *,
        apply_fn: Callable[[int, bool, bool], bool],
        post_discovery_delay_s: float = POST_DISCOVERY_DELAY_S,
        timer_factory: Callable[[float, Callable[[], None]], object] | None = None,
        timer_canceler: Callable[[object], None] | None = None,
    ):
        self._apply_fn = apply_fn
        # Uma troca leva segundos e vem de duas threads (o D-Bus e o prazo depois da busca): uma de cada vez.
        self._apply_lock = threading.Lock()
        self._delay_s = float(post_discovery_delay_s)
        self._lock = threading.RLock()
        self._discovering: dict[int, bool] = {}
        self._connected_paths: dict[int, set[str]] = {}
        self._timers: dict[int, object] = {}
        self._timer_factory = timer_factory or self._default_timer_factory
        self._timer_canceler = timer_canceler or self._default_timer_canceler
        self._closed = False

    @staticmethod
    def _default_timer_factory(delay_s: float, callback: Callable[[], None]) -> threading.Timer:
        timer = threading.Timer(max(0.0, delay_s), callback)
        timer.daemon = True
        timer.start()
        return timer

    @staticmethod
    def _default_timer_canceler(handle: object) -> None:
        if isinstance(handle, threading.Timer):
            handle.cancel()

    def close(self) -> None:
        with self._lock:
            self._closed = True
            timers = list(self._timers.values())
            self._timers.clear()
        for handle in timers:
            self._timer_canceler(handle)

    def _apply(self, index: int, want_ssp: bool, allow_power_cycle: bool) -> None:
        with self._apply_lock:
            with self._lock:
                if self._closed or (not want_ssp and self._discovering.get(index, False)):
                    return              # uma busca começou enquanto esta troca esperava a vez
            self._apply_fn(index, want_ssp, allow_power_cycle)

    def _cancel_timer_locked(self, index: int) -> None:
        handle = self._timers.pop(index, None)
        if handle is not None:
            self._timer_canceler(handle)

    def load_initial(self, managed: dict) -> None:
        with self._lock:
            self._discovering.clear()
            self._connected_paths.clear()
            for raw_path, raw_ifaces in dict(managed or {}).items():
                path = str(raw_path)
                ifaces = dict(raw_ifaces)
                if ADAPTER_IFACE in ifaces:
                    idx = adapter_index_from_path(path)
                    if idx is not None:
                        props = dict(ifaces[ADAPTER_IFACE])
                        self._discovering[idx] = bool(props.get("Discovering", False))
                        self._connected_paths.setdefault(idx, set())
                if DEVICE_IFACE in ifaces:
                    props = dict(ifaces[DEVICE_IFACE])
                    idx = adapter_index_from_path(str(props.get("Adapter") or ""))
                    if idx is not None and bool(props.get("Connected", False)):
                        self._connected_paths.setdefault(idx, set()).add(path)
            indices = sorted(self._discovering)

        for idx in indices:
            self._sync_immediate(idx)

    def _sync_immediate(self, index: int) -> None:
        with self._lock:
            if self._closed:
                return
            self._cancel_timer_locked(index)
            disc = self._discovering.get(index, False)
            connected_count = len(self._connected_paths.get(index, ()))
        self._apply(index, disc, connected_count == 0)

    def on_adapter_changed(
        self, adapter_path: str, *, discovering: bool | None = None, powered: bool | None = None
    ) -> None:
        idx = adapter_index_from_path(adapter_path)
        if idx is None:
            return
        apply_now: tuple[bool, bool] | None = None
        with self._lock:
            if self._closed:
                return
            was_disc = self._discovering.get(idx, False)
            now_disc = was_disc if discovering is None else bool(discovering)
            self._discovering[idx] = now_disc
            connected_count = len(self._connected_paths.get(idx, ()))

            if now_disc:
                self._cancel_timer_locked(idx)
                apply_now = (True, connected_count == 0)
            elif was_disc and not now_disc:
                # Aguarda o término de Pair()+Connect() iniciados logo após StopDiscovery().
                self._cancel_timer_locked(idx)
                if self._delay_s <= 0:
                    apply_now = (False, connected_count == 0)
                else:
                    self._timers[idx] = self._timer_factory(
                        self._delay_s, lambda i=idx: self._on_post_discovery_due(i)
                    )
            elif powered is True and idx not in self._timers:
                # Sem ciclo de energia: ele próprio gera `Powered=True` e se repetiria sem fim.
                apply_now = (False, False)

        if apply_now is not None:
            self._apply(idx, apply_now[0], apply_now[1])

    def _on_post_discovery_due(self, index: int) -> None:
        with self._lock:
            self._timers.pop(index, None)
            if self._closed or self._discovering.get(index, False):
                return
            connected_count = len(self._connected_paths.get(index, ()))
        self._apply(index, False, connected_count == 0)

    def on_device_connected_changed(
        self, device_path: str, adapter_path: str, connected: bool
    ) -> None:
        idx = adapter_index_from_path(adapter_path)
        if idx is None:
            return
        should_apply_idle = False
        with self._lock:
            if self._closed:
                return
            paths = self._connected_paths.setdefault(idx, set())
            had_connections = bool(paths)
            if connected:
                paths.add(device_path)
            else:
                paths.discard(device_path)
            # Se o último periférico desconectou fora de busca, garante que `ssp off` ficou aplicado.
            if had_connections and not paths and not self._discovering.get(idx, False) and idx not in self._timers:
                should_apply_idle = True
        if should_apply_idle:
            self._apply(idx, False, True)


def _load_libglib():
    try:
        lib = ctypes.CDLL("libglib-2.0.so.0")
        lib.g_main_context_iteration.argtypes = [ctypes.c_void_p, ctypes.c_int]
        lib.g_main_context_iteration.restype = ctypes.c_int
        lib.g_main_context_wakeup.argtypes = [ctypes.c_void_p]
        lib.g_main_context_wakeup.restype = None
        return lib
    except OSError:  # pragma: no cover
        return None


def run_daemon(
    *,
    btmgmt_bin: str = DEFAULT_BTMGMT_BIN,
    runner: Callable[..., subprocess.CompletedProcess] = subprocess.run,
) -> int:  # pragma: no cover - exercitado no sistema real via systemd
    """Executa o serviço reativo que acompanha `org.bluez` no barramento de sistema."""
    if dbus is None:
        sync_all_adapters_once(restore_default=False, btmgmt_bin=btmgmt_bin, runner=runner)
        return 0

    glib = _load_libglib()
    if glib is None:
        sync_all_adapters_once(restore_default=False, btmgmt_bin=btmgmt_bin, runner=runner)
        return 0

    coordinator = SspWorkaroundCoordinator(
        apply_fn=lambda idx, want_ssp, allow_cycle: apply_adapter_ssp(
            idx,
            enable_ssp=want_ssp,
            allow_power_cycle=allow_cycle,
            btmgmt_bin=btmgmt_bin,
            runner=runner,
        )
    )
    device_adapters: dict[str, str] = {}
    stopping = False

    def _stop(*_args):
        nonlocal stopping
        stopping = True
        glib.g_main_context_wakeup(None)

    signal.signal(signal.SIGTERM, _stop)
    signal.signal(signal.SIGINT, _stop)

    dbus.mainloop.glib.threads_init()
    mainloop = dbus.mainloop.glib.DBusGMainLoop(set_as_default=False)
    conn = dbus.bus.BusConnection(dbus.bus.BUS_SYSTEM, mainloop=mainloop)

    def _reload_bluez() -> None:
        try:
            proxy = conn.get_object(BLUEZ_BUS_NAME, "/")
            managed = dbus.Interface(proxy, DBUS_OBJ_MANAGER_IFACE).GetManagedObjects()
        except Exception:
            sync_all_adapters_once(restore_default=False, btmgmt_bin=btmgmt_bin, runner=runner)
            return
        device_adapters.clear()
        for raw_path, raw_ifaces in dict(managed).items():
            ifaces = dict(raw_ifaces)
            if DEVICE_IFACE in ifaces:
                props = dict(ifaces[DEVICE_IFACE])
                device_adapters[str(raw_path)] = str(props.get("Adapter") or "")
        coordinator.load_initial(managed)

    def _on_interfaces_added(object_path, ifaces_and_props) -> None:
        path = str(object_path)
        ifaces = dict(ifaces_and_props)
        if ADAPTER_IFACE in ifaces:
            props = dict(ifaces[ADAPTER_IFACE])
            coordinator.on_adapter_changed(
                path,
                discovering=bool(props.get("Discovering", False)),
                powered=bool(props.get("Powered", False)),
            )
        if DEVICE_IFACE in ifaces:
            props = dict(ifaces[DEVICE_IFACE])
            adapter_path = str(props.get("Adapter") or "")
            device_adapters[path] = adapter_path
            if bool(props.get("Connected", False)):
                coordinator.on_device_connected_changed(path, adapter_path, True)

    def _on_interfaces_removed(object_path, ifaces) -> None:
        path = str(object_path)
        if DEVICE_IFACE in {str(item) for item in ifaces}:
            adapter_path = device_adapters.pop(path, "")
            if adapter_path:
                coordinator.on_device_connected_changed(path, adapter_path, False)

    def _on_properties_changed(iface_name, changed_props, _invalidated, object_path=None) -> None:
        if object_path is None:
            return
        path = str(object_path)
        iface = str(iface_name)
        changed = dict(changed_props)
        if iface == ADAPTER_IFACE:
            disc = bool(changed["Discovering"]) if "Discovering" in changed else None
            powered = bool(changed["Powered"]) if "Powered" in changed else None
            if disc is not None or powered is not None:
                coordinator.on_adapter_changed(path, discovering=disc, powered=powered)
        elif iface == DEVICE_IFACE and "Connected" in changed:
            adapter_path = str(changed.get("Adapter") or device_adapters.get(path) or "")
            if not adapter_path and "/dev_" in path:
                adapter_path = path.rsplit("/dev_", 1)[0]
            if adapter_path:
                device_adapters[path] = adapter_path
                coordinator.on_device_connected_changed(path, adapter_path, bool(changed["Connected"]))

    def _on_name_owner_changed(name, _old_owner, new_owner) -> None:
        if str(name) == BLUEZ_BUS_NAME and str(new_owner or ""):
            _reload_bluez()

    conn.add_signal_receiver(
        _on_interfaces_added,
        signal_name="InterfacesAdded",
        dbus_interface=DBUS_OBJ_MANAGER_IFACE,
        bus_name=BLUEZ_BUS_NAME,
    )
    conn.add_signal_receiver(
        _on_interfaces_removed,
        signal_name="InterfacesRemoved",
        dbus_interface=DBUS_OBJ_MANAGER_IFACE,
        bus_name=BLUEZ_BUS_NAME,
    )
    conn.add_signal_receiver(
        _on_properties_changed,
        signal_name="PropertiesChanged",
        dbus_interface=DBUS_PROPERTIES_IFACE,
        bus_name=BLUEZ_BUS_NAME,
        path_keyword="object_path",
    )
    conn.add_signal_receiver(
        _on_name_owner_changed,
        signal_name="NameOwnerChanged",
        dbus_interface=DBUS_BUS_NAME,
        bus_name=DBUS_BUS_NAME,
        arg0=BLUEZ_BUS_NAME,
    )

    _reload_bluez()
    try:
        while not stopping:
            glib.g_main_context_iteration(None, 1)
    finally:
        coordinator.close()
        try:
            conn.close()
        except Exception:
            pass
    return 0


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    cmd = args[0] if args else ""
    if cmd not in ("enable", "disable", "apply-once", "daemon"):
        LOG.error("usage: ssp_helper.py {enable|disable|apply-once|daemon}")
        return 2
    if os.geteuid() != 0:
        LOG.error("root privileges required")
        return 1
    if cmd == "enable":
        if not only_root_can_change(helper_script_path()):
            LOG.error("the FastPad files can be changed without root; install FastPad to use this fix")
            return 1
        return enable_service()
    if cmd == "disable":
        return disable_service()
    if cmd == "apply-once":
        sync_all_adapters_once(restore_default=False)
        return 0
    return run_daemon()


if __name__ == "__main__":
    raise SystemExit(main())
