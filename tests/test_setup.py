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

import copy
import contextlib
import io
import unittest
from typing import List

from kiosklib.core.errors import FieldError, InternalError, KioskError, TextFileError, UnassignedFieldError
from kiosklib.config.fields import BooleanField, ChoiceField, Fields, NaturalField, OptionalRegexField, OptionalStringField
from kiosklib.config.fields import OptionalTimeField, PasswordField, REDACTED, RegexField, StringField
from kiosklib.core.version import Version
from tests.support import FolderTestCase, RecordingLogger


class FieldTests(unittest.TestCase):
	"""Tests the individual field classes."""

	def test_boolean_field(self) -> None:
		field = BooleanField("managed", "false", "help")
		self.assertIs(field.data, False)
		for (text, value) in [("true", True), ("TRUE", True), ("y", True), ("1", True), ("f", False), ("n", False), ("0", False)]:
			field.parse(text)
			self.assertIs(field.data, value)
		field.parse("True")
		self.assertEqual(field.text, "true")
		self.assertEqual((field.name, field.hint), ("managed", "help"))

	def test_boolean_field_rejects_invalid_values(self) -> None:
		field = BooleanField("managed", "false", "help")
		for text in ["", "yes", "maybe", "2"]:
			with self.assertRaises(FieldError) as context:
				field.parse(text)
			self.assertEqual(context.exception.field, "managed")
		self.assertIs(field.data, False)

	def test_natural_field(self) -> None:
		field = NaturalField("sound_level", "80", "help", 0, 100)
		self.assertEqual(field.data, 80)
		field.parse("0")
		self.assertEqual(field.data, 0)
		field.parse("100")
		self.assertEqual((field.data, field.text), (100, "100"))
		self.assertEqual((field.lower, field.upper), (0, 100))

	def test_natural_field_rejects_invalid_values(self) -> None:
		field = NaturalField("sound_level", "80", "help", 0, 100)
		# NOTE: 'int()' happily accepts ' 5', '+5', '1_0', and Arabic digits, none of which are natural numbers to the user.
		for text in ["", "-1", "101", "ten", "1.5", " 5", "+5", "1_0", "٥"]:
			with self.assertRaises(FieldError):
				field.parse(text)
		self.assertEqual(field.data, 80)

	def test_optional_string_field(self) -> None:
		field = OptionalStringField("wifi_name", "", "help")
		self.assertEqual(field.data, "")
		field.parse("My Wi-Fi")
		self.assertEqual((field.data, field.text), ("My Wi-Fi", "My Wi-Fi"))

	def test_string_field_is_mandatory(self) -> None:
		field = StringField("command", "https://example.org", "help")
		with self.assertRaises(FieldError):
			field.parse("")
		self.assertEqual(field.data, "https://example.org")
		with self.assertRaises(FieldError):
			StringField("command", "", "help")

	def test_choice_field(self) -> None:
		field = ChoiceField("type", "web", "help", ["cli", "x11", "web"])
		field.parse("cli")
		self.assertEqual(field.data, "cli")
		self.assertEqual(field.choices, ["cli", "x11", "web"])
		for text in ["", "WEB", "gui"]:
			with self.assertRaises(FieldError):
				field.parse(text)

	def test_password_field(self) -> None:
		field = PasswordField("user_code", "secret", "help")
		field.parse("x" * 72)
		with self.assertRaises(FieldError):
			field.parse("")
		with self.assertRaises(FieldError):
			field.parse("x" * 73)

	def test_password_field_counts_bytes_not_characters(self) -> None:
		# 40 Danish letters are 80 bytes in UTF-8, which is more than 'bcrypt' is able to hash.
		field = PasswordField("user_code", "secret", "help")
		with self.assertRaises(FieldError):
			field.parse("æ" * 40)
		field.parse("æ" * 36)

	def test_password_field_accepts_hashed_password_of_any_length(self) -> None:
		field = PasswordField("user_code", "secret", "help")
		hashed = "$2b$12$" + "a" * 53
		field.parse(hashed)
		self.assertEqual(field.data, hashed)

	def test_regex_field(self) -> None:
		field = RegexField("wifi_country", "US", "help", r"[A-Z]{2}")
		field.parse("DK")
		self.assertEqual((field.data, field.regex), ("DK", r"[A-Z]{2}"))
		for text in ["", "dk", "DNK", "D"]:
			with self.assertRaises(FieldError):
				field.parse(text)

	def test_optional_regex_field(self) -> None:
		field = OptionalRegexField("hostname", "", "help", r"[A-Za-z0-9-]{1,63}")
		field.parse("kiosk-1")
		field.parse("")
		self.assertEqual(field.data, "")
		with self.assertRaises(FieldError):
			field.parse("kiosk_1")

	def test_optional_time_field(self) -> None:
		field = OptionalTimeField("upgrade_time", "05:00", "help")
		self.assertEqual((field.data, field.hour, field.minute), ("05:00", 5, 0))
		field.parse("23:59")
		self.assertEqual((field.hour, field.minute), (23, 59))
		field.parse("")
		self.assertEqual(field.data, "")
		with self.assertRaises(InternalError):
			_ = field.hour

	def test_optional_time_field_stores_canonical_form(self) -> None:
		# NOTE: '5:30' used to be stored as is, after which the cron job was created using the "hour" '5:' and "minute" '0'.
		field = OptionalTimeField("upgrade_time", "", "help")
		field.parse("5:30")
		self.assertEqual(field.data, "05:30")
		self.assertEqual((field.data[0:2], field.data[3:5]), ("05", "30"))
		field.parse("7:5")
		self.assertEqual(field.text, "07:05")

	def test_optional_time_field_rejects_invalid_values(self) -> None:
		field = OptionalTimeField("upgrade_time", "05:00", "help")
		for text in ["24:00", "12:60", "noon", "12", "12:00:00", "1200"]:
			with self.assertRaises(FieldError):
				field.parse(text)
		self.assertEqual(field.data, "05:00")

	def test_types_describe_the_fields(self) -> None:
		self.assertIn("boolean", BooleanField("a", "true", "").type)
		self.assertIn("natural", NaturalField("a", "1", "", 0, 9).type)
		self.assertIn("optional string", OptionalStringField("a", "", "").type)
		self.assertIn("mandatory", StringField("a", "x", "").type)
		self.assertIn("list of valid values", ChoiceField("a", "x", "", ["x"]).type)
		self.assertIn("password", PasswordField("a", "x", "").type)
		self.assertIn("regular expression", RegexField("a", "x", "", "x").type)
		self.assertIn("optional", OptionalRegexField("a", "", "", "x").type)
		self.assertIn("HH:MM", OptionalTimeField("a", "", "").type)

	def test_redact_replaces_value_without_validating_it(self) -> None:
		# NOTE: 'REDACTED' is not a valid SSH key so redacting through 'parse()' used to fail.
		field = OptionalRegexField("ssh_key_public", "ssh-ed25519 AAAA", "help", r"ssh-ed25519 [A-Z]+")
		field.redact()
		self.assertEqual(field.data, REDACTED)

	def test_redact_keeps_empty_value_empty(self) -> None:
		field = OptionalStringField("wifi_name", "", "help")
		field.redact()
		self.assertEqual(field.data, "")

	def test_only_string_fields_can_be_redacted(self) -> None:
		with self.assertRaises(InternalError):
			BooleanField("managed", "true", "help").redact()
		with self.assertRaises(InternalError):
			NaturalField("swap_size", "4", "help", 0, 8).redact()


class SampleFields(Fields):
	"""A small set of fields of different types, declared the way the 'Kiosk' class declares its fields."""

	def __init__(self) -> None:
		super().__init__(Version("Test"))
		self.comment = self.add(RegexField("comment", "dummy", "The comment.\n\nSecond paragraph.", r"[\w ]{1,20}"))
		self.hostname = self.add(OptionalRegexField("hostname", "", "The host name.", r"[a-z0-9-]{1,63}"))
		self.sound_level = self.add(NaturalField("sound_level", "80", "The sound level.", 0, 100))
		self.managed = self.add(BooleanField("managed", "false", "Managed or not."))


def fields_create() -> SampleFields:
	return SampleFields()


COMPLETE = "comment=Lobby kiosk\nhostname=lobby\nsound_level=50\nmanaged=true\n"


class FieldsTests(FolderTestCase):
	"""Tests the 'Fields' class: The collection of fields and its kiosk file reader and writer."""

	def load(self, text : str, allow_redefinitions : bool = False) -> tuple[SampleFields, List[TextFileError]]:
		fields = fields_create()
		errors = fields.load_list(self.write("test.kiosk", text), allow_redefinitions)
		return (fields, errors)

	def test_fields_are_typed_attributes(self) -> None:
		# NOTE: The values have their real types (MyPy checks this, too), not just 'Any' as they used to.
		fields = fields_create()
		self.assertEqual(fields.sound_level.data + 1, 81)
		self.assertIs(fields.managed.data, False)
		self.assertEqual(fields.comment.data.upper(), "DUMMY")
		self.assertEqual(fields.names, ["comment", "hostname", "sound_level", "managed"])
		self.assertEqual(fields.version.product, "KioskForge")

	def test_fields_are_found_by_name(self) -> None:
		fields = fields_create()
		self.assertIs(fields.field("sound_level"), fields.sound_level)
		self.assertEqual([fields.field(name).name for name in fields.names], fields.names)

	def test_unknown_field_is_an_internal_error(self) -> None:
		fields = fields_create()
		with self.assertRaises(InternalError):
			fields.field("no_such_field")
		with self.assertRaises(InternalError):
			fields.assign("no_such_field", "x")
		# NOTE: A misspelled attribute is an ordinary 'AttributeError' (and an error reported by MyPy).
		self.assertFalse(hasattr(fields, "no_such_field"))

	def test_fields_can_be_copied(self) -> None:
		fields = fields_create()
		clone = copy.deepcopy(fields)
		clone.assign("sound_level", "10")
		self.assertEqual(fields.sound_level.data, 80)
		self.assertEqual(clone.sound_level.data, 10)

	def test_adding_a_field_twice_is_an_error(self) -> None:
		fields = fields_create()
		with self.assertRaises(InternalError):
			fields.add(BooleanField("managed", "true", "Duplicate."))

	def test_assign_tracks_edits(self) -> None:
		fields = fields_create()
		self.assertFalse(fields.edited)
		fields.assign("hostname", "lobby  ")
		self.assertEqual(fields.hostname.data, "lobby")
		self.assertTrue(fields.edited)
		fields.unedit()
		self.assertFalse(fields.edited)

	def test_load_complete_file(self) -> None:
		(fields, errors) = self.load(COMPLETE)
		self.assertEqual(errors, [])
		self.assertEqual(fields.comment.data, "Lobby kiosk")
		self.assertEqual(fields.hostname.data, "lobby")
		self.assertEqual(fields.sound_level.data, 50)
		self.assertIs(fields.managed.data, True)
		self.assertFalse(fields.edited)

	def test_load_ignores_comments_empty_lines_and_surrounding_spaces(self) -> None:
		text = "# A comment\n; Another comment\n\n   \ncomment = Lobby kiosk  \nhostname=\nsound_level =50\nmanaged= true\n"
		(fields, errors) = self.load(text)
		self.assertEqual(errors, [])
		self.assertEqual(fields.comment.data, "Lobby kiosk")
		self.assertEqual(fields.hostname.data, "")

	def test_load_accepts_windows_line_endings_and_byte_order_mark(self) -> None:
		# NOTE: Windows Notepad may add a byte order mark, which used to make the first line "invalid".
		path = self.path("test.kiosk")
		with open(path, "wb") as stream:
			stream.write(b"\xef\xbb\xbf" + COMPLETE.replace("\n", "\r\n").encode("utf-8"))
		fields = fields_create()
		self.assertEqual(fields.load_list(path), [])
		self.assertEqual(fields.comment.data, "Lobby kiosk")

	def test_load_keeps_equal_signs_in_values(self) -> None:
		fields = Fields(Version("Test"))
		command = fields.add(StringField("command", "x", "The command."))
		self.assertEqual(fields.load_list(self.write("test.kiosk", "command=https://example.org/?a=b&c=d\n")), [])
		self.assertEqual(command.data, "https://example.org/?a=b&c=d")

	def test_load_reports_errors_with_line_numbers(self) -> None:
		text = "comment=Lobby kiosk\n[Section]\nno delimiter\nunknown=1\nhostname=lobby\nsound_level=50\nmanaged=true\n"
		(_, errors) = self.load(text)
		self.assertEqual([error.line for error in errors], [2, 3, 4])
		self.assertIn("Sections not supported", errors[0].text)
		self.assertIn("Missing delimiter", errors[1].text)
		self.assertIn("Unknown field: unknown", errors[2].text)
		self.assertTrue(all(error.file.endswith("test.kiosk") for error in errors))

	def test_load_reports_redefinitions(self) -> None:
		(fields, errors) = self.load(COMPLETE + "sound_level=60\n")
		self.assertEqual(len(errors), 1)
		self.assertEqual(errors[0].line, 5)
		self.assertIn("redefinition", errors[0].text)
		self.assertEqual(fields.sound_level.data, 50)

	def test_load_allows_redefinitions_on_request(self) -> None:
		(fields, errors) = self.load(COMPLETE + "sound_level=60\n", allow_redefinitions=True)
		self.assertEqual(errors, [])
		self.assertEqual(fields.sound_level.data, 60)

	def test_load_reports_unassigned_fields(self) -> None:
		(fields, errors) = self.load("comment=Lobby kiosk\nsound_level=50\n")
		self.assertEqual(len(errors), 2)
		self.assertTrue(all(isinstance(error, UnassignedFieldError) for error in errors))
		self.assertEqual([str(error).rsplit(" ", 1)[1] for error in errors], ["hostname", "managed"])
		# The unassigned fields keep their default values.
		self.assertIs(fields.managed.data, False)

	def test_load_reports_invalid_value_once(self) -> None:
		# NOTE: An invalid value used to be reported twice: As invalid and, misleadingly, as 'never assigned'.
		(_, errors) = self.load(COMPLETE.replace("sound_level=50", "sound_level=500"))
		self.assertEqual(len(errors), 1)
		self.assertEqual(errors[0].line, 3)
		self.assertIn("outside bounds", errors[0].text)
		self.assertNotIsInstance(errors[0], UnassignedFieldError)

	def test_load_of_binary_file_is_reported_not_raised(self) -> None:
		path = self.path("test.kiosk")
		with open(path, "wb") as stream:
			stream.write(b"comment=\xff\xfe\xfa\n")
		errors = fields_create().load_list(path)
		self.assertEqual(len(errors), 1)
		self.assertIn("UTF-8", errors[0].text)

	def test_load_safe_logs_errors_and_raises(self) -> None:
		logger = RecordingLogger()
		path = self.write("test.kiosk", "comment=Lobby kiosk\n")
		with contextlib.redirect_stdout(io.StringIO()):
			with self.assertRaises(KioskError) as context:
				fields_create().load_safe(logger, path)
		self.assertIn("3 error(s)", context.exception.text)
		self.assertEqual(len(logger.errors), 3)

	def test_load_safe_reports_missing_file_as_kiosk_error(self) -> None:
		with self.assertRaises(KioskError) as context:
			fields_create().load_safe(RecordingLogger(), self.path("missing.kiosk"))
		self.assertIn("missing.kiosk", context.exception.text)


class FieldsAddTests(unittest.TestCase):
	"""Tests 'Fields.add()'."""

	def test_add_returns_the_field(self) -> None:
		fields = Fields(Version("Test"))
		field = StringField("command", "x", "The command.")
		self.assertIs(fields.add(field), field)
		self.assertIs(fields.field("command"), field)

	def test_field_cannot_hide_a_method(self) -> None:
		for name in ["save", "assign", "names", "version"]:
			with self.assertRaises(InternalError):
				Fields(Version("Test")).add(StringField(name, "x", "Reserved name."))


class FieldsOutputTests(FolderTestCase):
	"""Tests the writing of kiosk files and the redaction of sensitive fields."""

	def test_render_documents_every_field(self) -> None:
		text = fields_create().render()
		self.assertTrue(text.startswith("# KioskForge v"))
		self.assertIn("# Option 'comment' (mandatory regular expression: a valid pattern)\n#\n# The comment.\n# \n# Second paragraph.\n", text)
		self.assertIn("\ncomment=dummy\n", text)
		self.assertIn("\nhostname=\n", text)
		self.assertIn("\nmanaged=false\n", text)
		self.assertTrue(text.endswith("managed=false\n\n"))

	def test_save_and_load_round_trip(self) -> None:
		fields = fields_create()
		fields.assign("comment", "Lobby kiosk")
		fields.assign("sound_level", "42")
		fields.assign("managed", "true")
		fields.save(self.path("saved.kiosk"))

		loaded = fields_create()
		self.assertEqual(loaded.load_list(self.path("saved.kiosk")), [])
		self.assertEqual(loaded.comment.data, "Lobby kiosk")
		self.assertEqual(loaded.sound_level.data, 42)
		self.assertIs(loaded.managed.data, True)

	def test_redact(self) -> None:
		fields = fields_create()
		fields.assign("hostname", "lobby")
		fields.redact(["comment", "hostname"])
		self.assertEqual(fields.comment.data, REDACTED)
		self.assertEqual(fields.hostname.data, REDACTED)
		self.assertEqual(fields.sound_level.data, 80)

	def test_redact_unknown_field_is_an_internal_error(self) -> None:
		# NOTE: 'KioskReport.py' used to redact the non-existing field 'user_password' and crash with a 'KeyError'.
		with self.assertRaises(InternalError):
			fields_create().redact(["user_password"])


if __name__ == "__main__":
	unittest.main()
