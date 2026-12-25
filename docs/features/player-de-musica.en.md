# Music player

[Português](player-de-musica.md)

Requested by the developer on 2026-12-25, for the future: integrate background music into the Launcher in some way, from downloaded playlists
or YouTube. **A note, not an approved plan.**

**What they want to do from the Launcher:**

- search for a song or a playlist;
- set the order in which they play, shuffled or on repeat;
- skip, pause, resume and stop;
- the other functions of a basic music player.

**What already exists:** in mouse mode, a button can be given play or pause, next track, previous track and volume, which act on whichever player
is open. The Launcher neither plays nor searches for music.

**To decide:**

- Whether to do both sources or one first: files on the computer or YouTube.
- Where it lives: a Launcher tab, an item in the [status bar](barra-de-status.en.md) or both.
- What happens to the music when a game opens: it goes on, gets quieter or pauses.
- Whether there are controller shortcuts to skip and pause with the game open.

**How to start:** by the rule of [integrating before creating](README.en.md#integrate-before-creating). Candidates, remembered by Claude and **not
verified**: controlling an already installed player through MPRIS (D-Bus), or playing with `mpv` without a window. For YouTube, first check what
the terms of use allow and how much the solution depends on tools that stop working when the site changes.
