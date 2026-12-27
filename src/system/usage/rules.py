"""Uso do sistema, regras puras: o que se mostra e as contas entre duas leituras. Dado ausente é `None`, nunca zero."""
from __future__ import annotations

from dataclasses import dataclass

SECTOR_BYTES = 512          # a unidade de /proc/diskstats, qualquer que seja o setor do disco


@dataclass(frozen=True)
class Cpu:
    percent: float | None = None
    temperature: float | None = None
    frequency: float | None = None      # Hz


@dataclass(frozen=True)
class Memory:
    used: int
    total: int
    swap_used: int = 0
    swap_total: int = 0


@dataclass(frozen=True)
class Gpu:
    name: str
    percent: float | None = None
    approximate: bool = False           # estimado pelo tempo ocioso
    memory_used: int | None = None
    memory_total: int | None = None
    temperature: float | None = None
    asleep: bool = False                # suspensa: não foi consultada, para não acordar
    dedicated: bool = False             # sabe-se que é uma placa à parte, mesmo suspensa

    @property
    def has_data(self) -> bool:
        return self.asleep or self.approximate or any(
            value is not None for value in (self.percent, self.memory_used, self.temperature))


@dataclass(frozen=True)
class Disk:
    path: str
    used: int
    total: int


@dataclass(frozen=True)
class Flow:
    """Bytes por segundo num sentido e no outro: leitura e gravação, ou descida e subida."""
    incoming: float
    outgoing: float


@dataclass(frozen=True)
class Usage:
    cpu: Cpu | None = None
    memory: Memory | None = None
    gpus: tuple[Gpu, ...] = ()
    disks: tuple[Disk, ...] = ()
    disk_flow: Flow | None = None
    network: Flow | None = None


def main_gpu(gpus) -> Gpu | None:
    """A que se mostra quando só cabe uma: a dedicada (a integrada da Intel só tem uso estimado, e a NVIDIA é sempre à parte), a de mais memória."""
    return max(gpus, key=lambda gpu: (not gpu.approximate, gpu.dedicated, gpu.memory_total or 0), default=None)


def percent_of(part, whole) -> float | None:
    if part is None or not whole or whole < 0:
        return None
    return max(0.0, min(100.0, 100.0 * part / whole))


def parse_cpu_times(stat_text: str) -> tuple[int, int] | None:
    """(ocupado, total) da linha `cpu` de /proc/stat. O tempo de convidado já está em `user`: não conta de novo."""
    for line in stat_text.splitlines():
        fields = line.split()
        if fields and fields[0] == "cpu":
            try:
                times = [int(value) for value in fields[1:9]]
            except ValueError:
                return None
            if len(times) < 4:
                return None
            idle = sum(times[3:5])              # idle e iowait
            return sum(times) - idle, sum(times)
    return None


def cpu_percent(before, after) -> float | None:
    if before is None or after is None:
        return None
    return percent_of(after[0] - before[0], after[1] - before[1])


def parse_memory(meminfo_text: str) -> Memory | None:
    """Em uso é o que não está disponível: o cache, que o sistema devolve quando precisa, não conta."""
    values = {}
    for line in meminfo_text.splitlines():
        name, _colon, rest = line.partition(":")
        number = rest.split()[:1]
        if number and number[0].isdigit():
            values[name] = int(number[0]) * 1024
    if not values.get("MemTotal") or "MemAvailable" not in values:
        return None
    swap_total = values.get("SwapTotal", 0)
    return Memory(used=values["MemTotal"] - values["MemAvailable"], total=values["MemTotal"],
                  swap_used=swap_total - values.get("SwapFree", swap_total), swap_total=swap_total)


def parse_network(net_dev_text: str, interfaces) -> tuple[int, int] | None:
    """Bytes (recebidos, enviados) somados das `interfaces`."""
    found = []
    for line in net_dev_text.splitlines():
        name, colon, rest = line.partition(":")
        fields = rest.split()
        if colon and name.strip() in interfaces and len(fields) >= 9:
            found.append((int(fields[0]), int(fields[8])))
    return _sum_pairs(found)


def parse_disks(diskstats_text: str, disks) -> tuple[int, int] | None:
    """Bytes (lidos, gravados) somados dos `disks` inteiros, sem as partições."""
    found = []
    for line in diskstats_text.splitlines():
        fields = line.split()
        if len(fields) >= 10 and fields[2] in disks:
            found.append((int(fields[5]) * SECTOR_BYTES, int(fields[9]) * SECTOR_BYTES))
    return _sum_pairs(found)


def mount_source(mounts_text: str, folder: str) -> str:
    """O disco montado em `folder` (/proc/mounts): subvolumes do mesmo disco têm a mesma origem.

    A origem de uma pasta cifrada (ecryptfs) é outra pasta: segue até o disco dela, entre as montagens anteriores.
    """
    best, source, position = "", "", 0
    lines = mounts_text.splitlines()
    for index, line in enumerate(lines):
        fields = [field.replace("\\040", " ") for field in line.split()]
        if len(fields) < 2:
            continue
        point = fields[1]
        inside = folder == point or folder.startswith(point.rstrip("/") + "/")
        if inside and len(point) >= len(best):          # a última montagem no mesmo lugar é a que vale
            best, source, position = point, fields[0], index
    if source.startswith("/") and not source.startswith("/dev/"):
        return mount_source("\n".join(lines[:position]), source) or source
    return source


def _sum_pairs(pairs):
    return (sum(pair[0] for pair in pairs), sum(pair[1] for pair in pairs)) if pairs else None


def flow(before, after, seconds) -> Flow | None:
    """Um contador que voltou atrás (interface religada) vale zero, e não um número negativo."""
    if before is None or after is None or seconds <= 0:
        return None
    return Flow(max(0, after[0] - before[0]) / seconds, max(0, after[1] - before[1]) / seconds)


def busy_from_idle(before_ms, after_ms, seconds) -> float | None:
    """Uso estimado pelo tempo que a placa passou ociosa entre as duas leituras."""
    if before_ms is None or after_ms is None or seconds <= 0 or after_ms < before_ms:
        return None
    return max(0.0, min(100.0, 100.0 - (after_ms - before_ms) / (seconds * 10.0)))


def split_unit(size: float) -> tuple[float, str]:
    """O tamanho na maior unidade em que passa de 1: (1.5, "GiB")."""
    units = ("B", "KiB", "MiB", "GiB", "TiB")
    index = 0
    while size >= 1024 and index < len(units) - 1:
        size /= 1024
        index += 1
    return size, units[index]
