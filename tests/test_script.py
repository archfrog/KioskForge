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

import unittest
from typing import List

from kiosklib.forge.actions import Action, ExternalAction, InternalAction
from kiosklib.core.errors import InternalError, KioskError
from kiosklib.core.invoke import Result
from kiosklib.forge.script import elapsed_format, Script
from tests.support import RecordingLogger, RecordingRunner


class RecordingAction(InternalAction):
	"""An action that records that it was executed and then returns, or raises, whatever it was told to."""

	def __init__(self, title : str, journal : List[str], status : int = 0, error : Exception | None = None) -> None:
		super().__init__(title)
		self.__journal = journal
		self.__status = status
		self.__error = error

	def _perform(self) -> Result:
		self.__journal.append(self.title)
		if self.__error:
			raise self.__error
		return Result(self.__status, f"output of {self.title}")


class ScriptTests(unittest.TestCase):
	"""Tests the 'Script' class."""

	def setUp(self) -> None:
		self.logger = RecordingLogger()
		self.runner = RecordingRunner()
		self.journal : List[str] = []

	def script(self, *actions : Action, resume : int = 1) -> Script:
		script = Script(self.logger, self.runner, resume)
		for action in actions:
			script += action
		return script

	def test_elapsed_format(self) -> None:
		self.assertEqual(elapsed_format(0), "00:00:00")
		self.assertEqual(elapsed_format(59.9), "00:00:59")
		self.assertEqual(elapsed_format(3661), "01:01:01")

	def test_executes_all_actions_in_order(self) -> None:
		script = self.script(RecordingAction("one", self.journal), RecordingAction("two", self.journal))
		result = script.execute()
		self.assertEqual(result.status, 0)
		self.assertEqual(self.journal, ["one", "two"])
		self.assertEqual(len(script), 2)

	def test_actions_are_available_in_order(self) -> None:
		one = RecordingAction("one", self.journal)
		two = RecordingAction("two", self.journal)
		self.assertEqual(self.script(one, two).actions, [one, two])

	def test_external_actions_use_the_runner_of_the_script(self) -> None:
		self.runner.reply("ufw", Result(0, "Firewall is active"))
		script = self.script(ExternalAction("Enabling firewall.", "ufw --force enable"), ExternalAction("Flushing.", "sync"))
		self.assertEqual(script.execute().status, 0)
		self.assertEqual(self.runner.commands, ["ufw --force enable", "sync"])

	def test_failing_external_action_aborts_script(self) -> None:
		self.runner.reply("ufw", Result(1, "ERROR: problem running ufw-init"))
		script = self.script(ExternalAction("Enabling firewall.", "ufw --force enable"), ExternalAction("Flushing.", "sync"))
		result = script.execute()
		self.assertEqual((result.status, result.output), (1, "ERROR: problem running ufw-init"))
		self.assertEqual(self.runner.commands, ["ufw --force enable"])

	def test_logs_numbered_steps(self) -> None:
		self.script(RecordingAction("one", self.journal), RecordingAction("two", self.journal)).execute()
		infos = self.logger.infos
		self.assertEqual(infos[0], "STEP ELAPSED  ACTION")
		self.assertRegex(infos[1], r"^   1 \d\d:\d\d:\d\d one$")
		self.assertRegex(infos[2], r"^   2 \d\d:\d\d:\d\d two$")
		self.assertRegex(infos[3], r"^   3 \d\d:\d\d:\d\d FORGE PROCESS FINISHED$")

	def test_stops_at_first_failing_action(self) -> None:
		script = self.script(
			RecordingAction("one", self.journal),
			RecordingAction("two", self.journal, status=4),
			RecordingAction("three", self.journal)
		)
		result = script.execute()
		self.assertEqual(result.status, 4)
		self.assertEqual(self.journal, ["one", "two"])
		self.assertEqual(self.logger.errors, ["output of two", "*** SCRIPT ABORTED DUE TO ABOVE ERROR"])

	def test_kiosk_error_in_action_aborts_script(self) -> None:
		# NOTE: This used to be reported as a success, after which the remaining actions were executed.
		script = self.script(
			RecordingAction("one", self.journal, error=KioskError("no can do")),
			RecordingAction("two", self.journal)
		)
		result = script.execute()
		self.assertEqual(result.status, 1)
		self.assertEqual(result.output, "no can do")
		self.assertEqual(self.journal, ["one"])
		self.assertIn("no can do", self.logger.errors)

	def test_internal_error_in_action_aborts_script(self) -> None:
		script = self.script(
			RecordingAction("one", self.journal, error=InternalError("bug")),
			RecordingAction("two", self.journal)
		)
		self.assertEqual(script.execute().status, 1)
		self.assertEqual(self.journal, ["one"])

	def test_os_error_in_action_aborts_script(self) -> None:
		script = self.script(
			RecordingAction("one", self.journal, error=FileNotFoundError(2, "No such file or directory", "/etc/missing")),
			RecordingAction("two", self.journal)
		)
		result = script.execute()
		self.assertEqual(result.status, 1)
		self.assertEqual(result.output, "No such file or directory: /etc/missing")
		self.assertEqual(self.journal, ["one"])

	def test_resume_skips_earlier_actions(self) -> None:
		script = self.script(
			RecordingAction("one", self.journal),
			RecordingAction("two", self.journal),
			RecordingAction("three", self.journal),
			resume=2
		)
		script.execute()
		self.assertEqual(self.journal, ["two", "three"])
		self.assertRegex(self.logger.infos[1], r"^   2 ")

	def test_resume_outside_range_is_an_error(self) -> None:
		for resume in [0, -1, 3]:
			script = self.script(RecordingAction("one", self.journal), RecordingAction("two", self.journal), resume=resume)
			with self.assertRaises(KioskError):
				script.execute()
		self.assertEqual(self.journal, [])

	def test_empty_script_cannot_be_executed(self) -> None:
		with self.assertRaises(KioskError):
			Script(self.logger, self.runner).execute()

	def test_adding_the_same_action_twice_is_an_error(self) -> None:
		action = RecordingAction("one", self.journal)
		script = self.script(action)
		with self.assertRaises(InternalError):
			script += action

	def test_equal_but_distinct_actions_can_be_added(self) -> None:
		script = self.script(RecordingAction("same", self.journal), RecordingAction("same", self.journal))
		script.execute()
		self.assertEqual(self.journal, ["same", "same"])


if __name__ == "__main__":
	unittest.main()
