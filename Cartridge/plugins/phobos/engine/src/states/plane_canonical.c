#pragma bank 255
#include "doom.h"

/* Camera semantics use original sectors. The ray/plane directory instead
   uses the exact aliases selected by the importer for static grid cells. */
uint8_t canonical_plane_sector(uint8_t sector) BANKED {
    /* Bank504 is data-only. The upper-bank reader restores both MBC5 bits
       atomically with respect to the PCM interrupt; ordinary banked code
       remains in the lower256 banks. */
    static const Rom data={248,(const uint8_t *)0xc000};
    uint8_t result;
    copy_rom(&data,((uint16_t)G.mission<<8)|sector,&result,1);
    return result;
}
