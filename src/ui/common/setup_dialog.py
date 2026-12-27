"""Preparar o sistema: a janela que instala o que falta, e o aviso com "Instalar" nos recursos que dependem disso."""
from __future__ import annotations

import logging
import threading

from i18n import _
from system import system_setup
from system.sounds import PLAYER
from system.system_setup import BLUETOOTH, FIX, ITEMS, KEYBOARD, LOGIN, OPTIONAL, OUTDATED, SHORTCUT

from ..components.button import Button
from ..components.check_option import CheckOption
from ..components.dialog import Dialog
from ..gtk import Gdk, GLib, Gtk, Pango
from .dialogs import UI_GAP_L, UI_GAP_M, UI_GAP_S, UI_GAP_XS

LOG = logging.getLogger("fastpad.setup")
START_OVER = "start-over"        # desfazer e voltar a ser a primeira vez
TEXT_WIDTH = 78         # caracteres por linha, para a janela não se alargar com as frases


def item_title(item, manager=None):
    return {
        BLUETOOTH: _("Bluetooth devices ({program})").format(program=system_setup.program_name(item, manager)),
        KEYBOARD: _("System virtual keyboard ({program})").format(program=system_setup.program_name(item, manager)),
        SHORTCUT: _("Global keyboard shortcut"),
        FIX: _("Fix for Bluetooth controllers that do not reconnect"),
        LOGIN: _("FastPad login screen"),
    }[item]


def item_purpose(item):
    return {
        BLUETOOTH: _("Finds, pairs and connects controllers, headsets and keyboards in the Bluetooth window."),
        KEYBOARD: _("Types in any program with the mouse or by touch. Without it, FastPad uses its own keyboard."),
        SHORTCUT: _("Opens the Launcher from any program with a key. Attention: the permission lets every program of "
                    "your session read what is typed on the keyboard."),
        FIX: _("A system service that turns off Bluetooth Simple Pairing outside scans. Choose it only if a paired "
               "controller does not reconnect by its PS/Home button."),
    }[item]


def item_reason(item, state):
    """A frase ao lado de um recurso desativado; None se ele está pronto."""
    if not state.missing(item):
        return None
    if state.items[item] == OUTDATED:
        return _("The installed system service is from another version of FastPad.")
    return {
        BLUETOOTH: _("Needs {program} installed to work."),
        KEYBOARD: _("The system virtual keyboard needs {program} installed to work."),
        SHORTCUT: _("Needs permission to read the keyboard to work."),
        FIX: _("Needs a system service installed to work."),
    }[item].format(program=system_setup.program_name(item, state.manager))


class SetupNotice(Gtk.Box):
    """A frase e o botão "Instalar"; some com `show_reason(None)`."""

    def __init__(self, on_install):
        super().__init__(orientation=Gtk.Orientation.HORIZONTAL, spacing=UI_GAP_M)
        self.label = Gtk.Label(xalign=0)
        self.label.get_style_context().add_class("help-text")
        self.label.set_line_wrap(True)
        self.button = Button(_("Install"), on_install, size=(130, 42))
        self.pack_start(self.label, False, False, 0)
        self.pack_start(self.button, False, False, 0)
        self.label.show()
        self.button.show()
        self.set_no_show_all(True)

    def show_reason(self, reason):
        self.label.set_text(reason or "")
        self.set_visible(bool(reason))


class SetupDialog(Dialog):
    """`selected`: os itens já marcados; sem ele, tudo o que falta, menos os opcionais (a correção Bluetooth muda a
    segurança do adaptador e só serve a quem tem o problema). `run` e `read_state` são trocados nos testes. A tela de login
    tem a sua própria, com outra lista (`ui/config/login_setup.py`)."""

    def __init__(self, parent, selected=None, track=None, run=system_setup.run, read_state=system_setup.read_state, title=None):
        super().__init__(parent, title or _("Prepare the system"), (760, -1),
                         ((_("Not now"), Gtk.ResponseType.CLOSE), (_("Install"), Gtk.ResponseType.APPLY)), track=track)
        self._run, self._read_state = run, read_state
        self.state = read_state()
        self.busy = False
        self.connect("response", self._on_response)     # antes do `run()`, que também ouve este sinal e o de baixo
        self.connect("delete-event", lambda *_: self.busy)      # Alt+F4: o `run()` acabaria sem passar por `response`
        self.close_button, self.install_button = self.buttons
        area = self.get_content_area()
        area.pack_start(self._text(self._introduction()), False, False, 0)
        self.checks, self.notes = {}, {}
        area.pack_start(self._build_items(), False, False, 0)

        self.undo_button = Button(_("Undo"), lambda *_: self.start("undo"), tooltip=_(
            "Removes the keyboard permission and the Bluetooth service. The installed programs stay."))
        self.undo_button.set_no_show_all(True)
        # Só em desenvolvimento: deixa testar de novo a primeira abertura do AppImage.
        self.start_over_button = Button(_("Start over (test)"), lambda *_: self.start(START_OVER), tooltip=_(
            "Development versions only: undoes the changes and makes the next opening be the first one again."))
        self.start_over_button.set_no_show_all(True)
        self.start_over_button.set_visible(system_setup.is_development_version())
        undoing = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=UI_GAP_S)
        undoing.pack_start(self.undo_button, False, False, 0)
        undoing.pack_start(self.start_over_button, False, False, 0)
        area.pack_start(undoing, False, False, 0)
        self.status_label = self._text("")
        area.pack_start(self.status_label, False, False, 0)

        self.fallback = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=UI_GAP_S)
        self.command_label = self._text("", Pango.WrapMode.CHAR)
        self.command_label.get_style_context().add_class("help-key")
        self.copy_button = Button(_("Copy"), self._copy_command, size=(110, 42))
        self.fallback.pack_start(self.command_label, True, True, 0)
        self.fallback.pack_start(self.copy_button, False, False, 0)
        for child in self.fallback.get_children():
            child.show()
        self.fallback.set_no_show_all(True)
        area.pack_start(self.fallback, False, False, 0)
        self._show_state(selected)

    def _introduction(self):
        return _("Some features need programs and permissions that are outside FastPad. Choose what to install; the "
                 "administrator password is asked once.")

    def _build_items(self):
        listing = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=UI_GAP_M)
        for item in (item for item in ITEMS if item in self.state.items and item != LOGIN):
            row = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=UI_GAP_XS)
            self.checks[item] = CheckOption(item_title(item, self.state.manager), on_toggle=self._sync_install)
            self.notes[item] = self._text("")
            self.notes[item].set_margin_start(UI_GAP_L)
            row.pack_start(self.checks[item], False, False, 0)
            row.pack_start(self.notes[item], False, False, 0)
            listing.pack_start(row, False, False, 0)
        return listing

    @staticmethod
    def _text(text, wrap=Pango.WrapMode.WORD_CHAR):
        label = Gtk.Label(label=text, xalign=0)
        label.set_line_wrap(True)
        label.set_line_wrap_mode(wrap)
        label.set_max_width_chars(TEXT_WIDTH)
        label.get_style_context().add_class("help-text")
        return label

    def chosen(self):
        return [item for item, check in self.checks.items() if check.get_sensitive() and check.get_active()]

    def _show_state(self, selected=None):
        """Marca o que falta; o pronto fica marcado e apagado, e o que só se instala à mão, apagado com o nome dele."""
        for item, check in self.checks.items():
            missing, possible = self.state.missing(item), self.state.installable(item)
            wanted = item in selected if selected is not None else item not in OPTIONAL or self.state.items[item] == OUTDATED
            check.set_sensitive(missing and possible)
            check.set_active(not missing or (possible and wanted))
            if not missing:
                note = _("Ready.")
            elif possible:
                note = item_purpose(item)
            else:
                note = _("Install it with your system's package manager: {packages}").format(
                    packages=system_setup.manual_packages(item))
            self.notes[item].set_text(note)
        self.undo_button.set_visible(self.state.can_undo)
        self._sync_install()

    def _sync_install(self, *_args):
        self.install_button.set_sensitive(not self.busy and bool(self.chosen()))

    def focus_initial(self):
        first = next((self.checks[item] for item in self.chosen()), None)
        (first or self.close_button).grab_focus()

    # --- instalar e desfazer -----------------------------------------------------------------------------------------
    def _on_response(self, _dialog, response):
        """Instalar não fecha a janela, e ela não fecha no meio de uma instalação."""
        if response == Gtk.ResponseType.APPLY and not self.busy:
            self.start("install", self.chosen())
        elif not self.busy:
            return
        self.stop_emission_by_name("response")

    def start(self, action, items=()):
        if self.busy or (action == "install" and not items):
            return
        self._set_busy(True)
        self.fallback.hide()
        self.status_label.set_text(_(
            "Waiting for the administrator password, and then for the system. It can take a few minutes."))
        threading.Thread(target=self._work, args=(action, list(items)), name="fastpad-setup", daemon=True).start()

    def _work(self, action, items):
        try:
            outcome = self._start_over() if action == START_OVER else self._run(action, items)
        except Exception as exc:        # sem isto, a janela ficaria ocupada para sempre
            LOG.exception("The system setup failed")
            outcome = system_setup.Outcome("failed", tuple(items), str(exc))
        GLib.idle_add(self._finish, action, items, outcome)

    def _start_over(self):
        """Sem nada a desfazer, nem pede a senha."""
        outcome = self._run("undo", []) if self.state.can_undo else system_setup.Outcome("done")
        if outcome.kind == "done":
            system_setup.forget_offered()
        return outcome

    def _set_busy(self, busy):
        self.busy = busy
        for widget in (*self.checks.values(), self.undo_button, self.start_over_button, self.close_button):
            widget.set_sensitive(not busy)
        self._sync_install()

    def _finish(self, action, items, outcome):
        self._set_busy(False)
        self.state = self._read_state()
        # O que falhou continua marcado, para tentar de novo; o que não foi escolhido continua sem marcar.
        self._show_state(items if action == "install" else ())
        self.status_label.set_text("\n".join([self._message(action, outcome), *self._warnings(action, outcome)]))
        if outcome.kind in ("no-password", "failed"):
            PLAYER.play("error")
            retry = [item for item in items if system_setup.item_name(item) in outcome.failed] or items
            self.command_label.set_text(system_setup.terminal_command("install" if action == "install" else "undo", retry))
            self.fallback.show()
            self.copy_button.grab_focus()
        elif self.chosen():
            self.install_button.grab_focus()
        else:
            self.close_button.grab_focus()
        if outcome.kind == "done" and action == "install":
            self.close_button.set_label(_("Close"))
        return GLib.SOURCE_REMOVE

    def _message(self, action, outcome):
        if outcome.kind == "cancelled":
            return _("The password was canceled. Nothing was changed.")
        if outcome.kind == "no-password":
            return _("The password window did not open. Paste this command in a terminal:")
        if outcome.kind == "failed":
            names = ", ".join(item_title(item, self.state.manager) for item in outcome.failed)
            text = (_("Could not complete: {names}. To try in a terminal, paste this command:").format(names=names)
                    if names else _("Could not complete. To try in a terminal, paste this command:"))
            return f"{outcome.detail}\n{text}" if outcome.detail else text
        if action == START_OVER:
            return _("Undone. The next time FastPad opens is the first one again; the installed programs stay.")
        if action == "undo":
            return _("Undone. The keyboard permission may last until the computer restarts.")
        return _("Done. What you chose is installed.")

    @staticmethod
    def _warnings(action, outcome):
        texts = {system_setup.RESTART_ADAPTER: _("The Bluetooth adapter did not go back to the default. Restart the computer.")}
        texts[system_setup.RESTART_LOGIN] = _("The login screen only changes after the computer restarts.")
        if action == "install":         # ao desfazer, a mensagem já fala da permissão do teclado
            texts[system_setup.RESTART_KEYBOARD] = _("The keyboard permission only takes effect after the computer restarts.")
        return [texts[warning] for warning in outcome.warnings if warning in texts]

    def _copy_command(self, *_args):
        clipboard = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
        clipboard.set_text(self.command_label.get_text(), -1)
        clipboard.store()               # continua lá depois de o FastPad fechar
        self.copy_button.set_label(_("Copied"))
