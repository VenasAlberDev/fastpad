"""O teclado físico nas telas de login e bloqueio. Os acentos com tecla morta passam pela composição do GTK."""
from __future__ import annotations

from ..gtk import Gdk, Gtk

DIRECTIONS = {Gdk.KEY_Up: "up", Gdk.KEY_Down: "down", Gdk.KEY_Left: "left", Gdk.KEY_Right: "right"}
CONFIRM = {Gdk.KEY_Return, Gdk.KEY_KP_Enter, Gdk.KEY_ISO_Enter}


class ScreenKeyboard:
    """Qualquer tecla esconde o teclado da tela; as setas levam aos cantos e às outras pessoas, e o Enter então seleciona."""

    def __init__(self, screen, window):
        self.screen = screen
        self.compose = Gtk.IMContextSimple()
        self.compose.connect("commit", lambda _compose, text: self.type(text))
        window.connect("key-press-event", self.press)
        window.connect("key-release-event", lambda _window, event: self.compose.filter_keypress(event))

    def type(self, text):
        if self.screen.state.choices:
            return
        for character in text:
            if character.isprintable():
                self.screen.on_action("type", character)

    def press(self, _window, event):
        screen, listing = self.screen, bool(self.screen.state.choices)
        if screen.state.family:
            screen.update(family="")
        if event.keyval in DIRECTIONS:
            screen.point(True)
            screen.move(DIRECTIONS[event.keyval])
        elif event.keyval in CONFIRM:
            if listing or screen.pointing:
                screen.point(False)
                screen.select()
            else:
                screen.on_action("enter", None)
        elif event.keyval == Gdk.KEY_BackSpace:
            if not listing:
                screen.on_action("erase", None)
        elif event.keyval == Gdk.KEY_Escape:
            screen.point(False)
            screen.on_action("close", None)
        else:
            self.compose.filter_keypress(event)
        return True
