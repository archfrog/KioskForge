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

# This script is a tiny UDP broadcast discovery client, which allows us to discover all KioskForge kiosks on the LAN.

import sys
from typing import List

from kiosklib.core.driver import KioskDriver
from kiosklib.core.errors import CommandError, KioskError
from kiosklib.core.logger import Logger
from kiosklib.discovery.client import DiscoveryClient
from kiosklib.discovery.protocol import BROADCAST, SERVICE
from kiosklib.runtime.network import lan_address, lan_broadcast_address


class KioskDiscoveryClient(KioskDriver):
	"""Defines the KioskDiscoveryClient class, sends an UDP broadcast packet on the LAN to discover kiosks on it."""

	def _main(self, logger : Logger, origin : str, arguments : List[str]) -> None:
		del origin

		# Parse command-line arguments.
		if len(arguments) != 0:
			raise CommandError(f'"{self.version.program}"')

		# Send the request to the entire LAN segment, no matter what size the LAN is, using the 'limited broadcast' address.
		targets = [(BROADCAST, SERVICE)]

		# Kiosks forged by KioskForge v1.13 and earlier only listen on the x.y.z.255 address so send the request there, too.
		source = ""
		try:
			source = lan_address()
			targets.append((lan_broadcast_address(), SERVICE))
		except KioskError as that:
			logger.error(f"Warning: {that.text}")

		# Broadcast the request, a few times, and collect the replies from the kiosks for 15 seconds.
		# NOTE: The replies are received by a background thread, see 'DiscoveryClient', so that none of them are lost.
		found = DiscoveryClient(targets, logger.error, source).discover(15.0)

		# Print out the found addresses and their host names.
		for address, identity in sorted(found.items()):
			print(f"{address}  {identity.hostname}  {identity.model}  {identity.version}  {identity.comment}")


if __name__ == "__main__":
	sys.exit(KioskDiscoveryClient().main(sys.argv))
