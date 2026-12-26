"""Unit tests for golden-gate-mbp161-desktop-defaults."""
import os
from pathlib import Path
import plistlib
import subprocess
import tempfile
import unittest

PATCH = Path(__file__).resolve().parents[1]


class DesktopDefaultsTest(unittest.TestCase):
    def test_launchd_plists_and_inline_model_resolver(self):
        gpu_pl = plistlib.loads((PATCH / "src/local.hao.mbp161-gpuswitch.plist").read_bytes())
        self.assertEqual(gpu_pl["Label"], "local.hao.mbp161-gpuswitch")
        cmd = gpu_pl["ProgramArguments"][2]
        self.assertIn("/Library/Preferences/com.apple.PowerManagement.plist", cmd)
        self.assertNotIn("SystemConfiguration/com.apple.PowerManagement.plist", cmd)
        self.assertIn("IGAccelSurface", cmd)
        self.assertIn("_NSSolariumEnabled", cmd)

        abt_pl = plistlib.loads((PATCH / "src/local.hao.about-mac-model.plist").read_bytes())
        self.assertEqual(abt_pl["Label"], "local.hao.about-mac-model")
        code = abt_pl["ProgramArguments"][3]
        self.assertIn("_hao_fix_wallpaper_index", code)
        self.assertIn("_hao_seed_user_lockscreen_defaults", code)
        head_code = code.split("if __name__ ==")[0]
        ns = {}
        exec(compile(head_code, "<about_mac_model>", "exec"), ns)
        self.assertEqual(ns["resolve_name"]("MacBookPro16,1", "Intel(R) Core(TM) i9-9980HK"), "MacBook Pro (16-inch, 2019)")

    def test_apply_sh_stages_dgpu_and_igpu_modes(self):
        for mode, want_sw in (("dgpu", 1), ("igpu", 0)):
            with tempfile.TemporaryDirectory(prefix=f"mbp161-dd-{mode}-") as td:
                dat_d = Path(td) / "data"
                dat_d.mkdir()
                env = dict(os.environ, DATA=str(dat_d), HAO_GPU_MODE=mode)
                if os.geteuid() != 0:
                    env["HAO_TEST_NONROOT"] = "1"
                subprocess.run(["sh", str(PATCH / "apply.sh"), str(dat_d)], env=env, check=True)
                for rel in (
                    "Library/Preferences/com.apple.loginwindow.plist",
                    "Library/Preferences/com.apple.SecurityAgent.plist",
                    "private/var/root/Library/Preferences/com.apple.loginwindow.plist",
                    "private/var/root/Library/Preferences/com.apple.SecurityAgent.plist",
                ):
                    pl = plistlib.loads((dat_d / rel).read_bytes())
                    self.assertIs(pl["_NSSolariumEnabled"], False)
                    self.assertIs(pl["NSSolariumEnabled"], False)
                pm = plistlib.loads((dat_d / "Library/Preferences/com.apple.PowerManagement.plist").read_bytes())
                self.assertEqual(pm["AC Power"]["GPUSwitch"], want_sw)
                self.assertEqual(pm["Battery Power"]["GPUSwitch"], want_sw)


if __name__ == "__main__":
    unittest.main()
