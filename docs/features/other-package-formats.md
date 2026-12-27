# F19 · Packages for other systems

Requested on 2026-12-23: in the future, maybe, have FastPad in the most popular formats of other systems. It is a
possibility, not a certainty.

| Format | For whom | Note |
|---|---|---|
| RPM | Fedora, openSUSE | Named in the request. Dependency names differ between the two |
| AUR (`PKGBUILD`) | Arch, Manjaro, CachyOS | Candidate for the "other one" in the request; it is a published recipe, not a ready package |
| Flatpak | any distribution, through Flathub | The most work: the sandbox hides the system's processes, and opening programs requires `flatpak-spawn --host` |
| Snap | Ubuntu | A candidate, with isolation limits similar to Flatpak's |

RPM and AUR are similar to the `.deb`: they install on the system, with the service, the udev rule and full Bluetooth.

Starting point in the code: `tools/build-deb.sh` builds the package without file lists, and `tools/install-manual.sh`
already installs on systems without APT, with the dependency names for Fedora, Arch and openSUSE.

To be decided: which formats, where to publish, who tests on each system, and what changes outside Cinnamon and X11.
