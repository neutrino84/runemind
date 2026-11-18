"""The lock document: validation, reading, writing, and diffing."""
import hashlib
import json
import re

from . import HASHES, LOCK_FILE, files, require

SAFE_JAR_NAME = re.compile(r"[\w.+-]+\.jar")

def validate_file(jar, algorithms):
    """Check a file record's name and hashes. Return the filename."""
    name = jar["filename"]
    require(SAFE_JAR_NAME.fullmatch(name), f"Unsafe or unsupported filename: {name}")
    for algorithm in algorithms:
        length = hashlib.new(algorithm).digest_size * 2
        require(
            re.fullmatch(rf"[0-9a-f]{{{length}}}", jar["hashes"].get(algorithm, "")),
            f"Missing or invalid {algorithm}: {name}",
        )
    return name

def validate(document):
    """Check the whole lock document: Fabric installer, server artifacts, then every mod."""
    require(document["installer"], "No Fabric installer version.")
    for artifact in ("server", "launcher"):
        validate_file(document[artifact], ("sha1",))

    entries = document["mods"]
    require(entries, "Mod lock is empty.")
    names, projects = set(), set()

    for entry in entries:
        name = validate_file(entry["file"], HASHES)
        require(name.casefold() not in names, f"Duplicate filename: {name}")
        require(entry["project_id"] not in projects, f"Duplicate project: {entry['slug']}")
        names.add(name.casefold())
        projects.add(entry["project_id"])
        require(entry["client"] or entry["server"], f"No placement: {name}")

def read():
    """Return the validated lock document."""
    require(LOCK_FILE.is_file(), "No mod lock. Run the 'lock' command first.")
    document = files.read_json(LOCK_FILE)
    validate(document)
    return document

def encode(document):
    """The lock file's bytes."""
    return (json.dumps(document, indent=2) + "\n").encode("utf-8")

def write(document):
    files.write(LOCK_FILE, encode(document))

def server_jars(entries):
    """Map filename -> locked file for mods that run on the server."""
    return {e["file"]["filename"]: e["file"] for e in entries if e["server"]}

def label(value):
    """Show a file record by its filename and short SHA-1, and anything else as is."""
    if isinstance(value, dict):
        return f"{value['filename']} ({value['hashes']['sha1'][:8]})"
    return value

def summary(entry):
    """A locked mod as reviewed: release, short SHA-1, and where it runs."""
    where = "+".join(side for side in ("client", "server") if entry[side])
    return f"{entry['version']} ({entry['file']['hashes']['sha1'][:8]}, {where})"

def diff(before, after):
    """Human-readable changes between two complete lock documents."""
    lines = []
    for key in ("minecraft", "java", "loader", "installer", "server", "launcher"):
        old, new = label(before[key]), label(after[key])
        if old != new:
            lines.append(f"~ changed  {key} {old} -> {new}")

    old = {e["slug"]: e for e in before["mods"]}
    new = {e["slug"]: e for e in after["mods"]}
    for slug in sorted(old.keys() | new.keys()):
        a, b = old.get(slug), new.get(slug)
        if a is None:
            lines.append(f"+ added    {slug} {summary(b)}")
        elif b is None:
            lines.append(f"- removed  {slug} {summary(a)}")
        elif summary(a) != summary(b):
            lines.append(f"~ changed  {slug} {summary(a)} -> {summary(b)}")
    return lines
