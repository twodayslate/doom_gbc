#ifndef CEILING_REGIONS_H
#define CEILING_REGIONS_H
/* SRAM1: flat-face writer endsA0D2, ray epochs beginA100. These45 bytes
   belong to one native render WRAM page and expire on its next reset. */
#define FEATURE_CEILING_BOUNDS ((uint8_t *)0xa0d3u)
#define FEATURE_CEILING_INVALID ((uint8_t *)0xa0fbu)
#define FEATURE_CEILING_HEIGHT (*(uint8_t *)0xa0feu)
#define FEATURE_CEILING_STATE (*(uint8_t *)0xa0ffu)
#define FEATURE_CEILING_PRESENT 128u
#define FEATURE_CEILING_AMBIGUOUS 64u
/* Current render WRAM page: skip all recorder calls until a red span exists. */
#define FEATURE_CEILING_SEEN (*(uint8_t *)0xd5fcu)
void record_feature_ceiling_span(uint16_t rows,uint8_t sector) BANKED;
/* Inclusive/exclusive LCD rows. Absent/ambiguous/wrong-page returnsFFFF.
   Reader entry/return SRAM3; recorder entry/return SRAM0. */
uint16_t read_feature_ceiling_bounds(uint8_t col) BANKED;
uint8_t feature_ceiling_height(void) BANKED;
#endif
