"""Aba "Tela e som" do Launcher: a seleção nas linhas dela, o brilho e o som. As telas estão em `screens.py`."""
from __future__ import annotations

import threading
import time

from evdev import ecodes

from input.sounds import navigation_event
from system import brightness, sound
from system.displays.tv_levels import TvLevels, paired_tv
from system.latest_value import LatestValue
from system.sounds import PLAYER
from ui import hints
from ui.common import timers
from ui.gtk import GLib
from ui.launcher.levels_view import ACTIONS, ASIDE, BARS, PAIRS, LevelsView

POLL_MS = 2000
HOLD_S = 0.4                # entre dois passos de uma direção segurada passa menos que isto
SETTLE_S = 1.5              # depois de mexer, uma leitura antiga não puxa a barra de volta
TV_LOST_S = 7.0             # a TV que falha uma leitura ou outra não some da tela
LAST_SEEN = {}              # as barras da última vez que o Launcher fechou: a TV demora a responder, e sem isto elas piscariam


class LevelsMixin:
    """O sistema só é lido com a aba à vista. Cada barra só aparece se ele deixar mudar aquele nível."""
    levels_view = None
    levels = {}                              # tipo, também os da TV -> a última leitura (int ou sound.Level)
    level_option = None                      # a última linha das opções, para onde se volta das barras
    level_edge = None                        # (linha, lado, quando) do último valor mudado: segurar a seta não sai da linha
    level_opened = frozenset()               # as setas com a segunda barra aberta
    level_chosen = None                      # None: a pessoa ainda não escolheu, e vale a primeira linha
    level_source = None
    level_writers = level_touched = None
    tv_levels = tv_seen = None               # a TV; quando cada nível dela foi lido
    tv_monitor = None                        # a TV pareada, se está conectada
    level_recalled = frozenset()             # os níveis de `LAST_SEEN` que o sistema ainda não confirmou: à vista, mas sem mudar
    displays_read = False                    # as telas já responderam, mesmo que só para dizer que não há como lê-las
    _levels_reading = _tv_reading = False

    # --- a aba
    def build_levels(self):
        if self.level_writers is None:
            self.tv_levels, self.tv_seen = TvLevels(), {}
            self.level_writers = {"brightness": LatestValue(brightness.write), "volume": LatestValue(sound.send, sound.merge),
                                  "tv-light": LatestValue(self.tv_levels.write_light),
                                  "tv-volume": LatestValue(self.tv_levels.send_volume, sound.merge)}
            self.levels, self.level_recalled = {**LAST_SEEN, **self.levels}, frozenset(LAST_SEEN) - frozenset(self.levels)
        self.level_touched = self.level_touched or dict.fromkeys(BARS, float("-inf"))
        self.levels_view = LevelsView(self._on_level_changed, self.click_display, self.toggle_more, self.sizes.compact)
        self._show_levels()
        self._show_displays()
        return self.levels_view

    def show_levels_tab(self):
        timers.cancel(self.level_source)
        self._query_levels()
        self.start_displays()
        self.level_source = GLib.timeout_add(POLL_MS, self._query_levels)

    def leave_levels(self):
        self.level_source = timers.cancel(self.level_source)
        self.level_chosen = None
        if not self.changing_displays:
            self.tell_displays("")                      # o que se disse da última troca já foi lido

    def forget_levels_view(self):
        """A tela vai se refazer; a linha escolhida fica."""
        self.levels_view = None
        self.level_source = timers.cancel(self.level_source)

    def stop_levels(self):
        """O Launcher fecha, em qualquer aba."""
        self.level_source = timers.cancel(self.level_source)
        if self.displays_read:
            seen = {kind: level for kind, level in self._levels_in_reach().items() if level is not None}
            LAST_SEEN.clear()
            LAST_SEEN.update(seen)
        if self.tv_levels is not None:
            self.tv_levels.close()

    def levels_hint_text(self):
        return hints.levels_hint(self.input_tracker.mode, self.button_mapping, ecodes, self.keyboard_mapping)

    # --- o sistema na tela
    def _query_levels(self):
        if self.closed:
            return GLib.SOURCE_REMOVE
        if not self._levels_reading:
            self._levels_reading = True
            started = time.monotonic()
            threading.Thread(target=lambda: GLib.idle_add(
                self.apply_levels, {"brightness": brightness.read(), "volume": sound.read()}, started),
                name="fastpad-levels", daemon=True).start()
        self._query_tv()
        return GLib.SOURCE_CONTINUE

    def _query_tv(self):
        """À parte: a TV que não responde não atrasa os níveis do computador."""
        self.find_tv()
        monitor = self.tv_monitor
        if monitor is None or self._tv_reading:
            return
        self._tv_reading, started = True, time.monotonic()
        threading.Thread(target=lambda: GLib.idle_add(self._apply_tv_levels, self.tv_levels.read(monitor), started),
                         name="fastpad-tv-levels", daemon=True).start()

    def find_tv(self):
        """Lê arquivos: a cada leitura dos níveis e quando as telas mudam, e não a cada passo de uma barra."""
        self.tv_monitor = paired_tv(self.display_choice.state) if self.display_choice is not None else None
        self.find_tv_answer()

    def _apply_tv_levels(self, found, started):
        self._tv_reading, now = False, time.monotonic()
        for kind, level in list(found.items()):
            if level is not None:
                self.tv_seen[kind] = now
            elif now - self.tv_seen.get(kind, float("-inf")) < TV_LOST_S:
                del found[kind]
        return self.apply_levels(found, started, tv=True)

    def apply_levels(self, found, started=float("inf"), tv=False):
        """`started`: quando a leitura começou; a de antes de uma mudança da pessoa não conta."""
        if not tv:
            self._levels_reading = False
        if self.closed:
            return GLib.SOURCE_REMOVE
        touched = self.level_touched or {}
        for kind, level in found.items():
            if started - touched.get(kind, float("-inf")) >= SETTLE_S:
                self.levels = {**self.levels, kind: level}
        self.level_recalled -= found.keys()
        self._show_levels()
        return GLib.SOURCE_REMOVE

    def _show_levels(self):
        if self.levels_view is not None:
            self.levels_view.show_levels(self._levels_in_reach(), self.level_opened)
            self._mark_level()

    def _levels_in_reach(self):
        """Os níveis das telas acesas; o som do computador, sempre, porque é ele que toca na TV. Sem uma TV pareada, os do
        computador, como o sistema disser."""
        found, monitor = dict(self.levels), self.tv_monitor
        if not self.displays_read:           # ainda não se sabe de que tela é a luz: as barras da última vez, ou só o som
            return {kind: found.get(kind) for kind in BARS if kind in LAST_SEEN or kind == "volume"}
        if monitor is None or monitor.current_mode is None:
            wanted = ("brightness", "volume")
        elif any(each.current_mode is not None and each.builtin for each in self.display_choice.state.monitors):
            wanted = BARS
        else:
            wanted = ("tv-light", "volume", "tv-volume")
        return {kind: found.get(kind) for kind in wanted}

    def level_selected(self):
        """None: nada a mudar nesta máquina, ou ainda não se sabe."""
        usable = self.levels_view.usable()
        return self.level_chosen if self.level_chosen in usable else next(iter(usable), None)      # a linha pode ter sumido

    def _mark_level(self):
        chosen = self.level_selected()
        if chosen is not None and chosen not in ASIDE:
            self.level_option = chosen
        self.levels_view.mark(chosen)

    # --- a pessoa
    def move_in_levels(self, direction):
        """Como a tela se vê: as barras são colunas, e cima e baixo mudam o nível; nas opções, cima e baixo trocam de linha e os
        lados mudam o valor. Um lado em que não há mais o que mudar leva à coluna vizinha. Diz se fez algo com a direção."""
        chosen = self.level_selected()
        if chosen is None:
            return False
        self.level_chosen = chosen
        sideways = direction in ("left", "right")
        if chosen in BARS and not sideways:
            if chosen in self.level_recalled:
                return True
            bar = self.levels_view.bars[chosen]
            before = bar.percent
            bar.adjust(direction)
            if bar.percent == before:
                return self._held(chosen, direction)
            self.level_edge = chosen, direction, time.monotonic()
            return True
        fixed = chosen in (*ASIDE, *ACTIONS) or (chosen, direction) == ("primary", "left")       # nada a mudar para esse lado
        if sideways and not fixed and self.step_display(chosen, 1 if direction == "right" else -1):
            self.level_edge = chosen, direction, time.monotonic()
            PLAYER.play(navigation_event(direction))
            return True
        columns = self.levels_view.columns()
        place = next(index for index, column in enumerate(columns) if chosen in column)
        if sideways:
            place += 1 if direction == "right" else -1
            if not 0 <= place < len(columns) or self._held(chosen, direction):
                return True
            target = self.level_option if self.level_option in columns[place] else columns[place][0]
        else:
            row = columns[place].index(chosen) + (1 if direction == "down" else -1)
            if not 0 <= row < len(columns[place]):
                return False
            target = columns[place][row]
        PLAYER.play(navigation_event(direction))
        self.level_chosen = target
        self._mark_level()
        return True

    def _held(self, item, direction):
        """A direção segurada desde o último valor que ela mudou: ela para na ponta, sem sair dali."""
        edge, now = self.level_edge, time.monotonic()
        if edge is None or edge[:2] != (item, direction) or now - edge[2] >= HOLD_S:
            return False
        self.level_edge = item, direction, now
        return True

    def levels_action(self, action):
        """"confirm" no som o tira ou devolve, na seta abre ou fecha a segunda barra, em "principal" a liga, em Aplicar troca as telas e em Redefinir pergunta; no resto, o valor já está escolhido."""
        if action != "confirm":
            return action in ("edit", "close")          # nada a editar nem a fechar
        chosen = self.level_selected()
        if chosen in ("volume", "tv-volume"):
            self.toggle_mute(chosen)
        elif chosen in PAIRS:
            self.levels_view.rows[chosen].confirm()
        elif chosen == "primary":
            if self.step_display("primary", 1):
                PLAYER.play("switch_on")
        elif chosen in ACTIONS:
            self.levels_view.rows[chosen].confirm()
        return True

    def _on_level_changed(self, kind, percent):
        is_sound = kind in ("volume", "tv-volume")
        self.level_chosen = kind                        # também com o mouse
        if kind in self.level_recalled:
            self._show_levels()                         # a barra volta: não se manda um nível a partir de um antigo
            return
        self.level_touched[kind] = time.monotonic()
        self.levels = {**self.levels, kind: sound.Level(percent, False) if is_sound else percent}
        self._show_levels()
        self.level_writers[kind].send(sound.Change(percent, False) if is_sound else percent)

    def toggle_mute(self, kind="volume"):
        if kind in self.level_recalled:
            return
        level = self.levels[kind]
        self.level_touched[kind] = time.monotonic()
        self.levels = {**self.levels, kind: sound.Level(level.percent, not level.muted)}
        self._show_levels()
        self.level_writers[kind].send(sound.Change(None, not level.muted))

    def toggle_more(self, arrow):
        """Abre ou fecha a segunda barra, a da TV; a seleção fica na seta."""
        self.level_opened ^= {arrow}
        self.level_chosen = arrow
        self._show_levels()
