"""0.10.16 item 4 (parte lógica): classificação de eventos udev e debounce do HotplugWatcher."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from devices.hotplug import HotplugWatcher, classify_udev_event  # noqa: E402

JOY = {"ID_INPUT_JOYSTICK": "1"}


class Classify(unittest.TestCase):
    def test_gamepad_conectado(self):
        self.assertEqual(classify_udev_event("add", "/dev/input/event7", JOY), "connect")

    def test_teclado_mouse_touchpad_ignorados(self):
        for props in ({"ID_INPUT_KEYBOARD": "1"}, {"ID_INPUT_MOUSE": "1"}, {"ID_INPUT_TOUCHPAD": "1"}, {}):
            self.assertIsNone(classify_udev_event("add", "/dev/input/event4", props), props)
            self.assertIsNone(classify_udev_event("change", "/dev/input/event4", props), props)

    def test_nos_que_nao_sao_event_ignorados(self):
        for node in ("/dev/input/js0", "/dev/input/mouse0", None, ""):
            self.assertIsNone(classify_udev_event("add", node, JOY), node)

    def test_remocao_com_propriedade_joystick(self):
        self.assertEqual(classify_udev_event("remove", "/dev/input/event7", JOY), "disconnect")

    def test_remocao_com_propriedades_incompletas_usa_nos_conhecidos(self):
        self.assertEqual(classify_udev_event("remove", "/dev/input/event7", {}, {"/dev/input/event7"}), "disconnect")
        self.assertIsNone(classify_udev_event("remove", "/dev/input/event7", {}, {"/dev/input/event9"}))

    def test_remocao_de_teclado_ignorada(self):
        self.assertIsNone(classify_udev_event("remove", "/dev/input/event4", {"ID_INPUT_KEYBOARD": "1"}))

    def test_change_e_acao_desconhecida(self):
        self.assertEqual(classify_udev_event("change", "/dev/input/event7", JOY), "change")
        self.assertIsNone(classify_udev_event("bind", "/dev/input/event7", JOY))
        self.assertIsNone(classify_udev_event(None, "/dev/input/event7", JOY))


class FakeClock:
    """Agendador determinístico."""
    def __init__(self):
        self.now = 0
        self.timers = {}
        self.next_id = 1
        self.soon = []

    def set_timer(self, ms, fn):
        handle = self.next_id
        self.next_id += 1
        self.timers[handle] = (self.now + ms, fn)
        return handle

    def cancel_timer(self, handle):
        self.timers.pop(handle, None)

    def call_soon(self, fn, *args):
        self.soon.append((fn, args))

    def advance(self, ms):
        target = self.now + ms
        while True:
            for fn, args in self.soon[:]:
                self.soon.remove((fn, args))
                fn(*args)
            due = sorted((when, h) for h, (when, _fn) in self.timers.items() if when <= target)
            if not due:
                break
            when, handle = due[0]
            _w, fn = self.timers.pop(handle)
            self.now = when
            fn()
        self.now = target


def make(clock, calls, **kwargs):
    return HotplugWatcher(lambda reason: calls.append((clock.now, reason)),
                          clock.call_soon, clock.set_timer, clock.cancel_timer,
                          debounce_ms=200, retry_ms=1000, pyudev_module=kwargs.pop("pyudev_module", None), **kwargs)


class Debounce(unittest.TestCase):
    def test_rajada_de_eventos_vira_uma_atualizacao_mais_uma_de_seguranca(self):
        clock, calls = FakeClock(), []
        watcher = make(clock, calls)
        for _ in range(5):                      # controle com vários nós event*
            watcher.handle_event("connect")
            clock.advance(30)
        clock.advance(150)                      # 200 ms após o último evento
        self.assertEqual(len(calls), 0)
        clock.advance(100)
        self.assertEqual([r for _t, r in calls], ["udev"])
        clock.advance(1100)
        self.assertEqual([r for _t, r in calls], ["udev", "udev-retry"])

    def test_desconexao_nao_agenda_segunda_varredura(self):
        clock, calls = FakeClock(), []
        watcher = make(clock, calls)
        watcher.handle_event("disconnect")
        clock.advance(5000)
        self.assertEqual([r for _t, r in calls], ["udev"])

    def test_novo_evento_adia_mas_nao_perde_a_varredura_de_seguranca_pendente(self):
        # Até a 1.0.0-beta.1 o evento novo cancelava a varredura de segurança de vez (este teste exigia
        # ["udev", "udev"]): um controle com permissão atrasada ficava "Desconectado". Decisão do
        # desenvolvedor (2026-12-18, no code review): ela sempre acontece.
        clock, calls = FakeClock(), []
        watcher = make(clock, calls)
        watcher.handle_event("connect")
        clock.advance(250)                      # varredura 1
        watcher.handle_event("disconnect")      # antes do retry
        clock.advance(5000)
        self.assertEqual([r for _t, r in calls], ["udev", "udev", "udev-retry"])
        self.assertEqual(calls[1][0], 450, "a varredura do evento novo segue o debounce normal")
        self.assertEqual(calls[2][0], 1450, "a de segurança vem retry_ms depois dela")

    def test_stop_cancela_tudo_e_ignora_eventos_tardios(self):
        clock, calls = FakeClock(), []
        watcher = make(clock, calls)
        watcher.handle_event("connect")
        watcher.stop()
        clock.advance(5000)
        watcher.handle_event("connect")
        clock.advance(5000)
        self.assertEqual(calls, [])

    def test_callback_da_thread_udev_so_agenda_na_thread_principal(self):
        clock, calls = FakeClock(), []
        watcher = make(clock, calls, known_nodes=lambda: ())

        class Dev:
            action = "add"
            device_node = "/dev/input/event7"
            properties = JOY
        watcher._on_udev_thread(Dev())
        self.assertEqual(calls, [])             # nada executou na thread do udev
        self.assertEqual(len(clock.soon), 1)    # só foi enfileirado
        clock.advance(300)
        self.assertEqual([r for _t, r in calls], ["udev"])

    def test_start_sem_pyudev_retorna_false(self):
        clock, calls = FakeClock(), []
        watcher = HotplugWatcher(lambda r: None, clock.call_soon, clock.set_timer, clock.cancel_timer)
        watcher._pyudev = None
        self.assertFalse(watcher.start())

    def test_start_com_monitor_quebrado_retorna_false(self):
        class Broken:
            class Context:
                def __init__(self): raise RuntimeError("sem udev")
        clock = FakeClock()
        watcher = HotplugWatcher(lambda r: None, clock.call_soon, clock.set_timer, clock.cancel_timer, pyudev_module=Broken)
        self.assertFalse(watcher.start())
