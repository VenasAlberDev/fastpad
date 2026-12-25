"""A divisão da suíte em processos (`tools/run-tests.py`) não pode deixar nenhum teste de fora."""
import importlib.util
import os
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("run_tests", ROOT / "tools/run-tests.py")
run_tests = importlib.util.module_from_spec(spec)
spec.loader.exec_module(run_tests)


def collected(target):
    output = subprocess.run([sys.executable, "-m", "pytest", "--collect-only", "-q", target],
                            cwd=ROOT, capture_output=True, text=True).stdout
    return sorted(line for line in output.splitlines() if "::" in line)


def test_arquivo_dividido_tem_os_mesmos_testes_que_inteiro():
    for name in run_tests.SPLIT_BY_TEST:
        path = run_tests.find_test(name)
        targets = run_tests.gui_targets(path)
        assert sorted(targets) == collected(str(path.relative_to(ROOT))), name


def test_todo_arquivo_de_teste_esta_em_um_so_processo():
    no_gui = [path for part in run_tests.no_gui_parts() for path in part]
    gui = [str(path.relative_to(ROOT)) for path in run_tests.gui_files()]
    every = [str(path.relative_to(ROOT)) for path in run_tests.TESTS.rglob("test_*.py")]
    assert sorted(no_gui + gui) == sorted(every)


def test_os_arquivos_citados_existem():
    assert all(run_tests.find_test(name).is_file() for name in run_tests.SLOW_FIRST)


def test_partes_da_gui_cobrem_todos_os_alvos_sem_repetir():
    targets = run_tests.all_gui_targets()
    for total in (1, 2, 3, 4):
        parts = [targets[number - 1::total] for number, total in
                 (run_tests.gui_part(f"{n}/{total}") for n in range(1, total + 1))]
        assert sorted(sum(parts, [])) == sorted(targets)
        assert len(set(targets)) == len(targets)


# --- beta.11: resultado confiável --------------------------------------------------------------------
def test_sem_servidor_x_a_gui_falha_e_diz_por_que(tmp_path):
    """Sem Xvfb o arquivo de GUI é pulado inteiro; antes o pytest saía com 5 e o executor contava sucesso."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    (bin_dir / "python3").symlink_to(sys.executable)
    env = {k: v for k, v in os.environ.items() if k not in ("DISPLAY", "WAYLAND_DISPLAY", "GAMEPAD_TEST_DISPLAY")}
    env["PATH"] = str(bin_dir)
    one_target = f"1/{len(run_tests.all_gui_targets())}"
    proc = subprocess.run([sys.executable, str(ROOT / "tools/run-tests.py"), "--gui-part", one_target, "-j", "1"],
                          cwd=ROOT, env=env, capture_output=True, text=True, timeout=120)
    assert proc.returncode == 1, proc.stdout
    assert "não rodou: sem servidor X de teste" in proc.stdout
    assert "Execução parcial." in proc.stdout
    assert "nenhum servidor X de teste disponível" in proc.stdout    # o motivo do skip, no relatório


def test_processo_que_nao_rodou_nada_nao_conta_como_sucesso():
    nothing = Counter()
    no_x = Counter({"GUI: nenhum servidor X de teste disponível": 1})
    counts = {"tests": 1, "skipped": 1}
    assert run_tests.job_problem(True, 5, counts, no_x, filtered=False).startswith("não rodou: sem servidor X")
    assert run_tests.job_problem(True, 0, counts, no_x, filtered=True).startswith("não rodou: sem servidor X")
    assert run_tests.job_problem(False, 5, {"tests": 0}, nothing, filtered=False) == "não rodou: nenhum teste coletado"
    assert run_tests.job_problem(False, 5, {"tests": 0}, nothing, filtered=True) == ""    # -m que filtra tudo
    assert run_tests.job_problem(False, 1, {"tests": 3}, nothing, filtered=False) == "falhou (código 1)"
    assert run_tests.job_problem(False, 0, {"tests": 3}, Counter({"uinput": 1}), filtered=False) == ""


def test_processo_que_trava_e_encerrado_com_os_filhos_e_conta_como_falha(tmp_path):
    """Beta.13: um teste preso num `dialog.run()` prendia a suíte inteira para sempre, sem resultado."""
    pid_file = tmp_path / "filho.pid"
    stuck = tmp_path / "test_preso.py"
    stuck.write_text(
        "import subprocess, sys, time\n"
        "def test_preso():\n"
        f"    child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'])\n"
        f"    open({str(pid_file)!r}, 'w').write(str(child.pid))\n"
        "    time.sleep(60)\n", encoding="utf-8")
    code, _output, seconds = run_tests.run_pytest([str(stuck)], tmp_path / "r.xml", ["-p", "no:cacheprovider"], timeout=3)
    assert code == run_tests.TIMED_OUT
    assert seconds < 30
    child = int(pid_file.read_text())
    gone = False
    for _ in range(100):
        try:
            state = Path(f"/proc/{child}/stat").read_text().rsplit(")", 1)[1].split()[0]
        except OSError:
            gone = True
            break
        if state == "Z":
            gone = True
            break
        __import__("time").sleep(0.05)
    assert gone, "o processo aberto pelo teste preso continua vivo"
    problem = run_tests.job_problem(True, code, {"tests": 0}, Counter(), filtered=False)
    assert problem.startswith("travou")


@pytest.mark.parametrize("limit, again, code, runs, said", [
    (5, 0, 0, 2, "falhou (código 1) com 5% da CPU; sozinho, passou"),
    (5, 1, 1, 2, "falhou (código 1) com 5% da CPU; sozinho, falhou de novo"),
    (50, 0, 1, 1, None),
    (None, 0, 1, 1, None),
])
def test_so_o_que_falhou_com_pouca_cpu_roda_de_novo_e_o_relatorio_diz(monkeypatch, tmp_path, capsys, limit, again, code,
                                                                     runs, said):
    codes, ran = [1, again], []

    def fake(targets, junit, _extra):
        result = codes[len(ran)]
        ran.append(targets)
        junit.write_text(f'<testsuite tests="3" failures="{result}" errors="0" skipped="0"/>', encoding="utf-8")
        return result, "", 1.0
    monkeypatch.setattr(run_tests, "run_pytest", fake)
    monkeypatch.delenv("FASTPAD_CPU_LIMITS", raising=False)
    if limit is not None:
        (tmp_path / "limits").write_text(f"0.000 {limit}\n", encoding="utf-8")
        monkeypatch.setenv("FASTPAD_CPU_LIMITS", str(tmp_path / "limits"))
    monkeypatch.setattr(sys, "argv", ["run-tests.py", str(ROOT / "tests/system/test_version.py")])
    assert run_tests.main() == code
    output = capsys.readouterr().out
    assert len(ran) == runs
    assert f"Coletados: 3  aprovados: {3 - code}  falhas: {code}" in output, "o segundo resultado substitui o primeiro"
    assert (said in output) if said else ("Repetidos" not in output)


def test_o_menor_limite_e_o_do_periodo_do_processo(monkeypatch, tmp_path):
    (tmp_path / "limits").write_text("0 3\n10 60\n20 40\n30 2\n", encoding="utf-8")
    monkeypatch.setenv("FASTPAD_CPU_LIMITS", str(tmp_path / "limits"))
    assert run_tests.lowest_limit(12, 25) == 40, "nem o de antes nem o de depois contam"
    assert run_tests.lowest_limit(12, 15) == 60, "sem medida no meio, vale a que estava em vigor"
    assert run_tests.lowest_limit(5, 31) == 2


def test_motivo_do_skip_sai_do_junit(tmp_path):
    junit = tmp_path / "r.xml"
    junit.write_text(
        '<testsuites><testsuite tests="3" skipped="3">'
        '<testcase><skipped type="pytest.skip" message="collection skipped">'
        "('/x/gui_support.py', 118, 'Skipped: GUI: sem X')</skipped></testcase>"
        '<testcase><skipped type="pytest.skip" message="uinput">/x/t.py:9: uinput opt-in</skipped></testcase>'
        '<testcase><skipped type="pytest.xfail" message="xfail">razão</skipped></testcase>'
        "</testsuite></testsuites>", encoding="utf-8")
    assert run_tests.skip_reasons(junit) == Counter({"GUI: sem X": 1, "uinput opt-in": 1})


# --- beta.11: a pasta diz o tipo do teste ------------------------------------------------------------
GUI_MARK = re.compile(r"^(?:\S.*)?gui_support\.bootstrap\(", re.MULTILINE)   # chamada no nível do módulo
KINDS = {"unit", "integration", "system", "gui", "hardware"}


def test_todo_arquivo_de_teste_esta_numa_pasta_de_tipo():
    tests = run_tests.TESTS
    every = [path.relative_to(tests) for path in tests.rglob("test_*.py")]
    assert every and all(path.parts[0] in KINDS for path in every), [p for p in every if p.parts[0] not in KINDS]
    assert not list((tests / "support").rglob("test_*.py"))


def test_so_os_de_tela_abrem_a_tela_e_todos_eles_abrem():
    """Arquivo que abre a tela fora de gui/ e hardware/ rodaria junto com os outros e travaria a suíte."""
    gui = set(run_tests.gui_files())
    for path in run_tests.TESTS.rglob("test_*.py"):
        opens_screen = GUI_MARK.search(path.read_text(encoding="utf-8")) is not None
        assert opens_screen == (path in gui), path


def test_nomes_dos_arquivos_nao_se_repetem_nem_citam_a_versao():
    names = [path.name for path in run_tests.TESTS.rglob("test_*.py")]
    assert len(names) == len(set(names))       # o pytest importa cada arquivo pelo nome
    assert not [name for name in names if re.match(r"test_\d", name)]


def test_arquivo_de_teste_passado_como_argumento_e_a_selecao():
    """Antes, o arquivo ia para o pytest de todos os processos e rodava junto com cada arquivo de tela."""
    gui = "tests/gui/config/test_scroll_focus.py"
    no_gui = "tests/system/test_version.py"
    output = subprocess.run([sys.executable, "tools/run-tests.py", "--dry-run", gui, no_gui, "tests/unit"],
                            cwd=ROOT, capture_output=True, text=True, check=True).stdout
    listed = [line.strip() for line in output.splitlines() if line.startswith("  ")]
    unit = sorted(str(p.relative_to(ROOT)) for p in (ROOT / "tests/unit").rglob("test_*.py"))
    assert sorted(listed) == sorted([gui, no_gui, *unit])


def test_o_que_nao_e_caminho_de_teste_continua_indo_ao_pytest():
    paths, rest = run_tests.split_test_paths(["-k", "foco", str(ROOT / "tests/system/test_version.py"),
                                              "-x", "src/app_info.py"])
    assert paths == {ROOT / "tests/system/test_version.py"}
    assert rest == ["-k", "foco", "-x", "src/app_info.py"]
