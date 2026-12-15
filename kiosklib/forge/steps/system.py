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

# The steps of the forge process that configure the operating system itself: Package managers, locale, power saving, and so on.

import stat

from kiosklib.core.builder import TextBuilder
from kiosklib.forge.actions import ActionList, AppendTextAction, AptAction, CreateTextWithUserAndModeAction, CustomAction, ExternalAction
from kiosklib.forge.actions import InstallPackagesAction, PurgePackagesAction, RemoveFolderAction, ReplaceTextAction
from kiosklib.forge.steps.base import ForgeContext, ForgeStep


class PackageManagerStep(ForgeStep):
	"""Stops the package managers ('apt' and 'snap') from doing things on their own and from asking questions."""

	def _build(self, context : ForgeContext, script : ActionList) -> None:
		script += CustomAction("Preparing system for forge process:", lambda: None)

		# Stop the unattended-packages package as it causes endless problems for people using apt programmatically.
		script += ExternalAction("... Stopping service unattended-upgrades.", "systemctl stop unattended-upgrades")

		# Instruct snap to never upgrade by itself (we upgrade in the 'KioskUpdate.py' script, which honors 'upgrade_time=HH:MM').
		# NOTE: Putting all AUTOMATIC snap upgrades on hold does NOT prevent installing new snaps: Tested and verified.
		script += ExternalAction("... Disabling automatic upgrades of snaps.", "snap refresh --hold")

		# Set environment variable on every boot to stop dpkg from running interactively.
		lines  = TextBuilder()
		lines += 'DEBIAN_FRONTEND="noninteractive"'
		script += AppendTextAction(
			"... Configuring 'apt', etc. to never interact with the user.",
			"/etc/environment",
			lines.text
		)
		del lines

		# Disable interactive activity from needrestart (otherwise it could get stuck in a TUI dialogue during an upgrade).
		script += ReplaceTextAction(
			"... Configuring 'needrestart' to never interact with the user.",
			"/etc/needrestart/needrestart.conf",
			"#$nrconf{restart} = 'i';",
			"$nrconf{restart} = 'a';"
		)

		# Configure 'apt' to never update package lists on its own: This is done during the optional daily maintenance cron job.
		script += ReplaceTextAction(
			"... Configuring 'apt' to never update package lists automatically.",
			"/etc/apt/apt.conf.d/10periodic",
			'APT::Periodic::Update-Package-Lists "1";',
			'APT::Periodic::Update-Package-Lists "0";'
		)

		# Create file instructing 'apt' to never replace existing local configuration files during upgrades.
		lines  = TextBuilder()
		lines += '// Instruct dpkg to never replace existing local configuration files during upgrades.'
		lines += '// See https://raphaelhertzog.com/2010/09/21/debian-conffile-configuration-file-managed-by-dpkg/'
		lines += 'Dpkg::Options {'
		lines += '    "--force-confdef";'
		lines += '    "--force-confold";'
		lines += '}'
		script += CreateTextWithUserAndModeAction(
			"... Instructing 'dpkg' to keep existing configuration files on upgrades.",
			"/etc/apt/apt.conf.d/00local",
			"root",
			stat.S_IRUSR | stat.S_IWUSR | stat.S_IRGRP | stat.S_IROTH,
			lines.text
		)
		del lines


class UserShellStep(ForgeStep):
	"""Makes logins quiet and adds the 'kiosklog' command to the shell of the kiosk user."""

	def _build(self, context : ForgeContext, script : ActionList) -> None:
		paths = context.paths

		# Create ~kiosk/.bash_aliases to add the 'kiosklog' command used for quickly viewing the Kiosk*.py log entries.
		lines  = TextBuilder()
		lines += "#!/usr/bin/bash"
		lines += "# Function that displays all syslog entries made by Kiosk*.py."
		lines += "kiosklog() {"
		lines += "\t# Use 'kiosklog -p 3' only see kiosk-related errors, instead of all messages."
		lines += "\tjournalctl -o short-iso $* | grep -F Kiosk | grep -Fv systemd\\["
		lines += "}"
		script += CreateTextWithUserAndModeAction(
			"Creating 'kiosklog' command for the kiosk user to enable status discovery.",
			paths.join(".bash_aliases"),
			paths.user,
			stat.S_IRUSR | stat.S_IWUSR | stat.S_IRGRP | stat.S_IROTH,
			lines.text
		)

		# Create '~kiosk/.hushlogin' to silence the Ubuntu login Message of the Day (MOTD) scripts.
		# NOTE: To see the MOTD system status info, use the Ubuntu command 'landscape-sysinfo'.
		script += CreateTextWithUserAndModeAction(
			"Creating .hushlogin to enable silent logins.",
			paths.join(".hushlogin"),
			paths.user,
			stat.S_IRUSR | stat.S_IWUSR | stat.S_IRGRP | stat.S_IROTH,
			""
		)


class UnattendedUpgradesStep(ForgeStep):
	"""Removes the unattended upgrades, which are replaced by the daily maintenance done by 'KioskUpdate.py'."""

	def _build(self, context : ForgeContext, script : ActionList) -> None:
		# Uninstall package unattended-upgrades as I couldn't get it to work even after spending many hours on it.
		# NOTE: Remove unattended-upgrades very early on as it likes to interfere with APT and the package manager.
		script += PurgePackagesAction("Purging package unattended-upgrades.", ["unattended-upgrades"])
		script += RemoveFolderAction("Removing remains of package unattended-upgrades.", "/var/log/unattended-upgrades")


class PowerSavingStep(ForgeStep):
	"""Stops the system from ever going to sleep."""

	def _build(self, context : ForgeContext, script : ActionList) -> None:
		# Disable the four forms of power saving states (sleep, suspend, hibernation, and hybrid sleep) to avoid issues with
		# kiosks that seemingly cease to function or take a while to react after an hour or two of idle time.
		# NOTE: I never ever suspected that a SERVER distro would enable these states by default!  I am astonished!
		script += ExternalAction(
			"Disabling sleep, suspend, hibernation, and hybrid sleep.",
			"systemctl mask sleep.target suspend.target hibernate.target hybrid-sleep.target"
		)


class LocaleStep(ForgeStep):
	"""Installs and selects the locale of the kiosk."""

	def _build(self, context : ForgeContext, script : ActionList) -> None:
		kiosk = context.kiosk

		# Install US English and user-specified locales (purge all others).
		script += CustomAction("Configuring system locale:", lambda: None)
		script += ExternalAction("... Generating system locales.", f"locale-gen --purge en_US.UTF-8 {kiosk.locale.data}")
		# Configure system to use user-specified locale (keep messages and error texts in US English).
		script += ExternalAction("... Setting system locale.", f"update-locale LANG={kiosk.locale.data} LC_MESSAGES=en_US.UTF-8")


class PackageListsStep(ForgeStep):
	"""Updates the lists of available packages, which must be done before any package is installed."""

	def _build(self, context : ForgeContext, script : ActionList) -> None:
		# Update package lists to avoid getting all sorts of bizarre HTTP errors due to outdated package lists.
		# NOTE: If this step is left out, you risk getting tons of HTTP 404 errors when trying to install, say, the audio packages.
		script += AptAction("Updating package lists before installing anything.", "apt-get update")


class GpioStep(ForgeStep):
	"""Grants the kiosk user access to the GPIO headers of the Raspberry Pi."""

	def _build(self, context : ForgeContext, script : ActionList) -> None:
		# Create udev rule to grant the kiosk user access to the Raspberry Pi 4B and 5 GPIO chips (the various headers).
		# NOTE: The kiosk user has already been added to the 'gpio' group by the CloudInit part set up by KioskForge.py.
		# NOTE: https://oneuptime.com/blog/post/2026-03-02-how-to-configure-gpio-access-on-ubuntu-for-raspberry-pi/view
		lines  = TextBuilder()
		lines += '# Allow members of the gpio group to access GPIO character devices.'
		lines += 'SUBSYSTEM=="gpio", KERNEL=="gpiochip*", GROUP="gpio", MODE="0660"'
		lines += ''
		lines += '# Also allow access to the GPIO export interface (for legacy support).'
		lines += 'SUBSYSTEM=="gpio", GROUP="gpio", MODE="0660"'
		script += CreateTextWithUserAndModeAction(
			"Enabling kiosk access to the various GPIO headers.",
			"/etc/udev/rules.d/99-gpio.rules",
			"root",
			stat.S_IRUSR | stat.S_IWUSR | stat.S_IRGRP | stat.S_IROTH,
			lines.text
		)
		del lines


class UnwantedPackagesStep(ForgeStep):
	"""Removes a few packages that serve no purpose on a kiosk."""

	def _build(self, context : ForgeContext, script : ActionList) -> None:
		# Remove some packages that we don't need in kiosk mode to save a tiny bit of memory.
		script += PurgePackagesAction("Purging unwanted packages.", ["modemmanager", "open-vm-tools", "needrestart"])


class UpgradeStep(ForgeStep):
	"""Upgrades all packages and snaps by running the daily maintenance once."""

	def _build(self, context : ForgeContext, script : ActionList) -> None:
		paths = context.paths

		# Clean, Update, and upgrade the system (including snaps)
		script += ExternalAction("Upgrading system (packages and snaps).", f"{paths.script('KioskUpdate.py')} --initial")


class UserPackagesStep(ForgeStep):
	"""Installs the extra packages, if any, that the user has asked for using the 'user_packages' option."""

	def applies(self, context : ForgeContext) -> bool:
		return bool(context.kiosk.user_packages.data)

	def _build(self, context : ForgeContext, script : ActionList) -> None:
		kiosk = context.kiosk

		# If the user_packages option is specified, install the extra package(s).
		script += InstallPackagesAction("Installing user-specified (custom) packages", kiosk.user_packages.data.split())
