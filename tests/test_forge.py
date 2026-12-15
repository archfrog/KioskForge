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

import contextlib
import hashlib
import importlib
import io
import os
import subprocess
import sys
import unittest
import zipfile
from typing import Any, List, Optional
from unittest import mock

import bcrypt

import KioskForge
from kiosklib.config.kiosk import Kiosk
from kiosklib.core.errors import CommandError, KioskError
from kiosklib.core.paths import KioskPaths
from kiosklib.core.version import Version
from kiosklib.medium import target as target_module
from kiosklib.medium.cloudinit import CloudinitConfigurator, yaml_quote
from kiosklib.medium.kernel import KernelOptions
from kiosklib.medium.prepare import MediumPreparer, target_check
from kiosklib.medium.sources import forge_sources, library_sources
from kiosklib.medium.target import PiRecognizer, Target, TargetLocator
from tests.support import FolderTestCase, ROOT, RecordingLogger
from tests.test_kiosk import PRIVATE_KEY, PUBLIC_KEY

# The contents of the fake 'initrd.img' that identifies the fake installation medium used by the tests.
INITRD = b"This is not really an initial RAM disk.\n" * 1000
INITRD_SHA512 = hashlib.sha512(INITRD).hexdigest()

CMDLINE = "console=serial0,115200 multipath=off dwc_otg.lpm_enable=0 console=tty1 root=LABEL=writable rootfstype=ext4 rootwait fixrtc\n"

CONFIG = "[all]\nkernel=vmlinuz\ncmdline=cmdline.txt\ninitramfs initrd.img followkernel\n\n[pi4]\nmax_framebuffers=2\narm_boost=1\n"


def server_target() -> Target:
	return Target("PI", "Ubuntu", "Server", "24.04.5", "arm64", "cloudinit")


def yaml_load(text : str) -> Any:
	"""Parses YAML using PyYAML, which is installed along with the build tools.  Skips the test if it is missing."""
	try:
		yaml = importlib.import_module("yaml")
	except ImportError as that:
		raise unittest.SkipTest("PyYAML is not installed") from that
	return yaml.safe_load(text)


class MediumTestCase(FolderTestCase):
	"""Base class of tests that need a fake installation medium, which is recognized as Ubuntu Server 24.04.5."""

	def setUp(self) -> None:
		super().setUp()
		self.enterContext(mock.patch.dict(target_module.PI_OPERATING_SYSTEMS, {INITRD_SHA512 : server_target()}))

	def medium_create(self, name : str = "medium", current : str = "") -> str:
		"""Creates a fake installation medium and returns its path (which does not end in a directory separator)."""
		medium = self.path(name)
		os.makedirs(os.path.join(medium, current))
		with open(os.path.join(medium, current, "initrd.img"), "wb") as stream:
			stream.write(INITRD)
		self.write(os.path.join(name, current, "cmdline.txt"), CMDLINE)
		self.write(os.path.join(name, "config.txt"), CONFIG)
		return medium


class RecognizerTests(MediumTestCase):
	"""Tests the recognition of installation media."""

	def test_file_sha512_reads_in_blocks(self) -> None:
		path = self.path("big.bin")
		data = os.urandom(3 * 1024 * 1024 + 17)
		with open(path, "wb") as stream:
			stream.write(data)
		self.assertEqual(target_module.file_sha512(path), hashlib.sha512(data).hexdigest())

	def test_recognizes_medium_without_trailing_separator(self) -> None:
		# NOTE: Paths were glued together without a separator so only drive roots such as 'D:\\' were ever recognized.
		medium = self.medium_create()
		target = PiRecognizer().recognize(medium)
		self.assertIsNotNone(target)
		assert target is not None
		self.assertEqual((target.product, target.edition, target.version, target.cpukind), ("Ubuntu", "Server", "24.04.5", "arm64"))
		self.assertEqual(target.basedir, medium)
		self.assertEqual(target.current, medium)
		self.assertEqual((target.kind, target.install), ("PI", "cloudinit"))

	def test_recognizes_medium_with_trailing_separator(self) -> None:
		medium = self.medium_create() + os.sep
		target = PiRecognizer().recognize(medium)
		assert target is not None
		self.assertTrue(os.path.isfile(os.path.join(target.current, "cmdline.txt")))

	def test_recognizes_medium_with_current_folder(self) -> None:
		medium = self.medium_create(current="current")
		target = PiRecognizer().recognize(medium)
		assert target is not None
		self.assertEqual(target.basedir, medium)
		self.assertEqual(target.current, os.path.join(medium, "current"))

	def test_recognizing_twice_does_not_alter_the_table(self) -> None:
		first = PiRecognizer().recognize(self.medium_create("one"))
		second = PiRecognizer().recognize(self.medium_create("two"))
		assert first is not None and second is not None
		self.assertNotEqual(first.basedir, second.basedir)
		self.assertEqual(target_module.PI_OPERATING_SYSTEMS[INITRD_SHA512].basedir, "")

	def test_unknown_initrd_is_not_recognized(self) -> None:
		medium = self.medium_create()
		with open(os.path.join(medium, "initrd.img"), "ab") as stream:
			stream.write(b"modified")
		self.assertIsNone(PiRecognizer().recognize(medium))

	def test_folder_without_initrd_is_not_recognized(self) -> None:
		self.assertIsNone(PiRecognizer().recognize(self.folder))
		self.assertIsNone(PiRecognizer().recognize(self.path("missing")))

	def test_unreadable_initrd_is_not_recognized(self) -> None:
		medium = self.medium_create()
		with mock.patch("kiosklib.medium.target.file_sha512", side_effect=PermissionError(13, "Device not ready")):
			self.assertIsNone(PiRecognizer().recognize(medium))

	def test_target_rejects_unknown_installer_and_reassignment(self) -> None:
		with self.assertRaises(ValueError):
			Target("PI", "Ubuntu", "Server", "24.04.5", "arm64", "autoinstall")
		target = server_target()
		target.basedir = "/mnt/a"
		target.current = "/mnt/a"
		with self.assertRaises(ValueError):
			target.basedir = "/mnt/b"
		with self.assertRaises(ValueError):
			target.current = "/mnt/b"

	def test_known_checksums_are_well_formed(self) -> None:
		for (checksum, target) in target_module.PI_OPERATING_SYSTEMS.items():
			self.assertRegex(checksum, r"^[0-9a-f]{128}$")
			self.assertIn(target.edition, ["Desktop", "Server"])


class TargetLocatorTests(MediumTestCase):
	"""Tests the search for installation media."""

	def test_scan_finds_media_among_locations(self) -> None:
		medium = self.medium_create()
		os.mkdir(self.path("other"))
		locator = TargetLocator(locations=lambda: [self.path("other"), medium, self.path("missing")])
		targets = locator.scan()
		self.assertEqual([target.basedir for target in targets], [medium])

	def test_wait_returns_as_soon_as_a_medium_appears(self) -> None:
		medium = self.medium_create()
		answers : List[List[str]] = [[], [], [medium]]
		locator = TargetLocator(locations=lambda: answers.pop(0), attempts=10, delay=0)
		output = io.StringIO()
		with contextlib.redirect_stdout(output):
			targets = locator.wait()
		self.assertEqual(len(targets), 1)
		self.assertEqual(answers, [])
		self.assertEqual(output.getvalue().count("Waiting at most one minute"), 1)

	def test_wait_gives_up(self) -> None:
		calls : List[int] = []

		def locations() -> List[str]:
			calls.append(1)
			return []

		locator = TargetLocator(locations=locations, attempts=5, delay=0)
		with contextlib.redirect_stdout(io.StringIO()):
			with self.assertRaises(KioskError):
				locator.wait()
		self.assertEqual(len(calls), 5)

	def test_wait_reports_several_media(self) -> None:
		media = [self.medium_create("one"), self.medium_create("two")]
		self.assertEqual(len(TargetLocator(locations=lambda: media).wait()), 2)

	def test_medium_locations_on_linux(self) -> None:
		with mock.patch("kiosklib.medium.target.sys.platform", "linux"):
			with mock.patch("kiosklib.medium.target.medium_mount_points", return_value=["/run/media/user/system-boot"]):
				self.assertEqual(target_module.medium_locations(), ["/run/media/user/system-boot"])

	def test_medium_locations_on_unsupported_platform(self) -> None:
		with mock.patch("kiosklib.medium.target.sys.platform", "darwin"):
			with self.assertRaises(KioskError):
				target_module.medium_locations()


class KernelOptionsTests(FolderTestCase):
	"""Tests the 'KernelOptions' class."""

	def test_load_and_save(self) -> None:
		path = self.write("cmdline.txt", CMDLINE)
		options = KernelOptions()
		options.load(path)
		self.assertEqual(options.options[0], "console=serial0,115200")
		self.assertEqual(options.options[-1], "fixrtc")
		options.save(path)
		self.assertEqual(self.read("cmdline.txt"), CMDLINE)

	def test_assign_appends_new_options(self) -> None:
		options = KernelOptions()
		options.assign("quiet")
		options.assign("ipv6.disable=1")
		self.assertEqual(options.options, ["quiet", "ipv6.disable=1"])

	def test_assign_is_idempotent(self) -> None:
		# NOTE: Preparing the same medium twice used to append every option once more.
		options = KernelOptions()
		for _ in range(3):
			options.assign("quiet")
			options.assign("ipv6.disable=1")
		self.assertEqual(options.options, ["quiet", "ipv6.disable=1"])

	def test_assign_replaces_value_in_place(self) -> None:
		options = KernelOptions()
		for option in ["a=1", "cfg80211.ieee80211_regdom=US", "b=2", "cfg80211.ieee80211_regdom=DE"]:
			options.append(option)
		options.assign("cfg80211.ieee80211_regdom=DK")
		self.assertEqual(options.options, ["a=1", "cfg80211.ieee80211_regdom=DK", "b=2"])

	def test_assign_distinguishes_similar_names(self) -> None:
		options = KernelOptions()
		options.append("quiet_boot=1")
		options.assign("quiet")
		self.assertEqual(options.options, ["quiet_boot=1", "quiet"])

	def test_load_handles_irregular_whitespace(self) -> None:
		path = self.write("cmdline.txt", "  a=1   b=2\n\n")
		options = KernelOptions()
		options.load(path)
		self.assertEqual(options.options, ["a=1", "b=2"])


class ConfiguratorTests(FolderTestCase):
	"""Tests the generation of the cloud-init files."""

	def configurator(self, **options : str) -> CloudinitConfigurator:
		kiosk = Kiosk(Version("Test"))
		kiosk.assign("hostname", "kiosk-42")
		for (name, value) in options.items():
			kiosk.assign(name, value)
		return CloudinitConfigurator(kiosk, server_target(), Version("Test"))

	def test_yaml_quote(self) -> None:
		self.assertEqual(yaml_quote("plain"), '"plain"')
		self.assertEqual(yaml_quote('say "hi"'), '"say \\"hi\\""')
		self.assertEqual(yaml_quote("back\\slash"), '"back\\\\slash"')
		self.assertEqual(yaml_quote("Blåbær"), '"Blåbær"')

	def test_metadata(self) -> None:
		data = yaml_load(self.configurator().metadata())
		self.assertEqual(data, {"dsmode" : "local", "instance_id" : "cloud-image"})

	def test_network_config_without_wifi(self) -> None:
		data = yaml_load(self.configurator().network_config())
		self.assertEqual(data, {"network" : {"version" : 2, "ethernets" : {"eth0" : {"dhcp4" : True, "optional" : False}}}})

	def test_network_config_with_wifi(self) -> None:
		psk = "f42c6fc52df0ebef9ebb4b90b38a5f902e83fe1b135a70e23aed762e9710a12e"
		data = yaml_load(self.configurator(wifi_name="MuseumNet", wifi_code=psk, wifi_country="DK", wifi_hidden="true").network_config())
		self.assertIs(data["network"]["ethernets"]["eth0"]["optional"], True)
		wlan0 = data["network"]["wifis"]["wlan0"]
		self.assertEqual(data["network"]["wifis"]["renderer"], "networkd")
		self.assertEqual(wlan0["regulatory-domain"], "DK")
		self.assertEqual(wlan0["access-points"], {"MuseumNet" : {"password" : psk, "hidden" : True}})

	def test_network_name_with_quotes_and_backslashes_is_escaped(self) -> None:
		# NOTE: Such a name used to produce an invalid file, which left the kiosk without any network at all.
		name = 'Bob\'s "5G" \\ Net: #1'
		data = yaml_load(self.configurator(wifi_name=name, wifi_code="a" * 64).network_config())
		self.assertEqual(list(data["network"]["wifis"]["wlan0"]["access-points"].keys()), [name])

	def test_open_wifi_network_has_no_password_key(self) -> None:
		# NOTE: An empty password used to be written, which is rejected as it is shorter than eight characters.
		data = yaml_load(self.configurator(wifi_name="FreeWifi").network_config())
		self.assertEqual(data["network"]["wifis"]["wlan0"]["access-points"], {"FreeWifi" : {"hidden" : False}})

	def test_user_data(self) -> None:
		text = self.configurator(user_code="$2b$12$" + "a" * 53, timezone="Europe/Copenhagen", keyboard="dk").user_data()
		self.assertTrue(text.startswith("#cloud-config\n"))
		data = yaml_load(text)
		self.assertEqual(data["hostname"], "kiosk-42")
		self.assertEqual(data["timezone"], "Europe/Copenhagen")
		self.assertEqual(data["keyboard"], {"layout" : "dk", "model" : "pc105"})
		(user,) = data["users"]
		self.assertEqual(user["name"], "kiosk")
		self.assertEqual(user["passwd"], "$2b$12$" + "a" * 53)
		self.assertIs(user["lock_passwd"], False)
		self.assertIn("sudo", user["groups"].split(","))
		self.assertEqual(data["power_state"]["mode"], "reboot")
		self.assertIs(data["package_upgrade"], False)
		self.assertIn("systemctl enable KioskSetup", data["runcmd"])

	def test_user_data_embeds_complete_systemd_unit(self) -> None:
		(unit,) = yaml_load(self.configurator().user_data())["write_files"]
		self.assertEqual(unit["path"], "/etc/systemd/system/KioskSetup.service")
		self.assertEqual(unit["permissions"], "664")
		lines = unit["content"].split("\n")
		self.assertEqual(lines[0], "[Unit]")
		self.assertIn("", lines)
		self.assertIn("[Service]", lines)
		self.assertIn("ExecStart=/home/kiosk/KioskForge/kiosk-booter.py /home/kiosk/KioskForge/KioskSetup.py", lines)
		self.assertIn("WantedBy=cloud-init.target", lines)

	def test_user_and_folders_come_from_the_kiosk_layout(self) -> None:
		kiosk = Kiosk(Version("Test"))
		kiosk.assign("hostname", "kiosk-42")
		configurator = CloudinitConfigurator(kiosk, server_target(), Version("Test"), KioskPaths("museum", "/srv/museum"))
		data = yaml_load(configurator.user_data())
		self.assertEqual(data["users"][0]["name"], "museum")
		self.assertIn("chown -R museum:museum /srv/museum", data["runcmd"])
		self.assertIn("mkdir -p /srv/museum/.signals", data["runcmd"])
		self.assertIn("ExecStart=/srv/museum/KioskForge/kiosk-booter.py /srv/museum/KioskForge/KioskSetup.py", data["write_files"][0]["content"])
		self.assertNotIn("/home/kiosk", configurator.user_data())

	def test_save_writes_linux_line_endings(self) -> None:
		self.configurator(wifi_name="MuseumNet", wifi_code="a" * 64).save(self.folder)
		for name in ["meta-data", "network-config", "user-data"]:
			with open(self.path(name), "rb") as stream:
				data = stream.read()
			self.assertGreater(len(data), 50, name)
			self.assertNotIn(b"\r", data, name)
			self.assertTrue(data.endswith(b"\n"), name)


class ForgeSourcesTests(unittest.TestCase):
	"""Tests the selection of the KioskForge files that are copied to the kiosk."""

	def test_sources_of_this_project(self) -> None:
		sources = forge_sources(ROOT)
		names = [name for (_, name) in sources]
		expected_names = [
			"KioskForge.py", "KioskSetup.py", "kiosk-booter.py", "README.md", "docs/Manual.md",
			# NOTE: The library is a tree of packages, all of which must be copied or the kiosk scripts cannot be imported.
			"kiosklib/__init__.py", "kiosklib/core/__init__.py", "kiosklib/core/errors.py", "kiosklib/config/kiosk.py",
			"kiosklib/forge/actions.py", "kiosklib/forge/steps/__init__.py", "kiosklib/forge/steps/base.py",
			"kiosklib/runtime/kioskscript.py", "kiosklib/discovery/server.py", "kiosklib/medium/target.py",
		]
		for expected in expected_names:
			self.assertIn(expected, names)
		for unexpected in ["build.py", "check.py"]:
			self.assertNotIn(unexpected, names)
		self.assertFalse(any(name.startswith("tests") or "__pycache__" in name for name in names))
		self.assertEqual(len(names), len(set(names)))
		for (path, _) in sources:
			self.assertTrue(os.path.isfile(path), path)

	def test_every_imported_library_module_is_copied(self) -> None:
		# Every Python file in the library, no matter how deeply nested, must be part of what is copied to the kiosk.
		names = {name for (_, name) in forge_sources(ROOT)}
		for (folder, folders, files) in os.walk(os.path.join(ROOT, "kiosklib")):
			folders[:] = [name for name in folders if name != "__pycache__"]
			for file in files:
				if file.endswith(".py"):
					name = os.path.relpath(os.path.join(folder, file), ROOT).replace(os.sep, "/")
					self.assertIn(name, names)

	def test_folder_without_library_is_an_error(self) -> None:
		with self.assertRaises(KioskError):
			forge_sources(os.path.join(ROOT, "docs"))


class ArchiveTests(FolderTestCase):
	"""Tests that what is copied to the kiosk is complete: The scripts must work with nothing but the copied files."""

	SCRIPTS = ["KioskSetup", "KioskConfig", "KioskStart", "KioskDesktop", "KioskUpdate", "KioskReport", "KioskDiscoveryServer"]

	def test_kiosk_scripts_can_be_imported_from_the_archive(self) -> None:
		# Make the archive the way 'KioskForge.py prepare' does it and unpack it the way 'kiosk-booter.py' does it.
		archive_path = self.path("KioskForge.zip")
		with zipfile.ZipFile(archive_path, "w", zipfile.ZIP_STORED) as archive:
			for (source, name) in forge_sources(ROOT):
				archive.write(source, name)
		installed = self.path("KioskForge")
		with zipfile.ZipFile(archive_path, "r") as archive:
			archive.extractall(installed)

		# Import every kiosk script in a new Python process, which only knows about the unpacked files.
		# NOTE: '-P' keeps the folder of the tests out of the module search path so that only the unpacked library is found.
		code = "import sys; sys.path.insert(0, '.'); import " + ", ".join(self.SCRIPTS) + "; import kiosklib.forge.plan as plan; print(len(plan.FORGE_STEPS))"
		environment = {name : value for (name, value) in os.environ.items() if name != "PYTHONPATH"}
		environment["PYTHONDONTWRITEBYTECODE"] = "1"
		result = subprocess.run(
			[sys.executable, "-P", "-c", code], cwd=installed, env=environment, capture_output=True, text=True, check=False
		)
		self.assertEqual(result.returncode, 0, result.stderr)
		self.assertEqual(result.stdout.strip(), "27")

	def test_archive_does_not_contain_development_files(self) -> None:
		names = [name for (_, name) in forge_sources(ROOT)]
		for name in names:
			self.assertFalse(name.startswith(("tests/", "assets/", ".")), name)
			self.assertNotIn("__pycache__", name)
			self.assertNotIn("\\", name)


class LibrarySourcesTests(FolderTestCase):
	"""Tests the collection of the library files using a made-up library."""

	def test_collects_nested_packages_and_skips_caches_and_hidden_items(self) -> None:
		# NOTE: Only the files directly in the library folder used to be copied, which is not enough for nested packages.
		self.write("kiosklib/__init__.py", "")
		self.write("kiosklib/core/__init__.py", "")
		self.write("kiosklib/core/errors.py", "")
		self.write("kiosklib/forge/steps/base.py", "")
		self.write("kiosklib/__pycache__/errors.cpython-313.pyc", "")
		self.write("kiosklib/core/__pycache__/errors.cpython-313.pyc", "")
		self.write("kiosklib/.hidden/secret.py", "")
		self.write("kiosklib/core/.DS_Store", "")

		sources = library_sources(self.folder)

		self.assertEqual(
			[name for (_, name) in sources],
			["kiosklib/__init__.py", "kiosklib/core/__init__.py", "kiosklib/core/errors.py", "kiosklib/forge/steps/base.py"]
		)
		for (path, _) in sources:
			self.assertTrue(os.path.isfile(path), path)

	def test_missing_library_is_an_error(self) -> None:
		with self.assertRaises(KioskError):
			library_sources(self.folder)


KIOSK_OPTIONS = {
	"comment"         : "Test kiosk in the lobby.",
	"user_code"       : "correct horse battery staple",
	"ssh_key_public"  : PUBLIC_KEY,
	"ssh_key_private" : PRIVATE_KEY,
	"wifi_name"       : "MuseumNet",
	"wifi_code"       : "password",
	"wifi_country"    : "DK",
	"cpu_boost"       : "false",
}


class MediumPreparerTests(MediumTestCase):
	"""Tests the individual steps of the 'MediumPreparer' class."""

	def preparer(self, **options : str) -> tuple[MediumPreparer, str]:
		medium = self.medium_create()
		target = PiRecognizer().recognize(medium)
		assert target is not None
		kiosk = Kiosk(Version("Test"))
		for (name, value) in options.items():
			kiosk.assign(name, value)
		return (MediumPreparer(kiosk, target, Version("Test"), ROOT), medium)

	def test_kernel_configure_uses_the_wifi_country(self) -> None:
		(preparer, _) = self.preparer(wifi_country="DK")
		preparer.kernel_configure()
		options = self.read("medium/cmdline.txt").split()
		self.assertIn("cfg80211.ieee80211_regdom=DK", options)
		self.assertEqual(options[0], "console=serial0,115200")

	def test_firmware_configure(self) -> None:
		(preparer, _) = self.preparer(cpu_boost="true")
		preparer.firmware_configure()
		self.assertEqual(self.read("medium/config.txt"), CONFIG)
		(preparer, _) = self.preparer_again(cpu_boost="false")
		preparer.firmware_configure()
		self.assertEqual(self.read("medium/config.txt"), CONFIG.replace("arm_boost=1", "arm_boost=0"))

	def preparer_again(self, **options : str) -> tuple[MediumPreparer, str]:
		"""Creates a preparer for the medium that was created by 'preparer()'."""
		target = PiRecognizer().recognize(self.path("medium"))
		assert target is not None
		kiosk = Kiosk(Version("Test"))
		for (name, value) in options.items():
			kiosk.assign(name, value)
		return (MediumPreparer(kiosk, target, Version("Test"), ROOT), self.path("medium"))

	def test_installer_configure_writes_cloud_init_files(self) -> None:
		(preparer, medium) = self.preparer()
		preparer.installer_configure()
		for name in ["meta-data", "network-config", "user-data"]:
			self.assertTrue(os.path.isfile(os.path.join(medium, name)), name)

	def test_application_copy_without_application_does_nothing(self) -> None:
		(preparer, medium) = self.preparer()
		preparer.application_copy(self.path("no-such-folder"))
		self.assertFalse(os.path.exists(os.path.join(medium, "Application.zip")))

	def test_application_copy_replaces_previous_archive(self) -> None:
		(preparer, medium) = self.preparer()
		self.write("medium/Application.zip", "stale")
		self.write("app/index.html", "<html/>")
		preparer.application_copy(self.path("app"))
		with zipfile.ZipFile(os.path.join(medium, "Application.zip")) as archive:
			self.assertEqual(archive.namelist(), ["index.html"])

	def test_kiosk_save(self) -> None:
		(preparer, medium) = self.preparer(comment="Saved to the medium")
		preparer.kiosk_save()
		kiosk = Kiosk(Version("Test"))
		self.assertEqual(kiosk.load_list(os.path.join(medium, "KioskForge.kiosk")), [])
		self.assertEqual(kiosk.comment.data, "Saved to the medium")


class CommandTestCase(MediumTestCase):
	"""Base class of the tests of the commands of 'KioskForge.py'."""

	def setUp(self) -> None:
		super().setUp()
		self.forge = KioskForge.KioskForge()
		self.logger = RecordingLogger()
		self.output = self.enterContext(contextlib.redirect_stdout(io.StringIO()))

	def kiosk_create(self, name : str = "my.kiosk", options : Optional[dict[str, str]] = None) -> str:
		kiosk = Kiosk(self.forge.version)
		for (option, value) in (KIOSK_OPTIONS if options is None else options).items():
			kiosk.assign(option, value)
		path = self.path(name)
		os.makedirs(os.path.dirname(path), exist_ok=True)
		kiosk.save(path)
		return path

	def kiosk_load(self, path : str) -> Kiosk:
		kiosk = Kiosk(self.forge.version)
		self.assertEqual([str(error) for error in kiosk.load_list(path)], [])
		return kiosk

	def main(self, *arguments : str) -> None:
		self.forge._main(self.logger, ROOT, list(arguments))


class CommandTests(CommandTestCase):
	"""Tests the commands 'create', 'verify', and 'upgrade' and the parsing of the command line."""

	def test_create(self) -> None:
		self.main("create", self.path("new.kiosk"))
		self.assertEqual(self.kiosk_load(self.path("new.kiosk")).type.data, "web")
		self.assertIn("Kiosk created successfully.", self.output.getvalue())

	def test_create_refuses_to_overwrite(self) -> None:
		path = self.write("existing.kiosk", "precious\n")
		with self.assertRaises(KioskError):
			self.main("create", path)
		self.assertEqual(self.read("existing.kiosk"), "precious\n")

	def test_verify(self) -> None:
		self.main("verify", self.kiosk_create())
		self.assertIn("Kiosk verified successfully.", self.output.getvalue())

	def test_verify_reports_errors(self) -> None:
		path = self.kiosk_create()
		with open(path, "at", encoding="utf-8") as stream:
			stream.write("no_such_option=1\n")
		with self.assertRaises(KioskError):
			self.main("verify", path)
		self.assertTrue(any("Unknown field: no_such_option" in error for error in self.logger.errors))

	def test_verify_folder_tree(self) -> None:
		self.kiosk_create("kiosks/a.kiosk")
		self.kiosk_create("kiosks/deep/b.kiosk")
		self.write("kiosks/notes.txt", "not a kiosk")
		self.main("verify", self.path("kiosks"))
		self.assertEqual(self.output.getvalue().count("Kiosk verified successfully."), 2)
		self.assertEqual(self.output.getvalue().count("*" * 79), 1)

	def test_upgrade_adds_new_options_with_their_default_values(self) -> None:
		# NOTE: This is the very purpose of 'upgrade' but it used to fail with "Field never assigned" for every new option.
		path = self.kiosk_create()
		with open(path, "rt", encoding="utf-8") as stream:
			lines = stream.read().split("\n")
		old = [line for line in lines if not line.startswith(("managed=", "chromium_autoplay=", "comment="))]
		old.append("comment=An old kiosk file.")
		with open(path, "wt", encoding="utf-8") as stream:
			stream.write("\n".join(old) + "\n")

		self.main("upgrade", path)

		kiosk = self.kiosk_load(path)
		self.assertEqual(kiosk.comment.data, "An old kiosk file.")
		self.assertIs(kiosk.managed.data, False)
		self.assertEqual(kiosk.wifi_name.data, "MuseumNet")
		output = self.output.getvalue()
		self.assertIn("Added new option 'managed' with its default value: false", output)
		self.assertIn("Added new option 'chromium_autoplay' with its default value: false", output)

	def test_upgrade_refuses_invalid_file_and_leaves_it_alone(self) -> None:
		path = self.write("broken.kiosk", "comment=Broken\ntype=hologram\n")
		with self.assertRaises(KioskError):
			self.main("upgrade", path)
		self.assertEqual(self.read("broken.kiosk"), "comment=Broken\ntype=hologram\n")
		self.assertEqual(len(self.logger.errors), 1)

	def test_argument_errors(self) -> None:
		with self.assertRaises(CommandError):
			self.main()
		with self.assertRaises(CommandError):
			self.main("prepare", "a", "b", "c")
		with self.assertRaises(KioskError):
			self.main("verify")
		with self.assertRaises(KioskError):
			self.main("verify", self.kiosk_create(), "extra")
		with self.assertRaises(KioskError):
			self.main("frobnicate", self.kiosk_create("other.kiosk"))
		with self.assertRaises(KioskError):
			self.main("verify", self.path("missing.kiosk"))

	def test_target_check(self) -> None:
		target_check(server_target())
		target_check(Target("PI", "Ubuntu", "Server", "26.04", "arm64", "cloudinit"))
		for target in [
			Target("PI", "Ubuntu", "Desktop", "24.04.5", "arm64", "cloudinit"),
			Target("PI", "Ubuntu", "Server", "25.04", "arm64", "cloudinit"),
			Target("PI", "Ubuntu", "Server", "24.04.5", "amd64", "cloudinit"),
		]:
			with self.assertRaises(KioskError):
				target_check(target)

	def test_target_find_at_location(self) -> None:
		medium = self.medium_create()
		self.assertEqual(self.forge.target_find(medium).basedir, medium)
		with self.assertRaises(KioskError):
			self.forge.target_find(self.path("missing"))

	def test_target_find_refuses_several_media(self) -> None:
		targets = [server_target(), server_target()]
		with mock.patch.object(TargetLocator, "wait", return_value=targets):
			with self.assertRaises(KioskError) as context:
				self.forge.target_find("")
		self.assertIn("More than one", context.exception.text)


class PrepareTests(CommandTestCase):
	"""Tests the 'prepare' command from one end to the other using a fake installation medium."""

	def prepare(self, medium : str, kiosk : str) -> None:
		with mock.patch("builtins.input", return_value=""):
			self.main("prepare", kiosk, medium)

	def test_prepare_completes_the_medium(self) -> None:
		medium = self.medium_create()
		source = self.kiosk_create("project/my.kiosk")
		self.write("project/Application/index.html", "<html></html>\n")
		self.write("project/Application/.DS_Store", "junk")
		original = self.read("project/my.kiosk")

		self.prepare(medium, source)

		# The kiosk file of the user is not changed in any way.
		self.assertEqual(self.read("project/my.kiosk"), original)

		# The kernel command line has been extended.
		options = self.read("medium/cmdline.txt").split()
		for option in ["quiet", "loglevel=4", "systemd.show_status=auto", "cfg80211.ieee80211_regdom=DK", "ipv6.disable=1", "usbcore.autosuspend=-1"]:
			self.assertEqual(options.count(option), 1, option)
		self.assertEqual(options[:2], ["console=serial0,115200", "multipath=off"])

		# Overclocking has been disabled as 'cpu_boost' is false.
		self.assertIn("arm_boost=0\n", self.read("medium/config.txt"))
		self.assertNotIn("arm_boost=1", self.read("medium/config.txt"))

		# The cloud-init files are in place.
		for name in ["meta-data", "network-config", "user-data", "kiosk-booter.py"]:
			self.assertTrue(os.path.isfile(os.path.join(medium, name)), name)

		# KioskForge itself and the application have been archived.
		with zipfile.ZipFile(os.path.join(medium, "KioskForge.zip")) as archive:
			names = archive.namelist()
		self.assertIn("KioskSetup.py", names)
		self.assertIn("kiosklib/forge/actions.py", names)
		self.assertIn("kiosklib/forge/steps/desktop.py", names)
		with zipfile.ZipFile(os.path.join(medium, "Application.zip")) as archive:
			self.assertEqual(archive.namelist(), ["index.html"])

		self.assertIn("Kiosk prepared successfully.", self.output.getvalue())

	def test_prepare_protects_the_secrets_on_the_medium(self) -> None:
		medium = self.medium_create()
		self.prepare(medium, self.kiosk_create())

		kiosk = self.kiosk_load(os.path.join(medium, "KioskForge.kiosk"))

		# The password of the user is hashed.
		self.assertTrue(bcrypt.checkpw(b"correct horse battery staple", kiosk.user_code.data.encode("utf-8")))
		# The Wi-Fi password has been converted into a pre-shared key for the network.
		self.assertRegex(kiosk.wifi_code.data, r"^[0-9a-f]{64}$")
		# A host name has been generated.
		self.assertRegex(kiosk.hostname.data, r"^kiosk-\d+$")
		# The public key is installed, the private key never leaves the desktop computer.
		self.assertEqual(kiosk.ssh_key_public.data, PUBLIC_KEY)
		self.assertEqual(kiosk.ssh_key_private.data, "")
		for name in ["KioskForge.kiosk", "user-data", "network-config"]:
			text = self.read(os.path.join("medium", name))
			self.assertNotIn("PRIVATE KEY", text, name)
			self.assertNotIn("correct horse", text, name)

		# The cloud-init files agree with the kiosk file.
		self.assertIn(f'hostname: "{kiosk.hostname.data}"', self.read("medium/user-data"))
		self.assertIn(f'password: "{kiosk.wifi_code.data}"', self.read("medium/network-config"))

	def test_prepare_twice_gives_the_same_command_line(self) -> None:
		medium = self.medium_create()
		source = self.kiosk_create()
		self.prepare(medium, source)
		first = self.read("medium/cmdline.txt")
		self.prepare(medium, source)
		self.assertEqual(self.read("medium/cmdline.txt"), first)

	def test_prepare_keeps_overclocking_when_cpu_boost_is_enabled(self) -> None:
		medium = self.medium_create()
		self.prepare(medium, self.kiosk_create(options={"cpu_boost" : "true"}))
		self.assertEqual(self.read("medium/config.txt"), CONFIG)
		self.assertFalse(os.path.exists(os.path.join(medium, "Application.zip")))

	def test_prepare_rejects_empty_application_folder(self) -> None:
		medium = self.medium_create()
		source = self.kiosk_create("project/my.kiosk")
		os.mkdir(self.path("project", "Application"))
		with self.assertRaises(KioskError):
			self.prepare(medium, source)
		self.assertFalse(os.path.exists(os.path.join(medium, "Application.zip")))

	def test_prepare_rejects_desktop_edition(self) -> None:
		medium = self.medium_create()
		desktop = Target("PI", "Ubuntu", "Desktop", "24.04.5", "arm64", "cloudinit")
		with mock.patch.dict(target_module.PI_OPERATING_SYSTEMS, {INITRD_SHA512 : desktop}):
			with self.assertRaises(KioskError):
				self.prepare(medium, self.kiosk_create())
		self.assertEqual(self.read("medium/cmdline.txt"), CMDLINE)
		self.assertFalse(os.path.exists(os.path.join(medium, "user-data")))


if __name__ == "__main__":
	unittest.main()
