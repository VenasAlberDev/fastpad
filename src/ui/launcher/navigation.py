"""Entradas do controle e do teclado: movem a seleção ou viram uma ação (`launcher/rules.py`)."""
from __future__ import annotations

import logging
import time

from evdev import ecodes

from devices.gamepad_reader import HAT_AXES, STICK_ACTIVATION
from input import app_shortcuts, keyboard as keyboard_mapping, mode as input_mode
from input.gamepad import PadShortcut, leading_axis, normalize_pad_combo
from input.sounds import navigation_event
from input.spatial import DIRECTIONS
from launcher import window_rules
from launcher.rules import (
    TAB_MODES, action_intent, controller_button_action, direction_name, global_shortcut_home_codes, global_shortcut_pressed,
    is_confirmation_horizontal_active, keyboard_key_action, navigation_step, step_confirmation_selection,
    stick_direction, window_stick_direction,
)
from launcher.tabs import step_within
from system.sounds import PLAYER
from ui.common import timers
from ui.gtk import Gdk, GLib

LOG = logging.getLogger("fastpad")

# Eixos horizontal e vertical do analógico a que cada eixo pertence.
STICKS = {code: pair for pair in ((ecodes.ABS_X, ecodes.ABS_Y), (ecodes.ABS_RX, ecodes.ABS_RY)) for code in pair}
# Na diagonal, os dois eixos chegam separados por poucos milissegundos.
DIAGONAL_SECONDS = 0.15
CORNERS = ("settings", "bluetooth", "mouse", "power")
CATEGORY_KEYS = {Gdk.KEY_Home: -1, Gdk.KEY_KP_Home: -1, Gdk.KEY_End: 1, Gdk.KEY_KP_End: 1}
TAB_KEYS = {Gdk.KEY_Page_Up: -1, Gdk.KEY_KP_Page_Up: -1, Gdk.KEY_Page_Down: 1, Gdk.KEY_KP_Page_Down: 1}


class NavigationMixin:
    held_key = None         # tecla apertada e ainda não solta: a repetição dela não repete a ação

    def note_gamepad_activity(self):
        """O usuário agiu de verdade no controle."""
        self.input_tracker.note_gamepad()
        self.hide_pointer_from_controller()

    def _event_signals_gamepad_use(self, event):
        """Botão pressionado, direcional ou analógico acima da zona morta; soltar/ruído não contam."""
        if event.type == ecodes.EV_KEY:
            return input_mode.gamepad_event_is_intentional("key", event.value)
        if event.type == ecodes.EV_ABS:
            if event.code in HAT_AXES:
                return input_mode.gamepad_event_is_intentional("hat", event.value)
            return input_mode.gamepad_event_is_intentional("axis", event.value, event.normalized)
        return False

    @staticmethod
    def axis_role(code):
        if code in (ecodes.ABS_X, ecodes.ABS_RX):
            return "horizontal"
        if code in (ecodes.ABS_Y, ecodes.ABS_RY):
            return "vertical"
        return "unknown"

    def stick_direction(self, code, value):
        """Direção do analógico, pela posição dos dois eixos dele (`rules.stick_direction`)."""
        x_code, y_code = STICKS.get(code, STICKS[ecodes.ABS_X])
        axis_values = self.reader.axis_values()
        x, y = axis_values.get(x_code, 0.0), axis_values.get(y_code, 0.0)
        if self.acting_mode in window_rules.MODES:
            direction = window_stick_direction(self.acting_mode, self.axis_role(code), value, x, y)
        else:
            direction = stick_direction(self.axis_role(code), value, x, y, STICK_ACTIVATION)
        LOG.debug("Analog stick direction: axis=%s x=%.3f y=%.3f -> %s",
                  ecodes.ABS.get(code, code), x, y, direction or "none")
        return direction

    def confirmation_horizontal_allowed(self, horizontal_code):
        """Check deadzone and a 60° horizontal cone for the active stick."""
        pairs = {
            ecodes.ABS_X: (ecodes.ABS_X, ecodes.ABS_Y),
            ecodes.ABS_RX: (ecodes.ABS_RX, ecodes.ABS_RY),
        }
        pair = pairs.get(horizontal_code)
        if pair is None:
            return False
        axis_values = self.reader.axis_values()
        return is_confirmation_horizontal_active(
            axis_values, pair[0], pair[1], deadzone=0.16, max_angle_degrees=60
        )

    def axis_counts(self, code, pushed=None):
        """Onde se anda nos dois eixos, vale só o que o analógico mais empurra: a diagonal não anda nos dois.

        `pushed`: posição do eixo `code` na leitura; num toque rápido, a de agora já pode ser o centro."""
        values = self.reader.axis_values() if self.reader is not None else {}
        if pushed is not None:
            values = {**values, code: pushed}
        return leading_axis(code, values)

    def handle_axis_transition(self, code: int, direction: int, pushed: float | None = None):
        """Uma direção do analógico passou do limite (ou voltou ao centro, com 0)."""
        if self.closed or direction == 0:
            LOG.debug("Axis %s back in the neutral zone", ecodes.ABS.get(code, code))
            return GLib.SOURCE_REMOVE

        role = self.axis_role(code)
        if self.mode == "window-adjust":
            return GLib.SOURCE_REMOVE               # lá os analógicos são lidos sem parar (`_adjust_tick`)
        if self.acting_mode in window_rules.MODES:
            if role != "unknown":
                self.move_toward(self.stick_direction(code, direction))
        elif self.mode == "picker" and self.focus_target in ("apps", "none"):
            if role != "unknown":
                self.move_toward(self._one_up_per_push(self.stick_direction(code, direction)))
        elif self.mode in TAB_MODES or self.mode == "choose-category":
            # A diagonal que saiu dos cartões ainda traz o outro eixo: não é um passo novo.
            if (role != "unknown" and self.axis_counts(code, pushed)
                    and time.monotonic() - self.stick_up_at >= DIAGONAL_SECONDS):
                self.move_toward(direction_name(role, direction))
        elif role == "horizontal" and self.confirmation_horizontal_allowed(code):
            self.move_toward(direction_name(role, direction))
        else:
            LOG.debug(
                "Axis ignored in the confirmation: axis=%s direction=%s (deadzone=0.16, horizontal cone=60°)",
                ecodes.ABS.get(code, code), direction,
            )

        # Analog navigation is one selection per deliberate deflection. The
        # AxisLatch rearms only after the stick returns to its neutral deadzone;
        # holding at the edge must never auto-repeat through the option list.
        LOG.info(
            "Analog stick accepted: mode=%s axis=%s direction=%s focus=%s",
            self.mode, ecodes.ABS.get(code, code), direction, self.focus_target,
        )
        return GLib.SOURCE_REMOVE

    def _one_up_per_push(self, direction):
        """Na diagonal, os dois eixos dizem "up" quase juntos: é um passo só, senão pularia as categorias ou o Bluetooth."""
        if direction != "up":
            return direction
        now, previous = time.monotonic(), self.stick_up_at
        self.stick_up_at = now
        return "" if now - previous < DIAGONAL_SECONDS else direction

    def schedule_move(self, direction, source="digital", at=None):
        """`at`: instante da leitura; com a tela ocupada, dois toques separados chegam aqui juntos."""
        now = time.monotonic() if at is None else at
        # "up" passa depois de um lado: numa diagonal, chega logo em seguida.
        if (direction != "up" or self.last_direction == "up") and now - self.last_axis_move < 0.11:
            LOG.debug("Move %s ignored by the debounce (%s)", direction, source)
            return
        self.last_axis_move = now
        self.last_direction = direction
        LOG.debug("Scheduling move: direction=%s source=%s", direction, source)
        GLib.idle_add(self.move_toward, direction)

    def event_name(self, event):
        if event.type == ecodes.EV_KEY:
            mapping = getattr(ecodes, "BTN", ecodes.KEY)
            value = mapping.get(event.code)
            if value is None:
                value = ecodes.KEY.get(event.code, str(event.code))
        else:
            value = ecodes.ABS.get(event.code, str(event.code))
        if isinstance(value, (list, tuple)):
            return "/".join(str(item) for item in value)
        return str(value)

    def _shortcut_home_codes(self):
        return global_shortcut_home_codes(self.button_mapping)

    def perform(self, intent):
        """Executa uma intenção de `rules.action_intent`, venha ela do controle ou do teclado."""
        if self.closed or self.screen_uses(intent):
            return GLib.SOURCE_REMOVE
        {
            "open-selected": self.activate_picker_selection,
            "launch": lambda: self.yes_button.confirm(),
            "return-to-picker": lambda: self.no_button.confirm(),
            "back": self.handle_back,
            "toggle-confirm": self.toggle_confirm_checkbox,
            "edit-app": self.edit_selected_app,
            "settings": self.press_settings,
            "close-app": self.close_selected_app,
            "choose-power": self.activate_power_selection,
            "run-power": self.answer_power_question,
            "return-to-power": self.answer_power_question,
            "open-program": self.open_program,
            "add-to-category": self.add_to_chosen_category,
            "toggle-quick-menu": self.toggle_quick_menu,
            "window-confirm": self.confirm_in_windows,
            "close-window": self.close_selected_window,
            "window-actions": self.open_window_actions,
            "answer": self.confirm_question,
        }[intent]()
        return GLib.SOURCE_REMOVE

    def press_settings(self):
        """O atalho das Configurações aperta a engrenagem, com o som dela."""
        if self.settings_button is not None:            # a tela pode ter trocado entre o aperto e aqui
            self.settings_button.confirm()
        return GLib.SOURCE_REMOVE

    def _perform_start_action(self):
        if self.closed:
            return GLib.SOURCE_REMOVE
        self.perform(action_intent("start", self.acting_mode, self.selection))
        return GLib.SOURCE_REMOVE

    def _perform_select_action(self):
        if self.closed:
            return GLib.SOURCE_REMOVE
        if self.mode in TAB_MODES:
            self.press_settings()
        return GLib.SOURCE_REMOVE

    def _resolve_deferred_shortcut_button(self, code):
        self.shortcut_pending_sources.pop(code, None)
        if self.closed or self.shortcut_combo_active:
            return GLib.SOURCE_REMOVE
        if code == self.button_mapping["start"]:
            self._perform_start_action()
        elif code == self.button_mapping["select"]:
            self._perform_select_action()
        return GLib.SOURCE_REMOVE

    def _handle_pad_shortcut(self, event):
        """Atalho global apertado com o Launcher em foco: fecha. True se o botão não deve agir sozinho."""
        if event.value == 0:
            self.pad_shortcut.release(event.code)
            return False
        if event.value != 1:
            return False
        combo = normalize_pad_combo(self.config.get("launcher_pad_combo"))
        step = self.pad_shortcut.press(event.code, self.button_mapping, combo)
        if step == PadShortcut.FIRE:
            GLib.idle_add(self.close_app_editor_by_shortcut if self.app_editor_active else self.close_by_shortcut)
            return True
        if not self.app_editor_active and self._handle_app_shortcut(event.code, bool(combo)):
            return True
        if not combo or self.app_editor_active:
            return False        # o atalho padrão adia START e SELECT em _consume_global_shortcut_keys
        if step == PadShortcut.DEFER:
            self._defer_shortcut_button(event.code)
        return step in (PadShortcut.DEFER, PadShortcut.HOLD)

    def _handle_app_shortcut(self, code, free_combo):
        """Atalho próprio de um aplicativo com o Launcher em foco. True se o botão não deve agir sozinho."""
        homes = self._shortcut_home_codes()
        held = self.pad_shortcut.held
        index = app_shortcuts.app_for_buttons(self.apps, held, code, homes)
        if index is not None:
            for source in self.shortcut_pending_sources.values():
                timers.cancel(source)
            self.shortcut_pending_sources.clear()
            GLib.idle_add(self.open_app_by_shortcut, index)
            return True
        combos = [app.get("shortcut_buttons") or [] for app in self.apps]
        mine = [combo for combo in combos if app_shortcuts.uses_button(combo, code, homes)]
        if not mine:
            return False
        if code in (self.button_mapping["start"], self.button_mapping["select"]):
            if free_combo:          # com o atalho padrão, _consume_global_shortcut_keys já adia os dois
                self._defer_shortcut_button(code)
            return free_combo
        return any(app_shortcuts.uses_button(combo, other, homes)
                   for combo in mine for other in held if other != code)

    def open_app_by_shortcut(self, index):
        """Abre ou traz para a frente, sem confirmação."""
        if self.closed:
            return GLib.SOURCE_REMOVE
        if self.view_transitioning:         # o pedido é da tela que vem: na que sai, a própria troca o cancelaria
            self.shortcut_during_transition = index
            return GLib.SOURCE_REMOVE
        app = self.apps[index]
        LOG.info("Own shortcut of %s", app.get("name"))
        # Fora do menu rápido, `running_app_indices` é de quando se saiu dele: em Janelas, ele pode ter sido fechado.
        if self.mode != "picker" or not self.running_known:
            self.open_or_activate(app, self.launch)
        elif index in self.running_app_indices:
            self.activate_running_app(app)
        else:
            self.current_app = app
            self.launch()
        return GLib.SOURCE_REMOVE

    def _defer_shortcut_button(self, code):
        old = self.shortcut_pending_sources.pop(code, None)
        timers.cancel(old)
        self.shortcut_pending_sources[code] = GLib.timeout_add(
            PadShortcut.DEFER_MS, self._resolve_deferred_shortcut_button, code)

    def _consume_global_shortcut_keys(self, event):
        """Reserve Start+Select+Home; delay Start/Select's normal actions briefly."""
        if normalize_pad_combo(self.config.get("launcher_pad_combo")):
            return False        # 0.13.1: combinação livre quem cuida é _handle_pad_shortcut; aqui os botões valem normalmente
        home_codes = self._shortcut_home_codes()
        start_code = self.button_mapping["start"]
        select_code = self.button_mapping["select"]
        reserved = {start_code, select_code} | home_codes
        if event.code not in reserved:
            return False
        if event.value == 1:
            self.shortcut_pressed.add(event.code)
            if event.code in (start_code, select_code) and not self.shortcut_combo_active:
                old = self.shortcut_pending_sources.pop(event.code, None)
                timers.cancel(old)
                self.shortcut_pending_sources[event.code] = GLib.timeout_add(
                    400, self._resolve_deferred_shortcut_button, event.code
                )
        elif event.value == 0:
            self.shortcut_pressed.discard(event.code)

        active = global_shortcut_pressed(
            self.shortcut_pressed, home_codes, start_code=start_code, select_code=select_code
        )
        if active and not self.shortcut_combo_active:
            self.shortcut_combo_active = True
            for source_id in self.shortcut_pending_sources.values():
                timers.cancel(source_id)
            self.shortcut_pending_sources.clear()
            LOG.debug("Global shortcut reserved in the open dialog; single Start/Select actions cancelled")
        elif self.shortcut_combo_active and not active:
            self.shortcut_combo_active = False
        return True

    def process_event(self, event):
        """Trata uma entrada do leitor (`PadInput`), na thread principal."""
        # The Launcher keeps its evdev descriptor open while in the background
        # so it can resume immediately, but it must not act on those events.
        if not self.window_has_focus:
            return
        if self.closed:
            return
        path = getattr(event, "path", "")
        if path:
            if not self.reader.accept(event):
                return
            if path != self.device_path:
                self.follow_gamepad(path)
        at = getattr(event, "time", None)
        self.track_hold(event)
        if event.type == ecodes.EV_KEY:
            part_of_shortcut = self._handle_pad_shortcut(event)
            if self.handle_switch_button(event) or part_of_shortcut:
                return
        # During the external per-app editor, keep draining this device but do
        # not let the background Launcher consume the same navigation actions.
        if self.app_editor_active:
            # 0.11.1: com o editor aberto só o botão de Configurações age (fecha o editor e abre as configurações).
            if (event.type == ecodes.EV_KEY and event.value == 1
                    and controller_button_action(event.code, self.mode, self.button_mapping) == "settings"):
                GLib.idle_add(self.press_settings)
            return
        if self._event_signals_gamepad_use(event):
            self.note_gamepad_activity()
        if self.warning is not None:            # a tela de trás não age: A ou B é o OK do aviso
            if (event.type == ecodes.EV_KEY and event.value == 1
                    and event.code in (self.button_mapping["confirm"], self.button_mapping["back"])):
                GLib.idle_add(self.dismiss_warning)
            return
        if event.type == ecodes.EV_KEY or event.code in HAT_AXES:      # o analógico só entra no log em transição
            LOG.debug(
                "Input event: type=%s code=%s (%s) value=%s mode=%s",
                event.type, event.code, self.event_name(event), event.value, self.mode,
            )
        if self.view_transitioning:
            if (event.type == ecodes.EV_ABS and event.code not in HAT_AXES
                    and getattr(event, "transition", None) is not None):
                # O leitor entrega cada direção uma vez só: guardada, ela vale quando a nova tela aparecer.
                if event.transition:
                    self.stick_during_transition[event.code] = event.transition
                else:
                    self.stick_during_transition.pop(event.code, None)
            LOG.debug("Event ignored during a window transition")
            return
        if event.type == ecodes.EV_KEY:
            if self._consume_global_shortcut_keys(event):
                return
            dpad = {
                self.button_mapping["dpad_up"]: "up",
                self.button_mapping["dpad_down"]: "down",
                self.button_mapping["dpad_left"]: "left",
                self.button_mapping["dpad_right"]: "right",
            }
            if event.code in dpad:
                pressed = dpad[event.code]
                if event.value == 1:
                    self.schedule_move(pressed, source=f"dpad-{pressed}", at=at)
                return
            if event.value != 1:
                return
            action = controller_button_action(event.code, self.acting_mode, self.button_mapping)
            intent = action_intent(action, self.acting_mode, self.selection)
            if intent is not None:
                LOG.info("Button %s: %s", self.event_name(event), intent)
                GLib.idle_add(self.perform, intent)

        elif event.type == ecodes.EV_ABS:
            if event.code in HAT_AXES:
                if event.value:
                    axis = "vertical" if event.code % 2 else "horizontal"
                    LOG.info("D-pad HAT: axis=%s direction=%s", axis, event.value)
                    self.schedule_move(direction_name(axis, event.value), source=f"hat-{axis}", at=at)
            elif event.transition is not None:
                between_axes = (self.mode in TAB_MODES and self.mode != "picker" or self.mode == "choose-category"
                                or self.focus_target != "apps")
                pushed = (event.normalized,) if between_axes else ()
                GLib.idle_add(self.handle_axis_transition, event.code, event.transition, *pushed)

    def _replay_stick_held_during_transition(self):
        held, self.stick_during_transition = self.stick_during_transition, {}
        for code, direction in held.items():
            LOG.debug("Analog stick held during the transition: axis=%s direction=%s",
                      ecodes.ABS.get(code, code), direction)
            GLib.idle_add(self.handle_axis_transition, code, direction)

    def _replay_shortcut_of_transition(self):
        index, self.shortcut_during_transition = self.shortcut_during_transition, None
        if index is not None:
            self.open_app_by_shortcut(index)

    def handle_back(self, *_args):
        """B/Esc: um passo (a confirmação, por exemplo) volta à aba; outra aba volta ao menu rápido; nele, sai."""
        if self.closed or self.power_in_flight:
            return GLib.SOURCE_REMOVE
        if self.mode in ("confirm", "choose-category", "power"):
            return self.back_to_picker()
        if self.mode == "question":
            PLAYER.play("back")
            self.answer_question(False)
            return GLib.SOURCE_REMOVE
        if self.mode == "power-confirm":
            PLAYER.play("back")
            self.back_to_power_menu()
            return GLib.SOURCE_REMOVE
        if self.mode not in TAB_MODES:
            self.back_in_windows()
            return GLib.SOURCE_REMOVE
        if self.screen is not self.quick_menu:
            return self.show_screen(self.quick_menu, sound="back")
        # cancel() devolve True (semântica de delete-event): como callback de idle isso o repetiria
        # para sempre. Aqui sempre removemos a fonte.
        self.cancel()
        return GLib.SOURCE_REMOVE

    def move_toward(self, direction, repeated=False):
        """Anda um passo, venha ele do teclado, do direcional ou do analógico (`rules.navigation_step`).

        `repeated`: a repetição da tecla segurada, que nas listas para na primeira linha, sem ir aos botões do canto."""
        if self.closed or not direction or self.power_in_flight:
            return GLib.SOURCE_REMOVE
        if self.mode == "choose-category":
            self.step_choice(direction)
            return GLib.SOURCE_REMOVE
        if self.mode == "question":
            self.step_question(direction)
            return GLib.SOURCE_REMOVE
        if self.mode in window_rules.MODES and self.mode not in TAB_MODES:
            if not self.view_transitioning:
                self.move_in_windows(direction)
            return GLib.SOURCE_REMOVE
        if self.mode in TAB_MODES:
            if self.view_transitioning:
                return GLib.SOURCE_REMOVE
            if self.focus_target == "apps" and (self.screen.move(direction) or repeated and self.mode != "picker"):
                return GLib.SOURCE_REMOVE
        before = self.focus_target, self.selection
        step = navigation_step("picker" if self.mode in TAB_MODES else self.mode, self.focus_target, direction,
                               content=self.default_focus_target() == "apps")
        if step == "mouse" and not self.mouse_mode_available():
            step = "power" if direction == "left" else "bluetooth"      # desativado: a seleção passa por ele
        if step in CORNERS:
            self.focus_corner(step)
        elif step == "apps":
            self.focus_target = "apps"
            self.update_picker_selection()
        elif step:
            self.side_step = (time.monotonic() if step > 0 else float("-inf"), self.selection)
            self.move_selection(step)
        if (self.focus_target, self.selection) != before:       # na ponta da lista, silêncio
            to_app = self.mode == "picker" and self.focus_target == "apps" and bool(self.card_indices)
            PLAYER.play(navigation_event(direction, to_app))
        return GLib.SOURCE_REMOVE

    def focus_corner(self, target):
        """Sai dos cartões, para um dos `CORNERS`. O passo à direita que abriu a diagonal é desfeito: o usuário não quis trocar de item."""
        moved_at, previous = self.side_step
        if time.monotonic() - moved_at < DIAGONAL_SECONDS and previous in self.card_indices:
            self.selection = previous
        self.focus_target = target
        self.update_picker_selection()
        LOG.info("Focus on %s; selected application=%s", target, self.selection)

    def move_selection(self, direction=1):
        if self.closed:
            return GLib.SOURCE_REMOVE
        previous = self.selection
        if self.mode == "picker" and self.focus_target == "none":
            # Primeiro movimento depois do B: só restaura a seleção, sem andar.
            self.focus_target = self.default_focus_target()
            self.update_picker_selection()
            return GLib.SOURCE_REMOVE
        if self.mode == "picker":
            if self.card_indices:
                self.focus_target = "apps"
                self.selection = step_within(self.card_indices, self.selection, 1 if direction >= 0 else -1)
                self.update_picker_selection()
        elif self.mode in ("power", "power-confirm"):
            self.selection = max(0, min(len(self.power_buttons) - 1, self.selection + (1 if direction >= 0 else -1)))
            self.update_power_selection()
        else:
            self.selection = step_confirmation_selection(self.selection, direction)
            self.update_confirmation_selection()
        LOG.info(
            "Selection changed: mode=%s direction=%s index=%s -> %s",
            self.mode, direction, previous, self.selection,
        )
        return GLib.SOURCE_REMOVE

    def on_key(self, _widget, event):
        self.input_tracker.note_keyboard()
        alt_pressed = bool(event.state & Gdk.ModifierType.MOD1_MASK)
        if alt_pressed and event.keyval == Gdk.KEY_Tab:
            # Com o teclado capturado o gerenciador de janelas não vê Alt+Tab: liberamos a captura
            # para o usuário nunca ficar preso (o próximo Alt+Tab já chega ao gerenciador).
            self._release_keyboard()
            return False
        if alt_pressed and event.keyval == Gdk.KEY_F4:
            self.cancel()
            return True
        name = keyboard_mapping.canonical(Gdk.keyval_name(Gdk.keyval_to_lower(event.keyval)) or "")
        kb = self.keyboard_mapping
        action = keyboard_mapping.action_for_key(kb, name)
        if action is None and event.keyval == Gdk.KEY_Tab:
            action = "right"
        if action in DIRECTIONS:
            if self.mode == "window-adjust" and event.state & Gdk.ModifierType.SHIFT_MASK:
                self.nudge_window(action, resize=True)
            else:
                repeated, self.held_key = self.held_key == event.keyval, event.keyval
                self.move_toward(action, repeated)
            return True
        if action is None and event.keyval in TAB_KEYS:
            self.change_tab(TAB_KEYS[event.keyval])
            return True
        if action is None and event.keyval in CATEGORY_KEYS and self.has_categories:
            self.change_category(CATEGORY_KEYS[event.keyval])
            return True
        if event.keyval in (Gdk.KEY_KP_Enter, Gdk.KEY_space):
            action = "confirm"
        intent = action_intent(keyboard_key_action(action, self.acting_mode), self.acting_mode, self.selection)
        if intent is None:
            return False
        if self.held_key == event.keyval:
            return True             # repetição: abriria um programa, fecharia uma janela depois da outra ou sairia de duas telas
        self.held_key = event.keyval
        if self.view_transitioning:
            return True             # como o controle: nada age no meio da troca de telas
        self.perform(intent)
        return True

    def on_key_release(self, _widget, _event):
        self.held_key = None
        return False
