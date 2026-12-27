"""Perfis do autorandr, para quem o tem instalado, só pelos comandos dele: nunca mexe na pasta dele por conta própria.

Os perfis são a memória das telas: FastPad grava o que a pessoa mantém num perfil dele (`OWN`), e só nele; o que ela mesma fez
nunca é escrito nem apagado. Com vários para os mesmos monitores vale o gravado ou aplicado por último, como no autorandr.
Os comandos levam `--ignore-lid`: com a tampa fechada, o perfil da TV continua reconhecido. E deixam de fora o número do CRTC,
o circuito da placa que alimenta cada tela: o driver recusa a troca se o gravado estiver com outra tela, e sem ele o xrandr
escolhe um livre.
"""
from __future__ import annotations

import logging
import os
import re
import shutil
import signal
import subprocess
import tempfile
import threading
import time
from dataclasses import dataclass

LOG = logging.getLogger("fastpad.displays")

PROGRAM = "autorandr"
ALWAYS = "--ignore-lid", "--skip-options=crtc"
TIMEOUT_S = 20
STOP_S = 3
OWN = "fastpad-"                             # começo do nome dos perfis que o FastPad cria
# Nomes que o autorandr reserva para configurações prontas.
RESERVED = ("off", "common", "clone-largest", "horizontal", "vertical", "horizontal-reverse", "vertical-reverse")
_LINE = re.compile(r"^(?P<name>.+?)(?P<detected> \(detected\)(?: \(\d+\w\w match\))?)?(?P<current> \(current\))?"
                   r"(?: \(blocked\))?$")


@dataclass(frozen=True)
class Profile:
    name: str
    detected: bool                           # feito para os monitores conectados agora
    current: bool                            # é o que está nas telas


class AutorandrError(Exception):
    """O comando falhou; a mensagem é a dele."""


def available() -> bool:
    return shutil.which(PROGRAM) is not None


def environment() -> dict:
    return dict(os.environ, PYTHONWARNINGS="ignore", LC_ALL="C.UTF-8")     # avisos do Python 3.12 no código dele


def _run(*options) -> str:
    try:
        result = subprocess.run([PROGRAM, *options, *ALWAYS], stdin=subprocess.DEVNULL, capture_output=True, text=True,
                                timeout=TIMEOUT_S, env=environment())
    except (OSError, subprocess.SubprocessError) as exc:
        raise AutorandrError(str(exc)) from exc
    if result.returncode:
        raise AutorandrError((result.stderr or result.stdout).strip() or f"exit code {result.returncode}")
    return result.stdout


def parse(listing: str) -> tuple[Profile, ...]:
    found = (_LINE.match(line) for line in listing.splitlines() if line.strip())
    return tuple(Profile(match["name"], bool(match["detected"]), bool(match["current"])) for match in found if match)


def profiles() -> tuple[Profile, ...]:
    """O gravado ou aplicado por último vem primeiro: é a ordem do autorandr."""
    return parse(_run())


def load(name: str) -> None:
    """Aplica o perfil e volta quando ele estiver nas telas; os scripts dele seguem sozinhos. O que não
    entrou a tempo é encerrado, com os scripts, e não troca as telas depois de quem o pediu já ter desistido."""
    # Um arquivo, e não um cano: os scripts o herdam e continuam escrevendo depois que esta função volta.
    with tempfile.TemporaryFile() as errors:
        try:
            process = subprocess.Popen([PROGRAM, f"--load={name}", "--force", *ALWAYS], env=environment(),
                                       start_new_session=True, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=errors)
        except OSError as exc:
            raise AutorandrError(str(exc)) from exc
        reaper = threading.Thread(target=process.wait, name="autorandr-load", daemon=True)
        reaper.start()                       # recolhe o processo
        try:
            _wait_until_current(name, process, errors)
        except BaseException:                # também o pedido de encerrar que chega ao `guard` no meio da espera
            _stop(process, reaper)
            raise


def _stop(process, reaper) -> None:
    for number in (signal.SIGTERM, signal.SIGKILL):
        if process.returncode is not None:
            return
        try:
            os.killpg(process.pid, number)
        except ProcessLookupError:
            return
        reaper.join(STOP_S)


def _wait_until_current(name: str, process, errors) -> None:
    limit = time.monotonic() + TIMEOUT_S
    while time.monotonic() < limit:
        ended = process.returncode
        if any(each.name == name and each.current for each in profiles()):
            return
        if ended is not None:
            errors.seek(0)
            raise AutorandrError(errors.read().decode(errors="replace").strip() or f"exit code {ended}")
        time.sleep(0.3)
    raise AutorandrError("the screens did not change")


def valid_name(name: str) -> bool:
    """Serve de nome de pasta e não é reservado."""
    return bool(name) and name == name.strip() and "/" not in name and name[0] not in ".-" and name.isprintable() \
        and len(name.encode()) <= 100 and name not in RESERVED and " (" not in name


def free_name(wanted: str, taken) -> str:
    """Um nome válido e livre: "LG TV" -> "lg-tv", "lg-tv-2"."""
    base = _slug(wanted) or "fastpad"
    name, number = base, 1
    while name in taken or not valid_name(name):
        number += 1
        name = f"{base}-{number}"
    return name


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.casefold()).strip("-")[:60]


def remembered(found) -> Profile | None:
    """O que vale para os monitores de agora: o último gravado ou aplicado com eles."""
    return next((each for each in found if each.detected), None)


def own_name(wanted: str, found) -> str:
    """O nome do perfil do FastPad: o que já existe para estes monitores, ou um livre (outra TV pode ter o mesmo nome)."""
    base = OWN + (_slug(wanted) or "monitor")            # um nome sem letras latinas não deixa nada
    same = re.compile(re.escape(base) + r"(-\d+)?")
    return next((each.name for each in found if each.detected and same.fullmatch(each.name)), None) \
        or free_name(base, [each.name for each in found])


def keep(wanted: str) -> tuple[str, bool]:
    """Guarda o que está nas telas, para quando estes monitores voltarem. (perfil que vale para eles, se foi gravado).
    Se o que já vale é um da pessoa, igual ao que está nas telas, não há o que gravar."""
    found = profiles()
    last = remembered(found)
    if last is not None and last.current and not is_own(last.name):
        LOG.info("The autorandr profile %s already has these screens; nothing saved", last.name)
        return last.name, False
    name = own_name(wanted, found)
    save(name)
    return name, True


def save(name: str) -> None:
    """Grava o que está nas telas no perfil do FastPad, novo ou não. Os scripts que houver na pasta ficam como estão."""
    if not is_own(name) or not valid_name(name):
        raise AutorandrError(f"invalid name: {name}")
    _run(f"--save={name}", "--force")
    LOG.info("Autorandr profile saved: %s", name)


def is_own(name: str) -> bool:
    """É um perfil que o FastPad criou?"""
    return name.startswith(OWN)


def forget_own() -> None:
    """Apaga os perfis que o FastPad criou, e só eles. O que tem um script da pessoa na pasta, o autorandr não apaga."""
    for each in profiles():
        if is_own(each.name):
            try:
                _run(f"--remove={each.name}")
                LOG.info("Autorandr profile removed: %s", each.name)
            except AutorandrError as exc:
                LOG.warning("Autorandr could not remove the profile %s: %s", each.name, exc)


def lit(name: str) -> set[str]:
    """As portas das telas que o perfil deixaria acesas, pelo ensaio do autorandr, que não muda nada. Vazio se não se sabe."""
    try:
        listing = _run(f"--load={name}", "--dry-run", "--force")
    except AutorandrError as exc:
        LOG.warning("Autorandr did not say what is in the profile %s: %s", name, exc)
        return set()
    found = set()
    for line in listing.splitlines():
        if line.startswith("xrandr "):
            for output in line.split(" --output ")[1:]:
                words = output.split()
                if "--off" not in words:
                    found.add(words[0])
    return found
