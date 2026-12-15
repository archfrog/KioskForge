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

from kiosklib.core.errors import Error, FieldError, InputError, InternalError, KioskError, TextFileError, UnassignedFieldError


class ErrorTests(unittest.TestCase):
	"""Tests the exception classes."""

	def test_text_is_available_as_property_and_string(self) -> None:
		error = KioskError("Something failed")
		self.assertEqual(error.text, "Something failed")
		# NOTE: Code that catches 'Exception' reports 'str(error)', which used to be an empty string.
		self.assertEqual(str(error), "Something failed")

	def test_all_errors_derive_from_error(self) -> None:
		for kind in [KioskError, InternalError, InputError]:
			self.assertIsInstance(kind("x"), Error)
		self.assertIsInstance(FieldError("name", "x"), InputError)
		self.assertIsInstance(TextFileError("file", 1, "x"), InputError)

	def test_field_error_knows_its_field(self) -> None:
		error = FieldError("hostname", "Invalid value")
		self.assertEqual(error.field, "hostname")
		self.assertEqual(error.text, "Invalid value")

	def test_text_file_error_with_line_number(self) -> None:
		error = TextFileError("my.kiosk", 12, "Unknown field: foo")
		self.assertEqual(error.file, "my.kiosk")
		self.assertEqual(error.line, 12)
		self.assertEqual(str(error), "(my.kiosk:12) Error: Unknown field: foo")

	def test_text_file_error_without_line_number(self) -> None:
		self.assertEqual(str(TextFileError("my.kiosk", 0, "Broken")), "(my.kiosk) Error: Broken")

	def test_unassigned_field_error(self) -> None:
		error = UnassignedFieldError("my.kiosk", "managed")
		self.assertIsInstance(error, TextFileError)
		self.assertEqual(error.field, "managed")
		self.assertEqual(error.line, 0)
		self.assertEqual(str(error), "(my.kiosk) Error: Field never assigned: managed")


if __name__ == "__main__":
	unittest.main()
