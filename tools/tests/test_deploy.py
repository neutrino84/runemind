"""The config and datapack overlay: its keys, deterministic ZIPs, the datapack folder contract, and locked-name collisions."""
import io
import os
import zipfile

from runemind import DATAPACK, PackError, deploy, mrpack

from . import ProjectTest

class OverlayTest(ProjectTest):
    def members(self, key="datapacks/dp.zip"):
        """The ZIP members of an overlay entry."""
        with zipfile.ZipFile(io.BytesIO(deploy.overlay()[key])) as archive:
            return archive.infolist()

    def test_keys_are_paths_below_the_game_directory(self):
        (self.root / "pack/config/sub").mkdir()
        (self.root / "pack/config/mod.json").write_text("{}")
        (self.root / "pack/config/sub/nested.toml").write_text("x")
        self.datapack("dp")
        overlay = deploy.overlay()
        self.assertEqual(sorted(overlay), ["config/mod.json", "config/sub/nested.toml", "datapacks/dp.zip"])
        self.assertEqual(overlay["config/sub/nested.toml"], b"x")

    def test_a_missing_datapacks_folder_adds_nothing(self):
        self.assertEqual(deploy.overlay(), {})

    def test_only_datapack_folders_become_zips(self):
        self.datapack("dp")
        (self.root / "pack/datapacks/.gitkeep").touch()
        self.assertEqual(list(deploy.overlay()), ["datapacks/dp.zip"])

    def test_zip_bytes_ignore_file_mtimes(self):
        folder = self.datapack("dp")
        before = deploy.overlay()["datapacks/dp.zip"]
        for path in folder.rglob("*"):
            os.utime(path, (1_000_000_000, 1_000_000_000))
        self.assertEqual(deploy.overlay()["datapacks/dp.zip"], before)

    def test_entries_are_sorted_with_pack_mcmeta_at_the_root(self):
        self.datapack("dp")
        self.assertEqual([member.filename for member in self.members()], ["data/runemind/function/start.mcfunction", "pack.mcmeta"])

    def test_entries_are_stored_and_stamped(self):
        self.datapack("dp")
        members = self.members()
        self.assertEqual({member.compress_type for member in members}, {zipfile.ZIP_STORED})
        self.assertEqual({member.date_time for member in members}, {(1980, 1, 1, 0, 0, 0)})
        self.assertEqual({member.external_attr >> 16 for member in members}, {0o644})

    def test_a_datapack_needs_pack_mcmeta_at_its_root(self):
        nested = self.root / "pack/datapacks/dp/nested"
        nested.mkdir(parents=True)
        (nested / "pack.mcmeta").write_text("{}")
        with self.assertRaisesRegex(PackError, "pack.mcmeta"):
            deploy.overlay()

    def test_a_content_edit_changes_the_bytes(self):
        self.datapack("dp", "v1")
        before = deploy.overlay()["datapacks/dp.zip"]
        self.datapack("dp", "v2")
        self.assertNotEqual(deploy.overlay()["datapacks/dp.zip"], before)

class DatapackNamesTest(ProjectTest):
    LOCKED = {"datapacks": [{"slug": "d", "file": {"filename": "Dungeons and Taverns.zip"}}]}

    def test_distinct_names_and_other_overlay_keys_pass(self):
        deploy.validate_datapack_names({"datapacks/dp.zip": b"", "config/Dungeons and Taverns.zip": b""}, self.LOCKED)

    def test_a_local_name_matching_a_locked_name_is_refused_ignoring_case(self):
        for local in ("Dungeons and Taverns", "dungeons and taverns"):
            with self.subTest(local=local):
                with self.assertRaisesRegex(PackError, f"local datapacks/{local}.zip and locked d "):
                    deploy.validate_datapack_names({f"datapacks/{local}.zip": b""}, self.LOCKED)

    def test_the_export_refuses_a_collision(self):
        self.net.release("a", "1.0")
        self.net.release("d", "1.0", project_kind=DATAPACK, filename="dp.zip")
        self.manifest("a", datapacks=["d"])
        pack = self.make_lock()
        self.datapack("dp")
        with self.assertRaisesRegex(PackError, "name collision"):
            mrpack.archive(pack)
