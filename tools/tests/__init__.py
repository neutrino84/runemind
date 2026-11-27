"""Offline test support: a throwaway project tree with every path rebound, and canned network responses."""
import hashlib
import importlib
import io
import json
import pkgutil
import sys
import tempfile
import unittest
import urllib.parse
import zipfile
from pathlib import Path
from unittest import mock

import runemind
from runemind import (
    DATAPACK, FABRIC_META, HASHES, MOD, MODRINTH_API, MOJANG_MANIFEST, RESOURCE_PACK,
    files, lock, resolve,
)

TOOLCHAIN = "temurin-test"
MODULES = [runemind] + [importlib.import_module(f"runemind.{info.name}") for info in pkgutil.iter_modules(runemind.__path__)]
PATHS = {
    "BASE": "",
    "LOCK_FILE": "pack/mods.lock.json",
    "MANIFEST": "pack/mods.json",
    "PACK_CONFIG": "pack/config",
    "PACK_DATAPACKS": "pack/datapacks",
    "PACK_PROPERTIES": "pack/server.properties",
    "SOURCE_PINS": "pack/sources.json",
    "UPSTREAM": "reference/upstream",
    "UNPACKED": "reference/datapacks",
    "MINECRAFT_REFERENCE": "reference/minecraft",
    "PLAN": "plan.json",
    "CACHE": "downloads",
    "TOOLCHAINS": "toolchains",
    "RUNTIME": "runtime",
    "MODS": "runtime/mods",
    "BACKUPS": "runtime/backups",
    "DISPLACED": "runtime/displaced",
    "RUNTIME_LOCK": "runtime/.runemind.lock",
    "PROPERTIES": "runtime/server.properties",
    "SERVE_SCRIPT": "serve.sh",
    "OUTPUT": "pack.mrpack",
}

def versions(document, section="mods"):
    """Map slug -> version number for a lock list: the mods, unless another section is named."""
    return {entry["slug"]: entry["version"] for entry in document[section]}

def placements(document):
    """Map slug -> (client, server) for the mods of a lock."""
    return {entry["slug"]: (entry["client"], entry["server"]) for entry in document["mods"]}

def dependency(target, dependency_type="required"):
    """A dependency on 'slug', or on one release of it with 'slug@number'. Required unless another type is given."""
    slug, _, number = target.partition("@")
    return {
        "project_id": f"id-{slug}",
        "version_id": f"{slug}-{number}" if number else None,
        "dependency_type": dependency_type,
    }

def zip_json(member, document):
    """ZIP bytes holding one JSON member."""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr(member, json.dumps(document))
    return buffer.getvalue()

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

    def project(self, slug, project_kind=MOD):
        """Create a project of the kind with no releases, unless it exists."""
        if slug not in self.releases:
            self.releases[slug] = []
            document = {
                "id": f"id-{slug}",
                "slug": slug,
                "project_type": project_kind.project_type,
                "license": {"id": "MIT", "name": "MIT License", "url": None},
            }
            self.respond(MODRINTH_API + "project/" + slug, document)
            self.respond(MODRINTH_API + f"project/id-{slug}", document)
            self.respond(MODRINTH_API + f"project/id-{slug}/version", [])

    def release(
        self, slug, number, requires=(), kind="release", published="2026-01-01",
        *, project_kind=MOD, filename=None, version_id=None, game_versions=("26.2",), incompatible=(),
        environment=None, fabric=None, mcmeta="pack.mcmeta",
    ):
        """Publish a release of a Fabric mod, or of a resource pack or datapack with project_kind, and serve its file.

        A requirement is 'slug', or 'slug@number' to pin one release. A resource pack's ZIP is deliberately not
        served, so any attempt to download it fails the test; its metadata mirrors a live pack (environment unknown).
        A datapack's ZIP is served with its pack.mcmeta at the mcmeta path, and its metadata mirrors the live release
        (environment unknown). A fabric dictionary becomes the fabric.mod.json (with the slug as its id) of a real JAR, instead of opaque bytes.
        """
        self.project(slug, project_kind)
        content = f"{slug} {number}".encode("utf-8")
        if fabric is not None:
            content = zip_json("fabric.mod.json", {"id": slug, **fabric})
        elif project_kind is DATAPACK:
            content = zip_json(mcmeta, {"pack": {}})
        filename = filename or f"{slug}-{number}{project_kind.suffix}"
        url = "https://cdn.test/" + urllib.parse.quote(filename)
        if project_kind is not RESOURCE_PACK:
            self.routes[url] = content
        version = {
            "id": version_id or f"{slug}-{number}",
            "project_id": f"id-{slug}",
            "version_number": number,
            "game_versions": list(game_versions),
            "loaders": [project_kind.loader],
            "version_type": kind,
            "date_published": published,
            "environment": environment or ("client_and_server" if project_kind is MOD else "unknown"),
            "dependencies": (
                [dependency(target) for target in requires]
                + [dependency(target, "incompatible") for target in incompatible]
            ),
            "files": [{
                "filename": filename,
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

    def manifest(self, *roots, resourcepacks=(), datapacks=(), pins=None):
        """Write the manifest: root slugs, optional resource pack and datapack slugs (a key is omitted without any), and an optional slug -> version id pin map."""
        manifest = {"roots": roots, "pins": pins or {}}
        if resourcepacks:
            manifest["resourcepacks"] = resourcepacks
        if datapacks:
            manifest["datapacks"] = datapacks
        (self.root / "pack/mods.json").write_text(json.dumps(manifest))

    def datapack(self, name, text="v1"):
        """Write a minimal datapack folder under pack/datapacks (rewriting its function text if it exists), and return the folder."""
        folder = self.root / "pack/datapacks" / name
        function = folder / "data/runemind/function/start.mcfunction"
        function.parent.mkdir(parents=True, exist_ok=True)
        (folder / "pack.mcmeta").write_text('{"pack": {}}')
        function.write_text(text)
        return folder

    def make_lock(self):
        """Create the lock for Minecraft 26.2 with loader 0.19.3, and return it."""
        resolve.create_lock("26.2", "0.19.3", TOOLCHAIN)
        return lock.read()

    def candidate(self, base=None, refresh=False):
        return resolve.candidate("26.2", "0.19.3", "1.1.2", TOOLCHAIN, base, refresh)
