# F13 · Virtual keyboard in any program

In mouse mode, entering a text field of any program opens the virtual keyboard.

Request of 2026-12-19, so that the controller is useful outside the launcher. It depends on
[mouse mode](../user/reference.md#mouse-mode). The developer's examples: a text field in Firefox and renaming a file in Nemo.

- **Preference:** a solution integrated into the system, in which the keyboard **appears on its own** when entering a
  text field.
- **Also useful:** a combination of controller buttons to open it.
- Survey before creating (recalled by Claude, **nothing verified**): Onboard and Cinnamon's own keyboard have a mode to
  appear on their own, which depends on accessibility (AT-SPI) and may not work in every program; test in Firefox and
  Nemo.
- Starting point in the code: `system/user_tools.py` already opens the desktop's virtual keyboard. Solve it together
  with [F10](virtual-keyboard.md).

**Plan approved by the developer on 2026-12-27**, in the diary of `feature/teclado-virtual`: the keyboard of the login over any program, opened by D-pad up in mouse mode or on its
own, with mouse mode suspended in silence while it is open.
