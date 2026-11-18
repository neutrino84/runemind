"""Prism-importable .mrpack export."""
import io
import json
import zipfile

from . import HASHES, OUTPUT, PACK_CONFIG, PACK_VERSION, files, lock

def index_file(entry):
    jar = entry["file"]
    return {
        "path": "mods/" + jar["filename"],
        "hashes": {algorithm: jar["hashes"][algorithm] for algorithm in HASHES},
        "downloads": [jar["url"]],
        "fileSize": jar["size"],
        "env": {
            "client": "required" if entry["client"] else "unsupported",
            "server": "required" if entry["server"] else "unsupported",
        },
    }

def archive(pack):
    """The .mrpack bytes for a lock document, with pack/config as overrides."""
    index = {
        "formatVersion": 1,
        "game": "minecraft",
        "versionId": PACK_VERSION,
        "name": "Runemind",
        "dependencies": {"minecraft": pack["minecraft"], "fabric-loader": pack["loader"]},
        "files": [index_file(entry) for entry in pack["mods"]],
    }
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as zipped:
        zipped.writestr("modrinth.index.json", json.dumps(index, indent=2))
        for name, path in files.tree(PACK_CONFIG, "overrides/config/").items():
            zipped.write(path, name)
    return buffer.getvalue()

def build():
    files.write(OUTPUT, archive(lock.read()))
    print("Created:", OUTPUT)
