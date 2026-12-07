"""Unit tests for golden-gate-bk-touch-stub Mach-O chaining onto windowserver_filter.dylib."""
import importlib.util
import json
import os
from pathlib import Path
import unittest

PATCH = Path(__file__).resolve().parents[1]
PATCH_JSON = json.loads((PATCH / "patch.json").read_text())
SPEC = json.loads((PATCH / "edits/windowserver-filter.json").read_text())


def load_adder():
    spec = importlib.util.spec_from_file_location("bk_add_load_dylib", PATCH / "src/add_load_dylib.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class Declaration(unittest.TestCase):
    def test_targets_windowserver_filter_dylib(self):
        paths = {f["path"]: f for f in PATCH_JSON["files"]}
        self.assertIn("usr/lib/windowserver_filter.dylib", paths)
        self.assertNotIn("usr/lib/dss_shim.dylib", paths)
        self.assertEqual(paths["usr/lib/windowserver_filter.dylib"]["edits"], "edits/windowserver-filter.json")
        self.assertEqual(SPEC["path"], "usr/lib/windowserver_filter.dylib")
        self.assertEqual(SPEC["edits"][0]["args"]["path"], "/usr/lib/libbk_touch_stub.dylib")
        hook = (PATCH / "src/kc-hook.sh").read_text()
        self.assertIn("usr/lib/windowserver_filter.dylib", hook)
        self.assertNotIn("usr/lib/dss_shim.dylib", hook)

    def test_real_windowserver_filter_shim_chains_and_is_idempotent(self):
        wsf_env = os.environ.get("WINDOWSERVER_FILTER_SHIM")
        if not wsf_env or not Path(wsf_env).is_file():
            self.skipTest("set WINDOWSERVER_FILTER_SHIM to staged windowserver_filter_shim")
        adder = load_adder()
        raw = Path(wsf_env).read_bytes()
        once = adder.add(raw, "/usr/lib/libbk_touch_stub.dylib")
        self.assertIn(b"/usr/lib/libbk_touch_stub.dylib", once)
        twice = adder.add(once, "/usr/lib/libbk_touch_stub.dylib")
        self.assertEqual(once, twice)


if __name__ == "__main__":
    unittest.main()
