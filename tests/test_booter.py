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
import importlib.util
import io
import os
import sys
import unittest
import zipfile
from typing import Any
from unittest import mock

from kiosklib.core.paths import KIOSK
from tests.support import FolderTestCase, ROOT, group_name, user_name


def booter_load() -> Any:
	"""Loads 'kiosk-booter.py', which cannot be imported the normal way because of the dash in its name."""
	spec = importlib.util.spec_from_file_location("kiosk_booter", os.path.join(ROOT, "kiosk-booter.py"))
	if spec is None or spec.loader is None:
		raise ImportError("Unable to load kiosk-booter.py")
	module = importlib.util.module_from_spec(spec)
	spec.loader.exec_module(module)
	return module


@unittest.skipUnless(sys.platform == "linux", "kiosk-booter.py only runs on the Linux kiosk")
class BooterTestCase(FolderTestCase):
	"""Base class of the tests of 'kiosk-booter.py': A temporary folder plays the role of '/home/kiosk'."""

	def setUp(self) -> None:
		super().setUp()
		self.module = booter_load()
		self.home = self.path("home")
		os.makedirs(self.home)
		self.booter = self.module.KioskBooter(self.home, f"{user_name()}:{group_name()}", self.path("media"))
		self.output = self.enterContext(contextlib.redirect_stdout(io.StringIO()))
		# NOTE: Never mount the USB keys of the computer that runs the tests.
		self.enterContext(mock.patch.object(self.booter, "mount_sources", return_value=[]))

	def archive(self, name : str, files : dict[str, str]) -> str:
		path = os.path.join(self.home, name)
		with zipfile.ZipFile(path, "w") as archive:
			for (file, text) in files.items():
				archive.writestr(file, text)
		return path

	def home_read(self, *names : str) -> str:
		with open(os.path.join(self.home, *names), "rt", encoding="utf-8") as stream:
			return stream.read()


@unittest.skipUnless(sys.platform == "linux", "kiosk-booter.py only runs on the Linux kiosk")
class BooterInstallTests(BooterTestCase):
	"""Tests the search for, and the installation of, upgrades."""

	def test_glob_unique(self) -> None:
		self.write("a/KioskForge.zip", "")
		self.write("b/other.txt", "")
		self.assertEqual(self.module.glob_unique([self.path("a"), self.path("b")], "KioskForge*.zip"), self.path("a", "KioskForge.zip"))
		self.assertEqual(self.module.glob_unique([self.path("b")], "KioskForge*.zip"), "")
		self.assertEqual(self.module.glob_unique([], "KioskForge*.zip"), "")

	def test_glob_unique_rejects_multiple_matches(self) -> None:
		self.write("a/KioskForge.zip", "")
		self.write("b/KioskForge-1.13.zip", "")
		with self.assertRaises(self.module.BooterError):
			self.module.glob_unique([self.path("a"), self.path("b")], "KioskForge*.zip")

	def test_glob_unique_counts_the_same_folder_once(self) -> None:
		# The same partition may be mounted in two places (/boot/firmware and /media/sda1 when booting from an USB disk).
		self.write("a/KioskForge.zip", "")
		os.symlink(self.path("a"), self.path("alias"))
		self.assertEqual(self.module.glob_unique([self.path("a"), self.path("alias")], "KioskForge*.zip"), self.path("a", "KioskForge.zip"))

	def test_glob_unique_ignores_folders_that_have_vanished(self) -> None:
		self.write("a/KioskForge.zip", "")
		self.assertEqual(self.module.glob_unique([self.path("gone"), self.path("a")], "KioskForge*.zip"), self.path("a", "KioskForge.zip"))

	def test_unzip_installs_archive_and_removes_it(self) -> None:
		archive = self.archive("Application.zip", {"index.html" : "<html/>", "media/video.txt" : "video"})
		target = os.path.join(self.home, "Application")
		self.booter.unzip_safely_and_delete(archive, target)
		self.assertEqual(self.home_read("Application", "index.html"), "<html/>")
		self.assertEqual(self.home_read("Application", "media", "video.txt"), "video")
		self.assertFalse(os.path.exists(archive))
		self.assertTrue(os.access(os.path.join(target, "index.html"), os.X_OK))
		self.assertEqual(sorted(os.listdir(self.home)), ["Application"])

	def test_unzip_keeps_previous_version(self) -> None:
		target = os.path.join(self.home, "Application")
		self.booter.unzip_safely_and_delete(self.archive("Application.zip", {"version.txt" : "1"}), target)
		self.booter.unzip_safely_and_delete(self.archive("Application.zip", {"version.txt" : "2"}), target)
		self.booter.unzip_safely_and_delete(self.archive("Application.zip", {"version.txt" : "3"}), target)
		self.assertEqual(self.home_read("Application", "version.txt"), "3")
		self.assertEqual(self.home_read("Application.old", "version.txt"), "2")
		self.assertEqual(sorted(os.listdir(self.home)), ["Application", "Application.old"])

	def test_unzip_flattens_archive_made_by_windows_explorer(self) -> None:
		# Windows Explorer puts everything in a folder named after the archive.
		archive = self.archive("Application.zip", {"Application/index.html" : "<html/>"})
		self.booter.unzip_safely_and_delete(archive, os.path.join(self.home, "Application"))
		self.assertEqual(self.home_read("Application", "index.html"), "<html/>")

	def test_unzip_recovers_from_interrupted_earlier_attempt(self) -> None:
		# NOTE: Leftovers from a boot that lost its power used to make every later attempt fail.
		os.makedirs(os.path.join(self.home, "Application.new", "half"))
		os.makedirs(os.path.join(self.home, "Application.tmp"))
		archive = self.archive("Application.zip", {"index.html" : "<html/>"})
		self.booter.unzip_safely_and_delete(archive, os.path.join(self.home, "Application"))
		self.assertEqual(sorted(os.listdir(self.home)), ["Application"])

	def test_unzip_of_invalid_archive_keeps_current_version(self) -> None:
		target = os.path.join(self.home, "Application")
		self.booter.unzip_safely_and_delete(self.archive("Application.zip", {"version.txt" : "1"}), target)
		broken = os.path.join(self.home, "Application.zip")
		with open(broken, "wt", encoding="utf-8") as stream:
			stream.write("not a zip archive")
		with self.assertRaises(zipfile.BadZipFile):
			self.booter.unzip_safely_and_delete(broken, target)
		self.assertEqual(self.home_read("Application", "version.txt"), "1")
		self.assertFalse(os.path.exists(target + ".new"))

	def test_install_upgrades_kioskforge_and_keeps_kiosk_file(self) -> None:
		os.makedirs(os.path.join(self.home, "KioskForge"))
		with open(os.path.join(self.home, "KioskForge", "KioskForge.kiosk"), "wt", encoding="utf-8") as stream:
			stream.write("comment=Existing kiosk\n")
		self.archive("KioskForge-1.14.zip", {"KioskStart.py" : "# new version"})

		self.booter.install([])

		self.assertEqual(self.home_read("KioskForge", "KioskStart.py"), "# new version")
		self.assertEqual(self.home_read("KioskForge", "KioskForge.kiosk"), "comment=Existing kiosk\n")

	def test_install_moves_new_kiosk_file_into_place(self) -> None:
		os.makedirs(os.path.join(self.home, "KioskForge"))
		with open(os.path.join(self.home, "KioskForge.kiosk"), "wt", encoding="utf-8") as stream:
			stream.write("comment=New settings\n")
		self.booter.install([])
		self.assertEqual(self.home_read("KioskForge", "KioskForge.kiosk"), "comment=New settings\n")
		self.assertFalse(os.path.exists(os.path.join(self.home, "KioskForge.kiosk")))

	def test_install_searches_mounted_drives(self) -> None:
		usb = self.path("media", "sda1")
		os.makedirs(usb)
		with zipfile.ZipFile(os.path.join(usb, "Application.zip"), "w") as archive:
			archive.writestr("from-usb.txt", "usb")
		self.booter.install([usb])
		self.assertEqual(self.home_read("Application", "from-usb.txt"), "usb")


@unittest.skipUnless(sys.platform == "linux", "kiosk-booter.py only runs on the Linux kiosk")
class BooterMainTests(BooterTestCase):
	"""Tests the main function: Whatever happens, the kiosk must be allowed to start."""

	def test_defaults_agree_with_the_kiosk_layout(self) -> None:
		# The script is standalone so it has its own copy of the layout, which must match that of the library.
		booter = self.module.KioskBooter()
		self.assertEqual(booter.home, KIOSK.home)
		self.assertEqual(booter.owner, KIOSK.owner)

	def test_flag_is_the_one_that_the_login_script_waits_for(self) -> None:
		self.booter.signal_finish()
		flag = KIOSK.signal("kiosk-booter-finish.flag").replace(KIOSK.home, self.home)
		self.assertTrue(os.path.isfile(flag))

	def test_signal_finish_creates_flag_and_missing_folder(self) -> None:
		self.booter.signal_finish()
		self.assertEqual(os.listdir(os.path.join(self.home, ".signals")), ["kiosk-booter-finish.flag"])
		self.booter.signal_finish()
		self.assertEqual(os.listdir(os.path.join(self.home, ".signals")), ["kiosk-booter-finish.flag"])

	def test_main_without_upgrades(self) -> None:
		self.assertEqual(self.booter.main(["kiosk-booter.py"]), 0)
		self.assertTrue(os.path.isfile(os.path.join(self.home, ".signals", "kiosk-booter-finish.flag")))
		self.assertFalse(os.path.exists(os.path.join(self.home, "kiosk-booter.err")))

	def test_main_reports_errors_and_still_lets_the_kiosk_start(self) -> None:
		self.archive("KioskForge.zip", {"a.py" : ""})
		self.archive("KioskForge-old.zip", {"a.py" : ""})
		self.assertEqual(self.booter.main(["kiosk-booter.py"]), 1)
		self.assertIn("Multiple files matching", self.home_read("kiosk-booter.err"))
		# NOTE: '~kiosk/.bash_login' waits for this flag: Without it the kiosk never starts.
		self.assertTrue(os.path.isfile(os.path.join(self.home, ".signals", "kiosk-booter-finish.flag")))

	def test_main_removes_stale_error_file(self) -> None:
		with open(os.path.join(self.home, "kiosk-booter.err"), "wt", encoding="utf-8") as stream:
			stream.write("Error: old\n")
		self.assertEqual(self.booter.main(["kiosk-booter.py"]), 0)
		self.assertFalse(os.path.exists(os.path.join(self.home, "kiosk-booter.err")))

	def test_main_survives_drive_that_cannot_be_unmounted(self) -> None:
		# NOTE: A failing 'umount' used to raise in the 'finally:' block so the flag was never created.
		stuck = self.path("media", "sda1")
		os.makedirs(stuck)
		real_run = self.module.subprocess.run

		def run(command : list[str], **options : Any) -> Any:
			# Let 'umount' fail (status 32 means 'mount failure') and run everything else for real.
			if command[0] == "/usr/bin/umount":
				return self.module.subprocess.CompletedProcess(command, 32)
			return real_run(command, **options)

		with mock.patch.object(self.booter, "mount_sources", return_value=[stuck]):
			with mock.patch.object(self.module.subprocess, "run", side_effect=run) as runner:
				status = self.booter.main(["kiosk-booter.py"])
		self.assertEqual(status, 0)
		self.assertTrue(any(call.args[0][0] == "/usr/bin/umount" for call in runner.call_args_list))
		self.assertIn("Unable to unmount", self.output.getvalue())
		self.assertTrue(os.path.isfile(os.path.join(self.home, ".signals", "kiosk-booter-finish.flag")))

	def test_main_chains_to_the_specified_script(self) -> None:
		with mock.patch.object(self.module.os, "execv") as execv:
			self.booter.main(["kiosk-booter.py", "/home/kiosk/KioskForge/KioskConfig.py", "--flag"])
		execv.assert_called_once_with("/home/kiosk/KioskForge/KioskConfig.py", ["/home/kiosk/KioskForge/KioskConfig.py", "--flag"])

	def test_main_reports_script_that_cannot_be_started(self) -> None:
		status = self.booter.main(["kiosk-booter.py", self.path("missing-script.py")])
		self.assertEqual(status, 1)
		self.assertIn("missing-script.py", self.home_read("kiosk-booter.err"))


if __name__ == "__main__":
	unittest.main()
