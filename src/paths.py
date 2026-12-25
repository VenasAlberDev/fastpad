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


def mouse_state_path() -> Path:
    """Estado do modo mouse, escrito pelo serviço (`system/mouse_mode.py`)."""
    return runtime_dir() / "fastpad-mouse-state"


def mouse_request_path() -> Path:
    """Pedido de ligar ou desligar o modo mouse, escrito pelo Launcher."""
    return runtime_dir() / "fastpad-mouse-request"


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
