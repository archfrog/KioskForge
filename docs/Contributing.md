# Contributing to KioskForge
This chapter presents some basic information on how to contribute to KioskForge.

## Philosophy
KioskForge is designed and implemented using three primary requirements:

1. The script must be completely reliable.  This is why we use Python and its exception handling instead of, say, a Bash script.
2. The script must be as user-friendly as possible.  Most people who need a kiosk aren't particularly tech savvy.
3. The script must be portable to all major platforms, Windows and Linux in particular.

It does not matter the least if the script is ugly, a bit clumsy, or somewhat suboptimal in terms of execution speed or algorithms.
People probably only use the script occasionally, so it doesn't matter if the UI doesn't win any design contests.

## Developing
Contributions to KioskForge are very welcome via GitHub pull requests (PRs), bug reports, suggestions, or other contributions.

### Preparation
To prepare for developing on KioskForge, follow this procedure:

1. Install [Python v3.13.13](https://www.python.org/downloads) (to be able to use Python globally).
2. Install [uv](https://github.com/astral-sh/uv) as per the `Installation` section on that page.
3. Create and/or change directory to the parent directory of where you want the KioskForge sources to live.
4. Check out the KioskForge repository using Git: `git clone https://github.com/archfrog/KioskForge`
5. Change into the KioskForge folder: `cd KioskForge`
6. Activate the virtual environment on Windows: `.venv\Scripts\activate`
7. Activate the virtual environment on Linux/Mac: `source .venv/bin/activate`
8. Download and install required dependencies: `uv sync`
9. Run the static analyzers (but not the unit tests) on Windows: `uv run check`
10. Run the static analyzers and the unit tests on Linux: `uv run check.py`

### Dependencies
The actual list of [PyPi](https://pypi.org) packages that KioskForge uses is as follows:

| PyPi Package              | Description                                                                                    |
| ------------------------- | ---------------------------------------------------------------------------------------------- |
| `bcrypt`                  | A password hashing algorithm used to hash the user's password before forging the kiosk.        |
| `MyPy`                    | A static source code analyzer, which can detect a lot of potential issues in the code.         |
| `PyInstaller`             | Generates the single-file `.exe` for running KioskForge on Windows without installing Python.  |
| `pyinstaller-versionfile` | Generates a version file, for use by `PyInstaller`, which contains `.exe` version information. |
| `pylint`                  | A static source code linter, which primarily attempts to ensure good code quality.             |
| `pyrefly`                 | Yet another static source code analyzer, which catches stuff that the others don't.            |

### Environment
Set up these environment variables:

| Environment Variable      | Value | Explanation                                                                             |
| ------------------------- | ----- | --------------------------------------------------------------------------------------- |
| `PYTHONDONTWRITEBYTECODE` | `1`   | Disable the generation of needless Python byte-code files everywhere.                   |
| `RAMDISK`                 | path  | A temporary folder, preferably on a RAM disk.  This is used for caching tool data, etc. |

These environment variables should be set at all times when working on KioskForge, especially when using the `build.py` and
`check.py` development scripts.

Run the script `check.py` on all platforms to make MyPy, pylint, and Pyrefly check the code and report any discovered issues.
The script finishes by running the unit tests.  The `check.py` script is run with the command: `uv run check.py`.

### Source Code
The scripts in the project folder (`KioskForge.py`, `KioskSetup.py`, etc.) are thin: They parse the command line and call the
library `kiosklib`, which is where the actual work is done.  The library is divided into six packages:

| Package              | Contents                                                                                           |
| -------------------- | -------------------------------------------------------------------------------------------------- |
| `kiosklib.core`      | Errors, logging, files, the runner that starts programs, and the layout of the kiosk (`paths.py`). |
| `kiosklib.config`    | The options of a kiosk (`kiosk.py`), the kiosk file reader and writer, and the password hashing.   |
| `kiosklib.medium`    | Recognizes and prepares the installation medium (used by `KioskForge.py` on the desktop computer). |
| `kiosklib.forge`     | The forge process: Actions, the script that executes them, and the steps that create them.         |
| `kiosklib.runtime`   | What runs on the kiosk after it has been forged: Startup, the desktop monitor, maintenance, etc.   |
| `kiosklib.discovery` | The protocol, the server, and the client used to discover kiosks on the local network.             |

Everything is built on top of `kiosklib.core` and `kiosklib.config`.

Some rules that keep the code easy to test and safe to change:

1. **Programs are started through a runner.**  Code that needs to start a program is handed a `Runner` (`kiosklib.core.invoke`)
   by its creator and never uses `subprocess` directly.  The scripts use `SystemRunner`; the unit tests use a runner that merely
   records the commands, which is how the tests check what a script would do without doing it.
2. **The kiosk user and its folders are defined in `kiosklib/core/paths.py` only.**  Never write `/home/kiosk` or `"kiosk"`
   elsewhere, use `KioskPaths` instead.  The one exception is `kiosk-booter.py`, which cannot use the library as it is the
   script that installs it.
3. **The options of a kiosk are typed attributes of the `Kiosk` class.**  A new option is added in `kiosklib/config/kiosk.py`
   as `self.name = self.add(SomeField("name", ...))`, after which MyPy knows the type of `kiosk.name.data`.
4. **Scripts that run on the kiosk derive from `KioskScript`** (`kiosklib.runtime.kioskscript`), which checks the platform, the
   privileges, and the arguments, and loads the kiosk file.

#### Adding a Step to the Forge Process
The forge process is a list of steps (`FORGE_STEPS` in `kiosklib/forge/plan.py`).  Each step is a small class, found in one of
the modules in `kiosklib/forge/steps`, that examines the options of the kiosk and returns the actions to execute:

```python
class BluetoothStep(ForgeStep):
	"""Disables Bluetooth unless the kiosk needs it."""

	def applies(self, context : ForgeContext) -> bool:
		return not context.kiosk.bluetooth.data

	def _build(self, context : ForgeContext, script : ActionList) -> None:
		script += ExternalAction("Disabling Bluetooth.", "systemctl disable --now bluetooth.service")
```

To add a step, write the class, insert an instance of it at the right position in `FORGE_STEPS` (the order matters), and add
tests to `tests/test_forgeplan.py`.  A step never changes the system itself: It only creates actions, which is why a complete
forge script can be built, and examined, by a unit test on any computer.

### Unit Tests
The unit tests live in the `tests` folder and only use `unittest` from the Python standard library.  To run the tests without
running the static analyzers, use this command in the project folder:

```bash
python -m unittest discover --start-directory tests --top-level-directory .
```

A few things worth knowing about the tests:

1. The tests never change the computer they run on: They work in temporary folders and never start `apt`, `snap`, `ufw`, etc.
2. Tests of things that only exist on the kiosk (file owners, signals, the Linux-only scripts) are skipped on Windows.
3. A bug fix should come with a test that fails without the fix.  Please test the real code: Don't add code to KioskForge
   whose only purpose is to make a test pass.  Use the `RecordingRunner` and the `RecordingLogger` found in `tests/support.py`
   to observe what the code does.
4. The `tests` folder is neither copied to the kiosk nor included in the Windows program.
5. The unit tests have been disabled on Windows because they failed because Claude Fable has no Windows environment to test in.

Run the script `build.py` (Windows only) to build the platform-specific installer, which is normally downloadable from
[KioskForge.org](https://kioskforge.org).

**NOTE**:
The `build.py` takes an option, `--ship`, which you should not attempt to use.  It builds the Windows setup program using
[Inno Setup](https://jrsoftware.org/isinfo.php) and updates the documentation on my personal web server, so it *will* fail on your
equipment as you don't have the SSH configuration and key to my personal web server...

Development is currently done on a Windows 11 computer.  Linux support is limited, but I'll be happy to help.
