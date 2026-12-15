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
import threading
import time
import unittest

from kiosklib.runtime.signal import Signal, SIGNAL_PREFIX
from tests.support import FolderTestCase, POSIX, group_name, mode_of, user_name


@unittest.skipUnless(POSIX, "Signals rely on POSIX file owners")
class SignalTests(FolderTestCase):
	"""Tests the 'Signal' class."""

	def signal(self, name : str = "test") -> Signal:
		return Signal(name, user_name(), group_name(), self.folder)

	def test_default_location(self) -> None:
		self.assertEqual(Signal("kiosk-running", "kiosk").path, SIGNAL_PREFIX + os.sep + "kiosk-running.signal")

	def test_create_and_remove(self) -> None:
		signal = self.signal()
		self.assertFalse(signal.exists)
		signal.create()
		self.assertTrue(signal.exists)
		self.assertEqual(os.listdir(self.folder), ["test.signal"])
		self.assertEqual(mode_of(signal.path), 0o600)
		signal.remove()
		self.assertFalse(signal.exists)

	def test_create_twice(self) -> None:
		signal = self.signal()
		signal.create()
		signal.create()
		self.assertTrue(signal.exists)

	def test_remove_missing_signal_is_not_an_error(self) -> None:
		# NOTE: This used to raise 'FileNotFoundError', which replaced the real error in 'finally:' blocks.
		self.signal().remove()

	def test_create_with_unknown_owner_leaves_nothing_behind(self) -> None:
		signal = Signal("test", "no-such-user-in-any-system", folder=self.folder)
		with self.assertRaises(LookupError):
			signal.create()
		self.assertFalse(signal.exists)
		self.assertEqual(os.listdir(self.folder), [])

	def test_two_instances_share_the_signal(self) -> None:
		self.signal("shared").create()
		self.assertTrue(self.signal("shared").exists)
		self.assertFalse(self.signal("other").exists)

	def test_wait_removed_returns_at_once_without_signal(self) -> None:
		self.assertTrue(self.signal().wait_removed(0.0))

	def test_wait_removed_times_out(self) -> None:
		signal = self.signal()
		signal.create()
		start = time.monotonic()
		self.assertFalse(signal.wait_removed(0.1, interval=0.01))
		self.assertLess(time.monotonic() - start, 2.0)
		self.assertTrue(signal.exists)

	def test_wait_removed_notices_removal(self) -> None:
		signal = self.signal()
		signal.create()
		remover = threading.Timer(0.05, self.signal().remove)
		remover.start()
		try:
			self.assertTrue(signal.wait_removed(5.0, interval=0.01))
		finally:
			remover.join()


if __name__ == "__main__":
	unittest.main()
