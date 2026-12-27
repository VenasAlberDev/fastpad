"""Aba "Janelas" do Launcher: as janelas abertas, o que fazer com cada uma e o ajuste livre do tamanho.

A lista é a aba; as ações são uma tela da própria janela do Launcher (`mode`), como a confirmação. No ajuste, ela encolhe para uma
faixa: continua com o foco e o controle, que assim nunca chegam ao programa ajustado."""
from __future__ import annotations

import logging
import time

from evdev import ecodes

from i18n import _
from input.mouse import stick_vector
from input.sounds import navigation_event
from input.spatial import Rect, neighbor
from launcher import window_rules
from system import x11_windows
from system.sounds import PLAYER
from system.window_control import WindowControl
from ui import hints
from ui.common import timers
from ui.components.button import Button
from ui.gtk import Gdk, GLib, Gtk, Pango

LOG = logging.getLogger("fastpad")

REFRESH_MS = 500
CLOSE_SECONDS = 3.0             # depois disso, a janela que não fechou deve estar perguntando algo
CHECK_PLACE_MS = 250
SETTLE_MS, SETTLE_TRIES = 50, 10          # espera a janela deixar de ser maximizada ou de tela cheia
REGAIN_FOCUS_MS, REGAIN_FOCUS_TRIES = 200, 5
RESIZE_SECONDS = 0.015          # o programa redesenha a cada tamanho; só o lugar pode mudar a cada quadro
FOLLOW_SECONDS, FOLLOW_SLACK = 0.06, 8       # quando conferir se a janela acompanha o ajuste, e a diferença tolerada
LONGEST_STEP = 0.05             # quadro atrasado não vira um salto
FIT_MS, FIT_TRIES = 80, 10
MOVE_SPEED, GROW_SPEED = 1350, 1100     # pixels por segundo, com o analógico no fim do curso
CURVE = 1.4                     # menor que a do ponteiro: no meio do curso, a janela já anda bem
NUDGE = 40
ICON_SIZE = 32
STRIP_SIZE = (780, 112)
WAYS = {"up": (0, -1), "down": (0, 1), "left": (-1, 0), "right": (1, 0)}
ACTIONS_COLUMN, PLACE_SIZE = (270, 50), (96, 66)


def action_label(action):
    return {
        "maximize": _("Maximize window"), "restore": _("Restore size"), "fullscreen": _("Full screen"),
        "leave-fullscreen": _("Leave full screen"), "minimize": _("Minimize window"), "adjust": _("Move and resize"),
        "top-left": _("Top left corner"), "top": _("Top half"), "top-right": _("Top right corner"),
        "left": _("Left half"), "center": _("Center"), "right": _("Right half"),
        "bottom-left": _("Bottom left corner"), "bottom": _("Bottom half"), "bottom-right": _("Bottom right corner"),
    }[action]


def _label(style, text="", xalign=0.0):
    label = Gtk.Label(label=text, xalign=xalign)
    label.get_style_context().add_class(style)
    label.set_ellipsize(Pango.EllipsizeMode.END)
    return label


class WindowRow(Button):
    """Uma janela da lista: ícone, título e, embaixo, o programa e o estado."""

    def __init__(self, on_click):
        super().__init__(on_click=on_click, style="window-row", focusable=False)
        self.set_relief(Gtk.ReliefStyle.NONE)
        self.image = Gtk.Image()
        self.image.set_size_request(ICON_SIZE, ICON_SIZE)
        self.title, self.detail = _label("window-title"), _label("window-detail")
        texts = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        texts.pack_start(self.title, False, False, 0)
        texts.pack_start(self.detail, False, False, 0)
        content = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=14)
        content.pack_start(self.image, False, False, 0)
        content.pack_start(texts, True, True, 0)
        self.add(content)

    def show_window(self, window, current_desktop, status=""):
        facts = [window.program]
        if window.desktop not in (None, current_desktop):
            facts.append(_("Workspace {number}").format(number=window.desktop + 1))
        if window.minimized:
            facts.append(_("Minimized"))
        elif window.fullscreen:
            facts.append(_("In full screen"))
        elif window.maximized:
            facts.append(_("Maximized"))
        self.title.set_text(window.title)
        self.detail.set_text(status or " · ".join(facts))
        context = self.get_style_context()
        (context.add_class if status else context.remove_class)("warned")


class WindowsMixin:
    window_control = None
    open_windows = ()                   # as da lista, na ordem da tela
    window_rows = {}                    # xid -> WindowRow
    window_statuses = {}                # xid -> aviso no lugar dos detalhes
    windows_closing = {}                # xid -> quando foi pedido o fechamento
    window_icons = {}
    windows_box = windows_scroller = windows_empty = None
    windows_source = adjust_source = fit_source = None      # adjust_source: `add_tick_callback` da janela
    adjust_ticked = adjust_resized = 0.0
    target_xid = None
    action_buttons = {}
    selected_action = None
    adjust_frame = adjust_original = adjust_sent = None
    adjust_normal = settle_source = None    # o lugar da maximizada ou de tela cheia depois de restaurada
    adjust_smallest = (0, 0)
    adjust_gaps, adjust_moving = (), False
    adjust_followed, adjust_check, adjust_stops = True, None, ()
    launcher_place = None

    # --- lista --------------------------------------------------------------------------------------
    def setup_windows(self):
        self.window_statuses, self.windows_closing, self.window_icons = {}, {}, {}

    def build_windows(self):
        self.window_rows = {}
        page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.windows_empty = _label("empty-list", _("No open windows"), 0.5)
        self.windows_empty.set_no_show_all(True)
        page.pack_start(self.windows_empty, False, False, 60)
        self.windows_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.windows_scroller = Gtk.ScrolledWindow()
        self.windows_scroller.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.windows_scroller.add(self.windows_box)
        page.pack_start(self.windows_scroller, True, True, 0)
        return page

    def show_windows(self):
        """A aba apareceu: lê as janelas agora e a cada `REFRESH_MS`, até sair dela."""
        self._show_windows(self._ask_windows("windows") or [])
        if self.windows_source is None:
            self.windows_source = GLib.timeout_add(REFRESH_MS, self._refresh_windows)

    def leave_windows(self):
        self.windows_source = timers.cancel(self.windows_source)

    def forget_windows_view(self):
        """A tela vai se refazer; a janela escolhida e os avisos ficam."""
        self.windows_box = self.windows_scroller = self.windows_empty = None
        self.window_rows, self.action_buttons = {}, {}

    def stop_windows_view(self):
        self.windows_source = timers.cancel(self.windows_source)
        self._stop_ticking()
        self.fit_source = timers.cancel(self.fit_source)
        control, self.window_control = self.window_control, None
        if control is not None:
            control.close()

    def _ask_windows(self, name, *arguments):
        """Chama `WindowControl.<name>`; None se o servidor não responde (a conexão é refeita na próxima)."""
        try:
            if self.window_control is None:
                self.window_control = WindowControl()
            return getattr(self.window_control, name)(*arguments)
        except RuntimeError as exc:
            LOG.warning("Could not reach the windows (%s): %s", name, exc)
            control, self.window_control = self.window_control, None
            if control is not None:
                control.close()
            return None

    def _start_window_screen(self, mode):
        self.mode = mode
        self.clear_view()

    def _refresh_windows(self):
        if self.closed or self.mode not in window_rules.MODES:
            self.windows_source = None
            return GLib.SOURCE_REMOVE
        if self.mode == "window-adjust" and self._ask_windows("exists", self.target_xid) is not False:
            return GLib.SOURCE_CONTINUE             # ler a lista inteira atrasaria um quadro do movimento
        found = self._ask_windows("windows")
        if found is None or self.view_transitioning:
            return GLib.SOURCE_CONTINUE
        self._forget_closed({window.xid for window in found})       # em qualquer tela: o prazo é só das que continuam abertas
        now = time.monotonic()
        for xid, asked in list(self.windows_closing.items()):
            if now - asked > CLOSE_SECONDS:
                del self.windows_closing[xid]
                PLAYER.play("error")
                self.window_statuses[xid] = _("Did not close: it may be asking something. Press {confirm} to go to it.")
        if self.mode == "windows":
            self._show_windows(found)
        elif self.target_xid not in {window.xid for window in found}:
            LOG.info("The chosen window has closed; back to the list")
            if self.mode == "window-adjust":
                self._leave_adjust()
            self.render_picker()
        return GLib.SOURCE_CONTINUE

    def _show_windows(self, found):
        """Atualiza a lista. Quem está selecionada continua; se fechou, a que ocupou o lugar dela."""
        old = list(self.open_windows)
        place = next((index for index, window in enumerate(old) if window.xid == self.target_xid), 0)
        self.open_windows = window_rules.keep_order(old, found)
        xids = [window.xid for window in self.open_windows]
        before = self.target_xid, set(self.window_rows)
        if self.target_xid not in xids:
            self.target_xid = xids[min(place, len(xids) - 1)] if xids else None
        for xid in [xid for xid in self.window_rows if xid not in xids]:
            self.windows_box.remove(self.window_rows.pop(xid))
        self._forget_closed(xids)
        states = {window.xid: self._window_state(window) for window in old}
        for window in self.open_windows:
            if states.get(window.xid, self._window_state(window)) != self._window_state(window):
                self._drop_status(window.xid)
        confirm = hints.confirm_name(self.input_tracker.mode, self.button_mapping, ecodes, self.keyboard_mapping)
        desktop = self._ask_windows("current_desktop")
        for index, window in enumerate(self.open_windows):
            row = self.window_rows.get(window.xid)
            if row is None:
                row = self.window_rows[window.xid] = WindowRow(lambda _row, xid=window.xid: self.go_to_window(xid))
                self._set_icon(row.image, window)
                self.windows_box.pack_start(row, False, False, 0)
                row.show_all()
            self.windows_box.reorder_child(row, index)
            row.show_window(window, desktop, self.window_statuses.get(window.xid, "").format(confirm=confirm))
        self.windows_empty.set_visible(not xids)
        self.windows_scroller.set_visible(bool(xids))
        if before != (self.target_xid, set(xids)):      # senão, desfaria a rolagem feita com o mouse
            self._mark_window()

    def _forget_closed(self, xids):
        """`xids`: as que existem."""
        if any(xid not in xids for xid in self.windows_closing):
            PLAYER.play("app_close")                # só a que se pediu para fechar
        for kept in (self.window_statuses, self.windows_closing, self.window_icons):
            for xid in [xid for xid in kept if xid not in xids]:
                del kept[xid]                       # o servidor reaproveita o identificador

    @staticmethod
    def _window_state(window):
        return window.desktop, window.minimized, window.maximized, window.fullscreen

    def _drop_status(self, xid):
        """O aviso esconde o programa e o estado: sai quando a janela muda ou a seleção a deixa."""
        if xid not in self.windows_closing and self.window_statuses.pop(xid, None) is not None and xid in self.window_rows:
            self.window_rows[xid].show_window(next(window for window in self.open_windows if window.xid == xid),
                                              self._ask_windows("current_desktop"))

    def _set_icon(self, image, window):
        if window.xid not in self.window_icons:
            self.window_icons[window.xid] = self._window_icon(window)
        icon = self.window_icons[window.xid]
        if icon is not None:
            image.set_from_pixbuf(icon)
            return
        found, _names = self.icon_finder.find(window.program, window.instance)
        if found is not None:
            image.set_from_gicon(found, Gtk.IconSize.DND)
        else:
            image.set_from_icon_name("application-x-executable", Gtk.IconSize.DND)
        image.set_pixel_size(ICON_SIZE)

    def _window_icon(self, window):
        from gi.repository import GdkPixbuf
        found = self._ask_windows("icon", window.xid, ICON_SIZE)
        if found is None:
            return None
        width, height, pixels = found
        picture = GdkPixbuf.Pixbuf.new_from_bytes(GLib.Bytes.new(pixels), GdkPixbuf.Colorspace.RGB, True, 8,
                                                  width, height, width * 4)
        scale = ICON_SIZE / max(width, height)
        return picture.scale_simple(max(1, round(width * scale)), max(1, round(height * scale)),
                                    GdkPixbuf.InterpType.BILINEAR)

    def _mark_window(self):
        for xid, row in self.window_rows.items():
            context = row.get_style_context()
            (context.add_class if xid == self.target_xid else context.remove_class)("selected")
        self._scroll_to_window()                    # no mesmo quadro do destaque
        GLib.idle_add(self._scroll_to_window)       # a linha recém-criada ainda não tem lugar

    def _scroll_to_window(self):
        row = self.window_rows.get(self.target_xid)
        if not self.closed and row is not None and self.windows_scroller is not None and row.get_allocated_height() > 1:
            place = row.get_allocation()
            top = place.y - self.windows_box.get_allocation().y
            self.windows_scroller.get_vadjustment().clamp_page(top, top + place.height)
        return GLib.SOURCE_REMOVE

    @property
    def target_window(self):
        return next((window for window in self.open_windows if window.xid == self.target_xid), None)

    def move_in_windows(self, direction):
        """Uma direção em qualquer das telas de janelas. Na lista, diz se andou."""
        if self.mode == "window-adjust":
            self.nudge_window(direction)
        elif self.mode == "window-actions":
            self._move_action(direction)
        elif self.open_windows and direction in ("up", "down"):
            xids = [window.xid for window in self.open_windows]
            index = xids.index(self.target_xid) + (1 if direction == "down" else -1)
            place = max(0, min(len(xids) - 1, index))
            if xids[place] != self.target_xid:
                self._drop_status(self.target_xid)
                PLAYER.play(navigation_event(direction))
            self.target_xid = xids[place]
            LOG.debug("List of windows: %s -> %d of %d%s", direction, place + 1, len(xids),
                      "" if place == index else " (already at the end)")
            self._mark_window()
            return place == index
        return False

    def confirm_in_windows(self):
        if self.mode == "window-adjust":
            self.finish_adjust()
        elif self.mode == "window-actions":
            self.action_buttons[self.selected_action].confirm()
        elif self.target_xid in self.window_rows:
            self.window_rows[self.target_xid].confirm()

    def back_in_windows(self):
        PLAYER.play("back")
        if self.mode == "window-adjust":
            self.finish_adjust(undo=True)
        else:
            self.render_picker()

    def go_to_window(self, xid):
        """Fecha o Launcher e vai para a janela. O modo mouse continua como está: não se sabe se é um jogo."""
        window = next((window for window in self.open_windows if window.xid == xid), None)
        if self.closed or window is None:
            return
        LOG.info("Going to window %s of %s", hex(xid), window.program)
        self.close(to="app")                        # o som é o de apertar, da linha
        Gdk.Display.get_default().sync()            # o fim do Launcher chega ao servidor antes do pedido
        self._ask_windows("activate", window)
        self.stop_windows_view()
        x11_windows.activate_window_id_later(xid)

    def close_selected_window(self):
        if self.mode != "windows" or self.target_window is None or self.target_xid in self.windows_closing:
            return
        LOG.info("Asking window %s of %s to close", hex(self.target_xid), self.target_window.program)
        self.windows_closing[self.target_xid] = time.monotonic()
        self.window_statuses[self.target_xid] = _("Closing…")
        self._ask_windows("close_window", self.target_xid)
        self._show_windows(self.open_windows)

    # --- ações --------------------------------------------------------------------------------------
    def open_window_actions(self):
        if self.mode != "windows" or self.target_window is None:
            return
        chosen = self.target_xid
        self._show_windows(self._ask_windows("windows") or [])      # o estado de agora, não o da última leitura
        window = self.target_window
        if window is None or window.xid != chosen:                  # fechou: a seleção passou para a vizinha
            return
        actions, places = window_rules.actions_for(window, self._ask_windows("current_desktop"))
        if not actions and not places:
            PLAYER.play("error")
            self.window_statuses[window.xid] = (
                _("Minimized in another workspace. Confirm to go to it.") if window.minimized
                else _("This window does not accept changes."))
            self._show_windows(self.open_windows)
            return
        PLAYER.play("select")
        self._transition_view(lambda: self._build_window_actions(window, actions, places))

    def _build_window_actions(self, window, actions, places):
        self._start_window_screen("window-actions")
        self.root.pack_start(_label("heading", window.title, 0.5), False, False, 6)
        self.root.pack_start(_label("body", _("What to do with this window?"), 0.5), False, False, 0)
        columns = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=44)
        columns.set_halign(Gtk.Align.CENTER)
        columns.set_valign(Gtk.Align.CENTER)
        column = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        column.set_valign(Gtk.Align.CENTER)
        for action in actions:
            column.pack_start(self._action_button(action, ACTIONS_COLUMN, Gtk.Label(label=action_label(action))),
                              False, False, 0)
        columns.pack_start(column, False, False, 0)
        if places:
            grid = Gtk.Grid(row_spacing=10, column_spacing=10)
            for index, place in enumerate(places):
                picture = Gtk.DrawingArea()
                picture.connect("draw", self._draw_place, window_rules.PLACES[place])
                button = self._action_button(place, PLACE_SIZE, picture)
                button.set_tooltip_text(action_label(place))
                button.get_accessible().set_name(action_label(place))
                grid.attach(button, index % 3, index // 3, 1, 1)
            side = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
            side.pack_start(grid, False, False, 0)
            self.place_name = _label("body", "", 0.5)
            side.pack_start(self.place_name, False, False, 0)
            columns.pack_start(side, False, False, 0)
        self.root.pack_start(columns, True, True, 0)
        self.add_hint("window-actions")
        self.selected_action = (*actions, *places)[0]
        self._mark_action()

    def _action_button(self, action, size, content):
        button = Button(on_click=lambda _button: self.do_window_action(action), style="window-action", size=size,
                        focusable=False)
        button.set_relief(Gtk.ReliefStyle.NONE)
        button.add(content)
        self.action_buttons[action] = button
        return button

    @staticmethod
    def _draw_place(area, cr, part):
        context = area.get_style_context()
        color = context.get_color(context.get_state())
        width, height = area.get_allocated_width() - 8, area.get_allocated_height() - 8
        cr.translate(4, 4)
        cr.set_source_rgba(color.red, color.green, color.blue, 0.55)
        cr.set_line_width(1.5)
        cr.rectangle(0, 0, width, height)
        cr.stroke()
        cr.set_source_rgba(color.red, color.green, color.blue, 0.95)
        cr.rectangle(part[0] * width + 3, part[1] * height + 3, part[2] * width - 6, part[3] * height - 6)
        cr.fill()
        return False

    def _move_action(self, direction):
        rects = {}
        for action, button in self.action_buttons.items():
            x, y = button.translate_coordinates(self.root, 0, 0)
            rects[action] = Rect(x, y, button.get_allocated_width(), button.get_allocated_height())
        before = self.selected_action
        self.selected_action = neighbor(rects, before, direction) or before
        if self.selected_action != before:
            PLAYER.play(navigation_event(direction))
        self._mark_action()

    def _mark_action(self):
        for action, button in self.action_buttons.items():
            context = button.get_style_context()
            (context.add_class if action == self.selected_action else context.remove_class)("selected")
        if any(action in window_rules.PLACES for action in self.action_buttons):
            self.place_name.set_text(
                action_label(self.selected_action) if self.selected_action in window_rules.PLACES else " ")

    def do_window_action(self, action):
        window = self.target_window
        if self.closed or self.mode != "window-actions" or window is None or self.view_transitioning:
            return
        LOG.info("Window %s of %s: %s", hex(window.xid), window.program, action)
        if window.minimized:                        # volta à vista e o foco, que ela ganhou, volta para cá
            self._ask_windows("activate", window)
            self._regain_focus()
        if action == "adjust":
            self.start_adjust(window)
            return
        if action in window_rules.PLACES:
            frame = self._ask_windows("frame", window.xid)
            if frame is not None:
                self._place_window(window, window_rules.placed(action, window_rules.area_of(frame, self._areas())))
        elif action == "minimize":
            self._ask_windows("minimize", window.xid)
        elif action in ("maximize", "restore"):
            self._ask_windows("set_maximized", window.xid, action == "maximize")
        else:
            self._ask_windows("set_fullscreen", window.xid, action == "fullscreen")
        if action != "minimize":
            self._ask_windows("bring_up", window.xid)
        self.render_picker()

    def _regain_focus(self):
        """Confere por um tempo: um programa lento só ganha o foco depois."""
        left = [REGAIN_FOCUS_TRIES]

        def check():
            left[0] -= 1
            if self.closed:
                return GLib.SOURCE_REMOVE
            if not self.window.is_active():
                self.start_focus_acquisition()
                return GLib.SOURCE_REMOVE
            return GLib.SOURCE_CONTINUE if left[0] else GLib.SOURCE_REMOVE
        GLib.timeout_add(REGAIN_FOCUS_MS, check)

    @staticmethod
    def _areas():
        """A área útil de cada monitor, em pixels do servidor X."""
        display = Gdk.Display.get_default()
        monitors = [display.get_monitor(index) for index in range(display.get_n_monitors())]
        return [tuple(side * monitor.get_scale_factor() for side in (area.x, area.y, area.width, area.height))
                for monitor in monitors for area in (monitor.get_workarea(),)]

    def _place_window(self, window, frame):
        """Põe a janela em `frame` e confere uma vez: ao sair de maximizada, a borda dela ainda pode mudar."""
        if window.fullscreen:
            self._ask_windows("set_fullscreen", window.xid, False)
        self._ask_windows("set_maximized", window.xid, False)       # também desfaz o encaixe na metade da tela
        self._ask_windows("place", window.xid, frame)

        def check():
            if not self.closed and self.mode in window_rules.MODES and self.adjust_source is None:
                found = self._ask_windows("frame", window.xid)
                if found is not None and found != tuple(frame):
                    LOG.info("Window %s is at %s instead of %s; asking again", hex(window.xid), found, frame)
                    self._ask_windows("place", window.xid, frame)
            return GLib.SOURCE_REMOVE
        GLib.timeout_add(CHECK_PLACE_MS, check)

    # --- ajuste livre -------------------------------------------------------------------------------
    def start_adjust(self, window):
        frame = self._ask_windows("frame", window.xid)
        if frame is None:
            return
        self.adjust_original = window, frame
        self.adjust_frame = tuple(map(float, frame))
        self.adjust_sent, self.adjust_normal = frame, None
        self.adjust_smallest = self._ask_windows("smallest", window.xid) or (0, 0)
        self._transition_view(self._build_adjust)

    def _build_adjust(self):
        self._start_window_screen("window-adjust")
        window, frame = self.adjust_original
        self.root.pack_start(_label("window-title", window.title, 0.5), False, False, 0)
        self.add_hint("window-adjust")
        self.launcher_place = tuple(self.window.get_size()), tuple(self.window.get_position())
        self._fit_strip(Gdk.Display.get_default().get_monitor_at_window(self.window.get_window()).get_workarea())
        if window.fullscreen:
            self._ask_windows("set_fullscreen", window.xid, False)
        self._ask_windows("set_maximized", window.xid, False)       # também desfaz o encaixe na metade da tela
        if window.maximized or window.fullscreen:
            self._settle_adjust()
        else:
            self._ask_windows("place", window.xid, frame)
        self._ask_windows("bring_up", window.xid)
        self.adjust_ticked, self.adjust_gaps = time.monotonic(), []
        self.adjust_followed, self.adjust_check, self.adjust_stops = True, None, ()
        self.adjust_source = self.window.add_tick_callback(self._adjust_tick)

    def _fit_strip(self, area):
        self._fit_launcher(STRIP_SIZE, (area.x + (area.width - STRIP_SIZE[0]) // 2, area.y + area.height - STRIP_SIZE[1] - 16))

    def follow_screen_in_adjust(self, area):
        """As telas mudaram no meio do ajuste: a faixa vai para a principal, e o Launcher volta depois ao meio dela."""
        width, height = self.window_size
        self.launcher_place = self.window_size, (area.x + (area.width - width) // 2, area.y + (area.height - height) // 2)
        self._fit_strip(area)

    def _settle_adjust(self):
        """Espera a janela ser restaurada, guarda o lugar que ela tinha e só então a põe onde estava à vista.

        Pedido junto, esse lugar viraria o tamanho normal dela, e as bordas ainda seriam as de maximizada."""
        original, left, last = self.adjust_original, [SETTLE_TRIES], [None]
        window, shown = original

        def check():
            if not self.closed and self.adjust_original is original and self.adjust_source is not None:
                if self._ask_windows("frame", window.xid) != self.adjust_sent and not self.adjust_moving:
                    self._ask_windows("place", window.xid, self.adjust_sent)
            return GLib.SOURCE_REMOVE

        def settle():
            frame, left[0] = self._ask_windows("frame", window.xid), left[0] - 1
            if left[0] and (frame in (None, shown) or frame != last[0]):
                last[0] = frame
                return GLib.SOURCE_CONTINUE
            self.settle_source, self.adjust_normal = None, frame
            self.adjust_sent = tuple(map(round, self.adjust_frame))
            self._ask_windows("place", window.xid, self.adjust_sent)
            GLib.timeout_add(CHECK_PLACE_MS, check)
            return GLib.SOURCE_REMOVE
        self.settle_source = GLib.timeout_add(SETTLE_MS, settle)

    def _stop_ticking(self):
        self.settle_source = timers.cancel(self.settle_source)
        if self.adjust_source is not None:
            self.window.remove_tick_callback(self.adjust_source)
            self.adjust_source = None

    def _adjust_tick(self, _window, clock):
        """A cada quadro da tela: em passos mais espaçados, a janela anda aos saltos e parece tremer.

        O GTK só segue o ritmo da tela enquanto a janela dele redesenha; parada, ele supõe 60 quadros por segundo, e numa
        tela de 144 Hz os passos caem ora a cada dois quadros, ora a cada três. Daí o pixel redesenhado."""
        if self.closed or self.mode != "window-adjust":
            self.adjust_source = None
            return GLib.SOURCE_REMOVE
        now = clock.get_frame_time() / 1e6
        gap, self.adjust_ticked = max(0.0, now - self.adjust_ticked), now
        seconds, moving = min(gap, LONGEST_STEP), False
        if self.window_has_focus and self.reader is not None:
            axes = self.reader.axis_values()
            move = stick_vector(axes.get(ecodes.ABS_X, 0.0), axes.get(ecodes.ABS_Y, 0.0), curve=CURVE)
            grow = stick_vector(axes.get(ecodes.ABS_RX, 0.0), axes.get(ecodes.ABS_RY, 0.0), curve=CURVE)
            if any((*move, *grow)):
                moving = True
                self.note_gamepad_activity()
                self._adjust_by([part * MOVE_SPEED * seconds for part in move], [part * GROW_SPEED * seconds for part in grow])
        if self.settle_source is None:
            self._send_adjust()
            self._check_following(now, moving)
        if moving:
            self.window.queue_draw_area(0, 0, 1, 1)
            if self.adjust_moving:
                self.adjust_gaps.append(gap)
        self.adjust_moving = moving
        return GLib.SOURCE_CONTINUE

    def _check_following(self, now, moving):
        """Anota no log onde a janela deixa de acompanhar o pedido: um ponto que se repete é do gerenciador de janelas."""
        if not moving:
            self.adjust_check = None
        elif self.adjust_check is None:
            self.adjust_check = now, self.adjust_sent
        elif now - self.adjust_check[0] >= FOLLOW_SECONDS:
            asked, real = self.adjust_check[1], self._ask_windows("frame", self.target_xid)
            self.adjust_check = now, self.adjust_sent
            if real is None:
                return
            # Ela pode estar em qualquer lugar entre o pedido de antes e o de agora.
            followed = all(min(old, new) - FOLLOW_SLACK <= side <= max(old, new) + FOLLOW_SLACK
                           for old, new, side in zip(asked, self.adjust_sent, real))
            if followed != self.adjust_followed:
                LOG.info("Adjusted window %s: asked %s, is at %s", "follows again" if followed else "does not follow",
                         self.adjust_sent, real)
            self.adjust_followed = followed

    def _log_stops(self, before, move):
        stops = tuple(axis for axis, old, new, step in zip("xy", before, self.adjust_frame, move) if step and old == new)
        if stops and stops != self.adjust_stops:
            LOG.info("Adjusted window stopped at the screen edge (%s): %s", "".join(stops), tuple(map(round, self.adjust_frame)))
        self.adjust_stops = stops

    def _log_pace(self):
        """O ritmo do ajuste: separa a demora daqui da que vem do gerenciador de janelas ou do programa ajustado."""
        if not self.adjust_gaps:
            return
        monitor = Gdk.Display.get_default().get_monitor_at_window(self.window.get_window())
        LOG.info("Adjustment pace: %d steps, %.0f per second, longest gap %.0f ms; screen at %.0f Hz",
                 len(self.adjust_gaps), len(self.adjust_gaps) / max(sum(self.adjust_gaps), 1e-6),
                 max(self.adjust_gaps) * 1000, monitor.get_refresh_rate() / 1000)

    def _adjust_by(self, move, grow):
        before = self.adjust_frame
        self.adjust_frame = window_rules.adjusted(self.adjust_frame, move, grow, self._areas(), self.adjust_smallest)
        self._log_stops(before, move)

    def _send_adjust(self, last=False):
        """Pede à janela o lugar atual do ajuste. O tamanho espera a vez dele, menos no último pedido (`last`)."""
        wanted, now = tuple(map(round, self.adjust_frame)), time.monotonic()
        if wanted[2:] != self.adjust_sent[2:]:
            if not last and now - self.adjust_resized < RESIZE_SECONDS:
                return
            self.adjust_resized = now
        if wanted != self.adjust_sent:
            self.adjust_sent = wanted
            self._ask_windows("place", self.target_xid, wanted)

    def nudge_window(self, direction, resize=False):
        step = [part * NUDGE for part in WAYS[direction]]
        self._adjust_by(*(((0, 0), step) if resize else (step, (0, 0))))

    def finish_adjust(self, undo=False):
        window, frame = self.adjust_original
        if not undo:
            PLAYER.play("select")               # desfazer soa como voltar (`back_in_windows`)
            self._send_adjust(last=True)
        LOG.info("Adjustment of window %s %s: %s", hex(window.xid), "undone" if undo else "kept", self.adjust_sent)
        self._leave_adjust()
        if undo:
            normal = self.adjust_normal if window.maximized or window.fullscreen else frame
            if normal is not None:                  # None: desfeito antes de ela sair do lugar normal
                self._ask_windows("place", window.xid, normal)
            if window.maximized:
                self._ask_windows("set_maximized", window.xid, True)
            if window.fullscreen:
                self._ask_windows("set_fullscreen", window.xid, True)
        self.render_picker()

    def _leave_adjust(self):
        self._stop_ticking()
        self._log_pace()
        self._fit_launcher(*self.launcher_place)

    def _fit_launcher(self, size, place=None):
        """Põe o Launcher neste tamanho e lugar, insistindo: o pedido feito enquanto o conteúdo troca esbarra no tamanho
        mínimo do conteúdo anterior. Sem `place`, quem cuida do lugar é o `ScreenFollower`."""
        self.fit_source = timers.cancel(self.fit_source)
        left = [FIT_TRIES]

        def fit():
            if self.closed or not left[0] or (left[0] < FIT_TRIES - 1 and tuple(self.window.get_size()) == size):
                self.fit_source = None
                return GLib.SOURCE_REMOVE
            left[0] -= 1
            self.window.resize(*size)
            if place is not None:
                self.window.move(*place)
            return GLib.SOURCE_CONTINUE
        fit()
        self.fit_source = GLib.timeout_add(FIT_MS, fit)

    def windows_hint_text(self, kind):
        return hints.windows_hint(kind, self.input_tracker.mode, self.button_mapping, ecodes, self.keyboard_mapping)
