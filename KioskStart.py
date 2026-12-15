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

# This script is used to start the kiosk by configuring sound (if applicable), loading X11 or the user's app, etc.

import os
import sys

from kiosklib.core.errors import KioskError
from kiosklib.core.invoke import command_words
from kiosklib.core.logger import Logger
from kiosklib.runtime.board import pi_board_get
from kiosklib.runtime.display import mouse_resolve, screen_clear, ubuntu_frame_command
from kiosklib.runtime.kioskscript import KioskScript
from kiosklib.runtime.signal import Signal
from kiosklib.runtime.sound import SoundConfigurator

# The name of the signal that prevents this script from being launched more than once.
RUNNING_SIGNAL = "kiosk-running"


def log_tail(path : str, count : int = 20) -> str:
	"""Returns the last 'count' lines of a log file or an empty string if the file cannot be read."""
	try:
		with open(path, "rt", encoding="utf-8", errors="replace") as stream:
			lines = stream.read().splitlines()
	except OSError:
		return ""
	return "\n".join(lines[-count:])


class KioskStart(KioskScript):
	"""Defines the KioskStart class, which is responsible for starting up the kiosk on every boot after it has been forged."""

	ROOT = False

	def _start_x11(self, logger : Logger, mouse : bool) -> None:
		"""Launches X11, which runs '.config/openbox/autostart', which launches Chromium in kiosk mode or the user app."""
		# Move ~/.xsession-errors to ~/.xsession-errors.old to avoid having it grow indefinitely forever.
		if os.path.isfile(self.paths.xsession_errors):
			os.replace(self.paths.xsession_errors, self.paths.xsession_errors + ".old")

		# Only execute the request if $DISPLAY is undefined and $XDG_VTNR is equal to 1 (avoid starting X11 twice).
		if os.environ.get("DISPLAY") or os.environ.get("XDG_VTNR") != "1":
			return

		words = ["startx"]
		if not mouse:
			words += ["--", "-nocursor"]

		# NOTE: X11 runs until the kiosk is shut down so its output is sent to a file.  Capturing the output would
		# NOTE: keep every single line that X11 and its children ever print in memory for as long as X11 is running.
		status = self.runner.attached(words, log=self.paths.startx_log)
		if status != 0:
			logger.error(log_tail(self.paths.startx_log))
			raise KioskError(f"X11 (startx) exited with status {status}, see '{self.paths.startx_log}'")

	def _start_wayland(self, url : str, mouse : bool) -> None:
		"""Launches Ubuntu Frame (Wayland) and then Chromium."""
		if os.environ.get("WAYLAND_DISPLAY"):
			return

		self.runner.run_safe("/usr/bin/dbus-update-activation-environment --systemd WAYLAND_DISPLAY=wayland-0")
		# NOTE: Ubuntu Frame hides the mouse cursor when the 'mouse' option is disabled.
		# NOTE: Both programs run until the kiosk is shut down so their output is not captured (see above).
		if self.runner.attached(ubuntu_frame_command(mouse)) != 0:
			raise KioskError("Ubuntu Frame exited with an error")
		if self.runner.attached(["/snap/bin/chromium", "--kiosk", url]) != 0:
			raise KioskError("Chromium exited with an error")

	def _start_cli(self, command : str) -> None:
		"""Launches the user's console application."""
		# Don't capture the output so that the new process inherits the current console.
		try:
			words = command_words(command)
		except KioskError as that:
			raise KioskError(f"Malformed value in 'command' option: {that.text}") from that
		status = self.runner.attached(words)
		if status != 0:
			raise KioskError(f"The kiosk application exited with status {status}")

	def _run(self, logger : Logger, origin : str) -> None:
		# NOTE: We are running in a NON-interactive shell, just in case you need to know (I verified this programatically).

		# Load settings generated by KioskForge on the desktop machine.
		kiosk = self.kiosk_load(logger, origin)

		# Disallow redundant launches of this script (I can't get 'systemd(efunct)' to NOT launch it multiple times).
		signal = Signal(RUNNING_SIGNAL, self.paths.user, self.paths.group, self.paths.signals)
		if signal.exists:
			return

		logger.write("Starting kiosk.")
		try:
			# Create the signal that prevents this script from being launched multiple times by systemd.
			signal.create()

			# Configure audio subsystem, if applicable.
			if kiosk.sound_card.data != "none":
				# NOTE: The board is only needed to select a sound card automatically.
				board = pi_board_get() if kiosk.sound_card.data == "auto" else ""
				SoundConfigurator(logger, self.runner).configure(kiosk.sound_card.data, kiosk.sound_level.data, board)

			# Auto-configure the 'mouse' option depending on the presence of a touchscreen (present: disable, otherwise: enable).
			mouse = mouse_resolve(self.runner, kiosk.mouse.data)

			if kiosk.type.data in [ "x11", "web" ]:
				self._start_x11(logger, mouse)
			elif kiosk.type.data == "web-wayland":
				self._start_wayland(kiosk.command.data, mouse)
			elif kiosk.type.data == "cli":
				self._start_cli(kiosk.command.data)
			else:
				raise KioskError(f"Unknown kiosk type: {kiosk.type.data}")

			screen_clear()
		finally:
			signal.remove()


if __name__ == "__main__":
	sys.exit(KioskStart().main(sys.argv))
