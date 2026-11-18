"""Upstream source clones. The repository is a sources.json override, else the Modrinth source link."""
import os
import subprocess
import urllib.parse

from . import MODRINTH_API, SOURCE_PINS, UPSTREAM, PackError, files, require

def overrides():
    return files.read_json(SOURCE_PINS) if SOURCE_PINS.exists() else {}

def github_url(link):
    """Normalize a GitHub link to https://github.com/<owner>/<repo>."""
    url = urllib.parse.urlparse(link or "")
    parts = url.path.strip("/").split("/")
    require(url.hostname == "github.com" and len(parts) >= 2, f"Not a GitHub repository link: {link!r}")
    return f"https://github.com/{parts[0]}/{parts[1].removesuffix('.git')}"

def repository(entry, reviewed):
    """Return the repository URL: the override for this exact release, else the Modrinth source link."""
    pin = reviewed.get(f"{entry['slug']}@{entry['version_id']}")
    if pin:
        require(pin["repository"].startswith("https://"), "Override needs an HTTPS repository URL.")
        return pin["repository"]
    project = files.get_json(MODRINTH_API + "project/" + entry["project_id"])
    return github_url(project.get("source_url"))

def clone(url, folder):
    """Plain git clone of the default branch. Nothing is pinned, checked out, or staged."""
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
