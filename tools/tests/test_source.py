"""Upstream repository selection and clone arguments."""
from unittest import mock
from runemind import MODRINTH_API, PackError, source

from . import ProjectTest

ENTRY = {"slug": "a", "project_id": "id-a", "version_id": "a-1.0"}

class SourceTest(ProjectTest):
    def setUp(self):
        super().setUp()
        self.patch(source, "UPSTREAM", self.root / "upstream")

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
            source.clone_missing([ENTRY])

    def test_clone_missing_skips_an_absent_link_and_continues(self):
        self.link(None)
        self.link("https://example.com/b", slug="b")
        other = {"slug": "b", "project_id": "id-b", "version_id": "b-1.0"}
        clone = mock.Mock()
        self.patch(source, "clone", clone)
        source.clone_missing([ENTRY, other])
        clone.assert_called_once_with("https://example.com/b", self.root / "upstream/b")
        self.assertIn("a: skipped (no Modrinth source link)", self.output.getvalue())
        self.assertIn("b: cloned", self.output.getvalue())

    def test_clone_missing_reports_failed_clones(self):
        self.link("https://gitlab.com/team/mod")
        failure = source.subprocess.CalledProcessError(128, ["git", "clone"])
        self.patch(source.subprocess, "run", mock.Mock(side_effect=failure))
        with self.assertRaisesRegex(PackError, "a: git clone failed"):
            source.clone_missing([ENTRY])

    def test_clone_fetches_submodules(self):
        run = mock.Mock()
        self.patch(source.subprocess, "run", run)
        source.clone("https://gitlab.com/team/mod", self.root / "upstream/a")
        self.assertIn("--recurse-submodules", run.call_args.args[0])
