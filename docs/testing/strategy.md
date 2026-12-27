# Testing strategy

How the suite is organized, how to run it without weighing on the computer and where to put a new test. The everyday
commands are in [CONTRIBUTING.md](../../CONTRIBUTING.md); the reasons and the details are here.

## Principles

- **A test is worth the behaviour it protects.** It checks what the program does, never searches for text in the code.
  Rules about the structure of the code (layers, names, translations) live in `tests/system/`, read through the AST.
- **Never loosen a test to make it green.** If stuck, stop and report.
- **No false green.** A missing Xvfb, or a process that collected no test, counts as a failure in the report; a missing
  optional dependency becomes an explicit, counted *skip*.
- **Conservative selection.** When in doubt about what a change affects, run more, never less. The full suite is the
  reference and is mandatory when closing each version.
- **Every fix or new feature gets a test;** before refactoring a piece of code, it is covered by behaviour tests.
- **The real system is never touched:** the developer uses the installed version while the tests run.

## Quality of a test

The goal is neither fewer tests nor more: it is to catch the defects that matter at the lowest reasonable cost to
maintain and to run. That is why a test that checks nothing, or a slow one running at the wrong time, is not tolerated:
it is fixed, replaced or moved to another profile. This policy comes from the audit of the beta.13 tests.

**Signs of an inadequate test:**

- it passes even with the feature broken;
- the *mock* replaces exactly the part that should be checked;
- it checks an internal or cosmetic detail instead of what the user sees and can do;
- an expectation that no longer matches the program, or it checks something that no longer exists;
- it repeats another test with small variations for no reason;
- a fixed wait where waiting for a condition would do;
- heavy setup repeated needlessly.

**Decisions about an existing test:** keep (it protects something valid and is well done), fix (the scenario matters,
the test does not), consolidate (overlapping coverage: merge without losing scenarios), replace (there is a more reliable
way to check), remove (the behaviour is gone, or the coverage is provably in another test, which is named) or
investigate (evidence is missing). Slowness is not a reason to remove: it is a reason to make the test cheaper or run it
in the right profile.

**Deliberate breakage:** for the critical rules, break the behaviour on purpose (without leaving the change in the code)
and check that some test fails. That is how beta.13 found gaps.

**Cost:** GTK, Xvfb, real processes and the system only when the behaviour depends on them. Do not trade an important
integration test for an artificial unit test just to save time.

**A new test** covers a behaviour that was missing; it never exists just to raise the count.

## Isolation

`tests/conftest.py` is imported before any test module and:

- points `HOME`, `XDG_RUNTIME_DIR`, `XDG_CONFIG_HOME` and the other `XDG_*` to a temporary folder of the session, before
  `src/` computes paths; removes `DISPLAY` and `WAYLAND_DISPLAY`;
- checks this isolation on every test and restores the environment at the end (fixture `isolated_env`);
- compiles the translations of `po/` into a session folder and sets `LANGUAGE=pt_BR`: the screens are checked as the
  developer sees them. A test of the screen in English opens a process with `LANGUAGE=en`
  (`tests/support/language_support.py`).

Screens only in Xvfb, through `tests/support/gui_support.py`; whatever depends on the window manager starts one there (Muffin or
Metacity), through `window_support.py`. Tests with a virtual controller (`uinput`) only with
`GAMEPAD_TEST_UINPUT=1`. The personal defaults of `dev/local-defaults.json` do not apply in the tests.

## Folders: the folder says the type

| Folder | Type | Marker |
|---|---|---|
| `tests/unit/` | pure rule, no GTK, processes or waits | `unit` |
| `tests/integration/` | threads, real processes, locked files | `integration` |
| `tests/system/` | package, scripts, tools, code rules (AST) | `system` |
| `tests/gui/<area>/` | opens a screen; **one file per process** | `gui` |
| `tests/hardware/` | real virtual controller | `uinput` |
| `tests/support/` | shared helpers | — |

The markers come from the folder; `slow` (more than 3 s) goes in the file itself (`pytestmark`). Screen areas:
`launcher`, `config`, `remap`, `common` (both screens and the components) and `tools`.

**One screen file per process:** in a single process, screen tests contaminate each other and the suite hangs. That is
why `conftest.py` only collects a file from `gui/` or `hardware/` when it is passed explicitly, and
`tools/run-tests.py` runs each one in its own process, in parallel. Do not replace this with
`pytest-xdist --dist loadfile` without proving that it solves the contamination.

## Profiles

`tools/run-tests.py` (the selection is in `tools/select_tests.py`):

| Profile | Runs | When |
|---|---|---|
| `--affected` | the screenless tests linked, through the imports, to what changed in git; the screen tests of the areas touched | at each edit and commit (`--no-gui` for a screenless rule: seconds) |
| `--profile task` | all screenless tests; the screen tests of the areas touched | a broad change (with `--since REF`, to count its commits) |
| `full` (default) | everything | before a merge and when preparing a version (`tools/tests-validate.sh`) |

- The report ends with "Execução completa" (full run) or "Execução parcial" (partial run) and says what was left out:
  always say which profile ran.
- The selection widens when in doubt: a change to the test infrastructure, or a file with no area or that no test
  mentions, runs the full suite; a change in a document in use runs only the tests of the documents
  (links and files cited, in `tests/system/test_docs_links.py`), and in the journals and audits nothing runs.
- Outside these two moments, a selection widened to the full suite is not run: pass the test files or folders
  linked to the change. What was left out is checked before merging the feature.
- `--dry-run` shows the selection without running; `--changed FILE...` replaces git with a list.
- Files and folders of `tests/` passed to `run-tests.py` are the selection: only they run, each screen file in its own
  process (`python3 tools/run-limited.py python3 tools/run-tests.py FILE_OR_FOLDER...`). They do not combine with
  `--profile`/`--affected`; a single test (`FILE::test`) is refused: pass the file and filter with `-- -k name`.
- `tools/tests-validate.sh` is the validation for merging and closing: syntax, full suite, and the `.deb` and the ZIP built in a
  temporary folder.

## Limited CPU

The tests run with the free CPU minus 10%: the developer uses the computer (sometimes plays games) while they run.
`tools/run-limited.py` measures every 2 s what the other programs use and adjusts the limit, imposed by systemd on all
the processes of the command. With less than 12% of the machine left for it, the tests that measure time would fail for no
reason: it waits, still measuring, and starts by itself after three measurements in a row with room. It gives up after 60 minutes, with exit code 75
(`--wait MINUTES` changes that; `--wait 0` gives up at once). Run the suite and everything heavy through it, in the background when the machine is busy.

## Waits

- Wait for a condition: `gui_support.wait_shown(window)` (the window appeared and its size stopped changing),
  `pump_until(condition)` or `wait_for(condition)`.
- A fixed wait only to check that something does **not** happen, or when the interval is what is being measured.

## Where to put a new test

1. Choose the folder by type (table above); a screen test goes in its area.
2. Name it after the feature (`test_launcher_focus.py`), never after the version; names do not repeat across folders.
3. A new file in `src/` needs an area in `SRC_AREAS` (`tools/select_tests.py`; a test checks it). A screen test that
   imports a module must be in one of its areas.
4. A new screen goes into `tests/gui/common/test_focus_navigator_gui.py`, which checks that every item can be reached
   with the controller.
