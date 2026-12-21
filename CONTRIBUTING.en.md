# Contributing

[Português](CONTRIBUTING.md)

The code (comments and docstrings) is in Portuguese; text shown to the user is written in English and translated. The
public documents exist in both languages: each `NAME.md` in Portuguese has a `NAME.en.md` in English next to it.
Start with the [documentation](docs/README.en.md): the [overview](docs/architecture/visao-geral.en.md) says which module
does what, and the [decisions](docs/architecture/decisoes.en.md) say why things are the way they are.

## Translation

- Every text shown to the user goes in `_("English")` (`from i18n import _`), with placeholders and never concatenated:
  `_("Open {name}?").format(name=name)`. Names saved in the JSON and log messages stay out.
- After changing texts: `python3 tools/translations.py update` and translate what was left empty in `po/pt_BR.po`;
  `python3 tools/translations.py check` points out what is missing. The `.mo` is generated at install time and does not
  go into git.

## Documents

- A change to a public document is made in both languages, in the same commit. Links in an English document point to
  the English documents.
- `tests/system/test_public_docs_languages.py` checks that every public document has both versions and that their links
  point to files that exist.

## Layers

The modules live in `src/` and are imported from there (`from config.store import STORE`). Who may import whom is in the
[overview](docs/architecture/visao-geral.en.md) and is checked by `tests/system/test_dependency_rules.py`; a new file
in `src/` goes into that table. Only `config/store.py` reads and writes `config.json`; changing its format requires a
migration and tests.

## Tests

- Every fix or new feature gets a test, which checks behaviour (it does not search for text in the code). Where to put
  each test and the profiles are in the [testing strategy](docs/testing/estrategia.en.md).
- Screen tests run only in an `Xvfb`, with isolated `HOME` and `XDG_RUNTIME_DIR`: they touch neither your configuration
  nor your screen. Those that create a virtual controller (`uinput`) only run with `GAMEPAD_TEST_UINPUT=1`.
- Commands:

```bash
python3 -m pytest                                  # only the tests without a screen, fast
python3 tools/run-tests.py --affected              # what depends on what changed in git
python3 tools/run-tests.py -j 8                    # the full suite
tools/tests-validate.sh                            # syntax, full suite, temporary .deb and ZIP
```

`tools/run-limited.py COMMAND` runs the command leaving part of the CPU free, so you can use the computer while the tests
run.

## Local defaults

To run from the source code with defaults other than those of a fresh install, see [dev/README.en.md](dev/README.en.md).
