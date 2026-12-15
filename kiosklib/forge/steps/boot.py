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

# The final steps of the forge process: The scheduled jobs, the service that runs on every boot, and the tidying up.

import stat

from kiosklib.core.builder import TextBuilder
from kiosklib.forge.actions import ActionList, CreateTextAction, CreateTextWithUserAndModeAction, ExternalAction
from kiosklib.forge.steps.base import ForgeContext, ForgeStep


class ScheduleStep(ForgeStep):
	"""Creates the cron jobs: Log vacuuming, signal cleanup, the daily maintenance, and the daily power off."""

	def _build(self, context : ForgeContext, script : ActionList) -> None:
		kiosk = context.kiosk
		paths = context.paths

		# Create cron job to compact system logs so these are compacted daily at reboot and at 05:00.
		# NOTE: The @reboot ensures the journals are vacuumed if the kiosk is rebooted on a daily basis, the time of 05:00 ensures
		# NOTE: the journals are vacuumed even if the kiosk is never updated and therefore perhaps never rebooted.
		lines  = TextBuilder()
		lines += "# Cron jobs to compact system logs using journalctl."
		lines += f"@reboot\t\troot\tsleep 5m; /usr/bin/journalctl --vacuum-size={kiosk.vacuum_size.data}M"
		lines += f"00 05 * * *\troot\t/usr/bin/journalctl --vacuum-size={kiosk.vacuum_size.data}M"
		script += CreateTextWithUserAndModeAction(
			"Creating cron job to vacuum system logs at every boot and every night at 05:00.",
			"/etc/cron.d/kiosk-vacuum-logs",
			"root",
			stat.S_IRUSR | stat.S_IWUSR | stat.S_IRGRP | stat.S_IROTH,
			lines.text
		)
		del lines

		# Create cron job to clear out the /home/kiosk/.signals folder for old, stale sentinel files.
		lines  = TextBuilder()
		lines += f"# Cron job to clean the {paths.signals} folder."
		lines += f"@reboot\t\troot\trm -fr {paths.signals}/*"
		script += CreateTextWithUserAndModeAction(
			"Creating cron job to clean up the KioskForge signals folder at every boot.",
			"/etc/cron.d/kiosk-clean-signals",
			"root",
			stat.S_IRUSR | stat.S_IWUSR | stat.S_IRGRP | stat.S_IROTH,
			lines.text
		)
		del lines

		# Create cron job to purge, update, upgrade, clean, and reboot/shutdown the system every day at the given time.
		if kiosk.upgrade_time.data:
			lines  = TextBuilder()
			lines += "# Cron job to upgrade, clean, and reboot the system every day."
			lines += f"{kiosk.upgrade_time.data[3:5]} {kiosk.upgrade_time.data[0:2]} * * *\troot\t{paths.script('KioskUpdate.py')}"
			script += CreateTextWithUserAndModeAction(
				"Creating cron job to upgrade system once a day at the configured time.",
				"/etc/cron.d/kiosk-upgrade-system",
				"root",
				stat.S_IRUSR | stat.S_IWUSR | stat.S_IRGRP | stat.S_IROTH,
				lines.text
			)
			del lines

		# Create cron job to power off the system at a given time (only usable when the kiosk is manually turned on again).
		if kiosk.poweroff_time.data:
			lines  = TextBuilder()
			lines += "# Cron job to shut down the kiosk machine nicely every day."
			lines += f"{kiosk.poweroff_time.data[3:5]} {kiosk.poweroff_time.data[0:2]} * * *\troot\tpoweroff"
			script += CreateTextAction(
				"Creating cron job to power off the system every day at the configured time.",
				"/etc/cron.d/kiosk-power-off",
				lines.text
			)
			del lines


class OwnershipStep(ForgeStep):
	"""Makes the kiosk user the owner of everything in its home folder."""

	def _build(self, context : ForgeContext, script : ActionList) -> None:
		paths = context.paths

		# Change ownership of all files in the user's home dir to that of the user as we create a few files as sudo (root).
		script += ExternalAction(
			"Setting the owner of all files in the kiosk home directory to 'kiosk'.",
			f"chown -R {paths.owner} {paths.home}"
		)


class BootServiceStep(ForgeStep):
	"""Creates the service that runs 'kiosk-booter.py' and then 'KioskConfig.py' on every boot."""

	def _build(self, context : ForgeContext, script : ActionList) -> None:
		paths = context.paths

		# Run 'KioskConfig.py' from 'kiosk-booter.py' at boot by creating a suitable systemd service to run both.
		# NOTE: The ConditionPathExists line is there to ensure that only ONE copy of kiosk-booter.py is ever launched.
		# NOTE: I'll probably die not knowing why systemd does not offer this feature on its own.
		lines  = TextBuilder()
		lines += "[Unit]"
		lines += "Description=KioskForge: Upgrader and Configurator"
		lines += "After=pipewire.service"
		lines += "After=pipewire-pulse.service"
		lines += "After=multi-user.target"
		lines += f"ConditionPathExists=!{paths.signal('kiosk-booter-launch.flag')}"
		lines += ""
		lines += "[Service]"
		lines += "Type=oneshot"
		lines += "Restart=no"
		lines += "RemainAfterExit=yes"
		lines += f"ExecStart={paths.script('kiosk-booter.py')} {paths.script('KioskConfig.py')}"
		lines += f"ExecStartPost=/usr/bin/touch {paths.signal('kiosk-booter-launch.flag')}"
		lines += ""
		lines += "[Install]"
		lines += "WantedBy=multi-user.target"
		script += CreateTextWithUserAndModeAction(
			"Configuring systemd to run kiosk-booter.py then KioskConfig.py on every boot.",
			"/etc/systemd/system/kiosk-booter.service",
			"root",
			stat.S_IRUSR | stat.S_IWUSR | stat.S_IRGRP | stat.S_IROTH,
			lines.text
		)
		del lines

		# Enable 'kiosk-booter' systemd service so that it runs on every future boot.
		script += ExternalAction(
			"... Enabling systemd kiosk-booter service.",
			"systemctl enable kiosk-booter.service"
		)


class FlushStep(ForgeStep):
	"""Writes everything to the storage medium before the kiosk is rebooted."""

	def _build(self, context : ForgeContext, script : ActionList) -> None:
		# Synchronize all changes to disk (may take a while on microSD cards).
		script += ExternalAction(
			"Flushing disk buffers before rebooting (may take a while on a slow medium).",
			"sync"
		)
