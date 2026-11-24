"""Resolver behavior: pin preservation, pruning, refresh, resource packs, datapacks, and blockers."""
from urllib.parse import parse_qs, urlparse

from runemind import DATAPACK, PackError, RESOURCE_PACK, resolve

from . import ProjectTest, placements, versions

class ResolveTest(ProjectTest):
    def version_queries(self):
        """Decoded query parameters of every project version listing requested, by project id."""
        parsed = [urlparse(url) for url in self.net.requests]
        return {
            url.path.split("/")[-2]: {key: values[0] for key, values in parse_qs(url.query).items()}
            for url in parsed if url.path.endswith("/version")
        }

    def jar_downloads(self):
        """File names of every JAR fetched from the fake CDN."""
        return sorted(url.rpartition("/")[2] for url in self.net.requests if url.startswith("https://cdn.test/"))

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

    def test_a_server_only_requirement_of_a_client_mod_is_also_placed_on_the_client(self):
        self.manifest("display", "standalone")
        self.net.release("display", "1.0", requires=["library"], environment="client_only", fabric={"depends": {"library": "*"}})
        self.net.release("library", "1.0", environment="server_only", fabric={})
        self.net.release("standalone", "1.0", environment="server_only")
        document, blockers = self.candidate()
        self.assertFalse(blockers, str(blockers))
        self.assertEqual(placements(document), {"display": (True, False), "library": (True, True), "standalone": (False, True)})
        self.assertEqual(self.jar_downloads(), ["display-1.0.jar", "library-1.0.jar"])

    def test_client_placement_follows_requirements_down_the_chain(self):
        self.manifest("top")
        self.net.release("top", "1.0", requires=["middle"], environment="client_only", fabric={"depends": {"middle": "*"}})
        self.net.release("middle", "1.0", requires=["bottom"], environment="server_only", fabric={"depends": {"bottom": "*"}})
        self.net.release("bottom", "1.0", environment="server_only", fabric={})
        document, blockers = self.candidate()
        self.assertFalse(blockers, str(blockers))
        self.assertEqual(placements(document), {"top": (True, False), "middle": (True, True), "bottom": (True, True)})

    def test_a_dedicated_server_only_requirement_of_a_client_mod_blocks(self):
        self.manifest("display")
        self.net.release("display", "1.0", requires=["host"], environment="client_only")
        self.net.release("host", "1.0", environment="dedicated_server_only")
        _, blockers = self.candidate()
        self.assertIn("display 1.0 needs host 1.0 on the client, but Modrinth marks it dedicated_server_only", str(blockers))
        self.assertFalse(self.jar_downloads())

    def test_a_client_requirement_needs_fabric_to_allow_and_depend_on_it(self):
        self.manifest("display")
        self.net.release("display", "1.0", requires=["hidden", "unlisted"], environment="client_only", fabric={"depends": {"hidden": "*"}})
        self.net.release("hidden", "1.0", environment="server_only", fabric={"environment": "server"})
        self.net.release("unlisted", "1.0", environment="server_only", fabric={})
        _, blockers = self.candidate()
        self.assertIn("display 1.0 needs hidden 1.0 on the client, but its Fabric environment is server", str(blockers))
        self.assertIn("display 1.0 needs unlisted 1.0 on the client, but display does not list unlisted in its Fabric depends", str(blockers))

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

    def test_resource_packs_are_locked_client_only_in_their_own_list(self):
        self.net.release("a", "1.0")
        self.net.release("p", "1.0", project_kind=RESOURCE_PACK)
        self.manifest("a", resourcepacks=["p"])
        document, blockers = self.candidate()
        self.assertFalse(blockers)
        self.assertEqual(versions(document), {"a": "1.0"})
        self.assertEqual(versions(document, "resourcepacks"), {"p": "1.0"})
        (entry,) = document["resourcepacks"]
        self.assertEqual((entry["client"], entry["server"]), (True, False))
        self.assertEqual(entry["file"]["filename"], "p-1.0.zip")

    def test_discovery_sends_each_kinds_loader_and_the_exact_game_version(self):
        self.net.release("a", "1.0")
        self.net.release("p", "1.0", project_kind=RESOURCE_PACK)
        self.net.release("d", "1.0", project_kind=DATAPACK)
        self.manifest("a", resourcepacks=["p"], datapacks=["d"])
        _, blockers = self.candidate()
        self.assertFalse(blockers)
        queries = self.version_queries()
        self.assertEqual(queries["id-p"], {"loaders": '["minecraft"]', "game_versions": '["26.2"]', "include_changelog": "false"})
        self.assertEqual(queries["id-a"], {"loaders": '["fabric"]', "game_versions": '["26.2"]', "include_changelog": "false"})
        self.assertEqual(queries["id-d"], {"loaders": '["datapack"]', "game_versions": '["26.2"]', "include_changelog": "false"})

    def test_resource_pack_discovery_is_stable_only(self):
        self.net.release("a", "1.0")
        self.net.release("p", "1.0-beta", kind="beta", project_kind=RESOURCE_PACK)
        self.manifest("a", resourcepacks=["p"])
        _, blockers = self.candidate()
        self.assertIn("No stable Minecraft 26.2 release: p", str(blockers))

    def test_a_resource_pack_release_must_list_the_exact_minecraft_version(self):
        self.net.release("a", "1.0")
        self.net.release("p", "1.0", project_kind=RESOURCE_PACK, game_versions=("26.1", "26.2.1"))
        for pins in (None, {"p": "p-1.0"}):
            with self.subTest(pins=pins):
                self.manifest("a", resourcepacks=["p"], pins=pins)
                _, blockers = self.candidate()
                self.assertIn("Incompatible release: p 1.0", str(blockers))

    def test_a_pin_for_another_project_blocks(self):
        self.net.release("a", "1.0")
        self.net.release("p", "1.0", project_kind=RESOURCE_PACK)
        self.manifest("a", resourcepacks=["p"], pins={"p": "a-1.0"})
        _, blockers = self.candidate()
        self.assertIn("Incompatible release: p 1.0", str(blockers))

    def test_resource_pack_pins_follow_the_mod_rules(self):
        self.net.release("a", "1.0")
        self.net.release("p", "1.0", project_kind=RESOURCE_PACK)
        self.manifest("a", resourcepacks=["p"])
        base = self.make_lock()
        self.net.release("p", "2.0", project_kind=RESOURCE_PACK, published="2026-02-01")
        document, _ = self.candidate(base)
        self.assertEqual(versions(document, "resourcepacks"), {"p": "1.0"})
        document, _ = self.candidate(base, refresh=True)
        self.assertEqual(versions(document, "resourcepacks"), {"p": "2.0"})
        self.manifest("a", resourcepacks=["p"], pins={"p": "p-1.0"})
        document, blockers = self.candidate(base, refresh=True)
        self.assertFalse(blockers)
        self.assertEqual(versions(document, "resourcepacks"), {"p": "1.0"})

    def test_resource_pack_dependencies_resolve_as_resource_packs(self):
        self.net.release("a", "1.0")
        self.net.release("lib", "2.0", project_kind=RESOURCE_PACK)
        self.net.release("p", "1.0", requires=["lib"], project_kind=RESOURCE_PACK)
        self.manifest("a", resourcepacks=["p"])
        document, blockers = self.candidate()
        self.assertFalse(blockers)
        self.assertEqual(versions(document), {"a": "1.0"})
        self.assertEqual(versions(document, "resourcepacks"), {"p": "1.0", "lib": "2.0"})

    def test_a_pack_requiring_a_mod_blocks_even_when_the_mod_is_selected(self):
        self.net.release("som", "1.0")
        self.net.release("p", "1.0", requires=["som"], project_kind=RESOURCE_PACK)
        self.manifest("som", resourcepacks=["p"])
        _, blockers = self.candidate()
        self.assertIn("p needs som as a resourcepack, but it is a mod", str(blockers))

    def test_a_mod_requiring_a_pack_blocks(self):
        self.net.release("p", "1.0", project_kind=RESOURCE_PACK)
        self.net.release("m", "1.0", requires=["p"])
        self.manifest("m", resourcepacks=["p"])
        _, blockers = self.candidate()
        self.assertIn("m needs p as a mod, but it is a resourcepack", str(blockers))

    def test_a_root_listed_as_the_wrong_kind_blocks(self):
        self.net.release("a", "1.0")
        self.manifest("a", resourcepacks=["a"])
        _, blockers = self.candidate()
        self.assertIn("pack/mods.json needs a as a resourcepack, but it is a mod", str(blockers))

    def test_declared_incompatibilities_apply_across_mods_and_packs(self):
        self.net.release("a", "1.0")
        self.net.release("p", "1.0", project_kind=RESOURCE_PACK, incompatible=["a"])
        self.manifest("a", resourcepacks=["p"])
        _, blockers = self.candidate()
        self.assertIn("Declared incompatibility: p", str(blockers))

    def test_the_primary_zip_is_chosen_whatever_its_file_type(self):
        version = {"files": [
            {"filename": "extra.zip", "primary": False, "file_type": None},
            {"filename": "pack.jar", "primary": False, "file_type": None},
            {"filename": "pack.zip", "primary": True, "file_type": None},
        ]}
        self.assertEqual(resolve.primary_file(RESOURCE_PACK, {"slug": "p"}, version)["filename"], "pack.zip")

    def test_without_a_primary_the_first_eligible_zip_is_chosen(self):
        version = {"files": [
            {"filename": "pack.jar", "primary": True, "file_type": None},
            {"filename": "sources.zip", "primary": False, "file_type": "sources-jar"},
            {"filename": "first.zip", "primary": False, "file_type": None},
            {"filename": "second.zip", "primary": False, "file_type": None},
        ]}
        self.assertEqual(resolve.primary_file(RESOURCE_PACK, {"slug": "p"}, version)["filename"], "first.zip")

    def test_a_pack_release_without_a_zip_blocks(self):
        version = {"files": [{"filename": "pack.jar", "primary": True, "file_type": None}]}
        with self.assertRaisesRegex(PackError, r"No \.zip file: p"):
            resolve.primary_file(RESOURCE_PACK, {"slug": "p"}, version)

    def test_a_datapack_is_locked_server_only_in_its_own_list(self):
        self.net.release("a", "1.0")
        self.net.release("d", "1.0", project_kind=DATAPACK)
        self.manifest("a", datapacks=["d"])
        document, blockers = self.candidate()
        self.assertFalse(blockers)
        self.assertEqual(versions(document), {"a": "1.0"})
        self.assertEqual(versions(document, "datapacks"), {"d": "1.0"})
        (entry,) = document["datapacks"]
        self.assertEqual((entry["client"], entry["server"]), (False, True))
        self.assertEqual(entry["file"]["filename"], "d-1.0.zip")

    def test_a_datapack_needs_pack_mcmeta_at_its_root(self):
        self.net.release("a", "1.0")
        self.net.release("d", "1.0", project_kind=DATAPACK, mcmeta="nested/pack.mcmeta")
        self.manifest("a", datapacks=["d"])
        _, blockers = self.candidate()
        self.assertIn("No pack.mcmeta at the root of d-1.0.zip", str(blockers))

    def test_a_datapack_whose_bytes_differ_from_its_release_hash_blocks(self):
        self.net.release("a", "1.0")
        self.net.release("d", "1.0", project_kind=DATAPACK)
        (published,) = self.net.releases["d"]
        self.net.routes[published["files"][0]["url"]] = b"tampered"
        self.manifest("a", datapacks=["d"])
        _, blockers = self.candidate()
        self.assertIn("Hash/size mismatch: d-1.0.zip", str(blockers))

    def test_a_datapack_root_needs_a_datapack_release(self):
        self.net.release("a", "1.0")
        self.net.project("d", DATAPACK)
        self.manifest("a", datapacks=["d"])
        _, blockers = self.candidate()
        self.assertIn("No stable Datapack 26.2 release: d", str(blockers))

    def test_a_project_needed_as_two_kinds_blocks(self):
        self.net.release("a", "1.0")
        self.manifest("a", datapacks=["a"])
        document, blockers = self.candidate()
        self.assertIn("pack/mods.json needs a in datapacks, but it is already in mods", str(blockers))
        self.assertEqual(versions(document, "datapacks"), {})
