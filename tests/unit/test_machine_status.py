"""Bateria e rede da tela de login, lidas de pastas como as do kernel."""
from system import machine_status


def entry(folder, name, **files):
    (folder / name).mkdir()
    for key, text in files.items():
        (folder / name / key).write_text(text + "\n")


def test_a_bateria_do_controle_nao_e_a_do_computador(tmp_path):
    entry(tmp_path, "a-controle", type="Battery", scope="Device", capacity="30")
    assert machine_status.battery(tmp_path) is None
    entry(tmp_path, "BAT0", type="Battery", capacity="84", status="Discharging")
    assert machine_status.battery(tmp_path) == (84, False)
    (tmp_path / "BAT0/status").write_text("Charging\n")
    assert machine_status.battery(tmp_path) == (84, True)


def test_so_placa_de_verdade_com_enlace_conta_como_rede(tmp_path):
    entry(tmp_path, "virbr0", operstate="up")
    entry(tmp_path, "eth0", operstate="down", device="")
    assert not machine_status.connected(tmp_path)
    entry(tmp_path, "wlan0", operstate="up", device="")
    assert machine_status.connected(tmp_path)


def test_sem_as_pastas_nao_falha(tmp_path):
    assert machine_status.battery(tmp_path / "x") is None and not machine_status.connected(tmp_path / "x")
