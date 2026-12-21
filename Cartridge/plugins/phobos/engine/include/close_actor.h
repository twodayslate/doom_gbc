#ifndef CLOSE_ACTOR_H
#define CLOSE_ACTOR_H
#include "billboard.h"
typedef struct {
    Rom next;
    int16_t left, top;
    uint8_t count;
} CloseActor;
void close_actor_begin(CloseActor *batch, const Billboard *pic, uint8_t frame, uint8_t available) BANKED;
void close_actor_piece(CloseActor *batch, Billboard *pic) BANKED;
#endif
