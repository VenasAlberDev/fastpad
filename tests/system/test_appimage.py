"""As peças do AppImage (`tools/appimage/`), sem montar o AppImage: ambiente dos programas abertos e serviço do usuário.

Tudo em pastas temporárias, com `systemctl` e `start-service.sh` falsos: nada chega ao systemd de quem roda os testes.
"""
from __future__ import annotations

import importlib.util
import os
import shutil
import subprocess
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
PARTS = ROOT / "tools/appimage"
UNIT = ".config/systemd/user/fastpad.service"
AUTOSTART = ".config/autostart/fastpad-autostart.desktop"
RETIRE = ROOT / "src/resources/setup/retire-appimage.sh"


def script(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("#!/bin/sh\n" + text, encoding="utf-8")
    path.chmod(0o755)
    return path


@pytest.fixture
def appdir(tmp_path):
    """Um AppDir com as peças de verdade e um `python3` falso que mostra o que recebeu."""
    root = tmp_path / "App Dir"
    lib = root / "usr/lib/fastpad"
    lib.mkdir(parents=True)
    shutil.copy(PARTS / "AppRun", root / "AppRun")
    shutil.copy(PARTS / "service.sh", lib / "appimage-service.sh")
    (lib / "resources/setup").mkdir(parents=True)
    shutil.copy(RETIRE, lib / "resources/setup")
    shutil.copy(ROOT / "debian/usr/lib/systemd/user/fastpad.service", lib)
    shutil.copy(ROOT / "debian/etc/xdg/autostart/fastpad-autostart.desktop", lib)
    (lib / "app_info.py").write_text('APP_VERSION = "9.9.9"\n', encoding="utf-8")
    script(lib / "start-service.sh", 'echo start-service >> "$CALLS"\n')
    script(root / "usr/bin/python3", 'printf "ARG=%s\\n" "$@"\nenv\n')
    for name in ("monitor", "config"):
        (root / "bin").mkdir(exist_ok=True)
        shutil.copy(PARTS / "sibling.sh", root / f"bin/fastpad-{name}")
    return root


@pytest.fixture
def service(appdir, tmp_path):
    """Roda o AppImage falso com uma opção do serviço; `.home`, `.calls` e `.env` ficam à mão."""
    home = tmp_path / "home"
    home.mkdir()
    calls = tmp_path / "calls"
    calls.touch()
    # Parado, a menos que o teste crie o arquivo `active`.
    script(tmp_path / "bin/systemctl",
           'case "$*" in *is-active*) test -e "$CALLS.active"; exit ;; esac\necho "systemctl $*" >> "$CALLS"\n')
    env = {"HOME": str(home), "CALLS": str(calls), "PATH": f"{tmp_path / 'bin'}:/usr/bin:/bin", "LANGUAGE": "pt_BR",
           "XDG_RUNTIME_DIR": str(tmp_path / "run"), "FASTPAD_SYSTEM_ROOT": str(tmp_path / "system"),
           "APPIMAGE": str(tmp_path / "Meus Apps/Fast%Pad.AppImage")}

    def run(action):
        return subprocess.run([str(appdir / "usr/lib/fastpad/appimage-service.sh"), action], env=env,
                              capture_output=True, text=True, timeout=20)
    run.home, run.calls, run.env = home, calls, env
    return run


def test_servico_aponta_para_o_arquivo_appimage(service):
    assert service("ensure").returncode == 0
    path = service.env["APPIMAGE"].replace("%", "%%")
    unit = (service.home / UNIT).read_text(encoding="utf-8").splitlines()
    assert f'ExecStart="{path}" monitor' in unit
    assert f"ConditionFileIsExecutable={path}" in unit
    assert f'Exec="{path}" --start-service' in (service.home / AUTOSTART).read_text(encoding="utf-8").splitlines()
    assert service.calls.read_text().splitlines()[-1] == "start-service"


def test_abrir_de_novo_nao_mexe_no_servico_em_dia(service):
    service("ensure")
    service.calls.write_text("")
    assert service("ensure").returncode == 0
    assert service.calls.read_text() == ""


def test_arquivo_movido_atualiza_e_reinicia_o_servico(service):
    service("ensure")
    service.env["APPIMAGE"] = "/outro/lugar/fastpad.appimage"
    service.calls.write_text("")
    service("ensure")
    assert 'ExecStart="/outro/lugar/fastpad.appimage" monitor' in (service.home / UNIT).read_text(encoding="utf-8")
    assert "systemctl --user try-restart fastpad.service" in service.calls.read_text()


@pytest.mark.parametrize("folder", ["usr/lib/fastpad", "usr/local/lib/fastpad"])
@pytest.mark.parametrize("action", ["ensure", "install-service"])
def test_fastpad_instalado_no_sistema_continua_valendo(service, folder, action):
    installed = Path(service.env["FASTPAD_SYSTEM_ROOT"]) / folder / "monitor_main.py"
    installed.parent.mkdir(parents=True)
    installed.touch()
    result = service(action)
    assert result.returncode != 0 and "já está instalado" in result.stderr
    assert not (service.home / ".config").exists() and service.calls.read_text() == ""


def test_instalar_o_servico_liga_o_que_foi_desligado(service):
    service("ensure")
    service.calls.write_text("")
    assert service("install-service").returncode == 0
    assert service.calls.read_text() == "start-service\n"
    script(Path(service.env["PATH"].split(":")[0]).parent / "App Dir/usr/lib/fastpad/start-service.sh", "exit 1\n")
    result = service("install-service")
    assert result.returncode != 0 and "inicia com a sua sessão" not in result.stdout


def test_instalar_de_novo_nao_reinicia_o_servico_que_ja_roda(service):
    """O reinício fecharia os programas abertos pelo Launcher, que vivem no grupo do serviço."""
    service("ensure")
    service.calls.write_text("")
    Path(f"{service.calls}.active").touch()
    assert service("install-service").returncode == 0
    assert service.calls.read_text() == "systemctl --user enable fastpad.service\n"


@pytest.mark.parametrize("action", ["ensure", "install-service", "start-service"])
def test_fastpad_instalado_depois_assume_no_lugar_do_appimage(service, action):
    service("ensure")
    folder = Path(service.env["FASTPAD_SYSTEM_ROOT"]) / "usr/lib/fastpad"
    script(folder / "start-service.sh", 'echo instalado >> "$CALLS"\n')
    (folder / "monitor_main.py").touch()
    service.calls.write_text("")
    service(action)
    assert not (service.home / UNIT).exists() and not (service.home / AUTOSTART).exists()
    assert service.calls.read_text().splitlines() == [
        "systemctl --user disable --now fastpad.service", "systemctl --user daemon-reload", "instalado"]


def test_a_instalacao_so_retira_o_que_e_do_appimage(service):
    def retire():
        subprocess.run(["/bin/sh", str(RETIRE)], env=service.env, check=True, timeout=20)
    service("ensure")
    retire()
    assert not (service.home / UNIT).exists() and not (service.home / AUTOSTART).exists()
    (service.home / UNIT).write_text("[Service]\nExecStart=/meu/fastpad\n", encoding="utf-8")
    service.calls.write_text("")
    retire()
    assert (service.home / UNIT).exists() and service.calls.read_text() == ""


@pytest.mark.parametrize("action", ["ensure", "install-service", "remove-service"])
def test_servico_de_outra_origem_nao_e_tocado(service, action):
    other = service.home / UNIT
    other.parent.mkdir(parents=True)
    other.write_text("[Service]\nExecStart=/meu/fastpad\n", encoding="utf-8")
    assert service(action).returncode != 0
    assert other.read_text(encoding="utf-8") == "[Service]\nExecStart=/meu/fastpad\n"
    assert service.calls.read_text() == ""


def test_servico_removido_so_volta_a_pedido(service):
    config = service.home / ".config/fastpad/config.json"
    config.parent.mkdir(parents=True)
    config.write_text("{}")
    service("ensure")
    assert service("remove-service").returncode == 0
    assert not (service.home / UNIT).exists() and not (service.home / AUTOSTART).exists()
    assert config.read_text() == "{}"
    service("ensure")
    assert not (service.home / UNIT).exists()
    assert service("install-service").returncode == 0
    assert (service.home / UNIT).exists()


def run_apprun(appdir, tmp_path, *args, **extra):
    env = {"HOME": str(tmp_path), "PATH": "/usr/bin:/bin", "LD_LIBRARY_PATH": "/do/usuario", **extra}
    output = subprocess.run([str(appdir / "AppRun"), *args], env=env, capture_output=True, text=True, check=True,
                            timeout=20).stdout.splitlines()
    return ([line[4:] for line in output if line.startswith("ARG=")],
            dict(line.split("=", 1) for line in output if "=" in line and not line.startswith("ARG=")))


@pytest.mark.parametrize("args, program", [
    (["monitor", "--check"], "monitor_main.py"), (["config", "--debug"], "config_main.py"),
    (["--debug"], "config_main.py")])
def test_apprun_escolhe_o_programa_e_repassa_as_opcoes(appdir, tmp_path, args, program):
    received, _ = run_apprun(appdir, tmp_path, *args)
    assert Path(received[0]).name == program and received[1:] == args[-1:]


@pytest.mark.parametrize("args", [[], [""]])
def test_sem_argumentos_abre_o_launcher_e_prepara_o_servico(appdir, tmp_path, args):
    calls = tmp_path / "service-calls"
    script(appdir / "usr/lib/fastpad/appimage-service.sh", f'echo "$*" >> "{calls}"\n')
    received, _ = run_apprun(appdir, tmp_path, *args)
    assert Path(received[0]).name == "monitor_main.py" and received[1:] == ["--open-launcher"]
    deadline = time.monotonic() + 5         # o serviço é preparado à parte, sem atrasar a janela
    while not (calls.exists() and calls.read_text()) and time.monotonic() < deadline:
        time.sleep(0.02)
    assert calls.read_text() == "ensure\n"


@pytest.fixture
def environment_module():
    spec = importlib.util.spec_from_file_location("appimage_environment", PARTS / "sitecustomize.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_programa_aberto_recebe_o_ambiente_de_antes_do_appimage(appdir, tmp_path, environment_module):
    before = {"HOME": str(tmp_path), "PATH": "/usr/bin:/bin", "LD_LIBRARY_PATH": "/do/usuario", "GTK_MODULES": "xapp"}
    _, inside = run_apprun(appdir, tmp_path, "monitor", GTK_MODULES="xapp", APPIMAGE="/x/FastPad.AppImage")
    assert str(appdir) in inside["LD_LIBRARY_PATH"] and "GTK_MODULES" not in inside
    child = environment_module.child_environment(inside, "/usr/bin/steam", str(appdir))
    assert {name: value for name, value in child.items() if name not in ("PWD", "SHLVL", "_", "OLDPWD")} == before


def test_ferramenta_do_pacote_fica_com_as_bibliotecas_dele(appdir, environment_module):
    inside = {"LD_LIBRARY_PATH": "/pacote", "PATH": "/x"}
    assert environment_module.child_environment(inside, f"{appdir}/usr/bin/xdotool", str(appdir)) == inside


def test_ferramenta_do_pacote_chamada_por_outro_programa_tambem(appdir, environment_module):
    inside = {"LD_LIBRARY_PATH": "/pacote", "PATH": "/x"}
    delayed = ["sh", "-c", 'sleep 0.35; exec "$@"', "sh", f"{appdir}/usr/bin/xdotool", "windowactivate", "1"]
    assert environment_module.child_environment(inside, delayed, str(appdir)) == inside
    assert "LD_LIBRARY_PATH" not in environment_module.child_environment(inside, ["sh", "-c", "steam"], str(appdir))


def test_processo_irmao_abre_pelo_mesmo_arquivo(appdir, tmp_path, environment_module):
    appimage = script(tmp_path / "FastPad.AppImage", 'printf "%s\\n" "$@"\n')
    sibling = appdir / "bin/fastpad-monitor"
    env = environment_module.child_environment(
        {"APPIMAGE": str(appimage), "PATH": "/p", "FASTPAD_ORIG_PATH": os.environ["PATH"]}, sibling, str(appdir))
    output = subprocess.run([str(sibling), "--open-launcher"], env=env, capture_output=True, text=True, check=True)
    assert output.stdout.splitlines() == ["monitor", "--open-launcher"]


def opened_libraries():
    spec = importlib.util.spec_from_file_location("opened_libraries", PARTS / "opened_libraries.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_acha_as_bibliotecas_abertas_por_ctypes_em_cada_forma(tmp_path):
    find = opened_libraries()
    assert find.opened_by('import ctypes\nctypes.CDLL("libfoo.so.0")') == {"libfoo.so.0"}
    assert find.opened_by('from ctypes.util import find_library\nCDLL(find_library("foo-bar"))') == {"libfoo-bar.so"}
    assert find.opened_by('names = [ctypes.util.find_library(n) for n in ("A", "B")]') == {"libA.so", "libB.so"}
    assert find.opened_by('NAME = "libfoo.so.1"\ndef load(name=NAME): return ctypes.CDLL(name)') == {"libfoo.so.1"}
    assert find.opened_by('ctypes.CDLL(None)') is None and find.opened_by('print("libfoo.so.1")') is None
    (tmp_path / "unknown.py").write_text("ctypes.CDLL(choose())", encoding="utf-8")
    with pytest.raises(SystemExit, match="unknown.py"):
        find.opened_in(tmp_path)


def test_as_bibliotecas_do_programa_entram_na_montagem():
    assert opened_libraries().opened_in(ROOT / "src") >= {"libxcb-res.so", "libXtst.so", "libcanberra.so.0", "libglib-2.0.so.0"}
