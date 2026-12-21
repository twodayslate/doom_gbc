#ifndef THING_SOLIDITY_H
#define THING_SOLIDITY_H
#include "doom.h"

static inline uint8_t solid_radius(const Thing *o) {
    if (o->kind < 6) return !o->state ? 0 : o->kind==3 ? 30 : o->kind==4 ? 24 : 20;
    if (o->kind == 20) return o->state >= 128 ? 0 : 10;
    return o->kind==21 || o->kind==27 || o->kind==39 || o->kind==40 ? 16 : 0;
}
#endif
