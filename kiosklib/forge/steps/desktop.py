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

# The steps of the forge process that install what the kiosk shows and plays: Audio, X11 or Wayland, Chromium, and the automatic
# login that starts it all on every boot.

import stat

from kiosklib.core.builder import TextBuilder
from kiosklib.forge.actions import ActionList, AptAction, CreateTextWithUserAndModeAction, CustomAction, ExternalAction
from kiosklib.forge.actions import InstallPackagesAction, InstallPackagesNoRecommendsAction
from kiosklib.forge.steps.base import ForgeContext, ForgeStep
from kiosklib.runtime.display import mouse_resolve, ubuntu_frame_command


# NOTE: The matrices have been verified against https://wiki.ubuntu.com/X/InputCoordinateTransformation.
MATRICES = {
	'none'  : '1 0 0 0 1 0 0 0 1',
	'left'  : '0 -1 1 1 0 0 0 0 1',
	'flip'  : '-1 0 1 0 -1 1 0 0 1',
	'right' : '0 1 0 -1 0 1 0 0 1'
}

WAYLAND_ORIENTATION = {
	"none"  : "normal",
	"left"  : "left",
	"flip"  : "inverted",
	"right" : "right"
}

WAYLAND_CONFIGURATION = """
layouts:
# keys here are layout labels (used for atomically switching between them)
# when enabling displays, surfaces should be matched in reverse recency order
  default:                         # the default layout
    cards:
    # a list of cards (currently matched by card-id)
    - card-id: 0
      HDMI-A-1:
        # This output supports the following modes: 1920x1080@60.0, 1920x1080@59.9,
        # 1920x1080@30.0, 1920x1080@30.0, 1920x1080@50.0, 1920x1080@25.0, 1680x1050@59.9,
        # 1280x1024@75.0, 1280x1024@60.0, 1440x900@75.0, 1440x900@59.9, 1280x960@60.0,
        # 1152x864@75.0, 1280x720@60.0, 1280x720@59.9, 1280x720@50.0, 1440x576@50.0,
        # 1024x768@75.0, 1024x768@70.1, 1024x768@60.0, 800x600@75.0, 800x600@60.3,
        # 800x600@56.2, 720x576@50.0, 720x480@60.0, 720x480@59.9, 640x480@75.0,
        # 640x480@66.7, 640x480@60.0, 640x480@59.9, 720x400@70.1
        #
        # Uncomment the following to enforce the selected configuration.
        # Or amend as desired.
        #
         state: enabled        # "enabled" or "disabled", defaults to "enabled"
         position: [0, 0]      # Defaults to [0, 0]
         orientation: {orientation} # "normal", "left", "right", or "inverted", defaults to "normal"
         scale: 1
         group: 0      # Outputs with the same non-zero value are treated as a single display
      HDMI-A-2:
        # (disconnected)
""".strip()


class AudioStep(ForgeStep):
	"""Installs the PipeWire audio system (the sound card itself is selected on every boot by 'KioskStart.py')."""

	def applies(self, context : ForgeContext) -> bool:
		return context.kiosk.sound_card.data != "none"

	def _build(self, context : ForgeContext, script : ActionList) -> None:
		# Install PipeWire audio system only if explicitly enabled.
		# NOTE: Uncommenting '#hdmi_drive=2' in 'config.txt' MAY be necessary in some cases, albeit it works without for me.

		script += CustomAction("Configuring audio subsystem:", lambda: None)

		# Install PipeWire audio subsystem, which is configured in 'KioskStart.py' (all attempts of configuring PipeWire
		# with 'sudo', 'os.seteuid()', and so on in 'KioskConfig.py' failed).
		# NOTE: "pulseaudio-utils" is required because 'wpctl' is unusable for scripting purposes so we install 'pactl'.
		script += InstallPackagesAction("... Installing PipeWire packages.", ["pipewire-audio", "pulseaudio-utils"])


class WaylandStep(ForgeStep):
	"""Installs Ubuntu Frame (Wayland) and Chromium for 'web-wayland' type kiosks."""

	def applies(self, context : ForgeContext) -> bool:
		return context.kiosk.type.data == "web-wayland"

	def _build(self, context : ForgeContext, script : ActionList) -> None:
		kiosk = context.kiosk
		paths = context.paths

		# Install Ubuntu Frame (Wayland-based) instead of X11.
		script += ExternalAction("Installing Ubuntu Frame for Wayland.", "snap install ubuntu-frame")
		script += ExternalAction("Configuring Ubuntu Frame for kiosk use.", "snap set ubuntu-frame daemon=true")

		# Install Chromium as we use its kiosk mode (also installs CUPS, see below).
		script += ExternalAction("Installing Chromium web browser.", "snap install chromium")
		script += ExternalAction("Configuring Chromium for Ubuntu Frame.", "snap set chromium daemon=true")
		script += ExternalAction("Connecting Chromium with Wayland.", "snap connect chromium:wayland")

		# NOTE: The line below appears to be irrelevant for browsing local files in the HOME folder.
		# script += ExternalAction("Making Chromium able to access to local files.", "snap connect chromium:removable-media")

		# Install Chromium as we use its kiosk mode (also installs CUPS, see below).
		script += ExternalAction("Installing Chromium web browser.", "snap install chromium")

		# ...Stop and remove the Common Unix Printing Server (cups) as it is a security risk that we don't need in a kiosk.
		script += ExternalAction(
			"Purging Common Unix Printing System (cups) installed automatically with Chromium.",
			"snap remove --purge cups"
		)

		# NOTE: Do NOT remove the 'gnome-42-2204' snap as this makes Chromium fail silently!
		# NOTE: Do NOT remove the 'gtk-common-themes' snap as this makes Chromium crash and refuse to restart!

		# Write almost empty Chromium preferences file to disable translate feature.
		lines = TextBuilder()
		lines += '{"translate":{"enabled":false}}'
		script += CreateTextWithUserAndModeAction(
			"Disabling Translate feature in Chromium web browser.",
			paths.join("snap/chromium/common/chromium/Default/Preferences"),
			paths.user,
			stat.S_IRUSR | stat.S_IWUSR,
			lines.text
		)
		del lines

		# NOTE: The command is passed as a list of words, not as a string, as the URL is free to contain spaces and quotes.
		script += ExternalAction("Configuring starting page in Chromium.", ["snap", "set", "chromium", f"url={kiosk.command.data}"])

		# Tell Wayland to rotate the screen as per the kiosk configuration.
		if kiosk.screen_rotation.data != "none":
			orientation = WAYLAND_ORIENTATION[kiosk.screen_rotation.data]
			script += ExternalAction(
				"Configure Wayland to rotate the screen.",
				["snap", "set", "ubuntu-frame", "display=" + WAYLAND_CONFIGURATION.format(orientation=orientation)]
			)
			del orientation


class X11Step(ForgeStep):
	"""Installs X11 and the Openbox window manager for 'x11' and 'web' type kiosks."""

	def applies(self, context : ForgeContext) -> bool:
		return context.kiosk.type.data in ["x11", "web"]

	def _build(self, context : ForgeContext, script : ActionList) -> None:
		kiosk = context.kiosk
		paths = context.paths

		script += CustomAction("Installing X11 with Openbox window manager:", lambda: None)

		# Install X Windows server and the Openbox window manager.
		script += InstallPackagesNoRecommendsAction(
			"... Installing X Windows and Openbox window manager.",
			["xserver-xorg", "x11-xserver-utils", "xinit", "openbox", "xdg-utils"]
		)

		# Ubuntu Server 24.04.x on Raspberry Pi 5 needs an obscure fix for X11 to discover its GPU and screens.
		# Source: https://forums.raspberrypi.com/viewtopic.php?t=358853
		if context.board == "Pi 5":
			script += CustomAction("Installing Raspberry Pi 5 graphics drivers:", lambda: None)
			script += InstallPackagesNoRecommendsAction("... Installing Rasperry Pi System Configuration tool", ["raspi-config"])
			script += ExternalAction(
				"... Downloading X11 graphics driver for Pi 5.",
				"wget -q https://archive.raspberrypi.org/debian/pool/main/g/gldriver-test/gldriver-test_0.15_all.deb"
			)
			script += AptAction("... Installing X11 graphics driver for Pi 5.", "apt-get install -y ./gldriver-test_0.15_all.deb")
			script += ExternalAction("... Deleting downloaded Pi 5 graphics driver file.", "rm -f gldriver-test_0.15_all.deb")

			script += AptAction(
				"... Installing GPU drivers for hardware Pi 5 H.265 decoder.",
				"apt-get install -y linux-firmware-raspi mesa-utils libgl1-mesa-dri"
			)

			# Create X11 configuration file to enable Pi 5 hardware H.265 decoder.
			lines  = TextBuilder()
			lines += 'Section "Device"'
			lines += '\tIdentifier "Card1"'
			lines += '\tDriver "modesetting"'
			lines += '\tOption "kmsdev" "/dev/dri/card1"'
			lines += '\tOption "ShadowFB" "false"'
			lines += 'EndSection'
			lines += ''
			lines += 'Section "Screen"'
			lines += '\tIdentifier "Screen0"'
			lines += '\tDevice "Card1"'
			lines += 'EndSection'
			script += CreateTextWithUserAndModeAction(
				"... Creating X11 configuration file to enable Pi 5 H.265 hardware decoder.",
				"/etc/X11/xorg.conf.d/20-modesetting.conf",
				"root",
				stat.S_IRUSR | stat.S_IRGRP | stat.S_IROTH,
				lines.text
			)
			del lines

			# Create X11 configuration file to use Pi 5 graphics driver.
			lines  = TextBuilder()
			lines += 'Section "OutputClass"'
			lines += '\tIdentifier "vc4"'
			lines += '\tMatchDriver "vc4"'
			lines += '\tDriver "modesetting"'
			lines += '\tOption "PrimaryGPU" "true"'
			lines += 'EndSection'
			script += CreateTextWithUserAndModeAction(
				"... Creating X11 configuration file to enable Pi 5 GPU.",
				"/etc/X11/xorg.conf.d/99-v3d.conf",
				"root",
				stat.S_IRUSR | stat.S_IRGRP | stat.S_IROTH,
				lines.text
			)
			del lines

		# Create X11 configuration file to rotate the TOUCH panel, not the display itself (see KioskDesktop.py).
		# NOTE: This file is always created, when the screen is rotated, but has no effect on non-touch displays.
		# NOTE: I'd love to create this file in 'KioskStart.py', but it runs as the created user, not as root.
		if kiosk.screen_rotation.data != "none":
			# Write '/etc/X11/xorg.conf.d/99-kiosk-set-touch-rotation.conf' to make X11 rotate the touch panel itself.
			# Source: https://gist.github.com/autofyrsto/6daa5d41c7f742dd16c46c903ba15c8f
			lines  = TextBuilder()
			lines += 'Section "InputClass"'
			lines += '\tIdentifier "Coordinate Transformation Matrix"'
			lines += '\tMatchIsTouchscreen "on"'
			lines += '\tMatchDevicePath "/dev/input/event*"'
			lines += '\tMatchDriver "libinput"'
			lines += f'\tOption "CalibrationMatrix" "{MATRICES[kiosk.screen_rotation.data]}"'
			lines += 'EndSection'
			script += CreateTextWithUserAndModeAction(
				"... Creating X11 configuration file to rotate touch panel (if any).",
				"/etc/X11/xorg.conf.d/99-kiosk-set-touch-rotation.conf",
				"root",
				stat.S_IRUSR | stat.S_IRGRP | stat.S_IROTH,
				lines.text
			)
			del lines

		# Create fresh Openbox autostart script (overwrite the existing autostart script, if any).
		# NOTE: Openbox does honor the shebang (#!) as Openbox always uses the 'dash' shell.
		# NOTE: For this reason, we start the Python script indirectly through an-hoc Dash script.
		lines  = TextBuilder()
		lines += "#!/usr/bin/dash"
		lines += f"{paths.script('KioskDesktop.py')}"
		script += CreateTextWithUserAndModeAction(
			"... Creating Openbox startup script.",
			paths.join(".config/openbox/autostart"),
			paths.user,
			stat.S_IRUSR | stat.S_IWUSR | stat.S_IXUSR,
			lines.text
		)
		del lines


class ChromiumStep(ForgeStep):
	"""Installs the Chromium web browser for 'web' type kiosks."""

	def applies(self, context : ForgeContext) -> bool:
		return context.kiosk.type.data == "web"

	def _build(self, context : ForgeContext, script : ActionList) -> None:
		paths = context.paths

		script += CustomAction("Installing Chromium web browser:", lambda: None)

		# Install Chromium as we use its kiosk mode (also installs CUPS, see below).
		script += ExternalAction("... Installing 'chromium' snap.", "snap install chromium")

		# ...Stop and remove the Common Unix Printing Server (cups) as it is a security risk that we don't need in a kiosk.
		script += ExternalAction(
			"... Purging Common Unix Printing System (cups) installed with Chromium.",
			"snap remove --purge cups"
		)

		# NOTE: Do NOT remove the 'gnome-42-2204' snap as this makes Chromium fail silently!
		# NOTE: Do NOT remove the 'gtk-common-themes' snap as this makes Chromium crash and refuse to restart!

		# Write almost empty Chromium preferences file to disable translate.
		lines = TextBuilder()
		lines += '{"translate":{"enabled":false}}'
		script += CreateTextWithUserAndModeAction(
			"... Disabling Translate feature in Chromium web browser.",
			paths.join("snap/chromium/common/chromium/Default/Preferences"),
			paths.user,
			stat.S_IRUSR | stat.S_IWUSR,
			lines.text
		)
		del lines

		# Install 'xprintidle' used to detect X idle periods and restart the browser (required even if idle_timeout == 0).
		script += InstallPackagesNoRecommendsAction(
			"... Installing 'xprintidle' used to restart Chromium when idle timeout expires.",
			["xprintidle"]
		)


class WaylandSessionStep(ForgeStep):
	"""Creates the systemd services that start Ubuntu Frame and Chromium on 'web-wayland' type kiosks."""

	def applies(self, context : ForgeContext) -> bool:
		return context.kiosk.type.data == "web-wayland"

	def _build(self, context : ForgeContext, script : ActionList) -> None:
		kiosk = context.kiosk
		paths = context.paths

		# If using Wayland.

		# Create systemd service to allocate a session for the kiosk user.
		lines  = TextBuilder()
		lines += "[Service]"
		lines += "# This is what causes a user session to be allocated for the kiosk user."
		lines += f"User={paths.user}"
		lines += "PAMName=login"
		lines += "TTYPath=/dev/tty1"
		lines += "ExecStart="
		lines += "ExecStart=/usr/bin/systemctl --user start --wait user-session.target"
		script += CreateTextWithUserAndModeAction(
			"Creating global systemd script to allocate a session for the user.",
			"/etc/systemd/system/user-session.service",
			"root",
			stat.S_IRUSR | stat.S_IWUSR | stat.S_IRGRP | stat.S_IWGRP | stat.S_IROTH,
			lines.text
		)
		del lines
		script += ExternalAction("Enabling global systemd user-session service.", "systemctl enable user-session.service")

		# Create systemd service to run Ubuntu Frame under the kiosk user.
		lines  = TextBuilder()
		lines += "[Unit]"
		lines += "Description=KioskForge: Ubuntu Frame launcher"
		lines += "Before=xdg-desktop-autostart.target"
		lines += "BindsTo=graphical-session.target"
		lines += "[Service]"
		lines += "ExecStartPre=/usr/bin/dbus-update-activation-environment --systemd WAYLAND_DISPLAY=wayland-0"
		lines += "ExecStart="
		# Honor the 'mouse' option by asking Ubuntu Frame to hide the mouse cursor if the mouse is disabled.
		# NOTE: The value 'auto' is decided right now, while forging, depending on whether a touchscreen is connected.
		lines += "ExecStart=" + " ".join(ubuntu_frame_command(mouse_resolve(context.runner, kiosk.mouse.data)))
		script += CreateTextWithUserAndModeAction(
			"Creating user-specific systemd service to launch Ubuntu Frame.",
			paths.join(".config/systemd/user/ubuntu-frame.service"),
			paths.user,
			stat.S_IRUSR | stat.S_IWUSR,
			lines.text
		)
		del lines
		script += ExternalAction("Enabling custom systemd Ubuntu Frame service.", "systemctl enable ubuntu-frame.service")

		# Create systemd service to launch Chromium.
		lines  = TextBuilder()
		lines += "[Unit]"
		lines += "Description=KioskForge: Chromium launcher"
		lines += "After=ubuntu-frame.service"
		lines += "[Service]"
		lines += "ExecStart="
		lines += f"ExecStart=/snap/bin/chromium --kiosk '{kiosk.command.data}'"
		script += CreateTextWithUserAndModeAction(
			"Creating user-specific systemd service to launch Chromium.",
			paths.join(".config/systemd/user/chromium.service"),
			paths.user,
			stat.S_IRUSR | stat.S_IWUSR,
			lines.text
		)
		del lines
		script += ExternalAction("Enabling custom systemd Chromium service.", "systemctl enable chromium.service")

		# Start all of the above in one operation.
		lines  = TextBuilder()
		lines += "[Unit]"
		lines += "Description=KioskForge: Chromium launcher"
		lines += "Wants=ubuntu-frame.service chromium.service"
		script += CreateTextWithUserAndModeAction(
			"Creating user-specific systemd service to launch Chromium.",
			paths.join(".config/systemd/user/user-session.target"),
			paths.user,
			stat.S_IRUSR | stat.S_IWUSR,
			lines.text
		)
		del lines
		script += ExternalAction("Start Wayland and then Chromium when booting.", "systemctl add-wants graphical.target user-session.service")


class AutoLoginStep(ForgeStep):
	"""Logs the kiosk user in automatically on every boot, which starts 'KioskStart.py' (all types but 'web-wayland')."""

	def applies(self, context : ForgeContext) -> bool:
		return context.kiosk.type.data != "web-wayland"

	def _build(self, context : ForgeContext, script : ActionList) -> None:
		paths = context.paths

		# Append lines to '~kiosk/.bash_login' to execute the startup script (which handles redundant requests, etc.).
		lines  = TextBuilder()
		lines += '#!/usr/bin/bash'
		lines += ''
		lines += "# Make sure Python doesn't litter everything and wear the storage medium by writing bytecode everywhere."
		lines += 'export PYTHONDONTWRITEBYTECODE=1'
		lines += ''
		# NOTE: Don't use 'set -e', it logs out whenever an error occurs in the logged in SSH session...
		# NOTE: Don't logout as 'systemd' will respawn the login process right away, causing havoc as it restarts X11, etc.
		# NOTE: Not logging out leads to a "zombie" shell session, but it dies very soon when 'KioskUpdate.py' reboots.
		lines += '# If an interactive login (not an SSH session), start KioskStart.py.'
		lines += 'if [[ -z "$SSH_CLIENT" ]]; then'
		lines += "\t# Wait for the 'kiosk-booter-finish.flag' file to be created in ~/.signals."
		lines += f'\twhile [ ! -f {paths.signal("kiosk-booter-finish.flag")} ]; do'
		lines += '\t\tsleep 1;'
		lines += '\tdone'
		lines += "# Remove the flag file after we've seen it as nobody else does it."
		lines += f'\trm -f {paths.signal("kiosk-booter-finish.flag")}'
		lines += ''
		lines += '\t# Start the KioskStart.py script, which is responsible for starting X11 and/or the kiosk.'
		lines += f'\t{paths.script("KioskStart.py")}'
		lines += 'fi'
		lines += ''
		lines += '# An SSH session, simply set up the environment, incl. the kiosklog() function, and let the user inside.'
		lines += '. ~/.bashrc'
		script += CreateTextWithUserAndModeAction(
			"Creating ~kiosk/.bash_login to start up the kiosk at every boot.",
			paths.join(".bash_login"),
			paths.user,
			stat.S_IRUSR | stat.S_IWUSR,
			lines.text
		)
		del lines

		# Set up automatic login for the kiosk user using systemd.
		lines  = TextBuilder()
		lines += "[Unit]"
		lines += "Description=KioskForge: Auto-login kiosk user and start kiosk"
		lines += "Requires=network-online.target"
		lines += "Requires=multi-user.target"
		lines += ""
		lines += "[Service]"
		lines += "Type=simple"
		lines += "ExecStart="
		lines += f"ExecStart=-/sbin/agetty --noissue --autologin {paths.user} %I $TERM"
		script += CreateTextWithUserAndModeAction(
			"Creating systemd auto-login override to start the kiosk.",
			"/etc/systemd/system/getty@tty1.service.d/override.conf",
			"root",
			stat.S_IRUSR | stat.S_IWUSR | stat.S_IRGRP | stat.S_IROTH,
			lines.text
		)
		del lines
#		else:
#			# NOTE: I never did manage to get the systemd service to even start up (I've stopped playing with it for now).
#			lines  = TextBuilder()
#			lines += "[Unit]"
#			lines += "Description=KioskForge: Kiosk launcher"
#			lines += "After=network-online.target"
#			lines += "After=multi-user.target"
#			lines += ""
#			lines += "[Service]"
#			lines += "User=kiosk"
#			lines += "Group=kiosk"
#			lines += "Type=simple"
#			lines += "ExecStart="
#			lines += "ExecStart=/home/kiosk/KioskForge/KioskStart.py"
#			lines += "StandardOutput=tty"
#			lines += "StandardError=tty"
#			lines += ""
#			lines += "[Install]"
#			lines += "WantedBy=multi-user.target"
#			script += CreateTextWithUserAndModeAction(
#				"Creating systemd kiosk service.",
#				"/etc/systemd/system/kiosk.service",
#				"root",
#				stat.S_IRUSR | stat.S_IWUSR | stat.S_IRGRP | stat.S_IWGRP | stat.S_IROTH,
#				lines.text
#			)
#
#			# Enable the new systemd unit.
#			script += ExternalAction("Enabling systemd kiosk service", "systemctl enable kiosk")
