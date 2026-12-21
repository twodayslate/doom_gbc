#ifndef SHORE_POOL_H
#define SHORE_POOL_H
/* Scratch lasts only until the shoreline pass finishes, before actor blend. */
#define SHORE_POOL_USED (*(uint8_t *)0xb2d7u)
#define SHORE_POOL_RESERVED (*(uint8_t *)0xb2d8u)
#define SHORE_POOL_READY (*(uint8_t *)0xb2dcu)
uint8_t publish_shore_pool(uint16_t cell) BANKED;
#endif
