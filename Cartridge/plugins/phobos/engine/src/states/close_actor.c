#pragma bank 255
#include "close_actor.h"

/* Each entry is at the exact integer depth used by project_flat_actor.
   Native images split along their 8×16 strip grid share the same origin. */
void close_actor_begin(CloseActor *batch, const Billboard *pic, uint8_t frame, uint8_t available) BANKED {
    static const Rom directory = {334-256, (const uint8_t *)0xc000};
    uint16_t offset = (uint16_t)frame*80u + pic->depth-32u;
    copy_rom(&directory, 3u*offset, &batch->next, sizeof(Rom));
    if (!batch->next.bank) return;
    copy_rom(&batch->next, 0, &batch->count, 1);
    if (batch->count > available) {
        batch->count=0;
        return;
    }
    ++batch->next.ptr;
    batch->left=pic->x-(int16_t)(pic->width/2);
    batch->top=pic->foot-(int16_t)pic->height;
}
void close_actor_piece(CloseActor *batch, Billboard *pic) BANKED {
    struct { Rom image; uint8_t x,y,shape; } piece;
    copy_rom(&batch->next, 0, &piece, sizeof(piece));
    batch->next.ptr += sizeof(piece);
    --batch->count;
    pic->image=piece.image;
    pic->cols=piece.shape>>4;
    pic->rows=piece.shape&15;
    pic->width=pic->cols*8;
    pic->height=pic->rows*16;
    pic->x=batch->left+piece.x+pic->width/2;
    pic->foot=batch->top+piece.y+pic->height;
    pic->raw=0;
}
