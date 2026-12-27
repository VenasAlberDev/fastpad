"""Leitura do uso do sistema em árvores falsas de /proc e /sys, e a medição periódica."""
from __future__ import annotations

import sys
import time
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from gui_support import wait_for  # noqa: E402
from system.usage import rules  # noqa: E402
from system.usage.nvidia import MORE_ROOM, NO_SAMPLES, NvidiaLibrary  # noqa: E402
from system.usage.reader import UsageReader  # noqa: E402
from system.usage.sampler import UsageSampler  # noqa: E402


class FakeNvidia:
    def __init__(self):
        self.asked, self.closed = [], False

    def read(self, address):
        self.asked.append(address)
        return {"name": "GeForce", "percent": 40.0, "memory_used": 1, "memory_total": 4, "temperature": 60.0}

    def close(self):
        self.closed = True


class Machine:
    """Uma máquina falsa: `write` põe um arquivo, `read` lê depois de o relógio andar 1 s."""

    def __init__(self, root):
        self.root, self.now, self.nvidia = root, 0.0, FakeNvidia()
        (root / "sys").mkdir(parents=True)
        self.reader = UsageReader(root / "proc", root / "sys", self.nvidia, (str(root), str(root / "sys")),
                                  lambda: self.now)

    def write(self, path, text):
        path = self.root / path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f"{text}\n", encoding="utf-8")

    def card(self, number, vendor, address="0000:01:00.0", **files):
        device = self.root / "sys/devices" / address
        device.mkdir(parents=True)
        card = self.root / f"sys/class/drm/card{number}"
        card.mkdir(parents=True)
        (card / "device").symlink_to(device)
        self.write(f"sys/class/drm/card{number}/device/vendor", vendor)
        for name, text in files.items():
            self.write(f"sys/class/drm/card{number}/device/{name}", text)

    def read(self):
        self.now += 1
        return self.reader.read()


def test_maquina_sem_nada_vem_vazia_e_nao_zerada(tmp_path):
    usage = Machine(tmp_path).read()
    assert (usage.cpu, usage.memory, usage.gpus, usage.disk_flow, usage.network) == (None, None, (), None, None)
    assert len(usage.disks) == 1                    # as duas pastas estão no mesmo sistema de arquivos
    assert 0 < usage.disks[0].used <= usage.disks[0].total


def test_subvolumes_do_mesmo_disco_contam_uma_vez(tmp_path):
    machine = Machine(tmp_path)
    machine.write("proc/mounts", f"/dev/a {tmp_path} btrfs rw 0 0\n/dev/a {tmp_path}/sys btrfs rw 0 0")
    assert [disk.path for disk in machine.read().disks] == [str(tmp_path)]
    machine.write("proc/mounts", f"/dev/a {tmp_path} btrfs rw 0 0\n/dev/b {tmp_path}/sys btrfs rw 0 0")
    assert len(machine.read().disks) == 2


def test_cpu_e_temperatura(tmp_path):
    machine = Machine(tmp_path)
    machine.write("sys/class/hwmon/hwmon0/name", "nvme")
    machine.write("sys/class/hwmon/hwmon0/temp1_input", "30000")
    machine.write("sys/class/hwmon/hwmon1/name", "coretemp")
    machine.write("sys/class/hwmon/hwmon1/temp1_input", "49500")
    machine.write("proc/stat", "cpu 0 0 0 100 0 0 0 0")
    assert machine.read().cpu == rules.Cpu(None, 49.5)
    machine.write("proc/stat", "cpu 30 0 0 170 0 0 0 0")
    assert machine.read().cpu == rules.Cpu(30, 49.5)


def test_rede_e_disco_contam_so_aparelhos_de_verdade(tmp_path):
    machine = Machine(tmp_path)
    for path in ("sys/class/net/eth0/device/x", "sys/class/net/tun0/type", "sys/block/sda/device/x", "sys/block/dm-0/size"):
        machine.write(path, "1")
    for received, sectors in ((1000, 10), (3000, 14)):
        machine.write("proc/net/dev", f"eth0: {received} 0 0 0 0 0 0 0 0 0\ntun0: {received} 0 0 0 0 0 0 0 0 0")
        machine.write("proc/diskstats", f"8 0 sda 0 0 {sectors} 0 0 0 0 0\n253 0 dm-0 0 0 {sectors} 0 0 0 0 0")
        usage = machine.read()
    assert usage.network == rules.Flow(2000, 0) and usage.disk_flow == rules.Flow(2048, 0)


def test_placa_nvidia_e_achada_pelo_endereco(tmp_path):
    machine = Machine(tmp_path)
    machine.card(2, "0x10de")
    machine.write("sys/class/drm/card2-HDMI-A-1/status", "connected")       # saída de vídeo, e não placa
    assert machine.read().gpus == (rules.Gpu("GeForce", 40.0, False, 1, 4, 60.0, dedicated=True),)
    assert machine.nvidia.asked == ["0000:01:00.0"]


def test_placa_suspensa_nao_e_consultada(tmp_path):
    machine = Machine(tmp_path)
    machine.card(1, "0x10de", **{"power/runtime_status": "suspended"})
    assert machine.read().gpus == (rules.Gpu("NVIDIA", asleep=True, dedicated=True),)
    assert machine.nvidia.asked == []


def test_placa_amd(tmp_path):
    machine = Machine(tmp_path)
    machine.card(0, "0x1002", gpu_busy_percent="73", mem_info_vram_used="5", mem_info_vram_total="8",
                 **{"hwmon/hwmon3/temp1_input": "61000"})
    assert machine.read().gpus == (rules.Gpu("AMD", 73, False, 5, 8, 61.0),)


def test_a_dedicada_suspensa_continua_a_ser_a_que_se_mostra(tmp_path):
    machine = Machine(tmp_path)
    machine.card(0, "0x1002", gpu_busy_percent="5", mem_info_vram_used="1", mem_info_vram_total="512")
    machine.card(1, "0x10de", "0000:02:00.0", **{"power/runtime_status": "suspended"})
    assert rules.main_gpu(machine.read().gpus).name == "NVIDIA"
    machine = Machine(tmp_path / "duas-amd")
    machine.card(0, "0x1002", gpu_busy_percent="5", mem_info_vram_used="1", mem_info_vram_total="512")
    machine.card(1, "0x1002", "0000:02:00.0", mem_info_vram_used="1", mem_info_vram_total="8192")
    assert rules.main_gpu(machine.read().gpus).memory_total == 8192
    machine.write("sys/class/drm/card1/device/power/runtime_status", "suspended")
    main = rules.main_gpu(machine.read().gpus)
    assert (main.asleep, main.memory_total) == (True, 8192), "a memória vista com ela acordada"


def test_placa_intel_e_estimada(tmp_path):
    machine = Machine(tmp_path)
    machine.card(1, "0x8086")
    assert machine.read().gpus == ()                # sem o contador, nada a mostrar
    machine.write("sys/class/drm/card1/gt/gt0/rc6_residency_ms", "1000")
    assert machine.read().gpus == (rules.Gpu("Intel", None, approximate=True),)
    machine.write("sys/class/drm/card1/gt/gt0/rc6_residency_ms", "1400")
    assert machine.read().gpus == (rules.Gpu("Intel", 60.0, approximate=True),)


def test_sem_a_biblioteca_da_nvidia_nada_quebra():
    library = NvidiaLibrary("libnao-existe.so.1")
    assert library.read("0000:01:00.0") == {}
    library.close()


class CountingReader:
    def __init__(self):
        self.reads, self.closed = 0, False

    def read(self):
        self.reads += 1
        return rules.Usage()

    def close(self):
        self.closed = True


def test_a_medicao_repete_e_para():
    reader, received = CountingReader(), []
    sampler = UsageSampler(received.append, lambda: reader, interval=0.01)
    sampler.start()
    assert wait_for(lambda: len(received) >= 3)
    sampler.stop()
    sampler.thread.join(2)
    assert not sampler.thread.is_alive() and reader.closed


def test_em_pausa_nada_e_lido_ate_retomar_e_parar_termina_a_thread():
    received = []
    reader = mock.Mock()
    sampler = UsageSampler(received.append, lambda: reader, interval=0.01)
    sampler.start()
    assert wait_for(lambda: received)
    sampler.pause()
    time.sleep(0.1)                     # a leitura que já estava a caminho
    read = reader.read.call_count
    time.sleep(0.1)
    assert reader.read.call_count == read
    reader.rest.assert_called_once_with()
    sampler.resume()
    assert wait_for(lambda: reader.read.call_count > read)
    sampler.pause()
    time.sleep(0.05)
    sampler.stop()
    sampler.thread.join(2)
    assert not sampler.thread.is_alive()
    reader.close.assert_called_once_with()


class FakeDriver:
    """O que a biblioteca responde sobre os processos: [(pid, há quantos segundos, %)], ou um código de erro."""

    def __init__(self, answer):
        self.answer = answer

    def nvmlDeviceGetHandleByPciBusId_v2(self, _address, _card):
        return 0

    def nvmlDeviceGetProcessUtilization(self, _card, samples, count, _since):
        if isinstance(self.answer, int):
            return self.answer
        if samples is None:
            count._obj.value = len(self.answer)
            return MORE_ROOM
        for sample, (pid, age, percent) in zip(samples, self.answer):
            sample.pid, sample.time, sample.gpu = pid, int((time.time() - age) * 1_000_000), percent
        return 0


def test_uso_da_nvidia_por_processo():
    def ask(answer):
        library = NvidiaLibrary()
        library._library = FakeDriver(answer)
        return library.processes("0000:01:00.0")
    assert ask([(7, 1, 40), (7, 4, 90), (8, 5, 3), (9, 60, 50)]) == {7: 40, 8: 3}, "a mais recente; a antiga não conta"
    assert ask(NO_SAMPLES) == {}, "ninguém usou a placa"
    assert ask(999) is None, "a placa não informa por processo"


def test_frequencia_da_cpu_e_a_media_dos_nucleos(tmp_path):
    machine = Machine(tmp_path)
    machine.write("proc/stat", "cpu 1 0 1 8 0 0 0 0\n")
    for core, frequency in (("cpu0", 3000000), ("cpu1", 4000000)):
        machine.write(f"sys/devices/system/cpu/{core}/cpufreq/scaling_cur_freq", str(frequency))
    assert machine.read().cpu.frequency == 3.5e9
