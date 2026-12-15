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
# This script prepares a ZIP archive with various redacted kiosk and log files that can be sent off to the KioskForge authors.
#
# NOTE: The script must be run from the home folder of the kiosk user.

import os
import posixpath
import sys
import zipfile

from kiosklib.core.errors import KioskError
from kiosklib.core.logger import Logger
from kiosklib.runtime.kioskscript import KioskScript

# The options whose values are replaced with the string "REDACTED" in the copy of the kiosk file that is included in the archive.
SENSITIVE_OPTIONS = ["comment", "user_code", "ssh_key_public", "ssh_key_private", "wifi_code", "wifi_name"]


def strip_path_and_unhide(path : str) -> str:
	"""Strips the path and removes any leading dots from the specified path."""
	return os.path.basename(path).lstrip('.')


class KioskReport(KioskScript):
	"""This class contains the 'KioskReport' code, which prepares a ZIP file containing various logs useful for debugging."""

	def _banner(self, logger : Logger) -> None:
		# Output copyright information, etc.
		print(self.version.banner())
		print()

	def _home_relative(self, path : str) -> str:
		"""Returns a path in the home folder of the kiosk user relative to that folder (which is the current folder)."""
		return posixpath.relpath(path, self.paths.home)

	def _run(self, logger : Logger, origin : str) -> None:
		# Check that we're running on a KioskForge kiosk machine.
		forge = self._home_relative(self.paths.forge)
		if not os.path.isdir(forge) or not os.path.isfile(self._home_relative(self.paths.kiosk_file)):
			raise KioskError("This script can only be run on a KioskForge kiosk machine")

		# Create list of files that we want to include in the ZIP archive.
		include = [
			self._home_relative(self.paths.xsession_errors),
			self._home_relative(self.paths.startx_log),
			".local/share/xorg/Xorg.0.log"
		]

		# Create the list of files to be removed before the script exits.
		cleanup = []

		# Use try-finally to delete the files that need to be removed.
		try:
			# Load the configuration, so that we can redact the sensitive/irrelevant information out of it.
			filename = "Kiosk.kiosk"

			# Load the kiosk and throw an exception on failure.
			kiosk = self.kiosk_load(logger, origin)

			# Replace the value of all sensitive fields with the string "REDACTED".
			kiosk.redact(SENSITIVE_OPTIONS)

			cleanup.append(filename)
			kiosk.save(filename)
			include.append(filename)
			del filename

			# Create journalctl-kiosk-events.log by extracting kiosk-related information from journalctl.
			filename = "journalctl-kiosk-events.log"
			# NOTE: journalctl's -g and -u options are next to useless as we want everything related to
			# NOTE: KioskForge and its sibling scripts, not just everything relating to the systemd unit.
			# NOTE: The -g (grep) option only returns a subset of the syslog entries we want to save.
			# NOTE: The system log may be gigabytes in size so it is processed one line at a time, never loaded into memory.
			cleanup.append(filename)
			try:
				with open(filename, "wt", encoding="utf-8") as stream:
					for line in self.runner.lines(["journalctl", "--no-pager", "-o", "short-iso"]):
						#... Filter out irrelevant lines.
						if "Kiosk" in line:
							stream.write(line + "\n")
			except KioskError as that:
				raise KioskError("Unable to query system log for kiosk-related events") from that
			include.append(filename)
			del filename

			# Create systemd list of units, and their statuses, in case one or more units are failing.
			filename = "systemctl-list-units.txt"
			result = self.runner.run("systemctl list-units")
			if result.status != 0:
				raise KioskError("Unable to query systemctl for list of units and their statuses")
			cleanup.append(filename)
			with open(filename, "wt", encoding="utf-8") as stream:
				stream.write(result.output)
			include.append(filename)
			del filename
			del result

			# Discard non-existent files from the list of files to ZIP.
			include = list(filter(os.path.isfile, include))

			# Zip up the existing files.
			filename = "kiosklogs.zip"
			print(f"Creating archive: {filename}")
			with zipfile.ZipFile(filename, "w", zipfile.ZIP_DEFLATED) as archive:
				for file in include:
					name = strip_path_and_unhide(file)
					print(f"... Adding: {file} as {name}")
					archive.write(file, name)
			print()
			del filename

			# Report success.
			print("Kiosk log archive created successfully - please attach it to your bug report.")
		finally:
			# Remove temporary files not of any use to the kiosk itself.
			for file in cleanup:
				if os.path.isfile(file):
					os.unlink(file)

if __name__ == "__main__":
	sys.exit(KioskReport().main(sys.argv))
