"""Tamanho das telas de login e bloqueio: desenhadas em 1920x1080 e multiplicadas para caber na tela de verdade."""
from __future__ import annotations

import logging
import math
import re

import paths
from ..common import theme
from ..gtk import Gdk, GdkPixbuf, Gtk

LOG = logging.getLogger("fastpad")
WIDTH, HEIGHT = 1920, 1080


class Scale:
    """`factor`: quantos pixels da tela vale cada um do desenho. `density`: o fator de escala do GTK (HiDPI)."""

    def __init__(self, width, height, density=1):
        self.width, self.height, self.density = width, height, density
        self.factor = min(width / WIDTH, height / HEIGHT)

    def __call__(self, size):
        return max(1, round(size * self.factor))

    def css(self, text):
        return re.sub(r"(\d+(?:\.\d+)?)px", lambda size: f"{float(size[1]) * self.factor:.2f}px", text)

    def provider(self, sheet="login"):
        """A folha com os tamanhos multiplicados; com erro nela, a de contingência."""
        for text in (theme.sheet_text(sheet), theme.CONTINGENCY[sheet]):
            provider = Gtk.CssProvider()
            try:
                provider.load_from_data(self.css(text).encode("utf-8"))
                if text:
                    return provider
            except Exception as exc:
                LOG.error("Style sheet %s ignored: %s", sheet, exc)
        return provider

    def surface(self, pixbuf):
        return Gdk.cairo_surface_create_from_pixbuf(pixbuf, self.density, None)

    def picture(self, path, height):
        """Imagem do arquivo com `height` pixels do desenho de altura, nítida em qualquer tela; None se não der para ler."""
        try:
            return self.surface(GdkPixbuf.Pixbuf.new_from_file_at_size(str(path), -1, self(height) * self.density))
        except Exception as exc:
            LOG.error("Could not read the picture %s: %s", path, exc)
            return None

    def photo(self, content, width, height):
        """A imagem (bytes) cobrindo `width` x `height` pixels, com o que sobra cortado por igual; None se não abrir. O
        tamanho é pedido antes de abri-la: uma imagem enorme não ocupa a memória toda."""
        def fit(loader, wide, tall):
            cover = max(width / wide, height / tall)
            loader.set_size(max(width, math.ceil(wide * cover)), max(height, math.ceil(tall * cover)))
        try:
            loader = GdkPixbuf.PixbufLoader()
            loader.connect("size-prepared", fit)
            try:
                loader.write(content)
            finally:
                loader.close()
            found = loader.get_pixbuf()
            return self.surface(found.new_subpixbuf((found.get_width() - width) // 2, (found.get_height() - height) // 2,
                                                    width, height))
        except Exception as exc:
            LOG.warning("Could not open a picture: %s", exc)
            return None

    def icon(self, name, height):
        return Gtk.Image.new_from_surface(self.picture(paths.icons_dir() / f"{name}.svg", height))
