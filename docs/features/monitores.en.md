# F1 · Monitors (priority)

[Português](monitores.md)

Request of 2026-12-19: control with the gamepad the resolution, the refresh rate, which monitor is the primary one and
the mode (only the first screen, only the second, extend or mirror). Perhaps integrate with `autorandr`.

Points to solve (Claude's observation, nothing verified): a bad resolution may leave the screen black; the change needs
to revert on its own if it is not confirmed within a few seconds. Decide how to coexist with what Cinnamon and
`autorandr` already apply.

Request of 2026-12-22: raising and lowering the **brightness** goes here. The brightness keys exist in X11 and have a shortcut in
Cinnamon; whether it obeys when FastPad is the one sending them is still to be seen. Checked on the developer's laptop: Fn sends 224 (−) and
225 (+) through the "Video Bus" node, they reach X11 and the brightness goes down (24000 → 20472). The switch-monitor key sends
Super+P; the screen-off one, 227 through the "Acer WMI hotkeys" node.
