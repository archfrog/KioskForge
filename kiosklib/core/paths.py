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

# Library module that knows the name of the kiosk user and where everything is found on the kiosk.
#
# NOTE: These are paths on the KIOSK, which runs Linux, so they are always made with forward slashes: Some of them are written
# NOTE: to the installation medium by 'KioskForge.py' while it runs on Windows.

import posixpath


class KioskPaths:
	"""The user that runs the kiosk and the files and folders that KioskForge uses in the home folder of that user."""

	def __init__(self, user : str = "kiosk", home : str = "") -> None:
		self.__user = user
		self.__home = home or "/home/" + user

	@property
	def user(self) -> str:
		"""The name of the user that runs the kiosk."""
		return self.__user

	@property
	def group(self) -> str:
		"""The name of the primary group of the kiosk user (always the same as the name of the user)."""
		return self.__user

	@property
	def owner(self) -> str:
		"""The 'user:group' string used with the 'chown' command."""
		return self.__user + ":" + self.group

	@property
	def home(self) -> str:
		"""The home folder of the kiosk user."""
		return self.__home

	def join(self, *names : str) -> str:
		"""Returns the path of an item in the home folder."""
		return posixpath.join(self.__home, *names)

	@property
	def forge(self) -> str:
		"""The folder that KioskForge itself is installed in."""
		return self.join("KioskForge")

	def script(self, name : str) -> str:
		"""Returns the path of one of the KioskForge scripts, for instance 'KioskStart.py'."""
		return posixpath.join(self.forge, name)

	@property
	def kiosk_file(self) -> str:
		"""The kiosk file, which is installed next to the scripts."""
		return self.script("KioskForge.kiosk")

	@property
	def application(self) -> str:
		"""The folder that the user's application, if any, is installed in."""
		return self.join("Application")

	@property
	def signals(self) -> str:
		"""The folder that holds the signals (flag files) that the scripts use to communicate with each other."""
		return self.join(".signals")

	def signal(self, name : str) -> str:
		"""Returns the path of an item in the signals folder."""
		return posixpath.join(self.signals, name)

	@property
	def startx_log(self) -> str:
		"""The file that receives the output of X11 (startx)."""
		return self.join(".startx.log")

	@property
	def xsession_errors(self) -> str:
		"""The file that X11 clients write their errors to."""
		return self.join(".xsession-errors")


# The one and only kiosk layout that KioskForge creates.
KIOSK = KioskPaths()
