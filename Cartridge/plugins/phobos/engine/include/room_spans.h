#ifndef ROOM_SPANS_H
#define ROOM_SPANS_H
#include "doom.h"

/* SRAM2: BARON_PAGES occupies BF00..BF5F and CONTACT_IDS BF60..BF9F.
   This final 64-byte allocation is persistent for one exact camera position;
   it is distinct from the radial distances in SRAM1 BF00..BFFF. */
#define ROOM_SPAN_OWNER_ADDR 0xbfa0u
#define ROOM_SPAN_OWNER_BYTES 64u
#define ROOM_SPAN_OWNERS ((uint8_t *)ROOM_SPAN_OWNER_ADDR)
typedef char RoomOwnersFollowContacts[(ROOM_SPAN_OWNER_ADDR == 0xbf60u + 32u * 2u) ? 1 : -1];
typedef char RoomOwnersFitSram[(ROOM_SPAN_OWNER_ADDR + ROOM_SPAN_OWNER_BYTES <= 0xc000u) ? 1 : -1];

#define ROOM_SPANS_ACTIVE (*(uint8_t *)0xd3f0u)
#define ROOM_SPANS_COMPLETE 2u
/* Packed Wall.shade keeps its original low two bits. These endpoint flags
   certify that the adjacent opaque run closes the same rectangle corner. */
#define ROOM_SPAN_CLOSED_FROM 16u
#define ROOM_SPAN_CLOSED_TO 32u

void reset_room_spans(void) BANKED;
void prepare_room_spans(void) BANKED;
#endif
