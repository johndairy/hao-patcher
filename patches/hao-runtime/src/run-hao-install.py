"""run-hao-install.py: invoke the locked hao_runtime payload's hao-install.py with native-x86_64 bound handling.

In hao-install.py embed_programs(), check_bound() runs before the native-x86_64 check that records replaced
x86_64 executables under kept_native. On non-Metal Macs (e.g. OCLP replacing Photo Booth.app and WiFiAgent.app
with native x86_64 bundles), their Info.plist differs from 27.x's bound plist even though no hao stub will be
embedded. This wrapper bypasses check_bound() strictly when embed_programs() will keep the binary native:
  - entry is not mode == "translate",
  - on-disk file is readable via hao-install.py's own open_target() (symlink-safe),
  - its sha256 matches neither source_sha256 nor result_sha256,
  - it does not already carry a hao stub (stub_binding(data) is None), and
  - it already contains a native x86_64 Mach-O slice (hao_fat.has_cpu(..., CPU_X86_64)).
"""
import hashlib
import importlib.util
import os
import sys


def load_installer(installer_path):
    installer_path = os.path.abspath(installer_path)
    payload_dir = os.path.dirname(installer_path)
    if payload_dir not in sys.path:
        sys.path.insert(0, payload_dir)
    spec = importlib.util.spec_from_file_location("hao_install_payload", installer_path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load {installer_path}")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def is_native_x86_64_replacement(mod, system, entry):
    if entry.get("mode") == "translate":
        return False
    f = mod.open_target(system, entry["path"], False)
    if f is None:
        return False
    try:
        data = f.read()
    finally:
        f.close()
    digest = hashlib.sha256(data).hexdigest()
    if digest == entry.get("result_sha256") or digest == entry.get("source_sha256"):
        return False
    if mod.stub_binding(data) is not None:
        return False
    return bool(mod.hao_fat.has_cpu(data, mod.hao_fat.CPU_X86_64))


def patch_module(mod):
    orig_check_bound = mod.check_bound

    def wrapped_check_bound(system, entry, stub):
        why = orig_check_bound(system, entry, stub)
        if why and is_native_x86_64_replacement(mod, system, entry):
            return None
        return why

    mod.check_bound = wrapped_check_bound
    return mod


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if len(argv) < 2:
        print("usage: run-hao-install.py HAO_INSTALL_PY [args...]", file=sys.stderr)
        return 2
    installer_path, rest = argv[0], argv[1:]
    mod = patch_module(load_installer(installer_path))
    sys.argv = [installer_path] + rest
    return mod.main()


if __name__ == "__main__":
    sys.exit(main())
