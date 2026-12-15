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

# Library module with functions that create and modify files and folders in a manner that survives crashes and power losses.
#
# A kiosk is frequently powered off abruptly so files such as '/etc/fstab' must never be left half written: A text file is
# therefore always written to a temporary file in the same folder, flushed to disk, and then renamed on top of the target file.

# Import Python v3.x's type hints as these are used extensively in order to allow MyPy to perform static checks on the code.
from typing import List, Optional

import contextlib
import io
import os
import shutil
import stat
import sys
import tempfile
import zipfile

from kiosklib.core.errors import KioskError


def _umask_get() -> int:
	"""Returns the current umask (there is no way of querying the umask without changing it for a brief moment)."""
	value = os.umask(0)
	os.umask(value)
	return value


def _folder_sync(folder : str) -> None:
	"""Flushes the specified folder to disk so that a rename in it survives a power loss (not supported on Windows)."""
	if os.name != "posix":
		return

	# NOTE: Some file systems, such as FAT32, do not support synchronizing a folder so simply ignore errors.
	with contextlib.suppress(OSError):
		handle = os.open(folder, os.O_RDONLY)
		try:
			os.fsync(handle)
		finally:
			os.close(handle)


def owner_assign(path : str, user : str, group : str = "") -> None:
	"""Changes the owner of a disk item to 'user:group' and raises 'KioskError', not 'LookupError', if either is unknown."""
	try:
		shutil.chown(path, user=user, group=group or user)
	except LookupError as that:
		raise KioskError(f"Unknown user or group '{user}:{group or user}' for '{path}'") from that


def folder_mode(access : int) -> int:
	"""
		Returns the access bits of a folder that holds files with the given access bits.

		The owner always gets full access to the folder (so that files can be created in it) and whoever is allowed to read
		the files is also allowed to search the folder (or the files could not be read after all).
	"""
	result = access | stat.S_IRWXU
	if access & stat.S_IRGRP:
		result |= stat.S_IXGRP
	if access & stat.S_IROTH:
		result |= stat.S_IXOTH
	return result


def folders_create(path : str, mode : int, user : str = "", group : str = "") -> List[str]:
	"""
		Creates the specified folder and all its missing parent folders and returns the list of folders that were created.

		Unlike 'os.makedirs()', every new folder (not just the last one) is assigned the specified access bits and owner.
	"""
	# Find the missing folders, the deepest folder first.
	missing = []
	current = os.path.abspath(path)
	while not os.path.isdir(current):
		missing.append(current)
		parent = os.path.dirname(current)
		if parent == current:
			break
		current = parent

	# Create the missing folders, the topmost folder first.
	missing.reverse()
	for folder in missing:
		try:
			os.mkdir(folder, mode)
		except FileExistsError:
			# Somebody else created the folder in the meantime, which is fine as long as it is a folder.
			if not os.path.isdir(folder):
				raise
			continue

		# NOTE: 'os.mkdir()' applies the umask to the mode so assign the mode once more to get the mode that was asked for.
		os.chmod(folder, mode)
		if user:
			owner_assign(folder, user, group)

	return missing


def text_write_atomic(
	path : str,
	text : str,
	mode : Optional[int] = None,
	user : str = "",
	group : str = "",
	newline : Optional[str] = None
) -> None:
	"""
		Replaces the contents of a text file in such a way that the file is either completely written or not changed at all.

		The access bits and the owner of an existing file are preserved unless 'mode' and/or 'user' are specified.  A new file
		gets the specified values or, if these are not specified, the same access bits as a file created using 'open()'.

		The 'newline' argument is passed on to 'open()': Use '\\n' to write Linux line endings on all platforms.
	"""
	# Replace the file that a symbolic link points to, not the symbolic link itself.
	path = os.path.realpath(path)
	folder = os.path.dirname(path)

	# Fetch the access bits and owner of the existing file, if any, so that they can be preserved.
	previous : Optional[os.stat_result] = None
	with contextlib.suppress(FileNotFoundError):
		previous = os.stat(path)
	if previous and not stat.S_ISREG(previous.st_mode):
		raise KioskError(f"Disk item '{path}' is not a file")

	# Write the text to a temporary file in the same folder (the same file system) as the target file.
	# NOTE: The temporary file can only be accessed by the current user, which matters when the text is a secret.
	(handle, temporary) = tempfile.mkstemp(prefix=os.path.basename(path) + ".", suffix=".tmp", dir=folder)
	try:
		with os.fdopen(handle, "wt", encoding="utf-8", newline=newline) as stream:
			stream.write(text)
			stream.flush()
			os.fsync(stream.fileno())

		# Assign the final access bits before the file becomes visible under its real name.
		if mode is not None:
			os.chmod(temporary, mode)
		else:
			# NOTE: FAT file systems (the installation medium) reject most access bits: Whatever they assign is just fine.
			with contextlib.suppress(PermissionError):
				os.chmod(temporary, stat.S_IMODE(previous.st_mode) if previous else 0o666 & ~_umask_get())

		# Assign the final owner before the file becomes visible under its real name.
		if user:
			owner_assign(temporary, user, group)
		elif previous and hasattr(os, "chown"):
			current = os.stat(temporary)
			if (current.st_uid, current.st_gid) != (previous.st_uid, previous.st_gid):
				# NOTE: Only root can give a file away: An unprivileged user, who replaces the file of another user, becomes
				# NOTE: the new owner of the file, exactly as when the file is copied and renamed with the standard tools.
				with contextlib.suppress(PermissionError):
					if sys.platform != "win32":
						os.chown(temporary, previous.st_uid, previous.st_gid)

		# Atomically replace the target file with the temporary file.
		os.replace(temporary, path)
	except BaseException:
		with contextlib.suppress(OSError):
			os.unlink(temporary)
		raise

	_folder_sync(folder)


def text_append_atomic(path : str, text : str) -> None:
	"""
		Appends text to a text file, which is created if it does not exist, using 'text_write_atomic()'.

		If the existing text does not end in a new line, one is inserted so that the two never end up on the same line.
	"""
	existing = ""
	with contextlib.suppress(FileNotFoundError):
		with open(path, "rt", encoding="utf-8") as stream:
			existing = stream.read()

	if existing and not existing.endswith("\n"):
		existing += "\n"

	text_write_atomic(path, existing + text)


def folder_zip(source_folder : str, target_file : str, method : int = zipfile.ZIP_STORED) -> int:
	"""
		Creates a Zip archive of all files and folders in a folder, except hidden ones, and returns the number of files added.

		The names in the archive are relative to the source folder and Zip switches to UTF-8 names if a name is not ASCII.
	"""
	source_folder = os.path.abspath(source_folder)

	count = 0
	with zipfile.ZipFile(target_file, "w", method) as archive:
		for (folder, folders, files) in os.walk(source_folder):
			# Ignore hidden folders (by not descending into them) and visit the rest in a predictable order.
			folders[:] = sorted(name for name in folders if not name.startswith("."))

			# Add the folder itself so that empty folders are preserved.
			if folder != source_folder:
				archive.write(folder, os.path.relpath(folder, source_folder))

			for name in sorted(files):
				# Ignore hidden files.
				if name.startswith("."):
					continue

				source = os.path.join(folder, name)
				archive.write(source, os.path.relpath(source, source_folder))
				count += 1

	return count


def tree_assign_owner(path : str, user : str, group : str = "") -> None:
	"""Changes the owner of a folder and everything in it (symbolic links are not followed)."""
	owner_assign(path, user, group)
	for (folder, folders, files) in os.walk(path):
		for name in folders + files:
			item = os.path.join(folder, name)
			if not os.path.islink(item):
				owner_assign(item, user, group)


def file_wipe_once(path : str) -> None:
	"""Wipes a file once in-place by writing all zeroes to it.  This is adequate for non-professional snoopers only."""

	# Compute open mode and open the file while bypassing Python built-in 'open' function which creates or truncates the file.
	mode = os.O_WRONLY
	if sys.platform == "win32":
		mode |= os.O_BINARY
		mode |= os.O_SEQUENTIAL
	handle = os.open(path, mode)
	del mode

	try:
		# Fetch stat bits from handle.
		status = os.fstat(handle)
		length = status.st_size

		# Linux only: Fetch the underlying block size to speed op the operation as much as possible.
		if sys.platform == "linux":
			buffer = bytes(status.st_blksize or io.DEFAULT_BUFFER_SIZE)
		else:
			buffer = bytes(io.DEFAULT_BUFFER_SIZE)
		del status

		offset = 0
		while offset < length:
			# Compute how many bytes we will write in this block.
			extent = min(len(buffer), length - offset)

			# Attempt to write 'extent' zero bytes to the output file.
			# NOTE: The operating system is free to write fewer bytes than requested, in which case we simply continue.
			output = os.write(handle, buffer[:extent])
			if output <= 0:
				raise OSError(f"Unable to wipe file: {path}")

			# Advance to end or next block.
			offset += output

		# Flush the written zero bytes to disk before returning.
		os.fsync(handle)
	finally:
		os.close(handle)


def file_wipe_multiple(path : str, count : int = 10) -> None:
	"""Wipes a file, in-place, with all zeroes multiple times.  This is almost good enough to handle professional snoopers."""
	for _ in range(count):
		file_wipe_once(path)
