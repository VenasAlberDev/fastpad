"""1.0.0-beta.2: o ZIP do código-fonte tem só os arquivos do git e a linha de comando é segura.

Antes o `tools/build-source-zip.py` varria a pasta inteira (entravam `.claude/`, `imagens_claude/` (hoje dentro dela) e
outros `*.zip` da raiz) e tratava `--help` como nome do arquivo de saída, criando um ZIP chamado
`--help`.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "tools/build-source-zip.py"
IN_GIT = (ROOT / ".git").exists() and shutil.which("git") is not None
needs_git = pytest.mark.skipif(not IN_GIT, reason="fora de um checkout git (ex.: árvore extraída do ZIP)")


def git_files() -> set[str]:
    out = subprocess.run(["git", "-C", str(ROOT), "ls-files", "-z"], check=True,
                         capture_output=True, text=True).stdout
    return {name for name in out.split("\0") if name and (ROOT / name).is_file()}


def build(tmp_path: Path) -> set[str]:
    output = tmp_path / "src.zip"
    subprocess.run([sys.executable, str(SCRIPT), str(output)], check=True, capture_output=True,
                   env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"))
    with zipfile.ZipFile(output) as archive:
        return {name.split("/", 1)[1] for name in archive.namelist()}


@needs_git
def test_zip_tem_exatamente_os_arquivos_do_git(tmp_path):
    names = build(tmp_path)
    assert names == git_files()


@needs_git
def test_zip_sem_lixo_local(tmp_path):
    for name in build(tmp_path):
        assert not name.startswith((".claude/", "imagens_claude/", ".git/")), name
        assert not name.endswith((".zip", ".deb", ".pyc")), name
        assert "__pycache__" not in name, name


def test_help_nao_cria_arquivo(tmp_path):
    result = subprocess.run([sys.executable, str(SCRIPT), "--help"], cwd=tmp_path,
                            capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    assert "usage" in result.stdout.lower()
    assert list(tmp_path.iterdir()) == []


def test_sem_argumento_falha_sem_criar_arquivo(tmp_path):
    result = subprocess.run([sys.executable, str(SCRIPT)], cwd=tmp_path, capture_output=True, text=True)
    assert result.returncode == 2
    assert list(tmp_path.iterdir()) == []


def test_lista_de_executaveis_so_tem_arquivos_que_existem():
    # `preinst` e `config` estavam na lista sem existir no repositório.
    import importlib.util
    spec = importlib.util.spec_from_file_location("build_source_zip", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    for rel in module.EXECUTABLES:
        assert (ROOT / rel).is_file(), rel


def test_fora_do_git_usa_a_pasta_filtrada(tmp_path):
    """Code review: numa árvore extraída do ZIP (sem .git) o script quebrava."""
    tree = tmp_path / "extraido"
    shutil.copytree(ROOT, tree, ignore=shutil.ignore_patterns(".git", ".claude", "imagens_claude", "worktrees",
                                                              "__pycache__", "*.zip", "*.deb"))
    (tree / ".claude").mkdir()
    (tree / ".claude" / "settings.local.json").write_text("{}", encoding="utf-8")
    (tree / ".claude" / "imagens_claude").mkdir(parents=True, exist_ok=True)
    (tree / ".claude" / "imagens_claude" / "x.png").write_bytes(b"png")
    (tree / "antigo.zip").write_bytes(b"zip")
    output = tmp_path / "src.zip"
    result = subprocess.run([sys.executable, str(tree / "tools/build-source-zip.py"), str(output)],
                            cwd=tmp_path, capture_output=True, text=True,
                            env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1", GIT_CEILING_DIRECTORIES=str(tmp_path)))
    assert result.returncode == 0, result.stderr
    with zipfile.ZipFile(output) as archive:
        names = {name.split("/", 1)[1] for name in archive.namelist()}
    assert "install.sh" in names and "src/config_main.py" in names
    for name in names:
        assert not name.startswith((".claude/", "imagens_claude/")), name
        assert not name.endswith(".zip"), name
