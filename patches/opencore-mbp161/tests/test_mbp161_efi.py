"""Unit tests for opencore-mbp161 exclusive dgpu / igpu OpenCore EFI configuration."""
from pathlib import Path
import plistlib
import sys
import tempfile
import unittest

PATCH = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PATCH / "src"))
import mbp161_efi  # noqa: E402


class Mbp161EfiGpuModeTest(unittest.TestCase):
    def _make_fixture_esp(self, root: Path) -> Path:
        esp = root / "esp"
        for kname in ("Lilu.kext", "CryptexFixup.kext", "AMFIPass.kext"):
            info = esp / "EFI/OC/Kexts" / kname / "Contents/Info.plist"
            info.parent.mkdir(parents=True, exist_ok=True)
            info.write_bytes(plistlib.dumps({"CFBundleIdentifier": f"org.test.{kname}"}))
        cfg = {
            "Kernel": {"Add": [{"BundlePath": "Lilu.kext", "Enabled": True}], "Block": [], "Quirks": {}},
            "Misc": {"Boot": {}, "Debug": {}},
            "NVRAM": {"Add": {mbp161_efi.NV_APPLE_GUID: {"boot-args": "-v"}}, "Delete": {}},
            "DeviceProperties": {"Add": {}, "Delete": {}},
        }
        cfg_p = esp / "EFI/OC/config.plist"
        cfg_p.write_bytes(plistlib.dumps(cfg))
        return esp

    def test_dgpu_and_igpu_modes_are_idempotent(self):
        with tempfile.TemporaryDirectory(prefix="mbp161-efi-test-") as td:
            root = Path(td)
            esp = self._make_fixture_esp(root)
            oclp_dummy = root / "oclp"
            oclp_dummy.mkdir()

            mbp161_efi.apply(esp, oclp_dummy, gpu_mode="dgpu")
            cfg_dgpu = plistlib.loads((esp / "EFI/OC/config.plist").read_bytes())
            self.assertEqual(cfg_dgpu["NVRAM"]["Add"][mbp161_efi.NV_MUX_GUID]["gpu-power-prefs"], bytes.fromhex("00000000"))
            self.assertEqual(cfg_dgpu["NVRAM"]["Add"][mbp161_efi.NV_APPLE_GUID]["gpu-policy"], bytes.fromhex("01"))
            self.assertNotIn(mbp161_efi.DGPU_PCI_PATH, cfg_dgpu["DeviceProperties"]["Add"])
            self.assertEqual([b["Identifier"] for b in cfg_dgpu["Kernel"]["Block"]], [])

            mbp161_efi.apply(esp, oclp_dummy, gpu_mode="igpu")
            cfg_igpu = plistlib.loads((esp / "EFI/OC/config.plist").read_bytes())
            self.assertEqual(cfg_igpu["NVRAM"]["Add"][mbp161_efi.NV_MUX_GUID]["gpu-power-prefs"], bytes.fromhex("01000000"))
            self.assertEqual(cfg_igpu["NVRAM"]["Add"][mbp161_efi.NV_APPLE_GUID]["gpu-policy"], bytes.fromhex("00"))
            self.assertEqual(cfg_igpu["DeviceProperties"]["Add"][mbp161_efi.DGPU_PCI_PATH]["class-code"], bytes.fromhex("FFFFFFFF"))
            self.assertEqual(cfg_igpu["DeviceProperties"]["Add"][mbp161_efi.DGPU_HDA_PCI_PATH]["device-id"], bytes.fromhex("FFFF0000"))
            self.assertEqual([b["Identifier"] for b in cfg_igpu["Kernel"]["Block"]], ["com.apple.driver.AppleMuxControl2"])

            mbp161_efi.apply(esp, oclp_dummy, gpu_mode="dgpu")
            cfg_back = plistlib.loads((esp / "EFI/OC/config.plist").read_bytes())
            self.assertNotIn(mbp161_efi.DGPU_PCI_PATH, cfg_back["DeviceProperties"]["Add"])
            self.assertNotIn(mbp161_efi.DGPU_HDA_PCI_PATH, cfg_back["DeviceProperties"]["Add"])
            self.assertEqual([b["Identifier"] for b in cfg_back["Kernel"]["Block"]], [])

    def test_installer_interactive_and_non_tty_gpu_prompt(self):
        import types
        sys.path.insert(0, str(PATCH.parents[1] / "tools/hao/src"))
        import installer  # noqa: E402

        class FakeNonTtyConsole:
            def __init__(self):
                self.events = []
            def ask(self, prompt):
                raise EOFError
            def print(self, *args, **kwargs):
                pass
            def event(self, name, **kwargs):
                self.events.append((name, kwargs))

        a_default = types.SimpleNamespace(model="MacBookPro16,1", gpu=None, confirm=None)
        self.assertEqual(installer.ask_gpu_mode(a_default, FakeNonTtyConsole()), "dgpu")
        self.assertEqual(a_default.gpu, "dgpu")

        class FakeInteractiveConsole(FakeNonTtyConsole):
            interactive_gpu = True
            def ask(self, prompt):
                return "2"

        a_pick = types.SimpleNamespace(model="MacBookPro16,1", gpu=None, confirm=None)
        self.assertEqual(installer.ask_gpu_mode(a_pick, FakeInteractiveConsole()), "igpu")
        self.assertEqual(a_pick.gpu, "igpu")


if __name__ == "__main__":
    unittest.main()
