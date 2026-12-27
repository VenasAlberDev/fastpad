"""Seção "Telas de login e bloqueio": ligar a de bloqueio, instalar a de login e escolher a imagem de fundo das duas."""
from __future__ import annotations

from pathlib import Path

from i18n import _
from system import lock_service
from system.login_files import LARGEST
from system.system_setup import LOGIN
from ui.common.dialogs import UI_GAP_M, UI_GAP_S
from ui.components.button import Button
from ui.components.section import Section
from ui.components.switch import Switch
from ui.config.file_picker import FilePicker
from ui.config.login_setup import login_choice_text
from ui.gtk import GdkPixbuf, GLib, Gtk, Pango


def is_picture(path):
    """Uma imagem que o GTK abre e a tela de login aceita; confere pelo começo do arquivo, sem abri-la toda."""
    try:
        return path.stat().st_size <= LARGEST and GdkPixbuf.Pixbuf.get_file_info(str(path))[0] is not None
    except OSError:
        return False


class ScreensSectionMixin:
    def _build_screens_section(self, root):
        self.screens_section = Section(_("Login and lock screens"))
        usable = lock_service.available()
        self.lock_screen = Switch(_("Use the FastPad lock screen"), self.data["lock_screen"],
                                  lambda *_args: self.save_screens())
        self.lock_screen.set_halign(Gtk.Align.START)
        self.lock_screen.set_sensitive(usable or self.data["lock_screen"])
        self.screens_section.pack_start(self.lock_screen, False, False, 0)
        self.screens_section.pack_start(self._screens_note(
            _("Unlocks with the controller. Cinnamon still checks the password, and its screen appears if this one fails.")
            if usable else _("Needs the Cinnamon lock screen (cinnamon-screensaver), which was not found.")), False, False, 0)

        # O estado fica à esquerda, e não no botão: "Tela de login..." abre a janela que a troca.
        self.login_state = Gtk.Label(xalign=0)
        self.login_button = Button(_("Login screen…"), self.open_login_setup, size=(190, 44))
        self.login_row = self._screens_row(self.login_button, self.login_state)
        self.login_row.set_no_show_all(True)

        self.login_background = self.data["login_background"]
        self.background_name = Gtk.Label(xalign=0)
        self.background_name.set_ellipsize(Pango.EllipsizeMode.MIDDLE)
        self.background_button = Button(_("Background image…"), self.choose_background, size=(190, 44))
        self.background_reset = Button(_("Use the original"), self.reset_background, size=(170, 44))
        self._screens_row(self.background_button, self.background_reset, self.background_name)
        self._show_background()
        self.refresh_login_state()
        root.pack_start(self.screens_section, False, False, 0)

    @staticmethod
    def _screens_note(text):
        note = Gtk.Label(label=text, xalign=0)
        note.set_line_wrap(True)
        note.get_style_context().add_class("help-text")
        return note

    def _screens_row(self, *widgets):
        row = Gtk.Box(spacing=UI_GAP_S)
        for widget in widgets:
            row.pack_start(widget, False, False, 0)
        widgets[-1].set_margin_start(UI_GAP_M - UI_GAP_S)
        self.screens_section.pack_start(row, False, False, 0)
        return row

    def save_screens(self):
        """Vale na hora, sem sair da janela, como a escolha da tela de login: a pessoa bloqueia para ver como ficou. O resto
        do que foi mudado na janela continua esperando a hora de salvar."""
        screens = self.collect_screens_config()
        if self._update_store(lambda current: current.update(screens)):
            self.data.update(screens)
            self.saved_data.update(screens)

    def collect_screens_config(self):
        return {"lock_screen": self.lock_screen.get_active(), "login_background": self.login_background}

    # --- a tela de login ---------------------------------------------------------------------------------------------
    def open_login_setup(self, *_args):
        self.open_system_setup(only=(LOGIN,))

    def refresh_login_state(self):
        """A linha só aparece onde a tela de login pode ser instalada (`system_setup`)."""
        possible = LOGIN in self.setup_state.items
        self.login_row.set_no_show_all(not possible)
        if possible:
            self.login_state.set_text(login_choice_text(self.setup_state.login))
            self.login_row.show_all()
        else:
            self.login_row.hide()

    # --- o fundo -----------------------------------------------------------------------------------------------------
    def _show_background(self):
        self.background_name.set_text(Path(self.login_background).name if self.login_background else _("FastPad image"))
        self.background_name.set_tooltip_text(self.login_background or None)
        self.background_reset.set_sensitive(bool(self.login_background))

    def choose_background(self, *_args):
        """Escolhe pelas pastas, a partir da imagem atual ou da pasta de imagens da pessoa."""
        current = Path(self.login_background).parent if self.login_background else None
        pictures = GLib.get_user_special_dir(GLib.UserDirectory.DIRECTORY_PICTURES)
        folder = next((place for place in (current, pictures and Path(pictures)) if place and place.is_dir()), Path.home())
        picker = FilePicker(self.win, _("Choose the background image"), folder, track=self._track_navigation_window)
        picker.connect("key-press-event", self.on_keyboard_key)
        picker.show_all()
        accepted = picker.run() == Gtk.ResponseType.ACCEPT
        picker.destroy()
        if accepted:
            self.use_background(picker.selected)
        self.background_button.grab_focus()

    def use_background(self, path):
        if not is_picture(path):
            self.status.set_text(_("“{name}” is not an image that can be used (up to {size} MB).").format(
                name=path.name, size=LARGEST // (1024 * 1024)))
            return
        self.login_background = str(path)
        self._show_background()
        self.status.set_text("")
        self.save_screens()

    def reset_background(self, *_args):
        self.login_background = ""
        self._show_background()
        self.save_screens()
        self.background_button.grab_focus()         # o botão que tinha o foco se apagou
