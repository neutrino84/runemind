"""Upstream repository selection and clone arguments."""
from unittest import mock

from runemind import MODRINTH_API, PackError, source

from . import ProjectTest

ENTRY = {"slug": "a", "project_id": "id-a", "version_id": "a-1.0"}

class SourceTest(ProjectTest):
    def link(self, url):
        """Make Modrinth report this source link for project a."""
        self.net.respond(MODRINTH_API + "project/id-a", {"id": "id-a", "slug": "a", "source_url": url})

    def test_any_https_source_link_is_used_as_is(self):
        for url in ("https://gitlab.com/team/mod", "https://github.com/owner/mod"):
            with self.subTest(url=url):
                self.link(url)
                self.assertEqual(source.repository(ENTRY, {}), url)

    def test_an_override_for_the_exact_release_wins(self):
        self.link("https://gitlab.com/team/mod")
        reviewed = {"a@a-1.0": {"repository": "https://example.com/fork"}}
        self.assertEqual(source.repository(ENTRY, reviewed), "https://example.com/fork")
        self.assertEqual(source.repository({**ENTRY, "version_id": "a-2.0"}, reviewed), "https://gitlab.com/team/mod")

    def test_a_missing_or_non_https_link_is_refused(self):
        for url in (None, "git@gitlab.com:team/mod.git", "http://gitlab.com/team/mod"):
            with self.subTest(url=url):
                self.link(url)
                with self.assertRaisesRegex(PackError, "HTTPS repository URL"):
                    source.repository(ENTRY, {})

    def test_clone_fetches_submodules(self):
        run = mock.Mock()
        self.patch(source.subprocess, "run", run)
        source.clone("https://gitlab.com/team/mod", self.root / "upstream/a")
        self.assertIn("--recurse-submodules", run.call_args.args[0])
