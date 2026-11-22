"""Pack data as runtime files: the config and datapack overlay, and server.properties."""
import io
import secrets
import zipfile

from . import PACK_CONFIG, PACK_DATAPACKS, PACK_PROPERTIES, PROPERTIES, SECRETS, files, require

def parse(lines):
    """Map key -> value for key=value lines. Blank lines and comments are skipped."""
    pairs = {}
    for line in lines:
        if line.strip() and not line.startswith("#"):
            key, separator, value = line.partition("=")
            require(separator, f"Malformed property line: {line!r}")
            pairs[key] = value
    return pairs

def live():
    """The runtime server.properties lines; none before the server has written the file."""
    return PROPERTIES.read_text(encoding="utf-8").splitlines() if PROPERTIES.exists() else []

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

def server_properties():
    """server.properties with the pack's keys set and empty secrets filled. Every other line is left alone."""
    lines = live()
    current = parse(lines)
    pending = parse(PACK_PROPERTIES.read_text(encoding="utf-8").splitlines())
    pending.update({key: secrets.token_hex(20) for key in SECRETS if not current.get(key)})
    for index, line in enumerate(lines):
        key = line.partition("=")[0]
        if key in pending:
            lines[index] = f"{key}={pending.pop(key)}"
    lines.extend(f"{key}={value}" for key, value in pending.items())
    return {PROPERTIES: ("\n".join(lines) + "\n").encode("utf-8")}
