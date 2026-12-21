"""Folhas de estilo do tema: carregam sem erro do parser do GTK e a tela abre mesmo se o arquivo falhar."""
from __future__ import annotations

import re

import pytest

import gui_support

gui_support.bootstrap()

import paths  # noqa: E402
from ui.common import theme  # noqa: E402
from ui.gtk import Gdk, Gtk  # noqa: E402

SHEETS = sorted((gui_support.SRC / "resources/themes/default").glob("*.css"))


def parse_errors(load) -> list[str]:
    provider, errors = Gtk.CssProvider(), []
    provider.connect("parsing-error", lambda _p, _section, error: errors.append(error.message))
    try:
        load(provider)
    except Exception as exc:
        errors.append(str(exc))
    return errors


@pytest.mark.parametrize("path", SHEETS, ids=lambda path: path.stem)
def test_folha_carrega_sem_erro_do_parser(path):
    assert parse_errors(lambda provider: provider.load_from_path(str(path))) == []


@pytest.mark.parametrize("path", SHEETS, ids=lambda path: path.stem)
def test_toda_cor_nomeada_existe_e_e_usada(path):
    """Nome de cor errado não é erro de parser: o GTK só ignora a regra ao desenhar."""
    css = path.read_text(encoding="utf-8")
    defined = re.findall(r"@define-color (\w+)", css)
    used = set(re.findall(r"@(\w+)", re.sub(r"@define-color [^;]+;", "", css)))
    assert len(defined) == len(set(defined))
    assert set(defined) == used


@pytest.mark.parametrize("sheet", sorted(theme.CONTINGENCY))
def test_contingencia_carrega_sem_erro_do_parser(sheet):
    assert parse_errors(lambda provider: provider.load_from_data(theme.CONTINGENCY[sheet].encode())) == []


@pytest.mark.parametrize("content", [None, "window { color: ; }"], ids=["ausente", "com erro"])
@pytest.mark.parametrize("sheet", sorted(theme.CONTINGENCY))
def test_arquivo_com_problema_usa_a_contingencia_e_registra(sheet, content, tmp_path, monkeypatch, caplog):
    monkeypatch.setattr(paths, "themes_dir", lambda: tmp_path)
    if content is not None:
        (tmp_path / "default").mkdir()
        (tmp_path / "default" / f"{sheet}.css").write_text(content, encoding="utf-8")
    provider = theme.load(sheet)
    expected = Gtk.CssProvider()
    expected.load_from_data(theme.CONTINGENCY[sheet].encode())
    assert provider.to_string() == expected.to_string()
    assert f"{sheet}.css" in caplog.text


def test_folha_complementar_ausente_vira_texto_vazio(tmp_path, monkeypatch, caplog):
    monkeypatch.setattr(paths, "themes_dir", lambda: tmp_path)
    assert theme.sheet_text("launcher-card-states") == ""
    assert "launcher-card-states.css" in caplog.text


def test_folha_complementar_com_erro_nao_derruba_as_regras_geradas(tmp_path, monkeypatch, caplog):
    """Sem isto, um erro nos estados tirava de todos os cartões a cor, o contraste e o destaque da seleção."""
    monkeypatch.setattr(paths, "themes_dir", lambda: tmp_path)
    (tmp_path / "default").mkdir()
    (tmp_path / "default" / "extra.css").write_text("button.running { color: ; }} {", encoding="utf-8")
    provider = theme.load_generated("button.card-0 { color: #ffffff; }", "extra")
    assert "card-0" in provider.to_string()
    assert "extra.css" in caplog.text
    (tmp_path / "default" / "extra.css").write_text("button.running { color: #000000; }", encoding="utf-8")
    both = theme.load_generated("button.card-0 { color: #ffffff; }", "extra").to_string()
    assert "card-0" in both and "running" in both


# --- toda superfície segue o tema -----------------------------------------------------------------------
# O texto claro vale para qualquer rótulo; se o fundo de um tipo de janela ficar por conta do tema do sistema
# (claro), o texto some. Um tipo novo de janela entra aqui.
def message_dialog():
    dialog = Gtk.MessageDialog(message_type=Gtk.MessageType.QUESTION, buttons=Gtk.ButtonsType.OK_CANCEL, text="Pergunta")
    dialog.format_secondary_text("Explicação")
    return dialog, dialog


def plain_dialog():
    dialog = Gtk.Dialog()
    dialog.get_content_area().add(Gtk.Label(label="Texto"))
    return dialog, dialog


def plain_window():
    window = Gtk.Window()
    window.add(Gtk.Label(label="Texto"))
    return window, window


def popover():
    window, entry = Gtk.Window(), Gtk.Entry()
    window.add(entry)
    surface = Gtk.Popover(relative_to=entry)
    surface.add(Gtk.Label(label="Texto"))
    window.show_all()
    return surface, window


def context_menu():
    menu = Gtk.Menu()
    menu.append(Gtk.MenuItem(label="Copiar"))
    return menu, menu


def labels_outside_buttons(widget):
    if isinstance(widget, Gtk.Button):
        return []
    found = [widget] if isinstance(widget, Gtk.Label) and widget.get_text() else []
    if isinstance(widget, Gtk.Container):
        widget.forall(lambda child: found.extend(labels_outside_buttons(child)))
    return found


def luminance(color):
    channels = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in (color.red, color.green, color.blue)]
    return 0.2126 * channels[0] + 0.7152 * channels[1] + 0.0722 * channels[2]


@pytest.mark.parametrize("build", [plain_window, plain_dialog, message_dialog, popover, context_menu],
                         ids=lambda build: build.__name__)
@pytest.mark.parametrize("source", ["folha", "contingencia"])
@pytest.mark.parametrize("sheet", sorted(theme.CONTINGENCY))
def test_toda_superficie_tem_fundo_escuro_e_texto_legivel(sheet, source, build):
    settings, screen = Gtk.Settings.get_default(), Gdk.Screen.get_default()
    system_theme = settings.get_property("gtk-theme-name")
    settings.set_property("gtk-theme-name", "Adwaita")      # claro, como o Mint-Y do desenvolvedor
    if source == "folha":
        provider = theme.load(sheet)
    else:
        provider = Gtk.CssProvider()
        provider.load_from_data(theme.CONTINGENCY[sheet].encode())
    Gtk.StyleContext.add_provider_for_screen(screen, provider, Gtk.STYLE_PROVIDER_PRIORITY_USER)
    surface, owner = build()
    try:
        surface.show_all()
        while Gtk.events_pending():
            Gtk.main_iteration_do(False)
        context = surface.get_style_context()
        background = context.get_background_color(context.get_state())
        assert background.alpha == 1 and luminance(background) < 0.05, background.to_string()
        labels = labels_outside_buttons(surface)
        assert labels
        for label in labels:
            style = label.get_style_context()
            contrast = (luminance(style.get_color(style.get_state())) + 0.05) / (luminance(background) + 0.05)
            assert contrast >= 4.5, f"{label.get_text()}: {contrast:.1f}"
    finally:
        owner.destroy()
        Gtk.StyleContext.remove_provider_for_screen(screen, provider)
        settings.set_property("gtk-theme-name", system_theme)
