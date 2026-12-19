"""Offline unit tests for branch-heartbeat validate helpers. Stdlib unittest only.

Run: python -m unittest discover -s scripts/tests
"""
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[2] / ".github" / "scripts" / "branch-heartbeat.py"
_spec = importlib.util.spec_from_file_location("branch_heartbeat", SCRIPT)
assert _spec is not None and _spec.loader is not None
hb = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(hb)


class ValidateConfigTests(unittest.TestCase):
    def _config(self, text):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        path = Path(tmp.name) / "branch-heartbeat.json"
        path.write_text(text)
        return path

    def test_valid_config_passes(self):
        path = self._config('{"version":1,"rootDirectory":"."}')
        self.assertEqual(hb.validate_config(path), "")

    def test_wrong_version_rejected(self):
        path = self._config('{"version":2,"rootDirectory":"."}')
        with self.assertRaises(ValueError):
            hb.validate_config(path)

    def test_traversal_root_rejected(self):
        path = self._config('{"version":1,"rootDirectory":"../web"}')
        with self.assertRaises(ValueError):
            hb.validate_config(path)


class ValidateVercelTests(unittest.TestCase):
    def _vercel(self, config):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        path = Path(tmp.name) / "vercel.json"
        path.write_text(json.dumps(config))
        return path

    def test_explicit_false_passes(self):
        path = self._vercel({
            "rewrites": [{"source": "/", "destination": "/web/index.html"}],
            "git": {"deploymentEnabled": {"automation/heartbeat": False}},
        })
        hb.validate_vercel(path)

    def test_wildcard_deployment_rejected(self):
        path = self._vercel({
            "git": {"deploymentEnabled": {"*": True, "automation/heartbeat": False}},
        })
        with self.assertRaises(ValueError):
            hb.validate_vercel(path)

    def test_missing_heartbeat_exclusion_rejected(self):
        path = self._vercel({"git": {"deploymentEnabled": {"other-branch": False}}})
        with self.assertRaises(ValueError):
            hb.validate_vercel(path)


if __name__ == "__main__":
    unittest.main()
