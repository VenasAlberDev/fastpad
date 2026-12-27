"""Janela do Launcher: escolha do aplicativo e confirmação, pelo controle, teclado ou mouse."""
from __future__ import annotations

import logging
import time

from evdev import ecodes

from i18n import _
from input import keyboard as keyboard_mapping, mode as input_mode
from input.gamepad import PadShortcut
from input.sounds import launcher_event
from launcher import app_actions, window_rules
from launcher.rules import (
    autostart_application_index, button_mapping_for_device, launcher_window_size, view_sizes,
    TAB_MODES,
)
from system.app_icons import AppIconFinder
from system.instance import release_prompt_lock
from system.open_screen import announce
from system.sounds import PLAYER
from ui import hints
from ui.common import app_identity, theme, timers
from ui.common.installed_programs import read_installed_programs
from ui.common.pointer import PointerVisibility
from ui.common.screen_follow import ScreenFollower
from ui.common.widgets import version_label
from ui.components.dialog import MessageDialog
from ui.gtk import Gdk, GLib, Gtk, Pango
from ui.launcher.app_editor import AppEditorMixin
from ui.launcher.bluetooth_button import BluetoothMixin, paint_bluetooth
from ui.launcher.corner_button import CornerButton, paint_gear
from ui.launcher.categories import CategoriesMixin
from ui.launcher.confirmation import ConfirmationMixin
from ui.launcher.focus import FocusMixin
from ui.launcher.gamepads import GamepadsMixin
from ui.launcher.levels import LevelsMixin
from ui.launcher.mouse_button import MouseButtonMixin, paint_mouse
from ui.launcher.navigation import NavigationMixin
from ui.launcher.picker import PickerMixin
from ui.launcher.power_menu import PowerMenuMixin, paint_power
from ui.launcher.programs import ProgramsMixin
from ui.launcher.question import QuestionMixin
from ui.launcher.screens import ScreensMixin
from ui.launcher.tabs import TabsMixin
from ui.launcher.usage import UsageMixin
from ui.launcher.windows_view import WindowsMixin

LOG = logging.getLogger("fastpad")
BORDER = 26
SETUP_OFFER_MS = 900        # depois das tentativas de foco (FOCUS_CHECKS_MS): uma delas o tomaria da janela por cima


class ControllerDialog(AppEditorMixin, BluetoothMixin, CategoriesMixin, ConfirmationMixin, FocusMixin, GamepadsMixin,
                       LevelsMixin, MouseButtonMixin, NavigationMixin, PickerMixin, PowerMenuMixin, ProgramsMixin, QuestionMixin,
                       ScreensMixin, TabsMixin, UsageMixin, WindowsMixin):
    """One gamepad-operated window with an app picker and optional confirmation."""

    def __init__(self, device_path: str | None, config: dict, on_closed=None, prompt_lock_fd=None,
                 initial_input_mode: str | None = None, autostart: bool = False,
                 from_settings: bool = False):
        self.device_path = device_path
        # Início automático do app do controle: só quando o Launcher abre porque o controle CONECTOU.
        # Pelo atalho global (controle ou teclado) ou por "Abrir Launcher" o usuário quer o seletor.
        self.autostart = bool(autostart)
        self.from_settings = bool(from_settings)        # a janela de configurações já fez o som dela, ao fechar
        self.prompt_lock_fd = prompt_lock_fd
        self.icon_finder = AppIconFinder(read_installed_programs)
        self.device_fingerprint = str(config.get("_active_device_fingerprint", ""))
        self.config = config
        self.button_mapping = button_mapping_for_device(config, self.device_fingerprint)
        self.apps = list(config.get("applications", []))
        self.on_closed = on_closed
        self.reader = None
        self.hotplug = None
        self.window_has_focus = False
        self.closed = False
        self.mode = "picker"
        self.selection = 0
        self.visual_selected_index = None
        self.current_app = None
        self.last_axis_move = 0.0
        self.shortcut_pressed = set()
        self.shortcut_pending_sources = {}
        self.shortcut_combo_active = False
        self.pad_shortcut = PadShortcut()
        self.running_check_in_flight = False
        self.app_editor_active = False
        self.app_editor_process = None
        self.app_editor_name = None
        self.running_app_indices = set()
        self.running_float_source = None
        self.running_float_started = time.monotonic()
        self.running_monitor_last = time.monotonic()
        self.closing_app_indices = set()
        self.closed_flash = {}          # índice -> instante em que o app encerrou (animação "Encerrado")
        self.card_motion_offsets = {}
        self.card_lift_transitions = {}
        self.card_entrance = None               # (instante, lado) da entrada dos cartões de outra categoria
        self.stick_up_at = float("-inf")        # último "up" do analógico
        self.last_direction = ""
        self.side_step = (float("-inf"), 0)     # quando e de que item saiu o último passo à direita
        self.confirm_checkbox = None
        self.app_buttons = []
        self.app_accents = []
        self.app_text_colors = []
        self.focus_target = "apps"
        self.settings_button = None
        self.bluetooth_button = None
        self.mouse_button = None
        self.power_button = None
        self.bluetooth_powered = False
        self.bluetooth_query_in_flight = False
        self.bluetooth_source = None
        self.yes_button = None
        self.no_button = None
        self.card_canvas = None
        self.card_viewport = None
        self.card_positions = {}
        self.card_animation_state = None
        self.screen_transition_source = None
        self.view_transitioning = False
        self.stick_during_transition = {}      # eixo -> direção recebida durante o fade, aplicada ao fim dele
        self.shortcut_during_transition = None  # aplicativo cujo atalho próprio foi apertado durante o fade
        self.view_ready = False
        self.view_builder = None                # quem montou a tela à vista: a refaz se o tamanho mudar
        self.window_size = (900, 550)
        self.focus_acquired = False
        self._focus_source = None
        self.keyboard_grabbed = False
        # Modo de entrada (teclado/mouse × controle): controla TODAS as legendas.
        # Aberto por um controle => legendas do controle; sem controle => teclado/mouse.
        app_identity.apply_app_identity(app_identity.PROGRAM_MONITOR, Gtk, GLib)
        self.keyboard_mapping = keyboard_mapping.normalize_keyboard_mapping(config.get("keyboard_mapping"))
        self.hint_label = None
        self.hint_kind = None
        self.confirm_glyph_label = None
        self.input_tracker = input_mode.InputModeTracker(
            initial_input_mode or (input_mode.GAMEPAD if device_path else input_mode.KEYBOARD),
            on_change=self._on_input_mode_changed,
        )
        app_identity.set_tooltips_enabled(Gtk, self.input_tracker.mode != input_mode.GAMEPAD)

        selected_name = config.get("default_application")
        for index, app in enumerate(self.apps):
            if app.get("name") == selected_name:
                self.selection = index
                break
        self.setup_categories()
        self.setup_tabs()
        self.setup_windows()

        self.window = Gtk.Window(title="FastPad")
        self.pointer = PointerVisibility(self.window, may_hide=lambda: not self.closed,
                                         may_change=lambda: not self.closed,
                                         on_motion=self.on_mouse_motion, on_use=self.input_tracker.note_keyboard)
        if self.input_tracker.mode == input_mode.GAMEPAD:
            self.pointer.hide()         # aberto pelo controle: nem chega a aparecer
        self._take_sizes(self._size_for_screen())
        self.window.set_default_size(*self.window_size)
        self.window.set_position(Gtk.WindowPosition.CENTER)
        ScreenFollower(self.window, self.fit_to_screen)
        # Janela comum: NÃO fica presa no topo nem é modal. Ela só fica acima das outras
        # enquanto tem foco (ver on_window_focus_in/out); fora de foco vira uma janela normal.
        self.window.set_type_hint(Gdk.WindowTypeHint.NORMAL)
        # Hide the window-manager titlebar (the white "Modo console" strip).
        self.window.set_decorated(False)
        self.window.set_border_width(0)
        self.window.connect("delete-event", self.cancel)
        self.window.connect("key-press-event", self.on_key)
        self.window.connect("key-release-event", self.on_key_release)
        self.window.connect("focus-in-event", self.on_window_focus_in)
        self.window.connect("focus-out-event", self.on_window_focus_out)
        self.window.connect("grab-broken-event", self.on_grab_broken)
        self.window.add_events(Gdk.EventMask.POINTER_MOTION_MASK)
        self.window.connect("motion-notify-event", self.on_mouse_motion)

        theme.install("launcher")

        self.root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=self.sizes.spacing)
        self.root.set_border_width(BORDER)
        self.revealer = Gtk.Revealer()
        self.revealer.set_transition_type(Gtk.RevealerTransitionType.CROSSFADE)
        self.revealer.set_transition_duration(160)
        self.revealer.add(self.root)
        # Por cima da tela, fora do revealer: a versão não some nem pisca na troca de telas.
        overlay = Gtk.Overlay()
        overlay.add(self.revealer)
        self.version_label = version_label()
        self.version_label.set_margin_start(12)
        self.version_label.set_margin_bottom(8)
        overlay.add_overlay(self.version_label)
        overlay.set_overlay_pass_through(self.version_label, True)
        self.window.add(overlay)
        self.revealer.add_events(Gdk.EventMask.POINTER_MOTION_MASK)
        self.revealer.connect("motion-notify-event", self.on_mouse_motion)
        self.render_picker(initial=True)

    # --- tamanho
    def _size_for_screen(self):
        """O da tela principal de agora; sem tela, o que já havia."""
        screen = Gdk.Screen.get_default()
        if screen is None:
            return self.window_size
        geometry = screen.get_monitor_geometry(screen.get_primary_monitor())
        return launcher_window_size(geometry.width, geometry.height)

    def _take_sizes(self, window_size):
        self.window_size = window_size
        self.sizes = sizes = view_sizes(window_size[1])
        self.card_width = self.card_height = sizes.card
        self.card_step, self.card_base_y, self.card_viewport_height = sizes.card_step, sizes.card_base_y, sizes.card_area
        self.content_width = window_size[0] - 2 * BORDER
        self.card_viewport_width = min(840, window_size[0] - 60)

    def fit_to_screen(self, area):
        """As telas mudaram com o Launcher aberto (`ScreenFollower`). Noutro tamanho, a tela à vista se refaz: a mesma aba, ou o
        mesmo passo. False: a janela não vai para o meio, porque está na faixa do ajuste."""
        if self.closed:
            return False
        size = self._size_for_screen()
        changed = size != self.window_size
        LOG.info("Launcher after the screens changed: %s -> %s, mode=%s", self.window_size, size, self.mode)
        self._take_sizes(size)
        self.root.set_spacing(self.sizes.spacing)
        if self.mode == "window-adjust":
            self.follow_screen_in_adjust(area)
            return False
        if changed:
            self._transition_view(self.view_builder)
        self.window.unfullscreen()                  # o Muffin põe em tela cheia a janela sem borda que ocupou a tela de antes inteira
        self._fit_launcher(size)                    # o conteúdo de antes pode segurar o tamanho por um instante
        return True

    def clear_view(self):
        self.forget_cards()
        self.forget_programs_view()
        self.forget_windows_view()
        self.forget_levels_view()
        self.forget_question_view()
        self.settings_button = self.bluetooth_button = self.mouse_button = self.power_button = None
        self.hint_label = None
        self.hint_kind = None
        self.confirm_glyph_label = None
        self.tab_bar = None
        self.screen_stack = None
        self.choice_rail = None
        for child in self.root.get_children():
            self.root.remove(child)

    def _transition_view(self, builder):
        """Cross-fade between picker and confirmation without moving the window."""
        self.view_builder = builder
        for source_id in list(self.shortcut_pending_sources.values()):
            timers.cancel(source_id)
        self.shortcut_pending_sources.clear()
        self.screen_transition_source = timers.cancel(self.screen_transition_source)
        if not self.view_ready:
            builder()
            self.root.show_all()
            self.revealer.set_reveal_child(True)
            self.view_ready = True
            return
        self.view_transitioning = True
        self.revealer.set_reveal_child(False)

        def rebuild():
            self.screen_transition_source = None
            if self.closed:
                return GLib.SOURCE_REMOVE
            builder()
            self.root.show_all()
            self.revealer.set_reveal_child(True)
            self.view_transitioning = False
            self._replay_stick_held_during_transition()
            self._replay_shortcut_of_transition()
            return GLib.SOURCE_REMOVE

        self.screen_transition_source = GLib.timeout_add(160, rebuild)

    @staticmethod
    def _button_glyph(letter, caption=None):
        """Build a small controller-button keycap and optional caption."""
        box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        glyph = Gtk.Label(label=letter)
        glyph.get_style_context().add_class("button-glyph")
        glyph.set_halign(Gtk.Align.CENTER)
        glyph.set_valign(Gtk.Align.CENTER)
        box.pack_start(glyph, False, False, 0)
        if caption:
            label = Gtk.Label(label=caption)
            label.get_style_context().add_class("button-caption")
            box.pack_start(label, False, False, 0)
        return box

    def add_tabs_header(self):
        """Numa linha só: a energia e o modo mouse à esquerda, a barra de abas no centro e, à direita, o Bluetooth e a engrenagem."""
        header = Gtk.Overlay()
        self.add_tab_bar(header)
        gamepad = self.input_tracker.mode == input_mode.GAMEPAD
        self.mouse_button = CornerButton(lambda _button: self.toggle_mouse_mode(), paint_mouse, "mouse-button", self.mouse_button_tooltip())
        self.show_mouse_mode_state()
        self.power_button = CornerButton(lambda _button: self.open_power_menu(), paint_power, "power-button", self.power_button_tooltip())
        self.bluetooth_button = CornerButton(lambda _button: self.open_bluetooth(), paint_bluetooth, "bluetooth-button",
                                             None if gamepad else _("Bluetooth"))
        self.show_bluetooth_state()
        self.settings_button = CornerButton(lambda _button: self.open_settings(), paint_gear, "settings-button", hints.settings_tooltip(
            self.input_tracker.mode, self.button_mapping, ecodes, self.keyboard_mapping))
        margin = 0 if self.sizes.compact else 24
        left, right = (Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4) for _side in range(2))
        left.set_halign(Gtk.Align.START)
        left.set_margin_start(margin)
        left.pack_start(self.power_button, False, False, 0)
        left.pack_start(self.mouse_button, False, False, 0)
        right.set_halign(Gtk.Align.END)
        right.set_margin_end(margin)
        right.pack_start(self.bluetooth_button, False, False, 0)
        right.pack_start(self.settings_button, False, False, 0)
        for side in (left, right):
            side.set_valign(Gtk.Align.CENTER)
            header.add_overlay(side)
        self.root.pack_start(header, False, False, 0)

    def add_heading(self, title_text, body_text):
        """O título das telas que são um passo, sem abas nem botões: a confirmação e a escolha da categoria."""
        title = Gtk.Label(label=title_text)
        title.get_style_context().add_class("heading")
        title.set_ellipsize(Pango.EllipsizeMode.END)
        title.set_size_request(-1, 60 if self.sizes.compact else 112)
        self.heading_label = title
        self.root.pack_start(title, False, False, 0)
        body = Gtk.Label(label=body_text)
        body.get_style_context().add_class("body")
        self.root.pack_start(body, False, False, 2)
        self.body_label = body

    def hint_text_for(self, kind):
        """Texto de ajuda do modo atual: uma linha só, nunca teclado e controle juntos."""
        mode = self.input_tracker.mode
        if kind in window_rules.MODES:
            return self.windows_hint_text(kind)
        if kind == "confirm":
            return hints.confirm_hint(mode, self.button_mapping, ecodes, self.keyboard_mapping)
        if kind == "question":
            return self.question_hint_text()
        if kind == "power":
            return self.power_hint_text()
        if kind == "choose-category":
            return hints.category_choice_hint(mode, self.button_mapping, ecodes, self.keyboard_mapping)
        own = self.screen.hint(mode)
        if own is not None:
            return own
        return hints.picker_hint(mode, self.button_mapping, ecodes, self.keyboard_mapping)

    def add_hint(self, kind):
        hint = Gtk.Label(label=self.hint_text_for(kind))
        hint.get_style_context().add_class("hint")
        hint.set_xalign(0.5)
        hint.set_justify(Gtk.Justification.CENTER)
        if kind in window_rules.MODES:          # quebrada, a dica aumenta a altura mínima da janela, que ali muda de tamanho
            hint.set_ellipsize(Pango.EllipsizeMode.END)
        else:
            hint.set_line_wrap(True)
            hint.set_max_width_chars(110)
        self.hint_label = hint
        self.hint_kind = kind
        self.root.pack_end(hint, False, False, 0)

    def _on_input_mode_changed(self, mode):
        """Reaplica todas as legendas visíveis quando o usuário troca de teclado/mouse para controle (ou volta)."""
        LOG.info("Input mode: %s", mode)
        app_identity.set_tooltips_enabled(Gtk, mode != input_mode.GAMEPAD)   # ponteiro invisível: sem tooltips
        if self.closed:
            return
        if self.hint_label is not None and self.hint_kind:
            self.hint_label.set_text(self.hint_text_for(self.hint_kind))
        self.update_tab_keys()
        self.apply_tooltips(mode)
        if self.confirm_glyph_label is not None:
            self.confirm_glyph_label.set_text(hints.confirm_glyph(mode, self.button_mapping, ecodes, self.keyboard_mapping))

    def apply_tooltips(self, mode=None):
        """Tooltips só no modo teclado/mouse. 0.11.1: o ajuste global `gtk-enable-tooltips` não bastou (uma
        descrição azul aparecia sobre o cartão onde o ponteiro invisível parou), então no modo controle os
        widgets ficam SEM texto de tooltip."""
        mode = mode or self.input_tracker.mode
        show = mode != input_mode.GAMEPAD
        for index, button in enumerate(self.app_buttons):
            name = self.apps[index].get("name", _("Application")) if index < len(self.apps) else _("Application")
            button.set_tooltip_text(_("Open {name}").format(name=name) if show else None)
            button.set_has_tooltip(show)
        if self.settings_button is not None:
            self.settings_button.set_tooltip_text(
                hints.settings_tooltip(mode, self.button_mapping, ecodes, self.keyboard_mapping) if show else None)
            self.settings_button.set_has_tooltip(show)
        if self.bluetooth_button is not None:
            self.bluetooth_button.set_tooltip_text(_("Bluetooth") if show else None)
            self.bluetooth_button.set_has_tooltip(show)
        if self.mouse_button is not None:
            self.mouse_button.set_tooltip_text(self.mouse_button_tooltip())
            self.mouse_button.set_has_tooltip(show)
        if self.power_button is not None:
            self.power_button.set_tooltip_text(self.power_button_tooltip())
            self.power_button.set_has_tooltip(show)
        self.show_tab_tooltips()
        if not show:
            app_identity.set_tooltips_enabled(Gtk, False)      # esconde a que já esteja visível

    def show(self):
        PLAYER.configure(self.config)
        self.window.show_all()
        if self.prompt_lock_fd is not None:
            announce(self.prompt_lock_fd)       # quem pedir o FastPad de novo acha esta janela
        self.start_bluetooth_watch()
        self.revealer.set_reveal_child(True)
        # Ao abrir (atalho global durante um jogo) precisa vir à frente; se o gerenciador de janelas
        # não entregar o foco, deixa de ficar no topo depois de um instante.
        self.window.set_keep_above(True)
        GLib.timeout_add(1500, self._release_keep_above_if_unfocused)
        self.focus_acquired = False
        self.start_focus_acquisition()
        self.start_gamepads()
        if self.autostart and self.reader.active:
            GLib.timeout_add(180, self.autostart_app_for_connected_device)      # o som sai lá: só o do aplicativo, se abrir
        else:
            PLAYER.play(launcher_event(opening=True, other="settings" if self.from_settings else ""))
            GLib.timeout_add(SETUP_OFFER_MS, self.offer_system_setup)

    def autostart_app_for_connected_device(self):
        """Launch an app flagged for one of the explicitly selected devices."""
        if self.closed or not self.device_fingerprint or self.mode not in TAB_MODES:
            return GLib.SOURCE_REMOVE
        if self.config.get("any_controller", True):
            selected_ids = {self.device_fingerprint}      # qualquer controle vale (0.11.0)
        else:
            selected_ids = {
                str(item.get("id", "")) for item in self.config.get("autolaunch_devices", [])
                if isinstance(item, dict)
            }
        index = autostart_application_index(self.apps, self.device_fingerprint, selected_ids)
        if index is not None:
            # Sem mexer na seleção: ele pode ser de outra categoria, e o Launcher continua aberto se não iniciar.
            app = self.apps[index]
            LOG.info("Automatic start of %s for controller %s", app.get("name"), self.device_fingerprint)
            self.open_or_activate(app, self.launch, anywhere=True)
        else:
            PLAYER.play(launcher_event(opening=True))
        return GLib.SOURCE_REMOVE

    def hide_pointer_from_controller(self):
        self.pointer.hide()

    def on_mouse_motion(self, *args):
        event = args[-1] if args else None
        if hasattr(event, "x_root"):
            self.input_tracker.note_pointer(event.x_root, event.y_root)
        # Tremor do ponteiro não devolve o cursor nem troca de modo; só movimento real.
        if self.input_tracker.mode == input_mode.KEYBOARD:
            self.pointer.show()
        return False

    def close(self, to=""):
        """`to`: o que entra no lugar do Launcher ("app", "settings" ou "mouse"), que já tem o próprio som."""
        started = time.monotonic()
        if self.closed:
            LOG.debug("CLOSE launcher-dialog ignored: already closed")
            return False
        LOG.info("CLOSE launcher-dialog begin mode=%s device=%s grabbed=%s", self.mode,
                 self.device_path, self.device_grabbed)
        self.closed = True
        self.dismiss_warning()
        PLAYER.play(launcher_event(opening=False, other=to))
        self.screen.hidden()
        app_identity.set_tooltips_enabled(Gtk, True)      # o monitor segue vivo: não deixar desligado
        self._release_keyboard()
        self._focus_source = timers.cancel(getattr(self, "_focus_source", None))
        self.running_float_source = timers.cancel(self.running_float_source)
        self.stop_hold()
        self.stop_bluetooth_watch()
        self.stop_windows_view()
        self.stop_usage()
        self.stop_levels()
        self.stop_displays()
        self.forget_question_view()
        self.screen_transition_source = timers.cancel(self.screen_transition_source)
        LOG.debug("CLOSE stage=stop-scheduled-callbacks elapsed_ms=%.2f", (time.monotonic()-started)*1000)
        if self.reader is not None:
            stage_started = time.monotonic()
            self.stop_gamepads()
            LOG.debug("CLOSE stage=device-release elapsed_ms=%.2f", (time.monotonic()-stage_started)*1000)
        stage_started = time.monotonic()
        self.window.destroy()
        LOG.debug("CLOSE stage=window-destroy elapsed_ms=%.2f", (time.monotonic()-stage_started)*1000)
        stage_started = time.monotonic()
        release_prompt_lock(self.prompt_lock_fd)
        LOG.debug("CLOSE stage=prompt-lock-release elapsed_ms=%.2f", (time.monotonic()-stage_started)*1000)
        self.prompt_lock_fd = None
        if self.on_closed:
            stage_started = time.monotonic()
            self.on_closed(self)
            LOG.debug("CLOSE stage=on_closed-callback elapsed_ms=%.2f", (time.monotonic()-stage_started)*1000)
        LOG.info("CLOSE launcher-dialog end total_ms=%.2f", (time.monotonic()-started)*1000)
        return False

    def launch(self, *_args):
        if self.closed or not self.current_app:
            return GLib.SOURCE_REMOVE
        app = self.current_app
        self.cancel_app_request()       # o que ainda se procurava dá lugar a este
        try:
            app_actions.launch(app)
            PLAYER.play("app_open")
            self.leave_mouse_mode()
            self.close(to="app")
        except (OSError, ValueError) as exc:
            LOG.exception("Failed to start the configured application")
            message = _("Could not launch {name}: {error}").format(name=app.get("name", _("the application")),
                                                                     error=exc)
            self.warn(message)
        return GLib.SOURCE_REMOVE

    def warn(self, message):
        """Mostra um aviso de erro e espera o OK, do mouse, do teclado ou do controle.

        O Launcher segue com as capturas: o controle não passa pelo GTK, e é `process_event` que o entrega ao aviso."""
        self._grab_inputs()
        self.window.set_keep_above(True)
        self.warning = MessageDialog(self.window, message, kind=Gtk.MessageType.ERROR, track=self.pointer.follow)
        try:
            self.warning.ask()
        finally:
            self.warning = None

    def dismiss_warning(self):
        if self.warning is not None:            # um segundo aperto pode chegar com ele já fechado
            self.warning.buttons[0].confirm()
        return GLib.SOURCE_REMOVE

    def cancel(self, *_args):
        self.close()
        return True
