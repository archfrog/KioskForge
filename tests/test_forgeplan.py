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

import unittest
from typing import Dict, List, Type, TypeVar
from unittest import mock

from kiosklib.config.kiosk import Kiosk
from kiosklib.core.errors import InternalError, KioskError
from kiosklib.core.invoke import Result
from kiosklib.core.paths import KioskPaths
from kiosklib.core.version import Version
from kiosklib.forge.actions import Action, ActionList, AppendTextAction, AptAction, CreateTextWithUserAndModeAction, CustomAction
from kiosklib.forge.actions import ExternalAction, InstallPackagesAction, ReplaceTextAction
from kiosklib.forge.plan import FORGE_STEPS, forge_script, KIOSK_TYPES
from kiosklib.forge.steps.base import ForgeContext, ForgeStep
from kiosklib.forge.steps.boot import ScheduleStep
from kiosklib.forge.steps.desktop import AudioStep, AutoLoginStep, ChromiumStep, WaylandSessionStep, WaylandStep, X11Step
from kiosklib.forge.steps.network import DiscoveryStep, FirewallStep, NetworkCardsStep, SecureShellStep, WifiBoostStep
from kiosklib.forge.steps.storage import SwapFileStep, WearReductionStep
from kiosklib.forge.steps.system import PackageManagerStep, UserPackagesStep
from kiosklib.runtime.network import NetworkInterface
from tests.support import RecordingLogger, RecordingRunner
from tests.test_display import UDEVADM, UDEVADM_MOUSE_ONLY
from tests.test_kiosk import PUBLIC_KEY

ActionT = TypeVar("ActionT", bound=Action)

WIFI = {"wifi_name" : "MuseumNet", "wifi_code" : "a" * 64}


class StepTestCase(unittest.TestCase):
	"""Base class of the tests of the forge process.  NOTE: Scripts are built but never executed: Nothing is changed."""

	def setUp(self) -> None:
		self.logger = RecordingLogger()
		self.runner = RecordingRunner()

	@staticmethod
	def kiosk(options : Dict[str, str]) -> Kiosk:
		kiosk = Kiosk(Version("Test"))
		kiosk.assign("hostname", "kiosk-1")
		for (name, value) in options.items():
			kiosk.assign(name, value)
		return kiosk

	def context(self, board : str = "Pi 4B", **options : str) -> ForgeContext:
		"""Returns the context of a kiosk, with the specified options, that runs on the specified board."""
		return ForgeContext(self.kiosk(options), self.logger, self.runner, board)

	def build(self, board : str = "Pi 4B", **options : str) -> List[Action]:
		"""Returns the actions of the complete forge script for a kiosk with the specified options."""
		return forge_script(self.context(board, **options)).actions

	@staticmethod
	def of_type(actions : List[Action], kind : Type[ActionT]) -> List[ActionT]:
		return [action for action in actions if isinstance(action, kind)]

	def commands(self, actions : List[Action]) -> List[str]:
		return [action.line for action in self.of_type(actions, ExternalAction)]

	def created(self, actions : List[Action], path : str) -> CreateTextWithUserAndModeAction:
		found = [action for action in self.of_type(actions, CreateTextWithUserAndModeAction) if action.path == path]
		self.assertEqual(len(found), 1, path)
		return found[0]

	def paths_created(self, actions : List[Action]) -> List[str]:
		return [action.path for action in self.of_type(actions, CreateTextWithUserAndModeAction)]


class StepBaseTests(StepTestCase):
	"""Tests the building blocks: 'ActionList', 'ForgeStep', and 'ForgeContext'."""

	def test_action_list(self) -> None:
		actions = ActionList()
		first = ExternalAction("one", "sync")
		actions += first
		actions += ExternalAction("two", "sync")
		self.assertEqual(len(actions), 2)
		self.assertIs(actions.actions[0], first)
		with self.assertRaises(InternalError):
			actions += first

	def test_step_that_does_not_apply_has_no_actions(self) -> None:
		class NeverStep(ForgeStep):
			"""A step that never applies and therefore must never be asked to build its actions."""

			def applies(self, context : ForgeContext) -> bool:
				return False

			def _build(self, context : ForgeContext, script : ActionList) -> None:
				raise AssertionError("must not be called")

		self.assertEqual(NeverStep().actions(self.context()), [])

	def test_step_applies_by_default(self) -> None:
		class SyncStep(ForgeStep):
			"""The simplest possible step."""

			def _build(self, context : ForgeContext, script : ActionList) -> None:
				script += ExternalAction(f"Flushing for {context.kiosk.hostname.data}.", "sync")

		actions = SyncStep().actions(self.context())
		self.assertEqual([action.title for action in actions], ["Flushing for kiosk-1."])

	def test_context(self) -> None:
		context = self.context("Pi 5")
		self.assertEqual(context.board, "Pi 5")
		self.assertEqual(context.paths.home, "/home/kiosk")
		self.assertIs(context.runner, self.runner)
		self.assertIs(context.logger, self.logger)
		self.assertEqual(context.kiosk.hostname.data, "kiosk-1")


class PlanTests(StepTestCase):
	"""Tests the forge process as a whole."""

	def test_builds_script_for_every_kind_of_kiosk(self) -> None:
		kiosks = [
			{"type" : "web"},
			{"type" : "x11", "command" : "Application/Launcher.py"},
			{"type" : "cli", "command" : "Application/Launcher.py"},
			{"type" : "web-wayland", "screen_rotation" : "left"},
			{"type" : "web", "managed" : "true", "ssh_key_public" : PUBLIC_KEY, **WIFI},
			{"type" : "web", "sound_card" : "auto", "screen_rotation" : "flip", "swap_size" : "0", "wear_reduction" : "false"},
			{"type" : "web", "upgrade_time" : "", "poweroff_time" : "23:30", "user_packages" : "python3-gpiozero"},
		]
		for options in kiosks:
			for board in ["Pi 4B", "Pi 5"]:
				actions = self.build(board, **options)
				self.assertGreater(len(actions), 20, options)
				self.assertEqual(len({id(action) for action in actions}), len(actions))
				for action in actions:
					self.assertTrue(action.title, options)

	def test_building_a_script_does_not_start_any_programs(self) -> None:
		# NOTE: The one exception is the detection of touchscreens, which is needed to build a 'web-wayland' kiosk.
		for kind in ["web", "x11", "cli"]:
			self.build(type=kind, mouse="auto", managed="true", ssh_key_public=PUBLIC_KEY, **WIFI)
		self.assertEqual(self.runner.commands, [])

	def test_script_starts_and_ends_as_expected(self) -> None:
		actions = self.build()
		self.assertEqual(actions[0].title, "Preparing system for forge process:")
		self.assertEqual(self.commands(actions)[0], "systemctl stop unattended-upgrades")
		self.assertEqual(self.commands(actions)[-2:], ["systemctl enable kiosk-booter.service", "sync"])

	def test_packages_are_installed_after_the_package_lists_are_updated(self) -> None:
		commands = self.commands(self.build(type="web", ssh_key_public=PUBLIC_KEY, user_packages="python3-gpiozero", **WIFI))
		update = commands.index("apt-get update")
		for (index, command) in enumerate(commands):
			if command.startswith("apt-get install"):
				self.assertGreater(index, update, command)

	def test_every_step_is_listed_once(self) -> None:
		kinds = [type(step) for step in FORGE_STEPS]
		self.assertEqual(len(kinds), len(set(kinds)))
		self.assertEqual(len(kinds), 27)
		self.assertIs(kinds[0], PackageManagerStep)

	def test_script_is_made_of_the_actions_of_its_steps(self) -> None:
		context = self.context(type="web", ssh_key_public=PUBLIC_KEY)
		expected : List[str] = []
		for step in FORGE_STEPS:
			expected += [action.title for action in step.actions(context)]
		self.assertEqual([action.title for action in forge_script(context).actions], expected)

	def test_custom_list_of_steps(self) -> None:
		script = forge_script(self.context(), [FirewallStep()])
		self.assertEqual(self.commands(script.actions), ["ufw logging off", "ufw allow ssh", "ufw --force enable"])

	def test_unknown_kiosk_type_is_an_error(self) -> None:
		context = self.context()
		context.kiosk.type.redact()
		with self.assertRaises(KioskError):
			forge_script(context)
		self.assertEqual(KIOSK_TYPES, context.kiosk.type.choices)

	def test_system_files_are_owned_by_root_and_home_files_by_the_kiosk_user(self) -> None:
		# NOTE: The kernel settings in /etc/sysctl.d used to be owned by, and therefore writable by, the kiosk user.
		actions = self.build(type="web", managed="true", ssh_key_public=PUBLIC_KEY)
		for action in self.of_type(actions, CreateTextWithUserAndModeAction):
			expected = "kiosk" if action.path.startswith("/home/kiosk/") else "root"
			self.assertEqual(action.user, expected, action.path)
		self.assertEqual(self.created(actions, "/etc/sysctl.d/20-kiosk-zram-swap-aggressive.conf").user, "root")

	def test_apt_actions_wait_for_as_long_as_it_takes_while_forging(self) -> None:
		apt = self.of_type(self.build(), AptAction)
		self.assertGreater(len(apt), 3)
		for action in apt:
			self.assertEqual((action.attempts, action.patience), (0, 0))

	def test_kiosk_layout_is_used_throughout(self) -> None:
		# Forge a kiosk whose user is 'museum' and whose home folder is '/srv/museum': Nothing may refer to '/home/kiosk'.
		paths = KioskPaths("museum", "/srv/museum")
		for kind in KIOSK_TYPES:
			kiosk = self.kiosk({"type" : kind, "managed" : "true", "ssh_key_public" : PUBLIC_KEY, **WIFI})
			context = ForgeContext(kiosk, self.logger, self.runner, "Pi 4B", paths)
			for action in forge_script(context).actions:
				texts = [action.title, getattr(action, "path", ""), getattr(action, "text", ""), getattr(action, "line", "")]
				for text in texts[1:]:
					self.assertNotIn("/home/kiosk", text, action.title)
				self.assertNotEqual(getattr(action, "user", ""), "kiosk", action.title)


class NetworkStepTests(StepTestCase):
	"""Tests the steps that configure the network."""

	def test_unused_network_cards_are_disabled_by_state_not_by_name(self) -> None:
		for options in [{}, WIFI]:
			actions = NetworkCardsStep().actions(self.context(**options))
			self.assertEqual([type(action) for action in actions], [CustomAction])

	def test_disabling_network_cards_honors_the_wifi_setting(self) -> None:
		cards = [
			NetworkInterface("eth0", True, False, True, False),
			NetworkInterface("wlan0", True, True, True, False),
		]
		for (options, disabled) in [({}, "wlan0"), (WIFI, "eth0")]:
			runner = RecordingRunner()
			self.runner = runner
			(action,) = NetworkCardsStep().actions(self.context(**options))
			with mock.patch("kiosklib.runtime.network.network_interfaces", return_value=cards):
				self.assertEqual(action.execute(runner).status, 0)
			self.assertEqual(runner.commands, [f"ip link set {disabled} down"])
			self.assertTrue(any(disabled in text for text in self.logger.infos))

	def test_failing_to_disable_a_network_card_fails_the_action(self) -> None:
		self.runner.reply("ip link", Result(1, "RTNETLINK answers: Operation not permitted"))
		(action,) = NetworkCardsStep().actions(self.context())
		with mock.patch("kiosklib.runtime.network.network_interfaces", return_value=[NetworkInterface("wlan0", True, True, True, False)]):
			result = action.execute(self.runner)
		self.assertEqual(result.status, 1)
		self.assertIn("wlan0", result.output)

	def test_secure_shell_only_applies_with_a_key(self) -> None:
		self.assertFalse(SecureShellStep().applies(self.context()))
		self.assertEqual(SecureShellStep().actions(self.context()), [])
		self.assertTrue(SecureShellStep().applies(self.context(ssh_key_public=PUBLIC_KEY)))

	def test_secure_shell_is_locked_down(self) -> None:
		actions = SecureShellStep().actions(self.context(ssh_key_public=PUBLIC_KEY))
		replacements = {action.source_text : action.target_text for action in self.of_type(actions, ReplaceTextAction)}
		self.assertEqual(replacements["#PasswordAuthentication yes"], "PasswordAuthentication no")
		self.assertEqual(replacements["#PermitRootLogin prohibit-password"], "PermitRootLogin no")
		keys = self.created(actions, "/home/kiosk/.ssh/authorized_keys")
		self.assertEqual((keys.user, keys.access, keys.text), ("kiosk", 0o600, PUBLIC_KEY + "\n"))
		self.assertNotIn("/root/.ssh/authorized_keys", self.paths_created(actions))

	def test_managed_kiosk_lets_root_log_in_with_the_key(self) -> None:
		actions = SecureShellStep().actions(self.context(ssh_key_public=PUBLIC_KEY, managed="true"))
		root_keys = self.created(actions, "/root/.ssh/authorized_keys")
		self.assertEqual((root_keys.user, root_keys.access), ("root", 0o600))
		sources = [action.source_text for action in self.of_type(actions, ReplaceTextAction)]
		self.assertNotIn("#PermitRootLogin prohibit-password", sources)

	def test_discovery_opens_only_the_discovery_port(self) -> None:
		self.assertFalse(DiscoveryStep().applies(self.context()))
		actions = DiscoveryStep().actions(self.context(managed="true"))
		rules = [command for command in self.commands(actions) if command.startswith("ufw allow in")]
		self.assertEqual(rules, [
			"ufw allow in proto udp from 10.0.0.0/8 to any port 24948",
			"ufw allow in proto udp from 172.16.0.0/12 to any port 24948",
			"ufw allow in proto udp from 192.168.0.0/16 to any port 24948",
		])
		self.assertIn("systemctl enable --now kiosk-broadcast-server.service", self.commands(actions))
		service = self.created(actions, "/etc/systemd/system/kiosk-broadcast-server.service")
		self.assertIn("ExecStart=/home/kiosk/KioskForge/KioskDiscoveryServer.py\n", service.text)

	def test_unmanaged_kiosk_opens_no_discovery_port(self) -> None:
		self.assertFalse(any("24948" in command for command in self.commands(self.build())))

	def test_wifi_boost(self) -> None:
		step = WifiBoostStep()
		self.assertFalse(step.applies(self.context()))
		self.assertFalse(step.applies(self.context(wifi_boost="false", **WIFI)))
		# NOTE: The option is 'true' by default but it means nothing on a kiosk without Wi-Fi.
		self.assertFalse(step.applies(self.context(wifi_boost="true")))
		actions = step.actions(self.context(wifi_boost="true", **WIFI))
		self.assertEqual([action.command for action in self.of_type(actions, InstallPackagesAction)], [["apt-get", "install", "-y", "iw"]])

	def test_wifi_boost_action_disables_power_saving(self) -> None:
		actions = WifiBoostStep().actions(self.context(wifi_boost="true", **WIFI))
		with mock.patch("kiosklib.runtime.network.network_interfaces", return_value=[NetworkInterface("wlan0", True, True, True, True)]):
			self.assertEqual(actions[-1].execute(self.runner).status, 0)
		self.assertEqual(self.runner.commands, ["/sbin/iw wlan0 set power_save off"])


class SystemStepTests(StepTestCase):
	"""Tests the steps that configure the system, the storage, and the scheduled jobs."""

	def test_needrestart_setting_is_uncommented(self) -> None:
		actions = PackageManagerStep().actions(self.context())
		(action,) = [action for action in self.of_type(actions, ReplaceTextAction) if "needrestart" in action.path]
		self.assertEqual(action.source_text, "#$nrconf{restart} = 'i';")
		self.assertEqual(action.target_text, "$nrconf{restart} = 'a';")

	def test_user_packages(self) -> None:
		self.assertEqual(UserPackagesStep().actions(self.context()), [])
		(action,) = UserPackagesStep().actions(self.context(user_packages="python3-gpiozero fonts-noto-cjk"))
		assert isinstance(action, InstallPackagesAction)
		self.assertEqual(action.command, ["apt-get", "install", "-y", "python3-gpiozero", "fonts-noto-cjk"])

	def test_swap_file(self) -> None:
		self.assertEqual(SwapFileStep().actions(self.context(swap_size="0")), [])
		actions = SwapFileStep().actions(self.context(swap_size="8"))
		self.assertIn("fallocate -l 8G /swapfile", self.commands(actions))

	def test_fstab_entries_end_in_a_new_line(self) -> None:
		appended = [action for action in self.of_type(self.build(), AppendTextAction) if action.path == "/etc/fstab"]
		self.assertEqual(len(appended), 2)
		for action in appended:
			self.assertTrue(action.text.endswith("\n"), action.title)
			self.assertEqual(action.text.count("\n"), 1)

	def test_wear_reduction(self) -> None:
		self.assertEqual(WearReductionStep().actions(self.context(wear_reduction="false")), [])
		actions = WearReductionStep().actions(self.context(wear_reduction="true"))
		targets = [action.target_text for action in self.of_type(actions, ReplaceTextAction)]
		self.assertEqual(targets, ["ALGO=zstd", "PERCENT=25"])

	def test_cron_jobs_use_the_configured_times(self) -> None:
		actions = ScheduleStep().actions(self.context(upgrade_time="6:05", poweroff_time="23:30", vacuum_size="64"))
		upgrade = self.created(actions, "/etc/cron.d/kiosk-upgrade-system")
		self.assertIn("\n05 06 * * *\troot\t/home/kiosk/KioskForge/KioskUpdate.py\n", upgrade.text)
		(poweroff,) = [action for action in actions if getattr(action, "path", "") == "/etc/cron.d/kiosk-power-off"]
		self.assertIn("\n30 23 * * *\troot\tpoweroff\n", getattr(poweroff, "text"))
		self.assertIn("--vacuum-size=64M", self.created(actions, "/etc/cron.d/kiosk-vacuum-logs").text)
		self.assertIn("rm -fr /home/kiosk/.signals/*", self.created(actions, "/etc/cron.d/kiosk-clean-signals").text)

	def test_no_cron_jobs_for_disabled_times(self) -> None:
		paths = self.paths_created(ScheduleStep().actions(self.context(upgrade_time="", poweroff_time="")))
		self.assertEqual(paths, ["/etc/cron.d/kiosk-vacuum-logs", "/etc/cron.d/kiosk-clean-signals"])


class DesktopStepTests(StepTestCase):
	"""Tests the steps that install audio, X11, Wayland, and Chromium."""

	def test_each_kind_of_kiosk_gets_its_own_desktop_steps(self) -> None:
		expected = {
			"cli"         : [AutoLoginStep],
			"x11"         : [X11Step, AutoLoginStep],
			"web"         : [X11Step, ChromiumStep, AutoLoginStep],
			"web-wayland" : [WaylandStep, WaylandSessionStep],
		}
		steps : List[ForgeStep] = [WaylandStep(), X11Step(), ChromiumStep(), WaylandSessionStep(), AutoLoginStep()]
		for (kind, kinds) in expected.items():
			context = self.context(type=kind)
			self.assertEqual([type(step) for step in steps if step.applies(context)], kinds, kind)

	def test_audio(self) -> None:
		self.assertFalse(AudioStep().applies(self.context(sound_card="none")))
		actions = AudioStep().actions(self.context(sound_card="hdmi1"))
		(install,) = self.of_type(actions, InstallPackagesAction)
		self.assertEqual(install.command, ["apt-get", "install", "-y", "pipewire-audio", "pulseaudio-utils"])

	def test_raspberry_pi_5_gets_its_graphics_drivers(self) -> None:
		self.assertIn("/etc/X11/xorg.conf.d/99-v3d.conf", self.paths_created(X11Step().actions(self.context("Pi 5", type="web"))))
		self.assertNotIn("/etc/X11/xorg.conf.d/99-v3d.conf", self.paths_created(X11Step().actions(self.context("Pi 4B", type="web"))))

	def test_touch_panel_follows_screen_rotation(self) -> None:
		path = "/etc/X11/xorg.conf.d/99-kiosk-set-touch-rotation.conf"
		self.assertNotIn(path, self.paths_created(X11Step().actions(self.context(type="web"))))
		action = self.created(X11Step().actions(self.context(type="web", screen_rotation="flip")), path)
		self.assertIn('Option "CalibrationMatrix" "-1 0 1 0 -1 1 0 0 1"', action.text)

	def test_openbox_starts_the_desktop_script(self) -> None:
		action = self.created(X11Step().actions(self.context(type="x11", command="Launcher.py")), "/home/kiosk/.config/openbox/autostart")
		self.assertEqual(action.text, "#!/usr/bin/dash\n/home/kiosk/KioskForge/KioskDesktop.py\n")
		self.assertEqual((action.user, action.access), ("kiosk", 0o700))

	def test_automatic_login_starts_the_kiosk(self) -> None:
		actions = AutoLoginStep().actions(self.context(type="web"))
		login = self.created(actions, "/home/kiosk/.bash_login")
		self.assertIn("\twhile [ ! -f /home/kiosk/.signals/kiosk-booter-finish.flag ]; do\n", login.text)
		self.assertIn("\t/home/kiosk/KioskForge/KioskStart.py\n", login.text)
		override = self.created(actions, "/etc/systemd/system/getty@tty1.service.d/override.conf")
		self.assertIn("ExecStart=-/sbin/agetty --noissue --autologin kiosk %I $TERM\n", override.text)

	def test_wayland_url_is_passed_as_a_single_word(self) -> None:
		url = "https://example.org/kiosk?title=Bob's page&mode=full screen"
		actions = WaylandStep().actions(self.context(type="web-wayland", command=url))
		commands = [action.command for action in self.of_type(actions, ExternalAction)]
		self.assertIn(["snap", "set", "chromium", "url=" + url], commands)

	def test_wayland_rotates_the_screen(self) -> None:
		actions = WaylandStep().actions(self.context(type="web-wayland", screen_rotation="right"))
		frame = [action for action in self.of_type(actions, ExternalAction) if action.command[:3] == ["snap", "set", "ubuntu-frame"]]
		(display,) = [action for action in frame if action.command[3].startswith("display=")]
		self.assertIn("orientation: right ", display.command[3])
		self.assertEqual(len(display.command), 4)

	def frame_service(self, **options : str) -> str:
		actions = WaylandSessionStep().actions(self.context(type="web-wayland", **options))
		return self.created(actions, "/home/kiosk/.config/systemd/user/ubuntu-frame.service").text

	def test_wayland_hides_mouse_cursor_when_mouse_is_disabled(self) -> None:
		self.assertIn("ExecStart=/snap/bin/ubuntu-frame --cursor=null\n", self.frame_service(mouse="false"))
		self.assertEqual(self.runner.commands, [])

	def test_wayland_shows_mouse_cursor_when_mouse_is_enabled(self) -> None:
		self.assertIn("ExecStart=/snap/bin/ubuntu-frame\n", self.frame_service(mouse="true"))

	def test_wayland_decides_automatic_mouse_while_forging(self) -> None:
		self.runner.reply("udevadm", Result(0, UDEVADM))
		self.assertIn("ExecStart=/snap/bin/ubuntu-frame --cursor=null\n", self.frame_service(mouse="auto"))
		self.runner.reply("udevadm", Result(0, UDEVADM_MOUSE_ONLY))
		self.assertIn("ExecStart=/snap/bin/ubuntu-frame\n", self.frame_service(mouse="auto"))
		self.assertEqual(self.runner.commands, ["udevadm info --export-db"] * 2)


if __name__ == "__main__":
	unittest.main()
