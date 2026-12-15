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

from kiosklib.config.secrets import hostname_create, password_create, password_hash, password_hashed
from kiosklib.config.secrets import wifi_password_hash, wifi_password_hashed


class PasswordTests(unittest.TestCase):
	"""Tests the password and Wi-Fi key functions."""

	def test_password_hash_can_be_verified(self) -> None:
		hashed = password_hash("my11silly19long7password:")
		self.assertTrue(password_hashed(hashed))
		self.assertTrue(bcrypt.checkpw(b"my11silly19long7password:", hashed.encode("utf-8")))
		self.assertFalse(bcrypt.checkpw(b"something else", hashed.encode("utf-8")))

	def test_password_hash_leaves_hashed_password_alone(self) -> None:
		hashed = password_hash("secret")
		self.assertEqual(password_hash(hashed), hashed)

	def test_password_hash_rejects_empty_and_too_long_passwords(self) -> None:
		for password in ["", "x" * 73, "æ" * 37]:
			with self.assertRaises(ValueError):
				password_hash(password)

	def test_password_hash_accepts_72_bytes(self) -> None:
		self.assertTrue(password_hashed(password_hash("æ" * 36)))

	def test_password_hashed_requires_a_complete_hash(self) -> None:
		self.assertTrue(password_hashed("$2b$12$" + "." * 53))
		self.assertTrue(password_hashed("$2a$10$" + "A" * 53))
		# NOTE: These are perfectly valid passwords that merely look a bit like a hash: They used to be stored unhashed.
		for password in ["$2b$", "$2b$hello", "$2b$12$tooshort", "$2b$12$" + "." * 54, "$1$12$" + "." * 53, "secret", ""]:
			self.assertFalse(password_hashed(password), password)

	def test_wifi_password_hash_matches_ieee_test_vector(self) -> None:
		# The test vector from the IEEE 802.11i standard (annex H.4.1).
		self.assertEqual(
			wifi_password_hash("IEEE", "password"),
			"f42c6fc52df0ebef9ebb4b90b38a5f902e83fe1b135a70e23aed762e9710a12e"
		)

	def test_wifi_password_hash_leaves_hashed_key_alone(self) -> None:
		key = "f42c6fc52df0ebef9ebb4b90b38a5f902e83fe1b135a70e23aed762e9710a12e"
		self.assertEqual(wifi_password_hash("AnyNetwork", key), key)

	def test_wifi_password_hash_rejects_invalid_lengths(self) -> None:
		for password in ["1234567", "x" * 64]:
			with self.assertRaises(ValueError):
				wifi_password_hash("Network", password)

	def test_wifi_password_hashed_requires_hexadecimal_digits(self) -> None:
		self.assertTrue(wifi_password_hashed("0123456789abcdef" * 4))
		self.assertTrue(wifi_password_hashed("0123456789ABCDEF" * 4))
		self.assertFalse(wifi_password_hashed("x" * 64))
		self.assertFalse(wifi_password_hashed("ab" * 31))

	def test_password_create(self) -> None:
		self.assertNotEqual(password_create(32), password_create(32))
		self.assertGreaterEqual(len(password_create(32)), 32)

	def test_hostname_create(self) -> None:
		for _ in range(20):
			self.assertRegex(hostname_create("kiosk-"), r"^kiosk-\d{1,5}$")


if __name__ == "__main__":
	unittest.main()
