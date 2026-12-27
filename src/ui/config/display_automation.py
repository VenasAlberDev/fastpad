"""A automação, na seção "Monitores": um campo escolhe o que acontece ("LG TV conectado"); os outros, o script a
executar, pelo caminho dele. Cada escolha é gravada na hora, e o caminho, quando a escrita para num arquivo que existe ou ao sair do
campo; quem cumpre as regras é o serviço do FastPad."""
from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from typing import Callable, NamedTuple

from i18n import _
from system.displays import rules as display_rules, scripts
from system.displays.automation_rules import CONNECTED, DISCONNECTED, PROFILE, Rule, valid
from ui.common import timers
from ui.common.dialogs import UI_GAP_M, UI_GAP_S
from ui.components.button import Button
from ui.components.component import on_focus_moved
from ui.components.dropdown import Dropdown
from ui.components.text_field import TextField
from ui.gtk import GLib, Gtk

PAUSE_MS = 600               # sem escrever por este tempo, o caminho que já serve é gravado


class AutomationHost(NamedTuple):
    """O que a automação pede à janela: as regras gravadas, a escolha de um arquivo e o teclado virtual."""
    load: Callable[[], tuple]
    save: Callable[[tuple], str]             # devolve o erro, ou ""
    pick_script: Callable                    # (pasta em que abre) -> Path ou None
    edit_text: Callable                      # (campo)


def labeled_row(labels, text, *items):
    """O nome à esquerda, na largura do grupo `labels`, e os itens ao lado; o primeiro ocupa o que sobra."""
    row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=UI_GAP_S)
    label = Gtk.Label(label=text, xalign=0)
    label.set_margin_end(UI_GAP_M)
    labels.add_widget(label)
    row.pack_start(label, False, False, 0)
    for item in items:
        row.pack_start(item, item is items[0], True, 0)
    return row


def switch_row(labels, text, switch, *items):
    """A chave na coluna dos outros controles, do tamanho dela, com o nome na dos nomes."""
    row = labeled_row(labels, text, switch, *items)
    row.set_child_packing(switch, False, False, 0, Gtk.PackType.START)
    switch.get_accessible().set_name(text)
    return row


def event_text(rule):
    if rule.event == PROFILE:
        return _("Profile “{name}” activated").format(name=rule.profile)
    text = _("{monitor} connected") if rule.event == CONNECTED else _("{monitor} disconnected")
    return text.format(monitor=rule.monitor_name or rule.monitor)


def event_of(rule):
    return rule.event, rule.monitor or rule.profile


class Automation(Gtk.Box):
    """`tell(texto)`: um problema, ou "" quando ele passou; `leave()`: leva o foco para fora, sem nada aqui que o aceite."""

    def __init__(self, window, service, host: AutomationHost, labels, *, tell, leave):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=UI_GAP_M)
        self._window, self._service, self._host = window, service, host
        self._tell, self._leave = tell, leave
        self._state = None
        self._filling = False
        self._rules = list(host.load())
        self._profiles = []
        self._events: list[Rule] = []        # um por acontecimento; sem script, é um que não tem regra
        self._saved_text = ""                # o que a regra tem; diferente do campo: ainda por gravar
        self._refused = None                 # o último texto que não servia
        self._pause = None

        self.notice = Gtk.Label(label=_("The FastPad service is not running; the rules only work with it."), xalign=0)
        self.notice.set_line_wrap(True)
        self.notice.set_max_width_chars(60)
        self.notice.set_no_show_all(True)
        self.pack_start(self.notice, False, False, 0)
        self.event_dropdown = Dropdown(empty_text=_("Connect a monitor to choose it"), on_select=self._on_event)
        self.script_field = TextField("", _("Path of the file, or empty to run nothing"), self._on_script_confirmed)
        self.script_field.connect("changed", self._on_script_changed)
        self.connect("destroy", self._forget_pause)
        on_focus_moved(self.script_field, lambda focus: focus is self.script_field or self.save_script())
        self.browse_button = Button(on_click=self._on_browse, size=(48, 48), tooltip=_("Choose the file"))
        self.browse_button.add(Gtk.Image.new_from_icon_name("folder-open-symbolic", Gtk.IconSize.BUTTON))
        self.pack_start(labeled_row(labels, _("When"), self.event_dropdown), False, False, 0)
        self.pack_start(labeled_row(labels, _("Run script"), self.script_field, self.browse_button), False, False, 0)
        self.load_label = Gtk.Label(xalign=0)                # só numa regra antiga, que ainda aplica um perfil
        self.load_label.set_line_wrap(True)
        self.unload_button = Button(_("Stop applying"), lambda _button: self._store(load=""), size=(-1, 48))
        self.load_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=UI_GAP_S)
        self.load_row.pack_start(self.load_label, True, True, 0)
        self.load_row.pack_start(self.unload_button, False, False, 0)
        self.load_row.show_all()
        self.load_row.set_no_show_all(True)
        self.pack_start(self.load_row, False, False, 0)
        self._show()

    # --- mostrar
    def refresh(self, state, profiles=None):
        """As telas de agora e os perfis do autorandr, cuja ativação pode executar um script; None: os mesmos de antes."""
        self._state = state
        if profiles is not None:
            self._profiles = profiles
        self.notice.set_visible(not self._service.automation_running())
        self._show()

    def _show(self, stored=None):
        """Refaz os acontecimentos com os monitores e perfis de agora, sem trocar o escolhido nem o que está sendo escrito.
        `stored`: como ficou a regra escolhida, que acaba de ser gravada."""
        current = stored or self._current()
        typed = self.script_field.get_text() if self._typed() else None
        self._events = self._possible_events()
        keys = [event_of(rule) for rule in self._events]
        if current in self._events:          # duas regras podem ter o mesmo acontecimento
            active = self._events.index(current)
        elif current is not None and event_of(current) in keys:
            active = keys.index(event_of(current))
        else:                                # o primeiro que já tem regra
            active = next((index for index, rule in enumerate(self._events) if valid(rule)), 0)
        self._filling = True
        try:
            self._fill(self.event_dropdown, [self._event_label(rule) for rule in self._events], active)
        finally:
            self._filling = False
        self._show_rule()
        if typed is not None and current is not None and event_of(current) in keys:
            self.script_field.set_text(typed)

    def _possible_events(self):
        """Os das regras gravadas, e ainda conectar e desconectar cada monitor de fora e ativar cada perfil."""
        state = self._state
        monitors = [each for each in display_rules.ordered(state) if not each.builtin] if state else []
        blank = [Rule(event, monitor=each.identity, monitor_name=each.name)
                 for each in monitors for event in (CONNECTED, DISCONNECTED)]
        blank += [Rule(PROFILE, profile=name) for name in self._profiles]
        ruled = {event_of(rule) for rule in self._rules}
        return [*self._rules, *(rule for rule in blank if event_of(rule) not in ruled)]

    @staticmethod
    def _event_label(rule):
        return f"● {event_text(rule)}" if valid(rule) else event_text(rule)

    def _current(self):
        index = self.event_dropdown.get_active()
        return self._events[index] if 0 <= index < len(self._events) else None

    def _show_rule(self):
        rule = self._current()
        script, load = (rule.script, rule.load) if rule else ("", "")
        self._saved_text, self._refused = str(scripts.path_of(script)) if script else "", None
        if self._typed():                    # o mesmo texto levaria o cursor para o começo
            self.script_field.set_text(self._saved_text)
        self.load_label.set_text(_("It also applies the autorandr profile “{name}”.").format(name=load))
        usable = {self.event_dropdown: bool(self._events), self.script_field: rule is not None,
                  self.browse_button: rule is not None}
        focus = self._window.get_focus()
        if focus in usable and not usable[focus]:
            if usable[self.browse_button]:
                self.browse_button.grab_focus()
            else:
                self._leave()
        for item, can_use in usable.items():
            item.set_sensitive(can_use)
        if focus is self.unload_button and not load:
            self.browse_button.grab_focus()
        self.load_row.set_visible(bool(load))

    @staticmethod
    def _fill(dropdown, texts, active):
        if dropdown.items != texts:
            dropdown.remove_all()
            for text in texts:
                dropdown.append_text(text)
        dropdown.set_active(active if texts else -1)

    # --- escolher, que já grava
    def _on_event(self, _index):
        if not self._filling:
            self._show_rule()

    def _typed(self):
        """Há no campo um caminho ainda por gravar?"""
        return self.script_field.get_text() != self._saved_text

    def _forget_pause(self, *_args):
        self._pause = timers.cancel(self._pause)

    def _on_script_changed(self, _field):
        self._forget_pause()
        if self._typed():
            self._pause = GLib.timeout_add(PAUSE_MS, self._on_pause)

    def _on_pause(self):
        """Um clique em lugar vazio não tira o foco do campo. O caminho pela metade, ou apagado, espera a pessoa sair dele."""
        self._pause = None
        script = scripts.from_text(self.script_field.get_text())
        if script and self._service.script_problem(script) != scripts.MISSING:
            self.save_script()
        return GLib.SOURCE_REMOVE

    def _on_script_confirmed(self, field):
        """O A, ou o Enter: grava o que foi escrito ou colado; sem nada novo, abre o teclado virtual."""
        if self._typed() and field.get_text() != self._refused:
            self.save_script()
            return
        self._host.edit_text(field)
        self.save_script()

    def save_script(self):
        """Grava o caminho do campo, se mudou. O que não existe fica no campo, com o aviso, e a regra não muda."""
        text = self.script_field.get_text()
        if not self._typed() or text == self._refused or self._current() is None:
            return
        script = scripts.from_text(text)
        problem = self._service.script_problem(script) if script else ""
        if problem == scripts.MISSING:
            self._refused = text
            self._tell(_("There is no file at this path; the rule did not change: {path}").format(path=script))
            return
        if self._store(script=script) and problem:
            self._tell(_("Rule saved, but the file has no permission to run. Allow it in the file's properties."))

    def _on_browse(self, _button):
        script = scripts.from_text(self.script_field.get_text())
        folder = scripts.path_of(script).parent if script else Path.home()
        path = self._host.pick_script(folder if folder.is_dir() else Path.home())
        if path is not None:
            self.script_field.set_text(str(path))
            self.save_script()

    def _store(self, **change):
        self._saved_text = self.script_field.get_text()      # o que sai daqui é a regra gravada, ou a de antes se falhar
        before = self._current()
        wanted = replace(before, **change)
        others = [rule for rule in self._rules if rule != before]
        if not valid(wanted):                # sem nada a fazer: a regra sai
            changed = others
        elif before in self._rules:
            changed = [wanted if rule == before else rule for rule in self._rules]
        else:
            changed = [*others, wanted]
        error = self._host.save(tuple(changed))
        if error:
            self._tell(_("Could not save it: {error}").format(error=error))
        else:
            self._rules = changed
            self._tell("")                   # o aviso de antes já não vale
        self._show(None if error else wanted)
        return not error
