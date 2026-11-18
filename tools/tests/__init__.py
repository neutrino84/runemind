"""Offline test support: a throwaway project tree with every path rebound, and canned network responses."""
import hashlib
import importlib
import io
import json
import pkgutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import runemind
from runemind import FABRIC_META, HASHES, MODRINTH_API, MOJANG_MANIFEST, files, lock, resolve

TOOLCHAIN = "temurin-test"

# Every runemind module that binds one of these names gets it rebound into the temporary tree.
MODULES = [runemind] + [importlib.import_module(f"runemind.{info.name}") for info in pkgutil.iter_modules(runemind.__path__)]
PATHS = {
    "BASE": "",
    "LOCK_FILE": "pack/mods.lock.json",
    "MANIFEST": "pack/mods.json",
    "PACK_CONFIG": "pack/config",
    "PACK_PROPERTIES": "pack/server.properties",
    "SOURCE_PINS": "pack/sources.json",
    "PLAN": "plan.json",
    "CACHE": "downloads",
    "TOOLCHAINS": "toolchains",
    "RUNTIME": "runtime",
    "MODS": "runtime/mods",
    "CONFIG": "runtime/config",
    "BACKUPS": "runtime/backups",
    "DISPLACED": "runtime/displaced",
    "RUNTIME_LOCK": "runtime/.runemind.lock",
    "PROPERTIES": "runtime/server.properties",
    "SERVE_SCRIPT": "serve.sh",
    "OUTPUT": "pack.mrpack",
}

def versions(document):
    """Map slug -> version number for the mods in a lock document."""
    return {entry["slug"]: entry["version"] for entry in document["mods"]}

def dependency(target):
    """A required dependency on 'slug', or on one release of it with 'slug@number'."""
    slug, _, number = target.partition("@")
    return {
        "project_id": f"id-{slug}",
        "version_id": f"{slug}-{number}" if number else None,
        "dependency_type": "required",
    }

class Network:
    """Synthetic Modrinth, Fabric, and Mojang responses. An unrouted URL raises KeyError and fails the test."""

    def __init__(self):
        self.routes = {}
        self.requests = []
        self.releases = {}  # slug -> published versions
        self.mojang()
        self.fabric(("0.19.5", "0.19.3"), ("1.1.2",))

    def fetch(self, url):
        self.requests.append(url)
        return self.routes[url.partition("?")[0]]

    def respond(self, url, document):
        self.routes[url] = json.dumps(document).encode("utf-8")

    def mojang(self):
        version_url = "https://mojang.test/26.2.json"
        server = {"url": "https://mojang.test/server.jar", "size": 1234, "sha1": "a" * 40}
        self.respond(version_url, {"downloads": {"server": server}, "javaVersion": {"majorVersion": 25}})
        sha1 = hashlib.sha1(self.routes[version_url]).hexdigest()
        self.respond(MOJANG_MANIFEST, {"versions": [{"id": "26.2", "type": "release", "url": version_url, "sha1": sha1}]})

    def fabric(self, loaders, installers):
        """Offer Fabric loaders and installers (newest first), with a launcher for each pairing."""
        meta = FABRIC_META + "versions/"
        self.respond(meta + "loader/26.2", [{"loader": {"version": v, "stable": True}} for v in loaders])
        self.respond(meta + "installer", [{"version": v, "stable": True} for v in installers])
        for loader in loaders:
            for installer in installers:
                self.routes[f"{meta}loader/26.2/{loader}/{installer}/server/jar"] = f"launcher {loader} {installer}".encode()

    def project(self, slug):
        """Create a project with no releases, unless it exists."""
        if slug not in self.releases:
            self.releases[slug] = []
            document = {"id": f"id-{slug}", "slug": slug, "license": {"id": "MIT", "name": "MIT License", "url": None}}
            self.respond(MODRINTH_API + "project/" + slug, document)
            self.respond(MODRINTH_API + f"project/id-{slug}", document)
            self.respond(MODRINTH_API + f"project/id-{slug}/version", [])

    def release(self, slug, number, requires=(), kind="release", published="2026-01-01"):
        """Publish a Fabric 26.2 release and serve its JAR. A requirement is 'slug', or 'slug@number' to pin one release."""
        self.project(slug)
        content = f"{slug} {number}".encode("utf-8")
        url = f"https://cdn.test/{slug}-{number}.jar"
        self.routes[url] = content
        version = {
            "id": f"{slug}-{number}",
            "project_id": f"id-{slug}",
            "version_number": number,
            "game_versions": ["26.2"],
            "loaders": ["fabric"],
            "version_type": kind,
            "date_published": published,
            "environment": "client_and_server",
            "dependencies": [dependency(target) for target in requires],
            "files": [{
                "filename": f"{slug}-{number}.jar",
                "url": url,
                "primary": True,
                "size": len(content),
                "hashes": {name: hashlib.new(name, content).hexdigest() for name in HASHES},
                "file_type": None,
            }],
        }
        self.respond(MODRINTH_API + "version/" + version["id"], version)
        self.releases[slug].append(version)
        self.respond(MODRINTH_API + f"project/id-{slug}/version", self.releases[slug])

class ProjectTest(unittest.TestCase):
    """A temporary project tree, a fake network, and captured output. Nothing real is read or written."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        for module in MODULES:
            for name, relative in PATHS.items():
                if hasattr(module, name):
                    self.patch(module, name, self.root / relative)
        self.net = Network()
        self.patch(files, "fetch", self.net.fetch)
        self.output = io.StringIO()
        self.patch(sys, "stdout", self.output)
        self.errors = io.StringIO()
        self.patch(sys, "stderr", self.errors)

        (self.root / "pack/config").mkdir(parents=True)
        (self.root / "pack/server.properties").write_text("server-port=25566\n")
        java_home = self.root / "toolchains" / TOOLCHAIN
        (java_home / "bin").mkdir(parents=True)
        (java_home / "bin/java").touch()
        (java_home / "release").write_text('JAVA_VERSION="25.0.5"\n')

    def patch(self, target, name, value):
        patcher = mock.patch.object(target, name, value)
        patcher.start()
        self.addCleanup(patcher.stop)

    def manifest(self, *roots, pins=None):
        """Write the manifest: root slugs, and optionally a slug -> version id pin map."""
        (self.root / "pack/mods.json").write_text(json.dumps({"roots": roots, "pins": pins or {}}))

    def make_lock(self):
        """Create the lock for Minecraft 26.2 with loader 0.19.3, and return it."""
        resolve.create_lock("26.2", "0.19.3", TOOLCHAIN)
        return lock.read()

    def candidate(self, base=None, refresh=False):
        return resolve.candidate("26.2", "0.19.3", "1.1.2", TOOLCHAIN, base, refresh)
