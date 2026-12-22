# Focus returns to the last screen

[Português](foco-volta-a-ultima-tela.md)

Developer's request in the beta.13 test (2026-12-20):
if the last screen opened (for example the Launcher) loses the focus and the controller is used while the window below
does not receive the controller's input, the focus returns to it. In [mouse mode](../user/referencia.en.md#mouse-mode) this must not
happen.

When it happens: the developer switches windows and the Launcher loses the focus.

**Design with the developer before doing it:** how to know that the window below does not read the controller, and how
not to act in mouse mode.
