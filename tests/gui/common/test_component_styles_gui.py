"""Aparência dos componentes do configurador, medida no GTK: o que vale para todos vale para cada um.

Cada tipo de componente aparece uma vez em `COMPONENTS`, na janela e num diálogo; tipo novo entra ali.
"""
from __future__ import annotations

import re

import pytest

import gui_support

gui_support.bootstrap()

from ui.common import theme  # noqa: E402
from ui.components.button import Button  # noqa: E402
from ui.components.check_option import CheckOption  # noqa: E402
from ui.components.dropdown import Dropdown  # noqa: E402
from ui.components.info_button import InfoButton  # noqa: E402
from ui.components.section import Section  # noqa: E402
from ui.components.slider import Slider  # noqa: E402
from ui.components.switch import Switch  # noqa: E402
from ui.components.text_field import TextField  # noqa: E402
from ui.gtk import Gdk, Gtk  # noqa: E402

State = Gtk.StateFlags
REST, FOCUS, POINTER, PRESSED = State.NORMAL, State.FOCUSED, State.PRELIGHT, State.ACTIVE
CHECKED, DISABLED, BACKGROUND = State.CHECKED, State.INSENSITIVE, State.BACKDROP
EVERY_STATE = (REST, FOCUS, POINTER, PRESSED, CHECKED, CHECKED | FOCUS, DISABLED, BACKGROUND, FOCUS | BACKGROUND)
SIZE = ("border", "padding", "margin", "min-width", "min-height", "border-radius")

COMPONENTS = {                                  # nome: (widget, classes de estilo)
    "botão": (Button, ()),
    "Ajuda e Remapear": (Button, ("settings-top-action",)),
    "função": (Button, ("keymap-key",)),
    "lista suspensa": (Dropdown, ()),
    "item da lista": (Button, ("dropdown-option",)),
    "ícone do aplicativo": (Button, ("app-icon-pick",)),
    "célula de ícone": (Button, ("icon-cell",)),
    "barra de título": (Button, ()),
    "campo de texto": (TextField, ()),
    "opção": (CheckOption, ()),
    "chave deslizante": (Switch, ()),
    "controle deslizante": (Slider, ()),
    "informação": (InfoButton, ()),
}


@pytest.fixture(params=[Gtk.Window, Gtk.Dialog], ids=["janela", "diálogo"])
def gallery(request):
    """Uma janela com um componente de cada, só com a folha do configurador por cima do tema do sistema."""
    settings, screen = Gtk.Settings.get_default(), Gdk.Screen.get_default()
    settings.set_property("gtk-theme-name", "Adwaita")
    settings.set_property("gtk-enable-animations", False)       # medir o estado pronto, não a transição do tema
    provider = theme.load("config")
    Gtk.StyleContext.add_provider_for_screen(screen, provider, Gtk.STYLE_PROVIDER_PRIORITY_USER)
    window, box, bar = request.param(), Gtk.Box(), Gtk.HeaderBar()
    window.set_titlebar(bar)
    (window.get_content_area() if isinstance(window, Gtk.Dialog) else window).add(box)
    found = {}
    for name, (kind, classes) in COMPONENTS.items():
        widget = found[name] = (Slider(100, 25, 300) if kind is Slider else kind() if kind in (TextField, Dropdown, InfoButton)
                                else kind(label=name))
        for style_class in classes:
            widget.get_style_context().add_class(style_class)
        (bar if name == "barra de título" else box).add(widget)
    window.show_all()
    yield found
    window.destroy()
    Gtk.StyleContext.remove_provider_for_screen(screen, provider)


def look(widget, state, *names):
    """Propriedades de estilo do `widget` num estado, em valores comparáveis."""
    previous = widget.get_state_flags()
    widget.set_state_flags(state, True)
    context, values = widget.get_style_context(), []
    for name in names:
        if name in ("border", "padding", "margin"):
            side = getattr(context, f"get_{name}")(state)
            values.append((side.top, side.right, side.bottom, side.left))
        else:
            value = context.get_property(name, state)
            values.append(hex_color(value) if isinstance(value, Gdk.RGBA) else value)
    widget.set_state_flags(previous, True)
    return values[0] if len(values) == 1 else tuple(values)


def hex_color(color):
    return "#" + "".join(f"{round(part * 255):02x}" for part in (color.red, color.green, color.blue))


def named(name):
    """Valor de uma cor com nome da folha."""
    css = theme.sheet_text("config")
    return re.search(rf"@define-color {name} (#\w+);", css)[1]


def test_secao_tem_o_mesmo_tamanho_acesa_e_apagada(gallery):
    """A moldura reserva a borda do foco: acender não pode empurrar o resto da tela."""
    section = Section("Seção")
    gallery["botão"].get_parent().add(section)
    context = section.get_style_context()
    off = look(section, REST, *SIZE), look(section, REST, "border-top-color", "background-color")
    context.add_class("focused")
    on = look(section, REST, *SIZE), look(section, REST, "border-top-color", "background-color")
    assert off[0] == on[0] and off[0][0] == (2, 2, 2, 2)
    assert off[1] == (named("app_section_border"), named("app_section_background"))
    assert on[1] == (named("app_section_focus_border"), named("app_section_background")), "só o contorno acende"


def test_cabecalho_de_tabela_e_igual_em_todo_estado(gallery):
    """Passar o ponteiro ou perder a janela não pode mudar a altura das linhas."""
    table = Gtk.TreeView(model=Gtk.ListStore(str))
    table.append_column(Gtk.TreeViewColumn("Nome", Gtk.CellRendererText(), text=0))
    gallery["botão"].get_parent().add(table)
    table.show_all()
    header = table.get_column(0).get_button()
    looks = {look(header, state, *SIZE, "color", "background-color", "border-bottom-color")
             for state in EVERY_STATE if not state & CHECKED}        # cabeçalho nunca fica marcado
    assert len(looks) == 1


def test_linha_de_tabela_e_azul_com_foco_cinza_em_uso_e_sem_destaque_fora_de_uso(gallery):
    table = Gtk.TreeView()
    gallery["botão"].get_parent().add(table)
    selected, fill = State.SELECTED, lambda state: look(table, state, "background-color")
    assert fill(selected | FOCUS) == named("app_row_selected")
    assert fill(selected) == fill(REST) == named("app_list_background")
    table.get_style_context().add_class("row-in-use")
    assert fill(selected) == fill(selected | BACKGROUND) == named("app_row_inactive")
    for state in (selected, selected | BACKGROUND, selected | FOCUS | BACKGROUND):
        assert look(table, state, "color", "background-color") == (named("app_text_label"), named("app_row_inactive"))


# altura mínima, margem interna e margem externa de cada um, as mesmas com foco, ponteiro, apertado ou sem a janela
MEASURES = {
    "botão": (42, (7, 14, 7, 14)),
    "Ajuda e Remapear": (38, (5, 12, 5, 12)),
    "função": (38, (5, 9, 5, 9)),
    "barra de título": (30, (0, 0, 0, 0)),
    "lista suspensa": (42, (7, 14, 7, 14)),
    "informação": (42, (7, 14, 7, 14)),
    "item da lista": (38, (6, 10, 6, 10)),
    "opção": (44, (7, 10, 7, 10)),
    "chave deslizante": (42, (7, 14, 7, 14)),
    "controle deslizante": (42, (7, 14, 7, 14)),
    "campo de texto": (40, (9, 11, 9, 11)),
}


@pytest.mark.parametrize("name", MEASURES)
def test_medidas_de_cada_tipo_nao_mudam_com_o_estado(gallery, name):
    height, padding = MEASURES[name]
    for state in (REST, FOCUS, POINTER, PRESSED, BACKGROUND, FOCUS | BACKGROUND):
        assert look(gallery[name], state, "min-height", "padding", "margin") == (height, padding, (0, 0, 0, 0)), state


def test_barra_de_titulo_e_compacta_e_o_conteudo_tem_respiro(gallery):
    button = gallery["barra de título"]
    assert look(button, REST, "min-width") == 34
    assert look(button.get_ancestor(Gtk.HeaderBar), REST, "min-height") == 36
    content = Gtk.Box()
    content.get_style_context().add_class("settings-content")
    gallery["botão"].get_parent().add(content)
    assert look(content, REST, "padding", "background-color") == ((16, 24, 16, 24), named("app_panel_background"))


def test_botao_marcado_continua_azul_em_todo_estado(gallery):
    button = gallery["botão"]
    for state in (CHECKED, CHECKED | FOCUS, CHECKED | POINTER, CHECKED | BACKGROUND, CHECKED | FOCUS | BACKGROUND):
        assert look(button, state, "background-color") == named("app_checked_background")


# --- as diferenças igualadas na beta.10 ---

def test_campo_de_texto_mostra_o_foco(gallery):
    """Diferença 1: só o cursor dizia onde se estava."""
    entry = gallery["campo de texto"]
    assert look(entry, FOCUS, "border-top-color") == named("app_focus_border")
    assert look(entry, REST, "border-top-color") != named("app_focus_border")


def test_botao_de_aviso_do_launcher_e_igual_ao_do_configurador():
    """Diferença 2: o aviso de erro do Launcher tinha o botão branco do tema do sistema."""
    settings, screen = Gtk.Settings.get_default(), Gdk.Screen.get_default()
    settings.set_property("gtk-theme-name", "Adwaita")
    settings.set_property("gtk-enable-animations", False)
    found = {}
    for sheet in ("config", "launcher"):
        provider = theme.load(sheet)
        Gtk.StyleContext.add_provider_for_screen(screen, provider, Gtk.STYLE_PROVIDER_PRIORITY_USER)
        dialog = Gtk.MessageDialog(buttons=Gtk.ButtonsType.OK, text="Aviso")
        dialog.show_all()
        button = dialog.get_widget_for_response(Gtk.ResponseType.OK)
        found[sheet] = [look(button, state, *SIZE, "color", "background-color", "border-top-color")
                        for state in (REST, FOCUS, POINTER, PRESSED, BACKGROUND, FOCUS | BACKGROUND)]
        dialog.destroy()
        Gtk.StyleContext.remove_provider_for_screen(screen, provider)
    assert found["launcher"] == found["config"]


@pytest.mark.parametrize("name", COMPONENTS)
def test_nada_muda_de_tamanho_com_o_estado(gallery, name):
    """Diferença 5: o item da lista crescia ao perder a janela; ele e a função, ao serem desativados."""
    assert {look(gallery[name], state, *SIZE) for state in EVERY_STATE} == {look(gallery[name], REST, *SIZE)}


@pytest.mark.parametrize("state", [REST, FOCUS, POINTER, CHECKED | FOCUS], ids=["normal", "foco", "ponteiro", "marcado"])
@pytest.mark.parametrize("name", COMPONENTS)
def test_segundo_plano_nao_muda_as_cores(gallery, name, state):
    """Diferença 4: o foco sumia em cinco tipos de item. Diferença 5: o botão de diálogo mudava de tom."""
    colors = ("color", "background-color", "border-top-color")
    assert look(gallery[name], state | BACKGROUND, *colors) == look(gallery[name], state, *colors)


def test_opcao_desativada_aparece_esmaecida(gallery):
    """Diferença 7: o texto e a moldura da opção desativada eram os da ativa."""
    option = gallery["opção"]
    label = option.get_child()
    active = look(option, REST, "background-color", "border-top-color"), look(label, REST, "color")
    option.set_sensitive(False)
    disabled = look(option, DISABLED, "background-color", "border-top-color"), look(label, DISABLED, "color")
    assert disabled == ((named("app_section_background"), named("app_row_inactive")), named("app_text_disabled"))
    assert active[0][0] != disabled[0][0] and active[0][1] != disabled[0][1] and active[1] != disabled[1]


def painted(widget):
    """Cores RGB de cada ponto do `widget`, desenhado sozinho, fora da tela."""
    window = Gtk.OffscreenWindow()
    window.add(widget)
    window.show_all()
    gui_support.pump(60)
    image = window.get_pixbuf()
    data, stride, step = image.get_pixels(), image.get_rowstride(), image.get_n_channels()
    window.destroy()
    return [tuple(data[y * stride + x * step:][:3]) for y in range(image.get_height()) for x in range(image.get_width())]


@pytest.mark.parametrize("source", ["config", "launcher", "contingência config", "contingência launcher"])
@pytest.mark.parametrize("place", ["opção", "tabela"])
def test_caixa_desmarcada_e_escura_e_a_marcada_mostra_o_sinal(source, place):
    """Diferença 6: o tema do sistema pintava a caixa desmarcada de branco, por cima do nosso fundo."""
    settings, screen = Gtk.Settings.get_default(), Gdk.Screen.get_default()
    settings.set_property("gtk-theme-name", "Adwaita")
    settings.set_property("gtk-enable-animations", False)
    sheet = source.split()[-1]
    provider = theme.load(sheet)
    if source != sheet:
        provider = Gtk.CssProvider()
        provider.load_from_data(theme.CONTINGENCY[sheet].encode())
    Gtk.StyleContext.add_provider_for_screen(screen, provider, Gtk.STYLE_PROVIDER_PRIORITY_USER)
    light = {}
    try:
        for checked in (False, True):
            if place == "opção":
                widget = Gtk.CheckButton(active=checked)
            else:
                rows = Gtk.ListStore(bool)
                rows.append([checked])
                widget = Gtk.TreeView(model=rows, headers_visible=False)
                widget.append_column(Gtk.TreeViewColumn("", Gtk.CellRendererToggle(), active=0))
            light[checked] = sum(min(color) > 200 for color in painted(widget))
        assert light[False] == 0 and light[True] > 0
    finally:
        Gtk.StyleContext.remove_provider_for_screen(screen, provider)


def test_opcao_reage_ao_ponteiro_como_os_botoes(gallery):
    """Diferença 8: em todo item, o ponteiro mostra o mesmo que o foco."""
    for name in ("botão", "opção", "chave deslizante", "controle deslizante"):
        colors = [look(gallery[name], state, "background-color", "border-top-color") for state in (REST, POINTER, FOCUS)]
        assert colors[0] != colors[1] == colors[2], name


def test_chave_deslizante_pinta_capsula_azul_quando_ligada_e_escura_quando_desligada():
    settings, screen = Gtk.Settings.get_default(), Gdk.Screen.get_default()
    settings.set_property("gtk-theme-name", "Adwaita")
    settings.set_property("gtk-enable-animations", False)
    provider = theme.load("config")
    Gtk.StyleContext.add_provider_for_screen(screen, provider, Gtk.STYLE_PROVIDER_PRIORITY_USER)
    try:
        off_pixels = painted(Switch(active=False))
        on_pixels = painted(Switch(active=True))
        blue_off = sum(b > 180 and b > r + 60 for r, _g, b in off_pixels)
        blue_on = sum(b > 180 and b > r + 60 for r, _g, b in on_pixels)
        assert blue_off == 0 and blue_on > 200
    finally:
        Gtk.StyleContext.remove_provider_for_screen(screen, provider)


def test_controle_deslizante_preenche_a_barra_ate_o_valor():
    settings, screen = Gtk.Settings.get_default(), Gdk.Screen.get_default()
    settings.set_property("gtk-theme-name", "Adwaita")
    settings.set_property("gtk-enable-animations", False)
    provider = theme.load("config")
    Gtk.StyleContext.add_provider_for_screen(screen, provider, Gtk.STYLE_PROVIDER_PRIORITY_USER)
    try:
        filled = [sum(b > 180 and b > r + 60 for r, _g, b in painted(Slider(value, 0, 100, size=(320, -1))))
                  for value in (0, 50, 100)]
        assert filled[0] < 20 and filled[1] > 300 and filled[2] > filled[1] * 1.7, filled
        plain, marked = (painted(Slider(100, 0, 100, mark=mark, size=(320, -1))) for mark in (None, 50))
        assert plain != marked, "o traço do valor normal aparece"
    finally:
        Gtk.StyleContext.remove_provider_for_screen(screen, provider)


@pytest.mark.parametrize("name", ["botão", "Ajuda e Remapear", "função", "lista suspensa", "item da lista", "barra de título"])
def test_botao_apertado_fica_azul(gallery, name):
    """Diferença 9: a lista suspensa e as funções não reagiam ao aperto. Nos ícones, só a borda muda."""
    assert look(gallery[name], PRESSED, "background-color") == named("app_checked_background")


def test_cantos_sao_os_mesmos_em_todo_item(gallery):
    """Diferença 10: havia cantos de 6, 7 e 8 px. Os ícones têm o seu."""
    corners = {name: look(widget, REST, "border-radius") for name, widget in gallery.items()}
    assert (corners.pop("ícone do aplicativo"), corners.pop("célula de ícone")) == (12, 10)
    assert set(corners.values()) == {8}, corners


def test_foco_tem_a_mesma_borda_em_todo_item(gallery):
    """Diferença 11: as opções usavam o azul das seções. Na grade de ícones a borda é branca, para contrastar."""
    borders = {name: look(widget, FOCUS, "border-top-color") for name, widget in gallery.items()}
    assert borders.pop("célula de ícone") == named("app_text_strong")
    assert set(borders.values()) == {named("app_focus_border")}, borders


@pytest.mark.parametrize("name", ["botão", "Ajuda e Remapear", "função", "lista suspensa", "barra de título"])
def test_botao_com_foco_ou_ponteiro_tem_o_mesmo_fundo(gallery, name):
    """Diferença 12: Ajuda, Remapear e a barra de título tinham um azul só deles."""
    for state in (FOCUS, POINTER):
        assert look(gallery[name], state, "background-color") == named("app_button_hover")


def test_lista_suspensa_tem_o_tamanho_dos_botoes_ao_lado(gallery):
    """Diferença 13: a Opção Inicial era 2 px mais baixa e tinha a borda mais fina."""
    assert look(gallery["lista suspensa"], REST, *SIZE) == look(gallery["botão"], REST, *SIZE)


def test_botao_de_dialogo_e_igual_ao_da_janela(gallery):
    """Diferença 14: o do diálogo tinha outro tom de fundo e de borda."""
    assert look(gallery["botão"], REST, "color", "background-color", "border-top-color") == (
        named("app_text_control"), named("app_control_background"), named("app_control_border"))


def test_tecla_ligada_fica_azul_em_todo_estado(gallery):
    """O Shift do teclado virtual fica ligado, com ou sem foco."""
    gallery["botão"].get_style_context().add_class("key-on")
    for state in EVERY_STATE:
        if state != DISABLED:
            assert look(gallery["botão"], state, "background-color") == named("app_checked_background")


def test_versao_tem_a_mesma_aparencia_nas_duas_telas():
    """Diferença 15: cada tela tinha o seu cinza."""
    rules = {re.search(r"\.app-version \{.*?\}", theme.sheet_text(sheet))[0] for sheet in ("config", "launcher")}
    assert len(rules) == 1


# --- Launcher
@pytest.mark.parametrize("classes, name, expected", [
    (("choice", "yes", "selected"), "padding", (5, 8, 5, 8)),
    (("choice", "no", "unselected"), "padding", (5, 8, 5, 8)),
    (("app-card",), "background-color", "#000000"),
    (("app-card", "selected"), "background-color", "#000000"),
], ids=["sim", "não", "cartão", "cartão selecionado"])
def test_o_tema_do_sistema_nao_muda_os_botoes_do_launcher(classes, name, expected):
    """A margem do SIM e do NÃO e o fundo sob o degradê do cartão vinham do tema do sistema."""
    Gtk.Settings.get_default().set_property("gtk-enable-animations", False)
    screen, provider = Gdk.Screen.get_default(), theme.load("launcher")
    Gtk.StyleContext.add_provider_for_screen(screen, provider, Gtk.STYLE_PROVIDER_PRIORITY_USER)
    system = Gtk.CssProvider()                  # um tema que pinta e mede todo botão, em todo estado
    system.load_from_data(b"button, button:hover, button:active, button:backdrop { padding: 31px; background-color: #fff; }")
    Gtk.StyleContext.add_provider_for_screen(screen, system, Gtk.STYLE_PROVIDER_PRIORITY_THEME)
    button = Button("Texto")
    for style_class in classes:
        button.get_style_context().add_class(style_class)
    window = Gtk.Window()
    window.add(button)
    window.show_all()
    try:
        for state in (REST, FOCUS, POINTER, PRESSED, BACKGROUND):
            assert look(button, state, name) == expected, state
            if name == "background-color":
                assert button.get_style_context().get_property(name, state).alpha == 0
    finally:
        window.destroy()
        for each in (system, provider):
            Gtk.StyleContext.remove_provider_for_screen(screen, each)


# --- variações: só mudam tamanho ou foco as desta lista, com o motivo
MAY_CHANGE = {
    ".settings-top-action": "fica ao lado de um título: menor",
    ".keymap-key": "grade densa de funções: menor",
    "headerbar button": "cabe na altura da barra",
    "button.app-icon-pick": "o conteúdo é a imagem: só a borda mostra o estado",
    "button.icon-cell": "grade cheia de ícones: o foco precisa de mais contraste",
    ".dropdown-option": "item de menu: menor",
    "button.dropdown-option": "item de menu: foco forte como o da linha de tabela",
    "treeview.view header button": "cabeçalho de tabela: não é um botão para quem usa",
    ".row-button": "botão só de ícone, dentro de uma linha de tabela: menor",
    "button.row-button": "idem: foco forte como o da linha de tabela",
    ".bare-button": "olho e setas da linha: só o desenho, menor",
    "button.bare-button": "idem: sem borda nem com o foco, que é só o fundo, mais forte",
    ".tight-button": "editar, junto do nome da linha: mais estreito",
    ".arrow-button": "setas da linha, encostadas uma na outra: mais estreitas",
    ".row-table": "moldura da tabela; não recebe foco",
    ".row-table scrolledwindow": "a moldura já é a da tabela; não recebe foco",
    ".table-header": "cabeçalho; não recebe foco",
    ".dimmed button": "linha desbotada: em foco, o botão volta à cor cheia",
    ".table-footer": "pé da tabela; não recebe foco",
    ".help-key": "texto que imita uma tecla; não recebe foco",
    ".app-dropdown image": "a seta da lista suspensa: sem a moldura do tema; não recebe foco",
    "popover.app-dropdown-popover": "moldura do menu; não recebe foco",
    "popover.app-dropdown-popover > contents": "idem",
    "popover.info-popover": "moldura da explicação; não recebe foco",
    "popover.info-popover > contents": "idem",
}
NOT_VARIATIONS = {".settings-section", ".settings-content", ".settings-scroll",      # seção e página são tipos próprios
                  "treeview.view", "scrollbar.vertical", "scrollbar.vertical slider",
                  "scale trough", "scale highlight", "scale slider", "scale value"}   # partes do tipo
SIZES = re.compile(r"(?:^|[;\s])(?:min-width|min-height|padding|margin|border|border-width)\s*:")


def changed_by_variations(css):
    """Seletores de variação (os que citam uma classe ou um lugar) que mexem no tamanho ou no foco."""
    css = re.sub(r"/\*.*?\*/|@define-color[^;]*;", "", css, flags=re.S)
    found = set()
    for selectors, body in re.findall(r"([^{}]+)\{([^{}]*)\}", css):
        for selector in (" ".join(each.split()) for each in selectors.split(",")):
            base = re.sub(r":[a-z-]+(\([^)]*\))?", "", selector).split(".focused")[0].split(".current")[0]
            if not re.search(r"[.\s]", base) or base in NOT_VARIATIONS or base.startswith("treeview.view.row-in-use"):
                continue
            if ":focus" in selector or SIZES.search(body):
                found.add(re.sub(r" label$", "", base))
    return found


def test_variacao_so_muda_tamanho_ou_foco_com_motivo():
    found = changed_by_variations(theme.sheet_text("config"))
    assert found == set(MAY_CHANGE), "nova: diga o motivo em MAY_CHANGE; a que sobrou: tire de lá"


def test_o_verificador_de_variacoes_acusa_tamanho_e_foco():
    css = "button { padding: 1px; } .nova { color: red; } .alta { min-height: 9px; } button.azul:focus { color: blue; }"
    assert changed_by_variations(css) == {".alta", "button.azul"}
