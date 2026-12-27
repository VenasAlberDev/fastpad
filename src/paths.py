"""Caminhos do aplicativo: dados do usuário, locks da sessão e recursos (instalados ou do código-fonte).

São funções, e não constantes, para valer o HOME/XDG_RUNTIME_DIR do momento da chamada. A configuração
e os logs ficam sempre em ~/.config e ~/.local/state (XDG_CONFIG_HOME e XDG_STATE_HOME nunca foram
usados; passar a usá-los mudaria a pasta de quem os define).
"""
from __future__ import annotations

import os
from pathlib import Path

# Pasta do programa: src/ no código-fonte, /usr/lib/fastpad instalado.
APP_ROOT = Path(__file__).resolve().parent


def config_dir() -> Path:
    return Path.home() / ".config" / "fastpad"


def legacy_config_dir() -> Path:
    """Pasta de dados de antes do nome FastPad (até a 1.0.0, Gamepad Launcher): só lida, pela migração
    (`config.store.migrate_legacy_folder`), e nunca apagada."""
    return Path.home() / ".config" / "controller-launcher"


def config_file() -> Path:
    return config_dir() / "config.json"


def known_devices_file() -> Path:
    return config_dir() / "known_devices.json"


def scripts_dir() -> Path:
    """Onde ficam os scripts das regras de monitores gravadas só com o nome; os outros rodam de onde estão."""
    return config_dir() / "scripts"


def module_dir(name: str) -> Path:
    """Os dados de um módulo de `src/modules/`, separados do resto."""
    return config_dir() / "modules" / name


def display_scales_file() -> Path:
    """A última escala de cada monitor, para quando ele voltar a ser ligado (`system/displays/scales.py`)."""
    return log_dir() / "display-scales.json"


def display_extend_scales_file() -> Path:
    """A escala que a pessoa quis para cada monitor em Estender, com uma escala por tela."""
    return log_dir() / "display-extend-scales.json"


def display_modes_file() -> Path:
    """A última resolução que cada monitor teve por conta própria, para quando ele sair do modo duplicado."""
    return log_dir() / "display-modes.json"


def log_dir() -> Path:
    return Path.home() / ".local" / "state" / "fastpad"


def runtime_dir() -> Path:
    """Pasta de execução do usuário (criada se faltar)."""
    runtime = Path(os.environ.get("XDG_RUNTIME_DIR", f"/tmp/fastpad-{os.getuid()}"))
    runtime.mkdir(parents=True, exist_ok=True)
    return runtime


def prompt_lock_path() -> Path:
    """Lock do Launcher, comum ao serviço e aos processos avulsos (--open-launcher)."""
    return runtime_dir() / "fastpad-prompt.lock"


def config_window_lock_path() -> Path:
    """Lock da janela de configurações: o configurador segura, o monitor consulta."""
    return runtime_dir() / "fastpad-config-window.lock"


def lock_screen_lock_path() -> Path:
    """Lock da tela de bloqueio: duas escreveriam a senha em dobro."""
    return runtime_dir() / "fastpad-lock-screen.lock"


def lock_screen_shown_path() -> Path:
    """Travado enquanto a tela de bloqueio está à vista: o controle é dela."""
    return runtime_dir() / "fastpad-lock-screen-shown.lock"


def mouse_state_path() -> Path:
    """Estado do modo mouse, escrito pelo serviço (`system/mouse_mode.py`)."""
    return runtime_dir() / "fastpad-mouse-state"


def mouse_request_path() -> Path:
    """Pedido de ligar ou desligar o modo mouse, escrito pelo Launcher."""
    return runtime_dir() / "fastpad-mouse-request"


def display_automation_path() -> Path:
    """O que as regras dos monitores já trataram nesta sessão, e como os scripts terminaram."""
    return runtime_dir() / "fastpad-display-automation"


def tv_automation_path() -> Path:
    """Se a TV conectada já foi preparada nesta sessão: reiniciar o serviço não troca a entrada de novo."""
    return runtime_dir() / "fastpad-tv-automation"


def tv_view_path() -> Path:
    """O que o serviço sabe da TV agora, para as janelas (`system/displays/tv_automation.py`)."""
    return runtime_dir() / "fastpad-tv-view"


def old_tv_script_lock() -> Path:
    """Trava do `hdmi-tv-watch`, o script que fazia o papel do FastPad com a TV. Nunca travada daqui."""
    return runtime_dir() / "hdmi-tv-watch.lock"


def display_trial_path() -> Path:
    """Trava de uma troca de telas em prova, que pode não ser mantida (`system/displays/guard.py`)."""
    return runtime_dir() / "fastpad-display-trial.lock"


def display_waiting_path() -> Path:
    """Trava de telas provisórias, acesas enquanto a TV não mostra o computador (`system/displays/tv_screens.py`)."""
    return runtime_dir() / "fastpad-display-waiting.lock"


def script_lock_path(name: str) -> Path:
    """Trava de um script do usuário em execução."""
    return runtime_dir() / f"fastpad-script-{name}.lock"


def local_defaults_file() -> Path | None:
    """Padrões pessoais de quem desenvolve (dev/README.md). Só na árvore de código-fonte."""
    override = os.environ.get("FASTPAD_LOCAL_DEFAULTS")
    if override is not None:
        return Path(override) if override else None
    return APP_ROOT.parent / "dev" / "local-defaults.json" if source_tree_icon_root().is_dir() else None


def resources_dir() -> Path:
    """Arquivos que não são código: desenhos e folhas de estilo."""
    return APP_ROOT / "resources"


def icons_dir() -> Path:
    return resources_dir() / "icons"


def themes_dir() -> Path:
    return resources_dir() / "themes"


def sounds_dir() -> Path:
    """Os sons, um arquivo por evento (`input/sounds.py`)."""
    return resources_dir() / "sounds"


def locale_dir() -> Path:
    """Traduções compiladas (`<idioma>/LC_MESSAGES/fastpad.mo`), geradas de po/ no build e na instalação.

    No código-fonte a pasta não existe (o programa abre em inglês), salvo se FASTPAD_LOCALE_DIR apontar
    para outra: os testes e o `tools/screens.py` compilam as traduções numa pasta temporária."""
    override = os.environ.get("FASTPAD_LOCALE_DIR")
    return Path(override) if override else APP_ROOT / "locale"


def source_tree_icon_root() -> Path:
    """Pasta de ícones do tema na árvore de código-fonte (execução sem instalar)."""
    return APP_ROOT.parent / "debian" / "usr" / "share" / "icons"
