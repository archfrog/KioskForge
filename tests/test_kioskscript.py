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

import sys
import unittest
from typing import List, Optional
from unittest import mock

from kiosklib.config.kiosk import Kiosk
from kiosklib.core.errors import CommandError, KioskError
from kiosklib.core.invoke import SystemRunner
from kiosklib.core.logger import Logger
from kiosklib.core.paths import KIOSK, KioskPaths
from kiosklib.core.version import Version
from kiosklib.runtime.kioskscript import KioskScript
from tests.support import FolderTestCase, RecordingLogger, RecordingRunner


class SampleScript(KioskScript):
	"""A script that records the order in which the base class calls its methods."""

	def __init__(self) -> None:
		super().__init__(RecordingRunner())
		self.calls : List[str] = []
		self.origin = ""

	def _banner(self, logger : Logger) -> None:
		self.calls.append("banner")

	def _run(self, logger : Logger, origin : str) -> None:
		self.calls.append("run")
		self.origin = origin


class RootScript(SampleScript):
	"""A script that must be run as root."""

	ROOT = True


class UserScript(SampleScript):
	"""A script that must not be run as root."""

	ROOT = False


class OptionScript(SampleScript):
	"""A script that accepts a single option."""

	def _syntax(self) -> str:
		return '"OptionScript.py" [--fast]'

	def _arguments(self, arguments : List[str]) -> None:
		if arguments not in [[], ["--fast"]]:
			raise CommandError(self._syntax())
		self.calls.append("arguments")


@unittest.skipUnless(sys.platform == "linux", "Kiosk scripts only run on the Linux kiosk")
class KioskScriptTests(FolderTestCase):
	"""Tests the 'KioskScript' class: The checks shared by all scripts that run on the kiosk."""

	def setUp(self) -> None:
		super().setUp()
		self.logger = RecordingLogger()

	def run_as(self, script : SampleScript, user : int, arguments : Optional[List[str]] = None) -> None:
		with mock.patch("os.geteuid", return_value=user):
			script._main(self.logger, self.folder, arguments or [])

	def test_runs_after_presenting_itself(self) -> None:
		script = SampleScript()
		self.run_as(script, 1000)
		self.assertEqual(script.calls, ["banner", "run"])
		self.assertEqual(script.origin, self.folder)

	def test_script_that_does_not_care_about_the_user(self) -> None:
		for user in [0, 1000]:
			script = SampleScript()
			self.run_as(script, user)
			self.assertEqual(script.calls, ["banner", "run"])

	def test_script_that_must_be_root(self) -> None:
		script = RootScript()
		with self.assertRaises(KioskError) as context:
			self.run_as(script, 1000)
		self.assertIn("must be root", context.exception.text)
		self.assertEqual(script.calls, ["banner"])
		self.run_as(script, 0)
		self.assertEqual(script.calls, ["banner", "banner", "run"])

	def test_script_that_must_not_be_root(self) -> None:
		script = UserScript()
		with self.assertRaises(KioskError) as context:
			self.run_as(script, 0)
		self.assertIn("may not be root", context.exception.text)
		self.assertEqual(script.calls, ["banner"])
		self.run_as(script, 1000)
		self.assertEqual(script.calls[-1], "run")

	def test_arguments_are_rejected_by_default(self) -> None:
		script = SampleScript()
		with self.assertRaises(CommandError) as context:
			self.run_as(script, 1000, ["unexpected"])
		self.assertEqual(context.exception.text, '"SampleScript.py"')
		self.assertEqual(script.calls, ["banner"])

	def test_script_with_its_own_arguments(self) -> None:
		script = OptionScript()
		self.run_as(script, 1000, ["--fast"])
		self.assertEqual(script.calls, ["banner", "arguments", "run"])
		with self.assertRaises(CommandError) as context:
			self.run_as(OptionScript(), 1000, ["--slow"])
		self.assertEqual(context.exception.text, '"OptionScript.py" [--fast]')

	def test_privileges_are_checked_before_arguments(self) -> None:
		with self.assertRaises(KioskError) as context:
			self.run_as(RootScript(), 1000, ["unexpected"])
		self.assertNotIsInstance(context.exception, CommandError)

	def test_refuses_to_run_on_other_platforms(self) -> None:
		script = SampleScript()
		with mock.patch("kiosklib.runtime.kioskscript.sys.platform", "win32"):
			with self.assertRaises(KioskError) as context:
				script._main(self.logger, self.folder, [])
		self.assertIn("Linux", context.exception.text)
		self.assertEqual(script.calls, ["banner"])

	def test_kiosk_load(self) -> None:
		kiosk = Kiosk(Version("Test"))
		kiosk.assign("comment", "Loaded by the base class")
		kiosk.save(self.path("KioskForge.kiosk"))
		loaded = SampleScript().kiosk_load(self.logger, self.folder)
		self.assertEqual(loaded.comment.data, "Loaded by the base class")

	def test_kiosk_load_of_missing_file(self) -> None:
		with self.assertRaises(KioskError):
			SampleScript().kiosk_load(self.logger, self.folder)

	def test_defaults(self) -> None:
		class PlainScript(KioskScript):
			"""A script created the way the real scripts are created: Without any arguments."""

			def _run(self, logger : Logger, origin : str) -> None:
				pass

		script = PlainScript()
		self.assertIs(script.paths, KIOSK)
		self.assertIsInstance(script.runner, SystemRunner)
		self.assertIsNone(script.ROOT)
		self.assertEqual(script.version.program, "PlainScript.py")
		self.assertEqual(PlainScript(paths=KioskPaths("museum")).paths.home, "/home/museum")


if __name__ == "__main__":
	unittest.main()
