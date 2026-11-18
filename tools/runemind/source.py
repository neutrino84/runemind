"""Upstream source clones. The repository is a sources.json override, else the Modrinth source link."""
import os
import subprocess

from . import MODRINTH_API, SOURCE_PINS, UPSTREAM, PackError, files, require

def overrides():
    return files.read_json(SOURCE_PINS) if SOURCE_PINS.exists() else {}

def repository(entry, reviewed):
    """Return the clone URL: the override for this exact release, else the Modrinth source link."""
    pin = reviewed.get(f"{entry['slug']}@{entry['version_id']}")
    url = pin["repository"] if pin else files.get_json(MODRINTH_API + "project/" + entry["project_id"]).get("source_url")
    require((url or "").startswith("https://"), f"Not an HTTPS repository URL: {url!r}")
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
    """Clone each mod into upstream/<slug>. Existing folders are never touched."""
    reviewed = overrides()
    failures = []
    for entry in entries:
        folder = UPSTREAM / entry["slug"]
        if folder.exists():
            print(f"{entry['slug']}: already present")
            continue
        try:
            clone(repository(entry, reviewed), folder)
            print(f"{entry['slug']}: cloned")
        except PackError as error:
            failures.append(f"  - {entry['slug']}: {error}")
    require(not failures, "Not cloned:\n" + "\n".join(failures))
