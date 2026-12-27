"""Beta.9: a navegação segue a disposição dos itens em qualquer janela, sem a tela declarar nada."""
import random
import time
import unittest
from unittest import mock

import tempfile
from pathlib import Path

import cairo

import gui_support

HOME = gui_support.bootstrap()

import setup_support  # noqa: E402

from bluetooth_support import FakeBluetoothTransport, isolated_service  # noqa: E402
from config_support import sample_config  # noqa: E402
from display_support import FakeDisplayService, FakeTvService, laptop_only, tv  # noqa: E402
from system.displays.autorandr import Profile  # noqa: E402
from input.mouse import Action  # noqa: E402
from input.spatial import DIRECTIONS, Rect  # noqa: E402
from system.system_setup import LOGIN  # noqa: E402
from spatial_support import complaint, in_rows, reachable, scattered  # noqa: E402
from ui.common.focus_navigator import FocusNavigator, read_layout  # noqa: E402
from ui.config import devices_section, displays_section, icon_picker  # noqa: E402
from ui.config import window as cg  # noqa: E402
from ui.config.file_picker import FilePicker  # noqa: E402
from ui.config.onscreen_keyboard import OnScreenKeyboard  # noqa: E402
from ui.gtk import Gdk, Gtk  # noqa: E402

cg.find_gamepad = lambda path=None: None
PLAIN = b".sorteada button, .sorteada entry { min-width: 0; min-height: 0; padding: 0; border: 0; margin: 0; }"


class Sorteada(unittest.TestCase):
    """Janela com itens em disposição aleatória (semente fixa), conferida pela posição real de cada um."""

    def setUp(self):
        provider = Gtk.CssProvider()
        provider.load_from_data(PLAIN)
        Gtk.StyleContext.add_provider_for_screen(
            Gdk.Screen.get_default(), provider, Gtk.STYLE_PROVIDER_PRIORITY_USER + 1)
        self.addCleanup(Gtk.StyleContext.remove_provider_for_screen, Gdk.Screen.get_default(), provider)

    def fill(self, rng, rects):
        """(área com os itens, {item: chave}); alguns itens ficam escondidos ou desativados, fora da navegação."""
        place, items = Gtk.Fixed(), {}
        for key, rect in rects.items():
            item = rng.choice((Gtk.Button, Gtk.Entry, Gtk.ToggleButton))()
            if isinstance(item, Gtk.Entry):
                item.set_width_chars(0)
            item.set_size_request(int(rect.width), int(rect.height))
            place.put(item, int(rect.x), int(rect.y))
            out = rng.random() < 0.1
            if out and rng.random() < 0.5:
                item.set_no_show_all(True)
            elif out:
                item.set_sensitive(False)
            else:
                items[item] = key
        return place, items

    def show(self, content):
        window = Gtk.Window()
        self.addCleanup(window.destroy)
        window.get_style_context().add_class("sorteada")
        window.add(content)
        window.show_all()
        gui_support.wait_shown(window)
        return window

    def places(self, items, content):
        return {item: Rect(*item.translate_coordinates(content, 0, 0),
                           item.get_allocated_width(), item.get_allocated_height()) for item in items}

    def step(self, window, item, direction):
        """Um passo a partir de `item`; None se o foco não saiu dele."""
        item.grab_focus()
        FocusNavigator(lambda target, _row: target.grab_focus()).move(window, direction)
        focus = window.get_focus()
        return None if focus is item else focus

    def test_itens_espalhados(self):
        for seed in range(25):
            rng = random.Random(seed)
            content, items = self.fill(rng, scattered(rng, 5 + seed % 15))
            window = self.show(content)
            places = self.places(items, content)
            for item, key in items.items():
                for direction in DIRECTIONS:
                    target = self.step(window, item, direction)
                    self.assertIsNone(complaint(places, item, direction, target),
                                      f"semente {seed}: {key} {direction} -> {items.get(target)}")

    def test_linhas_com_uma_parte_que_rola_no_meio(self):
        for seed in range(15):
            rng = random.Random(seed)
            content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
            parts = [self.fill(rng, in_rows(rng, rows)) for rows in (2, 10, 2)]
            scroller = Gtk.ScrolledWindow()
            scroller.set_size_request(1200, 150)
            scroller.add(parts[1][0])
            for part in (parts[0][0], scroller, parts[2][0]):
                content.pack_start(part, False, False, 0)
            window = self.show(content)
            bar = scroller.get_vadjustment()
            bar.set_value(rng.uniform(0, bar.get_upper() - bar.get_page_size()))
            gui_support.pump(20)
            every = {item for _part, items in parts for item in items}
            for number, (part, items) in enumerate(parts):
                places = self.places(items, part)
                for item, key in items.items():
                    for direction in DIRECTIONS:
                        target = self.step(window, item, direction)
                        where = f"semente {seed}: parte {number}, {key} {direction}"
                        if target is None or target in items:
                            wrong = complaint(places, item, direction, target)
                            if not (target is None and direction in ("up", "down")):
                                self.assertIsNone(wrong, where)
                            else:       # parar só vale nas pontas da janela
                                self.assertIsNone(wrong, where)
                                self.assertEqual(number, 0 if direction == "up" else 2, where)
                        else:
                            self.assertIsNone(complaint(places, item, direction, None), where + " saiu cedo demais")
                            self.assertIn(target, parts[number + (1 if direction == "down" else -1)][1], where)
            start = next(iter(parts[0][1]))
            self.assertEqual(reachable(start, lambda item, way: self.step(window, item, way)), every, seed)

    def test_janela_vazia_e_sem_foco(self):
        window = self.show(Gtk.Box())
        FocusNavigator(self.fail).move(window, "down")
        content, items = self.fill(random.Random(3), in_rows(random.Random(3), 3))
        window = self.show(content)
        window.set_focus(None)
        FocusNavigator(lambda target, _row: target.grab_focus()).move(window, "up")
        self.assertIn(window.get_focus(), items, "sem foco, o primeiro movimento só escolhe por onde começar")


class Telas(unittest.TestCase):
    """As telas do programa: tudo é alcançável e o caminho conhecido não muda."""

    def setUp(self):
        devices_section.scan_connected_gamepads = lambda: []
        gui_support.write_config(HOME, {**sample_config(), "launcher_tabs": [{"id": "g", "name": "Jogos"}]})
        self.e = cg.Editor()
        self.addCleanup(self.e.win.destroy)
        self.e.win.resize(1040, 760)
        gui_support.wait_shown(self.e.win)

    def use(self, window):
        self.addCleanup(window.destroy)
        window.show_all()
        gui_support.wait_shown(window)
        return window

    def picture(self, item):
        width, height = item.get_allocated_width(), item.get_allocated_height()
        surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, width, height)
        item.draw(cairo.Context(surface))
        surface.flush()
        data = bytes(surface.get_data())
        return [data[n:n + 4] for n in range(0, len(data), 4)]

    def assert_focus_shows(self, window, items):
        """O item com o foco tem de ser desenhado de outro jeito (ao menos 1% dos pontos, o de uma borda fina)."""
        settings = Gtk.Settings.get_default()
        settings.set_property("gtk-enable-animations", False)       # mede o resultado, não o meio da transição
        self.addCleanup(settings.reset_property, "gtk-enable-animations")
        invisible = []
        for item in items:
            window.set_focus(None)
            # o ponteiro parado do Xvfb pode estar sobre o item, e passar o mouse tem a mesma aparência do foco
            item.unset_state_flags(Gtk.StateFlags.FOCUSED | Gtk.StateFlags.PRELIGHT)
            gui_support.pump(40)
            before = self.picture(item)
            self.e._focus(item, select_tree=True, row_index=0)
            item.set_state_flags(Gtk.StateFlags.FOCUSED, False)     # sem gerenciador de janelas no Xvfb
            gui_support.pump(40)
            changed = sum(a != b for a, b in zip(before, self.picture(item))) / len(before)
            if changed < 0.01:
                name = item.get_label() if isinstance(item, Gtk.Button) else ""
                invisible.append(f"{type(item).__name__} {name or ''} {changed:.3f}")
        self.assertEqual(invisible, [], "itens sem destaque de foco")

    def assert_all_reachable(self, window):
        items = read_layout(window)[0]
        self.assert_focus_shows(window, list(items)[:60])
        self.assertGreater(len(items), 1)
        found = reachable(next(iter(items)), lambda item, way: FocusNavigator.neighbor(window, item, way))
        self.assertEqual(set(items) - found, set())
        return items

    def test_janela_principal(self):
        self.assert_all_reachable(self.e.win)

    def test_remapear(self):
        for page in ("gamepad", "keyboard"):
            self.assert_all_reachable(self.use(self.e.build_remap_dialog(page)))

    def test_modo_mouse(self):
        dialog = self.use(self.e.build_mouse_buttons())
        self.assertGreater(len(self.assert_all_reachable(dialog)), len(dialog.rows))
        for action in (None, Action("keys", (28,)), Action("keys", (29, 49)), Action("command", "a.sh")):
            self.assert_all_reachable(self.use(self.e.build_mouse_action(dialog, 304, action)))
        self.assert_all_reachable(self.use(FilePicker(dialog, "Script", Path.home())))
        for rule in (None, dialog.rules[0]):
            opened = self.use(self.e.build_mouse_rule(dialog, rule))
            self.assertGreater(len(self.assert_all_reachable(opened)), len(opened.rows) + 2)

    def test_configurar_iniciador(self):
        self.assert_all_reachable(self.use(self.e.build_app_dialog(("App", "app", ""), {})))

    def test_categorias_do_menu_rapido(self):
        dialog = self.use(self.e.build_category_dialog("Jogos", "alarm"))
        items = self.assert_all_reachable(dialog)
        for item in (dialog.name_field, *dialog.icon_buttons.values(), *dialog.buttons):
            self.assertIn(item, items)
        opened = self.use(self.e.build_app_dialog(("App", "app", ""), {}))
        self.assertIn(opened.app_dialog_parts["category"], self.assert_all_reachable(opened))

    def test_buscar_launchers(self):
        found = [{"name": name, "command": name.lower(), "arguments": ""} for name in ("Steam", "Lutris")]
        self.assert_all_reachable(self.use(self.e.build_launcher_search(found)))

    def test_teclado_virtual(self):
        self.assert_all_reachable(self.use(OnScreenKeyboard(self.e.win, Gtk.Entry())))

    def test_preparar_o_sistema(self):
        with mock.patch.dict("os.environ", FASTPAD_SYSTEM_ROOT=str(setup_support.bare_system(HOME / "falta"))):
            self.assertGreaterEqual(len(self.assert_all_reachable(self.use(
                self.e.build_system_setup(only=(LOGIN,))))), 4)     # as três escolhas e Fechar
            dialog = self.e.build_system_setup()
            dialog.command_label.set_text("comando")
            dialog.fallback.show()
            dialog.undo_button.show()
            items = self.assert_all_reachable(self.use(dialog))
        for item in (*dialog.checks.values(), dialog.undo_button, dialog.copy_button, *dialog.buttons):
            self.assertIn(item, items)

    def test_avisos_do_que_falta(self):
        with mock.patch.dict("os.environ", FASTPAD_SYSTEM_ROOT=str(setup_support.bare_system(HOME / "falta"))):
            self.e.refresh_setup_state()
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        service = isolated_service(FakeBluetoothTransport(), Path(folder.name))
        for dialog, button in (
                (self.e.build_bluetooth_dialog(service), lambda opened: opened.bluez_notice.button),
                (self.e.build_remap_dialog("keyboard"), lambda _opened: self.e.remap_shortcut_notice.button)):
            items = self.assert_all_reachable(self.use(dialog))
            self.assertIn(button(dialog), items)

    def test_bluetooth(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        transport = FakeBluetoothTransport(devices=[
            FakeBluetoothTransport.make_device("0A:1B:2C:3D:4E:5F", "DualSense", icon="input-gaming", paired=True),
            FakeBluetoothTransport.make_device("AA:BB:CC:DD:EE:10", "Fone", icon="audio-headset")])
        dialog = self.use(self.e.build_bluetooth_dialog(isolated_service(transport, Path(folder.name))))
        items = self.assert_all_reachable(dialog)
        for item in (dialog.power_check, dialog.scan_button, dialog.filter_dropdown, dialog.table,
                     dialog.connect_button, dialog.disconnect_button, dialog.forget_button, dialog.auto_reconnect_switch,
                     dialog.ssp_switch,
                     *dialog.buttons):
            self.assertIn(item, items)

    def test_monitores(self):
        service = FakeDisplayService(laptop_only(tv()), profiles=[Profile("notebook", True, True)])
        lg = FakeTvService(paired=True)
        with mock.patch.object(displays_section, "DisplayService", lambda _call_soon: service), \
                mock.patch.object(displays_section, "TvService", lambda _call_soon: lg):
            page = cg.Editor()
        self.addCleanup(page.win.destroy)
        gui_support.wait_shown(page.win)
        section = page.displays_section
        items, automation = self.assert_all_reachable(page.win), section.automation
        for item in (section.tv.pair_button, section.tv.input_dropdown, section.tv.switch, automation.event_dropdown,
                     automation.script_field, automation.browse_button, section.scale_switch, section.scale_info):
            self.assertIn(item, items)
        self.assertNotIn(automation.unload_button, items)

    def test_grade_de_icones_grande_sem_demora(self):
        """600 programas: um passo não pode ser percebido. O limite folgado é para a máquina carregada."""
        programs = [(f"Programa {n:03}", "") for n in range(600)]
        with mock.patch.object(icon_picker, "program_icon_files", lambda: programs):
            picker = self.use(icon_picker.IconPicker(self.e.win, ""))
            gui_support.pump_until(lambda: len(read_layout(picker)[0]) > 600, 1500)
        self.assertGreater(len(read_layout(picker)[0]), 600)
        picker.cells[300].grab_focus()
        navigator, times = FocusNavigator(lambda target, _row: target.grab_focus()), []
        for direction in ("down", "right", "up", "left") * 5:
            started = time.perf_counter()
            navigator.move(picker, direction)
            times.append(time.perf_counter() - started)
        print(f"grade: mediana {sorted(times)[10] * 1000:.1f} ms, pior {max(times) * 1000:.1f} ms")
        self.assertIs(picker.get_focus(), picker.cells[300])
        self.assertLess(sorted(times)[10], 0.05)

    def names(self):
        e = self.e
        return {"ajuda": e.help_button, "apps": e.view, **{f"app{n}": b for n, b in enumerate(e.action_buttons)}, "inicial": e.default_combo,
                **{f"olho{n}": row.eye for n, row in enumerate(e.category_table.rows)}, "editar": e.category_table.rows[1].edit,
                "tirar": e.category_table.rows[1].remove, "mais": e.category_table.add_button,
                **{f"opção{n}": b for n, b in enumerate(e.behavior_widgets)}, "logs": e.open_logs_button, "preparar": e.system_setup_button,
                "idioma": e.language_combo,
                "tocar": e.sounds_enabled, "volume": e.sounds_volume,
                "bloqueio": e.lock_screen, "fundo": e.background_button,
                "controles": e.device_view, "remover": e.remove_device_button, "bluetooth": e.bluetooth_button,
                "funcoes": e.mouse_buttons_button, "combinacao": e.mouse_combo_button, "ponteiro": e.mouse_pointer_speed,
                "rolagem": e.mouse_scroll_speed, "remapear": e.remap_button,
                **e.button_action_key_labels, "sair": e.close_button, "abrir": e.save_button}

    # item: cima, baixo, esquerda, direita ("" = fica). Medido na beta.8, com a navegação escrita à mão; a Ajuda
    # entrou depois: até a beta.9 só o mouse a alcançava.
    MAP = """
        ajuda              ""                 apps               ""        ""
        app0               apps               olho0              ""        app1
        app1               apps               olho0              app0      app2
        app2               apps               olho0              app1      inicial
        inicial            apps               olho0              app2      ""
        olho0              app0               olho1              ""        ""
        olho1              olho0              mais               ""        editar
        editar             olho0              mais               olho1     tirar
        tirar              olho0              mais               editar    ""
        mais               olho1              idioma             ""        ""
        idioma             mais               opção0             ""        ""
        opção0             idioma             opção1             ""        ""
        opção1             opção0             opção2             ""        ""
        opção2             opção1             opção3             ""        ""
        opção3             opção2             logs               ""        ""
        logs               opção3             tocar              ""        preparar
        preparar           opção3             tocar              logs      ""
        tocar              logs               volume             ""        ""
        volume             tocar              bloqueio           ""        ""
        bloqueio           volume             fundo              ""        ""
        fundo              bloqueio           controles          ""        ""
        controles          fundo              remover            remover   remover
        remover            controles          funcoes            ""        bluetooth
        bluetooth          controles          funcoes            remover   ""
        funcoes            bluetooth          combinacao         ""        ""
        combinacao         funcoes            ponteiro           ""        ""
        ponteiro           combinacao         rolagem            ""        ""
        rolagem            ponteiro           remapear           ""        ""
        remapear           rolagem            dpad_up            ""        ""
        dpad_up            remapear           dpad_down          back      confirm
        back               remapear           dpad_left          ""        dpad_up
        confirm            remapear           dpad_right         dpad_up   ""
        dpad_left          back               close              ""        dpad_down
        dpad_down          dpad_up            edit               dpad_left dpad_right
        dpad_right         confirm            select             dpad_down ""
        close              dpad_left          launcher_shortcut  ""        edit
        edit               dpad_down          launcher_shortcut  close     select
        select             dpad_right         launcher_shortcut  edit      ""
        launcher_shortcut  close              sair               ""        ""
        sair               launcher_shortcut  ""                 ""        abrir
        abrir              launcher_shortcut  ""                 sair      ""
    """

    def test_mapa_da_janela_principal(self):
        names = self.names()
        for line in self.MAP.split("\n"):
            if not line.strip():
                continue
            name, *targets = line.split()
            for direction, target in zip(DIRECTIONS, targets):
                self.e.focus_navigator.trail.steps = []
                self.e._focus(names[name])
                self.e.navigate_focus(direction)
                expected = names[name if target == '""' else target]
                self.assertIs(gui_support.focused_in(self.e.win, [expected]), expected, f"{name} {direction}")

    def test_ajuda_pelo_controle(self):
        """Da última linha da tabela, subir até a Ajuda e abri-la com o botão A; a página rola até ela."""
        e = self.e
        bar = e.settings_scroll.get_vadjustment()
        e._focus(e.view, select_tree=True, row_index=len(e.store) - 1)
        bar.set_value(bar.get_upper())
        for _ in range(len(e.store)):
            e.navigate_focus("up")
        self.assertIs(e.win.get_focus(), e.help_button)
        gui_support.pump_until(lambda: bar.get_value() == bar.get_lower(), 600)
        self.assertEqual(bar.get_value(), bar.get_lower())
        opened = []
        e.help_button.connect("clicked", opened.append)
        with mock.patch.object(Gtk.Dialog, "run", lambda *_: Gtk.ResponseType.CLOSE):
            e.activate_focused()
        self.assertEqual(opened, [e.help_button])
        e.navigate_focus("down")
        self.assertIs(e.win.get_focus(), e.view)

    def test_voltar_refaz_o_caminho(self):
        e, names = self.e, self.names()
        for start, steps in (("inicial", (("down", "olho0"), ("up", "inicial"))),
                             ("mais", (("down", "idioma"), ("down", "opção0"), ("up", "idioma"), ("up", "mais")))):
            e._focus(names[start])
            for direction, expected in steps:
                e.navigate_focus(direction)
                self.assertIs(gui_support.focused_in(e.win, [names[expected]]), names[expected])

    def test_tabela_anda_por_dentro_antes_de_sair(self):
        e = self.e
        rows = len(e.store)
        self.assertGreater(rows, 1)
        e._focus(e.view, select_tree=True, row_index=0)
        for row in range(1, rows):
            e.navigate_focus("down")
            self.assertIs(e.win.get_focus(), e.view)
            self.assertEqual(e.view.get_cursor()[0].get_indices(), [row])
        e.navigate_focus("down")
        self.assertIs(e.win.get_focus(), e.action_buttons[0])
        e.navigate_focus("up")
        self.assertEqual(e.view.get_cursor()[0].get_indices(), [rows - 1], "volta pela última linha")
