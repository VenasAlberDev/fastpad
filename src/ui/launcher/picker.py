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
from launcher.rules import TAB_MODES, card_slot_x
from system import processes
from system.sounds import PLAYER
from ui.common import colors, theme, timers
from ui.gtk import Gdk, GLib, Gtk
from ui.launcher.app_card import AppCard

LOG = logging.getLogger("fastpad")


class AppRequest:
    """Um aplicativo pedido, do aperto até ele abrir ou vir para a frente. Só o último pedido vale."""

    def __init__(self, dialog, app, anywhere):
        self.dialog, self.app, self.anywhere, self.mode = dialog, app, anywhere, dialog.mode
        self.wants_focus = False        # o Launcher ainda pedia o foco, e volta a pedir se o aplicativo não vier
        self.cancelled = False          # outra escolha ou o editor o cancelou; trocar de tela não é isto (`stands`)

    def stands(self) -> bool:
        """Ninguém o cancelou nem o substituiu. Também é lido fora da thread da interface."""
        dialog = self.dialog
        return dialog.app_request is self and not dialog.closed and (self.anywhere or dialog.mode == self.mode)


class PickerMixin:
    @staticmethod
    def _card_look(app):
        """O que define a aparência e o lugar de um cartão (o ícone automático depende do nome e do comando)."""
        return (app.get("name"), app.get("icon"), app.get("command"), app.get("tab"))

    def _resting_offset(self, index):
        """Altura de repouso do cartão: selecionado -6, em execução -10, os demais na base."""
        if index == self.selection and self.focus_target == "apps":
            return -6.0
        return -10.0 if index in self.running_app_indices else 0.0

    def _floating_offset(self, index, now):
        """O balanço do cartão em execução; o selecionado fica parado."""
        if index not in self.running_app_indices or (index == self.selection and self.focus_target == "apps"):
            return 0.0
        return math.sin((now - self.running_float_started) * 2.35 + index * 0.47) * 5.0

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
        """As abas, na que está em uso: ao abrir, ao voltar da confirmação e de um passo de Janelas ou de Todos os aplicativos."""
        self._transition_view(self._build_picker)

    def default_focus_target(self):
        """"apps" é o conteúdo da aba atual, mesmo numa categoria vazia. Sem aplicativo nenhum, a engrenagem, porque
        confirmar leva às configurações, onde o primeiro é adicionado."""
        return "apps" if self.screen.can_focus() or self.screen.mode == "picker" and self.apps else "settings"

    def _build_picker(self):
        if self.mode not in TAB_MODES:          # na confirmação, `selection` era SIM ou NÃO
            self.restore_card()
        self.clear_view()
        self.add_tabs_header()
        self.screen_stack = Gtk.Stack()
        self.screen_stack.set_transition_type(Gtk.StackTransitionType.NONE)
        self.root.pack_start(self.screen_stack, True, True, 0)
        self.screen_stack.show()
        self.add_hint("picker")
        self.focus_target = self.default_focus_target()
        self.show_current_screen()
        self.apply_tooltips()
        self.update_picker_selection(animate=False)

    def build_quick_menu(self):
        page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=self.sizes.spacing)
        if self.has_rail:
            page.pack_start(self.build_category_rail(), False, False, 0)
        page.pack_start(self.build_cards(), True, True, 0)
        return page

    def rebuild_quick_menu(self):
        """A lista mudou em outra aba: os cartões se refazem quando o menu rápido voltar à tela."""
        page = self.screen_stack.get_child_by_name("quick-menu") if self.screen_stack is not None else None
        if page is not None and self.screen.id != "quick-menu":
            self.forget_cards()
            page.destroy()

    def forget_cards(self):
        self.stop_cards()
        self.app_buttons = []
        self.app_accents = []
        self.app_text_colors = []
        self.card_canvas = self.category_rail = None
        self.reset_card_motion()

    def start_cards(self):
        """O menu rápido apareceu: os cartões da categoria, já no lugar, e os aplicativos abertos de agora."""
        self.restore_card()
        self.reset_card_motion()
        self.show_category_cards()
        self.running_known = False
        self.quick_menu_shown += 1
        self.refresh_running_apps()
        if self.running_float_source is None:
            self.running_float_source = GLib.timeout_add(16, self.animate_running_cards)

    def stop_cards(self):
        self.running_float_source = timers.cancel(self.running_float_source)

    def build_cards(self):
        """Os cartões de todos os aplicativos, no mesmo lugar; `show_category_cards` deixa à vista os da categoria atual."""
        # Gtk.Layout, e não Gtk.Fixed: tem o tamanho que lhe damos e recorta o que passa dele. O mínimo do Fixed cresce com o
        # cartão mais distante e alargava a janela.
        self.card_canvas = Gtk.Layout()
        self.card_canvas.set_size(self.card_viewport_width, self.card_viewport_height)
        self.card_canvas.set_size_request(self.card_viewport_width, self.card_viewport_height)
        self.card_canvas.set_halign(Gtk.Align.CENTER)
        self.card_viewport = Gtk.Overlay()
        self.card_viewport.set_size_request(self.card_viewport_width, self.card_viewport_height)
        self.card_viewport.set_halign(Gtk.Align.CENTER)
        self.card_viewport.set_valign(Gtk.Align.START if self.has_rail else Gtk.Align.CENTER)
        self.card_viewport.add(self.card_canvas)

        for index, app in enumerate(self.apps):
            icon_image, accent = self._find_app_icon(app)
            self.app_accents.append(accent)
            button = AppCard(index, app.get("name", _("Application")), icon_image,
                             lambda _button, i=index: self.choose_app(i), (self.card_width, self.card_height), self.sizes.card_icon)
            if self.sizes.compact:
                button.get_style_context().add_class("compact")
            button.set_running(index in self.running_app_indices)
            button.set_tooltip_text(None if self.input_tracker.mode == input_mode.GAMEPAD
                                    else _("Open {name}").format(name=app.get("name", _("Application"))))
            button.show_all()
            button.set_no_show_all(True)        # quem o mostra é a categoria
            self.card_canvas.put(button, 0, self.card_base_y)
            self.app_buttons.append(button)

        self.empty_label = Gtk.Label()
        self.empty_label.set_justify(Gtk.Justification.CENTER)
        self.empty_label.get_style_context().add_class("empty-list")
        self.empty_label.set_no_show_all(True)
        self.card_viewport.add_overlay(self.empty_label)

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
        return self.card_viewport

    def show_category_cards(self):
        indices = self.card_indices
        for index, button in enumerate(self.app_buttons):
            button.set_visible(index in indices)
        if indices:
            text = ""
        elif self.apps:
            text = _("No application in this category.\nAdd one from All applications, or edit an application to choose its category.")
        else:
            text = _("No application configured.\nOpen the settings to add the first one.")
        self.empty_label.set_text(text)
        self.empty_label.set_opacity(1.0)           # uma entrada interrompida o deixaria apagado
        self.empty_label.set_visible(bool(text))

    def reset_card_motion(self):
        """Os cartões da outra categoria já aparecem no lugar, sem vir deslizando."""
        self.card_animation_state = None
        self.card_positions = {}
        self.card_motion_offsets = {}
        self.card_lift_transitions = {}
        self.card_entrance = None
        self.visual_selected_index = self.selection if self.focus_target == "apps" else None

    ENTRANCE_SECONDS, ENTRANCE_SHIFT = 0.36, 110
    HURRY_SECONDS = 0.12            # tecla segurada: trocando mais depressa que isto, os cartões já aparecem no lugar
    category_changed_at = float("-inf")

    def start_entrance(self, side):
        """Os cartões da categoria nova deslizam até o lugar e aparecem aos poucos. `side`: 1, vêm da direita; -1, da esquerda."""
        now, before = time.monotonic(), self.category_changed_at
        self.category_changed_at = now
        if now - before >= self.HURRY_SECONDS:
            self.card_entrance = now, side
            self.animate_running_cards()        # já no começo do caminho: senão piscariam no lugar final

    def _entrance_now(self, now):
        """(deslocamento, opacidade) da entrada neste instante."""
        started, side = self.card_entrance
        left = (1.0 - min(1.0, (now - started) / self.ENTRANCE_SECONDS)) ** 3
        if left <= 0.0:
            self.card_entrance = None
        self.empty_label.set_opacity(1.0 - left)
        return side * self.ENTRANCE_SHIFT * left, 1.0 - left

    def _rank(self, index):
        """O lugar do cartão na fila da categoria, que só tem os dela."""
        indices = self.card_indices
        return indices.index(index) if index in indices else 0

    def _card_target_x(self, index, selection):
        width = self.card_canvas.get_allocated_width() if self.card_canvas else 0
        if width < self.card_width * 2:
            width = self.card_viewport_width
        return card_slot_x(self._rank(index), self._rank(selection), width, self.card_width, self.card_step)

    def _animate_cards_to_selection(self, animate=True):
        """Set horizontal tween targets; the single render loop owns all motion."""
        if not self.card_canvas or not self.app_buttons:
            return
        targets = {
            index: (float(self._card_target_x(index, self.selection)), float(self.card_base_y))
            for index in self.card_indices
        }
        starts = {
            index: self.card_positions.get(index, target)
            for index, target in targets.items()
        }
        if not animate or not self.card_canvas.get_realized():
            self.card_positions = dict(targets)
            self.card_animation_state = None
            now = time.monotonic()
            for index, (x, y) in targets.items():
                button = self.app_buttons[index]
                offset = self.card_motion_offsets.get(      # já nasce no lugar em que a animação o põe
                    index, self._resting_offset(index) + self._floating_offset(index, now))
                self.card_canvas.move(button, int(round(x)), int(round(y + offset)))
                button.set_opacity(
                    1.0 if index == self.selection
                    else max(0.38, 0.78 - 0.12 * abs(self._rank(index) - self._rank(self.selection)))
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
        self.screen.set_focused(self.focus_target == "apps")
        self.remember_card()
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
                               ("mouse", self.mouse_button), ("power", self.power_button)):
            if corner is not None:
                context = corner.get_style_context()
                (context.add_class if self.focus_target == target else context.remove_class)("focused")
        self._animate_cards_to_selection(animate=animate)

    def activate_picker_selection(self):
        """A/Enter nas abas: abre a engrenagem, o Bluetooth ou o app; sem seleção, só restaura a seleção."""
        if self.closed or self.mode not in TAB_MODES:
            return GLib.SOURCE_REMOVE
        if self.focus_target == "none":
            self.focus_target = self.default_focus_target()
            self.update_picker_selection()
        elif self.focus_target == "apps":
            if self.mode == "picker":
                self.choose_app(self.selection)
        else:
            {"settings": self.settings_button, "bluetooth": self.bluetooth_button, "mouse": self.mouse_button,
             "power": self.power_button}[self.focus_target].confirm()
        return GLib.SOURCE_REMOVE

    def choose_app(self, index, *_args):
        if self.closed or not self.apps:
            return GLib.SOURCE_REMOVE
        self.selection = max(0, min(int(index), len(self.apps) - 1))
        self.focus_target = "apps"
        self.remember_card()
        self.current_app = self.apps[self.selection]
        if not self.running_known:
            self.open_or_activate(self.current_app, self._open_chosen_program)
        elif self.selection in self.running_app_indices:
            self.activate_running_app(self.current_app)
        else:
            self._open_chosen_program()
        return GLib.SOURCE_REMOVE

    app_request = None              # o AppRequest em curso; outra escolha o substitui ou o cancela

    def cancel_app_request(self, replacement=None):
        """O que ainda se procurava não abre nem fecha mais o Launcher; `replacement` toma o lugar dele."""
        if self.app_request is not None:
            self.app_request.cancelled = True
        self.app_request = replacement

    def in_background(self, work, then):
        """Procurar processos e janelas demora: `work()` roda fora da thread da interface, e `then(resultado)`, nela."""
        threading.Thread(target=lambda: GLib.idle_add(then, work()), name="launcher-app-request", daemon=True).start()

    def open_or_activate(self, app, otherwise, anywhere=False):
        """Traz para a frente o aplicativo que já está aberto; se não está, `otherwise()`.

        Sem efeito se, na resposta, o Launcher já fechou ou a pessoa foi para outra tela ou escolheu outro aplicativo.
        `anywhere` (início automático): a troca de tela não o cancela."""
        if self.app_request is not None and self.app_request.app == app and self.app_request.stands():
            return                      # o mesmo botão de novo, ainda sem resposta
        request = AppRequest(self, app, anywhere)
        self.cancel_app_request(replacement=request)

        def work():
            try:
                return processes.is_application_running(app)
            except Exception:
                LOG.exception("Could not check whether %s is running", app.get("name"))
                return False

        def answer(running):
            stands = request.stands()
            if self.app_request is request:
                self.app_request = None
            if not stands:
                return GLib.SOURCE_REMOVE
            if running:
                self.activate_running_app(app, anywhere)
                return GLib.SOURCE_REMOVE
            asked = self.current_app if self.mode == "confirm" else None
            self.current_app = app
            otherwise()
            if asked is not None and not self.closed:
                self.current_app = asked        # não abriu: o SIM continua sendo do aplicativo que a tela mostra
            return GLib.SOURCE_REMOVE
        self.in_background(work, answer)

    def activate_running_app(self, app, anywhere=False):
        """Activate an existing app window rather than starting a new instance."""
        before = self.app_request
        if before is not None and before.app == app and before.stands():
            return
        request = AppRequest(self, app, anywhere)
        self.cancel_app_request(replacement=request)
        # Ainda pedindo o foco (início automático), o Launcher o tomaria de volta do aplicativo que está vindo.
        request.wants_focus = self._focus_source is not None or (before is not None and before.wants_focus)
        self._focus_source = timers.cancel(self._focus_source)

        def work():
            try:
                return app_actions.bring_to_front(app, wanted=request.stands)
            except Exception:
                LOG.exception("Could not bring %s to the front", app.get("name"))
                return False

        def answer(found):
            stood, current = request.stands(), self.app_request
            if current is request:
                self.app_request = None
            if self.closed:
                return GLib.SOURCE_REMOVE
            # Já na frente, mesmo que a pessoa tenha trocado de tela no fim; ou ainda abrindo (None), e a janela vem sozinha.
            if (found or found is None) and not request.cancelled:
                PLAYER.play("app_open")
                self.leave_mouse_mode()
                self.close(to="app")
                return GLib.SOURCE_REMOVE
            if stood:
                PLAYER.play("error")
            if request.wants_focus and not self.app_editor_active and not (current not in (request, None) and current.wants_focus):
                self.start_focus_acquisition()
            return GLib.SOURCE_REMOVE
        self.in_background(work, answer)

    running_known = False           # `running_app_indices` já foi lido desde que o menu rápido apareceu
    quick_menu_shown = 0            # quantas vezes ele apareceu: a leitura começada antes da última não vale

    def refresh_running_apps(self):
        if self.closed:
            return GLib.SOURCE_REMOVE
        if self.mode != "picker" or self.running_check_in_flight:
            return GLib.SOURCE_CONTINUE
        self.running_check_in_flight = True
        shown = self.quick_menu_shown

        def read(current):
            stale = shown != self.quick_menu_shown
            self.running_known = not stale
            self.apply_running_app_states(self.running_app_indices if stale else current)
            if stale:
                self.refresh_running_apps()
            return GLib.SOURCE_REMOVE

        def worker():
            GLib.idle_add(read, app_actions.running_indices(self.apps))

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
            target_offset = self._resting_offset(index)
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
            shift, shown = self._entrance_now(now) if self.card_entrance else (0.0, 1.0)
            for index in self.card_indices:
                button = self.app_buttons[index]
                base_x, base_y = self.card_positions.get(
                    index, (self._card_target_x(index, self.selection), self.card_base_y)
                )

                transition = self.card_lift_transitions.get(index)
                # O selecionado só sobe e para: quem balança são os abertos.
                offset = self._resting_offset(index)
                wave = self._floating_offset(index, now)
                if transition:
                    progress = min(1.0, max(0.0, (now - transition["started"]) / transition["duration"]))
                    eased = progress * progress * (3.0 - 2.0 * progress)
                    offset = transition["start"] + (transition["target"] - transition["start"]) * eased
                    wave *= eased           # o balanço entra aos poucos: `start` já é a altura em que o cartão estava
                    if progress >= 1.0:
                        self.card_lift_transitions.pop(index, None)
                offset += wave
                self.card_motion_offsets[index] = offset
                self.card_canvas.move(button, int(round(base_x + shift)), int(round(base_y + offset)))
                distance = abs((base_x + self.card_width / 2.0) - center) / max(self.card_step, 1)
                opacity = max(0.30, 1.0 - distance * 0.25)
                if index in self.closing_app_indices:
                    # "Fechando app...": o cartão pulsa enquanto o pedido de fechamento não termina.
                    opacity *= 0.62 + 0.38 * (0.5 + 0.5 * math.sin((now - self.running_float_started) * 7.0))
                elif index in self.closed_flash:
                    # "Encerrado": acende e se apaga suavemente antes de voltar ao normal.
                    age = min(1.0, (now - self.closed_flash[index]) * 1000.0 / self.CLOSED_FLASH_SECONDS_MS)
                    opacity *= 1.0 - 0.45 * age * age
                button.set_opacity(opacity * shown)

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
        if self.closed or index not in self.closing_app_indices:       # a lista mudou no meio: o índice é de outro
            return GLib.SOURCE_REMOVE
        self.closing_app_indices.discard(index)
        app_name = self.apps[index].get("name", "aplicativo")
        if still_running:
            LOG.warning("The process of %s is still running after the close request", app_name)
            PLAYER.play("error")
            self.set_card_status(index)
            self.refresh_running_apps()
        else:
            LOG.info("%s exited (request accepted=%s); restoring the card to its normal state", app_name, close_requested)
            PLAYER.play("app_close")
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
