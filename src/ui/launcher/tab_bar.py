"""A barra de abas no alto do Launcher."""
from __future__ import annotations

from ui.common.tab_icons import tab_image
from ui.components.button import Button
from ui.gtk import Gtk


class TabBar(Gtk.Box):
    """Um ícone por aba, entre as teclas que trocam de uma para a outra.

    `on_choose(posição)` atende o clique. Sem nomes à vista (pedido de 2026-12-24): só na dica do mouse."""

    def __init__(self, screens, on_choose, icon_size=28):
        super().__init__(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        self.get_style_context().add_class("tab-bar")
        self.titles = [screen.title() for screen in screens]
        self.buttons, self.current = [], None
        self.keys = (Gtk.Label(), Gtk.Label())
        for key in self.keys:
            key.get_style_context().add_class("button-glyph")
            key.set_valign(Gtk.Align.CENTER)
        self.pack_start(self.keys[0], False, False, 4)
        for position, screen in enumerate(screens):
            button = Button(on_click=lambda _button, chosen=position: on_choose(chosen), style="tab-button",
                            size=(icon_size + 18, icon_size + 16), focusable=False)
            button.set_relief(Gtk.ReliefStyle.NONE)
            button.get_accessible().set_name(screen.title())
            button.add(tab_image(screen.icon, screen.title(), icon_size))
            self.pack_start(button, False, False, 0)
            self.buttons.append(button)
        self.pack_start(self.keys[1], False, False, 4)

    def set_current(self, position):
        self.current = position
        for index, button in enumerate(self.buttons):
            context = button.get_style_context()
            (context.add_class if index == position else context.remove_class)("current")

    @property
    def current_title(self):
        return None if self.current is None else self.titles[self.current]

    def set_keys(self, previous, following):
        self.keys[0].set_text(previous)
        self.keys[1].set_text(following)

    def show_tooltips(self, show):
        for button, title in zip(self.buttons, self.titles):
            button.set_tooltip_text(title if show else None)
            button.set_has_tooltip(show)
