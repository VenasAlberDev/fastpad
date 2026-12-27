"""Teclado virtual: um próprio para quem edita com o controle; o do sistema, se houver, para mouse e toque."""
from __future__ import annotations

from devices.identity import ecodes
from i18n import _
from system import user_tools
from system.sounds import PLAYER
from system.system_setup import KEYBOARD
from ui import hints
from ui.components.button import Button
from ui.components.dialog import Dialog
from ui.gtk import Gtk, Pango


class OnScreenKeyboard(Dialog):
    """Small focusable key grid used to edit text without a physical keyboard.

    O campo acompanha o que é digitado; `restore()` devolve o texto de antes."""
    LETTERS, ACCENTS, SYMBOLS = "letras", _("Accents"), _("Symbols")
    PAGES = {       # todas com o mesmo número de teclas: trocar de página não muda o foco de lugar
        LETTERS: ("1234567890", "qwertyuiop", "asdfghjklç", "zxcvbnm./-"),
        ACCENTS: ("1234567890", "áàâãäéèêëí", "ìîïóòôõöúû", "üùñýÿºª§€£"),
        SYMBOLS: ("1234567890", "!@#$%&*()°", "_+=\\|<>[]{", "}'\"`~^:;?,"),
    }
    UPPER = _("Caps")
    LEFT, RIGHT, SPACE, ERASE, CLEAR = "◀", "▶", _("Space"), _("Delete"), _("Clear")
    EXTRA_ROWS = ((UPPER, ACCENTS, SYMBOLS), (LEFT, RIGHT, SPACE, ERASE, CLEAR))
    # botões do controle que agem sem passar pelas teclas (nomes de `NavigationMixin._dialog_button`)
    BUTTONS = {"close": ERASE, "edit": SPACE, "previous": LEFT, "next": RIGHT}

    def __init__(self, parent, entry):
        super().__init__(
            parent, _("Keyboard"), (760, 480),
            ((_("Cancel"), Gtk.ResponseType.CANCEL), (_("Done"), Gtk.ResponseType.OK)), compact=True)
        self.entry = entry
        self.original = entry.get_text()
        self.cursor = len(self.original)
        self.page, self.upper = self.LETTERS, False
        area = self.get_content_area()
        self.preview = Gtk.Label(xalign=0)
        self.preview.set_line_wrap(True)
        self.preview.set_line_wrap_mode(Pango.WrapMode.CHAR)
        self.preview.set_max_width_chars(60)
        area.pack_start(self.preview, False, False, 4)
        self.key_rows = [self._row(area, keys) for keys in (*self.PAGES[self.LETTERS], *self.EXTRA_ROWS)]
        self.character_rows = self.key_rows[:len(self.PAGES[self.LETTERS])]
        self.switches = dict(zip(self.EXTRA_ROWS[0], self.key_rows[len(self.character_rows)]))
        self.key_rows.append(self.buttons)
        self.hint_label = Gtk.Label(xalign=0)
        self.hint_label.set_line_wrap(True)
        area.pack_start(self.hint_label, False, False, 4)
        self.show_keys()
        self.show_text()
        self.show_all()
        self.key_rows[1][0].grab_focus()

    def _row(self, area, keys):
        line = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=5, homogeneous=True)
        buttons = []
        for key in keys:
            button = Button(key, lambda button: self.press_key(button.get_label()), size=(42, 38))
            button.sound = "click"          # digitar é o clique, também com o botão A
            line.pack_start(button, True, True, 0)
            buttons.append(button)
        area.pack_start(line, True, True, 0)
        return buttons

    def controller_button(self, name):
        """Botão do controle com função própria aqui; devolve se foi usado."""
        if name == "start":
            self.response(Gtk.ResponseType.OK)
        elif name in self.BUTTONS:
            PLAYER.play("click")
            self.press_key(self.BUTTONS[name])
        else:
            return False
        return True

    def press_key(self, key):
        value, cursor = self.entry.get_text(), self.cursor
        if key == self.UPPER:
            self.upper = not self.upper
            self.show_keys()
        elif key in (self.ACCENTS, self.SYMBOLS):
            self.page = self.LETTERS if self.page == key else key
            self.show_keys()
        elif key == self.LEFT:
            self.cursor = max(0, cursor - 1)
        elif key == self.RIGHT:
            self.cursor = min(len(value), cursor + 1)
        elif key == self.ERASE:
            self._replace(value[:max(0, cursor - 1)], value[cursor:])
        elif key == self.CLEAR:
            self._replace("", "")
        else:
            self._replace(value[:cursor] + (" " if key == self.SPACE else key), value[cursor:])
        self.show_text()

    def _replace(self, before, after):
        self.entry.set_text(before + after)
        self.cursor = len(before)

    def show_keys(self):
        for keys, buttons in zip(self.PAGES[self.page], self.character_rows):
            for key, button in zip(keys, buttons):
                button.set_label(key.upper() if self.upper else key)
        for name, button in self.switches.items():
            on = self.upper if name == self.UPPER else name == self.page
            context = button.get_style_context()
            (context.add_class if on else context.remove_class)("key-on")

    def show_text(self):
        value = self.entry.get_text()
        self.preview.set_text(f"{value[:self.cursor]}|{value[self.cursor:]}")

    def restore(self):
        self.entry.set_text(self.original)


class OnScreenKeyboardMixin:
    def open_virtual_keyboard(self, entry, parent):
        """O do sistema é outro processo e não recebe o controle: só serve para mouse, toque e teclado."""
        if self.keyboard_mouse_active and self._open_system_keyboard(entry):
            return
        keyboard = OnScreenKeyboard(parent, entry)
        keyboard.hint_label.set_text(hints.keyboard_hint(self.button_mapping, ecodes))
        self._track_navigation_window(keyboard)
        if self.keyboard_mouse_active and self.setup_reason(KEYBOARD):
            # Este teclado continua funcionando: o aviso só oferece o do sistema, que serve a qualquer programa.
            notice = self.setup_notice(KEYBOARD, lambda: keyboard)
            notice.show_reason(self.setup_reason(KEYBOARD))
            keyboard.get_content_area().pack_start(notice, False, False, 4)
        keyboard.connect("key-press-event", self.on_keyboard_key)
        if keyboard.run() != Gtk.ResponseType.OK:
            keyboard.restore()
        keyboard.destroy()
        entry.grab_focus()
        entry.set_position(-1)

    def _open_system_keyboard(self, entry):
        process = self.system_keyboard_process
        if process is None or process.poll() is not None:
            started = user_tools.start_virtual_keyboard()
            if started is None:
                return False
            self.system_keyboard_process, command = started
            self.status.set_text(_("System virtual keyboard: {command}").format(command=command))
        entry.grab_focus()
        return True
