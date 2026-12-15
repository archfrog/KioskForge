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
import stat
import unittest
import zipfile
from unittest import mock

from kiosklib.core.errors import KioskError
from kiosklib.core.files import file_wipe_multiple, file_wipe_once, folder_mode, folder_zip, folders_create, owner_assign
from kiosklib.core.files import text_append_atomic, text_write_atomic
from kiosklib.core.files import tree_assign_owner
from tests.support import FolderTestCase, POSIX, group_name, mode_of, user_id, user_name


class TextWriteAtomicTests(FolderTestCase):
	"""Tests 'text_write_atomic()' and 'text_append_atomic()'."""

	def test_creates_new_file(self) -> None:
		text_write_atomic(self.path("new.txt"), "hello\n", newline="\n")
		self.assertEqual(self.read("new.txt"), "hello\n")

	def test_replaces_existing_file(self) -> None:
		self.write("file.txt", "old contents that are longer\n")
		text_write_atomic(self.path("file.txt"), "new\n", newline="\n")
		self.assertEqual(self.read("file.txt"), "new\n")

	def test_leaves_no_temporary_files_behind(self) -> None:
		text_write_atomic(self.path("file.txt"), "text")
		self.assertEqual(os.listdir(self.folder), ["file.txt"])

	def test_newline_argument_controls_line_endings(self) -> None:
		text_write_atomic(self.path("unix.txt"), "a\nb\n", newline="\n")
		text_write_atomic(self.path("dos.txt"), "a\nb\n", newline="\r\n")
		self.assertEqual(self.read("unix.txt"), "a\nb\n")
		self.assertEqual(self.read("dos.txt"), "a\r\nb\r\n")

	def test_writes_utf8(self) -> None:
		text_write_atomic(self.path("file.txt"), "Blåbærgrød €\n")
		with open(self.path("file.txt"), "rb") as stream:
			self.assertEqual(stream.read().decode("utf-8").rstrip("\r\n"), "Blåbærgrød €")

	def test_failure_keeps_original_and_removes_temporary_file(self) -> None:
		self.write("file.txt", "precious\n")
		with mock.patch("kiosklib.core.files.os.replace", side_effect=OSError("disk on fire")):
			with self.assertRaises(OSError):
				text_write_atomic(self.path("file.txt"), "new\n")
		self.assertEqual(self.read("file.txt"), "precious\n")
		self.assertEqual(os.listdir(self.folder), ["file.txt"])

	def test_refuses_to_replace_a_folder(self) -> None:
		os.mkdir(self.path("folder"))
		with self.assertRaises(KioskError):
			text_write_atomic(self.path("folder"), "text")
		self.assertTrue(os.path.isdir(self.path("folder")))

	def test_missing_folder_is_an_error(self) -> None:
		with self.assertRaises(OSError):
			text_write_atomic(self.path("missing", "file.txt"), "text")

	@unittest.skipUnless(POSIX, "Requires POSIX access bits")
	def test_preserves_mode_of_existing_file(self) -> None:
		path = self.write("file.txt", "old\n")
		os.chmod(path, 0o640)
		text_write_atomic(path, "new\n")
		self.assertEqual(mode_of(path), 0o640)

	@unittest.skipUnless(POSIX, "Requires POSIX access bits")
	def test_explicit_mode_overrides_existing_mode(self) -> None:
		path = self.write("file.txt", "old\n")
		os.chmod(path, 0o644)
		text_write_atomic(path, "new\n", mode=0o600)
		self.assertEqual(mode_of(path), 0o600)

	@unittest.skipUnless(POSIX, "Requires POSIX access bits")
	def test_new_file_honors_umask(self) -> None:
		previous = os.umask(0o027)
		try:
			text_write_atomic(self.path("file.txt"), "text")
		finally:
			os.umask(previous)
		self.assertEqual(mode_of(self.path("file.txt")), 0o640)

	@unittest.skipUnless(POSIX, "Requires POSIX owners")
	def test_assigns_owner(self) -> None:
		text_write_atomic(self.path("file.txt"), "text", mode=0o600, user=user_name(), group=group_name())
		self.assertEqual(os.stat(self.path("file.txt")).st_uid, user_id())

	@unittest.skipUnless(POSIX, "Requires POSIX owners")
	def test_unknown_owner_is_a_kiosk_error_and_creates_nothing(self) -> None:
		with self.assertRaises(KioskError):
			text_write_atomic(self.path("file.txt"), "text", user="no-such-user-in-any-system")
		self.assertEqual(os.listdir(self.folder), [])

	@unittest.skipUnless(POSIX, "Requires symbolic links")
	def test_replaces_target_of_symbolic_link(self) -> None:
		target = self.write("target.txt", "old\n")
		os.symlink(target, self.path("link.txt"))
		text_write_atomic(self.path("link.txt"), "new\n", newline="\n")
		self.assertTrue(os.path.islink(self.path("link.txt")))
		self.assertEqual(self.read("target.txt"), "new\n")

	def test_append_creates_missing_file(self) -> None:
		text_append_atomic(self.path("file.txt"), "first\n")
		self.assertEqual(self.read("file.txt").replace("\r\n", "\n"), "first\n")

	def test_append_adds_to_existing_text(self) -> None:
		self.write("file.txt", "first\n")
		text_append_atomic(self.path("file.txt"), "second\n")
		self.assertEqual(self.read("file.txt").replace("\r\n", "\n"), "first\nsecond\n")

	def test_append_never_joins_two_lines(self) -> None:
		# NOTE: The existing text does not end in a new line, which used to glue two /etc/fstab entries together.
		self.write("fstab", "/swapfile none swap sw 0 0")
		text_append_atomic(self.path("fstab"), "tmpfs /tmp tmpfs defaults 0 0\n")
		self.assertEqual(
			self.read("fstab").replace("\r\n", "\n"),
			"/swapfile none swap sw 0 0\ntmpfs /tmp tmpfs defaults 0 0\n"
		)


class FolderTests(FolderTestCase):
	"""Tests the functions that create, own, and archive folders."""

	def test_folder_mode_adds_search_bit_where_readable(self) -> None:
		self.assertEqual(folder_mode(0o600), 0o700)
		self.assertEqual(folder_mode(0o644), 0o755)
		self.assertEqual(folder_mode(0o640), 0o750)
		self.assertEqual(folder_mode(0o444), 0o755)
		self.assertEqual(folder_mode(0o400), 0o700)
		self.assertEqual(folder_mode(0o700), 0o700)

	def test_folders_create_returns_created_folders_topmost_first(self) -> None:
		created = folders_create(self.path("a", "b", "c"), 0o755)
		self.assertEqual(created, [self.path("a"), self.path("a", "b"), self.path("a", "b", "c")])
		self.assertTrue(os.path.isdir(self.path("a", "b", "c")))

	def test_folders_create_on_existing_folder_does_nothing(self) -> None:
		self.assertEqual(folders_create(self.folder, 0o700), [])

	@unittest.skipUnless(POSIX, "Requires POSIX access bits")
	def test_folders_create_assigns_mode_to_every_new_folder(self) -> None:
		previous = os.umask(0o077)
		try:
			folders_create(self.path("a", "b"), 0o755, user_name(), group_name())
		finally:
			os.umask(previous)
		# NOTE: 'os.makedirs()' only assigns the mode to the last folder and applies the umask to it.
		self.assertEqual(mode_of(self.path("a")), 0o755)
		self.assertEqual(mode_of(self.path("a", "b")), 0o755)

	@unittest.skipUnless(POSIX, "Requires POSIX access bits")
	def test_folders_create_does_not_touch_existing_folders(self) -> None:
		os.mkdir(self.path("a"), 0o700)
		folders_create(self.path("a", "b"), 0o755)
		self.assertEqual(mode_of(self.path("a")), 0o700)

	@unittest.skipUnless(POSIX, "Requires POSIX owners")
	def test_owner_assign_rejects_unknown_user(self) -> None:
		with self.assertRaises(KioskError) as context:
			owner_assign(self.folder, "no-such-user-in-any-system")
		self.assertIn("no-such-user-in-any-system", context.exception.text)

	@unittest.skipUnless(POSIX, "Requires POSIX owners")
	def test_tree_assign_owner_visits_everything(self) -> None:
		self.write("tree/a/file.txt", "x")
		self.write("tree/b.txt", "y")
		visited = []
		with mock.patch("kiosklib.core.files.owner_assign", side_effect=lambda path, user, group="": visited.append(path)):
			tree_assign_owner(self.path("tree"), user_name())
		self.assertEqual(
			sorted(visited),
			sorted([self.path("tree"), self.path("tree", "a"), self.path("tree", "a", "file.txt"), self.path("tree", "b.txt")])
		)

	def test_folder_zip_uses_relative_names_and_skips_hidden_items(self) -> None:
		self.write("app/main.py", "print()")
		self.write("app/data/æble.txt", "apple")
		self.write("app/.hidden", "secret")
		self.write("app/.git/config", "secret")
		os.mkdir(self.path("app", "empty"))

		count = folder_zip(self.path("app"), self.path("app.zip"))

		self.assertEqual(count, 2)
		with zipfile.ZipFile(self.path("app.zip")) as archive:
			names = sorted(archive.namelist())
			self.assertEqual(names, ["data/", "data/æble.txt", "empty/", "main.py"])
			self.assertEqual(archive.read("data/æble.txt"), b"apple")

	def test_folder_zip_of_empty_folder_reports_zero_files(self) -> None:
		os.mkdir(self.path("app"))
		self.assertEqual(folder_zip(self.path("app"), self.path("app.zip")), 0)

	def test_folder_zip_accepts_trailing_separator(self) -> None:
		self.write("app/main.py", "print()")
		folder_zip(self.path("app") + os.sep, self.path("app.zip"))
		with zipfile.ZipFile(self.path("app.zip")) as archive:
			self.assertEqual(archive.namelist(), ["main.py"])

	@unittest.skipUnless(POSIX, "Requires POSIX access bits")
	def test_write_into_read_only_folder_fails_cleanly(self) -> None:
		if user_id() == 0:
			self.skipTest("root ignores access bits")
		os.mkdir(self.path("locked"))
		os.chmod(self.path("locked"), stat.S_IRUSR | stat.S_IXUSR)
		try:
			with self.assertRaises(PermissionError):
				text_write_atomic(self.path("locked", "file.txt"), "text")
		finally:
			os.chmod(self.path("locked"), stat.S_IRWXU)


class FileWipeTests(FolderTestCase):
	"""Tests the functions that wipe files."""

	def test_file_wipe_once_overwrites_with_zeroes_and_keeps_size(self) -> None:
		path = self.path("secret.bin")
		with open(path, "wb") as stream:
			stream.write(b"top secret " * 10000)
		size = os.path.getsize(path)

		file_wipe_once(path)

		with open(path, "rb") as stream:
			data = stream.read()
		self.assertEqual(len(data), size)
		self.assertEqual(data, bytes(size))

	def test_file_wipe_of_empty_file(self) -> None:
		path = self.write("empty.bin", "")
		file_wipe_once(path)
		self.assertEqual(os.path.getsize(path), 0)

	def test_file_wipe_continues_after_partial_writes(self) -> None:
		# NOTE: The operating system may write fewer bytes than requested, which used to be reported as an error.
		path = self.path("secret.bin")
		with open(path, "wb") as stream:
			stream.write(b"x" * 10000)
		real_write = os.write
		with mock.patch("kiosklib.core.files.os.write", side_effect=lambda handle, data: real_write(handle, data[:1000])):
			file_wipe_once(path)
		with open(path, "rb") as stream:
			self.assertEqual(stream.read(), bytes(10000))

	def test_file_wipe_of_missing_file_raises(self) -> None:
		with self.assertRaises(OSError):
			file_wipe_once(self.path("missing.bin"))

	def test_file_wipe_multiple(self) -> None:
		path = self.write("secret.txt", "secret")
		with mock.patch("kiosklib.core.files.file_wipe_once") as once:
			file_wipe_multiple(path, 3)
		self.assertEqual(once.call_count, 3)


if __name__ == "__main__":
	unittest.main()
