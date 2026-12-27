"""A TV, de qualquer marca que tenha um módulo, na seção "Monitores": parear, dizer em que entrada está o cabo e ligar o preparo automático.

Só aparece com uma TV pareada ou com uma dessas TVs conectada. Quem a prepara é o serviço do FastPad.
"""
from __future__ import annotations

from dataclasses import replace

from i18n import _
from modules.tv_contract import INPUTS
from system.displays.tv_service import REFUSED
from ui.common.dialogs import UI_GAP_M
from ui.components.button import Button
from ui.components.component import contains
from ui.components.dialog import Dialog, MessageDialog
from ui.components.dropdown import Dropdown
from ui.components.switch import Switch
from ui.components.text_field import TextField
from ui.config.display_automation import labeled_row, switch_row
from ui.gtk import Gtk

SHOWN_ADDRESSES = 4
TEXT_INSET = 24              # onde começa o texto da lista de baixo


class CodeDialog(Dialog):
    """O código que a TV mostra. "Parear" só acende com ele completo; `tv`: o `TvState` dela."""

    def __init__(self, parent, tv, open_keyboard, track=None, on_key_press=None):
        super().__init__(parent, _("Pair the {brand} TV").format(brand=tv.brand), (520, 220),
                         ((_("Cancel"), Gtk.ResponseType.CANCEL), (_("Pair"), Gtk.ResponseType.OK)), track=track)
        if on_key_press is not None:
            self.connect("key-press-event", on_key_press)
        self._length = tv.code_length
        area = self.get_content_area()
        area.pack_start(Gtk.Label(label=_("Type the code that the TV is showing."), xalign=0), False, False, 0)
        self.field = TextField("", _("{count} digits").format(count=self._length), lambda field: open_keyboard(field, self))
        self.field.connect("changed", self._check)
        area.pack_start(self.field, False, False, 0)
        self._check()

    @property
    def code(self):
        return "".join(self.field.get_text().split())

    def _check(self, *_args):
        code = self.code
        self.set_response_sensitive(Gtk.ResponseType.OK, len(code) == self._length and code.isascii() and code.isdigit())

    def ask(self):
        """O código, ou "" se a pessoa desistiu."""
        self.show_all()
        self.field.grab_focus()
        accepted = self.run() == Gtk.ResponseType.OK
        code = self.code
        self.destroy()
        return code if accepted else ""


class TvPart(Gtk.Box):
    """`service`: um `TvService`, ou outro com os mesmos métodos. `tell(texto)`: o andamento ou um problema, "" quando passou;
    `leave()`: leva o foco para fora; `open_keyboard(campo, janela)`: o teclado virtual."""

    def __init__(self, window, service, labels, *, tell, leave, open_keyboard, track=None, on_key_press=None):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=UI_GAP_M)
        self._window, self._service, self._tell, self._leave = window, service, tell, leave
        self._open_keyboard, self._track, self._on_key_press = open_keyboard, track, on_key_press
        self._state = None                   # as telas
        self._tv = service.read(None)
        self._busy = self._filling = self._closed = False

        self.name_label = Gtk.Label(xalign=0)
        self.name_label.set_margin_start(TEXT_INSET)
        self.pair_button = Button(_("Pair"), self._on_pair, size=(-1, 48))
        self.copy_button = Button("", self._on_copy, size=(-1, 48))
        row = labeled_row(labels, "", self.name_label, self.pair_button, self.copy_button)
        self.brand_label = row.get_children()[0]
        self.pack_start(row, False, False, 0)
        self.input_dropdown = Dropdown(on_select=self._on_input)
        for number in INPUTS:
            self.input_dropdown.append_text(_("HDMI {number}").format(number=number))
        self.input_row = labeled_row(labels, _("TV input"), self.input_dropdown)
        self.pack_start(self.input_row, False, False, 0)
        self.switch = Switch(on_toggle=self._on_automatic,
                             on_refused=lambda _switch: self._tell(_("Connect the TV by HDMI first, so that FastPad recognizes it.")))
        self.switch_row = switch_row(labels, _("Turn on when connected"), self.switch)
        self.pack_start(self.switch_row, False, False, 0)
        self.show_all()
        for item in (self, self.copy_button, self.input_row, self.switch_row):
            item.set_no_show_all(True)
        self._show()

    def refresh(self, state):
        """As telas de agora."""
        self._state = state
        self._show()

    def close(self):
        self._closed = True
        self._service.close()

    def _show(self):
        self._tv = tv = self._service.read(self._state)
        shown = {self.copy_button: tv.can_copy and not tv.paired, self.input_row: tv.paired, self.switch_row: tv.paired}
        visible = tv.paired or bool(tv.connected)
        focus = self._window.get_focus()
        if contains(self, focus) and not visible:            # antes de esconder: o GTK perderia o foco
            self._leave()
        elif any(contains(item, focus) and not now for item, now in shown.items()):
            self.pair_button.grab_focus()
        for item, now in shown.items():
            item.set_visible(now)
        self.set_visible(visible)
        self.brand_label.set_text(_("{brand} TV").format(brand=tv.brand))
        self.copy_button.set_label(_("Copy from {program}").format(program=tv.copy_from))
        self.copy_button.set_tooltip_text(_("Uses the authorization that the {program} command already has").format(program=tv.copy_from))
        self.name_label.set_text((tv.name or _("Paired")) if tv.paired else _("Not paired"))
        self.pair_button.set_label(_("Pair again") if tv.paired else _("Pair"))
        self._filling = True
        self.input_dropdown.set_active(tv.settings.input - INPUTS[0])
        self.switch.set_active(tv.settings.automatic)
        self.switch.set_available(tv.settings.automatic or bool(self._monitor()))
        self._filling = False

    def _monitor(self):
        """A TV conectada agora ou, sem ela, a que já se conhecia."""
        return self._tv.connected or self._tv.settings.monitor

    def _save(self, **changes):
        error = self._service.save(replace(self._tv.settings, **changes))
        self._tell(_("Could not save it: {error}").format(error=error) if error else "")
        self._show()

    def _on_input(self, index):
        if not self._filling:
            self._save(input=INPUTS[index])

    def _on_automatic(self, switch):
        if not self._filling:
            self._save(automatic=switch.get_active(), monitor=self._monitor())

    # --- parear
    def _on_copy(self, _button):
        if not self._busy:
            self._paired("") if self._service.copy() else self._tell(
                _("The {program} command has no authorized TV.").format(program=self._tv.copy_from))

    def _on_pair(self, _button):
        if self._busy:
            return
        self._busy = True
        self._tell(_("Looking for the TV…"))
        self._service.find(self._on_found)

    def _on_found(self, hosts, error):
        if self._closed:
            return
        if not hosts:
            self._end(_("Could not look for the TV. Check the network of the computer.") if error else
                      _("No {brand} TV was found. Turn it on and connect it to the same network as the computer.").format(
                          brand=self._tv.brand))
            return
        host = hosts[0] if len(hosts) == 1 else self._choose(hosts[:SHOWN_ADDRESSES])
        if host is None:
            self._end("")
            return
        self._tell(_("Waiting for the TV…"))
        self._service.start_pairing(host, self._on_started)

    def _choose(self, hosts):
        chosen = MessageDialog(self._window, _("Which TV?"), _("The address is in the network settings of the TV."),
                               ((_("Cancel"), Gtk.ResponseType.CANCEL), *((host, index + 1) for index, host in enumerate(hosts))),
                               self._track, Gtk.MessageType.QUESTION).ask()
        return hosts[chosen - 1] if chosen > 0 else None

    def _on_started(self, code_shown, error):
        if self._closed:
            return
        code = ""
        if error:
            self._paired(error)
            return
        if code_shown:
            code = CodeDialog(self._window, self._tv, self._open_keyboard, self._track, self._on_key_press).ask()
            if self._closed:
                return
            if not code:
                self._service.cancel()
                self._end("")
                return
        self._tell(_("Waiting for the TV…") if code_shown else _("Accept the connection on the TV."))
        self._service.finish_pairing(code, self._paired)

    def _paired(self, error):
        if self._closed:
            return
        if error:
            self._end(_("The TV did not accept it. Try again, with the new code that it will show.") if error == REFUSED else
                      _("The TV did not answer. Check that it is on and try again."))
            return
        self._end("")
        monitor = self._tv.connected
        if monitor and monitor != self._tv.settings.monitor:
            self._save(monitor=monitor)

    def _end(self, text):
        self._busy = False
        self._tell(text)
        self._show()
