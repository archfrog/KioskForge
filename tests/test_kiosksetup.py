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

import KioskSetup
from kiosklib.config.kiosk import Kiosk
from kiosklib.core.errors import KioskError
from kiosklib.core.invoke import Result
from kiosklib.core.paths import KioskPaths
from kiosklib.core.version import Version
from kiosklib.forge.script import Script
from tests.support import FolderTestCase, RecordingLogger, RecordingRunner


@unittest.skipUnless(sys.platform == "linux", "KioskSetup.py only runs on the Linux kiosk")
class SetupScriptTests(FolderTestCase):
	"""
		Tests the 'KioskSetup.py' script: What it does before and after the forge script, which is tested in 'test_forgeplan'.

		The forge script is built for real but it is never executed: Nothing is installed, changed, or rebooted by these tests.
	"""

	def setUp(self) -> None:
		super().setUp()
		self.logger = RecordingLogger()
		self.runner = RecordingRunner()
		self.scripts : List[Script] = []
		self.status = 0

		def execute(script : Script) -> Result:
			self.scripts.append(script)
			return Result(self.status, "")

		self.enterContext(mock.patch.dict(os.environ))
		self.enterContext(mock.patch("os.geteuid", return_value=0))
		self.internet = self.enterContext(mock.patch("KioskSetup.internet_active", return_value=True))
		self.wait = self.enterContext(mock.patch("KioskSetup.wait_for_internet_active", return_value=True))
		self.enterContext(mock.patch("KioskSetup.lan_address", return_value="192.168.1.50"))
		self.board = self.enterContext(mock.patch("KioskSetup.pi_board_get", return_value="Pi 5"))
		self.sleep = self.enterContext(mock.patch("KioskSetup.time.sleep"))
		self.enterContext(mock.patch.object(Script, "execute", autospec=True, side_effect=execute))
		self.output = self.enterContext(contextlib.redirect_stdout(io.StringIO()))

	def main(self, *arguments : str, **options : str) -> None:
		kiosk = Kiosk(Version("Test"))
		kiosk.assign("hostname", "kiosk-1")
		for (name, value) in options.items():
			kiosk.assign(name, value)
		kiosk.save(self.path("KioskForge.kiosk"))
		KioskSetup.KioskSetup(self.runner)._main(self.logger, self.folder, list(arguments))

	def test_removes_the_forge_service_before_forging(self) -> None:
		self.main()
		self.assertEqual(self.runner.commands[:3], [
			"systemctl disable KioskSetup",
			"rm -f /etc/systemd/system/KioskSetup.service",
			"rm -fr /home/kiosk/KioskForge.old",
		])

	def test_clears_the_screen_and_presents_itself(self) -> None:
		self.main()
		self.assertEqual(self.output.getvalue(), "\033[2J\033[1;1H")
		self.assertTrue(self.logger.infos[0].startswith("KioskForge.KioskSetup v"))
		self.assertIn("*** LAN IP: 192.168.1.50", self.logger.infos)

	def test_programs_inherit_non_interactive_environment(self) -> None:
		self.main()
		self.assertEqual(os.environ["DEBIAN_FRONTEND"], "noninteractive")
		self.assertEqual(os.environ["PYTHONDONTWRITEBYTECODE"], "1")

	def test_forges_the_kiosk_described_by_the_kiosk_file(self) -> None:
		self.main(type="web", user_packages="python3-gpiozero")
		self.assertEqual(len(self.scripts), 1)
		script = self.scripts[0]
		lines = [getattr(action, "line", "") for action in script.actions]
		self.assertIn("apt-get install -y python3-gpiozero", lines)
		# The board that the script runs on decides which graphics drivers are installed.
		self.assertTrue(any(getattr(action, "path", "") == "/etc/X11/xorg.conf.d/99-v3d.conf" for action in script.actions))

	def test_reboots_after_successful_forge(self) -> None:
		self.main()
		self.assertEqual(self.runner.commands[-1], "reboot")
		self.sleep.assert_called_once_with(10)
		self.assertIn("*** SUCCESS - REBOOTING SYSTEM INTO KIOSK MODE IN 10 SECONDS", self.logger.infos)

	def test_does_not_reboot_after_failed_forge(self) -> None:
		self.status = 1
		with self.assertRaises(KioskError):
			self.main()
		self.assertNotIn("reboot", self.runner.commands)

	def test_waits_for_the_network(self) -> None:
		self.internet.return_value = False
		self.main()
		self.wait.assert_called_once_with("ports.ubuntu.com")
		self.assertIn("*** NETWORK DOWN: Waiting for the kiosk to come online", self.logger.infos)

	def test_failing_to_remove_the_service_aborts_before_forging(self) -> None:
		self.runner.reply("systemctl disable", Result(1, "Failed to disable unit"))
		with self.assertRaises(KioskError):
			self.main()
		self.assertEqual(self.scripts, [])

	def test_invalid_kiosk_file_aborts_before_forging(self) -> None:
		self.write("KioskForge.kiosk", "type=hologram\n")
		with self.assertRaises(KioskError):
			KioskSetup.KioskSetup(self.runner)._main(self.logger, self.folder, [])
		self.assertEqual(self.scripts, [])
		self.assertNotIn("reboot", self.runner.commands)

	def test_requires_root(self) -> None:
		with mock.patch("os.geteuid", return_value=1000):
			with self.assertRaises(KioskError):
				self.main()
		self.assertEqual(self.runner.commands, [])

	def test_kiosk_layout_decides_what_is_removed(self) -> None:
		Kiosk(Version("Test")).save(self.path("KioskForge.kiosk"))
		KioskSetup.KioskSetup(self.runner, KioskPaths("museum", "/srv/museum"))._main(self.logger, self.folder, [])
		self.assertIn("rm -fr /srv/museum/KioskForge.old", self.runner.commands)


if __name__ == "__main__":
	unittest.main()
