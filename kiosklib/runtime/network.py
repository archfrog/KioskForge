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
# Contains various utility functions that are used for querying and controlling the network and detecting if the internet is up.

# Import Python v3.x's type hints as these are used extensively in order to allow MyPy to perform static checks on the code.
from typing import List

import http.client as httplib
import os
import socket
import time

from kiosklib.core.errors import KioskError
from kiosklib.core.invoke import Runner

# Where the Linux kernel publishes its network interfaces.
SYSFS_NET = "/sys/class/net"

# The 'interface is administratively up' bit in the 'flags' file of a network interface (IFF_UP in the Linux kernel).
IFF_UP = 0x1


class NetworkInterface:
	"""The state of a Linux network interface as published by the kernel in '/sys/class/net'."""

	def __init__(self, name : str, physical : bool, wireless : bool, enabled : bool, carrier : bool) -> None:
		self.__name = name
		self.__physical = physical
		self.__wireless = wireless
		self.__enabled = enabled
		self.__carrier = carrier

	@property
	def name(self) -> str:
		return self.__name

	@property
	def physical(self) -> bool:
		"""True if the interface is backed by a device (Ethernet, Wi-Fi), False if it is virtual (loopback, bridge, etc.)."""
		return self.__physical

	@property
	def wireless(self) -> bool:
		"""True if the interface is a Wi-Fi card."""
		return self.__wireless

	@property
	def enabled(self) -> bool:
		"""True if the interface is administratively up ('ip link set ... up')."""
		return self.__enabled

	@property
	def carrier(self) -> bool:
		"""True if the interface is connected (cable plugged in or associated with an access point)."""
		return self.__carrier

	@staticmethod
	def load(name : str, root : str = SYSFS_NET) -> "NetworkInterface":
		"""Reads the state of the named interface."""
		folder = os.path.join(root, name)

		# The 'flags' file contains a hexadecimal number such as '0x1003'.
		enabled = False
		try:
			with open(os.path.join(folder, "flags"), "rt", encoding="ascii") as stream:
				enabled = bool(int(stream.read().strip(), 16) & IFF_UP)
		except (OSError, ValueError):
			pass

		# NOTE: Reading the 'carrier' file fails with EINVAL when the interface is down, in which case there is no carrier.
		carrier = False
		try:
			with open(os.path.join(folder, "carrier"), "rt", encoding="ascii") as stream:
				carrier = stream.read().strip() == "1"
		except OSError:
			pass

		return NetworkInterface(
			name,
			os.path.exists(os.path.join(folder, "device")),
			os.path.isdir(os.path.join(folder, "wireless")) or os.path.exists(os.path.join(folder, "phy80211")),
			enabled,
			carrier
		)


def network_interfaces(root : str = SYSFS_NET) -> List[NetworkInterface]:
	"""Returns all network interfaces, sorted by name."""
	try:
		names = sorted(os.listdir(root))
	except OSError as that:
		raise KioskError(f"Unable to get list of network cards from '{root}'") from that

	# NOTE: The folder also contains a few files (such as 'bonding_masters'), which are not interfaces.
	return [NetworkInterface.load(name, root) for name in names if os.path.isdir(os.path.join(root, name))]


def get_network_cards() -> List[str]:
	"""Returns the names of all network interfaces (including the loopback interface)."""
	return [interface.name for interface in network_interfaces()]


def wifi_boost(runner : Runner, state : bool) -> None:
	"""Disables (state is True) or enables (state is False) the power-saving mode of all Wi-Fi cards."""
	# Invert the logic and use 'iw's symbolic names.
	flag = { False : 'on', True : 'off' }[state]

	# Ask 'iw' to disable power-saving on all found wireless cards.
	for interface in network_interfaces():
		if not interface.wireless:
			continue

		result = runner.run(["/sbin/iw", interface.name, "set", "power_save", flag])
		if result.status != 0:
			raise KioskError(result.output)


def interfaces_unused(interfaces : List[NetworkInterface], wifi : bool) -> List[str]:
	"""
		Returns the names of the enabled network cards that are not in use and therefore should be disabled.

		Linux attempts to route packets through unconnected (NO-CARRIER) network cards, which causes spurious "Network
		unreachable" errors.  A card is unused when it is not connected.  The kind of card that the kiosk has been configured
		to use ('wifi': wireless cards, otherwise: wired cards) is never reported as it may simply not have connected yet.
	"""
	result = []
	for interface in interfaces:
		# Never touch virtual interfaces such as the loopback interface.
		if not interface.physical:
			continue

		# Never touch the kind of interface that the kiosk is supposed to use.
		if interface.wireless == wifi:
			continue

		# Interfaces that are down already do not need to be taken down.
		if not interface.enabled:
			continue

		if not interface.carrier:
			result.append(interface.name)

	return result


def interfaces_unused_disable(runner : Runner, wifi : bool) -> List[str]:
	"""Disables all unused network cards, see 'interfaces_unused()', and returns the names of the disabled cards."""
	names = interfaces_unused(network_interfaces(), wifi)

	# Attempt to disable all of the cards before reporting any errors.
	errors = []
	for name in names:
		result = runner.run(["ip", "link", "set", name, "down"])
		if result.status != 0:
			errors.append(f"Unable to disable network card '{name}': {result.output}")

	if errors:
		raise KioskError("\n".join(errors))

	return names


# Source: https://stackoverflow.com/questions/3764291/how-can-i-see-if-theres-an-available-and-active-network-connection-in-python
def internet_active(address : str = "8.8.8.8") -> bool:
	result = False

	connection = httplib.HTTPSConnection(address, timeout=5)
	try:
		connection.request("HEAD", "/")
		result = True
	except (OSError, httplib.HTTPException):
		# NOTE: Name lookup failures, timeouts, refused connections, and TLS errors are all subclasses of 'OSError'.
		result = False
	finally:
		connection.close()

	return result


def lan_address() -> str:
	"""Returns the LAN address for the active LAN."""
	result = ""

	s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
	try:
		s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
		s.connect(('<broadcast>', 12345))  # 12345 is random port. 0 fails on Mac.
		result = str(s.getsockname()[0])
	except OSError as that:
		raise KioskError(f"Unable to determine LAN address: {that.strerror or that}") from that
	finally:
		s.close()

	return result


def lan_broadcast_address() -> str:
	"""
		Returns the LAN broadcast address (x.y.z.255) for the active LAN.

		NOTE: This assumes that the LAN is a /24 network, which most but far from all LANs are.  Prefer the limited broadcast
		NOTE: address (255.255.255.255), which reaches the local network segment no matter what size it is.
	"""
	lan_subnet = '.'.join(lan_address().split('.')[:3])
	return lan_subnet + '.255'


def wait_for_internet_active(address : str = "8.8.8.8", duration : int = 0) -> bool:
	"""
		Wait for the given website to become accessible.  duration=0 means 'wait forever', other values mean 'wait N seconds'.

		Returns True if the website is accessible and False if the wait timed out.
	"""
	# NOTE: Measure the time using a clock as each probe may take several seconds to time out on its own.
	start = time.monotonic()
	while not internet_active(address):
		if duration and time.monotonic() - start >= duration:
			return False

		time.sleep(1)

	return True
