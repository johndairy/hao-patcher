"""Unit tests for golden-gate-mbp161-runtime-fixes: edit-engine parity, WindowServer actuator interposition,
3-slice RTLD_GLOBAL MTLCompilerService, x86_64 IGC compiler plugin, and Tahoe IO80211 compat wrapper."""
import hashlib
import json
from pathlib import Path
import runpy
import struct
import subprocess
import sys
import unittest

PATCH = Path(__file__).resolve().parents[1]
TOP = PATCH.parents[1]
sys.path.insert(0, str(TOP / "tools/edit-engine/src"))
sys.path.insert(0, str(TOP / "tools/edit-engine/tests"))
sys.path.insert(0, str(PATCH / "src"))
import build_mtlcompiler  # noqa: E402
import engine  # noqa: E402
import fixture  # noqa: E402
import spec as S  # noqa: E402
import stub_line  # noqa: E402

SCRIPT = runpy.run_path(str(PATCH / "src/add_load_dylib.py"))
DYLIB = "/usr/lib/m161_act.dylib"
PINS = TOP / "pipeline/inputs/golden/26B131"


def resolve_pin(name: str) -> tuple[str, Path]:
    for line in (PINS / name).read_text().splitlines():
        s = line.strip()
        if s and not s.startswith("#"):
            sha, rel = s.split(None, 1)
            return sha, TOP / rel
    raise AssertionError(f"empty pin {name}")


class DeclarationAndRuntimeFixesTest(unittest.TestCase):
    def test_patch_declaration_and_pin_digests(self):
        pjson = json.loads((PATCH / "patch.json").read_text())
        expected_rows = [
            "mbp161_actuator_shim",
            "mbp161_mtlcompiler_service",
            "mbp161_io80211_tahoe",
            "mbp161_io80211_compat",
            "mbp161_igc_plugin",
        ]
        self.assertEqual(pjson["inputs"], expected_rows)
        for row in expected_rows:
            pin_sha, art_path = resolve_pin(row)
            self.assertTrue(art_path.is_file(), f"missing artifact for {row}: {art_path}")
            self.assertEqual(hashlib.sha256(art_path.read_bytes()).hexdigest(), pin_sha)

    def test_edit_spec_matches_add_load_dylib_and_uses_48_byte_command(self):
        self.assertEqual(((24 + len(DYLIB.encode()) + 1 + 7) & ~7), 48)
        es = S.load(PATCH / "edits/windowserver-filter.json")
        self.assertEqual(S.validate(es), [])
        data = fixture.dylib(ident=b"/usr/lib/windowserver_filter.dylib")
        out, _ = engine.apply(es, data, repo=str(TOP))
        self.assertEqual(out, SCRIPT["add"](data, DYLIB))
        self.assertEqual(SCRIPT["add"](out, DYLIB), out)

    def test_real_26b131_windowserver_filter_dylib_fits_56_byte_padding(self):
        es = S.load(PATCH / "edits/windowserver-filter.json")
        wsf_pin = PINS / "windowserver_filter_shim"
        if not wsf_pin.is_file():
            self.skipTest("windowserver_filter_shim pin absent")
        _, wsf_art = resolve_pin("windowserver_filter_shim")
        if not wsf_art.is_file():
            self.skipTest("staged windowserver_filter_shim binary absent")
        raw = wsf_art.read_bytes()
        out_script = SCRIPT["add"](raw, DYLIB)
        out_engine, _ = engine.apply(es, raw, repo=str(TOP))
        self.assertEqual(out_script, out_engine)
        self.assertIn(DYLIB.encode(), out_script)
        self.assertEqual(SCRIPT["add"](out_script, DYLIB), out_script)

    def test_3slice_mtlcompiler_service_rtld_global_and_stub_line(self):
        _, mtl_art = resolve_pin("mbp161_mtlcompiler_service")
        raw = mtl_art.read_bytes()
        self.assertEqual(struct.unpack_from(">I", raw, 0)[0], 0xCAFEBABE)
        nfat = struct.unpack_from(">I", raw, 4)[0]
        self.assertEqual(nfat, 3)
        x86_slice = None
        for i in range(nfat):
            cpu, _, off, sz, _ = struct.unpack_from(">IIIII", raw, 8 + 20 * i)
            if cpu == 0x01000007:
                x86_slice = raw[off : off + sz]
        self.assertIsNotNone(x86_slice)
        self.assertIn(bytes.fromhex("be09000000e8ac000000"), x86_slice)
        self.assertNotIn(bytes.fromhex("be05000000e8ac000000"), x86_slice)
        ents = build_mtlcompiler.extract_xml_entitlements(x86_slice)
        self.assertIs(ents.get("com.apple.security.cs.disable-library-validation"), True)
        line = stub_line.make_line(mtl_art)
        self.assertTrue(line.endswith("  arm64e  " + stub_line.REL_PATH))

    def test_io80211_compat_and_igc_plugin_x86_64_subtypes(self):
        for row in ("mbp161_io80211_tahoe", "mbp161_io80211_compat", "mbp161_igc_plugin"):
            _, p = resolve_pin(row)
            hdr = p.read_bytes()[:16]
            self.assertEqual(struct.unpack_from(">I", hdr, 0)[0], 0xCFFAEDFE)
            ct, cs = struct.unpack_from("<II", hdr, 4)
            self.assertEqual(ct, 0x01000007)
            self.assertEqual(cs & 0xFF, 3)
            subprocess.run(["codesign", "--verify", "--strict", "--arch", "x86_64", str(p)], check=True)
        _, ioc = resolve_pin("mbp161_io80211_compat")
        syms = {
            l.strip().split()[-1]
            for l in subprocess.check_output(["nm", "-gU", str(ioc)], text=True).splitlines()
            if l.strip()
        }
        for req in ("_Apple80211Get20MhzChannelIndexBitmap", "_Apple80211GetBeaconCache", "_apple80211_motion_state_typetoStr"):
            self.assertIn(req, syms)


if __name__ == "__main__":
    unittest.main()
