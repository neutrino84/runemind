"""The Minecraft reference snapshot: resource extraction, the bundled server JAR, and staged publishing."""
import zipfile

from runemind import PackError, files, reference

from . import ProjectTest

class ReferenceTest(ProjectTest):
    def jar(self, *members):
        """A ZIP under the temporary root holding the named members. Return its path."""
        path = self.root / "archive.zip"
        with zipfile.ZipFile(path, "w") as archive:
            for member in members:
                archive.writestr(member, "x")
        return path

    def test_resources_keep_data_and_assets_but_not_classes_or_packaging(self):
        jar = self.jar(
            "data/minecraft/loot_table/a.json", "assets/minecraft/lang/en_us.json",
            "net/minecraft/Main.class", "META-INF/MANIFEST.MF",
        )
        reference.extract_resources(jar, self.root / "resources")
        self.assertEqual(
            sorted(files.tree(self.root / "resources")),
            ["assets/minecraft/lang/en_us.json", "data/minecraft/loot_table/a.json"],
        )

    def test_a_bundle_must_hold_exactly_one_server_jar(self):
        inner = "META-INF/versions/26.2/server-26.2.jar"
        scratch = self.root / "scratch"
        self.assertEqual(reference.extract_server_jar(self.jar("META-INF/versions.list", inner), scratch), str(scratch / inner))
        for members in ((), (inner, "META-INF/versions/26.2/other.jar")):
            with self.subTest(jars=len(members)):
                with self.assertRaisesRegex(PackError, "Expected one server JAR"):
                    reference.extract_server_jar(self.jar("META-INF/versions.list", *members), scratch)

    def test_a_staged_folder_is_published_on_success_and_removed_on_failure(self):
        published = self.root / "reference/minecraft/26.2"
        with files.staged(published) as staging:
            (staging / "a.txt").write_text("x")
        self.assertEqual((published / "a.txt").read_text(), "x")

        failed = self.root / "reference/minecraft/26.3"
        with self.assertRaises(RuntimeError), files.staged(failed) as staging:
            (staging / "a.txt").write_text("x")
            raise RuntimeError("boom")
        self.assertEqual([path.name for path in published.parent.iterdir()], ["26.2"])
