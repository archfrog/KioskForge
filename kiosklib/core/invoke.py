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

# Library module that starts external programs.
#
# All code that needs to start a program does so through an instance of 'Runner', which it is handed by its creator.  The
# scripts use 'SystemRunner', which really starts programs, whereas the unit tests use a runner that merely records the commands.

# Import Python v3.x's type hints as these are used extensively in order to allow MyPy to perform static checks on the code.
from typing import Dict, Generator, List, Optional, Sequence, Union

import abc
import shlex
import subprocess

from kiosklib.core.errors import InternalError, KioskError

# The status code used by POSIX shells to report that a command could not be found or started.
STATUS_NOT_STARTED = 127

# A command is either a single string, which is split into words using shell rules, or a list of words.  Use a list whenever a
# word originates from the user (a URL, for instance) as such a word may contain spaces and quotes.
Command = Union[str, Sequence[str]]

# The environment variables of a new process or None to let it inherit those of the current process.
Environment = Optional[Dict[str, str]]


def command_words(command : Command) -> List[str]:
	"""Returns the words of a command.  Raises 'KioskError' if the command is empty or cannot be split into words."""
	try:
		words = shlex.split(command) if isinstance(command, str) else list(command)
	except ValueError as that:
		raise KioskError(f"Malformed command line ({that}): {command}") from that
	if not words:
		raise KioskError("Empty command line")
	return words


class Result:
	"""The result (status code, output) of an action."""

	def __init__(self, status : int = 0, output : str = "") -> None:
		self.__output = output
		self.__status = status

	@property
	def output(self) -> str:
		return self.__output

	@property
	def status(self) -> int:
		return self.__status


class Runner(abc.ABC):
	"""Something that is able to start external programs."""

	@abc.abstractmethod
	def run(self, command : Command, environment : Environment = None) -> Result:
		"""Invokes a program, waits for it to exit, and returns its exit code and its output (stdout and stderr combined)."""
		raise NotImplementedError("Abstract method called")

	def run_safe(self, command : Command, environment : Environment = None) -> None:
		"""Variant of 'run()' that throws a KioskError exception, with the output of the program, if the program fails."""
		result = self.run(command, environment)
		if result.status != 0:
			raise KioskError(result.output or f"Command failed with status {result.status}: {shlex.join(command_words(command))}")

	@abc.abstractmethod
	def attached(self, command : Command, environment : Environment = None, log : str = "") -> int:
		"""
			Invokes a program WITHOUT capturing its output and returns its exit code.

			Use this for programs that run for hours or days (X11, the user's application) as 'run()' keeps all output in
			memory until the program exits.  The program inherits the console unless 'log' names a file, in which case the
			output is written to that file (which is truncated first).

			NOTE: The program always inherits the standard INPUT device.  This is essential to 'startx', which asks which
			NOTE: terminal its input is connected to in order to start X11 on the virtual console of the current login session.
		"""
		raise NotImplementedError("Abstract method called")

	@abc.abstractmethod
	def lines(self, command : Command, environment : Environment = None) -> Generator[str, None, None]:
		"""
			Invokes a program and yields its output one line at a time, without the line terminator, as the program produces it.

			Use this for programs that produce a lot of output (the entire system journal, for instance) as only a single line
			is kept in memory at any time.  Raises 'KioskError' when the program cannot be started or exits with a non-zero
			status.
		"""
		raise NotImplementedError("Abstract method called")


class SystemRunner(Runner):
	"""The runner that really starts programs on the computer that it runs on."""

	def run(self, command : Command, environment : Environment = None) -> Result:
		words = command_words(command)

		# NOTE: The child process inherits 'os.environ' unless an explicit environment is passed in.

		# Capture stderr and stdout interleaved in the same output string by using stderr=...STDOUT and stdout=...PIPE.
		try:
			result = subprocess.run(
				words,
				stderr=subprocess.STDOUT,
				stdout=subprocess.PIPE,
				check=False,
				shell=False,
				text=False,
				env=environment
			)
		except OSError as that:
			# The program does not exist or cannot be started: Report this the way a shell does instead of throwing 'OSError'.
			return Result(STATUS_NOT_STARTED, f"Unable to start '{words[0]}': {that.strerror or that}")

		# Convert bytes from command into a UTF-8 text string (programs occasionally output invalid UTF-8, don't crash on that).
		output = result.stdout.decode('utf-8', errors="replace").strip()

		return Result(result.returncode, output)

	def attached(self, command : Command, environment : Environment = None, log : str = "") -> int:
		words = command_words(command)
		try:
			if not log:
				return subprocess.run(words, check=False, shell=False, env=environment).returncode

			with open(log, "wb") as stream:
				return subprocess.run(
					words,
					stdout=stream,
					stderr=subprocess.STDOUT,
					check=False,
					shell=False,
					env=environment
				).returncode
		except OSError as that:
			raise KioskError(f"Unable to start '{words[0]}': {that.strerror or that}") from that

	def lines(self, command : Command, environment : Environment = None) -> Generator[str, None, None]:
		words = command_words(command)
		try:
			# pylint: disable-next=consider-using-with
			process = subprocess.Popen(
				words,
				stdin=subprocess.DEVNULL,
				stdout=subprocess.PIPE,
				stderr=subprocess.STDOUT,
				shell=False,
				text=True,
				encoding="utf-8",
				errors="replace",
				env=environment
			)
		except OSError as that:
			raise KioskError(f"Unable to start '{words[0]}': {that.strerror or that}") from that

		stream = process.stdout
		if stream is None:
			raise InternalError("Pipe to child process was not created")

		finished = False
		try:
			for line in stream:
				yield line.rstrip("\r\n")
			finished = True
		finally:
			# If the caller stops reading before the end, stop the program so that it does not linger around forever.
			if not finished:
				process.kill()
			stream.close()
			status = process.wait()

		if status != 0:
			raise KioskError(f"Command failed with status {status}: {shlex.join(words)}")
