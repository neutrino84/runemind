"""Resolve the server target and Fabric mod releases into a lock document."""
import json
import urllib.parse

from . import (
    ENVIRONMENTS, LOCK_FILE, MANIFEST, MODRINTH_API, PackError,
    fabric, java, lock, mojang, require,
)
from .files import get_json, read_json

NON_RUNTIME_FILES = {"sources-jar", "dev-jar", "javadoc-jar", "signature"}

class Blockers(list):
    """Failure messages collected so one run can report every blocker."""

    def catch(self, action, *args):
        """Run action(*args). Record a PackError and return None instead of raising."""
        try:
            return action(*args)
        except PackError as error:
            self.append(str(error))

    def __str__(self):
        return "\n".join(f"  - {text}" for text in dict.fromkeys(self))

class Resolver:
    """Walks the root mods and their required dependencies, picking one release each."""

    def __init__(self, minecraft, pins, blockers):
        self.minecraft = minecraft
        self.pins = pins    # slug -> version id, from the manifest and the lock
        self.blockers = blockers
        self.projects = {}  # id or slug -> project
        self.picked = {}    # project id -> (project, version)

    def project(self, identifier):
        if identifier not in self.projects:
            project = get_json(MODRINTH_API + "project/" + identifier)
            self.projects[identifier] = self.projects[project["id"]] = project
        return self.projects[identifier]

    def add(self, identifier, pinned=None):
        project = self.project(identifier)
        chosen = self.picked.get(project["id"])
        current = chosen[1]["id"] if chosen else self.pins.get(project["slug"])
        require(
            not (pinned and current and pinned != current),
            f"Conflicting pins for {project['slug']}: {pinned} vs {current}. --refresh drops locked pins, not manifest pins.",
        )
        if chosen:
            return

        wanted = pinned or current
        version = (
            get_json(MODRINTH_API + "version/" + wanted)
            if wanted else latest_release(project, self.minecraft)
        )
        require(
            version["project_id"] == project["id"]
            and self.minecraft in version["game_versions"]
            and "fabric" in version["loaders"],
            f"Incompatible release: {project['slug']} {version['version_number']}",
        )
        self.picked[project["id"]] = (project, version)

        for dependency in version["dependencies"]:
            if dependency["dependency_type"] == "required":
                self.blockers.catch(self.depend, project, dependency)

    def depend(self, project, dependency):
        pin = dependency.get("version_id")
        target = dependency.get("project_id") or (
            pin and get_json(MODRINTH_API + "version/" + pin)["project_id"]
        )
        require(target, f"Unresolved dependency of {project['slug']}.")
        self.add(target, pin)

    def check_conflicts(self):
        versions = {version["id"] for _, version in self.picked.values()}
        for project, version in self.picked.values():
            for dependency in version["dependencies"]:
                if dependency["dependency_type"] != "incompatible":
                    continue
                pin = dependency.get("version_id")
                clash = (
                    pin in versions if pin
                    else dependency.get("project_id") in self.picked
                )
                if clash:
                    self.blockers.append(f"Declared incompatibility: {project['slug']}")

def latest_release(project, minecraft):
    query = urllib.parse.urlencode({
        "loaders": json.dumps(["fabric"]),
        "game_versions": json.dumps([minecraft]),
        "include_changelog": "false",
    })
    versions = get_json(f"{MODRINTH_API}project/{project['id']}/version?{query}")
    releases = [v for v in versions if v["version_type"] == "release"]
    require(releases, f"No stable Fabric {minecraft} release: {project['slug']}")
    return max(releases, key=lambda v: v["date_published"])

def runtime_jar(project, version):
    jars = [
        f for f in version["files"]
        if f["filename"].endswith(".jar") and f.get("file_type") not in NON_RUNTIME_FILES
    ]
    require(jars, f"No runtime JAR: {project['slug']}")
    return next((f for f in jars if f["primary"]), jars[0])

def placement(project, version):
    """Return (client, server) booleans for where the mod runs."""
    environment = version.get("environment")
    if not environment or environment == "unknown":
        declared = project.get("environment")
        if isinstance(declared, list) and len(declared) == 1:
            environment = declared[0]

    require(
        environment != "singleplayer_only",
        f"{project['slug']} is marked singleplayer-only.",
    )
    require(
        environment in ENVIRONMENTS,
        f"Unknown client/server placement for {project['slug']}: {environment}",
    )
    return ENVIRONMENTS[environment]

def lock_entry(project, version):
    jar = runtime_jar(project, version)
    client, server = placement(project, version)
    return {
        "slug": project["slug"],
        "project_id": project["id"],
        "version_id": version["id"],
        "version": version["version_number"],
        "license": project["license"],
        "client": client,
        "server": server,
        "file": jar,
    }

def mods(minecraft, locked, blockers):
    """Resolve the root mods into lock entries, recording blockers. Writes nothing.

    A manifest pin beats a locked pin for the same mod, and is the only way to select a non-stable release.
    """
    manifest = read_json(MANIFEST)
    resolver = Resolver(minecraft, {**locked, **manifest.get("pins", {})}, blockers)
    for slug in manifest["roots"]:
        blockers.catch(resolver.add, slug)
    resolver.check_conflicts()

    entries = []
    for project, version in resolver.picked.values():
        entry = blockers.catch(lock_entry, project, version)
        if entry:
            entries.append(entry)
    return sorted(entries, key=lambda entry: entry["slug"])

def server_jar(minecraft, toolchain):
    """Return the vanilla server record, after checking the pinned Java can run it."""
    jar, required = mojang.version(minecraft)
    pinned = java.major(toolchain)
    require(pinned >= required, f"Pinned Java {pinned} is older than the required {required}.")
    return jar

def candidate(minecraft, loader, installer, toolchain, base=None, refresh=False):
    """Resolve the whole server target. Return (lock document, blockers); failed parts are absent.

    A base lock for the same Minecraft version keeps its mod releases (unless refresh)
    and, when loader and installer are unchanged, its launcher. Without one, everything is new.
    Manifest pins apply either way.
    """
    blockers = Blockers()
    loader = blockers.catch(fabric.loader, minecraft, loader)
    installer = blockers.catch(fabric.installer, installer)
    launcher = None
    if loader and installer:
        if base and (base["loader"], base["installer"]) == (loader, installer):
            launcher = base["launcher"]
        else:
            launcher = blockers.catch(fabric.launcher, minecraft, loader, installer)
    locked = {e["slug"]: e["version_id"] for e in base["mods"]} if base and not refresh else {}
    parts = {
        "minecraft": minecraft,
        "java": toolchain,
        "loader": loader,
        "installer": installer,
        "server": blockers.catch(server_jar, minecraft, toolchain),
        "launcher": launcher,
        "mods": mods(minecraft, locked, blockers),
    }
    document = {key: value for key, value in parts.items() if value is not None}
    if not blockers:
        lock.validate(document)
    return document, blockers

def create_lock(minecraft, loader, toolchain):
    require(not LOCK_FILE.exists(), "Mod lock already exists; use 'upgrade plan' to change releases.")
    document, blockers = candidate(minecraft, loader, None, toolchain)
    require(not blockers, f"Blocked:\n{blockers}")
    lock.write(document)
    for entry in document["mods"]:
        print(entry["slug"], entry["version"])
    print("Created:", LOCK_FILE)
