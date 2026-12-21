"""Beta.12: `tools/translations.py` e o arquivo de tradução `po/pt_BR.po`.

O código tem os textos em inglês, dentro de `_()`; `po/pt_BR.po` tem o português. Aqui: o arquivo cobre todas as
mensagens do código (nenhuma sem tradução, nenhuma sobrando, os mesmos marcadores), e a ferramenta lê, grava e
compila o formato do gettext.
"""
from __future__ import annotations

import gettext
import io
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import translations  # noqa: E402

PO = ROOT / "po" / "pt_BR.po"


# --- o arquivo de português cobre o código ------------------------------------------------------------------------
def test_po_pt_br_traduz_toda_mensagem_do_codigo_e_nenhuma_a_mais():
    messages = translations.source_messages()
    assert len(messages) > 250, len(messages)        # a varredura achou o código traduzido (283 na beta.12)
    assert translations.problems(messages, translations.read_po(PO)) == []


def test_so_o_portugues_por_enquanto():
    assert translations.languages() == ["pt_BR"]


def test_check_da_linha_de_comando_passa():
    result = subprocess.run([sys.executable, str(ROOT / "tools/translations.py"), "check"],
                            capture_output=True, text=True)
    assert result.returncode == 0, result.stdout + result.stderr


# --- a ferramenta -------------------------------------------------------------------------------------------------
def write_src(tmp_path: Path, files: dict[str, str]) -> Path:
    src = tmp_path / "src"
    for rel, code in files.items():
        path = src / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(textwrap.dedent(code), encoding="utf-8")
    return src


def test_acha_as_mensagens_na_ordem_e_com_os_arquivos(tmp_path):
    src = write_src(tmp_path, {
        "a.py": 'from i18n import _\nX = _("Save")\nY = _("Open {name}").format(name=1)\nZ = _("Save")\n',
        "ui/b.py": 'from i18n import _\nW = _("Save")\nLOG = "Not translated"\n',
    })
    messages = translations.source_messages(src)
    assert list(messages) == ["Save", "Open {name}"]
    assert messages["Save"].places == ["src/a.py", "src/ui/b.py"]


@pytest.mark.parametrize("call", ['_(f"Open {x}")', "_(name)", '_("a" + b)', '_("")', '_("x", "y")'])
def test_recusa_mensagem_que_nao_e_um_texto_literal(tmp_path, call):
    src = write_src(tmp_path, {"a.py": f"from i18n import _\nX = {call}\n"})
    with pytest.raises(translations.SourceError, match="a.py:2"):
        translations.source_messages(src)


def test_aponta_o_que_falta_o_que_sobra_e_marcador_diferente():
    messages = {text: translations.Message(text) for text in ("Save", "Open {name}", "Close")}
    found = translations.problems(messages, {"": "cabeçalho", "Save": "Salvar", "Open {name}": "Abrir {nome}",
                                             "Old": "Velho"})
    assert found == ["marcadores diferentes: 'Open {name}' -> 'Abrir {nome}'", "sem tradução: 'Close'",
                     "não usada pelo código: 'Old'"]


def test_grava_e_le_de_volta_aspas_quebras_de_linha_e_acentos(tmp_path):
    texts = {"Save": "Salvar", 'Say "hi"\\ok': 'Diga "oi"\\ok', "Line one\nLine two": "Linha um\nLinha dois",
             "Tab\there": "Tab\taqui", "Open {name}": "Abrir {name}", "End\n": "Fim\n"}
    messages = {text: translations.Message(text, ["src/a.py"]) for text in texts}
    path = tmp_path / "pt_BR.po"
    translations.write_po(path, "pt_BR", messages, texts)
    read = translations.read_po(path)
    assert {key: value for key, value in read.items() if key} == texts
    assert "Language: pt_BR" in read[""]
    assert "#, python-brace-format" in path.read_text(encoding="utf-8")


def test_atualizar_guarda_as_traducoes_e_deixa_vazia_a_mensagem_nova(tmp_path):
    path = tmp_path / "pt_BR.po"
    translations.write_po(path, "pt_BR", {"Save": translations.Message("Save")}, {"Save": "Salvar"})
    messages = {text: translations.Message(text) for text in ("Save", "Close")}
    translations.write_po(path, "pt_BR", messages, translations.read_po(path))
    assert translations.read_po(path) == {"": translations.HEADERS["pt_BR"], "Save": "Salvar", "Close": ""}


def test_mo_compilado_e_lido_pelo_gettext_do_python(tmp_path):
    po_dir = tmp_path / "po"
    po_dir.mkdir()
    texts = {"Save": "Salvar", "Open {name}": "Abrir {name}", "Two\nlines": "Duas\nlinhas", "Missing": ""}
    translations.write_po(po_dir / "pt_BR.po", "pt_BR",
                          {text: translations.Message(text) for text in texts}, texts)
    [mo] = translations.compile_all(tmp_path / "locale", po_dir)
    assert mo == tmp_path / "locale/pt_BR/LC_MESSAGES/fastpad.mo"
    catalog = gettext.GNUTranslations(io.BytesIO(mo.read_bytes()))
    assert catalog.gettext("Save") == "Salvar"
    assert catalog.gettext("Open {name}") == "Abrir {name}"
    assert catalog.gettext("Two\nlines") == "Duas\nlinhas"
    assert catalog.gettext("Missing") == "Missing"          # sem tradução: o texto do código
    assert catalog.info()["language"] == "pt_BR"
