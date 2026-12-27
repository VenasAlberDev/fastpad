"""O teclado das telas de login e bloqueio, desenhado a partir das regras de `input/password_keys.py`."""
from __future__ import annotations

import cairo

import paths
from i18n import _
from input import password_keys as keys
from ..components.button import Button
from ..gtk import Gtk
from .motion import Frames, similar

GAP, HEIGHT = 11, 67
CHARACTER = 91
ICON = 40
SHADOW = 40                                     # o brilho em volta da tecla escolhida
ICONS = {keys.ERASE: "erase", keys.ENTER: "enter"}
SHIFT_ICONS = {keys.OFF: "shift", keys.ONCE: "shift_on", keys.LOCKED: "shift_lock"}


def widths(scale):
    """A largura das teclas que não são de um caractere só. Toda linha tem a da primeira, de 10 teclas: o Shift e o apagar
    dividem o que sobra das 7 letras, e as de baixo os acompanham. Contas já arredondadas: alinham em qualquer tela."""
    key, gap = scale(CHARACTER), scale(GAP)
    left = (3 * key + gap) // 2
    right = 3 * key + gap - left
    return {keys.SHIFT: left, keys.ERASE: right, keys.PAGE_SYMBOLS: left, keys.ENTER: right,
            keys.SPACE: 10 * key + 9 * gap - left - key - right - 3 * gap}


class Face(Gtk.DrawingArea):
    """O que está escrito na tecla. Não pede tamanho: um `Gtk.Label` novo a cada troca refazia a tela inteira."""
    __gtype_name__ = "FastPadKeyFace"

    def __init__(self, scale, pictures):
        super().__init__()
        self.scale, self.pictures = scale, pictures     # `pictures`: o que já foi escrito, por qualquer tecla
        self.icon, self.text = None, ""
        self.connect("draw", self._draw)

    def write(self, icon, text):
        self.icon, self.text = icon, text
        self.queue_draw()

    def get_text(self):
        return self.text

    def _draw(self, _face, context):
        """Cada letra tem sombra, e trocar de página refaz todas: também são desenhadas uma vez só."""
        size, style = (self.get_allocated_width(), self.get_allocated_height()), self.get_style_context()
        font = style.get_font(style.get_state())
        look = self.icon, self.text, *size, font.get_size()
        if look not in self.pictures:
            self.pictures[look] = similar(self, *size)
            self._write_on(cairo.Context(self.pictures[look]), style, *size)
        context.set_source_surface(self.pictures[look], 0, 0)
        context.paint()
        return True

    def _write_on(self, context, style, width, height):
        if self.icon:
            picture = self.scale.picture(paths.icons_dir() / f"login/{self.icon}.svg", ICON)
            if picture:
                side = [size / self.scale.density for size in (picture.get_width(), picture.get_height())]
                Gtk.render_icon_surface(style, context, picture, (width - side[0]) // 2, (height - side[1]) // 2)
        elif self.text:
            layout = self.create_pango_layout(self.text)
            wide, tall = layout.get_pixel_size()
            Gtk.render_layout(style, context, (width - wide) // 2, (height - tall) // 2, layout)


Face.set_css_name("label")                      # a mesma aparência dos textos da folha


class KeyboardView(Gtk.Box):
    """`on_press(tecla)`: clicada com o mouse, ou pelo toque. A tecla escolhida pelo controle é a tela que marca."""

    def __init__(self, scale, model, on_press):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=scale(GAP), halign=Gtk.Align.CENTER)
        self.scale, self.model, self.shown = scale, model, []
        self.lines, self.caps = [], []
        frames = Frames(scale(SHADOW), ("selected", "enter"))       # trocar de página ou de Shift não faz moldura nova
        written, special = {}, widths(scale)
        for row in model.rows():
            line = Gtk.Box(spacing=scale(GAP), halign=Gtk.Align.CENTER)
            caps = []
            for column, key in enumerate(row):
                width = special.get(key.name, scale(CHARACTER))
                cap = Button(on_click=lambda _cap, place=(len(self.lines), column): on_press(self.key(*place)),
                             style="key", size=(width, scale(HEIGHT)), focusable=False)
                cap.sound = None                    # quem soa é a tela, que sabe como o Shift ficou
                cap.face = Face(scale, written)
                cap.add(cap.face)
                for name, wanted in (("enter", key.name == keys.ENTER),
                                     ("function", key.name in (keys.PAGE_SYMBOLS, keys.PAGE_ACCENTS))):
                    if wanted:
                        cap.get_style_context().add_class(name)
                frames.dress(cap)
                line.pack_start(cap, False, False, 0)
                caps.append(cap)
            self.lines.append(line)
            self.caps.append(caps)
            self.pack_start(line, False, False, 0)
        self.refresh()

    def key(self, row, column):
        return self.model.rows()[row][column]

    def items(self):
        """(linha, coluna) -> widget."""
        return {(row, column): cap for row, caps in enumerate(self.caps) for column, cap in enumerate(caps)}

    def refresh(self):
        """Redesenha só as teclas que mudaram."""
        names = {keys.PAGE_SYMBOLS: "abc" if self.model.page == keys.SYMBOLS else "?123",
                 keys.PAGE_ACCENTS: "abc" if self.model.page == keys.ACCENTS else "áã"}
        spoken = {keys.SHIFT: _("Caps"), keys.ERASE: _("Delete"), keys.SPACE: _("Space"), keys.ENTER: _("Log in"),
                  keys.PAGE_SYMBOLS: _("Symbols"), keys.PAGE_ACCENTS: _("Accents")}
        shown = []
        for row, caps in zip(self.model.rows(), self.caps):
            for key, cap in zip(row, caps):
                icon = SHIFT_ICONS[self.model.shift] if key.name == keys.SHIFT else ICONS.get(key.name)
                text = "" if icon or key.name == keys.SPACE else names.get(key.name, key.text)
                shown.append((icon, text))
                if len(self.shown) >= len(shown) and self.shown[len(shown) - 1] == shown[-1]:
                    continue
                cap.face.write(icon, text)
                cap.get_accessible().set_name(spoken.get(key.name, key.text))
        self.shown = shown
