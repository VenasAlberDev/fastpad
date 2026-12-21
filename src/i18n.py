"""Tradução dos textos de interface (gettext). O código está em inglês; `po/pt_BR.po` tem o português.

O idioma vem do sistema (LANGUAGE, LC_ALL, LC_MESSAGES, LANG) até o programa aplicar o da configuração com
`set_language`, no começo do `main()`, antes de importar as telas: os textos fixos dos módulos são traduzidos quando
eles são importados. Sem o `.mo` do idioma, o texto sai em inglês. Os logs não passam por aqui: ficam em inglês.
"""
from __future__ import annotations

import gettext

from paths import locale_dir

DOMAIN = "fastpad"

_translation = gettext.translation(DOMAIN, localedir=str(locale_dir()), fallback=True)
_language = "system"


def set_language(code: str) -> None:
    """Aplica o idioma escolhido: "system" (o do sistema), "pt_BR" ou "en". Vale para o que for traduzido depois;
    código desconhecido vale o do sistema. Não mexe no ambiente: os aplicativos abertos seguem o idioma do sistema."""
    global _translation, _language
    if code == "en":
        _translation, _language = gettext.NullTranslations(), code
    elif code == "pt_BR":
        _translation = gettext.translation(DOMAIN, localedir=str(locale_dir()), languages=[code], fallback=True)
        _language = code
    else:
        _translation = gettext.translation(DOMAIN, localedir=str(locale_dir()), fallback=True)
        _language = "system"


def current_language() -> str:
    """O idioma aplicado por `set_language` ("system" se nenhum foi aplicado)."""
    return _language


def _(message: str) -> str:
    """O texto no idioma do sistema (o próprio texto, em inglês, se não houver tradução)."""
    return _translation.gettext(message)


# Textos do próprio argparse que podem aparecer na ajuda (--help) e nos erros de opção dos dois programas. O Python do
# sistema não os traduz para pt_BR (o argparse usa o domínio padrão do gettext); listados aqui, entram no
# po/pt_BR.po e passam por esta tradução depois de translate_argparse().
ARGPARSE_TEXTS = (
    _("usage: "),
    _("options"),
    _("show this help message and exit"),
    _("show program's version number and exit"),
    _("%(prog)s: error: %(message)s\n"),
    _("unrecognized arguments: %s"),
    _("argument %(argument_name)s: %(message)s"),
    _("expected one argument"),
    _("invalid choice: %(value)r (choose from %(choices)s)"),
    _("invalid %(type)s value: %(value)r"),
    _("ambiguous option: %(option)s could match %(matches)s"),
    _("ignored explicit argument %r"),
)


def translate_argparse() -> None:
    """Faz o argparse traduzir os textos dele por aqui. Chamar antes de criar o ArgumentParser: os títulos das seções
    e a ajuda do -h são traduzidos na criação."""
    import argparse

    argparse._ = _
    argparse.ngettext = lambda singular, plural, count: _translation.ngettext(singular, plural, count)
