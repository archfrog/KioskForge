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

# This file implements the 'Signal' class, which is used for inter-process communication using a disk file.
#
# NOTE: The signals live in '/home/kiosk/.signals', which is emptied on every boot by a cron job created by 'KioskSetup.py'.

import contextlib
import os
from pathlib import Path
import shutil
import time

from kiosklib.core.paths import KIOSK

SIGNAL_PREFIX  = KIOSK.signals
SIGNAL_SUFFIX  = ".signal"
TEMP_EXTENSION = ".tmp"


class Signal:
	"""A class that implements very simple inter-process signal communication.  Not very robust at present."""

	def __init__(self, name : str, owner : str = KIOSK.user, group : str = "", folder : str = SIGNAL_PREFIX) -> None:
		"""Create a new Signal() instance with the specified name, owner, and group."""
		# Initialize the instance.
		self.__path  = os.path.join(folder, name + SIGNAL_SUFFIX)
		self.__owner = owner
		self.__group = group or owner

	@property
	def path(self) -> str:
		return self.__path

	@property
	def exists(self) -> bool:
		"""Return the boolean status of the signal."""
		return os.path.isfile(self.__path)

	def create(self) -> None:
		"""Signals an event by 'making a signal' (creating a signal file)."""
		# Create the file under another name, change ownership, and rename it to the signal file name.
		# NOTE: Don't create directly and change ownership as it is removed when received (which will fail with the wrong owner).
		temp = self.__path + TEMP_EXTENSION
		Path(temp).touch(mode=0o600)
		try:
			shutil.chown(temp, self.__owner, self.__group)
			os.replace(temp, self.__path)
		except BaseException:
			with contextlib.suppress(OSError):
				os.unlink(temp)
			raise

	def remove(self) -> None:
		"""Remove the signal by deleting the signal file.  Removing a signal that does not exist is not an error."""
		with contextlib.suppress(FileNotFoundError):
			os.unlink(self.__path)

	def wait_removed(self, timeout : float, interval : float = 1.0) -> bool:
		"""Waits until the signal has been removed (received).  Returns False if this did not happen in 'timeout' seconds."""
		deadline = time.monotonic() + timeout
		while self.exists:
			if time.monotonic() >= deadline:
				return False
			time.sleep(interval)
		return True
