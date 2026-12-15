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

# Shared helpers for the unit tests.

# Import Python v3.x's type hints as these are used extensively in order to allow MyPy to perform static checks on the code.
from typing import Dict, Generator, List, Tuple

import os
import shlex
import sys
import tempfile
import unittest

from kiosklib.core.errors import KioskError
from kiosklib.core.invoke import Command, command_words, Environment, Result, Runner
from kiosklib.core.logger import Logger, SYSLOG_LOG_ERR, SYSLOG_LOG_INFO
from kiosklib.core.paths import KioskPaths

# Many tests rely on POSIX features (access bits, owners, signals) and are skipped on Windows.
POSIX = sys.platform != "win32"

# The root folder of the project (the parent of the 'tests' folder).
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def user_id() -> int:
	"""Returns the numeric id of the user that runs the tests (POSIX only)."""
	if sys.platform != "win32":
		return os.getuid()

	raise unittest.SkipTest("Requires POSIX users")


def user_name() -> str:
	"""Returns the name of the user that runs the tests (POSIX only)."""
	if sys.platform != "win32":
		import pwd				# pylint: disable=import-outside-toplevel, import-error
		return pwd.getpwuid(os.getuid()).pw_name
	raise unittest.SkipTest("Requires POSIX users")


def group_name() -> str:
	"""Returns the name of the primary group of the user that runs the tests (POSIX only)."""
	if sys.platform != "win32":
		import grp				# pylint: disable=import-outside-toplevel, import-error
		return grp.getgrgid(os.getgid()).gr_name
	raise unittest.SkipTest("Requires POSIX groups")


def mode_of(path : str) -> int:
	"""Returns the access bits of a disk item."""
	return os.stat(path).st_mode & 0o7777


class RecordingLogger(Logger):
	"""A logger that records its messages instead of sending them to the console and the system log."""

	def __init__(self) -> None:		# pylint: disable=super-init-not-called
		self.messages : List[Tuple[int, str]] = []

	def _write(self, kind : int, text : str) -> None:
		self.messages.append((kind, text))

	def close(self) -> None:
		pass

	@property
	def errors(self) -> List[str]:
		return [text for (kind, text) in self.messages if kind == SYSLOG_LOG_ERR]

	@property
	def infos(self) -> List[str]:
		return [text for (kind, text) in self.messages if kind == SYSLOG_LOG_INFO]

	@property
	def text(self) -> str:
		return "\n".join(text for (_, text) in self.messages)


class RecordingRunner(Runner):
	"""
		A runner that records the commands that it is asked to run instead of running them.

		Every command succeeds, without any output, unless a reply has been prepared for it using 'reply()'.
	"""

	def __init__(self) -> None:
		# The commands in the order they were issued, each as a single line of text.
		self.commands : List[str] = []
		# The 'log' argument of the commands that were started using 'attached()', by command line.
		self.logs : Dict[str, str] = {}
		self.__replies : List[Tuple[str, List[Result]]] = []

	def reply(self, prefix : str, *results : Result) -> None:
		"""
			Prepares the results of the commands that begin with 'prefix': One result per invocation, the last one forever.

			The most recently prepared prefix that matches a command wins.
		"""
		self.__replies.insert(0, (prefix, list(results)))

	def _result(self, command : Command) -> Result:
		line = shlex.join(command_words(command))
		self.commands.append(line)
		for (prefix, results) in self.__replies:
			if line.startswith(prefix):
				return results.pop(0) if len(results) > 1 else results[0]
		return Result()

	def started(self, prefix : str) -> List[str]:
		"""Returns the recorded commands that begin with 'prefix'."""
		return [command for command in self.commands if command.startswith(prefix)]

	def run(self, command : Command, environment : Environment = None) -> Result:
		return self._result(command)

	def attached(self, command : Command, environment : Environment = None, log : str = "") -> int:
		result = self._result(command)
		self.logs[self.commands[-1]] = log
		return result.status

	def lines(self, command : Command, environment : Environment = None) -> Generator[str, None, None]:
		result = self._result(command)
		yield from result.output.splitlines()
		if result.status != 0:
			raise KioskError(f"Command failed with status {result.status}: {self.commands[-1]}")


def kiosk_paths(home : str) -> KioskPaths:
	"""Returns the layout of a kiosk whose user is whoever runs the tests and whose home folder is 'home' (POSIX only)."""
	return KioskPaths(user_name(), home)


class FolderTestCase(unittest.TestCase):
	"""Base class of tests that need a temporary folder, which is removed when the test has finished."""

	def setUp(self) -> None:
		super().setUp()
		# NOTE: Resolve symbolic links as some systems place the temporary folder behind one.
		self.folder = os.path.realpath(self.enterContext(tempfile.TemporaryDirectory()))	# pylint: disable=consider-using-with

	def path(self, *names : str) -> str:
		"""Returns the path of an item in the temporary folder."""
		return os.path.join(self.folder, *names)

	def write(self, name : str, text : str) -> str:
		"""Creates a text file (with Linux line endings), and its parent folders, and returns its path."""
		path = self.path(name)
		os.makedirs(os.path.dirname(path), exist_ok=True)
		with open(path, "wt", encoding="utf-8", newline="\n") as stream:
			stream.write(text)
		return path

	def read(self, name : str) -> str:
		"""Returns the exact contents (line endings are not translated) of a text file."""
		with open(self.path(name), "rt", encoding="utf-8", newline="") as stream:
			return stream.read()
