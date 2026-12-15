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

from kiosklib.core.errors import KioskError
from kiosklib.medium.mounts import medium_candidates, medium_mount_points, mount_table_parse, mount_unescape
from tests.support import FolderTestCase

# An abbreviated '/proc/self/mounts' of a Linux desktop computer with two inserted installation media.
MOUNTS = """
sysfs /sys sysfs rw,seclabel,nosuid,nodev,noexec,relatime 0 0
/dev/nvme0n1p3 / btrfs rw,seclabel,relatime,compress=zstd:1,ssd 0 0
/dev/nvme0n1p1 /boot/efi vfat rw,relatime,fmask=0077,dmask=0077,codepage=437 0 0
/dev/nvme0n1p2 /boot ext4 rw,seclabel,relatime 0 0
tmpfs /tmp tmpfs rw,seclabel,nosuid,nodev 0 0
/dev/sda1 /run/media/user/system-boot vfat rw,nosuid,nodev,relatime,uid=1000,gid=1000 0 0
/dev/sda2 /run/media/user/writable ext4 rw,nosuid,nodev,relatime 0 0
/dev/sdb1 /run/media/user/My\\040SD\\040Card vfat rw,nosuid,nodev,relatime 0 0
/dev/sdb1 /run/media/user/My\\040SD\\040Card vfat rw,nosuid,nodev,relatime 0 0
/dev/sdc1 /mnt/camera exfat rw,relatime 0 0
malformed
""".lstrip()


class MountsTests(FolderTestCase):
	"""Tests the detection of mount points that may hold an installation medium (on Linux)."""

	def test_unescape(self) -> None:
		self.assertEqual(mount_unescape(r"/media/My\040SD\040Card"), "/media/My SD Card")
		self.assertEqual(mount_unescape(r"/media/tab\011here"), "/media/tab\there")
		self.assertEqual(mount_unescape(r"/media/back\134slash"), "/media/back\\slash")
		self.assertEqual(mount_unescape("/media/plain"), "/media/plain")

	def test_parse(self) -> None:
		table = mount_table_parse(MOUNTS)
		self.assertEqual(len(table), 10)
		self.assertEqual((table[1].device, table[1].path, table[1].kind), ("/dev/nvme0n1p3", "/", "btrfs"))
		self.assertEqual(table[7].path, "/run/media/user/My SD Card")

	def test_candidates_are_fat_file_systems_not_belonging_to_the_system(self) -> None:
		self.assertEqual(
			medium_candidates(mount_table_parse(MOUNTS)),
			["/run/media/user/system-boot", "/run/media/user/My SD Card", "/mnt/camera"]
		)

	def test_own_boot_partition_of_a_raspberry_pi_is_not_a_candidate(self) -> None:
		table = mount_table_parse("/dev/mmcblk0p1 /boot/firmware vfat rw 0 0\n/dev/mmcblk0p2 / ext4 rw 0 0\n")
		self.assertEqual(medium_candidates(table), [])

	def test_medium_mount_points_reads_file(self) -> None:
		self.assertEqual(len(medium_mount_points(self.write("mounts", MOUNTS))), 3)

	def test_medium_mount_points_missing_file(self) -> None:
		with self.assertRaises(KioskError):
			medium_mount_points(self.path("missing"))

	def test_empty_table(self) -> None:
		self.assertEqual(medium_candidates(mount_table_parse("")), [])


if __name__ == "__main__":
	unittest.main()
