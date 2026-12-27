"""Abas do Launcher: qual está à vista e como se passa de uma para a outra."""
from __future__ import annotations

import logging

from input import mode as input_mode
from launcher import tabs as tab_rules
from launcher.rules import TAB_MODES
from system.sounds import PLAYER
from ui import hints
from ui.gtk import GLib, Gtk
from ui.launcher import screen as screens_module
from ui.launcher.tab_bar import TabBar

LOG = logging.getLogger("fastpad")


class TabsMixin:
    def setup_tabs(self):
        """Na abertura, o menu rápido."""
        self.screens = [make(self) for make in screens_module.SCREENS]
        self.quick_menu = next(each for each in self.screens if isinstance(each, screens_module.QuickMenu))
        self.screen = self.quick_menu
        self.tab_bar = None
        self.screen_stack = None
        self.tab_button_held = None     # LB, RB, LT ou RT de algum atalho, à espera de ser solto

    @property
    def acting_mode(self):
        """O que os botões e as direções fazem agora: com a seleção nos botões do canto, o mesmo em qualquer aba."""
        return "picker" if self.mode in TAB_MODES and self.focus_target != "apps" else self.mode

    def add_tab_bar(self, header):
        self.tab_bar = TabBar(self.screens, lambda position: self.show_screen(self.screens[position], sound=None), self.sizes.tab_icon)
        self.tab_bar.set_halign(Gtk.Align.CENTER)
        self.tab_bar.set_valign(Gtk.Align.CENTER)
        self.update_tab_keys()
        header.add(self.tab_bar)

    def update_tab_keys(self):
        if self.tab_bar is not None:
            self.tab_bar.set_keys(*hints.tab_keys(self.input_tracker.mode))
        for rail in (self.category_rail, self.choice_rail, self.programs_view and self.programs_view.rail):
            if rail is not None:
                rail.set_keys(*hints.category_keys(self.input_tracker.mode))

    def show_current_screen(self):
        """Põe na área do meio o conteúdo da aba atual e acerta a barra e a legenda."""
        content = self.screen_stack.get_child_by_name(self.screen.id)
        if content is None:
            content = self.screen.build()
            content.show_all()
            self.screen_stack.add_named(content, self.screen.id)
        self.screen_stack.set_visible_child(content)
        self.mode = self.screen.mode
        self.tab_bar.set_current(self.screens.index(self.screen))
        if self.hint_label is not None:
            self.hint_label.set_text(self.hint_text_for(self.hint_kind))
        self.screen.shown()

    def show_screen(self, target, sound="tab"):
        """Troca de aba: só o conteúdo muda, a barra fica parada. `sound`: None pelo clique, que já tem o do botão."""
        if (self.closed or self.mode not in TAB_MODES or self.view_transitioning or self.app_editor_active
                or target is self.screen or self.changing_displays):
            return GLib.SOURCE_REMOVE
        PLAYER.play(sound)
        self.screen.hidden()
        self.screen = target
        self.focus_target = self.default_focus_target()
        self.side_step = (float("-inf"), 0)
        self.show_current_screen()
        self.update_picker_selection(animate=False)
        LOG.info("Launcher tab: %s", target.id)
        return GLib.SOURCE_REMOVE

    def change_tab(self, direction):
        return self.show_screen(tab_rules.step_within(self.screens, self.screen, direction))

    def handle_switch_button(self, event):
        """LB e RB trocam de aba, e LT e RT, de categoria, se não têm outra função no mapa de botões. True: o botão era para isto.

        O que faz parte de um atalho espera ser solto: apertar outro botão junto cancela a troca."""
        if event.value == 0:
            held, self.tab_button_held = self.tab_button_held, None
            if held != event.code:
                return False
        elif event.value == 1:
            self.tab_button_held = None
            on_tabs = event.code in tab_rules.TAB_BUTTONS and self.mode in TAB_MODES
            on_categories = event.code in tab_rules.CATEGORY_BUTTONS and self.has_categories
            if (not (on_tabs or on_categories) or event.code in self.button_mapping.values() or self.app_editor_active or len(self.pad_shortcut.held) > 1):
                return False
            self.note_gamepad_activity()
            if tab_rules.button_waits_release(self.config, event.code, self._shortcut_home_codes()):
                self.tab_button_held = event.code
                return True
        else:
            return False
        if event.code in tab_rules.TAB_BUTTONS:
            GLib.idle_add(self.change_tab, tab_rules.TAB_BUTTONS[event.code])
        else:
            GLib.idle_add(self.change_category, tab_rules.CATEGORY_BUTTONS[event.code])
        return True

    def screen_uses(self, intent):
        """A aba atual quis este botão para si?"""
        action = {"open-selected": "confirm", "edit-app": "edit", "close-app": "close", "back": "back"}.get(intent)
        if self.mode not in TAB_MODES or action is None or (action == "confirm" and self.focus_target != "apps"):
            return False
        return self.screen.perform(action)

    def show_tab_tooltips(self):
        if self.tab_bar is not None:
            self.tab_bar.show_tooltips(self.input_tracker.mode != input_mode.GAMEPAD)
