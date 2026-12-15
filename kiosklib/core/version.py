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

import sys

PRODUCT = "KioskForge"
VERSION = "1.14"
COMPANY = "The KioskForge Team"
CONTACT = "contact@kioskforge.org"
WEBSITE = "https://kioskforge.org"

class Version:
	"""A simple wrapper around everything related to version information about the running script."""

	def __init__(self, basename : str) -> None:
		self.__product = PRODUCT
		self.__version = VERSION
		self.__company = COMPANY
		self.__contact = CONTACT
		self.__website = WEBSITE
		# NOTE: The scripts are '.py' files unless they have been made into a Windows program by PyInstaller.
		self.__project = basename
		self.__program = basename + (".exe" if getattr(sys, "frozen", False) else ".py")

	@property
	def product(self) -> str:
		return self.__product

	@property
	def project(self) -> str:
		return self.__project

	@property
	def program(self) -> str:
		return self.__program

	@property
	def version(self) -> str:
		return self.__version

	@property
	def company(self) -> str:
		return self.__company

	@property
	def contact(self) -> str:
		return self.__contact

	@property
	def website(self) -> str:
		return self.__website

	def banner(self) -> str:
		result = f"{self.product}"
		if self.project != self.product:
			result += f".{self.project}"

		result += f" v{self.version} - {self.website}"

		if self.contact:
			result += f" - {self.contact}"

		result += "\n"
		# NOTE: BSD-style licenses do NOT require an "All rights reserved." phrase.
		result += f"Copyright © 2024-2026 {self.company}."

		return result
