"""Upstream material for reading: mod source clones and unpacked locked datapacks. A clone's repository is a sources.json override, else the Modrinth source link."""
import os
import shutil
import subprocess
import tempfile
import zipfile
from functools import partial

from . import MODRINTH_API, SOURCE_PINS, UNPACKED, UPSTREAM, PackError, files, require

def overrides():
    reviewed = files.read_json(SOURCE_PINS) if SOURCE_PINS.exists() else {}
    require(isinstance(reviewed, dict), "sources.json must contain an object.")
    return reviewed

def repository(entry, reviewed):
    """Return the HTTPS clone URL, or None if there is neither an override nor a source link."""
    release_key = f"{entry['slug']}@{entry['version_id']}"
    if release_key in reviewed:
        override = reviewed[release_key]
        require(
            isinstance(override, dict) and "repository" in override,
            f"Missing repository in sources.json override: {release_key}",
        )
        url = override["repository"]
    else:
        url = files.get_json(MODRINTH_API + "project/" + entry["project_id"]).get("source_url")
        if url in (None, ""):
            return None
    require(isinstance(url, str) and url.startswith("https://"), f"Not an HTTPS repository URL: {url!r}")
    return url

def clone(url, folder):
    """Plain git clone of the default branch. Submodules are skipped because their URLs bypass the HTTPS-only policy, and no release commit is selected or pinned."""
    try:
        subprocess.run(
            ["git", "clone", "--", url, str(folder)],
            check=True,
            env={**os.environ, "GIT_TERMINAL_PROMPT": "0"},
        )
    except subprocess.CalledProcessError as error:
        raise PackError(f"git clone failed: {url}") from error
    except OSError as error:
        raise PackError(f"Cannot run git: {error}") from error

def clone_source(entry, reviewed, folder):
    """Clone the mod's source repository into the folder. Return the status to report."""
    url = repository(entry, reviewed)
    if url is None:
        return "skipped (no Modrinth source link)"
    clone(url, folder)
    return "cloned"

def unpack(entry, folder):
    """Extract a locked datapack's verified ZIP into a staging folder, then rename it to the folder, so a failure leaves nothing behind."""
    archive = files.cached(entry["file"])
    folder.parent.mkdir(parents=True, exist_ok=True)
    staging = tempfile.mkdtemp(dir=folder.parent, suffix=".part")
    try:
        with zipfile.ZipFile(archive) as zipped:
            zipped.extractall(staging)  # drops absolute and ".." parts of member names
        os.rename(staging, folder)
    finally:
        shutil.rmtree(staging, ignore_errors=True)
    return "unpacked"

def fetch_missing(pack):
    """Clone each mod's source into reference/upstream/<slug> and unpack each locked datapack into reference/datapacks/<slug>. Existing folders are never touched.
    An unpacked datapack is a scratch copy for reading and experiments. Nothing in a plan, deployment, or export reads it.
    """
    reviewed = overrides()
    jobs = [(UPSTREAM / entry["slug"], partial(clone_source, entry, reviewed)) for entry in pack["mods"]]
    jobs += [(UNPACKED / entry["slug"], partial(unpack, entry)) for entry in pack["datapacks"]]
    failures = []
    for folder, job in jobs:
        if folder.exists():
            print(f"{folder.name}: already present")
            continue
        try:
            print(f"{folder.name}: {job(folder)}")
        except PackError as error:
            failures.append(f"  - {folder.name}: {error}")
    require(not failures, "Not fetched:\n" + "\n".join(failures))
