"""Mojang version metadata: the vanilla JARs and the server's Java requirement."""
import hashlib
import json

from . import MOJANG_MANIFEST, files, require

def metadata(minecraft):
    """Return a release's version JSON, after checking its SHA-1."""
    versions = files.get_json(MOJANG_MANIFEST)["versions"]
    entry = next((v for v in versions if v["id"] == minecraft and v["type"] == "release"), None)
    require(entry, f"Not a Minecraft release: {minecraft}")

    data = files.fetch(entry["url"])
    require(hashlib.sha1(data).hexdigest() == entry["sha1"], f"Version JSON SHA-1 mismatch: {minecraft}")
    return json.loads(data)

def jar(release, minecraft, side):
    """The file record of a release's 'client' or 'server' JAR."""
    download = release["downloads"][side]
    return {
        "filename": f"{side}-{minecraft}.jar",
        "url": download["url"],
        "size": download["size"],
        "hashes": {"sha1": download["sha1"]},
    }

def version(minecraft):
    """Return (server JAR record, Java major) for a release."""
    release = metadata(minecraft)
    return jar(release, minecraft, "server"), release["javaVersion"]["majorVersion"]
