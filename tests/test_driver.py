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

import os
import sys
import unittest
from typing import List, Optional
from unittest import mock

from kiosklib.core.driver import EXIT_FAILURE, EXIT_SUCCESS, failure_text, KioskDriver
from kiosklib.core.errors import CommandError, Error, FieldError, InternalError, KioskError, TextFileError
from kiosklib.core.errors import UnassignedFieldError
from kiosklib.core.invoke import Runner, SystemRunner
from kiosklib.core.logger import Logger
from kiosklib.core.version import VERSION, Version
from tests.support import RecordingLogger, RecordingRunner


class ScriptedDriver(KioskDriver):
	"""A driver whose '_main()' records its arguments and then raises whatever it has been told to."""

	def __init__(self, error : Optional[BaseException] = None, runner : Optional[Runner] = None) -> None:
		super().__init__("", runner)
		self.error = error
		self.origin = ""
		self.arguments : List[str] = []

	def _main(self, logger : Logger, origin : str, arguments : List[str]) -> None:
		self.origin = origin
		self.arguments = arguments
		logger.write("running")
		if self.error:
			raise self.error


class DriverTests(unittest.TestCase):
	"""Tests the 'KioskDriver' base class: The conversion of exceptions into messages and an exit code."""

	def run_driver(self, error : Optional[BaseException] = None) -> tuple[int, RecordingLogger, ScriptedDriver]:
		logger = RecordingLogger()
		driver = ScriptedDriver(error)
		with mock.patch("kiosklib.core.driver.Logger", return_value=logger):
			# NOTE: Pretend to be on Linux so that the Windows-only "Press ENTER" prompt does not block the tests.
			with mock.patch("kiosklib.core.driver.platform.system", return_value="Linux"):
				status = driver.main([os.path.join("some", "folder", "Script.py"), "one", "two"])
		return (status, logger, driver)

	def test_cannot_instantiate_without_main(self) -> None:
		with self.assertRaises(TypeError):
			KioskDriver()				# type: ignore[abstract]	# pylint: disable=abstract-class-instantiated

	def test_success(self) -> None:
		(status, logger, driver) = self.run_driver()
		self.assertEqual(status, EXIT_SUCCESS)
		self.assertEqual(status, 0)
		self.assertEqual(driver.arguments, ["one", "two"])
		self.assertEqual(driver.origin, os.path.abspath(os.path.join("some", "folder")))
		self.assertEqual(logger.errors, [])

	def test_project_and_version(self) -> None:
		driver = ScriptedDriver()
		self.assertEqual(driver.project, "ScriptedDriver")
		self.assertEqual(driver.version.program, "ScriptedDriver.py")
		self.assertEqual(driver.version.version, VERSION)

	def test_runner_starts_real_programs_unless_another_one_is_passed_in(self) -> None:
		self.assertIsInstance(ScriptedDriver().runner, SystemRunner)
		runner = RecordingRunner()
		self.assertIs(ScriptedDriver(runner=runner).runner, runner)

	def test_known_errors_are_reported_with_a_prefix(self) -> None:
		cases : List[tuple[BaseException, str]] = [
			(CommandError('"Script.py" file'), 'Syntax: "Script.py" file'),
			(FieldError("hostname", "Invalid value"), "Error: Invalid value"),
			(InternalError("Unknown field: x"), "Internal error: Unknown field: x"),
			(KioskError("No medium"), "Error: No medium"),
			(TextFileError("my.kiosk", 3, "Broken"), "(my.kiosk:3) Error: Broken"),
			(Error("Something else"), "Unknown error: Something else"),
			(KeyboardInterrupt(), "Break error: The user hit Ctrl-C to abort the script"),
		]
		for (error, message) in cases:
			(status, logger, _) = self.run_driver(error)
			self.assertEqual(status, EXIT_FAILURE, message)
			self.assertEqual(logger.errors, [message])

	def test_os_error_names_the_file(self) -> None:
		(status, logger, _) = self.run_driver(FileNotFoundError(2, "No such file or directory", "/boot/firmware/cmdline.txt"))
		self.assertEqual(status, EXIT_FAILURE)
		self.assertEqual(logger.errors[0], "Fatal error: No such file or directory: /boot/firmware/cmdline.txt")

	def test_unexpected_error_is_reported_with_traceback(self) -> None:
		(status, logger, _) = self.run_driver(ZeroDivisionError("division by zero"))
		self.assertEqual(status, EXIT_FAILURE)
		self.assertEqual(logger.errors[0], "Fatal error: division by zero")
		self.assertIn("ZeroDivisionError", logger.errors[1])

	def test_failure_text(self) -> None:
		self.assertEqual(failure_text(KioskError("No medium")), "Error: No medium")
		self.assertEqual(failure_text(UnassignedFieldError("my.kiosk", "managed")), "(my.kiosk) Error: Field never assigned: managed")
		self.assertEqual(failure_text(PermissionError(13, "Permission denied", "/etc/fstab")), "Fatal error: Permission denied: /etc/fstab")
		self.assertEqual(failure_text(OSError("plain")), "Fatal error: plain")
		self.assertEqual(failure_text(ValueError("bad value")), "Fatal error: bad value")

	def test_uses_unpacked_folder_of_frozen_program(self) -> None:
		with mock.patch.object(sys, "_MEIPASS", "/tmp/_MEI12345", create=True):
			(_, _, driver) = self.run_driver()
		self.assertEqual(driver.origin, "/tmp/_MEI12345")


class VersionTests(unittest.TestCase):
	"""Tests the 'Version' class."""

	def test_banner(self) -> None:
		banner = Version("KioskForge").banner()
		lines = banner.split("\n")
		self.assertEqual(len(lines), 2)
		self.assertTrue(lines[0].startswith(f"KioskForge.py v{VERSION} - https://kioskforge.org/"))
		self.assertTrue(lines[1].startswith("Copyright (c) 2024-"))

	def test_program_name_of_frozen_program(self) -> None:
		# NOTE: The Windows program used to present itself as 'KioskForge.py'.
		with mock.patch.object(sys, "frozen", True, create=True):
			self.assertEqual(Version("KioskForge").program, "KioskForge.exe")
		self.assertEqual(Version("KioskForge").program, "KioskForge.py")


if __name__ == "__main__":
	unittest.main()
