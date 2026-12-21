"""Checks for release inputs and checksums."""

import hashlib
import io
from pathlib import Path
import re
import tarfile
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

    def test_live_program_sources(self):
        self.assertEqual(release.PROGRAM, "combined")
        self.assertEqual(release.PAGES, 22)
        # Follow all includes, including conditional ones. No replay entry
        # points, captured data or generated program belong in the asset.
        sources = set()
        pending = ["combined.s"]
        while pending:
            name = pending.pop()
            if name not in sources:
                sources.add(name)
                text = (Path("firmware") / name).read_text()
                pending.extend(re.findall(r'^\s*\.include "([^"]+)"', text, re.MULTILINE))
        tag = "v0.2.0"
        prefix = f"gslx680-a4-{tag}/"
        expected = [prefix + "LICENSE", *(prefix + "firmware/" + name for name in sources)]
        with tarfile.open(fileobj=io.BytesIO(release.archive(tag)), mode="r:gz") as tar:
            self.assertCountEqual([m.name for m in tar if not m.isdir()], expected)

    def test_notes_include_both_checksums(self):
        with tempfile.TemporaryDirectory() as folder:
            with patch("sys.argv", ["release.py", "v0.2.1", "--out", folder]), \
                    patch("tools.release.archive", return_value=b"abc"), \
                    patch("tools.release.verify", return_value="f" * 64), patch("builtins.print"):
                release.main()
            out = Path(folder)
            name = "gslx680-a4-v0.2.1.tar.gz"
            self.assertEqual((out / name).read_bytes(), b"abc")
            notes = (out / "notes.md").read_text()
            self.assertIn(name, notes)
            for detail in ("v0.1.0", "firmware/combined.s", "22 numbered pages", "2,838 bytes",
                           "0x47534C47", "24 bytes", "0x80", "multi-touch-report",
                           "v0.2.0", "window zero", "startup-register-window"):
                self.assertIn(detail, notes)
            self.assertIn(hashlib.sha256(b"abc").hexdigest(), notes)
            self.assertIn("f" * 64, notes)
            self.assertEqual({path.name for path in out.iterdir()}, {name, "notes.md"})
