import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / ".github/scripts"))
import refresh_standalone as refresh


class RefreshTests(unittest.TestCase):
    def test_untagged_sha_then_stable_tag(self):
        with tempfile.TemporaryDirectory() as d:
            repo = Path(d)
            def git(*args):
                return subprocess.check_output(["git", "-C", d, *args], text=True).strip()
            git("init", "-q")
            git("-c", "user.name=test", "-c", "user.email=test@example.org", "commit", "--allow-empty", "-qm", "fixture")
            sha = git("rev-parse", "HEAD")
            self.assertEqual(refresh.resolve_revision(repo, "HEAD"), (sha, "HEAD"))
            for tag in ["v1.2", "v1.10", "v2.0-rc1"]:
                git("tag", tag)
            self.assertEqual(refresh.resolve_revision(repo, "HEAD"), (sha, "v1.10"))

    def test_retry_and_failure_preserve_snapshot(self):
        with tempfile.TemporaryDirectory() as d:
            catalog, results = Path(d) / "catalog", Path(d) / "results"
            refresh.write(catalog / "attempts.json", {})
            entry = {"name": "demo", "repo": "upstream"}
            result = {"name": "demo", "source": "upstream", "revision": "a" * 40}
            path = results / "demo.json"
            refresh.write(path, result)
            refresh.publish([entry], results, catalog)
            refresh.write(path, dict(result, introspected_at="later"))
            refresh.publish([entry], results, catalog)
            refresh.write(path, {"detail": "setup failed"})
            refresh.publish([entry], results, catalog)
            snapshots = list((catalog / "demo").glob("*.json"))
            self.assertEqual([json.loads(p.read_text()) for p in snapshots], [result])
            self.assertEqual(json.loads((catalog / "attempts.json").read_text())["demo"]["detail"], "setup failed")
