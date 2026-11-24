"""Install, apply, and rollback against a temporary runtime."""
import copy
import fcntl
import hashlib
import json
import os
import shutil
import zipfile

from runemind import DATAPACK, HASHES, PackError, RESOURCE_PACK, files, lock, plan, runtime

from . import ProjectTest, versions

class RuntimeTest(ProjectTest):
    def setUp(self):
        super().setUp()
        self.runtime = self.root / "runtime"
        (self.runtime / "mods").mkdir(parents=True)
        self.manifest("a")
        self.net.release("a", "1.0")
        self.base = self.make_lock()
        runtime.install()

    def propose(self, *roots, **options):
        """Save a plan for the manifest (roots, and any resource packs, datapacks, or pins), publishing nothing."""
        self.manifest(*roots, **options)
        self.assertEqual(plan.create(), 0)

    def jars(self):
        return sorted(path.name for path in (self.runtime / "mods").glob("*.jar"))

    def add_b(self):
        """Release b, and save the plan that adds it."""
        self.net.release("b", "1.0")
        self.propose("a", "b")

    def release_datapack(self):
        """Release datapack d. Return the runtime path that stages it."""
        self.net.release("d", "1.0", project_kind=DATAPACK, filename="Dungeons and Taverns.zip")
        return self.runtime / "datapacks/Dungeons and Taverns.zip"

    def add_datapack(self):
        """Release datapack d, save the plan that adds it, and return its runtime path."""
        path = self.release_datapack()
        self.propose("a", datapacks=["d"])
        return path

    def test_install_writes_the_server_files_without_a_backup(self):
        self.assertEqual(self.jars(), ["a-1.0.jar"])
        self.assertTrue((self.runtime / self.base["launcher"]["filename"]).is_file())
        self.assertTrue(os.access(self.root / "serve.sh", os.X_OK))
        self.assertFalse((self.runtime / "backups").exists())

    def test_install_again_writes_nothing(self):
        before = self.output.getvalue()
        runtime.install()
        self.assertEqual(self.output.getvalue(), before + "Server files installed. No server was started.\n")

    def test_install_writes_pack_config_without_a_snapshot(self):
        (self.root / "pack/config/mod.json").write_text("pack")
        runtime.install()
        self.assertEqual((self.runtime / "config/mod.json").read_text(), "pack")
        self.assertFalse((self.runtime / "backups").exists())

    def test_install_writes_a_datapack_zip_once(self):
        self.datapack("dp")
        runtime.install()
        self.assertTrue((self.runtime / "datapacks/dp.zip").is_file())
        before = self.output.getvalue()
        runtime.install()
        self.assertEqual(self.output.getvalue(), before + "Server files installed. No server was started.\n")

    def test_install_never_removes_datapack_zips(self):
        (self.runtime / "datapacks").mkdir()
        (self.runtime / "datapacks/manual.zip").write_bytes(b"?")
        folder = self.datapack("dp")
        runtime.install()
        shutil.rmtree(folder)
        runtime.install()
        self.assertEqual(sorted(path.name for path in (self.runtime / "datapacks").iterdir()), ["dp.zip", "manual.zip"])

    def test_install_keeps_hand_managed_properties(self):
        properties = self.runtime / "server.properties"
        properties.write_text(properties.read_text().replace("server-port=25566", "server-port=1\nmotd=hi"))
        runtime.install()
        self.assertIn("server-port=25566\n", properties.read_text())
        self.assertIn("motd=hi\n", properties.read_text())

    def test_install_refuses_unmanaged_jars(self):
        (self.runtime / "mods/stray.jar").write_bytes(b"?")
        with self.assertRaisesRegex(PackError, "Unmanaged JARs found.*stray.jar"):
            runtime.install()

    def test_plan_blocks_on_an_unmanaged_jar(self):
        (self.runtime / "mods/stray.jar").write_bytes(b"?")
        self.net.release("b", "1.0")
        self.manifest("a", "b")
        with self.assertRaisesRegex(PackError, "Unmanaged"):
            plan.create()
        self.assertFalse(plan.PLAN.exists())

    def test_a_symlinked_datapacks_directory_is_refused(self):
        (self.root / "elsewhere").mkdir()
        (self.runtime / "datapacks").symlink_to(self.root / "elsewhere")
        with self.assertRaisesRegex(PackError, "symlinked datapacks"):
            runtime.install()

    def test_a_symlinked_runtime_directory_is_refused(self):
        moved = self.root / "moved"
        self.runtime.rename(moved)
        self.runtime.symlink_to(moved)
        with self.assertRaisesRegex(PackError, "symlinked runtime"):
            runtime.install()

    def test_apply_publishes_the_plan_everywhere_and_promotes_the_lock_last(self):
        self.add_b()
        self.assertEqual(list(plan.changes(self.base, plan.read(plan.PLAN)))[-1], lock.LOCK_FILE)
        plan.apply(plan.PLAN)
        self.assertEqual(versions(lock.read()), {"a": "1.0", "b": "1.0"})
        self.assertEqual(self.jars(), ["a-1.0.jar", "b-1.0.jar"])
        with zipfile.ZipFile(self.root / "pack.mrpack") as archive:
            index = json.loads(archive.read("modrinth.index.json"))
        self.assertEqual(sorted(entry["path"] for entry in index["files"]), ["mods/a-1.0.jar", "mods/b-1.0.jar"])

    def test_a_resource_pack_publishes_only_the_mrpack_and_the_lock(self):
        self.net.release("faithful", "26.2", project_kind=RESOURCE_PACK, filename="Faithful 32x - 26.2.zip")
        self.propose("a", resourcepacks=["faithful"])
        self.assertEqual(list(plan.changes(self.base, plan.read(plan.PLAN))), [self.root / "pack.mrpack", lock.LOCK_FILE])

        plan.apply(plan.PLAN)
        self.assertEqual(versions(lock.read(), "resourcepacks"), {"faithful": "26.2"})
        self.assertEqual(self.jars(), ["a-1.0.jar"])
        self.assertFalse(list(self.runtime.rglob("*.zip")))
        self.assertFalse([url for url in self.net.requests if url.endswith(".zip")])
        with zipfile.ZipFile(self.root / "pack.mrpack") as archive:
            self.assertFalse([name for name in archive.namelist() if name.endswith(".zip")])
            index = json.loads(archive.read("modrinth.index.json"))
        (pack,) = [entry for entry in index["files"] if entry["path"].startswith("resourcepacks/")]
        self.assertEqual(pack["path"], "resourcepacks/Faithful 32x - 26.2.zip")
        self.assertEqual(pack["downloads"], ["https://cdn.test/Faithful%2032x%20-%2026.2.zip"])
        self.assertEqual(pack["env"], {"client": "required", "server": "unsupported"})
        self.assertEqual(sorted(pack["hashes"]), ["sha1", "sha512"])
        self.assertIsInstance(pack["fileSize"], int)

        before = self.output.getvalue()
        runtime.install()
        self.assertEqual(self.output.getvalue(), before + "Server files installed. No server was started.\n")

    def test_a_locked_datapack_is_staged_for_the_server_and_indexed_for_the_client(self):
        path = self.add_datapack()
        plan.apply(plan.PLAN)
        (entry,) = lock.read()["datapacks"]
        self.assertTrue(files.intact(path, entry["file"]))
        with zipfile.ZipFile(self.root / "pack.mrpack") as archive:
            self.assertFalse([name for name in archive.namelist() if name.endswith(".zip")])
            index = json.loads(archive.read("modrinth.index.json"))
        (listed,) = [item for item in index["files"] if item["path"].startswith("datapacks/")]
        self.assertEqual(listed["path"], "datapacks/Dungeons and Taverns.zip")
        self.assertEqual(listed["env"], {"client": "unsupported", "server": "required"})

        before = self.output.getvalue()
        runtime.install()
        self.assertEqual(self.output.getvalue(), before + "Server files installed. No server was started.\n")

    def test_dropping_a_datapack_removes_its_copy_but_not_other_zips(self):
        self.datapack("dp")
        path = self.add_datapack()
        plan.apply(plan.PLAN)
        self.propose("a")
        plan.apply(plan.PLAN)
        self.assertFalse(path.exists())
        self.assertTrue((self.runtime / "datapacks/dp.zip").is_file())
        self.assertEqual(lock.read()["datapacks"], [])

    def test_a_hand_changed_datapack_is_not_removed(self):
        path = self.add_datapack()
        plan.apply(plan.PLAN)
        self.propose("a")
        path.write_bytes(b"patched")
        with self.assertRaisesRegex(PackError, "Changed by hand"):
            plan.apply(plan.PLAN)
        self.assertEqual(path.read_bytes(), b"patched")

    def test_an_identical_datapack_already_in_place_is_adopted(self):
        path = self.release_datapack()
        (release,) = self.net.releases["d"]
        path.parent.mkdir()
        path.write_bytes(self.net.routes[release["files"][0]["url"]])
        self.propose("a", datapacks=["d"])
        self.assertNotIn(path, plan.changes(self.base, plan.read(plan.PLAN)))

    def test_plan_blocks_a_local_datapack_named_like_a_locked_one_ignoring_case(self):
        self.release_datapack()
        self.datapack("dungeons and taverns")
        self.manifest("a", datapacks=["d"])
        with self.assertRaisesRegex(PackError, "name collision"):
            plan.create()
        self.assertFalse(plan.PLAN.exists())

    def test_install_blocks_when_a_local_datapack_takes_a_locked_name(self):
        self.add_datapack()
        plan.apply(plan.PLAN)
        self.datapack("Dungeons and Taverns")
        with self.assertRaisesRegex(PackError, "name collision"):
            runtime.install()

    def test_rollback_removes_a_staged_datapack(self):
        path = self.add_datapack()
        plan.apply(plan.PLAN)
        (folder,) = (self.runtime / "backups").iterdir()
        runtime.rollback(folder.name)
        self.assertFalse(path.exists())

    def test_apply_backs_up_what_it_touches_but_not_the_runtime_lock(self):
        self.add_b()
        plan.apply(plan.PLAN)
        (folder,) = (self.runtime / "backups").iterdir()
        absent = json.loads((folder / "manifest.json").read_text())["absent"]
        self.assertIn("runtime/mods/b-1.0.jar", absent)
        self.assertTrue((folder / "files/pack/mods.lock.json").is_file())
        self.assertFalse((folder / "files/runtime/.runemind.lock").exists())

    def test_apply_overwrites_changed_config_and_snapshots_the_old_bytes(self):
        (self.root / "pack/config/mod.json").write_text("pack")
        live = self.runtime / "config/mod.json"
        live.parent.mkdir()
        live.write_text("edited")
        self.add_b()
        plan.apply(plan.PLAN)
        self.assertEqual(live.read_text(), "pack")
        (folder,) = (self.runtime / "backups").iterdir()
        self.assertEqual((folder / "files/runtime/config/mod.json").read_text(), "edited")

    def test_apply_snapshots_a_changed_datapack_zip(self):
        self.datapack("dp", "v1")
        runtime.install()
        old = (self.runtime / "datapacks/dp.zip").read_bytes()
        self.datapack("dp", "v2")
        self.add_b()
        plan.apply(plan.PLAN)
        (folder,) = (self.runtime / "backups").iterdir()
        self.assertEqual((folder / "files/runtime/datapacks/dp.zip").read_bytes(), old)
        self.assertNotEqual((self.runtime / "datapacks/dp.zip").read_bytes(), old)

    def test_rollback_removes_a_datapack_zip_that_did_not_exist(self):
        self.datapack("dp")
        self.add_b()
        plan.apply(plan.PLAN)
        self.assertTrue((self.runtime / "datapacks/dp.zip").is_file())
        (folder,) = (self.runtime / "backups").iterdir()
        runtime.rollback(folder.name)
        self.assertFalse((self.runtime / "datapacks/dp.zip").exists())

    def test_the_mrpack_embeds_the_config_and_datapacks_the_runtime_receives(self):
        (self.root / "pack/config/mod.json").write_text("pack")
        self.datapack("dp")
        self.add_b()
        plan.apply(plan.PLAN)
        with zipfile.ZipFile(self.root / "pack.mrpack") as archive:
            self.assertEqual(archive.read("overrides/datapacks/dp.zip"), (self.runtime / "datapacks/dp.zip").read_bytes())
            self.assertEqual(archive.read("overrides/config/mod.json"), b"pack")

    def test_a_loader_move_stages_the_new_launcher_and_repoints_serve(self):
        old = self.base["launcher"]["filename"]
        self.assertEqual(plan.create(loader="0.19.5"), 0)
        plan.apply(plan.PLAN)
        new = lock.read()["launcher"]["filename"]
        self.assertNotEqual(new, old)
        self.assertTrue((self.runtime / old).is_file())
        self.assertTrue((self.runtime / new).is_file())
        script = (self.root / "serve.sh").read_text()
        self.assertIn(new, script)
        self.assertNotIn(old, script)

    def test_apply_consumes_the_plan(self):
        self.add_b()
        plan.apply(plan.PLAN)
        self.assertFalse(plan.PLAN.exists())
        (folder,) = (self.runtime / "backups").iterdir()
        runtime.rollback(folder.name)
        self.assertFalse(plan.PLAN.exists())

    def test_apply_refuses_a_held_runtime_lock(self):
        self.add_b()
        before = lock.LOCK_FILE.read_bytes()
        with (self.runtime / ".runemind.lock").open("a") as handle:
            fcntl.flock(handle, fcntl.LOCK_EX)
            with self.assertRaisesRegex(PackError, "runtime lock"):
                plan.apply(plan.PLAN)
        self.assertEqual(lock.LOCK_FILE.read_bytes(), before)
        self.assertEqual(self.jars(), ["a-1.0.jar"])

    def test_an_unmanaged_jar_blocks_apply_before_anything_is_backed_up(self):
        self.add_b()
        (self.runtime / "mods/stray.jar").write_bytes(b"?")
        with self.assertRaisesRegex(PackError, "Unmanaged"):
            plan.apply(plan.PLAN)
        self.assertFalse((self.runtime / "backups").exists())

    def test_a_hand_changed_jar_is_not_removed(self):
        self.add_b()
        plan.apply(plan.PLAN)
        self.propose("a")
        (self.runtime / "mods/b-1.0.jar").write_bytes(b"patched")
        with self.assertRaisesRegex(PackError, "Changed by hand"):
            plan.apply(plan.PLAN)
        self.assertEqual(self.jars(), ["a-1.0.jar", "b-1.0.jar"])

    def test_a_same_name_replacement_needs_the_old_bytes(self):
        target = copy.deepcopy(self.base)
        jar = target["mods"][0]["file"]
        content = b"republished"
        jar.update(size=len(content), hashes={name: hashlib.new(name, content).hexdigest() for name in HASHES})
        self.net.routes[jar["url"]] = content
        path = self.runtime / "mods" / jar["filename"]
        self.assertEqual(runtime.deployment(self.base, target)[path], content)
        path.write_bytes(b"patched by hand")
        with self.assertRaisesRegex(PackError, "Existing file differs"):
            runtime.deployment(self.base, target)

    def test_a_failed_publish_restores_the_runtime_and_keeps_the_error_type(self):
        self.add_b()
        before = lock.LOCK_FILE.read_bytes()
        real, failures = files.write, []

        def flaky(path, data, mode=0o600):
            if path == lock.LOCK_FILE and not failures:
                failures.append(path)
                raise OSError("disk full")
            real(path, data, mode)

        self.patch(files, "write", flaky)
        with self.assertRaisesRegex(OSError, "disk full"):
            plan.apply(plan.PLAN)
        self.assertEqual(lock.LOCK_FILE.read_bytes(), before)
        self.assertEqual(self.jars(), ["a-1.0.jar"])
        self.assertFalse((self.root / "pack.mrpack").exists())
        self.assertIn("restored from", self.errors.getvalue())
        self.assertTrue(plan.PLAN.exists())

    def test_rollback_restores_files_and_rewinds_the_world_only_on_request(self):
        world = self.runtime / "world/level.dat"
        world.parent.mkdir()
        world.write_text("v1")
        self.add_b()
        before = lock.LOCK_FILE.read_bytes()
        plan.apply(plan.PLAN)
        world.write_text("v2")
        (folder,) = (self.runtime / "backups").iterdir()

        runtime.rollback(folder.name)
        self.assertEqual(lock.LOCK_FILE.read_bytes(), before)
        self.assertEqual(self.jars(), ["a-1.0.jar"])
        self.assertEqual(world.read_text(), "v2")

        runtime.rollback(folder.name, with_world=True)
        self.assertEqual(world.read_text(), "v1")
        self.assertFalse((self.runtime / "world.restoring").exists())
        (displaced,) = (self.runtime / "displaced").iterdir()
        self.assertEqual((displaced / "level.dat").read_text(), "v2")

    def test_rollback_refuses_an_incomplete_backup(self):
        (self.runtime / "backups/unfinished").mkdir(parents=True)
        with self.assertRaisesRegex(PackError, "complete backup"):
            runtime.rollback("unfinished")

    def test_unsafe_level_names_are_refused(self):
        properties = self.runtime / "server.properties"
        original = properties.read_text()
        for name, message in (("backups", "Unsafe level-name"), ("..", "Unsafe level-name"), ("mods", "no level.dat")):
            with self.subTest(name=name):
                properties.write_text(original + f"level-name={name}\n")
                with self.assertRaisesRegex(PackError, message):
                    runtime.world()

    def test_a_missing_world_directory_means_no_world_yet(self):
        self.assertIsNone(runtime.world())
