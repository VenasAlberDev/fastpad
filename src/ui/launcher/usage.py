"""Aba "Uso do sistema" do Launcher: o que se mede enquanto ela está à vista, o nível de detalhe e a lista de programas."""
from __future__ import annotations

import logging
import threading
import time

from evdev import ecodes

from i18n import _
from input.sounds import navigation_event
from system import processes
from system.sounds import PLAYER
from system.usage import program_rules
from system.usage.programs import ProgramReader
from system.usage.sampler import UsageSampler
from ui import hints
from ui.common import timers
from ui.gtk import GLib
from ui.launcher.usage_view import UsageView

LOG = logging.getLogger("fastpad")
PROGRAMS_SECONDS = 2.0
READY_READINGS = 3              # a segunda cobre só 0,3 s, em que um programa quieto parece não usar nada
REFRESH_MS = 500                # a lista acompanha as janelas que abrem e fecham
CLOSE_SECONDS = 3.0             # depois disso, o programa que não fechou deve estar perguntando algo
FORCE_SECONDS = 5.0
CALM_SECONDS = 0.7              # X abre a lista e, nela, fecha um programa: o segundo aperto de um toque duplo não conta


class UsageMixin:
    usage_view = None
    usage_sampler = program_sampler = usage_source = None
    usage_first, usage_last = True, None        # espera-se a primeira leitura?; a última que se mostrou
    usage_detailed = usage_listing = False
    usage_opened = 0.0                  # quando a lista abriu
    usage_sorted = "percent"            # campo de ProgramUse
    usage_on_close = False              # a seleção está no ✕ da lista
    usage_windows = {}                  # programa -> as janelas dele
    usage_names = {}
    usage_roots = {}                    # pid da janela -> programa; lido pela thread da medição: sempre trocado inteiro
    usage_pids = {}                     # (janela, programa) -> pid, só das que se sabe
    usage_shared = {}                   # programa que divide um processo com outro -> aquele em que os dois são medidos
    usage_numbers = {}                  # programa -> ProgramUse
    usage_readings = 0                  # quantas vezes os programas já foram medidos, desde que a aba apareceu
    usage_closing = {}                  # programa -> (instante em que se pediu, à força?)
    usage_refused = frozenset()         # não fecharam: outro X força
    usage_chosen = None
    usage_moved = False                 # a escolhida não muda mais sozinha; até haver números, é a mais pesada
    usage_order = []                    # as chaves, como estão na tela

    # --- a aba --------------------------------------------------------------------------------------
    def build_usage(self):
        self.usage_view = UsageView(self.press_usage_menu, self.choose_usage_program, self.sizes.compact)
        return self.usage_view

    def show_usage_tab(self):
        """A aba apareceu, ou o Launcher se refez com ela à vista: a medição continua, e os últimos números já aparecem."""
        self.leave_usage()
        self.usage_view.forget_history()
        if self.usage_last is not None and not self.usage_view.dials:
            self.usage_view.show_usage(self.usage_last, new=False)
        if self.usage_sampler is None:
            self.usage_sampler = self._measure(self._take_usage)
        else:
            self.usage_sampler.resume()
        self._apply_usage_form()

    def leave_usage(self):
        if self.usage_sampler is not None:
            self.usage_sampler.pause()
        self.usage_listing = self.usage_on_close = False
        if self.program_sampler is not None:           # os números ficam: ao voltar, os ícones já aparecem
            self.program_sampler.pause()
            self.usage_source = timers.cancel(self.usage_source)
            self._forget_choices()

    def _take_usage(self, usage):
        first, self.usage_first = self.usage_first, False
        if first and usage.cpu is not None and usage.cpu.percent is None:
            return                                      # sem a CPU e a rede, que surgiriam logo depois: espera a segunda, que já vem
        self.usage_last = usage
        if self.screen.id != "usage":                   # a leitura que já estava a caminho quando a aba saiu
            return
        before = list(self.usage_view.dials)
        self.usage_view.show_usage(usage)
        if list(self.usage_view.dials) != before:       # os cartões acabam de nascer, sem os ícones
            self._show_heaviest()

    def _measure(self, show, *how):
        """Mede numa thread e entrega na da tela. A leitura que chega depois de parar não vale mais."""
        def deliver(found):
            if sampler.running and not self.closed:
                show(found)
            return GLib.SOURCE_REMOVE
        sampler = UsageSampler(lambda found: GLib.idle_add(deliver, found), *how)
        sampler.start()
        return sampler

    def _apply_usage_form(self):
        self.usage_view.set_form("list" if self.usage_listing else "detailed" if self.usage_detailed else "simple")
        self._follow_programs()
        self._mark_usage()
        if self.hint_label is not None and self.hint_kind:
            self.hint_label.set_text(self.hint_text_for(self.hint_kind))

    def usage_hint_text(self):
        return hints.usage_hint(self.input_tracker.mode, self.button_mapping, ecodes, self.keyboard_mapping,
                                self.usage_listing, self.usage_detailed, self._next_order())

    def _mark_usage(self):
        self.usage_view.mark_menu(not self.usage_listing)
        self.usage_view.programs.mark(None if self.usage_on_close else self.usage_chosen, self.usage_sorted, self.usage_on_close)

    # --- botões -------------------------------------------------------------------------------------
    def usage_action(self, action):
        """"confirm", "edit", "close" ou "back". False: B, com a lista fechada, volta ao menu rápido."""
        if self.usage_view is None:
            return False
        if action == "back":
            if self.usage_listing:
                PLAYER.play("back")
                self._list_programs(False)
                return True
            return False
        if self.focus_target != "apps":
            return True                         # a seleção está nos botões do canto
        if action in ("confirm", "close") and not self.usage_listing:
            self.usage_view.menu_button.confirm()
        elif action == "confirm" and self.usage_on_close:
            self.usage_view.programs.close_button.confirm()
        elif action == "edit":
            PLAYER.play("press")
            if self.usage_listing:
                self.usage_sorted = self._next_order()
                self._show_programs()
            else:
                self.usage_detailed = not self.usage_detailed
            self._apply_usage_form()
        elif action == "close" and not self.usage_on_close and time.monotonic() - self.usage_opened > CALM_SECONDS:
            self.close_usage_program()
        return True

    def _next_order(self):
        orders = ["percent", "gpu", "memory"] if self._gpu_known() else ["percent", "memory"]
        return orders[(orders.index(self.usage_sorted) + 1) % len(orders)] if self.usage_sorted in orders else orders[0]

    def _gpu_known(self):
        return any(use.gpu is not None for use in self.usage_numbers.values())

    def press_usage_menu(self):
        """O botão "Programas abertos" e, com a lista aberta, o ✕ dela."""
        self._list_programs(not self.usage_listing)

    def _list_programs(self, listing):
        self.usage_listing, self.usage_on_close, self.usage_opened = listing, False, time.monotonic()
        self._forget_choices()                      # quem não fechou da outra vez volta a ser pedido, e não forçado
        self.usage_order = []
        self._show_programs()
        LOG.info("List of programs: %s", "open" if listing else "closed")
        self._apply_usage_form()

    def move_in_usage(self, direction):
        """Na lista, diz se andou: pelas linhas e, acima ou à direita delas, no ✕. Fora dela, só há um botão."""
        keys = list(self.usage_windows)
        if not self.usage_listing:
            return False
        if self.usage_on_close:
            if direction not in ("down", "left") or not keys:
                return False
            return self._select_close(direction, False)
        index = keys.index(self.usage_chosen) + {"down": 1, "up": -1}.get(direction, 0) if self.usage_chosen in keys else -1
        if direction == "right" or direction == "up" and index < 0:
            return self._select_close(direction, True)
        if direction not in ("up", "down") or not 0 <= index < len(keys):
            return False
        PLAYER.play(navigation_event(direction))
        self.choose_usage_program(keys[index])
        return True

    def _select_close(self, direction, on):
        self.usage_on_close = on
        PLAYER.play(navigation_event(direction))
        self._mark_usage()
        return True

    def choose_usage_program(self, key):
        self.usage_chosen, self.usage_moved, self.usage_on_close = key, True, False
        self._mark_usage()

    # --- programas ----------------------------------------------------------------------------------
    def _follow_programs(self):
        """Mede enquanto os programas aparecem. No nível simples, só até ter números prontos: os ícones surgem junto com o Y."""
        shown = self.usage_listing or self.usage_detailed
        if self.program_sampler is None:
            self.usage_readings = 0
            self._refresh_usage_programs()
            self.program_sampler = self._measure(self._take_numbers, lambda: ProgramReader(lambda: self.usage_roots), PROGRAMS_SECONDS)
        elif self.usage_source is None and (shown or self.usage_readings < READY_READINGS):
            self._refresh_usage_programs()
            self.program_sampler.resume()
        if not shown:
            self.usage_source = timers.cancel(self.usage_source)
            self._forget_choices()
            self._rest_programs()
        elif self.usage_source is None:
            self.usage_source = GLib.timeout_add(REFRESH_MS, self._refresh_usage_programs)

    def _rest_programs(self):
        if self.usage_readings >= READY_READINGS and not self.usage_listing and not self.usage_detailed:
            self.program_sampler.pause()

    def _forget_choices(self):
        self.usage_closing, self.usage_refused = {}, frozenset()
        self.usage_chosen, self.usage_moved = None, False
        self.usage_pids = {}

    def stop_usage(self):
        """O Launcher fecha, em qualquer aba."""
        self.usage_source = timers.cancel(self.usage_source)
        for sampler in (self.usage_sampler, self.program_sampler):
            if sampler is not None:
                sampler.stop()
        self.usage_sampler = self.program_sampler = None
        self.usage_windows, self.usage_names, self.usage_roots, self.usage_numbers, self.usage_shared = {}, {}, {}, {}, {}
        self._forget_choices()

    def _take_numbers(self, numbers):
        self.usage_readings += 1
        if self.screen.id != "usage":                   # a leitura que já estava a caminho quando a aba saiu
            self.usage_numbers = numbers
            return
        if not self.usage_moved and not self.usage_closing:
            self.usage_chosen, self.usage_order = None, []
        known = self._gpu_known()
        self.usage_numbers = numbers
        self._show_programs()
        self._rest_programs()
        if self._gpu_known() != known and self.hint_label is not None and self.hint_kind:     # a legenda diz a próxima ordem
            self.hint_label.set_text(self.hint_text_for(self.hint_kind))

    def _refresh_usage_programs(self):
        found = self._ask_windows("windows")
        if found is None:
            return GLib.SOURCE_CONTINUE
        self._forget_closed({window.xid for window in found})       # os ícones e avisos da aba Janelas
        groups = program_rules.group(found)
        if any(key not in groups for key in self.usage_closing):
            PLAYER.play("app_close")
        self.usage_closing = {key: asked for key, asked in self.usage_closing.items() if key in groups}
        self.usage_refused = self.usage_refused & groups.keys()
        now, late = time.monotonic(), []
        for key, (asked, forced) in self.usage_closing.items():
            if now - asked > (FORCE_SECONDS if forced else CLOSE_SECONDS):
                late.append(key)
        if late:
            PLAYER.play("error")
            self.usage_refused = self.usage_refused | set(late)
            self.usage_closing = {key: asked for key, asked in self.usage_closing.items() if key not in late}
        self._find_owners(groups)
        self.usage_names = {key: self.usage_names.get(key) or self._program_name(windows[0]) for key, windows in groups.items()}
        self.usage_windows = groups
        self._show_programs()
        return GLib.SOURCE_CONTINUE

    def _find_owners(self, groups):
        """De que processo é cada janela. A mesma janela pode mudar de programa, e a que não respondeu é perguntada de novo."""
        pids = {}
        for key, windows in groups.items():
            for window in windows:
                pid = self.usage_pids.get((window.xid, key)) or self._ask_windows("process_of", window.xid)
                if pid is not None:
                    pids[window.xid, key] = pid
        self.usage_pids = pids
        self.usage_roots, self.usage_shared = program_rules.window_owners((pid, key) for (_xid, key), pid in pids.items())

    def _use_of(self, key):
        """O uso de um programa; o de quem divide o processo com outro é o do processo inteiro."""
        return self.usage_numbers.get(self.usage_shared.get(key, key))

    def _program_name(self, window):
        """O do programa instalado; o jogo da Steam só se conhece pelo título."""
        if window.program.lower().startswith("steam_app_"):
            return window.title
        return self.icon_finder.name_of(window.program, window.instance) or window.program

    def _show_programs(self):
        """Do mais pesado para o mais leve. A seleção segue o programa; se ele fechou, fica no que ocupou o lugar."""
        shown = [key for key in self.usage_order if key in self.usage_windows]
        place = next((index for index, key in enumerate(self.usage_order) if key == self.usage_chosen), 0)
        keys = [*shown, *(key for key in self.usage_windows if key not in shown)]
        uses = {key: self._use_of(key) for key in keys}
        order = program_rules.heaviest_first(keys, uses, self.usage_sorted)
        before, moved = self.usage_chosen, self.usage_order != order
        seen = self.usage_view.programs.sees(before)
        self.usage_order = order
        self.usage_windows = {key: self.usage_windows[key] for key in order}
        if self.usage_chosen not in order:
            self.usage_chosen = order[min(place, len(order) - 1)] if order else None
        close = hints.button_name("close", self.input_tracker.mode, self.button_mapping, ecodes, self.keyboard_mapping)
        statuses = {key: _("Closing…") for key in self.usage_closing}
        statuses.update({key: _("Did not close. {close} again: force it").format(close=close) if self._can_force(key)
                         else _("Did not close") for key in self.usage_refused})
        self.usage_view.programs.show_programs([(key, self.usage_names[key], self.usage_windows[key][0]) for key in order],
                                               uses, statuses, self._set_icon, self._gpu_known())
        if before != self.usage_chosen or moved and seen:       # senão, desfaria a rolagem feita com o mouse
            self._mark_usage()
        if self.usage_listing and order and (self.usage_readings > 1 or any(use and use.percent is not None for use in uses.values())):
            self.usage_moved = True
        self._show_heaviest()

    def _show_heaviest(self):
        if self.usage_detailed and not self.usage_listing:
            uses = {key: self._use_of(key) for key in self.usage_windows if self.usage_shared.get(key, key) == key}
            self.usage_view.show_heaviest({
                dial: [self.usage_windows[key][0] for key in program_rules.heaviest_first(uses, uses, by)
                       if getattr(uses[key], by, None)]
                for dial, by in (("cpu", "percent"), ("gpu", "gpu"), ("memory", "memory"))}, self._set_icon)

    def _can_force(self, key):
        """Nunca o que divide o processo com outro programa: os dois fechariam, e o outro perderia o que não foi salvo."""
        if key in self.usage_shared:
            return False
        use = self.usage_numbers.get(key)
        return use is not None and bool(use.processes)

    def close_usage_program(self):
        """Pede às janelas do programa que fechem, e ele pode oferecer para salvar. Se não fechou, este segundo pedido é à força."""
        key = self.usage_chosen
        if key not in self.usage_windows or key in self.usage_closing:
            return
        self.usage_moved = True                 # o segundo X é para o mesmo programa, mesmo que outro passe a pesar mais
        force = key in self.usage_refused and self._can_force(key)
        self.usage_refused = self.usage_refused - {key}
        self.usage_closing = {**self.usage_closing, key: (time.monotonic(), force)}
        if force:
            LOG.info("Forcing %s to close", key)
            threading.Thread(target=processes.end_processes, args=(dict(self.usage_numbers[key].processes),),
                             name="fastpad-end-program", daemon=True).start()
        else:
            LOG.info("Asking %s to close", key)
            for window in self.usage_windows[key]:
                self._ask_windows("close_window", window.xid)
        self._show_programs()
