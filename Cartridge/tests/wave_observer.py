"""Bind one packet observer to the native HOME or high-bank PCM writer.

PyBoy currently masks high MBC5 banks to8bits when re-inserting breakpoints.
Re-arm the real writer at each fixed kernel entry and remove low-bank aliases
before RETI, so observation cannot corrupt the game's low-ROM data.
"""
from command_history import symbols_for

OP3 = {1,8,17,33,49,194,195,196,202,204,205,210,212,218,220,234,250}
OP2 = {6,14,16,22,24,30,32,38,40,46,48,54,56,62,203,198,206,214,222,224,230,232,238,240,246,248,254}


class WaveObserver:
    def __init__(self, gb, rom, callback):
        self.gb=gb
        raw=rom.read_bytes()
        sym=symbols_for(rom)
        kernel=sym['_pcm_kernel']
        end=sym['_fill_win_rect']&65535
        assert kernel<end<0x4000
        needle=bytes.fromhex('afe01a2ae030')
        offset=raw.find(needle,kernel,end)
        if offset<0:
            offset=raw.index(needle,449*16384,450*16384)
        self.bank=offset//16384
        self.pc=(offset&16383)+(16384 if self.bank else 0)+3
        self.low_hooks=[]
        self.alias_before=bytes(gb.memory[self.bank&255,0x4000:0x7fff])+bytes([gb.memory[self.bank&255,0x7fff]]) if self.bank>255 else None
        self.callback=callback
        def entry(_):
            try:gb.hook_deregister(self.bank,self.pc)
            except (ValueError,KeyError):pass
            gb.hook_register(self.bank,self.pc,callback,None)
        def leave(_):
            try:gb.hook_deregister(self.bank&255,self.pc)
            except (ValueError,KeyError):pass
        if self.bank>255:
            gb.hook_register(0,kernel,entry,None)
            self.low_hooks.append((0,kernel))
            pc=kernel
            while pc<end:
                op=raw[pc]
                if op==0xd9:
                    gb.hook_register(0,pc,leave,None)
                    self.low_hooks.append((0,pc))
                pc+=3 if op in OP3 else 2 if op in OP2 else 1
        else:
            gb.hook_register(self.bank,self.pc,callback,None)

    def close(self):
        for bank,pc in [(self.bank,self.pc),*(([(self.bank&255,self.pc)]) if self.bank>255 else []),*self.low_hooks]:
            try:self.gb.hook_deregister(bank,pc)
            except (ValueError,KeyError):pass
        if self.alias_before is not None:
            actual=bytes(self.gb.memory[self.bank&255,0x4000:0x7fff])+bytes([self.gb.memory[self.bank&255,0x7fff]])
            assert actual==self.alias_before, 'PyBoy high-bank observer changed low-ROM alias'
