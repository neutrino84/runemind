"""Upstream source clones. The repository is a sources.json override, else the Modrinth source link."""
import os
import subprocess

from . import MODRINTH_API, SOURCE_PINS, UPSTREAM, PackError, files, require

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
    """Plain git clone of the default branch, with submodules. Nothing is pinned, checked out, or staged."""
    try:
        subprocess.run(
            ["git", "clone", "--recurse-submodules", "--", url, str(folder)],
            check=True,
            env={**os.environ, "GIT_TERMINAL_PROMPT": "0"},
        )
    except subprocess.CalledProcessError as error:
        raise PackError(f"git clone failed: {url}") from error
    except OSError as error:
        raise PackError(f"Cannot run git: {error}") from error

def clone_missing(entries):
    """Clone mods with source URLs into upstream/<slug>. Existing folders are never touched."""
    reviewed = overrides()
    failures = []
    for entry in entries:
        slug = entry["slug"]
        folder = UPSTREAM / slug
        if folder.exists():
            print(f"{slug}: already present")
            continue
        try:
            url = repository(entry, reviewed)
            if url is None:
                print(f"{slug}: skipped (no Modrinth source link)")
                continue
            clone(url, folder)
            print(f"{slug}: cloned")
        except PackError as error:
            failures.append(f"  - {slug}: {error}")
    require(not failures, "Not cloned:\n" + "\n".join(failures))
