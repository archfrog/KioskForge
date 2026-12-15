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

# Library module that prepares an installation medium for its first boot: It modifies the kernel command line, generates the
# installer configuration, and copies KioskForge, the user's application, and the kiosk file to the medium.
#
# Notes:
#	1. The medium is assumed to be clean, with no modifications whatsoever, or to have been prepared by KioskForge before.  The
#      user can always re-flash the medium using Raspberry Pi Imager so there are no features to roll back the changes.

import os
import shutil
import zipfile

from kiosklib.config.kiosk import Kiosk
from kiosklib.core.errors import KioskError
from kiosklib.core.files import folder_zip, text_write_atomic
from kiosklib.core.paths import KIOSK, KioskPaths
from kiosklib.core.version import Version
from kiosklib.medium.cloudinit import CloudinitConfigurator, Configurator
from kiosklib.medium.kernel import KernelOptions
from kiosklib.medium.sources import forge_sources
from kiosklib.medium.target import Target

# The name of the optional folder, next to the kiosk file, that holds the user's application.
APPLICATION = "Application"

# The name of the kiosk file on the installation medium and on the kiosk itself.
KIOSK_FILE = "KioskForge.kiosk"


def target_check(target : Target) -> None:
	"""Only accept Ubuntu Server images for ARM64 for now.  Raises 'KioskError' if the target is not supported."""
	accept = True
	accept &= (target.product == "Ubuntu")
	accept &= (target.edition == "Server")
	accept &= (target.version.startswith("24.04.") or target.version.startswith("26.04"))
	accept &= (target.cpukind in ["arm64"])
	if not accept:
		raise KioskError("Only Ubuntu Server 24.04.x/26.04.x images for Raspberry Pi 4B and 5 are supported")


class MediumPreparer:
	"""Prepares the installation medium, on which 'target' was found, to forge the specified kiosk on its first boot."""

	def __init__(self, kiosk : Kiosk, target : Target, version : Version, origin : str, paths : KioskPaths = KIOSK) -> None:
		"""
			kiosk : The kiosk, which must be complete, see 'Kiosk.finalize()'.
			origin: The folder that holds the KioskForge files to copy to the medium.
		"""
		self.__kiosk = kiosk
		self.__target = target
		self.__version = version
		self.__origin = origin
		self.__paths = paths

	def kernel_configure(self) -> None:
		"""Appends options to quiet both the kernel and systemd, etc. to the kernel command line on the medium."""
		path = os.path.join(self.__target.current, "cmdline.txt")

		# NOTE: Options are assigned, not appended, so that preparing the same medium twice does not duplicate them.
		kernel_options = KernelOptions()
		kernel_options.load(path)
		#... Ask the kernel to shut up.
		kernel_options.assign("quiet")
		#... Ask the Raspberry Pi kernel to NOT display the four raspberries on the initial screen.
		kernel_options.assign("logo.nologo")
		#... Ask the kernel to only report errors, critical errors, alerts, and emergencies (messages below level 4).
		kernel_options.assign("loglevel=4")
		#... Ask systemd to shut up.
		kernel_options.assign("systemd.show_status=auto")
		# NOTE: We shouldn't have to pass a kernel parameter for the 'regulatory domain' but the 'network-config' values aren't
		# NOTE: picked up at my place in Denmark so I get the regulatory domain for Germany (DE), which is plain wrong.
		kernel_options.assign("cfg80211.ieee80211_regdom=" + self.__kiosk.wifi_country.data)
		# NOTE: I still get intermittent "Network unreachable" errors and the IPv6 stack is rumored to be unstable, so disable it.
		kernel_options.assign("ipv6.disable=1")
		# Disable USB autosuspend to stop Ubuntu from cutting power to USB devices after a certain period of time (one hour?).
		kernel_options.assign("usbcore.autosuspend=-1")
		kernel_options.save(path)

	def firmware_configure(self) -> None:
		"""If cpu_boost is false, disables the default CPU overclocking in the config.txt file."""
		if self.__kiosk.cpu_boost.data:
			return

		path = os.path.join(self.__target.basedir, "config.txt")
		with open(path, "rt", encoding="utf8") as stream:
			text = stream.read()
		text_write_atomic(path, text.replace("arm_boost=1", "arm_boost=0"), newline="\n")

	def installer_configure(self) -> None:
		"""Generates the configuration of the installer that performs the first boot of the kiosk."""
		configurator : Configurator
		match self.__target.install:
			case "cloudinit":
				configurator = CloudinitConfigurator(self.__kiosk, self.__target, self.__version, self.__paths)
			case _:
				raise KioskError(f"Unknown installer type: {self.__target.install}")
		configurator.save(self.__target.basedir)

	def sources_copy(self) -> None:
		"""Copies kiosk-booter.py and an archive of all of KioskForge to the root of the installation medium."""
		# Copy kiosk-booter.py to the target's base directory (the root of the installation medium).
		source_file = os.path.join(self.__origin, "kiosk-booter.py")
		target_file = os.path.join(self.__target.basedir, "kiosk-booter.py")
		if os.path.isfile(target_file):
			os.unlink(target_file)
		shutil.copy(source_file, target_file)

		# Compute output archive name.
		target_archive = os.path.join(self.__target.basedir, "KioskForge.zip")

		# Remove previous KioskForge archive on installation medium, if any.
		if os.path.isfile(target_archive):
			os.unlink(target_archive)

		# Zip KioskForge files to the installation medium (all source files including KioskForge.py for posterity).
		with zipfile.ZipFile(target_archive, "w", zipfile.ZIP_STORED) as archive:
			for (source, name) in forge_sources(self.__origin):
				# Add the file to the archive, which puts the archive into UTF-8 mode if non-ASCII (CP437) chars are detected.
				archive.write(source, name)

	def application_copy(self, appdir : str) -> None:
		"""Zips up the user folder, if any, on the install medium so that it can be unzipped on the Pi."""
		if not os.path.isdir(appdir):
			return

		zipname = os.path.join(self.__target.basedir, APPLICATION + ".zip")

		# Remove the archive if already created by a previous invokation of KioskForge.
		if os.path.isfile(zipname):
			os.unlink(zipname)

		# Create a UTF-8 ZIP file containing the user files as Ubuntu mounts the microSD card as ASCII and CodePage 437,
		# which ruins all non-ASCII characters, which again can make the user app fail or render incorrect file names...
		# NOTE: This is only necessary if foreign characters (non-ASCII characters) are present, but we do it always.
		# NOTE: Dot files/hidden files are ignored.
		if folder_zip(appdir, zipname, zipfile.ZIP_STORED) == 0:
			os.unlink(zipname)
			raise KioskError("Application folder is empty: " + appdir)

	def kiosk_save(self) -> None:
		"""Writes the kiosk configuration to the root of the installation medium."""
		self.__kiosk.save(os.path.join(self.__target.basedir, KIOSK_FILE))

	def prepare(self, appdir : str) -> None:
		"""Performs all of the steps above.  'appdir' is the folder that holds the user's application, if any."""
		# Append options to quiet both the kernel and systemd.
		self.kernel_configure()

		# If cpu_boost is false, disable the default CPU overclocking in the config.txt file.
		self.firmware_configure()

		# Create installer configurator instance and ask it to generate the appropriate installer configuration.
		self.installer_configure()

		# Copy kiosk-booter.py and all of KioskForge to the installation medium.
		self.sources_copy()

		# Zip up the user folder, if any, on the install medium so that it can be unzipped on the Pi to preserve UTF-8 file names.
		self.application_copy(appdir)

		# Write the updated kiosk configuration to the root of the installation medium.
		self.kiosk_save()
