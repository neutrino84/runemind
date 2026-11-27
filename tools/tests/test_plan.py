"""Saved plans, lock validation, and the reviewable diff behind them."""
import copy

from runemind import DATAPACK, PackError, RESOURCE_PACK, lock, plan

from . import ProjectTest, versions

class PlanTest(ProjectTest):
    def setUp(self):
        super().setUp()
        self.manifest("a")
        self.net.release("a", "1.0")
        self.base = self.make_lock()

    def propose(self):
        """Add root b and save the resulting plan."""
        self.net.release("b", "1.0")
        self.manifest("a", "b")
        self.assertEqual(plan.create(), 0)

    def with_pack(self):
        """The base lock plus resource pack p."""
        self.net.release("p", "1.0", project_kind=RESOURCE_PACK)
        self.manifest("a", resourcepacks=["p"])
        document, blockers = self.candidate(self.base)
        self.assertFalse(blockers)
        return document

    def assert_rejected(self, document, section, filename):
        """Validation refuses the document once the section's first file has this name."""
        renamed = copy.deepcopy(document)
        renamed[section][0]["file"]["filename"] = filename
        with self.assertRaisesRegex(PackError, "Unsafe or unsupported filename"):
            lock.validate(renamed)

    def test_without_changes_no_plan_is_written(self):
        self.assertEqual(plan.create(), 0)
        self.assertFalse(plan.PLAN.exists())
        self.assertIn("No changes", self.output.getvalue())

    def test_saved_plan_round_trips_and_changes_nothing_else(self):
        before = lock.LOCK_FILE.read_bytes()
        self.propose()
        self.assertEqual(versions(plan.read(plan.PLAN)), {"a": "1.0", "b": "1.0"})
        self.assertEqual(lock.LOCK_FILE.read_bytes(), before)
        self.assertFalse((self.root / "runtime").exists())

    def test_blocked_plan_writes_nothing(self):
        self.net.release("b", "1.0-beta", kind="beta")
        self.manifest("a", "b")
        self.assertEqual(plan.create(), 1)
        self.assertFalse(plan.PLAN.exists())
        self.assertIn("No stable Fabric 26.2 release: b", self.output.getvalue())

    def test_loader_only_plan_rebuilds_the_launcher_and_keeps_the_mods(self):
        self.assertEqual(plan.create(loader="0.19.5"), 0)
        candidate = plan.read(plan.PLAN)
        self.assertEqual(candidate["loader"], "0.19.5")
        self.assertIn("0.19.5", candidate["launcher"]["filename"])
        self.assertEqual(candidate["mods"], self.base["mods"])

    def test_locked_installer_and_launcher_are_kept_without_downloading(self):
        self.net.fabric(("0.19.5", "0.19.3"), ("1.2.0", "1.1.2"))
        self.net.requests.clear()
        self.propose()
        candidate = plan.read(plan.PLAN)
        self.assertEqual(candidate["installer"], "1.1.2")
        self.assertEqual(candidate["launcher"], self.base["launcher"])
        self.assertFalse([url for url in self.net.requests if url.endswith("/server/jar")])

    def test_plan_is_stale_when_the_lock_changes(self):
        self.propose()
        lock.LOCK_FILE.write_text(lock.LOCK_FILE.read_text() + "\n")
        with self.assertRaisesRegex(PackError, "lock changed"):
            plan.read(plan.PLAN)

    def test_plan_is_stale_when_pack_files_change(self):
        self.propose()
        (self.root / "pack/config/mod.json").write_text("{}")
        with self.assertRaisesRegex(PackError, "pack files changed"):
            plan.read(plan.PLAN)

    def test_plan_is_stale_when_a_datapack_changes(self):
        self.datapack("dp", "v1")
        self.propose()
        self.datapack("dp", "v2")
        with self.assertRaisesRegex(PackError, "pack files changed"):
            plan.read(plan.PLAN)

    def test_diff_shows_placement_only_changes(self):
        after = copy.deepcopy(self.base)
        after["mods"][0]["server"] = False
        (line,) = lock.diff(self.base, after)
        self.assertIn("client+server) -> 1.0", line)
        self.assertTrue(line.endswith(", client)"))

    def test_diff_shows_artifact_hash_changes_under_the_same_filename(self):
        after = copy.deepcopy(self.base)
        after["launcher"]["hashes"]["sha1"] = "0" * 40
        (line,) = lock.diff(self.base, after)
        self.assertIn("(00000000)", line)

    def test_diff_lists_added_and_removed_resource_packs(self):
        document = self.with_pack()
        (line,) = lock.diff(self.base, document)
        self.assertRegex(line, r"^\+ added    p 1\.0 \[p-1\.0\] p-1\.0\.zip \(\w{8}, client\)$")
        (line,) = lock.diff(document, self.base)
        self.assertTrue(line.startswith("- removed  p 1.0 [p-1.0]"))

    def test_diff_lists_an_added_datapack(self):
        self.net.release("d", "1.0", project_kind=DATAPACK)
        self.manifest("a", datapacks=["d"])
        document, blockers = self.candidate(self.base)
        self.assertFalse(blockers)
        (line,) = lock.diff(self.base, document)
        self.assertRegex(line, r"^\+ added    d 1\.0 \[d-1\.0\] d-1\.0\.zip \(\w{8}, server\)$")

    def test_diff_shows_a_pack_pin_moving_to_a_release_with_the_same_label(self):
        self.net.release("p", "1.0", project_kind=RESOURCE_PACK, version_id="first")
        self.net.release("p", "1.0", project_kind=RESOURCE_PACK, version_id="second")
        self.manifest("a", resourcepacks=["p"], pins={"p": "first"})
        before, _ = self.candidate()
        self.manifest("a", resourcepacks=["p"], pins={"p": "second"})
        after, blockers = self.candidate(before)
        self.assertFalse(blockers)
        self.assertEqual(lock.diff(before, copy.deepcopy(before)), [])
        (line,) = lock.diff(before, after)
        self.assertIn("[first]", line)
        self.assertIn("[second]", line)

    def test_a_file_needs_the_suffix_of_its_destination(self):
        document = self.with_pack()
        self.assert_rejected(document, "mods", "a-1.0.zip")
        self.assert_rejected(document, "resourcepacks", "p-1.0.jar")
        for artifact in ("server", "launcher"):
            with self.subTest(artifact=artifact):
                renamed = copy.deepcopy(document)
                renamed[artifact]["filename"] = f"{artifact}.zip"
                with self.assertRaisesRegex(PackError, "Unsafe or unsupported filename"):
                    lock.validate(renamed)

    def test_filenames_allow_single_interior_spaces(self):
        document = self.with_pack()
        document["mods"][0]["file"]["filename"] = "[26.2][Fabric] RPG-HUD-3.13.jar"
        document["resourcepacks"][0]["file"]["filename"] = "Faithful 32x - 26.2.zip"
        lock.validate(document)
        for section, suffix in (("mods", ".jar"), ("resourcepacks", ".zip")):
            for stem in (" p", "p ", "p  q", "dir/p", "../p"):
                filename = stem + suffix
                with self.subTest(section=section, filename=filename):
                    self.assert_rejected(document, section, filename)

    def test_filenames_collide_case_insensitively_within_a_destination(self):
        document = self.with_pack()
        twin = copy.deepcopy(document["resourcepacks"][0])
        twin.update(slug="q", project_id="id-q")
        document["resourcepacks"][0]["file"]["filename"] = "Pack.zip"
        twin["file"]["filename"] = "pack.zip"
        document["resourcepacks"].append(twin)
        with self.assertRaisesRegex(PackError, "Duplicate filename"):
            lock.validate(document)

    def test_a_project_cannot_be_locked_as_both_a_mod_and_a_resource_pack(self):
        document = self.with_pack()
        document["resourcepacks"][0]["project_id"] = document["mods"][0]["project_id"]
        with self.assertRaisesRegex(PackError, "Duplicate project"):
            lock.validate(document)

    def test_a_slug_must_be_a_plain_path_component(self):
        for slug in ("", ".", "..", "a/b", "/abs", "../x"):
            with self.subTest(slug=slug):
                document = copy.deepcopy(self.base)
                document["mods"][0]["slug"] = slug
                with self.assertRaisesRegex(PackError, "Unsafe slug"):
                    lock.validate(document)
