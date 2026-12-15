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
from unittest import mock

from kiosklib.core.errors import KioskError
from kiosklib.core.invoke import command_words, Result, STATUS_NOT_STARTED, SystemRunner
from tests.support import FolderTestCase, POSIX, RecordingRunner


def python(code : str) -> list[str]:
	"""Returns the command that runs a piece of Python code in a new process."""
	return [sys.executable, "-c", code]


class CommandTests(unittest.TestCase):
	"""Tests the 'command_words()' function and the 'Result' class."""

	def test_result_defaults_to_success(self) -> None:
		result = Result()
		self.assertEqual(result.status, 0)
		self.assertEqual(result.output, "")

	def test_string_is_split_like_a_shell_does(self) -> None:
		self.assertEqual(
			command_words("snap remove 'my snap' --revision=\"12\""),
			["snap", "remove", "my snap", "--revision=12"]
		)

	def test_list_is_used_as_it_is(self) -> None:
		words = ["snap", "set", "chromium", "url=https://example.org/it's a \"kiosk\""]
		self.assertEqual(command_words(words), words)
		self.assertIsNot(command_words(words), words)

	def test_malformed_and_empty_commands_are_rejected(self) -> None:
		for command in ["echo 'unbalanced", "", "   ", []]:
			with self.assertRaises(KioskError):
				command_words(command)


class SystemRunnerTests(FolderTestCase):
	"""Tests the 'SystemRunner' class, which starts real programs."""

	def setUp(self) -> None:
		super().setUp()
		self.runner = SystemRunner()

	def test_captures_output_and_status(self) -> None:
		result = self.runner.run(python("import sys; print('hello'); sys.exit(3)"))
		self.assertEqual(result.status, 3)
		self.assertEqual(result.output, "hello")

	def test_captures_standard_error_too(self) -> None:
		result = self.runner.run(python("import sys; sys.stderr.write('oops')"))
		self.assertEqual(result.status, 0)
		self.assertEqual(result.output, "oops")

	def test_invalid_utf8_output_does_not_raise(self) -> None:
		result = self.runner.run(python("import sys; sys.stdout.buffer.write(b'ok \\xff\\xfe done')"))
		self.assertEqual(result.status, 0)
		self.assertTrue(result.output.startswith("ok "))
		self.assertTrue(result.output.endswith(" done"))

	def test_missing_program_is_reported_as_failure(self) -> None:
		result = self.runner.run([self.path("no-such-program")])
		self.assertEqual(result.status, STATUS_NOT_STARTED)
		self.assertIn("no-such-program", result.output)

	def test_child_inherits_changes_to_environment(self) -> None:
		# NOTE: 'KioskSetup.py' relies on this when it assigns DEBIAN_FRONTEND before running its actions.
		with mock.patch.dict(os.environ, {"KIOSK_TEST_VARIABLE" : "inherited"}):
			result = self.runner.run(python("import os; print(os.environ.get('KIOSK_TEST_VARIABLE'))"))
		self.assertEqual(result.output, "inherited")

	def test_explicit_environment_replaces_inherited_one(self) -> None:
		environment = dict(os.environ)
		environment["KIOSK_TEST_VARIABLE"] = "explicit"
		result = self.runner.run(python("import os; print(os.environ.get('KIOSK_TEST_VARIABLE'))"), environment)
		self.assertEqual(result.output, "explicit")

	def test_command_given_as_string(self) -> None:
		with mock.patch("kiosklib.core.invoke.subprocess.run") as run:
			run.return_value = mock.Mock(returncode=0, stdout=b"")
			self.runner.run("ip link set eth0 down")
		self.assertEqual(run.call_args.args[0], ["ip", "link", "set", "eth0", "down"])

	def test_safe_variant_raises_with_output(self) -> None:
		with self.assertRaises(KioskError) as context:
			self.runner.run_safe(python("import sys; print('it broke'); sys.exit(1)"))
		self.assertEqual(context.exception.text, "it broke")

	def test_safe_variant_raises_with_command_when_there_is_no_output(self) -> None:
		with self.assertRaises(KioskError) as context:
			self.runner.run_safe(python("import sys; sys.exit(7)"))
		self.assertIn("status 7", context.exception.text)

	def test_safe_variant_returns_on_success(self) -> None:
		self.runner.run_safe(python("pass"))

	def test_attached_returns_status_without_capturing(self) -> None:
		self.assertEqual(self.runner.attached(python("import sys; sys.exit(5)")), 5)

	def test_attached_writes_output_to_log(self) -> None:
		log = self.path("program.log")
		status = self.runner.attached(python("import sys; print('to stdout'); sys.stderr.write('to stderr')"), log=log)
		self.assertEqual(status, 0)
		text = self.read("program.log")
		self.assertIn("to stdout", text)
		self.assertIn("to stderr", text)

	def test_attached_truncates_previous_log(self) -> None:
		self.write("program.log", "old output\n")
		self.runner.attached(python("print('new output')"), log=self.path("program.log"))
		self.assertNotIn("old output", self.read("program.log"))

	@unittest.skipUnless(POSIX, "Requires POSIX file descriptors")
	def test_attached_program_inherits_standard_input_even_when_logging(self) -> None:
		# NOTE: 'startx' finds the virtual console to use by asking which terminal its standard input is connected to.
		(reader, writer) = os.pipe()
		saved = os.dup(0)
		try:
			os.dup2(reader, 0)
			expected = os.fstat(reader)
			code = "import os; status = os.fstat(0); print(status.st_dev, status.st_ino)"
			self.assertEqual(self.runner.attached(python(code), log=self.path("program.log")), 0)
		finally:
			os.dup2(saved, 0)
			os.close(saved)
			os.close(reader)
			os.close(writer)
		self.assertEqual(self.read("program.log").split(), [str(expected.st_dev), str(expected.st_ino)])

	def test_attached_missing_program_raises(self) -> None:
		with self.assertRaises(KioskError):
			self.runner.attached([self.path("no-such-program")])

	def test_lines_yields_each_line(self) -> None:
		lines = list(self.runner.lines(python("print('one'); print('two'); print('three')")))
		self.assertEqual(lines, ["one", "two", "three"])

	def test_lines_raises_after_last_line_on_failure(self) -> None:
		seen = []
		with self.assertRaises(KioskError):
			for line in self.runner.lines(python("import sys; print('partial'); sys.exit(2)")):
				seen.append(line)
		self.assertEqual(seen, ["partial"])

	def test_lines_missing_program_raises(self) -> None:
		with self.assertRaises(KioskError):
			list(self.runner.lines([self.path("no-such-program")]))

	def test_lines_stops_program_when_consumer_stops_early(self) -> None:
		# The program prints forever: Closing the generator must stop it instead of waiting for it.
		generator = self.runner.lines(python("import itertools\nfor number in itertools.count():\n\tprint(number, flush=True)"))
		self.assertEqual(next(generator), "0")
		self.assertEqual(next(generator), "1")
		generator.close()


class RecordingRunnerTests(unittest.TestCase):
	"""Makes sure that the runner used by the other tests behaves like a runner, only without starting anything."""

	def test_records_commands_and_succeeds_by_default(self) -> None:
		runner = RecordingRunner()
		self.assertEqual(runner.run("ufw allow ssh").status, 0)
		runner.run_safe(["snap", "set", "chromium", "url=a b"])
		self.assertEqual(runner.commands, ["ufw allow ssh", "snap set chromium 'url=a b'"])
		self.assertEqual(runner.started("snap"), ["snap set chromium 'url=a b'"])

	def test_prepared_replies(self) -> None:
		runner = RecordingRunner()
		runner.reply("apt-get", Result(100, "first"), Result(0, "then on"))
		self.assertEqual(runner.run("apt-get update").output, "first")
		self.assertEqual(runner.run("apt-get update").output, "then on")
		self.assertEqual(runner.run("apt-get update").output, "then on")
		self.assertEqual(runner.run("apt upgrade").output, "")

	def test_failing_reply_makes_safe_variant_raise(self) -> None:
		runner = RecordingRunner()
		runner.reply("reboot", Result(1, "Failed to reboot"))
		with self.assertRaises(KioskError) as context:
			runner.run_safe("reboot")
		self.assertEqual(context.exception.text, "Failed to reboot")

	def test_attached_and_lines(self) -> None:
		runner = RecordingRunner()
		runner.reply("startx", Result(3))
		runner.reply("journalctl", Result(0, "one\ntwo"))
		self.assertEqual(runner.attached(["startx"], log="/tmp/x.log"), 3)
		self.assertEqual(runner.logs["startx"], "/tmp/x.log")
		self.assertEqual(list(runner.lines("journalctl -o short-iso")), ["one", "two"])


if __name__ == "__main__":
	unittest.main()
