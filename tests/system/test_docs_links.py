"""Os documentos em uso estão num arquivo só, em inglês, e os links de cada um levam a um lugar que existe.

Links relativos e âncoras (`arquivo.md#titulo`) precisam existir. Os documentos internos entram na conferência na árvore
de trabalho; na exportação eles não existem, e só os públicos são conferidos. Os diários e as auditorias fechados ficam
de fora: são história, não mudam, e apontam para nomes que já saíram.

Confere também o que os documentos repetem do código e ficaria velho em silêncio: todo módulo de `src/` está no
`overview.md`, toda chave do `config.json` está na referência, e todo arquivo do projeto citado entre crases existe.
"""
from __future__ import annotations

import re
import unicodedata
from pathlib import Path

import pytest

from config import schema

ROOT = Path(__file__).resolve().parents[2]
SINGLE = ("README.md", "CHANGELOG.md", "CONTRIBUTING.md", "dev/README.md", "docs/README.md", "CLAUDE.md", "AGENTS.md",
          "docs/versions/TEMPLATE.md")
FOLDERS = ("docs/architecture", "docs/testing", "docs/user", "docs/features", "docs/guidelines", "docs/working",
           "docs/todo", "docs/problems", ".agents/skills")

LINK = re.compile(r"(?<!!)\[([^\]]*)\]\(([^)\s]+)\)")
HEADING = re.compile(r"^#{1,6}\s+(.+?)\s*#*\s*$", re.M)
FENCE = re.compile(r"^```.*?^```", re.M | re.S)


def live_docs(root: Path = ROOT) -> list[str]:
    names = {name for name in SINGLE if (root / name).is_file()}
    for folder in FOLDERS:
        names |= {path.relative_to(root).as_posix() for path in (root / folder).rglob("*.md")}
    return sorted(names)


def slug(heading: str) -> str:
    """A âncora que o GitHub dá a um título."""
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", heading).strip().lower()
    text = "".join(ch for ch in text if ch in " -_" or unicodedata.category(ch)[0] in "LN")
    return text.replace(" ", "-")


def anchors(text: str) -> set[str]:
    found, seen = set(), {}
    for heading in HEADING.findall(FENCE.sub("", text)):
        base = slug(heading)
        count = seen.get(base, 0)
        seen[base] = count + 1
        found.add(base if count == 0 else f"{base}-{count}")
    return found


def links(text: str):
    """(rótulo, destino) de cada link de um documento, fora dos blocos de código."""
    return LINK.findall(FENCE.sub("", text))


def link_problems(root: Path, name: str) -> list[str]:
    found = []
    for _label, target in links((root / name).read_text(encoding="utf-8")):
        if "://" in target or target.startswith("mailto:"):
            continue
        path, _, anchor = target.partition("#")
        resolved = (root / Path(name).parent / path).resolve() if path else root / name
        if not resolved.exists():
            found.append(f"{name}: link para {target}, que não existe")
        elif anchor and resolved.suffix == ".md":
            if anchor not in anchors(resolved.read_text(encoding="utf-8")):
                found.append(f"{name}: âncora #{anchor} não existe em {path or name}")
    return found


# Arquivo citado entre crases: um caminho do projeto, ou de dentro de `src/`, como nos documentos da arquitetura.
CITED = re.compile(r"`([\w.-]+(?:/[\w.-]+)+\.(?:py|sh|md|css|json|po|toml|ini))`")
PROJECT_FOLDERS = ("src", "tools", "tests", "docs", "dev", "debian", "po")
# Citados de propósito sem existir na `local_dev`: arquivo -> motivo. Sai daqui quando passar a existir.
EXPECTED_MISSING = {
    "dev/local-defaults.json": "fora do git, opcional",
}
# Contam o passado (`CHANGELOG`, diário) ou a tabela de nomes antigos: podem citar o que já saiu.
HISTORY = re.compile(r"^(CHANGELOG\.md|docs/working/[^/]+/(diary|for-local-dev|status)\.md|docs/problems/.+)$")


def missing_files(root: Path, name: str) -> list[str]:
    source = root / "src"
    inside = {path.name for path in source.iterdir() if path.is_dir()} if source.is_dir() else set()
    text = FENCE.sub("", (root / name).read_text(encoding="utf-8")).partition("\n## Old names")[0]
    found = []
    for cited in sorted(set(CITED.findall(text))):
        if "X.Y.Z" in cited:         # modelo de nome, não um arquivo
            continue
        first = cited.split("/")[0]
        places = [root] * (first in PROJECT_FOLDERS) + [source] * (first in inside)
        if places and cited not in EXPECTED_MISSING and not any((place / cited).exists() for place in places):
            found.append(f"{name}: cita {cited}, que não existe")
    return found


def modules_missing_in(overview: str, source: Path) -> list[str]:
    """Módulos sem lugar na tabela: nem o caminho inteiro, nem o nome na linha da pasta deles."""
    rows = [line.split("|", 2)[1:] for line in overview.splitlines() if line.startswith("| `")]
    found = []
    for path in sorted(source.rglob("*.py")):
        name = path.relative_to(source).as_posix()
        if path.name == "__init__.py":
            continue
        if not any(f"`{name}`" in first or any(
                name.startswith(folder) and f"`{name.removeprefix(folder)}`" in rest
                or name.startswith(folder) and f"`{Path(name).parent.name}/`" in rest and f"`{path.name}`" in rest
                for folder in re.findall(r"`([\w/]+/)`", first)) for first, rest in rows):
            found.append(name)
    return found


def config_keys_in(reference: str) -> set[str]:
    """Chaves da primeira coluna da tabela do `config.json`; uma linha pode ter mais de uma."""
    section = reference.partition("\n## `config.json`\n")[2].partition("\n## ")[0]
    return {key for line in section.splitlines() if line.startswith("| `") for key in re.findall(r"`(\w+)`", line.split("|")[1])}


DOCS = live_docs()


def test_a_lista_de_documentos_nao_esta_vazia():
    assert {"README.md", "CHANGELOG.md", "docs/README.md", "docs/user/reference.md", "docs/features/README.md"} <= set(DOCS)


def test_nenhum_documento_tem_par_em_outro_idioma():
    assert [name for name in DOCS if name.endswith((".en.md", ".pt.md", ".pt_BR.md"))] == []


@pytest.mark.parametrize("name", DOCS)
def test_links_levam_a_um_lugar_que_existe(name):
    assert link_problems(ROOT, name) == []


@pytest.mark.parametrize("name", [name for name in DOCS if not HISTORY.match(name)])
def test_arquivos_citados_existem(name):
    if not (ROOT / "docs/working").is_dir():
        pytest.skip("na exportação faltam os arquivos internos")
    assert missing_files(ROOT, name) == []


def test_excecao_so_vale_enquanto_o_arquivo_nao_existe():
    assert [name for name in EXPECTED_MISSING if name.startswith("tools/") and (ROOT / name).exists()] == []


def test_todo_modulo_esta_no_mapa_da_arquitetura():
    overview = (ROOT / "docs/architecture/overview.md").read_text(encoding="utf-8")
    assert modules_missing_in(overview, ROOT / "src") == []


def test_a_referencia_tem_as_chaves_do_config_json_e_so_elas():
    reference = (ROOT / "docs/user/reference.md").read_text(encoding="utf-8")
    assert config_keys_in(reference) == set(schema.defaults())


def test_leitura_das_chaves_da_referencia():
    text = "| `out` | x |\n\n## `config.json`\n\n| Key | T |\n|---|---|\n| `a`, `b` | `c` |\n\n## Files\n\n| `d` | x |\n"
    assert config_keys_in(text) == {"a", "b"}


def test_conferencia_acha_arquivo_e_modulo_esquecidos(tmp_path):
    for name in ("src/ui/a.py", "src/ui/deep/b.py", "src/ui/lost.py", "src/top.py", "src/ui/__init__.py", "tools/t.py"):
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text("", encoding="utf-8")
    (tmp_path / "README.md").write_text(
        "`tools/t.py` `ui/a.py` `ui/gone.py` `tools/gone.sh` `other/x.py` `docs/versions/X.Y.Z.md`\n\n## Old names\n\n`docs/old.md`\n", encoding="utf-8")
    assert missing_files(tmp_path, "README.md") == [
        "README.md: cita tools/gone.sh, que não existe", "README.md: cita ui/gone.py, que não existe"]
    overview = "| `top.py` | x |\n| `ui/` | `a.py`; `deep/` has `b.py` |\n\nlost.py\n"
    assert modules_missing_in(overview, tmp_path / "src") == ["ui/lost.py"]


def test_conferencia_acha_link_e_ancora_errados(tmp_path):
    """O verificador é provado numa árvore sintética com um erro de cada tipo."""
    files = {
        "README.md": "# A\n\n[see](docs/user/guide.md#missing) [x](gone.md) [web](https://example.org/a.md)\n",
        "docs/user/guide.md": "# Guide\n\n## Title `config.json`\n\n[ok](#title-configjson) [up](../../README.md#a)\n",
    }
    for name, text in files.items():
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text(text, encoding="utf-8")
    assert live_docs(tmp_path) == sorted(files)
    found = link_problems(tmp_path, "README.md")
    assert len(found) == 2 and "âncora #missing" in found[0] and "gone.md, que não existe" in found[1]
    assert link_problems(tmp_path, "docs/user/guide.md") == []
