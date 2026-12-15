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
import zipfile
from unittest import mock

import KioskConfig
import KioskReport
import KioskStart
from kiosklib.config.kiosk import Kiosk
from kiosklib.core.errors import CommandError, KioskError
from kiosklib.core.invoke import Result
from kiosklib.core.version import Version
from kiosklib.runtime.network import NetworkInterface
from kiosklib.runtime.signal import Signal
from tests.support import FolderTestCase, RecordingLogger, RecordingRunner, group_name, kiosk_paths, user_name
from tests.test_display import UDEVADM
from tests.test_kiosk import PRIVATE_KEY, PUBLIC_KEY
from tests.test_sound import PACTL


class KioskFolderTestCase(FolderTestCase):
	"""
		Base class of the tests of the scripts that run on the kiosk.

		The temporary folder plays the role of the home folder of the kiosk user, who is played by whoever runs the tests.
	"""

	def setUp(self) -> None:
		super().setUp()
		self.logger = RecordingLogger()
		self.runner = RecordingRunner()
		self.paths = kiosk_paths(self.folder)
		self.origin = self.path("KioskForge")
		os.mkdir(self.origin)
		os.mkdir(self.path(".signals"))
		self.output = self.enterContext(contextlib.redirect_stdout(io.StringIO()))

	def kiosk(self, **options : str) -> None:
		kiosk = Kiosk(Version("Test"))
		for (name, value) in options.items():
			kiosk.assign(name, value)
		kiosk.save(os.path.join(self.origin, "KioskForge.kiosk"))


class LogTailTests(FolderTestCase):
	"""Tests the 'log_tail()' function of 'KioskStart.py'."""

	def test_returns_last_lines(self) -> None:
		path = self.write("x.log", "".join(f"line {number}\n" for number in range(1, 101)))
		self.assertEqual(KioskStart.log_tail(path, 3), "line 98\nline 99\nline 100")

	def test_short_missing_and_binary_files(self) -> None:
		self.assertEqual(KioskStart.log_tail(self.write("x.log", "only\n")), "only")
		self.assertEqual(KioskStart.log_tail(self.path("missing.log")), "")
		with open(self.path("binary.log"), "wb") as stream:
			stream.write(b"good\n\xff\xfe bad\n")
		self.assertTrue(KioskStart.log_tail(self.path("binary.log")).startswith("good\n"))


@unittest.skipUnless(sys.platform == "linux", "KioskStart.py only runs on the Linux kiosk")
class StartTests(KioskFolderTestCase):
	"""Tests 'KioskStart.py' (without starting X11 or anything else)."""

	def setUp(self) -> None:
		super().setUp()
		self.enterContext(mock.patch("os.geteuid", return_value=1000))
		# NOTE: Nobody waits for the audio system to start as there isn't any.
		self.enterContext(mock.patch("kiosklib.runtime.sound.time.sleep"))
		self.enterContext(mock.patch.dict(os.environ, {"XDG_VTNR" : "1"}))
		os.environ.pop("DISPLAY", None)
		os.environ.pop("WAYLAND_DISPLAY", None)
		self.runner.reply("pactl list sinks", Result(0, PACTL))

	def main(self, *arguments : str) -> None:
		KioskStart.KioskStart(self.runner, self.paths)._main(self.logger, self.origin, list(arguments))

	def signals(self) -> list[str]:
		return os.listdir(self.path(".signals"))

	def test_x11_is_started_with_its_output_sent_to_a_file(self) -> None:
		# NOTE: The output used to be captured in memory for as long as X11 was running, that is, until the next reboot.
		self.kiosk(type="web", mouse="true")
		self.main()
		self.assertEqual(self.runner.commands, ["startx"])
		self.assertEqual(self.runner.logs["startx"], self.path(".startx.log"))
		self.assertEqual(self.signals(), [])

	def test_x11_hides_cursor_when_mouse_is_disabled(self) -> None:
		self.kiosk(type="x11", command="Application/Launcher.py", mouse="false")
		self.main()
		self.assertEqual(self.runner.commands, ["startx -- -nocursor"])

	def test_x11_hides_cursor_when_a_touchscreen_is_found(self) -> None:
		self.kiosk(type="web", mouse="auto")
		self.runner.reply("udevadm", Result(0, UDEVADM))
		self.main()
		self.assertEqual(self.runner.commands, ["udevadm info --export-db", "startx -- -nocursor"])

	def test_x11_is_not_started_twice(self) -> None:
		self.kiosk(type="web")
		with mock.patch.dict(os.environ, {"DISPLAY" : ":0"}):
			self.main()
		self.assertEqual(self.runner.commands, [])

	def test_x11_is_only_started_on_the_first_console(self) -> None:
		self.kiosk(type="web")
		with mock.patch.dict(os.environ, {"XDG_VTNR" : "2"}):
			self.main()
		self.assertEqual(self.runner.commands, [])

	def test_x11_errors_of_the_previous_session_are_kept_once(self) -> None:
		self.kiosk(type="web")
		self.write(".xsession-errors", "previous session\n")
		self.main()
		self.assertFalse(os.path.exists(self.path(".xsession-errors")))
		self.assertEqual(self.read(".xsession-errors.old"), "previous session\n")

	def test_x11_failure_is_reported_with_the_end_of_its_log(self) -> None:
		self.kiosk(type="web")
		self.runner.reply("startx", Result(1))
		self.write(".startx.log", "X.Org X Server 1.21.1.11\n(EE) no screens found\n")
		with self.assertRaises(KioskError) as context:
			self.main()
		self.assertIn("(EE) no screens found", self.logger.errors[0])
		self.assertIn("status 1", context.exception.text)
		# The signal that prevents a second launch is removed even when the kiosk fails to start.
		self.assertEqual(self.signals(), [])

	def test_cli_application_inherits_the_console(self) -> None:
		self.kiosk(type="cli", command="Application/Launcher.py --name 'two words'")
		self.main()
		self.assertEqual(self.runner.commands, ["Application/Launcher.py --name 'two words'"])
		# NOTE: No log file means that the application writes directly to the console.
		self.assertEqual(self.runner.logs["Application/Launcher.py --name 'two words'"], "")

	def test_cli_application_failure(self) -> None:
		self.kiosk(type="cli", command="Application/Launcher.py")
		self.runner.reply("Application/Launcher.py", Result(3))
		with self.assertRaises(KioskError) as context:
			self.main()
		self.assertIn("status 3", context.exception.text)

	def test_cli_application_with_malformed_command(self) -> None:
		self.kiosk(type="cli", command="Launcher.py 'unbalanced")
		with self.assertRaises(KioskError) as context:
			self.main()
		self.assertIn("'command' option", context.exception.text)
		self.assertEqual(self.runner.commands, [])

	def test_wayland_hides_cursor_when_mouse_is_disabled(self) -> None:
		self.kiosk(type="web-wayland", command="https://example.org/a b", mouse="false")
		self.main()
		self.assertEqual(self.runner.commands, [
			"/usr/bin/dbus-update-activation-environment --systemd WAYLAND_DISPLAY=wayland-0",
			"/snap/bin/ubuntu-frame --cursor=null",
			"/snap/bin/chromium --kiosk 'https://example.org/a b'",
		])

	def test_does_nothing_when_already_running(self) -> None:
		self.kiosk(type="web")
		Signal(KioskStart.RUNNING_SIGNAL, user_name(), group_name(), self.path(".signals")).create()
		self.main()
		self.assertEqual(self.runner.commands, [])
		# The signal belongs to the instance that is running: It must not be removed by the redundant instance.
		self.assertEqual(self.signals(), ["kiosk-running.signal"])

	def test_sound_card_is_selected_and_its_volume_assigned(self) -> None:
		self.kiosk(type="cli", command="Launcher.py", sound_card="hdmi2", sound_level="80")
		self.main()
		self.assertEqual(
			self.runner.commands,
			["pactl list sinks", "pactl set-default-sink 52", "wpctl set-volume 52 0.80", "Launcher.py"]
		)

	def test_automatic_sound_card_prefers_usb(self) -> None:
		self.kiosk(type="cli", command="Launcher.py", sound_card="auto", sound_level="50")
		self.main()
		self.assertIn("pactl set-default-sink 60", self.runner.commands)

	def test_missing_sound_card_is_an_error(self) -> None:
		self.kiosk(type="cli", command="Launcher.py", sound_card="usb")
		self.runner.reply("pactl list sinks", Result(0, 'Sink #51\n\tProperties:\n\t\tdevice.nick = "vc4-hdmi-0"\n'))
		with self.assertRaises(KioskError):
			self.main()
		self.assertEqual(self.runner.commands, ["pactl list sinks"])
		self.assertEqual(self.signals(), [])

	def test_refuses_root_and_arguments(self) -> None:
		self.kiosk()
		with self.assertRaises(CommandError):
			self.main("extra")
		with mock.patch("os.geteuid", return_value=0):
			with self.assertRaises(KioskError):
				self.main()
		self.assertEqual(self.runner.commands, [])


@unittest.skipUnless(sys.platform == "linux", "KioskConfig.py only runs on the Linux kiosk")
class ConfigTests(KioskFolderTestCase):
	"""Tests 'KioskConfig.py' (without touching the network cards)."""

	CARDS = [
		NetworkInterface("eth0", True, False, True, False),
		NetworkInterface("wlan0", True, True, True, False),
	]

	def setUp(self) -> None:
		super().setUp()
		self.enterContext(mock.patch("os.geteuid", return_value=0))
		self.enterContext(mock.patch("kiosklib.runtime.network.network_interfaces", return_value=self.CARDS))

	def main(self) -> None:
		KioskConfig.KioskConfig(self.runner, self.paths)._main(self.logger, self.origin, [])

	def test_wired_kiosk_disables_unconnected_wifi_card(self) -> None:
		self.kiosk()
		self.main()
		self.assertEqual(self.runner.commands, ["ip link set wlan0 down"])
		self.assertIn("Disabled unused network card 'wlan0'.", self.logger.infos)

	def test_wifi_kiosk_disables_unconnected_wired_card_and_boosts_wifi(self) -> None:
		self.kiosk(wifi_name="MuseumNet", wifi_code="a" * 64, wifi_boost="true")
		self.main()
		self.assertEqual(self.runner.commands, ["ip link set eth0 down", "/sbin/iw wlan0 set power_save off"])

	def test_wifi_kiosk_without_boost(self) -> None:
		self.kiosk(wifi_name="MuseumNet", wifi_code="a" * 64, wifi_boost="false")
		self.main()
		self.assertEqual(self.runner.commands, ["ip link set eth0 down"])

	def test_requires_root(self) -> None:
		self.kiosk()
		with mock.patch("os.geteuid", return_value=1000):
			with self.assertRaises(KioskError):
				self.main()
		self.assertEqual(self.runner.commands, [])


@unittest.skipUnless(sys.platform == "linux", "KioskReport.py only runs on the Linux kiosk")
class ReportTests(KioskFolderTestCase):
	"""Tests 'KioskReport.py', which is run from the home folder of the kiosk user."""

	JOURNAL = [
		"2026-12-01T05:00:01+0100 kiosk-1 CRON[812]: (root) CMD (/home/kiosk/KioskForge/KioskUpdate.py)",
		"2026-12-01T05:00:02+0100 kiosk-1 kernel: usb 1-1: new high-speed USB device",
		"2026-12-01T05:00:03+0100 kiosk-1 KioskUpdate.py[813]: Kiosk updater starting.",
	]

	def setUp(self) -> None:
		super().setUp()
		# The script works relative to the current folder, which must be the home folder of the kiosk user.
		previous = os.getcwd()
		self.addCleanup(os.chdir, previous)
		os.chdir(self.folder)
		os.rmdir(self.path(".signals"))
		self.runner.reply("journalctl", Result(0, "\n".join(self.JOURNAL)))
		self.runner.reply("systemctl list-units", Result(0, "UNIT LOAD ACTIVE SUB DESCRIPTION"))

	def main(self, *arguments : str) -> None:
		KioskReport.KioskReport(self.runner, self.paths)._main(self.logger, self.origin, list(arguments))

	def archive(self) -> dict[str, str]:
		with zipfile.ZipFile(self.path("kiosklogs.zip")) as archive:
			return {name : archive.read(name).decode("utf-8") for name in archive.namelist()}

	def test_strip_path_and_unhide(self) -> None:
		self.assertEqual(KioskReport.strip_path_and_unhide(".local/share/xorg/Xorg.0.log"), "Xorg.0.log")
		self.assertEqual(KioskReport.strip_path_and_unhide(".xsession-errors"), "xsession-errors")

	def test_report_redacts_all_secrets(self) -> None:
		# NOTE: The script used to crash, on every single run, because it tried to redact an option that does not exist.
		self.kiosk(
			comment="Secret location", user_code="top secret password", ssh_key_public=PUBLIC_KEY, ssh_key_private=PRIVATE_KEY,
			wifi_name="MuseumNet", wifi_code="wifi secret password"
		)
		self.main()
		files = self.archive()
		for secret in ["Secret location", "top secret password", PUBLIC_KEY, PRIVATE_KEY, "MuseumNet", "wifi secret password"]:
			self.assertNotIn(secret, files["Kiosk.kiosk"])
		self.assertIn("user_code=REDACTED", files["Kiosk.kiosk"])
		# Settings that help when debugging are kept.
		self.assertIn("type=web", files["Kiosk.kiosk"])

	def test_sensitive_options_exist(self) -> None:
		kiosk = Kiosk(Version("Test"))
		for name in KioskReport.SENSITIVE_OPTIONS:
			self.assertIn(name, kiosk.names)

	def test_report_filters_the_journal_line_by_line(self) -> None:
		self.kiosk()
		self.main()
		self.assertIn("journalctl --no-pager -o short-iso", self.runner.commands)
		journal = self.archive()["journalctl-kiosk-events.log"]
		self.assertEqual(journal.splitlines(), [self.JOURNAL[0], self.JOURNAL[2]])

	def test_report_includes_logs_that_exist_and_cleans_up(self) -> None:
		self.kiosk()
		self.write(".xsession-errors", "openbox: warning\n")
		self.write(".startx.log", "X.Org X Server 1.21\n")
		self.main()
		self.assertEqual(
			sorted(self.archive().keys()),
			["Kiosk.kiosk", "journalctl-kiosk-events.log", "startx.log", "systemctl-list-units.txt", "xsession-errors"]
		)
		# The temporary files are removed; the logs of the kiosk and the kiosk file itself are left alone.
		self.assertEqual(sorted(os.listdir(self.folder)), [".startx.log", ".xsession-errors", "KioskForge", "kiosklogs.zip"])

	def test_report_cleans_up_when_the_journal_cannot_be_read(self) -> None:
		self.kiosk()
		self.runner.reply("journalctl", Result(1, self.JOURNAL[0]))
		with self.assertRaises(KioskError) as context:
			self.main()
		self.assertIn("Unable to query system log", context.exception.text)
		self.assertEqual(os.listdir(self.folder), ["KioskForge"])

	def test_report_cleans_up_when_the_units_cannot_be_listed(self) -> None:
		self.kiosk()
		self.runner.reply("systemctl list-units", Result(1, "Failed to connect to bus"))
		with self.assertRaises(KioskError):
			self.main()
		self.assertEqual(os.listdir(self.folder), ["KioskForge"])

	def test_must_be_run_on_a_kiosk(self) -> None:
		with self.assertRaises(KioskError):
			self.main()
		self.kiosk()
		with self.assertRaises(CommandError):
			self.main("extra")
		self.assertEqual(self.runner.commands, [])

	def test_must_be_run_from_the_home_folder(self) -> None:
		self.kiosk()
		os.chdir(self.origin)
		with self.assertRaises(KioskError):
			self.main()


if __name__ == "__main__":
	unittest.main()
