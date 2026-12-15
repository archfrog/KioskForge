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

# Library module that selects the KioskForge files that are copied to the kiosk when an installation medium is prepared.

# Import Python v3.x's type hints as these are used extensively in order to allow MyPy to perform static checks on the code.
from typing import List, Tuple

import glob
import os

from kiosklib.core.errors import KioskError

# The scripts that are only used by the developers of KioskForge and therefore are not copied to the kiosk.
DEVELOPER_SCRIPTS = ["build.py", "check.py"]

# The name of the folder that holds the KioskForge library.
LIBRARY = "kiosklib"


def library_sources(origin : str) -> List[Tuple[str, str]]:
	"""Returns all files in the library folder, and in all of its sub-folders, as (path of file, name in archive) pairs."""
	library = os.path.join(origin, LIBRARY)
	if not os.path.isdir(library):
		raise KioskError("Not a folder: " + library)

	result = []
	for (folder, folders, files) in os.walk(library):
		# Ignore folders such as '__pycache__' and hidden folders and visit the rest in a predictable order.
		folders[:] = sorted(name for name in folders if name != "__pycache__" and not name.startswith("."))

		for name in sorted(files):
			if name.startswith("."):
				continue
			source = os.path.join(folder, name)
			# NOTE: The names in a Zip archive always use forward slashes, also when the archive is made on Windows.
			result.append((source, os.path.relpath(source, origin).replace(os.sep, "/")))

	return result


def forge_sources(origin : str) -> List[Tuple[str, str]]:
	"""
		Returns the KioskForge files to copy to the kiosk as a list of (path of file, name in archive) pairs.

		All source files are included, even 'KioskForge.py', for posterity.  The build scripts are not.
	"""
	result = []

	for source in sorted(glob.glob(os.path.join(glob.escape(origin), "*.py"))):
		# Exclude the build scripts.
		if os.path.basename(source) in DEVELOPER_SCRIPTS:
			continue
		result.append((source, os.path.basename(source)))

	result += library_sources(origin)

	# Add the documentation, in Markdown format, for posterity if somebody examines the kiosk ten years down the road.
	if os.path.isfile(os.path.join(origin, "README.md")):
		result.append((os.path.join(origin, "README.md"), "README.md"))
		pattern = "*.md"
	else:
		pattern = "*.html"
	for source in sorted(glob.glob(os.path.join(glob.escape(origin), "docs", pattern))):
		result.append((source, "docs/" + os.path.basename(source)))

	return result
