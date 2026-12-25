"""Todos os aplicativos no Launcher: ler o menu, andar nele, abrir um programa, pô-lo no menu rápido e tirá-lo de lá."""
from __future__ import annotations

import logging

from evdev import ecodes

from config.store import STORE
from devices.gamepad_reader import HAT_AXES
from i18n import _
from launcher import catalog
from launcher.categories import EVERY, LAUNCHERS
from system.sounds import PLAYER
from ui import hints
from ui.common import timers
from ui.common.installed_programs import read_menu
from ui.gtk import GLib, Gtk
from ui.launcher.programs_view import ProgramsView

LOG = logging.getLogger("fastpad")

HOLD_DELAY_MS, HOLD_STEP_MS = 420, 85           # direcional segurado: espera e depois repete
READ_DELAY_MS = 60                              # quem só passa pela aba não espera a leitura do menu


class ProgramsMixin:
    programs_view = None
    programs_holder = None
    programs_menu = None            # categorias do sistema; None: ainda não lidas
    programs_place = ("", {})       # categoria e programa em que ela estava, para quando a tela se refaz
    programs_message = ""           # aviso a mostrar na volta da pergunta da categoria
    programs_source = None
    hold_source = None

    def build_programs(self):
        self.programs_holder = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        if self.programs_menu is not None:
            self._fill_programs()
        return self.programs_holder

    def _fill_programs(self):
        self.programs_view = ProgramsView(
            self.programs_menu, self.content_width, lambda program: catalog.in_quick_menu(program, self.apps),
            self.open_program, self.sizes)
        self.update_tab_keys()
        self.programs_view.restore(*self.programs_place)
        self.programs_holder.pack_start(self.programs_view, True, True, 0)
        self.programs_holder.show_all()

    def show_programs(self):
        """A aba apareceu. O menu do sistema é lido uma vez, depois de ela já estar na tela."""
        if self.programs_view is not None and self.programs_menu is None:      # pode haver programa novo: lê de novo
            holder = self.programs_holder
            self.programs_view.destroy()
            self.forget_programs_view()
            self.programs_holder = holder
        if self.programs_view is None:
            self.programs_source = self.programs_source or GLib.timeout_add(READ_DELAY_MS, self._read_programs)
            return
        self.programs_view.refresh()                # o menu rápido pode ter mudado
        self._show_programs_message()

    def _show_programs_message(self):
        if self.programs_message:
            self.programs_view.show_message(self.programs_message)
            self.programs_message = ""

    def _read_programs(self):
        self.programs_source = None
        if not self.closed and self.mode == "programs" and self.programs_view is None:
            self.programs_menu = read_menu()
            LOG.info("All applications: %s categories", len(self.programs_menu))
            self._fill_programs()
            self.update_picker_selection(animate=False)
            self._show_programs_message()
        return GLib.SOURCE_REMOVE

    def leave_programs(self):
        self.stop_hold()
        self.programs_source = timers.cancel(self.programs_source)

    def forget_programs_view(self):
        """A tela vai se refazer: guarda onde se estava."""
        self.leave_programs()
        if self.programs_view is not None:
            category = self.programs_view.category
            self.programs_place = (category.id if category else "", self.programs_view.places)
        self.programs_view = self.programs_holder = None

    def programs_hint_text(self):
        return hints.programs_hint(self.input_tracker.mode, self.button_mapping, ecodes, self.keyboard_mapping)

    def move_in_programs(self, direction):
        return self.programs_view is not None and self.programs_view.move(direction)

    def open_program(self, program=None):
        """Como um cartão do menu rápido: o que já está aberto vem para a frente; o resto confirma, se for o caso, e abre."""
        view = self.programs_view
        program = program or (view and view.selected)
        if self.closed or self.mode != "programs" or not program:
            return
        LOG.info("Program chosen: %s (%s)", program.name, program.id)
        if program.shared:
            self.current_app = program.app
            self._open_chosen_program()
        else:
            self.open_or_activate(program.app, self._open_chosen_program)

    def _open_chosen_program(self):
        if self.config.get("confirm_before_launch", True):
            PLAYER.play("select")
            self.render_confirmation()
        else:
            self.launch()

    def toggle_quick_menu(self):
        """Y: põe o programa no fim do menu rápido; se já está lá, pergunta, e o segundo Y o retira."""
        view = self.programs_view
        program = view.selected if self.mode == "programs" and view else None
        if self.closed or program is None:
            return
        entry = catalog.quick_menu_entry(program, self.apps)
        if entry is None:
            choices = self.choices_to_add()
            if len(choices) > 1:
                self.ask_category(program)
            else:
                view.show_message(self.add_program(program, *choices))
        elif view.asking:
            self.remove_program(entry)
        else:
            PLAYER.play("select")
            button = hints.edit_label(self.input_tracker.mode, self.button_mapping, ecodes, self.keyboard_mapping)
            view.show_message(_("{name} is already in the quick menu. Press {button} again to remove it.").format(
                name=entry["name"], button=button), seconds=5, asking=True)

    def add_program(self, program, category):
        """Põe o programa no fim do menu rápido, na categoria dada; devolve o aviso a mostrar."""
        app = {**program.app, "tab": "" if category.id in (EVERY, LAUNCHERS) else category.id}
        if not self._change_quick_menu(lambda data: catalog.add_to_quick_menu(data, app)):
            PLAYER.play("error")
            return _("Could not save. {name} was not added.").format(name=program.name)
        PLAYER.play("check_on")
        LOG.info("Added to the quick menu: %s", program.name)
        self.selection = len(self.apps) - 1                     # no menu rápido, o cartão novo
        self.category_index = self.categories.index(category)
        self.remember_card()
        if self.programs_view is not None:
            self.programs_view.refresh()
        if not self.has_rail:
            return _("{name} was added to the quick menu.").format(name=program.name)
        return _("{name} was added to the quick menu, in {category}.").format(name=program.name, category=category.name)

    def remove_program(self, entry):
        place = self.apps.index(entry)
        if not self._change_quick_menu(lambda data: catalog.remove_from_quick_menu(data, entry)):
            PLAYER.play("error")
            self.programs_view.show_message(_("Could not save. {name} was not removed.").format(name=entry["name"]))
            return
        self.category_cards = {category: card - (card > place) for category, card in self.category_cards.items()}
        self.restore_card()
        PLAYER.play("check_off")
        LOG.info("Removed from the quick menu: %s", entry["name"])
        self.programs_view.refresh()
        self.programs_view.show_message(_("{name} was removed from the quick menu.").format(name=entry["name"]))

    def _change_quick_menu(self, change):
        """Grava a mudança na lista de aplicativos e a traz para o Launcher; False se não deu para gravar."""
        shown = {key: value for key, value in self.config.items() if not key.startswith("_")}

        def apply(data):
            change(data)                    # muda `data`; o que devolve não é a configuração
        try:
            saved = STORE.update(apply, base=shown)
        except OSError:
            LOG.exception("Could not change the quick menu")
            return False
        before = self.apps
        running = {before[index].get("name") for index in self.running_app_indices if index < len(before)}
        for key in ("applications", "default_application"):
            self.config[key] = saved[key]
        self.apps = list(saved["applications"])
        if self.apps[:len(before)] != before:           # a lista mudou por dentro: as posições não valem mais
            self.running_app_indices = {index for index, app in enumerate(self.apps) if app.get("name") in running}
            self.closing_app_indices.clear()
            self.closed_flash.clear()
        self.rebuild_quick_menu()
        return True

    # --- direcional segurado: listas de dezenas de programas
    def track_hold(self, event):
        """Começa ou para a repetição; o primeiro passo é o de sempre."""
        direction = None                # None: o evento não é do direcional nem do analógico
        if event.type == ecodes.EV_KEY:
            direction = {self.button_mapping["dpad_up"]: "up", self.button_mapping["dpad_down"]: "down"}.get(event.code)
            if direction is not None and event.value != 1:
                direction = "" if event.value == 0 else None
        elif event.type == ecodes.EV_ABS and event.code in HAT_AXES:
            direction = {-1: "up", 1: "down"}.get(event.value, "") if event.code % 2 else ""
        elif event.type == ecodes.EV_ABS and getattr(event, "transition", None) is not None:
            vertical = self.axis_role(event.code) == "vertical" and self.axis_counts(
                event.code, getattr(event, "normalized", None))
            direction = {-1: "up", 1: "down"}.get(event.transition, "") if vertical else ""
        if direction is None:
            return
        self.stop_hold()
        if direction and self.acting_mode == "programs" and not self.view_transitioning and not self.app_editor_active:
            self.hold_source = GLib.timeout_add(HOLD_DELAY_MS, self._start_repeating, direction)

    def _start_repeating(self, direction):
        self.hold_source = GLib.timeout_add(HOLD_STEP_MS, self._repeat, direction)
        return GLib.SOURCE_REMOVE

    def _repeat(self, direction):
        if (not self.closed and self.acting_mode == "programs" and self.window_has_focus and not self.view_transitioning
                and self.move_in_programs(direction)):
            return GLib.SOURCE_CONTINUE
        self.hold_source = None
        return GLib.SOURCE_REMOVE

    def stop_hold(self):
        self.hold_source = timers.cancel(self.hold_source)
