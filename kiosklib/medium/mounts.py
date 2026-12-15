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

# Library module that finds the mount points, on a Linux desktop computer, that may hold a kiosk installation medium.
#
# The boot partition of a Raspberry Pi installation medium is always a FAT file system so those are the only ones of interest.

# Import Python v3.x's type hints as these are used extensively in order to allow MyPy to perform static checks on the code.
from typing import List

import re

from kiosklib.core.errors import KioskError

# Where the Linux kernel publishes the mount points that are visible to the current process.
MOUNTS_FILE = "/proc/self/mounts"

# The file systems that the boot partition of an installation medium can possibly use.
MEDIUM_FILE_SYSTEMS = ["vfat", "msdos", "exfat"]

# FAT file systems that belong to the computer itself (firmware and boot partitions), which are never installation media.
SYSTEM_MOUNT_POINTS = ["/boot", "/boot/efi", "/boot/firmware", "/efi"]


class MountPoint:
	"""A single line in the kernel's table of mount points."""

	def __init__(self, device : str, path : str, kind : str) -> None:
		self.__device = device
		self.__path = path
		self.__kind = kind

	@property
	def device(self) -> str:
		return self.__device

	@property
	def path(self) -> str:
		return self.__path

	@property
	def kind(self) -> str:
		"""The type of the file system: 'ext4', 'vfat', and so forth."""
		return self.__kind


def mount_unescape(value : str) -> str:
	"""Decodes the octal escape sequences that the kernel uses for spaces, tabs, etc. in mount points ('\\040' is a space)."""
	return re.sub(r"\\([0-7]{3})", lambda match: chr(int(match.group(1), 8)), value)


def mount_table_parse(text : str) -> List[MountPoint]:
	"""Parses the contents of '/proc/self/mounts' (or '/etc/mtab').  Malformed lines are ignored."""
	result = []
	for line in text.splitlines():
		fields = line.split()
		if len(fields) < 3:
			continue
		result.append(MountPoint(mount_unescape(fields[0]), mount_unescape(fields[1]), fields[2]))
	return result


def medium_candidates(table : List[MountPoint]) -> List[str]:
	"""Returns the mount points that may hold an installation medium: All FAT file systems but those of the system itself."""
	result = []
	for mount in table:
		if mount.kind not in MEDIUM_FILE_SYSTEMS:
			continue
		if mount.path in SYSTEM_MOUNT_POINTS:
			continue
		if mount.path not in result:
			result.append(mount.path)
	return result


def medium_mount_points(path : str = MOUNTS_FILE) -> List[str]:
	"""Returns the mount points, on this Linux computer, that may hold an installation medium."""
	try:
		with open(path, "rt", encoding="utf-8", errors="replace") as stream:
			text = stream.read()
	except OSError as that:
		raise KioskError(f"Unable to read the list of mount points from '{path}'") from that

	return medium_candidates(mount_table_parse(text))
