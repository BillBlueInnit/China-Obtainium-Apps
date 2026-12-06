from copy import deepcopy
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from catalog import CATEGORIES, ROOT, import_payload, json_text, load_catalog, read_json, validate_import
from merge import files_to_generate


class CatalogTests(unittest.TestCase):
    def setUp(self):
        self.record = next(app for app in load_catalog() if app["status"] == "verified" and app["source_type"] == "vivo")

    def test_checked_in_export_matches_reviewed_catalog(self):
        catalog = load_catalog()
        for path, content in files_to_generate(ROOT, catalog).items():
            self.assertEqual(path.read_bytes(), content.encode("utf-8"), path.name)

    def test_export_separates_catalog_metadata_from_obtainium_fields(self):
        pending = deepcopy(self.record)
        pending["status"] = "pending"
        payload = import_payload([self.record, pending])
        validate_import(payload)
        (app,) = payload["apps"]
        self.assertEqual(app["id"], self.record["package"])
        self.assertNotIn("verification", app)
        self.assertNotIn("installedVersion", app)
        self.assertEqual(json.loads(app["apkUrls"]), [])
        self.assertEqual(json.loads(app["additionalSettings"])["allowedSigningCertHashes"].splitlines(),
                         self.record["verification"]["certificates"])

    def test_export_rejects_object_settings_duplicate_ids_and_extra_fields(self):
        for case in ("object settings", "duplicate", "extra field", "empty export"):
            with self.subTest(case=case):
                payload = import_payload([self.record])
                app = payload["apps"][0]
                if case == "object settings":
                    app["additionalSettings"] = json.loads(app["additionalSettings"])
                elif case == "duplicate":
                    payload["apps"].append(app)
                elif case == "extra field":
                    app["verification"] = self.record["verification"]
                else:
                    payload["apps"].clear()
                with self.assertRaises(ValueError):
                    validate_import(payload)

    def test_game_export_rejects_store_distribution(self):
        payload = import_payload([self.record])
        payload["apps"][0]["categories"] = [CATEGORIES["games"]]
        with self.assertRaisesRegex(ValueError, "official-server"):
            validate_import(payload)

    def test_catalog_rejects_duplicate_package_across_categories(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "apps").mkdir()
            first, second = [key for key in CATEGORIES if key != "games"][:2]
            duplicate = self.record | {"category": second, "name": "Other name", "source_url": self.record["source_url"] + "0"}
            records = {first: [self.record | {"category": first}], second: [duplicate]}
            for category in CATEGORIES:
                (root / "apps" / f"{category}.json").write_text(json_text(records.get(category, [])), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "Duplicate package"):
                load_catalog(root)

    def test_json_rejects_duplicate_keys_and_non_json_constants(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "input.json"
            for text in ('{"id":1,"id":2}', '{"id":NaN}'):
                path.write_text(text, encoding="utf-8")
                with self.assertRaises(ValueError):
                    read_json(path)
