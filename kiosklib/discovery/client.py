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

# The UDP client that discovers the kiosks on the LAN, see 'kiosklib.discovery.protocol'.

# Import Python v3.x's type hints as these are used extensively in order to allow MyPy to perform static checks on the code.
from typing import Callable, Dict, List, Optional, Tuple

import ipaddress
import queue
import socket
import threading
import time

from kiosklib.core.errors import KioskError
from kiosklib.discovery.protocol import Address, COMMAND, KioskIdentity, MAXIMUM_SIZE, socket_create


class DiscoveryClient:
	"""
		The UDP client that discovers the kiosks on the LAN.

		A background thread does nothing but receive datagrams and put them in a queue, so that none are lost while the
		foreground thread is busy checking and decoding the datagrams that have already been received.  The request is
		repeated a few times as UDP datagrams are occasionally lost, especially on Wi-Fi networks.
	"""

	def __init__(
		self,
		targets : List[Address],
		report : Optional[Callable[[str], None]] = None,
		source : str = "",
		local_only : bool = True
	) -> None:
		"""
			targets   : The addresses to send the request to (typically one or more broadcast addresses).
			report    : Called with a description of each datagram that is ignored.
			source    : The address of the local network card to send from (empty means 'let the system decide').
			local_only: Ignore replies that do not originate from a private (LAN) address.
		"""
		if not targets:
			raise KioskError("No addresses to send the discovery request to")
		self.__targets = list(targets)
		self.__report = report or (lambda text: None)
		self.__source = source
		self.__local_only = local_only

	@staticmethod
	def _receive(client : socket.socket, packets : "queue.Queue[Tuple[bytes, Address]]", stopping : threading.Event) -> None:
		"""The background thread: Moves datagrams from the socket to the queue until asked to stop."""
		while not stopping.is_set():
			try:
				(message, remote) = client.recvfrom(MAXIMUM_SIZE)
			except TimeoutError:
				continue
			except OSError:
				# NOTE: Windows reports 'connection reset' on an UDP socket when some machine rejects the broadcast.
				stopping.wait(0.1)
				continue

			packets.put((message, (str(remote[0]), int(remote[1]))))

	def _accept(self, message : bytes, remote : Address) -> Optional[KioskIdentity]:
		"""Checks and decodes a received datagram.  Returns None if the datagram is to be ignored."""
		(address, service) = remote

		# Ensure we only accept replies from the LAN.
		if self.__local_only:
			try:
				local = ipaddress.ip_address(address).is_private
			except ValueError:
				local = False
			if not local:
				self.__report(f"({address}:{service}) Ignoring packet from outside LAN")
				return None

		try:
			return KioskIdentity.decode(message)
		except KioskError as that:
			self.__report(f"({address}:{service}) {that.text}")
			return None

	def _open(self) -> socket.socket:
		"""Creates the socket that the request is sent from and the replies are received on."""
		try:
			client = socket_create()
		except OSError as that:
			raise KioskError(f"Unable to create discovery socket: {that.strerror or that}") from that

		try:
			# Bind the socket so that the receiver thread can start receiving before the first request is sent.
			client.bind((self.__source, 0))

			# Set a timeout so the receiver thread notices that it has been asked to stop.
			client.settimeout(0.25)
		except OSError as that:
			client.close()
			raise KioskError(f"Unable to prepare discovery socket: {that.strerror or that}") from that

		return client

	def _request(self, client : socket.socket) -> None:
		"""Broadcasts the request to all the kiosks on the LAN to send us their info by replying."""
		sent = 0
		for target in self.__targets:
			try:
				client.sendto(COMMAND.encode('utf-8'), target)
				sent += 1
			except OSError as that:
				self.__report(f"({target[0]}:{target[1]}) Unable to send request: {that.strerror or that}")
		if sent == 0:
			raise KioskError("Unable to send discovery request to the LAN")

	def discover(self, duration : float = 15.0, repeat : float = 3.0) -> Dict[str, KioskIdentity]:
		"""
			Broadcasts the request every 'repeat' seconds, for 'duration' seconds, and returns the kiosks that replied.

			The result maps the IPv4 address of each kiosk to its identity.
		"""
		found : Dict[str, KioskIdentity] = {}
		packets : "queue.Queue[Tuple[bytes, Address]]" = queue.Queue()
		stopping = threading.Event()

		client = self._open()
		receiver = threading.Thread(target=self._receive, args=(client, packets, stopping), daemon=True)
		try:
			receiver.start()

			deadline = time.monotonic() + duration
			next_send = 0.0
			while True:
				now = time.monotonic()
				if now >= deadline:
					break

				if now >= next_send:
					next_send = now + repeat
					self._request(client)

				# Wait for a reply from a kiosk, but no longer than until the next request must be sent.
				try:
					(message, remote) = packets.get(timeout=max(0.0, min(deadline, next_send) - now))
				except queue.Empty:
					continue

				identity = self._accept(message, remote)
				if identity is not None:
					# Record the kiosk as found.
					found[remote[0]] = identity
		finally:
			stopping.set()
			if receiver.is_alive():
				receiver.join()
			client.close()

		return found
