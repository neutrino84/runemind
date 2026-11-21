"""The lock document: validation, reading, writing, and diffing."""
import hashlib
import json
import re

from . import HASHES, KINDS, LOCK_FILE, MOD, RESOURCE_PACK, files, require

WORD = r"[\w.+\-\[\]]+"
SAFE_NAMES = {
    suffix: re.compile(rf"{WORD}(?: {WORD})*{re.escape(suffix)}")
    for suffix in (".jar", ".zip")
}

def validate_file(file, suffix, algorithms):
    """Check a file record's name against the suffix its destination requires, and its hashes. Return the filename."""
    name = file["filename"]
    require(SAFE_NAMES[suffix].fullmatch(name), f"Unsafe or unsupported filename: {name}")
    for algorithm in algorithms:
        length = hashlib.new(algorithm).digest_size * 2
        require(
            re.fullmatch(rf"[0-9a-f]{{{length}}}", file["hashes"].get(algorithm, "")),
            f"Missing or invalid {algorithm}: {name}",
        )
    return name

def validate(document):
    """Check the whole lock document: Fabric installer, server artifacts, then every mod and resource pack."""
    require(document["installer"], "No Fabric installer version.")
    for artifact in ("server", "launcher"):
        validate_file(document[artifact], ".jar", ("sha1",))

    require(document["mods"], "Mod lock is empty.")
    projects = set()

    for kind in KINDS:
        names = set()  # filenames collide per destination folder
        for entry in document[kind.section]:
            name = validate_file(entry["file"], kind.suffix, HASHES)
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

def pack_summary(entry):
    """A locked resource pack as reviewed: release, Modrinth version ID, and file. Packs are always client-only."""
    return f"{entry['version']} [{entry['version_id']}] {label(entry['file'])}"

def pack_release(entry):
    """What makes a resource pack change: its version ID, since Modrinth repeats version numbers, and the file fields the .mrpack indexes."""
    file = entry["file"]
    return entry["version_id"], file["filename"], file["url"], file["size"], file["hashes"]

def section_diff(before, after, section, summarize, release):
    """Added, removed, and changed entries of one lock list. An entry changed when its release value did."""
    old = {e["slug"]: e for e in before[section]}
    new = {e["slug"]: e for e in after[section]}
    lines = []
    for slug in sorted(old.keys() | new.keys()):
        a, b = old.get(slug), new.get(slug)
        if a is None:
            lines.append(f"+ added    {slug} {summarize(b)}")
        elif b is None:
            lines.append(f"- removed  {slug} {summarize(a)}")
        elif release(a) != release(b):
            lines.append(f"~ changed  {slug} {summarize(a)} -> {summarize(b)}")
    return lines

def diff(before, after):
    """Human-readable changes between two complete lock documents."""
    lines = []
    for key in ("minecraft", "java", "loader", "installer", "server", "launcher"):
        old, new = label(before[key]), label(after[key])
        if old != new:
            lines.append(f"~ changed  {key} {old} -> {new}")

    lines += section_diff(before, after, MOD.section, summary, summary)
    lines += section_diff(before, after, RESOURCE_PACK.section, pack_summary, pack_release)
    return lines
