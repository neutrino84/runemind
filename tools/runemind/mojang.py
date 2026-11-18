"""Mojang version metadata: the vanilla server JAR and its Java requirement."""
import hashlib
import json

from . import MOJANG_MANIFEST, files, require

def version(minecraft):
    """Return (server JAR record, Java major) for a release, after checking the version JSON's SHA-1."""
    versions = files.get_json(MOJANG_MANIFEST)["versions"]
    entry = next((v for v in versions if v["id"] == minecraft and v["type"] == "release"), None)
    require(entry, f"Not a Minecraft release: {minecraft}")

    data = files.fetch(entry["url"])
    require(hashlib.sha1(data).hexdigest() == entry["sha1"], f"Version JSON SHA-1 mismatch: {minecraft}")
    metadata = json.loads(data)
    server = metadata["downloads"]["server"]
    jar = {
        "filename": f"server-{minecraft}.jar",
        "url": server["url"],
        "size": server["size"],
        "hashes": {"sha1": server["sha1"]},
    }
    return jar, metadata["javaVersion"]["majorVersion"]
