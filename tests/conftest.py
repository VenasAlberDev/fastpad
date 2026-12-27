"""Base do pytest para a suíte do FastPad.

1. Isolamento do sistema real. Este arquivo é importado antes de qualquer módulo de teste, então
   `HOME`, `XDG_RUNTIME_DIR`, `XDG_CONFIG_HOME` (e os demais `XDG_*` de dados do usuário) passam a
   apontar para um diretório temporário da sessão *antes* de os módulos de `src/`
   calcularem `APP_DIR` na importação. `DISPLAY` e `WAYLAND_DISPLAY` saem: nenhum teste fala com a
   tela real; quem precisa de servidor X usa o Xvfb de `gui_support`.
2. A fixture `autouse` `isolated_env` confere esse isolamento a cada teste e restaura `os.environ`
   ao fim, para um teste não contaminar o seguinte no mesmo processo.
3. Arquivos de GUI (em `gui/` e `hardware/`; chamam `gui_support.bootstrap()` na importação) rodam
   **um por processo**: num processo só, a suíte atual falha e trava. Por isso só são
   coletados quando o arquivo é passado explicitamente ao pytest; `tools/run-tests.py` roda todos assim.
4. Marcadores pela pasta (`unit/`, `integration/`, `system/`, `gui/`, `hardware/`), desde a beta.11.
5. Idioma (beta.12): o texto do código é inglês, mas os testes conferem as telas como o desenvolvedor as vê, em
   português. As traduções de `po/` são compiladas numa pasta da sessão e `LANGUAGE=pt_BR` vale para o processo e
   para os que ele abre. Quem confere o inglês abre um processo com `LANGUAGE=en` (`support/language_support.py`).
"""
from __future__ import annotations

import os
import pwd
import shutil
import sys
import tempfile
from pathlib import Path

import pytest

TESTS = Path(__file__).resolve().parent
SUPPORT = TESTS / "support"         # auxiliares comuns (`gui_support`, `config_support`...), de qualquer pasta
SRC = TESTS.parent / "src"          # os módulos do programa: um arquivo de teste roda sozinho, sem depender de outro
for _path in (SRC, SUPPORT):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))
import setup_support  # noqa: E402

_REAL_HOME = pwd.getpwuid(os.getuid()).pw_dir

# --- 1. isolamento da sessão (executa na importação do conftest, antes da coleta) -------------
_SESSION_TMP = tempfile.mkdtemp(prefix="fastpad-pytest-")
_SESSION_HOME = Path(_SESSION_TMP) / "home"
_SESSION_RUNTIME = Path(_SESSION_TMP) / "run"
_SESSION_HOME.mkdir()
_SESSION_RUNTIME.mkdir(mode=0o700)
os.environ.update(
    HOME=str(_SESSION_HOME),
    XDG_RUNTIME_DIR=str(_SESSION_RUNTIME),
    XDG_CONFIG_HOME=str(_SESSION_HOME / ".config"),
    XDG_DATA_HOME=str(_SESSION_HOME / ".local" / "share"),
    XDG_STATE_HOME=str(_SESSION_HOME / ".local" / "state"),
    XDG_CACHE_HOME=str(_SESSION_HOME / ".cache"),
    FASTPAD_NO_POWER="1",          # o logind é o do sistema real: nenhum teste suspende nem desliga o computador
    # O barramento da sessão real alcança o Cinnamon (trocaria as telas e o brilho de quem desenvolve): endereço morto.
    # Quem precisa de D-Bus sobe um `dbus-daemon` privado.
    DBUS_SESSION_BUS_ADDRESS=f"unix:path={_SESSION_RUNTIME}/no-session-bus",
    PULSE_SERVER=f"unix:{_SESSION_RUNTIME}/no-sound",       # nem o volume real
    CANBERRA_DRIVER="null",        # nenhum teste faz som: a libcanberra não abre a saída de áudio
    FASTPAD_SYSTEM_ROOT=str(setup_support.prepared_system(Path(_SESSION_TMP) / "system")),    # não o desta máquina
    FASTPAD_LOCAL_DEFAULTS="",     # dev/local-defaults.json de quem desenvolve não vale em teste
)
for _name in ("DISPLAY", "WAYLAND_DISPLAY"):
    os.environ.pop(_name, None)

# --- 5. idioma: português, com a tradução do código-fonte (antes de qualquer módulo de src/ importar o i18n) -----
sys.path.insert(0, str(TESTS.parent / "tools"))
import translations  # noqa: E402

LOCALE_DIR = Path(_SESSION_TMP) / "locale"
translations.compile_all(LOCALE_DIR)
os.environ.update(FASTPAD_LOCALE_DIR=str(LOCALE_DIR), LANGUAGE="pt_BR")

ISOLATED_VARS = ("HOME", "XDG_RUNTIME_DIR", "XDG_CONFIG_HOME")


def pytest_unconfigure(config):
    shutil.rmtree(_SESSION_TMP, ignore_errors=True)


def _is_real_location(value: str | None) -> bool:
    if not value:
        return True
    path = os.path.realpath(value)
    real_home = os.path.realpath(_REAL_HOME)
    if path == real_home:
        return True
    real_runtime = f"/run/user/{os.getuid()}"
    return path == real_runtime or path.startswith(real_home + os.sep + ".config")


# --- 2. ambiente por módulo, conferência e restauração por teste ------------------------------
# Vários arquivos antigos trocam HOME/XDG_RUNTIME_DIR no nível do módulo, na importação (como se
# cada um fosse um processo). Num pytest só, valeria o último importado. Aqui cada módulo é
# importado com o ambiente da sessão, o ambiente que ele deixou é guardado e reaplicado só
# durante os testes dele: o mesmo efeito de um processo por arquivo, sem mudar os testes.
_module_env: dict[str, dict[str, str]] = {}


@pytest.hookimpl(hookwrapper=True)
def pytest_make_collect_report(collector):
    if not isinstance(collector, pytest.Module):
        yield
        return
    before = dict(os.environ)
    yield
    _module_env[str(collector.path)] = dict(os.environ)
    os.environ.clear()
    os.environ.update(before)


_current_module: list[str] = [""]


@pytest.hookimpl(tryfirst=True)
def pytest_runtest_setup(item):
    """Ao entrar num módulo novo, aplica o ambiente dele antes de qualquer fixture (inclusive o
    `setUpClass` do unittest); dentro do mesmo módulo, o que o `setUpClass` deixou é preservado."""
    path = str(item.path)
    if path != _current_module[0]:
        _current_module[0] = path
        module_env = _module_env.get(path)
        if module_env is not None:
            os.environ.clear()
            os.environ.update(module_env)


@pytest.fixture(autouse=True)
def isolated_env(request):
    """Garante HOME/XDG isolados durante o teste e restaura o ambiente depois dele."""
    saved = dict(os.environ)
    if "display" in request.fixturenames:      # o ambiente do módulo pode ter trocado o DISPLAY
        os.environ["DISPLAY"] = request.getfixturevalue("display")
    for name in ISOLATED_VARS:
        if _is_real_location(os.environ.get(name)):
            pytest.fail(f"{name} aponta para o sistema real ({os.environ.get(name)!r})")
    if f"/run/user/{os.getuid()}/" in os.environ.get("DBUS_SESSION_BUS_ADDRESS", "/run/user/%d/" % os.getuid()):
        pytest.fail("DBUS_SESSION_BUS_ADDRESS aponta para o barramento da sessão real")
    yield
    os.environ.clear()
    os.environ.update(saved)


@pytest.fixture(scope="session")
def display():
    """DISPLAY do Xvfb do processo (um só por processo); *skip* visível sem servidor X."""
    import gui_support

    try:
        value = gui_support.start_display()
    except gui_support.Skip as exc:
        pytest.skip(f"GUI: {exc}")
    os.environ["DISPLAY"] = value
    return value


# --- 3. arquivos de GUI: um por processo ------------------------------------------------------
# A pasta diz o tipo do teste: tests/unit, integration, system (sem tela), tests/gui/<área> e tests/hardware
# (com tela, um arquivo por processo). tests/support tem os auxiliares.
GUI_DIRS = ("gui", "hardware")
_gui_not_collected: list[str] = []


def test_kind(path: Path) -> str:
    """A pasta de primeiro nível do arquivo dentro de tests/ ("" fora delas)."""
    try:
        parts = Path(path).resolve().relative_to(TESTS).parts
    except ValueError:
        return ""
    return parts[0] if len(parts) > 1 else ""


def is_gui_file(path: Path) -> bool:
    path = Path(path)
    return path.name.startswith("test_") and path.suffix == ".py" and test_kind(path) in GUI_DIRS


def _explicit_files(config) -> set[Path]:
    files = set()
    for arg in config.args:
        candidate = Path(str(arg).split("::", 1)[0])
        if not candidate.is_absolute():
            candidate = Path(config.invocation_params.dir) / candidate
        if candidate.is_file():
            files.add(candidate.resolve())
    return files


def pytest_ignore_collect(collection_path, config):
    path = Path(collection_path)
    if path.is_file() and is_gui_file(path) and path.resolve() not in _explicit_files(config):
        _gui_not_collected.append(path.name)
        return True
    return None


def pytest_terminal_summary(terminalreporter):
    if _gui_not_collected:
        terminalreporter.write_line(
            f"GUI: {len(_gui_not_collected)} arquivo(s) de GUI não coletado(s) neste processo "
            "(rodam um por processo: python3 tools/run-tests.py)", yellow=True)


# --- 4. marcadores pela pasta -----------------------------------------------------------------
# `slow` não sai da pasta: fica no próprio arquivo (`pytestmark = pytest.mark.slow`).
FOLDER_MARKS = {
    "unit": ("unit",), "integration": ("integration",), "system": ("system",),
    "gui": ("gui",), "hardware": ("gui", "uinput"),
}


def pytest_collection_modifyitems(config, items):
    for item in items:
        for mark in FOLDER_MARKS.get(test_kind(Path(str(item.fspath))), ()):
            item.add_marker(getattr(pytest.mark, mark))
