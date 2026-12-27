"""Comportamento dos componentes de `ui/components/`: o que cada tipo faz ao ser confirmado e o que a base dá a todos."""
from __future__ import annotations

import pytest

import gui_support

gui_support.bootstrap()

from ui.components.button import Button, ToggleButton  # noqa: E402
from ui.components.check_option import CheckOption  # noqa: E402
from ui.components.component import Component, contains, on_focus_moved  # noqa: E402
from ui.components.dialog import Dialog, MessageDialog  # noqa: E402
from ui.components.dropdown import Dropdown  # noqa: E402
from ui.components.info_button import InfoButton  # noqa: E402
from ui.components.section import Section  # noqa: E402
from ui.components.shortcut_field import ShortcutField  # noqa: E402
from ui.components.slider import Slider  # noqa: E402
from ui.components.switch import Switch  # noqa: E402
from ui.components.table import Column, Table  # noqa: E402
from ui.components.text_field import TextField  # noqa: E402
from ui.gtk import Gdk, GLib, Gtk  # noqa: E402
from ui.launcher.app_card import AppCard  # noqa: E402

KINDS = {                       # cada tipo, montado do jeito mais simples
    "botão": lambda: Button("Texto"),
    "botão de duas posições": lambda: ToggleButton("Texto"),
    "opção": lambda: CheckOption("Texto"),
    "chave deslizante": lambda: Switch("Texto"),
    "campo de texto": lambda: TextField("Texto"),
    "lista suspensa": lambda: Dropdown("Escolha", "Nada"),
    "informação": lambda: InfoButton("Texto"),
    "controle deslizante": lambda: Slider(100, 25, 300),
    "tabela": lambda: Table(Gtk.ListStore(str), (Column("Nome", 0),), lambda _row: None),
}


@pytest.fixture
def window():
    window = Gtk.Window()
    window.box = Gtk.Box()
    window.add(window.box)
    yield window
    window.destroy()


def test_confirmar_o_botao_clica_uma_vez_e_passa_o_proprio_botao():
    clicks = []
    button = Button("Sair", clicks.append)
    button.confirm()
    assert clicks == [button]


@pytest.mark.parametrize("kind", [ToggleButton, CheckOption, Switch])
def test_confirmar_o_que_tem_dois_valores_inverte_e_avisa(kind):
    values = []
    item = kind("Opção", True, lambda item: values.append(item.get_active()))
    assert item.get_active() and values == []           # montar não é alternar
    item.confirm()
    item.confirm()
    assert values == [False, True]


def test_tipo_sem_confirmar_e_acusado():
    class Incomplete(Component, Gtk.Button):
        pass
    with pytest.raises(NotImplementedError, match="Incomplete"):
        Incomplete().confirm()


def test_botao_recebe_variacao_tamanho_e_dica():
    button = Button("Ajuda", style="settings-top-action", size=(150, 48), tooltip="Dica")
    assert button.get_style_context().has_class("settings-top-action")
    assert tuple(button.get_size_request()) == (150, 48)
    assert button.get_tooltip_text() == "Dica"


@pytest.mark.parametrize("name", KINDS)
def test_mudanca_na_base_vale_para_todo_tipo(monkeypatch, name):
    original = Component.dress

    def dress(self, *args, **options):
        original(self, *args, **options)
        self.set_name("novo")
    monkeypatch.setattr(Component, "dress", dress)
    item = KINDS[name]()
    assert isinstance(item, Component) and item.get_name() == "novo"


def test_foco_e_acompanhado_na_janela_em_que_o_item_estiver(window):
    """O item pode ser montado antes de entrar na janela, mudar de janela e sair dela."""
    seen = []
    group, first, second = Gtk.Box(), Button("1"), Button("2")
    group.add(first)
    on_focus_moved(group, seen.append)
    window.box.add(group)
    window.box.add(second)
    window.show_all()
    first.grab_focus()
    second.grab_focus()
    assert seen[-2:] == [first, second]
    assert contains(group, first) and not contains(group, second) and not contains(group, None)

    window.box.remove(group)
    del seen[:]
    second.grab_focus()
    window.set_focus(None)
    assert seen == []

    other = Gtk.Window()
    other.add(group)
    other.show_all()
    window.set_focus(None)
    other.set_focus(None)
    first.grab_focus()
    assert seen[-1:] == [first]
    other.destroy()


def test_campo_de_texto_confirma_pelo_controle_e_pelo_enter():
    asked = []
    field = TextField("abc", "Nome", asked.append)
    assert (field.get_text(), field.get_placeholder_text()) == ("abc", "Nome")
    field.confirm()
    field.emit("activate")
    assert asked == [field, field]
    TextField().confirm()                       # sem função: nada a fazer


def test_campo_de_texto_perde_a_selecao_com_o_foco(window):
    field, other = TextField("abc"), Button("Outro")
    window.box.add(field)
    window.box.add(other)
    window.show_all()
    field.grab_focus()
    field.select_region(0, -1)
    assert field.get_selection_bounds()
    other.grab_focus()
    assert not field.get_selection_bounds()


def test_lista_suspensa_usa_os_textos_de_quem_a_criou():
    menu = Dropdown("Escolha", "Nada")
    assert menu.value_label.get_text() == "Escolha"
    menu.set_active(0)
    assert menu.value_label.get_text() == "Nada"
    menu.append_text("Um")
    menu.append_text("Dois")
    menu.option_buttons[1].confirm()
    assert (menu.get_active(), menu.value_label.get_text()) == (1, "Dois")
    menu.remove_all()
    assert (menu.get_active(), menu.value_label.get_text()) == (-1, "Escolha")


def test_a_explicacao_aparece_com_o_foco_ou_com_o_mouse_e_some_sem_eles(window):
    info, other = InfoButton("Pode deixar os jogos mais lentos"), Button("Outro")
    window.box.add(other)
    window.box.add(info)
    window.show_all()
    other.grab_focus()
    gui_support.wait_shown(window)
    shown = info.popover.get_visible
    assert not shown()
    info.grab_focus()
    assert shown() and info.popover.get_child().get_text() == "Pode deixar os jogos mais lentos"
    assert window.get_focus() is info, "a explicação não toma o foco"
    other.grab_focus()
    assert gui_support.pump_until(lambda: not shown(), 2000)
    pointer = Gdk.Event.new(Gdk.EventType.ENTER_NOTIFY)
    pointer.window = info.get_event_window()
    info.emit("enter-notify-event", pointer)
    assert shown()
    info.emit("leave-notify-event", pointer)
    assert gui_support.pump_until(lambda: not shown(), 2000)
    info.grab_focus()
    info.hide()
    assert not shown()


def test_controle_deslizante_anda_em_passos_e_para_nas_pontas():
    slider = Slider(110, 25, 300, mark=100)
    assert slider.percent == 110 and not slider.adjust("up") and slider.percent == 110
    seen = []
    for direction in ("right", "left", "left", *["left"] * 5, *["right"] * 13):
        assert slider.adjust(direction)
        seen.append(slider.percent)
    assert seen[:3] == [125, 100, 75] and min(seen) == 25 and seen[-1] == 300
    slider.set_value(110)
    slider.adjust("left")
    assert slider.percent == 100
    standing = Slider(110, 25, 300, vertical=True)
    assert not standing.adjust("right") and standing.adjust("up") and standing.percent == 125
    assert standing.adjust("down") and standing.percent == 100
    slider.confirm()
    slider.emit("change-value", Gtk.ScrollType.JUMP, 137.8)
    assert slider.percent == 140, "arrastando, de 5 em 5"


def test_roda_sobre_o_controle_deslizante_rola_a_pagina(window):
    slider, passed = Slider(100, 25, 300), []
    window.box.add(slider)
    window.box.connect("scroll-event", lambda *_args: passed.append(1) or True)
    window.show_all()
    gui_support.pump(50)
    event = Gdk.Event.new(Gdk.EventType.SCROLL)
    event.window, event.direction = slider.get_window(), Gdk.ScrollDirection.UP
    event.set_device(Gdk.Display.get_default().get_default_seat().get_pointer())
    Gtk.propagate_event(slider, event)
    assert (slider.percent, passed) == (100, [1])


def test_janela_sabe_qual_lista_esta_aberta_nela(window):
    first, second = Dropdown(), Dropdown()
    for menu in (first, second):
        menu.append_text("Um")
        window.box.add(menu)
    window.show_all()
    gui_support.pump(50)
    assert getattr(window, "open_dropdown", None) is None
    second.confirm()
    assert gui_support.pump_until(lambda: window.open_dropdown is second)
    second.close()
    assert gui_support.pump_until(lambda: window.open_dropdown is None)
    assert window.get_focus() is second


def test_campo_de_atalho_mostra_o_que_lhe_dizem(window):
    done = []
    field = ShortcutField(lambda _button: done.append("escolher"), lambda _button: done.append("remover"))
    window.box.add(field)
    field.show_shortcut("Atalho no teclado", "Ctrl + A", True, "Atenção: já usado")
    window.show_all()
    field.choose.confirm()
    field.clear.grab_focus()
    assert window.get_focus() is field.clear
    field.clear.confirm()
    assert done == ["escolher", "remover"]
    assert (field.title.get_text(), field.choose.get_label()) == ("Atalho no teclado", "Ctrl + A")
    assert field.warning.get_visible() and field.clear.get_sensitive()
    field.show_shortcut("Atalho no teclado", "NENHUM", False)
    assert not field.warning.get_visible() and not field.clear.get_sensitive()
    assert window.get_focus() is field.choose           # o foco não fica num botão desativado


@pytest.fixture
def table(window):
    """Tabela de quatro linhas, com um botão que age sobre a linha e outro que não."""
    model = Gtk.ListStore(bool, str)
    for number in range(4):
        model.append([False, f"linha {number}"])
    confirmed = []
    table = Table(model, (Column("Marcar", 0, 60, check=True), Column("Nome", 1)), confirmed.append,
                  min_height=40, max_height=90)
    table.confirmed = confirmed
    table.uses_row, table.other = Button("Editar"), Button("Outro")
    table.row_actions = (table.uses_row,)
    for widget in (table.scroller, table.uses_row, table.other):
        window.box.add(widget)
    window.show_all()
    gui_support.pump(50)
    window.set_focus(None)
    gui_support.pump(50)
    table.get_selection().unselect_all()
    return table


def test_tabela_confirma_a_linha_e_sem_linha_escolhe_a_primeira(table):
    table.confirm()
    assert (table.selected_index(), table.confirmed) == (0, [])
    table.set_cursor(Gtk.TreePath.new_from_indices([2]))
    table.confirm()
    assert table.confirmed == [2]


def test_tabela_vazia_nao_confirma_nada(table):
    table.get_model().clear()
    table.confirm()
    assert table.confirmed == [] and table.selected_index() is None


def test_tabela_mantem_a_linha_so_enquanto_ela_serve_para_algo(window, table):
    in_use = lambda: table.get_style_context().has_class("row-in-use")
    table.grab_focus()
    table.set_cursor(Gtk.TreePath.new_from_indices([1]))
    table.uses_row.grab_focus()
    gui_support.pump(50)
    assert (table.selected_index(), in_use()) == (1, True)
    table.other.grab_focus()
    gui_support.pump(50)
    assert (table.selected_index(), in_use()) == (1, False)      # a volta a "Editar" ainda acha a linha
    table.grab_focus()
    table.set_cursor(Gtk.TreePath.new_from_indices([1]))
    table.other.grab_focus()
    table.emit("focus-out-event", Gdk.Event.new(Gdk.EventType.FOCUS_CHANGE))   # o Xvfb não dá o foco do X à janela
    gui_support.pump(50)
    assert (table.selected_index(), in_use()) == (None, False)


def test_tabela_guarda_a_linha_quando_so_a_janela_perde_o_foco(table):
    """Ir a outra janela e voltar: A vale para a mesma linha, e não para a primeira."""
    table.grab_focus()
    table.set_cursor(Gtk.TreePath.new_from_indices([1]))
    table.emit("focus-out-event", Gdk.Event.new(Gdk.EventType.FOCUS_CHANGE))
    gui_support.pump(50)
    assert table.get_toplevel().get_focus() is table and table.selected_index() == 1


def test_tabela_cresce_ate_o_limite_e_so_entao_rola(table):
    table.fit_height()
    assert table.scroller.get_min_content_height() == 90
    assert table.scroller.get_policy()[1] == Gtk.PolicyType.AUTOMATIC
    table.max_height = 2000
    table.scroller.set_max_content_height(2000)
    table.fit_height()
    assert 90 < table.scroller.get_min_content_height() < 2000
    assert table.scroller.get_policy()[1] == Gtk.PolicyType.NEVER


def test_tabela_com_limite_em_linhas_mostra_linhas_inteiras(table):
    table.max_rows = 2
    table.scroller.set_max_content_height(-1)
    natural = table.get_preferred_height().natural_height
    row = table.get_background_area(Gtk.TreePath.new_from_indices([0]), table.get_column(1)).height
    table.fit_height()
    assert table.scroller.get_min_content_height() == natural - 2 * row + 2
    assert table.scroller.get_policy()[1] == Gtk.PolicyType.AUTOMATIC


def test_secao_acende_com_qualquer_item_dela(window):
    inside, corner, outside = Button("dentro"), Button("canto"), Button("fora")
    section = Section("Seção", corner=corner)
    section.add(inside)
    window.box.add(section)
    window.box.add(outside)
    window.show_all()
    lit = {}
    for button in (inside, corner, outside):
        button.grab_focus()
        lit[button.get_label()] = section.get_style_context().has_class("focused")
    assert lit == {"dentro": True, "canto": True, "fora": False}


def test_o_titulo_da_secao_nao_recebe_o_foco(window):
    """O de "Botões e ações" recebia: uma parada do teclado sem nada para acionar."""
    section = Section("Seção")
    window.box.add(section)
    window.show_all()
    assert not section.get_can_focus() and not section.title.get_can_focus()


# --- diálogos
CHOICES = (("Cancelar", Gtk.ResponseType.CANCEL), ("Salvar", Gtk.ResponseType.OK))


def responses_of(dialog):
    responses = []
    dialog.connect("response", lambda _dialog, response: responses.append(response))
    return responses


@pytest.mark.parametrize("compact, margins", [(False, (24, 12)), (True, (10, 5))], ids=["comum", "compacto"])
def test_dialogo_tem_os_botoes_na_ordem_a_versao_fora_deles_e_as_margens(compact, margins):
    dialog = Dialog(None, "Título", (300, 200), CHOICES, compact=compact)
    area, actions = dialog.get_content_area(), dialog.get_action_area()
    assert [button.get_label() for button in actions.get_children()] == ["Cancelar", "Salvar"]
    assert dialog.buttons == actions.get_children() and all(isinstance(b, Component) for b in dialog.buttons)
    assert (area.get_border_width(), area.get_spacing()) == margins
    assert dialog.version_label.get_parent() is actions.get_parent()
    assert dialog.get_modal() and dialog.get_size() == (300, 200)
    assert (dialog.get_titlebar() is None) == compact           # compacto: a barra é a do sistema
    dialog.destroy()


def test_cada_botao_do_dialogo_responde_o_seu_e_fechar_pela_barra_vale_o_primeiro():
    tracked = []
    dialog = Dialog(None, "Remapear", (300, 200), CHOICES, track=tracked.append)
    responses = responses_of(dialog)
    for button in (*dialog.buttons, *dialog.get_titlebar().get_children()):
        button.clicked()
    cancel, save = (response for _label, response in CHOICES)
    assert responses == [cancel, save, cancel]
    assert (dialog.get_title(), dialog.get_titlebar().get_title()) == ("Remapear", "Remapear")
    assert tracked == [dialog]
    dialog.destroy()


@pytest.mark.parametrize("buttons", [None, CHOICES], ids=["aviso", "pergunta"])
def test_aviso_comeca_no_primeiro_botao_devolve_a_resposta_e_fecha(buttons):
    dialog = MessageDialog(None, "Texto", "Detalhe", **({"buttons": buttons} if buttons else {}))
    destroyed, seen = [], []
    dialog.connect("destroy", lambda *_: destroyed.append(True))

    def confirm():
        seen.append(dialog.get_focus())
        dialog.get_focus().confirm()
        return GLib.SOURCE_REMOVE
    GLib.timeout_add(200, confirm)
    first = dialog.buttons[0]
    assert (dialog.get_property("text"), dialog.get_property("secondary-text")) == ("Texto", "Detalhe")
    assert dialog.get_property("message-type") == Gtk.MessageType.WARNING
    assert dialog.ask() == (buttons or (("OK", Gtk.ResponseType.OK),))[0][1]
    assert seen == [first] and destroyed


def test_aviso_tem_a_barra_escura_e_fechar_por_ela_vale_o_primeiro_botao():
    """Teste da beta.13: a confirmação de remover controle saía com a barra de título branca do sistema."""
    dialog = MessageDialog(None, "Texto", buttons=CHOICES)
    responses = responses_of(dialog)
    bar = dialog.get_titlebar()
    assert isinstance(bar, Gtk.HeaderBar) and not bar.get_show_close_button()
    for button in bar.get_children():
        button.clicked()
    assert responses == [CHOICES[0][1]]
    dialog.destroy()


# --- cartão do Launcher
def test_cartao_mostra_os_estados_sem_misturar_e_volta_ao_nome():
    chosen = []
    card = AppCard(2, "Steam", Gtk.Image(), chosen.append, (184, 184))
    context = card.get_style_context()

    def states():
        return {name for name in ("selected", "running", "closing", "closed") if context.has_class(name)}
    card.set_running(True)
    card.set_selected(True)
    card.show_status("Fechando app...", "closing")
    assert (states(), card.name_label.get_text()) == ({"selected", "running", "closing"}, "Fechando app...")
    card.show_status("Encerrado", "closed")
    assert states() == {"selected", "running", "closed"}
    card.set_running(False)
    card.set_selected(False)
    card.show_status()
    assert states() == set() and card.name_label.get_text() == "Steam"
    assert context.has_class("card-2") and not card.get_can_focus() and card.get_size_request() == (184, 184)
    card.confirm()
    assert chosen == [card]


def test_chave_deslizante_move_o_botao_de_um_lado_ao_outro_e_aceita_clique(window):
    settings = Gtk.Settings.get_default()
    previous_anim = settings.get_property("gtk-enable-animations")
    toggled = []
    sw = Switch("Bluetooth", active=False, on_toggle=lambda item: toggled.append(item.get_active()))
    window.box.add(sw)
    window.show_all()
    gui_support.wait_shown(window)
    try:
        assert sw.position == 0.0 and sw.get_label() == "Bluetooth"
        settings.set_property("gtk-enable-animations", True)
        sw.clicked()
        assert sw.get_active() is True and toggled == [True]
        # Com animação ativa e mapeado, percorre posições intermediárias até chegar a 1.0 (direita).
        assert 0.0 <= sw.position < 1.0
        assert gui_support.pump_until(lambda: sw.position == 1.0, 1000)
        sw.confirm()
        assert sw.get_active() is False and toggled == [True, False]
        assert gui_support.pump_until(lambda: sw.position == 0.0, 1000)
    finally:
        settings.set_property("gtk-enable-animations", previous_anim)


def test_chave_indisponivel_so_desbota_sem_se_mover_e_recusa_o_clique(window):
    toggled, refused = [], []
    sw = Switch("Bluetooth", active=True, on_toggle=toggled.append, on_refused=refused.append)
    window.box.add(sw)
    window.show_all()
    gui_support.wait_shown(window)
    sw.set_available(False)
    assert sw.get_opacity() < 1.0 and sw.position == 1.0
    sw.clicked()
    assert (sw.get_active(), sw.position, toggled, refused) == (True, 1.0, [], [sw])
    sw.set_available(True)
    assert sw.get_opacity() == 1.0
    sw.clicked()
    assert toggled == [sw] and sw.get_active() is False
