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
#
# The main driver script for configuring and preparing a Linux installation medium for forging a kiosk from scratch.
#
# The script itself only parses the command line and talks to the user.  The actual work is done by 'kiosklib':
#
#	kiosklib.config		The options of a kiosk and the reading and writing of kiosk files.
#	kiosklib.medium		The recognition and the preparation of the installation medium.

# Import Python v3.x's type hints as these are used extensively in order to allow MyPy to perform static checks on the code.
from typing import List, Tuple

import glob
import os
import platform
import sys

from kiosklib.config.kiosk import Kiosk
from kiosklib.core.driver import KioskDriver
from kiosklib.core.errors import CommandError, KioskError, UnassignedFieldError
from kiosklib.core.logger import Logger
from kiosklib.medium.prepare import APPLICATION, MediumPreparer, target_check
from kiosklib.medium.target import RECOGNIZERS, Target, TargetLocator

SYNTAX = """
There are four variants of the 'KioskForge' command:

1. "KioskForge.py" "create" kiosk-file
Creates a new kiosk file with the name given as the first argument.

2. "KioskForge.py" "prepare" kiosk-file [target-location]
Prepares the specified location or an auto-detected installation medium to forge a kiosk.

3. "KioskForge.py" "upgrade" kiosk-file-or-folder
Upgrades a single kiosk file or all kiosk files in a folder tree to the current version.

4. "KioskForge.py" "verify" kiosk-file-or-folder
Verifies that a single kiosk file or all kiosk files in a folder tree are valid.
""".strip()


class KioskForge(KioskDriver):
	"""This class contains the 'KioskForge' code, which prepares a boot image for running 'KioskSetup' on a kiosk machine."""

	def create(self, filename : str) -> None:
		print(f"Creating kiosk: {filename}")
		print()

		# Create the new kiosk using the default value for each fields.
		kiosk = Kiosk(self.version)

		# Check that the output does not already exist.
		if os.path.exists(filename):
			raise KioskError(f"Kiosk file already exists: {filename}")

		# Write the new kiosk.
		kiosk.save(filename)

		print("Kiosk created successfully.")

	def target_find(self, location : str) -> Target:
		"""Checks the optional location or automatically attempts to identify an installation medium."""
		if location:
			for recognizer in RECOGNIZERS:
				target = recognizer.recognize(location)
				if target:
					return target
			raise KioskError("No valid installation medium found at path: " + location)

		# Identify the kind and path of the kiosk machine image.
		targets = TargetLocator().wait()
		if len(targets) > 1:
			raise KioskError("More than one installation medium detected - please remove all but one")
		return targets[0]

	def prepare(self, logger : Logger, origin : str, filename : str, location : str) -> None:
		print(f"Preparing kiosk: {filename}")
		print()

		# Load the kiosk.
		kiosk = Kiosk(self.version)
		kiosk.load_safe(logger, filename)

		# Assign a host name, if none, hash the passwords, and drop the private SSH key, which the kiosk does not need.
		# NOTE: These changes are only saved to the installation medium!
		kiosk.finalize()

		# Check the optional location or automatically attempt to identify an installation medium.
		target = self.target_find(location)

		# Report the kind of image that was discovered (we only support Pis, so don't report {target.kind}).
		print(
			f"Discovered {target.product} {target.edition} {target.version}" +
			f" ({target.cpukind.upper()}) installation medium at {target.basedir}"
		)
		print()

		# Only accept Ubuntu Server images for ARM64 for now.
		target_check(target)

		# Compute location of Application folder, if any.
		appdir = os.path.join(os.path.dirname(os.path.abspath(filename)), APPLICATION)

		# Display a synopsis of the selected kiosk, incuding the comment, hostname, and possibly more.
		print("*** Summary (some fields intentionally left out):")
		print()
		print(f"    Comment      : {kiosk.comment.data}")
		print(f"    Type         : {kiosk.type.data}")
		print(f"    Command      : {kiosk.command.data}")
		print(f"    Mouse        : {kiosk.mouse.data}")
		print(f"    Host name    : {kiosk.hostname.data}")
		print(f"    Time zone    : {kiosk.timezone.data}")
		print(f"    Keyboard     : {kiosk.keyboard.data}")
		print(f"    Locale       : {kiosk.locale.data}")
		print(f"    Sound card   : {kiosk.sound_card.data}")
		print(f"    Wi-Fi name   : {kiosk.wifi_name.data}")
		print(f"    Wi-Fi country: {kiosk.wifi_country.data}")
		print(f"    Upgrade time : {kiosk.upgrade_time.data}")
		print(f"    Poweroff time: {kiosk.poweroff_time.data}")
		print(f"    Rotation     : {kiosk.screen_rotation.data}")
		print(f"    Application  : {'Present' if os.path.isdir(appdir) else 'Not present'}")
		print()

		print("*** Press ENTER to prepare kiosk installation image or Ctrl-C to abort")
		input()

		print("Preparing kiosk image for first boot.")
		print()

		# Modify the kernel command line, generate the installer configuration, and copy everything to the medium.
		MediumPreparer(kiosk, target, self.version, origin).prepare(appdir)

		# Report success to the log.
		match platform.system():
			case "Windows":
				action = "eject " + target.basedir[:2]
			case "Linux":
				action = "unmount " + target.basedir
			case _:
				action = "eject " + target.basedir
		print(f"Please {action} safely before removing the medium.")
		print()

		print("Kiosk prepared successfully.")

	def upgrade(self, logger : Logger, filename : str) -> None:
		print(f"Upgrading kiosk: {filename}")
		print()

		# Create a kiosk to load the kiosk to be upgraded into.
		kiosk = Kiosk(self.version)

		# Load the kiosk and get the list of errors detected.
		try:
			errors = kiosk.load_list(filename)
		except OSError as that:
			raise KioskError(f"Unable to read file '{filename}': {that.strerror or that}") from that

		# Separate out the options that the file never assigns: These are irrelevant when upgrading a kiosk as an old kiosk
		# file cannot possibly assign the options, which have been added to KioskForge since the kiosk file was made.
		missing = []
		invalid = []
		for error in errors:
			if isinstance(error, UnassignedFieldError):
				missing.append(error.field)
			else:
				invalid.append(error)
		del errors

		# If there are errors left, report them and abort the upgrade process.
		if invalid:
			for error in invalid:
				logger.error(str(error))
			print()
			raise KioskError(f"{len(invalid)} error(s) detected while reading file '{filename}'")

		# Let the user know which options are new so that he or she can review their default values.
		for name in missing:
			print(f"NOTE: Added new option '{name}' with its default value: {kiosk.field(name).text}")
		if missing:
			print()

		# Save the new, upgraded kiosk.
		kiosk.save(filename)

		print("Kiosk upgraded successfully.")

	def verify(self, logger : Logger, filename : str) -> None:
		print(f"Verifying kiosk: {filename}")
		print()

		# Create a kiosk to be loaded (which implicitly verifies the kiosk).
		kiosk = Kiosk(self.version)
		kiosk.load_safe(logger, filename)
		print("Kiosk verified successfully.")

	@staticmethod
	def kiosk_files(filename : str) -> List[str]:
		"""Returns the list of files to process: If input is a file, only that file, else all .kiosk files in the folder tree."""
		if os.path.isfile(filename):
			return [filename]

		if os.path.isdir(filename):
			return sorted(glob.glob(os.path.join(glob.escape(filename), "**", "*.kiosk"), recursive=True))

		raise KioskError("Invalid kiosk file specified: " + filename)

	@staticmethod
	def arguments_parse(arguments : List[str]) -> Tuple[str, str, str]:
		"""Parses the command-line arguments and returns (command, kiosk file or folder, location of installation medium)."""
		match len(arguments):
			case 1:
				raise KioskError("Missing kiosk-file argument")
			case 2:
				return (arguments[0], arguments[1], "")
			case 3:
				if arguments[0] != "prepare":
					raise KioskError("Extraneous argument: " + arguments[2])
				return (arguments[0], arguments[1], os.path.realpath(arguments[2]))
			case _:
				raise CommandError(SYNTAX)

	def _main(self, logger : Logger, origin : str, arguments : List[str]) -> None:
		# Output copyright information, etc.
		print(self.version.banner())
		print()

		# Parse command-line arguments.
		(command, filename, location) = self.arguments_parse(arguments)

		# Forge, create, check, or upgrade the specified kiosk.
		match command:
			case "create":
				self.create(filename)
			case "prepare":
				self.prepare(logger, origin, filename, location)
			case "upgrade" | "verify":
				# Process each file while aborting on the first exception.
				first = True
				for file in self.kiosk_files(filename):
					if not first:
						print("*" * 79)
					first = False

					if command == "upgrade":
						self.upgrade(logger, file)
					else:
						self.verify(logger, file)
			case _:
				raise KioskError(f"Invalid command specified: {command}")


if __name__ == "__main__":
	sys.exit(KioskForge().main(sys.argv))
