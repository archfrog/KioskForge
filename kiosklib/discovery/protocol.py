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

# Contains the protocol of "kiosk discovery" via UDP broadcast messages (only works on IPv4):
#
#    A client broadcasts the command 'IDENTITY' and every kiosk replies with 'IDENTITY: ' followed by its host name, KioskForge
#    version, comment, and board model separated by vertical bars (|).
#
# The server, which runs on the kiosk, is found in 'kiosklib.discovery.server' and the client, which runs on the desktop
# computer, is found in 'kiosklib.discovery.client'.

# Import Python v3.x's type hints as these are used extensively in order to allow MyPy to perform static checks on the code.
from typing import List, Tuple

import socket

from kiosklib.core.errors import KioskError

# The service (port number) that we listen on for broadcast messages to allow for dynamic device discovery.
SERVICE = 24948

# The one and only command that the broadcast server understands and handles.
COMMAND = "IDENTITY"

# The address that reaches every machine on the local network segment no matter what the size of the network is.
BROADCAST = "255.255.255.255"

# The separator between the fields of a reply.
SEPARATOR = "|"

# The largest datagram that the client and the server accept.
MAXIMUM_SIZE = 1024

# The type of a socket address: (IPv4 address, port number).
Address = Tuple[str, int]


class KioskIdentity:
	"""The information that a kiosk reports about itself when it is discovered."""

	def __init__(self, hostname : str, version : str, comment : str, model : str = "unknown") -> None:
		self.__hostname = hostname
		self.__version = version
		self.__comment = comment
		self.__model = model

	@property
	def hostname(self) -> str:
		return self.__hostname

	@property
	def version(self) -> str:
		return self.__version

	@property
	def comment(self) -> str:
		return self.__comment

	@property
	def model(self) -> str:
		return self.__model

	def __eq__(self, other : object) -> bool:
		if not isinstance(other, KioskIdentity):
			return NotImplemented
		return self.fields == other.fields

	def __hash__(self) -> int:
		return hash(tuple(self.fields))

	def __repr__(self) -> str:
		return f"KioskIdentity({', '.join(repr(field) for field in self.fields)})"

	@property
	def fields(self) -> List[str]:
		return [self.__hostname, self.__version, self.__comment, self.__model]

	def encode(self) -> bytes:
		"""Returns the reply that a kiosk sends when asked for its identity."""
		# NOTE: A separator inside a field would shift the fields that follow it so make sure there aren't any.
		fields = [field.replace(SEPARATOR, "/").replace("\n", " ") for field in self.fields]
		return f"{COMMAND}: {SEPARATOR.join(fields)}".encode('utf-8')

	@staticmethod
	def decode(message : bytes) -> "KioskIdentity":
		"""Parses the reply of a kiosk.  Raises 'KioskError' if the reply is malformed."""
		try:
			text = message.decode('utf-8')
		except UnicodeError as that:
			raise KioskError("Received malformed UTF-8 string") from that

		prefix = f"{COMMAND}: "
		if not text.startswith(prefix):
			raise KioskError("Ignoring malformed packet")

		# Split the received data into separate fields.
		fields = text[len(prefix):].split(SEPARATOR)

		# Convert old formats to newest format and ignore invalid packets.
		match len(fields):
			case 3:
				# Silently convert from old three-field format into current four-field format.
				fields.append("unknown")
			case 4:
				pass
			case _:
				raise KioskError("Ignoring invalid packet")

		return KioskIdentity(fields[0], fields[1], fields[2], fields[3])


def socket_create() -> socket.socket:
	"""Creates an UDP socket that is allowed to send and receive broadcast messages."""
	result = socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP)
	try:
		result.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
	except OSError:
		result.close()
		raise
	return result
