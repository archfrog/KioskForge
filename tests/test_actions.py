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
import itertools
import os
import sys
import unittest
import zipfile
from typing import List
from unittest import mock

from kiosklib.forge.actions import AppendTextAction, AptAction, CreateTextAction, CreateTextWithUserAndModeAction, CreateTreeAction
from kiosklib.forge.actions import CreateZipAction, CustomAction, DeleteFileAction, ExternalAction, InstallPackagesAction
from kiosklib.forge.actions import InstallPackagesNoRecommendsAction, ModifyTextAction, PurgePackagesAction, RemoveFolderAction
from kiosklib.forge.actions import ReplaceTextAction, TryDeleteFileAction, UnpackZipAction, os_error_text
from kiosklib.core.errors import InternalError, KioskError
from kiosklib.core.invoke import Result, STATUS_NOT_STARTED, SystemRunner
from tests.support import FolderTestCase, POSIX, RecordingRunner, mode_of, user_id, user_name

# The runner that the actions are executed with.  NOTE: Only the external actions use it; these tests start harmless programs.
RUNNER = SystemRunner()


class FileActionTests(FolderTestCase):
	"""Tests the actions that delete, create, and append to files and folders."""

	def test_os_error_text_includes_file_name(self) -> None:
		self.assertEqual(os_error_text(PermissionError(13, "Permission denied", "/etc/fstab")), "Permission denied: /etc/fstab")
		self.assertEqual(os_error_text(OSError("plain message")), "plain message")

	def test_custom_action_success(self) -> None:
		called : List[int] = []
		result = CustomAction("title", lambda: called.append(1)).execute(RUNNER)
		self.assertEqual(result.status, 0)
		self.assertEqual(called, [1])

	def test_custom_action_reports_text_of_kiosk_error(self) -> None:
		# NOTE: The text used to be lost so the user was told that the forge process failed, but not why.
		def callback() -> None:
			raise KioskError("Unable to disable network card 'eth1'")

		result = CustomAction("title", callback).execute(RUNNER)
		self.assertEqual(result.status, 1)
		self.assertEqual(result.output, "Unable to disable network card 'eth1'")

	def test_custom_action_reports_any_exception(self) -> None:
		def callback() -> None:
			raise ZeroDivisionError("division by zero")

		result = CustomAction("title", callback).execute(RUNNER)
		self.assertEqual(result.status, 1)
		self.assertEqual(result.output, "division by zero")

	def test_delete_file(self) -> None:
		path = self.write("file.txt", "x")
		self.assertEqual(DeleteFileAction("title", path).execute(RUNNER).status, 0)
		self.assertFalse(os.path.exists(path))

	def test_delete_missing_file_fails(self) -> None:
		result = DeleteFileAction("title", self.path("missing.txt")).execute(RUNNER)
		self.assertEqual(result.status, 1)
		self.assertIn("missing.txt", result.output)

	def test_try_delete_missing_file_succeeds(self) -> None:
		self.assertEqual(TryDeleteFileAction("title", self.path("missing.txt")).execute(RUNNER).status, 0)

	def test_try_delete_existing_file(self) -> None:
		path = self.write("file.txt", "x")
		self.assertEqual(TryDeleteFileAction("title", path).execute(RUNNER).status, 0)
		self.assertFalse(os.path.exists(path))

	def test_remove_folder(self) -> None:
		self.write("tree/a/file.txt", "x")
		self.assertEqual(RemoveFolderAction("title", self.path("tree")).execute(RUNNER).status, 0)
		self.assertFalse(os.path.exists(self.path("tree")))

	def test_remove_missing_folder_fails(self) -> None:
		result = RemoveFolderAction("title", self.path("missing")).execute(RUNNER)
		self.assertEqual(result.status, 1)
		self.assertIn("missing", result.output)

	def test_remove_folder_that_is_a_file_fails_without_raising(self) -> None:
		path = self.write("file.txt", "x")
		self.assertEqual(RemoveFolderAction("title", path).execute(RUNNER).status, 1)
		self.assertTrue(os.path.isfile(path))

	def test_create_text(self) -> None:
		action = CreateTextAction("title", self.path("file.txt"), "contents\n")
		self.assertEqual(action.execute(RUNNER).status, 0)
		self.assertEqual(self.read("file.txt").replace("\r\n", "\n"), "contents\n")
		self.assertEqual(action.path, self.path("file.txt"))
		self.assertEqual(action.text, "contents\n")

	def test_create_text_in_missing_folder_fails_without_raising(self) -> None:
		# NOTE: Only 'PermissionError' used to be handled; everything else crashed the forge process with a traceback.
		result = CreateTextAction("title", self.path("missing", "file.txt"), "x").execute(RUNNER)
		self.assertEqual(result.status, 1)
		# NOTE: The wording of the error differs between Linux and Windows but the path is always part of it.
		self.assertIn("missing", result.output)

	def test_append_text(self) -> None:
		self.write("environment", "PATH=/usr/bin\n")
		AppendTextAction("title", self.path("environment"), 'DEBIAN_FRONTEND="noninteractive"\n').execute(RUNNER)
		self.assertEqual(
			self.read("environment").replace("\r\n", "\n"),
			'PATH=/usr/bin\nDEBIAN_FRONTEND="noninteractive"\n'
		)

	def test_modify_text_rejects_unknown_mode(self) -> None:
		with self.assertRaises(InternalError):
			ModifyTextAction("title", "rt", self.path("file.txt"), "x")

	@unittest.skipUnless(POSIX, "Requires POSIX access bits")
	def test_create_text_preserves_mode_of_existing_file(self) -> None:
		path = self.write("file.txt", "old")
		os.chmod(path, 0o600)
		CreateTextAction("title", path, "new").execute(RUNNER)
		self.assertEqual(mode_of(path), 0o600)

	@unittest.skipUnless(POSIX, "Requires POSIX access bits")
	def test_append_text_preserves_mode_of_existing_file(self) -> None:
		path = self.write("fstab", "a b c d\n")
		os.chmod(path, 0o664)
		AppendTextAction("title", path, "w x y z\n").execute(RUNNER)
		self.assertEqual(mode_of(path), 0o664)

	@unittest.skipUnless(POSIX, "Requires POSIX access bits and owners")
	def test_create_text_with_user_and_mode(self) -> None:
		path = self.path("home", ".config", "openbox", "autostart")
		result = CreateTextWithUserAndModeAction("title", path, user_name(), 0o700, "#!/usr/bin/dash\n").execute(RUNNER)
		self.assertEqual(result.status, 0, result.output)
		self.assertEqual(self.read("home/.config/openbox/autostart"), "#!/usr/bin/dash\n")
		self.assertEqual(mode_of(path), 0o700)
		for folder in [self.path("home"), self.path("home", ".config"), self.path("home", ".config", "openbox")]:
			self.assertEqual(mode_of(folder), 0o700)
			self.assertEqual(os.stat(folder).st_uid, user_id())

	@unittest.skipUnless(POSIX, "Requires POSIX access bits and owners")
	def test_create_text_with_user_and_mode_makes_readable_folders_searchable(self) -> None:
		# NOTE: The folder of a 0444 file used to get mode 0544, which nobody but the owner is able to enter.
		path = self.path("xorg.conf.d", "99-rotation.conf")
		result = CreateTextWithUserAndModeAction("title", path, user_name(), 0o444, "x").execute(RUNNER)
		self.assertEqual(result.status, 0, result.output)
		self.assertEqual(mode_of(path), 0o444)
		self.assertEqual(mode_of(self.path("xorg.conf.d")), 0o755)

	@unittest.skipUnless(POSIX, "Requires POSIX access bits and owners")
	def test_create_text_with_unknown_user_fails_without_raising(self) -> None:
		result = CreateTextWithUserAndModeAction("title", self.path("file.txt"), "no-such-user-in-any-system", 0o600, "x").execute(RUNNER)
		self.assertEqual(result.status, 1)
		self.assertIn("Unknown user", result.output)


class ReplaceTextActionTests(FolderTestCase):
	"""Tests the 'ReplaceTextAction' class."""

	def replace(self, source : str, target : str, name : str = "sshd_config") -> Result:
		return ReplaceTextAction("title", self.path(name), source, target).execute(RUNNER)

	def test_replaces_all_occurences(self) -> None:
		self.write("sshd_config", "#PasswordAuthentication yes\nPort 22\n#PasswordAuthentication yes\n")
		result = self.replace("#PasswordAuthentication yes", "PasswordAuthentication no")
		self.assertEqual(result.status, 0, result.output)
		self.assertEqual(self.read("sshd_config"), "PasswordAuthentication no\nPort 22\nPasswordAuthentication no\n")

	def test_missing_source_string_is_a_failure(self) -> None:
		# NOTE: This used to be silently accepted, which, for instance, left SSH password logins enabled.
		self.write("sshd_config", "Port 22\n")
		result = self.replace("#PasswordAuthentication yes", "PasswordAuthentication no")
		self.assertEqual(result.status, 1)
		self.assertIn("no occurences", result.output)
		self.assertEqual(self.read("sshd_config"), "Port 22\n")

	def test_already_replaced_is_a_success(self) -> None:
		self.write("sshd_config", "PasswordAuthentication no\n")
		result = self.replace("#PasswordAuthentication yes", "PasswordAuthentication no")
		self.assertEqual(result.status, 0)
		self.assertEqual(self.read("sshd_config"), "PasswordAuthentication no\n")

	def test_executing_twice_is_a_success(self) -> None:
		self.write("zramswap", "#ALGO=lz4\n#PERCENT=50\n")
		self.assertEqual(self.replace("#ALGO=lz4", "ALGO=zstd", "zramswap").status, 0)
		self.assertEqual(self.replace("#ALGO=lz4", "ALGO=zstd", "zramswap").status, 0)
		self.assertEqual(self.read("zramswap"), "ALGO=zstd\n#PERCENT=50\n")

	def test_uncomments_needrestart_setting(self) -> None:
		# The setting is commented out in the stock file so the comment marker must be part of the source string.
		self.write("needrestart.conf", "# Restart mode: (l)ist only, (i)nteractive or (a)utomatically.\n#$nrconf{restart} = 'i';\n")
		self.replace("#$nrconf{restart} = 'i';", "$nrconf{restart} = 'a';", "needrestart.conf")
		self.assertIn("\n$nrconf{restart} = 'a';\n", self.read("needrestart.conf"))

	def test_missing_file_is_a_failure(self) -> None:
		result = self.replace("a", "b", "missing.conf")
		self.assertEqual(result.status, 1)
		self.assertIn("missing.conf", result.output)

	def test_folder_is_a_failure(self) -> None:
		os.mkdir(self.path("folder"))
		result = self.replace("a", "b", "folder")
		self.assertEqual(result.status, 1)
		self.assertIn("is not a file", result.output)

	def test_identical_strings_are_a_failure(self) -> None:
		self.write("file", "a")
		self.assertEqual(self.replace("a", "a", "file").status, 1)

	def test_empty_source_string_is_a_failure(self) -> None:
		self.write("file", "a")
		self.assertEqual(self.replace("", "b", "file").status, 1)
		self.assertEqual(self.read("file"), "a")

	def test_properties(self) -> None:
		action = ReplaceTextAction("title", "/etc/file", "old", "new")
		self.assertEqual((action.path, action.source_text, action.target_text), ("/etc/file", "old", "new"))

	@unittest.skipUnless(POSIX, "Requires POSIX access bits")
	def test_preserves_access_bits(self) -> None:
		path = self.write("sshd_config", "#PermitEmptyPasswords no\n")
		os.chmod(path, 0o600)
		self.replace("#PermitEmptyPasswords no", "PermitEmptyPasswords no")
		self.assertEqual(mode_of(path), 0o600)


class ZipActionTests(FolderTestCase):
	"""Tests the 'CreateZipAction' and 'UnpackZipAction' classes."""

	@unittest.skipUnless(POSIX, "Requires POSIX owners")
	def test_zip_and_unpack_round_trip(self) -> None:
		self.write("app/main.py", "print('hi')\n")
		self.write("app/media/blåbær.txt", "berries\n")
		self.write("app/.secret", "hidden\n")

		result = CreateZipAction("title", user_name(), self.path("app"), self.path("app.zip")).execute(RUNNER)
		self.assertEqual(result.status, 0, result.output)

		result = UnpackZipAction("title", user_name(), self.path("app.zip"), self.path("out", "Application")).execute(RUNNER)
		self.assertEqual(result.status, 0, result.output)
		self.assertEqual(self.read("out/Application/main.py"), "print('hi')\n")
		self.assertEqual(self.read("out/Application/media/blåbær.txt"), "berries\n")
		self.assertFalse(os.path.exists(self.path("out", "Application", ".secret")))

	@unittest.skipUnless(POSIX, "Requires POSIX owners")
	def test_unpack_assigns_owner_to_everything(self) -> None:
		# NOTE: Only the target folder itself used to change owner so the unpacked files were left owned by root.
		with zipfile.ZipFile(self.path("app.zip"), "w") as archive:
			archive.writestr("a/b.txt", "x")
		with mock.patch("kiosklib.forge.actions.tree_assign_owner") as assign:
			UnpackZipAction("title", "kiosk", self.path("app.zip"), self.path("out")).execute(RUNNER)
		assign.assert_called_once_with(self.path("out"), "kiosk")

	def test_zip_of_empty_folder_fails_and_leaves_no_archive(self) -> None:
		os.mkdir(self.path("app"))
		result = CreateZipAction("title", "kiosk", self.path("app"), self.path("app.zip")).execute(RUNNER)
		self.assertEqual(result.status, 1)
		self.assertIn("is empty", result.output)
		self.assertFalse(os.path.exists(self.path("app.zip")))

	def test_zip_of_missing_folder_fails(self) -> None:
		result = CreateZipAction("title", "kiosk", self.path("missing"), self.path("app.zip")).execute(RUNNER)
		self.assertEqual(result.status, 1)
		self.assertIn("does not exist", result.output)

	def test_unpack_of_invalid_archive_fails_without_raising(self) -> None:
		self.write("broken.zip", "this is not a zip archive")
		result = UnpackZipAction("title", "kiosk", self.path("broken.zip"), self.path("out")).execute(RUNNER)
		self.assertEqual(result.status, 1)
		self.assertIn("Invalid Zip archive", result.output)

	def test_unpack_of_missing_archive_fails_without_raising(self) -> None:
		result = UnpackZipAction("title", "kiosk", self.path("missing.zip"), self.path("out")).execute(RUNNER)
		self.assertEqual(result.status, 1)


class ExternalActionTests(FolderTestCase):
	"""Tests the 'ExternalAction' class and the package actions derived from it."""

	def test_command_given_as_list(self) -> None:
		result = ExternalAction("title", [sys.executable, "-c", "print('a b')"]).execute(RUNNER)
		self.assertEqual(result.status, 0)
		self.assertEqual(result.output, "a b")

	def test_command_given_as_string_is_split(self) -> None:
		action = ExternalAction("title", "systemctl mask sleep.target suspend.target")
		self.assertEqual(action.command, ["systemctl", "mask", "sleep.target", "suspend.target"])
		self.assertEqual(action.line, "systemctl mask sleep.target suspend.target")

	def test_list_keeps_words_with_spaces_and_quotes_intact(self) -> None:
		url = "url=https://example.org/?q=it's a \"kiosk\""
		action = ExternalAction("title", ["snap", "set", "chromium", url])
		self.assertEqual(action.command[3], url)

	def test_failing_command(self) -> None:
		result = ExternalAction("title", [sys.executable, "-c", "import sys; print('bad'); sys.exit(9)"]).execute(RUNNER)
		self.assertEqual(result.status, 9)
		self.assertEqual(result.output, "bad")

	def test_missing_program_fails_without_raising(self) -> None:
		result = ExternalAction("title", [self.path("no-such-program")]).execute(RUNNER)
		self.assertEqual(result.status, STATUS_NOT_STARTED)

	def test_malformed_and_empty_commands_are_rejected(self) -> None:
		with self.assertRaises(InternalError):
			ExternalAction("title", "echo 'unbalanced")
		with self.assertRaises(InternalError):
			ExternalAction("title", "")
		with self.assertRaises(InternalError):
			ExternalAction("title", [])

	def test_package_commands(self) -> None:
		self.assertEqual(
			InstallPackagesAction("title", ["iw", "xinit"]).command,
			["apt-get", "install", "-y", "iw", "xinit"]
		)
		self.assertEqual(
			InstallPackagesNoRecommendsAction("title", ["openbox"]).command,
			["apt-get", "install", "--no-install-recommends", "-y", "openbox"]
		)
		self.assertEqual(
			PurgePackagesAction("title", ["needrestart"]).command,
			["apt-get", "autoremove", "--purge", "-y", "needrestart"]
		)

	def test_create_tree_command(self) -> None:
		self.assertEqual(
			CreateTreeAction("title", "/home/kiosk/a b", 0o700, "kiosk").command,
			["sudo", "-u", "kiosk", "-g", "kiosk", "mkdir", "-m", "700", "-p", "/home/kiosk/a b"]
		)
		self.assertEqual(CreateTreeAction("title", "/x", 0o75, "kiosk", "video").command[4:8], ["video", "mkdir", "-m", "075"])


class AptActionTests(unittest.TestCase):
	"""Tests the waiting and retrying of the 'AptAction' class (without running 'apt' and without really sleeping)."""

	def setUp(self) -> None:
		# A clock that advances one second every time it is read or slept on.
		ticks = itertools.count()
		clock = mock.Mock()
		clock.monotonic.side_effect = lambda: float(next(ticks))
		self.clock = clock
		self.enterContext(mock.patch("kiosklib.forge.actions.time", clock))
		self.unavailable = self.enterContext(mock.patch("kiosklib.forge.actions.apt_unavailable", return_value=False))
		self.output = self.enterContext(contextlib.redirect_stdout(io.StringIO()))
		# NOTE: 'lsof' exits with status one when nobody holds the lock file, which is the normal state of affairs.
		self.runner = RecordingRunner()
		self.runner.reply("lsof", Result(1))

	def apt(self) -> List[str]:
		"""Returns the 'apt' commands that were started."""
		return [command for command in self.runner.commands if not command.startswith("lsof")]

	def test_success_at_first_attempt(self) -> None:
		self.runner.reply("apt-get", Result(0, "done"))
		result = AptAction("title", "apt-get update").execute(self.runner)
		self.assertEqual((result.status, result.output), (0, "done"))
		self.assertEqual(self.apt(), ["apt-get update"])
		self.clock.sleep.assert_not_called()
		self.assertEqual(self.output.getvalue(), "")

	def test_checks_both_lock_files_before_starting(self) -> None:
		AptAction("title", "apt-get update").execute(self.runner)
		self.assertEqual(
			self.runner.commands,
			["lsof /var/lib/dpkg/lock-frontend", "lsof /var/lib/dpkg/lock", "apt-get update"]
		)

	def test_retries_until_success(self) -> None:
		self.runner.reply("apt-get", Result(100, "Network unreachable"), Result(100, "Network unreachable"), Result(0, "done"))
		result = AptAction("title", "apt-get update").execute(self.runner)
		self.assertEqual(result.status, 0)
		self.assertEqual(len(self.apt()), 3)
		self.assertEqual(self.clock.sleep.call_count, 2)

	def test_shows_the_error_once(self) -> None:
		self.runner.reply("apt-get", Result(100, "E: Temporary failure"), Result(100, "E: Temporary failure"), Result(0, ""))
		AptAction("title", "apt-get update").execute(self.runner)
		output = self.output.getvalue()
		self.assertEqual(output.count("ALERT:"), 1)
		self.assertIn("retrying indefinitely", output)
		self.assertEqual(output.count("E: Temporary failure"), 1)

	def test_gives_up_after_limited_number_of_attempts(self) -> None:
		self.runner.reply("apt-get", Result(100, "E: Could not connect"))
		action = AptAction("title", "apt-get update", attempts=3)
		result = action.execute(self.runner)
		self.assertEqual(result.status, 100)
		self.assertEqual(result.output, "E: Could not connect")
		self.assertEqual(len(self.apt()), 3)
		self.assertIn("at most 3 times", self.output.getvalue())
		self.assertEqual((action.attempts, action.patience), (3, 0))

	def test_permanent_error_is_not_retried(self) -> None:
		# NOTE: A misspelled package name used to make the forge process "retry indefinitely".
		self.runner.reply("apt-get", Result(100, "E: Unable to locate package python3-gpiozerro"))
		result = AptAction("title", "apt-get install -y python3-gpiozerro").execute(self.runner)
		self.assertEqual(result.status, 100)
		self.assertEqual(len(self.apt()), 1)
		self.clock.sleep.assert_not_called()

	def test_waits_for_network(self) -> None:
		self.unavailable.side_effect = [True, True, True, False]
		self.assertEqual(AptAction("title", "apt-get update").execute(self.runner).status, 0)
		self.assertIn("Network unreachable", self.output.getvalue())
		self.assertEqual(len(self.apt()), 1)

	def test_waits_for_lock(self) -> None:
		# The lock is held the first two times that it is examined.
		self.runner.reply("lsof /var/lib/dpkg/lock-frontend", Result(0), Result(0), Result(1))
		self.assertEqual(AptAction("title", "apt-get update").execute(self.runner).status, 0)
		self.assertIn("lock", self.output.getvalue())
		self.assertEqual(self.apt(), ["apt-get update"])

	def test_gives_up_waiting_for_network_when_patience_runs_out(self) -> None:
		self.unavailable.return_value = True
		result = AptAction("title", "apt-get update", patience=10).execute(self.runner)
		self.assertEqual(result.status, 1)
		self.assertIn("ports.ubuntu.com", result.output)
		self.assertEqual(self.runner.commands, [])

	def test_gives_up_waiting_for_lock_when_patience_runs_out(self) -> None:
		self.runner.reply("lsof", Result(0))
		result = AptAction("title", "apt-get update", patience=10).execute(self.runner)
		self.assertEqual(result.status, 1)
		self.assertIn("lock", result.output)
		self.assertEqual(self.apt(), [])


if __name__ == "__main__":
	unittest.main()
