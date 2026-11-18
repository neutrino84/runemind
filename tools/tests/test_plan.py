"""Saved plans and the reviewable diff behind them."""
import copy

from runemind import PackError, lock, plan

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
