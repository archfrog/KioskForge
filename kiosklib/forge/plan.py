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

# Library module that defines the forge process: The complete, ordered list of steps that turn a freshly installed Ubuntu Server
# into a kiosk, and the function that turns these steps into a script for a particular kiosk.
#
# To add something to the forge process, write a new step (see 'kiosklib.forge.steps.base') and insert it in 'FORGE_STEPS'.

# Import Python v3.x's type hints as these are used extensively in order to allow MyPy to perform static checks on the code.
from typing import List, Optional

from kiosklib.core.errors import KioskError
from kiosklib.forge.script import Script
from kiosklib.forge.steps.base import ForgeContext, ForgeStep
from kiosklib.forge.steps.boot import BootServiceStep, FlushStep, OwnershipStep, ScheduleStep
from kiosklib.forge.steps.desktop import AudioStep, AutoLoginStep, ChromiumStep, WaylandSessionStep, WaylandStep, X11Step
from kiosklib.forge.steps.network import DiscoveryStep, FirewallStep, NetworkCardsStep, SecureShellStep, WifiBoostStep
from kiosklib.forge.steps.storage import SwapFileStep, WearReductionStep
from kiosklib.forge.steps.system import GpioStep, LocaleStep, PackageListsStep, PackageManagerStep, PowerSavingStep
from kiosklib.forge.steps.system import UnattendedUpgradesStep, UnwantedPackagesStep, UpgradeStep, UserPackagesStep, UserShellStep

# The types of kiosk that the forge process knows how to make.
KIOSK_TYPES = ["cli", "x11", "web", "web-wayland"]

# The steps of the forge process.  NOTE: The order matters a great deal, be very careful when changing it!
FORGE_STEPS : List[ForgeStep] = [
	# Prepare the system for the forge process.
	PackageManagerStep(),
	UserShellStep(),
	UnattendedUpgradesStep(),
	PowerSavingStep(),
	LocaleStep(),

	# Get the network in shape before anything is downloaded and installed.
	NetworkCardsStep(),
	PackageListsStep(),
	FirewallStep(),
	SecureShellStep(),

	# Configure the hardware and the optional features.
	GpioStep(),
	WifiBoostStep(),
	AudioStep(),
	DiscoveryStep(),

	# Bring the system up to date.
	UnwantedPackagesStep(),
	UpgradeStep(),

	# Configure the kiosk according to its type ('cli' type kiosks need nothing here, 'KioskStart.py' handles them completely).
	WaylandStep(),
	X11Step(),
	ChromiumStep(),
	UserPackagesStep(),

	# Start the kiosk on every boot.
	WaylandSessionStep(),
	AutoLoginStep(),

	# Configure the storage medium.
	SwapFileStep(),
	WearReductionStep(),

	# Schedule the maintenance and finish up.
	ScheduleStep(),
	OwnershipStep(),
	BootServiceStep(),
	FlushStep(),
]


def forge_script(context : ForgeContext, steps : Optional[List[ForgeStep]] = None) -> Script:
	"""Returns the script that forges the kiosk described by 'context'.  The script is not executed."""
	if context.kiosk.type.data not in KIOSK_TYPES:
		raise KioskError(f"Unknown kiosk type: {context.kiosk.type.data}")

	script = Script(context.logger, context.runner)
	for step in FORGE_STEPS if steps is None else steps:
		for action in step.actions(context):
			script += action
	return script
