#ifndef FLAT_FACE_CONTRAST_H
#define FLAT_FACE_CONTRAST_H
#include <gb/gb.h>
#include <stdint.h>
/* Composition-only SRAM3 overlay, after plane contours/floor-mask clipping and
   before grille/actor packing. Fine DRY/RISER/VALID rows have expired here.
   AE70..7F source phase, AA prefix/masks, BFD0 palette32 and AF00 face pixels
   remain separate. The next fine/actor phase may reuse this entire overlay. */
#define FLAT_CONTRAST_TOP (*(uint8_t *)0xaeb0u)
#define FLAT_CONTRAST_END (*(uint8_t *)0xaeb1u)
#define FLAT_CONTRAST_LEFT (*(uint8_t *)0xaeb2u)
#define FLAT_CONTRAST_RIGHT (*(uint8_t *)0xaeb3u)
#define FLAT_CONTRAST_LIGHT (*(uint8_t *)0xaeb4u)
#define FLAT_CONTRAST_CODE (*(uint8_t *)0xaeb5u)
#define FLAT_CONTRAST_PALETTE (*(uint8_t *)0xaef9u)
#define FLAT_CONTRAST_VALID (*(uint8_t *)0xaefdu)
/* Input metadata above; reads native saved background BF80 and actual G
   palette state. Retains current AF00 pixels when already adequate, unknown
   live actor-overlay palette, or no adequate candidate. Never changes spans,
   masks, target palettes, source light or the caller's existing fallback. */
void adapt_flat_face(void) BANKED;
#endif
