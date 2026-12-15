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

# The steps of the forge process that configure the storage medium: The swap file and the reduction of wear on the medium.

import stat

from kiosklib.core.builder import TextBuilder
from kiosklib.forge.actions import ActionList, AppendTextAction, AptAction, CreateTextWithUserAndModeAction, CustomAction, ExternalAction
from kiosklib.forge.actions import ReplaceTextAction
from kiosklib.forge.fstab import Filesystems
from kiosklib.forge.steps.base import ForgeContext, ForgeStep


class SwapFileStep(ForgeStep):
	"""Creates the swap file (the 'swap_size' option)."""

	def applies(self, context : ForgeContext) -> bool:
		return context.kiosk.swap_size.data > 0

	def _build(self, context : ForgeContext, script : ActionList) -> None:
		kiosk = context.kiosk

		# Create disk swap file in case the system gets very low on memory.
		script += CustomAction("Enabling disk swap file:", lambda: None)

		script += ExternalAction("... Allocating swap file.", f"fallocate -l {kiosk.swap_size.data}G /swapfile",)
		script += ExternalAction("... Setting permissions on new swap file.", "chmod 600 /swapfile")
		script += ExternalAction("... Formatting swap file.", "mkswap /swapfile")
		script += AppendTextAction(
			"... Creating '/etc/fstab' entry.",
			"/etc/fstab",
			"/swapfile\tnone\tswap\tsw\t0\t0\n"
		)


class WearReductionStep(ForgeStep):
	"""Moves swap and '/tmp' to memory to reduce the wear on the storage medium (the 'wear_reduction' option)."""

	def applies(self, context : ForgeContext) -> bool:
		return context.kiosk.wear_reduction.data

	def _build(self, context : ForgeContext, script : ActionList) -> None:
		script += CustomAction("Enabling wear reduction on system medium:", lambda: None)

		# Attempt to reduce wear on micro-SD storage by moving swap, /tmp, and /var/log to memory.
		# NOTE: See https://linuxblog.io/raspberry-pi-performance-add-zram-kernel-parameters/ for more information.
		script += AptAction("... Installing 'zram-tools' to configure compressed swap in memory.", "apt-get install -y zram-tools")

		# NOTE: Ubuntu Server 26.04.x enables ALGO= and PERCENT= in '/etc/default/zramswap', which Ubuntu Server 24.04.x doesn't.
		comment = '#' if context.system[:20] == "Ubuntu Server 24.04." else ''

		# Raspberry Pi's are generally rather limited on RAM so use zstd instead of lz4.
		script += ReplaceTextAction(
			"... Configuring zram swap to use the zstd compression algorithm.",
			"/etc/default/zramswap",
			comment + "ALGO=lz4",
			"ALGO=zstd"
		)

		# Fifty percent ZRAM swap space is too much on smaller Raspberry Pi's.  Let's reduce it to 25 percent.
		script += ReplaceTextAction(
			"... Configuring zram swap to use one quarter of available memory.",
			"/etc/default/zramswap",
			comment + "PERCENT=50",
			"PERCENT=25"
		)
		del comment

		# Configure the kernel for using the RAM swap file aggressively (to speed up the system and reduce media wear).
		# NOTE: See https://linuxblog.io/raspberry-pi-performance-add-zram-kernel-parameters/ for more information.
		lines  = TextBuilder()
		lines += "# Created by KioskForge to enable aggressive swap mode per the 'ram_boost=true' option."
		lines += "# See https://linuxblog.io/raspberry-pi-performance-add-zram-kernel-parameters/ for more information."
		lines += "vm.vfs_cache_pressure=500"
		lines += "vm.swappiness=100"
		lines += "vm.dirty_background_ratio=1"
		lines += "vm.dirty_ratio=50"
		script += CreateTextWithUserAndModeAction(
			"... Setting kernel swap mode to aggressive.",
			"/etc/sysctl.d/20-kiosk-zram-swap-aggressive.conf",
			"root",
			stat.S_IRUSR | stat.S_IWUSR | stat.S_IRGRP | stat.S_IROTH,
			lines.text
		)
		del lines

		def fstab_append_options_to_ext4() -> None:
			fstab = Filesystems()
			fstab.load("/etc/fstab")

			for mount in fstab.mounts:
				if mount.type != "ext4":
					continue

				# Add the 'noatime' (don't update access time) to the system 'ext4' partition (unless already present).
				mount.option_add("noatime")

				# Change commit value from the default (5) to 1,000 and add 'noatime' to reduce wear on the micro-SD even further.
				# NOTE: I don't dare increasing the commit value to 1,000 seconds as some kiosks are powered off abruptly.
				# See: https://forums.raspberrypi.com/viewtopic.php?t=328888 for more information.
				# mount.options = mount.options + "commit=1000"]

			fstab.save("/etc/fstab")

		script += CustomAction(
			"... Setting the 'noatime' flag on the system ext4 partition.",
			fstab_append_options_to_ext4
		)
		del fstab_append_options_to_ext4

		# Move /tmp to a RAM disk - we have no persistent data in /tmp and it SHOULD be wiped on every boot, anyway.
		# NOTE: Some KioskForge signals are created in the on-disk /tmp and later attempted read from the ramdisk /tmp...
		lines  = TextBuilder()
		lines += "tmpfs /tmp tmpfs defaults,noatime,size=256m 0 0"
		script += AppendTextAction("... Moving /tmp to an ad-hoc RAM disk.", "/etc/fstab", lines.text)
		del lines

		# Move /var/log to a RAM disk - most frequently, nobody looks at these logs anyway (I don't dare do this yet!).
		# NOTE: This would effectively mean losing all logs on every reboot, not very good for debugging and status checks.
		#lines  = TextBuilder()
		#lines += "tmpfs /var/log tmpfs defaults,noatime,nosuid,size=256m 0 0"
		#script += AppendTextAction("... Moving /var/log to a RAM disk.", "/etc/fstab", lines.text)
		#del lines
