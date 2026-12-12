import json
import unittest
from pathlib import Path

import gitam_app


class TestGitamCli(unittest.TestCase):
    def test_sanitize_filename_removes_illegal_chars(self):
        self.assertEqual(gitam_app.sanitize_filename('CS101: Intro/AI*?"<>|'), "CS101 IntroAI")
        self.assertEqual(gitam_app.sanitize_filename("  Unit 1 Notes  "), "Unit 1 Notes")

    def test_resolve_command_exact_and_fuzzy(self):
        self.assertEqual(gitam_app.resolve_command("attendance"), "attendance")
        self.assertEqual(gitam_app.resolve_command("attndnc"), "attendance")
        self.assertEqual(gitam_app.resolve_command("dowload"), "download")
        self.assertEqual(gitam_app.resolve_command("q"), "exit")
        self.assertEqual(gitam_app.resolve_command("unknowncmdxyz"), "unknowncmdxyz")

    def test_portal_routes_are_https_gitam(self):
        for route, url in gitam_app.PORTAL_ROUTES.items():
            self.assertTrue(url.startswith("https://gstudent.gitam.edu/"), f"Bad URL for {route}: {url}")

    def test_portable_extension_paths_exist(self):
        ext_dir = Path(gitam_app.GITAM_EXT)
        self.assertTrue(ext_dir.is_dir(), f"Missing extension dir: {ext_dir}")
        manifest = ext_dir / "manifest.json"
        self.assertTrue(manifest.is_file(), "Missing extension/manifest.json")
        data = json.loads(manifest.read_text(encoding="utf-8"))
        self.assertEqual(data.get("manifest_version"), 3)


if __name__ == "__main__":
    unittest.main()
