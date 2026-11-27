"""Upstream repository selection, clone arguments, and unpacking locked datapacks."""
import hashlib
import shutil
from unittest import mock
from runemind import DATAPACK, HASHES, MODRINTH_API, PackError, source

from . import ProjectTest, zip_json

ENTRY = {"slug": "a", "project_id": "id-a", "version_id": "a-1.0"}
PACK = {"mods": [ENTRY], "datapacks": []}

class SourceTest(ProjectTest):
    def link(self, url, slug="a"):
        project_id = f"id-{slug}"
        self.net.respond(MODRINTH_API + "project/" + project_id, {"id": project_id, "slug": slug, "source_url": url})

    def test_any_https_source_link_is_used_as_is(self):
        for url in ("https://gitlab.com/team/mod", "https://github.com/owner/mod"):
            with self.subTest(url=url):
                self.link(url)
                self.assertEqual(source.repository(ENTRY, {}), url)

    def test_an_override_for_the_exact_release_wins(self):
        reviewed = {"a@a-1.0": {"repository": "https://example.com/fork"}}
        self.assertEqual(source.repository(ENTRY, reviewed), "https://example.com/fork")
        self.assertFalse(self.net.requests)
        self.link("https://gitlab.com/team/mod")
        self.assertEqual(source.repository({**ENTRY, "version_id": "a-2.0"}, reviewed), "https://gitlab.com/team/mod")

    def test_an_absent_source_link_has_no_repository(self):
        self.net.project("a")
        self.assertIsNone(source.repository(ENTRY, {}))
        for url in (None, ""):
            with self.subTest(url=url):
                self.link(url)
                self.assertIsNone(source.repository(ENTRY, {}))

    def test_a_non_https_link_is_refused(self):
        for url in ("git@gitlab.com:team/mod.git", "http://gitlab.com/team/mod"):
            with self.subTest(url=url):
                self.link(url)
                with self.assertRaisesRegex(PackError, "HTTPS repository URL"):
                    source.repository(ENTRY, {})

    def test_a_bad_override_does_not_fall_back_to_modrinth(self):
        self.link("https://gitlab.com/team/mod")
        for override in ({}, {"repository": None}, {"repository": "http://example.com/fork"}):
            with self.subTest(override=override):
                with self.assertRaisesRegex(PackError, "repository"):
                    source.repository(ENTRY, {"a@a-1.0": override})
        self.assertFalse(self.net.requests)

    def test_sources_file_must_contain_an_object(self):
        source.SOURCE_PINS.write_text("[]")
        with self.assertRaisesRegex(PackError, "must contain an object"):
            source.fetch_missing(PACK)

    def test_fetch_skips_an_absent_link_and_continues(self):
        self.link(None)
        self.link("https://example.com/b", slug="b")
        other = {"slug": "b", "project_id": "id-b", "version_id": "b-1.0"}
        clone = mock.Mock()
        self.patch(source, "clone", clone)
        source.fetch_missing({**PACK, "mods": [ENTRY, other]})
        clone.assert_called_once_with("https://example.com/b", self.root / "reference/upstream/b")
        self.assertIn("a: skipped (no Modrinth source link)", self.output.getvalue())
        self.assertIn("b: cloned", self.output.getvalue())

    def test_fetch_reports_failed_clones(self):
        self.link("https://gitlab.com/team/mod")
        failure = source.subprocess.CalledProcessError(128, ["git", "clone"])
        self.patch(source.subprocess, "run", mock.Mock(side_effect=failure))
        with self.assertRaisesRegex(PackError, "a: git clone failed"):
            source.fetch_missing(PACK)

    def test_clone_is_a_plain_default_branch_clone_without_submodules(self):
        run = mock.Mock()
        self.patch(source.subprocess, "run", run)
        folder = self.root / "reference/upstream/a"
        source.clone("https://gitlab.com/team/mod", folder)
        self.assertEqual(run.call_args.args[0], ["git", "clone", "--", "https://gitlab.com/team/mod", str(folder)])

class UnpackTest(ProjectTest):
    def setUp(self):
        super().setUp()
        self.net.release("a", "1.0")
        self.net.release("d", "1.0", project_kind=DATAPACK, filename="Dungeons and Taverns.zip")
        self.manifest("a", datapacks=["d"])
        self.pack = self.make_lock()
        (self.entry,) = self.pack["datapacks"]
        self.folder = self.root / "reference/datapacks/d"
        self.net.requests.clear()

    def fetch(self, pack=None):
        """Fetch the datapacks of a lock (the one from setUp unless given), leaving its mods out."""
        source.fetch_missing({"mods": [], "datapacks": (pack or self.pack)["datapacks"]})

    def test_unpack_extracts_the_cached_zip_into_a_slug_named_folder(self):
        self.fetch()
        self.assertEqual((self.folder / "pack.mcmeta").read_text(), '{"pack": {}}')
        self.assertEqual([path.name for path in self.folder.parent.iterdir()], ["d"])
        self.assertIn("d: unpacked", self.output.getvalue())
        self.assertFalse(self.net.requests)

    def test_a_cold_cache_downloads_the_exact_locked_file(self):
        shutil.rmtree(self.root / "downloads")
        self.fetch()
        self.assertEqual(self.net.requests, [self.entry["file"]["url"]])
        self.assertTrue((self.folder / "pack.mcmeta").is_file())

    def test_an_existing_folder_keeps_local_edits_without_touching_the_cache(self):
        self.fetch()
        (self.folder / "pack.mcmeta").write_text("edited")
        shutil.rmtree(self.root / "downloads")
        self.fetch()
        self.assertEqual((self.folder / "pack.mcmeta").read_text(), "edited")
        self.assertFalse(self.net.requests)
        self.assertFalse((self.root / "downloads").exists())

    def test_an_existing_folder_is_kept_when_the_release_changes(self):
        self.fetch()
        self.net.release("d", "2.0", project_kind=DATAPACK, published="2026-02-01")
        newer, blockers = self.candidate(self.pack, refresh=True)
        self.assertFalse(blockers)
        self.net.requests.clear()
        self.fetch(newer)
        self.assertIn("d: already present", self.output.getvalue())
        self.assertFalse(self.net.requests)

    def test_a_hash_mismatch_is_reported_and_leaves_nothing(self):
        shutil.rmtree(self.root / "downloads")
        self.net.routes[self.entry["file"]["url"]] = b"tampered"
        with self.assertRaisesRegex(PackError, "Hash/size mismatch: Dungeons and Taverns.zip"):
            self.fetch()
        self.assertFalse((self.root / "reference").exists())

    def test_a_member_name_cannot_escape_the_tree(self):
        content = zip_json("../../escape.txt", {})
        url = "https://cdn.test/escape.zip"
        self.net.routes[url] = content
        hashes = {name: hashlib.new(name, content).hexdigest() for name in HASHES}
        entry = {"file": {"filename": "escape.zip", "url": url, "size": len(content), "hashes": hashes}}
        folder = self.root / "reference/datapacks/escape"
        source.unpack(entry, folder)
        self.assertTrue((folder / "escape.txt").is_file())
        self.assertFalse((self.root / "reference/escape.txt").exists())
        self.assertFalse((self.root / "reference/datapacks/escape.txt").exists())

    def test_a_failed_clone_is_reported_after_the_datapack_is_unpacked(self):
        self.net.respond(MODRINTH_API + "project/id-a", {"id": "id-a", "slug": "a", "source_url": "https://gitlab.com/team/mod"})
        failure = source.subprocess.CalledProcessError(128, ["git", "clone"])
        self.patch(source.subprocess, "run", mock.Mock(side_effect=failure))
        with self.assertRaisesRegex(PackError, "Not fetched:\n  - a: git clone failed"):
            source.fetch_missing(self.pack)
        self.assertTrue(self.folder.is_dir())
