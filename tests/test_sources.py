from http.client import HTTPMessage
from io import BytesIO
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch
from urllib.error import HTTPError, URLError

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from catalog import load_catalog
from check_sources import check_app, main
from sources import (
    OPPO_COMMUNITY_APK, OPPO_COMMUNITY_PACKAGE, VIVO_WEBSITE_API, VIVO_WEBSITE_PACKAGE,
    RangeFile, check_direct_apk, check_vivo_website, vivo_download_urls,
)


class Response(BytesIO):
    def __init__(self, status, data, headers):
        super().__init__(data)
        self.status = status
        self.headers = headers


class SourceTests(unittest.TestCase):
    def setUp(self):
        self.record = next(app for app in load_catalog() if app["status"] == "verified")

    @patch("check_sources.sleep")
    def test_temporary_network_retry_preserves_verification(self, sleep):
        proof = self.record["verification"]
        metadata = {key: proof[key] for key in ("version", "version_code", "certificates")}
        with patch.dict("check_sources.SOURCE_CHECKS", {self.record["source_type"]: Mock(side_effect=[URLError("timeout"), metadata])}):
            result = check_app(self.record, timeout=2, attempts=3)
        self.assertEqual(result["result"], "ok")
        self.assertEqual(result["attempts"], 2)
        self.assertEqual(result["last_verified"], proof["date"])
        sleep.assert_called_once()

    def test_missing_source_and_signing_change_are_reported_without_mutation(self):
        kind = self.record["source_type"]
        for mock in (Mock(side_effect=HTTPError("https://example.org", 404, "Not found", {}, None)),
                     Mock(return_value={"certificates": ["0" * 64]})):
            with patch.dict("check_sources.SOURCE_CHECKS", {kind: mock}):
                result = check_app(self.record, timeout=2, attempts=3)
            self.assertEqual(result["result"], "source_error")
            self.assertEqual(result["catalog_status"], "verified")
            self.assertEqual(self.record["status"], "verified")
            mock.assert_called_once()

    def test_pending_application_is_not_probed(self):
        pending = self.record | {"status": "pending", "verification": None}
        self.assertEqual(check_app(pending, timeout=2, attempts=3)["result"], "not_published")

    def test_range_rejects_server_ignoring_range(self):
        with patch("sources.request", return_value=Response(200, b"PK\x03\x04", {})):
            with self.assertRaisesRegex(ValueError, "range request"):
                RangeFile("https://example.org/file.apk", timeout=2)

    def test_vivo_redirect_allows_its_cdn_and_rejects_unrelated_hosts(self):
        good = "http://apkwificdn1-v6dl.vivo.com.cn/appstore/app.apk"
        for location in (good, "https://apkwificdn1-v6dl.vivo.com.cn.example.org/appstore/app.apk"):
            headers = HTTPMessage()
            headers["Location"] = location
            with patch("sources.request", side_effect=HTTPError("https://appstore.vivo.com.cn", 302, "Redirect", headers, None)):
                if location == good:
                    self.assertEqual(vivo_download_urls("40413", timeout=2), (good, "https" + good[4:]))
                else:
                    with self.assertRaisesRegex(ValueError, "Unexpected vivo APK CDN redirect"):
                        vivo_download_urls("40413", timeout=2)

    @patch("sources.inspect_https_download")
    def test_vivo_website_rejects_preinstalled_channel(self, inspect):
        app = {"source_url": VIVO_WEBSITE_API, "package": VIVO_WEBSITE_PACKAGE}
        with patch("sources.read_detail", return_value={"code": 0, "data": {"affirmVivo": True}}):
            with self.assertRaisesRegex(ValueError, "non-vivo Android distribution"):
                check_vivo_website(app, timeout=2)
        inspect.assert_not_called()

    @patch("sources.inspect_https_download")
    def test_oppo_direct_source_is_tied_to_expected_package(self, inspect):
        with self.assertRaisesRegex(ValueError, "Invalid OPPO Community APK source"):
            check_direct_apk({"source_url": OPPO_COMMUNITY_APK, "package": "com.example.other"}, timeout=2)
        inspect.assert_not_called()
        app = {"source_url": OPPO_COMMUNITY_APK, "package": OPPO_COMMUNITY_PACKAGE}
        check_direct_apk(app, timeout=2)
        inspect.assert_called_once_with(OPPO_COMMUNITY_APK, OPPO_COMMUNITY_PACKAGE, 2)

    def test_ci_writes_reports_for_both_network_and_content_errors(self):
        base = {"name": self.record["name"], "last_verified": "2026-12-04", "detail": "Test failure"}
        for state in ("network_error", "source_error"):
            with self.subTest(state=state), TemporaryDirectory() as directory:
                argv = ["check_sources.py", "--output", directory, "--fail-on-source-error"]
                with patch.object(sys, "argv", argv), patch("check_sources.load_catalog", return_value=[self.record]), \
                     patch("check_sources.check_app", return_value=base | {"result": state}), patch("builtins.print"):
                    if state == "source_error":
                        with self.assertRaises(SystemExit) as error:
                            main()
                        self.assertEqual(error.exception.code, 2)
                    else:
                        main()
                report = json.loads((Path(directory) / "sources.json").read_bytes())
                self.assertEqual(report["counts"][state], 1)
                self.assertTrue((Path(directory) / "sources.md").is_file())
