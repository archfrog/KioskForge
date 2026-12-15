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

import contextlib
import io
import unittest

from kiosklib.core.errors import KioskError
from kiosklib.core.invoke import Result
from kiosklib.runtime.display import mouse_resolve, screen_clear, touchscreens_get, touchscreens_parse, ubuntu_frame_command
from tests.support import RecordingRunner

UDEVADM = """
P: /devices/platform/soc/fe804000.i2c/i2c-1/1-005d/input/input4
E: DEVPATH=/devices/platform/soc/fe804000.i2c/i2c-1/1-005d/input/input4
E: NAME="Goodix Capacitive TouchScreen"
E: ID_INPUT=1
E: ID_INPUT_TOUCHSCREEN=1

P: /devices/platform/soc/fe804000.i2c/i2c-1/1-005d/input/input4/event4
E: DEVNAME=/dev/input/event4
E: ID_INPUT_TOUCHSCREEN=1

P: /devices/platform/scb/fd500000.pcie/usb1/1-1/1-1.3/input/input0
E: NAME="Logitech USB Optical Mouse"
E: ID_INPUT_MOUSE=1

P: /devices/platform/scb/fd500000.pcie/usb1/1-1/1-1.4/input/input7
E: NAME=ILITEK ILITEK-TP
E: ID_INPUT_TOUCHSCREEN=1
""".strip()

# What 'udevadm' prints on a kiosk without a touchscreen.
UDEVADM_MOUSE_ONLY = """
P: /devices/platform/scb/fd500000.pcie/usb1/1-1/1-1.3/input/input0
E: NAME="Logitech USB Optical Mouse"
E: ID_INPUT_MOUSE=1
""".strip()


class DisplayTests(unittest.TestCase):
	"""Tests the functions that deal with the console, touchscreens, and the mouse cursor."""

	def test_screen_clear(self) -> None:
		output = io.StringIO()
		with contextlib.redirect_stdout(output):
			screen_clear()
		self.assertEqual(output.getvalue(), "\033[2J\033[1;1H")

	def test_touchscreens_parse(self) -> None:
		self.assertEqual(touchscreens_parse(UDEVADM), ["Goodix Capacitive TouchScreen", "ILITEK ILITEK-TP"])
		self.assertEqual(touchscreens_parse(""), [])

	def test_touchscreens_get(self) -> None:
		runner = RecordingRunner()
		runner.reply("udevadm", Result(0, UDEVADM))
		self.assertEqual(touchscreens_get(runner), ["Goodix Capacitive TouchScreen", "ILITEK ILITEK-TP"])
		self.assertEqual(runner.commands, ["udevadm info --export-db"])

	def test_touchscreens_get_failure(self) -> None:
		runner = RecordingRunner()
		runner.reply("udevadm", Result(1, ""))
		with self.assertRaises(KioskError):
			touchscreens_get(runner)

	def test_mouse_resolve_of_fixed_values_does_not_examine_the_system(self) -> None:
		runner = RecordingRunner()
		self.assertTrue(mouse_resolve(runner, "true"))
		self.assertFalse(mouse_resolve(runner, "false"))
		self.assertEqual(runner.commands, [])

	def test_mouse_resolve_auto_disables_mouse_when_there_is_a_touchscreen(self) -> None:
		runner = RecordingRunner()
		runner.reply("udevadm", Result(0, UDEVADM))
		self.assertFalse(mouse_resolve(runner, "auto"))

	def test_mouse_resolve_auto_enables_mouse_without_a_touchscreen(self) -> None:
		runner = RecordingRunner()
		runner.reply("udevadm", Result(0, UDEVADM_MOUSE_ONLY))
		self.assertTrue(mouse_resolve(runner, "auto"))

	def test_ubuntu_frame_command(self) -> None:
		self.assertEqual(ubuntu_frame_command(True), ["/snap/bin/ubuntu-frame"])
		self.assertEqual(ubuntu_frame_command(False), ["/snap/bin/ubuntu-frame", "--cursor=null"])


if __name__ == "__main__":
	unittest.main()
