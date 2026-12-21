"""Os documentos públicos existem em português e em inglês, e os links de cada um levam a um lugar que existe.

Cada `NOME.md` público tem um `NOME.en.md` ao lado (e vice-versa). O inglês abre com o link `[Português](...)` e o
português com `[English](...)`, um para o outro; fora essa linha, um documento inglês aponta para os documentos
ingleses, e o português para os portugueses. Links relativos e âncoras (`arquivo.md#titulo`) precisam existir.

O `docs/README.md` da árvore de trabalho é o índice interno e não tem par; na exportação, o exportador gera os dois
(`tools/export-public.py`), e então o par é conferido como os outros.
"""
from __future__ import annotations

import re
import unicodedata
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
ROOT_DOCS = ("README.md", "CHANGELOG.md", "CONTRIBUTING.md", "dev/README.md")
DOC_DIRS = ("docs/architecture", "docs/testing", "docs/user", "docs/features")
# Gerado só na exportação; na árvore de trabalho, o índice interno fica no lugar do português.
GENERATED_INDEX = "docs/README.en.md"

LINK = re.compile(r"(?<!!)\[([^\]]*)\]\(([^)\s]+)\)")
HEADING = re.compile(r"^#{1,6}\s+(.+?)\s*#*\s*$", re.M)
FENCE = re.compile(r"^```.*?^```", re.M | re.S)


def is_english(name: str) -> bool:
    return name.endswith(".en.md")


def pair_of(name: str) -> str:
    return name[: -len(".en.md")] + ".md" if is_english(name) else name[: -len(".md")] + ".en.md"


def public_docs(root: Path = ROOT) -> list[str]:
    names = {name for name in ROOT_DOCS if (root / name).is_file()}
    names |= {pair_of(name) for name in list(names) if (root / pair_of(name)).is_file()}
    for folder in DOC_DIRS:
        names |= {path.relative_to(root).as_posix() for path in (root / folder).rglob("*.md")}
    if (root / GENERATED_INDEX).is_file():
        names |= {GENERATED_INDEX, pair_of(GENERATED_INDEX)}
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
    text = (root / name).read_text(encoding="utf-8")
    switch = "Português" if is_english(name) else "English"
    found = []
    for label, target in links(text):
        if "://" in target or target.startswith("mailto:"):
            continue
        path, _, anchor = target.partition("#")
        rel = Path(name).parent / path if path else Path(name)
        resolved = Path(*[part for part in (root / rel).resolve().relative_to(root.resolve()).parts])
        rel_name = resolved.as_posix()
        exists = (root / resolved).exists() or (rel_name == GENERATED_INDEX and (root / "docs/README.md").is_file())
        if not exists:
            found.append(f"{name}: link para {target}, que não existe")
            continue
        if rel_name.endswith(".md") and rel_name in public_docs(root) and label != switch:
            if is_english(name) != is_english(rel_name) and rel_name != "LICENSE":
                found.append(f"{name}: link para {target}, no outro idioma")
        if anchor and rel_name.endswith(".md") and (root / resolved).is_file():
            if anchor not in anchors((root / resolved).read_text(encoding="utf-8")):
                found.append(f"{name}: âncora #{anchor} não existe em {rel_name}")
    return found


def switch_problems(root: Path, name: str) -> list[str]:
    text = (root / name).read_text(encoding="utf-8")
    label = "Português" if is_english(name) else "English"
    expected = Path(pair_of(name)).name
    if (label, expected) not in links(text):
        return [f"{name}: falta o link [{label}]({expected}) no começo"]
    return []


DOCS = public_docs()


def test_a_lista_de_documentos_publicos_nao_esta_vazia():
    assert "CHANGELOG.en.md" in DOCS and "docs/user/referencia.en.md" in DOCS and "docs/features/README.md" in DOCS
    assert "docs/README.md" not in DOCS or (ROOT / GENERATED_INDEX).is_file()


@pytest.mark.parametrize("name", DOCS)
def test_cada_documento_tem_o_par_no_outro_idioma(name):
    assert (ROOT / pair_of(name)).is_file(), f"{name} sem {pair_of(name)}"


@pytest.mark.parametrize("name", DOCS)
def test_cada_documento_aponta_o_outro_idioma(name):
    if name == "docs/README.md" and not (ROOT / GENERATED_INDEX).is_file():
        pytest.skip("índice interno")
    assert switch_problems(ROOT, name) == []


@pytest.mark.parametrize("name", DOCS)
def test_links_levam_a_um_lugar_que_existe_no_mesmo_idioma(name):
    assert link_problems(ROOT, name) == []


def test_changelog_ingles_tem_as_mesmas_versoes():
    pattern = re.compile(r"^## \[?([0-9][^\s\]]*)", re.M)
    pt = pattern.findall((ROOT / "CHANGELOG.md").read_text(encoding="utf-8"))
    en = pattern.findall((ROOT / "CHANGELOG.en.md").read_text(encoding="utf-8"))
    assert pt == en


def test_conferencia_acha_par_link_e_ancora_errados(tmp_path):
    """O verificador é provado numa árvore sintética com um erro de cada tipo."""
    files = {
        "README.md": "# A\n\n[English](README.en.md)\n\n[ver](docs/user/guia.md#nao-existe) [en](docs/user/guia.en.md)\n",
        "README.en.md": "# A\n\n[Português](README.md)\n\n[guide](docs/user/guia.md) [x](falta.md)\n",
        "docs/user/guia.md": "# Guia\n\n## Título `config.json`\n\n[English](guia.en.md) [ok](#título-configjson)\n",
        "docs/user/guia.en.md": "# Guide\n\nsem o link de volta\n",
        "docs/user/so.md": "# Só\n",
    }
    for name, text in files.items():
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text(text, encoding="utf-8")
    docs = public_docs(tmp_path)
    assert [name for name in docs if not (tmp_path / pair_of(name)).is_file()] == ["docs/user/so.md"]
    assert switch_problems(tmp_path, "docs/user/guia.en.md")
    assert not switch_problems(tmp_path, "README.en.md")
    pt = link_problems(tmp_path, "README.md")
    assert any("âncora #nao-existe" in item for item in pt) and any("guia.en.md, no outro idioma" in item for item in pt)
    en = link_problems(tmp_path, "README.en.md")
    assert any("falta.md, que não existe" in item for item in en)
    assert any("guia.md, no outro idioma" in item for item in en)
    assert link_problems(tmp_path, "docs/user/guia.md") == []
