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

# Library module that recognizes kiosk installation media: The 'Target' class describes the operating system found on a medium,
# the recognizers identify the operating system, and 'TargetLocator' searches the computer for installation media.

# Import Python v3.x's type hints as these are used extensively in order to allow MyPy to perform static checks on the code.
from typing import Callable, List, Optional

import abc
import copy
import hashlib
import os
import platform
import sys
import time

from kiosklib.core.errors import KioskError
from kiosklib.medium.mounts import medium_mount_points


class Target:
	"""Simple class that encapsulates all information about the target system."""

	def __init__(self, kind : str, product : str, edition : str, version : str, cpukind : str, install : str) -> None:
		# Check arguments (mostly for the sake of documenting the valid values).
		if install != "cloudinit":
			raise ValueError("Argument 'install' must be 'cloudinit'")

		# Initialize instance.
		self.__kind = kind
		self.__basedir = ""
		self.__current = ""
		self.__product = product
		self.__edition = edition
		self.__version = version
		self.__cpukind = cpukind
		self.__install = install

	@property
	def basedir(self) -> str:
		"""The root folder of the installation medium."""
		return self.__basedir

	@basedir.setter
	def basedir(self, value : str) -> None:
		if self.__basedir:
			raise ValueError(".basedir already set")
		self.__basedir = value

	@property
	def cpukind(self) -> str:
		return self.__cpukind

	@property
	def current(self) -> str:
		"""The folder, on the installation medium, that holds the kernel and its command line ('cmdline.txt')."""
		return self.__current

	@current.setter
	def current(self, value : str) -> None:
		if self.__current:
			raise ValueError(".current already set")
		self.__current = value

	@property
	def edition(self) -> str:
		return self.__edition

	@property
	def install(self) -> str:
		return self.__install

	@property
	def kind(self) -> str:
		return self.__kind

	@property
	def product(self) -> str:
		return self.__product

	@property
	def version(self) -> str:
		return self.__version


def file_sha512(path : str) -> str:
	"""Returns the SHA512 sum of a file, which is read in small blocks as 'initrd.img' is far too big to keep in memory."""
	with open(path, "rb") as stream:
		return hashlib.file_digest(stream, "sha512").hexdigest()


class Recognizer(abc.ABC):
	"""Simple base class that defines the layout of a recognizer that identifiers one or more target Linux distributions."""

	@abc.abstractmethod
	def recognize(self, path : str) -> Optional[Target]:
		"""Returns the target system found in the specified folder or None if the folder isn't a known installation medium."""
		raise NotImplementedError("Abstract method called")


# SHA512 sums of 'initrd.img' on the installation medium: These are used to detect the version; to accept or reject it.
SHA512_UBUNTU_DESKTOP_24_04_1_ARM64 = 'ce3eb9b96c3e458380f4cfd731b2dc2ff655bdf837cad00c2396ddbcded64dbc1d20510c22bf211498ad788c8c81ba3ea04c9e33d8cf82538be0b1c4133b2622'
SHA512_UBUNTU_SERVER__24_04_1_ARM64 = '1d6c8d010c34f909f062533347c91f28444efa6e06cd55d0bdb39929487d17a8be4cb36588a9cbfe0122ad72fee72086d78cbdda6d036a8877e2c9841658d4ca'
SHA512_UBUNTU_DESKTOP_24_04_2_ARM64 = '32825b5b770f94996f05a9f2fa95e8f7670944de5990a258d10d95c5bd0062123a707d8b943d23e7b0d54e8c3ff8440b0fd7ebbb8dc42bc20da8a77b3f3f6408'
SHA512_UBUNTU_SERVER__24_04_2_ARM64 = '5c62b93b8d19e8d7ac23aa9759a23893af5dd1ab5f80e4fb71f7b4fd3ddd0f84f7c82f9342ea4c9fdba2c350765c2c83eaaa6dcaac236f9a13f6644386e6a1d2'
SHA512_UBUNTU_DESKTOP_24_04_3_ARM64 = '91448b069c7f8a6ca01fd36495e39b942ed64ba8ea6293ec0effa4e0792bd39476d7a95429109469c80cba18139657a3f2f5cc152b846460dafec80738abb475'
SHA512_UBUNTU_SERVER__24_04_3_ARM64 = '34a9bbbc07b05c749025b7dee2199c6df5acc9461d7cbfdae6d81f88ad42a54dc40361f0f548b8609bbaa46f29b12254ee8242856377e8cc998a34b92375e1a3'
SHA512_UBUNTU_DESKTOP_24_04_4_ARM64 = '8a3c23f47bbe795980af07e36bc89c3ecdfa0b781d823921b40df19b99d5065a42ad40b8e9811201563a7f8aad2b509e830fbd436f4dca682f48f94044891e84'
SHA512_UBUNTU_SERVER__24_04_4_ARM64 = 'd7bed3552d99b0dc9c53cac8984b33c0513b7386442f17ce637d9467b522ab921d18d4bcb3cb6819bf8f6c9243150587fc9f9374ef444994b9a3f6542b1f011c'
SHA512_UBUNTU_DESKTOP_24_04_5_ARM64 = '1efa655e295bf86d296dcaa72533dd9d537bd87f25abdea6e8ef9920cfa7fe91d05b1179863bd430dcb1d1fcb6e42a39975d302d893913aabe4fa56da5dd7a31'
SHA512_UBUNTU_SERVER__24_04_5_ARM64 = '69380710c6ff55319097255a930960479fe637119bf726d7cb228e6d41d276bf5c41c07fa760ede8a2792c36e0bc00e1355454a1b4af46846562861e3b242b31'
SHA512_UBUNTU_DESKTOP_25_04_0_ARM64 = 'fa8750e5f71adc4d0cff50c985e499d7dc0ce18132489a52d4c3df9d0c321100d5b1d93c5804dd9c88986e2a8e67cbd413d325576081f3d2b20046987bb26b63'
SHA512_UBUNTU_SERVER__25_04_0_ARM64 = 'ef1f10d7cc59d8761490b0e0f3be0882d4781870e920d66f0b7ae440a940bf19fa689cc16ee06a0c81b5333b7ecc65fdb4137e050db1133a77fd117c03034157'
SHA512_UBUNTU_DESKTOP_26_04_0_ARM64 = 'dfee0c02ed5cabcf21008adf264e94d3e5ed2fa329329bd8447bb485c7911e4bd9ebbd5908218d91b7893b6e81d7f370679c3394165ba5c9c00432daa6889e0f'
SHA512_UBUNTU_SERVER__26_04_0_ARM64 = '27fce561e85c9ebc12b69692b421754f9b9b4232b14a490d3c80d443db168ca4801c9651703e8f8fe05dd972059eeb9d6968c43cd5ae59cf94abf8ce12326010'
SHA512_UBUNTU_DESKTOP_26_04_1_ARM64 = 'a9d0b80640bb52ea2ce77f2feb09bc00d27f1feccaf5aa642c983fd989248a26987f56b8917ea6ad606645a8c3a6bb868813d8ac43affff16ff3a32e2a414e80'
SHA512_UBUNTU_SERVER__26_04_1_ARM64 = '278bc3b1219e0b2facbc6618d9aca2d86ab75f3edb3829962d4b6b04f5940d860dde63e44b0937da07cdc61cce92c118f37400003a28974994eb1fd5fa6ddb7e'

PI_OPERATING_SYSTEMS = {
	SHA512_UBUNTU_DESKTOP_24_04_1_ARM64 : Target("PI", "Ubuntu", "Desktop", "24.04.1", "arm64", "cloudinit"),
	SHA512_UBUNTU_SERVER__24_04_1_ARM64 : Target("PI", "Ubuntu", "Server",  "24.04.1", "arm64", "cloudinit"),
	SHA512_UBUNTU_DESKTOP_24_04_2_ARM64 : Target("PI", "Ubuntu", "Desktop", "24.04.2", "arm64", "cloudinit"),
	SHA512_UBUNTU_SERVER__24_04_2_ARM64 : Target("PI", "Ubuntu", "Server",  "24.04.2", "arm64", "cloudinit"),
	SHA512_UBUNTU_DESKTOP_24_04_3_ARM64 : Target("PI", "Ubuntu", "Desktop", "24.04.3", "arm64", "cloudinit"),
	SHA512_UBUNTU_SERVER__24_04_3_ARM64 : Target("PI", "Ubuntu", "Server",  "24.04.3", "arm64", "cloudinit"),
	SHA512_UBUNTU_DESKTOP_24_04_4_ARM64 : Target("PI", "Ubuntu", "Desktop", "24.04.4", "arm64", "cloudinit"),
	SHA512_UBUNTU_SERVER__24_04_4_ARM64 : Target("PI", "Ubuntu", "Server",  "24.04.4", "arm64", "cloudinit"),
	SHA512_UBUNTU_DESKTOP_24_04_5_ARM64 : Target("PI", "Ubuntu", "Desktop", "24.04.5", "arm64", "cloudinit"),
	SHA512_UBUNTU_SERVER__24_04_5_ARM64 : Target("PI", "Ubuntu", "Server",  "24.04.5", "arm64", "cloudinit"),
	SHA512_UBUNTU_DESKTOP_25_04_0_ARM64 : Target("PI", "Ubuntu", "Desktop", "25.04",   "arm64", "cloudinit"),
	SHA512_UBUNTU_SERVER__25_04_0_ARM64 : Target("PI", "Ubuntu", "Server",  "25.04",   "arm64", "cloudinit"),
	SHA512_UBUNTU_DESKTOP_26_04_0_ARM64 : Target("PI", "Ubuntu", "Desktop", "26.04",   "arm64", "cloudinit"),
	SHA512_UBUNTU_SERVER__26_04_0_ARM64 : Target("PI", "Ubuntu", "Server",  "26.04",   "arm64", "cloudinit"),
	SHA512_UBUNTU_DESKTOP_26_04_1_ARM64 : Target("PI", "Ubuntu", "Desktop", "26.04.1", "arm64", "cloudinit"),
	SHA512_UBUNTU_SERVER__26_04_1_ARM64 : Target("PI", "Ubuntu", "Server",  "26.04.1", "arm64", "cloudinit"),
}


class PiRecognizer(Recognizer):
	"""Derived class that recognizes some Ubuntu Desktop/Server releases on a Raspberry Pi 4B installation medium."""

	def recognize(self, path : str) -> Optional[Target]:
		for base in [path, os.path.join(path, "current")]:
			initrd = os.path.join(base, "initrd.img")
			if not os.path.isfile(initrd):
				continue

			# NOTE: An unreadable file (a card reader without a card, for instance) simply isn't an installation medium.
			try:
				sha512 = file_sha512(initrd)
			except OSError:
				return None

			# If unable to recognize the SHA512 sum of the 'initrd.img' file, refuse to recognize this installation medium.
			known = PI_OPERATING_SYSTEMS.get(sha512)
			if not known:
				return None

			target = copy.copy(known)
			target.basedir = path
			target.current = base
			return target

		return None


# List of systems that can be recognized and thus are supported.
RECOGNIZERS : List[Recognizer] = [
	PiRecognizer()
]


def medium_locations() -> List[str]:
	"""Returns the drives (Windows) or mount points (Linux) that may hold an installation medium."""
	if sys.platform == "win32":
		return os.listdrives()

	if sys.platform == "linux":
		# The mount points of all FAT file systems except those of the system itself (/boot/efi, etc.).
		return medium_mount_points()

	raise KioskError(
		f"Auto-detection of the installation medium is not supported on {platform.system()}: Please specify its location"
	)


class TargetLocator:
	"""Scans this computer for installation media and waits for the user to insert one if none can be found."""

	def __init__(
		self,
		recognizers : Optional[List[Recognizer]] = None,
		locations : Callable[[], List[str]] = medium_locations,
		attempts : int = 60,
		delay : float = 1.0
	) -> None:
		self.__recognizers = RECOGNIZERS if recognizers is None else recognizers
		self.__locations = locations
		self.__attempts = attempts
		self.__delay = delay

	def scan(self) -> List[Target]:
		"""Checks each mount point/Windows drive for a recognizable installation medium."""
		targets : List[Target] = []
		for location in self.__locations():
			for recognizer in self.__recognizers:
				target = recognizer.recognize(location)
				if target:
					targets.append(target)
		return targets

	def wait(self) -> List[Target]:
		"""Scans until at least one installation medium has been found.  Raises 'KioskError' if this takes too long."""
		attempt = 1
		while True:
			targets = self.scan()
			if targets:
				return targets

			# If zero kiosk images were found, let the user fix the error and try again.
			if attempt >= self.__attempts:
				# NOTE: Windows takes a little while to discover the medium, so we don't fail until one minute has passed.
				raise KioskError("Unable to locate a known Linux installation medium")

			if attempt == 1:
				# Output note to the end-user about KioskForge.py waiting for the user and/or operating system to react.
				print("NOTE: Waiting at most one minute for installation media to be inserted and/or discovered by the host...")
				print("NOTE: If you have not already done so, please insert the installation media to proceed.")
				print()

			attempt += 1
			time.sleep(self.__delay)
