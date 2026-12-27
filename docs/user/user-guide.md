# User guide

How to do each task. What each option does, in detail, is in the [reference](reference.md). The buttons mentioned
are the defaults; if you remapped them, yours apply.

## First use

1. Install it (see the [README](../../README.md)). The service starts right away, or at the next login.
2. Open **FastPad** from the system menu: it is the Launcher. Open the settings with the gear (in the right corner) or with SELECT.
3. Add the applications (below) and choose **Exit** or **Open Launcher**: both save.

## Add an application

With the controller, in the Launcher: go to **All applications** with RB, choose the category with left and right and the program with
up and down, and press Y. If the quick menu has more than one category besides "All", choose which one it goes in. It shows up as a card when you go
back with B.
To remove it, press Y on it again and confirm with another Y.

In the settings, to type the command or the arguments:

1. In **Applications**, **Add option**.
2. In "Configure launcher entry", fill in **Display name** and **Executable or command** (e.g. `steam`, or
   `flatpak run com.heroicgameslauncher.hgl`). Arguments are optional.
3. The icon comes from the program on its own; to change it, choose the icon to the left of the name.
4. **Save.** The order of the table is the order of the cards in the Launcher.

To change or remove an application: select it in the table and use **Edit** or **Remove**. In the Launcher, Y opens the
editor of the chosen application without closing the Launcher. **Initial Option** chooses which application comes
selected on opening.

## Open and close applications with the controller

1. Connect the controller (the Launcher opens on its own; see "When the Launcher opens on its own") or press the global
   shortcut: HOME + SELECT + START on the controller, or the global key on the keyboard.
2. Choose with the D-pad or the analog stick and confirm with A. If the application is already open, its window comes
   to the front.
3. To close an open application: choose it in the Launcher and press X. With "When closing an app, also close the
   processes it opened" on, a game it opened also closes.
4. B closes the Launcher.

To open a program that is not among the cards, go to **All applications** with RB and confirm with A.

To skip the YES/NO question before opening, turn off "Show a confirmation before launching the application" in
**Behavior**, or press X on the question itself ("Don't ask again").

## Split the applications into categories

1. In the settings, under **Quick menu categories**, use **Add category**: give it a name and choose an icon.
2. To put in it an application that already is a card, press Y on it in the Launcher and choose the **Category**. A new program, added
   in All applications, asks right away.
3. In the Launcher, change the category with LT and RT (L2 and R2). "All" has every one; "Launchers", if it exists, the ones in no other.
4. To take a category off the row without deleting it, close its **eye** in the settings.

## Switch windows and arrange the screen

1. In the Launcher, go to **Windows** with LB.
2. Choose the window. A goes to it, X closes it and Y opens the positions and sizes.
3. To put two side by side: Y on the first one, "Left half"; Y on the second one, "Right half".

## Suspend, restart, shut down or log out

In the Launcher, in any tab: go to the button at the far left (up, then left) and press A. **Suspend** acts at once; the other options ask
first. Save your work before restarting, shutting down or logging out.

## When the Launcher opens on its own

When a controller connects, the Launcher opens if none of its applications (nor a game opened by one) is running and if
no other controller is connected.

- So that only some controllers open it: turn off **Open the launcher with any controller** and check, in **Known
  controllers**, the **Open** column of the ones that should open it.
- So that a controller opens an application directly: in the application's "Configure launcher entry", check **Launch
  when any controller is connected**, or check the controllers in the **Launch automatically when connected** table.

## A shortcut of its own for an application

1. Open the application's "Configure launcher entry".
2. In the shortcut field, choose the button: with keyboard and mouse in use, it captures keys (e.g. Ctrl + Alt + 1);
   with the controller, buttons pressed together (2 to 4).
3. Save. The shortcut opens the application from anywhere, or brings its window to the front. The two shortcuts
   (keyboard and controller) can coexist; to set the other one, use the other input mode.

## Remap buttons and keys

1. In **Buttons and actions**, choose **Remap** (or click a function in the grid).
2. On the **Controller** or **Keyboard** page, choose the function and press the new button or key.
3. **Save.** The controller mapping applies to the controller in use; each controller can have its own.

The global shortcut is in the same place: on the controller, a combination of 2 to 4 buttons; on the keyboard, a key or
a combination. **Restore defaults** resets only the open page.

## Type with the controller

In text fields, A opens the on-screen keyboard. X deletes, Y adds a space, LB and RB move the cursor, START finishes and
B cancels, bringing back the previous text. Accents, symbols and capitals are on the keyboard's own buttons.

## Pair or connect a Bluetooth controller or headset

1. Open the settings (with the keyboard global shortcut, from FastPad in the system menu or with another controller) and, in **Known
   controllers**, choose **Bluetooth…** (or run `fastpad-config --bluetooth`).
2. If needed, check **Bluetooth enabled**, put the device in pairing mode and choose **Scan** (if it does not show up
   under *Controllers and audio*, switch **Show** to *All named devices*).
3. Select the device in the table and confirm with A (or **Connect / Pair**); answer the code prompt if one appears.
4. To end the connection without losing the pairing, choose **Disconnect**. To remove the pairing from the adapter,
   disconnect first and choose **Forget** (or X / Delete on the table); the button mapping saved in FastPad is kept.
5. If a DualShock 4-compatible controller pairs fine once but fails to reconnect on its own when pressing the PS/Home
   button, turn on **Fix for the reconnection problem (PSM 17, BlueZ issue #2380)** at the bottom of the window (asks for your password
   once).

## Use the controller as a mouse

1. Press HOME + Y in any program, or choose the button with a mouse in the Launcher. A notice on the screen confirms it.
2. Move the pointer with the left stick, scroll with the right one and click with RT (left) and LT (right).
3. HOME + Y again turns it off, and the controller works in the program or game again.

The combination, the speeds and what each button does are changed in **Settings → Mouse mode**. The initial functions are in
the [reference](reference.md#mouse-mode).

## Change the screen, the resolution or the brightness

1. In the Launcher, go to the **Screen and sound** tab (LB, from the quick menu).
2. Choose the mode (**Built-in screen**, **Second screen**, **Extend** or **Duplicate**), the resolution, the rate and the scale, and then **Apply**.
3. If the picture is good, choose **Keep**. Without an answer within 15 s, everything goes back: if the screen turns black, just
   wait.
4. With the `autorandr` package installed, it will always be like this with these monitors. Without it, FastPad asks: **Only now** leaves
   the change in place for the time being; **Always** keeps it.

The brightness and the sound change on the two bars of the same tab, with up and down. The brightness bar acts on the laptop's screen and on
a [paired LG TV](#have-the-lg-tv-turn-on-and-show-the-computer), not on other monitors.
With the laptop and that TV on together, the `›` beside the sun or the speaker opens a second bar, for the light or the volume of the TV; `‹` closes it.

## Have the LG TV turn on and show the computer

1. With the TV on, connected by HDMI and in the same network as the computer, open the settings and go to **Monitors**.
2. Choose **Pair** and type the code that the TV shows.
3. In **TV input**, choose the HDMI in which the computer is connected.
4. Turn on **Turn on when connected**.

For the TV to be turned on by the network, its own option for that must be on.

When the TV is off or in another app, only the computer's own screen stays on; when it shows the computer again, the screens go back to how they were.

## Do something when the TV is connected

1. With the TV on, open the settings and go to **Monitors**. In **When**, choose the TV connected.
2. In **Run script**, paste the path of the file, or choose it with the folder button. It is saved by itself; a message only appears if something is wrong with the file.
3. To do something when it is turned off too, choose **When** the TV is disconnected, and do the same.

The screens do not need a rule: see [above](#change-the-screen-the-resolution-or-the-brightness).

## Forget a controller

In **Known controllers**, select a **disconnected** controller and choose **Remove**. The button mapping saved for it
also goes. If it is connected again, it comes back to the list.

## Adjust or turn off the sounds

In the **Sounds** section of the settings, use **Play sounds** to turn them on and off and **Volume** to adjust them. Changes apply
at once.

## Change the language

In **Behavior**, on the first line, choose in **Language**: **System** (the Linux language), **Português** or
**English**. The settings are saved and the window reopens in the new language. The Launcher switches to the new
language on its own, within a few seconds, if it is not open; if open, after it closes. The applications opened by the
Launcher and the logs do not change.

## When something does not work

1. `fastpad-monitor --check` checks dependencies, graphical session, controllers and configuration.
2. In **Behavior**, turn on **Enable debug logs**, repeat the problem and use **Open logs folder**
   (`~/.local/state/fastpad/`).
3. Service status: `systemctl --user status fastpad.service`.
