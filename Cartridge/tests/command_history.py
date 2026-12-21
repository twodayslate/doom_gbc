"""Observe the native v39 command protocol without changing emulated execution.

The source is captured from the real IRQ register at its FIFO store. Consumers
are observed at game_tick entry; movement completion is the subsequent special
sector phase. Matching build symbols and the literal producer bytes are required.
"""
import re
from pathlib import Path


def symbols_for(rom):
    path = next((p for p in (rom.with_suffix('.noi'), Path(str(rom)+'.debug/symbols.noi'))
                 if p.is_file()), None)
    if path is None:
        raise AssertionError(('matching native symbols required', str(rom)))
    return {k: int(v, 16) for k, v in re.findall(r'^DEF (\S+) (0x[0-9A-Fa-f]+)$', path.read_text(), re.M)}


class CommandHistory:
    def __init__(self, gb, rom):
        self.gb = gb
        self.symbols = symbols_for(rom)
        self.produced = {}
        self.consumed = []
        self.movement = []
        self.mismatches = []
        self.hooks = []
        # ld a,5 / ldh(SVBK),a / ld(HL),c / ld a,e / restore SVBK /
        # ld HL,COMMAND_WRITE. Authenticate one exact producer in fixed ROM.
        image = rom.read_bytes()
        marker = bytes.fromhex('3e05e070717be0702110cd')
        starts = [i for i in range(0x4000-len(marker)+1) if image[i:i+len(marker)] == marker]
        if len(starts) != 1:
            raise AssertionError(('native command producer signature', starts))
        self._hook(0, starts[0]+4, self._produce)
        self._symbol('_game_tick', self._consume)
        self._symbol('_combat_special_tick', self._movement)
        self._symbol('_draw_performance', self._present)
        self._symbol('_video_objects', self._present)
        self.seed_pending()

    def _hook(self, bank, address, callback):
        self.gb.hook_register(bank, address, callback, None)
        self.hooks.append((bank, address))

    def _symbol(self, name, callback):
        value = self.symbols[name]
        self._hook(value >> 16, value & 65535, callback)

    def word(self, address):
        return int.from_bytes(self.gb.memory[address:address+2], 'little')

    def seed_pending(self):
        self.previous = int(self.gb.memory[0xcd15])
        self.produced.clear()
        self.consumed.clear()
        self.movement.clear()
        self.mismatches.clear()
        self.presentation_checks = 0
        read, write = self.word(0xcd12), self.word(0xcd10)
        count = (write-read) & 65535
        if count > 512:
            raise AssertionError(('invalid queue', write, read))
        bank = self.gb.memory[0xff70]
        self.gb.memory[0xff70] = 5
        for i in range(count):
            seq = (read+i) & 65535
            self.produced[seq] = (int(self.gb.memory[0xde00+(seq&511)]), False)
        self.gb.memory[0xff70] = bank

    def _produce(self, _):
        seq = self.word(0xcd10)
        address = 0xde00+(seq&511)
        if self.gb.register_file.HL != address or self.gb.memory[0xff70]&7 != 5:
            raise AssertionError(('FIFO store ownership', seq, self.gb.register_file.HL, self.gb.memory[0xff70]))
        self.produced[seq] = (int(self.gb.register_file.C), True)

    def _consume(self, _):
        if self.gb.memory[0xc1a4] != 1 or not self.gb.memory[0xcd17]:
            return
        seq = (self.word(0xcd12)-1) & 65535
        if self.consumed and self.consumed[-1]['sequence'] == seq:
            return  # PyBoy can replay the same entry breakpoint across a tick.
        level = int(self.gb.memory[0xcd16])
        # GBDK BANKED ABI: saved bank frame and return consume6 bytes.
        # Read the actual keys/just arguments, not merely their global mirror.
        sp = int(self.gb.register_file.SP)
        actual = int(self.gb.memory[sp+6])
        just = int(self.gb.memory[sp+7])
        expected, fresh = self.produced.get(seq, (None, False))
        expected_just = actual & ~self.previous
        record = {'sequence': seq, 'expected': expected, 'actual': actual, 'level': level,
                  'just': just, 'expected_just': expected_just, 'fresh_irq': fresh,
                  'simulation_tic': int(self.gb.memory[0xcd14])}
        self.previous = actual
        self.consumed.append(record)
        if actual != expected or actual != level or just != expected_just:
            self.mismatches.append(record)

    def _movement(self, _):
        seq = (self.word(0xcd12)-1) & 65535
        if self.consumed and self.consumed[-1]['sequence'] == seq:
            self.movement.append(int(self.gb.memory[0xcd16]))

    def _present(self, _):
        if self.gb.memory[0xc1a4] != 1 or not self.gb.memory[0xcd17]:
            return
        self.presentation_checks += 1
        actual = int(self.gb.memory[0xc1a5])
        expected = int(self.gb.memory[0xcd16])
        if actual != expected:
            self.mismatches.append({'phase': 'render command policy',
                                    'previous_keys': actual, 'consumed_keys': expected})

    def close(self):
        for bank, address in self.hooks:
            self.gb.hook_deregister(bank, address)
        self.hooks.clear()
