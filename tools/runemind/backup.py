"""Snapshots of the runtime files a change touches, and restoring them."""
import json
import shutil
from datetime import datetime, timezone

from . import BACKUPS, BASE, DISPLACED, RUNTIME, files, require

def stamp():
    """A sortable UTC timestamp, to the microsecond so two changes in one second get separate folders."""
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")

def take(paths, world=None):
    """Copy the existing files, and the world directory if given, into a new private backup folder. Return it.

    manifest.json is written last, so a folder without one never finished and nothing live was changed.
    """
    folder = BACKUPS / stamp()
    folder.mkdir(parents=True, mode=0o700)
    absent = []
    for path in paths:
        name = path.relative_to(BASE)
        if path.exists():
            files.copy(path, folder / "files" / name)
        else:
            absent.append(name.as_posix())
    if world:
        shutil.copytree(world, folder / "world", symlinks=True)
    record = {"absent": absent, "world": world and world.name}
    files.write(folder / "manifest.json", json.dumps(record, indent=2).encode("utf-8"))
    return folder

def replace_world(saved, live):
    """Stage a copy of the saved world, move the live world to displaced/<stamp>/, then move the copy into place."""
    staging = live.with_name(live.name + ".restoring")
    shutil.copytree(saved, staging, symlinks=True)
    if live.is_dir():
        displaced = DISPLACED / stamp()
        DISPLACED.mkdir(exist_ok=True)
        live.rename(displaced)
        print("Displaced world:", displaced.relative_to(BASE))
    staging.rename(live)

def restore(folder, with_world=False):
    """Copy the snapshot's files back, remove the files it did not have, and swap in the saved world if asked."""
    manifest = folder / "manifest.json"
    require(manifest.is_file(), f"Not a complete backup: {folder}")
    record = files.read_json(manifest)
    saved = folder / "world"
    require(not with_world or saved.is_dir(), f"No world in this backup: {folder}")

    for name, source in files.tree(folder / "files").items():
        files.copy(source, BASE / name)
    for name in record["absent"]:
        (BASE / name).unlink(missing_ok=True)
    if with_world:
        replace_world(saved, RUNTIME / record["world"])
