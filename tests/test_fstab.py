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
import unittest

from kiosklib.core.errors import KioskError
from kiosklib.forge.fstab import Comment, Empty, Filesystems, Mount
from tests.support import FolderTestCase, POSIX, mode_of

SAMPLE = (
	"# /etc/fstab: static file system information.\n"
	"LABEL=writable\t/\text4\tdiscard,errors=remount-ro\t0 1\n"
	"\n"
	"  # An indented comment.\n"
	"LABEL=system-boot       /boot/firmware  vfat    defaults        0       1\n"
)


class MountTests(unittest.TestCase):
	"""Tests the 'Mount' class."""

	def test_parses_six_fields(self) -> None:
		mount = Mount("LABEL=writable / ext4 discard,errors=remount-ro 0 1")
		self.assertEqual(mount.file_system, "LABEL=writable")
		self.assertEqual(mount.mount_point, "/")
		self.assertEqual(mount.type, "ext4")
		self.assertEqual(mount.options, ["discard", "errors=remount-ro"])
		self.assertEqual(mount.dump, 0)
		self.assertEqual(mount.pass_, 1)

	def test_parses_four_fields(self) -> None:
		mount = Mount("tmpfs /tmp tmpfs defaults")
		self.assertEqual(mount.dump, -1)
		self.assertEqual(mount.pass_, -1)
		self.assertEqual(self.render(mount), "tmpfs\t/tmp\ttmpfs\tdefaults\n")

	def test_rejects_too_few_and_too_many_fields(self) -> None:
		for line in ["tmpfs /tmp tmpfs", "a b c d 0 0 extra"]:
			with self.assertRaises(KioskError):
				Mount(line)

	def test_rejects_non_numeric_dump_and_pass(self) -> None:
		for line in ["a b c d x 0", "a b c d 0 y"]:
			with self.assertRaises(KioskError):
				Mount(line)

	def test_option_add_is_idempotent(self) -> None:
		mount = Mount("LABEL=writable / ext4 discard 0 1")
		self.assertTrue(mount.option_add("noatime"))
		self.assertFalse(mount.option_add("noatime"))
		self.assertEqual(mount.options, ["discard", "noatime"])

	def test_pass_without_dump_writes_dump_as_zero(self) -> None:
		mount = Mount("tmpfs /tmp tmpfs defaults")
		mount.pass_ = 2
		self.assertEqual(self.render(mount), "tmpfs\t/tmp\ttmpfs\tdefaults\t0\t2\n")

	def test_setters(self) -> None:
		mount = Mount("a b c d 0 0")
		mount.file_system = "/swapfile"
		mount.mount_point = "none"
		mount.type = "swap"
		mount.options = ["sw"]
		mount.dump = 1
		self.assertEqual(self.render(mount), "/swapfile\tnone\tswap\tsw\t1\t0\n")

	@staticmethod
	def render(mount : Mount) -> str:
		fstab = Filesystems()
		fstab.lines = [mount]
		return fstab.text


class FilesystemsTests(FolderTestCase):
	"""Tests the 'Filesystems' class."""

	def test_classifies_lines(self) -> None:
		fstab = Filesystems()
		fstab.parse(SAMPLE)
		kinds = [type(line) for line in fstab.lines]
		self.assertEqual(kinds, [Comment, Mount, Empty, Comment, Mount])
		self.assertEqual([mount.mount_point for mount in fstab.mounts], ["/", "/boot/firmware"])

	def test_trailing_new_line_is_not_a_line(self) -> None:
		fstab = Filesystems()
		fstab.parse("a b c d\n")
		self.assertEqual(len(fstab.lines), 1)

	def test_file_does_not_grow_when_saved_repeatedly(self) -> None:
		# NOTE: Every load/save cycle used to append an empty line to the file.
		path = self.write("fstab", SAMPLE)
		for _ in range(3):
			fstab = Filesystems()
			fstab.load(path)
			fstab.save(path)
		self.assertEqual(self.read("fstab").count("\n"), SAMPLE.count("\n"))

	def test_comments_and_empty_lines_survive_verbatim(self) -> None:
		path = self.write("fstab", SAMPLE)
		fstab = Filesystems()
		fstab.load(path)
		fstab.save(path)
		lines = self.read("fstab").split("\n")
		self.assertEqual(lines[0], "# /etc/fstab: static file system information.")
		self.assertEqual(lines[2], "")
		self.assertEqual(lines[3], "  # An indented comment.")

	def test_whitespace_only_line_is_an_empty_line(self) -> None:
		fstab = Filesystems()
		fstab.parse("a b c d\n   \t\nw x y z\n")
		self.assertIsInstance(fstab.lines[1], Empty)

	def test_loading_twice_does_not_duplicate_lines(self) -> None:
		path = self.write("fstab", SAMPLE)
		fstab = Filesystems()
		fstab.load(path)
		fstab.load(path)
		self.assertEqual(len(fstab.lines), 5)

	def test_file_without_final_new_line(self) -> None:
		fstab = Filesystems()
		fstab.parse("# comment\n/swapfile none swap sw 0 0")
		self.assertEqual(len(fstab.mounts), 1)
		self.assertTrue(fstab.text.endswith("0\t0\n"))

	def test_noatime_is_added_to_ext4_only(self) -> None:
		path = self.write("fstab", SAMPLE)
		fstab = Filesystems()
		fstab.load(path)
		for mount in fstab.mounts:
			if mount.type == "ext4":
				mount.option_add("noatime")
		fstab.save(path)
		text = self.read("fstab")
		self.assertIn("LABEL=writable\t/\text4\tdiscard,errors=remount-ro,noatime\t0\t1\n", text)
		self.assertIn("LABEL=system-boot\t/boot/firmware\tvfat\tdefaults\t0\t1\n", text)

	def test_invalid_line_is_reported(self) -> None:
		with self.assertRaises(KioskError):
			Filesystems().parse("this is\n")

	def test_empty_text(self) -> None:
		fstab = Filesystems()
		fstab.parse("")
		self.assertEqual(fstab.lines, [])
		self.assertEqual(fstab.text, "")

	@unittest.skipUnless(POSIX, "Requires POSIX access bits")
	def test_save_preserves_access_bits(self) -> None:
		path = self.write("fstab", SAMPLE)
		os.chmod(path, 0o664)
		fstab = Filesystems()
		fstab.load(path)
		fstab.save(path)
		self.assertEqual(mode_of(path), 0o664)


if __name__ == "__main__":
	unittest.main()
