# Wayland

Requested by the developer on 2026-12-27, for the future, knowing it will be a lot of work. **A note, not an approved plan.** Today Wayland is [out of scope](../architecture/decisions.md).

**Why it came up:** when extending from the notebook to the TV, each screen should have its own scale. In the developer's X11 session Muffin answers `global-scale-required: true`: every screen uses the same one, and
FastPad's **Scale** changes all of them.

**Before Wayland, in X11:** `libmuffin` has the experimental option `x11-randr-fractional-scaling` (`org.cinnamon.muffin`, `experimental-features`, empty today), which allows one scale per screen. It has a
switch in the settings since `1.3.0`, off by default. The developer tried it on 2026-12-27: it works, but the image gets somewhat blurred, because Muffin draws every screen at the largest scale and shrinks the others.

**What depends on X11 today** (files in `src/` that mention it, on 2026-12-27; each one still to be studied):

- finding, activating and arranging windows: `system/x11_windows.py`, `system/x11_focus.py`, `ui/launcher/focus.py`;
- moving the mouse and typing: `system/mouse_emitter.py`, `input/mouse.py`, `input/keyboard.py`;
- the system's shortcuts: `system/desktop/shortcuts.py`;
- undoing a change of screens when Muffin does not answer, by `xrandr`: `system/displays/guard.py`.

**To start:** see how far Cinnamon's Wayland session is at the time, and which of these things it lets a program do.
