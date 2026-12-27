#!/usr/bin/env python3
"""Fotografa todas as telas num Xvfb isolado e compara duas coleções: mostra o que mudou na aparência.

Uso: python3 tools/screens.py capture PASTA [--theme NOME] [--language IDIOMA]   telas, estados e medidas
     python3 tools/screens.py compare ANTES DEPOIS           lista o que difere; código 1 se algo mudou
     python3 tools/screens.py kinds PASTA                    resumo em Markdown das medidas de cada tipo de item

Em PASTA ficam `<tela>.png`, `<tela>.estados.png` (uma linha por item diferente, uma coluna por estado) e
`<programa>-<parte>.json` (estilo calculado e tamanho de cada item em cada estado). A versão do programa, os controles
conectados e os aplicativos em execução não entram. As fontes, os ícones e o tema do GTK vêm da máquina: compare só
coleções feitas na mesma. As telas são repartidas entre processos simultâneos (`PARTS`). O idioma é `pt_BR` (a tradução
de po/, compilada numa pasta temporária), salvo `--language en` (o texto do código).
"""
from __future__ import annotations

import argparse
import json
import math
import os
import subprocess
import sys
import tempfile
from dataclasses import replace
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
PROGRAMS = ("config", "launcher")
PARTS = {"config": 4, "launcher": 3}            # processos por programa; cada um fotografa só as suas telas
THEME, FONT = "Mint-Y-Blue", "Ubuntu 10"        # os do desktop alvo; o que a folha não define vem do tema
STATES = ("normal", "foco", "ponteiro", "apertado", "marcado", "marcado+foco", "desativado",
          "segundo plano", "foco+segundo plano")
BUTTON_ROWS = 60                                # limite de linhas na imagem de estados
LANGUAGE = "pt_BR"                              # o idioma de quem usa; "en" mostra o texto do código


# --- captura (um processo por programa: as duas folhas de estilo valem para a tela inteira) ----------------
class Camera:
    def __init__(self, folder, part=0, parts=1):
        from ui.gtk import Gdk, Gtk
        import cairo
        self.Gdk, self.Gtk, self.cairo = Gdk, Gtk, cairo
        self.folder, self.measures = folder, {}
        self.part, self.parts, self.asked = part, parts, 0
        flags = Gtk.StateFlags
        self.flags = dict(zip(STATES, (
            flags.NORMAL, flags.FOCUSED, flags.PRELIGHT, flags.ACTIVE, flags.CHECKED, flags.CHECKED | flags.FOCUSED,
            flags.INSENSITIVE, flags.BACKDROP, flags.FOCUSED | flags.BACKDROP)))
        self.every = (flags.FOCUSED | flags.PRELIGHT | flags.ACTIVE | flags.CHECKED | flags.INSENSITIVE
                      | flags.BACKDROP | flags.SELECTED)

    def is_mine(self):
        """Reparte as telas, na ordem em que são pedidas: cada uma fica com um processo só."""
        self.asked += 1
        return self.asked % self.parts == self.part

    def snap(self, name, widget):
        """Só a imagem, do jeito que a tela está."""
        if self.is_mine():
            self.picture(widget).write_to_png(str(self.folder / f"{name}.png"))

    def picture(self, widget):
        """Com a disposição pendente, o GTK não desenha nada: espera até sair algo (salvo se for invisível de propósito)."""
        for _attempt in range(40):
            surface = self.drawing(widget)
            if any(surface.get_data()) or self.Gtk.Widget.get_opacity(widget) == 0:
                return surface
            self.pump(10)
        raise RuntimeError(f"{self.name(widget)} não foi desenhado")

    def drawing(self, widget):
        surface = self.cairo.ImageSurface(
            self.cairo.FORMAT_ARGB32, max(1, widget.get_allocated_width()), max(1, widget.get_allocated_height()))
        context = self.cairo.Context(surface)
        widget.draw(context)
        for table in self.descendants(widget):          # `draw` deixa em branco os cabeçalhos das tabelas
            if isinstance(table, self.Gtk.TreeView) and table.get_mapped() and table.get_headers_visible():
                self.draw_headers(context, widget, table)
        return surface

    def draw_headers(self, context, widget, table):
        for column in table.get_columns():
            button = column.get_button()
            place = button.translate_coordinates(widget, 0, 0)
            area = button.get_ancestor(self.Gtk.Viewport)
            if not column.get_visible() or place is None:
                continue
            context.save()
            if area is not None and area is not widget and not widget.is_ancestor(area):
                left, top = area.translate_coordinates(widget, 0, 0) or (0, 0)
                context.rectangle(left, top, area.get_allocated_width(), area.get_allocated_height())
                context.clip()
            context.translate(*place)
            button.draw(context)
            context.restore()

    def descendants(self, widget):
        yield widget
        if isinstance(widget, self.Gtk.TreeView):       # os cabeçalhos são filhos internos da tabela
            for column in widget.get_columns():
                yield column.get_button()
        elif isinstance(widget, self.Gtk.Container):
            for child in widget.get_children():
                yield from self.descendants(child)
            if isinstance(widget, self.Gtk.Window) and widget.get_titlebar() is not None:
                yield from self.descendants(widget.get_titlebar())

    def items(self, window):
        Gtk = self.Gtk
        found = []
        for widget in self.descendants(window):
            if widget not in found and widget.get_mapped() and isinstance(
                    widget, (Gtk.Button, Gtk.Entry, Gtk.TreeView, Gtk.ComboBox)):
                found.append(widget)
        return found

    def name(self, widget):
        """Tipo do item: pelo que ele é e pelas classes de estilo do programa."""
        Gtk = self.Gtk
        node = widget.get_path().iter_get_object_name(-1) or type(widget).__name__
        ours = [name for name in widget.get_style_context().list_classes()
                if name not in ("text-button", "image-button", "toggle", "popup", "flat", "default", "row-in-use")
                and not name.startswith("card-")]
        place = ""
        if isinstance(widget, Gtk.Button):
            if widget.get_ancestor(Gtk.HeaderBar):
                place = "headerbar "
            elif widget.get_ancestor(Gtk.TreeView):
                place = "treeview header "
            elif isinstance(widget.get_toplevel(), Gtk.Dialog):
                place = "dialog "
        elif isinstance(widget.get_toplevel(), Gtk.Dialog):
            place = "dialog "
        return place + ".".join([node, *sorted(ours)])

    def style(self, widget):
        context = widget.get_style_context()
        state = context.get_state()

        def sides(box):
            values = (box.top, box.right, box.bottom, box.left)
            return values[0] if len(set(values)) == 1 else " ".join(map(str, values))

        def color(name):
            value = context.get_property(name, state)
            channels = "".join(f"{round(part * 255):02x}" for part in (value.red, value.green, value.blue))
            return f"#{channels}" + (f"/{value.alpha:.2f}" if value.alpha < 1 else "")
        font = context.get_property("font", state)
        return {
            "texto": color("color"), "fundo": color("background-color"), "borda": color("border-top-color"),
            "espessura": sides(context.get_border(state)), "canto": context.get_property("border-radius", state),
            "margem interna": sides(context.get_padding(state)),
            "altura mínima": context.get_property("min-height", state),
            "largura mínima": context.get_property("min-width", state),
            "fonte": font.to_string(), "tamanho": [widget.get_allocated_width(), widget.get_allocated_height()]}

    def pump(self, milliseconds=60):
        import gui_support
        gui_support.pump(milliseconds)

    def rest(self, window, items):
        """Janela ativa, sem foco nem ponteiro: no Xvfb não há gerenciador de janelas para dizer isso."""
        window.set_focus(None)
        flags = self.Gtk.StateFlags
        window.unset_state_flags(flags.BACKDROP)
        for item in items:
            item.unset_state_flags(flags.FOCUSED | flags.PRELIGHT | flags.ACTIVE)
        self.pump()

    def shoot(self, name, window, states=True):
        items = self.items(window)
        focus = window.get_focus()
        if self.is_mine():
            self.rest(window, items)
            self.picture(window).write_to_png(str(self.folder / f"{name}.png"))
            if states:
                self.shoot_states(name, window, items)
        self.rest(window, items)                        # também quando pula: as telas seguintes partem daqui
        window.set_focus(focus)

    def shoot_states(self, name, window, items):
        rows, seen = [], set()
        for item in items:
            kind, resting = self.name(item), item.get_state_flags()
            base = int(resting) & ~int(self.every)
            sensitive_flags = {} if item.get_sensitive() else {"desativado": self.flags["desativado"]}
            row, styles = [], {}
            for state, flags in (sensitive_flags or self.flags).items():
                if state.startswith("marcado") and not isinstance(item, self.Gtk.ToggleButton):
                    continue
                keep = int(resting & self.Gtk.StateFlags.CHECKED)        # a opção já marcada continua marcada
                item.set_state_flags(self.Gtk.StateFlags(base | int(flags) | keep), True)
                window.check_resize()
                self.pump(35)                           # dois quadros: o primeiro pode só refazer a disposição
                styles[state] = self.style(item)
                row.append((state, self.picture(item)))
            item.set_state_flags(resting, True)
            key = (kind, json.dumps({state: {k: v for k, v in style.items() if k != "tamanho"}
                                     for state, style in styles.items()}))
            self.measures.setdefault(name, []).append({"tipo": kind, "estados": styles})
            if key not in seen:
                seen.add(key)
                rows.append((kind, row))
        self.contact_sheet(name, rows[:BUTTON_ROWS])

    def contact_sheet(self, name, rows):
        if not rows:
            return
        title, gap, most = 16, 10, 260                  # itens largos são cortados: a borda esquerda basta
        widths = [max([min(most, row[n][1].get_width()) for _k, row in rows if n < len(row)] + [110])
                  for n in range(max(len(row) for _k, row in rows))]
        heights = [min(most, max(surface.get_height() for _s, surface in row)) + 2 * title + gap for _k, row in rows]
        sheet = self.cairo.ImageSurface(self.cairo.FORMAT_RGB24, sum(widths) + gap * (len(widths) + 1), sum(heights))
        context = self.cairo.Context(sheet)
        context.set_source_rgb(0.5, 0.5, 0.5)
        context.paint()
        context.set_font_size(11)
        y = 0
        for (kind, row), height in zip(rows, heights):
            context.set_source_rgb(0, 0, 0)
            context.move_to(gap, y + title - 4)
            context.show_text(kind)
            x = gap
            for width, (state, surface) in zip(widths, row):
                context.move_to(x, y + 2 * title - 4)
                context.set_source_rgb(0, 0, 0)
                context.show_text(state)
                context.set_source_surface(surface, x, y + 2 * title)
                context.rectangle(x, y + 2 * title, min(most, surface.get_width()), min(most, surface.get_height()))
                context.fill()
                x += width + gap
            y += height
        sheet.write_to_png(str(self.folder / f"{name}.estados.png"))

    def shoot_running_dialogs(self, prefix):
        """Contexto em que `Gtk.Dialog.run` fotografa a janela e devolve Cancelar, em vez de esperar o usuário."""
        Gtk, count = self.Gtk, iter(range(1, 100))

        def run(dialog):
            dialog.show_all()
            self.pump(150)
            number = next(count)
            self.shoot(prefix if number == 1 else f"{prefix}-{number}", dialog)
            return Gtk.ResponseType.CANCEL
        return mock.patch.object(Gtk.Dialog, "run", run)


def sample_data():
    from config import schema
    from config_support import sample_config
    data = sample_config()
    data["autolaunch_devices"] = [{"id": "serial:A", "name": "Controle A"}, {"id": "serial:B", "name": "Controle B"}]
    data["confirm_before_launch"] = True
    return schema.normalize(data)


def capture_config(camera):
    import gui_support
    from config import schema
    from config_support import write_config
    from display_support import FakeDisplayService, FakeTvService, laptop_only, tv
    from input.mouse import Action
    from system.displays.autorandr import Profile
    from ui.config import devices_section, displays_section, icon_picker
    from ui.config import window as config_window
    from ui.config.file_picker import FilePicker
    from ui.config.onscreen_keyboard import OnScreenKeyboard
    Gtk = camera.Gtk
    config_window.find_gamepad = lambda path=None: None
    devices_section.scan_connected_gamepads = lambda: []

    def editor(data, height):
        write_config(data)
        displays = FakeDisplayService(laptop_only(tv()), profiles=[Profile("notebook", True, True)])
        with mock.patch.object(displays_section, "DisplayService", lambda _call_soon: displays), \
                mock.patch.object(displays_section, "TvService", lambda _call_soon: FakeTvService(paired=True)):
            opened = config_window.Editor()
        opened.win.resize(1040, height)
        camera.pump(500)
        return opened

    def shoot(name, dialog):
        dialog.show_all()
        camera.pump(200)
        camera.shoot(name, dialog)
        dialog.destroy()

    empty = editor(schema.defaults(), 760)
    camera.shoot("config-vazio", empty.win, states=False)
    empty.win.destroy()
    main = editor(sample_data(), 760)
    camera.shoot("config-rolagem", main.win, states=False)
    main.win.resize(1040, 3000)                         # tudo à vista, sem rolar
    camera.pump(400)
    camera.shoot("config", main.win)
    for name, section, item in (
            ("aplicativos", main.apps_section, main.view), ("categorias", main.categories_section, main.category_table.add_button),
            ("controles", main.device_section, main.device_view),
            ("monitores", main.displays_section, main.displays_section.tv.pair_button),
            ("comportamento", main.behavior_section, main.confirm),
            ("sons", main.sounds_section, main.sounds_enabled),
            ("modo-mouse", main.mouse_section, main.mouse_combo_button),
            ("acoes", main.button_actions_section, main.remap_button)):
        main._focus(item, select_tree=True, row_index=0)
        item.set_state_flags(Gtk.StateFlags.FOCUSED, False)
        camera.pump(150)
        camera.snap(f"config-foco-{name}", section)
        item.unset_state_flags(Gtk.StateFlags.FOCUSED)
    shoot("config-categoria", main.build_category_dialog("Jogos", "applications-games"))
    main.win.set_focus(main.action_buttons[1])          # a linha em uso fica cinza
    camera.pump(150)
    camera.snap("config-linha-em-uso", main.apps_section)
    main.win.set_state_flags(Gtk.StateFlags.BACKDROP, False)
    camera.pump(150)
    camera.snap("config-segundo-plano", main.win)
    main.win.unset_state_flags(Gtk.StateFlags.BACKDROP)

    main.default_combo.show_options()
    camera.pump(300)
    camera.snap("config-menu", main.default_combo.popover)
    option = main.default_combo.option_buttons[0]
    if camera.is_mine():
        camera.shoot_states("config-menu", main.win, [option])
    main.default_combo.popover.popdown()

    shoot("ajuda", main.build_help_dialog())
    shoot("iniciador", main.build_app_dialog(("Aplicativo", "/usr/bin/app", "--opcao"), {"shortcut_keys": [59]}))
    found = [{"name": name, "command": name.lower(), "arguments": ""} for name in ("Steam", "Lutris")]
    shoot("buscar-launchers", main.build_launcher_search(found))
    shoot("buscar-launchers-nenhum", main.build_launcher_search([]))
    icon = str(next((ROOT / "src/resources/icons").glob("*.svg")))
    programs = [(f"Programa {number:02}", icon) for number in range(14)]
    with mock.patch.object(icon_picker, "program_icon_files", lambda: programs):
        shoot("icones", icon_picker.IconPicker(main.win, icon))
    from system.system_setup import FIX, ITEMS, LOGIN, MISSING, READY, State
    from ui.common.setup_dialog import SetupDialog
    from ui.config.login_setup import LoginSetupDialog
    for name, items in (("preparar", dict.fromkeys(ITEMS, MISSING)), ("preparar-pronto", dict.fromkeys(ITEMS, READY)),
                        ("preparar-sem-gerenciador", {**dict.fromkeys(ITEMS, MISSING), FIX: READY})):
        state = State(items, None if name.endswith("gerenciador") else "apt", name.endswith("pronto"))
        shoot(name, SetupDialog(main.win, read_state=lambda state=state: state))
    shoot("tela-de-login", LoginSetupDialog(main.win, read_state=lambda: State({LOGIN: READY}, "apt", False)))
    shoot("teclado-virtual", OnScreenKeyboard(main.win, Gtk.Entry(text="texto")))
    for page in ("gamepad", "keyboard"):
        shoot(f"remapear-{page}", main.build_remap_dialog(page))

    buttons = main.build_mouse_buttons()
    shoot("modo-mouse-funcao-teclas", main.build_mouse_action(buttons, 318, buttons.actions[318]))
    shoot("modo-mouse-funcao-enter", main.build_mouse_action(buttons, 308, buttons.actions[308]))
    shoot("modo-mouse-arquivo", FilePicker(buttons, "Escolher script", ROOT / "tools"))
    shoot("modo-mouse-funcao-comando", main.build_mouse_action(buttons, 304, Action("command", "~/script.sh")))
    shoot("modo-mouse-programa", main.build_mouse_rule(buttons, buttons.rules[0]))
    shoot("modo-mouse-botoes", buttons)

    with camera.shoot_running_dialogs("aviso-remover-controle"):
        main.confirm_remove_device("Controle A")
    main.save_error = "Não foi possível salvar."
    with camera.shoot_running_dialogs("aviso-nao-salvo"):
        main.warn_not_saved()
    main.prepare_remap_dialog()
    with camera.shoot_running_dialogs("captura-botao"):
        main._begin_button_capture("confirm")
    with camera.shoot_running_dialogs("captura-tecla"):
        main._begin_keyboard_capture("confirm")
    gui_support.pump(50)


def shoot_screens_tab(camera, dialog):
    """A aba Tela e som com duas telas inventadas, e "Manter?", que toma o lugar dela."""
    from display_support import FakeDisplayService, laptop, laptop_only, place, state, tv
    from modules import lgtv
    from system import sound
    from system.displays import guard
    from ui.launcher import screens
    service = FakeDisplayService(laptop_only(tv()), profiles=[])
    with mock.patch.object(screens, "DisplayService", lambda _call_soon: service):
        dialog.show_screen(next(each for each in dialog.screens if each.id == "levels"))
    camera.pump(600)                                    # a leitura do brilho e do som
    camera.shoot("launcher-tela-e-som", dialog.window)
    dialog.level_chosen = "modes"
    dialog.move_toward("right")
    camera.pump(300)
    camera.shoot("launcher-tela-e-som-tv", dialog.window)
    dialog.level_chosen = "modes"
    dialog.move_toward("right")
    dialog.level_chosen = "apply"
    dialog._mark_level()
    camera.pump(300)
    camera.shoot("launcher-tela-e-som-estender", dialog.window)
    dialog.perform("open-selected")
    service.trials[-1].on_event(guard.APPLIED, "")
    with mock.patch("ui.launcher.screens.countdown_text", lambda _ends: "Sem resposta, as telas voltam sozinhas em 15 s."):
        camera.pump(600)
        camera.shoot("launcher-manter-telas", dialog.window)
    dialog.answer_question(False)
    camera.pump(400)
    # Com a TV LG pareada e as duas telas acesas: a luz de cada uma.
    both = state(laptop(), tv("3840x2160@60.0"), layout=[place("eDP-1-1", "1920x1080@144.0"), place("HDMI-0", "3840x2160@60.0", x=1920, primary=False)])
    with mock.patch.object(lgtv.MODULE, "known", lambda: lgtv.Tv("192.0.2.1", "")), \
            mock.patch.object(dialog.tv_levels, "read", lambda _monitor: {"tv-light": 96, "tv-volume": sound.Level(21, False)}):
        service.state = both
        service.refresh()
        dialog.apply_levels({"brightness": 80, "volume": sound.Level(60, False), "tv-light": 96, "tv-volume": sound.Level(21, False)})
        camera.pump(300)
        camera.shoot("launcher-tela-e-som-lg-fechada", dialog.window)
        for arrow in ("more-light", "more-sound"):
            dialog.toggle_more(arrow)
        camera.pump(300)
        camera.shoot("launcher-tela-e-som-lg", dialog.window)
    dialog.handle_back()
    camera.pump(300)


def shoot_windows(camera, dialog):
    """As telas de janelas, com janelas de mentira: nenhum programa é aberto nem mexido."""
    from system.window_control import OpenWindow
    fake = [OpenWindow(1, "Firefox", "firefox", "Notícias — Mozilla Firefox", 0, maximized=True),
            OpenWindow(2, "Steam", "steam", "Steam", 0), OpenWindow(3, "Nemo", "nemo", "Downloads", 1),
            OpenWindow(4, "Xed", "xed", "*lista de compras com um nome bem comprido, que não cabe inteiro na linha da "
                       "janela e termina em reticências.txt", 0),
            *(OpenWindow(5 + index, "Gnome-terminal", "terminal", f"Terminal {index + 1}", 0, minimized=True)
              for index in range(3))]
    answers = {"windows": fake, "current_desktop": 0, "frame": (100, 100, 800, 600)}
    dialog._ask_windows = lambda name, *_arguments: answers.get(name)
    dialog.show_screen(next(each for each in dialog.screens if each.id == "windows"))
    camera.pump(300)
    dialog.close_selected_window()
    dialog.move_in_windows("down")
    camera.pump(200)
    camera.shoot("launcher-janelas", dialog.window)
    dialog.open_window_actions()
    camera.pump(700)
    camera.shoot("launcher-janela-acoes", dialog.window)
    dialog.selected_action = "right"
    dialog._mark_action()
    camera.pump(200)
    camera.shoot("launcher-janela-posicoes", dialog.window)
    dialog.do_window_action("adjust")
    camera.pump(1200)
    camera.shoot("launcher-janela-ajuste", dialog.window)
    dialog.finish_adjust(undo=True)
    camera.pump(1200)
    answers["windows"] = []
    dialog._refresh_windows()
    camera.pump(200)
    camera.shoot("launcher-janelas-nenhuma", dialog.window)
    dialog.handle_back()
    camera.pump(300)


def capture_launcher(camera):
    import monitor_main
    from config import schema
    from launcher import app_actions
    from system import brightness, mouse_mode, sound
    from ui.launcher import usage, window as launcher_window
    from usage_support import FULL, FixedUsage, fake_windows
    monitor_main.initialize_runtime_dependencies()
    Dialog = launcher_window.ControllerDialog
    Dialog.refresh_running_apps = lambda self, *_args: False          # nada do sistema real entra na imagem
    brightness.read, sound.read = lambda: 80, lambda: sound.Level(60, False)
    data = sample_data()
    data["applications"] = [{"name": name, "command": "/bin/true", "arguments": ""}
                            for name in ("Um", "Dois", "Três", "Quatro")]

    def opened(config, mode):
        dialog = Dialog(None, config, initial_input_mode=mode)
        dialog.show()
        camera.pump(1500)                               # as animações de entrada terminam
        return dialog

    categories = [{"id": "g", "name": "Jogos", "icon": "applications-games"}, {"id": "v", "name": "Vídeos", "icon": ""}]
    apps = [{**app, "tab": ("", "", "g", "v")[index]} for index, app in enumerate(data["applications"])]
    tabbed = opened({**data, "applications": apps, "launcher_tabs": categories}, "gamepad")
    camera.shoot("launcher-categorias", tabbed.window)
    tabbed.move_toward("up")
    tabbed.move_toward("right")
    camera.pump(600)
    camera.shoot("launcher-categoria-escolhida", tabbed.window)
    tabbed.ask_category(mock.Mock())
    tabbed.program_to_add.name = "Programa"
    camera.pump(900)
    camera.shoot("launcher-em-qual-categoria", tabbed.window)
    tabbed.close()
    camera.pump(300)
    empty = opened(schema.defaults(), "keyboard")
    camera.shoot("launcher-vazio", empty.window)
    empty.close()
    camera.pump(300)
    dialog = opened(data, "gamepad")
    camera.shoot("launcher", dialog.window)
    running = dialog.app_buttons[1].get_style_context()
    running.add_class("running")
    for state, text in ((None, None), ("closing", "Fechando app..."), ("closed", "Encerrado")):
        dialog.set_card_status(1, text, state)
        camera.pump(500)
        camera.shoot(f"launcher-cartao-{state or 'em-execucao'}", dialog.window)
    dialog.set_card_status(1)
    running.remove_class("running")
    dialog.focus_target = "settings"
    dialog.update_picker_selection()
    camera.pump(900)
    camera.shoot("launcher-engrenagem", dialog.window)
    mouse_mode.publish("/dev/input/event-falso")        # modo mouse ligado, com o controle de quem o ligou
    dialog.device_path = "/dev/input/event-falso"
    dialog.focus_target = "mouse"
    dialog.show_mouse_mode_state()
    dialog.update_picker_selection()
    camera.pump(300)
    camera.shoot("launcher-modo-mouse", dialog.window)
    mouse_mode.publish("")
    dialog.device_path = None
    dialog.open_power_menu()
    camera.pump(1200)
    camera.shoot("launcher-energia", dialog.window)
    dialog.choose_power(2)
    camera.pump(1200)
    camera.shoot("launcher-energia-confirmar", dialog.window)
    dialog.back_to_picker()
    camera.pump(600)
    from launcher import catalog
    from ui.launcher import programs
    found = [catalog.Program(name, catalog.quick_menu_app(name, f"/bin/{name}"), "applications-other")
             for name in ("Um", *(f"Programa {number:02}" for number in range(1, 30)))]
    found[0].app["command"] = "/bin/true"
    categories = [catalog.Category(key, name, icon, found[start::4]) for start, (key, name, icon) in enumerate((
        ("Games", "Jogos", "applications-games"), ("Internet", "Internet", "applications-internet"),
        ("Multimedia", "Multimídia", "applications-multimedia"), ("Preferences", "Preferências", "preferences-desktop")))]
    with mock.patch.object(programs, "read_menu", lambda: catalog.arrange(categories, found)):
        dialog.show_screen(next(each for each in dialog.screens if each.id == "programs"))
        camera.pump(600)
    camera.shoot("launcher-todos", dialog.window)
    for _step in range(3):
        dialog.move_toward("right")
    dialog.move_toward("down")
    camera.pump(600)
    camera.shoot("launcher-todos-categoria", dialog.window)
    dialog.handle_back()
    camera.pump(300)
    shoot_screens_tab(camera, dialog)
    shoot_windows(camera, dialog)
    with mock.patch.object(usage, "UsageSampler", FixedUsage):          # números fixos, e não os desta máquina
        fake_windows(dialog)
        dialog.show_screen(next(each for each in dialog.screens if each.id == "usage"))
        for step in range(40):                      # um minuto inventado, para os gráficos
            dialog.usage_view.show_usage(replace(FULL, cpu=replace(FULL.cpu, percent=23.4 + 15 * math.sin(step / 3)),
                                                 network=replace(FULL.network, incoming=1e6 * (1 + math.sin(step / 5)))))
        dialog.usage_view.show_usage(FULL)
        camera.pump(600)
        camera.shoot("launcher-uso", dialog.window)
        dialog.usage_action("edit")
        camera.pump(600)
        camera.shoot("launcher-uso-detalhado", dialog.window)
        dialog.usage_action("confirm")
        dialog.usage_refused = frozenset(("firefox",))
        dialog._show_programs()
        camera.pump(600)
        camera.shoot("launcher-uso-programas", dialog.window)
        dialog.usage_action("back")
        dialog.handle_back()
    camera.pump(300)
    dialog.current_app = dialog.apps[0]
    dialog.render_confirmation()
    camera.pump(1200)
    camera.shoot("launcher-confirmar-sim", dialog.window)
    dialog.selection = 1
    dialog.update_confirmation_selection()
    camera.pump(300)
    camera.shoot("launcher-confirmar-nao", dialog.window)
    with mock.patch.object(app_actions, "launch", side_effect=OSError("arquivo ausente")), \
            camera.shoot_running_dialogs("launcher-aviso-erro"):
        dialog.launch()
    dialog.close()


def capture_program(program, folder, theme, part):
    sys.path[:0] = [str(ROOT / "tests" / "support"), str(ROOT / "src")]
    import gui_support
    home = gui_support.bootstrap()
    os.environ.update(XDG_DATA_HOME=str(home / "data"), XDG_STATE_HOME=str(home / "state"),
                      XDG_CACHE_HOME=str(home / "cache"))
    import app_info
    app_info.APP_VERSION = "0"                          # mudar de versão não é mudar de aparência
    from ui.gtk import Gtk
    settings = Gtk.Settings.get_default()
    for name, value in (("gtk-theme-name", theme), ("gtk-font-name", FONT), ("gtk-enable-animations", False),
                        ("gtk-cursor-blink", False)):
        settings.set_property(name, value)
    camera = Camera(folder, part, PARTS[program])
    {"config": capture_config, "launcher": capture_launcher}[program](camera)
    text = json.dumps(camera.measures, ensure_ascii=False, indent=1)
    (folder / f"{program}-{part}.json").write_text(text, encoding="utf-8")


def capture(folder, theme, programs=PROGRAMS, language=LANGUAGE):
    folder.mkdir(parents=True, exist_ok=True)
    if any(folder.iterdir()):
        sys.exit(f"A pasta {folder} não está vazia: escolha outra, para não misturar coleções.")
    sys.path.insert(0, str(ROOT / "tools"))
    import translations
    with tempfile.TemporaryDirectory(prefix="fastpad-locale-") as locale:
        translations.compile_all(Path(locale))
        env = dict(os.environ, CANBERRA_DRIVER="null", LANGUAGE=language, FASTPAD_LOCALE_DIR=locale)
        running = [subprocess.Popen([sys.executable, __file__, "_program", program, str(folder), "--theme", theme,
                                     "--part", str(part)], env=env)
                   for program in programs for part in range(PARTS[program])]       # cada um no seu Xvfb
        if any([process.wait() for process in running]):
            sys.exit("A captura falhou: a coleção está incompleta.")
    print(f"{len(list(folder.glob('*.png')))} imagens em {folder}")


# --- comparação e resumo -----------------------------------------------------------------------------------
def read_measures(folder):
    screens = {}
    for path in sorted(folder.glob("*.json")):
        screens.update(json.loads(path.read_text(encoding="utf-8")))
    return screens


def image_difference(before, after):
    """None se iguais; senão, o que mudou em texto."""
    import cairo
    one, two = (cairo.ImageSurface.create_from_png(str(path)) for path in (before, after))
    sizes = [(image.get_width(), image.get_height()) for image in (one, two)]
    if sizes[0] != sizes[1]:
        return "tamanho {}x{} -> {}x{}".format(*sizes[0], *sizes[1])
    first, second = bytes(one.get_data()), bytes(two.get_data())
    if first == second:
        return None
    stride = one.get_stride()
    points = [(n % stride // 4, n // stride) for n in range(0, len(first), 4) if first[n:n + 4] != second[n:n + 4]]
    columns, lines = zip(*points)
    return (f"{len(points)} pontos ({100 * len(points) / (sizes[0][0] * sizes[0][1]):.2f}%), "
            f"de ({min(columns)}, {min(lines)}) a ({max(columns)}, {max(lines)})")


def compare(before, after):
    """Lista de diferenças entre duas coleções; vazia se nada mudou."""
    found = []
    names = [{path.name for path in folder.glob("*.png")} for folder in (before, after)]
    if not names[0] or not names[1]:
        sys.exit("Uma das pastas não tem imagens.")
    found += [f"{name}: só em uma das coleções" for name in sorted(names[0] ^ names[1])]
    for name in sorted(names[0] & names[1]):
        difference = image_difference(before / name, after / name)
        if difference:
            found.append(f"{name}: {difference}")
    old, new = read_measures(before), read_measures(after)
    for screen in sorted(old.keys() | new.keys()):
        lists = old.get(screen, []), new.get(screen, [])
        if len(lists[0]) != len(lists[1]):
            found.append(f"{screen}: {len(lists[0])} itens -> {len(lists[1])}")
        for number, (one, two) in enumerate(zip(*lists)):
            for state in sorted(one["estados"].keys() | two["estados"].keys()):
                a, b = one["estados"].get(state, {}), two["estados"].get(state, {})
                found += [f"{screen}, item {number} ({one['tipo']}), {state}: {key} {a.get(key)} -> {b.get(key)}"
                          for key in sorted(a.keys() | b.keys()) if a.get(key) != b.get(key)]
    return found


def kinds(folder):
    """Uma linha por tipo de item e aparência em repouso, com o que muda em cada estado."""
    columns = ("texto", "fundo", "borda", "espessura", "canto", "margem interna", "altura mínima")
    seen = {}
    for screen, items in read_measures(folder).items():
        for item in items:
            for state, style in item["estados"].items():
                key = (item["tipo"], state, tuple(style[name] for name in columns))
                seen.setdefault(key, []).append(screen)
    lines = ["| Tipo | Estado | " + " | ".join(columns) + " | Telas |", "|---" * (len(columns) + 3) + "|"]
    for (kind, state, values), screens in sorted(seen.items(), key=lambda pair: (pair[0][0], STATES.index(pair[0][1]))):
        lines.append(f"| `{kind}` | {state} | " + " | ".join(map(str, values))
                     + f" | {', '.join(dict.fromkeys(screens))} |")
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    one = commands.add_parser("capture", help="fotografa as telas")
    one.add_argument("folder", type=Path)
    one.add_argument("--theme", default=THEME, help=f"tema do GTK (padrão: {THEME})")
    one.add_argument("--language", default=LANGUAGE, help=f"idioma das telas (padrão: {LANGUAGE}; en: sem tradução)")
    two = commands.add_parser("compare", help="compara duas coleções")
    two.add_argument("before", type=Path)
    two.add_argument("after", type=Path)
    three = commands.add_parser("kinds", help="resume as medidas por tipo de item")
    three.add_argument("folder", type=Path)
    inner = commands.add_parser("_program")
    inner.add_argument("program", choices=PROGRAMS)
    inner.add_argument("folder", type=Path)
    inner.add_argument("--theme", default=THEME)
    inner.add_argument("--part", type=int, default=0)
    args = parser.parse_args()
    if args.command == "capture":
        capture(args.folder.resolve(), args.theme, language=args.language)
    elif args.command == "_program":
        capture_program(args.program, args.folder, args.theme, args.part)
    elif args.command == "kinds":
        print(kinds(args.folder))
    else:
        found = compare(args.before, args.after)
        print("\n".join(found) if found else "Nenhuma diferença.")
        return 1 if found else 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
