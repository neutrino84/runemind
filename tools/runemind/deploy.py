"""Pack data as runtime files: mod config and server.properties."""
import secrets

from . import CONFIG, PACK_CONFIG, PACK_PROPERTIES, PROPERTIES, SECRETS, files, require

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

def config_files():
    """Pack wins: every pack config file, keyed by its runtime path. Runtime-only files are never listed."""
    return {CONFIG / name: path.read_bytes() for name, path in files.tree(PACK_CONFIG).items()}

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
