"""Janela de configurações: montagem, gravação e abertura do Launcher.

O resto da janela está nos mixins de `ui/config`: cada seção, os diálogos, a tela Remapear, a navegação
pelo controle e a rolagem.
"""
from __future__ import annotations

import copy
import logging
import threading
import time

from config.schema import CONFIG_VERSION, normalize_button_mapping
from config.store import STORE
from devices.identity import find_gamepad, fingerprint_for_path
from i18n import _
from input import keyboard as keyboard_mapping
from input import mode as inputmode
from input.gamepad import PadShortcut, normalize_pad_combo
from system import instance, system_setup
from system.desktop import detect as detect_desktop
from system.sounds import PLAYER
from ui.common import app_identity, theme, timers
from ui.common.dialogs import UI_GAP_L, UI_GAP_S, install_window_title_bar
from ui.common.focus_navigator import FocusNavigator
from ui.common.pointer import PointerVisibility
from ui.common.screen_follow import ScreenFollower, work_area
from ui.common.widgets import version_label
from ui.components.button import Button
from ui.components.component import on_focus_moved
from ui.components.dialog import MessageDialog
from ui.config.actions_section import ActionsSectionMixin
from ui.config.app_dialog import AppDialogMixin
from ui.config.app_shortcuts import AppShortcutsMixin
from ui.config.apps_section import AppsSectionMixin
from ui.config.behavior_section import BehaviorSectionMixin
from ui.config.categories_section import CategoriesSectionMixin
from ui.config.devices_section import DevicesSectionMixin
from ui.config.displays_section import DisplaysSectionMixin
from ui.config.help_dialog import HelpDialogMixin
from ui.config.launcher_search import LauncherSearchMixin
from ui.config.mouse_section import MouseSectionMixin
from ui.config.navigation import NavigationMixin
from ui.config.onscreen_keyboard import OnScreenKeyboardMixin
from ui.config.remap.capture import CaptureMixin
from ui.config.remap.dialog import RemapDialogMixin
from ui.config.screens_section import ScreensSectionMixin
from ui.config.scrolling import ScrollingMixin
from ui.config.sounds_section import SoundsSectionMixin
from ui.config.system_setup import SystemSetupMixin
from ui.gtk import Gdk, GLib, Gtk, Pango

LOG = logging.getLogger("fastpad.config")


class Editor(
    ActionsSectionMixin, AppDialogMixin, AppShortcutsMixin, AppsSectionMixin, BehaviorSectionMixin,
    CaptureMixin, CategoriesSectionMixin, DevicesSectionMixin, DisplaysSectionMixin, HelpDialogMixin, LauncherSearchMixin,
    MouseSectionMixin, NavigationMixin, OnScreenKeyboardMixin, RemapDialogMixin, ScreensSectionMixin, ScrollingMixin,
    SoundsSectionMixin,
    SystemSetupMixin,
):
    # Modo de entrada compartilhado com o Launcher (ver input/mode.py). O atributo
    # keyboard_mouse_active continua existindo como propriedade sobre o rastreador.
    @property
    def keyboard_mouse_active(self):
        return self.input_tracker.mode == inputmode.KEYBOARD

    @keyboard_mouse_active.setter
    def keyboard_mouse_active(self, value):
        self.input_tracker.set_mode(inputmode.KEYBOARD if value else inputmode.GAMEPAD)

    def _on_input_mode_changed(self, _mode):
        # Pode ser chamado da thread do controle: nunca tocar em widgets aqui.
        GLib.idle_add(self.update_button_action_labels)
        GLib.idle_add(self.refresh_app_shortcut)
        GLib.idle_add(self._apply_tooltip_policy)

    def _apply_tooltip_policy(self):
        """Ponteiro invisível (modo controle) => sem tooltips; mouse/teclado => tooltips normais."""
        app_identity.set_tooltips_enabled(Gtk, self.input_tracker.mode != inputmode.GAMEPAD)
        return GLib.SOURCE_REMOVE

    def __init__(self, device_path=None, edit_app_index=None, input_mode=None, focus=None, open_bluetooth=False,
                 open_setup=False):
        # Ícone de controle e WM_CLASS ligado ao .desktop (antes: engrenagem genérica na barra).
        app_identity.apply_app_identity(app_identity.PROGRAM_CONFIG, Gtk, GLib)
        self.requested_input_mode = input_mode  # "keyboard" | "gamepad" | None
        self.input_tracker = inputmode.InputModeTracker(
            inputmode.KEYBOARD, on_change=self._on_input_mode_changed)
        self._shown_action_labels = {}
        self.data = STORE.load()
        self.saved_data = copy.deepcopy(self.data)     # base para gravar só o que mudou nesta janela
        self.save_error = ""
        self.restart_for_language = False   # trocou o idioma: o config_main reabre a janela no novo idioma
        self.unsaved_warned = None      # o que Sair já avisou que não conseguiu salvar
        self.button_mapping = normalize_button_mapping(self.data.get("button_mapping"))
        self.keyboard_mapping = keyboard_mapping.normalize_keyboard_mapping(self.data.get("keyboard_mapping"))
        # Atalho global (tecla que abre o Launcher): código evdev + nome GDK (para exibir/detectar conflitos).
        self.launcher_hotkey_code = int(self.data["launcher_hotkey_code"])
        self.launcher_hotkey_name = str(self.data.get("launcher_hotkey_name", "") or "")
        self.launcher_hotkey_combo = keyboard_mapping.normalize_combo(self.data.get("launcher_hotkey_combo"))
        self.desktop = detect_desktop()
        self.setup_state = system_setup.read_state()    # o que falta no sistema: o AppImage não instala nada sozinho
        self.hotkey_draft = self.current_hotkey()
        self.launcher_pad_combo = normalize_pad_combo(self.data.get("launcher_pad_combo"))   # 0.12.0
        self.pad_combo_draft = list(self.launcher_pad_combo)
        self.mouse_combo = list(self.data["mouse_pad_combo"])
        self.pad_capture = None
        self.pad_shortcut = PadShortcut()
        self.deferred_start = 0             # muda a cada START e a cada atalho: invalida o START adiado
        self.capture_ended = 0.0
        self.closed_by_shortcut = False
        self.pending_button_capture = None
        self.active_remap_dialog = None
        self.capture_dialog = None
        self.remap_capture_buttons = {}
        self.keyboard_capture_buttons = {}
        self.keyboard_draft = dict(self.keyboard_mapping)
        self.keyboard_highlight = None
        self.keyboard_capture_dialog = None
        self.remap_dialog_widget = None
        self.initial_edit_index = edit_app_index
        self.initial_bluetooth = bool(open_bluetooth)
        self.initial_setup = bool(open_setup)
        self.active_bluetooth_dialog = None
        self.nav_path = find_gamepad(device_path)
        self.device_fingerprint = fingerprint_for_path(self.nav_path)
        profiles = self.data.get("button_mappings", {})
        if self.device_fingerprint and isinstance(profiles, dict):
            self.button_mapping = normalize_button_mapping(
                profiles.get(self.device_fingerprint, self.button_mapping)
            )
        self.nav_reader = None
        self.nav_stop = threading.Event()
        self.right_scroll_velocity = 0.0
        self.right_scroll_source = None
        self.scroll_travel = 0.0                # pixels rolados desde o último som, e quando ele foi
        self.scroll_sounded = 0.0
        self.scroll_position = 0.0              # onde a página estava na última mudança
        self.device_store = None
        self.device_view = None
        self.connected_device_cache = []
        self.known_device_cache = {}
        self.hotplug = None
        self.hotplug_active = False
        self.device_refresh_source = None
        self.device_reconcile_source = None      # 0.12.0: reconciliação lenta (com udev ativo)
        self.device_scan_rescan = False
        self.keyboard_mouse_active = True
        self.focus_navigator = FocusNavigator(
            lambda widget, row: self._focus(widget, select_tree=True, row_index=row))
        self.confirm_remove_dialog = None
        self.active_app_dialog = None
        self.system_keyboard_process = None
        self.header_control_buttons = []
        self.header_control_box = None
        self.scroll_animation_source = None
        self.scroll_animation_state = None
        self.direct_edit_mode = self.initial_edit_index is not None or self.initial_bluetooth or self.initial_setup
        self.device_scan_lock = threading.Lock()
        self.device_scan_pending = False
        self.device_scan_shutdown = False

        self.win = Gtk.Window(title="FastPad")
        self.pointer = PointerVisibility(self.win, may_hide=lambda: not self.nav_stop.is_set(),
                                         on_motion=self.on_mouse_motion, on_use=self.on_mouse_motion)
        self.win.set_default_size(*self._size_for(work_area()))
        self.win.set_position(Gtk.WindowPosition.CENTER)
        self.win.set_resizable(True)
        self.win.set_border_width(0)
        self.win.connect("destroy", self.on_destroy)
        self.win.connect("delete-event", self.on_window_delete)
        self._track_navigation_window(self.win)
        self.win.connect("key-press-event", self.on_keyboard_key)
        self.win.add_events(Gdk.EventMask.POINTER_MOTION_MASK)
        self.win.connect("motion-notify-event", self.on_mouse_motion)
        self.win.connect("scroll-event", self.on_settings_scroll)
        self.header_control_box, self.header_control_buttons = install_window_title_bar(
            self.win, "FastPad", self.exit_editor)

        theme.install("config")
        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=UI_GAP_L)
        outer.set_border_width(UI_GAP_L)
        self.win.add(outer)

        settings_scroll = Gtk.ScrolledWindow()
        self.settings_scroll = settings_scroll
        # Keep GTK's native scroll viewport and scrollbar together. The former
        # edge overlays/custom external scrollbar could compete with pointer,
        # wheel and kinetic events near section headings.
        settings_scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        settings_scroll.set_kinetic_scrolling(True)
        settings_scroll.set_overlay_scrolling(False)
        settings_scroll.connect("scroll-event", self.on_settings_scroll)
        settings_scroll.get_vadjustment().connect("changed", self.on_page_resized)
        settings_scroll.get_vadjustment().connect("value-changed", self.on_page_moved)
        settings_scroll.get_style_context().add_class("settings-scroll")
        settings_scroll.set_min_content_height(1)
        settings_scroll.set_margin_bottom(0)
        settings_scroll.set_hexpand(True)
        settings_scroll.set_vexpand(True)
        outer.pack_start(settings_scroll, True, True, 0)
        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=UI_GAP_L)
        root.set_border_width(0)
        root.get_style_context().add_class("settings-content")
        settings_scroll.add(root)
        self.settings_content = root
        # O Viewport rolava INSTANTANEAMENTE até o widget focado (salto de ~200 px, medido) e
        # competia com a animação própria. Desligamos o focus-adjustment do GTK: quem rola é
        # ensure_widget_visible(), de forma suave e chegando às pontas.
        viewport = settings_scroll.get_child()
        viewport.set_focus_vadjustment(Gtk.Adjustment())
        viewport.set_focus_hadjustment(Gtk.Adjustment())

        self._build_apps_section(root)
        self._build_categories_section(root)
        self._build_behavior_section(root)
        self._build_sounds_section(root)
        self._build_screens_section(root)
        self._build_devices_section(root)
        self._build_displays_section(root)
        self._build_mouse_section(root)
        self._build_actions_section(root)

        bottom = Gtk.Box(spacing=UI_GAP_S)
        self.version_label = version_label()
        bottom.pack_start(self.version_label, False, False, 0)
        self.status = Gtk.Label(label=self.idle_status())
        self.status.set_xalign(0)
        self.status.set_hexpand(True)
        self.status.set_line_wrap(True)     # duas linhas cabem na altura dos botões
        self.status.set_lines(2)
        self.status.set_ellipsize(Pango.EllipsizeMode.END)
        self.close_button = Button(_("Exit"), self.exit_editor, size=(130, 48))
        self.save_button = Button(_("Open Launcher"), self.open_launcher, size=(170, 48))
        bottom.pack_start(self.status, True, True, 0)
        bottom.pack_end(self.save_button, False, False, 0)
        bottom.pack_end(self.close_button, False, False, 0)
        outer.pack_end(bottom, False, False, 0)
        # De Remapear, no canto, desce-se ao alto da cruz de setas.
        # Do primeiro olho sobe-se ao botão acima dele: a moldura da tabela, 1 px para dentro, levaria ao do meio.
        self.win.navigation_links = {(self.remap_button, "down"): self.button_action_key_labels["dpad_up"],
                                     (self.category_table.rows[0].eye, "up"): self.action_buttons[0]}
        self.refresh_combo()
        # "set-focus" chega antes de o foco mudar: a legenda lê o foco novo depois.
        on_focus_moved(self.win, lambda _focus: GLib.idle_add(self.update_table_hint))
        for table in (self.view, self.device_view):
            table.get_selection().connect("changed", lambda *_: GLib.idle_add(self.update_table_hint))
        if self.direct_edit_mode:
            # The Y action opens only the per-app editor. Keep the settings
            # window unmapped so it never flashes behind the edit dialog.
            self.win.hide()
        else:
            self.win.show_all()
            self.screen_follower = ScreenFollower(self.win, self._fit_screen)
            self.displays_section.start()
        self.set_header_controls_visible(False)
        # Initial focus follows the visual order: the application table is first.
        # The direct per-app editor owns focus in this mode; the settings view
        # is intentionally never shown.
        if not self.direct_edit_mode and focus == "language":
            self._focus(self.language_combo)        # reaberta depois de trocar o idioma: volta ao mesmo campo
        elif not self.direct_edit_mode:
            self.view.grab_focus()
            if len(self.store):
                self.view.set_cursor(Gtk.TreePath.new_from_indices([0]))
        self.start_controller_navigation()
        PLAYER.configure(self.data)         # só agora: montar a tela não faz som
        self.closing_sounded = self.direct_edit_mode        # nesse modo, quem abre e fecha é o diálogo
        if not self.direct_edit_mode and focus is None:
            self._sound_when_drawn()
        if self.initial_edit_index is not None:
            GLib.idle_add(self.open_initial_app_editor)
        elif self.initial_bluetooth:
            GLib.idle_add(self.open_initial_bluetooth)
        elif self.initial_setup:
            GLib.idle_add(self.open_initial_setup)
        elif focus is None and system_setup.should_offer(self.setup_state):
            GLib.idle_add(self.offer_system_setup)

    @staticmethod
    def _size_for(area):
        """O tamanho da janela numa tela com essa área útil."""
        if area is None:
            return 1040, 760
        return min(1040, max(760, int(area.width * 0.90))), max(420, min(760, int(area.height * 0.82)))

    def _fit_screen(self, area):
        """As telas mudaram: o tamanho que ela teria se abrisse agora. Maximizada, quem a ajusta é o Cinnamon."""
        if self.win.is_maximized():
            return False
        self.win.resize(*self._size_for(area))
        return True

    def _sound_when_drawn(self):
        """O som de abrir, o mesmo do Launcher, sai com o primeiro desenho da janela: pedido ao montá-la, vinha bem antes
        de ela aparecer."""
        def drawn(window, _cairo):
            window.disconnect(handler)
            PLAYER.play("launcher_open")
            return False
        handler = self.win.connect_after("draw", drawn)

    def set_header_controls_visible(self, visible):
        """Show titlebar controls only during mouse interaction, keeping geometry reserved."""
        for button in self.header_control_buttons:
            # Never remove controls from the layout: opacity keeps titlebar
            # geometry exactly the same in active and backdrop states.
            button.set_visible(True)
            button.set_opacity(1.0 if visible else 0.0)
            button.set_sensitive(bool(visible))
        return GLib.SOURCE_REMOVE

    def on_destroy(self, *_):
        started = time.monotonic()
        LOG.info("CLOSE config destroy begin nav_device=%s grabbed=%s", self.nav_path, self.nav_device_grabbed)
        if not self.closing_sounded and not self.restart_for_language:
            PLAYER.play("launcher_close")
        self.device_scan_shutdown = True
        self.displays_section.close()
        app_identity.set_tooltips_enabled(Gtk, True)
        self.nav_stop.set()
        self.right_scroll_source = timers.cancel(self.right_scroll_source)
        self.scroll_animation_source = timers.cancel(self.scroll_animation_source)
        self.device_refresh_source = timers.cancel(getattr(self, "device_refresh_source", None))
        self.device_reconcile_source = timers.cancel(getattr(self, "device_reconcile_source", None))
        if self.hotplug is not None:
            self.hotplug.stop()
        if self.nav_reader is not None:
            self.nav_reader.stop()
            self.nav_reader = None
        LOG.debug("CLOSE config stage=stop-sources-and-release-input elapsed_ms=%.2f",
                  (time.monotonic()-started)*1000)
        Gtk.main_quit()
        LOG.info("CLOSE config destroy end total_ms=%.2f", (time.monotonic()-started)*1000)

    def idle_status(self):
        return "" if len(self.store) else _("No application configured. Use Add option to include the first one.")

    def warn_not_saved(self):
        MessageDialog(
            self.win, self.save_error, _("The editing is still open. Save again or cancel to discard."),
            track=self._track_navigation_window).ask()

    def collect_config(self):
        apps = [
            {
                "name": row[0], "command": row[1], "arguments": row[2],
                "icon": row[3], "autostart_on_connect": bool(row[4]),
                "autostart_devices": [item for item in str(row[6] or "").split("\n") if item],
                "disable_confirmation": bool(row[5]), **row[7],
            }
            for row in self.store if row[0] and row[1]
        ]
        index = self.default_combo.get_active()
        index = max(0, min(index, len(apps) - 1))
        return {
            "config_version": CONFIG_VERSION,
            "any_controller": self.any.get_active(),
            "confirm_before_launch": self.confirm.get_active(),
            "kill_child_processes": self.kill_children.get_active(),
            "debug_logging": self.debug.get_active(),
            "language": self.selected_language(),
            "applications": apps,
            "launcher_tabs": self.collect_categories(),
            "hidden_categories": self.collect_hidden_categories(),
            "default_application": apps[index]["name"] if apps else "",
            "autolaunch_devices": [
                {"id": row[2], "name": row[1]}
                for row in self.device_store
                if row[0] and row[2]
            ],
            "button_mapping": normalize_button_mapping(
                self.data.get("button_mapping") if self.device_fingerprint else self.button_mapping
            ),
            "launcher_hotkey_code": int(self.launcher_hotkey_code),
            "launcher_hotkey_name": str(self.launcher_hotkey_name or ""),
            "launcher_hotkey_combo": list(self.launcher_hotkey_combo),
            "launcher_pad_combo": list(self.launcher_pad_combo),
            "keyboard_mapping": dict(self.keyboard_mapping),
            **self.collect_mouse_config(),
            **self.collect_sounds_config(),
            **self.collect_screens_config(),
            "button_mappings": {
                str(device_id): normalize_button_mapping(mapping)
                for device_id, mapping in (self.data.get("button_mappings", {}) or {}).items()
                if isinstance(device_id, str) and isinstance(mapping, dict)
            },
        }

    def _save(self, data):
        """Grava só o que mudou nesta janela desde a última gravação: o que outro processo alterou nesse
        meio-tempo continua valendo."""
        changes = {key: value for key, value in data.items() if value != self.saved_data.get(key)}
        if not self._update_store(lambda current: current.update(changes)):
            return False
        self.data = data
        self.saved_data.update(copy.deepcopy(data))
        return True

    def _update_store(self, change):
        try:
            STORE.update(change, base=self.saved_data)
        except OSError as exc:
            LOG.exception("Could not save the configuration")
            self.save_error = _("Could not save the settings: {error}.").format(error=exc.strerror or exc)
            self.status.set_text(self.save_error)
            PLAYER.play("error")
            return False
        self.save_error = ""
        return True

    def persist_changes(self):
        data = self.collect_config()
        if not self._save(data):
            return False
        profiles = data.get("button_mappings", {})
        current = profiles.get(self.device_fingerprint) if self.device_fingerprint and isinstance(profiles, dict) else None
        self.button_mapping = normalize_button_mapping(current or data.get("button_mapping"))
        self.update_button_action_labels()
        return True

    def _check_launcher_started(self, process):
        return_code = process.poll()
        if return_code is None:
            self.win.destroy()
            return GLib.SOURCE_REMOVE
        PLAYER.play("error")
        self.closing_sounded = False
        instance.reacquire_config_window_lock()
        self.closed_by_shortcut = False         # a janela continua aberta: o atalho volta a valer
        if return_code == instance.EXIT_LAUNCHER_ALREADY_OPEN:
            self.status.set_text(_("The Launcher is already open."))
        else:
            self.status.set_text(
                _("Could not open the Launcher. Check the connected controller and see the logs.")
            )
        self.nav_stop = threading.Event()
        self.start_controller_navigation()
        return GLib.SOURCE_REMOVE

    def open_launcher(self, *_args):
        """Save settings, release the editor's device and verify the picker starts. True while the Launcher is starting
        (the window closes once it is up); False when nothing was started."""
        if not self.persist_changes():
            return False
        command = instance.launcher_command(self.input_tracker.mode, self.nav_path)
        self._release_navigation_device()
        # O Launcher recusa abrir enquanto a janela de configurações segura o lock
        # (reason=config-window-open): soltamos o lock antes e o retomamos se ele falhar.
        instance.release_config_window_lock()
        try:
            process = instance.start(command)
        except OSError as exc:
            PLAYER.play("error")
            instance.reacquire_config_window_lock()
            self.status.set_text(_("Could not open the Launcher: {error}").format(error=exc))
            self.nav_stop = threading.Event()
            self.start_controller_navigation()
            return False
        PLAYER.play("launcher_close")         # já, e não quando a janela sair: o Launcher leva um instante
        self.closing_sounded = True
        # Give GTK/evdev a moment to initialize. Keep settings open unless the
        # child process entered its own Gtk.main() successfully.
        GLib.timeout_add(450, self._check_launcher_started, process)
        return True

    def exit_editor(self, *_args):
        """Save settings before leaving; do not restart/open the launcher."""
        pending = self.collect_config()
        if not self.persist_changes():
            if pending != self.unsaved_warned:
                self.unsaved_warned = pending
                self.status.set_text(_("{error} Choose Exit again to close without saving.").format(error=self.save_error))
                return
            LOG.warning("Settings window closed without saving: %s", self.save_error)
        self.win.destroy()

    def on_window_delete(self, *_args):
        # The window-manager close button follows Sair; B explicitly returns to Launcher.
        self.exit_editor()
        return True
