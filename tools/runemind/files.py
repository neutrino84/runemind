"""Disk and network helpers: atomic writes, hash checks, and the download cache."""
import hashlib
import json
import os
import shutil
import tempfile
import urllib.request
from contextlib import contextmanager

from . import CACHE, USER_AGENT, require

def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))

def fetch(url):
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=90) as response:
        return response.read()

def get_json(url):
    return json.loads(fetch(url))

def write(path, data, mode=0o600):
    """Atomically write bytes with the given permission bits, creating parent directories."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(dir=path.parent, suffix=".part")
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
            os.fchmod(stream.fileno(), mode)
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)

def copy(source, target):
    """Atomically copy a file's bytes and permission bits."""
    write(target, source.read_bytes(), source.stat().st_mode & 0o777)

def tree(root, prefix=""):
    """Map archive name -> path for regular files below root."""
    return {
        prefix + path.relative_to(root).as_posix(): path
        for path in sorted(root.rglob("*"))
        if path.is_file() and not path.is_symlink()
    }

def matches(data, jar):
    """True if data has the record's size and every hash the record carries."""
    return len(data) == jar["size"] and all(
        hashlib.new(algorithm, data).hexdigest() == digest
        for algorithm, digest in jar["hashes"].items()
    )

def intact(path, jar):
    """True if path is a regular file matching the record's size and hashes."""
    return path.is_file() and not path.is_symlink() and matches(path.read_bytes(), jar)

def cache_path(sha1, filename):
    return CACHE / sha1 / filename

def cached(jar):
    """Return a verified cache path for the record, downloading it if needed."""
    path = cache_path(jar["hashes"]["sha1"], jar["filename"])
    if not intact(path, jar):
        data = fetch(jar["url"])
        require(matches(data, jar), f"Hash/size mismatch: {jar['filename']}")
        write(path, data)
    return path

@contextmanager
def staged(folder):
    """Yield an empty sibling '.part' folder to build in. A clean exit renames it to the folder; any failure removes it."""
    staging = folder.with_name(folder.name + ".part")
    shutil.rmtree(staging, ignore_errors=True)
    staging.mkdir(parents=True)
    try:
        yield staging
        staging.rename(folder)
    finally:
        shutil.rmtree(staging, ignore_errors=True)
