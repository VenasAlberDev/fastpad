"""Testes unitários do helper de contorno `PSM 17` / SSP (`devices/bluetooth/ssp_helper.py`).

Exercita `btmgmt` simulado (ao vivo e com fallback `power off -> sc off -> ssp off -> power on`),
geração/remoção da unidade systemd em pasta temporária, `pkexec` simulado e o coordenador de
`Discovering` (15 s de guarda pós-busca) sem tocar no sistema real.
"""
from __future__ import annotations

import os
import subprocess
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from devices.bluetooth import ssp_helper  # noqa: E402


class FakeBtmgmtEnv:
    """Simula um adaptador `hci0` no `btmgmt` e o `systemctl`, inclusive rejeição com `powered` ligado."""

    def __init__(self, *, require_power_off: bool = False):
        self.require_power_off = require_power_off
        self.powered = True
        self.ssp = True
        self.sc = True
        self.calls: list[tuple[str, ...]] = []

    def info_output(self) -> str:
        cur = ["bondable", "br/edr", "le"]
        if self.powered:
            cur.insert(0, "powered")
        if self.ssp:
            cur.append("ssp")
        if self.sc:
            cur.append("secure-conn")
        return (
            "Index list with 1 item\n"
            "hci0:\tPrimary controller\n"
            "\taddr AA:BB:CC:DD:EE:00 version 11 manufacturer 2 class 0x7c010c\n"
            "\tsupported settings: powered connectable bondable ssp br/edr le secure-conn\n"
            f"\tcurrent settings: {' '.join(cur)}\n"
        )

    def run(self, argv, **_kwargs) -> subprocess.CompletedProcess:
        cmd = tuple(str(x) for x in argv)
        self.calls.append(cmd)
        if cmd[0].endswith("systemctl"):
            return subprocess.CompletedProcess(cmd, 0, "", "")
        # Comandos btmgmt
        if cmd[-1] == "info":
            return subprocess.CompletedProcess(cmd, 0, self.info_output(), "")
        action, value = cmd[-2], cmd[-1]
        on = value == "on"
        if action == "power":
            self.powered = on
            return subprocess.CompletedProcess(cmd, 0, "", "")
        if self.require_power_off and self.powered:
            return subprocess.CompletedProcess(cmd, 1, "", "Rejected (0x0b)")
        if action == "sc":
            if on and not self.ssp:
                return subprocess.CompletedProcess(cmd, 1, "", "Rejected")
            self.sc = on
            return subprocess.CompletedProcess(cmd, 0, "", "")
        if action == "ssp":
            if not on and self.sc:
                return subprocess.CompletedProcess(cmd, 1, "", "Rejected: secure-conn active")
            self.ssp = on
            return subprocess.CompletedProcess(cmd, 0, "", "")
        return subprocess.CompletedProcess(cmd, 0, "", "")


def test_apply_adapter_ssp_desliga_sc_antes_de_ssp_sem_ciclo_quando_aceito_ao_vivo():
    env = FakeBtmgmtEnv(require_power_off=False)
    ok = ssp_helper.apply_adapter_ssp(0, enable_ssp=False, allow_power_cycle=True, runner=env.run)
    assert ok is True
    assert env.ssp is False and env.sc is False and env.powered is True
    bt_cmds = [c[-2:] for c in env.calls if c[-1] != "info"]
    assert bt_cmds == [("sc", "off"), ("ssp", "off")]


def test_apply_adapter_ssp_faz_ciclo_de_energia_so_quando_nao_ha_periferico_conectado():
    env = FakeBtmgmtEnv(require_power_off=True)
    # Com controle conectado (`allow_power_cycle=False`), não derruba o adaptador.
    ok_busy = ssp_helper.apply_adapter_ssp(0, enable_ssp=False, allow_power_cycle=False, runner=env.run)
    assert ok_busy is False and env.powered is True and env.ssp is True

    # Sem periférico conectado (`allow_power_cycle=True`), faz power off -> sc off -> ssp off -> power on.
    env.calls.clear()
    ok_idle = ssp_helper.apply_adapter_ssp(0, enable_ssp=False, allow_power_cycle=True, runner=env.run)
    assert ok_idle is True
    assert env.ssp is False and env.sc is False and env.powered is True
    bt_cmds = [c[-2:] for c in env.calls if c[-1] != "info"]
    assert ("power", "off") in bt_cmds and ("power", "on") in bt_cmds


def test_enable_e_disable_service_gravam_e_removem_unidade_e_restauram_padrao(tmp_path):
    env = FakeBtmgmtEnv(require_power_off=True)
    unit_file = tmp_path / "fastpad-bt-ssp.service"
    helper_file = tmp_path / "com espaco" / "ssp_helper.py"

    assert ssp_helper.is_ssp_workaround_enabled(unit_file) is False
    rc = ssp_helper.enable_service(
        unit_path=unit_file,
        helper_path=helper_file,
        runner=env.run,
        adapter_usage={0: (False, 0)},
    )
    assert rc == 0
    assert ssp_helper.is_ssp_workaround_enabled(unit_file) is True
    unit_text = unit_file.read_text(encoding="utf-8")
    assert "After=bluetooth.service" in unit_text
    assert f'"{helper_file}" daemon' in unit_text
    assert env.ssp is False

    rc_off = ssp_helper.disable_service(
        unit_path=unit_file,
        runner=env.run,
        adapter_usage={0: (False, 0)},
    )
    assert rc_off == 0
    assert ssp_helper.is_ssp_workaround_enabled(unit_file) is False
    assert env.ssp is True and env.sc is True


def test_set_ssp_workaround_privileged_mapeia_cancelamento_do_pkexec():
    def _canceled(argv, **_kw):
        assert argv[0] == "pkexec" and argv[-1] == "enable"
        return subprocess.CompletedProcess(argv, 126, "", "Request dismissed")

    ok, code, _detail = ssp_helper.set_ssp_workaround_privileged(True, runner=_canceled)
    assert ok is False and code == "PERMISSION_DENIED"


def test_coordenador_liga_ssp_durante_busca_e_espera_15s_apos_parar():
    applied: list[tuple[int, bool, bool]] = []
    scheduled: list[tuple[float, object]] = []

    def _timer_factory(delay_s, cb):
        entry = (delay_s, cb)
        scheduled.append(entry)
        return entry

    def _timer_cancel(handle):
        if handle in scheduled:
            scheduled.remove(handle)

    coord = ssp_helper.SspWorkaroundCoordinator(
        apply_fn=lambda idx, want_ssp, allow_cycle: (applied.append((idx, want_ssp, allow_cycle)) or True),
        post_discovery_delay_s=15.0,
        timer_factory=_timer_factory,
        timer_canceler=_timer_cancel,
    )
    coord.load_initial({"/org/bluez/hci0": {"org.bluez.Adapter1": {"Discovering": False, "Powered": True}}})
    assert applied == [(0, False, True)]

    # Iniciar busca liga SSP na hora.
    applied.clear()
    coord.on_adapter_changed("/org/bluez/hci0", discovering=True)
    assert applied == [(0, True, True)]

    # Parar busca (ex.: antes do Pair()) agenda 15 s de guarda em vez de cortar SSP imediatamente.
    applied.clear()
    coord.on_adapter_changed("/org/bluez/hci0", discovering=False)
    assert applied == []
    assert len(scheduled) == 1 and scheduled[0][0] == 15.0

    # Se um controle conectou durante esses 15 s, ao vencer o prazo desliga SSP com allow_power_cycle=False.
    coord.on_device_connected_changed("/org/bluez/hci0/dev_1", "/org/bluez/hci0", True)
    _delay, callback = scheduled.pop(0)
    callback()  # type: ignore[operator]
    assert applied == [(0, False, False)]

    # Quando o controle desconectar depois, reaplica com allow_power_cycle=True.
    applied.clear()
    coord.on_device_connected_changed("/org/bluez/hci0/dev_1", "/org/bluez/hci0", False)
    assert applied == [(0, False, True)]
    coord.close()


def test_btmgmt_recebe_pipe_na_entrada_e_nao_prende_o_servico(tmp_path):
    # Como o btmgmt 5.72: com /dev/null na entrada (serviço do systemd), nunca termina.
    fake = tmp_path / "btmgmt"
    info = FakeBtmgmtEnv().info_output()
    fake.write_text(
        "#!/usr/bin/env python3\nimport os, stat, time\n"
        "if not stat.S_ISFIFO(os.fstat(0).st_mode):\n    time.sleep(60)\n"
        f"print({info!r})\n", encoding="utf-8")
    fake.chmod(0o755)
    adapters = ssp_helper.read_btmgmt_adapters(btmgmt_bin=str(fake))
    assert adapters[0].ssp_enabled is True


def test_btmgmt_que_nao_termina_e_abandonado():
    def _hang(argv, **kwargs):
        raise subprocess.TimeoutExpired(argv, kwargs["timeout"])

    assert ssp_helper.read_btmgmt_adapters(runner=_hang) is None


def test_adaptador_religado_nao_dispara_outro_ciclo_de_energia():
    applied = []
    coord = ssp_helper.SspWorkaroundCoordinator(apply_fn=lambda *args: applied.append(args) or False)
    coord.on_adapter_changed("/org/bluez/hci0", powered=True)
    assert applied == [(0, False, False)]
    coord.close()


def test_sem_resposta_do_bluez_nao_faz_ciclo_de_energia():
    """Não se sabe o que está conectado: desligar o adaptador derrubaria controles e fones."""
    env = FakeBtmgmtEnv(require_power_off=True)
    assert ssp_helper.sync_all_adapters_once(runner=env.run, adapter_usage={}) is False
    assert not [call for call in env.calls if call[-2] == "power"]


def test_ativar_que_falha_nao_deixa_o_contorno_marcado_como_ligado(tmp_path):
    env = FakeBtmgmtEnv()
    unit = tmp_path / "fastpad-bt-ssp.service"

    def run(argv, **kwargs):
        if "enable" in argv:
            return subprocess.CompletedProcess(argv, 5, "", "Unit bluetooth.service is masked.")
        return env.run(argv, **kwargs)

    assert ssp_helper.enable_service(unit_path=unit, runner=run, adapter_usage={0: (False, 0)}) == 5
    assert not ssp_helper.is_ssp_workaround_enabled(unit)
    assert env.ssp and env.sc


def test_desativar_avisa_quando_o_adaptador_nao_volta_ao_padrao(tmp_path):
    unit = tmp_path / "fastpad-bt-ssp.service"
    env = FakeBtmgmtEnv(require_power_off=True)
    env.ssp = env.sc = False
    code = ssp_helper.disable_service(unit_path=unit, runner=env.run, adapter_usage={0: (False, 1)})
    assert code == ssp_helper.EXIT_NOT_RESTORED and env.powered

    def without_btmgmt(argv, **_kwargs):
        if "info" in argv:
            raise subprocess.TimeoutExpired(argv, 5)
        return subprocess.CompletedProcess(argv, 0, "", "")
    assert ssp_helper.disable_service(unit_path=unit, runner=without_btmgmt) == ssp_helper.EXIT_NOT_RESTORED

    result = ssp_helper.set_ssp_workaround_privileged(
        False, runner=lambda argv, **_kw: subprocess.CompletedProcess(argv, code, "", ""))
    assert result[:2] == (False, "SSP_NOT_RESTORED")


def test_busca_que_comeca_durante_uma_troca_termina_com_o_ssp_ligado():
    """O prazo depois da busca desliga o SSP noutra thread; uma busca nova no meio não pode ficar sem ele."""
    applied, running, go_on = [], threading.Event(), threading.Event()

    def apply(_index, want_ssp, _allow):
        if not want_ssp:
            running.set()
            go_on.wait(5)
        applied.append(want_ssp)
        return True

    due = []
    coord = ssp_helper.SspWorkaroundCoordinator(
        apply_fn=apply, timer_factory=lambda _delay, callback: due.append(callback), timer_canceler=lambda _handle: None)
    path = "/org/bluez/hci0"
    coord.on_adapter_changed(path, discovering=True)
    coord.on_adapter_changed(path, discovering=False)
    timer = threading.Thread(target=due[0])
    timer.start()
    assert running.wait(5)
    scan = threading.Thread(target=coord.on_adapter_changed, args=(path,), kwargs={"discovering": True})
    scan.start()
    time.sleep(0.05)
    assert applied == [True], "a busca espera a troca em andamento"
    go_on.set()
    timer.join(5)
    scan.join(5)
    assert applied == [True, False, True]


def test_prazo_vencido_que_perde_a_vez_para_uma_busca_nao_desliga_o_ssp():
    applied = []
    coord = ssp_helper.SspWorkaroundCoordinator(apply_fn=lambda _i, want, _a: applied.append(want))
    coord.on_adapter_changed("/org/bluez/hci0", discovering=True)
    coord._apply(0, False, True)
    assert applied == [True]


def test_nao_instala_servico_do_root_com_arquivos_do_usuario(tmp_path, monkeypatch, caplog):
    """A partir do código-fonte, o serviço rodaria como root um arquivo que qualquer programa do usuário muda."""
    script = tmp_path / "devices" / "bluetooth" / "ssp_helper.py"
    script.parent.mkdir(parents=True)
    script.write_text("", encoding="utf-8")
    assert not ssp_helper.only_root_can_change(script)
    called = []
    monkeypatch.setattr(os, "geteuid", lambda: 0)
    monkeypatch.setattr(ssp_helper, "helper_script_path", lambda: script)
    monkeypatch.setattr(ssp_helper, "enable_service", lambda: called.append("enable") or 0)
    assert ssp_helper.main(["enable"]) == 1 and called == []
    assert "install FastPad" in caplog.text

    root_owned = os.stat_result((0o100755, 0, 0, 1, 0, 0, 0, 0, 0, 0))
    monkeypatch.setattr(Path, "stat", lambda _self, **_kw: root_owned)
    assert ssp_helper.only_root_can_change(script)
    assert ssp_helper.main(["enable"]) == 0 and called == ["enable"]


def test_rodado_como_programa_nao_grava_bytecode(tmp_path):
    """Rodado pelo root na pasta do pacote, o __pycache__ impediria o dpkg de removê-la."""
    import shutil
    shutil.copytree(ROOT / "src/devices", tmp_path / "devices", ignore=shutil.ignore_patterns("__pycache__"))
    env = {key: value for key, value in os.environ.items() if not key.startswith("PYTHON")}
    subprocess.run([sys.executable, str(tmp_path / "devices/bluetooth/ssp_helper.py"), "ajuda"], env=env,
                   capture_output=True, check=False)
    assert list(tmp_path.rglob("__pycache__")) == []
