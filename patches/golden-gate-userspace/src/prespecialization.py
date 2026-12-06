"""prespecialization.py: keep Swift prespecialized metadata on in every process of the image.

libswiftCore turns prespecialized metadata off process-wide when `_dyld_shared_cache_some_image_overridden()` is
true. On this image it always is: dyld scans the disk for roots (golden-gate-dyld-internal), and files sit at cache
install paths (OCLP's Metal and Wi-Fi libraries, this recipe's CoreWiFi compat library, Apple's own
libsystem_{kernel,platform,pthread}). The x86_64 cache edits in prespecialization-26B131.json, made by the shared-cache
generator (`make prespecialization-overrides`), do two things:
- main cache: the two calls that read the switch (libPrespecializedImageLoaded and the LibPrespecializedState setup)
  become `xor eax, eax`, so the switch reads false;
- .06: every descriptor-map slot of LibPrespecializedData whose descriptor lies in an overridden image is nulled,
  with its chain delta kept. A null slot reads as empty, so those names take the runtime's ordinary path and never
  return the cache copy's descriptor for a library the process loads from disk.
The third reader, the conformance-block callback, stays: dyld's conformance table is invalid for an overridden image
with __swift5_proto.

Targets that override additional Swift-bearing cache images (e.g. non-Metal targets replacing SkyLight on disk) opt in
via platform_data `prespecialization_extra` (read from HAO_TARGET_DATA), merging an additive delta file (such as
prespecialization-nonmetal-26B131.json) onto the base recipe without changing Metal or generic targets.

The edits are right for the set of overridden images they were made for and for any smaller one. An image the set
gains could hand out a cache descriptor for a library loaded from disk, so gate() refuses it. An image the set loses
(e.g. a generic image without the Wi-Fi platform pack's WiFiPeerToPeer override) only has its descriptor slots nulled
while the cache copy is the one loaded: those names take the runtime's ordinary path, correct and a little slower, so
gate() records it and goes on.

    python3.14 -I prespecialization.py plan CACHE_DIR                               print the planned edits per cache file
    python3.14 -I prespecialization.py gate SYSTEM CACHE_DIR                        check SYSTEM's overridden set against the recipe's
    python3.14 -I prespecialization.py extract-extra PROFILE GEN_JSON OUTPUT_JSON   extract additive delta edits from generator output
"""
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import swift_refs  # noqa: E402

DATA = Path(__file__).with_name('prespecialization-26B131.json')
EXTRAS = {
    'nonmetal': Path(__file__).with_name('prespecialization-nonmetal-26B131.json'),
}
UUID_AT = 0x58   # dyld_cache_header.uuid
# dyld itself is in the image list but is never loaded from the cache, so its file does not count.
NOT_LOADED = frozenset({'/usr/lib/dyld'})
REGENERATE = ('the shared-cache generator: make prespecialization-overrides CACHE_MAIN --overridden LIST '
              '--output RECIPE.json, then src/prespecialization-26B131.json and edits/cache-*.json')


def target_extras(target_data=None):
    """Sorted unique extra profile names from HAO_TARGET_DATA's prespecialization_extra, or ()."""
    if target_data is None:
        path = os.environ.get('HAO_TARGET_DATA')
        target_data = json.loads(Path(path).read_text()) if path and Path(path).is_file() else {}
    raw = target_data.get('prespecialization_extra')
    if not raw:
        return ()
    if not isinstance(raw, list) or not all(isinstance(x, str) for x in raw):
        raise ValueError('prespecialization: prespecialization_extra must be a list of profile names')
    unknown = sorted(set(raw) - set(EXTRAS))
    if unknown:
        raise ValueError(f'prespecialization: unknown prespecialization_extra profile(s): {unknown}')
    return tuple(sorted(set(raw)))


def _check_non_overlapping(fname, edits):
    spans = sorted((e['at'], e['at'] + len(bytes.fromhex(e['before']))) for e in edits)
    for a, b in zip(spans, spans[1:]):
        if a[1] > b[0]:
            raise ValueError(f'prespecialization: overlapping edits in {fname} at {b[0]:#x}')


def merge_extra(base, extra):
    """Return a new recipe dict with EXTRA merged onto BASE without mutating BASE."""
    if extra.get('cache_uuid') != base.get('cache_uuid'):
        raise ValueError(f'prespecialization: extra cache UUID {extra.get("cache_uuid")} differs from {base.get("cache_uuid")}')
    overlap_slots = sorted(set(base['descriptor_slots_dropped']) & set(extra['descriptor_slots_dropped']))
    if overlap_slots:
        raise ValueError(f'prespecialization: extra duplicates descriptor_slots_dropped for {overlap_slots}')

    files = {
        fname: {'sha256': entry['sha256'], 'edits': list(entry['edits'])}
        for fname, entry in base['files'].items()
    }
    for fname, entry in extra['files'].items():
        if fname in files:
            if files[fname]['sha256'] != entry['sha256']:
                raise ValueError(f'prespecialization: extra sha256 mismatch for {fname}')
            merged_edits = sorted(files[fname]['edits'] + list(entry['edits']), key=lambda e: e['at'])
            _check_non_overlapping(fname, merged_edits)
            files[fname] = {'sha256': entry['sha256'], 'edits': merged_edits}
        else:
            sorted_edits = sorted(entry['edits'], key=lambda e: e['at'])
            _check_non_overlapping(fname, sorted_edits)
            files[fname] = {'sha256': entry['sha256'], 'edits': sorted_edits}

    blocked = {
        'apple_entries': base['blocked']['apple_entries'] + extra.get('blocked', {}).get('apple_entries', 0),
        'catalog_keys': base['blocked']['catalog_keys'] + extra.get('blocked', {}).get('catalog_keys', 0),
    }
    merged = dict(base)
    merged['overridden'] = sorted(set(base['overridden']) | set(extra['overridden']))
    merged['descriptor_slots_dropped'] = dict(sorted({
        **base['descriptor_slots_dropped'],
        **extra['descriptor_slots_dropped'],
    }.items()))
    merged['blocked'] = blocked
    merged['files'] = files
    extras = set(base.get('extras', ()))
    if extra.get('profile'):
        extras.add(extra['profile'])
    if extras:
        merged['extras'] = sorted(extras)
    return merged


def load(extras=None):
    data = json.loads(DATA.read_text())
    names = target_extras() if extras is None else tuple(sorted(set(extras)))
    for name in names:
        if name not in EXTRAS:
            raise ValueError(f'prespecialization: unknown extra profile: {name}')
        extra = json.loads(EXTRAS[name].read_text())
        data = merge_extra(data, extra)
    return data


def _map_generator_filename(entry):
    name = entry.get('file', '')
    if name == 'main':
        return 'dyld_shared_cache_x86_64'
    if name.startswith('.'):
        return 'dyld_shared_cache_x86_64' + name
    return Path(entry.get('path') or name).name


def _normalize_edit(e):
    at = e['at'] if 'at' in e else e['offset']
    addr = e.get('address', '')
    if isinstance(addr, int):
        addr = f'{addr:#x}'
    return {
        'id': e.get('id') or e.get('kind') or 'descriptor-map-overridden',
        'at': int(at),
        'before': e['before'],
        'after': e['after'],
        'address': addr,
        'reason': e.get('reason', ''),
    }


def extract_extra(generator_data, profile, base=None):
    """Extract only the additive delta from a `make prespecialization-overrides` JSON object."""
    base = base or json.loads(DATA.read_text())
    if generator_data.get('cache_uuid') != base.get('cache_uuid'):
        raise ValueError(f'prespecialization: generator cache UUID {generator_data.get("cache_uuid")} differs from {base.get("cache_uuid")}')

    raw_files = generator_data.get('files', [])
    if isinstance(raw_files, dict):
        gen_files = {k: {'sha256': v['sha256'], 'edits': [_normalize_edit(e) for e in v['edits']]}
                     for k, v in raw_files.items()}
    else:
        gen_files = {}
        for entry in raw_files:
            fname = _map_generator_filename(entry)
            gen_files[fname] = {
                'sha256': entry['sha256'],
                'edits': [_normalize_edit(e) for e in entry['edits']],
            }

    delta_files = {}
    for fname, bentry in base['files'].items():
        if fname not in gen_files:
            raise ValueError(f'prespecialization: generator output missing base file {fname}')
        gentry = gen_files[fname]
        if gentry['sha256'] != bentry['sha256']:
            raise ValueError(f'prespecialization: generator sha256 mismatch for {fname}')
        base_keys = {(e['at'], e['before'], e['after']) for e in bentry['edits']}
        gen_keys = {(e['at'], e['before'], e['after']) for e in gentry['edits']}
        missing = base_keys - gen_keys
        if missing:
            raise ValueError(f'prespecialization: generator output missing {len(missing)} base edit(s) in {fname}')
        extra_edits = sorted(
            [e for e in gentry['edits'] if (e['at'], e['before'], e['after']) not in base_keys],
            key=lambda e: e['at'],
        )
        if extra_edits:
            _check_non_overlapping(fname, extra_edits)
            delta_files[fname] = {'sha256': gentry['sha256'], 'edits': extra_edits}

    for fname, gentry in gen_files.items():
        if fname not in base['files'] and gentry['edits']:
            sorted_edits = sorted(gentry['edits'], key=lambda e: e['at'])
            _check_non_overlapping(fname, sorted_edits)
            delta_files[fname] = {'sha256': gentry['sha256'], 'edits': sorted_edits}

    base_overridden = set(base['overridden'])
    new_overridden = sorted(set(generator_data['overridden']) - base_overridden)
    base_slots = base['descriptor_slots_dropped']
    new_slots = dict(sorted(
        (k, v) for k, v in generator_data['descriptor_slots_dropped'].items() if k not in base_slots
    ))
    return {
        'schema': 1,
        'profile': profile,
        'generator': 'shared-cache generator: make prespecialization-overrides CACHE_MAIN --overridden LIST (delta via prespecialization.py extract-extra)',
        'cache_uuid': base['cache_uuid'],
        'overridden': new_overridden,
        'descriptor_slots_dropped': new_slots,
        'blocked': generator_data.get('blocked', {'apple_entries': 0, 'catalog_keys': 0}),
        'files': delta_files,
    }


def cache_uuid(directory):
    with (Path(directory)/'dyld_shared_cache_x86_64').open('rb') as stream:
        stream.seek(UUID_AT)
        return stream.read(16).hex().upper()


def plan_cache_family(directory, data=None):
    """{cache file path: [(offset, before, after, reason)]}: the recipe's edits, after checking the cache's UUID and the
    bytes at every site. Refuses another cache."""
    data = data or load()
    directory = Path(directory)
    found = cache_uuid(directory)
    if found != data['cache_uuid']:
        raise ValueError(f'prespecialization: cache UUID {found}, the edits are for {data["cache_uuid"]}')
    plan = {}
    for name, entry in sorted(data['files'].items()):
        path = directory/name
        changes = []
        with path.open('rb') as stream:
            for e in entry['edits']:
                before, after = bytes.fromhex(e['before']), bytes.fromhex(e['after'])
                if len(before) != len(after) or before == after:
                    raise ValueError(f'prespecialization: {name} {e["at"]:#x}: malformed edit')
                stream.seek(e['at'])
                if stream.read(len(before)) != before:
                    raise ValueError(f'prespecialization: {name} {e["at"]:#x}: bytes differ from the recipe')
                changes.append((e['at'], before, after, e['reason']))
        plan[path] = changes
    return plan


def image_paths(directory):
    """Install paths of the x86_64 cache family's images."""
    family = swift_refs.Family(directory, 'x86_64')
    try:
        return [path for _, path in family.images]
    finally:
        family.close()


def overridden(system, paths):
    """The PATHS that exist as files under the System volume SYSTEM: what dyld loads from disk instead of the cache."""
    system = Path(system)
    return sorted(p for p in paths if p not in NOT_LOADED and os.path.isfile(system/p.lstrip('/')))


def swift_sections(directory):
    """A predicate: does the x86_64 cache image at PATH carry Swift metadata (any __TEXT,__swift5_* section)?"""
    from legacy_trackpad import image_layout, plan_cache_family as plan_family

    def has_swift(path):
        found = []

        def look(read, base):
            _, sections = image_layout(read, base)
            found.extend(name for name in sections if name.startswith(b'__swift5'))
            return []
        plan_family(directory, path.encode(), look)
        return bool(found)
    return has_swift


def gate(system, directory, data=None, paths=None, swift=None):
    """Refuse (SystemExit) if SYSTEM overrides a Swift-bearing cache image the edits were not made for; returns the
    record. An image of the edits' set that SYSTEM does not override is recorded (gone_null_slots), not refused: its
    slots are nulled while the cache copy is loaded, which is correct (the ordinary path), only slower.

    An image the set gains or loses counts only if it carries Swift metadata: the edits depend on the overridden set
    only through the descriptors and conformances in those images (the switch edits do not depend on it), so an image
    without any __swift5 section (the Apple-silicon AGXMetal*.bundle drivers 27.x keeps on disk, which no process loads
    on this Mac) changes none of them. It is listed in the record instead."""
    data = data or load()
    found = overridden(system, image_paths(directory) if paths is None else paths)
    want = sorted(data['overridden'])
    added, gone = sorted(set(found) - set(want)), sorted(set(want) - set(found))
    if added or gone:
        swift = swift or swift_sections(directory)
        without = sorted(p for p in added + gone if not swift(p))
        added, gone = [p for p in added if p not in without], [p for p in gone if p not in without]
    else:
        without = []
    if added:
        raise SystemExit('prespecialization: the image overrides cache images the edits were not made for '
                         f'(new: {added}; each carries Swift metadata). Regenerate: {REGENERATE}')
    rec = dict(overridden=len(found), descriptor_slots_dropped=sum(data['descriptor_slots_dropped'].values()),
               blocked=data['blocked'], ignored_without_swift=without, gone_null_slots=gone)
    if data.get('extras'):
        rec['extras'] = list(data['extras'])
    return rec


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ['plan'] and len(argv) == 2:
        plan = plan_cache_family(argv[1])
        print(json.dumps({str(p): [(o, b.hex(), a.hex(), r) for o, b, a, r in c] for p, c in plan.items()}, indent=1))
    elif argv[:1] == ['gate'] and len(argv) == 3:
        print(json.dumps(gate(argv[1], argv[2])))
    elif argv[:1] == ['extract-extra'] and len(argv) == 4:
        _, profile, gen_path, out_path = argv
        gen_data = json.loads(Path(gen_path).read_text())
        extra = extract_extra(gen_data, profile)
        Path(out_path).write_text(json.dumps(extra, indent=1) + '\n')
        total = sum(len(v['edits']) for v in extra['files'].values())
        print(f'Wrote {out_path}: profile={profile}, overridden={extra["overridden"]}, edits={total}')
    else:
        sys.exit(__doc__)


if __name__ == '__main__':
    main()
