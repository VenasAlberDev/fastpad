"""Os arquivos do módulo, em `paths.module_dir("lgtv")`: a pasta e tudo nela só do usuário."""
from __future__ import annotations

import json
import logging
import os
import tempfile
from pathlib import Path

import paths

LOG = logging.getLogger("fastpad.lgtv")


def path_of(name: str) -> Path:
    return paths.module_dir("lgtv") / name


def read(path: Path) -> dict:
    """Vazio se não há ou não se lê."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as exc:
        LOG.warning("Could not read %s: %s", path.name, type(exc).__name__)     # o conteúdo pode ter a chave
        return {}
    return data if isinstance(data, dict) else {}


def write(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.parent.chmod(0o700)
    descriptor, temporary = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)      # nasce em 0600
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
            json.dump(data, stream, indent=2, ensure_ascii=False)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    except BaseException:
        Path(temporary).unlink(missing_ok=True)
        raise
