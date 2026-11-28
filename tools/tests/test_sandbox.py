"""The sandbox rebuilds the locked server set apart from the managed runtime, with every mod built under mods/."""
import fcntl
import hashlib
import os

from runemind import PackError, files, lock, runtime, sandbox

from . import ProjectTest, zip_json

class SandboxTest(ProjectTest):
    def setUp(self):
        super().setUp()
        self.net.release("a", "1.0")
        self.manifest("a")
        self.make_lock()
        self.runtime = self.root / "runtime"
        self.sandbox = self.root / "sandbox"

    def build(self, mod="mine", jar_id=None, jar_version="1.0"):
        """Lay out mods/<mod> as Gradle leaves it, with a JAR claiming the given id and version. Return the JAR."""
        folder = self.root / "mods" / mod
        (folder / "build/libs").mkdir(parents=True, exist_ok=True)
        (folder / "gradle.properties").write_text("# Gradle\nversion=1.0\n")
        jar = folder / f"build/libs/{mod}-built.jar"
        jar.write_bytes(zip_json("fabric.mod.json", {"id": jar_id or mod, "version": jar_version}))
        return jar

    def jars(self):
        return sorted(path.name for path in (self.sandbox / "mods").glob("*.jar"))

    def managed_bytes(self):
        """The runtime's files, serve.sh, and the lock, by name."""
        paths = {**files.tree(self.runtime), "serve.sh": self.root / "serve.sh", "lock": lock.LOCK_FILE}
        return {name: path.read_bytes() for name, path in paths.items()}

    def test_without_mods_the_locked_set_is_deployed_beside_the_runtime(self):
        sandbox.run()
        self.assertEqual(self.jars(), ["a-1.0.jar"])
        script = self.sandbox / "serve.sh"
        self.assertTrue(os.access(script, os.X_OK))
        self.assertIn(str(self.sandbox / ".runemind.lock"), script.read_text())
        self.assertTrue((self.sandbox / "server.properties").is_file())
        self.assertFalse(self.runtime.exists())
        self.assertFalse((self.root / "serve.sh").exists())

    def test_the_managed_runtime_is_untouched(self):
        (self.runtime / "mods").mkdir(parents=True)
        runtime.install()
        before = self.managed_bytes()
        sandbox.run()
        self.assertEqual(self.managed_bytes(), before)

    def test_a_built_mod_is_added_and_its_hash_printed(self):
        jar = self.build()
        sandbox.run()
        self.assertEqual(self.jars(), ["a-1.0.jar", "mine-built.jar"])
        self.assertIn(hashlib.sha1(jar.read_bytes()).hexdigest(), self.output.getvalue())

    def test_every_built_mod_is_added(self):
        self.build("one")
        self.build("two")
        sandbox.run()
        self.assertEqual(self.jars(), ["a-1.0.jar", "one-built.jar", "two-built.jar"])

    def test_a_jar_that_is_not_the_mod_at_its_current_version_is_refused(self):
        for options in ({"jar_id": "other"}, {"jar_version": "0.9"}):
            with self.subTest(options=options):
                self.build(**options)
                with self.assertRaisesRegex(PackError, "Rebuild it"):
                    sandbox.run()
                self.assertFalse(self.sandbox.exists())

    def test_exactly_one_jar_is_required_for_each_mod(self):
        (self.root / "mods/mine").mkdir(parents=True)
        with self.assertRaisesRegex(PackError, "found 0"):
            sandbox.run()
        jar = self.build()
        (jar.parent / "extra.jar").write_bytes(b"?")
        with self.assertRaisesRegex(PackError, "found 2"):
            sandbox.run()

    def test_running_again_takes_the_latest_build_and_keeps_only_the_eula(self):
        first = self.build()
        sandbox.run()
        (self.sandbox / "eula.txt").write_text("eula=true\n")
        (self.sandbox / "world").mkdir()
        (self.sandbox / "world/level.dat").write_text("old")
        first.rename(first.with_name("mine-rebuilt.jar"))
        sandbox.run()
        self.assertEqual(self.jars(), ["a-1.0.jar", "mine-rebuilt.jar"])
        self.assertEqual((self.sandbox / "eula.txt").read_text(), "eula=true\n")
        self.assertFalse((self.sandbox / "world").exists())

    def test_a_held_sandbox_lock_refuses_before_anything_is_removed(self):
        sandbox.run()
        (self.sandbox / "world").mkdir()
        with (self.sandbox / ".runemind.lock").open("a") as handle:
            fcntl.flock(handle, fcntl.LOCK_EX)
            with self.assertRaisesRegex(PackError, "runtime lock"):
                sandbox.run()
        self.assertTrue((self.sandbox / "world").is_dir())
        self.assertEqual(self.jars(), ["a-1.0.jar"])
