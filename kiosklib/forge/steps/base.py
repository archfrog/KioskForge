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

# Library module with the building blocks of the forge process: The context that describes the kiosk being forged and the base
# class of the steps that the forge process is made up of.

# Import Python v3.x's type hints as these are used extensively in order to allow MyPy to perform static checks on the code.
from typing import List

import abc

from kiosklib.config.kiosk import Kiosk
from kiosklib.core.invoke import Runner
from kiosklib.core.logger import Logger
from kiosklib.core.paths import KIOSK, KioskPaths
from kiosklib.forge.actions import Action, ActionList
from kiosklib.runtime.system import system_get


class ForgeContext:
	"""Everything that a step needs to know in order to decide what must be done to forge the kiosk."""

	def __init__(self, kiosk : Kiosk, logger : Logger, runner : Runner, board : str = "", paths : KioskPaths = KIOSK) -> None:
		"""
			kiosk : The options of the kiosk.
			logger: Where steps report what they do while the script is being executed.
			runner: Used by steps that need to examine the system (in order to decide what to do) or to change it.
			board : The Raspberry Pi board that the kiosk runs on: 'Pi 4B', 'Pi 5', or an empty string if unknown.
			paths : The name of the kiosk user and the location of everything in the home folder of that user.
			system: (Inferred from the running system.) The pretty name of the operating system that we're running on.
		"""
		self.__kiosk = kiosk
		self.__logger = logger
		self.__runner = runner
		self.__board = board
		self.__paths = paths
		self.__system = system_get()

	@property
	def kiosk(self) -> Kiosk:
		return self.__kiosk

	@property
	def logger(self) -> Logger:
		return self.__logger

	@property
	def runner(self) -> Runner:
		return self.__runner

	@property
	def board(self) -> str:
		return self.__board

	@property
	def paths(self) -> KioskPaths:
		return self.__paths

	@property
	def system(self) -> str:
		return self.__system


class ForgeStep(abc.ABC):
	"""
		A self-contained part of the forge process, for instance 'configure the firewall' or 'create the swap file'.

		A step does not change anything by itself: It examines the kiosk options and returns the actions that must be executed.
		A derived class implements '_build()' and, if the step is only relevant to some kiosks, 'applies()'.
	"""

	def applies(self, context : ForgeContext) -> bool:
		"""Returns True if the step is relevant to the kiosk being forged."""
		del context
		return True

	def actions(self, context : ForgeContext) -> List[Action]:
		"""Returns the actions of the step, in the order they must be executed, or an empty list if the step does not apply."""
		if not self.applies(context):
			return []

		script = ActionList()
		self._build(context, script)
		return script.actions

	@abc.abstractmethod
	def _build(self, context : ForgeContext, script : ActionList) -> None:
		"""Adds the actions of the step to 'script'.  Only called if the step applies."""
		raise NotImplementedError("Abstract method called")
