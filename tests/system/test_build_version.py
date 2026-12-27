"""`tools/build-version.sh`: a versão do pacote diz a branch e o commit, menos numa versão oficial (pedido de
2026-12-22: não ficava claro qual versão de desenvolvimento estava instalada)."""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
ENV = {**{k: v for k, v in os.environ.items() if not k.startswith("GIT_")},
       "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_SYSTEM": "/dev/null"}


def git(tree: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(tree), "-c", "user.name=T", "-c", "user.email=t@example.com", *args],
                          check=True, capture_output=True, text=True, env=ENV).stdout.strip()


def version(tree: Path) -> str:
    return subprocess.run([str(tree / "tools/build-version.sh")], check=True, capture_output=True, text=True,
                          env=ENV).stdout.strip()


def commit(tree: Path) -> str:
    git(tree, "commit", "-q", "--allow-empty", "-m", "x")
    return git(tree, "rev-parse", "--short=7", "HEAD")


def write_versions(tree: Path, released: str, following: str) -> None:
    (tree / "src/app_info.py").write_text(f'APP_VERSION = "{released}"\nNEXT_VERSION = "{following}"\n', encoding="utf-8")


@pytest.fixture
def plain(tmp_path) -> Path:
    """Só o que a versão lê, sem git."""
    tree = tmp_path / "fastpad"
    for name in ("tools", "src", "po", "debian"):
        (tree / name).mkdir(parents=True)
    shutil.copy2(ROOT / "tools/build-version.sh", tree / "tools")
    write_versions(tree, "1.1.0", "1.2.0")
    return tree


@pytest.fixture
def tree(plain) -> Path:
    git(plain, "init", "-q", "-b", "main")
    git(plain, "add", ".")
    commit(plain)
    return plain


def is_older(first: str, second: str) -> bool:
    return subprocess.run(["dpkg", "--compare-versions", first, "lt", second]).returncode == 0


def test_sem_git_ou_dentro_de_outro_repositorio_e_a_oficial(plain):
    assert version(plain) == "1.1.0"
    git(plain.parent, "init", "-q", "-b", "outro")
    commit(plain.parent)
    assert version(plain) == "1.1.0"


def test_main_e_commit_com_a_etiqueta_sao_a_oficial(tree):
    assert version(tree) == "1.1.0"
    git(tree, "switch", "-q", "-c", "local_dev")
    git(tree, "tag", "1.0.0")
    assert version(tree) != "1.1.0"      # etiqueta de outra versão
    git(tree, "tag", "1.1.0")
    assert version(tree) == "1.1.0"


@pytest.mark.parametrize("branch, name", [("feature/sons", "sons"), ("feature/mouse-v2", "mouse.v2"), ("fix/direcao", "direcao"),
                                          ("local_dev", "local.dev")])
def test_branch_e_commit_no_nome(tree, branch, name):
    git(tree, "switch", "-q", "-c", branch)
    sha = commit(tree)
    assert version(tree) == f"1.2.0~{name}.2.{sha}"


def test_ordem_no_dpkg(tree):
    """Commit novo é atualização, não volta de versão; vem depois das lançadas e a versão em andamento passa por cima."""
    git(tree, "switch", "-q", "-c", "feature/sons")
    names = []
    for _ in range(11):                  # passa de 9 para 10 commits
        commit(tree)
        names.append(version(tree))
    order = ["1.1.0", "1.1.0+sons.99.abcdef0", "1.1.1", *names, "1.2.0"]       # com "+", o nome de antes de 2026-12-26
    assert all(is_older(first, second) for first, second in zip(order, order[1:]))


def test_entre_lancar_uma_versao_e_abrir_a_seguinte(tree):
    """Com as duas iguais, "~" poria o pacote antes da versão já lançada."""
    write_versions(tree, "1.2.0", "1.2.0")
    git(tree, "switch", "-q", "-c", "local_dev")
    git(tree, "add", ".")
    sha = commit(tree)
    assert version(tree) == f"1.2.0+local.dev.2.{sha}"
    assert is_older("1.2.0", version(tree)) and is_older(version(tree), "1.2.1")


def test_mudanca_por_commitar_aparece(tree):
    (tree / "src/novo.py").write_text("", encoding="utf-8")
    assert version(tree).endswith(".dirty") and version(tree).startswith("1.2.0~main.")


def test_programa_do_pacote_mostra_a_versao_do_pacote(tmp_path):
    """Num checkout de uma branch, o .deb e o programa dentro dele dizem o mesmo nome; `src/` não muda."""
    tree = tmp_path / "checkout"
    for name in ("src", "debian", "po", "tools"):
        shutil.copytree(ROOT / name, tree / name, ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copy2(ROOT / "README.md", tree / "README.md")
    git(tree, "init", "-q", "-b", "feature/sons")
    git(tree, "add", ".")
    commit(tree)
    expected = version(tree)
    assert "sons.1." in expected
    deb = tmp_path / "fastpad.deb"
    subprocess.run([str(tree / "tools/build-deb.sh"), str(deb)], check=True, capture_output=True, env=ENV)
    field = subprocess.run(["dpkg-deb", "-f", str(deb), "Version"], check=True, capture_output=True, text=True).stdout
    assert field.strip() == expected.replace("-", "~", 1)
    subprocess.run(["dpkg-deb", "-x", str(deb), str(tmp_path / "raiz")], check=True)
    out = subprocess.run([sys.executable, str(tmp_path / "raiz/usr/lib/fastpad/monitor_main.py"), "--version"],
                         check=True, capture_output=True, text=True,
                         env=dict(ENV, PYTHONDONTWRITEBYTECODE="1")).stdout
    assert expected in out
    assert git(tree, "status", "--porcelain") == ""
