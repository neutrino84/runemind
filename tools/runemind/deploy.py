"""Pack data as runtime files: the config and datapack overlay, and server.properties."""
import io
import secrets
import zipfile

from . import PACK_CONFIG, PACK_DATAPACKS, PACK_PROPERTIES, SECRETS, files, require

def parse_properties(lines):
    """Map key -> value for key=value lines. Blank lines and comments are skipped."""
    pairs = {}
    for line in lines:
        if line.strip() and not line.startswith("#"):
            key, separator, value = line.partition("=")
            require(separator, f"Malformed property line: {line!r}")
            pairs[key] = value
    return pairs

def live_property_lines(path):
    """The server.properties lines at the path; none before the server has written the file."""
    return path.read_text(encoding="utf-8").splitlines() if path.exists() else []

def _datapack_zip(folder):
    """The datapack folder as ZIP bytes that depend only on file names and contents: sorted, stored, one fixed timestamp and mode."""
    require((folder / "pack.mcmeta").is_file(), f"No pack.mcmeta at the root of datapack: {folder.name}")
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for name, path in files.tree(folder).items():
            entry = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            entry.external_attr = 0o644 << 16
            archive.writestr(entry, path.read_bytes())
    return buffer.getvalue()

def overlay():
    """Pack wins: every pack config file and datapack ZIP, keyed by its path below the game directory.

    Runtime-only files are never listed, so nothing in the runtime is ever removed.
    """
    entries = {name: path.read_bytes() for name, path in files.tree(PACK_CONFIG, "config/").items()}
    for folder in sorted(PACK_DATAPACKS.glob("*")):
        if folder.is_dir():
            entries[f"datapacks/{folder.name}.zip"] = _datapack_zip(folder)
    return entries

def validate_datapack_names(entries, pack):
    """Reject a locked datapack whose ZIP name matches a local one, ignoring case: both would claim the same path."""
    local = {name.casefold(): name for name in entries if name.startswith("datapacks/")}
    for entry in pack["datapacks"]:
        name = f"datapacks/{entry['file']['filename']}"
        clash = local.get(name.casefold())
        require(not clash, f"Datapack ZIP name collision: local {clash} and locked {entry['slug']} ({name}).")

def server_properties(path):
    """The server.properties at the path with the pack's keys set and empty secrets filled. Every other line is left alone."""
    lines = live_property_lines(path)
    current = parse_properties(lines)
    pending = parse_properties(PACK_PROPERTIES.read_text(encoding="utf-8").splitlines())
    pending.update({key: secrets.token_hex(20) for key in SECRETS if not current.get(key)})
    for index, line in enumerate(lines):
        key = line.partition("=")[0]
        if key in pending:
            lines[index] = f"{key}={pending.pop(key)}"
    lines.extend(f"{key}={value}" for key, value in pending.items())
    return {path: ("\n".join(lines) + "\n").encode("utf-8")}
