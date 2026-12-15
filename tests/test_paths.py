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
from unittest import mock

from kiosklib.core.errors import KioskError
from kiosklib.core.paths import KIOSK, KioskPaths
from kiosklib.core.ramdisk import ramdisk_get
from tests.support import FolderTestCase


class KioskPathsTests(unittest.TestCase):
	"""Tests the 'KioskPaths' class: The one place that knows the kiosk user and its folders."""

	def test_default_layout(self) -> None:
		# NOTE: These values are used by kiosks in the field (in systemd units, cron jobs, etc.) so they must never change.
		self.assertEqual(KIOSK.user, "kiosk")
		self.assertEqual(KIOSK.group, "kiosk")
		self.assertEqual(KIOSK.owner, "kiosk:kiosk")
		self.assertEqual(KIOSK.home, "/home/kiosk")
		self.assertEqual(KIOSK.forge, "/home/kiosk/KioskForge")
		self.assertEqual(KIOSK.kiosk_file, "/home/kiosk/KioskForge/KioskForge.kiosk")
		self.assertEqual(KIOSK.application, "/home/kiosk/Application")
		self.assertEqual(KIOSK.signals, "/home/kiosk/.signals")
		self.assertEqual(KIOSK.startx_log, "/home/kiosk/.startx.log")
		self.assertEqual(KIOSK.xsession_errors, "/home/kiosk/.xsession-errors")

	def test_helpers(self) -> None:
		self.assertEqual(KIOSK.script("KioskStart.py"), "/home/kiosk/KioskForge/KioskStart.py")
		self.assertEqual(KIOSK.signal("kiosk-booter-finish.flag"), "/home/kiosk/.signals/kiosk-booter-finish.flag")
		self.assertEqual(KIOSK.join(".config", "openbox", "autostart"), "/home/kiosk/.config/openbox/autostart")
		self.assertEqual(KIOSK.join(".ssh/authorized_keys"), "/home/kiosk/.ssh/authorized_keys")

	def test_other_user_and_home(self) -> None:
		paths = KioskPaths("museum")
		self.assertEqual((paths.home, paths.owner), ("/home/museum", "museum:museum"))
		paths = KioskPaths("museum", "/srv/kiosk")
		self.assertEqual(paths.forge, "/srv/kiosk/KioskForge")
		self.assertEqual(paths.user, "museum")

	def test_paths_always_use_forward_slashes(self) -> None:
		# The paths are written to the installation medium by 'KioskForge.py', which typically runs on Windows.
		with mock.patch("os.sep", "\\"):
			self.assertEqual(KioskPaths().script("KioskSetup.py"), "/home/kiosk/KioskForge/KioskSetup.py")


class RamdiskTests(FolderTestCase):
	"""Tests the 'ramdisk_get()' function used by the development scripts."""

	def test_ramdisk_get(self) -> None:
		with mock.patch.dict(os.environ, {"RAMDISK" : self.folder}):
			self.assertEqual(ramdisk_get(), self.folder + os.sep)
		with mock.patch.dict(os.environ, {"RAMDISK" : self.folder + os.sep}):
			self.assertEqual(ramdisk_get(), self.folder + os.sep)

	def test_ramdisk_get_without_variable(self) -> None:
		with mock.patch.dict(os.environ):
			os.environ.pop("RAMDISK", None)
			with self.assertRaises(KioskError):
				ramdisk_get()


if __name__ == "__main__":
	unittest.main()
