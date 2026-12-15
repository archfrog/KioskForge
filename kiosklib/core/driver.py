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

# Import Python v3.x's type hints as these are used extensively in order to allow MyPy to perform static checks on the code.
from typing import List, Optional, Tuple, Type

import abc
import os
import platform
import sys
import traceback

from kiosklib.core.errors import CommandError, Error, FieldError, InternalError, KioskError, TextFileError
from kiosklib.core.invoke import Runner, SystemRunner
from kiosklib.core.logger import Logger
from kiosklib.core.version import Version

# Standard, C-like exit code definitions.
EXIT_SUCCESS = os.EX_OK
EXIT_FAILURE = 1

# How the errors that the scripts raise on purpose are presented to the user: The text of the error follows the prefix.
ERROR_PREFIXES : List[Tuple[Type[Error], str]] = [
	(CommandError,  "Syntax: "),
	(FieldError,    "Error: "),
	(InternalError, "Internal error: "),
	(KioskError,    "Error: "),
]


def unexpected_text(that : BaseException) -> str:
	"""Returns the text of an error that the scripts do not raise on purpose (a bug or something very unusual)."""
	if isinstance(that, OSError):
		# Include the name of the file, if any, that the error relates to.
		text = that.strerror or str(that)
		if that.filename:
			text += f": {that.filename}"
		return text

	# Attempt to get the exception text, if any, through a number of Python-supported means.
	for name in ["message", "strerror", "text"]:
		if hasattr(that, name):
			return str(getattr(that, name))
	return str(that)


def failure_text(that : BaseException) -> str:
	"""Returns the message that tells the user why a script failed."""
	# An error in a specific file knows how to present itself (including the name of the file and the line number).
	if isinstance(that, TextFileError):
		return str(that)

	for (kind, prefix) in ERROR_PREFIXES:
		if isinstance(that, kind):
			return prefix + that.text

	if isinstance(that, Error):
		return f"Unknown error: {that.text}"

	if isinstance(that, KeyboardInterrupt):
		return "Break error: The user hit Ctrl-C to abort the script"

	return f"Fatal error: {unexpected_text(that)}"


class KioskDriver(abc.ABC):
	"""Base class for the classes that implement the respective script features.

	   Every external program is started through the 'runner' of the driver.  The unit tests pass in a runner that records
	   the commands instead of executing them, which is how the scripts are tested without changing the computer.
	"""

	def __init__(self, app_name : str = "", runner : Optional[Runner] = None) -> None:
		if not app_name:
			app_name = self.project
		self.__version = Version(app_name)
		self.__runner = runner or SystemRunner()

	@property
	def project(self) -> str:
		"""Returns the class name of an instance of 'KioskDriver'."""
		return type(self).__name__

	@property
	def version(self) -> Version:
		return self.__version

	@property
	def runner(self) -> Runner:
		"""The object used to start external programs."""
		return self.__runner

	@abc.abstractmethod
	def _main(self, logger : Logger, origin : str, arguments : List[str]) -> None:
		raise InternalError("Abstract method called")

	def main(self, argv : List[str]) -> int:
		# Assume failure until success has been achieved.
		status = EXIT_FAILURE

		with Logger() as logger:
			# Compute full path of this script.
			origin = os.path.dirname(os.path.abspath(argv[0]))

			# NOTE: Handle the temporary working directory created by PyInstaller in a transparent fashion for all scripts.
			if hasattr(sys, "_MEIPASS"):
				# pyrefly: ignore[missing-attribute]
				origin = sys._MEIPASS

			try:
				# Call the derived class' _main() function.
				self._main(logger, origin, argv[1:])

				# Signal success to the client (caller).
				status = EXIT_SUCCESS
			except (Exception, KeyboardInterrupt) as that:		# pylint: disable=broad-exception-caught
				logger.error(failure_text(that))

				# Unexpected errors are bugs, or something very unusual, so show where they originate from.
				if not isinstance(that, (Error, KeyboardInterrupt)):
					logger.error(traceback.format_exc())

		# If not running from a console, wait for a keypress so that the user can read the output.
		if platform.system() == "Windows" and not "PROMPT" in os.environ:
			print()
			try:
				input("*** Press ENTER to continue and close this window")
			except (EOFError, KeyboardInterrupt):
				# There is no keyboard to read from (input was redirected) or the user hit Ctrl-C: Simply continue.
				pass

		return status
