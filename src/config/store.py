"""Leitura e gravação do `config.json`, único lugar que toca o arquivo.

- Ler nunca grava, nem cria a pasta. Não precisa de trava: o arquivo só é trocado inteiro (rename).
- Gravar é sempre reler, alterar e trocar sob `flock` em `config.lock`, comum a processos e threads:
  nenhuma alteração simultânea se perde.
- Conteúdo corrompido é copiado para `config.json.corrupt` antes de ser substituído. Arquivo que existe
  mas não pôde ser lido (permissão, E/S) nunca é substituído.
- Um arquivo de antes da 1.0 é copiado uma vez para `config.json.pre-1.0` antes da primeira gravação.
- A pasta de dados de antes do nome FastPad é copiada para a nova uma vez, ao iniciar (`migrate_legacy_folder`).
"""
from __future__ import annotations

import copy
import fcntl
import json
import logging
import os
import shutil
import tempfile
import threading
from contextlib import contextmanager
from pathlib import Path
from typing import Callable

import paths
from . import schema

LOG = logging.getLogger("fastpad.store")


class ConfigStore:
    def __init__(self, path: Path | None = None):
        self._path = path
        self._cache_lock = threading.Lock()
        self._cached: tuple[tuple, dict] | None = None      # (assinatura do arquivo, dados)

    @property
    def path(self) -> Path:
        return self._path or paths.config_file()

    @staticmethod
    def defaults() -> dict:
        """Padrões genéricos, mais os pessoais do desenvolvedor quando roda do código-fonte."""
        path = paths.local_defaults_file()
        if path is None:
            return schema.defaults()
        try:
            local = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(local, dict):
                raise ValueError("not a JSON object")
        except FileNotFoundError:
            local = None
        except (OSError, ValueError) as exc:
            LOG.warning("Local defaults ignored (%s): %s", path, exc)
            local = None
        return schema.defaults(local)

    def load(self) -> dict:
        """Configuração completa, numa cópia que o chamador pode alterar. Nunca levanta por causa do
        arquivo: ausente, corrompido ou ilegível resulta nos padrões."""
        path = self.path
        try:
            signature = _signature(path, os.stat(path))
        except FileNotFoundError:
            return self.defaults()
        except OSError as exc:
            LOG.warning("Unreadable configuration (%s): %s. Using the defaults.", path, exc)
            return self.defaults()
        with self._cache_lock:
            if self._cached and self._cached[0] == signature:
                return copy.deepcopy(self._cached[1])
        try:
            raw, signature = _read(path)
        except FileNotFoundError:       # apagado entre o stat e a leitura
            return self.defaults()
        except OSError as exc:
            LOG.warning("Unreadable configuration (%s): %s. Using the defaults.", path, exc)
            return self.defaults()
        if raw is None:
            LOG.warning("Corrupted configuration: %s. Using the defaults; the content will be kept in "
                        "%s.corrupt before the next save.", path, path.name)
            data = self.defaults()
        else:
            data = schema.normalize(raw)
        with self._cache_lock:
            self._cached = (signature, data)
        return copy.deepcopy(data)

    def update(self, change: Callable[[dict], dict | None], base: dict | None = None) -> dict:
        """Aplica `change` sobre a configuração ATUAL do disco e grava; devolve o resultado.

        `change` altera o dicionário recebido ou devolve outro; não pode chamar `update`/`save` (a trava
        já está tomada). `base` é o que o chamador tem na memória: substitui os padrões se o arquivo sumiu
        ou se corrompeu, para a mudança não apagar o resto. Levanta `OSError` se não der para gravar com segurança; o arquivo fica como estava.
        """
        path = self.path
        path.parent.mkdir(parents=True, exist_ok=True)
        with _locked(path.with_suffix(".lock")):
            try:
                raw, _signature_read = _read(path)
                if raw is None:
                    _preserve_corrupt(path)
            except FileNotFoundError:
                raw = None
            if raw is not None:
                current = schema.normalize(raw)
            else:
                current = self.defaults() if base is None else schema.normalize(base)
            changed = change(current)
            data = schema.normalize(current if changed is None else changed)
            if data != raw:
                if raw is not None and schema.format_version(raw) < 12:
                    _preserve_pre_1_0(path)
                _write_atomic(path, data)
        return data

    def save(self, data: dict) -> dict:
        """Substitui a configuração inteira. Para mudar parte dela, `update`."""
        return self.update(lambda _current: data)


def migrate_legacy_folder() -> tuple[int, str] | None:
    """Copia a pasta de dados de antes do nome FastPad (`paths.legacy_config_dir`) para a nova, uma vez.

    Só quando a nova não existe e a antiga sim; a antiga nunca é tocada (fica como cópia de segurança). A cópia é
    montada numa pasta temporária ao lado e só então renomeada: um erro no meio não deixa a pasta nova pela metade, e
    dois processos iniciando juntos não se atrapalham (o segundo rename falha e a cópia dele é descartada).
    Roda antes de o log existir: devolve (nível, mensagem) para registrar depois, ou None quando nada foi feito."""
    new, old = paths.config_dir(), paths.legacy_config_dir()
    if new.exists() or not old.is_dir():
        return None
    staging = None
    try:
        new.parent.mkdir(parents=True, exist_ok=True)
        staging = Path(tempfile.mkdtemp(prefix=".fastpad-migration-", dir=new.parent))
        copy = staging / "data"
        shutil.copytree(old, copy, symlinks=True)
        os.rename(copy, new)
    except OSError as exc:
        if new.exists():
            return None          # outro processo copiou primeiro
        return logging.WARNING, f"Could not copy the data folder {old} to {new}: {exc}"
    finally:
        if staging is not None:
            shutil.rmtree(staging, ignore_errors=True)
    return logging.INFO, f"Data folder copied from {old} to {new}; the old folder was kept as a backup"


def _signature(path: Path, stat: os.stat_result) -> tuple:
    return str(path), stat.st_ino, stat.st_mtime_ns, stat.st_size


def _read(path: Path) -> tuple[dict | None, tuple]:
    """(conteúdo, assinatura do que foi lido); conteúdo None = corrompido."""
    with open(path, "rb") as stream:
        signature = _signature(path, os.fstat(stream.fileno()))
        payload = stream.read()
    try:
        raw = json.loads(payload.decode("utf-8"))
    except (ValueError, RecursionError):
        return None, signature
    return (raw if schema.is_valid_structure(raw) else None), signature


def _preserve_corrupt(path: Path) -> None:
    backup = path.with_name(path.name + ".corrupt")
    _replace_file(backup, path.read_bytes())
    LOG.warning("Corrupted configuration copied to %s before being recreated", backup)


def _preserve_pre_1_0(path: Path) -> None:
    backup = path.with_name(path.name + ".pre-1.0")
    if not backup.exists():     # só o primeiro: é o original de antes da 1.0
        _replace_file(backup, path.read_bytes())
        LOG.info("Pre-1.0 configuration copied to %s", backup)


def _write_atomic(path: Path, data: dict) -> None:
    _replace_file(path, (json.dumps(data, indent=2, ensure_ascii=False) + "\n").encode("utf-8"))


def _replace_file(path: Path, payload: bytes) -> None:
    """Grava num temporário exclusivo (criado em 0600), confirma no disco e troca de uma vez."""
    descriptor, tmp = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


@contextmanager
def _locked(lock_path: Path):
    descriptor = os.open(lock_path, os.O_CREAT | os.O_RDWR, 0o600)
    try:
        fcntl.flock(descriptor, fcntl.LOCK_EX)
        yield
    finally:
        os.close(descriptor)        # fechar o descritor solta a trava


STORE = ConfigStore()     # a configuração do usuário; cada processo usa só este, com um cache só
