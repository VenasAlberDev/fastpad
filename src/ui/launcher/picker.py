"""A escolha do aplicativo: cartões, seleção, animações e estado dos aplicativos abertos."""
from __future__ import annotations

import logging
import math
import threading
import time
from pathlib import Path

from i18n import _
from input import mode as input_mode
from launcher import app_actions
from launcher.rules import card_slot_x
from ui.common import colors, theme
from ui.gtk import Gdk, GLib, Gtk
from ui.launcher.app_card import AppCard

LOG = logging.getLogger("fastpad")


class PickerMixin:
    @staticmethod
    def _card_look(app):
        """O que define a aparência de um cartão (o ícone automático depende do nome e do comando)."""
        return (app.get("name"), app.get("icon"), app.get("command"))

    def _resting_offset(self, index):
        """Altura de repouso do cartão: selecionado -6, em execução -10, os demais na base."""
        if index == self.selection and self.focus_target == "apps":
            return -6.0
        return -10.0 if index in self.running_app_indices else 0.0

    def _find_app_icon(self, app):
        """Resolve custom, desktop-metadata or themed application icons."""
        custom_path = str(app.get("icon", "") or "").strip()
        if custom_path and Path(custom_path).is_file():
            try:
                from gi.repository import GdkPixbuf
                pixbuf = GdkPixbuf.Pixbuf.new_from_file_at_scale(custom_path, 88, 88, True)
                image = Gtk.Image.new_from_pixbuf(pixbuf)
                image.set_pixel_size(78)
                return image, colors.sample_icon_accent(pixbuf)
            except Exception:
                LOG.warning("Could not load the custom icon %s", custom_path, exc_info=True)
        name = str(app.get("name", "")).strip()
        selected_icon, icon_names = self.icon_finder.find(name, app.get("command", ""))
        theme = Gtk.IconTheme.get_default()
        chosen_name = None
        pixbuf = None
        for icon_name in icon_names:
            try:
                if theme.has_icon(icon_name):
                    candidate_pixbuf = theme.load_icon(
                        icon_name, 96, Gtk.IconLookupFlags.FORCE_SIZE
                    )
                    if candidate_pixbuf is not None:
                        chosen_name = icon_name
                        pixbuf = candidate_pixbuf
                        break
            except Exception:
                continue

        accent = colors.sample_icon_accent(pixbuf) if pixbuf is not None else "#788596"
        if selected_icon is not None:
            try:
                image = Gtk.Image.new_from_gicon(selected_icon, Gtk.IconSize.DIALOG)
                image.set_pixel_size(68)
                LOG.debug(".desktop icon found for %s: %s", name, chosen_name or selected_icon.to_string())
                return image, accent
            except Exception:
                LOG.debug("Could not render the GIcon of %s", name, exc_info=True)
        if chosen_name:
            image = Gtk.Image.new_from_icon_name(chosen_name, Gtk.IconSize.DIALOG)
            image.set_pixel_size(68)
            LOG.debug("Icon found in the theme for %s: %s", name, chosen_name)
            return image, accent

        fallback = "application-x-executable"
        if not theme.has_icon(fallback):
            fallback = "application-x-executable-symbolic"
        image = Gtk.Image.new_from_icon_name(fallback, Gtk.IconSize.DIALOG)
        image.set_pixel_size(68)
        LOG.info("No specific icon found for %s; using the generic icon", name)
        return image, "#788596"

    def _install_card_styles(self):
        """Install per-card 3D surfaces and compute legible text per background."""
        rules = []
        for index, accent in enumerate(self.app_accents):
            base_top = colors.mix_color(accent, "#252b34", 0.76)
            selected_top = colors.mix_color(accent, "#202630", 0.42)
            base_bottom = "#1b2129"
            selected_bottom = colors.mix_color(accent, "#111820", 0.58)
            base_text = colors.contrast_text_color(colors.mix_color(base_top, base_bottom, 0.5))
            selected_text = colors.contrast_text_color(colors.mix_color(selected_top, selected_bottom, 0.5))
            self.app_text_colors.append({"normal": base_text, "selected": selected_text})
            rules.append(
                f"button.app-card.card-{index}, button.app-card.card-{index}:hover, "
                f"button.app-card.card-{index}:active, button.app-card.card-{index}:focus "
                f"{{ color: {base_text}; border-color: {accent}; "
                f"background-image: linear-gradient(to bottom, {base_top}, {base_bottom}); }}"
            )
            rules.append(
                f"button.app-card.card-{index}.selected, button.app-card.card-{index}.selected:hover, "
                f"button.app-card.card-{index}.selected:active, button.app-card.card-{index}.selected:focus "
                f"{{ color: {selected_text}; border-color: {accent}; "
                f"background-image: linear-gradient(to bottom, {selected_top}, {selected_bottom}); "
                f"box-shadow: 0 9px 18px rgba(0,0,0,0.52), inset 0 1px 0 rgba(255,255,255,0.24), "
                f"inset 0 -3px 0 rgba(0,0,0,0.18); }}"
            )
            rules.append(
                f"label.app-label-{index} {{ color: {base_text}; font-size: 14px; font-weight: 700; }} "
                f"button.app-card.card-{index}.selected label.app-label-{index} {{ color: {selected_text}; }}"
            )
        try:
            provider = theme.load_generated("\n".join(rules), "launcher-card-states")
            if getattr(self, "card_style_provider", None) is not None:
                Gtk.StyleContext.remove_provider_for_screen(
                    Gdk.Screen.get_default(), self.card_style_provider
                )
            Gtk.StyleContext.add_provider_for_screen(
                Gdk.Screen.get_default(), provider, Gtk.STYLE_PROVIDER_PRIORITY_USER + 1
            )
            self.card_style_provider = provider
            LOG.debug("Horizontal 3D styles installed; accents=%s texts=%s", self.app_accents, self.app_text_colors)
        except Exception:
            LOG.exception("Could not apply the card styles; keeping the default GTK style")

    def render_picker(self, initial=False):
        self._transition_view(self._build_picker)

    def default_focus_target(self):
        """Sem aplicativos, confirmar leva às configurações, onde o primeiro é adicionado."""
        return "apps" if self.apps else "settings"

    def _build_picker(self):
        self.mode = "picker"
        self.focus_target = self.default_focus_target()
        self.clear_view()
        self.app_buttons = []
        self.app_accents = []
        self.app_text_colors = []
        self.card_positions = {}
        self.add_heading(_("Controller connected"), _("What do you want to open?"))

        # Gtk.Fixed gives every card a stable coordinate. The selected card is
        # always centered; neighboring cards slide horizontally and are clipped
        # by the viewport instead of changing the window's layout.
        self.card_canvas = Gtk.Fixed()
        self.card_canvas.set_size_request(self.card_viewport_width, self.card_viewport_height)
        self.card_canvas.set_halign(Gtk.Align.CENTER)
        self.card_viewport = Gtk.Overlay()
        self.card_viewport.set_size_request(self.card_viewport_width, self.card_viewport_height)
        self.card_viewport.set_halign(Gtk.Align.CENTER)
        self.card_viewport.add(self.card_canvas)

        for index, app in enumerate(self.apps):
            icon_image, accent = self._find_app_icon(app)
            self.app_accents.append(accent)
            button = AppCard(index, app.get("name", _("Application")), icon_image,
                             lambda _button, i=index: self.choose_app(i), (self.card_width, self.card_height))
            button.set_running(index in self.running_app_indices)
            button.set_tooltip_text(None if self.input_tracker.mode == input_mode.GAMEPAD
                                    else _("Open {name}").format(name=app.get("name", _("Application"))))
            self.card_canvas.put(button, 0, self.card_base_y)
            self.app_buttons.append(button)

        if not self.apps:
            empty = Gtk.Label(label=_("No application configured.\nOpen the settings to add the first one."))
            empty.set_justify(Gtk.Justification.CENTER)
            empty.get_style_context().add_class("empty-list")
            self.card_viewport.add_overlay(empty)

        # Edge gradients darken and soften partially clipped neighboring cards.
        # GTK 3 has no native backdrop-blur filter; the layered translucent fades
        # provide a restrained blur-like edge treatment without moving widgets.
        left_fade = Gtk.EventBox()
        left_fade.get_style_context().add_class("edge-fade-left")
        left_fade.set_size_request(54, -1)
        left_fade.set_halign(Gtk.Align.START)
        left_fade.set_valign(Gtk.Align.FILL)
        self.card_viewport.add_overlay(left_fade)
        self.card_viewport.set_overlay_pass_through(left_fade, True)

        right_fade = Gtk.EventBox()
        right_fade.get_style_context().add_class("edge-fade-right")
        right_fade.set_size_request(54, -1)
        right_fade.set_halign(Gtk.Align.END)
        right_fade.set_valign(Gtk.Align.FILL)
        self.card_viewport.add_overlay(right_fade)
        self.card_viewport.set_overlay_pass_through(right_fade, True)

        self._install_card_styles()
        self.root.pack_start(self.card_viewport, True, True, 0)
        self.add_hint("picker")
        self.apply_tooltips()
        self.update_picker_selection(animate=False)
        self.refresh_running_apps()
        if self.running_float_source is None:
            self.running_float_source = GLib.timeout_add(16, self.animate_running_cards)

    def _card_target_x(self, index, selection):
        width = self.card_canvas.get_allocated_width() if self.card_canvas else 0
        if width < self.card_width * 2:
            width = self.card_viewport_width
        return card_slot_x(index, selection, width, self.card_width, self.card_step)

    def _animate_cards_to_selection(self, animate=True):
        """Set horizontal tween targets; the single render loop owns all motion."""
        if not self.card_canvas or not self.app_buttons:
            return
        targets = {
            index: (float(self._card_target_x(index, self.selection)), float(self.card_base_y))
            for index in range(len(self.app_buttons))
        }
        starts = {
            index: self.card_positions.get(index, target)
            for index, target in targets.items()
        }
        if not animate or not self.card_canvas.get_realized():
            self.card_positions = dict(targets)
            self.card_animation_state = None
            for index, button in enumerate(self.app_buttons):
                x, y = targets[index]
                offset = self.card_motion_offsets.get(index, self._resting_offset(index))   # já nasce no lugar
                self.card_canvas.move(button, int(round(x)), int(round(y + offset)))
                button.set_opacity(
                    1.0 if index == self.selection
                    else max(0.38, 0.78 - 0.12 * abs(index - self.selection))
                )
            return
        self.card_animation_state = {
            "starts": starts,
            "targets": targets,
            "started": time.monotonic(),
            "duration": 0.26,
        }
        if self.running_float_source is None:
            self.running_float_source = GLib.timeout_add(16, self.animate_running_cards)

    def update_picker_selection(self, animate=True):
        now = time.monotonic()
        active_index = self.selection if self.focus_target == "apps" else None
        if self.visual_selected_index != active_index:
            for changed_index in (self.visual_selected_index, active_index):
                if changed_index is None or not (0 <= changed_index < len(self.app_buttons)):
                    continue
                current_offset = self.card_motion_offsets.get(
                    changed_index,
                    -6.0 if changed_index in (self.visual_selected_index, active_index) else
                    (-10.0 if changed_index in self.running_app_indices else 0.0),
                )
                target_offset = (
                    -6.0 if changed_index == active_index else
                    (-10.0 if changed_index in self.running_app_indices else 0.0)
                )
                self.card_lift_transitions[changed_index] = {
                    "start": float(current_offset), "target": float(target_offset),
                    "started": now, "duration": 0.24,
                }
            self.visual_selected_index = active_index
        for index, button in enumerate(self.app_buttons):
            button.set_selected(index == self.selection and self.focus_target == "apps")
        for target, corner in (("settings", self.settings_button), ("bluetooth", self.bluetooth_button),
                               ("mouse", self.mouse_button)):
            if corner is not None:
                context = corner.get_style_context()
                (context.add_class if self.focus_target == target else context.remove_class)("focused")
        self._animate_cards_to_selection(animate=animate)

    def activate_picker_selection(self):
        """A/Enter no seletor: abre a engrenagem, o Bluetooth ou o app; sem seleção, só restaura a seleção."""
        if self.closed or self.mode != "picker":
            return GLib.SOURCE_REMOVE
        if self.focus_target == "none":
            self.focus_target = "apps"
            self.update_picker_selection()
        elif self.focus_target == "settings":
            self.open_settings()
        elif self.focus_target == "bluetooth":
            self.open_bluetooth()
        elif self.focus_target == "mouse":
            self.toggle_mouse_mode()
        else:
            self.choose_app(self.selection)
        return GLib.SOURCE_REMOVE

    def choose_app(self, index, *_args):
        if self.closed or not self.apps:
            return GLib.SOURCE_REMOVE
        self.selection = max(0, min(int(index), len(self.apps) - 1))
        self.focus_target = "apps"
        self.current_app = self.apps[self.selection]
        if self.selection in self.running_app_indices:
            self.activate_running_app(self.current_app)
        elif self.config.get("confirm_before_launch", True):
            self.render_confirmation()
        else:
            self.launch()
        return GLib.SOURCE_REMOVE

    def activate_running_app(self, app):
        """Activate an existing app window rather than starting a new instance."""
        if app_actions.bring_to_front(app):
            self.leave_mouse_mode()
            self.close()

    def refresh_running_apps(self):
        if self.closed:
            return GLib.SOURCE_REMOVE
        if self.mode != "picker" or self.running_check_in_flight:
            return GLib.SOURCE_CONTINUE
        self.running_check_in_flight = True

        def worker():
            current = app_actions.running_indices(self.apps)
            GLib.idle_add(self.apply_running_app_states, current)

        threading.Thread(target=worker, name="gamepad-app-process-scan", daemon=True).start()
        return GLib.SOURCE_CONTINUE

    def apply_running_app_states(self, current):
        self.running_check_in_flight = False
        if self.closed or self.mode != "picker":
            return GLib.SOURCE_REMOVE
        previous = set(self.running_app_indices)
        current = set(current)
        # Enquanto o fechamento está em curso o cartão só muda em finish_app_close (0.11.0).
        for index in self.closing_app_indices:
            if index in previous:
                current.add(index)
        changed_indices = previous.symmetric_difference(current)
        now = time.monotonic()
        self.running_app_indices = current
        for index in changed_indices:
            start_offset = self.card_motion_offsets.get(
                index, -10.0 if index in previous else 0.0
            )
            target_offset = -6.0 if index == self.selection else (-10.0 if index in current else 0.0)
            self.card_lift_transitions[index] = {
                "start": float(start_offset),
                "target": target_offset,
                "started": now,
                "duration": 0.30,
            }
        for index, button in enumerate(self.app_buttons):
            button.set_running(index in current)
        if changed_indices:
            LOG.info("Application run state updated: %s", sorted(current))
        return GLib.SOURCE_REMOVE

    def animate_running_cards(self):
        """Render horizontal travel and process lift in one frame loop, avoiding competing moves."""
        if self.closed:
            self.running_float_source = None
            return GLib.SOURCE_REMOVE
        if self.mode == "picker" and self.card_canvas is not None:
            now = time.monotonic()
            animation = self.card_animation_state
            if animation:
                progress = min(1.0, max(0.0, (now - animation["started"]) / animation["duration"]))
                eased = progress * progress * (3.0 - 2.0 * progress)
                for index, target in animation["targets"].items():
                    sx, sy = animation["starts"][index]
                    tx, ty = target
                    self.card_positions[index] = (
                        sx + (tx - sx) * eased,
                        sy + (ty - sy) * eased,
                    )
                if progress >= 1.0:
                    self.card_positions = dict(animation["targets"])
                    self.card_animation_state = None

            width = self.card_canvas.get_allocated_width() or self.card_viewport_width
            center = width / 2.0
            for index, button in enumerate(self.app_buttons):
                base_x, base_y = self.card_positions.get(
                    index, (self._card_target_x(index, self.selection), self.card_base_y)
                )

                transition = self.card_lift_transitions.get(index)
                is_running = index in self.running_app_indices
                is_selected = index == self.selection
                # Selected cards only rise to a stable baseline; they do not
                # bob. The idle floating loop is reserved for running, unselected
                # cards so changing selection feels settled rather than animated.
                wave_factor = 1.0 if (is_running and not is_selected) else 0.0
                if transition:
                    progress = min(1.0, max(0.0, (now - transition["started"]) / transition["duration"]))
                    eased = progress * progress * (3.0 - 2.0 * progress)
                    lift_base = transition["start"] + (transition["target"] - transition["start"]) * eased
                    if progress >= 1.0:
                        self.card_lift_transitions.pop(index, None)
                        lift_base = transition["target"]
                        wave_factor = 1.0 if (is_running and not is_selected) else 0.0
                else:
                    lift_base = -6.0 if is_selected else (-10.0 if is_running else 0.0)

                wave = 0.0
                if wave_factor:
                    phase = (now - self.running_float_started) * 2.35 + index * 0.47
                    amplitude = 5.0
                    wave = math.sin(phase) * amplitude * wave_factor
                offset = lift_base + wave
                self.card_motion_offsets[index] = offset
                self.card_canvas.move(button, int(round(base_x)), int(round(base_y + offset)))
                distance = abs((base_x + self.card_width / 2.0) - center) / max(self.card_step, 1)
                opacity = max(0.30, 1.0 - distance * 0.25)
                if index in self.closing_app_indices:
                    # "Fechando app...": o cartão pulsa enquanto o pedido de fechamento não termina.
                    opacity *= 0.62 + 0.38 * (0.5 + 0.5 * math.sin((now - self.running_float_started) * 7.0))
                elif index in self.closed_flash:
                    # "Encerrado": acende e se apaga suavemente antes de voltar ao normal.
                    age = min(1.0, (now - self.closed_flash[index]) * 1000.0 / self.CLOSED_FLASH_SECONDS_MS)
                    opacity *= 1.0 - 0.45 * age * age
                button.set_opacity(opacity)

            if now - self.running_monitor_last >= 0.85:
                self.running_monitor_last = now
                self.refresh_running_apps()
        return GLib.SOURCE_CONTINUE

    def set_card_status(self, index, text=None, state=None):
        """Texto e estado visual (classe CSS closing/closed) do cartão; sem argumentos restaura o normal."""
        if 0 <= index < len(self.app_buttons):
            self.app_buttons[index].show_status(text, state)

    def restore_card_after_close(self, index):
        self.closed_flash.pop(index, None)
        if not self.closed and index not in self.closing_app_indices:
            self.set_card_status(index)
        return GLib.SOURCE_REMOVE

    def finish_app_close(self, index, close_requested, still_running):
        self.closing_app_indices.discard(index)
        if self.closed:
            return GLib.SOURCE_REMOVE
        app_name = self.apps[index].get("name", "aplicativo")
        if still_running:
            LOG.warning("The process of %s is still running after the close request", app_name)
            self.set_card_status(index)
            self.refresh_running_apps()
        else:
            LOG.info("%s exited (request accepted=%s); restoring the card to its normal state", app_name, close_requested)
            # "Encerrado" verde por ~1 s (com um brilho que se apaga) e só então o cartão volta ao normal.
            self.closed_flash[index] = time.monotonic()
            self.set_card_status(index, _("Closed"), "closed")
            self.apply_running_app_states(self.running_app_indices - {index})
            GLib.timeout_add(self.CLOSED_FLASH_SECONDS_MS, self.restore_card_after_close, index)
            self.refresh_running_apps()
        return GLib.SOURCE_REMOVE

    CLOSED_FLASH_SECONDS_MS = 1100

    def close_selected_app(self, *_args):
        if self.closed or self.mode != "picker" or not self.apps:
            return GLib.SOURCE_REMOVE
        index = self.selection
        app = self.apps[index]
        if index not in self.running_app_indices:
            LOG.info("X ignored: %s is not running", app.get("name", "application"))
            return GLib.SOURCE_REMOVE
        if index in self.closing_app_indices:
            return GLib.SOURCE_REMOVE
        self.closing_app_indices.add(index)
        self.closed_flash.pop(index, None)
        self.set_card_status(index, _("Closing app..."), "closing")

        def worker():
            close_requested, still_running = app_actions.close(
                app, kill_children=bool(self.config.get("kill_child_processes", True)))
            GLib.idle_add(self.finish_app_close, index, close_requested, still_running)

        threading.Thread(target=worker, name="gamepad-app-close", daemon=True).start()
        LOG.info("Asynchronous close requested for %s", app.get("name", "application"))
        return GLib.SOURCE_REMOVE
