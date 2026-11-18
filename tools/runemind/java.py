"""The pinned Java toolchain under toolchains/."""
import re

from . import TOOLCHAINS, require

def home(toolchain):
    """Return the toolchain directory, after checking it holds a Java runtime."""
    path = TOOLCHAINS / toolchain
    require((path / "bin/java").is_file() and (path / "release").is_file(), f"Pinned Java is incomplete: {path}")
    return path

def major(toolchain):
    """Return the toolchain's Java major version."""
    release = home(toolchain) / "release"
    match = re.search(r'^JAVA_VERSION="(\d+)', release.read_text(), re.MULTILINE)
    require(match, f"No JAVA_VERSION in {release}")
    return int(match[1])
