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

# Library module with the functions that create and hash the secrets of a kiosk: The password of the kiosk user and the Wi-Fi
# password.  Also creates random host names for kiosks without one.

import re
import secrets
from hashlib import pbkdf2_hmac

# Import the bcrypt PyPi package, which is a dependency in the 'uv' 'pyproject.toml' file.
import bcrypt

# The maximum number of BYTES (not characters) that 'bcrypt' is able to hash.
BCRYPT_MAXIMUM_BYTES = 72

# A complete 'bcrypt' hash: Version, cost, and 53 characters of salt and hash.
BCRYPT_HASH_REGEX = re.compile(r"\$2[abxy]\$\d\d\$[./A-Za-z0-9]{53}")

# A Wi-Fi pre-shared key (PSK): 64 hexadecimal digits.
WIFI_PSK_REGEX = re.compile(r"[0-9A-Fa-f]{64}")


def hostname_create(basename : str) -> str:
	"""Creates a random host name of the form '{basename}{number}', where number is an integer from zero to 99,999."""
	number = secrets.randbelow(100000)
	return f"{basename}{number}"


# Source: https://stackoverflow.com/a/63160092
def password_create(length : int) -> str:
	return secrets.token_urlsafe(length)


def password_hash(text : str) -> str:
	"""Hashes an unhashed password, already hashed passwords are returned unaltered."""

	# If the password is already hashed, simply return it unaltered.
	if password_hashed(text):
		return text

	# Convert UTF-8 string into a byte string.
	data = text.encode('utf-8')

	# Verify the that the length of the password fits the constraints of bcrypt (which counts bytes, not characters).
	if len(data) < 1 or len(data) > BCRYPT_MAXIMUM_BYTES:
		raise ValueError(f"User password must be between 1 and {BCRYPT_MAXIMUM_BYTES} bytes long when encoded as UTF-8")

	# Create and return a hashed password.
	return bcrypt.hashpw(data, bcrypt.gensalt()).decode('utf-8')


def password_hashed(text : str) -> bool:
	"""Returns True if a password is a 'bcrypt' hash already, otherwise False."""
	return BCRYPT_HASH_REGEX.fullmatch(text) is not None


def wifi_password_hash(ssid : str, password : str) -> str:
	"""Hashes a Wi-Fi password into a Wi-Fi PSK if not already hashed.  If already hashed, it is returned unaltered."""
	if wifi_password_hashed(password):
		return password

	# Verify the that the length of the password fits the constraints of WPA.
	if len(password) < 8 or len(password) > 63:
		raise ValueError("Wi-Fi password must be between 8 and 63 characters long")

	# Make a PBKDF2_SHA1 hash with 4096 iterations and 32 bytes of output.
	result = pbkdf2_hmac('sha1', password.encode('utf_8'), ssid.encode('utf_8'), 4096, dklen=32).hex()

	return result


def wifi_password_hashed(password : str) -> bool:
	"""Returns True if a Wi-Fi password is a pre-shared key (PSK) already, otherwise False."""
	return WIFI_PSK_REGEX.fullmatch(password) is not None
