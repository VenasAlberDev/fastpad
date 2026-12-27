"""Lê o uso do sistema em /proc e /sys. Uso de CPU e velocidades precisam de duas leituras: na primeira vêm vazios."""
from __future__ import annotations

import os
import re
import time
from pathlib import Path

from system.usage import rules
from system.usage.nvidia import NvidiaLibrary

CPU_SENSORS = ("coretemp", "k10temp", "zenpower", "cpu_thermal")
INTEL, AMD, NVIDIA = "0x8086", "0x1002", "0x10de"
VENDORS = {INTEL: "Intel", AMD: "AMD", NVIDIA: "NVIDIA"}


def _text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace").strip()
    except OSError:
        return ""


def _number(path: Path) -> int | None:
    try:
        return int(_text(path))
    except ValueError:
        return None


def _children(folder: Path) -> list[Path]:
    try:
        return sorted(folder.iterdir())
    except OSError:
        return []


def _temperature(sensor: Path) -> float | None:
    value = _number(sensor / "temp1_input")
    return None if value is None else value / 1000


def _is_card(entry: Path) -> bool:
    return re.fullmatch(r"card\d+", entry.name) is not None


def _suspended(device: Path) -> bool:
    return _text(device / "power/runtime_status") == "suspended"


def nvidia_cards(sys_folder: Path) -> dict:
    """{endereço da placa: acordada?}"""
    devices = [entry / "device" for entry in _children(sys_folder / "class/drm") if _is_card(entry)]
    return {device.resolve().name: not _suspended(device) for device in devices if _text(device / "vendor") == NVIDIA}


class UsageReader:
    """`folders` são os lugares cujo espaço em disco se mostra; dois no mesmo disco contam uma vez."""

    def __init__(self, proc="/proc", sys="/sys", nvidia=None, folders=None, clock=time.monotonic):
        self._proc, self._sys = Path(proc), Path(sys)
        self._nvidia = nvidia if nvidia is not None else NvidiaLibrary()
        self._folders = folders if folders is not None else ("/", str(Path.home()))
        self._clock = clock
        self._memory_totals: dict = {}      # placa -> memória, vista com ela acordada
        self._before: dict = {}             # contador -> (instante, valor) da leitura anterior

    def read(self) -> rules.Usage:
        return rules.Usage(
            cpu=self._cpu(), memory=rules.parse_memory(_text(self._proc / "meminfo")), gpus=self._gpus(),
            disks=self._disks(),
            disk_flow=self._flow("disk", rules.parse_disks(_text(self._proc / "diskstats"), self._physical("block"))),
            network=self._flow("net", rules.parse_network(_text(self._proc / "net/dev"), self._physical("class/net"))))

    def rest(self):
        """A medição vai pausar: solta a placa, que senão poderia ficar acordada. A leitura seguinte a abre de novo."""
        self._nvidia.close()

    def close(self):
        self._nvidia.close()

    def _since_last(self, key, value):
        """(valor anterior, segundos desde ele); guarda o de agora."""
        now = self._clock()
        then, previous = self._before.get(key, (now, None))
        self._before[key] = (now, value)
        return previous, now - then

    def _flow(self, key, value):
        previous, seconds = self._since_last(key, value)
        return rules.flow(previous, value, seconds)

    def _physical(self, folder) -> set[str]:
        """Só o que tem aparelho por trás: VPN, contêiner, loop e LVM repetiriam os mesmos bytes."""
        return {entry.name for entry in _children(self._sys / folder) if (entry / "device").exists()}

    def _cpu(self):
        times = rules.parse_cpu_times(_text(self._proc / "stat"))
        previous, _seconds = self._since_last("cpu", times)
        sensors = {_text(entry / "name"): entry for entry in _children(self._sys / "class/hwmon")}
        temperature = next((_temperature(sensors[name]) for name in CPU_SENSORS if name in sensors), None)
        cpu = rules.Cpu(rules.cpu_percent(previous, times), temperature, self._frequency())
        return None if times is None and temperature is None else cpu

    def _frequency(self):
        """Média dos núcleos, em Hz."""
        cores = [entry for entry in _children(self._sys / "devices/system/cpu") if re.fullmatch(r"cpu\d+", entry.name)]
        found = [value for value in (_number(core / "cpufreq/scaling_cur_freq") for core in cores) if value is not None]
        return sum(found) / len(found) * 1000 if found else None

    def _disks(self):
        found, seen, mounts = [], set(), _text(self._proc / "mounts")
        for folder in self._folders:
            try:
                device = rules.mount_source(mounts, folder) or os.stat(folder).st_dev
                space = os.statvfs(folder)
            except OSError:
                continue
            if device in seen or not space.f_blocks:
                continue
            seen.add(device)
            used = (space.f_blocks - space.f_bfree) * space.f_frsize
            # O total é o que o usuário pode ocupar, como no `df`: sem o que é reservado ao root.
            found.append(rules.Disk(folder, used, used + space.f_bavail * space.f_frsize))
        return tuple(found)

    def _gpus(self):
        cards = [entry for entry in _children(self._sys / "class/drm") if _is_card(entry)]
        gpus = [self._gpu(card, _text(card / "device/vendor")) for card in cards]
        for card, gpu in zip(cards, gpus):
            if gpu is not None and gpu.memory_total:
                self._memory_totals[card.name] = gpu.memory_total
        return tuple(gpu for gpu in gpus if gpu is not None and gpu.has_data)

    def _gpu(self, card, vendor):
        if vendor not in VENDORS:
            return None
        device, name = card / "device", VENDORS[vendor]
        if _suspended(device):
            self._before.pop(card.name, None)
            return rules.Gpu(name, memory_total=self._memory_totals.get(card.name), asleep=True, dedicated=vendor == NVIDIA)
        if vendor == NVIDIA:
            return rules.Gpu(**{"name": name, "dedicated": True, **self._nvidia.read(device.resolve().name)})
        if vendor == AMD:
            temperature = next(map(_temperature, _children(device / "hwmon")), None)
            return rules.Gpu(name, _number(device / "gpu_busy_percent"), temperature=temperature,
                             memory_used=_number(device / "mem_info_vram_used"),
                             memory_total=_number(device / "mem_info_vram_total"))
        idle = _number(card / "gt/gt0/rc6_residency_ms")
        previous, seconds = self._since_last(card.name, idle)
        percent = rules.busy_from_idle(previous, idle, seconds)
        # Na primeira leitura a placa já aparece, ainda sem número, para a tela não mudar de forma em seguida.
        return None if idle is None else rules.Gpu(name, percent, approximate=True)
