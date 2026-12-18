"""Checks for release inputs and the optional Biblionaut PR."""

from pathlib import Path
import tempfile
import unittest

from release import version
from update_reader import update


class ReleaseTests(unittest.TestCase):
    def test_versions(self):
        self.assertEqual(version("v1.0.13"), "v1.0.13")
        for tag in ("v1", "v1.02.3", "1.2.3", "v1.2.3-rc", "v1.2.3\n", "../x", "--help"):
            with self.subTest(tag=tag), self.assertRaises(ValueError):
                version(tag)

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.pin = self.root / "app/firmware/gslx680.cmake"
        self.docs = self.root / "docs/eegoreada4.md"
        self.third = self.root / "THIRD_PARTY.md"
        self.pin.parent.mkdir(parents=True)
        self.docs.parent.mkdir()
        self.pin.write_text('set(gsl_version "v0.1.9")\n'
                            f'bn_download("url" "{"0" * 64}" gsl_archive)\n'
                            f'if(NOT gsl_hash STREQUAL "{"1" * 64}")\n')
        url = "https://github.com/chromanaut/gslx680-lab/releases/tag/v0.1.9"
        self.docs.write_text(f"gslx680-a4-v0.1.9.tar.gz [gslx680-lab v0.1.9]({url})")
        self.third.write_text(f"[The program v0.1.9]({url}) (experiment 32, commit `6a5b67e`)")

    def test_two_successive_upgrades(self):
        for tag in ("v0.1.10", "v0.2.0"):
            update(self.root, tag, "a" * 64, "b" * 64)
            self.assertIn(f'"{tag}"', self.pin.read_text())
            self.assertIn(f'"{"a" * 64}" gsl_archive', self.pin.read_text())
            self.assertIn(f'gsl_hash STREQUAL "{"b" * 64}"', self.pin.read_text())
            self.assertIn(f"gslx680-a4-{tag}.tar.gz", self.docs.read_text())
            self.assertIn(f"/tag/{tag})", self.third.read_text())
            self.assertNotIn("6a5b67e", self.third.read_text())

    def test_refuse_downgrade_reuse_or_bad_digest(self):
        for tag, digest in [("v0.1.8", "a" * 64), ("v0.1.9", "a" * 64), ("v0.2.0", "bad")]:
            with self.subTest(tag=tag), self.assertRaises(ValueError):
                update(self.root, tag, digest, "b" * 64)

    def test_document_drift_leaves_every_file_untouched(self):
        self.third.write_text("new format")
        original = [path.read_bytes() for path in (self.pin, self.docs, self.third)]
        with self.assertRaises(ValueError):
            update(self.root, "v0.2.0", "a" * 64, "b" * 64)
        self.assertEqual(original, [path.read_bytes() for path in (self.pin, self.docs, self.third)])
