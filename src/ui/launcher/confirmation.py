"""A confirmação "Deseja abrir?": SIM, NÃO e "não perguntar novamente"."""
from __future__ import annotations

import logging

from evdev import ecodes

from config.store import STORE
from i18n import _
from system.sounds import PLAYER
from ui import hints
from ui.components.button import Button
from ui.components.check_option import CheckOption
from ui.gtk import GLib, Gtk

LOG = logging.getLogger("fastpad")


class ConfirmationMixin:
    def render_confirmation(self):
        self.cancel_app_request()       # escolheu este: o que ainda se procurava não abre por cima da pergunta
        self._transition_view(self._build_confirmation)

    def _build_confirmation(self):
        self.mode = "confirm"
        self.selection = 0  # 0 = yes, 1 = no
        self.clear_view()
        app_name = self.current_app.get("name", _("application"))
        self.add_heading(_("Open {name}?").format(name=app_name), _("Do you want to launch this application?"))

        choices = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=18)
        choices.set_halign(Gtk.Align.CENTER)
        choices.set_valign(Gtk.Align.CENTER)
        choices.set_hexpand(False)
        choices.set_vexpand(False)
        self.yes_button = Button(on_click=lambda _button: self.launch(), style="choice", size=(230, 124), focusable=False)
        self.no_button = Button(on_click=lambda _button: self.back_to_picker(sound=None), style="choice", size=(230, 124), focusable=False)
        for button, title in (
            (self.yes_button, _("YES")),
            (self.no_button, _("NO")),
        ):
            # Keep SIM/NÃO centered in the full card while positioning the
            # A/B keycap close to the lower edge as a separate overlay.
            content = Gtk.Overlay()
            content.set_halign(Gtk.Align.FILL)
            content.set_valign(Gtk.Align.FILL)
            content.set_hexpand(True)
            content.set_vexpand(True)
            title_label = Gtk.Label(label=title)
            title_label.set_halign(Gtk.Align.CENTER)
            title_label.set_valign(Gtk.Align.CENTER)
            title_label.set_hexpand(True)
            title_label.set_vexpand(True)
            title_label.get_style_context().add_class("choice-title")
            content.add(title_label)
            button.add(content)
        for button, style in ((self.yes_button, "yes"), (self.no_button, "no")):
            context = button.get_style_context()
            context.add_class(style)
            context.add_class("unselected")
            button.set_relief(Gtk.ReliefStyle.NONE)
        choices.pack_start(self.yes_button, False, False, 0)
        choices.pack_start(self.no_button, False, False, 0)
        self.root.pack_start(choices, True, True, 0)

        self.confirm_checkbox = CheckOption(
            active=not self.config.get("confirm_before_launch", True), on_toggle=self.on_confirm_checkbox)
        checkbox_content = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        glyph_box = self._button_glyph(
            hints.confirm_glyph(self.input_tracker.mode, self.button_mapping, ecodes, self.keyboard_mapping))
        self.confirm_glyph_label = glyph_box.get_children()[0]
        checkbox_content.pack_start(glyph_box, False, False, 0)
        checkbox_label = Gtk.Label(label=_("Don't ask again"))
        checkbox_label.get_style_context().add_class("checkbox-caption")
        checkbox_content.pack_start(checkbox_label, False, False, 0)
        self.confirm_checkbox.add(checkbox_content)
        self.confirm_checkbox.set_halign(Gtk.Align.CENTER)
        self.root.pack_start(self.confirm_checkbox, False, False, 2)
        self.add_hint("confirm")
        self.update_confirmation_selection()

    def update_confirmation_selection(self):
        for index, button in enumerate((self.yes_button, self.no_button)):
            context = button.get_style_context()
            if index == self.selection:
                context.add_class("selected")
                context.remove_class("unselected")
            else:
                context.remove_class("selected")
                context.add_class("unselected")
        LOG.debug("Confirmation selection updated: %s", "Yes" if self.selection == 0 else "No")

    def on_confirm_checkbox(self, checkbox):
        enabled = not checkbox.get_active()
        self.config["confirm_before_launch"] = enabled
        shown = {key: value for key, value in self.config.items() if not key.startswith("_")}
        try:
            STORE.update(lambda data: data.update(confirm_before_launch=enabled), base=shown)
        except OSError:
            LOG.exception("Could not save the option; it lasts only until the Launcher closes")
            PLAYER.play("error")
        LOG.info(
            "Confirmation before starting: %s",
            "on" if self.config["confirm_before_launch"] else "off",
        )

    def toggle_confirm_checkbox(self):
        if self.confirm_checkbox is not None:
            self.confirm_checkbox.confirm()

    def back_to_picker(self, sound="back"):
        """`sound`: o de voltar; None pelo botão NÃO, que já tem o de apertar."""
        if self.closed:
            return GLib.SOURCE_REMOVE
        PLAYER.play(sound)
        self.render_picker()
        return GLib.SOURCE_REMOVE
