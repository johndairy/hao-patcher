"""Apply resolved byte edits from edits/skylight-original.json idempotently."""
import hashlib
import json
from pathlib import Path
import sys


def main() -> None:
    src, dst, spec_path = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
    spec = json.loads(spec_path.read_text())
    data = bytearray(src.read_bytes())
    src_sha = hashlib.sha256(data).hexdigest()

    for edit in spec["edits"]:
        resolved = edit.get("resolved", {})
        ops = resolved.get(src_sha)
        if ops is None and len(resolved) == 1:
            ops = next(iter(resolved.values()))
        if not ops:
            raise RuntimeError(f"{edit['id']}: no resolved byte edits for sha256={src_sha}")
        for op in ops:
            off = int(op["at"])
            old = bytes.fromhex(op["before"])
            new = bytes.fromhex(op["after"])
            assert len(old) == len(new), f"{edit['id']}: length mismatch"
            cur = bytes(data[off : off + len(old)])
            if cur == new:
                continue
            if cur != old:
                raise RuntimeError(f"{edit['id']} @ {off:#x}: expected {old.hex()}, found {cur.hex()}")
            data[off : off + len(old)] = new

    dst.write_bytes(data)


if __name__ == "__main__":
    main()
