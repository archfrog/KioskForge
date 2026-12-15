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
from unittest import mock

from kiosklib.core.errors import KioskError
from kiosklib.core.invoke import Result
from kiosklib.runtime.board import pi_board_from_model, pi_board_get, pi_model_get
from kiosklib.runtime.sound import pulseaudio_soundcards_get, sound_card_pick, SoundConfigurator, unquote, wpctl_status_parse_sinks
from tests.support import FolderTestCase, RecordingLogger, RecordingRunner

CPUINFO = """
processor\t: 0
BogoMIPS\t: 108.00
Features\t: fp asimd evtstrm crc32 cpuid

Revision\t: d04170
Serial\t\t: 10000000abcdef01
Model\t\t: Raspberry Pi 5 Model B Rev 1.0
""".lstrip()

# The relevant parts of the output of 'pactl list sinks' on a Raspberry Pi 4B with an USB sound card and a Bluetooth speaker.
PACTL = """
Sink #51
	State: SUSPENDED
	Name: alsa_output.platform-fef00700.hdmi.hdmi-stereo
	Description: Built-in Audio Digital Stereo (HDMI)
	Driver: PipeWire
	Properties:
		alsa.card_name = "vc4-hdmi-0"
		alsa.driver_name = "vc4"
		device.nick = "vc4-hdmi-0"

Sink #52
	State: SUSPENDED
	Name: alsa_output.platform-fef05700.hdmi.hdmi-stereo
	Properties:
		alsa.driver_name = "vc4"
		device.nick = "vc4-hdmi-1"

Sink #53
	State: RUNNING
	Name: alsa_output.platform-bcm2835_audio.stereo-fallback
	Properties:
		alsa.driver_name = "snd_bcm2835"
		device.nick = "bcm2835 Headphones"

Sink #60
	State: SUSPENDED
	Name: alsa_output.usb-C-Media_Electronics_Inc._USB_Audio_Device-00.analog-stereo
	Properties:
		alsa.driver_name = "snd_usb_audio"
		device.nick = "USB Audio Device"

Sink #71
	State: SUSPENDED
	Name: bluez_output.AA_BB_CC_DD_EE_FF.1
	Properties:
		device.nick = "JBL Flip 5"
""".lstrip()

WPCTL = """
PipeWire 'pipewire-0' [1.0.5, kiosk@kiosk-1, cookie:123456789]
 └─ Clients:
        31. WirePlumber                         [1.0.5, kiosk@kiosk-1, pid:1234]

Audio
 ├─ Devices:
 │      42. Built-in Audio                      [alsa]
 │
 ├─ Sinks:
 │  *   51. Built-in Audio Digital Stereo (HDMI) [vol: 0.80]
 │      53. Built-in Audio Stereo               [vol: 0.40]
 │
 ├─ Sources:
 │      77. Some Source
""".lstrip()


class BoardTests(FolderTestCase):
	"""Tests the detection of the Raspberry Pi board."""

	def test_pi_model_get(self) -> None:
		self.assertEqual(pi_model_get(self.write("cpuinfo", CPUINFO)), "Raspberry Pi 5 Model B Rev 1.0")

	def test_pi_model_get_without_model_line(self) -> None:
		self.assertEqual(pi_model_get(self.write("cpuinfo", "processor\t: 0\nmodel name\t: Intel(R) Core(TM)\n")), "")

	def test_pi_model_get_with_malformed_model_line(self) -> None:
		# NOTE: A 'Model' line without a colon used to raise 'ValueError'.
		self.assertEqual(pi_model_get(self.write("cpuinfo", "Model without a colon\n")), "")

	def test_pi_model_get_on_missing_file(self) -> None:
		self.assertEqual(pi_model_get(self.path("missing")), "")

	def test_pi_board_from_model(self) -> None:
		self.assertEqual(pi_board_from_model("Raspberry Pi 4 Model B Rev 1.5"), "Pi 4B")
		self.assertEqual(pi_board_from_model("Raspberry Pi 5 Model B Rev 1.0"), "Pi 5")
		self.assertEqual(pi_board_from_model("Raspberry Pi 3 Model B Plus Rev 1.3"), "")
		self.assertEqual(pi_board_from_model(""), "")


	def test_pi_board_get_reads_the_model_of_this_computer(self) -> None:
		with mock.patch("kiosklib.runtime.board.pi_model_get", return_value="Raspberry Pi 4 Model B Rev 1.5"):
			self.assertEqual(pi_board_get(), "Pi 4B")


class SoundCardTests(unittest.TestCase):
	"""Tests the parsers of the output from the PipeWire and PulseAudio control tools."""

	def test_unquote(self) -> None:
		self.assertEqual(unquote('"vc4-hdmi-0"'), "vc4-hdmi-0")
		self.assertEqual(unquote("bare"), "bare")
		self.assertEqual(unquote('"'), '"')
		self.assertEqual(unquote(""), "")

	def test_pulseaudio_soundcards(self) -> None:
		self.assertEqual(pulseaudio_soundcards_get(PACTL), {"hdmi1" : 51, "hdmi2" : 52, "jack" : 53, "usb" : 60})

	def test_pulseaudio_ignores_unknown_sinks(self) -> None:
		# NOTE: Any sink that KioskForge did not know about, such as a Bluetooth speaker, used to raise 'KeyError'.
		text = 'Sink #71\n\tProperties:\n\t\tdevice.nick = "JBL Flip 5"\n'
		self.assertEqual(pulseaudio_soundcards_get(text), {})

	def test_pulseaudio_empty_and_malformed_output(self) -> None:
		self.assertEqual(pulseaudio_soundcards_get(""), {})
		self.assertEqual(pulseaudio_soundcards_get("Sink #abc\n\tdevice.nick = \"vc4-hdmi-0\"\n"), {})
		self.assertEqual(pulseaudio_soundcards_get("device.nick = \"vc4-hdmi-0\"\n"), {})

	def test_wpctl_sinks(self) -> None:
		self.assertEqual(wpctl_status_parse_sinks(WPCTL), [51, 53])

	def test_wpctl_without_sinks(self) -> None:
		self.assertEqual(wpctl_status_parse_sinks("Audio\n Devices:\n"), [])

	def test_wpctl_malformed_sink(self) -> None:
		for text in ["Sinks:\n *\n", "Sinks:\n  abc. Something\n"]:
			with self.assertRaises(KioskError):
				wpctl_status_parse_sinks(text)


class SoundConfiguratorTests(unittest.TestCase):
	"""Tests the selection of the sound card and the assignment of its volume."""

	def setUp(self) -> None:
		self.logger = RecordingLogger()
		self.runner = RecordingRunner()
		self.runner.reply("pactl list sinks", Result(0, PACTL))
		# NOTE: Don't wait for the audio system to start: There isn't any.
		self.sound = SoundConfigurator(self.logger, self.runner, settle=0, retry=0)

	def test_sound_card_pick(self) -> None:
		cards = {"hdmi1" : 51, "jack" : 53}
		self.assertEqual(sound_card_pick("hdmi2", cards, ""), "hdmi2")
		self.assertEqual(sound_card_pick("auto", cards, "Pi 4B"), "jack")
		self.assertEqual(sound_card_pick("auto", cards, "Pi 5"), "hdmi1")
		self.assertEqual(sound_card_pick("auto", {"usb" : 60, "jack" : 53}, "Pi 4B"), "usb")
		# NOTE: The board does not matter when there is an USB sound card.
		self.assertEqual(sound_card_pick("auto", {"usb" : 60}, ""), "usb")
		with self.assertRaises(KioskError):
			sound_card_pick("auto", cards, "")

	def test_selects_card_and_assigns_volume(self) -> None:
		self.sound.configure("hdmi2", 80, "")
		self.assertEqual(self.runner.commands, ["pactl list sinks", "pactl set-default-sink 52", "wpctl set-volume 52 0.80"])

	def test_volume_is_a_fraction_with_two_decimals(self) -> None:
		self.sound.configure("jack", 5, "")
		self.assertEqual(self.runner.commands[-1], "wpctl set-volume 53 0.05")
		self.sound.configure("jack", 100, "")
		self.assertEqual(self.runner.commands[-1], "wpctl set-volume 53 1.00")

	def test_automatic_selection_prefers_usb(self) -> None:
		self.sound.configure("auto", 50, "Pi 4B")
		self.assertIn("pactl set-default-sink 60", self.runner.commands)

	def test_automatic_selection_without_usb_depends_on_board(self) -> None:
		text = PACTL[:PACTL.index("Sink #60")]
		for (board, sink) in [("Pi 4B", 53), ("Pi 5", 51)]:
			runner = RecordingRunner()
			runner.reply("pactl list sinks", Result(0, text))
			SoundConfigurator(self.logger, runner, settle=0, retry=0).configure("auto", 50, board)
			self.assertIn(f"pactl set-default-sink {sink}", runner.commands)

	def test_waits_until_the_audio_system_answers(self) -> None:
		self.runner.reply("pactl list sinks", Result(1, "Connection failure: Connection refused"), Result(0, ""), Result(0, PACTL))
		self.sound.configure("hdmi1", 80, "")
		self.assertEqual(len(self.runner.started("pactl list sinks")), 3)
		self.assertEqual(len(self.logger.infos), 2)

	def test_missing_sound_card_is_an_error(self) -> None:
		with self.assertRaises(KioskError) as context:
			SoundConfigurator(self.logger, self.missing_usb(), settle=0, retry=0).configure("usb", 80, "")
		self.assertIn("'usb'", context.exception.text)
		self.assertEqual(self.logger.errors, ["Unable to locate sound card: usb"])

	def missing_usb(self) -> RecordingRunner:
		runner = RecordingRunner()
		runner.reply("pactl list sinks", Result(0, PACTL[:PACTL.index("Sink #60")]))
		return runner

	def test_no_known_sound_cards_at_all_is_an_error(self) -> None:
		runner = RecordingRunner()
		runner.reply("pactl list sinks", Result(0, 'Sink #71\n\tProperties:\n\t\tdevice.nick = "JBL Flip 5"\n'))
		with self.assertRaises(KioskError) as context:
			SoundConfigurator(self.logger, runner, settle=0, retry=0).configure("hdmi1", 80, "")
		self.assertIn("Unable to detect any PulseAudio sinks", context.exception.text)
		self.assertEqual(runner.commands, ["pactl list sinks"])

	def test_failing_to_select_the_card_is_an_error(self) -> None:
		self.runner.reply("pactl set-default-sink", Result(1, "Failure: No such entity"))
		with self.assertRaises(KioskError):
			self.sound.configure("hdmi1", 80, "")
		self.assertEqual(self.runner.started("wpctl"), [])


if __name__ == "__main__":
	unittest.main()
