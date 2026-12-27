# Themes for the login and lock screens

Request of 2026-12-26: let the user change these screens and put their own themes in them. **For the future: a note, not an approved plan.**

Asked for on the same day, and best designed together:

- more than one background image, taking turns (at each opening, or with time);
- some information on the screens, to be chosen.

To be defined with the developer: what a theme can change (colours, background, sizes, position of the parts), whether it is a file or options in the
settings, and how to share one.

Care: the login screen runs before anyone logs in, as another user, so a theme cannot bring code, only values and pictures, and a broken one must fall back to
the default.

Starting point in the code: `resources/themes/default/login.css`, `ui/login/screen.py` and `ui/login/scale.py`.
