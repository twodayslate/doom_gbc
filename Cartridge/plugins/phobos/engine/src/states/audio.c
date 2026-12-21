#pragma bank 255
#include "doom.h"
#include "notes.inc"
void music_tick(uint8_t frames) BANKED {
    uint8_t notes[2];
    uint16_t f;
    G.music_delay += frames;
    if (G.music_delay < 6 || !G.songlen)
        return;
    G.songpos += G.music_delay / 6;
    G.music_delay %= 6;
    if (G.songpos >= G.songlen)
        G.songpos = 0;
    copy_rom(&G.level.song, 2 + G.songpos * 2, notes, 2);
    if (notes[0] != G.last_low) {
        if (notes[0]) {
            f = note_reg[notes[0]];
            NR21_REG = 0x80;
            NR22_REG = 0x60;
            NR23_REG = f;
            NR24_REG = 0x80 | (f >> 8);
        } else
            NR22_REG = 0;
        G.last_low = notes[0];
    }
    if (notes[1] != G.last_high) {
        if (notes[1]) {
            f = note_reg[notes[1]];
            NR10_REG = 0;
            NR11_REG = 0x40;
            NR12_REG = 0x40;
            NR13_REG = f;
            NR14_REG = 0x80 | (f >> 8);
        } else
            NR12_REG = 0;
        G.last_high = notes[1];
    }
}
