"""Configuração única do log: terminal/journal e arquivo rotativo."""
from __future__ import annotations

import logging
import logging.handlers
from pathlib import Path

LOG_FORMAT = "%(asctime)s mono_ms=%(relativeCreated).3f %(levelname)s %(name)s: %(message)s"


def configure_logging(log_path: Path, *, debug: bool, max_bytes: int, backup_count: int) -> OSError | None:
    """Substitui os handlers do logger raiz. Se o arquivo não puder ser aberto, o terminal/journal
    continua e o erro é devolvido, para quem chamou registrar."""
    root = logging.getLogger()
    root.handlers.clear()
    root.setLevel(logging.DEBUG if debug else logging.INFO)
    formatter = logging.Formatter(LOG_FORMAT)

    stream = logging.StreamHandler()
    stream.setFormatter(formatter)
    root.addHandler(stream)

    try:
        log_path.parent.mkdir(parents=True, exist_ok=True)
        file_handler = logging.handlers.RotatingFileHandler(
            log_path, maxBytes=max_bytes, backupCount=backup_count, encoding="utf-8")
    except OSError as exc:
        return exc
    file_handler.setFormatter(formatter)
    root.addHandler(file_handler)
    return None
