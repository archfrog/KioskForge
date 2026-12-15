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

class Error(Exception):
	"""The base class for all exceptions."""

	def __init__(self, text : str) -> None:
		# NOTE: Pass the text on to 'Exception' so that 'str(error)' yields the text rather than an empty string.
		super().__init__(text)
		self.__text = text

	@property
	def text(self) -> str:
		return self.__text


class CommandError(Error):
	"""Exception used to signal that a syntax error, when invoking a KioskForge script, has been detected."""


class InputError(Error):
	"""Base exception thrown if an error not related to a field occurs during input or output, otherwise a FieldError is thrown."""


class TextFileError(InputError):
	"""Exception used to report an error in a specific line of a specific file."""

	def __init__(self, file : str, line : int, text : str) -> None:
		super().__init__(text)
		self.__file = file
		self.__line = line

	@property
	def file(self) -> str:
		return self.__file

	@property
	def line(self) -> int:
		return self.__line

	def __str__(self) -> str:
		result = "(" + self.__file
		if self.__line:
			result += ":" + str(self.__line)
		result += ") Error: " + self.text
		return result


class UnassignedFieldError(TextFileError):
	"""Exception used to report that a kiosk file never assigns a given field (typically a kiosk file from an older version)."""

	def __init__(self, file : str, field : str) -> None:
		super().__init__(file, 0, f"Field never assigned: {field}")
		self.__field = field

	@property
	def field(self) -> str:
		return self.__field


class FieldError(InputError):
	"""Exception thrown if an input/output error is related to a particular option ("field")."""

	def __init__(self, field : str, text : str) -> None:
		super().__init__(text)
		self.__field = field

	@property
	def field(self) -> str:
		return self.__field


class KioskError(Error):
	"""Generic exception used for all kinds of errors while running this script."""


class InternalError(Error):
	"""Exception used to signal that an internal error has been discovered."""
