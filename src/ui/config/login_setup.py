"""A janela "Tela de login…": qual tela pede a senha quando o computador liga. Vale para o computador todo, com a senha."""
from __future__ import annotations

from i18n import _
from system import system_setup
from system.system_setup import LOGIN, LOGIN_OFF, LOGIN_ON_BUTTON, OUTDATED, RESTART_LOGIN
from ui.common.dialogs import UI_GAP_L, UI_GAP_M, UI_GAP_XS
from ui.common.setup_dialog import SetupDialog
from ui.components.radio_option import RadioOption
from ui.gtk import Gtk


def login_choice_text(choice):
    """O nome da escolha, também na linha das configurações."""
    return {
        LOGIN_OFF: _("The system's screen"),
        LOGIN: _("Always the FastPad screen"),
        LOGIN_ON_BUTTON: _("The FastPad screen when a controller button is pressed"),
    }[choice]


class LoginSetupDialog(SetupDialog):
    """As três escolhas no lugar dos itens a marcar."""

    def __init__(self, parent, track=None, run=system_setup.run, read_state=system_setup.read_state):
        super().__init__(parent, track=track, run=run, read_state=read_state, title=_("Login screen"))
        self.close_button.set_label(_("Close"))
        self.install_button.set_label(_("Apply"))
        self.start_over_button.hide()

    def _introduction(self):
        return _("Choose the screen that asks for the password when the computer turns on. The choice is for the whole "
                 "computer, and the administrator password is asked once.")

    def _build_items(self):
        listing = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=UI_GAP_M)
        first = None
        for choice, note in (
                (LOGIN, _("Type the password with the controller or the keyboard. If this screen fails, the system's opens.")),
                (LOGIN_ON_BUTTON, _("The system's screen opens first. A button of the controller changes to the FastPad screen; what "
                                    "was already typed is lost. With the FastPad lock screen turned on, the lock waits for the button too.")),
                (LOGIN_OFF, _("FastPad does not take part in the login."))):
            option = RadioOption(login_choice_text(choice), group=first, on_toggle=self._sync_install)
            first = first or option
            text = self._text(note)
            text.set_margin_start(UI_GAP_L)
            row = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=UI_GAP_XS)
            row.pack_start(option, False, False, 0)
            row.pack_start(text, False, False, 0)
            listing.pack_start(row, False, False, 0)
            self.checks[choice] = option
        return listing

    def selected(self):
        return next(choice for choice, option in self.checks.items() if option.get_active())

    def chosen(self):
        """O que falta aplicar: nada, se já é o que vale."""
        current = self.state.login
        broken = self.state.items.get(LOGIN) == OUTDATED and self.selected() != LOGIN_OFF
        return [self.selected()] if self.selected() != current or broken else []

    def _show_state(self, selected=None):
        self.checks[selected[0] if selected and selected[0] in self.checks else self.state.login].set_active(True)
        self._sync_install()

    def focus_initial(self):
        self.checks[self.selected()].grab_focus()

    def _message(self, action, outcome):
        if outcome.kind != "done":
            return super()._message(action, outcome)
        return _("Done.") if RESTART_LOGIN in outcome.warnings else \
            _("Done. The choice is valid the next time the login screen opens.")
