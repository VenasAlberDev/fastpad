"""Volume da saída de som em uso, pelo `pactl` (PulseAudio ou PipeWire)."""
from __future__ import annotations

import logging
import os
import re
import subprocess
from dataclasses import dataclass

LOG = logging.getLogger("fastpad")

SINK = "@DEFAULT_SINK@"
HIGHEST = 150               # %: acima de 100, o sistema amplifica; é também o limite do Cinnamon
TIMEOUT_S = 3.0


@dataclass(frozen=True)
class Level:
    percent: int
    muted: bool


def _pactl(*arguments) -> str | None:
    try:
        result = subprocess.run(["pactl", *arguments], capture_output=True, text=True, timeout=TIMEOUT_S,
                                stdin=subprocess.DEVNULL, env=dict(os.environ, LC_ALL="C"))
    except (OSError, subprocess.SubprocessError) as exc:
        LOG.debug("No sound control: %s", exc)
        return None
    if result.returncode:
        LOG.debug("pactl %s failed: %s", arguments[0], result.stderr.strip())
        return None
    return result.stdout


def read() -> Level | None:
    """O volume do canal mais alto, ou None se não há saída de som ou `pactl`."""
    volume = _pactl("get-sink-volume", SINK)
    channels = [int(each) for each in re.findall(r"(\d+)%", volume or "")]
    if not channels:
        return None
    return Level(max(channels), (_pactl("get-sink-mute", SINK) or "").strip().endswith("yes"))


@dataclass(frozen=True)
class Change:
    """Um pedido: `percent` None muda só o mudo, sem mexer no volume de cada canal."""
    percent: int | None
    muted: bool


def merge(waiting: Change, new: Change) -> Change:
    return new if new.percent is not None else Change(waiting.percent, new.muted)


def send(change: Change) -> bool:
    """Um pedido só para o volume e o mudo: separados, um desfaria o outro."""
    done = change.percent is None or _pactl("set-sink-volume", SINK, f"{max(0, min(HIGHEST, int(change.percent)))}%") is not None
    return set_muted(change.muted) and done


def write(percent: int) -> bool:
    """Muda o volume e, se estava sem som, o liga."""
    return send(Change(percent, False))


def set_muted(muted: bool) -> bool:
    return _pactl("set-sink-mute", SINK, "1" if muted else "0") is not None
