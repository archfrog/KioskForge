#!/usr/bin/env python3
# This script runs at every boot and checks for the presence of 'KioskForge.zip' and 'Application.zip' in these places:
#
# 1. /home/kiosk    (This is for quickly upgrading a kiosk using the OpenSSH scp command.)
# 2. /boot/firmware (The FAT32 partition created by Raspberry Pi Imager during preparation of the installation medium.)
# 3. /dev/sd?1      (These are mounted in turn, checked, possibly used, and then unmounted again.)
#
# If either archive is found, it is unzipped, by this script (not InfoZip), to the apppropriate target location in /home/kiosk.
#
# NOTE:
# This may only use the standard Python library.  It cannot use any kiosk library functions as it runs before KioskForge has been
# installed.  Also, it is intended to remain fairly stable once it is completed so no external dependencies whatsoever.

import glob
import os
from pathlib import Path
import subprocess
import sys
from typing import List
import zipfile


class BooterError(Exception):
	"""Local exception instance used to avoid using Exception directly."""


def mount_handle(path : str) -> str:
	"""Returns a 'handle' (a unique string) that uniquely identifies the mount point of the given path."""
	stats = os.stat(path)
	return f"{stats.st_dev}-{stats.st_ino}"


def glob_unique(folders : List[str], pattern : str) -> str:
	"""Finds at most one occurence of the glob pattern 'pattern' in the list of folders.  Fails if multiple files were found."""
	result = []

	# Scan through all folders and find as many occurences of pattern as we can.
	mounts = {}
	for folder in folders:
		# Check that the folder hasn't already been processed as another mount point.
		try:
			handle = mount_handle(folder)
		except OSError:
			# The folder vanished or cannot be accessed (an USB key that was pulled out, for instance): Ignore it.
			continue
		if handle in mounts:
			continue
		mounts[handle] = True

		result += glob.glob(glob.escape(folder) + os.sep + pattern)

	# Raise an exception if more than one occurence found.
	match len(result):
		case 0:
			return ""
		case 1:
			return result[0]
		case _:
			raise BooterError(f"Multiple files matching '{pattern}' found")


class KioskBooter:
	"""The implementation of the kiosk booter script.  It installs any upgrades and then launches the specified script."""

	# NOTE: This script cannot use 'kiosklib' (see the top of this file) so the two default values below are duplicates of the
	# NOTE: values in 'kiosklib/core/paths.py'.  A unit test checks that they are the same.
	def __init__(self, home : str = "/home/kiosk", owner : str = "kiosk:kiosk", media : str = "/media") -> None:
		"""
			home : The home folder of the kiosk user, in which KioskForge and the user's application are installed.
			owner: The owner (user:group) of everything that is installed.
			media: The folder in which USB storage devices are mounted while they are being searched.
		"""
		self.home = home
		self.owner = owner
		self.media = media

	def mount_sources(self) -> List[str]:
		"""Mounts source USB storage devices, if any, and returns the list of mount points to unmount later on."""
		mounted = []
		for source in sorted(glob.glob("/dev/sd[a-z]1")):
			# If not a block device, ignore it.
			if not Path(source).is_block_device():
				continue

			# Create mount point in /media.
			# NOTE: The mount point is still there if the kiosk lost its power while this script was running, that's fine.
			target = self.media + os.sep + os.path.basename(source)
			# We need to read, delete, and glob so permission 0o700 it is.
			os.makedirs(target, mode=0o700, exist_ok=True)

			# Try to mount storage device.
			result = subprocess.run(["/usr/bin/mount", source, target], check=False)

			# Ignore the drive if it fails to mount: It may be the /boot/firmware partition on an USB key.
			if result.returncode != 0:
				self.remove_mount_point(target)
				continue

			# Ensure the device is unmounted later on.
			mounted.append(target)

		return mounted

	@staticmethod
	def remove_mount_point(target : str) -> None:
		"""Removes an empty mount point.  A mount point that cannot be removed is no reason to abort the boot process."""
		try:
			os.rmdir(target)
		except OSError:
			pass

	def unmount_sources(self, mounted : List[str]) -> None:
		"""Unmounts all mounted drives.  NOTE: Never fails as the kiosk must start even if a drive cannot be unmounted."""
		for mount in mounted:
			try:
				result = subprocess.run(["/usr/bin/umount", mount], check=False)
			except OSError as that:
				print(f"Error: Unable to unmount '{mount}': {that}")
				continue

			if result.returncode != 0:
				print(f"Error: Unable to unmount '{mount}'")
				continue

			self.remove_mount_point(mount)

	def install(self, mounted : List[str]) -> None:
		"""Installs the upgrades (KioskForge, the user's application, and/or the kiosk file) that can be found, if any."""
		# The list of glob patterns of where to search for archives.  Please notice that all USB keys are mounted above.
		# NOTE: We currently only look at the first partition (/dev/sdX1).  This is intentional to avoid pulling in files
		# NOTE: from all sorts of bizarre partitions and to ensure this sequence of checks is done fairly fast.
		# NOTE: Don't sort the entire list as we want to keep the input search order.
		locations = [self.home, "/boot/firmware"] + sorted(mounted)
		locations = [location for location in locations if os.path.isdir(location)]

		forge = self.home + os.sep + "KioskForge"

		# Find at most one "firmware" (KioskForge) archive (glob_unique raises an exception if multiple files are matched).
		firmware = glob_unique(locations, "KioskForge*.zip")
		if firmware:
			self.unzip_safely_and_delete(firmware, forge)

			# Copy the .kiosk file from the outdated kiosk, if any, to the new kiosk.
			if os.path.isfile(forge + ".old" + os.sep + "KioskForge.kiosk"):
				subprocess.run(["cp", "-p", forge + ".old" + os.sep + "KioskForge.kiosk", forge], check=True)

		# Find at most one "software" (Application) archive (glob_unique raises an exception if multiple files are matched).
		software = glob_unique(locations, "Application.zip")
		if software:
			self.unzip_safely_and_delete(software, self.home + os.sep + "Application")

		# Find at most one "settings" (KioskForge.kiosk) file (glob_unique raises an exception if multiple files are matched).
		settings = glob_unique(locations, "KioskForge.kiosk")
		if settings:
			subprocess.run(["cp", "-p", settings, forge], check=True)
			os.unlink(settings)

	def signal_finish(self) -> None:
		"""Signals that we're done upgrading the kiosk and the application.  ~kiosk/.bash_login waits for this file."""
		folder = self.home + os.sep + ".signals"
		flag = folder + os.sep + "kiosk-booter-finish.flag"

		# NOTE: The folder is created by the forge process but make sure it exists or the kiosk waits forever for the flag.
		if not os.path.isdir(folder):
			os.makedirs(folder, mode=0o700)
			subprocess.run(["/usr/bin/chown", self.owner, folder], check=True)

		Path(flag + ".new").touch()
		subprocess.run(["/usr/bin/chown", self.owner, flag + ".new"], check=True)
		os.replace(flag + ".new", flag)

	def report(self, error : str) -> None:
		"""Reports an error on the console and in the file 'kiosk-booter.err'."""
		print("Error: " + error)
		try:
			with open(self.home + os.sep + "kiosk-booter.err", "wt", encoding="utf-8") as stream:
				stream.write("Error: " + error + "\n")
		except OSError:
			pass

	def main(self, arguments : List[str]) -> int:
		# Assume failure to simplify the exception handlers below.
		status = 1

		mounted : List[str] = []
		try:
			# Remove the previous kiosk-booter.err, if any.
			if os.path.isfile(self.home + os.sep + "kiosk-booter.err"):
				os.unlink(self.home + os.sep + "kiosk-booter.err")

			# Mount source USB storage devices, if any.
			mounted = self.mount_sources()

			# Install whatever upgrades that can be found.
			self.install(mounted)

			# Signal success to the caller.
			status = 0
		except Exception as that:			# pylint: disable=broad-exception-caught
			self.report(str(that) or type(that).__name__)
		finally:
			# Unmount all mounted drives.
			self.unmount_sources(mounted)

		# Signal that we're done upgrading the kiosk and the application.  ~kiosk/.bash_login waits for the presence of this file.
		# NOTE: Whatever happens, continue to the script below: A kiosk that never starts is worse than a missing upgrade.
		try:
			self.signal_finish()
		except (OSError, subprocess.SubprocessError) as that:
			self.report(str(that) or type(that).__name__)
			status = 1

		# Chain to the specified script so that it replaces this Python process in memory (i.e., never returns).
		if len(arguments) >= 2:
			command = arguments[1]
			try:
				os.execv(command, [command] + arguments[2:])
			except OSError as that:
				self.report(f"Unable to start '{command}': {that.strerror or that}")
				status = 1

		return status

	def unzip_safely_and_delete(self, source_archive : str, target_folder : str) -> None:
		try:
			# Remove leftovers from an earlier attempt that was interrupted by, say, a loss of power.
			subprocess.run(["/usr/bin/rm", "-fr", target_folder + ".new", target_folder + ".tmp"], check=True)

			# Create the target folder.
			os.makedirs(target_folder + ".new", 0o755, exist_ok=False)

			# Unpack the archive to the specified target folder.
			with zipfile.ZipFile(source_archive, "r") as archive:
				archive.extractall(path=target_folder + ".new")

			# Fix Windows Explorer archives where the archive name is typically used as the topmost folder in the zip file.
			# NOTE: Such archives are made by right-clicking a folder and selecting "Send to Compressed (zipped) folder".
			basename = os.path.basename(target_folder)
			if os.path.isdir(target_folder + ".new" + os.sep + basename):
				# Move Archive.new/Archive to Archive.tmp.
				subprocess.run(["/usr/bin/mv", target_folder + ".new" + os.sep + basename, target_folder + ".tmp"], check=True)
				# Remove the Archive.new folder, which we don't need anymore (use "rm -fr" to handle possible extraneous files).
				subprocess.run(["/usr/bin/rm", "-fr", target_folder + ".new"], check=True)
				# Rename Archive.tmp to Archive.new before continuing as if nothing had happened.
				subprocess.run(["/usr/bin/mv", target_folder + ".tmp", target_folder + ".new"], check=True)
			del basename

			# Set ownership of all new files to kiosk:kiosk (we're running as root).
			subprocess.run(["/usr/bin/chown", "-R", self.owner, target_folder + ".new"], check=True)

			# Make all files in the target folder executable.
			# (KioskForge: We use most of them.  Application: We don't know what scripts/binaries the application uses.)
			subprocess.run(["/usr/bin/chmod", "-R", "u+x", target_folder + ".new"], check=True)

			# Remove the folder KioskForge.old, whether or not it exists.
			subprocess.run(["/usr/bin/rm", "-fr", target_folder + ".old"], check=True)

			# Rename the target folder to .old.
			if os.path.exists(target_folder):
				os.rename(target_folder, target_folder + ".old")

			# Rename the .new folder to the target folder.
			os.rename(target_folder + ".new", target_folder)

			# Remove the source archive so we don't process it again on the next boot.
			subprocess.run(["/usr/bin/rm", "-f", source_archive], check=True)

		finally:
			# Clean up any leftovers in case an exception occured.
			subprocess.run(["/usr/bin/rm", "-fr", target_folder + ".new", target_folder + ".tmp"], check=False)


if __name__ == "__main__":
	sys.exit(KioskBooter().main(sys.argv))
