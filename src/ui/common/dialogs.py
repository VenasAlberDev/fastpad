"""Escala de espaçamento e barra de título escura, comuns às janelas e aos diálogos."""
from __future__ import annotations

from i18n import _

from ..components.button import Button
from ..gtk import Gtk

# Escala única de espaçamento (px) para a janela de configurações E os diálogos
# (Remapear, Configurar iniciador, Ajuda): nada de números soltos por tela.
UI_GAP_S = 8             # entre botões/rótulo+controle na mesma linha
UI_GAP_M = 12            # entre itens relacionados dentro de uma seção
UI_GAP_L = 24            # entre seções; margem das páginas e dos diálogos
UI_SECTION_PADDING = 16  # padding interno das seções com borda
UI_GAP_XS = 4            # rótulo -> campo dentro de um formulário


def title_bar_button(icon, tooltip, on_click, size=None):
    button = Button(on_click=on_click, size=size, tooltip=tooltip, focusable=False)
    button.set_image(Gtk.Image.new_from_icon_name(icon, Gtk.IconSize.BUTTON))
    return button


def title_bar(title):
    """Barra de título escura, sem os botões do sistema; os nossos entram com `pack_end`."""
    bar = Gtk.HeaderBar()
    bar.set_show_close_button(False)
    bar.set_title(title)
    bar.set_has_subtitle(False)
    return bar


def install_window_title_bar(window, title, close_window):
    """Barra da janela principal: minimizar, maximizar e fechar. Devolve a caixa dos três e a lista deles."""
    def toggle_maximize(*_args):
        if window.is_maximized():
            window.unmaximize()
        else:
            window.maximize()

    control_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
    control_box.set_direction(Gtk.TextDirection.LTR)
    control_box.set_homogeneous(False)          # com larguras iguais, cada botão ocuparia a célula do mais largo
    control_box.get_style_context().add_class("window-control-box")
    control_box.set_hexpand(False)
    control_box.set_vexpand(False)
    buttons = [
        title_bar_button("window-minimize-symbolic", _("Minimize"), lambda *_: window.iconify(), (36, 36)),
        title_bar_button("window-maximize-symbolic", _("Maximize / restore"), toggle_maximize, (36, 36)),
        title_bar_button("window-close-symbolic", _("Close"), close_window, (36, 36)),
    ]
    for button in buttons:
        control_box.pack_start(button, False, False, 0)
    bar = title_bar(title)
    bar.pack_end(control_box)
    window.set_titlebar(bar)
    return control_box, buttons
