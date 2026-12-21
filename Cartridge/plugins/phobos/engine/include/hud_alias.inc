/* Identical native HUD bitplanes share storage while retaining each cell's
   palette. Upper and lower numeral halves are mapped independently. */
static uint8_t hud_pattern(uint8_t id) {
    switch (id) {
    case 156: case 157: return 144;
    case 147: return 146;
    case 178: case 187: case 207: return 158;
    case 160: return 159;
    case 162: case 163: return 161;
    case 180: case 184: return 179;
    default: return id;
    }
}
