"""Programa e título das janelas X11, lidos direto do servidor pela `libxcb` (ctypes), sem abrir outro programa.

Serve ao modo mouse, que lê a janela em foco no instante em que um botão é apertado. Pela XCB, e não pela Xlib, porque uma
janela que fecha no meio da leitura vira uma resposta vazia; na Xlib, o erro iria ao tratador global do processo, que é o do
GTK."""
from __future__ import annotations

import ctypes
import ctypes.util

ANY_TYPE, MAX_WORDS = 0, 1024          # 4 KiB: sobra para um título


class _Cookie(ctypes.Structure):
    _fields_ = [("sequence", ctypes.c_uint)]


class _AtomReply(ctypes.Structure):
    _fields_ = [("response_type", ctypes.c_uint8), ("pad", ctypes.c_uint8), ("sequence", ctypes.c_uint16),
                ("length", ctypes.c_uint32), ("atom", ctypes.c_uint32)]


class _ScreenIterator(ctypes.Structure):
    _fields_ = [("data", ctypes.POINTER(ctypes.c_uint32)), ("rem", ctypes.c_int), ("index", ctypes.c_int)]


class WindowReader:
    """Conexão própria com o servidor X, usada por uma só thread. RuntimeError se não houver servidor ou ele cair."""

    def __init__(self, display_name: str | None = None):
        self._connection = None
        name = ctypes.util.find_library("xcb")
        if not name:
            raise RuntimeError("libxcb is not installed")
        self._xcb, self._libc = ctypes.CDLL(name), ctypes.CDLL(None)
        self._bind()
        self._atoms = {}
        self._connection = self._xcb.xcb_connect(display_name.encode() if display_name else None, None)
        try:
            self._check()
            self._root = self._xcb.xcb_setup_roots_iterator(self._xcb.xcb_get_setup(self._connection)).data[0]
        except RuntimeError:
            self.close()
            raise

    def _bind(self):
        pointer, u8, u16, u32 = ctypes.c_void_p, ctypes.c_uint8, ctypes.c_uint16, ctypes.c_uint32
        for library, name, result, arguments in (
            (self._xcb, "xcb_connect", pointer, [ctypes.c_char_p, pointer]),
            (self._xcb, "xcb_connection_has_error", ctypes.c_int, [pointer]),
            (self._xcb, "xcb_disconnect", None, [pointer]),
            (self._xcb, "xcb_get_setup", pointer, [pointer]),
            (self._xcb, "xcb_setup_roots_iterator", _ScreenIterator, [pointer]),
            (self._xcb, "xcb_intern_atom", _Cookie, [pointer, u8, u16, ctypes.c_char_p]),
            (self._xcb, "xcb_intern_atom_reply", ctypes.POINTER(_AtomReply), [pointer, _Cookie, pointer]),
            (self._xcb, "xcb_get_property", _Cookie, [pointer, u8, u32, u32, u32, u32, u32]),
            (self._xcb, "xcb_get_property_reply", pointer, [pointer, _Cookie, ctypes.POINTER(pointer)]),
            (self._xcb, "xcb_get_property_value", pointer, [pointer]),
            (self._xcb, "xcb_get_property_value_length", ctypes.c_int, [pointer]),
            (self._libc, "free", None, [pointer]),
        ):
            function = getattr(library, name)
            function.restype, function.argtypes = result, arguments

    def focused(self):
        """(programa, título) da janela em foco, ou None se nenhuma estiver."""
        active = self._windows("_NET_ACTIVE_WINDOW")
        return self._describe(active[0]) if active and active[0] else None

    def open_windows(self) -> list:
        """(programa, título) das janelas que aparecem na barra de tarefas, da mais antiga para a mais nova."""
        hidden = self._atom("_NET_WM_STATE_SKIP_TASKBAR")
        found = [self._describe(window) for window in self._windows("_NET_CLIENT_LIST")
                 if hidden not in self._numbers(window, "_NET_WM_STATE")]
        return [window for window in found if window is not None]

    def close(self):
        connection, self._connection = self._connection, None
        if connection:
            self._xcb.xcb_disconnect(connection)

    def _describe(self, window):
        names = self._property(window, "WM_CLASS").split(b"\0")          # instância, classe
        program = (names[1] if len(names) > 1 and names[1] else names[0]).decode("utf-8", "replace")
        title = self._property(window, "_NET_WM_NAME") or self._property(window, "WM_NAME")
        return (program, title.decode("utf-8", "replace")) if program else None

    def _windows(self, name) -> list:
        return self._numbers(self._root, name)

    def _numbers(self, window, name) -> list:
        raw = self._property(window, name)
        return list(memoryview(raw[:len(raw) // 4 * 4]).cast("I"))

    def _property(self, window, name, words=MAX_WORDS) -> bytes:
        """O conteúdo da propriedade; vazio se ela não existe ou se a janela já fechou."""
        cookie = self._xcb.xcb_get_property(self._open(), 0, window, self._atom(name), ANY_TYPE, 0, words)
        error = ctypes.c_void_p()
        reply = self._xcb.xcb_get_property_reply(self._connection, cookie, ctypes.byref(error))
        if not reply:
            self._libc.free(error)
            self._check()
            return b""
        try:
            return ctypes.string_at(self._xcb.xcb_get_property_value(reply), self._xcb.xcb_get_property_value_length(reply))
        finally:
            self._libc.free(reply)

    def _atom(self, name) -> int:
        if name not in self._atoms:
            text = name.encode()
            reply = self._xcb.xcb_intern_atom_reply(
                self._open(), self._xcb.xcb_intern_atom(self._open(), 0, len(text), text), None)
            if not reply:
                raise RuntimeError("the X11 server did not answer")
            self._atoms[name] = reply.contents.atom
            self._libc.free(reply)
        return self._atoms[name]

    def _open(self):
        if not self._connection:
            raise RuntimeError("window reader already closed")
        return self._connection

    def _check(self):
        if not self._connection or self._xcb.xcb_connection_has_error(self._connection):
            raise RuntimeError("could not reach the X11 display")
