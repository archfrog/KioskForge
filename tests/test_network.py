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

import itertools
import os
import unittest
from typing import List
from unittest import mock

from kiosklib.core.errors import KioskError
from kiosklib.core.invoke import Result
from kiosklib.runtime.network import get_network_cards, interfaces_unused, interfaces_unused_disable, internet_active
from kiosklib.runtime.network import lan_address, lan_broadcast_address, network_interfaces, NetworkInterface, wait_for_internet_active
from kiosklib.runtime.network import wifi_boost
from tests.support import FolderTestCase, RecordingRunner


def interface(name : str, physical : bool = True, wireless : bool = False, enabled : bool = True, carrier : bool = True) -> NetworkInterface:
	return NetworkInterface(name, physical, wireless, enabled, carrier)


class SysfsTests(FolderTestCase):
	"""Tests the reading of network interfaces from a copy of the kernel's '/sys/class/net' folder."""

	def create(self, name : str, flags : str = "0x1003", carrier : str = "1", device : bool = True, wireless : bool = False) -> None:
		self.write(f"{name}/flags", flags + "\n")
		if carrier:
			self.write(f"{name}/carrier", carrier + "\n")
		if device:
			os.mkdir(self.path(name, "device"))
		if wireless:
			os.mkdir(self.path(name, "wireless"))

	def test_reads_interfaces_sorted_by_name(self) -> None:
		self.create("wlan0", carrier="0", wireless=True)
		self.create("lo", flags="0x9", device=False)
		self.create("eth0")
		# The real folder contains a file or two, which are not interfaces.
		self.write("bonding_masters", "")

		interfaces = network_interfaces(self.folder)

		self.assertEqual([item.name for item in interfaces], ["eth0", "lo", "wlan0"])
		(eth0, loopback, wlan0) = interfaces
		self.assertEqual((eth0.physical, eth0.wireless, eth0.enabled, eth0.carrier), (True, False, True, True))
		self.assertEqual((loopback.physical, loopback.wireless, loopback.enabled), (False, False, True))
		self.assertEqual((wlan0.physical, wlan0.wireless, wlan0.enabled, wlan0.carrier), (True, True, True, False))

	def test_interface_that_is_down(self) -> None:
		# NOTE: The kernel refuses to report the carrier of an interface that is down: Reading the file fails.
		self.create("eth1", flags="0x1002", carrier="")
		os.mkdir(self.path("eth1", "carrier"))
		eth1 = NetworkInterface.load("eth1", self.folder)
		self.assertFalse(eth1.enabled)
		self.assertFalse(eth1.carrier)

	def test_wireless_interface_identified_by_phy80211(self) -> None:
		self.create("wlan0")
		os.mkdir(self.path("wlan0", "phy80211"))
		self.assertTrue(NetworkInterface.load("wlan0", self.folder).wireless)

	def test_garbage_in_flags_means_down(self) -> None:
		self.create("eth0", flags="garbage")
		self.assertFalse(NetworkInterface.load("eth0", self.folder).enabled)

	def test_missing_folder_is_a_kiosk_error(self) -> None:
		with self.assertRaises(KioskError):
			network_interfaces(self.path("missing"))

	def test_get_network_cards(self) -> None:
		with mock.patch("kiosklib.runtime.network.network_interfaces", return_value=[interface("eth0"), interface("lo", physical=False)]):
			self.assertEqual(get_network_cards(), ["eth0", "lo"])


class UnusedInterfacesTests(unittest.TestCase):
	"""Tests the policy that decides which network cards to disable and the function that disables them."""

	CARDS = [
		interface("lo", physical=False, carrier=True),
		interface("eth0", carrier=False),
		interface("eth1", carrier=True),
		interface("eth2", enabled=False, carrier=False),
		interface("wlan0", wireless=True, carrier=False),
		interface("wlan1", wireless=True, carrier=True),
	]

	def test_wifi_kiosk_disables_unconnected_wired_cards(self) -> None:
		self.assertEqual(interfaces_unused(self.CARDS, wifi=True), ["eth0"])

	def test_wired_kiosk_disables_unconnected_wireless_cards(self) -> None:
		self.assertEqual(interfaces_unused(self.CARDS, wifi=False), ["wlan0"])

	def test_kind_in_use_is_never_disabled_even_without_carrier(self) -> None:
		# The Wi-Fi card of a Wi-Fi kiosk has typically not connected yet when the kiosk boots.
		cards = [interface("wlan0", wireless=True, carrier=False)]
		self.assertEqual(interfaces_unused(cards, wifi=True), [])
		cards = [interface("eth0", carrier=False)]
		self.assertEqual(interfaces_unused(cards, wifi=False), [])

	def test_connected_cards_are_kept(self) -> None:
		cards = [interface("eth0", carrier=True), interface("wlan0", wireless=True, carrier=True)]
		self.assertEqual(interfaces_unused(cards, wifi=True), [])
		self.assertEqual(interfaces_unused(cards, wifi=False), [])

	def test_no_cards(self) -> None:
		self.assertEqual(interfaces_unused([], wifi=True), [])

	def test_disable_invokes_ip_for_each_unused_card(self) -> None:
		cards = [interface("eth0", carrier=False), interface("enx00e04c", carrier=False), interface("wlan0", wireless=True)]
		runner = RecordingRunner()
		with mock.patch("kiosklib.runtime.network.network_interfaces", return_value=cards):
			self.assertEqual(interfaces_unused_disable(runner, True), ["eth0", "enx00e04c"])
		self.assertEqual(runner.commands, ["ip link set eth0 down", "ip link set enx00e04c down"])

	def test_disable_does_nothing_without_unused_cards(self) -> None:
		# NOTE: A Pi without a Wi-Fi card used to make the forge process fail on 'ip link set wlan0 down'.
		runner = RecordingRunner()
		with mock.patch("kiosklib.runtime.network.network_interfaces", return_value=[interface("eth0")]):
			self.assertEqual(interfaces_unused_disable(runner, False), [])
		self.assertEqual(runner.commands, [])

	def test_disable_tries_all_cards_before_reporting_errors(self) -> None:
		cards = [interface("eth0", carrier=False), interface("eth1", carrier=False)]
		runner = RecordingRunner()
		runner.reply("ip link set eth0", Result(1, "RTNETLINK answers: Operation not permitted"))
		with mock.patch("kiosklib.runtime.network.network_interfaces", return_value=cards):
			with self.assertRaises(KioskError) as context:
				interfaces_unused_disable(runner, True)
		self.assertEqual(len(runner.commands), 2)
		self.assertIn("eth0", context.exception.text)
		self.assertNotIn("eth1", context.exception.text)

	def test_wifi_boost_only_touches_wireless_cards(self) -> None:
		cards = [interface("eth0"), interface("wlan0", wireless=True), interface("wwan0")]
		runner = RecordingRunner()
		with mock.patch("kiosklib.runtime.network.network_interfaces", return_value=cards):
			wifi_boost(runner, True)
			wifi_boost(runner, False)
		self.assertEqual(runner.commands, ["/sbin/iw wlan0 set power_save off", "/sbin/iw wlan0 set power_save on"])

	def test_wifi_boost_failure(self) -> None:
		runner = RecordingRunner()
		runner.reply("/sbin/iw", Result(1, "command failed: No such device (-19)"))
		with mock.patch("kiosklib.runtime.network.network_interfaces", return_value=[interface("wlan0", wireless=True)]):
			with self.assertRaises(KioskError) as context:
				wifi_boost(runner, True)
		self.assertIn("No such device", context.exception.text)


class InternetTests(unittest.TestCase):
	"""Tests the functions that probe the internet and the LAN (without accessing either)."""

	def test_internet_active(self) -> None:
		with mock.patch("kiosklib.runtime.network.httplib.HTTPSConnection") as connection:
			self.assertTrue(internet_active("ports.ubuntu.com"))
		connection.assert_called_once_with("ports.ubuntu.com", timeout=5)
		connection.return_value.request.assert_called_once_with("HEAD", "/")
		connection.return_value.close.assert_called_once()

	def test_internet_inactive_on_network_errors(self) -> None:
		errors : List[Exception] = [OSError("Network is unreachable"), TimeoutError(), ConnectionRefusedError()]
		for error in errors:
			with mock.patch("kiosklib.runtime.network.httplib.HTTPSConnection") as connection:
				connection.return_value.request.side_effect = error
				self.assertFalse(internet_active())
			connection.return_value.close.assert_called_once()

	def test_internet_active_does_not_swallow_ctrl_c(self) -> None:
		# NOTE: A bare 'except:' used to turn Ctrl-C into "the internet is down", making the wait loops unstoppable.
		with mock.patch("kiosklib.runtime.network.httplib.HTTPSConnection") as connection:
			connection.return_value.request.side_effect = KeyboardInterrupt()
			with self.assertRaises(KeyboardInterrupt):
				internet_active()

	def test_wait_for_internet_returns_when_active(self) -> None:
		with mock.patch("kiosklib.runtime.network.internet_active", side_effect=[False, False, True]) as probe:
			with mock.patch("kiosklib.runtime.network.time.sleep") as sleep:
				self.assertTrue(wait_for_internet_active("example.org"))
		self.assertEqual(probe.call_count, 3)
		self.assertEqual(sleep.call_count, 2)

	def test_wait_for_internet_times_out_by_the_clock(self) -> None:
		# Each probe takes five seconds (its timeout) so a duration of 12 seconds allows for three probes, not twelve.
		ticks = itertools.count(step=5)
		clock = mock.Mock()
		clock.monotonic.side_effect = lambda: float(next(ticks))
		with mock.patch("kiosklib.runtime.network.internet_active", return_value=False) as probe:
			with mock.patch("kiosklib.runtime.network.time", clock):
				self.assertFalse(wait_for_internet_active(duration=12))
		self.assertEqual(probe.call_count, 3)

	def test_lan_broadcast_address(self) -> None:
		with mock.patch("kiosklib.runtime.network.lan_address", return_value="192.168.87.14"):
			self.assertEqual(lan_broadcast_address(), "192.168.87.255")

	def test_lan_address_reports_kiosk_error_when_network_is_down(self) -> None:
		with mock.patch("kiosklib.runtime.network.socket.socket") as create:
			create.return_value.connect.side_effect = OSError(101, "Network is unreachable")
			with self.assertRaises(KioskError) as context:
				lan_address()
		self.assertIn("Network is unreachable", context.exception.text)
		create.return_value.close.assert_called_once()


if __name__ == "__main__":
	unittest.main()
