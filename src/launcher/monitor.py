"""O serviço: acompanha controles e atalhos globais e abre o Launcher."""
from __future__ import annotations

import logging
import os
import select
import threading
import time
from pathlib import Path

import evdev
import pyudev
from evdev import ecodes

from config.store import STORE
from devices import catalog as device_catalog, key_reader
from devices.identity import (
    controller_fingerprint, device_uniq, input_driver, is_gamepad, legacy_fingerprint, udev_properties,
)
from devices.mouse_session import MouseSession
import i18n
from i18n import _
from input import app_shortcuts, keyboard as keyboard_mapping
from input.buttons import reference_code
from input.gamepad import normalize_pad_combo, pad_combo_pressed
from input.mouse import BRIGHTER, CLOSE_WINDOW, DARKER, MAXIMIZE, MINIMIZE, settings_for
from launcher import app_actions
from launcher.errors import StartupError
from launcher.rules import (
    autostart_device_ids, button_mapping_for_device, device_identity_in_use, drop_stale_pressed,
    global_shortcut_home_codes, global_shortcut_pressed, mouse_toggle_combo, rename_device_identity,
    shortcuts_to_await, should_trigger_autolaunch,
)
from paths import config_window_lock_path, mouse_request_path, prompt_lock_path
from system import brightness, login_files, mouse_mode, processes, user_tools, x11_windows
from system.displays.automation import DisplayAutomation
from system.displays.automation_rules import rules_from_json
from system.displays.tv_automation import TvAutomation, old_script_active
from system.instance import (
    RESTARTED_FOR_LANGUAGE, acquire_prompt_lock, config_window_is_open, lock_screen_is_shown, release_prompt_lock,
    replace_current_process,
)
from system.lock_service import LockService
from system.mouse_emitter import XTestEmitter
from system.x11_focus import WindowReader
from system.open_apps import OpenAppsTracker
from system.open_screen import RAISE_SIGNAL, lock_in_use, request_toggle
from system.sounds import PLAYER
from ui.gtk import Gio, GLib, Gtk
from ui.launcher.mouse_notice import show_mouse_notice
from ui.launcher.window import ControllerDialog

LOG = logging.getLogger("fastpad")
# Cada leitor de controle já dispara uma vez por aperto (precisa soltar para repetir). Este intervalo só descarta a
# duplicata do mesmo aperto chegando por outro caminho, em milissegundos; apertos de verdade, mesmo rápidos, levam mais
# de 0,3 s (no teste da beta.13, 0,4 s). Antes era 1,2 s e engolia o aperto seguinte ao que fechou a tela.
GLOBAL_SHORTCUT_DUPLICATE_SECONDS = 0.25
# Beta.15: o idioma escolhido nas configurações só vale para o que é traduzido depois; o serviço confere o gravado a
# cada tanto e, se mudou, se reexecuta (mesmo PID) assim que o Launcher dele não estiver aberto.
LANGUAGE_CHECK_SECONDS = 2
SCREENS_CHECK_SECONDS = 2          # a opção da tela de bloqueio, e o fundo e a foto da de login


class ControllerLauncher:
    """Monitor controller hotplug, global shortcuts and optional device rules."""

    last_app_shortcut = (None, 0.0)         # comando e hora do último aplicativo aberto pelo próprio atalho

    active_prompt = None                    # o Launcher aberto por este processo
    lock_service = None                     # a tela de bloqueio, um processo deste (ver check_screens)
    published = None                        # o que já foi copiado para a tela de login
    last_mouse_toggle = (None, 0.0)         # controle e hora da última combinação do modo mouse

    # Reiniciado pela troca de idioma: os controles já conectados não abrem o Launcher (ver check_language).
    restarted_for_language = False

    def __init__(self):
        # Lida e apagada já: os aplicativos abertos depois não a herdam.
        self.restarted_for_language = os.environ.pop(RESTARTED_FOR_LANGUAGE, None) is not None
        try:
            self.context = pyudev.Context()
            self.active_prompt = None
            self.recent_devices = {}
            self.watchers = {}
            self.global_key_watchers = {}
            self.device_fingerprints = {}
            self.fingerprint_nodes = {}
            self.open_apps = OpenAppsTracker(
                processes.application_process_pids, processes.application_family, processes.process_table)
            self.open_apps_stop = threading.Event()
            self.last_global_shortcut = 0.0
            monitor = pyudev.Monitor.from_netlink(self.context)
            monitor.filter_by(subsystem="input")
            self.observer = pyudev.MonitorObserver(
                monitor, callback=self.on_udev_event, name="fastpad-udev"
            )
        except Exception as exc:
            raise StartupError(_(
                "Could not prepare the controller connection monitor via udev. "
                "Check that systemd-udevd is running and that the python3-pyudev package is installed. "
                "Technical details: {error}"
            ).format(error=exc)) from exc

    def on_udev_event(self, device):
        try:
            self._process_udev_event(device)
        except Exception:
            LOG.exception("Error while processing a udev event; the monitor stays active")

    def _process_udev_event(self, device):
        devnode = device.device_node
        properties = dict(device.properties)
        action = getattr(device, "action", None)
        LOG.debug(
            "udev event: action=%s subsystem=%s node=%s props=%s",
            action, device.subsystem, devnode,
            {key: properties.get(key) for key in ("ID_INPUT_JOYSTICK", "ID_VENDOR", "ID_MODEL", "ID_PATH", "ID_SERIAL")},
        )
        if not devnode or not devnode.startswith("/dev/input/event"):
            return
        if action == "remove":
            GLib.idle_add(self.remove_gamepad, devnode, properties)
            GLib.idle_add(self.remove_global_key_device, devnode)
            return
        if action in ("add", "change"):     # "change": a permissão do teclado pode ter chegado agora (Preparar o sistema)
            GLib.idle_add(self.register_global_key_device, devnode)
        if action == "add":
            if properties.get("ID_INPUT_JOYSTICK") == "1":
                GLib.idle_add(self.register_gamepad, devnode, properties, False)

    @staticmethod
    def global_key_codes(config=None):
        """Teclas (evdev) que abrem o Launcher: a escolhida em Remapear."""
        return keyboard_mapping.global_hotkey_codes(config)

    def register_global_key_device(self, devnode):
        """Discover devices with usable keys dynamically; eventN is never hardcoded."""
        if not devnode or devnode in self.global_key_watchers:
            return GLib.SOURCE_REMOVE
        props = {}
        try: props = udev_properties(devnode, self.context)
        except Exception as exc: LOG.debug("HOTKEY discover udev-unavailable node=%s error=%s", devnode, exc)
        if not key_reader.may_have_keys(props):
            return GLib.SOURCE_REMOVE
        try:
            device = evdev.InputDevice(devnode); caps = device.capabilities()
            keys = set(caps.get(ecodes.EV_KEY, []))
            accepted = key_reader.accepts_device(keys, props)
            LOG.debug("HOTKEY discover node=%s name=%r accepted=%s id_input_keyboard=%s vendor=%s model=%s path=%s key_count=%d",
                devnode, device.name, accepted, props.get("ID_INPUT_KEYBOARD"), props.get("ID_VENDOR_ID"),
                props.get("ID_MODEL_ID"), props.get("ID_PATH"), len(keys))
            device.close()
        except (OSError, PermissionError, ValueError) as exc:
            LOG.warning("HOTKEY discover denied node=%s udev_name=%s keyboard=%s vendor=%s model=%s error=%s",
                devnode, props.get("NAME"), props.get("ID_INPUT_KEYBOARD"), props.get("ID_VENDOR_ID"), props.get("ID_MODEL_ID"), exc)
            return GLib.SOURCE_REMOVE
        if not accepted: return GLib.SOURCE_REMOVE
        stop_event = threading.Event()
        thread = threading.Thread(target=self.watch_global_key, args=(devnode, stop_event),
            name=f"global-keyboard-hotkey-{Path(devnode).name}", daemon=True)
        self.global_key_watchers[devnode] = (thread, stop_event); thread.start()
        LOG.info("HOTKEY monitor started node=%s name=%r", devnode, device.name)
        return GLib.SOURCE_REMOVE

    def remove_global_key_device(self, devnode):
        watcher = self.global_key_watchers.pop(devnode, None)
        if watcher:
            watcher[1].set()
        return GLib.SOURCE_REMOVE

    def watch_global_key(self, devnode, stop_event):
        """Thread de um teclado: o atalho global abre o Launcher; o de um aplicativo abre o aplicativo."""
        held = self.__dict__.setdefault("pressed_keys", key_reader.PressedKeys())       # de todos os teclados
        last_trigger = 0.0

        def on_key(code, value):
            nonlocal last_trigger
            if value == 0:
                held.release(devnode, code)
            if value != 1:
                return
            pressed = held.press(devnode, code)
            config = STORE.load()
            app_index = app_shortcuts.app_for_keys(config.get("applications"), pressed, code)
            singles = self.global_key_codes(config)
            combo = keyboard_mapping.normalize_combo(config.get("launcher_hotkey_combo"))
            # Combinação (ex.: Ctrl+Alt+L): dispara quando a tecla recém-pressionada COMPLETA o conjunto.
            combo_hit = bool(combo) and keyboard_mapping.combo_triggered(combo, pressed, code)
            if app_index is None and not (code in singles or combo_hit):
                return
            now = time.monotonic()
            if now - last_trigger < 0.8:
                LOG.debug("HOTKEY trigger suppressed debounce node=%s code=%s", devnode, code)
                return
            last_trigger = now
            if app_index is not None:
                app = config["applications"][app_index]
                LOG.info("HOTKEY application=%s node=%s pressed=%s", app["name"], devnode, sorted(pressed))
                GLib.idle_add(self.open_app_from_shortcut, app)
                return
            LOG.info("HOTKEY trigger=%s node=%s code=%s name=%s pressed=%s singles=%s combo=%s",
                     "combo" if combo_hit else "single", devnode, code, ecodes.KEY.get(code, "UNKNOWN"),
                     sorted(pressed), sorted(singles), sorted(combo))
            GLib.idle_add(self.open_from_global_key, devnode, code)

        device = None
        try:
            device = evdev.InputDevice(devnode)
            LOG.info("HOTKEY event-reader ready node=%s name=%r", devnode, device.name)
            key_reader.read_keys(device, stop_event, on_key)
        except (OSError, PermissionError, ValueError):
            if not stop_event.is_set():
                LOG.exception("HOTKEY event-reader failed node=%s", devnode)
        finally:
            held.forget(devnode)
            if device is not None:
                try:
                    device.close()
                except OSError:
                    pass

    def open_app_from_shortcut(self, app):
        """Atalho próprio de um aplicativo: abre ou traz para a frente, sem confirmação."""
        now = time.monotonic()
        last, when = self.last_app_shortcut
        if last == app["command"] and now - when < 1.2:
            return GLib.SOURCE_REMOVE
        if config_window_is_open():
            LOG.info("Shortcut of %s ignored: the settings window is open", app["name"])
            return GLib.SOURCE_REMOVE
        self.last_app_shortcut = (app["command"], now)
        self.stop_mouse_mode()          # como ao abrir pelo Launcher: um jogo precisa do controle
        prompt = self.active_prompt
        if prompt is not None and not prompt.closed:
            prompt.close(to="app")

        def run():      # procurar processos e janelas demora: fora da thread da interface
            try:
                PLAYER.configure(STORE.load())
                PLAYER.play({True: "app_open", False: "error"}.get(app_actions.open_or_bring_to_front(app)))
            except Exception:
                LOG.exception("The shortcut could not open %s", app["name"])
                PLAYER.play("error")
        threading.Thread(target=run, name="app-shortcut", daemon=True).start()
        return GLib.SOURCE_REMOVE

    def toggle_open_screen(self):
        """Atalho global: se há uma tela do Launcher aberta, pede que volte ao foco ou feche.

        False quando não há nenhuma: aí o atalho abre o Launcher.
        """
        prompt = self.active_prompt
        own_prompt = prompt is not None and not prompt.closed
        config_open = config_window_is_open()
        if own_prompt and (not config_open or prompt.window.is_active()):
            prompt.toggle_by_shortcut()
            return True
        if config_open:
            if not request_toggle(config_window_lock_path()):
                LOG.info("Global shortcut ignored: the settings window is still opening or closing")
            return True
        return request_toggle(prompt_lock_path())

    # --- modo mouse: uma sessão por controle, na thread dele; só uma ligada por vez ----------------------------
    @property
    def mouse_sessions(self):
        return self.__dict__.setdefault("_mouse_sessions", {})

    def new_mouse_session(self, devnode, device, driver, home_codes, fingerprint=""):
        session = MouseSession(
            device, driver, make_emitter=XTestEmitter, run_action=self.run_mouse_action, home_codes=home_codes,
            load_settings=lambda: self.mouse_settings(fingerprint),
            on_wanted=lambda wanted: self.publish_mouse_mode(devnode, wanted),
            notify=self.mouse_notice,
            is_blocked=self.fastpad_screen_open, make_window_reader=WindowReader)
        self.mouse_sessions[devnode] = session
        return session

    @staticmethod
    def mouse_notice(event, detail):
        """O aviso na tela, da thread do controle. "off" só vem da combinação: aí o som sai aqui. Pelo botão, é o Launcher
        que o toca; ao abrir um aplicativo, o som é o dele. O modo que não ligou, ou parou por erro, soa como erro."""
        GLib.idle_add(show_mouse_notice, event, detail)
        sound = {"off": "mouse_off", "busy": "error", "failed": "error"}.get(event)
        if sound is not None:
            PLAYER.configure(STORE.load())
            PLAYER.play(sound)

    @staticmethod
    def mouse_settings(fingerprint):
        config = STORE.load()
        return settings_for(config, fingerprint)._replace(shortcuts=shortcuts_to_await(config, fingerprint))

    def fastpad_screen_open(self):
        """Há uma tela do FastPad aberta, neste processo ou em outro? O controle é dela."""
        return self.active_prompt is not None or lock_in_use(prompt_lock_path()) or config_window_is_open() \
            or lock_screen_is_shown()

    def toggle_mouse_mode(self, devnode, session):
        """A combinação do modo mouse, na thread do controle. Repetida no mesmo instante, não conta: pelo mesmo controle,
        é o contato do botão tremendo (2 a 16 ms no registro real), que ligava e desligava em seguida; por outro, é um
        espelho do primeiro (Steam Input). Mais tarde, o modo passa para o outro controle."""
        now = time.monotonic()
        last, when = self.last_mouse_toggle
        if last is not None and now - when < GLOBAL_SHORTCUT_DUPLICATE_SECONDS:
            LOG.info("Mouse mode shortcut repeated by %s within %.0f ms of %s: taken as the same press and ignored",
                     devnode, (now - when) * 1000, last)
            return
        self.last_mouse_toggle = (devnode, now)
        for other in list(self.mouse_sessions.values()):
            if other is not session and (other.active or other.wanted):
                other.stop()
        session.toggle(now)

    def stop_mouse_mode(self, suspend=False):
        """Antes de abrir uma tela (`suspend`: o modo volta quando ela fechar) ou encerrar: solta os botões do mouse e o
        controle."""
        for devnode, session in list(self.mouse_sessions.items()):
            if (session.active or session.wanted) and not session.stop(suspend=suspend):
                LOG.warning("Mouse mode of %s did not stop in time", devnode)

    def publish_mouse_mode(self, devnode, wanted):
        """O Launcher mostra este estado. Ao desligar um controle, não apaga o de outro que já assumiu.

        O som sai aqui, e não no aviso: o modo que só volta, ao fechar uma tela, não foi ligado pela pessoa."""
        if wanted:
            mouse_mode.publish(devnode)
            PLAYER.configure(STORE.load())
            PLAYER.play("mouse_on")
        elif mouse_mode.active_device() == devnode:
            mouse_mode.publish("")

    def watch_mouse_requests(self):
        """Pedidos do botão do Launcher, que pode estar em outro processo. Um pedido antigo não vale."""
        mouse_mode.take_request()
        mouse_mode.publish("")
        self.mouse_request_monitor = Gio.File.new_for_path(str(mouse_request_path())).monitor_file(
            Gio.FileMonitorFlags.NONE, None)
        self.mouse_request_monitor.set_rate_limit(50)
        self.mouse_request_monitor.connect("changed", self.on_mouse_request)

    def on_mouse_request(self, *_args):
        wanted = mouse_mode.take_request()
        if wanted is None:
            return
        LOG.info("Mouse mode asked by the Launcher: %s", wanted or "off")
        for devnode, session in list(self.mouse_sessions.items()):
            if devnode == wanted:
                session.request_start()
            elif session.active or session.wanted:
                session.stop()

    @staticmethod
    def run_mouse_action(action):
        """Função do sistema ou comando pedido por um botão no modo mouse; numa thread, para não parar o ponteiro."""
        system = {MINIMIZE: x11_windows.minimize_active_window, MAXIMIZE: x11_windows.toggle_maximize_active_window,
                  CLOSE_WINDOW: x11_windows.close_active_window, BRIGHTER: brightness.up, DARKER: brightness.down}

        def run():
            if action.kind == "system":
                if not system[action.value]():
                    LOG.warning("Mouse mode action %s failed (windows need xdotool and wmctrl; brightness, an "
                                "adjustable screen)", action.value)
                return
            try:
                code = user_tools.run_command(action.value)
            except (OSError, ValueError) as exc:
                LOG.warning("Mouse mode command could not start (%s): %s", action.value, exc)
                return
            if code:
                LOG.warning("Mouse mode command ended with code %s: %s", code, action.value)
        threading.Thread(target=run, name="mouse-action", daemon=True).start()

    def open_from_global_key(self, devnode=None, code=0):
        started = time.monotonic()
        LOG.info("GLOBAL-KEY cascade step=dispatch-main-thread node=%s code=%s active_prompt=%s",
                 devnode, code, self.active_prompt is not None)
        if self.toggle_open_screen():
            return GLib.SOURCE_REMOVE
        self.stop_mouse_mode(suspend=True)
        lock_fd = acquire_prompt_lock()
        if lock_fd is None:
            LOG.info("Global key pressed, but a Launcher window already exists")
            return GLib.SOURCE_REMOVE
        config = STORE.load()
        selected_path = None
        selected_fingerprint = ""
        # Prefer an already-connected controller so its physical buttons still
        # work; fall back to the keyboard-operated picker when none is attached.
        candidates = list(self.watchers)
        LOG.debug("GLOBAL-KEY cascade step=scan-gamepads candidates=%s", candidates)
        for candidate in candidates:
            try:
                device = evdev.InputDevice(candidate)
                try:
                    if is_gamepad(device):
                        selected_path = candidate
                        try:
                            props = udev_properties(candidate, self.context)
                        except Exception:
                            LOG.debug("Could not read the udev properties of %s", candidate, exc_info=True)
                            props = {}
                        selected_fingerprint = controller_fingerprint(
                            props, device.name, candidate, device_uniq(device))
                        break
                finally:
                    device.close()
            except (OSError, PermissionError):
                continue
        if selected_fingerprint:
            config["_active_device_fingerprint"] = selected_fingerprint
        try:
            prompt = ControllerDialog(
                selected_path, config, on_closed=self.prompt_closed, prompt_lock_fd=lock_fd,
            )
            self.active_prompt = prompt
            prompt.show()
            LOG.info("GLOBAL-KEY cascade step=window-shown keyboard_only=%s total_ms=%.2f",
                     selected_path is None, (time.monotonic()-started)*1000)
        except Exception:
            release_prompt_lock(lock_fd)
            LOG.exception("Failed to open the Launcher through the global key")
        return GLib.SOURCE_REMOVE

    def register_gamepad(self, devnode, properties, initial=False, deferred=None):
        """Validate, watch and optionally auto-open for one physical device.

        Com `deferred` (uma lista), a decisão de abrir fica guardada nela: no arranque todos os controles já
        ligados são registrados antes, para que a decisão não dependa da ordem em que o udev os lista.
        """
        try:
            dev = evdev.InputDevice(devnode)
            name, uniq = dev.name, device_uniq(dev)
            valid = is_gamepad(dev)
            dev.close()
            if not valid:
                return GLib.SOURCE_REMOVE
        except (OSError, PermissionError) as exc:
            LOG.debug("Device not ready yet (%s): %s", devnode, exc)
            return GLib.SOURCE_REMOVE

        fingerprint = controller_fingerprint(properties, name, devnode, uniq)
        self.migrate_identity(legacy_fingerprint(properties, name, devnode), fingerprint)
        self.device_fingerprints[devnode] = fingerprint
        # Todo controle compatível detectado fica "conhecido", mesmo sem estar na
        # lista de abertura automática (o configurador mostra-o como Desconectado depois).
        try:
            device_catalog.record_devices([{
                "id": fingerprint, "name": name or "Controle",
                "detail": device_catalog.fingerprint_detail(fingerprint),
            }])
        except Exception:
            LOG.exception("Could not register the controller in the catalog; the monitor goes on")
        nodes = self.fingerprint_nodes.setdefault(fingerprint, set())
        is_new_physical = not nodes
        nodes.add(devnode)
        if devnode not in self.watchers:
            stop_event = threading.Event()
            thread = threading.Thread(
                target=self.watch_controller,
                args=(devnode, dict(properties), fingerprint, stop_event),
                name=f"gamepad-shortcut-{Path(devnode).name}", daemon=True,
            )
            self.watchers[devnode] = (thread, stop_event)
            thread.start()
            LOG.debug("Global button monitor started for %s (%s)", name, devnode)

        if deferred is not None:
            deferred.append((devnode, properties, fingerprint, name, is_new_physical))
            return GLib.SOURCE_REMOVE
        return self._decide_open_on_connect(devnode, properties, fingerprint, name, initial, is_new_physical)

    @staticmethod
    def migrate_identity(old, new):
        """Leva o que foi gravado com a identidade de antes da 1.0.0 (`old`) para a atual (`new`).

        Catálogo, lista "Abrir", perfil de botões e início automático dos apps. Só roda quando a regra mudou para
        este controle; com `old` fora dos dados, nada é gravado. Erro de gravação não derruba o monitor.
        """
        if not old or old == new:
            return
        try:
            moved = device_catalog.rename_device(old, new)
            config = STORE.load()
            if device_identity_in_use(config, old):
                STORE.update(lambda data: rename_device_identity(data, old, new))
                moved = True
            if moved:
                LOG.info("Controller identity migrated: %s -> %s", old, new)
        except Exception:
            LOG.exception("Could not migrate the controller identity %s -> %s; the monitor goes on", old, new)

    def _decide_open_on_connect(self, devnode, properties, fingerprint, name, initial, is_new_physical):
        config = STORE.load()
        # 0.11.0: com "Abrir launcher com qualquer controle" ligado a lista de controles marcados
        # não filtra nada (a coluna "Abrir" some da tela de configurações).
        any_controller = config.get("any_controller", True)
        if not any_controller:
            chosen = {item.get("id") for item in config.get("autolaunch_devices", []) if isinstance(item, dict)}
            # 0.11.1: um app com início automático para um controle específico também o libera.
            chosen |= autostart_device_ids(config.get("applications", []))
            if fingerprint not in chosen:
                LOG.debug("Controller connected, but it is not in the automatic opening list: %s", name)
                return GLib.SOURCE_REMOVE
        if initial and (any_controller or self.restarted_for_language):
            return GLib.SOURCE_REMOVE
        # Só abre sozinho quando os controles conectados passam de nenhum para um, contando os que
        # estão fora da lista. Um controle específico de um app com início automático é a exceção.
        others = set(self.fingerprint_nodes) - {fingerprint}
        first = should_trigger_autolaunch({fingerprint}, fingerprint, others)
        starts_app = not initial and fingerprint in autostart_device_ids(config.get("applications", []))
        if not is_new_physical or not (first or starts_app):
            LOG.debug("A controller was already connected; the Launcher does not open by itself: %s", name)
            return GLib.SOURCE_REMOVE
        threading.Thread(
            target=self._check_open_apps, name="open-apps-check", daemon=True,
            args=(devnode, dict(properties), fingerprint, config.get("applications", [])),
        ).start()
        return GLib.SOURCE_REMOVE

    def _check_open_apps(self, devnode, properties, fingerprint, apps):
        """Fora do laço principal: a consulta lê /proc e pode chamar `flatpak ps`."""
        try:
            running = self.open_apps.running(app_actions.with_launched(apps, self.open_apps.is_open))
        except Exception:
            LOG.exception("Could not check the open applications; the Launcher opens anyway")
            running = ""
        GLib.idle_add(self._open_on_connect, devnode, properties, fingerprint, running)

    def _open_on_connect(self, devnode, properties, fingerprint, running):
        if running:
            LOG.info("Controller connected while %s (or a program it opened) is running; "
                     "the Launcher does not open by itself", running)
        elif devnode not in self.fingerprint_nodes.get(fingerprint, ()):
            LOG.debug("Controller %s left before the Launcher opened", devnode)
        else:
            LOG.info("Controller connected: %s; opening the Launcher", devnode)
            self.offer(devnode, properties, autostart=True)
        return GLib.SOURCE_REMOVE

    def watch_controller(self, devnode, properties, fingerprint, stop_event):
        """Keep reading controller buttons while games are in the foreground."""
        device = mouse = None
        pressed = set()
        combo_triggered = False
        try:
            config = STORE.load()
            mapping = button_mapping_for_device(config, fingerprint)
            home_codes = global_shortcut_home_codes(mapping)
            start_code = mapping["start"]
            select_code = mapping["select"]
            device = evdev.InputDevice(devnode)
            driver = input_driver(devnode)          # X e Y na posição do controle de referência, como nas telas
            mouse = self.new_mouse_session(devnode, device, driver, home_codes, fingerprint)
            while not stop_event.is_set():
                ready, _, _ = select.select([device.fd], [], [], mouse.wait_seconds(time.monotonic()))
                mouse.tick(time.monotonic())
                for event in device.read() if ready else ():
                    if stop_event.is_set():
                        return
                    mouse.feed(event)
                    if event.type != ecodes.EV_KEY:
                        continue
                    code = reference_code(event.code, driver)
                    if code in {start_code, select_code, *home_codes}:
                        LOG.debug("PAD shortcut-input node=%s code=%s name=%s value=%s pressed_before=%s",
                                  devnode, code, ecodes.KEY.get(event.code, "UNKNOWN"),
                                  event.value, sorted(pressed))
                    # Refresh the assigned shortcut after a profile is edited,
                    # without reopening the controller or restarting the service.
                    config = STORE.load()
                    mapping = button_mapping_for_device(config, fingerprint)
                    pad_combo = normalize_pad_combo(config.get("launcher_pad_combo"))      # 0.13.1: combinação livre
                    home_codes = global_shortcut_home_codes(mapping)
                    start_code = mapping["start"]
                    select_code = mapping["select"]
                    if event.value == 1:
                        pressed.add(code)
                        # 0.11.1: soltar um botão enquanto o Launcher segurava o controle (EVIOCGRAB) ou
                        # após perda de eventos nunca chegava aqui: o botão ficava "preso" na lista e HOME
                        # sozinho (ex.: no PCSX2) completava a combinação. O estado REAL do dispositivo manda.
                        try:
                            stale = drop_stale_pressed(pressed, [reference_code(key, driver) for key in device.active_keys()], code)
                        except OSError:
                            stale = set()
                        if stale:
                            LOG.info("PAD shortcut stuck buttons discarded node=%s stuck=%s", devnode, sorted(stale))
                    elif event.value == 0:
                        pressed.discard(code)
                    if pad_combo:
                        active = pad_combo_pressed(pad_combo, pressed, home_codes)
                    else:
                        active = global_shortcut_pressed(
                            pressed, home_codes, start_code=start_code, select_code=select_code
                        )
                    if active and not combo_triggered:
                        combo_triggered = True
                        LOG.info("PAD shortcut cascade=combo-detected node=%s pressed=%s home_codes=%s start=%s select=%s",
                                 devnode, sorted(pressed), sorted(home_codes), start_code, select_code)
                        GLib.idle_add(self.open_from_global_shortcut, devnode, dict(properties), fingerprint)
                    elif not active:
                        combo_triggered = False
                        mouse_combo = mouse_toggle_combo(config, home_codes)
                        if event.value == 1 and app_shortcuts.uses_button(mouse_combo, code, home_codes) \
                                and pad_combo_pressed(mouse_combo, pressed, home_codes):
                            LOG.info("PAD mouse-mode shortcut node=%s pressed=%s", devnode, sorted(pressed))
                            self.toggle_mouse_mode(devnode, mouse)
                            continue
                        app_index = None if event.value != 1 else app_shortcuts.app_for_buttons(
                            config.get("applications"), pressed, code, home_codes)
                        if app_index is not None:
                            app = config["applications"][app_index]
                            LOG.info("PAD application=%s node=%s pressed=%s", app["name"], devnode, sorted(pressed))
                            GLib.idle_add(self.open_app_from_shortcut, app)
        except (OSError, PermissionError, ValueError, AttributeError) as exc:
            if not stop_event.is_set():
                LOG.debug("Global monitor of controller %s stopped: %s", devnode, exc)
        finally:
            if mouse is not None:
                mouse.close("lost")
                self.mouse_sessions.pop(devnode, None)
            if device is not None:
                try:
                    device.close()
                except OSError:
                    pass

    def open_from_global_shortcut(self, devnode, properties, fingerprint):
        started = time.monotonic()
        LOG.info("PAD shortcut cascade=dispatch-main-thread node=%s fingerprint=%s", devnode, fingerprint)
        now = time.monotonic()
        if now - self.last_global_shortcut < GLOBAL_SHORTCUT_DUPLICATE_SECONDS:
            LOG.info("Global shortcut repeated within %.0f ms: taken as the same press and ignored",
                     (now - self.last_global_shortcut) * 1000)
            return GLib.SOURCE_REMOVE
        self.last_global_shortcut = now
        if self.toggle_open_screen():
            return GLib.SOURCE_REMOVE
        LOG.info("Reopening the Launcher through the controller global shortcut")
        self.offer(devnode, properties, force=True)
        LOG.debug("PAD shortcut cascade=offer-return elapsed_ms=%.2f", (time.monotonic()-started)*1000)
        return GLib.SOURCE_REMOVE

    def remove_gamepad(self, devnode, properties):
        watcher = self.watchers.pop(devnode, None)
        if watcher:
            _thread, stop_event = watcher
            stop_event.set()
        fingerprint = self.device_fingerprints.pop(devnode, None)
        if fingerprint:
            nodes = self.fingerprint_nodes.get(fingerprint, set())
            nodes.discard(devnode)
            if not nodes:
                self.fingerprint_nodes.pop(fingerprint, None)
                LOG.info("Controller disconnected: %s", fingerprint)
                if not self.fingerprint_nodes:
                    LOG.info("All controllers were disconnected; automatic opening rearmed")
        return GLib.SOURCE_REMOVE

    def offer(self, devnode, properties, force=False, autostart=False):
        started = time.monotonic()
        LOG.debug("LAUNCH cascade=offer-begin node=%s force=%s", devnode, force)
        if self.active_prompt is not None:
            LOG.debug("Ignoring %s: the Launcher is already open", devnode)
            return GLib.SOURCE_REMOVE

        try:
            dev = evdev.InputDevice(devnode)
            name, uniq = dev.name, device_uniq(dev)
            valid = is_gamepad(dev)
            dev.close()
        except (OSError, PermissionError) as exc:
            LOG.debug("Device not ready yet (%s): %s", devnode, exc)
            return GLib.SOURCE_REMOVE
        if not valid:
            LOG.debug("Device %s has no gamepad capabilities", devnode)
            return GLib.SOURCE_REMOVE

        now = time.monotonic()
        self.recent_devices = {
            key: stamp for key, stamp in self.recent_devices.items() if now - stamp < 4.0
        }
        fingerprint = controller_fingerprint(properties, name, devnode, uniq)
        if not force and fingerprint in self.recent_devices:
            LOG.debug("Ignoring duplicate device: %s (%s)", devnode, fingerprint)
            return GLib.SOURCE_REMOVE

        config = STORE.load()
        if not config.get("applications"):
            LOG.warning("No application configured; the Launcher opens empty and leads to the settings")

        self.recent_devices[fingerprint] = now
        LOG.info("Controller connected / global shortcut: %s", devnode)
        self.stop_mouse_mode(suspend=True)
        prompt_lock_fd = acquire_prompt_lock()
        if prompt_lock_fd is None:
            LOG.info("The Launcher is already open in another process; new window ignored")
            return GLib.SOURCE_REMOVE
        prompt_config = dict(config)
        prompt_config["_active_device_fingerprint"] = fingerprint
        try:
            prompt = ControllerDialog(
                devnode, prompt_config, on_closed=self.prompt_closed,
                prompt_lock_fd=prompt_lock_fd, autostart=autostart,
            )
        except Exception:
            release_prompt_lock(prompt_lock_fd)
            raise
        self.active_prompt = prompt
        stage_started = time.monotonic()
        prompt.show()
        LOG.info("LAUNCH cascade=dialog-shown node=%s show_ms=%.2f total_ms=%.2f",
                 devnode, (time.monotonic()-stage_started)*1000, (time.monotonic()-started)*1000)
        return GLib.SOURCE_REMOVE

    def check_language(self):
        """Reexecuta o serviço quando o idioma gravado não é o aplicado, se o Launcher dele não está aberto (aberto,
        tenta de novo na próxima conferência). O processo novo recebe `RESTARTED_FOR_LANGUAGE`: os controles já
        conectados não abrem o Launcher, que surgiria por cima das configurações reabertas."""
        if self.active_prompt is not None:
            return GLib.SOURCE_CONTINUE
        language = STORE.load()["language"]
        if language == i18n.current_language():
            return GLib.SOURCE_CONTINUE
        self.stop_mouse_mode()
        LOG.info("Language changed from %s to %s; restarting the service", i18n.current_language(), language)
        os.environ[RESTARTED_FOR_LANGUAGE] = "1"
        self.stop_lock_screen()                 # o processo novo a abre no idioma novo
        try:
            replace_current_process()
        except OSError:
            os.environ.pop(RESTARTED_FOR_LANGUAGE, None)
            LOG.exception("Could not restart the service; the new language applies at the next start")
        return GLib.SOURCE_REMOVE

    def check_screens(self):
        """Mantém a tela de bloqueio conforme a opção e copia o fundo, a foto e o volume para a de login quando mudam."""
        try:
            config = STORE.load()
            if self.lock_service is None:
                self.lock_service = LockService()
            self.lock_service.keep(config["lock_screen"])
            wanted = config["login_background"], config["sounds_volume"] if config["sounds_enabled"] else 0
            signature = login_files.signature(*wanted)
            if signature != self.published:
                self.published = signature
                login_files.publish(*wanted)
        except Exception:
            LOG.exception("Could not take care of the login and lock screens")
        return GLib.SOURCE_CONTINUE

    def stop_lock_screen(self):
        if self.lock_service is not None:
            self.lock_service.stop()

    def prompt_closed(self, prompt):
        if self.active_prompt is prompt:
            self.active_prompt = None

    def scan_existing_gamepads(self):
        """Start persistent button watchers for controllers already connected."""
        try:
            devices = list(self.context.list_devices(subsystem="input"))
        except Exception:
            LOG.exception("Could not list the controllers already connected")
            return GLib.SOURCE_REMOVE
        deferred = []
        for device in devices:
            devnode = device.device_node
            if not devnode or not devnode.startswith("/dev/input/event"):
                continue
            self.register_global_key_device(devnode)
            props = dict(device.properties)
            if props.get("ID_INPUT_JOYSTICK") == "1":
                self.register_gamepad(devnode, props, True, deferred=deferred)
        for devnode, props, fingerprint, name, is_new_physical in deferred:
            self._decide_open_on_connect(devnode, props, fingerprint, name, True, is_new_physical)
        return GLib.SOURCE_REMOVE

    def raise_prompt(self):
        """O FastPad foi pedido de novo pelo menu do sistema, com o Launcher aberto por este processo."""
        if self.active_prompt is not None:
            self.active_prompt.bring_back()
        return GLib.SOURCE_CONTINUE

    def run(self):
        LOG.info("Monitoring controller connections through udev")
        try:
            self.observer.start()
        except Exception as exc:
            raise StartupError(_(
                "Could not start listening to udev events. "
                "Check systemd-udevd and the permissions of the session environment. "
                "Technical details: {error}"
            ).format(error=exc)) from exc
        threading.Thread(
            target=self.open_apps.watch, name="open-apps-watch", daemon=True,
            args=(lambda: app_actions.with_launched(STORE.load().get("applications", []), self.open_apps.is_open),
                  self.open_apps_stop),
        ).start()
        self.watch_mouse_requests()
        tv_automation = TvAutomation()
        display_automation = DisplayAutomation(
            lambda: rules_from_json(STORE.load().get("display_rules")), paused=old_script_active, tv=lambda: tv_automation.view)
        tv_automation.on_change, tv_automation.awaited = display_automation.wake, display_automation.awaits_tv
        tv_automation.start()
        display_automation.start()
        GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, RAISE_SIGNAL, self.raise_prompt)
        GLib.idle_add(self.scan_existing_gamepads)
        GLib.timeout_add_seconds(LANGUAGE_CHECK_SECONDS, self.check_language)
        self.check_screens()
        GLib.timeout_add_seconds(SCREENS_CHECK_SECONDS, self.check_screens)
        LOG.info("udev monitor and controller global shortcut active")
        Gtk.main()
        self.stop_lock_screen()
        display_automation.stop()
        tv_automation.stop()
        self.stop_mouse_mode()
        mouse_mode.withdraw()
        self.open_apps_stop.set()
        for _thread, stop_event in self.watchers.values():
            stop_event.set()
        for _thread, stop_event in self.global_key_watchers.values():
            stop_event.set()
        try:
            self.observer.stop()
        except Exception:
            pass
