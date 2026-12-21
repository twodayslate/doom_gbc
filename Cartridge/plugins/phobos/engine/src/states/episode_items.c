#pragma bank 255
#include "doom.h"
#include "episode_pickups.inc"
BANKREF_EXTERN(episode_items)
BANKREF(episode_items)
uint8_t extra_picture(uint8_t kind, uint8_t size, Rom *image) BANKED {
    uint8_t i = (kind-34)*4 + size;
    image->bank = BANK(episode_items);
    image->ptr = pickup_bytes + pickup_images[i];
    return pickup_shapes[i];
}
void load_pickups(void) BANKED {
    uint8_t first = pickup_starts[G.mission], count = pickup_starts[G.mission+1]-first;
    SVBK_REG = 4;
    memcpy(THINGS+G.level.objects,extras+first,(uint16_t)count * sizeof(Thing));
    G.level.objects += count;
}
uint8_t give_ammo(uint8_t slot, uint8_t amount) BANKED {
    uint16_t maximum = (slot ? 50u : 200u) << !!BACKPACK;
    uint16_t have = G.ammo[slot] + (slot ? 0 : BULLET_RESERVE);
    if (have >= maximum) return 0;
    if (!have) {
        if (!slot && !G.weapon) WEAPON.pending = (G.owned & 8) ? 3 : 1;
        if (slot==1 && G.weapon<2 && (G.owned&4)) WEAPON.pending=2;
        if (slot==2 && !G.weapon && (G.owned&16)) WEAPON.pending=4;
    }
    have += amount;
    if (have > maximum) have = maximum;
    if (!slot) BULLET_RESERVE = have > 255 ? have-255 : 0;
    G.ammo[slot] = have > 255 ? 255 : have;
    return 1;
}
