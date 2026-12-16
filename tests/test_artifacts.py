"""Replay the composite's download steps without contacting GitHub."""

from hashlib import sha256
from pathlib import Path
import unittest


class ArtifactTest(unittest.TestCase):
    def test_selected_id_lookup_and_digest(self):
        root = next(path for path in Path(__file__).resolve().parents if (path / ".git").exists())
        action = root / ".github/actions/download-artifact/action.yml"
        if not action.exists() and root != Path(__file__).resolve().parents[1]:
            self.skipTest("Optional Docker action was not copied into the monorepo")
        steps = action.read_text().split("\n    - ")[1:]
        downloads = [step for step in steps if "uses: actions/download-artifact@" in step]
        self.assertEqual(len(downloads), 2)
        self.assertIn("id: first", downloads[0])
        self.assertIn("if: steps.first.outcome == 'failure'", downloads[1])
        self.assertIn("sleep 2", steps[1])
        expected = sha256(b"archive").digest()

        def replay(lookups):
            for step in downloads:
                self.assertIn("name: ${{ inputs.name }}", step)
                selected = 42
                archive = next(lookups).get(selected)
                if archive is not None and (
                    "digest-mismatch: error" not in step or sha256(archive).digest() == expected
                ):
                    return archive
                if "continue-on-error: true" not in step:
                    raise RuntimeError("Download failed")
            self.fail("Last attempt ignored the failure")

        valid = {42: b"archive"}
        self.assertEqual(replay(iter([valid])), b"archive")
        self.assertEqual(replay(iter([{}, valid])), b"archive")
        for missing in ({}, {42: b"corrupt"}):
            with self.assertRaises(RuntimeError):
                replay(iter([missing, missing]))
