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

# Library module with functions related to the display of the kiosk: The console, touchscreens, and the mouse cursor.

# Import Python v3.x's type hints as these are used extensively in order to allow MyPy to perform static checks on the code.
from typing import List

import re

from kiosklib.core.errors import KioskError
from kiosklib.core.invoke import Runner


def screen_clear() -> None:
	"""Clears the current Linux console window using escape sequences as the 'clear' command doesn't always work."""
	# NOTE: The 'clear' command has no effect for reasons unknown to me so I resorted to using an 'xterm' escape sequence.
	# Clear screen and move cursor to (1, 1).
	print("\033[2J\033[1;1H", end="")


def touchscreens_parse(output : str) -> List[str]:
	"""Returns the names of the touchscreens found in the output of the 'udevadm info --export-db' command."""
	touchscreens = []

	# Split udevadm output into records that are made up of multiple lines of text separated by a blank line.
	for record in re.split(r'\n\s*\n', output):
		# Discard all records not related to touchscreens.
		if "ID_INPUT_TOUCHSCREEN=1" not in record:
			continue

		# Extract the touchscreen names from the NAME= lines (the name is normally, but not necessarily, quoted).
		for line in record.splitlines():
			if line.startswith("E: NAME="):
				touchscreens.append(line[len("E: NAME="):].strip().strip('"'))

	return touchscreens


def touchscreens_get(runner : Runner) -> List[str]:
	"""Returns a possibly empty list of touchscreens attached to the running kiosk."""
	result = runner.run("udevadm info --export-db")
	if result.status != 0:
		raise KioskError("Could not query device database (udevadm info) to find any touchscreen displays")

	return touchscreens_parse(result.output)


def mouse_resolve(runner : Runner, mouse : str) -> bool:
	"""
		Converts the value of the 'mouse' option into True (show the mouse cursor) or False (hide the mouse cursor).

		The value 'auto' enables the mouse if no touchscreen is connected, otherwise it is disabled.
	"""
	if mouse == "auto":
		return not touchscreens_get(runner)
	return mouse == "true"


def ubuntu_frame_command(mouse : bool) -> List[str]:
	"""Returns the command that starts Ubuntu Frame (the Wayland compositor) with or without a mouse cursor."""
	command = ["/snap/bin/ubuntu-frame"]
	if not mouse:
		# NOTE: 'cursor' is a standard Ubuntu Frame/Mir option: 'auto', 'null' (cursor disabled), or 'software'.
		command.append("--cursor=null")
	return command
