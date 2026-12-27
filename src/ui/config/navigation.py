"""Navegação pelo controle e pelo teclado: foco, janela ativa e leitura exclusiva do controle."""
from __future__ import annotations

import copy
import logging
import time

from config.schema import normalize_button_mapping
from devices.gamepad_group import GamepadGroup
from devices.gamepad_reader import HAT_AXES
from devices.identity import ecodes, evdev
from i18n import _
from input.gamepad import PadShortcut, leading_axis
from input.keyboard import key_label
from input.mouse import HAT_BUTTONS
from input.sounds import navigation_event
from system.sounds import PLAYER
from ui.common.button_labels import friendly_button_label
from ui.common.focus_navigator import table_row
from ui.components.component import Component
from ui.components.dialog import MessageDialog
from ui.components.slider import Slider
from ui.components.table import Table
from ui.config.app_shortcuts import MOUSE_RULE_COMBO
from ui.config.remap.capture import COMBO_CAPTURES
from ui.gtk import Gdk, GLib, Gtk

LOG = logging.getLogger("fastpad.config")


class NavigationMixin:
    CAPTURE_GRACE_S = 1.0       # a tecla que encerrou uma captura ainda chega pelo monitor logo depois

    def _track_navigation_window(self, window):
        """Make every GTK window in this process participate in evdev focus ownership."""
        if window is not self.win:
            self.pointer.follow(window)
        window.connect("focus-in-event", self.on_application_focus_in)
        window.connect("focus-out-event", self.on_application_focus_out)
        return window

    @property
    def nav_device_grabbed(self):
        return self.nav_reader is not None and self.nav_reader.grabbed

    def _set_navigation_device_grabbed(self, enabled):
        if not enabled:
            self.pad_shortcut.reset()
        return self.nav_reader is not None and self.nav_reader.set_grabbed(enabled)

    def on_application_focus_in(self, *_args):
        started = time.monotonic()
        LOG.debug("FOCUS config IN begin window=%s nav_device=%s grabbed=%s",
                  self.win.get_title() if self.win else None,
                  self.nav_path, self.nav_device_grabbed)
        self._set_navigation_device_grabbed(True)
        LOG.debug("FOCUS config IN end grabbed=%s elapsed_ms=%.2f",
                  self.nav_device_grabbed, (time.monotonic()-started)*1000)
        return False

    def on_application_focus_out(self, *_args):
        started = time.monotonic()
        LOG.debug("FOCUS config OUT begin nav_device=%s grabbed=%s; scheduling active-window check",
                  self.nav_path, self.nav_device_grabbed)
        # A GTK modal dialog is another top-level in this process. Defer the
        # decision until GTK has transferred focus to it or to another app.
        GLib.idle_add(self._sync_navigation_device_grab, started)
        return False

    def _sync_navigation_device_grab(self, focus_out_started=None):
        started = time.monotonic()
        has_active_window = self.any_window_active()
        self._set_navigation_device_grabbed(has_active_window)
        LOG.debug("FOCUS config sync active_window=%s grabbed=%s elapsed_ms=%.2f since_focus_out_ms=%s",
                  has_active_window, self.nav_device_grabbed,
                  (time.monotonic()-started)*1000,
                  f"{(time.monotonic()-focus_out_started)*1000:.2f}" if focus_out_started else "n/a")
        return GLib.SOURCE_REMOVE

    @staticmethod
    def any_window_active():
        try:
            return any(window.get_visible() and window.is_active() for window in Gtk.Window.list_toplevels())
        except Exception:
            LOG.debug("Could not determine the active GTK window", exc_info=True)
            return False

    def start_controller_navigation(self):
        """Lê o controle que abriu a tela, já, e os outros conectados. Os que chegarem depois vêm por
        `_apply_device_scan_result`."""
        if evdev is None:
            return
        self.nav_reader = GamepadGroup(self.handle_controller_event, GLib.idle_add,
                                       on_lost=self.on_controller_lost, on_found=self.on_controller_found, triggers=True)
        # When this process already owns an active GTK window, capture
        # controller events before starting the reader thread.
        self._sync_navigation_device_grab()
        if self.nav_path:
            try:
                self.nav_reader.open(self.nav_path, self.device_fingerprint)
                self.status.set_text(self.idle_status())
            except OSError as exc:
                self.status.set_text(_("Could not open the controller {path}: {error}").format(path=self.nav_path, error=exc))
        self.nav_reader.adopt(self.connected_device_cache)

    def toggle_by_shortcut(self):
        capturing = self.capture_dialog is not None or self.keyboard_capture_dialog is not None
        if capturing or time.monotonic() - self.capture_ended < self.CAPTURE_GRACE_S:
            LOG.info("Global shortcut ignored: key or button capture")
        elif self.closed_by_shortcut:
            LOG.debug("Global shortcut ignored: the window is already closing")
        elif self.any_window_active() and getattr(self.active_window(), "busy", False):
            LOG.info("Global shortcut ignored: an installation is in progress")      # fecharia sozinha ao terminar, sem o resultado
        elif self.any_window_active():
            LOG.info("Global shortcut: closing the settings window and going back to the Launcher")
            self.closed_by_shortcut = True
            GLib.timeout_add(20, self._close_next_window)
        else:
            LOG.info("Global shortcut: bringing the settings window back to focus")
            self.bring_to_front(self.active_window())
        return GLib.SOURCE_CONTINUE         # é também o tratador do sinal enviado pelo monitor

    def bring_back(self):
        """O FastPad foi pedido de novo pelo menu do sistema, com esta janela aberta."""
        if not self.closed_by_shortcut:
            self.bring_to_front(self.active_window())
        return GLib.SOURCE_CONTINUE

    def _toggle_from_pad(self):
        self.toggle_by_shortcut()
        return GLib.SOURCE_REMOVE

    def _activate_deferred_start(self, serial):
        if serial == self.deferred_start and not self.nav_stop.is_set():
            if not self._press_dialog_button("start"):
                self.dispatch_navigation("activate")
        return GLib.SOURCE_REMOVE

    def _dialog_button(self, code, mapping):
        """Nome do botão, se o diálogo ativo lhe dá função própria (`controller_button`); senão None."""
        if not hasattr(self.active_window(), "controller_button"):
            return None
        if code in mapping.values():
            return next((name for name in ("close", "edit", "start") if mapping[name] == code), None)
        return {ecodes.BTN_TL: "previous", ecodes.BTN_TR: "next"}.get(code)

    def _press_dialog_button(self, name):
        handler = getattr(self.active_window(), "controller_button", None)
        return handler is not None and handler(name)

    def _close_next_window(self):
        """Cancela os diálogos abertos (cada um roda o próprio laço) e, sem nenhum, faz o que o B faz: salva e volta ao
        Launcher. A janela fecha quando ele abre; se não salvar ou ele não abrir, fica aberta, com o aviso."""
        if self.nav_stop.is_set():
            return GLib.SOURCE_REMOVE           # a janela principal já foi destruída
        dialogs = [window for window in Gtk.Window.list_toplevels()
                   if isinstance(window, Gtk.Dialog) and window.get_visible()]
        if dialogs:
            for dialog in dialogs:
                dialog.response(Gtk.ResponseType.CANCEL)
            return GLib.SOURCE_CONTINUE
        if self.direct_edit_mode:
            return GLib.SOURCE_CONTINUE         # open_initial_app_editor encerra ao voltar do diálogo
        self.closed_by_shortcut = self.open_launcher()
        return GLib.SOURCE_REMOVE

    def active_window(self):
        visible = [window for window in Gtk.Window.list_toplevels() if window.get_visible()]
        modal = [window for window in visible if window is not self.win and window.get_modal()]
        if not modal:
            return self.win
        parents = {window.get_transient_for() for window in modal}
        top = [window for window in modal if window not in parents]
        return (top or modal)[-1]

    @staticmethod
    def _widget_is_descendant(widget, ancestor):
        current = widget
        while current is not None:
            if current is ancestor:
                return True
            current = current.get_parent()
        return False

    def _focus(self, widget, select_tree=False, row_index=None):
        if widget is None:
            return
        widget.grab_focus()
        if select_tree and isinstance(widget, Gtk.TreeView):
            count = len(widget.get_model())
            if count:
                index = max(0, min(count - 1, row_index if row_index is not None else 0))
                widget.set_cursor(Gtk.TreePath.new_from_indices([index]))
        GLib.idle_add(self.ensure_widget_visible, widget)

    def open_dropdown_for(self, window):
        """A lista suspensa aberta na janela, se houver."""
        return getattr(window, "open_dropdown", None)

    @staticmethod
    def _focus_place(window):
        """Onde o foco está: o item, a linha da tabela e o valor da barra."""
        focus = window.get_focus()
        return (focus, table_row(focus) if isinstance(focus, Gtk.TreeView) else None,
                focus.percent if isinstance(focus, Slider) else None)

    def navigate_focus(self, direction):
        """Leva o foco ao vizinho na janela ativa, seja ela qual for (`FocusNavigator`)."""
        self._move_with_sound(direction, lambda window: self._navigate(window, direction))

    def _move_with_sound(self, direction, move):
        """Sem nada naquele sentido, silêncio."""
        window = self.active_window()
        before, requested = self._focus_place(window), PLAYER.requested
        move(window)
        if PLAYER.requested == requested and self._focus_place(window) != before:
            PLAYER.play(navigation_event(direction))

    def _navigate(self, window, direction):
        dropdown = self.open_dropdown_for(window)
        if dropdown is not None and dropdown.navigate_popup(direction, window):
            return
        focused = window.get_focus()
        if isinstance(focused, Component) and focused.adjust(direction):
            return
        self.focus_navigator.move(window, direction)

    def tab_focus(self, forward=True):
        """Tab e Shift+Tab: como direita e esquerda, mas no fim da linha seguem para a próxima (`FocusNavigator.tab`)."""
        self._move_with_sound("right" if forward else "left", lambda window: self._tab(window, forward))

    def _tab(self, window, forward):
        dropdown = self.open_dropdown_for(window)
        if dropdown is not None and dropdown.navigate_popup("right" if forward else "left", window):
            return
        self.focus_navigator.tab(window, forward)

    def activate_focused(self):
        window = self.active_window()
        focused = window.get_focus()
        dropdown = self.open_dropdown_for(window)
        if dropdown is not None:
            dropdown.activate_popup_selection(window)
            return
        if focused is None and window is self.win:
            # Nada selecionado (após B): confirmar só restaura a seleção, sem acionar nada.
            self._focus(self.view, select_tree=True, row_index=0)
            return
        if focused is None:
            window.child_focus(Gtk.DirectionType.TAB_FORWARD)
            focused = window.get_focus()
        if isinstance(focused, Component):
            focused.confirm()

    def focused_table(self):
        """A tabela com o foco na janela ativa, se houver; senão None."""
        window = self.active_window()
        focus = window.get_focus() if window is not None else None
        if isinstance(focus, Table):
            return focus
        categories = getattr(self, "category_table", None)      # nela, o foco fica nos botões das linhas
        return categories if categories is not None and categories.focused_row() is not None and window is self.win else None

    def run_table_shortcut(self, name):
        """Remover (`"remove"`) ou editar (`"edit"`) a linha escolhida da tabela em foco. False se não se aplica.

        Depois de remover, a linha vizinha fica escolhida: o próximo X age sobre ela."""
        table = self.focused_table()
        action = getattr(table, f"on_{name}", None) if table is not None else None
        index = table.selected_index() if action is not None else None
        if index is None:
            return False
        window = self.active_window()
        action()
        rows = len(table.get_model()) if isinstance(table, Table) else 0       # a das categorias cuida do próprio foco
        if name == "remove" and rows and table.selected_index() is None and window.get_focus() is table:
            table.set_cursor(Gtk.TreePath.new_from_indices([min(index, rows - 1)]))
        GLib.idle_add(self.update_table_hint)
        return True

    @staticmethod
    def _table_can(table, name):
        """O atalho `name` vale para a linha escolhida da tabela?"""
        index = table.selected_index()
        if getattr(table, f"on_{name}", None) is None or index is None:
            return False
        allowed = getattr(table, f"can_{name}", None)
        return allowed is None or allowed(index)

    def update_table_hint(self, *_args):
        """Legenda abaixo da tabela em foco com os atalhos dela, no modo de entrada atual; as outras ficam vazias."""
        bt_dialog = getattr(self, "active_bluetooth_dialog", None)
        tables = [table for table in (getattr(self, "view", None), getattr(self, "category_table", None),
                                      getattr(self, "device_view", None),
                                      getattr(bt_dialog, "table", None))
                  if table is not None]
        table = self.focused_table()
        parts = []
        keyboard = self.keyboard_mouse_active
        categories = getattr(self, "category_table", None)
        action = categories.focused_action() if categories is not None and self.active_window() is self.win else None
        if action is not None:          # os botões dela só têm desenho: a legenda diz o que confirmar faz
            table = categories
            key = key_label("Return") if keyboard else friendly_button_label(self.button_mapping["confirm"])
            parts.append(_("{key}: {action}").format(key=key, action=action))
        if table is not None:
            if self._table_can(table, "remove") and action != _("Remove"):
                key = key_label("Delete") if keyboard else friendly_button_label(self.button_mapping["close"])
                template = (_("{key}: Forget") if getattr(table, "remove_kind", "") == "forget"
                            else _("{key}: Remove"))
                parts.append(template.format(key=key))
            if self._table_can(table, "edit") and action != _("Edit") and not (keyboard and action is not None):
                key = key_label("Return") if keyboard else friendly_button_label(self.button_mapping["edit"])
                parts.append(_("{key}: Edit").format(key=key))
        for each in tables:
            each.hint.set_text(" · ".join(parts) if each is table else "")
        return GLib.SOURCE_REMOVE

    def _table_button(self, name, activates):
        """X ou Y numa tabela: o atalho dela. X com o foco numa tabela que remove nunca volta ao Launcher (sem linha,
        não faz nada); sem atalho, o botão faz o que faz fora da tabela."""
        table = self.focused_table()
        if self.run_table_shortcut(name):
            return GLib.SOURCE_REMOVE
        if name == "remove" and table is not None and table.on_remove is not None:
            return GLib.SOURCE_REMOVE
        self.dispatch_navigation("activate" if activates else "back")
        return GLib.SOURCE_REMOVE

    def back_or_close(self):
        window = self.active_window()
        dropdown = self.open_dropdown_for(window)
        if window is self.capture_dialog and self.pending_button_capture is not None:
            self.pending_button_capture = None
            window.response(Gtk.ResponseType.CANCEL)
        elif dropdown is not None:            # 0.11.3: a lista aberta fecha primeiro; só depois a janela
            dropdown.close()
        elif window is self.win:
            # B sai direto (0.10.21): salva e volta ao Launcher, sem a etapa de "desselecionar".
            self.open_launcher()
        elif isinstance(window, Gtk.Dialog):
            unsaved = getattr(window, "unsaved", None)
            response = self.ask_unsaved(window) if unsaved is not None and unsaved() else Gtk.ResponseType.CANCEL
            if response is not None:
                window.response(response)

    def ask_unsaved(self, window):
        """Voltar com mudança por salvar: a resposta a dar à janela, ou None para continuar nela."""
        answer = MessageDialog(
            window, _("Save the changes?"), _("The changes in this window have not been saved yet."),
            ((_("Keep editing"), Gtk.ResponseType.CANCEL), (_("Discard"), Gtk.ResponseType.REJECT),
             (_("Save"), Gtk.ResponseType.OK)),
            track=self._track_navigation_window, kind=Gtk.MessageType.QUESTION).ask()
        return {Gtk.ResponseType.OK: Gtk.ResponseType.OK,
                Gtk.ResponseType.REJECT: Gtk.ResponseType.CANCEL}.get(answer)

    @staticmethod
    def watch_unsaved(dialog, current, unsaved=False):
        """Voltar pergunta antes de fechar `dialog` se `current()` não for mais o de agora, ou se já há mudança por gravar
        (`unsaved`)."""
        initial = copy.deepcopy(current())
        dialog.unsaved = lambda: unsaved or current() != initial

    def dispatch_navigation(self, action, value=None):
        if action == "move":
            self.navigate_focus(value)
        elif action == "activate":
            self.activate_focused()
        elif action == "back":
            self.back_or_close()
        return GLib.SOURCE_REMOVE

    def on_keyboard_key(self, _widget, event):
        self.keyboard_mouse_active = True
        if event.keyval == Gdk.KEY_Up:
            self.navigate_focus("up")
            return True
        if event.keyval == Gdk.KEY_Down:
            self.navigate_focus("down")
            return True
        if event.keyval == Gdk.KEY_Left:
            self.navigate_focus("left")
            return True
        if event.keyval == Gdk.KEY_Right:
            self.navigate_focus("right")
            return True
        if event.keyval in (Gdk.KEY_Tab, Gdk.KEY_ISO_Left_Tab):
            self.tab_focus(forward=event.keyval == Gdk.KEY_Tab)
            return True
        if event.keyval in (Gdk.KEY_Return, Gdk.KEY_KP_Enter, Gdk.KEY_space):
            self.activate_focused()
            return True
        if event.keyval == Gdk.KEY_Escape:
            self.back_or_close()
            return True
        if event.keyval in (Gdk.KEY_Delete, Gdk.KEY_KP_Delete) and self.run_table_shortcut("remove"):
            return True
        return False

    def hide_pointer_from_controller(self):
        self.keyboard_mouse_active = False
        self.pointer.hide()

    def on_mouse_motion(self, *args):
        event = args[-1] if args else None
        if hasattr(event, "x_root"):
            self.input_tracker.note_pointer(event.x_root, event.y_root)
        else:
            self.keyboard_mouse_active = True
        # Tremor do ponteiro não troca de modo nem devolve o cursor/controles de janela.
        if not self.keyboard_mouse_active:
            return False
        self.set_header_controls_visible(True)
        self.pointer.show()
        return False

    CONTROLLER_LOST = _("Controller reading interrupted")

    def on_controller_lost(self, path, exc):
        self.status.set_text(f"{self.CONTROLLER_LOST}: {exc}")
        if path == self.nav_path:
            self.nav_path = None
            self.pad_shortcut.reset()
            self.set_right_scroll_axis(0.0)

    def on_controller_found(self):
        if self.status.get_text().startswith(self.CONTROLLER_LOST):
            self.status.set_text(self.idle_status())

    def button_profile(self, identity):
        """Mapeamento salvo para um controle, ou o padrão."""
        profiles = self.data.get("button_mappings") or {}
        return normalize_button_mapping(profiles.get(identity) or self.data.get("button_mapping"))

    def _follow_controller(self, path):
        """O usuário passou a usar outro controle. Com o Remapear aberto, o perfil em edição continua o mesmo."""
        identity = self.nav_reader.identity(path)
        if self.active_remap_dialog is not None and identity != self.device_fingerprint:
            return
        self.nav_path = path
        if identity != self.device_fingerprint:
            self.device_fingerprint = identity
            self.button_mapping = self.button_profile(identity)
            self.update_button_action_labels()
        self.pad_shortcut.reset()
        self.set_right_scroll_axis(0.0)

    def handle_controller_event(self, event):
        """Trata uma entrada do leitor (`PadInput`), na thread principal.

        Release de botão e ruído analógico NÃO contam como uso do controle: só ações
        deliberadas escondem o ponteiro e trocam as legendas para o modo controle.
        """
        if self.nav_stop.is_set():
            return
        mapping = None          # o do controle que enviou
        path = getattr(event, "path", "")
        if path:
            if not self.nav_reader.accept(event):
                return
            if path != self.nav_path:
                self._follow_controller(path)
            identity = self.nav_reader.identity(path)
            if identity != self.device_fingerprint:
                mapping = self.button_profile(identity)
                if self.pending_button_capture not in (None, *COMBO_CAPTURES):
                    if event.type == ecodes.EV_KEY and event.value == 1:
                        self.capture_from_other_controller()
                    return
        mapping = mapping or self.button_mapping
        for_mouse_rule = self.pending_button_capture == MOUSE_RULE_COMBO
        if getattr(event, "from_axis", False) and not for_mouse_rule:
            return              # só o modo mouse lê o gatilho por eixo: nos atalhos globais ele não funcionaria
        if for_mouse_rule and event.type == ecodes.EV_ABS and event.code in HAT_BUTTONS:
            if event.value:
                self.hide_pointer_from_controller()
                GLib.idle_add(self.set_header_controls_visible, False)
            GLib.idle_add(self._hat_combo_event, event.code, event.value)
            return
        if event.type == ecodes.EV_KEY and self.pending_button_capture in COMBO_CAPTURES and event.value in (0, 1):
            # 0.12.0: a linha do atalho global capta uma COMBINAÇÃO: segure os botões e solte
            if event.value == 1:
                self.hide_pointer_from_controller()
                GLib.idle_add(self.set_header_controls_visible, False)
            GLib.idle_add(self._pad_capture_event, event.code, event.value)
            return
        if event.type == ecodes.EV_KEY and event.value == 1:
            self.hide_pointer_from_controller()
            GLib.idle_add(self.set_header_controls_visible, False)
            if self.pending_button_capture is not None:
                function_key = self.pending_button_capture
                GLib.idle_add(self._finish_button_capture, function_key, event.code)
                return
            step = self.pad_shortcut.press(event.code, mapping, self.launcher_pad_combo)
            if step == PadShortcut.FIRE:
                self.deferred_start += 1
                GLib.idle_add(self._toggle_from_pad)
                return
            if step == PadShortcut.HOLD:
                return
            if step == PadShortcut.DEFER:
                if event.code == mapping["start"]:
                    self.deferred_start += 1
                    GLib.timeout_add(PadShortcut.DEFER_MS, self._activate_deferred_start, self.deferred_start)
                return
            own_button = self._dialog_button(event.code, mapping)
            table_action = {mapping["close"]: "remove", mapping["edit"]: "edit"}.get(event.code)
            if own_button is not None:
                GLib.idle_add(lambda: self._press_dialog_button(own_button) and False)
            elif table_action is not None and self.focused_table() is not None:
                GLib.idle_add(self._table_button, table_action, event.code in (mapping["confirm"], mapping["start"],
                                                                                  mapping["edit"]))
            elif event.code in (mapping["confirm"], mapping["start"], mapping["edit"]):
                GLib.idle_add(self.dispatch_navigation, "activate")
            elif event.code in (mapping["back"], mapping["close"]):
                GLib.idle_add(self.dispatch_navigation, "back")
            else:
                dpad = {
                    mapping["dpad_up"]: "up",
                    mapping["dpad_down"]: "down",
                    mapping["dpad_left"]: "left",
                    mapping["dpad_right"]: "right",
                }
                if event.code in dpad:
                    GLib.idle_add(self.dispatch_navigation, "move", dpad[event.code])
        elif event.type == ecodes.EV_KEY and event.value == 0:
            self.pad_shortcut.release(event.code)
        elif event.type == ecodes.EV_ABS:
            if event.code in HAT_AXES:
                names = {ecodes.ABS_HAT0X: ("left", "right"), ecodes.ABS_HAT0Y: ("up", "down")}.get(event.code)
                if names is None or not event.value:
                    return
                self.hide_pointer_from_controller()
                GLib.idle_add(self.set_header_controls_visible, False)
                name = names[event.value > 0]
                if self.pending_button_capture is not None:      # 0.12.0: o eixo também é capturável
                    GLib.idle_add(self._hat_capture_event, self.pending_button_capture, name)
                else:
                    GLib.idle_add(self.dispatch_navigation, "move", name)
            elif event.code == ecodes.ABS_RY:
                GLib.idle_add(self.set_right_scroll_axis, event.normalized)
                if abs(event.normalized) > 0.075:
                    self.hide_pointer_from_controller()
                    GLib.idle_add(self.set_header_controls_visible, False)
            elif (event.code != ecodes.ABS_RX and event.transition in (-1, 1) and leading_axis(
                    event.code, {**(self.nav_reader.axis_values() if self.nav_reader else {}), event.code: event.normalized})):
                # Movimento deliberado do analógico também é "usar o controle".
                self.hide_pointer_from_controller()
                names = ("left", "right") if event.code == ecodes.ABS_X else ("up", "down")
                GLib.idle_add(self.dispatch_navigation, "move", names[event.transition > 0])

    def _release_navigation_device(self):
        """Release the editor's evdev reader before the picker opens its reader."""
        self.nav_stop.set()
        if self.nav_reader is not None:
            self.nav_reader.stop()
            self.nav_reader = None
