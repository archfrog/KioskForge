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

# Library module with everything related to the sound cards of the kiosk: Parsers for the output of the PulseAudio ('pactl') and
# PipeWire ('wpctl') control tools and the code that selects the sound card and assigns its volume.

# Import Python v3.x's type hints as these are used extensively in order to allow MyPy to perform static checks on the code.
from typing import Dict, List

import time

from kiosklib.core.errors import KioskError
from kiosklib.core.invoke import Result, Runner
from kiosklib.core.logger import Logger

# Maps PipeWire 'nick names' to KioskForge sound card names (the HDMI sound cards are named the same on Pi4B and Pi5).
SOUND_CARD_NICKS = {
	"vc4-hdmi-0"         : "hdmi1",
	"vc4-hdmi-1"         : "hdmi2",
	"bcm2835 Headphones" : "jack"
}


def unquote(value : str) -> str:
	"""Removes the double quotes, if any, that surround a value."""
	value = value.strip()
	if len(value) >= 2 and value[0] == '"' and value[-1] == '"':
		return value[1:-1]
	return value


def pulseaudio_soundcards_get(value : str) -> Dict[str, int]:
	"""
		Returns a dictionary that maps the KioskForge device (hdmi1, hdmi2, jack, or usb) name to a PipeWire sink.

		NOTE:
			The output of 'wpctl' (PipeWire's control tool) does not provide enough info to select the card so we use
			'pactl' (PulseAudio's control tool) instead for identifying the sound card to set as default.

		Sinks that KioskForge does not know about (Bluetooth loudspeakers, virtual sinks, and so on) are ignored.
	"""
	result = {}

	lines = value.split("\n")
	tag = 0
	for line in lines:
		# Strip leading and trailing whitespace.
		line = line.strip()

		# Extract the few pieces of information that we need.
		if line[:6] == "Sink #":
			try:
				tag = int(line[6:])
			except ValueError:
				tag = 0
		elif line.startswith("alsa.driver_name = ") and tag != 0:
			# Use the alsa.driver_name to identify USB cards if and only if the driver_name is equal to "snd_usb_audio".
			name = unquote(line[19:])
			if name == "snd_usb_audio":
				result["usb"] = tag
				tag = 0
		elif line.startswith("device.nick = ") and tag != 0:
			# If no other device identifier has been picked, map the device.nick name to a KioskForge sound card name.
			card = SOUND_CARD_NICKS.get(unquote(line[14:]))
			if card:
				result[card] = tag
				tag = 0

	return result


def wpctl_status_parse_sinks(value : str) -> List[int]:
	# Strip out lame UTF-8 graphics characters by converting to ASCII and back to UTF-8 (while ignoring non-ASCII characters).
	value = value.encode("ascii", "ignore").decode("utf-8")

	found = False
	sinks = []
	lines = value.split('\n')
	for line in lines:
		# Strip leading and trailing whitespace, and then split the line into individual tokens.
		line = line.strip()
		tokens = line.split()

		# Execute a tiny two-state state machine.
		if not found:
			# Any line up to and including the 'Sinks:' header.
			if len(tokens) > 0 and tokens[0] == "Sinks:":
				found = True
		else:
			# Just after the 'Sinks:' header.

			# If at the end of the list of sinks, simply exit the 'for' loop as we're done.
			if len(line) == 0:
				break

			# Discard optional "Default sink" indicator (an asterisk).
			if len(tokens) > 0 and tokens[0] == "*":
				del tokens[0]

			# If there only was an asterisk, something's definitely off, give up.
			if len(tokens) == 0:
				raise KioskError("Unknown syntax of 'wpctl status' command")

			# Convert the sink id into a number by stripping the trailing dot and appending it to 'sinks'.
			try:
				sinks.append(int(tokens[0].replace('.', '')))
			except ValueError as that:
				raise KioskError(f"Unknown syntax of 'wpctl status' command: {line}") from that

	return sinks


def sound_card_pick(wanted : str, sound_cards : Dict[str, int], board : str) -> str:
	"""
		Returns the sound card to use: 'wanted' itself unless it is 'auto', which means 'pick the best one for this board'.

		The value 'auto' chooses 'usb' then 'jack' for Pi 4B and 'usb' then 'hdmi1' for Pi 5.
	"""
	if wanted != "auto":
		return wanted

	# Check if there is an USB sound card.  If so, prefer it.
	if sound_cards.get("usb", 0):
		return "usb"

	# If no USB sound card, use 'jack' on Pi4B and 'hdmi1' on Pi5.
	match board:
		case "Pi 4B":
			return "jack"
		case "Pi 5":
			return "hdmi1"
		case _:
			raise KioskError("Unable to detect model of Raspberry Pi")


class SoundConfigurator:
	"""Selects the sound card of the kiosk and assigns its volume.  Must be run as the kiosk user, not as root."""

	def __init__(self, logger : Logger, runner : Runner, settle : float = 5.0, retry : float = 3.0) -> None:
		"""
			settle: The number of seconds to wait for the audio system to start before it is queried.
			retry : The number of seconds to wait between each attempt to query the audio system.
		"""
		self.__logger = logger
		self.__runner = runner
		self.__settle = settle
		self.__retry = retry

	def sound_cards(self) -> Dict[str, int]:
		"""Waits for the audio system to start and then returns its sound cards, see 'pulseaudio_soundcards_get()'."""
		# Grab PulseAudio control (pactl) output, keep repeating until we succeed.
		# NOTE: Welcome to systemd...  The PulseAudio server is NOT up when the condition 'After=pipewire.target' is true.
		# NOTE: So we use 1970ish style code, where a little delay is inserted in the code, just to make the turd pretty.
		time.sleep(self.__settle)

		# Loop over calling 'pactl list sinks' until we get meaningful results.
		# NOTE: If the 'time.sleep()' above is not present, we simply get an empty list of sinks.  Hooray for systemd!
		# NOTE: The next line is redundant but MyPy doesn't detect that 'result' is always assigned.
		result = Result()
		while True:
			result = self.__runner.run("pactl list sinks")
			if result.status == 0 and result.output.strip() != "":
				break
			self.__logger.write(f"Waiting {self.__retry:g} seconds for 'pactl' to be ready for commands.")
			time.sleep(self.__retry)

		# Grab the list of active sinks (typically only one) from the 'pactl list sinks' output.
		return pulseaudio_soundcards_get(result.output)

	def configure(self, card : str, level : int, board : str) -> None:
		"""
			Makes 'card' (hdmi1, hdmi2, jack, usb, or auto) the default sound card and assigns its volume ('level' percent).

			NOTE: I spent half a night trying out different solutions and none of them worked when done in 'KioskConfig.py',
			NOTE: so I finally resigned to accepting that 'wpctl' decides how I structure my scripts and put the code here.
			NOTE: The attempts involved using 'sudo' and lowering privileges to that of the user, none of them worked.
		"""
		sound_cards = self.sound_cards()

		# Make sure we have at least one sink to set the volume of.
		if len(sound_cards) == 0:
			raise KioskError("Unable to detect any PulseAudio sinks")

		# If the sound card is set to 'auto', choose 'usb' then 'jack' for Pi 4B and 'usb' then 'hdmi1' for Pi 5.
		wanted_card = sound_card_pick(card, sound_cards, board)

		wanted_id = sound_cards.get(wanted_card, 0)
		if not wanted_id:
			self.__logger.error("Unable to locate sound card: " + wanted_card)
			raise KioskError(f"Configuration of sound card '{wanted_card}' failed")

		# Select the default sink.
		self.__runner.run_safe(f"pactl set-default-sink {wanted_id}")

		# Set the audio level of the selected sink to the user-specified percentage on a logarithmic scale.
		self.__runner.run_safe(f"wpctl set-volume {wanted_id} {level / 100.0:.2f}")
