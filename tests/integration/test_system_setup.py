"""Preparar o sistema: o que falta, e o script do root rodado de verdade sobre uma raiz falsa.

`pkexec`, os gerenciadores de pacotes, `systemctl`, `udevadm` e `python3` são falsos e anotam o que receberam; `DESTDIR` põe
os arquivos numa pasta temporária. Nada chega ao sistema de quem roda os testes.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import time
from pathlib import Path

import pytest

import setup_support
from devices.bluetooth import ssp_helper
from system import system_setup
from system.system_setup import BLUETOOTH, FIX, KEYBOARD, LOGIN, LOGIN_OFF, LOGIN_ON_BUTTON, MISSING, OUTDATED, READY, SHORTCUT

ROOT = Path(__file__).resolve().parents[2]
RULE = system_setup.OWN_RULE
UNIT = "etc/systemd/system/fastpad-bt-ssp.service"
COPY = "opt/fastpad-bluetooth"


@pytest.fixture
def system(tmp_path, monkeypatch):
    """Um sistema sem nada instalado; `.calls()` são os comandos que o root rodou, `.fake(nome, corpo)` troca um deles."""
    root, tools, calls = setup_support.bare_system(tmp_path / "raiz"), tmp_path / "bin", tmp_path / "calls"
    tools.mkdir()
    calls.touch()

    def fake(name, body="exit 0"):
        (tools / name).write_text(f'#!/bin/sh\necho "{name} $*" >> "{calls}"\n{body}\n', encoding="utf-8")
        (tools / name).chmod(0o755)
    for name in ("apt-get", "dnf", "pacman", "zypper", "systemctl", "udevadm", "restorecon", "setfacl"):
        fake(name)
    # `ssp_helper.py enable` escreve a unidade; aqui, só o bastante para o script e o estado a verem.
    fake("python3", f'''case "$2" in
        enable) mkdir -p "{root}/etc/systemd/system"; echo "ExecStart=\\"p\\" \\"/{COPY}/x\\" daemon" > "{root}/{UNIT}" ;;
        disable) rm -f "{root}/{UNIT}" ;; esac''')
    (tools / "pkexec").write_text(f'#!/bin/sh\necho pkexec >> "{calls}"\n[ "$1" = --disable-internal-agent ] && shift\n'
                                  f'DESTDIR="{root}" exec "$@"\n', encoding="utf-8")
    (tools / "pkexec").chmod(0o755)
    monkeypatch.setenv("PATH", f"{tools}:/usr/bin:/bin")
    monkeypatch.setenv("FASTPAD_SYSTEM_ROOT", str(root))
    monkeypatch.setenv("TMPDIR", str(tmp_path / "tmp"))
    (tmp_path / "tmp").mkdir()

    class System:
        path = root
        temporary = tmp_path / "tmp"

        @staticmethod
        def calls():
            return calls.read_text(encoding="utf-8").splitlines()
    System.fake = staticmethod(fake)
    return System


# --- o que falta ---------------------------------------------------------------------------------------
def test_estado_de_um_sistema_sem_nada_e_de_um_pronto(system, tmp_path):
    state = system_setup.read_state()
    assert state.items == dict.fromkeys((BLUETOOTH, KEYBOARD, SHORTCUT, FIX), MISSING)
    assert state.manager == "apt" and not state.can_undo
    ready = system_setup.read_state(setup_support.prepared_system(tmp_path / "pronto"))
    assert set(ready.items.values()) == {READY}


@pytest.mark.parametrize("release, programs, expected", [
    ('ID=linuxmint\nID_LIKE="ubuntu debian"', ("apt-get",), "apt"),
    ("ID=fedora", ("apt-get", "dnf"), "dnf"),                    # há Fedora com o `apt` instalado
    ("ID=arch", ("pacman",), "pacman"),
    ('ID="opensuse-tumbleweed"\nID_LIKE="opensuse suse"', ("dnf", "zypper"), "zypper"),
    ("ID=desconhecida", ("dnf",), "dnf"),
    ("ID=nixos", (), None),
    ("ID=debian", (), None),                                     # família conhecida, mas sem o programa
])
def test_gerenciador_pela_distribuicao(tmp_path, release, programs, expected):
    root = setup_support.bare_system(tmp_path, release + "\n", manager="")
    for program in programs:
        (root / "usr/bin").mkdir(parents=True, exist_ok=True)
        (root / "usr/bin" / program).write_text("#!/bin/sh\n")
        (root / "usr/bin" / program).chmod(0o755)
    assert system_setup.find_manager(root) == expected


def test_sem_gerenciador_so_a_regra_do_teclado_se_instala_daqui(tmp_path):
    state = system_setup.read_state(setup_support.bare_system(tmp_path, "ID=nixos\n", manager=""))
    assert [item for item in state.items if state.installable(item)] == [SHORTCUT]


def test_oferece_uma_vez_e_so_no_appimage(system, monkeypatch, tmp_path):
    monkeypatch.setenv("HOME", str(tmp_path / "casa"))
    monkeypatch.delenv("APPDIR", raising=False)
    assert not system_setup.should_offer()
    monkeypatch.setenv("APPDIR", "/tmp/.mount_x")
    assert system_setup.should_offer()
    system_setup.mark_offered()
    assert not system_setup.should_offer()


def test_a_correcao_bluetooth_sozinha_nao_abre_a_janela(monkeypatch, tmp_path):
    monkeypatch.setenv("HOME", str(tmp_path / "casa"))
    monkeypatch.setenv("APPDIR", "/tmp/.mount_x")
    ready = dict.fromkeys((BLUETOOTH, KEYBOARD, SHORTCUT), READY)
    assert not system_setup.should_offer(system_setup.State({**ready, FIX: MISSING}, "apt", False))
    assert system_setup.should_offer(system_setup.State({**ready, KEYBOARD: MISSING}, "apt", False))


# --- instalar e desfazer -----------------------------------------------------------------------------------
def test_uma_senha_para_tudo_o_que_foi_marcado(system):
    assert system_setup.run("install", (BLUETOOTH, KEYBOARD, SHORTCUT, FIX)).kind == "done"
    calls = system.calls()
    assert calls.count("pkexec") == 1
    assert [call.split("install -y ")[1] for call in calls if "install -y" in call] == [
        "bluez", "onboard", "bluez python3-dbus"]
    assert "systemctl enable --now bluetooth.service" in calls
    assert "udevadm trigger --subsystem-match=input --action=change" in calls
    assert calls[-1] == "systemctl try-restart fastpad-bt-ssp.service"
    assert list(system.temporary.iterdir()) == [], "o que o root extraiu não fica"


def test_a_regra_e_a_mesma_do_pacote_num_arquivo_proprio(system):
    system_setup.run("install", (SHORTCUT,))
    def rules(path):
        return [line for line in path.read_text().splitlines() if line and not line.startswith("#")]
    package = ROOT / "debian/etc/udev/rules.d/70-fastpad-keyboard.rules"
    assert rules(system.path / RULE) == rules(package)
    assert Path(RULE).name != package.name
    assert (system.path / RULE).stat().st_mode & 0o777 == 0o644
    assert system_setup.read_state().items[SHORTCUT] == READY


def test_a_copia_do_servico_funciona_sozinha_e_a_velha_pede_atualizacao(system):
    system_setup.run("install", (FIX,))
    copy = system.path / COPY
    assert ssp_helper.root_copy_state(copy) == "current"
    result = subprocess.run(["/usr/bin/python3", str(copy / "devices/bluetooth/ssp_helper.py"), "ajuda"], cwd="/",
                            env={"PATH": "/usr/bin:/bin"}, capture_output=True, text=True, timeout=30)
    assert result.returncode == 2 and "usage: ssp_helper.py" in result.stderr       # todos os imports estão na cópia
    assert not [path for path in copy.rglob("*") if path.stat().st_mode & 0o022]
    assert system_setup.read_state().items[FIX] == READY

    (copy / "devices/bluetooth/rules.py").write_text("# de outra versão\n")
    assert system_setup.read_state().items[FIX] == OUTDATED
    system_setup.run("install", (FIX,))
    assert system_setup.read_state().items[FIX] == READY


@pytest.mark.parametrize("release, program, expected", [
    ("ID=fedora", "dnf", ["dnf install -y florence", "dnf install -y bluez python3-dbus"]),
    ("ID=arch", "pacman", ["pacman -S --needed --noconfirm onboard",
                           "pacman -S --needed --noconfirm bluez bluez-utils python-dbus"]),
    ("ID=opensuse-leap\nID_LIKE=suse", "zypper", ["zypper --non-interactive install onboard",
                                                  "zypper --non-interactive install bluez python3-dbus-python"]),
])
def test_pacotes_de_cada_distribuicao(system, release, program, expected):
    shutil.rmtree(system.path)
    setup_support.bare_system(system.path, release + "\n", program)
    assert system_setup.run("install", (KEYBOARD, FIX)).kind == "done"
    assert [call for call in system.calls() if call.startswith(program)] == expected


def test_lista_do_apt_vazia_e_atualizada_e_a_instalacao_repetida(system):
    system.fake("apt-get", f'case "$*" in *update*) touch "{system.path}/lista" ;; *) [ -e "{system.path}/lista" ] ;; esac')
    assert system_setup.run("install", (BLUETOOTH,)).kind == "done"
    assert [call.split()[3] for call in system.calls() if call.startswith("apt-get")] == ["install", "update", "install"]


def test_um_item_que_falha_nao_impede_os_outros(system):
    system.fake("apt-get", 'case "$*" in *onboard*) echo "E: Unable to locate package onboard" >&2; exit 100 ;; esac')
    outcome = system_setup.run("install", (KEYBOARD, SHORTCUT))
    assert (outcome.kind, outcome.failed) == ("failed", (KEYBOARD,))
    assert "Unable to locate package onboard" in outcome.detail and "FASTPAD-RESULT" not in outcome.detail
    assert (system.path / RULE).exists()


@pytest.mark.parametrize("code, kind", [(126, "cancelled"), (127, "no-password")])
def test_senha_cancelada_ou_janela_que_nao_abre_nao_muda_nada(system, code, kind):
    system.fake("pkexec", f"exit {code}")
    before = sorted(system.path.rglob("*"))
    assert system_setup.run("install", (BLUETOOTH, SHORTCUT)).kind == kind
    assert sorted(system.path.rglob("*")) == before


def test_sem_pkexec_oferece_o_terminal(system, monkeypatch):
    monkeypatch.setenv("PATH", "/pasta/vazia")
    assert system_setup.run("install", (SHORTCUT,)).kind == "no-password"


def test_desfazer_retira_a_regra_e_o_servico_e_deixa_os_programas(system):
    system_setup.run("install", (BLUETOOTH, SHORTCUT, FIX))
    assert system_setup.read_state().can_undo
    before = len(system.calls())
    assert system_setup.run("undo").kind == "done"
    assert not (system.path / RULE).exists() and not (system.path / COPY).exists() and not (system.path / UNIT).exists()
    assert not system_setup.read_state().can_undo
    assert not [call for call in system.calls()[before:] if call.split()[0] in ("apt-get", "dnf", "pacman", "zypper")]


def test_o_que_so_vale_depois_de_reiniciar_vira_aviso(system):
    system.fake("udevadm", "exit 1")
    outcome = system_setup.run("install", (SHORTCUT, FIX))
    assert (outcome.kind, outcome.warnings) == ("done", (system_setup.RESTART_KEYBOARD,))
    system.fake("udevadm")
    system.fake("python3", "exit 3")
    outcome = system_setup.run("undo")
    assert (outcome.kind, outcome.warnings) == ("done", (system_setup.RESTART_ADAPTER,))


def test_desfazer_nao_mexe_no_que_e_do_pacote_debian(system):
    package_rule = system.path / "etc/udev/rules.d/70-fastpad-keyboard.rules"
    system_setup.run("install", (SHORTCUT,))
    package_rule.write_text("regra do pacote")
    unit = system.path / UNIT
    unit.parent.mkdir(parents=True)
    unit.write_text('ExecStart="/usr/bin/python3" "/usr/lib/fastpad/devices/bluetooth/ssp_helper.py" daemon\n')
    assert system_setup.run("undo").kind == "done"
    assert package_rule.read_text() == "regra do pacote" and unit.exists()
    assert not [call for call in system.calls() if "disable" in call]


def test_desfazer_retira_a_permissao_ja_dada_so_aos_teclados(system):
    system_setup.run("install", (SHORTCUT,))
    (system.path / "dev/input").mkdir(parents=True)
    for name in ("event1", "event2"):
        (system.path / "dev/input" / name).touch()
    system.fake("udevadm", 'case "$*" in *property*event1) echo ID_INPUT_KEYBOARD=1 ;; *property*) echo ID_INPUT_MOUSE=1 ;; esac')
    system_setup.run("undo")
    assert [call for call in system.calls() if call.startswith("setfacl")] == [
        f"setfacl -b {system.path}/dev/input/event1"]


# --- o comando do terminal ------------------------------------------------------------------------------
def test_comando_do_terminal_abre_o_mesmo_appimage(monkeypatch):
    monkeypatch.setenv("APPIMAGE", "/opt/Meus Apps/Fast Pad.AppImage")
    assert system_setup.terminal_command("install", (BLUETOOTH, SHORTCUT)) == (
        "'/opt/Meus Apps/Fast Pad.AppImage' config --prepare bluetooth,global-shortcut")
    assert system_setup.terminal_command("undo").endswith("config --undo-prepare")


def test_comando_do_terminal_roda_com_sudo(system):
    system.fake("sudo", f'DESTDIR="{system.path}" exec "$@"')
    command = system_setup.terminal_command("install", (SHORTCUT,))
    env = dict(os.environ, DISPLAY="")
    result = subprocess.run(["/bin/sh", "-c", command], env=env, capture_output=True, text=True, timeout=60)
    assert result.returncode == 0, result.stderr
    assert "FASTPAD-RESULT ok global-shortcut" in result.stdout
    assert (system.path / RULE).exists() and "pkexec" not in system.calls()


# --- o módulo que o pkexec pode rodar ---------------------------------------------------------------------
def test_o_pkexec_so_recebe_o_que_so_o_root_muda(system, monkeypatch):
    system_setup.run("install", (FIX,))
    copy = system.path / COPY
    helper = copy / "devices/bluetooth/ssp_helper.py"
    unit = system.path / UNIT
    unit.write_text(ssp_helper.render_systemd_unit(helper))
    assert ssp_helper.privileged_helper(True, copy=copy, unit_path=unit) is None        # nem a cópia é do root aqui

    monkeypatch.setattr(ssp_helper, "only_root_can_change", lambda path: path == helper)
    assert ssp_helper.privileged_helper(True, copy=copy, unit_path=unit) == helper
    (copy / "devices/bluetooth/rules.py").write_text("# de outra versão\n")
    assert ssp_helper.privileged_helper(True, copy=copy, unit_path=unit) is None
    assert ssp_helper.privileged_helper(False, copy=copy, unit_path=unit) == helper      # desligar continua possível


def test_correcao_desligada_pela_chave_continua_instalada(system):
    """Desligar na janela Bluetooth remove só a unidade: a cópia fica, e a chave tem de poder religar."""
    system_setup.run("install", (FIX,))
    (system.path / UNIT).unlink()
    assert system_setup.read_state().items[FIX] == READY
    (system.path / COPY / "devices/bluetooth/rules.py").write_text("# de outra versão\n")
    assert system_setup.read_state().items[FIX] == MISSING


def test_copia_velha_nao_importa_se_o_servico_e_o_do_pacote(system):
    system_setup.run("install", (FIX,))
    (system.path / COPY / "devices/bluetooth/rules.py").write_text("# de outra versão\n")
    (system.path / UNIT).write_text(
        'ExecStart="/usr/bin/python3" "/usr/lib/fastpad/devices/bluetooth/ssp_helper.py" daemon\n')
    assert system_setup.read_state().items[FIX] == READY


# --- a tela de login --------------------------------------------------------------------------------------
@pytest.fixture
def lightdm(system):
    setup_support.with_login(system.path)
    system.fake("getent", "printf 'root:x:0:0::/root:/bin/sh\\nana:x:1000:1000::/casa/ana:/bin/sh\\nbia:x:1001:1001::/casa/bia:/bin/sh\\n'")
    return system


CONF, ENTRY, START = system_setup.LOGIN_FILES


def test_a_tela_de_login_so_e_oferecida_onde_serve(system, tmp_path):
    assert LOGIN not in system_setup.read_state().items
    for number, missing in enumerate(("usr/lib/fastpad/login_main.py", system_setup.ORIGINAL_LOGIN, system_setup.DISPLAY_MANAGER)):
        root = setup_support.with_login(setup_support.bare_system(tmp_path / str(number)))
        assert system_setup.read_state(root).items[LOGIN] == MISSING
        (root / missing).unlink()
        assert LOGIN not in system_setup.read_state(root).items


def test_instala_a_tela_de_login_e_a_original_abre_sem_o_programa(lightdm, tmp_path):
    outcome = system_setup.run("install", (LOGIN,))
    assert (outcome.kind, outcome.warnings) == ("done", (system_setup.RESTART_LOGIN,))
    assert [call for call in lightdm.calls() if "install -y" in call][0].endswith("gir1.2-lightdm-1")
    state = system_setup.read_state()
    assert state.items[LOGIN] == READY and not state.can_undo, "desfazer tudo não mexe nela"
    assert "greeter-session=fastpad-login" in (lightdm.path / CONF).read_text()
    assert "Exec=/opt/fastpad-login/start\n" in (lightdm.path / ENTRY).read_text()
    assert sorted(path.name for path in (lightdm.path / "var/lib/fastpad-login").iterdir()) == ["ana", "bia"]

    start = lightdm.path / START
    assert "/usr/lib/fastpad/resources/setup/login-screen.sh" in start.read_text()
    program = tmp_path / "login-screen.sh"
    start.write_text(start.read_text().replace("/usr/lib/fastpad/resources/setup/login-screen.sh", str(program)))
    lightdm.fake("slick-greeter", "echo original")
    def opened():
        return subprocess.run([start], capture_output=True, text=True, timeout=20).stdout.strip()
    assert opened() == "original"
    program.write_text("echo fastpad\n")            # os recursos são instalados sem permissão de execução
    assert opened() == "fastpad"


def opened(lightdm, tmp_path):
    """O que o LightDM abriria agora."""
    program = tmp_path / "login-screen.sh"
    program.write_text('echo "fastpad $1"\n')
    lightdm.fake("slick-greeter", "echo original")
    text = (lightdm.path / START).read_text().replace("/usr/lib/fastpad/resources/setup/login-screen.sh", str(program))
    return subprocess.run(["/bin/sh", "-c", text], capture_output=True, text=True, timeout=20).stdout.strip()


def prepare_login(lightdm):
    """O que o pacote e a instalação manual chamam."""
    script = ROOT / "src/resources/setup/setup.sh"
    subprocess.run(["/bin/sh", script, "prepare-login"], env={**os.environ, "DESTDIR": str(lightdm.path)}, check=True, timeout=20)


def lightdm_started(lightdm, moment):
    pid = lightdm.path / "run/lightdm.pid"
    pid.parent.mkdir(exist_ok=True)
    pid.touch()
    os.utime(pid, (moment, moment))


def with_library(lightdm):
    """A biblioteca do LightDM, que o pacote do FastPad traz e a instalação manual não."""
    library = lightdm.path / "usr/lib/x86_64-linux-gnu/girepository-1.0/LightDM-1.typelib"
    library.parent.mkdir(parents=True)
    library.touch()


def test_vem_instalada_e_desligada_e_a_escolha_vale_na_proxima_tela_de_login(lightdm, tmp_path):
    with_library(lightdm)
    prepare_login(lightdm)
    state = system_setup.read_state()
    assert (state.items[LOGIN], state.login) == (READY, LOGIN_OFF) and opened(lightdm, tmp_path) == "original"
    assert not (lightdm.path / "var/lib/fastpad-login").exists(), "sem uso, nada de cada pessoa fica à vista"
    lightdm_started(lightdm, time.time() + 60)          # o computador reiniciou depois de instalar
    for choice, seen in ((LOGIN_ON_BUTTON, "fastpad button"), (LOGIN, "fastpad always"), (LOGIN_OFF, "original")):
        outcome = system_setup.run("install", (choice,))
        assert (outcome.kind, outcome.warnings, system_setup.read_state().login) == ("done", (), choice)
        assert opened(lightdm, tmp_path) == seen
        assert (lightdm.path / "var/lib/fastpad-login/ana").is_dir() == (choice != LOGIN_OFF)
    assert not [call for call in lightdm.calls() if call.startswith("apt-get")], "os pacotes vieram com o FastPad"


def test_escolhida_antes_de_o_lightdm_reiniciar_avisa(lightdm):
    lightdm_started(lightdm, time.time() - 60)
    prepare_login(lightdm)
    assert system_setup.run("install", (LOGIN_ON_BUTTON,)).warnings == (system_setup.RESTART_LOGIN,)
    assert system_setup.run("install", (LOGIN_OFF,)).warnings == ()


@pytest.mark.parametrize("choice", [LOGIN, LOGIN_ON_BUTTON, LOGIN_OFF])
def test_atualizar_mantem_a_escolha(lightdm, choice):
    system_setup.run("install", (choice,))
    prepare_login(lightdm)
    assert system_setup.read_state().login == choice


def test_instalada_antes_de_haver_modos_continua_sempre_a_do_fastpad(lightdm):
    system_setup.run("install", (LOGIN,))
    start = lightdm.path / START
    start.write_text("".join(line for line in start.read_text().splitlines(True) if not line.startswith("MODE=")))
    assert system_setup.read_state().login == LOGIN
    prepare_login(lightdm)
    assert system_setup.read_state().login == LOGIN


@pytest.mark.parametrize("missing", [system_setup.ORIGINAL_LOGIN, system_setup.DISPLAY_MANAGER])
def test_onde_a_tela_de_login_nao_serve_instalar_o_fastpad_nao_toca_nela(lightdm, missing):
    (lightdm.path / missing).unlink()
    prepare_login(lightdm)
    assert not any((lightdm.path / path).exists() for path in system_setup.LOGIN_FILES)


def test_preparada_sem_a_biblioteca_ela_vem_quando_se_liga(lightdm):
    prepare_login(lightdm)
    assert system_setup.run("install", (LOGIN_OFF,)).kind == "done"
    assert not [call for call in lightdm.calls() if call.startswith("apt-get")], "a do sistema não precisa dela"
    system_setup.run("install", (LOGIN,))
    assert [call for call in lightdm.calls() if call.endswith("install -y gir1.2-lightdm-1")]


OTHER = "[Seat:*]\ngreeter-session = lightdm-gtk-greeter\n"


@pytest.mark.parametrize("path", ["etc/lightdm/lightdm.conf.d/50-outra.conf", "etc/lightdm/lightdm.conf"])
def test_quem_usa_outra_tela_de_login_continua_com_ela(lightdm, path):
    """O `slick-greeter` está instalado, mas não é ele que o LightDM abre."""
    chosen = lightdm.path / path
    chosen.parent.mkdir(parents=True, exist_ok=True)
    chosen.write_text(OTHER)
    prepare_login(lightdm)
    assert not any((lightdm.path / each).exists() for each in system_setup.LOGIN_FILES)
    system_setup.run("install", (LOGIN,))
    prepare_login(lightdm)
    assert system_setup.read_state().login == LOGIN, "quem a escolheu fica com ela"
    assert system_setup.run("install", (LOGIN_OFF,)).kind == "done"
    assert not (lightdm.path / CONF).exists() and system_setup.read_state().login == LOGIN_OFF


def test_a_configuracao_que_o_lightdm_le_por_ultimo_e_a_que_vale(lightdm):
    early = lightdm.path / "usr/share/lightdm/lightdm.conf.d/50-outra.conf"
    early.write_text(OTHER + "#greeter-session=comentada\n")
    prepare_login(lightdm)
    assert (lightdm.path / CONF).exists()


def test_a_falha_da_variacao_traz_o_nome_do_item(lightdm):
    (lightdm.path / system_setup.ORIGINAL_LOGIN).unlink()
    assert system_setup.run("install", (LOGIN_ON_BUTTON,)).failed == (LOGIN,)


def test_desfazer_a_tela_de_login_deixa_a_original_para_o_lightdm_ja_aberto(lightdm):
    system_setup.run("install", (LOGIN, SHORTCUT))
    outcome = system_setup.run("undo", (LOGIN,))
    assert (outcome.kind, outcome.warnings) == ("done", (system_setup.RESTART_LOGIN,))
    assert system_setup.read_state().items[LOGIN] == MISSING
    assert not any((lightdm.path / path).exists() for path in (CONF, START, "var/lib/fastpad-login"))
    assert "Exec=slick-greeter\n" in (lightdm.path / ENTRY).read_text()
    assert (lightdm.path / RULE).exists(), "o outro item fica"
    system_setup.run("install", (LOGIN,))
    assert system_setup.run("undo").kind == "done"
    assert not (lightdm.path / RULE).exists() and (lightdm.path / CONF).exists()


def test_sem_a_original_a_tela_de_login_nao_se_instala(lightdm):
    (lightdm.path / system_setup.ORIGINAL_LOGIN).unlink()
    assert system_setup.run("install", (LOGIN,)).failed == (LOGIN,)
    assert not (lightdm.path / CONF).exists()


def test_comando_do_terminal_desfaz_so_a_tela_de_login(monkeypatch):
    monkeypatch.setenv("APPIMAGE", "/opt/FastPad.AppImage")
    assert system_setup.terminal_command("undo", (LOGIN,)).endswith("config --undo-prepare login-screen")
