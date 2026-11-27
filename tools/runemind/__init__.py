"""Errors, paths, endpoints, and Runemind's placement policy."""
from pathlib import Path
from typing import NamedTuple, Optional

class PackError(Exception):
    """An expected failure, reported without a traceback."""


def require(condition, message):
    if not condition:
        raise PackError(message)

BASE = Path("/var/lib/runemind")
PROJECT = BASE / "project"
UPSTREAM = BASE / "reference/upstream"
UNPACKED = BASE / "reference/datapacks"
MINECRAFT_REFERENCE = BASE / "reference/minecraft"
CACHE = BASE / "downloads"
TOOLCHAINS = BASE / "toolchains"
RUNTIME = BASE / "runtime"
MODS = RUNTIME / "mods"
BACKUPS = RUNTIME / "backups"
DISPLACED = RUNTIME / "displaced"
RUNTIME_LOCK = RUNTIME / ".runemind.lock"
PROPERTIES = RUNTIME / "server.properties"
SERVE_SCRIPT = BASE / "serve.sh"
PLAN = BASE / "plan.json"

LOCK_FILE = PROJECT / "pack/mods.lock.json"
MANIFEST = PROJECT / "pack/mods.json"
SOURCE_PINS = PROJECT / "pack/sources.json"
PACK_CONFIG = PROJECT / "pack/config"
PACK_DATAPACKS = PROJECT / "pack/datapacks"
PACK_PROPERTIES = PROJECT / "pack/server.properties"

PACK_VERSION = "0.1.0"
OUTPUT = BASE / f"runemind-{PACK_VERSION}.mrpack"

MODRINTH_API = "https://api.modrinth.com/v2/"
MOJANG_MANIFEST = "https://piston-meta.mojang.com/mc/game/version_manifest_v2.json"
FABRIC_META = "https://meta.fabricmc.net/v2/"
USER_AGENT = f"runemind-pack/{PACK_VERSION} (private hobby project)"
HASHES = ("sha1", "sha512")

JAVA_ARGS = (
    "-Xms2G",
    "-Xmx8G",
    "-XX:+UseZGC",
    "--sun-misc-unsafe-memory-access=allow",
)

# server.properties keys install fills with a random value when empty or missing.
SECRETS = ("rcon.password", "management-server-secret")


# Modrinth environment value -> (client, server)
ENVIRONMENTS = {
    "client_and_server": (True, True),
    "client_only": (True, False),
    "client_only_server_optional": (True, True),
    "server_only": (False, True),
    "server_only_client_optional": (True, True),
    "dedicated_server_only": (False, True),
    "client_or_server": (True, True),
    "client_or_server_prefers_both": (True, True),
}


class Kind(NamedTuple):
    """A kind of locked file: which Modrinth releases fit it, what its files are called, and where it goes."""
    section: str      # lock list, and the .mrpack folder
    project_type: str # Modrinth project_type
    loader: str       # Modrinth loader tag
    suffix: str       # required file name suffix
    fixed_placement: Optional[tuple]  # (client, server); None reads the release's environment

MOD = Kind("mods", "mod", "fabric", ".jar", None)
RESOURCE_PACK = Kind("resourcepacks", "resourcepack", "minecraft", ".zip", (True, False))
DATAPACK = Kind("datapacks", "mod", "datapack", ".zip", (False, True))  # Modrinth lists datapacks as mod projects; the loader tells them apart
KINDS = (MOD, RESOURCE_PACK, DATAPACK)
