# F1 · Monitors (priority)

[Português](monitores.md)

Request of 2026-12-19: control with the gamepad the resolution, the refresh rate, which monitor is the primary one and
the mode (only the first screen, only the second, extend or mirror). Perhaps integrate with `autorandr`.

Points to solve (Claude's observation, nothing verified): a bad resolution may leave the screen black; the change needs
to revert on its own if it is not confirmed within a few seconds. Decide how to coexist with what Cinnamon and
`autorandr` already apply.
