"""Diálogos: o comum, com barra escura e rodapé, e o aviso."""
from __future__ import annotations

from i18n import _
from system.sounds import PLAYER

from ..common.dialogs import UI_GAP_L, UI_GAP_M, UI_GAP_S, title_bar, title_bar_button
from ..common.widgets import version_label
from ..gtk import Gdk, Gtk
from .button import Button

OK_ONLY = ((_("OK"), Gtk.ResponseType.OK),)


def _add_buttons(dialog, buttons):
    """Põe os botões no rodapé, da esquerda para a direita, e devolve a lista deles."""
    added = []
    for label, response in buttons:
        button = Button(label)
        button.set_can_default(True)
        button.show()
        dialog.add_action_widget(button, response)
        added.append(button)
    return added


def _server_time(gdk_window):
    """Horário atual do servidor X. O GTK pede o foco com o horário do último evento do X que recebeu; quem só usa o
    controle (evdev) não gera nenhum, e o gerenciador de janelas recusa o pedido com horário antigo."""
    try:
        from gi.repository import GdkX11
        if isinstance(gdk_window, GdkX11.X11Window):
            return GdkX11.x11_get_server_time(gdk_window)
    except Exception:
        pass
    return Gdk.CURRENT_TIME


def _present_now(window):
    """Traz a janela à frente e lhe dá o foco, com o horário de agora."""
    window.present_with_time(_server_time(window.get_window()))


class _FocusedRun:
    """`run()` que ativa o diálogo ao abrir e devolve o foco a quem o abriu ao fechar. Sem a ativação, o diálogo aberto
    pelo controle aparece sem o foco do sistema: o GTK não marca o botão em foco (`:focus`), e só o mouse por cima
    mostra algum."""

    def _sound_on(self, opening):
        self.connect("map", lambda *_: PLAYER.play(opening))
        self.connect("unmap", lambda *_: PLAYER.play("window_close"))

    def run(self):
        self.show()
        _present_now(self)
        response = super().run()
        parent = self.get_transient_for()
        if parent is not None and parent.get_visible() and parent.get_window() is not None:
            _present_now(parent)
        return response


class Dialog(_FocusedRun, Gtk.Dialog):
    """`buttons` são pares (texto, resposta); fechar pela barra responde como o primeiro. `track` recebe o diálogo para
    ligá-lo à navegação da tela. `compact`: barra do sistema e margens curtas, para quem precisa de todo o espaço."""

    def __init__(self, parent, title, size, buttons, track=None, compact=False):
        super().__init__(title=title, transient_for=parent, modal=True)
        self._sound_on("window_open")
        if track is not None:
            track(self)
        self.set_default_size(*size)
        if not compact:
            _install_title_bar(self, title, buttons[0][1])
        self.buttons = _add_buttons(self, buttons)
        if compact:
            self.get_content_area().set_border_width(10)
            self.get_content_area().set_spacing(5)
        else:
            self._apply_spacing()
        self._add_version()

    def _apply_spacing(self):
        """Mesma escala de espaçamento da janela de configurações."""
        area, actions = self.get_content_area(), self.get_action_area()
        area.set_border_width(UI_GAP_L)
        area.set_spacing(UI_GAP_M)
        actions.set_border_width(0)

        def reapply_button_spacing(*_args):
            # Gtk.Dialog devolve o espaçamento do estilo (4 px) a cada style-updated; reaplicamos depois dele.
            if actions.get_spacing() != UI_GAP_S:
                actions.set_spacing(UI_GAP_S)
        reapply_button_spacing()
        self.connect_after("style-updated", reapply_button_spacing)
        # A área de botões já ocupa a mesma largura da área de conteúdo: sem margem lateral extra,
        # o último botão termina na mesma borda direita do conteúdo.
        actions.set_margin_bottom(UI_GAP_L)

    def _add_version(self):
        """Versão à esquerda dos botões, fora da área de botões (não conta como botão dela)."""
        self.version_label = version_label()
        self.version_label.set_valign(Gtk.Align.CENTER)
        actions = self.get_action_area()
        self.version_label.set_margin_bottom(actions.get_margin_bottom())
        actions.get_parent().pack_start(self.version_label, False, False, 0)


def _install_title_bar(dialog, title, close_response):
    """A barra escura do tema no lugar da do sistema; fechar por ela responde `close_response`."""
    bar = title_bar(title)
    bar.pack_end(title_bar_button("window-close-symbolic", _("Close"), lambda *_: dialog.response(close_response)))
    dialog.set_titlebar(bar)


class MessageDialog(_FocusedRun, Gtk.MessageDialog):
    """Aviso ou pergunta. O primeiro botão é o padrão e recebe o foco: numa pergunta, o que não muda nada. A barra de
    título é a escura do tema (sem ela, o Cinnamon desenha a sua, branca); fechar por ela vale o primeiro botão."""

    def __init__(self, parent, text, detail="", buttons=OK_ONLY, track=None, kind=Gtk.MessageType.WARNING):
        super().__init__(transient_for=parent, modal=True, message_type=kind, text=text)
        self._sound_on("error" if kind == Gtk.MessageType.ERROR else "window_open")
        if detail:
            self.format_secondary_text(detail)
        if track is not None:
            track(self)
        _install_title_bar(self, "", buttons[0][1])
        self.buttons = _add_buttons(self, buttons)
        self.set_default_response(buttons[0][1])

    def ask(self):
        """Mostra, espera e fecha; devolve a resposta."""
        self.show_all()
        self.buttons[0].grab_focus()
        response = self.run()
        self.destroy()
        return response
