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

# Library module that launches the program of an X11 kiosk (Chromium or the user's application), monitors it, and restarts it
# when it exits or has been idle for too long.

# Import Python v3.x's type hints as these are used extensively in order to allow MyPy to perform static checks on the code.
from typing import List, Optional

import abc
import posixpath
import shlex
import shutil
import subprocess
import time

from kiosklib.config.kiosk import Kiosk
from kiosklib.core.builder import TextBuilder
from kiosklib.core.errors import KioskError
from kiosklib.core.invoke import Runner
from kiosklib.core.logger import Logger
from kiosklib.core.paths import KIOSK, KioskPaths
from kiosklib.runtime.signal import Signal

# The name of the signal that asks the monitor to shut down (it is created by the daily maintenance).
SHUTDOWN_SIGNAL = "KioskDesktop-shutdown"


class Program(abc.ABC):
	"""An abstraction of a program that can be invoked and monitored by the Monitor class."""

	def __init__(self, kiosk : Kiosk, paths : KioskPaths = KIOSK):
		self._kiosk = kiosk
		self._paths = paths

	@property
	@abc.abstractmethod
	def command(self) -> List[str]:
		raise NotImplementedError("Abstract method called")

	@property
	@abc.abstractmethod
	def description(self) -> str:
		raise NotImplementedError("Abstract method called")


class ChromiumProgram(Program):
	"""A concrete implemention of the Chromium browser."""

	@property
	def command(self) -> List[str]:
		"""Builds the Chromium command-line."""
		# Build the Chromium command line with a horde of options (I don't know which ones work and which don't...).
		# NOTE: Chromium does not complain about any of the options listed below!
		command  = TextBuilder()
		command += shutil.which("chromium") or "chromium"
		command += "--kiosk"
		command += "--fast"
		command += "--fast-start"
		command += "--start-maximised"
		command += "--noerrdialogs"
		command += "--no-first-run"
		command += "--enable-pinch"
		command += "--touch-events=enabled"
		command += "--overscroll-history-navigation=disabled"
		command += "--disable-features=TouchpadOverscrollHistoryNavigation"
		command += "--overscroll-history-navigation=0"
		command += "--disable-restore-session-state"
		command += "--disable-infobars"
		command += "--disable-crashpad"

		# Enable automatic autoplay of videos, if requested by the user.
		if self._kiosk.chromium_autoplay.data:
			command += "--autoplay-policy=no-user-gesture-required"

		# Use the /tmp folder for the disk cache, if kiosk wear reduction has been enabled.
		if self._kiosk.wear_reduction.data:
			command += "--disk-cache-dir=/tmp/Chromium"

		# Append the URL of the website, local or online, to be browsed.
		command += self._kiosk.command.data

		return command.list

	@property
	def description(self) -> str:
		return "Chromium web browser"


class CustomProgram(Program):
	"""A concrete implementation of a user-specified program (command=)."""

	@property
	def command(self) -> List[str]:
		"""Builds the user-specified command's command-line."""
		try:
			strings = shlex.split(self._kiosk.command.data)
		except ValueError as that:
			raise KioskError(f"Malformed value in 'command' option ({that}): {self._kiosk.command.data}") from that
		if not strings:
			raise KioskError("Empty value in 'command' option")
		# NOTE: The program is relative to the home folder of the kiosk user unless it is an absolute path.
		return [posixpath.normpath(posixpath.join(self._paths.home, strings[0]))] + strings[1:]

	@property
	def description(self) -> str:
		return "user-defined program"


class Monitor:
	"""A simple monitor that terminates the program if it times out and/or restarts the invoked program (also on crashes).

	   The monitor runs until the shutdown signal is created, at which point it terminates the program, removes the signal
	   (which tells the sender that the request has been honored), and returns.
	"""

	def __init__(
		self,
		logger : Logger,
		runner : Runner,
		program : Program,
		timeout : int,
		signal : Optional[Signal] = None,
		startup : float = 15.0,
		interval : float = 1.0,
		grace : float = 10.0
	) -> None:
		"""
			runner  : Used to query and reset the idle time of X11 (the program itself is started directly).
			timeout : The number of seconds of idle time before the program is restarted (0 = never).
			signal  : The signal that asks the monitor to shut down.
			startup : The number of seconds that the program is given to start up before its idle time is checked.  This is
			          also the minimum number of seconds between two launches of a program that keeps crashing.
			interval: The number of seconds between each check of the program.
			grace   : The number of seconds that the program is given to exit, when terminated, before it is killed.
		"""
		self.__logger = logger
		self.__runner = runner
		self.__program = program
		self.__timeout = timeout
		self.__signal = signal or Signal(SHUTDOWN_SIGNAL)
		self.__startup = startup
		self.__interval = interval
		self.__grace = grace

	def x_idle_time(self) -> int:
		"""Returns the total number of seconds (with no fraction) of idle time since the X server was last busy."""
		result = self.__runner.run("xprintidle")
		if result.status != 0:
			raise KioskError("Unable to get idle time from X11 window manager")
		try:
			return int(result.output) // 1000
		except ValueError as that:
			raise KioskError(f"Unable to parse idle time from X11 window manager: {result.output}") from that

	def _start(self) -> "subprocess.Popen[bytes]":
		"""Launches the program in the background as a detached process."""
		try:
			# pylint: disable-next=consider-using-with
			return subprocess.Popen(self.__program.command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
		except OSError as that:
			raise KioskError(
				f"Unable to start {self.__program.description}: {that.strerror or 'Unknown OS error'}"
			) from that
		except (subprocess.SubprocessError, ValueError) as that:
			raise KioskError("Unable to start " + self.__program.description) from that

	def _stop(self, process : "subprocess.Popen[bytes]") -> None:
		"""Terminates the program, if it is still running, and waits for it to exit so that it never becomes a zombie."""
		if process.poll() is not None:
			return

		process.terminate()
		try:
			process.wait(self.__grace)
		except subprocess.TimeoutExpired:
			# The program ignores polite requests so kill it.
			process.kill()
			process.wait()

	def _sleep(self, seconds : float) -> None:
		"""Sleeps for the specified number of seconds or until asked to shut down, whichever comes first."""
		deadline = time.monotonic() + seconds
		while not self.__signal.exists:
			remaining = deadline - time.monotonic()
			if remaining <= 0:
				break
			time.sleep(min(self.__interval, remaining))

	def _watch(self, process : "subprocess.Popen[bytes]") -> None:
		"""Returns when the program must be restarted (it has exited or been idle for too long) or when asked to shut down."""
		started = time.monotonic()
		while not self.__signal.exists:
			# Wait one second between checking if the program should be restarted.
			time.sleep(self.__interval)

			# If the program has exited (crashed or simply ended), return to restart it.
			# NOTE: 'poll()' returns None while the program is running and the exit code, which may be zero, once it has exited.
			status = process.poll()
			if status is not None:
				self.__logger.error(f"Restarting {self.__program.description} after it exited with status {status}.")

				# Don't restart a program that crashes right away more than once every 'startup' seconds.
				self._sleep(self.__startup - (time.monotonic() - started))
				return

			# Let the program start completely before we begin to check if it has been idle for too long.
			if time.monotonic() - started < self.__startup:
				continue

			# If the app has been idle for more than N seconds, terminate the program and return to restart it.
			if self.__timeout and self.x_idle_time() >= self.__timeout:
				self._stop(process)

				# Reset X11's idle timer to ensure that inaccuracies do not accumulate over time.
				self.__runner.run_safe("xset s reset")
				return

	def run(self) -> None:
		"""Launches the program and keeps it running until asked to shut down."""
		try:
			# Launch the program forever (until this script is asked to shut down), restarting it if terminated or crashed.
			while not self.__signal.exists:
				process = self._start()
				try:
					self._watch(process)
				finally:
					# Terminate the program if it is still running.
					self._stop(process)
		finally:
			# Remove the signal once we've performed the requested task.
			self.__signal.remove()
