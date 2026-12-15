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

# Library module with the daily maintenance of the kiosk: The upgrade and the cleaning of all snaps and packages.

# Import Python v3.x's type hints as these are used extensively in order to allow MyPy to perform static checks on the code.
from typing import List, Optional, Tuple

import glob
import os

from kiosklib.core.errors import KioskError
from kiosklib.core.invoke import Runner
from kiosklib.core.logger import Logger
from kiosklib.forge.actions import AptAction
from kiosklib.runtime.monitor import SHUTDOWN_SIGNAL
from kiosklib.runtime.signal import Signal

# The number of seconds that 'KioskDesktop.py' is given to shut down the desktop program before we continue without it.
DESKTOP_SHUTDOWN_TIMEOUT = 60

# The number of times an 'apt' command is tried, and the number of seconds spent waiting for the network and the 'apt' lock,
# before the command is given up on.  The daily maintenance must never hang as that leaves the kiosk without its desktop.
APT_ATTEMPTS = 5
APT_PATIENCE = 600

# Where snapd keeps the snaps that it has downloaded.
SNAP_CACHE = "/var/lib/snapd/cache"


def snaps_disabled(output : str) -> List[Tuple[str, str]]:
	"""
		Returns the (name, revision) of every disabled snap revision listed in the output of the 'snap list --all' command.

		Disabled revisions are old revisions, which snap keeps around (for rollbacks) at the cost of a lot of disk space.
	"""
	result = []

	# Parse each line, but the header, into six fields: Name, Version, Rev, Tracking, Publisher, and Notes.
	# NOTE: Logic borrowed from https://www.debugpoint.com/clean-up-snap/
	for line in output.strip().splitlines()[1:]:
		fields = line.split()

		# Ignore lines that are not as expected rather than failing: This is merely a cleanup.
		if len(fields) < 6:
			continue

		# The 'notes' field is a comma-separated list of flags, parse them.
		# We're only interested in disabled snaps - the rest are used by the system.
		if "disabled" in fields[5].split(","):
			result.append((fields[0], fields[2]))

	return result


class Maintenance:
	"""The daily maintenance of a kiosk, which is also performed once when the kiosk is forged."""

	def __init__(
		self,
		logger : Logger,
		runner : Runner,
		signal : Optional[Signal] = None,
		snap_cache : str = SNAP_CACHE
	) -> None:
		"""
			signal    : The signal that asks 'KioskDesktop.py' to shut down.
			snap_cache: The folder that snapd keeps its downloaded snaps in.
		"""
		self.__logger = logger
		self.__runner = runner
		self.__signal = signal or Signal(SHUTDOWN_SIGNAL)
		self.__snap_cache = snap_cache

	def snap_cleanup(self) -> None:
		"""Removes all revisions of snaps to keep disk usage to the bare minimum."""
		result = self.__runner.run("snap list --all --color=never --unicode=never")
		if result.status != 0:
			raise KioskError("Unable to get list of all snaps in system")

		# Remove the old revision of each disabled snap.
		for (name, revision) in snaps_disabled(result.output):
			self.__logger.write(f"Removing snap {name} revision {revision}.")
			self.__runner.run_safe(["snap", "remove", name, f"--revision={revision}"])
		del result

		# Empty the snapd cache as this may grow to MANY gigabytes over time.
		for file in sorted(glob.glob(os.path.join(glob.escape(self.__snap_cache), "*"))):
			if os.path.isfile(file):
				self.__logger.write(f"Removing snapd cache item {os.path.basename(file)}.")
				os.unlink(file)

	def desktop_stop(self) -> None:
		"""Stops the desktop environment, and any child processes, using a signal, which is watched for by 'KioskDesktop.py'."""
		self.__signal.create()
		self.__logger.write("Signaled KioskDesktop.py to shut down and exit.")

		# Wait for KioskDesktop.py to shut down, which means waiting until the signal has been removed.
		# NOTE: Don't wait forever: If KioskDesktop.py is not running (X11 has crashed), nobody ever removes the signal.
		if self.__signal.wait_removed(DESKTOP_SHUTDOWN_TIMEOUT):
			self.__logger.write("KioskDesktop.py has shut down and exited.")
		else:
			self.__logger.error("KioskDesktop.py did not shut down in time, continuing without it.")
			self.__signal.remove()

		# NOTE: We don't start Chromium using 'snap run chromium', so don't use 'snap stop chromium'.

		# Stop X11 using "killall", the only way we have (we cannot kill the Python interpreter running this script...).
		# NOTE: This fails if X11 is not running, which is not an error as that is exactly what we want.
		self.__runner.run("killall Xorg")

	def maintain(self, patient : bool) -> None:
		"""
			Upgrades and cleans up all snaps and packages.

			If 'patient' is True, 'apt' commands are tried until they succeed (this is used when forging the kiosk, where
			somebody is watching and network errors are common).  Otherwise they are given up on after a while.
		"""
		attempts = 0 if patient else APT_ATTEMPTS
		patience = 0 if patient else APT_PATIENCE

		# Ask snap to upgrade (refresh) all snaps.
		self.__logger.write("Upgrading all snaps.")
		self.__runner.run_safe("snap refresh")

		# Try to uninstall cups in case it got installed again by a refresh of the Chromium snap.
		# NOTE: We simply ignore the return value, an instance of 'Result', as we're happy whether it fails or it succeeds.
		self.__logger.write("Purging Common Unix Printing System (CUPS) installed when Chromium is installed or upgraded.")
		self.__runner.run("snap remove --purge cups")

		# Remove all disabled snaps (prior snap versions) and empty the snap cache.
		self.__logger.write("Removing outdated snaps and clearing the snap cache.")
		self.snap_cleanup()

		# NOTE: We purge unused packages PRIOR to updating to ensure we've rebooted before doing this so as to not accidentally
		# NOTE: purge a running kernel, which may have catastrophic consequences as far as I know.
		# NOTE: Using 'AptAction' to get automatic waiting for the 'apt' lock file to be released.
		# NOTE: The '-y' option is mandatory: Without it, 'apt-get' asks for a confirmation that nobody is there to give.
		# NOTE: Use "apt upgrade -y", not "apt-get dist-upgrade -y", to ensure that the system doesn't suddenly break down.
		# NOTE: Use "apt upgrade -y", not "apt-get upgrade -y", because "apt-get" doesn't install new packages (incl. kernels).
		steps = [
			("Purging all unused packages.",  "Unable to purge all unused packages.", "apt-get autoremove --purge -y"),
			("Updating package lists.",       "Unable to update package lists.",      "apt-get update"),
			("Upgrading all packages.",       "Unable to upgrade all packages.",      "apt upgrade -y"),
			# Clean the apt cache (which may grow to many gigabytes in size).
			("Cleaning the package cache.",   "Unable to clean package cache.",       "apt-get clean"),
		]

		# Keep track of failures.
		failed = False
		for (title, error, command) in steps:
			self.__logger.write(title)
			result = AptAction(title, command, attempts=attempts, patience=patience).execute(self.__runner)
			if result.status != 0:
				self.__logger.error(error)
				self.__logger.error(result.output)
				failed = True

		if not failed:
			self.__logger.write("Successfully purged, updated, upgraded, and cleaned all packages and all snaps.")
		else:
			self.__logger.write("Unable to purge, update, upgrade, and clean system.")
