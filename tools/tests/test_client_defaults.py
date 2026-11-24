"""Client defaults are exported, never installed on the server, and bound to the plan."""
import json
import zipfile

from runemind import MODRINTH_API, PackError, RESOURCE_PACK, lock, mrpack, plan, runtime
from . import ProjectTest

PREFIX = "client-overrides/config/defaultoptions/"

class ClientDefaultsTest(ProjectTest):
    def setUp(self):
        super().setUp()
        self.manifest("a")
        self.net.release("a", "1.0")
        self.base = self.make_lock()
        (self.root / "runtime").mkdir()
        runtime.install()

        self.folder = self.root / "pack" / PREFIX
        self.folder.mkdir(parents=True)
        self.keys = (
            b"key_key.puffish_skills.open:key.keyboard.k\n"
            b"key_keybindings.spell_engine.spell_hotbar_1:key.keyboard.unknown\n"
        )
        self.audio = b"version:4903\nsoundCategory_music:0.0"
        (self.folder / "keybindings.txt").write_bytes(self.keys)
        (self.folder / "options.txt").write_bytes(self.audio)

    def propose(self):
        """Resolve a client-only Default Options release and a resource pack."""
        self.net.release("default-options", "1.0", requires=["a"])
        releases = self.net.releases["default-options"]
        (version,) = releases
        version["environment"] = "client_only"
        self.net.respond(f"{MODRINTH_API}project/{version['project_id']}/version", releases)
        self.net.respond(f"{MODRINTH_API}version/{version['id']}", version)
        self.net.release(
            "stoneborn", "V3.3.1", project_kind=RESOURCE_PACK, filename="stoneborn.zip", version_id="zqtI09KM",
        )
        self.manifest("a", "default-options", resourcepacks=["stoneborn"])
        self.assertEqual(plan.create(), 0)

    def test_export_requires_default_options_in_the_lock(self):
        with self.assertRaisesRegex(PackError, "client-only Default Options"):
            mrpack.archive(self.base)

    def test_apply_exports_client_defaults_without_deploying_them(self):
        self.propose()
        candidate = plan.read(plan.PLAN)
        self.assertEqual(list(plan.changes(self.base, candidate)), [self.root / "pack.mrpack", lock.LOCK_FILE])
        plan.apply(plan.PLAN)

        with zipfile.ZipFile(self.root / "pack.mrpack") as archive:
            self.assertEqual(archive.read(PREFIX + "keybindings.txt"), self.keys)
            self.assertEqual(
                archive.read(PREFIX + "options.txt"),
                self.audio + b'\nresourcePacks:["vanilla","file/stoneborn.zip"]\n'
                b'incompatibleResourcePacks:["file/stoneborn.zip"]\n',
            )
            self.assertNotIn("client-overrides/options.txt", archive.namelist())
            self.assertFalse(any(name.startswith("overrides/config/defaultoptions/") for name in archive.namelist()))
            index = json.loads(archive.read("modrinth.index.json"))

        (mod,) = [entry for entry in index["files"] if entry["path"] == "mods/default-options-1.0.jar"]
        self.assertEqual(mod["env"], {"client": "required", "server": "unsupported"})
        self.assertFalse((self.root / "runtime/config/defaultoptions").exists())

    def test_editing_a_client_template_makes_the_plan_stale(self):
        self.propose()
        (self.folder / "options.txt").write_bytes(b"version:4903\nsoundCategory_music:0.5\n")
        with self.assertRaisesRegex(PackError, "pack files changed"):
            plan.read(plan.PLAN)
