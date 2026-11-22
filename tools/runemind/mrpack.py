"""Prism-importable .mrpack export."""
import io
import json
import zipfile

from . import HASHES, KINDS, OUTPUT, PACK_CONFIG, PACK_VERSION, RESOURCE_PACK, files, lock

ACCEPTED_INCOMPATIBLE_PACKS_26_2 = {
    ("ancient-panorama", "25Jbi9gK"),
    ("stoneborn", "zqtI09KM"),
}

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


def options(pack):
    """Return the resource-pack options for a fresh client, or None if no packs are locked."""
    entries = pack[RESOURCE_PACK.section]
    if not entries:
        return None
    enabled = ["vanilla"]
    accepted = []
    for entry in entries:
        pack_id = f"file/{entry['file']['filename']}"
        enabled.append(pack_id)
        release = (entry["slug"], entry["version_id"])
        if pack["minecraft"] == "26.2" and release in ACCEPTED_INCOMPATIBLE_PACKS_26_2:
            accepted.append(pack_id)
    selected = json.dumps(enabled, separators=(",", ":"))
    text = f"resourcePacks:{selected}\n"
    if accepted:
        acknowledged = json.dumps(accepted, separators=(",", ":"))
        text += f"incompatibleResourcePacks:{acknowledged}\n"
    return text

def archive(pack):
    """Export the lock and config overrides; index mods and resource packs without embedding them."""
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
        if client_options := options(pack):
            zipped.writestr("client-overrides/options.txt", client_options)
    return buffer.getvalue()

def build():
    files.write(OUTPUT, archive(lock.read()))
    print("Created:", OUTPUT)
