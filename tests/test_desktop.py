#!/usr/bin/env python3
#**********************************************************************************************************************************
# BSD 3-Clause License for KioskForge - https://kioskforge.org:
#
# Copyright © 2024-2026 The KioskForge Team.
#
# Redistribution and use in source and binary forms, with or without modification, are permitted provided that the following
# conditions are met:
#
# 1. Redistributions of source code must retain the above copyright notice, this list of conditions and the following disclaimer.
#
# 2. Redistributions in binary form must reproduce the above copyright notice, this list of conditions and the following disclaimer
#    in the documentation and/or other materials provided with the distribution.
#
# 3. Neither the name of the copyright holder nor the names of its contributors may be used to endorse or promote products derived
#    from this software without specific prior written permission.
#
# THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS "AS IS" AND ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT
# NOT LIMITED TO, THE IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS FOR A PARTICULAR PURPOSE ARE DISCLAIMED. IN NO EVENT SHALL
# THE COPYRIGHT HOLDER OR CONTRIBUTORS BE LIABLE FOR ANY DIRECT, INDIRECT, INCIDENTAL, SPECIAL, EXEMPLARY, OR CONSEQUENTIAL DAMAGES
# (INCLUDING, BUT NOT LIMITED TO, PROCUREMENT OF SUBSTITUTE GOODS OR SERVICES; LOSS OF USE, DATA, OR PROFITS; OR BUSINESS
# INTERRUPTION) HOWEVER CAUSED AND ON ANY THEORY OF LIABILITY, WHETHER IN CONTRACT, STRICT LIABILITY, OR TORT (INCLUDING NEGLIGENCE
# OR OTHERWISE) ARISING IN ANY WAY OUT OF THE USE OF THIS SOFTWARE, EVEN IF ADVISED OF THE POSSIBILITY OF SUCH DAMAGE.
#**********************************************************************************************************************************

import contextlib
import io
import os
import sys
import threading
import time
import unittest
from typing import Callable, List
from unittest import mock

import KioskDesktop
from kiosklib.config.kiosk import Kiosk
from kiosklib.core.errors import KioskError
from kiosklib.core.invoke import Result
from kiosklib.core.paths import KioskPaths
from kiosklib.core.version import Version
from kiosklib.runtime.monitor import ChromiumProgram, CustomProgram, Monitor, Program, SHUTDOWN_SIGNAL
from kiosklib.runtime.signal import Signal
from tests.support import FolderTestCase, POSIX, RecordingLogger, RecordingRunner, group_name, kiosk_paths, user_name


class ScriptProgram(Program):
	"""A program, which is a piece of Python code, that the monitor under test launches."""

	def __init__(self, code : str) -> None:
		super().__init__(Kiosk(Version("Test")))
		self.__code = code

	@property
	def command(self) -> List[str]:
		return [sys.executable, "-c", self.__code]

	@property
	def description(self) -> str:
		return "test program"


def wait_until(condition : Callable[[], object], timeout : float = 20.0) -> bool:
	"""Waits until 'condition()' returns a true value.  Returns False if that does not happen in time."""
	deadline = time.monotonic() + timeout
	while time.monotonic() < deadline:
		if condition():
			return True
		time.sleep(0.01)
	return False


def process_exists(pid : int) -> bool:
	try:
		os.kill(pid, 0)
	except ProcessLookupError:
		return False
	return True


def kiosk_create(**options : str) -> Kiosk:
	kiosk = Kiosk(Version("Test"))
	for (name, value) in options.items():
		kiosk.assign(name, value)
	return kiosk


class ProgramTests(unittest.TestCase):
	"""Tests the command lines of the programs that the monitor launches."""

	def test_chromium_command(self) -> None:
		kiosk = kiosk_create(command="https://example.org/?a=1&b=two words", chromium_autoplay="false", wear_reduction="false")
		with mock.patch("kiosklib.runtime.monitor.shutil.which", return_value="/snap/bin/chromium"):
			command = ChromiumProgram(kiosk).command
		self.assertEqual(command[0], "/snap/bin/chromium")
		self.assertIn("--kiosk", command)
		# The URL is a single word, the last one, no matter what characters it contains.
		self.assertEqual(command[-1], "https://example.org/?a=1&b=two words")
		self.assertNotIn("--autoplay-policy=no-user-gesture-required", command)
		self.assertFalse(any(word.startswith("--disk-cache-dir") for word in command))

	def test_chromium_command_with_options(self) -> None:
		kiosk = kiosk_create(chromium_autoplay="true", wear_reduction="true")
		command = ChromiumProgram(kiosk).command
		self.assertIn("--autoplay-policy=no-user-gesture-required", command)
		self.assertIn("--disk-cache-dir=/tmp/Chromium", command)
		self.assertEqual(ChromiumProgram(kiosk).description, "Chromium web browser")

	def test_custom_command_is_relative_to_home_folder(self) -> None:
		program = CustomProgram(kiosk_create(command="Application/Launcher.py --volume 'very loud'"))
		self.assertEqual(program.command, ["/home/kiosk/Application/Launcher.py", "--volume", "very loud"])
		self.assertEqual(program.description, "user-defined program")

	def test_custom_command_with_absolute_path(self) -> None:
		self.assertEqual(CustomProgram(kiosk_create(command="/usr/bin/xterm")).command, ["/usr/bin/xterm"])

	def test_custom_command_follows_the_kiosk_layout(self) -> None:
		program = CustomProgram(kiosk_create(command="Application/../Other/run.sh"), KioskPaths("museum", "/srv/museum"))
		self.assertEqual(program.command, ["/srv/museum/Other/run.sh"])

	def test_custom_command_that_is_malformed(self) -> None:
		with self.assertRaises(KioskError):
			_ = CustomProgram(kiosk_create(command="Launcher.py 'unbalanced")).command


@unittest.skipUnless(POSIX, "The monitor relies on POSIX signals and file owners")
class MonitorTests(FolderTestCase):
	"""Tests the 'Monitor' class by letting it launch, watch, restart, and stop real processes."""

	def setUp(self) -> None:
		super().setUp()
		self.logger = RecordingLogger()
		self.runner = RecordingRunner()
		# NOTE: X11 has just been used unless a test says otherwise.
		self.runner.reply("xprintidle", Result(0, "0"))
		self.signal = Signal(SHUTDOWN_SIGNAL, user_name(), group_name(), self.folder)
		self.launches = self.path("launches.txt")
		# Every launch of the program appends its process id to a file so that the tests can follow what happens.
		self.record = f"import os\nwith open({self.launches!r}, 'a') as stream:\n\tstream.write(str(os.getpid()) + '\\n')\n"

	def pids(self) -> List[int]:
		try:
			with open(self.launches, "rt", encoding="ascii") as stream:
				return [int(line) for line in stream.read().split()]
		except FileNotFoundError:
			return []

	def monitor(self, code : str, timeout : int = 0, startup : float = 0.05, grace : float = 10.0) -> Monitor:
		program = ScriptProgram(self.record + code)
		return Monitor(self.logger, self.runner, program, timeout, self.signal, startup=startup, interval=0.01, grace=grace)

	def run_in_thread(self, monitor : Monitor) -> threading.Thread:
		thread = threading.Thread(target=monitor.run, daemon=True)
		thread.start()
		return thread

	def shut_down(self, thread : threading.Thread) -> None:
		"""Asks the monitor to shut down, the way 'KioskUpdate.py' does it, and waits for it to comply."""
		self.signal.create()
		thread.join(20)
		self.assertFalse(thread.is_alive(), "The monitor did not shut down")
		# The monitor removes the signal to tell the sender that it has shut down.
		self.assertFalse(self.signal.exists)

	def test_x_idle_time(self) -> None:
		self.runner.reply("xprintidle", Result(0, "12999"))
		self.assertEqual(self.monitor("pass").x_idle_time(), 12)
		self.assertEqual(self.runner.commands, ["xprintidle"])

	def test_x_idle_time_failures(self) -> None:
		for result in [Result(1, "couldn't open display"), Result(0, "not a number"), Result(0, "")]:
			self.runner.reply("xprintidle", result)
			with self.assertRaises(KioskError):
				self.monitor("pass").x_idle_time()

	def test_restarts_program_that_exits_normally(self) -> None:
		# NOTE: A program that exited with status zero (the user closed it) was never restarted: The screen stayed empty.
		thread = self.run_in_thread(self.monitor("raise SystemExit(0)"))
		self.assertTrue(wait_until(lambda: len(self.pids()) >= 3), "The program was not restarted")
		self.shut_down(thread)
		self.assertTrue(any("exited with status 0" in error for error in self.logger.errors))

	def test_restarts_program_that_crashes(self) -> None:
		thread = self.run_in_thread(self.monitor("raise SystemExit(3)"))
		self.assertTrue(wait_until(lambda: len(self.pids()) >= 2), "The program was not restarted")
		self.shut_down(thread)
		self.assertTrue(any("exited with status 3" in error for error in self.logger.errors))

	def test_does_not_restart_a_crashing_program_in_a_tight_loop(self) -> None:
		thread = self.run_in_thread(self.monitor("raise SystemExit(1)", startup=0.5))
		time.sleep(0.6)
		self.shut_down(thread)
		# At most one launch per 'startup' period: One at once, one after 0.5 seconds, and with luck one more.
		self.assertLessEqual(len(self.pids()), 3)

	def test_shut_down_terminates_running_program(self) -> None:
		thread = self.run_in_thread(self.monitor("import time\ntime.sleep(300)"))
		self.assertTrue(wait_until(lambda: len(self.pids()) == 1))
		(pid,) = self.pids()
		self.assertTrue(process_exists(pid))
		self.shut_down(thread)
		# The program has been terminated AND reaped: It is not left behind as a zombie process.
		self.assertFalse(process_exists(pid))
		self.assertEqual(len(self.pids()), 1)

	def test_kills_program_that_ignores_termination(self) -> None:
		ready = self.path("ready")
		code = (
			"import signal, time\n"
			"signal.signal(signal.SIGTERM, signal.SIG_IGN)\n"
			f"open({ready!r}, 'w').close()\n"
			"time.sleep(300)\n"
		)
		thread = self.run_in_thread(self.monitor(code, grace=0.2))
		self.assertTrue(wait_until(lambda: os.path.exists(ready)))
		(pid,) = self.pids()
		self.shut_down(thread)
		self.assertFalse(process_exists(pid))

	def test_restarts_program_that_has_been_idle_for_too_long(self) -> None:
		# X11 reports that nobody has touched the kiosk for 999 seconds, which is more than the timeout of 60 seconds.
		self.runner.reply("xprintidle", Result(0, "999000"))
		thread = self.run_in_thread(self.monitor("import time\ntime.sleep(300)", timeout=60))
		self.assertTrue(wait_until(lambda: len(self.pids()) >= 2), "The idle program was not restarted")
		first = self.pids()[0]
		self.shut_down(thread)
		# The idle program was stopped before the next one was started and the idle timer of X11 was reset.
		self.assertFalse(process_exists(first))
		self.assertIn("xset s reset", self.runner.commands)

	def test_does_not_restart_program_that_is_in_use(self) -> None:
		self.runner.reply("xprintidle", Result(0, "5000"))
		thread = self.run_in_thread(self.monitor("import time\ntime.sleep(300)", timeout=60))
		self.assertTrue(wait_until(lambda: len(self.pids()) == 1))
		time.sleep(0.3)
		self.shut_down(thread)
		self.assertEqual(len(self.pids()), 1)
		self.assertNotIn("xset s reset", self.runner.commands)

	def test_idle_time_is_not_checked_when_timeout_is_disabled(self) -> None:
		thread = self.run_in_thread(self.monitor("import time\ntime.sleep(300)", timeout=0))
		self.assertTrue(wait_until(lambda: len(self.pids()) == 1))
		time.sleep(0.2)
		self.shut_down(thread)
		self.assertEqual(self.runner.commands, [])

	def test_returns_at_once_if_already_asked_to_shut_down(self) -> None:
		self.signal.create()
		self.monitor("pass").run()
		self.assertEqual(self.pids(), [])
		self.assertFalse(self.signal.exists)

	def test_program_that_cannot_be_started(self) -> None:
		class MissingProgram(ScriptProgram):
			"""A program that does not exist."""

			@property
			def command(self) -> List[str]:
				return ["/no/such/program"]

		monitor = Monitor(self.logger, self.runner, MissingProgram(""), 0, self.signal, startup=0.05, interval=0.01)
		with self.assertRaises(KioskError) as context:
			monitor.run()
		self.assertIn("Unable to start test program", context.exception.text)

	def test_failure_stops_program_and_removes_pending_signal(self) -> None:
		# The idle time cannot be read (X11 died): The monitor must stop the program before passing the error on.
		self.runner.reply("xprintidle", Result(1, "couldn't open display"))
		with self.assertRaises(KioskError):
			self.monitor("import time\ntime.sleep(300)", timeout=60).run()
		(pid,) = self.pids()
		self.assertFalse(process_exists(pid))


@unittest.skipUnless(sys.platform == "linux", "KioskDesktop.py only runs on the Linux kiosk")
class DesktopScriptTests(FolderTestCase):
	"""Tests the 'KioskDesktop.py' script: What it does before it hands over to the monitor (which is not started here)."""

	def setUp(self) -> None:
		super().setUp()
		self.logger = RecordingLogger()
		self.runner = RecordingRunner()
		self.enterContext(mock.patch("os.geteuid", return_value=1000))
		self.enterContext(contextlib.redirect_stdout(io.StringIO()))
		self.monitors : List[Monitor] = []
		self.enterContext(mock.patch.object(Monitor, "run", autospec=True, side_effect=self.monitors.append))

	def main(self, **options : str) -> None:
		kiosk_create(**options).save(self.path("KioskForge.kiosk"))
		KioskDesktop.KioskDesktop(self.runner, kiosk_paths(self.folder))._main(self.logger, self.folder, [])

	def test_disables_screen_blanking_and_starts_monitor(self) -> None:
		self.main(type="web")
		self.assertEqual(self.runner.commands, ["xset s off", "xset s noblank", "xset -dpms"])
		self.assertEqual(len(self.monitors), 1)

	def test_rotates_screen(self) -> None:
		self.main(type="web", screen_rotation="flip")
		self.assertEqual(self.runner.commands[-1], "xrandr --output HDMI-1 --rotate inverted")
		self.runner.commands.clear()
		self.main(type="x11", command="Application/Launcher.py", screen_rotation="left")
		self.assertEqual(self.runner.commands[-1], "xrandr --output HDMI-1 --rotate left")

	def test_refuses_kiosk_types_without_a_desktop(self) -> None:
		with self.assertRaises(KioskError):
			self.main(type="cli", command="Application/Launcher.py")
		self.assertEqual(self.monitors, [])

	def test_failing_to_configure_x11_is_an_error(self) -> None:
		self.runner.reply("xset", Result(1, "xset:  unable to open display"))
		with self.assertRaises(KioskError):
			self.main(type="web")
		self.assertEqual(self.monitors, [])

	def test_refuses_to_run_as_root(self) -> None:
		with mock.patch("os.geteuid", return_value=0):
			with self.assertRaises(KioskError):
				self.main(type="web")
		self.assertEqual(self.runner.commands, [])


if __name__ == "__main__":
	unittest.main()
