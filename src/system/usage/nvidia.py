"""Uso de uma placa NVIDIA, pela biblioteca do driver (NVML). Sem ela, ou com erro, nada é lido.

A `nvmlDeviceGetMemoryInfo` antiga soma a memória que o driver reserva; a `_v2` separa, e é o número do `nvidia-smi`.
"""
from __future__ import annotations

import ctypes
import logging
import time

LOG = logging.getLogger("fastpad")
LIBRARY = "libnvidia-ml.so.1"
TEMPERATURE_GPU = 0
SAMPLE_SECONDS = 10.0       # com pouco uso, o driver só anota o uso por processo a cada vários segundos
NO_SAMPLES = 6              # NVML_ERROR_NOT_FOUND: nenhum processo usou a placa nesse tempo
MORE_ROOM = 7               # NVML_ERROR_INSUFFICIENT_SIZE


class _Utilization(ctypes.Structure):
    _fields_ = [("gpu", ctypes.c_uint), ("memory", ctypes.c_uint)]


class _Memory(ctypes.Structure):
    _fields_ = [("version", ctypes.c_uint)] + [
        (name, ctypes.c_ulonglong) for name in ("total", "reserved", "free", "used")]


class _ProcessUse(ctypes.Structure):
    _fields_ = [("pid", ctypes.c_uint), ("time", ctypes.c_ulonglong)] + [
        (name, ctypes.c_uint) for name in ("gpu", "memory", "encoder", "decoder")]


class NvidiaLibrary:
    """Abre a biblioteca na primeira leitura e a fecha em `close`. Usada por uma thread só."""

    def __init__(self, library=LIBRARY):
        self._name = library
        self._library = None
        self._failed = False

    def _open(self):
        if self._library is None and not self._failed:
            try:
                library = ctypes.CDLL(self._name)
                if library.nvmlInit_v2() == 0:
                    self._library = library
            except (OSError, AttributeError) as exc:
                LOG.info("NVIDIA usage unavailable: %s", exc)
            self._failed = self._library is None
        return self._library

    def read(self, pci_address: str) -> dict:
        """Os campos de `rules.Gpu` que a placa informou; vazio sem biblioteca ou sem placa."""
        library = self._open()
        if library is None:
            return {}
        card = ctypes.c_void_p()
        if library.nvmlDeviceGetHandleByPciBusId_v2(pci_address.encode(), ctypes.byref(card)) != 0:
            return {}
        found = {}
        name = ctypes.create_string_buffer(96)
        if library.nvmlDeviceGetName(card, name, ctypes.c_uint(len(name))) == 0:
            found["name"] = name.value.decode(errors="replace")
        use = _Utilization()
        if library.nvmlDeviceGetUtilizationRates(card, ctypes.byref(use)) == 0:
            found["percent"] = float(use.gpu)
        temperature = ctypes.c_uint()
        if library.nvmlDeviceGetTemperature(card, TEMPERATURE_GPU, ctypes.byref(temperature)) == 0:
            found["temperature"] = float(temperature.value)
        memory = _Memory(version=ctypes.sizeof(_Memory) | (2 << 24))
        read_memory = getattr(library, "nvmlDeviceGetMemoryInfo_v2", None)      # driver antigo não tem
        if read_memory is not None and read_memory(card, ctypes.byref(memory)) == 0:
            found.update(memory_used=memory.used, memory_total=memory.total)
        return found

    def processes(self, pci_address: str) -> dict | None:
        """{pid: % da placa} de quem a usou há pouco. None: não se sabe (sem biblioteca, ou a placa não informa)."""
        library = self._open()
        ask = getattr(library, "nvmlDeviceGetProcessUtilization", None)
        card = ctypes.c_void_p()
        if ask is None or library.nvmlDeviceGetHandleByPciBusId_v2(pci_address.encode(), ctypes.byref(card)) != 0:
            return None
        since = ctypes.c_ulonglong(int((time.time() - SAMPLE_SECONDS) * 1_000_000))
        count = ctypes.c_uint(0)
        result = ask(card, None, ctypes.byref(count), since)
        if result == NO_SAMPLES or result in (0, MORE_ROOM) and not count.value:
            return {}
        if result != MORE_ROOM:
            return None
        samples = (_ProcessUse * count.value)()
        result = ask(card, samples, ctypes.byref(count), since)
        if result != 0:
            return {} if result == NO_SAMPLES else None
        # Com várias do mesmo processo, vale a mais recente. O driver às vezes devolve também as de antes de `since`.
        recent = sorted((sample for sample in samples[:count.value] if sample.time >= since.value), key=lambda sample: sample.time)
        return {sample.pid: float(sample.gpu) for sample in recent}

    def close(self):
        if self._library is not None:
            self._library.nvmlShutdown()
            self._library = None
