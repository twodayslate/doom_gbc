#ifndef PLANE_POOL_H
#define PLANE_POOL_H
/* Scratch lasts only until the planeline pass finishes, before actor blend. */
#define PLANE_POOL_USED (*(uint8_t *)0xb2d7u)
#define PLANE_POOL_RESERVED (*(uint8_t *)0xb2d8u)
#define PLANE_POOL_READY (*(uint8_t *)0xb2dcu)
uint8_t publish_plane_pool(uint16_t cell) BANKED;
#endif
