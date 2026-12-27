"""A tela de login (e a base da de bloqueio): fundo, pessoa, senha, teclado, legenda e cantos.

Só aparência: quem usa chama `update` com o que mudou e recebe em `on_action` o que a pessoa pediu.
"""
from __future__ import annotations

import logging
import math
import time
from dataclasses import dataclass, field, replace

import cairo

import paths
from i18n import _
from input import password_keys as keys
from input import spatial
from system.login_files import read_picture
from system.machine_status import Battery
from system.sounds import PLAYER
from ..components.button import Button
from ..gtk import GLib, Gtk, Pango
from .battery_view import BatteryView
from .button_hints import ButtonHints
from .keyboard_view import KeyboardView
from .motion import Frames, Motion, Pictures, similar
from .scale import Scale
from .typed_view import TypedView

LOG = logging.getLogger("fastpad")
AVATAR, SMALL_AVATAR = 214, 104
BACKGROUND = "login.jpg"
MODE_SECONDS = 0.28             # o teclado e a legenda chegam ou saem
RISE = 46                       # quanto o teclado sobe ao chegar
SHAKE_SECONDS, SHAKE = 0.42, 16 # a senha errada balança o campo
SHADOW = 48                     # a sombra em volta de cada parte
TOP = 120                       # onde a pessoa fica com o teclado à vista; sem ele, no meio da tela
SESSION_CHARS = 14              # o nome da sessão divide a linha com as legendas; inteiro, só na lista


@dataclass(frozen=True)
class Person:
    name: str
    picture: str | bytes = ""         # o arquivo, ou o conteúdo já lido


@dataclass(frozen=True)
class State:
    """Tudo o que a tela mostra. `family`: o desenho dos botões, ou "" sem controle em uso (o teclado some)."""
    people: tuple[Person, ...] = (Person(""),)
    person: int = 0
    typed: int = 0                  # quantos caracteres; o texto só vem em `revealed`, enquanto a pessoa o mostra
    revealed: str | None = None
    message: str = ""
    caps: bool = False                  # avisado no lugar da mensagem, quando não há outra
    failed: bool = False
    busy: bool = False
    family: str = ""
    session: str = ""                   # o botão do canto; vazio, ele some
    power: bool = True
    original: bool = False              # o botão que volta à tela de login do sistema
    system: str = ""
    system_icon: str = ""
    network: bool = False
    battery: Battery | None = None
    choices: tuple[str, ...] = field(default=())        # lista aberta por cima (sessões, desligar)
    choices_title: str = ""


class LoginScreen(Gtk.Overlay):
    """`on_action(nome, valor)`: "type", "erase", "enter", "reveal", "person", "session", "original", "power", "choice"
    ou "close".
    `photo`: a imagem de fundo escolhida (bytes); sem ela, a do FastPad."""

    def __init__(self, width, height, on_action, density=1, clock=time.localtime, photo=None):
        super().__init__()
        self.scale = Scale(width, height, density)
        self.on_action, self.clock, self.photo = on_action, clock, photo
        self.state, self.keys, self.selected = State(), keys.PasswordKeys(), (0, 0)
        self.opener = self.selected
        self.trail = spatial.Trail()
        self.pointing = False                   # sem controle, a seleção só aparece depois das setas
        self.get_style_context().add_class("login")
        self.set_size_request(width, height)
        self.background = self.wallpaper = self.pad_icon = None
        self.mode = Motion(self, MODE_SECONDS, self._place_mode)
        self.shake = Motion(self, SHAKE_SECONDS, lambda _part: self._move_parts())
        self.canvas = Gtk.DrawingArea()
        self.canvas.connect("draw", self._draw_background)
        self.add(self.canvas)
        self._build_header()
        self._build_center()
        self._build_footer()
        self.pictures = Pictures(self, {"head": self.center, "password": self.password, "typed": self.typed,
                                        "keyboard": self.keyboard, "hints": self.hints}, self.scale(SHADOW))
        Frames(self.scale(SHADOW), ("busy", "error")).dress(self.password)      # depois de `Pictures`, que pode escondê-lo
        self.panel = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=self.scale(10), halign=Gtk.Align.CENTER,
                             valign=Gtk.Align.CENTER, no_show_all=True)
        self.panel.get_style_context().add_class("panel")
        self.veil = Gtk.EventBox(no_show_all=True)
        self.veil.get_style_context().add_class("veil")
        self.veil.connect("button-press-event", lambda *_event: self.on_action("close", None) or True)
        self.add_overlay(self.veil)
        self.add_overlay(self.panel)
        self.choice_buttons = []
        for moment in ("realize", "map"):         # antes de aparecer não se sabe a altura de cada parte
            self.connect(moment, lambda _screen: self._place_mode(self.mode.value))
        self.tick()
        timer = GLib.timeout_add_seconds(1, self.tick)
        self.connect("destroy", lambda _screen: (GLib.source_remove(timer), self.mode.ticker.stop(), self.shake.ticker.stop()))

    # --- partes -----------------------------------------------------------------------------------------------
    def _place(self, widget, horizontal, vertical, **margins):
        widget.set_halign(horizontal)
        widget.set_valign(vertical)
        for side, size in margins.items():
            getattr(widget, f"set_margin_{side}")(self.scale(size))
        self.add_overlay(widget)
        return widget

    def _label(self, style, text=""):
        label = Gtk.Label(label=text)
        label.get_style_context().add_class(style)
        return label

    def _build_header(self):
        start, end, top = Gtk.Align.START, Gtk.Align.END, Gtk.Align.START
        self.system = self._place(Gtk.Box(spacing=self.scale(16)), start, top, start=70, top=32)
        header = self._place(Gtk.Box(spacing=self.scale(38)), end, top, end=48, top=26)
        self.status = Gtk.Box(spacing=self.scale(34), valign=Gtk.Align.CENTER)
        when = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.time, self.date = self._label("time"), self._label("date")
        for label in (self.time, self.date):
            label.set_xalign(1)
            when.pack_start(label, False, False, 0)
        header.pack_start(self.status, False, False, 0)
        header.pack_start(when, False, False, 0)

    def _build_center(self):
        self.center = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self._place(self.center, Gtk.Align.CENTER, Gtk.Align.START, top=120)
        self.people = Gtk.Box(spacing=self.scale(44), halign=Gtk.Align.CENTER)
        self.name = self._label("name")
        self.name.set_ellipsize(Pango.EllipsizeMode.END)
        self.name.set_max_width_chars(28)
        self.password = Gtk.Box(spacing=self.scale(20), halign=Gtk.Align.CENTER)
        self.password.set_size_request(self.scale(604), self.scale(90))
        self.password.get_style_context().add_class("password")
        self.typed = TypedView(self.scale)
        self.typed.set_valign(Gtk.Align.CENTER)
        self.eye = Button(on_click=lambda _button: self.reveal(), style="flat", focusable=False)
        self.eye.sound = None
        self.password.pack_start(self.scale.icon("login/lock", 38), False, False, 0)
        self.password.pack_start(self.typed, True, True, 0)
        self.password.pack_start(self.eye, False, False, 0)
        self.message = self._label("message")
        self.message.set_size_request(-1, self.scale(54))
        self.keyboard = KeyboardView(self.scale, self.keys, self._press)
        self.keyboard.set_no_show_all(True)
        for cap in self.keyboard.items().values():
            cap.connect("state-flags-changed", self._redraw_around)     # apertada com o mouse, também brilha
        for widget, gap in ((self.people, 0), (self.name, 18), (self.password, 26), (self.message, 0), (self.keyboard, 0)):
            widget.set_margin_top(self.scale(gap) if gap else 0)
            self.center.pack_start(widget, False, False, 0)

    def _build_footer(self):
        bottom = Gtk.Align.END
        self.session = Button(on_click=lambda _button: self.on_action("session", None), style="corner", focusable=False)
        self.power = Button(on_click=lambda _button: self.on_action("power", None), style="corner", focusable=False)
        self.power.add(self.scale.icon("login/power", 32))
        self.power.get_accessible().set_name(_("Power"))
        self.original = Button(on_click=lambda _button: self.on_action("original", None), style="corner", focusable=False)
        line = Gtk.Box(spacing=self.scale(14))
        line.pack_start(self.scale.icon("login/back", 30), False, False, 0)
        line.pack_start(Gtk.Label(label=_("System screen")), False, False, 0)
        self.original.add(line)
        for button in (self.session, self.original, self.power):
            button.sound = None
            button.get_child() and button.get_child().show_all()
            button.show()
            button.set_no_show_all(True)                    # quem decide se aparece é o `update`
        self._place(self.session, Gtk.Align.START, bottom, start=48, bottom=50)
        corner = self._place(Gtk.Box(spacing=self.scale(16)), Gtk.Align.END, bottom, end=48, bottom=50)
        corner.pack_start(self.original, False, False, 0)
        corner.pack_start(self.power, False, False, 0)
        self.hints = ButtonHints(self.scale, keys.BUTTONS)
        self.hints.set_no_show_all(True)
        self._place(self.hints, Gtk.Align.CENTER, bottom, bottom=62)

    def read_background(self):
        """A foto no tamanho da tela, em `background`; False se não der para ler. A escolhida que não abre dá lugar à do FastPad."""
        size = self.scale.width * self.scale.density, self.scale.height * self.scale.density
        self.background = self.photo and self.scale.photo(self.photo, *size)
        if self.background:
            return
        try:
            own = (paths.resources_dir() / "backgrounds" / BACKGROUND).read_bytes()
        except OSError as exc:
            LOG.error("Could not read the background: %s", exc)
            own = b""
        self.background = self.scale.photo(own, *size) or False

    def _draw_background(self, _canvas, context):
        if self.background is None:
            self.read_background()
        if self.background and self.wallpaper is None:
            self.wallpaper = similar(self, self.scale.width, self.scale.height, opaque=True)
            copy = cairo.Context(self.wallpaper)
            copy.set_source_surface(self.background, 0, 0)
            copy.paint()
        if self.background:
            context.set_source_surface(self.wallpaper, 0, 0)
            context.paint()
        if self.pictures.moving:
            self._draw_moving(context)
        return False

    def _draw_moving(self, context):
        """As partes no meio do caminho. Os widgets já estão no lugar que ocupam com o teclado à vista."""
        part, pictures = self.mode.value, self.pictures
        down = (self._middle() - self.scale(TOP)) * (1 - part) if self.keyboard.get_visible() else 0
        turn = self.shake.value
        across = math.sin(turn * 6 * math.pi) * (1 - turn) * SHAKE * self.scale.factor if self.shake.running else 0
        pictures.paint(context, "keyboard", down=self.scale(RISE) * (1 - part), alpha=part)
        pictures.paint(context, "hints", alpha=part)
        pictures.paint(context, "head", down=down)
        pictures.paint(context, "password", across, down)
        x, y = self.typed.translate_coordinates(self, 0, 0)
        context.translate(x + across, y + down)
        self.typed.paint(context)

    # --- o que aparece ------------------------------------------------------------------------------------------
    def update(self, **changes):
        before, self.state = self.state, replace(self.state, **changes)
        now = self.state
        changed = {name for name in now.__dataclass_fields__ if getattr(now, name) != getattr(before, name)}
        if not changed and self.people.get_children():
            return                                          # o bloqueio pergunta o estado 10 vezes por segundo
        if changed & {"people", "person"} or not self.people.get_children():
            self._show_people()
        if "typed" in changed:
            self.pointing = False
        if ("revealed" in changed and (now.revealed is None) != (before.revealed is None)) or self.eye.get_child() is None:
            self._content(self.eye, self.scale.icon("login/eye" if now.revealed is None else "login/eye_off", 40))
            self.eye.get_accessible().set_name(_("Show password") if now.revealed is None else _("Hide password"))
        self.typed.show_typed(now.typed, now.revealed, now.busy, now.failed)
        self._write(self.message, now.message or (_("Caps Lock is on") if now.caps else ""))
        for widget in (self.message, self.password):
            self._mark(widget, "error", now.failed)
        self._mark(self.password, "busy", now.busy)
        if changed & {"system", "system_icon"}:
            self._show_system()
        if changed & {"family", "network", "battery"}:
            self._show_status()
        if "session" in changed:
            line = Gtk.Box(spacing=self.scale(14))
            line.pack_start(self.scale.icon("login/session", 30), False, False, 0)
            line.pack_start(Gtk.Label(label=now.session, ellipsize=Pango.EllipsizeMode.END, max_width_chars=SESSION_CHARS),
                            False, False, 0)
            self._content(self.session, line)
        self.session.set_visible(bool(now.session))
        self.power.set_visible(now.power)
        self.original.set_visible(now.original)
        if now.family and not before.family and not now.choices:
            self.selected = (0, 0)                          # o controle chegou: começa pelo teclado
        self._show_mode()
        if changed - {"typed"}:
            self.pictures.forget()
        if now.failed and not before.failed:
            self.shake.go(1.0, start=0.0)
        if changed & {"choices", "choices_title"}:
            self._show_choices()
        self._mark_selected()

    @staticmethod
    def _content(button, widget):
        if button.get_child():
            button.get_child().destroy()
        button.add(widget)
        widget.show_all()

    @staticmethod
    def _write(label, text):
        """Pôr o mesmo texto num `Gtk.Label` já refaz a tela inteira."""
        if label.get_text() != text:
            label.set_text(text)

    def _mark(self, widget, name, wanted):
        style = widget.get_style_context()
        if style.has_class(name) != bool(wanted):
            (style.add_class if wanted else style.remove_class)(name)
            self._redraw_around(widget)

    def _redraw_around(self, widget, *_event):
        """O brilho passa do tamanho da parte da tela em que o widget está, e o GTK só refaz dentro dela: sobrava o da cor anterior."""
        if widget.get_mapped():
            (x, y), around = widget.translate_coordinates(self, 0, 0), self.scale(SHADOW)
            self.queue_draw_area(x - around, y - around, widget.get_allocated_width() + 2 * around,
                                 widget.get_allocated_height() + 2 * around)

    def _show_mode(self):
        """Com o controle, teclado e legenda; sem ele, só a pessoa e a senha, no meio da tela."""
        pad = bool(self.state.family)
        if pad:
            self.hints.show_for(self.state.family, self.state.revealed is not None)
        self.mode.go(1.0 if pad else 0.0)

    def _place_mode(self, part):
        """`part`: 0, sem o teclado, a 1, com ele. No caminho, a pessoa sobe e o resto aparece aos poucos (`_draw_moving`)."""
        shown = bool(part or self.state.family)
        for widget in (self.keyboard, self.hints):
            if widget.get_visible() != shown:
                widget.set_no_show_all(not shown)
                widget.show_all() if shown else widget.hide()
        if self.pad_icon is not None:
            self.pad_icon.set_opacity(part)
        self.center.set_margin_top(self.scale(TOP) if shown else self._middle())
        self._move_parts()

    def _move_parts(self):
        self.pictures.set_moving(self.mode.running or self.shake.running)
        if self.pictures.moving:
            self.canvas.queue_draw()

    def _middle(self):
        """Onde a pessoa fica sem o teclado."""
        alone = sum(widget.get_preferred_height()[1] for widget in self.center.get_children() if widget is not self.keyboard)
        return max(0, (self.scale.height - alone) // 2)

    def _show_people(self):
        for old in self.people.get_children():
            old.destroy()
        self.person_buttons = {}
        people, chosen = self.state.people, self.state.person
        for index in range(max(0, chosen - 1), min(len(people), chosen + 2)):      # a escolhida e as vizinhas
            size = AVATAR if index == chosen else SMALL_AVATAR
            button = Button(on_click=lambda _button, index=index: self.on_action("person", index),
                            style="avatar", focusable=False)
            button.sound = None
            button.set_valign(Gtk.Align.CENTER)
            button.add(self._avatar(people[index].picture, size))
            button.get_accessible().set_name(people[index].name)
            self.person_buttons[index] = button
            self.people.pack_start(button, False, False, 0)
        if len(people) > 1:                                  # a escolhida fica no centro, mesmo na ponta da fila
            for missing, end in ((chosen == 0, False), (chosen == len(people) - 1, True)):
                if missing:
                    gap = Gtk.Box()
                    gap.set_size_request(self.scale(SMALL_AVATAR), -1)
                    self.people.pack_start(gap, False, False, 0)
                    self.people.reorder_child(gap, -1 if end else 0)
        self.name.set_text(people[chosen].name)
        self.people.show_all()

    def _avatar(self, picture, size):
        surface = self._square(picture, size) or self.scale.picture(paths.icons_dir() / "login/avatar.svg", size)
        area = Gtk.DrawingArea()
        side = self.scale(size)
        area.set_size_request(side, side)

        def draw(_area, context):
            line = max(1, self.scale.factor * (4 if size == AVATAR else 2.5))
            context.arc(side / 2, side / 2, side / 2 - line, 0, 2 * math.pi)
            context.save()
            context.clip_preserve()
            if surface:
                context.set_source_surface(surface, 0, 0)
                context.paint()
            context.restore()
            context.set_source_rgba(1, 1, 1, 0.85 if size == AVATAR else 0.45)
            context.set_line_width(line)
            context.stroke()
        area.connect("draw", draw)
        return area

    def _square(self, picture, size):
        """A foto da pessoa cortada em quadrado; None sem foto ou se ela não abrir."""
        if not picture:
            return None
        if isinstance(picture, str):
            picture = read_picture(picture)
        pixels = self.scale(size) * self.scale.density
        return self.scale.photo(picture, pixels, pixels) if picture else None

    def _show_system(self):
        """O símbolo do sistema vem do tema de ícones instalado: o FastPad não leva a marca de ninguém."""
        for old in self.system.get_children():
            old.destroy()
        icon = Gtk.IconTheme.get_default().lookup_icon(self.state.system_icon, self.scale(56) * self.scale.density, 0) \
            if self.state.system_icon else None
        surface = self.scale.picture(icon.get_filename(), 56) if icon and icon.get_filename() else None
        if surface:
            self.system.pack_start(Gtk.Image.new_from_surface(surface), False, False, 0)
        self.system.pack_start(self._label("system", self.state.system), False, False, 0)
        self.system.show_all()

    def _show_status(self):
        self.pad_icon = None
        for old in self.status.get_children():
            old.destroy()
        for name, wanted in (("gamepad", self.state.family), ("network", self.state.network)):
            if wanted:
                icon = self.scale.icon(f"login/{name}", 44)
                self.status.pack_start(icon, False, False, 0)
                if name == "gamepad":
                    self.pad_icon = icon
                    icon.set_opacity(self.mode.value)
        if self.state.battery:
            self.status.pack_start(BatteryView(self.scale, self.state.battery), False, False, 0)
        self.status.show_all()

    def _show_choices(self):
        for old in self.panel.get_children():
            old.destroy()
        self.choice_buttons = []
        opened = bool(self.state.choices)
        if opened:
            self.panel.pack_start(self._label("panel-title", self.state.choices_title), False, False, 0)
            for index, text in enumerate(self.state.choices):
                button = Button(text, on_click=lambda _button, index=index: self.on_action("choice", index),
                                style="choice", size=(self.scale(460), self.scale(68)), focusable=False)
                button.sound = None
                self.choice_buttons.append(button)
                self.panel.pack_start(button, False, False, 0)
        for widget in (self.veil, self.panel):
            widget.set_no_show_all(not opened)
            widget.show_all() if opened else widget.hide()
        if opened:
            self.opener, self.selected = self.selected, ("choice", 0)
        else:
            self.selected = self.opener                     # volta para onde estava antes de abrir a lista

    def tick(self):
        now = self.clock()
        self._write(self.time, time.strftime("%H:%M", now))
        self._write(self.date, time.strftime(_("%a, %b %-d"), now).capitalize())
        return True

    # --- o que a pessoa faz ---------------------------------------------------------------------------------------
    def items(self):
        """Chave -> widget de tudo que o controle alcança agora."""
        if self.choice_buttons:
            return {("choice", index): button for index, button in enumerate(self.choice_buttons)}
        found = self.keyboard.items() if self.state.family else {}
        found.update({("person", index): button for index, button in self.person_buttons.items()
                      if index != self.state.person})       # quem já está escolhido não é um destino
        found.update({name: button for name, button in (("session", self.session), ("original", self.original),
                                                               ("power", self.power))
                      if button.get_visible()})
        return found

    def move(self, direction):
        """Vai ao vizinho na tela, pela mesma regra das outras telas (`input/spatial.py`). Para os lados, o teclado dá a volta."""
        places = {}
        for key, widget in self.items().items():
            x, y = widget.translate_coordinates(self, 0, 0)
            places[key] = spatial.Rect(x, y, widget.get_allocated_width(), widget.get_allocated_height())
        if self.selected not in places:
            return False
        target = self.trail.back(self.selected, direction, {key: (None, place) for key, place in places.items()})
        if target is None:
            typing = {} if self.choice_buttons else {key: places[key] for key in self.keyboard.items() if key in places}
            if direction in ("left", "right") and self.selected in typing:
                target = spatial.around(typing, self.selected, direction)
            else:
                target = spatial.neighbor(places, self.selected, direction)
            if target is None:
                return False
            self.trail.went(self.selected, direction, target)
        self.selected = target
        self._mark_selected()
        PLAYER.play("item_side")            # o das categorias do menu rápido, igual nas quatro direções (pedido do desenvolvedor)
        return True

    def point(self, wanted):
        """As setas do teclado físico também andam pela tela; digitar ou selecionar desfaz."""
        self.pointing = wanted
        self._mark_selected()

    def select(self):
        """O botão que confirma, no item escolhido."""
        chosen = self.items().get(self.selected)
        if chosen is not None:
            chosen.clicked()

    def next_page(self):
        self.keys.next_page()
        self.keyboard.refresh()
        PLAYER.play("page")

    def press_key(self, name):
        """O mesmo que a tecla da tela com essa função, sem ir até ela."""
        self._press(keys.Key(name))

    def reveal(self):
        """Mostra ou esconde a senha."""
        PLAYER.play("reveal_on" if self.state.revealed is None else "reveal_off")
        self.on_action("reveal", None)

    def _press(self, key):
        action = self.keys.press(key)
        self.keyboard.refresh()
        PLAYER.play(self.keys.sound(key))
        if action:
            self.on_action(action, key.text if action == "type" else None)

    def _mark_selected(self):
        items = self.items()
        if self.selected not in items:
            self.selected = next(iter(items), self.selected)        # com o controle, a primeira tecla
        for key, widget in items.items():
            self._mark(widget, "selected", key == self.selected
                       and bool(self.state.family or self.pointing or self.choice_buttons))
        self.pictures.forget()
