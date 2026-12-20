"""Checks for release inputs and checksums."""

import hashlib
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from tools import release


class ReleaseTests(unittest.TestCase):
    def test_versions(self):
        self.assertEqual(release.version("v1.0.13"), "v1.0.13")
        for tag in ("v1", "v1.02.3", "1.2.3", "v1.2.3-rc", "v1.2.3\n", "../x", "--help"):
            with self.subTest(tag=tag), self.assertRaises(ValueError):
                release.version(tag)

    def test_notes_include_both_checksums(self):
        with tempfile.TemporaryDirectory() as folder:
            with patch("sys.argv", ["release.py", "v0.2.0", "--out", folder]), \
                    patch("tools.release.archive", return_value=b"abc"), \
                    patch("tools.release.verify", return_value="f" * 64), patch("builtins.print"):
                release.main()
            out = Path(folder)
            name = "gslx680-a4-v0.2.0.tar.gz"
            self.assertEqual((out / name).read_bytes(), b"abc")
            notes = (out / "notes.md").read_text()
            self.assertIn(name, notes)
            self.assertIn(hashlib.sha256(b"abc").hexdigest(), notes)
            self.assertIn("f" * 64, notes)
            self.assertEqual({path.name for path in out.iterdir()}, {name, "notes.md"})
