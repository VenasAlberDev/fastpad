#!/usr/bin/env python3
"""Mostra a tela de login sem autenticar nada: numa janela, para experimentar, ou em fotos feitas num Xvfb isolado.

Uso: python3 tools/login-preview.py                 abre em tela cheia. Digitar esconde o teclado da tela. Setas movem, Enter seleciona,
                                                    F2 mostra a senha, F3 troca o teclado, F4 troca os botões, Esc sai.
                                                    O controle também funciona, com os botões da legenda
     python3 tools/login-preview.py capture PASTA   uma foto por estado em 1080p, e o principal em 1440p e 4K
Só exemplo: a senha certa é "fastpad", e nada digitado sai deste processo.
"""
from __future__ import annotations

import getpass
import locale
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(1, str(ROOT / "tools"))
CORRECT = "fastpad"
SIZES = ((1920, 1080), (2560, 1440), (3840, 2160))
MOMENT = time.strptime("2026-12-25 20:40", "%Y-%m-%d %H:%M")


def translate():
    """A tradução de po/ numa pasta temporária, como o tools/screens.py faz."""
    import translations
    folder = tempfile.mkdtemp(prefix="fastpad-preview-")
    os.environ["FASTPAD_LOCALE_DIR"] = folder
    translations.compile_all(Path(folder))
    import i18n
    i18n.set_language("pt_BR")
    try:
        locale.setlocale(locale.LC_TIME, "pt_BR.UTF-8")
    except locale.Error:
        pass


class Demo:
    """Faz o papel de quem autentica."""

    def __init__(self, width, height, clock=time.localtime, density=1, picture=""):
        from ui.gtk import Gdk, Gtk
        from system.machine_status import Battery
        from ui.login.screen import LoginScreen, Person
        self.text, self.opened = "", ""
        self.screen = LoginScreen(width, height, self.act, density, clock)
        Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), self.screen.scale.provider(),
                                                 Gtk.STYLE_PROVIDER_PRIORITY_USER)
        self.people = (Person("Vinny", picture), Person("Visita"))
        self.screen.update(people=self.people[:1], system="Linux Mint", system_icon="linuxmint-logo-badge",
                           session="Cinnamon", network=True, battery=Battery(84), family="playstation")

    def act(self, name, value):
        update = self.screen.update
        if name == "type":
            self.text += value
        elif name == "erase":
            self.text = self.text[:-1]
        elif name == "enter":
            right, self.text = self.text == CORRECT, ""
            update(typed=0, revealed=None, failed=not right, message="Senha certa (só exemplo)" if right else
                   "Senha incorreta. Tente de novo.")
            return
        elif name == "person":
            self.text = ""
            update(person=value)
        elif name in ("session", "power"):
            title, choices = {"session": ("Sessão", ("Cinnamon", "Cinnamon (renderização por software)", "LineXinBar")),
                              "power": ("Desligar", ("Suspender", "Reiniciar", "Desligar"))}[name]
            self.opened = name
            update(choices=choices, choices_title=title)
            return
        elif name in ("choice", "close"):
            chosen = {"session": self.screen.state.choices[value]} if name == "choice" and self.opened == "session" else {}
            update(choices=(), **chosen)
            return
        shown = (self.screen.state.revealed is not None) != (name == "reveal")
        update(typed=len(self.text), revealed=self.text if shown else None, failed=False, message="")


def show():
    from ui.gtk import Gdk, Gtk
    display = Gdk.Display.get_default()
    monitor = display.get_primary_monitor() or display.get_monitor(0)
    area = monitor.get_geometry()
    window = Gtk.Window(title="FastPad: login (exemplo)")
    faces = (Path("/var/lib/AccountsService/icons") / getpass.getuser(), Path.home() / ".face")
    demo = Demo(area.width, area.height, density=monitor.get_scale_factor(),
                picture=next((str(face) for face in faces if face.is_file()), ""))
    screen = demo.screen
    window.add(screen)

    from ui.login.physical_keyboard import ScreenKeyboard

    def key(_window, event):
        name = Gdk.keyval_name(event.keyval)
        if name == "F2":
            demo.act("reveal", None)
        elif name == "F3":
            screen.next_page()
        elif name == "F4":
            order = ("playstation", "xbox", "")
            screen.update(family=order[(order.index(screen.state.family) + 1) % 3])
        elif name == "Escape" and not screen.state.choices:
            window.destroy()
        else:
            return False
        return True
    window.connect("key-press-event", key)
    ScreenKeyboard(screen, window)
    from ui.login.pad import ScreenPad
    pad = ScreenPad(screen)
    window.connect("notify::is-active", lambda *_change: pad.set_grabbed(window.is_active()))
    window.connect("destroy", lambda _window: (pad.stop(), Gtk.main_quit()))
    window.fullscreen()
    window.show_all()
    pad.start()
    Gtk.main()


def photograph(folder, width, height):
    from ui.gtk import Gtk
    demo = Demo(width, height, lambda: MOMENT)
    window = Gtk.OffscreenWindow()
    window.add(demo.screen)
    window.show_all()
    screen = demo.screen

    def shot(name):
        end = time.monotonic() + 0.5
        while Gtk.events_pending() or time.monotonic() < end:
            Gtk.main_iteration_do(False)
        window.get_pixbuf().savev(str(folder / f"{name}.png"), "png", [], [])
    for character in "abcdef":
        demo.act("type", character)
    shot(f"principal-{height}")
    if height != 1080:
        return
    from system.machine_status import Battery
    screen.update(family="xbox", battery=Battery(63, charging=True))
    screen.next_page()
    screen.move("down")
    demo.act("reveal", None)
    shot("xbox-simbolos-senha-visivel")
    screen.next_page()
    demo.act("enter", None)
    shot("senha-errada-acentos")
    screen.next_page()
    screen.keys.press(screen.keyboard.key(2, 0))
    screen.keyboard.refresh()
    screen.update(people=demo.people, person=0, family="playstation", failed=False, caps=True, message="")
    shot("dois-usuarios-maiusculas")
    screen.update(caps=False)
    demo.act("power", None)
    shot("desligar")
    screen.update(choices=(), family="", battery=Battery(15))
    shot("teclado-e-mouse")


def capture(folder):
    """Repete-se dentro de um Xvfb com HOME próprio, um processo por tamanho."""
    folder.mkdir(parents=True, exist_ok=True)
    jobs = []
    with tempfile.TemporaryDirectory() as home:
        env = dict(os.environ, HOME=home, XDG_RUNTIME_DIR=home, GTK_THEME="Mint-Y-Blue", NO_AT_BRIDGE="1", GSETTINGS_BACKEND="memory")
        for name in ("WAYLAND_DISPLAY", "XAUTHORITY", "DBUS_SESSION_BUS_ADDRESS"):
            env.pop(name, None)
        for width, height in SIZES:
            jobs.append(subprocess.Popen(["xvfb-run", "-a", "-s", f"-screen 0 {width}x{height}x24", sys.executable, __file__,
                                          "photograph", str(folder), str(width), str(height)], env=env))
        return max(job.wait(timeout=90) for job in jobs)


if __name__ == "__main__":
    if sys.argv[1:2] == ["capture"] and len(sys.argv) == 3:
        sys.exit(capture(Path(sys.argv[2]).resolve()))
    if len(sys.argv) > 1 and sys.argv[1] != "photograph":
        sys.exit(__doc__)
    translate()
    photograph(Path(sys.argv[2]), int(sys.argv[3]), int(sys.argv[4])) if len(sys.argv) > 1 else show()
