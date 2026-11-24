"""Prism-importable .mrpack export."""
import io
import json
import zipfile

from . import (
    HASHES, KINDS, OUTPUT, PACK_CONFIG, PACK_VERSION, RESOURCE_PACK,
    deploy, files, lock, require,
)

CLIENT_DEFAULTS = "client-overrides/config/defaultoptions/"
ACCEPTED_INCOMPATIBLE_PACKS = {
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
        if pack["minecraft"] == "26.2" and release in ACCEPTED_INCOMPATIBLE_PACKS:
            accepted.append(pack_id)
    selected = json.dumps(enabled, separators=(",", ":"))
    text = f"resourcePacks:{selected}\n"
    if accepted:
        acknowledged = json.dumps(accepted, separators=(",", ":"))
        text += f"incompatibleResourcePacks:{acknowledged}\n"
    return text

def client_templates():
    """Read the client-only templates under their archive member names."""
    folder = PACK_CONFIG.parent / CLIENT_DEFAULTS
    return {name: path.read_bytes() for name, path in files.tree(folder, CLIENT_DEFAULTS).items()}

def client_overrides(pack):
    """Add the lock's resource-pack selections to the Default Options template."""
    templates = client_templates()
    if not templates:
        return templates
    require(
        any(entry["slug"] == "default-options" and entry["client"] and not entry["server"]
            for entry in pack["mods"]),
        "Client defaults require client-only Default Options in the lock. Review an upgrade plan.",
    )
    if selections := options(pack):
        name = CLIENT_DEFAULTS + "options.txt"
        data = templates.get(name, b"")
        separator = b"\n" if data and not data.endswith(b"\n") else b""
        templates[name] = data + separator + selections.encode("utf-8")
    return templates

def archive(pack):
    """Export the lock and overlays; index locked files without embedding them."""
    overlay = deploy.overlay()
    deploy.validate_datapack_names(overlay, pack)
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
        for name, data in overlay.items():
            zipped.writestr(f"overrides/{name}", data)
        for name, data in client_overrides(pack).items():
            zipped.writestr(name, data)
    return buffer.getvalue()

def build():
    files.write(OUTPUT, archive(lock.read()))
    print("Created:", OUTPUT)
