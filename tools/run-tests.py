#!/usr/bin/env python3
"""Roda a suíte pelo pytest: testes sem GUI em poucos processos e cada arquivo de GUI no seu processo.

Os de GUI são os de tests/gui/ e tests/hardware/. Num processo só, eles se contaminam e a suíte trava;
por isso o `tests/conftest.py` só coleta um arquivo de GUI quando ele é passado
explicitamente, e este script passa um por vez, em paralelo. Os arquivos de `SPLIT_BY_TEST`, os mais demorados, rodam um
teste por processo, e os testes sem GUI são divididos em `NO_GUI_PARTS` grupos de arquivos.

Uso: python3 tools/run-tests.py [--profile full|task | --affected] [--changed ARQ... | --since REF]
                                [-j N] [--no-gui] [--gui-only] [--gui-part K/N] [ARQ_OU_PASTA_DE_TESTE...]
                                [-- argumentos extras do pytest]
Arquivos e pastas de tests/ passados como argumento são a seleção: só eles rodam, cada arquivo de tela no seu processo.
Perfis (tools/select_tests.py): `full`, o padrão, roda tudo; `task`, todos os sem tela e os de tela das áreas
tocadas; `--affected`, só os sem tela ligados ao que mudou e os de tela das áreas tocadas. O que mudou vem do git
(diretório de trabalho, com o índice e os arquivos novos; `--since REF` soma os commits desde REF) ou de `--changed`.
Saída: resumo com coletados/aprovados/falhas/pulados/tempo, o que não rodou e por quê; código 0 só se tudo
o que foi pedido rodou e passou. Arquivo de GUI pulado por falta de servidor X, ou processo sem nenhum teste
coletado (sem filtro do pytest), conta como falha: nunca vira sucesso.
Pelo tools/run-limited.py, o processo que falhou enquanto faltava CPU roda de novo no fim, sozinho: vale o segundo
resultado, e o relatório diz quais foram.
"""
from __future__ import annotations

import argparse
import ast
import concurrent.futures
import os
import re
import signal
import subprocess
import sys
import tempfile
import time
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import select_tests  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
TESTS = ROOT / "tests"
GUI_DIRS = ("gui", "hardware")     # a pasta diz o que é de tela, igual ao tests/conftest.py


def gui_files() -> list[Path]:
    return sorted(p for folder in GUI_DIRS for p in (TESTS / folder).rglob("test_*.py"))


def find_test(name: str) -> Path:
    """O arquivo de teste com esse nome, em qualquer pasta de tests/ (os nomes não se repetem)."""
    found = sorted(TESTS.rglob(name))
    if len(found) != 1:
        raise FileNotFoundError(f"{name}: {len(found)} arquivo(s) em tests/")
    return found[0]


def no_gui_parts(selected: set[Path] | None = None) -> list[list[str]]:
    """Os demais arquivos de teste (ou só os `selected`), de qualquer pasta, repartidos em grupos: nenhum fica de fora."""
    gui = set(gui_files())
    files = [str(p.relative_to(ROOT)) for p in sorted(TESTS.rglob("test_*.py"))
             if p not in gui and (selected is None or p in selected)]
    return [part for part in (files[n::NO_GUI_PARTS] for n in range(NO_GUI_PARTS)) if part]


NO_GUI_PARTS = 3
# Sozinho, este arquivo levava ~100 s e definia o tempo da suíte inteira.
SPLIT_BY_TEST = {"test_config_scroll.py"}
# Os mais demorados (15 s ou mais) começam antes, para não sobrar um deles sozinho no fim. Só muda a ordem.
SLOW_FIRST = SPLIT_BY_TEST | {
    "test_dialogs_spacing_and_drawing.py", "test_scroll_focus.py", "test_launcher_focus.py",
    "test_config_layout_details.py", "test_remap_dialog.py", "test_global_hotkey_remap.py",
    "test_combo_capture.py", "test_remap_navigation.py", "test_key_capture.py",
    "test_autostart_device.py", "test_table_wheel.py", "test_keyboard_capture_gui.py",
}


def gui_targets(path: Path) -> list[str]:
    """Alvos do pytest para um arquivo de GUI: o arquivo, ou cada teste dele."""
    target = str(path.relative_to(ROOT))
    if path.name not in SPLIT_BY_TEST:
        return [target]
    body = ast.parse(path.read_text(encoding="utf-8")).body
    if any(isinstance(node, ast.FunctionDef) and node.name.startswith("test") for node in body):
        return [target]     # teste fora de classe: não dividir, para não deixar nenhum de fora
    classes: dict[str, list[str]] = {}
    for node in body:
        if isinstance(node, ast.ClassDef):      # os testes herdados de outra classe do arquivo também contam
            inherited = [name for base in node.bases for name in classes.get(getattr(base, "id", ""), [])]
            own = [item.name for item in node.body
                   if isinstance(item, ast.FunctionDef) and item.name.startswith("test")]
            classes[node.name] = list(dict.fromkeys(inherited + own))
    return [f"{target}::{name}::{test}" for name, tests in classes.items() for test in tests]


def all_gui_targets(selected: set[Path] | None = None) -> list[str]:
    """Todos os alvos de GUI (ou os dos arquivos `selected`), um por processo, com os mais demorados na frente."""
    files = [path for path in gui_files() if selected is None or path in selected]
    return [target for path in sorted(files, key=lambda p: p.name not in SLOW_FIRST)
            for target in gui_targets(path)]


def split_test_paths(extra: list[str]) -> tuple[set[Path], list[str]]:
    """Separa dos argumentos os arquivos e pastas de tests/ (a seleção) do que vai para o pytest.

    Antes, um arquivo passado aqui ia para o pytest de todos os processos e rodava junto com cada arquivo de tela."""
    selected, rest = set(), []
    for arg in extra:
        path = Path(arg).resolve()
        if arg.startswith("-") or "::" in arg or not path.exists() or not path.is_relative_to(TESTS):
            rest.append(arg)
        elif path.is_dir():
            selected.update(path.rglob("test_*.py"))
        else:
            selected.add(path)
    return selected, rest


def gui_part(text: str) -> tuple[int, int]:
    """"K/N": a parte K de N, para rodar a GUI em comandos separados e simultâneos."""
    number, total = (int(value) for value in text.split("/"))
    if not 1 <= number <= total:
        raise ValueError(text)
    return number, total


TIMEOUT_SECONDS = 600    # um processo que passa disso travou: o mais lento leva menos de 40 s com a CPU limitada
TIMED_OUT = -1           # código de saída de quem foi encerrado por tempo


def run_pytest(targets: list[str], junit: Path, extra: list[str],
               timeout: float = TIMEOUT_SECONDS) -> tuple[int, str, float]:
    """Roda o pytest num grupo de processos próprio; se passar de `timeout`, encerra o grupo (e o Xvfb dele)."""
    cmd = [sys.executable, "-m", "pytest", "-q", f"--junitxml={junit}", *extra, *targets]
    started = time.monotonic()
    proc = subprocess.Popen(cmd, cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                            start_new_session=True)
    try:
        output, _ = proc.communicate(timeout=timeout)
        code = proc.returncode
    except subprocess.TimeoutExpired:
        os.killpg(proc.pid, signal.SIGKILL)
        output, _ = proc.communicate()
        code = TIMED_OUT
    return code, output, time.monotonic() - started


def junit_counts(junit: Path) -> dict[str, int]:
    counts = {"tests": 0, "failures": 0, "errors": 0, "skipped": 0, "xfailed": 0}
    if not junit.exists():
        return counts
    root = ET.parse(junit).getroot()
    suites = [root] if root.tag == "testsuite" else list(root)
    for suite in suites:
        for key in ("tests", "failures", "errors", "skipped"):
            counts[key] += int(suite.get(key, 0))
    # o JUnit do pytest registra xfail como "skipped" do tipo pytest.xfail: contado à parte
    xfailed = sum(1 for node in root.iter("skipped") if node.get("type") == "pytest.xfail")
    counts["xfailed"] += xfailed
    counts["skipped"] -= xfailed
    return counts


def skip_reason(node) -> str:
    """O motivo de um `<skipped>` do JUnit. O texto é "arquivo:linha: motivo"; no módulo pulado inteiro, a
    mensagem é só "collection skipped" e o texto é a tupla `(arquivo, linha, 'Skipped: motivo')`."""
    text = (node.text or "").strip()
    found = (re.search(r"Skipped: (.*?)['\"]\)$", text, re.DOTALL)
             or re.match(r"^.*?:\d+: (.*)$", text, re.DOTALL))
    return (found.group(1) if found else node.get("message") or "sem motivo").strip()


def skip_reasons(junit: Path) -> Counter:
    """Motivo de cada teste pulado (sem os xfail), contado."""
    reasons: Counter = Counter()
    if junit.exists():
        for node in ET.parse(junit).getroot().iter("skipped"):
            if node.get("type") != "pytest.xfail":
                reasons[skip_reason(node)] += 1
    return reasons


LOW_CPU = 12            # % da máquina: com menos, os prazos dos testes vencem à toa (`MINIMUM_TO_START` do run-limited.py)


def lowest_limit(started: float, ended: float) -> float | None:
    """O menor limite de CPU entre os dois instantes (`time.monotonic()`), ou None sem o tools/run-limited.py."""
    try:
        lines = Path(os.environ["FASTPAD_CPU_LIMITS"]).read_text(encoding="utf-8").splitlines()
    except (KeyError, OSError):
        return None
    limits = [(float(when), float(allowed)) for when, allowed in (line.split() for line in lines)]
    before = [allowed for when, allowed in limits if when <= started][-1:]      # o que valia quando ele começou
    return min([*before, *(allowed for when, allowed in limits if started < when <= ended)], default=None)


NO_X_SERVER = "GUI:"     # início do motivo do skip quando falta o servidor X (tests/gui_support.py)


def job_problem(gui: bool, code: int, counts: dict[str, int], reasons: Counter, filtered: bool) -> str:
    """Por que o processo não conta como sucesso ("" se conta)."""
    if code == TIMED_OUT:
        return f"travou: encerrado depois de {TIMEOUT_SECONDS} s (o teste em andamento não terminou)"
    if code not in (0, 5):
        return f"falhou (código {code})"
    if gui and any(reason.startswith(NO_X_SERVER) for reason in reasons):
        return "não rodou: sem servidor X de teste (instale o Xvfb)"
    if code == 5 and not filtered:
        return "não rodou: nenhum teste coletado"
    return ""


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("-j", "--jobs", type=int, default=min(14, 2 * (os.cpu_count() or 1)),
                        help="processos simultâneos (os testes de GUI passam quase todo o tempo esperando)")
    parser.add_argument("--no-gui", action="store_true", help="só os testes sem GUI")
    parser.add_argument("--gui-only", action="store_true", help="só os arquivos de GUI")
    parser.add_argument("--gui-part", type=gui_part, metavar="K/N",
                        help="só a parte K de N dos arquivos de GUI (rode todas as N)")
    parser.add_argument("--profile", choices=("full", "task", "affected"), default="full",
                        help="full (padrão): tudo; task: todos os sem tela e os de tela das áreas tocadas")
    parser.add_argument("--affected", action="store_const", const="affected", dest="profile",
                        help="só os testes ligados ao que mudou")
    parser.add_argument("--changed", nargs="+", metavar="ARQ", help="arquivos mudados (no lugar do git)")
    parser.add_argument("--since", metavar="REF", help="soma ao que mudou os commits desde REF")
    parser.add_argument("--dry-run", action="store_true", help="só mostra a seleção, sem rodar")
    parser.add_argument("extra", nargs="*", help="argumentos repassados ao pytest (depois de --)")
    args = parser.parse_args()
    paths, args.extra = split_test_paths(args.extra)
    if paths and args.profile != "full":
        parser.error("caminhos de teste e --profile/--affected não se combinam")
    if any("::" in arg and Path(arg.split("::")[0]).exists() for arg in args.extra):
        parser.error("teste avulso (ARQ::teste): passe o arquivo e filtre com -- -k nome")

    selection = select_tests.Selection("full", full=True)
    if paths:
        gui = set(gui_files())
        selection = select_tests.Selection("caminhos", no_gui=paths - gui, gui=paths & gui,
                                           areas={select_tests.gui_area(p) for p in paths & gui})
    elif args.profile != "full":
        changed = args.changed if args.changed else select_tests.changed_files(ROOT, args.since)
        selection = select_tests.select(changed, args.profile)
        print(f"Perfil: {args.profile}\nArquivos mudados:" + "".join(f"\n  {name}" for name in changed or ["(nenhum)"]))
        print("Seleção:" + "".join(f"\n  {reason}" for reason in selection.reasons or ["nada mudou"]))
        if selection.full:
            print("Seleção ampliada para a suíte completa.")
        elif not selection.no_gui and not selection.gui:
            print("\nNenhum teste a rodar para essas mudanças. Execução parcial: nada rodou.")
            return 0
    no_gui_selected = None if selection.full else selection.no_gui
    gui_selected = None if selection.full else selection.gui
    if args.dry_run:
        files = no_gui_parts(no_gui_selected)
        print("Sem tela:" + "".join(f"\n  {name}" for part in files for name in part))
        print("Com tela:" + "".join(f"\n  {name}" for name in all_gui_targets(gui_selected)))
        return 0

    start = time.monotonic()
    total = {"tests": 0, "failures": 0, "errors": 0, "skipped": 0, "xfailed": 0}
    failed: list[tuple[str, str, str]] = []
    starved: list[tuple[tuple[str, list[str], Path, bool], str, float]] = []        # a repetir: (processo, problema, limite)
    repeated: list[str] = []
    skipped: Counter = Counter()
    filtered = bool(args.extra)    # com -m, -k etc., um processo sem teste coletado é esperado
    with tempfile.TemporaryDirectory(prefix="fastpad-run-tests-") as tmp:
        jobs: list[tuple[str, list[str], Path, bool]] = []
        if not args.gui_only and not args.gui_part:
            for number, part in enumerate(no_gui_parts(no_gui_selected), 1):
                jobs.append((f"sem GUI {number}/{NO_GUI_PARTS}", part, Path(tmp) / f"nogui{number}.xml", False))
        if not args.no_gui:
            number, parts = args.gui_part or (1, 1)
            for target in all_gui_targets(gui_selected)[number - 1::parts]:
                name = target.removeprefix("tests/")
                jobs.append((name, [target], Path(tmp) / f"{len(jobs)}.xml", True))

        def finish(job, result, again=False) -> None:
            """Conta o resultado de um processo, ou o deixa para repetir, se ele falhou com pouca CPU."""
            (name, _targets, junit, gui), (code, output, seconds) = job, result
            counts = junit_counts(junit)
            reasons = skip_reasons(junit)
            problem = job_problem(gui, code, counts, reasons, filtered)
            ended = time.monotonic()
            limit = lowest_limit(ended - seconds, ended)
            repeat = bool(problem) and not again and not problem.startswith("não rodou") \
                and limit is not None and limit < LOW_CPU
            if repeat:
                starved.append((job, problem, limit))
            else:
                for key in total:
                    total[key] += counts[key]
                skipped.update(reasons)
                if problem:
                    failed.append((name, problem, output))
            print(f"{'REPETE' if repeat else 'FALHOU' if problem else 'ok':>6}  {name}  "
                  f"({counts['tests']} testes, {counts['skipped']} pulados, {seconds:.0f} s)"
                  f"{'  ' + problem if problem else ''}{f' com {limit:.0f}% da CPU' if repeat else ''}", flush=True)

        with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, args.jobs)) as pool:
            futures = {pool.submit(run_pytest, job[1], job[2], args.extra): job for job in jobs}
            for future in concurrent.futures.as_completed(futures):
                finish(futures[future], future.result())
        for job, problem, limit in starved:
            job[2].unlink(missing_ok=True)
            finish(job, run_pytest(job[1], job[2], args.extra), again=True)
            passed_now = all(name != job[0] for name, *_rest in failed)
            repeated.append(f"  {job[0]}: {problem} com {limit:.0f}% da CPU; sozinho, "
                            + ("passou" if passed_now else "falhou de novo"))

    elapsed = time.monotonic() - start
    for name, problem, output in failed:
        print(f"\n===== {name}: {problem} =====\n{output[-4000:]}")
    passed = total["tests"] - total["failures"] - total["errors"] - total["skipped"] - total["xfailed"]
    print(f"\nColetados: {total['tests']}  aprovados: {passed}  falhas: {total['failures']}  "
          f"erros: {total['errors']}  pulados: {total['skipped']}  xfail: {total['xfailed']}  "
          f"processos: {len(jobs)}  "
          f"tempo: {elapsed:.1f} s")
    if repeated:
        print("Repetidos por falta de CPU:\n" + "\n".join(repeated))
    print(report_not_run(args, skipped, failed, filtered, selection))
    return 1 if failed else 0


def report_not_run(args, skipped: Counter, failed: list[tuple[str, str, str]], filtered: bool,
                   selection: "select_tests.Selection | None" = None) -> str:
    """O que não rodou e por quê: grupos deixados de fora, processos com problema e testes pulados."""
    lines = []
    if selection is not None and not selection.full:
        gui_all, every = set(gui_files()), set(TESTS.rglob("test_*.py"))
        no_gui_left = len(every - gui_all - selection.no_gui)
        areas_left = sorted({select_tests.gui_area(p) for p in gui_all - selection.gui})
        lines.append(f"  perfil {selection.profile}: {no_gui_left} arquivo(s) sem tela e "
                     f"{len(gui_all - selection.gui)} de tela fora da seleção"
                     + (f" (áreas {', '.join(areas_left)})" if areas_left else "")
                     + "; a suíte completa continua pendente")
    if args.no_gui:
        lines.append("  GUI: deixada de fora (--no-gui)")
    if args.gui_only or args.gui_part:
        lines.append("  sem GUI: deixados de fora (--gui-only/--gui-part)")
    if args.gui_part and args.gui_part[1] > 1:
        lines.append(f"  GUI: só a parte {args.gui_part[0]} de {args.gui_part[1]}")
    if filtered:
        lines.append(f"  filtro do pytest: {' '.join(args.extra)}")
    lines += [f"  {name}: {problem}" for name, problem, _output in failed if problem.startswith("não rodou")]
    lines += [f"  {count} pulado(s): {reason}" for reason, count in sorted(skipped.items())]
    complete = not lines or all("pulado(s)" in line for line in lines)
    head = "Execução completa." if complete and not failed else (
        "Execução completa, com falhas." if complete else "Execução parcial.")
    return head + ("\nNão executados:\n" + "\n".join(lines) if lines else "")


if __name__ == "__main__":
    sys.exit(main())
