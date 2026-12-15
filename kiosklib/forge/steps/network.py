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

# The steps of the forge process that configure the network: Network cards, firewall, Secure Shell (ssh), and kiosk discovery.

import os
import stat

from kiosklib.core.builder import TextBuilder
from kiosklib.discovery.protocol import SERVICE
from kiosklib.forge.actions import ActionList, CreateTextWithUserAndModeAction, CustomAction, ExternalAction, InstallPackagesAction
from kiosklib.forge.actions import ReplaceTextAction
from kiosklib.forge.steps.base import ForgeContext, ForgeStep
from kiosklib.runtime.network import interfaces_unused_disable, wifi_boost


class NetworkCardsStep(ForgeStep):
	"""Disables the network cards that are not in use."""

	def _build(self, context : ForgeContext, script : ActionList) -> None:
		kiosk = context.kiosk

		# Disable unused network connections as they cause spurious "Network unreachable" errors that often break apt upgrades.
		# NOTE: All unconnected (NO-CARRIER) network cards are disabled as Linux tries to route packets through them.  The kind
		# NOTE: of card that the kiosk is set up to use (Wi-Fi or Ethernet) is never disabled as it may not have connected yet.
		# NOTE: The same thing is done on every boot in the 'KioskConfig.py' script, which runs as root.
		def network_cards_disable() -> None:
			for name in interfaces_unused_disable(context.runner, bool(kiosk.wifi_name.data)):
				context.logger.write(f"     Disabled unused network card '{name}'.")

		script += CustomAction("Disabling unused network cards to avoid 'Network unreachable' errors.", network_cards_disable)
		del network_cards_disable


class FirewallStep(ForgeStep):
	"""Enables the firewall, which only lets Secure Shell (ssh) through."""

	def _build(self, context : ForgeContext, script : ActionList) -> None:
		# Configure and activate firewall, allowing only SSH at port 22.
		script += CustomAction("Configuring firewall:", lambda: None)
		script += ExternalAction("... Disabling firewall log.", "ufw logging off")
		script += ExternalAction("... Allowing SSH through firewall.", "ufw allow ssh")
		script += ExternalAction("... Enabling firewall.", "ufw --force enable")


class SecureShellStep(ForgeStep):
	"""Installs the Secure Shell (ssh) server, which only accepts the public key of the user (no passwords)."""

	def applies(self, context : ForgeContext) -> bool:
		return bool(context.kiosk.ssh_key_public.data)

	def _build(self, context : ForgeContext, script : ActionList) -> None:
		kiosk = context.kiosk
		paths = context.paths

		# ...Install SSH public key, if any, so that the user can SSH into the box as 'kiosk' in case of errors or other issues.
		script += CustomAction("Configuring Secure Shell (ssh):", lambda: None)

		# Install and configure SSH server to require a key and disallow root access if a public key is specified.
		# ...Install OpenSSH server.
		script += InstallPackagesAction("... Installing OpenSSH server.", ["openssh-server"])

		# ...Limit root login to key authentication only if the kiosk is managed (the default is: no login).
		if not kiosk.managed.data:
			script += ReplaceTextAction(
				"... Disabling root login completely.",
				"/etc/ssh/sshd_config",
				"#PermitRootLogin prohibit-password",
				"PermitRootLogin no"
			)

		#...Disable password-only authentication if not already disabled.
		script += ReplaceTextAction(
			"... Disabling SSH password authentication altogether.",
			"/etc/ssh/sshd_config",
			"#PasswordAuthentication yes",
			"PasswordAuthentication no"
		)

		#...Disable empty passwords (probably redundant, but it doesn't hurt).
		script += ReplaceTextAction(
			"... Disabling empty SSH password login.",
			"/etc/ssh/sshd_config",
			"#PermitEmptyPasswords no",
			"PermitEmptyPasswords no"
		)

		# Install public SSH key for the 'kiosk' user.
		script += CreateTextWithUserAndModeAction(
			"... Installing public SSH key for the kiosk user.",
			paths.join(".ssh/authorized_keys"),
			paths.user,
			stat.S_IRUSR | stat.S_IWUSR,
			kiosk.ssh_key_public.data + os.linesep
		)

		if kiosk.managed.data:
			# Install public SSH key in /root/.ssh to enable passwordless root logins for KioskForge management operations.
			script += CreateTextWithUserAndModeAction(
				"... Installing public SSH key for root user.",
				"/root/.ssh/authorized_keys",
				"root",
				stat.S_IRUSR | stat.S_IWUSR,
				kiosk.ssh_key_public.data + os.linesep
			)


class WifiBoostStep(ForgeStep):
	"""Disables the power-saving mode of the Wi-Fi card, which makes Wi-Fi both faster and more stable."""

	def applies(self, context : ForgeContext) -> bool:
		return bool(context.kiosk.wifi_name.data) and context.kiosk.wifi_boost.data

	def _build(self, context : ForgeContext, script : ActionList) -> None:
		# Disable Wi-Fi power-saving mode, something that can cause Wi-Fi instability and slow down the Wi-Fi network a lot.
		# NOTE: I initially did this via a @reboot cron job, but it didn't work as cron was run too early.
		# NOTE: Package 'iw' is needed to disable power-saving mode on a specific network card.
		script += CustomAction("Enabling Wi-Fi Boost:", lambda: None)
		script += InstallPackagesAction("... Installing tools to disable Wi-Fi power-saving mode.", ["iw"])
		script += CustomAction("... Disabling Wi-Fi power-saving mode.", lambda: wifi_boost(context.runner, True))


class DiscoveryStep(ForgeStep):
	"""Makes the kiosk discoverable, and manageable, from the LAN (the 'managed' option)."""

	def applies(self, context : ForgeContext) -> bool:
		return context.kiosk.managed.data

	def _build(self, context : ForgeContext, script : ActionList) -> None:
		paths = context.paths

		script += CustomAction("Configuring kiosk as manageable by KioskForge:", lambda: None)

		# Allow discovery requests through the firewall: UDP datagrams sent to the discovery port from a private address.
		# NOTE: The rules open one port only, not all UDP ports, and they accept requests from all three private (LAN)
		# NOTE: address ranges instead of the LAN that the kiosk happens to be forged on: A kiosk is typically moved to
		# NOTE: another LAN once it has been forged and the size of that LAN (/24, /16, etc.) is not known in advance.
		for network in ["10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16"]:
			script += ExternalAction(
				f"... Opening firewall for discovery requests from private network {network}.",
				f"ufw allow in proto udp from {network} to any port {SERVICE}"
			)

		# Create '~root/.hushlogin' to silence the Ubuntu login Message of the Day (MOTD) scripts.
		# NOTE: To see the MOTD system status info, use the Ubuntu command 'landscape-sysinfo'.
		script += CreateTextWithUserAndModeAction(
			"... Creating ~root/.hushlogin to enable silent logins for management purposes.",
			"/root/.hushlogin",
			"root",
			stat.S_IRUSR | stat.S_IWUSR | stat.S_IRGRP,
			""
		)

		# Run 'KioskDiscoveryServer.py' on every boot by creating a suitable 'systemd' service to start it.
		lines  = TextBuilder()
		lines += "[Unit]"
		lines += "Description=KioskForge: LAN Broadcast Identity Server"
		lines += "After=network-online.target"
		lines += "Before=multi-user.target"
		lines += ""
		lines += "[Service]"
		lines += "Type=simple"
		lines += "Restart=on-failure"
		lines += "ExecStart="
		lines += f"ExecStart={paths.script('KioskDiscoveryServer.py')}"
		lines += ""
		lines += "[Install]"
		lines += "WantedBy=multi-user.target"
		script += CreateTextWithUserAndModeAction(
			"... Creating systemd service to start LAN broadcast server.",
			"/etc/systemd/system/kiosk-broadcast-server.service",
			"root",
			stat.S_IRUSR | stat.S_IWUSR | stat.S_IRGRP | stat.S_IWGRP | stat.S_IROTH,
			lines.text
		)
		del lines

		# Enable AND start 'kiosk-server' systemd service so that it runs immediately and also on every future boot.
		script += ExternalAction(
			"... Enabling and starting systemd kiosk-broadcast-server service.",
			"systemctl enable --now kiosk-broadcast-server.service"
		)
