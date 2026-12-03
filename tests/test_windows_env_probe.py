"""Black-box tests for scripts/windows_env_probe.py (offline, stdlib only)."""
import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "windows_env_probe.py"


def load_module():
    spec = importlib.util.spec_from_file_location("windows_env_probe", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class ProbeTests(unittest.TestCase):
    def setUp(self):
        self.module = load_module()
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def make_dirs(self):
        dirs = {}
        for name in (".elan", ".cache", ".state", ".ghconfig", ".tmp"):
            path = self.root / name
            path.mkdir()
            dirs[name] = path
        return dirs

    def env_for(self, dirs):
        return {
            "USERPROFILE": str(self.root),
            "ELAN_HOME": str(dirs[".elan"]),
            "XDG_CACHE_HOME": str(dirs[".cache"]),
            "XDG_STATE_HOME": str(dirs[".state"]),
            "GH_CONFIG_DIR": str(dirs[".ghconfig"]),
            "TEMP": str(dirs[".tmp"]),
            "TMP": str(dirs[".tmp"]),
        }

    def test_all_good(self):
        dirs = self.make_dirs()
        report = self.module.probe(env=self.env_for(dirs),
                                   which=lambda name: "C:/tools/" + name,
                                   home=self.root, encoding="UTF-8")
        self.assertTrue(report["ok"])
        self.assertEqual(report["suggested_exports"], [])
        self.assertEqual({c["id"] for c in report["checks"]},
                         {"lake", "git", "elan_home", "cache_home", "state_home",
                          "gh_config", "temp", "encoding"})

    def test_missing_lake_is_reported(self):
        dirs = self.make_dirs()
        report = self.module.probe(env=self.env_for(dirs),
                                   which=lambda name: None if name == "lake" else "C:/tools/" + name,
                                   home=self.root, encoding="UTF-8")
        self.assertFalse(report["ok"])
        lake = [c for c in report["checks"] if c["id"] == "lake"][0]
        self.assertFalse(lake["ok"])
        self.assertIn("PATH", lake["fix"])
        self.assertTrue(any("ELAN_HOME" in fix for fix in report["suggested_exports"]))

    def test_missing_temp_directory_is_reported(self):
        dirs = self.make_dirs()
        env = self.env_for(dirs)
        env["TEMP"] = str(self.root / "does-not-exist")
        env["TMP"] = env["TEMP"]
        report = self.module.probe(env=env, which=lambda name: "C:/tools/" + name,
                                   home=self.root, encoding="UTF-8")
        temp = [c for c in report["checks"] if c["id"] == "temp"][0]
        self.assertFalse(temp["ok"])
        self.assertIn("does not exist", temp["detail"])

    def test_non_utf8_encoding_is_reported(self):
        dirs = self.make_dirs()
        report = self.module.probe(env=self.env_for(dirs),
                                   which=lambda name: "C:/tools/" + name,
                                   home=self.root, encoding="cp936")
        enc = [c for c in report["checks"] if c["id"] == "encoding"][0]
        self.assertFalse(enc["ok"])
        self.assertIn("encoding", enc["fix"])

    def test_cli_emits_json_and_exit_code(self):
        result = subprocess.run([sys.executable, str(SCRIPT), "--quiet"],
                                capture_output=True, text=True, encoding="utf-8")
        self.assertIn(result.returncode, (0, 1))
        self.assertIn("windows_env_probe:", result.stdout)

    def test_cli_json_mode(self):
        result = subprocess.run([sys.executable, str(SCRIPT)],
                                capture_output=True, text=True, encoding="utf-8")
        report = json.loads(result.stdout)
        self.assertIn("checks", report)
        self.assertIn("suggested_exports", report)
        self.assertEqual(result.returncode, 0 if report["ok"] else 1)


if __name__ == "__main__":
    unittest.main()
