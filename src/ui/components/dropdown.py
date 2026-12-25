"""Lista suspensa."""
from __future__ import annotations

from system.sounds import PLAYER

from ..gtk import Gtk, Pango
from .button import Button
from .component import Component


class Dropdown(Component, Gtk.MenuButton):
    """Mostra o item escolhido; a lista abre abaixo dele.

    `placeholder` aparece enquanto nada foi escolhido; `empty_text`, quando não há o que escolher. `on_select(índice)`
    é chamado quando a pessoa escolhe um item diferente do atual (não quando o código chama `set_active`).
    """
    STYLE = "app-dropdown"

    def __init__(self, placeholder="", empty_text="", on_select=None):
        super().__init__()
        self.dress()
        self.placeholder, self.empty_text = placeholder, empty_text
        self.on_select = on_select
        self.set_can_focus(True)
        self.set_focus_on_click(True)
        self.set_relief(Gtk.ReliefStyle.NONE)
        self.active_index = -1
        self.popup_focus_index = -1
        self.items = []
        self.option_buttons = []

        content = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        content.set_border_width(5)
        self.value_label = Gtk.Label(label=placeholder)
        self.value_label.set_xalign(0)
        self.value_label.set_hexpand(True)
        # Nome de app muito longo não pode alargar a linha nem a janela.
        self.value_label.set_ellipsize(Pango.EllipsizeMode.END)
        self.value_label.set_max_width_chars(24)
        content.pack_start(self.value_label, True, True, 4)
        content.pack_end(Gtk.Image.new_from_icon_name("pan-down-symbolic", Gtk.IconSize.BUTTON), False, False, 4)
        self.add(content)

        self.popover = Gtk.Popover.new(self)
        self.popover.set_position(Gtk.PositionType.BOTTOM)
        self.popover.set_modal(False)
        self.popover.get_style_context().add_class("app-dropdown-popover")
        self.options_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
        self.options_box.set_border_width(6)
        self.option_scroll = Gtk.ScrolledWindow()
        self.option_scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.option_scroll.set_min_content_width(280)
        self.option_scroll.set_size_request(280, -1)
        self.options_box.set_size_request(260, -1)
        self.option_scroll.set_max_content_height(260)
        self.option_scroll.set_propagate_natural_height(True)
        self.option_scroll.add(self.options_box)
        self.popover.add(self.option_scroll)
        # O MenuButton só exibe o popover; o CONTEÚDO precisa estar marcado como visível
        # (senão o clique do mouse abria um popover vazio de 70x46 px). O popover em si
        # continua oculto até ser aberto.
        self.option_scroll.show_all()
        self.set_popover(self.popover)
        self.popover.connect("notify::visible", self._tell_window)

    def confirm(self):
        self.clicked()

    def _tell_window(self, *_args):
        """A janela sabe qual lista está aberta nela (`open_dropdown`): é quem recebe as direções e o voltar."""
        window = self.get_toplevel()
        if self.is_popup_open():
            window.open_dropdown = self
            PLAYER.play("select")
        elif getattr(window, "open_dropdown", None) is self:
            window.open_dropdown = None

    def close(self):
        PLAYER.play("back")
        self.popover.popdown()
        self.grab_focus()

    def remove_all(self):
        for child in self.options_box.get_children():
            self.options_box.remove(child)
        self.items.clear()
        self.option_buttons.clear()
        self.active_index = -1
        self.popup_focus_index = -1
        self.value_label.set_text(self.placeholder)

    def append_text(self, text):
        index = len(self.items)
        value = str(text)
        button = Button(value, lambda _button: self.choose(index), style="dropdown-option", size=(-1, 42))
        button.sound = None         # é um item da lista: soa ao ser escolhido
        button.set_halign(Gtk.Align.FILL)
        label_widget = button.get_child()
        if isinstance(label_widget, Gtk.Label):
            label_widget.set_xalign(0)
            label_widget.set_halign(Gtk.Align.START)
            label_widget.set_hexpand(True)
            label_widget.set_ellipsize(Pango.EllipsizeMode.END)
            label_widget.set_max_width_chars(32)
        self.options_box.pack_start(button, False, False, 0)
        self.items.append(value)
        self.option_buttons.append(button)
        button.show_all()

    def set_active(self, index):
        if not self.items:
            self.active_index = -1
            self.value_label.set_text(self.empty_text)
            self.popover.popdown()
            return
        index = max(0, min(int(index), len(self.items) - 1))
        self.active_index = index
        self.popup_focus_index = index
        self.value_label.set_text(self.items[index])
        self.popover.popdown()

    def choose(self, index):
        """O item escolhido pela pessoa: como `set_active`, e avisa `on_select` se mudou."""
        previous = self.active_index
        with PLAYER.otherwise("select"):
            self.set_active(index)
            if self.on_select is not None and self.active_index != previous:
                self.on_select(self.active_index)

    def get_active(self):
        return self.active_index

    def is_popup_open(self):
        return self.popover.get_visible()

    def show_options(self):
        # Re-show the current model before opening so newly added/edited apps
        # are always represented by visible option rows.
        self.popover.show_all()
        self.option_scroll.show_all()
        if self.option_buttons:
            index = max(0, self.active_index)
            self.popup_focus_index = index
            self.option_buttons[index].grab_focus()

    def navigate_popup(self, direction, window):
        if not self.is_popup_open():
            return False
        focused = window.get_focus()
        current = None
        for index, button in enumerate(self.option_buttons):
            node = focused
            while node is not None:
                if node is button:
                    current = index
                    break
                node = node.get_parent()
            if current is not None:
                break
        if direction in ("left", "right"):
            self.close()
            return True
        if direction in ("up", "down") and self.option_buttons:
            if current is None:
                current = max(0, self.active_index)
            step = -1 if direction == "up" else 1
            target = max(0, min(len(self.option_buttons) - 1, current + step))
            self.popup_focus_index = target
            self.option_buttons[target].grab_focus()
            return True
        return False

    def activate_popup_selection(self, window):
        if not self.is_popup_open():
            self.show_options()
            return True
        focused = window.get_focus()
        for index, button in enumerate(self.option_buttons):
            node = focused
            while node is not None:
                if node is button:
                    self.choose(index)
                    return True
                node = node.get_parent()
        if self.popup_focus_index >= 0:
            self.choose(self.popup_focus_index)
        elif self.active_index >= 0:
            self.choose(self.active_index)
        else:
            self.popover.popdown()
        return True
