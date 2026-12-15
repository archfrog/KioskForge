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

# Import Python v3.x's type hints as these are used extensively in order to allow MyPy to perform static checks on the code.
from typing import Any, Callable, List

import abc
import os
import shlex
import shutil
import stat
import time
import zipfile

from kiosklib.core.errors import Error, InternalError, KioskError
from kiosklib.core.files import folder_mode, folder_zip, folders_create, owner_assign, text_append_atomic, text_write_atomic
from kiosklib.core.files import tree_assign_owner
from kiosklib.core.invoke import Command, command_words, Result, Runner
from kiosklib.runtime.network import internet_active


def os_error_text(error : OSError) -> str:
	"""Returns a human-readable description of an 'OSError' including the name of the file, if any, that it relates to."""
	text = error.strerror or str(error) or type(error).__name__
	if error.filename:
		text += f": {error.filename}"
	return text


class Action(abc.ABC):
	"""An action is something that must be done during the execution of a script.

	   A prefix of 'Try' indicates that the command does not fail if it cannot perform the requested operation (rare).

	   Derived classes implement '_execute()'.  Clients call 'execute()', which reports all anticipated failures (I/O errors
	   and KioskForge errors) through the returned 'Result' so that a script can log the failure and abort gracefully.

	   An action is a description of what must be done: It is handed the 'Runner' to start programs with when it is executed.
	"""

	def __init__(self, title : str) -> None:
		self.__title = title

	@property
	def title(self) -> str:
		return self.__title

	def execute(self, runner : Runner) -> Result:
		try:
			return self._execute(runner)
		except Error as that:
			return Result(1, that.text)
		except OSError as that:
			return Result(1, os_error_text(that))
		except zipfile.BadZipFile as that:
			return Result(1, f"Invalid Zip archive: {that}")

	@abc.abstractmethod
	def _execute(self, runner : Runner) -> Result:
		raise NotImplementedError("Abstract method called")


class ActionList:
	"""An ordered collection of actions, which are added using the += operator."""

	def __init__(self) -> None:
		self.__actions : List[Action] = []

	@property
	def actions(self) -> List[Action]:
		"""The actions in the order that they were added."""
		return list(self.__actions)

	def __iadd__(self, action : Action) -> Any:
		"""Overload the += operator to make it convenient to add new actions (cannot use '-> ActionList' so '-> Any' it is)."""

		# Check that the action hasn't already been added.
		if any(action is other for other in self.__actions):
			raise InternalError(f"Action was added twice: {action.title}")

		self.__actions.append(action)

		return self

	def __len__(self) -> int:
		return len(self.__actions)


class InternalAction(Action):
	"""An internal action is derived from this class and is a single Python instance that is executed by a script.

	   Internal actions do their work in Python, without starting any programs, so they implement '_perform()'.
	"""

	def _execute(self, runner : Runner) -> Result:
		del runner
		return self._perform()

	@abc.abstractmethod
	def _perform(self) -> Result:
		raise NotImplementedError("Abstract method called")


class CustomAction(InternalAction):
	"""Calls a supplied function to perform whatever task needs performed."""

	def __init__(self, title : str, callback : Callable[[], None]) -> None:
		super().__init__(title)
		self.__callback = callback

	def _perform(self) -> Result:
		try:
			self.__callback()
		except Error:
			# Let the base class report the text of the error.
			raise
		except Exception as that:		# pylint: disable=broad-exception-caught
			return Result(1, str(that) or type(that).__name__)

		return Result()


class DeleteFileAction(InternalAction):
	"""Deletes an external file and return a failure status if unsuccessful."""

	def __init__(self, title : str, path : str) -> None:
		super().__init__(title)
		self.__path = path

	@property
	def path(self) -> str:
		return self.__path

	def _perform(self) -> Result:
		try:
			os.unlink(self.path)
		except OSError as that:
			return Result(1, f"Could not delete file '{self.path}': {that.strerror}")

		return Result()


class TryDeleteFileAction(DeleteFileAction):
	"""Attempt to delete a file, but don't fail if it doesn't exist, hence the 'Try' prefix in the class name."""

	def _perform(self) -> Result:
		try:
			os.unlink(self.path)
		except FileNotFoundError:
			pass
		except OSError as that:
			return Result(1, f"Could not delete file '{self.path}': {that.strerror}")

		return Result()


class RemoveFolderAction(InternalAction):
	"""Removes the specified folder."""

	def __init__(self, title : str, path : str) -> None:
		super().__init__(title)
		self.__path = path

	@property
	def path(self) -> str:
		return self.__path

	def _perform(self) -> Result:
		try:
			shutil.rmtree(self.path)
		except OSError as that:
			return Result(1, f"Could not remove directory '{self.path}': {that.strerror}")

		return Result()


class ModifyTextAction(InternalAction):
	"""Modifies a file to contain the given 'text' string: mode "wt" replaces the contents, mode "at" appends to them.

	   The file is replaced atomically and the access bits and owner of an existing file are preserved.
	"""

	def __init__(self, title : str, mode : str, path : str, text : str) -> None:
		super().__init__(title)
		if mode not in ["wt", "at"]:
			raise InternalError(f"Invalid mode in text action: {mode}")
		self.__path = path
		self.__text = text
		self.__mode = mode

	@property
	def path(self) -> str:
		return self.__path

	@property
	def text(self) -> str:
		return self.__text

	def _perform(self) -> Result:
		if self.__mode == "at":
			text_append_atomic(self.__path, self.__text)
		else:
			text_write_atomic(self.__path, self.__text)
		return Result()


class CreateTextAction(ModifyTextAction):
	"""Creates a text file from a given string."""

	def __init__(self, title : str, path : str, text : str) -> None:
		super().__init__(title, "wt", path, text)


class CreateTextWithUserAndModeAction(CreateTextAction):
	"""Creates a text file from a given string with the specified owner and access bits.

	   Missing parent folders are created with the same owner and with access bits that match those of the file.
	"""

	def __init__(self, title : str, path : str, user : str, access : int, text : str) -> None:
		super().__init__(title, path, text)
		self.__user = user
		self.__access = access

	@property
	def user(self) -> str:
		return self.__user

	@property
	def access(self) -> int:
		return self.__access

	def _perform(self) -> Result:
		# Create the containing directories, if they don't exist.
		folders_create(os.path.dirname(self.path), folder_mode(self.__access), self.__user)

		# Create the file with its final owner and access bits already in place when it becomes visible.
		text_write_atomic(self.path, self.text, mode=self.__access, user=self.__user)

		return Result()


class AppendTextAction(ModifyTextAction):
	"""Appends a text string to a text file."""

	def __init__(self, title : str, path : str, text : str) -> None:
		super().__init__(title, "at", path, text)


class ReplaceTextAction(InternalAction):
	"""Replaces a given string with another given string in an existing text file.

	   The action succeeds without changing anything if the file has already been changed (the source string is absent and
	   the target string is present).  It fails if neither string can be found as this means the file is not as expected.
	"""

	def __init__(self, title : str, path : str, source_text : str, target_text : str) -> None:
		super().__init__(title)
		self.__path = path
		self.__source_text = source_text
		self.__target_text = target_text

	@property
	def path(self) -> str:
		return self.__path

	@property
	def source_text(self) -> str:
		return self.__source_text

	@property
	def target_text(self) -> str:
		return self.__target_text

	def _perform(self) -> Result:
		# Make properties locally accessible without requiring an accessor lookup on each use.
		path = self.path
		source_text = self.source_text
		target_text = self.target_text

		# Check that the request is sensible - that it will change something.
		if not source_text:
			raise InternalError("Attempt to replace an empty string")
		if target_text == source_text:
			raise InternalError("Attempt to replace a string with an identical string")

		# Check that the path designates a file.
		if not stat.S_ISREG(os.stat(path).st_mode):
			raise KioskError(f"Disk item '{path}' is not a file")

		# Read in the source text from the source file.
		with open(path, "rt", encoding="utf-8") as stream:
			actual_text = stream.read()

		# Perform the replacement and verify that it did indeed change something.
		output_text = actual_text.replace(source_text, target_text)
		if output_text == actual_text:
			# Nothing to replace: This is only acceptable if the replacement has been made already.
			if target_text and target_text in actual_text:
				return Result()
			raise KioskError(f"Unable to replace string, no occurences of the source string found in '{path}'")

		# Write the result to disk while preserving the access bits and the owner of the file.
		text_write_atomic(path, output_text)

		return Result()


class CreateZipAction(InternalAction):
	"""Creates a Zip archive containing all the files in the specified source folder."""

	def __init__(self, title : str, owner : str, source_folder : str, target_file : str, method : int = zipfile.ZIP_STORED):
		"""Compresses the target Zip archive from the source folder."""
		super().__init__(title)
		self._owner = owner
		self._source_folder = os.path.abspath(source_folder)
		self._target_file = target_file
		self._method = method

	def _perform(self) -> Result:
		if not os.path.isdir(self._source_folder):
			raise KioskError(f"User folder (user_folder) does not exist: {self._source_folder}")

		# Zip up all the files in the source folder except dot files.
		if folder_zip(self._source_folder, self._target_file, self._method) == 0:
			os.unlink(self._target_file)
			raise KioskError("User folder (user_folder) is empty")

		# Change owner to user:user.
		owner_assign(self._target_file, self._owner)

		# Signal success to the client.
		return Result()


class UnpackZipAction(InternalAction):
	"""Unpacks the source Zip archive to the target folder, making the target folder if it does not exist."""

	def __init__(self, title : str, owner : str, source_file : str, target_folder : str):
		super().__init__(title)
		self._owner = owner
		self._source_file = source_file
		self._target_folder = target_folder

	def _perform(self) -> Result:
		# Create the target directory.
		os.makedirs(self._target_folder, 0o700, exist_ok=True)

		# Unzip all files in the archive in the target folder.
		with zipfile.ZipFile(self._source_file, "r") as archive:
			archive.extractall(path=self._target_folder)

		# Change owner of the folder, and everything that was unpacked to it, to user:user.
		tree_assign_owner(self._target_folder, self._owner)

		# Signal success to the client.
		return Result()


class ExternalAction(Action):
	"""An action that represents an invokation of an external program or script.

	   The command is either a single string, which is split into words using shell rules, or a list of words.  Use a list
	   whenever a word originates from the user (a URL, for instance) as such a word may contain spaces and quotes.
	"""

	def __init__(self, title : str, line : Command) -> None:
		super().__init__(title)
		try:
			self.__command = command_words(line)
		except KioskError as that:
			# NOTE: The commands are part of KioskForge so a malformed command is a bug, not something the user did.
			raise InternalError(that.text) from that

	@property
	def command(self) -> List[str]:
		return list(self.__command)

	@property
	def line(self) -> str:
		return shlex.join(self.__command)

	def _execute(self, runner : Runner) -> Result:
		return runner.run(self.__command)


def apt_unavailable() -> bool:
	return not internet_active("ports.ubuntu.com")


def apt_locked(runner : Runner) -> bool:
	return runner.run("lsof /var/lib/dpkg/lock-frontend").status == 0 or runner.run("lsof /var/lib/dpkg/lock").status == 0


# Messages from 'apt' that signal an error, which does not go away by simply trying again.
APT_PERMANENT_ERRORS = [
	"Unable to locate package",
	"has no installation candidate",
	"held broken packages",
]


class AptAction(ExternalAction):
	"""Base class for 'apt' actions.

	   The action waits for the network and the 'apt' lock and then keeps trying until the command succeeds as network errors
	   are common while forging.  By default it tries, and waits, forever.  Use 'attempts' to limit the number of tries and
	   'patience' to limit the number of seconds spent waiting for the network and the lock (zero means 'no limit').

	   Errors that cannot possibly go away, such as a misspelled package name, make the action fail right away.
	"""

	def __init__(
		self,
		title : str,
		line : Command,
		attempts : int = 0,
		patience : int = 0,
		delay : int = 5
	) -> None:
		super().__init__(title, line)
		self.__attempts = attempts
		self.__patience = patience
		self.__delay = delay

	@property
	def attempts(self) -> int:
		return self.__attempts

	@property
	def patience(self) -> int:
		return self.__patience

	def _wait(self, blocked : Callable[[], bool], alert : str) -> bool:
		"""Waits until 'blocked()' returns False.  Returns False if the patience ran out before that happened."""
		if not blocked():
			return True

		print(alert)
		start = time.monotonic()
		while blocked():
			if self.__patience and time.monotonic() - start >= self.__patience:
				return False
			time.sleep(1)

		return True

	def _execute(self, runner : Runner) -> Result:
		# I kept getting network errors when upgrading the kiosk during the forge process and they ruin the it.
		# NOTE: This turns out to be because Linux tries to use the 'eth0' or 'wlan0' connection even if unconnected.  I am no
		# NOTE: network expert so I have no clue why this is but KioskSetup.py now takes the unused device down to prevent this.
		if not self._wait(apt_unavailable, "ALERT: Waiting for 'Network unreachable' condition to go away..."):
			return Result(1, "Gave up waiting for the package server (ports.ubuntu.com) to become reachable")

		# Wait for 'apt' to release its lock, it sometimes runs in the background even if 'unattended-updates' has been removed.
		if not self._wait(lambda: apt_locked(runner), "ALERT: Waiting for 'apt' lock to be released as 'apt' is running in the background..."):
			return Result(1, "Gave up waiting for the 'apt' lock to be released")

		# NOTE: I keep getting network errors so now we do a loop to try until the 'apt' operation succeeds.
		attempt = 0
		while True:
			# Try the 'apt' action.
			attempt += 1
			result = super()._execute(runner)

			# If successful, return result to caller.
			if result.status == 0:
				break

			# Give up right away if the error is of a kind that does not go away by trying again.
			if any(text in result.output for text in APT_PERMANENT_ERRORS):
				break

			# Give up if the client only wants a limited number of attempts.
			if self.__attempts and attempt >= self.__attempts:
				break

			if attempt == 1:
				limit = f"at most {self.__attempts} times" if self.__attempts else "indefinitely"
				print(f"ALERT: Error during installation or upgrade of system packages - retrying {limit}:")
				print(result.output)

			time.sleep(self.__delay)

		# Return result to caller.
		return result

class InstallPackagesAction(AptAction):
	"""Apt action to install one or more packages."""

	def __init__(self, title : str, packages : List[str]) -> None:
		super().__init__(title, ["apt-get", "install", "-y"] + packages)


class InstallPackagesNoRecommendsAction(AptAction):
	"""Apt action to install one or more packages without installing recommended packages."""

	def __init__(self, title : str, packages : List[str]) -> None:
		super().__init__(title, ["apt-get", "install", "--no-install-recommends", "-y"] + packages)


class PurgePackagesAction(AptAction):
	"""Apt action to purge all the specified packages from the system."""

	def __init__(self, title : str, packages : List[str]) -> None:
		super().__init__(title, ["apt-get", "autoremove", "--purge", "-y"] + packages)


class CreateTreeAction(ExternalAction):
	"""
		Creates the specified folder tree with the given privileges (use 'mkdir' because it creates the intermediate directories
		correctly, whereas os.makedirs() and shutil.chown() doesn't get the ownership right on those.
	"""
	def __init__(self, title : str, path : str, mode : int, user : str, group : str = "") -> None:
		super().__init__(title, ["sudo", "-u", user, "-g", group or user, "mkdir", "-m", f"{mode:03o}", "-p", path])
