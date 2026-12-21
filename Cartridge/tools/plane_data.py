"""Pack map-local plane data into two audited full physical banks."""

from pathlib import Path

AUXILIARY_BANK = 492
SURFACE_AUXILIARY_BANK = 493
AUXILIARY_BANKS = {511: AUXILIARY_BANK, 502: SURFACE_AUXILIARY_BANK}
BANK_BYTES = 16384


def pack_map_payloads(payloads, primary_bank):
    if len(payloads) != 9 or primary_bank not in AUXILIARY_BANKS:
        raise ValueError('Invalid map-local plane allocation')
    if any(len(row) > 16384 for row in payloads):
        raise ValueError('A plane map must fit one physical bank')
    spilled, remaining = set(), sum(map(len, payloads))
    for index in sorted(range(9), key=lambda i: (-len(payloads[i]), i)):
        if remaining <= 16384:
            break
        spilled.add(index)
        remaining -= len(payloads[index])
    if sum(len(payloads[i]) for i in spilled) > BANK_BYTES:
        # Whole-map placement is a nine-item exact partition. A largest-first
        # spill can exceed one bank even when a different complete subset
        # fits both; enumerate the512 possibilities instead of dropping data.
        choices = []
        total = sum(map(len, payloads))
        for mask in range(512):
            selected = {i for i in range(9) if mask & (1 << i)}
            size = sum(len(payloads[i]) for i in selected)
            if size <= BANK_BYTES and total-size <= BANK_BYTES:
                choices.append((len(selected), -size, tuple(sorted(selected))))
        if not choices:
            raise ValueError('Auxiliary plane data exceeds its reserved bank')
        spilled = set(min(choices)[2])
    primary, auxiliary, refs = bytearray(), bytearray(), []
    for index, row in enumerate(payloads):
        target = auxiliary if index in spilled else primary
        bank = AUXILIARY_BANKS[primary_bank] if index in spilled else primary_bank
        refs.append((bank-256, 0xc000+len(target)))
        target.extend(row)
    assert len(primary) <= BANK_BYTES and len(auxiliary) <= BANK_BYTES
    return bytes(primary), bytes(auxiliary), refs


def byte_rows(data):
    return ',\n'.join(','.join(map(str, data[i:i+32])) for i in range(0, len(data), 32))


def write_auxiliary_bank(root, name, payload):
    root = Path(root)
    if len(payload) > BANK_BYTES:
        raise ValueError('Auxiliary plane bank overflow')
    padded = payload + bytes([255])*(BANK_BYTES-len(payload))
    (root/f'include/plane_{name}_aux_payload.inc').write_text(byte_rows(padded)+',\n')
    bank = AUXILIARY_BANK if name == 'geometry' else SURFACE_AUXILIARY_BANK
    module = 'plane_aux_art' if name == 'geometry' else 'plane_surface_aux_art'
    symbol = 'plane_aux_data' if name == 'geometry' else 'plane_surface_aux_data'
    (root/f'src/data/{module}.c').write_text(
        f'#pragma bank {bank}\n#include <stdint.h>\n'
        '/* A complete map remains in one physical bank. */\n'
        f'const uint8_t {symbol}[16384]={{\n'
        f'#include "plane_{name}_aux_payload.inc"\n}};\n')
