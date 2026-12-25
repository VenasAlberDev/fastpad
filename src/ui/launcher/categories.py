"""As categorias do menu rápido: a fileira acima dos cartões e a pergunta "em qual?" ao adicionar um programa."""
from __future__ import annotations

import logging

from launcher.categories import EVERY, LAUNCHERS, app_indices, categories_of
from i18n import _
from input.sounds import navigation_event
from system.sounds import PLAYER
from ui.gtk import GLib, Gtk
from ui.launcher.category_rail import CategoryRail

LOG = logging.getLogger("fastpad")


class CategoriesMixin:
    category_rail = None
    choice_rail = None              # a da pergunta
    program_to_add = None
    choices = ()                    # as categorias da pergunta

    def setup_categories(self):
        """Na abertura, "Launchers"; se a Opção Inicial está em outra categoria, "Todos", que tem todas."""
        self.category_index = 0
        self._indices_of = None, None, ()       # lista e categoria de que `card_indices` saiu
        self.load_categories()
        if self.selection not in self.card_indices:
            self.category_index = self._position_of(EVERY)
        self.follow_selected_app()
        if self.selection not in self.card_indices:     # a dele e "Todos" estão ocultas
            self.restore_card()
        self.remember_card()

    def load_categories(self):
        """Relê as categorias; a escolhida continua, se ainda existir."""
        current = self.category.id if getattr(self, "categories", None) else None
        self.categories = categories_of(self.config)
        self.category_index = self._position_of(current)
        self.category_cards = {}                # categoria -> cartão em que se estava nela

    def _position_of(self, identifier):
        """Onde a categoria está na fileira; se não existe ou está oculta, onde está "Launchers" ou, sem ela, a primeira."""
        ids = [each.id for each in self.categories]
        return next((ids.index(each) for each in (identifier, LAUNCHERS) if each in ids), 0)

    @property
    def category(self):
        return self.categories[self.category_index]

    @property
    def has_rail(self):
        """Só com mais de uma categoria: sem isso, o menu rápido é só os cartões."""
        return len(self.categories) > 1

    @property
    def has_categories(self):
        """Há uma fileira na tela atual, para LT e RT andarem nela?"""
        return (self.mode == "picker" and self.has_rail or self.mode == "choose-category"
                or self.mode == "programs" and self.programs_view is not None)

    def change_category(self, direction):
        """LT e RT, ou Home e End: um passo na fileira da tela, esteja a seleção onde estiver."""
        if not self.closed and not self.view_transitioning and not self.app_editor_active and self.has_categories:
            side = "right" if direction > 0 else "left"
            if self.mode == "picker":
                self.step_category(side)
            elif self.mode == "programs":
                self.programs_view.move(side)
            else:
                self.step_choice(side)
        return GLib.SOURCE_REMOVE

    @property
    def card_indices(self):
        """Os cartões à vista. Refeito só quando a lista ou a categoria muda: a animação o consulta a cada quadro."""
        apps, category, indices = self._indices_of
        if apps is not self.apps or category is not self.category:
            indices = app_indices(self.apps, self.category.id)
            self._indices_of = self.apps, self.category, indices
        return indices

    def category_look(self):
        """O que define a aparência da fileira."""
        return [(each.id, each.name, each.icon) for each in self.categories]

    def remember_card(self):
        if self.selection in self.card_indices:
            self.category_cards[self.category.id] = self.selection

    def restore_card(self):
        """A seleção volta ao cartão em que se estava nesta categoria; se ele saiu, ao anterior; na primeira vez, ao primeiro."""
        indices = self.card_indices
        if indices:
            remembered = self.category_cards.get(self.category.id, -1)
            self.selection = max((index for index in indices if index <= remembered), default=indices[0])

    def follow_selected_app(self):
        """Passa para a categoria do cartão selecionado, se ele não está na atual; se ela está oculta, para "Todos"."""
        if self.selection not in self.card_indices and self.selection < len(self.apps):
            tab = self.apps[self.selection].get("tab") or LAUNCHERS
            self.category_index = self._position_of(tab if any(each.id == tab for each in self.categories) else EVERY)

    def build_category_rail(self):
        self.category_rail = CategoryRail(self.categories, self.content_width, self.click_category,
                                          self.step_category, self.sizes, small=True)
        self.category_rail.choose(self.category_index, animate=False)
        self.update_tab_keys()
        return self.category_rail.row

    def choose_category(self, index):
        """Troca os cartões à vista, que entram pelo lado para onde se andou; o foco fica onde está."""
        side = 1 if index > self.category_index else -1
        if self.category_rail is None or self.closed or self.view_transitioning or self.mode != "picker" or not self.category_rail.choose(index):
            return
        self.category_index = self.category_rail.index
        self.restore_card()
        self.reset_card_motion()
        self.show_category_cards()
        self.update_picker_selection(animate=False)
        self.start_entrance(side)
        LOG.info("Quick menu category: %s", self.category.name)

    def step_category(self, direction):
        before = self.category_index
        self.choose_category(before + (1 if direction == "right" else -1))
        if self.category_index != before:
            PLAYER.play(navigation_event(direction))

    def click_category(self, index):
        self.choose_category(index)
        if self.mode == "picker" and not self.view_transitioning:
            self.focus_target = self.default_focus_target()
            self.update_picker_selection(animate=False)

    def choices_to_add(self):
        """Onde um programa novo pode ficar. "Todos" não é escolha, porque ele fica nela de qualquer jeito; vale só se não há outra."""
        return [each for each in self.categories if each.id != EVERY] or [self.category]

    # --- em qual categoria pôr o programa escolhido em "Todos os aplicativos"
    def ask_category(self, program):
        PLAYER.play("select")
        self.program_to_add = program
        self._transition_view(self._build_category_choice)

    def _build_category_choice(self):
        self.mode = "choose-category"
        self.clear_view()
        self.add_heading(_("Add {name} to the quick menu").format(name=self.program_to_add.name), _("In which category?"))
        self.choices = self.choices_to_add()
        rail = CategoryRail(self.choices, self.content_width, self.click_choice, self.step_choice, self.sizes)
        for cell in rail.cells:
            cell.sound = None           # escolher já adiciona, e soa o resultado
        rail.set_focused(True)
        # A que está aberta no menu rápido; se não é oferecida, a primeira.
        rail.choose(self.choices.index(self.category) if self.category in self.choices else 0, animate=False)
        rail.row.set_valign(Gtk.Align.CENTER)
        self.choice_rail = rail
        self.update_tab_keys()
        self.root.pack_start(rail.row, True, True, 0)
        self.add_hint("choose-category")

    def step_choice(self, direction):
        if direction in ("left", "right") and not self.view_transitioning:
            if self.choice_rail.choose(self.choice_rail.index + (1 if direction == "right" else -1)):
                PLAYER.play(navigation_event(direction))

    def click_choice(self, index):
        self.choice_rail.choose(index)
        self.add_to_chosen_category()

    def add_to_chosen_category(self):
        if self.closed or self.mode != "choose-category" or self.view_transitioning:
            return
        self.programs_message = self.add_program(self.program_to_add, self.choices[self.choice_rail.index])
        self.render_picker()
