#ifndef HEARING_CACHE_H
#define HEARING_CACHE_H
/* WRAM5 DD DC..DD FC follows the stationary sprite snapshot and
   precedes the input queue at DE00. Only normal, open portals form
   an equivalence class. A path across a sound blocker cannot be reused. */
#define OPEN_AREAS ((uint8_t *)0xdddcu)
#define OPEN_AREAS_VALID (*(uint8_t *)0xddfcu)
static inline void invalidate_hearing(void) {
    uint8_t bank=SVBK_REG;
    SVBK_REG=5;
    OPEN_AREAS_VALID=0;
    SVBK_REG=bank;
}
#endif
