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

import bcrypt

from kiosklib.core.errors import FieldError
from kiosklib.config.kiosk import Kiosk
from kiosklib.config.fields import REDACTED
from kiosklib.core.version import Version
from tests.support import FolderTestCase

PUBLIC_KEY = "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIHN1Y2hBRmFrZUtleUZvclVuaXRUZXN0c09ubHkxMjM0 user@desktop"
PRIVATE_KEY = "-----BEGIN OPENSSH PRIVATE KEY-----|bm90QVJlYWxLZXk=|Zm9yVGVzdHNPbmx5|-----END OPENSSH PRIVATE KEY-----|"


def kiosk_create() -> Kiosk:
	return Kiosk(Version("Test"))


class KioskTests(FolderTestCase):
	"""Tests the 'Kiosk' class: The actual options of a kiosk and their validation rules."""

	def accepts(self, name : str, value : str) -> None:
		kiosk_create().assign(name, value)

	def rejects(self, name : str, value : str) -> None:
		with self.assertRaises(FieldError, msg=f"{name}={value}"):
			kiosk_create().assign(name, value)

	def test_default_kiosk_survives_save_and_load(self) -> None:
		path = self.path("default.kiosk")
		kiosk_create().save(path)
		kiosk = kiosk_create()
		self.assertEqual(kiosk.load_list(path), [])
		self.assertEqual(kiosk.type.data, "web")
		self.assertEqual(kiosk.upgrade_time.data, "05:00")

	def test_all_options_are_documented(self) -> None:
		kiosk = kiosk_create()
		for name in kiosk.names:
			self.assertTrue(kiosk.field(name).hint, name)

	def test_comment_accepts_text_punctuation_and_foreign_letters(self) -> None:
		for comment in ["Room 12, back, kiosk that displays our website.", "Stue 3 (bagerst) - blåbærgrød & æbler: 50%!", r"a\b [x] {y} ^ ~ #1 'q'"]:
			self.accepts("comment", comment)

	def test_comment_rejects_separator_quotes_and_long_texts(self) -> None:
		# NOTE: The vertical bar is the field separator of discovery replies; it used to be accepted by mistake.
		self.rejects("comment", "Lobby | Reception")
		self.rejects("comment", 'The "big" kiosk')
		self.rejects("comment", "x" * 129)
		self.rejects("comment", "")
		self.accepts("comment", "x" * 128)

	def test_user_packages_accepts_a_single_package(self) -> None:
		# NOTE: The example in the documentation of the option, a single package, used to be rejected.
		self.accepts("user_packages", "python3-gpiozero")

	def test_user_packages_accepts_several_packages(self) -> None:
		self.accepts("user_packages", "python3-gpiozero libstdc++6 fonts-noto-cjk 7zip")
		self.accepts("user_packages", "")

	def test_user_packages_rejects_invalid_names(self) -> None:
		for value in ["Python3", "a", "one  two", "pkg;reboot", "-y", "one,two"]:
			self.rejects("user_packages", value)

	def test_hostname(self) -> None:
		self.accepts("hostname", "egypt-video-kiosk")
		self.accepts("hostname", "")
		self.rejects("hostname", "kiosk.example.org")
		self.rejects("hostname", "x" * 64)

	def test_choices(self) -> None:
		self.accepts("timezone", "Europe/Copenhagen")
		self.rejects("timezone", "Europe/Atlantis")
		self.accepts("keyboard", "dk")
		self.rejects("keyboard", "klingon")
		self.accepts("locale", "da_DK.UTF-8")
		self.rejects("locale", "da_DK")
		self.accepts("mouse", "auto")
		self.rejects("mouse", "yes")
		self.accepts("screen_rotation", "flip")
		self.rejects("screen_rotation", "180")

	def test_wifi_options(self) -> None:
		self.accepts("wifi_name", "My Wi-Fi \"Network\"")
		self.rejects("wifi_name", "x" * 33)
		self.accepts("wifi_code", "12345678")
		self.accepts("wifi_code", "a" * 64)
		self.rejects("wifi_code", "1234567")
		self.accepts("wifi_code", "")
		self.accepts("wifi_country", "DK")
		self.rejects("wifi_country", "dk")

	def test_ssh_keys(self) -> None:
		self.accepts("ssh_key_public", PUBLIC_KEY)
		self.accepts("ssh_key_public", "")
		self.rejects("ssh_key_public", "not a key")
		self.accepts("ssh_key_private", PRIVATE_KEY)
		self.rejects("ssh_key_private", "-----BEGIN OPENSSH PRIVATE KEY-----")

	def test_numeric_ranges(self) -> None:
		self.accepts("sound_level", "100")
		self.rejects("sound_level", "101")
		self.accepts("idle_timeout", "86400")
		self.rejects("idle_timeout", "86401")
		self.accepts("swap_size", "0")
		self.rejects("vacuum_size", "4097")

	def test_times_are_normalized(self) -> None:
		kiosk = kiosk_create()
		kiosk.assign("poweroff_time", "7:05")
		self.assertEqual(kiosk.poweroff_time.data, "07:05")
		self.rejects("upgrade_time", "25:00")

	def test_options_are_typed_attributes(self) -> None:
		kiosk = kiosk_create()
		self.assertEqual(kiosk.swap_size.data * 2, 8)
		self.assertIs(kiosk.cpu_boost.data, True)
		self.assertEqual((kiosk.upgrade_time.hour, kiosk.upgrade_time.minute), (5, 0))
		self.assertIn("web", kiosk.type.choices)
		for name in kiosk.names:
			self.assertIs(getattr(kiosk, name), kiosk.field(name))

	def test_check_reports_sound_card_without_sound(self) -> None:
		kiosk = kiosk_create()
		kiosk.assign("sound_card", "hdmi1")
		kiosk.assign("sound_level", "0")
		errors = kiosk.check("my.kiosk")
		self.assertEqual(len(errors), 1)
		self.assertIn("sound_level", errors[0].text)

	def test_check_accepts_silent_kiosk(self) -> None:
		kiosk = kiosk_create()
		kiosk.assign("sound_level", "0")
		self.assertEqual(kiosk.check("my.kiosk"), [])

	def test_redact_of_sensitive_options(self) -> None:
		# This is the exact list of options that 'KioskReport.py' redacts.
		kiosk = kiosk_create()
		kiosk.assign("ssh_key_public", PUBLIC_KEY)
		kiosk.assign("ssh_key_private", PRIVATE_KEY)
		kiosk.assign("wifi_name", "MuseumNet")
		kiosk.assign("wifi_code", "top secret password")
		kiosk.redact(["comment", "user_code", "ssh_key_public", "ssh_key_private", "wifi_code", "wifi_name"])

		text = kiosk.render()
		for secret in [PUBLIC_KEY, PRIVATE_KEY, "MuseumNet", "top secret password"]:
			self.assertNotIn(secret, text)
		self.assertIn(f"\nuser_code={REDACTED}\n", text)
		self.assertIn(f"\nssh_key_private={REDACTED}\n", text)


class KioskFinalizeTests(unittest.TestCase):
	"""Tests 'Kiosk.finalize()', which completes a kiosk before it is written to an installation medium."""

	def test_finalize_completes_the_kiosk_for_the_medium(self) -> None:
		kiosk = kiosk_create()
		kiosk.assign("user_code", "correct horse battery staple")
		kiosk.assign("wifi_name", "IEEE")
		kiosk.assign("wifi_code", "password")
		kiosk.assign("ssh_key_public", PUBLIC_KEY)
		kiosk.assign("ssh_key_private", PRIVATE_KEY)

		kiosk.finalize()

		self.assertRegex(kiosk.hostname.data, r"^kiosk-\d{1,5}$")
		self.assertTrue(bcrypt.checkpw(b"correct horse battery staple", kiosk.user_code.data.encode("utf-8")))
		self.assertEqual(kiosk.wifi_code.data, "f42c6fc52df0ebef9ebb4b90b38a5f902e83fe1b135a70e23aed762e9710a12e")
		self.assertEqual(kiosk.ssh_key_public.data, PUBLIC_KEY)
		# The kiosk only needs the public key so the private key is never copied to it.
		self.assertEqual(kiosk.ssh_key_private.data, "")

	def test_finalize_keeps_what_is_complete_already(self) -> None:
		kiosk = kiosk_create()
		kiosk.assign("hostname", "lobby")
		kiosk.finalize()
		hashed = kiosk.user_code.data
		kiosk.finalize()
		self.assertEqual(kiosk.hostname.data, "lobby")
		self.assertEqual(kiosk.user_code.data, hashed)
		# An open Wi-Fi network (a name but no password) stays open.
		kiosk.assign("wifi_name", "FreeWifi")
		kiosk.finalize()
		self.assertEqual(kiosk.wifi_code.data, "")


if __name__ == "__main__":
	unittest.main()
