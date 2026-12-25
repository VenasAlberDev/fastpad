"""Chave deslizante liga/desliga (cápsula com botão circular animado e marca de confirmação)."""
from __future__ import annotations

import math

import cairo

from system.sounds import PLAYER

from ..gtk import GLib, GObject, Gtk
from .component import Component

PILL_WIDTH = 50
PILL_HEIGHT = 26
ANIMATION_STEP_MS = 16
ANIMATION_SPEED = 0.24
UNAVAILABLE_OPACITY = 0.5

# Cores da cápsula interna (desligada -> ligada), independentes do tema claro/escuro do sistema.
_TRACK_OFF = (0x26 / 255.0, 0x32 / 255.0, 0x41 / 255.0)
_TRACK_ON = (0x0D / 255.0, 0x74 / 255.0, 0xE7 / 255.0)
_TRACK_DISABLED_OFF = (0x1E / 255.0, 0x28 / 255.0, 0x35 / 255.0)
_TRACK_DISABLED_ON = (0x27 / 255.0, 0x4C / 255.0, 0x7D / 255.0)

_BORDER_OFF = (0x64 / 255.0, 0x74 / 255.0, 0x8B / 255.0)
_BORDER_ON = (0x3B / 255.0, 0x9E / 255.0, 0xFF / 255.0)
_BORDER_DISABLED = (0x46 / 255.0, 0x54 / 255.0, 0x67 / 255.0)

_KNOB_OFF = (0xDC / 255.0, 0xE4 / 255.0, 0xEE / 255.0)
_KNOB_ON = (1.0, 1.0, 1.0)
_KNOB_DISABLED = (0x8A / 255.0, 0x9B / 255.0, 0xB0 / 255.0)


def _lerp(a: float, b: float, t: float) -> float:
    return a + (b - a) * t


def _lerp_rgb(
    c0: tuple[float, float, float], c1: tuple[float, float, float], t: float
) -> tuple[float, float, float]:
    return (_lerp(c0[0], c1[0], t), _lerp(c0[1], c1[1], t), _lerp(c0[2], c1[2], t))


class Switch(Component, Gtk.Button):
    """Chave deslizante com rótulo opcional; `on_toggle` recebe o próprio `Switch` já atualizado.

    `set_busy(True)` enquanto a troca não termina: fica apagada e parada, e não aceita clique.
    `set_available(False)` quando a opção não se aplica: só desbota, sem mover o botão circular; o clique não troca
    nada e chama `on_refused`, para a tela dizer o motivo.
    Nos dois casos continua podendo ter o foco, para o controle não perder o lugar.
    """

    STYLE = "switch-option"
    __gsignals__ = {
        "toggled": (GObject.SignalFlags.RUN_FIRST, None, ()),
    }

    def __init__(
        self,
        label: str | None = None,
        active: bool = False,
        on_toggle=None,
        tooltip: str | None = None,
        *,
        label_first: bool = True,
        on_refused=None,
    ):
        super().__init__()
        self._active = bool(active)
        self._progress = 1.0 if self._active else 0.0
        self._anim_source: int | None = None
        self._busy = False
        self._available = True
        self._on_refused = on_refused
        self._label_first = bool(label_first)

        self._row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        self._row.set_valign(Gtk.Align.CENTER)
        self.label_widget: Gtk.Label | None = None

        self.pill = Gtk.DrawingArea()
        self.pill.set_size_request(PILL_WIDTH, PILL_HEIGHT)
        self.pill.set_valign(Gtk.Align.CENTER)
        self.pill.connect("draw", self._draw_pill)

        if label is not None and str(label) != "":
            self.label_widget = Gtk.Label(label=str(label), xalign=0)
            self.label_widget.set_valign(Gtk.Align.CENTER)
            self.label_widget.set_hexpand(True)

        if self._label_first:
            if self.label_widget is not None:
                self._row.pack_start(self.label_widget, True, True, 0)
            self._row.pack_end(self.pill, False, False, 0)
        else:
            self._row.pack_start(self.pill, False, False, 0)
            if self.label_widget is not None:
                self._row.pack_start(self.label_widget, True, True, 0)

        self.add(self._row)
        self._row.show_all()
        self.dress(tooltip=tooltip)
        self.set_hexpand(False)     # o rótulo se expande dentro da chave, e não a chave na tela

        self.connect("clicked", self._on_clicked)
        self.connect("unmap", self._stop_animation_snap)
        self.connect("destroy", self._stop_animation_snap)
        if on_toggle is not None:
            self.connect("toggled", on_toggle)

    @property
    def position(self) -> float:
        """Posição atual do botão circular entre `0.0` (esquerda/desligado) e `1.0` (direita/ligado)."""
        return self._progress

    def get_active(self) -> bool:
        return self._active

    def set_active(self, active: bool) -> None:
        want = bool(active)
        if want == self._active:
            return
        self._active = want
        target = 1.0 if want else 0.0
        if self._animations_enabled() and self.get_mapped():
            self._start_animation()
        else:
            self._cancel_animation()
            self._progress = target
            self.pill.queue_draw()
        self.emit("toggled")

    def get_busy(self) -> bool:
        return self._busy

    def set_busy(self, busy: bool) -> None:
        if bool(busy) == self._busy:
            return
        self._busy = bool(busy)
        context = self.get_style_context()
        (context.add_class if self._busy else context.remove_class)("busy")
        self.pill.queue_draw()

    def get_available(self) -> bool:
        return self._available

    def set_available(self, available: bool) -> None:
        self._available = bool(available)
        self.set_opacity(1.0 if self._available else UNAVAILABLE_OPACITY)

    def get_label(self) -> str:
        return self.label_widget.get_text() if self.label_widget is not None else ""

    def set_label(self, label: str) -> None:
        text = str(label or "")
        if self.label_widget is None:
            self.label_widget = Gtk.Label(label=text, xalign=0)
            self.label_widget.set_valign(Gtk.Align.CENTER)
            self.label_widget.set_hexpand(True)
            if self._label_first:
                self._row.pack_start(self.label_widget, True, True, 0)
                self._row.reorder_child(self.label_widget, 0)
            else:
                self._row.pack_start(self.label_widget, True, True, 0)
            self.label_widget.show()
        else:
            self.label_widget.set_text(text)

    def confirm(self) -> None:
        self._on_clicked()

    def _on_clicked(self, *_args) -> None:
        if self._busy:
            return
        if self._available:
            before, wanted = self._active, not self._active
            requested = PLAYER.requested
            self.set_active(wanted)
            if PLAYER.requested == requested:
                # Desfeita por `on_toggle`: não conseguiu. Ocupada, só espera a resposta para se mover (Bluetooth).
                failed = self._active == before and not self._busy
                PLAYER.play("error" if failed else "switch_on" if wanted else "switch_off")
        elif self._on_refused is not None:
            with PLAYER.otherwise("error"):
                self._on_refused(self)

    @staticmethod
    def _animations_enabled() -> bool:
        settings = Gtk.Settings.get_default()
        return bool(settings.get_property("gtk-enable-animations")) if settings is not None else False

    def _cancel_animation(self) -> None:
        if self._anim_source is not None:
            GLib.source_remove(self._anim_source)
            self._anim_source = None

    def _stop_animation_snap(self, *_args) -> None:
        self._cancel_animation()
        self._progress = 1.0 if self._active else 0.0

    def _start_animation(self) -> None:
        if self._anim_source is not None:
            return
        self._anim_source = GLib.timeout_add(ANIMATION_STEP_MS, self._step_animation)

    def _step_animation(self) -> bool:
        target = 1.0 if self._active else 0.0
        diff = target - self._progress
        if abs(diff) <= 0.04:
            self._progress = target
            self._anim_source = None
            self.pill.queue_draw()
            return GLib.SOURCE_REMOVE
        step = ANIMATION_SPEED if diff > 0 else -ANIMATION_SPEED
        if abs(step) > abs(diff):
            self._progress = target
        else:
            self._progress += step
        self.pill.queue_draw()
        return GLib.SOURCE_CONTINUE

    def _draw_pill(self, area: Gtk.DrawingArea, cr: cairo.Context) -> bool:
        width = max(PILL_WIDTH, area.get_allocated_width())
        height = max(PILL_HEIGHT, area.get_allocated_height())
        pill_h = float(PILL_HEIGHT)
        pill_w = float(PILL_WIDTH)
        ox = (width - pill_w) / 2.0
        oy = (height - pill_h) / 2.0
        radius = pill_h / 2.0
        t = max(0.0, min(1.0, self._progress))
        sensitive = self.is_sensitive() and not self._busy

        if sensitive:
            track_rgb = _lerp_rgb(_TRACK_OFF, _TRACK_ON, t)
            border_rgb = _lerp_rgb(_BORDER_OFF, _BORDER_ON, t)
            knob_rgb = _lerp_rgb(_KNOB_OFF, _KNOB_ON, t)
        else:
            track_rgb = _lerp_rgb(_TRACK_DISABLED_OFF, _TRACK_DISABLED_ON, t)
            border_rgb = _BORDER_DISABLED
            knob_rgb = _KNOB_DISABLED

        # Trilho em formato de cápsula (stadium)
        cr.new_sub_path()
        cr.arc(ox + radius, oy + radius, radius - 0.5, math.pi / 2.0, 3.0 * math.pi / 2.0)
        cr.arc(ox + pill_w - radius, oy + radius, radius - 0.5, -math.pi / 2.0, math.pi / 2.0)
        cr.close_path()
        cr.set_source_rgb(*track_rgb)
        cr.fill_preserve()
        cr.set_line_width(1.0)
        cr.set_source_rgb(*border_rgb)
        cr.stroke()

        # Marca de confirmação "✓" à esquerda quando ligado (aparece suavemente na metade final do curso)
        if t > 0.25:
            check_alpha = ((t - 0.25) / 0.75) * (1.0 if sensitive else 0.65)
            cr.save()
            cr.set_source_rgba(1.0, 1.0, 1.0, check_alpha)
            cr.set_line_width(2.2)
            cr.set_line_cap(cairo.LINE_CAP_ROUND)
            cr.set_line_join(cairo.LINE_JOIN_ROUND)
            cr.move_to(ox + 10.5, oy + 13.3)
            cr.line_to(ox + 13.8, oy + 16.6)
            cr.line_to(ox + 19.6, oy + 10.2)
            cr.stroke()
            cr.restore()

        # Botão circular que desliza da esquerda (0.0) para a direita (1.0)
        pad = 3.0
        knob_radius = radius - pad
        cx = _lerp(ox + radius, ox + pill_w - radius, t)
        cy = oy + radius

        if sensitive:
            cr.arc(cx, cy + 0.7, knob_radius, 0.0, 2.0 * math.pi)
            cr.set_source_rgba(0.0, 0.0, 0.0, 0.22)
            cr.fill()

        cr.arc(cx, cy, knob_radius, 0.0, 2.0 * math.pi)
        cr.set_source_rgb(*knob_rgb)
        cr.fill()
        return False
