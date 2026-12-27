"""Preparar o sistema: o que falta fora do FastPad, e a instalação disso com uma senha só.

O `.deb` traz a regra udev do teclado e o serviço Bluetooth, e pede os programas ao APT; o AppImage e a instalação manual,
não. Aqui se confere o que falta (`read_state`) e se roda `resources/setup/setup.sh` como root (`run`).

O root não lê a montagem FUSE do AppImage. Por isso o `pkexec` não recebe caminho nenhum de dentro dela: o script e os
arquivos vão num tar, pela entrada padrão.
"""
from __future__ import annotations

import io
import logging
import os
import shlex
import shutil
import subprocess
import sys
import tarfile
import tempfile
from dataclasses import dataclass
from pathlib import Path

import app_info
import paths
from devices.bluetooth import ssp_helper
from devices.identity import pyudev
from system.user_tools import VIRTUAL_KEYBOARDS

LOG = logging.getLogger("fastpad.setup")

BLUETOOTH, KEYBOARD, SHORTCUT, FIX, LOGIN = ITEMS = (
    "bluetooth", "virtual-keyboard", "global-shortcut", "bluetooth-fix", "login-screen")
# A tela de login não se marca em "Preparar o sistema": vem instalada com o FastPad, desligada, e se escolhe nas configurações.
# LOGIN: sempre a do FastPad; LOGIN_ON_BUTTON: quando apertam um botão do controle; LOGIN_OFF: a do sistema.
LOGIN_ON_BUTTON, LOGIN_OFF = f"{LOGIN}=button", f"{LOGIN}=off"
CHOICES = (*ITEMS, LOGIN_ON_BUTTON, LOGIN_OFF)      # o que `run("install")` aceita
OPTIONAL = (FIX, LOGIN)         # só para quem os escolhe: não vêm marcados nem abrem a janela sozinhos
READY, MISSING, OUTDATED = "ready", "missing", "outdated"

# (executável, famílias do os-release); a família decide, porque há Fedora com `apt` e openSUSE com `dnf` instalados.
MANAGERS = {
    "apt": ("apt-get", ("debian", "ubuntu")),
    "dnf": ("dnf", ("fedora", "rhel", "centos")),
    "pacman": ("pacman", ("arch",)),
    "zypper": ("zypper", ("suse", "opensuse")),
}
# Conferidos em contêineres de Debian 12, Fedora 45 e Arch; o Fedora não tem o Onboard, e o Florence o substitui.
PACKAGES = {
    BLUETOOTH: {"apt": ("bluez",), "dnf": ("bluez",), "pacman": ("bluez",), "zypper": ("bluez",)},
    KEYBOARD: {"apt": ("onboard",), "dnf": ("florence",), "pacman": ("onboard",), "zypper": ("onboard",)},
    FIX: {"apt": ("bluez", "python3-dbus"), "dnf": ("bluez", "python3-dbus"),
          "pacman": ("bluez", "bluez-utils", "python-dbus"), "zypper": ("bluez", "python3-dbus-python")},
    LOGIN: {"apt": ("gir1.2-lightdm-1",)},
}
BLUETOOTHD = ("usr/libexec/bluetooth/bluetoothd", "usr/lib/bluetooth/bluetoothd", "usr/sbin/bluetoothd",
              "usr/lib/systemd/system/bluetooth.service", "lib/systemd/system/bluetooth.service")
OWN_RULE = "etc/udev/rules.d/70-fastpad-setup-keyboard.rules"
RULES = (OWN_RULE, "etc/udev/rules.d/70-fastpad-keyboard.rules")       # a segunda é a do pacote Debian
# A tela de login: só onde o LightDM abre a do Mint, e com o FastPad instalado no sistema.
PROGRAMS = ("usr/lib/fastpad/login_main.py", "usr/local/lib/fastpad/login_main.py")
ORIGINAL_LOGIN = "usr/share/xgreeters/slick-greeter.desktop"
DISPLAY_MANAGER = "etc/systemd/system/display-manager.service"
LOGIN_FILES = ("etc/lightdm/lightdm.conf.d/95-fastpad.conf", "usr/share/xgreeters/fastpad-login.desktop", "opt/fastpad-login/start")
# Curto e sem o conteúdo: algumas janelas de senha mostram o comando inteiro.
BOOTSTRAP = ('d=$(mktemp -d) || exit 1; tar -xf - -C "$d" && /bin/sh "$d/setup.sh" "$@"; s=$?; '
             'rm -rf "$d"; exit $s')
RESULT, WARNING = "FASTPAD-RESULT ", "FASTPAD-WARNING "
RESTART_KEYBOARD, RESTART_ADAPTER, RESTART_LOGIN = "keyboard", "adapter", "login"      # avisos: só depois de reiniciar o computador
PKEXEC_DISMISSED, PKEXEC_FAILED = 126, 127


@dataclass(frozen=True)
class State:
    items: dict             # item -> READY, MISSING ou OUTDATED; o que não vale nesta instalação não aparece
    manager: str | None     # chave de MANAGERS
    can_undo: bool
    login: str = LOGIN_OFF  # a tela de login escolhida (`login_choice`)

    def missing(self, item):
        return self.items.get(item, READY) != READY

    def installable(self, item):
        """Dá para instalar daqui? Sem gerenciador conhecido, só o que não vem de pacote."""
        return self.manager is not None or item == SHORTCUT


@dataclass(frozen=True)
class Outcome:
    kind: str               # "done", "cancelled" (nada mudou), "no-password" (a janela de senha não abriu) ou "failed"
    failed: tuple = ()
    detail: str = ""
    warnings: tuple = ()    # RESTART_KEYBOARD, RESTART_ADAPTER, RESTART_LOGIN


def system_root():
    """A raiz do sistema conferido; outra só nos testes, para o resultado não depender da máquina."""
    return Path(os.environ.get("FASTPAD_SYSTEM_ROOT") or "/")


def program_name(item, manager=None):
    """O nome do programa que o item instala, como aparece na tela."""
    return {BLUETOOTH: "BlueZ", KEYBOARD: "Florence" if manager == "dnf" else "Onboard"}.get(item, "")


def manual_packages(item):
    """Sem um gerenciador conhecido, os nomes a procurar: os do Debian, os mais citados."""
    return ", ".join(PACKAGES[item]["apt"])


def _which(name, root):
    return shutil.which(name, path=None if root == Path("/") else str(root / "usr/bin"))


def find_manager(root=None):
    root = root or system_root()
    try:
        lines = (root / "etc/os-release").read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        lines = []
    values = dict(line.split("=", 1) for line in lines if "=" in line)
    family = " ".join(values.get(key, "").strip("\"'") for key in ("ID", "ID_LIKE")).split()
    own = [name for word in family for name, (_program, families) in MANAGERS.items() if word.split("-")[0] in families]
    return next((name for name in (*own, *MANAGERS) if _which(MANAGERS[name][0], root)), None)


def _keyboards_readable():
    """Outra regra, ou o grupo `input`, já pode dar o acesso."""
    try:
        nodes = [device.device_node for device in
                 pyudev.Context().list_devices(subsystem="input", ID_INPUT_KEYBOARD="1")]
    except Exception:
        LOG.debug("Could not list the keyboards", exc_info=True)
        return False
    nodes = [node for node in nodes if node and node.startswith("/dev/input/event")]
    return bool(nodes) and all(os.access(node, os.R_OK) for node in nodes)


def _fix_state(root):
    """O contorno Bluetooth; None quando o programa instalado já o liga sozinho, pela janela Bluetooth."""
    if root == Path("/") and ssp_helper.only_root_can_change(ssp_helper.helper_script_path()):
        return None
    copy = root / str(ssp_helper.ROOT_COPY).lstrip("/")
    copied = ssp_helper.root_copy_state(copy)
    if copied == "current":
        return READY            # instalado, ainda que desligado: liga-se e desliga-se na janela Bluetooth
    unit = root / str(ssp_helper.DEFAULT_UNIT_PATH).lstrip("/")
    if not ssp_helper.is_ssp_workaround_enabled(unit):
        return MISSING
    # O serviço ligado pelo pacote Debian roda o código dele: uma cópia velha ao lado não importa.
    helper = ssp_helper.unit_helper(unit)
    ours = helper is not None and helper.is_relative_to(ssp_helper.ROOT_COPY)
    return OUTDATED if ours and copied == "outdated" else READY


def item_name(choice):
    """O item de ITEMS, sem a variação (`LOGIN_ON_BUTTON`)."""
    return choice.partition("=")[0]


def login_choice(root=None):
    """LOGIN, LOGIN_ON_BUTTON ou LOGIN_OFF, que é também a de quem não a tem instalada."""
    configuration, _entry, start = ((root or system_root()) / path for path in LOGIN_FILES)
    if not configuration.exists():
        return LOGIN_OFF
    try:
        lines = start.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeDecodeError):
        lines = []
    mode = next((line for line in lines if line.startswith("MODE=")), "")
    return {"MODE=button": LOGIN_ON_BUTTON, "MODE=off": LOGIN_OFF}.get(mode, LOGIN)


def _login_state(root):
    """A tela de login; None onde ela não serve."""
    if (root / LOGIN_FILES[0]).exists():
        return READY if all((root / path).exists() for path in LOGIN_FILES) else OUTDATED
    manager = root / DISPLAY_MANAGER
    if not any((root / path).exists() for path in PROGRAMS) or not (root / ORIGINAL_LOGIN).exists() \
            or not manager.is_symlink() or Path(os.readlink(manager)).name != "lightdm.service" or find_manager(root) != "apt":
        return None
    return MISSING


def read_state(root=None):
    root = root or system_root()
    items = {
        BLUETOOTH: any((root / path).exists() for path in BLUETOOTHD),
        KEYBOARD: any(_which(command, root) for command in VIRTUAL_KEYBOARDS),
        SHORTCUT: any((root / path).exists() for path in RULES) or (root == Path("/") and _keyboards_readable()),
    }
    items = {item: READY if ready else MISSING for item, ready in items.items()}
    fix = _fix_state(root)
    if fix is not None:
        items[FIX] = fix
    login = _login_state(root)
    if login is not None:
        items[LOGIN] = login
    copy = root / str(ssp_helper.ROOT_COPY).lstrip("/")
    return State(items, find_manager(root), (root / OWN_RULE).exists() or copy.exists(),
                 login_choice(root))


# --- a primeira vez no AppImage --------------------------------------------------------------------------------------
def _offered_mark():
    return paths.log_dir() / "setup-offered"


def should_offer(state=None):
    """Abrir a janela sozinha? Só no AppImage, uma vez, se falta algo. O que é só para quem escolhe não conta."""
    if not os.environ.get("APPDIR") or _offered_mark().exists():
        return False
    state = state or read_state()
    return any(state.missing(item) for item in ITEMS if item not in OPTIONAL)


def mark_offered():
    try:
        _offered_mark().parent.mkdir(parents=True, exist_ok=True)
        _offered_mark().touch()
    except OSError:
        LOG.warning("Could not record that the setup window was shown", exc_info=True)


def is_development_version():
    """A cópia foi montada de um commit que não é o de uma versão oficial (tools/build-version.sh)."""
    return any(sign in app_info.APP_VERSION for sign in "~+")


def forget_offered():
    """A próxima abertura volta a ser a primeira. Só para testar o AppImage."""
    try:
        _offered_mark().unlink(missing_ok=True)
    except OSError:
        LOG.warning("Could not forget that the setup window was shown", exc_info=True)


# --- como root ---------------------------------------------------------------------------------------------------------
def _payload():
    """O tar que o root recebe: o script, a regra do teclado e o código do serviço Bluetooth."""
    folder = paths.resources_dir() / "setup"
    source = {name: folder / name for name in ("setup.sh", "keyboard.rules")}
    source.update({f"fix/{name}": paths.APP_ROOT / name for name in ssp_helper.COPIED_FILES})
    handle = tempfile.TemporaryFile()
    with tarfile.open(fileobj=handle, mode="w", format=tarfile.USTAR_FORMAT) as archive:
        for name, path in source.items():
            content = path.read_bytes()
            info = tarfile.TarInfo(name)        # dono 0:0 e modo 0644, qualquer que seja o do arquivo de origem
            info.size = len(content)
            archive.addfile(info, io.BytesIO(content))
    handle.seek(0)
    return handle


def arguments(action, items=(), manager=None):
    if action == "undo":
        return ["undo", *items]
    found = [f"{item}:{','.join(PACKAGES.get(item_name(item), {}).get(manager, ()))}".rstrip(":") for item in items]
    return ["install", manager or "none", *found]


def _outcome(code, output):
    results = [line[len(RESULT):].split() for line in output.splitlines() if line.startswith(RESULT)]
    failed = tuple(item for status, item in results if status != "ok")
    warnings = tuple(line[len(WARNING):].strip() for line in output.splitlines() if line.startswith(WARNING))
    detail = "\n".join([line for line in output.splitlines()
                        if line.strip() and not line.startswith((RESULT, WARNING))][-4:])
    if code == 0:
        return Outcome("done", warnings=warnings)
    if not results and code == PKEXEC_DISMISSED:
        return Outcome("cancelled")
    if not results and code == PKEXEC_FAILED:
        return Outcome("no-password", detail=detail)
    return Outcome("failed", failed, detail, warnings)


def run(action, items=()):
    """Pede a senha (uma vez) e faz tudo; bloqueia até terminar. `action`: "install", com `items`, ou "undo", deles ou de tudo menos a tela de login."""
    # A saída vai para um arquivo, e não um pipe: se o FastPad fechar no meio, a instalação continua até o fim.
    with tempfile.TemporaryFile() as log:
        try:
            with _payload() as payload:
                # Sem o agente de texto do pkexec: aberto de um terminal, ele pediria a senha lá, sem ninguém ver.
                code = subprocess.Popen(
                    ["pkexec", "--disable-internal-agent", "/bin/sh", "-c", BOOTSTRAP, "fastpad-setup",
                     *arguments(action, items, find_manager())],
                    stdin=payload, stdout=log, stderr=subprocess.STDOUT, start_new_session=True).wait()
        except OSError as exc:
            LOG.warning("Could not ask for the password: %s", exc)
            return Outcome("no-password", detail=str(exc))
        log.seek(0)
        output = log.read().decode("utf-8", "replace")
    outcome = _outcome(code, output)
    LOG.info("SETUP action=%s items=%s exit=%s result=%s failed=%s", action, items, code, outcome.kind, outcome.failed)
    if outcome.kind != "done" or outcome.warnings:
        LOG.info("SETUP output: %s", output[-4000:])
    return outcome


def run_in_terminal(action, items=()):
    """O mesmo, a partir de um terminal, com a senha e a saída nele; devolve o código de saída."""
    elevate = ["sudo"] if shutil.which("sudo") else ["pkexec"]
    with _payload() as payload:
        return subprocess.Popen([*elevate, "/bin/sh", "-c", BOOTSTRAP, "fastpad-setup",
                                 *arguments(action, items, find_manager())], stdin=payload).wait()


def terminal_command(action, items=()):
    """O comando pronto para colar num terminal: abre este mesmo FastPad, com `--prepare` ou `--undo-prepare`."""
    if os.environ.get("APPIMAGE"):
        program = [os.environ["APPIMAGE"], "config"]
    elif os.environ.get("APPDIR"):
        program = [f"{os.environ['APPDIR']}/AppRun", "config"]
    else:
        installed = shutil.which("fastpad-config")
        ours = paths.APP_ROOT.name == "fastpad" and installed
        program = ["fastpad-config"] if ours else [sys.executable, str(paths.APP_ROOT / "config_main.py")]
    options = ["--undo-prepare" if action == "undo" else "--prepare", *([",".join(items)] if items else [])]
    return shlex.join([*program, *options])
