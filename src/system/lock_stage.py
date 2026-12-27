"""As janelas que cobrem a tela onde não há gerenciador de janelas, achadas no servidor X pela `libxcb`: a do bloqueio original do
Cinnamon, com a que fica dentro dela, e a da tela de login original, que pode ser copiada mesmo coberta (`KeepHidden`)."""
from __future__ import annotations

import ctypes

from system.window_control import WindowControl, _Cookie

NAME = b"cinnamon-screensaver-window"
VIEWABLE = 2


class _TreeReply(ctypes.Structure):
    _fields_ = [("response_type", ctypes.c_uint8), ("pad", ctypes.c_uint8), ("sequence", ctypes.c_uint16),
                ("length", ctypes.c_uint32), ("root", ctypes.c_uint32), ("parent", ctypes.c_uint32),
                ("children", ctypes.c_uint16)]


class _AttributesReply(ctypes.Structure):
    _fields_ = [("response_type", ctypes.c_uint8), ("backing_store", ctypes.c_uint8), ("sequence", ctypes.c_uint16),
                ("length", ctypes.c_uint32), ("visual", ctypes.c_uint32), ("kind", ctypes.c_uint16),
                ("gravity", ctypes.c_uint8 * 2), ("planes", ctypes.c_uint32), ("pixel", ctypes.c_uint32),
                ("save_under", ctypes.c_uint8), ("installed", ctypes.c_uint8), ("map_state", ctypes.c_uint8)]


class LockStage(WindowControl):
    """RuntimeError se o servidor X não responder. O bloqueio não tem gerenciador de janelas: a lista vem da raiz."""

    def _bind(self):
        super()._bind()
        pointer, u32 = ctypes.c_void_p, ctypes.c_uint32
        for name, result, arguments in (
            ("xcb_query_tree", _Cookie, [pointer, u32]),
            ("xcb_query_tree_reply", ctypes.POINTER(_TreeReply), [pointer, _Cookie, pointer]),
            ("xcb_query_tree_children", ctypes.POINTER(u32), [pointer]),
            ("xcb_get_window_attributes", _Cookie, [pointer, u32]),
            ("xcb_get_window_attributes_reply", ctypes.POINTER(_AttributesReply), [pointer, _Cookie, pointer]),
            ("xcb_map_window", _Cookie, [pointer, u32]),
        ):
            function = getattr(self._xcb, name)
            function.restype, function.argtypes = result, arguments

    def find(self) -> tuple[int, int, int] | None:
        """(janela, largura, altura) do bloqueio à vista; None se não houver. Ao trocar de monitor há duas por um
        instante: vale a de cima, que é a nova."""
        for window in self._from_the_top():
            if self._property(window, "_NET_WM_NAME") == NAME and self._viewable(window):
                area = self._client_area(window)
                if area is not None:
                    return window, area[2], area[3]
        return None

    def behind(self, ours, x, y, width, height) -> int | None:
        """A janela de outro programa que cobre essa área, à vista ou só coberta pela `ours`; None se não houver."""
        for window in self._from_the_top():
            if window != ours and self._viewable(window):
                area = self._client_area(window)
                if area is not None and area[0] <= x and area[1] <= y and area[0] + area[2] >= x + width \
                        and area[1] + area[3] >= y + height:
                    return window
        return None

    def _from_the_top(self) -> list:
        reply = self._reply("xcb_query_tree", self._root)
        if not reply:
            return []
        try:
            found = self._xcb.xcb_query_tree_children(reply)
            return [found[index] for index in reversed(range(reply.contents.children))]
        finally:
            self._libc.free(reply)

    def show(self, window):
        self._xcb.xcb_map_window(self._open(), window)
        self._xcb.xcb_flush(self._connection)

    def _viewable(self, window) -> bool:
        reply = self._reply("xcb_get_window_attributes", window)
        if not reply:
            return False
        state = reply.contents.map_state
        self._libc.free(reply)
        return state == VIEWABLE

    def _reply(self, name, window):
        """Quem chama libera a resposta; vazia se a janela já fechou."""
        cookie, error = getattr(self._xcb, name)(self._open(), window), ctypes.c_void_p()
        reply = getattr(self._xcb, f"{name}_reply")(self._connection, cookie, ctypes.byref(error))
        if not reply:
            self._libc.free(error)
            self._check()
        return reply


class KeepHidden:
    """Enquanto aberto, o servidor X guarda inteiro o que cada janela desenha, mesmo coberta por outra. OSError se ele não puder.

    `top`: a janela dele que fica acima de todas, mesmo das que abrirem depois; transparente enquanto não houver nada dentro."""

    def __init__(self):
        x11, composite = ctypes.CDLL("libX11.so.6"), ctypes.CDLL("libXcomposite.so.1")
        x11.XOpenDisplay.restype = ctypes.c_void_p
        x11.XOpenDisplay.argtypes = [ctypes.c_char_p]
        x11.XDefaultRootWindow.restype = ctypes.c_ulong
        for function in (x11.XDefaultRootWindow, x11.XCloseDisplay):
            function.argtypes = [ctypes.c_void_p]
        x11.XSync.argtypes = [ctypes.c_void_p, ctypes.c_int]
        number = ctypes.POINTER(ctypes.c_int)
        composite.XCompositeQueryExtension.argtypes = [ctypes.c_void_p, number, number]
        composite.XCompositeRedirectSubwindows.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.c_int]
        composite.XCompositeGetOverlayWindow.restype = ctypes.c_ulong
        composite.XCompositeGetOverlayWindow.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
        self._x11, self._display = x11, x11.XOpenDisplay(None)
        if not self._display:
            raise OSError("no X display")
        unused = ctypes.c_int()
        if not composite.XCompositeQueryExtension(self._display, ctypes.byref(unused), ctypes.byref(unused)):
            self.close()
            raise OSError("the X server has no Composite")
        root = x11.XDefaultRootWindow(self._display)
        composite.XCompositeRedirectSubwindows(self._display, root, 0)          # 0: ele continua a mostrá-las
        self.top = composite.XCompositeGetOverlayWindow(self._display, root)
        x11.XSync(self._display, 0)

    def close(self):
        """Os pedidos valem enquanto a conexão existir."""
        if self._display:
            self._x11.XCloseDisplay(self._display)
            self._display = None
