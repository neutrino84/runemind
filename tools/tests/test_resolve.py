"""Resolver behavior: pin preservation, pruning, refresh, and blockers."""
from . import ProjectTest, versions

class ResolveTest(ProjectTest):
    def test_keeps_locked_pins_by_default(self):
        self.manifest("a")
        self.net.release("a", "1.0")
        base = self.make_lock()
        self.net.release("a", "2.0", published="2026-02-01")
        document, blockers = self.candidate(base)
        self.assertFalse(blockers)
        self.assertEqual(versions(document), {"a": "1.0"})

    def test_refresh_takes_the_newest_release(self):
        self.manifest("a")
        self.net.release("a", "1.0")
        base = self.make_lock()
        self.net.release("a", "2.0", published="2026-02-01")
        document, blockers = self.candidate(base, refresh=True)
        self.assertFalse(blockers)
        self.assertEqual(versions(document), {"a": "2.0"})

    def test_new_root_gets_the_newest_release_and_its_dependencies(self):
        self.manifest("a")
        self.net.release("a", "1.0")
        base = self.make_lock()
        self.net.release("b", "1.0", requires=["lib"])
        self.net.release("lib", "3.0")
        self.manifest("a", "b")
        document, blockers = self.candidate(base)
        self.assertFalse(blockers)
        self.assertEqual(versions(document), {"a": "1.0", "b": "1.0", "lib": "3.0"})

    def test_removed_root_prunes_its_dependencies(self):
        self.manifest("a", "b")
        self.net.release("a", "1.0")
        self.net.release("b", "1.0", requires=["lib"])
        self.net.release("lib", "1.0")
        base = self.make_lock()
        self.manifest("a")
        document, blockers = self.candidate(base)
        self.assertFalse(blockers)
        self.assertEqual(versions(document), {"a": "1.0"})

    def test_refresh_prunes_a_dependency_no_longer_required(self):
        self.manifest("a")
        self.net.release("a", "1.0", requires=["lib"])
        self.net.release("lib", "1.0")
        base = self.make_lock()
        self.net.release("a", "2.0", published="2026-02-01")
        document, blockers = self.candidate(base, refresh=True)
        self.assertFalse(blockers)
        self.assertEqual(versions(document), {"a": "2.0"})

    def test_dependency_pin_that_disagrees_with_the_lock_blocks(self):
        self.manifest("lib")
        self.net.release("lib", "1.0")
        base = self.make_lock()
        self.net.release("lib", "2.0", published="2026-02-01")
        self.net.release("a", "1.0", requires=["lib@2.0"])
        self.manifest("lib", "a")
        _, blockers = self.candidate(base)
        self.assertIn("--refresh", str(blockers))
        document, blockers = self.candidate(base, refresh=True)
        self.assertFalse(blockers)
        self.assertEqual(versions(document), {"a": "1.0", "lib": "2.0"})

    def test_conflicting_dependency_pins_block(self):
        self.manifest("a", "b")
        self.net.release("lib", "1.0")
        self.net.release("lib", "2.0", published="2026-02-01")
        self.net.release("a", "1.0", requires=["lib@1.0"])
        self.net.release("b", "1.0", requires=["lib@2.0"])
        _, blockers = self.candidate()
        self.assertIn("Conflicting pins for lib", str(blockers))

    def test_every_missing_stable_release_is_reported(self):
        self.manifest("a", "b")
        self.net.release("a", "1.0-beta", kind="beta")
        self.net.release("b", "1.0-beta", kind="beta")
        _, blockers = self.candidate()
        self.assertIn("No stable Fabric 26.2 release: a", str(blockers))
        self.assertIn("No stable Fabric 26.2 release: b", str(blockers))
