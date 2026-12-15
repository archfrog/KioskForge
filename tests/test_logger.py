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

import contextlib
import io
import unittest

from kiosklib.core.builder import TextBuilder
from kiosklib.core.errors import InternalError
from kiosklib.core.logger import StreamWriter, TextWriter
from tests.support import FolderTestCase, RecordingLogger


class StreamWriterTests(FolderTestCase):
	"""Tests the 'StreamWriter' and 'TextWriter' classes."""

	def test_indentation(self) -> None:
		output = io.StringIO()
		stream = StreamWriter(output)
		stream.write("network:")
		stream.indent()
		stream.write("ethernets:")
		stream.indent(2)
		stream.write("dhcp4: true")
		stream.dedent(3)
		stream.write("done")
		self.assertEqual(output.getvalue(), "network:\n  ethernets:\n      dhcp4: true\ndone\n")

	def test_custom_indentation(self) -> None:
		output = io.StringIO()
		stream = StreamWriter(output, "\t")
		stream.indent()
		stream.write("x")
		self.assertEqual(output.getvalue(), "\tx\n")

	def test_empty_lines_carry_no_trailing_whitespace(self) -> None:
		output = io.StringIO()
		stream = StreamWriter(output)
		stream.indent()
		stream.write("a")
		stream.write()
		stream.write("b")
		self.assertEqual(output.getvalue(), "  a\n\n  b\n")

	def test_multiple_lines_are_indented_individually(self) -> None:
		output = io.StringIO()
		stream = StreamWriter(output)
		stream.indent()
		stream.write("one\ntwo\r\nthree")
		self.assertEqual(output.getvalue(), "  one\n  two\n  three\n")

	def test_dedent_below_zero_is_an_internal_error(self) -> None:
		stream = StreamWriter(io.StringIO())
		stream.indent()
		with self.assertRaises(InternalError):
			stream.dedent(2)

	def test_text_writer_writes_and_closes_file(self) -> None:
		with TextWriter(self.path("out.txt"), newline="\n") as stream:
			self.assertEqual(stream.path, self.path("out.txt"))
			stream.write("first")
			stream.indent()
			stream.write("second")
		self.assertEqual(self.read("out.txt"), "first\n  second\n")

	def test_text_writer_closes_file_on_exceptions(self) -> None:
		with self.assertRaises(RuntimeError):
			with TextWriter(self.path("out.txt"), newline="\n") as stream:
				stream.write("partial")
				raise RuntimeError("boom")
		self.assertEqual(self.read("out.txt"), "partial\n")

	def test_text_builder(self) -> None:
		lines = TextBuilder()
		lines += "[Unit]"
		lines += "Description=Test"
		self.assertEqual(lines.list, ["[Unit]", "Description=Test"])
		self.assertEqual(lines.text, "[Unit]\nDescription=Test\n")


class RecordingLoggerTests(unittest.TestCase):
	"""Makes sure that the logger used by the other tests separates errors from ordinary messages."""

	def test_separates_errors_from_messages(self) -> None:
		logger = RecordingLogger()
		with contextlib.redirect_stdout(io.StringIO()) as output:
			logger.write("starting")
			logger.error("failed")
		self.assertEqual(logger.infos, ["starting"])
		self.assertEqual(logger.errors, ["failed"])
		self.assertEqual(logger.text, "starting\nfailed")
		self.assertEqual(output.getvalue(), "")


if __name__ == "__main__":
	unittest.main()
