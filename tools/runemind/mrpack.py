"""Prism-importable .mrpack export."""
import io
import json
import zipfile

from . import HASHES, KINDS, OUTPUT, PACK_CONFIG, PACK_VERSION, files, lock

def index_file(kind, entry):
    file = entry["file"]
    return {
        "path": f"{kind.section}/{file['filename']}",
        "hashes": {algorithm: file["hashes"][algorithm] for algorithm in HASHES},
        "downloads": [file["url"]],
        "fileSize": file["size"],
        "env": {
            "client": "required" if entry["client"] else "unsupported",
            "server": "required" if entry["server"] else "unsupported",
        },
    }

def archive(pack):
    """The .mrpack bytes for a lock document, with pack/config as overrides. Mods and resource packs are indexed for download, never embedded."""
    index = {
        "formatVersion": 1,
        "game": "minecraft",
        "versionId": PACK_VERSION,
        "name": "Runemind",
        "dependencies": {"minecraft": pack["minecraft"], "fabric-loader": pack["loader"]},
        "files": [index_file(kind, entry) for kind in KINDS for entry in pack[kind.section]],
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
