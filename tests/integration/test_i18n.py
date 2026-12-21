"""Beta.12: `src/i18n.py` escolhe o idioma pelo sistema e funciona sem o `.mo` (inglês).

Cada caso roda num processo próprio: o idioma é lido uma vez, na importação, como no programa.
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import translations  # noqa: E402

LANGUAGE_VARS = ("LANGUAGE", "LC_ALL", "LC_MESSAGES", "LANG", "FASTPAD_LOCALE_DIR")


@pytest.fixture
def locale(tmp_path) -> Path:
    po_dir = tmp_path / "po"
    po_dir.mkdir()
    translations.write_po(po_dir / "pt_BR.po", "pt_BR", {"Save": translations.Message("Save")}, {"Save": "Salvar"})
    translations.compile_all(tmp_path / "locale", po_dir)
    return tmp_path / "locale"


def translate(text: str, **env: str) -> str:
    clean = {key: value for key, value in os.environ.items() if key not in LANGUAGE_VARS}
    code = f"import i18n; print(i18n._({text!r}))"
    result = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True,
                            env=dict(clean, PYTHONPATH=str(ROOT / "src"), PYTHONDONTWRITEBYTECODE="1", **env))
    assert result.returncode == 0, result.stderr
    return result.stdout.rstrip("\n")


@pytest.mark.parametrize("env", [{"LANGUAGE": "pt_BR"}, {"LANG": "pt_BR.UTF-8"}, {"LC_ALL": "pt_BR.UTF-8"},
                                 {"LANGUAGE": "pt_BR:pt:en", "LANG": "pt_BR.UTF-8"}])
def test_sistema_em_portugues_mostra_o_portugues(locale, env):
    assert translate("Save", FASTPAD_LOCALE_DIR=str(locale), **env) == "Salvar"


@pytest.mark.parametrize("env", [{"LANGUAGE": "en"}, {"LANG": "en_US.UTF-8"}, {"LANG": "de_DE.UTF-8"},
                                 {"LANG": "C"}, {}])
def test_outro_idioma_mostra_o_ingles_do_codigo(locale, env):
    assert translate("Save", FASTPAD_LOCALE_DIR=str(locale), **env) == "Save"


def test_sem_mo_o_programa_funciona_em_ingles(tmp_path):
    """A pasta de traduções vazia (ou um código-fonte sem build): nada quebra, o texto sai em inglês."""
    assert translate("Save", FASTPAD_LOCALE_DIR=str(tmp_path), LANGUAGE="pt_BR") == "Save"
    assert translate("Save", FASTPAD_LOCALE_DIR=str(tmp_path / "nao-existe"), LANGUAGE="pt_BR") == "Save"


def test_mensagem_sem_traducao_sai_em_ingles(locale):
    assert translate("Not in the file", FASTPAD_LOCALE_DIR=str(locale), LANGUAGE="pt_BR") == "Not in the file"


def test_instalado_procura_ao_lado_do_codigo():
    import paths
    saved = os.environ.pop("FASTPAD_LOCALE_DIR", None)
    try:
        assert paths.locale_dir() == paths.APP_ROOT / "locale"
    finally:
        if saved is not None:
            os.environ["FASTPAD_LOCALE_DIR"] = saved


def test_os_testes_rodam_em_portugues_com_a_traducao_do_codigo_fonte():
    """A suíte confere as telas como o desenvolvedor as vê (tests/conftest.py, item 5)."""
    assert os.environ["LANGUAGE"] == "pt_BR"
    locale_dir = Path(os.environ["FASTPAD_LOCALE_DIR"])
    assert (locale_dir / "pt_BR/LC_MESSAGES/fastpad.mo").is_file()


# --- beta.15: o idioma escolhido nas configurações ---------------------------------------------------------------
def translate_with(language: str, text: str, **env: str) -> str:
    clean = {key: value for key, value in os.environ.items() if key not in LANGUAGE_VARS}
    code = f"import i18n; i18n.set_language({language!r}); print(i18n.current_language(), i18n._({text!r}))"
    result = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True,
                            env=dict(clean, PYTHONPATH=str(ROOT / "src"), PYTHONDONTWRITEBYTECODE="1", **env))
    assert result.returncode == 0, result.stderr
    return result.stdout.rstrip("\n")


@pytest.mark.parametrize("system", ["en_US.UTF-8", "de_DE.UTF-8", "C"])
def test_portugues_escolhido_vale_com_o_sistema_em_outro_idioma(locale, system):
    assert translate_with("pt_BR", "Save", FASTPAD_LOCALE_DIR=str(locale), LANG=system) == "pt_BR Salvar"


def test_ingles_escolhido_vale_com_o_sistema_em_portugues(locale):
    assert translate_with("en", "Save", FASTPAD_LOCALE_DIR=str(locale), LANGUAGE="pt_BR") == "en Save"


@pytest.mark.parametrize("language", ["system", "fr", ""])
def test_sistema_ou_desconhecido_segue_o_sistema(locale, language):
    env = dict(FASTPAD_LOCALE_DIR=str(locale))
    assert translate_with(language, "Save", LANGUAGE="pt_BR", **env) == "system Salvar"
    assert translate_with(language, "Save", LANGUAGE="en", **env) == "system Save"


def test_escolher_o_idioma_nao_muda_o_ambiente(locale):
    """Os aplicativos abertos pelo Launcher herdam o ambiente: continuam no idioma do sistema."""
    clean = {key: value for key, value in os.environ.items() if key not in LANGUAGE_VARS}
    code = "import os, i18n; i18n.set_language('en'); print(os.environ.get('LANGUAGE'), os.environ.get('LANG'))"
    result = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True,
                            env=dict(clean, PYTHONPATH=str(ROOT / "src"), LANGUAGE="pt_BR", LANG="pt_BR.UTF-8",
                                     FASTPAD_LOCALE_DIR=str(locale)))
    assert result.stdout.split() == ["pt_BR", "pt_BR.UTF-8"]
