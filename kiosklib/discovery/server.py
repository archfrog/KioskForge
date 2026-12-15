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

# The UDP server that runs on a kiosk and replies to identity requests, see 'kiosklib.discovery.protocol'.

# Import Python v3.x's type hints as these are used extensively in order to allow MyPy to perform static checks on the code.
from typing import Callable, Optional

import socket
import threading
import time

from kiosklib.discovery.protocol import COMMAND, KioskIdentity, MAXIMUM_SIZE, SERVICE, socket_create


class DiscoveryServer:
	"""
		The UDP server that runs on a kiosk and replies to identity requests so that the kiosk can be discovered on the LAN.

		The server listens on all network cards (it does not need to know the LAN address or the size of the LAN) and it
		survives that the network goes down and comes up again.  Call 'stop()', from a signal handler or another thread, to
		make 'serve()' return.

		NOTE: 'stop()' merely assigns a flag because it is called from signal handlers, in which locks (and therefore
		NOTE: 'threading.Event') must not be used as the interrupted code may be holding the very same lock.
	"""

	def __init__(
		self,
		identity : KioskIdentity,
		report : Callable[[str], None],
		address : str = "",
		service : int = SERVICE,
		retry_delay : float = 5.0,
		poll_interval : float = 1.0
	) -> None:
		"""
			identity     : What the server replies.
			report       : Called with a description of each request and each error.
			address      : The address to listen on (empty means 'all network cards').
			service      : The port number to listen on.
			retry_delay  : The number of seconds to wait before starting over after a network error.
			poll_interval: How often, in seconds, the server checks if it has been asked to stop.
		"""
		self.__reply = identity.encode()
		self.__report = report
		self.__address = address
		self.__service = service
		self.__retry_delay = retry_delay
		self.__poll_interval = poll_interval
		self.__stopping = False
		self.__bound = threading.Event()
		self.__port = 0

	@property
	def stopping(self) -> bool:
		return self.__stopping

	@property
	def port(self) -> int:
		"""The port number that the server listens on (only valid after 'wait_until_bound()' has returned True)."""
		return self.__port

	def wait_until_bound(self, timeout : Optional[float] = None) -> bool:
		"""Waits until the server is ready to receive requests.  Returns False if this did not happen in time."""
		return self.__bound.wait(timeout)

	def stop(self) -> None:
		"""Asks 'serve()' to return as soon as possible.  Safe to call from signal handlers and other threads."""
		self.__stopping = True

	def _pause(self, seconds : float) -> None:
		"""Sleeps for the specified number of seconds or until the server is asked to stop."""
		deadline = time.monotonic() + seconds
		while not self.stopping:
			remaining = deadline - time.monotonic()
			if remaining <= 0:
				break
			time.sleep(min(self.__poll_interval, remaining))

	def reply_to(self, message : bytes) -> Optional[bytes]:
		"""Returns the reply to the specified request or None if the request is invalid and should be ignored."""
		try:
			command = message.decode('utf-8')
		except UnicodeDecodeError:
			return None

		if command != COMMAND:
			return None

		return self.__reply

	def serve(self) -> None:
		"""Replies to identity requests until 'stop()' is called."""
		while not self.stopping:
			try:
				self._serve_once()
			except OSError as that:
				# The network went down or the port is in use: Wait a little while and then start over.
				self.__report(f"Error {that.errno}: {that.strerror} - restarting in {self.__retry_delay:g} seconds.")
				self._pause(self.__retry_delay)

	def _serve_once(self) -> None:
		server = socket_create()
		try:
			# NOTE: Allow the server to be restarted right away, systemd restarts it if it fails.
			server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
			server.bind((self.__address, self.__service))
			self.__port = int(server.getsockname()[1])

			# Wake up once a second to check if we have been asked to stop.
			server.settimeout(self.__poll_interval)
			self.__bound.set()

			while not self.stopping:
				try:
					(message, remote) = server.recvfrom(MAXIMUM_SIZE)
				except TimeoutError:
					continue

				reply = self.reply_to(message)
				if reply is None:
					self.__report(f"({remote[0]}:{remote[1]}) Ignoring invalid request.")
					continue

				self.__report(f"({remote[0]}:{remote[1]}) Replying to valid request.")
				server.sendto(reply, remote)
		finally:
			self.__bound.clear()
			server.close()
