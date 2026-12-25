"""Unit tests for golden-gate-mbp161-desktop-defaults."""
import plistlib
from pathlib import Path
import subprocess
import tempfile
import unittest

PATCH = Path(__file__).resolve().parents[1]


class DesktopDefaultsTest(unittest.TestCase):
    def test_launchd_plists_and_inline_model_resolver(self):
        gpu_pl = plistlib.loads((PATCH / "src/local.hao.mbp161-gpuswitch.plist").read_bytes())
        self.assertEqual(gpu_pl["Label"], "local.hao.mbp161-gpuswitch")
        self.assertIn("pmset -a gpuswitch 2", gpu_pl["ProgramArguments"][2])
        self.assertIn("/private/var/db/.hao-mbp161-gpuswitch", gpu_pl["ProgramArguments"][2])

        abt_pl = plistlib.loads((PATCH / "src/local.hao.about-mac-model.plist").read_bytes())
        self.assertEqual(abt_pl["Label"], "local.hao.about-mac-model")
        code = abt_pl["ProgramArguments"][3]
        ns = {}
        exec(compile(code, "<about_mac_model>", "exec"), ns)
        self.assertEqual(ns["resolve_name"]("MacBookPro16,1", "Intel(R) Core(TM) i9-9980HK"), "MacBook Pro (16-inch, 2019)")
        self.assertEqual(ns["resolve_name"]("MacBookPro8,2", "Intel(R) Core(TM) i7-2635QM"), "MacBook Pro (15-inch, Early 2011)")
        self.assertEqual(ns["resolve_name"]("MacBookPro9,2", "Intel(R) Core(TM) i5-3210M"), "MacBook Pro (13-inch, Mid 2012)")

    def test_apply_sh_stages_both_files(self):
        with tempfile.TemporaryDirectory(prefix="mbp161-dd-test-") as td:
            sys_d = Path(td) / "sys"
            dat_d = Path(td) / "data"
            sys_d.mkdir()
            dat_d.mkdir()
            if not (subprocess.run(["id", "-u"], capture_output=True, text=True).stdout.strip() == "0"):
                return
            subprocess.run(["sh", str(PATCH / "apply.sh"), str(sys_d), str(dat_d)], check=True)
            self.assertTrue((dat_d / "Library/LaunchDaemons/local.hao.mbp161-gpuswitch.plist").is_file())
            self.assertTrue((dat_d / "Library/LaunchAgents/local.hao.about-mac-model.plist").is_file())


if __name__ == "__main__":
    unittest.main()
