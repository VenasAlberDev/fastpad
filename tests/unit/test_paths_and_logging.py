"""1.0.0-beta.3: caminhos e log comuns ao monitor e ao configurador (`paths`, `logging_setup`)."""
from __future__ import annotations

import logging
import logging.handlers
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from app_info import APP_VERSION  # noqa: E402
import logging_setup  # noqa: E402
import paths  # noqa: E402


def test_dados_do_usuario_ficam_nas_pastas_de_sempre(tmp_path, monkeypatch):
    """Mudar uma destas pastas faria o usuário "perder" a configuração na atualização."""
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "outra"))   # nunca foi usado: segue ignorado
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "outra"))
    assert paths.config_file() == tmp_path / ".config/fastpad/config.json"
    assert paths.known_devices_file() == tmp_path / ".config/fastpad/known_devices.json"
    assert paths.log_dir() == tmp_path / ".local/state/fastpad"
    assert not list(tmp_path.iterdir()), "consultar um caminho não cria pasta"


def test_locks_ficam_no_runtime_da_sessao_com_os_nomes_de_sempre(tmp_path, monkeypatch):
    """O nome do lock é o contrato entre os dois processos (inclusive de versões diferentes)."""
    runtime = tmp_path / "run"
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(runtime))
    assert paths.prompt_lock_path() == runtime / "fastpad-prompt.lock"
    assert paths.config_window_lock_path() == runtime / "fastpad-config-window.lock"
    assert runtime.is_dir()


def test_recursos_da_arvore_de_codigo_fonte_existem():
    assert (paths.icons_dir() / "controle_xbox.svg").is_file()
    assert (paths.source_tree_icon_root() / "hicolor/scalable/apps/fastpad.svg").is_file()


@pytest.fixture
def root_logger():
    root = logging.getLogger()
    level, handlers = root.level, list(root.handlers)
    yield root
    for handler in root.handlers:
        if handler not in handlers:
            handler.close()
    root.handlers[:] = handlers
    root.setLevel(level)


def test_log_vai_para_o_terminal_e_para_o_arquivo_rotativo(tmp_path, root_logger):
    log_path = tmp_path / "estado" / "app.log"
    for _ in range(2):      # reconfigurar substitui os handlers, não duplica linhas
        assert logging_setup.configure_logging(log_path, debug=False, max_bytes=1000, backup_count=2) is None
    assert root_logger.level == logging.INFO
    assert len(root_logger.handlers) == 2
    rotating = root_logger.handlers[1]
    assert isinstance(rotating, logging.handlers.RotatingFileHandler)
    assert (rotating.maxBytes, rotating.backupCount) == (1000, 2)
    logging.getLogger("teste").info("acentuação")
    line = log_path.read_text(encoding="utf-8")
    assert line.count("INFO teste: acentuação") == 1
    assert "mono_ms=" in line


def test_sem_arquivo_o_terminal_continua_e_o_erro_e_devolvido(tmp_path, root_logger):
    (tmp_path / "arquivo").write_text("", encoding="utf-8")
    error = logging_setup.configure_logging(
        tmp_path / "arquivo" / "app.log", debug=True, max_bytes=1000, backup_count=2)
    assert isinstance(error, OSError)
    assert root_logger.level == logging.DEBUG
    assert len(root_logger.handlers) == 1


def test_log_do_monitor_tem_versao_e_tempo_monotonico(tmp_path, root_logger):
    import monitor_main
    log_path = tmp_path / "monitor.log"
    monitor_main.configure_logging(debug=True, log_file=str(log_path))
    lines = log_path.read_text(encoding="utf-8").splitlines()
    assert any(f"FastPad {APP_VERSION} started; level=DEBUG" in line for line in lines)
    assert all(re.search(r" mono_ms=\d+\.\d{3} INFO fastpad: ", line) for line in lines)


def test_monitor_avisa_quando_nao_consegue_abrir_o_arquivo_de_log(tmp_path, root_logger, capfd):
    import monitor_main
    (tmp_path / "arquivo").write_text("", encoding="utf-8")
    monitor_main.configure_logging(log_file=str(tmp_path / "arquivo" / "monitor.log"))
    assert "Could not create the log file" in capfd.readouterr().err
