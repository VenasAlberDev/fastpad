"""Uso do sistema: as contas entre duas leituras (`system.usage.rules`)."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from system.usage import rules  # noqa: E402


def test_uso_da_cpu_entre_duas_leituras():
    before = rules.parse_cpu_times("cpu  100 0 100 700 100 0 0 0 50 0\ncpu0 1 1 1 1 1 1 1 1 0 0\n")
    after = rules.parse_cpu_times("cpu  125 0 100 760 115 0 0 0 75 0\n")
    assert before == (200, 1000)                      # o tempo de convidado (50) não conta duas vezes
    assert rules.cpu_percent(before, after) == 25
    assert rules.cpu_percent(None, after) is None and rules.cpu_percent(after, after) is None


@pytest.mark.parametrize("text", ["", "cpu", "cpu 1 2", "cpu a b c d", "intr 5"])
def test_stat_ilegivel_nao_vira_zero(text):
    assert rules.parse_cpu_times(text) is None


def test_memoria_em_uso_nao_conta_o_cache():
    memory = rules.parse_memory("MemTotal: 1000 kB\nMemFree: 100 kB\nMemAvailable: 600 kB\n"
                                "SwapTotal: 200 kB\nSwapFree: 150 kB\nHugePages_Total: 0\n")
    assert memory == rules.Memory(400 * 1024, 1000 * 1024, 50 * 1024, 200 * 1024)
    assert rules.parse_memory("MemTotal: 1000 kB\n") is None


def test_rede_soma_so_as_interfaces_pedidas():
    text = ("Inter-| Receive | Transmit\n face |bytes packets|bytes\n    lo: 9 0 0 0 0 0 0 0 9 0\n"
            "  eth0: 100 1 0 0 0 0 0 0 30 0\n wlan0:200 1 0 0 0 0 0 0 40 0\n  tun0: 500 1 0 0 0 0 0 0 500 0\n")
    assert rules.parse_network(text, {"eth0", "wlan0"}) == (300, 70)
    assert rules.parse_network(text, set()) is None


def test_disco_soma_os_inteiros_sem_as_particoes():
    text = "259 0 nvme0n1 5 0 10 0 5 0 4 0 0 0 0\n259 1 nvme0n1p1 5 0 10 0 5 0 4 0 0 0 0\n"
    assert rules.parse_disks(text, {"nvme0n1"}) == (5120, 2048)


def test_velocidade():
    assert rules.flow((100, 10), (300, 20), 2) == rules.Flow(100, 5)
    assert rules.flow((100, 10), (0, 0), 1) == rules.Flow(0, 0)       # interface religada zera o contador
    assert rules.flow(None, (1, 1), 1) is None and rules.flow((1, 1), (2, 2), 0) is None


def test_uso_estimado_pelo_tempo_ocioso():
    assert rules.busy_from_idle(1000, 1750, 1.0) == 25
    assert rules.busy_from_idle(1000, 2100, 1.0) == 0                 # o contador anda aos saltos
    assert rules.busy_from_idle(None, 1, 1.0) is None and rules.busy_from_idle(5, 1, 1.0) is None


def test_unidades():
    assert rules.split_unit(512) == (512, "B")
    assert rules.split_unit(1536 * 1024 ** 2) == (1.5, "GiB")
    assert rules.split_unit(1024 ** 5) == (1024, "TiB")


def test_placa_sem_nenhum_dado_nao_aparece():
    assert not rules.Gpu("NVIDIA").has_data
    assert rules.Gpu("NVIDIA", percent=0.0).has_data and rules.Gpu("NVIDIA", asleep=True).has_data


def test_origem_da_montagem():
    mounts = "/dev/a / btrfs rw 0 0\n/dev/a /pessoal btrfs rw 0 0\n/dev/b /mnt/jogos\\040novos ext4 rw 0 0\n"
    assert rules.mount_source(mounts, "/") == rules.mount_source(mounts, "/pessoal/eu") == "/dev/a"
    assert rules.mount_source(mounts, "/mnt/jogos novos/x") == "/dev/b"
    assert rules.mount_source(mounts, "/pessoalmente") == "/dev/a" and rules.mount_source("", "/") == ""


def test_pasta_pessoal_cifrada_e_do_disco_em_que_esta():
    mounts = "/dev/a / btrfs rw 0 0\n/dev/a /pessoal btrfs rw 0 0\n/pessoal/eu/.Private /pessoal/eu ecryptfs rw 0 0\n"
    assert rules.mount_source(mounts, "/pessoal/eu") == "/dev/a"
