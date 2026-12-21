"""Execute the actual renderer multiply assembly against signed host integers.

This isolated cartridge validates arithmetic and calling convention. It does
not replace the full-game stack, sound, or geometry checks.
"""
import argparse
import hashlib
import json
import random
import re
import subprocess
from pathlib import Path

from pyboy import PyBoy

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / 'plugins/phobos/engine/src/states/opaque_cells.c'
LCC = Path.home() / 'Library/Application Support/modretro-chromatic/toolchain/.local/gbdk/bin/lcc'


def digest(data):
    return hashlib.sha256(data).hexdigest()


def multiply_entry(symbols):
    if '_opaque_multiply' in symbols:
        return symbols['_opaque_multiply']
    entries = [value for key, value in symbols.items()
               if key.startswith('F') and key.endswith('$opaque_multiply$0$0')]
    assert len(entries) == 1, entries
    return entries[0]


def local_relocations(code, origin):
    """Decode instructions, so operand bytes cannot look like branch opcodes."""
    three = {0x01, 0x08, 0x11, 0x21, 0x31, 0xc2, 0xc3, 0xc4,
             0xca, 0xcc, 0xcd, 0xd2, 0xd4, 0xda, 0xdc, 0xea, 0xfa}
    two = {0x06, 0x0e, 0x10, 0x16, 0x18, 0x1e, 0x20, 0x26,
           0x28, 0x2e, 0x30, 0x36, 0x38, 0x3e, 0xc6, 0xcb,
           0xce, 0xd6, 0xde, 0xe0, 0xe6, 0xe8, 0xee, 0xf0,
           0xf6, 0xf8, 0xfe}
    branches = {0xc2, 0xc3, 0xc4, 0xca, 0xcc, 0xcd, 0xd2, 0xd4, 0xda, 0xdc}
    relocations = []
    offset = 0
    while offset < len(code):
        opcode = code[offset]
        width = 3 if opcode in three else 2 if opcode in two else 1
        assert offset + width <= len(code), (offset, opcode)
        if opcode in branches:
            target = int.from_bytes(code[offset+1:offset+3], 'little')
            assert origin <= target < origin + len(code), ('External branch', offset, target)
            relocations.append((offset+1, target-origin))
        offset += width
    return relocations


def relocated_code(code, relocations, address):
    result = bytearray(code)
    for offset, target in relocations:
        result[offset:offset+2] = (address+target).to_bytes(2, 'little')
    return bytes(result)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--bind-rom', type=Path)
    parser.add_argument('--source', type=Path, default=SOURCE,
                        help='Explicit isolated source variant; default is the production renderer.')
    args = parser.parse_args()
    output = args.output
    output.mkdir(parents=True, exist_ok=True)
    source = args.source.read_text()
    first = source.index('static int32_t opaque_multiply(void) NAKED {')
    last = source.index('\n}\n', first) + 2
    function = source[first:last]
    helper = output / 'helper.c'
    helper.write_text('#pragma bank 2\n#include <gb/gb.h>\n#include <stdint.h>\n'
                      '#define NAKED __naked\n' + function +
                      '\nint32_t multiply_adapter(void) BANKED { return opaque_multiply(); }\n')
    main_c = output / 'main.c'
    main_c.write_text('''#include <gb/gb.h>
#include <stdint.h>
int32_t multiply_adapter(void) BANKED;
static uint16_t stack_pointer(void) __naked {
__asm
 ldhl sp,#2
 ld c,l
 ld b,h
 ret
__endasm;
}
void main(void) {
 __asm ld sp,#0xcff0 __endasm;
 DISPLAY_OFF; ENABLE_RAM; SWITCH_RAM(3);
 *(uint8_t *)0xc110u=0x71;
 while(1) if(*(volatile uint8_t *)0xc110u==1) {
  *(uint16_t *)0xc118u=stack_pointer();
  *(uint8_t *)0xc11cu=_current_bank;
  *(int32_t *)0xc120u=multiply_adapter();
  *(uint8_t *)0xc11du=_current_bank;
  *(uint16_t *)0xc11au=stack_pointer();
  *(volatile uint8_t *)0xc110u=165;
 }
}
''')
    rom = output / 'adapter.gbc'
    subprocess.run([str(LCC), '-debug', '-Wl-j', '-Wm-yt0x1E', '-Wm-yo4',
                    '-Wm-ya4', '-Wm-yC', '-o', str(rom), str(main_c), str(helper)], check=True)
    raw = rom.read_bytes()
    symbols = {k: int(v, 16) for k, v in re.findall(
        r'^DEF (\S+) (0x[0-9A-Fa-f]+)$', rom.with_suffix('.noi').read_text(), re.M)}
    entry = multiply_entry(symbols)
    offset = (entry >> 16) * 16384 + (entry & 65535) - 16384
    end = symbols['_multiply_adapter']
    length = (end & 65535) - (entry & 65535)
    code = raw[offset:offset + length]
    assert length > 0 and code[-1] == 0xc9
    relocations = local_relocations(code, entry & 65535)
    values = (0, 1, -1, 540, -540, 181, -181, 8640, -8640, 746944, -746944,
              738304, -738304, 1024, -1024, 0x7fffffff, -0x80000000)
    factors = (0, 1, -1, 2, -2, 3, -3, 7, -7, 15, -15, 16, -16,
               31, -31, 127, -127, 255, -255, 256, -256, 540, -540,
               181, -181, 1024, -1024, 1040, -1040, 32767, -32768)
    cases = [(n, f) for n in values for f in factors]
    rng = random.Random(0x5f3d17)
    cases += [(rng.randint(-746944, 746944), rng.randint(-1040, 1040)) for _ in range(1024)]
    gb = PyBoy(str(rom), window='null')
    gb.set_emulation_speed(0)
    stack = []
    gb.hook_register(entry >> 16, entry & 65535,
                     lambda _: stack.append(gb.register_file.SP), None)
    try:
        for _ in range(300):
            gb.tick(1, False)
            if gb.memory[0xc110] == 0x71:
                break
        else:
            raise AssertionError('Adapter boot timeout')
        for number, (n, factor) in enumerate(cases):
            gb.memory[3, 0xaf1c:0xaf20] = list(n.to_bytes(4, 'little', signed=True))
            gb.memory[3, 0xaf6c:0xaf6e] = list(factor.to_bytes(2, 'little', signed=True))
            gb.memory[3, 0xaf9f] = 0x5a
            gb.memory[3, 0xafa3] = 0xa5
            gb.memory[0xc110] = 1
            for _ in range(10):
                gb.tick(1, False)
                if gb.memory[0xc110] == 165:
                    break
            else:
                raise AssertionError(('Native multiply timeout', number, n, factor))
            result = int.from_bytes(bytes(gb.memory[0xc120:0xc124]), 'little')
            assert result == (n * factor) & 0xffffffff, (number, n, factor, result)
            assert bytes(gb.memory[3, 0xaf1c:0xaf20]) == n.to_bytes(4, 'little', signed=True)
            assert bytes(gb.memory[3, 0xaf6c:0xaf6e]) == factor.to_bytes(2, 'little', signed=True)
            assert gb.memory[3, 0xaf9f] == 0x5a and gb.memory[3, 0xafa3] == 0xa5
            assert gb.memory[0xc118:0xc11a] == gb.memory[0xc11a:0xc11c]
            assert gb.memory[0xc11c] == gb.memory[0xc11d]
    finally:
        gb.stop(save=False)
    assert len(stack) == len(cases)
    report = dict(status='PASS', cases=len(cases), seed='0x5f3d17',
                  source_path=str(args.source.resolve()),
                  source_sha256=digest(source.encode()), function_sha256=digest(function.encode()),
                  script_sha256=digest(Path(__file__).read_bytes()), rom_sha256=digest(raw),
                  native_code_sha256=digest(code), native_code_bytes=length,
                  callee_entry_sp_min=min(stack), callee_entry_sp_max=max(stack),
                  operands_unchanged=True, scratch_canaries_unchanged=True,
                  caller_stack_and_rom_bank_restored=True,
                  measurement='Actual source assembly in an isolated native BANKED cartridge; exact signed products modulo32bits, including full resident-window bounds and signed extremes. No full-game or PCM safety claim.')
    if args.bind_rom:
        final_raw = args.bind_rom.read_bytes()
        final_symbols = {k: int(v, 16) for k, v in re.findall(
            r'^DEF (\S+) (0x[0-9A-Fa-f]+)$',
            Path(str(args.bind_rom) + '.debug/symbols.noi').read_text(), re.M)}
        try:
            final_entry = multiply_entry(final_symbols)
            binding_method = 'native symbol and identical complete routine with local branch relocation'
        except AssertionError:
            # Official release NOI files omit private C function symbols.
            # Bind every instruction and operand, allowing only decoded local
            # JP/CALL addresses to move with the function. Require a unique
            # match in its owning code bank and actual native CALL sites.
            bank = final_symbols['b_refine_opaque_cell']
            linked_bank = final_raw[bank*16384:(bank+1)*16384]
            prefix = code[:min((r[0] for r in relocations), default=len(code))]
            matches = [i for i in range(16384-length+1)
                       if linked_bank.startswith(prefix, i) and
                       linked_bank[i:i+length] == relocated_code(code, relocations, i+16384)]
            assert len(matches) == 1, matches
            within = matches[0]
            final_entry = bank * 65536 + within + 16384
            call = bytes((0xcd, final_entry & 255, (final_entry >> 8) & 255))
            assert linked_bank.count(call) >= 1
            binding_method = 'unique complete routine in owning code bank, with native CALL sites'
        final_offset = (final_entry >> 16) * 16384 + (final_entry & 65535) - 16384
        expected = relocated_code(code, relocations, final_entry & 65535)
        assert final_raw[final_offset:final_offset + length] == expected
        report['official_binding'] = dict(rom_sha256=digest(final_raw), entry=final_entry,
                                          all_native_instructions_and_operands_identical=True,
                                          local_branch_relocations=len(relocations),
                                          method=binding_method)
    (output / 'report.json').write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps(report))


if __name__ == '__main__':
    main()
