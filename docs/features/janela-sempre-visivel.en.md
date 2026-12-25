# Always-visible window

[Português](janela-sempre-visivel.md)

Requested by the developer on 2026-12-23, while testing the window adjustment: keep a window as a pop-up, pinned on the screen above
the others.

**Starting point:** X11 has a state for this (`_NET_WM_STATE_ABOVE`), and the window actions screen already changes other states the
same way (`src/system/window_control.py`). It would fit as one more action under Y, switching it on and off.

**To check:** whether Muffin obeys the request, whether the window stays above a full-screen game, and whether it should appear on
every workspace.
