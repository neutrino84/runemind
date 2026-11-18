"""Fabric meta: loader versions, installer versions, and the server launcher."""
import hashlib

from . import FABRIC_META, files, require

def loader(minecraft, wanted=None):
    """Return the wanted loader if it supports the game version, else the newest stable one."""
    versions = [v["loader"] for v in files.get_json(f"{FABRIC_META}versions/loader/{minecraft}")]
    require(versions, f"Fabric does not support Minecraft {minecraft}.")
    if wanted:
        require(any(v["version"] == wanted for v in versions), f"Loader {wanted} does not support {minecraft}.")
        return wanted
    stable = next((v["version"] for v in versions if v["stable"]), None)
    require(stable, f"No stable Fabric loader for Minecraft {minecraft}.")
    return stable

def installer(wanted=None):
    """Return the wanted installer if Fabric lists it, else the newest stable one."""
    versions = files.get_json(FABRIC_META + "versions/installer")
    if wanted:
        require(any(v["version"] == wanted for v in versions), f"Unknown Fabric installer: {wanted}")
        return wanted
    stable = next((v["version"] for v in versions if v["stable"]), None)
    require(stable, "No stable Fabric installer.")
    return stable

def launcher(minecraft, loader, installer):
    """Download the server launcher into the cache. Return its file record."""
    url = f"{FABRIC_META}versions/loader/{minecraft}/{loader}/{installer}/server/jar"
    data = files.fetch(url)
    jar = {
        "filename": f"fabric-server-mc.{minecraft}-loader.{loader}-launcher.{installer}.jar",
        "url": url,
        "size": len(data),
        "hashes": {"sha1": hashlib.sha1(data).hexdigest()},
        "evidence": "observed sha1; Fabric publishes none",
    }
    files.write(files.cache_path(jar["hashes"]["sha1"], jar["filename"]), data)
    return jar
