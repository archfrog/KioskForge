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
import unittest
from typing import List
from unittest import mock

import KioskUpdate
from kiosklib.config.kiosk import Kiosk
from kiosklib.core.errors import CommandError, KioskError
from kiosklib.core.invoke import Result
from kiosklib.core.version import Version
from kiosklib.runtime import maintenance
from kiosklib.runtime.maintenance import Maintenance, snaps_disabled
from kiosklib.runtime.monitor import SHUTDOWN_SIGNAL
from kiosklib.runtime.signal import Signal
from tests.support import FolderTestCase, POSIX, RecordingLogger, RecordingRunner, group_name, kiosk_paths, user_name

SNAP_LIST = """
Name               Version           Rev    Tracking         Publisher    Notes
bare               1.0               5      latest/stable    canonical**  base
chromium           138.0.7204.100    3190   latest/stable    canonical**  disabled
chromium           139.0.7258.66     3203   latest/stable    canonical**  -
core22             20250612          2046   latest/stable    canonical**  base,disabled
core22             20250730          2083   latest/stable    canonical**  base
snapd              2.70              24724  latest/stable    canonical**  snapd
garbage line
""".strip()


class SnapTests(unittest.TestCase):
	"""Tests the parsing of the output of 'snap list --all'."""

	def test_snaps_disabled(self) -> None:
		self.assertEqual(snaps_disabled(SNAP_LIST), [("chromium", "3190"), ("core22", "2046")])

	def test_snaps_disabled_ignores_malformed_lines(self) -> None:
		# NOTE: A line with an unexpected number of columns used to crash the daily maintenance with 'ValueError'.
		self.assertEqual(snaps_disabled("Name Version Rev Tracking Publisher Notes\nshort line\n"), [])
		self.assertEqual(snaps_disabled(""), [])
		self.assertEqual(snaps_disabled("No snaps are installed yet."), [])


class MaintenanceTests(FolderTestCase):
	"""Tests the 'Maintenance' class: Every command is recorded, none is started."""

	def setUp(self) -> None:
		super().setUp()
		self.logger = RecordingLogger()
		self.runner = RecordingRunner()
		self.runner.reply("snap list", Result(0, SNAP_LIST))
		# NOTE: 'lsof' exits with status one when nobody holds the 'apt' lock.
		self.runner.reply("lsof", Result(1))
		# The package server is reachable and nobody ever sleeps.
		self.enterContext(mock.patch("kiosklib.forge.actions.apt_unavailable", return_value=False))
		self.enterContext(mock.patch("kiosklib.forge.actions.time.sleep"))
		self.enterContext(contextlib.redirect_stdout(io.StringIO()))
		os.mkdir(self.path("cache"))
		# The signal is only used by the POSIX-only tests below so its owner does not matter here.
		self.signal = Signal(SHUTDOWN_SIGNAL, "kiosk", folder=self.folder)
		self.maintenance = Maintenance(self.logger, self.runner, self.signal, self.path("cache"))

	def packages(self) -> List[str]:
		"""Returns the 'apt' commands that were started."""
		return [command for command in self.runner.commands if command.startswith("apt")]

	def test_snap_cleanup_removes_disabled_revisions(self) -> None:
		self.maintenance.snap_cleanup()
		self.assertEqual(
			self.runner.commands,
			["snap list --all --color=never --unicode=never", "snap remove chromium --revision=3190", "snap remove core22 --revision=2046"]
		)

	def test_snap_cleanup_empties_the_snap_cache(self) -> None:
		self.write("cache/0123abcd", "a downloaded snap")
		self.write("cache/4567efab", "another downloaded snap")
		os.mkdir(self.path("cache", "folder"))
		self.maintenance.snap_cleanup()
		self.assertEqual(os.listdir(self.path("cache")), ["folder"])
		self.assertIn("Removing snapd cache item 0123abcd.", self.logger.infos)

	def test_snap_cleanup_failure(self) -> None:
		self.runner.reply("snap list", Result(1, "error: cannot communicate with server"))
		with self.assertRaises(KioskError):
			self.maintenance.snap_cleanup()

	def test_maintain_runs_everything_in_order(self) -> None:
		self.maintenance.maintain(False)
		commands = [command for command in self.runner.commands if not command.startswith("lsof")]
		self.assertEqual(commands, [
			"snap refresh",
			"snap remove --purge cups",
			"snap list --all --color=never --unicode=never",
			"snap remove chromium --revision=3190",
			"snap remove core22 --revision=2046",
			"apt-get autoremove --purge -y",
			"apt-get update",
			"apt upgrade -y",
			"apt-get clean",
		])
		self.assertIn("Successfully purged, updated, upgraded, and cleaned all packages and all snaps.", self.logger.infos)

	def test_no_command_waits_for_an_answer(self) -> None:
		# NOTE: 'apt-get autoremove --purge' lacked '-y': It aborts when it has something to remove and nobody to ask,
		# NOTE: after which the command was retried forever with the desktop already stopped.
		self.maintenance.maintain(False)
		for command in self.packages():
			if "autoremove" in command or "upgrade" in command:
				self.assertIn("-y", command.split(), command)

	def test_daily_maintenance_gives_up_on_a_failing_command(self) -> None:
		self.runner.reply("apt-get update", Result(100, "E: Could not connect"))
		self.maintenance.maintain(False)
		self.assertEqual(len(self.runner.started("apt-get update")), maintenance.APT_ATTEMPTS)
		# The remaining commands are still executed.
		self.assertEqual(self.packages()[-2:], ["apt upgrade -y", "apt-get clean"])
		self.assertEqual(self.logger.errors, ["Unable to update package lists.", "E: Could not connect"])
		self.assertIn("Unable to purge, update, upgrade, and clean system.", self.logger.infos)

	def test_initial_maintenance_keeps_trying(self) -> None:
		# While forging, somebody is watching and network errors are common: Try until the command succeeds.
		failures = [Result(100, "E: Could not connect")] * (maintenance.APT_ATTEMPTS + 3)
		self.runner.reply("apt-get update", *failures, Result(0, "done"))
		self.maintenance.maintain(True)
		self.assertEqual(len(self.runner.started("apt-get update")), maintenance.APT_ATTEMPTS + 4)
		self.assertEqual(self.logger.errors, [])

	def test_failing_snap_refresh_is_an_error(self) -> None:
		self.runner.reply("snap refresh", Result(1, "error: cannot refresh"))
		with self.assertRaises(KioskError):
			self.maintenance.maintain(False)
		self.assertEqual(self.packages(), [])

	def test_failing_to_remove_cups_is_not_an_error(self) -> None:
		self.runner.reply("snap remove --purge cups", Result(1, 'error: snap "cups" is not installed'))
		self.maintenance.maintain(False)
		self.assertEqual(len(self.packages()), 4)


@unittest.skipUnless(POSIX, "Signals rely on POSIX file owners")
class DesktopStopTests(FolderTestCase):
	"""Tests the 'desktop_stop()' method of the 'Maintenance' class."""

	def setUp(self) -> None:
		super().setUp()
		self.logger = RecordingLogger()
		self.runner = RecordingRunner()
		self.signal = Signal(SHUTDOWN_SIGNAL, user_name(), group_name(), self.folder)

	def test_signals_desktop_and_stops_x11(self) -> None:
		# The desktop, played by this function, receives the signal and removes it once it has shut down.
		def shut_down(timeout : float) -> bool:
			del timeout
			self.assertTrue(self.signal.exists)
			self.signal.remove()
			return True

		with mock.patch.object(Signal, "wait_removed", side_effect=shut_down) as desktop:
			Maintenance(self.logger, self.runner, self.signal).desktop_stop()
		desktop.assert_called_once_with(maintenance.DESKTOP_SHUTDOWN_TIMEOUT)
		self.assertEqual(self.runner.commands, ["killall Xorg"])
		self.assertEqual(self.logger.errors, [])

	def test_stopping_x11_that_is_not_running_is_not_an_error(self) -> None:
		# NOTE: 'killall' fails when X11 is not running, which used to abort the update.
		self.runner.reply("killall", Result(1, "Xorg: no process found"))
		with mock.patch.object(Signal, "wait_removed", return_value=True):
			Maintenance(self.logger, self.runner, self.signal).desktop_stop()

	def test_continues_when_desktop_does_not_answer(self) -> None:
		with mock.patch.object(Signal, "wait_removed", return_value=False):
			Maintenance(self.logger, self.runner, self.signal).desktop_stop()
		# The stale signal is removed so that the desktop does not shut down right after the next boot.
		self.assertFalse(self.signal.exists)
		self.assertEqual(self.runner.commands, ["killall Xorg"])
		self.assertEqual(len(self.logger.errors), 1)


@unittest.skipUnless(sys.platform == "linux", "KioskUpdate.py only runs on the Linux kiosk")
class UpdateScriptTests(FolderTestCase):
	"""Tests the 'KioskUpdate.py' script: What happens around the maintenance (which is tested above)."""

	def setUp(self) -> None:
		super().setUp()
		self.logger = RecordingLogger()
		self.runner = RecordingRunner()
		self.order : List[str] = []
		self.enterContext(mock.patch("os.geteuid", return_value=0))
		self.internet = self.enterContext(mock.patch("KioskUpdate.internet_active", return_value=True))
		self.stop = self.enterContext(mock.patch.object(Maintenance, "desktop_stop", side_effect=lambda: self.order.append("stop")))
		self.maintain = self.enterContext(
			mock.patch.object(Maintenance, "maintain", side_effect=lambda patient: self.order.append("maintain"))
		)
		self.enterContext(contextlib.redirect_stdout(io.StringIO()))

	def main(self, *arguments : str, **options : str) -> None:
		kiosk = Kiosk(Version("Test"))
		for (name, value) in options.items():
			kiosk.assign(name, value)
		kiosk.save(self.path("KioskForge.kiosk"))
		KioskUpdate.KioskUpdate(self.runner, kiosk_paths(self.folder))._main(self.logger, self.folder, list(arguments))

	def test_web_kiosk_stops_desktop_then_maintains_then_reboots(self) -> None:
		self.main(type="web", upgrade_post="reboot")
		self.assertEqual(self.order, ["stop", "maintain"])
		self.maintain.assert_called_once_with(False)
		self.assertEqual(self.runner.commands, ["reboot"])

	def test_cli_kiosk_does_not_wait_for_a_desktop_that_does_not_exist(self) -> None:
		# NOTE: A 'cli' kiosk has no 'KioskDesktop.py' to answer the shutdown signal so the update used to wait forever.
		self.main(type="cli", command="Application/Launcher.py", upgrade_post="poweroff")
		self.assertEqual(self.order, ["maintain"])
		self.assertEqual(self.runner.commands, ["poweroff"])

	def test_reboots_even_if_maintenance_fails(self) -> None:
		# NOTE: The desktop has been stopped at this point: Without the reboot, the kiosk stays out of service.
		self.maintain.side_effect = KioskError("snap refresh failed")
		with self.assertRaises(KioskError):
			self.main(type="web")
		self.assertEqual(self.runner.commands, ["reboot"])
		self.assertIn("Kiosk update failed: snap refresh failed", self.logger.errors)

	def test_reboots_even_if_maintenance_hits_an_os_error(self) -> None:
		self.maintain.side_effect = PermissionError(13, "Permission denied", "/var/lib/snapd/cache/abc")
		with self.assertRaises(KioskError):
			self.main(type="web")
		self.assertEqual(self.runner.commands, ["reboot"])

	def test_offline_kiosk_skips_maintenance_but_still_reboots(self) -> None:
		self.internet.return_value = False
		self.main(type="web")
		self.assertEqual(self.order, [])
		self.assertEqual(self.runner.commands, ["reboot"])

	def test_initial_update_neither_stops_desktop_nor_reboots(self) -> None:
		self.main("--initial", type="web")
		self.assertEqual(self.order, ["maintain"])
		self.maintain.assert_called_once_with(True)
		self.assertEqual(self.runner.commands, [])

	def test_initial_update_reports_failure_to_the_forge_process(self) -> None:
		self.maintain.side_effect = KioskError("snap refresh failed")
		with self.assertRaises(KioskError):
			self.main("--initial", type="web")
		self.assertEqual(self.runner.commands, [])

	def test_argument_errors(self) -> None:
		with self.assertRaises(CommandError) as context:
			self.main("--initial", "extra")
		self.assertEqual(context.exception.text, '"KioskUpdate.py" [--initial]')
		with self.assertRaises(KioskError):
			self.main("--bogus")
		self.assertEqual(self.order, [])

	def test_requires_root(self) -> None:
		with mock.patch("os.geteuid", return_value=1000):
			with self.assertRaises(KioskError):
				self.main()
		self.assertEqual(self.order, [])
		self.assertEqual(self.runner.commands, [])


if __name__ == "__main__":
	unittest.main()
