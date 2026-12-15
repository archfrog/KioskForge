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
#
# This script defines the class 'Filesystems', which handles parsing and writing of the '/etc/fstab' file.

# Import Python v3.x's type hints as these are used extensively in order to allow MyPy to perform static checks on the code.
from typing import List, TextIO

import abc
import io

from kiosklib.core.errors import KioskError
from kiosklib.core.files import text_write_atomic


class Line(abc.ABC):
	"""A single line in /etc/fstab."""

	@abc.abstractmethod
	def write(self, stream : TextIO) -> None:
		raise NotImplementedError("Abstract method called")


class Empty(Line):
	"""An empty line in /etc/fstab."""

	def write(self, stream : TextIO) -> None:
		stream.write("\n")


class Comment(Line):
	"""A comment line in /etc/fstab (starts with ';' or '#')."""

	def __init__(self, text : str) -> None:
		self.__text = text

	@property
	def text(self) -> str:
		return self.__text

	def write(self, stream : TextIO) -> None:
		stream.write(self.__text)
		stream.write("\n")


class Mount(Line):
	"""A mount line in /etc/fstab (made up of four to six fields)."""

	def __init__(self, text : str) -> None:
		fields = text.split()
		if len(fields) < 4 or len(fields) > 6:
			raise KioskError(f"Invalid line encountered: {' '.join(fields)}")

		try:
			self.__dump = -1 if len(fields) < 5 else int(fields[4])
			self.__pass = -1 if len(fields) < 6 else int(fields[5])
		except ValueError as that:
			raise KioskError(f"Invalid number encountered in line: {' '.join(fields)}") from that

		self.__file_system = fields[0]
		self.__mount_point = fields[1]
		self.__type        = fields[2]
		self.__options     = fields[3]

	@property
	def file_system(self) -> str:
		return self.__file_system

	@file_system.setter
	def file_system(self, value : str) -> None:
		self.__file_system = value

	@property
	def mount_point(self) -> str:
		return self.__mount_point

	@mount_point.setter
	def mount_point(self, value : str) -> None:
		self.__mount_point = value

	@property
	def type(self) -> str:
		return self.__type

	@type.setter
	def type(self, value : str) -> None:
		self.__type = value

	@property
	def options(self) -> List[str]:
		return self.__options.split(",")

	@options.setter
	def options(self, value : List[str]) -> None:
		self.__options = ",".join(value)

	@property
	def dump(self) -> int:
		return self.__dump

	@dump.setter
	def dump(self, value : int) -> None:
		self.__dump = value

	@property
	def pass_(self) -> int:
		return self.__pass

	@pass_.setter
	def pass_(self, value : int) -> None:
		self.__pass = value

	def option_add(self, option : str) -> bool:
		"""Adds a mount option unless it is already present.  Returns True if the option was added."""
		options = self.options
		if option in options:
			return False
		self.options = options + [option]
		return True

	def write(self, stream : TextIO) -> None:
		stream.write(self.__file_system)

		stream.write("\t")
		stream.write(self.__mount_point)

		stream.write("\t")
		stream.write(self.__type)

		stream.write("\t")
		stream.write(self.__options)

		# NOTE: The fields are positional so the 'dump' field must be written, as zero, if only the 'pass' field is assigned.
		if self.__dump != -1 or self.__pass != -1:
			stream.write("\t")
			stream.write(str(max(self.__dump, 0)))

		if self.__pass != -1:
			stream.write("\t")
			stream.write(str(self.__pass))

		stream.write("\n")


class Filesystems:
	"""A complete /etc/fstab file, which preserves empty lines, comments, and the actual mount lines."""

	def __init__(self) -> None:
		self.__lines : List[Line] = []

	@property
	def lines(self) -> List[Line]:
		return self.__lines

	@lines.setter
	def lines(self, value : List[Line]) -> None:
		self.__lines = value

	@property
	def mounts(self) -> List[Mount]:
		"""Returns the mount lines (only)."""
		return [line for line in self.__lines if isinstance(line, Mount)]

	@property
	def text(self) -> str:
		"""Returns the complete text of the file."""
		stream = io.StringIO()
		for line in self.__lines:
			line.write(stream)
		return stream.getvalue()

	def parse(self, text : str) -> None:
		"""Replaces the current lines with those in 'text'."""
		lines = text.split("\n")

		# A text file ends in a new line, which does not make up a line of its own (or the file would grow on every save).
		if lines and lines[-1] == "":
			del lines[-1]

		result : List[Line] = []
		for line in lines:
			# NOTE: Leading whitespace is insignificant in /etc/fstab.
			stripped = line.strip()
			if len(stripped) == 0:
				result.append(Empty())
			elif stripped[0] in "#;":
				result.append(Comment(line))
			else:
				result.append(Mount(line))
		self.__lines = result

	def load(self, path : str) -> None:
		# NOTE: Open as utf-8 in case there is UTF-8 text in comments.
		with open(path, "rt", encoding="utf-8") as reader:
			self.parse(reader.read())

	def save(self, path : str) -> None:
		# NOTE: Write the file atomically: A half written /etc/fstab, due to a loss of power, renders the kiosk unbootable.
		text_write_atomic(path, self.text, newline="\n")
