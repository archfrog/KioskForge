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

# Import Python v3.x's type hints as these are used extensively in order to allow MyPy to perform static checks on the code.
import timeit

from kiosklib.core.errors import Error, KioskError
from kiosklib.core.invoke import Result, Runner
from kiosklib.core.logger import Logger
from kiosklib.forge.actions import ActionList


def elapsed_format(seconds : float) -> str:
	"""Formats a number of seconds as HH:MM:SS."""
	(minutes, seconds) = divmod(int(seconds), 60)
	(hours, minutes)   = divmod(minutes, 60)
	return f"{hours:02d}:{minutes:02d}:{seconds:02d}"


class Script(ActionList):
	"""Simple abstraction of a sequence of actions that can be resumed from any point in the list of actions.

	   The actions start their programs, if any, through the 'runner' that the script is created with.
	"""

	def __init__(self, logger : Logger, runner : Runner, resume : int = 1) -> None:
		super().__init__()
		self.__logger = logger
		self.__runner = runner
		self.__resume = resume

	def execute(self) -> Result:
		"""Executes the actions in turn and stops at the first action that fails.  Returns the result of the last action."""
		result = Result()
		actions = self.actions

		# Check that the given resume value is valid.
		if self.__resume < 1 or self.__resume > len(actions):
			raise KioskError(f"Resume offset outside valid range of one through {len(actions)}")

		# Fetch current time to be able to show the delta for each script action.
		start = timeit.default_timer()

		# Execute each action in turn while handling exceptions and failures.
		self.__logger.write("STEP ELAPSED  ACTION")
		index = self.__resume
		for action in actions[self.__resume - 1:]:
			# Compute and display total running time until now.
			self.__logger.write(f"{index:4d} {elapsed_format(timeit.default_timer() - start)} {action.title}")

			# Increment step index.
			index += 1

			# Execute the current action.
			# NOTE: Actions report failures through their result but make sure that a stray error always ends up as a failure.
			try:
				result = action.execute(self.__runner)
			except Error as that:
				result = Result(1, that.text)

			# Report error and abort if the action failed.
			if result.status != 0:
				self.__logger.error(result.output)
				self.__logger.error("*** SCRIPT ABORTED DUE TO ABOVE ERROR")
				break

		# Output the total time it took to forge the kiosk.
		self.__logger.write(f"{index:4d} {elapsed_format(timeit.default_timer() - start)} FORGE PROCESS FINISHED")

		return result
