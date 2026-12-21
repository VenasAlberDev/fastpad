"""Catálogo persistente de controles conhecidos (0.10.16).

Arquivo: ``~/.config/fastpad/known_devices.json`` (modo 0600).

    {"version": 1,
     "devices": {"serial:5fc368d817e4": {"name": "8BitDo ...", "detail": "5fc368d817e4",
                                           "first_seen": "2026-12-16T09:00:00Z",
                                           "last_seen":  "2026-12-16T09:05:00Z"}}}

Regras:
- Um controle vira "conhecido" quando é detectado (monitor em segundo plano ou
  configurador), independentemente de estar marcado para abrir o Launcher.
- O registro nunca é apagado automaticamente. Desconectar não remove nada: o
  estado Conectado/Desconectado é calculado em tempo de execução, não persistido.
- Reconexões do mesmo identificador atualizam ``last_seen``/nome sem duplicar.
- Vários processos (monitor + configurador) gravam este arquivo: cada gravação
  usa trava (flock) + releitura + escrita atômica (tmp + rename), então um não
  sobrescreve o outro.
- Um arquivo corrompido nunca é sobrescrito sem antes ser copiado para
  ``known_devices.json.corrupt``.

Regras e limites do identificador: `identity.py`.
"""
from __future__ import annotations

import calendar
import fcntl
import json
import logging
import os
import time
from contextlib import contextmanager
from pathlib import Path

from paths import known_devices_file

LOG = logging.getLogger("fastpad.catalog")
CATALOG_VERSION = 1
# last_seen só é regravado se mudou há mais que isto (evita gravar a cada varredura).
LAST_SEEN_REFRESH_SECONDS = 300


def catalog_path() -> Path:
    return known_devices_file()


def fingerprint_detail(fingerprint: str) -> str:
    """Parte legível do identificador, sem o prefixo do tipo (serial:/path:/device:/bluetooth:)."""
    fingerprint = str(fingerprint or "")
    if fingerprint.startswith(("path:", "serial:", "device:", "bluetooth:")):
        return fingerprint.split(":", 1)[1]
    return fingerprint


def _utc_iso(now: float) -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now))


def _parse_iso(value) -> float:
    try:
        return float(calendar.timegm(time.strptime(str(value), "%Y-%m-%dT%H:%M:%SZ")))
    except (ValueError, OverflowError):
        return 0.0


def _normalize(raw) -> dict:
    """Aceita qualquer JSON lido e devolve {id: registro} válido."""
    devices = raw.get("devices") if isinstance(raw, dict) else None
    result = {}
    if not isinstance(devices, dict):
        return result
    for identifier, item in devices.items():
        identifier = str(identifier).strip()
        if not identifier or not isinstance(item, dict):
            continue
        result[identifier] = {
            "name": str(item.get("name") or "Controle").strip() or "Controle",
            "detail": str(item.get("detail") or fingerprint_detail(identifier)),
            "first_seen": str(item.get("first_seen") or ""),
            "last_seen": str(item.get("last_seen") or ""),
        }
    return result


class CatalogUnreadable(OSError):
    """O catálogo existe mas não pôde ser lido (EACCES, EIO...): não pode ser regravado."""


def _read_raw(path: Path):
    """Retorna (dados_normalizados, corrompido).

    JSON inválido ou sem `devices` como objeto conta como corrompido (é copiado para `.corrupt` antes de
    ser recriado). Falha de leitura levanta `CatalogUnreadable`: regravar perderia os controles.
    """
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return {}, False
    except OSError as exc:
        LOG.warning("Unreadable controller catalog (%s): %s", path, exc)
        raise CatalogUnreadable(str(exc)) from exc
    try:
        raw = json.loads(text)
    except (ValueError, TypeError):
        return {}, True
    if not (isinstance(raw, dict) and isinstance(raw.get("devices"), dict)):
        return {}, True
    return _normalize(raw), False


def load_known_devices() -> dict:
    """Lê o catálogo; erro/ausência resulta em {} (nunca levanta)."""
    try:
        data, corrupt = _read_raw(catalog_path())
    except CatalogUnreadable:
        return {}
    if corrupt:
        LOG.warning("Corrupted controller catalog: %s (will be kept in .corrupt on save)", catalog_path())
    return data


@contextmanager
def _locked(path: Path):
    path.parent.mkdir(parents=True, exist_ok=True)
    lock_path = path.with_suffix(".lock")
    descriptor = os.open(lock_path, os.O_CREAT | os.O_RDWR, 0o600)
    try:
        fcntl.flock(descriptor, fcntl.LOCK_EX)
        yield
    finally:
        try:
            fcntl.flock(descriptor, fcntl.LOCK_UN)
        finally:
            os.close(descriptor)


def _write_atomic(path: Path, devices: dict):
    payload = {"version": CATALOG_VERSION, "devices": devices}
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(payload, indent=2, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8")
    os.chmod(tmp, 0o600)
    tmp.replace(path)


def record_devices(devices, now: float | None = None) -> bool:
    """Registra/atualiza controles detectados. Retorna True se gravou no disco.

    ``devices``: iterável de dicts com ``id`` e, opcionalmente, ``name``/``detail``.
    Nunca levanta por erro de E/S: o catálogo é um auxílio, não pode derrubar o app.
    """
    entries = []
    for item in devices or ():
        if isinstance(item, dict) and str(item.get("id", "")).strip():
            entries.append(item)
    if not entries:
        return False
    now = time.time() if now is None else now
    path = catalog_path()
    try:
        with _locked(path):
            current, corrupt = _read_raw(path)
            if corrupt:
                backup = path.with_name(path.name + ".corrupt")
                try:
                    backup.write_bytes(path.read_bytes())
                    LOG.warning("Corrupted catalog copied to %s before being recreated", backup)
                except OSError:
                    LOG.exception("Could not keep the corrupted catalog; save aborted")
                    return False
            changed = False
            stamp = _utc_iso(now)
            for item in entries:
                identifier = str(item["id"]).strip()
                name = str(item.get("name") or "").strip()
                detail = str(item.get("detail") or fingerprint_detail(identifier))
                record = current.get(identifier)
                if record is None:
                    current[identifier] = {
                        "name": name or "Controle", "detail": detail,
                        "first_seen": stamp, "last_seen": stamp,
                    }
                    changed = True
                    LOG.info("New controller in the catalog: %s (%s)", name or "controller", identifier)
                    continue
                if name and record["name"] != name:
                    record["name"] = name
                    changed = True
                if detail and record["detail"] != detail:
                    record["detail"] = detail
                    changed = True
                if not record["first_seen"]:
                    record["first_seen"] = stamp
                    changed = True
                if now - _parse_iso(record["last_seen"]) >= LAST_SEEN_REFRESH_SECONDS:
                    record["last_seen"] = stamp
                    changed = True
            if changed:
                _write_atomic(path, current)
            return changed
    except OSError:
        LOG.exception("Could not save the controller catalog %s", path)
        return False


def rename_device(old, new) -> bool:
    """Leva o registro `old` para a identidade `new` (1.0.0: mudança da regra de identidade). True se gravou.

    Se `new` já existe, os dois viram um: fica o nome de `new`, a primeira vez mais antiga e a última mais recente.
    Nunca levanta por erro de E/S; um catálogo corrompido não é tocado.
    """
    old, new = str(old or "").strip(), str(new or "").strip()
    if not old or not new or old == new:
        return False
    path = catalog_path()
    try:
        with _locked(path):
            current, corrupt = _read_raw(path)
            if corrupt or old not in current:
                return False
            record = current.pop(old)
            target = current.get(new)
            if target is None:
                current[new] = {**record, "detail": fingerprint_detail(new)}
            else:
                stamps = [stamp for stamp in (record["first_seen"], target["first_seen"]) if stamp]
                target["first_seen"] = min(stamps, key=_parse_iso) if stamps else ""
                target["last_seen"] = max((record["last_seen"], target["last_seen"]), key=_parse_iso)
            _write_atomic(path, current)
            LOG.info("Controller identity changed in the catalog: %s -> %s", old, new)
            return True
    except OSError:
        LOG.exception("Could not migrate the controller in the catalog %s", path)
        return False


def forget_device(identifier) -> bool:
    """Remove um controle do catálogo. True se ele existia e foi apagado.

    Nunca levanta por erro de E/S. Um catálogo corrompido não é tocado (o arquivo é preservado).
    """
    identifier = str(identifier or "").strip()
    if not identifier:
        return False
    path = catalog_path()
    try:
        with _locked(path):
            current, corrupt = _read_raw(path)
            if corrupt or identifier not in current:
                return False
            del current[identifier]
            _write_atomic(path, current)
            LOG.info("Controller removed from the catalog: %s", identifier)
            return True
    except OSError:
        LOG.exception("Could not remove the controller from the catalog %s", path)
        return False
