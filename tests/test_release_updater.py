from __future__ import annotations

import hashlib
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts.release_assets import release_asset_names
from scripts.verify_embedded_updater import prepare
from src import dport_release_updater as updater


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class ReleasePolicyTests(unittest.TestCase):
    def test_bridge_and_future_assets(self):
        self.assertEqual(release_asset_names("v7.0.3"), [
            "DPort-7.0.3.exe", "DPort-7.0.3.exe.sha256",
            "DPort-Updater.exe", "DPort-Updater.exe.sha256",
        ])
        self.assertEqual(release_asset_names("7.0.4"),
                         ["DPort-7.0.4.exe", "DPort-7.0.4.exe.sha256"])
        self.assertEqual(len(release_asset_names("7.0.2")), 4)
        self.assertEqual(len(release_asset_names("7.1.0")), 2)
        self.assertEqual(len(release_asset_names("8.0.0")), 2)
        with self.assertRaises(ValueError):
            release_asset_names("7.0.4-beta")

    def test_detect_two_asset_and_legacy_releases(self):
        for version in ("7.0.3", "7.0.4"):
            names = release_asset_names(version)
            release = {
                "tag_name": f"v{version}",
                "html_url": "https://github.com/DickyR15/DPort/releases",
                "assets": [{"name": n, "browser_download_url": f"https://example.invalid/{n}"}
                           for n in names],
            }
            with patch.object(updater, "_get_latest_stable_release", return_value=release):
                self.assertEqual(updater._get_update_candidate("7.0.2")[0], version)
                self.assertIsNone(updater._get_update_candidate(version))
                release["assets"] = [a for a in release["assets"]
                                     if a["name"] != f"DPort-{version}.exe.sha256"]
                self.assertIsNone(updater._get_update_candidate("7.0.2"))


class EmbeddedUpdaterTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        self.bundle = self.root / "_MEI-test"
        (self.bundle / "dport_updater").mkdir(parents=True)
        self.embedded = self.bundle / "dport_updater" / "DPort-Updater.exe"
        self.embedded.write_bytes(b"MZ bundled helper fixture")
        prepare(self.embedded)
        self.current = self.root / f"DPort-{updater.VERSION}.exe"
        self.current.write_bytes(b"MZ running application fixture")
        self.package = b"MZ next application fixture"
        self.url = "https://example.invalid/DPort-7.0.4.exe"
        self.state = {
            "state": "update_available", "latest_version": "7.0.4",
            "latest_url": self.url, "release_url": "https://example.invalid/release",
        }

    def run_request(self, *, bad_main=False):
        urls = []
        def fake_download(url, destination):
            urls.append(url)
            if url == self.url:
                destination.write_bytes(self.package)
            elif url == self.url + ".sha256":
                destination.write_text("0" * 64 if bad_main else sha(self.package), encoding="ascii")
            else:
                raise AssertionError(f"Unexpected remote download: {url}")

        with patch.object(updater.sys, "frozen", True, create=True), \
             patch.object(updater.sys, "_MEIPASS", str(self.bundle), create=True), \
             patch.object(updater.sys, "executable", str(self.current)), \
             patch.dict(updater.os.environ, {"WINDIR": str(self.root)}), \
             patch.object(updater, "check_now", return_value=self.state), \
             patch.object(updater, "_set_state"), \
             patch.object(updater, "_download", side_effect=fake_download), \
             patch.object(updater.subprocess, "Popen") as popen:
            result = updater.request_update()
            calls = list(popen.call_args_list)
        return result, urls, calls

    def test_only_two_downloads_and_verified_detached_helper(self):
        result, urls, calls = self.run_request()
        self.assertTrue(result["ok"], result)
        self.assertEqual(urls, [self.url, self.url + ".sha256"])
        self.assertEqual(len(calls), 1)
        args = calls[0].args[0]
        staged = self.root / "Temp" / ".dport-update" / "DPort-Updater.exe"
        self.assertEqual(Path(args[0]), staged)
        self.assertEqual(staged.read_bytes(), self.embedded.read_bytes())
        self.assertEqual(args[args.index("--target") + 1], str(self.current))
        self.assertEqual(calls[0].kwargs["env"]["PYINSTALLER_RESET_ENVIRONMENT"], "1")
        self.assertTrue(self.current.exists())

    def test_tampered_helper_does_not_start(self):
        self.embedded.write_bytes(b"MZ tampered")
        result, _, calls = self.run_request()
        self.assertFalse(result["ok"])
        self.assertIn("SHA-256", result["message"])
        self.assertFalse(calls)
        self.assertTrue(self.current.exists())

    def test_missing_embedded_checksum_does_not_start(self):
        self.embedded.with_name("DPort-Updater.exe.sha256").unlink()
        result, _, calls = self.run_request()
        self.assertFalse(result["ok"])
        self.assertFalse(calls)

    def test_invalid_main_checksum_does_not_start(self):
        result, _, calls = self.run_request(bad_main=True)
        self.assertFalse(result["ok"])
        self.assertFalse(calls)
        self.assertTrue(self.current.exists())


if __name__ == "__main__":
    unittest.main()
