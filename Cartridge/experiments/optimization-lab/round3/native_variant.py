"""Authenticated, bounded module relinks into official v52 for experiments only.

No allocator is simulated. A replacement must fit its exact original module
extent. Expanded candidates require a fresh official project build.
"""
from pathlib import Path
import argparse
import hashlib
import json
import re
import subprocess

ROOT = Path(__file__).resolve().parents[3]
BIN = Path.home() / 'Library/Application Support/modretro-chromatic/toolchain/.local/gbdk/bin'
BASE = ROOT / 'build/doom-source-tables-v52.gbc'
BASE_SHA = 'a452ce42c4794df8799f059673def8a4a7d672172a2d0cd684fa4056f092a9ea'
SLOTS = {'source_bsp': (1, 0x4e03, 0x77d2), 'source_seed': (253, 0x7926, 0x7f9f)}


def run(command, log):
    result = subprocess.run(list(map(str, command)), cwd=ROOT, capture_output=True, text=True)
    log.write_text(result.stdout + result.stderr)
    if result.returncode:
        raise RuntimeError(str(log) + '\n' + log.read_text())


def ihex(path):
    result, upper = {}, 0
    for line in path.read_text().splitlines():
        record = bytes.fromhex(line[1:])
        assert sum(record) % 256 == 0
        length, address, kind = record[0], int.from_bytes(record[1:3], 'big'), record[3]
        if kind == 0:
            result.update({upper+address+i: value for i, value in enumerate(record[4:4+length])})
        elif kind == 4:
            upper = int.from_bytes(record[4:6], 'big') << 16
    return result


def build(source, out, header=None, seed=None, data=None):
    """Return a diagnostic ROM. Optional header/seed/data are fixture mutations."""
    out = Path(out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    raw = bytearray(BASE.read_bytes())
    assert hashlib.sha256(raw).hexdigest() == BASE_SHA
    noi = Path(str(BASE)+'.debug/symbols.noi').read_text()
    original = {k: int(v, 16) for k, v in re.findall(r'^DEF (\S+) (0x\w+)$', noi, re.M)}
    symbols = dict(original)
    selected = {'source_bsp': Path(source)}
    if seed:
        selected['source_seed'] = Path(seed)
    copied_header = Path(header) if header else ROOT / 'plugins/phobos/engine/include/source_bsp.h'
    (out / 'source_bsp.h').write_bytes(copied_header.read_bytes())
    compiled = {}
    for name, path in selected.items():
        local = out / (name+'.c')
        local.write_bytes(path.read_bytes())
        obj = out / (name+'.o')
        run([BIN/'lcc', '-c', '-Wf--std-sdcc11', '-Wf--max-allocs-per-node', '-Wf50000',
             '-I'+str(ROOT/'plugins/phobos/engine/include'), '-o', obj, local], out/(name+'-compile.log'))
        sym = (out/(name+'.sym')).read_text()
        defined = {k: int(v, 16) for k, v in re.findall(r'^\s*8\s+(\S+)\s+(\w+)\s+GR', sym, re.M)}
        externs = re.findall(r'^\s+(\S+)\s+\*+ GX', sym, re.M)
        bank, start, end = SLOTS[name]
        size = int(re.search(r'A _CODE_255 size (\w+)', obj.read_text())[1], 16)
        if start+size > end:
            failure = dict(name=name, bytes=size, available=end-start, excess=size-(end-start))
            (out/'capacity-failure.json').write_text(json.dumps(failure, indent=2)+'\n')
            raise AssertionError(failure)
        for key, offset in defined.items():
            symbols[key] = bank << 16 | start+offset
            symbols['b'+key] = bank
        compiled[name] = dict(defined=defined, externs=externs, size=size)
    changes = []
    for name, module in compiled.items():
        bank, start, end = SLOTS[name]
        assert all(key in symbols for key in module['externs']), module['externs']
        linker = out/(name+'.lk')
        linker.write_text('\n'.join(['-mj', '-i '+str(out/(name+'.ihx')),
                         '-b _CODE_255 = '+hex(start)] +
                         ['-g '+key+' = '+hex(symbols[key]&65535) for key in module['externs']] +
                         [str(out/(name+'.o')), '-e'])+'\n')
        run([BIN/'sdldgb', '-nf', linker], out/(name+'-link.log'))
        code = ihex(out/(name+'.ihx'))
        assert min(code) == start and max(code) < end
        for address, value in code.items():
            raw[bank*16384+address-16384] = value
        changes.append(dict(name=name, bank=bank, start=start, limit=end, bytes=len(code)))
    # Calls inside new modules were resolved above. Patch remaining public
    # banked caller signatures; exact old machine addresses are authenticated.
    patched_calls = []
    for name, module in compiled.items():
        for key in module['defined']:
            if key not in original or original[key] == symbols[key]:
                continue
            old, new = original[key], symbols[key]
            signature = bytes([0x1e, old >> 16, 0x21, old & 255, old >> 8 & 255])
            replacement = bytes([0x1e, new >> 16, 0x21, new & 255, new >> 8 & 255])
            sites, cursor = [], 0
            while True:
                at = raw.find(signature, cursor)
                if at < 0:
                    break
                cursor = at+len(signature)
                if any(b*16384+s-16384 <= at < b*16384+e-16384 for b, s, e in
                       (SLOTS[n] for n in compiled)):
                    continue
                sites.append(at)
                raw[at:at+len(signature)] = replacement
            if key == '_render_source_bsp':
                assert len(sites) == 1, sites
            patched_calls.append(dict(symbol=key, old=old, new=new, sites=sites))
    if data:
        payload = Path(data).read_bytes()
        assert len(payload) <= 16384
        raw[462*16384:463*16384] = payload + b'\xff'*(16384-len(payload))
    for key, value in symbols.items():
        if key in original and original[key] != value:
            noi = re.sub(r'^DEF '+re.escape(key)+r' 0x\w+$', 'DEF '+key+' '+hex(value), noi, flags=re.M)
        elif key not in original:
            noi += '\nDEF '+key+' '+hex(value)
    raw[0x14e:0x150] = b'\0\0'
    raw[0x14e:0x150] = (sum(raw)&65535).to_bytes(2, 'big')
    rom = out/'diagnostic.gbc'
    rom.write_bytes(raw)
    debug = Path(str(rom)+'.debug')
    debug.mkdir(exist_ok=True)
    (debug/'symbols.noi').write_text(noi+'\n')
    receipt = dict(kind=__doc__, rom=str(rom), sha256=hashlib.sha256(raw).hexdigest(),
                   baseline_sha256=BASE_SHA, modules=changes, calls=patched_calls,
                   fixture_header=str(header) if header else None, fixture_data=str(data) if data else None)
    (out/'identity.json').write_text(json.dumps(receipt, indent=2)+'\n')
    print(json.dumps(receipt))
    return rom


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('source', type=Path)
    parser.add_argument('out', type=Path)
    parser.add_argument('--header', type=Path)
    parser.add_argument('--seed', type=Path)
    parser.add_argument('--data', type=Path)
    args = parser.parse_args()
    build(args.source, args.out, args.header, args.seed, args.data)
