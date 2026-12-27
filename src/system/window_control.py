"""As janelas abertas e o que se faz com uma delas, por pedidos ao gerenciador de janelas (EWMH) pela `libxcb`.

Nada aqui espera o gerenciador: quem pede confere depois, relendo a lista. Medidas em pixels do servidor X."""
from __future__ import annotations

import ctypes
import ctypes.util
import os
import struct
from dataclasses import dataclass

from system.x11_focus import WindowReader, _Cookie

ICON_WORDS = 1 << 18                   # 1 MiB: cabem os ícones até 256 x 256, com sobra
ALL_DESKTOPS = 0xFFFFFFFF
FROM_PAGER = 2                         # quem pede é um painel, a mando do usuário: o gerenciador não trata como roubo de foco
STATIC_GRAVITY = 10
MASK_TO_MANAGER = 0x180000             # SubstructureNotify | SubstructureRedirect
CLIENT_MESSAGE, ICONIC_STATE = 33, 3
REMOVE, ADD = 0, 1
HAS_MINIMUM, MINIMUM_AT = 1 << 4, 5    # no WM_NORMAL_HINTS: PMinSize e onde ficam a largura e a altura mínimas
MAXIMIZED = ("_NET_WM_STATE_MAXIMIZED_VERT", "_NET_WM_STATE_MAXIMIZED_HORZ")
OWN_PROGRAMS = ("fastpad",)
RESOURCE_LOCAL_PID = 2                 # XCB_RES_CLIENT_ID_MASK_LOCAL_CLIENT_PID


@dataclass(frozen=True)
class OpenWindow:
    xid: int
    program: str                       # a classe (WM_CLASS)
    instance: str
    title: str
    desktop: int | None                # None: aparece em todas as áreas de trabalho
    minimized: bool = False
    maximized: bool = False
    fullscreen: bool = False
    can_resize: bool = True
    can_maximize: bool = True
    can_minimize: bool = True
    can_fullscreen: bool = True


class _ClientMessage(ctypes.Structure):
    _fields_ = [("response_type", ctypes.c_uint8), ("format", ctypes.c_uint8), ("sequence", ctypes.c_uint16),
                ("window", ctypes.c_uint32), ("type", ctypes.c_uint32), ("data", ctypes.c_uint32 * 5)]


class _GeometryReply(ctypes.Structure):
    _fields_ = [("response_type", ctypes.c_uint8), ("depth", ctypes.c_uint8), ("sequence", ctypes.c_uint16),
                ("length", ctypes.c_uint32), ("root", ctypes.c_uint32), ("x", ctypes.c_int16), ("y", ctypes.c_int16),
                ("width", ctypes.c_uint16), ("height", ctypes.c_uint16)]


class _TranslateReply(ctypes.Structure):
    _fields_ = [("response_type", ctypes.c_uint8), ("same_screen", ctypes.c_uint8), ("sequence", ctypes.c_uint16),
                ("length", ctypes.c_uint32), ("child", ctypes.c_uint32), ("x", ctypes.c_int16), ("y", ctypes.c_int16)]


class WindowControl(WindowReader):
    """RuntimeError se o servidor X não responder. Pedido a uma janela que já fechou não faz nada."""

    def _bind(self):
        super()._bind()
        pointer, u8, u16, u32, i16 = (ctypes.c_void_p, ctypes.c_uint8, ctypes.c_uint16, ctypes.c_uint32, ctypes.c_int16)
        for name, result, arguments in (
            ("xcb_send_event", _Cookie, [pointer, u8, u32, u32, ctypes.c_char_p]),
            ("xcb_flush", ctypes.c_int, [pointer]),
            ("xcb_get_geometry", _Cookie, [pointer, u32]),
            ("xcb_get_geometry_reply", ctypes.POINTER(_GeometryReply), [pointer, _Cookie, pointer]),
            ("xcb_translate_coordinates", _Cookie, [pointer, u32, u32, i16, i16]),
            ("xcb_translate_coordinates_reply", ctypes.POINTER(_TranslateReply), [pointer, _Cookie, pointer]),
        ):
            function = getattr(self._xcb, name)
            function.restype, function.argtypes = result, arguments
        self._resources = None
        extension = ctypes.util.find_library("xcb-res")
        if extension:                           # sem ela, só não se sabe de quem é a janela
            self._resources = ctypes.CDLL(extension)
            ask, answer = self._resources.xcb_res_query_client_ids, self._resources.xcb_res_query_client_ids_reply
            ask.restype, ask.argtypes = _Cookie, [pointer, u32, ctypes.c_char_p]
            answer.restype, answer.argtypes = pointer, [pointer, _Cookie, pointer]

    # --- leitura ------------------------------------------------------------------------------------
    def windows(self) -> list[OpenWindow]:
        """As da barra de tarefas, da usada há menos tempo para a mais antiga, sem as do FastPad."""
        found = [self._read(xid) for xid in reversed(self._windows("_NET_CLIENT_LIST_STACKING"))]
        # A minimizada fica onde estava na pilha; como não está à vista, vai para o fim.
        return sorted((window for window in found if window is not None), key=lambda window: window.minimized)

    def current_desktop(self) -> int:
        return next(iter(self._numbers(self._root, "_NET_CURRENT_DESKTOP")), 0)

    def _read(self, xid) -> OpenWindow | None:
        names = self._property(xid, "WM_CLASS").decode("utf-8", "replace").split("\0")
        instance, program = names[0], (names[1] if len(names) > 1 and names[1] else names[0])
        states = set(self._numbers(xid, "_NET_WM_STATE"))
        if not program or self._atom("_NET_WM_STATE_SKIP_TASKBAR") in states \
                or program.lower().startswith(OWN_PROGRAMS) or self._numbers(xid, "_NET_WM_PID") == [os.getpid()]:
            return None
        title = self._property(xid, "_NET_WM_NAME") or self._property(xid, "WM_NAME")
        desktop = next(iter(self._numbers(xid, "_NET_WM_DESKTOP")), ALL_DESKTOPS)
        allowed = set(self._numbers(xid, "_NET_WM_ALLOWED_ACTIONS"))

        def can(*actions):             # quem não anuncia nada não recusa nada
            return not allowed or all(self._atom(f"_NET_WM_ACTION_{action}") in allowed for action in actions)
        return OpenWindow(
            xid, program, instance, title.decode("utf-8", "replace") or program,
            None if desktop == ALL_DESKTOPS else desktop,
            minimized=self._atom("_NET_WM_STATE_HIDDEN") in states,
            maximized=all(self._atom(state) in states for state in MAXIMIZED),
            fullscreen=self._atom("_NET_WM_STATE_FULLSCREEN") in states,
            can_resize=can("RESIZE", "MOVE"), can_maximize=can("MAXIMIZE_VERT", "MAXIMIZE_HORZ"),
            can_minimize=can("MINIMIZE"), can_fullscreen=can("FULLSCREEN"))

    def process_of(self, xid) -> int | None:
        """O processo dono da janela, dito pelo servidor X (extensão X-Resource); None se ele não souber dizer.

        O `_NET_WM_PID` quem escreve é o programa: num Flatpak, é o número dentro da caixa, que aqui fora é de outro processo."""
        if self._resources is None:
            return None
        self._open()
        cookie = self._resources.xcb_res_query_client_ids(self._connection, 1, struct.pack("=II", xid, RESOURCE_LOCAL_PID))
        reply = self._resources.xcb_res_query_client_ids_reply(self._connection, cookie, None)
        if not reply:
            return None
        try:
            count = struct.unpack_from("=I", ctypes.string_at(reply, 12), 8)[0]
            # Depois do cabeçalho de 32 bytes: cliente, tipo, tamanho em bytes e o número.
            _client, _kind, length, pid = struct.unpack("=IIII", ctypes.string_at(reply + 32, 16)) if count else (0, 0, 0, 0)
            return pid if length >= 4 and pid > 0 else None
        finally:
            self._libc.free(reply)

    def exists(self, xid) -> bool:
        return xid in self._windows("_NET_CLIENT_LIST")

    def icon(self, xid, size) -> tuple[int, int, bytes] | None:
        """(largura, altura, pixels RGBA) do menor ícone da janela que chega a `size`, ou do maior que houver."""
        words, best, at = self._numbers_of(self._property(xid, "_NET_WM_ICON", ICON_WORDS)), None, 0
        while at + 2 <= len(words):
            width, height = words[at], words[at + 1]
            if not width or not height or at + 2 + width * height > len(words):
                break
            if best is None or (best[0] < size and width > best[0]) or (size <= width < best[0]):
                best = width, height, at + 2
            at += 2 + width * height
        if best is None:
            return None
        width, height, start = best
        pixels = words[start:start + width * height]
        return width, height, b"".join(((p << 8 & 0xFFFFFF00) | p >> 24).to_bytes(4, "big") for p in pixels)

    def frame(self, xid) -> tuple[int, int, int, int] | None:
        """(x, y, largura, altura) do que se vê da janela: com a barra de título, sem a sombra. None se fechou."""
        inner = self._client_area(xid)
        if inner is None:
            return None
        left, right, top, bottom = self._borders(xid)
        x, y, width, height = inner
        return x - left, y - top, width + left + right, height + top + bottom

    def smallest(self, xid) -> tuple[int, int]:
        """(largura, altura) mínimas do que se vê da janela, como o programa as declara; (0, 0) se não declara."""
        hints = self._numbers(xid, "WM_NORMAL_HINTS")
        if len(hints) < MINIMUM_AT + 2 or not hints[0] & HAS_MINIMUM:
            return 0, 0
        left, right, top, bottom = self._borders(xid)
        return hints[MINIMUM_AT] + left + right, hints[MINIMUM_AT + 1] + top + bottom

    def _client_area(self, xid):
        geometry = self._xcb.xcb_get_geometry_reply(self._connection, self._xcb.xcb_get_geometry(self._open(), xid), None)
        place = self._xcb.xcb_translate_coordinates_reply(
            self._connection, self._xcb.xcb_translate_coordinates(self._connection, xid, self._root, 0, 0), None)
        try:
            if not geometry or not place:
                self._check()
                return None
            return place.contents.x, place.contents.y, geometry.contents.width, geometry.contents.height
        finally:
            self._libc.free(geometry)
            self._libc.free(place)

    def _borders(self, xid):
        """Quanto o que se vê passa da área do programa em cada lado; negativo se ele mesmo desenha a sombra."""
        shadow = self._numbers(xid, "_GTK_FRAME_EXTENTS")
        if len(shadow) == 4:
            return tuple(-side for side in shadow)
        frame = self._numbers(xid, "_NET_FRAME_EXTENTS")
        return tuple(frame) if len(frame) == 4 else (0, 0, 0, 0)

    @staticmethod
    def _numbers_of(raw) -> list:
        return list(memoryview(raw[:len(raw) // 4 * 4]).cast("I"))

    # --- pedidos ------------------------------------------------------------------------------------
    def activate(self, window: OpenWindow):
        """Vai para a janela: troca de área de trabalho, tira de minimizada e dá o foco.

        A troca é pedida à parte: o Muffin não ativa uma janela que está em outra área."""
        if window.desktop is not None and window.desktop != self.current_desktop():
            self._ask(self._root, "_NET_CURRENT_DESKTOP", window.desktop, 0)
        self._ask(window.xid, "_NET_ACTIVE_WINDOW", FROM_PAGER)

    def close_window(self, xid):
        """O mesmo que o X da barra de título: o programa ainda pode perguntar e não fechar."""
        self._ask(xid, "_NET_CLOSE_WINDOW", 0, FROM_PAGER)

    def minimize(self, xid):
        self._ask(xid, "WM_CHANGE_STATE", ICONIC_STATE)

    def set_maximized(self, xid, enabled):
        self._set_state(xid, enabled, *MAXIMIZED)

    def set_fullscreen(self, xid, enabled):
        self._set_state(xid, enabled, "_NET_WM_STATE_FULLSCREEN")

    def bring_up(self, xid):
        """Põe a janela acima das outras, sem lhe dar o foco. A minimizada continua minimizada."""
        self._ask(xid, "_NET_RESTACK_WINDOW", FROM_PAGER, 0, 0)

    def place(self, xid, frame):
        """Põe o que se vê da janela em `frame` (x, y, largura, altura). A maximizada precisa ser restaurada antes."""
        left, right, top, bottom = self._borders(xid)
        x, y, width, height = frame
        flags = STATIC_GRAVITY | 0xF << 8 | FROM_PAGER << 12
        self._ask(xid, "_NET_MOVERESIZE_WINDOW", flags, x + left, y + top,
                  max(1, width - left - right), max(1, height - top - bottom))

    def _set_state(self, xid, enabled, first, second=None):
        self._ask(xid, "_NET_WM_STATE", ADD if enabled else REMOVE, self._atom(first),
                  self._atom(second) if second else 0, FROM_PAGER)

    def _ask(self, xid, message, *data):
        event = _ClientMessage(CLIENT_MESSAGE, 32, 0, xid, self._atom(message))
        for index, value in enumerate(data):
            event.data[index] = value & 0xFFFFFFFF
        self._xcb.xcb_send_event(self._open(), 0, self._root, MASK_TO_MANAGER, bytes(event))
        self._flush()

    def _flush(self):
        self._xcb.xcb_flush(self._connection)
        self._check()
