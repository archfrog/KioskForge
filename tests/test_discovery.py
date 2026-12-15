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

import socket
import threading
import unittest
from typing import List, Optional

from kiosklib.core.errors import KioskError
from kiosklib.discovery.client import DiscoveryClient
from kiosklib.discovery.protocol import COMMAND, KioskIdentity, SERVICE
from kiosklib.discovery.server import DiscoveryServer
from tests.support import POSIX

LOOPBACK = "127.0.0.1"

IDENTITY = KioskIdentity("kiosk-12345", "1.13", "Bunker kiosk in the bunker exhibition.", "Raspberry Pi 5 Model B Rev 1.0")


class KioskIdentityTests(unittest.TestCase):
	"""Tests the encoding and decoding of the discovery reply."""

	def test_encode(self) -> None:
		self.assertEqual(
			IDENTITY.encode(),
			b"IDENTITY: kiosk-12345|1.13|Bunker kiosk in the bunker exhibition.|Raspberry Pi 5 Model B Rev 1.0"
		)

	def test_round_trip(self) -> None:
		identity = KioskIdentity("blåbær", "1.13", "Stue 3, bagerst", "Raspberry Pi 4 Model B Rev 1.5")
		decoded = KioskIdentity.decode(identity.encode())
		self.assertEqual(decoded, identity)
		self.assertEqual(hash(decoded), hash(identity))
		self.assertEqual(
			(decoded.hostname, decoded.version, decoded.comment, decoded.model),
			("blåbær", "1.13", "Stue 3, bagerst", "Raspberry Pi 4 Model B Rev 1.5")
		)

	def test_decode_old_three_field_format(self) -> None:
		decoded = KioskIdentity.decode(b"IDENTITY: kiosk-1|1.02|Old kiosk")
		self.assertEqual(decoded, KioskIdentity("kiosk-1", "1.02", "Old kiosk", "unknown"))

	def test_decode_rejects_wrong_number_of_fields(self) -> None:
		# NOTE: Such replies used to be logged as invalid and then recorded anyway, which crashed the client later on.
		for message in [b"IDENTITY: only|two", b"IDENTITY: a|b|c|d|e", b"IDENTITY: "]:
			with self.assertRaises(KioskError):
				KioskIdentity.decode(message)

	def test_decode_rejects_malformed_packets(self) -> None:
		for message in [b"", b"IDENTITY", b"HELLO: a|b|c|d", b"\xff\xfe\xfd", b"identity: a|b|c|d"]:
			with self.assertRaises(KioskError):
				KioskIdentity.decode(message)

	def test_separator_inside_a_field_cannot_shift_the_other_fields(self) -> None:
		identity = KioskIdentity("kiosk-1", "1.13", "Lobby | Reception\nsecond line", "Pi 5")
		decoded = KioskIdentity.decode(identity.encode())
		self.assertEqual(decoded.comment, "Lobby / Reception second line")
		self.assertEqual(decoded.model, "Pi 5")

	def test_equality(self) -> None:
		self.assertEqual(IDENTITY, KioskIdentity(*IDENTITY.fields))
		self.assertNotEqual(IDENTITY, KioskIdentity("other", "1.13", "x", "y"))
		self.assertNotEqual(IDENTITY, "kiosk-12345")
		self.assertIn("kiosk-12345", repr(IDENTITY))


class ServerHarness:
	"""Runs a 'DiscoveryServer' on the loopback interface in a background thread."""

	def __init__(self, address : str = LOOPBACK, service : int = 0, retry_delay : float = 0.05) -> None:
		self.reports : List[str] = []
		self.server = DiscoveryServer(IDENTITY, self.reports.append, address, service, retry_delay, poll_interval=0.02)
		self.thread = threading.Thread(target=self.server.serve, daemon=True)

	def __enter__(self) -> "ServerHarness":
		self.thread.start()
		return self

	def __exit__(self, *arguments : object) -> None:
		self.server.stop()
		self.thread.join(10)


class DiscoveryServerTests(unittest.TestCase):
	"""Tests the 'DiscoveryServer' class using real UDP datagrams on the loopback interface."""

	def request(self, port : int, message : bytes, timeout : float = 5.0) -> Optional[bytes]:
		"""Sends a datagram to the server and returns the reply or None if there was no reply in time."""
		with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as client:
			client.settimeout(timeout)
			client.sendto(message, (LOOPBACK, port))
			try:
				return client.recvfrom(1024)[0]
			except TimeoutError:
				return None

	def test_default_port(self) -> None:
		self.assertEqual(SERVICE, 24948)
		self.assertEqual(COMMAND, "IDENTITY")

	def test_reply_to(self) -> None:
		server = DiscoveryServer(IDENTITY, lambda text: None)
		self.assertEqual(server.reply_to(b"IDENTITY"), IDENTITY.encode())
		for message in [b"", b"identity", b"IDENTITY ", b"REBOOT", b"\xff\xfe"]:
			self.assertIsNone(server.reply_to(message))

	def test_replies_to_valid_request(self) -> None:
		with ServerHarness() as harness:
			self.assertTrue(harness.server.wait_until_bound(5))
			reply = self.request(harness.server.port, b"IDENTITY")
		self.assertEqual(reply, IDENTITY.encode())
		self.assertTrue(any("Replying to valid request" in report for report in harness.reports))

	def test_ignores_invalid_request_and_keeps_serving(self) -> None:
		with ServerHarness() as harness:
			self.assertTrue(harness.server.wait_until_bound(5))
			self.assertIsNone(self.request(harness.server.port, b"\xff\xfe garbage", timeout=0.2))
			self.assertIsNone(self.request(harness.server.port, b"SHUTDOWN", timeout=0.2))
			self.assertEqual(self.request(harness.server.port, b"IDENTITY"), IDENTITY.encode())
		self.assertEqual(sum("Ignoring invalid request" in report for report in harness.reports), 2)

	def test_stop_makes_serve_return(self) -> None:
		harness = ServerHarness()
		with harness:
			self.assertTrue(harness.server.wait_until_bound(5))
			self.assertFalse(harness.server.stopping)
		self.assertFalse(harness.thread.is_alive())
		self.assertTrue(harness.server.stopping)

	@unittest.skipUnless(POSIX, "Windows lets two sockets share an UDP port")
	def test_survives_that_the_port_is_unavailable(self) -> None:
		# Occupy a port and then start the server on it: The server must keep trying, and report why, until stopped.
		with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as occupant:
			occupant.bind((LOOPBACK, 0))
			port = occupant.getsockname()[1]
			with ServerHarness(service=port) as harness:
				self.assertFalse(harness.server.wait_until_bound(0.3))
				self.assertTrue(harness.thread.is_alive())
			self.assertFalse(harness.thread.is_alive())
		self.assertTrue(any("restarting in" in report for report in harness.reports))

	@unittest.skipUnless(POSIX, "Windows lets two sockets share an UDP port")
	def test_recovers_when_the_port_becomes_available(self) -> None:
		occupant = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
		try:
			occupant.bind((LOOPBACK, 0))
			port = occupant.getsockname()[1]
			with ServerHarness(service=port) as harness:
				self.assertFalse(harness.server.wait_until_bound(0.2))
				occupant.close()
				self.assertTrue(harness.server.wait_until_bound(5))
				self.assertEqual(self.request(port, b"IDENTITY"), IDENTITY.encode())
		finally:
			occupant.close()


class DiscoveryClientTests(unittest.TestCase):
	"""Tests the 'DiscoveryClient' class against real servers on the loopback interface."""

	def test_requires_a_target(self) -> None:
		with self.assertRaises(KioskError):
			DiscoveryClient([])

	def test_discovers_server(self) -> None:
		with ServerHarness() as harness:
			self.assertTrue(harness.server.wait_until_bound(5))
			client = DiscoveryClient([(LOOPBACK, harness.server.port)], source=LOOPBACK)
			found = client.discover(duration=0.5, repeat=0.1)
		self.assertEqual(found, {LOOPBACK : IDENTITY})

	def test_repeats_the_request(self) -> None:
		with ServerHarness() as harness:
			self.assertTrue(harness.server.wait_until_bound(5))
			DiscoveryClient([(LOOPBACK, harness.server.port)], source=LOOPBACK).discover(duration=0.5, repeat=0.1)
		self.assertGreaterEqual(sum("Replying" in report for report in harness.reports), 3)

	def test_finds_nothing_when_nobody_replies(self) -> None:
		with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as silent:
			silent.bind((LOOPBACK, 0))
			client = DiscoveryClient([(LOOPBACK, silent.getsockname()[1])], source=LOOPBACK)
			self.assertEqual(client.discover(duration=0.3, repeat=0.1), {})

	def test_reports_and_ignores_malformed_replies(self) -> None:
		reports : List[str] = []
		replies = [b"IDENTITY: only|two", b"\xff\xfe", b"NONSENSE"]

		with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as responder:
			responder.bind((LOOPBACK, 0))
			responder.settimeout(5)

			def respond() -> None:
				(_, remote) = responder.recvfrom(1024)
				for reply in replies:
					responder.sendto(reply, remote)

			thread = threading.Thread(target=respond, daemon=True)
			thread.start()
			client = DiscoveryClient([(LOOPBACK, responder.getsockname()[1])], reports.append, LOOPBACK)
			found = client.discover(duration=0.5, repeat=10.0)
			thread.join(5)

		self.assertEqual(found, {})
		self.assertEqual(len(reports), 3)
		self.assertTrue(any("invalid packet" in report for report in reports))
		self.assertTrue(any("malformed UTF-8" in report for report in reports))
		self.assertTrue(any("malformed packet" in report for report in reports))

	def test_ignores_replies_from_outside_the_lan(self) -> None:
		reports : List[str] = []
		client = DiscoveryClient([("255.255.255.255", SERVICE)], reports.append)
		self.assertIsNone(client._accept(IDENTITY.encode(), ("8.8.8.8", SERVICE)))
		self.assertIsNone(client._accept(IDENTITY.encode(), ("not-an-address", SERVICE)))
		self.assertEqual(len(reports), 2)
		for address in ["192.168.1.20", "10.0.0.7", "172.16.5.5"]:
			self.assertEqual(client._accept(IDENTITY.encode(), (address, SERVICE)), IDENTITY)

	def test_accepts_any_address_on_request(self) -> None:
		client = DiscoveryClient([("255.255.255.255", SERVICE)], local_only=False)
		self.assertEqual(client._accept(IDENTITY.encode(), ("8.8.8.8", SERVICE)), IDENTITY)

	def test_unsendable_request_is_an_error(self) -> None:
		# Port zero is not a valid destination so the request cannot be sent to anybody.
		reports : List[str] = []
		client = DiscoveryClient([(LOOPBACK, 0)], reports.append, LOOPBACK)
		with self.assertRaises(KioskError):
			client.discover(duration=0.3, repeat=0.1)
		self.assertEqual(len(reports), 1)

	def test_unusable_source_address_is_an_error(self) -> None:
		# 192.0.2.1 is reserved for documentation (TEST-NET-1) so no network card ever has it.
		client = DiscoveryClient([(LOOPBACK, SERVICE)], source="192.0.2.1")
		with self.assertRaises(KioskError):
			client.discover(duration=0.1)


if __name__ == "__main__":
	unittest.main()
