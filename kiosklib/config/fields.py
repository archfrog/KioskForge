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

import abc
import re
import time
from typing import Any, Dict, List, TypeVar

from kiosklib.config.convert import BOOLEANS
from kiosklib.config.secrets import BCRYPT_MAXIMUM_BYTES, password_hashed
from kiosklib.core.errors import Error, FieldError, InputError, InternalError, KioskError, TextFileError, UnassignedFieldError
from kiosklib.core.files import text_write_atomic
from kiosklib.core.logger import Logger
from kiosklib.core.version import Version

# The value assigned to redacted fields, see 'Fields.redact()'.
REDACTED = "REDACTED"

# The concrete type of a field, which 'Fields.add()' returns unaltered so that MyPy knows the type of each field.
FieldT = TypeVar("FieldT", bound="Field")


class Field(abc.ABC):
	"""
		Base class for configuration fields; these are name/data/hint triplets.

		NOTE: The 'hint' value is really a 'help' value but MyPy whines if I use the preferred name of 'help'.
	"""

	def __init__(self, name : str, hint : str) -> None:
		self.__name = name
		self.__hint = hint

	@property
	@abc.abstractmethod
	def data(self) -> Any:
		"""The value of the field as a Python value (bool, int, or str)."""
		raise NotImplementedError("Abstract method called")

	@property
	def hint(self) -> str:
		return self.__hint

	@property
	def name(self) -> str:
		return self.__name

	@property
	@abc.abstractmethod
	def text(self) -> str:
		"""The value of the field as it is written to a kiosk file."""
		raise NotImplementedError("Abstract method called")

	@property
	@abc.abstractmethod
	def type(self) -> str:
		"""A short description of the type of the field, which is written to kiosk files."""
		raise NotImplementedError("Abstract method called")

	@abc.abstractmethod
	def parse(self, data : str) -> None:
		"""Checks and assigns a new value read from a kiosk file.  Raises 'FieldError' if the value is invalid."""
		raise NotImplementedError("Abstract method called")

	def redact(self) -> None:
		"""Replaces a sensitive value with 'REDACTED'.  Only string fields support this."""
		raise InternalError(f"Field cannot be redacted: {self.name}")


class BooleanField(Field):
	"""Derived class that implements a boolean field."""

	def __init__(self, name : str, data : str, hint : str) -> None:
		# NOTE: The class members MUST be assigned before using super().__init__() as it (lamely) calls .parse()!
		self.__data = False
		super().__init__(name, hint)

		self.parse(data)

	@property
	def data(self) -> bool:
		return self.__data

	@property
	def text(self) -> str:
		return "true" if self.__data else "false"

	@property
	def type(self) -> str:
		return "boolean value: 'true' or 'false'"

	def parse(self, data : str) -> None:
		if not data:
			raise FieldError(self.name, f"Missing value in field '{self.name}'")

		try:
			self.__data = BOOLEANS[data.lower()]
		except KeyError as that:
			raise FieldError(self.name, f"Invalid value in field '{self.name}': {data}") from that


class NaturalField(Field):
	"""Derived class that implements a natural (unsigned integer) field."""

	def __init__(self, name : str, data : str, hint : str, lower : int, upper : int) -> None:
		# NOTE: The class members MUST be assigned before using super().__init__() as it (lamely) calls .parse()!
		self.__data  = 0
		self.__lower = lower
		self.__upper = upper
		super().__init__(name, hint)

		self.parse(data)

	@property
	def data(self) -> int:
		return self.__data

	@property
	def lower(self) -> int:
		return self.__lower

	@property
	def upper(self) -> int:
		return self.__upper

	@property
	def text(self) -> str:
		return str(self.__data)

	@property
	def type(self) -> str:
		return "natural number: integer without a sign"

	def parse(self, data : str) -> None:
		if not data:
			raise FieldError(self.name, f"Missing value in field '{self.name}'")
		if data[0] == '-':
			raise FieldError(self.name, f"Invalid positive integer in field '{self.name}': {data}")

		# NOTE: 'int()' accepts signs, spaces, underscores, and non-Western digits, none of which belong in a kiosk file.
		if not (data.isascii() and data.isdigit()):
			raise FieldError(self.name, f"Invalid integer in field '{self.name}': {data}")
		value = int(data)

		if value < self.__lower or value > self.__upper:
			raise FieldError(self.name, f"Value outside bounds ({self.__lower}..{self.__upper}) in field '{self.name}': {data}")

		self.__data = value


class OptionalStringField(Field):
	"""Derived class that implements an optional string field."""

	def __init__(self, name : str, data : str, hint : str) -> None:
		# NOTE: The class members MUST be assigned before using super().__init__() as it (lamely) calls .parse()!
		self.__data = ""
		super().__init__(name, hint)

		self.parse(data)

	@property
	def data(self) -> str:
		return self.__data

	@property
	def text(self) -> str:
		return self.__data

	@property
	def type(self) -> str:
		return "optional string"

	def parse(self, data : str) -> None:
		self.__data = data

	def redact(self) -> None:
		# NOTE: The value is assigned directly, without checking it, as 'REDACTED' is not a valid SSH key, etc.
		# NOTE: An empty value stays empty: It reveals nothing and tells the reader that the field was not in use.
		if self.__data:
			self.__data = REDACTED


class StringField(OptionalStringField):
	"""Derived class that implements a mandatory string field."""

	@property
	def type(self) -> str:
		return "mandatory, non-empty string"

	def parse(self, data : str) -> None:
		if not data:
			raise FieldError(self.name, f"Missing value in field '{self.name}'")
		OptionalStringField.parse(self, data)


class ChoiceField(StringField):
	"""Derived class that implements a choice from a predefined list of valid choices."""

	def __init__(self, name : str, data : str, hint : str, choices : List[str]) -> None:
		# NOTE: The class members MUST be assigned before using super().__init__() as it (lamely) calls .parse()!
		self.__choices = choices
		super().__init__(name, data, hint)

	@property
	def choices(self) -> List[str]:
		return list(self.__choices)

	@property
	def type(self) -> str:
		return "mandatory value from list of valid values"

	def parse(self, data : str) -> None:
		if data not in self.__choices:
			raise FieldError(self.name, f"Invalid value in field '{self.name}': {data}")

		StringField.parse(self, data)


class PasswordField(StringField):
	"""Derived class that checks a Linux password."""

	@property
	def type(self) -> str:
		return "mandatory, non-empty password"

	def parse(self, data : str) -> None:
		# Report error if the password string is empty.
		if not data:
			raise FieldError(self.name, f"Password cannot be empty in field '{self.name}'")

		# Allow hashed password, without enforcing a length restriction.
		# NOTE: The maximum length of a password input to 'bcrypt' is 72 BYTES, which is less than 72 non-English characters.
		if not password_hashed(data) and len(data.encode('utf-8')) > BCRYPT_MAXIMUM_BYTES:
			raise FieldError(
				self.name,
				f"Password too long - cannot exceed {BCRYPT_MAXIMUM_BYTES} bytes (as UTF-8) - in field '{self.name}'"
			)

		# Finally, store the hashed or unhashed password.
		StringField.parse(self, data)


class RegexField(StringField):
	"""Derived class that implements a string field validated by a regular expression."""

	def __init__(self, name : str, data : str, hint : str, regex : str) -> None:
		# NOTE: The class members MUST be assigned before using super().__init__() as it (lamely) calls .parse()!
		self.__regex = regex
		super().__init__(name, data, hint)

	@property
	def regex(self) -> str:
		return self.__regex

	@property
	def type(self) -> str:
		return "mandatory regular expression: a valid pattern"

	def parse(self, data : str) -> None:
		if not data:
			raise FieldError(self.name, f"Missing value in field '{self.name}'")

		if not re.fullmatch(self.__regex, data):
			raise FieldError(self.name, f"Invalid value in field '{self.name}': {data}")

		StringField.parse(self, data)


class OptionalRegexField(RegexField):
	"""Derived class that implements an optional string field validated by a regular expression."""

	@property
	def type(self) -> str:
		return "optional regular expression"

	def parse(self, data : str) -> None:
		if not data:
			OptionalStringField.parse(self, data)
			return

		RegexField.parse(self, data)


class OptionalTimeField(OptionalStringField):
	"""Derived class that implements an optional time (HH:MM) field.

	   The value is stored in its canonical form: '5:30' becomes '05:30'.
	"""

	@property
	def type(self) -> str:
		return "optional time string of the form HH:MM"

	@property
	def hour(self) -> int:
		"""The hour (0..23).  Only valid if the field is not empty."""
		return self._part(0)

	@property
	def minute(self) -> int:
		"""The minute (0..59).  Only valid if the field is not empty."""
		return self._part(1)

	def _part(self, index : int) -> int:
		if not self.data:
			raise InternalError(f"Time field is empty: {self.name}")
		return int(self.data.split(":")[index])

	def parse(self, data : str) -> None:
		if not data:
			OptionalStringField.parse(self, data)
			return

		try:
			# Let time.strptime() validate the time value.
			parsed = time.strptime(data, "%H:%M")
		except ValueError as that:
			raise FieldError(self.name, f"Invalid time specification in field '{self.name}': {data}") from that

		# NOTE: 'strptime()' accepts '5:3' so store the time in its canonical form, which other code relies on.
		OptionalStringField.parse(self, f"{parsed.tm_hour:02d}:{parsed.tm_min:02d}")


class Fields:
	"""
		The fields manager: An ordered collection of fields, which can be loaded from and saved to a kiosk file.

		A derived class adds its fields in its constructor and keeps each of them in an attribute of the proper type:

			self.hostname = self.add(OptionalRegexField("hostname", "", HOSTNAME_HELP, r"[A-Za-z0-9-]{1,63}"))

		This way MyPy knows that 'kiosk.hostname.data' is a string, that 'kiosk.swap_size.data' is an integer, and that
		'kiosk.hostnmae' is a typing error.
	"""

	def __init__(self, version : Version) -> None:
		self.__version = version
		self.__fields : Dict[str, Field] = {}
		self.__edited : Dict[str, bool] = {}

	@property
	def version(self) -> Version:
		return self.__version

	@property
	def names(self) -> List[str]:
		"""The names of all fields in the order that they were created."""
		return list(self.__fields.keys())

	def add(self, field : FieldT) -> FieldT:
		"""Adds a new field and returns it."""
		# Check that the field hasn't been created before.
		if field.name in self.__fields:
			raise InternalError(f"Field already exists: {field.name}")

		# Check that the field does not hide one of the methods of this class.
		if hasattr(type(self), field.name):
			raise InternalError(f"Field name is reserved: {field.name}")

		# Create the field.
		self.__fields[field.name] = field

		# Create an new, false entry in the 'self.__edited' dictionary.
		self.__edited[field.name] = False

		return field

	def field(self, name : str) -> Field:
		"""Returns the named field.  Use the attributes of the derived class when the name is known in advance."""
		if name not in self.__fields:
			raise InternalError(f"Unknown field: {name}")
		return self.__fields[name]

	def assign(self, name : str, data : str) -> None:
		"""Attempts to assign a field by calling the 'parse()' method on it and then save the edit in 'self.__edited'."""
		self.field(name).parse(data.rstrip())
		self.__edited[name] = True

	def check(self, path : str) -> List[TextFileError]:
		"""Returns a list of errors detected in the inter-dependent options in the kiosk."""
		del path
		return []

	@property
	def edited(self) -> bool:
		return any(self.__edited.values())

	def unedit(self) -> None:
		for name in self.__edited:
			self.__edited[name] = False

	def redact(self, fields : List[str]) -> None:
		"""
			Redacts the specified fields in the kiosk by replacing their values with 'REDACTED'.

			NOTE: Be careful to NOT use any of the redacted fields after they have been set to 'REDACTED'!
		"""
		for name in fields:
			self.field(name).redact()
			self.__edited[name] = True

	def load_list(self, path : str, allow_redefinitions : bool = False) -> List[TextFileError]:
		# Returns a list of errors encountered while loading the .kiosk file.
		result : List[TextFileError] = []

		# Clear the dictionary of edits so that we can detect unassigned fields.
		self.unedit()

		# Read in the specified file and split it into individual lines.
		# NOTE: Windows editors like to begin UTF-8 files with a byte order mark (BOM), which "utf-8-sig" silently discards.
		try:
			with open(path, "rt", encoding="utf-8-sig") as stream:
				lines = stream.read().split('\n')
		except UnicodeDecodeError:
			return [TextFileError(path, 0, "File is not a UTF-8 text file")]

		# The names of the fields that the file attempts to assign, whether or not the attempt is successful.
		seen = set()

		# Process each line in turn.
		number = 0
		for line in lines:
			# Increment the line number, used for error reporting.
			number += 1

			# Remove trailing whitespaces.
			line = line.rstrip()

			# Ignore empty lines.
			if len(line) == 0:
				continue

			# Ignore comment lines.
			if line[0] in ['#', ';']:
				continue

			# Append some exceptions to the 'result' list of errors detected while parsing the file.
			try:
				# Process unsupported section marker.
				if line[0] == '[' and line[-1] == ']':
					raise InputError("Sections not supported in kiosk files")

				# Parse name/data pair (name=data).
				index = line.find('=')
				if index == -1:
					raise InputError("Missing delimiter (=) in line")
				( name, data ) = ( line[:index].strip(), line[index + 1:].strip() )

				# Check that the field is known to us.
				if not name in self.__fields:
					raise InputError(f"Unknown field: {name}")

				# Check that the field has not already been assigned more than once (it is set first time by the constructor).
				if not allow_redefinitions and name in seen:
					raise InputError(f"Illegal redefinition of field '{name}'")
				seen.add(name)

				# Attempt to assign the field and its new value, while keeping track of edits.
				self.assign(name, data)
			except Error as that:
				result.append(TextFileError(path, number, that.text))

		# Check that all fields were assigned by the configuration file.
		# NOTE: A field with an invalid value has been reported above; don't report it as unassigned, too.
		for name in self.__fields:
			if name not in seen:
				result.append(UnassignedFieldError(path, name))

		# Check the integrity of the kiosk file.
		result += self.check(path)

		# From a client point of view, the kiosk is without edits just after having been loaded.
		self.unedit()

		return result

	def load_safe(self, logger : Logger, path : str) -> None:
		try:
			errors = self.load_list(path)
		except OSError as that:
			raise KioskError(f"Unable to read file '{path}': {that.strerror or that}") from that

		if errors:
			for error in errors:
				logger.error(str(error))
			print()
			raise KioskError(f"{len(errors)} error(s) detected while reading file '{path}'")

	def render(self) -> str:
		"""Returns the complete text of the kiosk file: Every field preceded by its documentation."""
		lines = []
		lines.append(f"# {self.__version.product} v{self.__version.version} kiosk definition file.")
		lines.append("# Please edit this file using your favorite text editor.")
		lines.append("")

		for field in self.__fields.values():
			# Write a line of asterisks to indicate start of the field's help text.
			lines.append(f"#{78 * '*'}")

			# Write the field name and its type.
			lines.append(f"# Option '{field.name}' ({field.type})")
			lines.append("#")

			# Write the hint text.
			for line in field.hint.split("\n"):
				lines.append(f"# {line}")

			# Write a line of asterisks to indicate end of the field's help text.
			lines.append(f"#{78 * '*'}")

			# Write the field name and data.
			lines.append(f"{field.name}={field.text}")

			# Output an empty line between fields and after the last field.
			lines.append("")

		return "\n".join(lines) + "\n"

	def save(self, path : str) -> None:
		# Generate the kiosk file.
		# NOTE: The file is replaced atomically: It may be the only copy of the user's private SSH key so it must not be lost.
		text_write_atomic(path, self.render())
