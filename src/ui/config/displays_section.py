"""Seção "Monitores": a TV, a automação, a escala própria de cada tela e a volta ao que veio de fábrica.

O modo, a resolução, a taxa e a escala ficam na aba Tela e som do Launcher, e o FastPad lembra sozinho o que a pessoa manteve.
Mensagens, só para o que deu errado.
"""
from __future__ import annotations

from config.store import STORE
from i18n import _
from system.displays.automation_rules import rules_from_json, rules_to_json
from system.displays.service import DisplayService
from system.displays.tv_service import TvService
from ui.common import display_reset
from ui.common.dialogs import UI_GAP_L, UI_GAP_M
from ui.components.button import Button
from ui.components.component import contains
from ui.components.dialog import MessageDialog
from ui.components.info_button import InfoButton
from ui.components.section import Section
from ui.components.switch import Switch
from ui.config.display_automation import Automation, AutomationHost, labeled_row, switch_row
from ui.config.file_picker import FilePicker
from ui.config.tv_part import TvPart
from ui.gtk import GLib, Gtk


def _note(text):
    label = Gtk.Label(label=text, xalign=0)
    label.get_style_context().add_class("help-text")
    label.set_line_wrap(True)
    return label


class DisplaysSection(Section):
    """`service`: um `DisplayService`, ou outro com os mesmos métodos; `start` o começa e `close` o fecha. `make_tv(labels)` faz a
    parte da TV, um `TvPart`.

    `tell(texto)`: um problema, ou "" quando ele passou; `leave()`: leva o foco para fora da seção."""

    def __init__(self, window, service, host: AutomationHost, make_tv, *, tell, leave, track=None):
        super().__init__(_("Monitors"))
        self._window, self._service, self._tell, self._leave = window, service, tell, leave
        self._track = track
        self._state = None
        self._filling = False                                # a chave muda pelo código, não pela pessoa
        self._closed = False
        self.note = _note(_("The monitors can only be changed in a Cinnamon session."))
        self.note.set_no_show_all(True)
        self.pack_start(self.note, False, False, 0)
        self.rows = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=UI_GAP_M)
        labels = Gtk.SizeGroup(mode=Gtk.SizeGroupMode.HORIZONTAL)
        self.tv = make_tv(labels)
        self.rows.pack_start(self.tv, False, False, 0)
        self.automation = Automation(window, service, host, labels, tell=tell, leave=leave)
        self.automation.set_margin_top(UI_GAP_L - UI_GAP_M)          # cada assunto, um grupo
        self.rows.pack_start(self.automation, False, False, 0)
        self._build_own_scale(labels)
        self._build_reset(labels)
        self.rows.show_all()
        self.rows.set_no_show_all(True)
        self.rows.hide()                                     # até a primeira leitura das telas
        self.pack_start(self.rows, False, False, 0)
        self._explain()

    def start(self):
        self._service.start(self.take)

    def close(self):
        self._closed = True
        self.automation.save_script()                        # colado e fechado, sem sair do campo
        self.tv.close()
        self._service.close()

    # --- montagem
    def _build_own_scale(self, labels):
        self.scale_switch = Switch(on_toggle=self._on_own_scale)
        self.scale_info = InfoButton(
            _("Experimental: a scale for each screen. It is Cinnamon's own option, and it can make "
              "programs and games slower. It works right away."))
        self.scale_info.set_valign(Gtk.Align.CENTER)
        self.scale_row = switch_row(labels, _("Scale per screen (Experimental)"), self.scale_switch, self.scale_info)
        self.scale_row.set_margin_top(UI_GAP_L - UI_GAP_M)
        self.scale_row.show_all()
        self.scale_row.set_no_show_all(True)
        self.scale_row.hide()
        self.rows.pack_start(self.scale_row, False, False, 0)

    def _build_reset(self, labels):
        self.reset_button = Button(_("Reset"), self._on_reset)
        self.reset_button.set_halign(Gtk.Align.START)
        self.reset_row = labeled_row(labels, _("Screens"), self.reset_button)
        self.reset_row.set_margin_top(UI_GAP_L - UI_GAP_M)
        self.rows.pack_start(self.reset_row, False, False, 0)

    # --- do sistema para a seção
    @property
    def state(self):
        return self._state

    def take(self, state):
        """O estado de agora; None fora do Cinnamon."""
        before, self._state = self._state, state
        if state is None:
            if contains(self, self._window.get_focus()):
                self._leave()
            self.rows.hide()
            self._explain()
            return
        self.rows.show()
        self._explain()
        if before is None or (before.monitors, before.layout, before.layout_mode) != (state.monitors, state.layout, state.layout_mode):
            self.tv.refresh(state)
            self.automation.refresh(state)
            self.read_profiles()
            self._service.read_own_scale(self._show_own_scale)

    def _explain(self):
        """Só fora do Cinnamon, em que a seção fica vazia."""
        self.note.set_visible(self._state is None)

    def read_profiles(self):
        """Ativar um perfil do autorandr pode executar um script: só os nomes interessam aqui."""
        def show(profiles, error):
            if self._closed:
                return
            if error:
                self._tell(_("Could not read the autorandr profiles: {error}").format(error=error))
            self.automation.refresh(self._state, [each.name for each in profiles])
        if self._service.has_profiles():
            self._service.read_profiles(show)

    # --- uma escala em cada tela
    def _show_own_scale(self, enabled):
        if self._closed or self.scale_switch.get_busy():
            return
        if enabled is None and contains(self.scale_row, self._window.get_focus()):
            self._leave()
        self.scale_row.set_visible(enabled is not None)
        self._filling = True
        self.scale_switch.set_active(bool(enabled))
        self._filling = False

    def _on_own_scale(self, switch):
        if self._filling:
            return

        def done(error):
            if self._closed:
                return
            switch.set_busy(False)
            self._tell(_("Could not save it: {error}").format(error=error) if error else "")
            self._service.read_own_scale(self._show_own_scale)       # o que ficou valendo no sistema
        switch.set_busy(True)
        self._service.set_own_scale(switch.get_active(), done)


    # --- redefinir
    def _on_reset(self, _button):
        answer = MessageDialog(
            self._window, *display_reset.question_texts(),
            ((_("Cancel"), Gtk.ResponseType.CANCEL), (_("Reset"), Gtk.ResponseType.OK)), self._track, Gtk.MessageType.QUESTION).ask()
        if answer != Gtk.ResponseType.OK or self._closed:
            return

        def done(error):
            if self._closed:
                return
            self.reset_button.set_sensitive(True)
            self._tell(display_reset.problem_text(error))
        if contains(self.reset_row, self._window.get_focus()):
            self._leave()
        self.reset_button.set_sensitive(False)
        self._service.reset(done)


class DisplaysSectionMixin:
    _displays_problem = ""

    def _build_displays_section(self, root):
        self.displays_section = DisplaysSection(
            self.win, DisplayService(GLib.idle_add),
            AutomationHost(self._load_display_rules, self._save_display_rules, self._pick_display_script,
                           lambda field: self.open_virtual_keyboard(field, self.win)),
            self._build_tv_part, tell=self._tell_displays, leave=self._leave_displays,
            track=self._track_navigation_window)
        root.pack_start(self.displays_section, False, False, 0)

    def _build_tv_part(self, labels):
        return TvPart(self.win, TvService(GLib.idle_add), labels, tell=self._tell_displays, leave=self._leave_displays,
                      open_keyboard=self.open_virtual_keyboard, track=self._track_navigation_window,
                      on_key_press=self.on_keyboard_key)

    def _leave_displays(self):
        self.bluetooth_button.grab_focus()

    def _tell_displays(self, text):
        """No rodapé. Vazio só apaga o que a seção escreveu, e não o aviso de outra."""
        if text:
            self.status.set_text(text)
        elif self._displays_problem and self.status.get_text() == self._displays_problem:
            self.status.set_text(self.idle_status())
        self._displays_problem = text

    @staticmethod
    def _load_display_rules():
        return rules_from_json(STORE.load().get("display_rules"))

    @staticmethod
    def _save_display_rules(rules):
        """Na hora, como os outros processos as leem; `Editor._save` não as conhece e não as desfaz."""
        try:
            STORE.update(lambda data: data.update(display_rules=rules_to_json(rules)))
        except OSError as exc:
            return exc.strerror or str(exc)
        return ""

    def _pick_display_script(self, folder):
        picker = FilePicker(self.win, _("Choose script"), folder, track=self._track_navigation_window)
        picker.connect("key-press-event", self.on_keyboard_key)
        picker.show_all()
        accepted = picker.run() == Gtk.ResponseType.ACCEPT
        picker.destroy()
        return picker.selected if accepted else None
