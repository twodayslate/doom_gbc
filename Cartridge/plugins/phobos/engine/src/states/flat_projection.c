#pragma bank 255
#include "billboard.h"
#include "flat_poses.inc"
#include "patch_tops.inc"

static uint8_t clip_column(uint8_t col, uint8_t z) {
    uint8_t count = ((uint8_t *)0xd3c0)[col];
    const uint8_t *p = (uint8_t *)0xd280 + ((uint16_t)col << 4);
    const uint8_t *floor = (uint8_t *)0xd540 + 8u*col;
    uint8_t row = 112;
    while (count--) {
        if (p[0] < z && p[1] < row && CLIP_SUPPORT < *floor) row = p[1];
        ++floor;
        p += 2;
    }
    return row;
}

uint8_t floor_clip_row(uint8_t col, uint16_t depth) BANKED {
    uint8_t previous = SVBK_REG;
    SVBK_REG = 7;
    uint8_t row = clip_column(col,(depth-2)>>2);
    SVBK_REG = previous;
    return row;
}

uint16_t floor_clip_span(uint16_t span, uint16_t depth) BANKED {
    uint8_t first=span, last=span>>8, z=(depth-2)>>2;
    SVBK_REG = 7;
    uint8_t high=112, low=0;
    do {
        uint8_t cap=clip_column(first,z);
        if (cap<high) high=cap;
        if (cap>low) low=cap;
    } while (++first<=last);
    SVBK_REG = 5;
    return ((uint16_t)low<<8)|high;
}

/* Source-patch bounds decide whether anything can clear the foreground.
   A padded or enlarged native pose can otherwise leak ink over a crest
   by one LCD row even after the hardware strips have been cropped. */
uint8_t patch_above_crest(const Seen *actor, int16_t eye, uint8_t row) BANKED {
    uint8_t index = actor->kind < 6 ? 6*actor->kind + actor->pose : 30 + actor->kind;
    /* The first opaque row is exclusive. The last visible LCD sample is
       centered half a pixel above that boundary. */
    int16_t last_center = 2 * ((int16_t)row - 56 - (int8_t)VIEW_PITCH_NEG) - 1;
    return (int32_t)last_center * actor->depth >= (int32_t)(eye - patch_top[index]) * 214;
}

typedef struct { Rom image; uint8_t shape; int8_t dx, dy; } ProjectedPose;
typedef struct { Rom image; uint8_t w, h; int8_t left, top; uint8_t ramp; } Patch;

void project_flat_actor(Billboard *p, uint8_t kind, uint8_t pose) BANKED {
    uint8_t index = kind < 6 ? 6*kind + pose : 30 + kind;
    uint16_t z = p->depth;
    uint8_t size;
    if (z < 640) size = depth_pose[(uint8_t)ACTOR_BIN(z)];
    else size = far_depth_pose[(uint8_t)(z >> 4) - 40u];
    /* A Fast Play OBJ gets its colors from the strip attributes.
       Cache only immutable atlas descriptors, never the projection,
       screen position, visibility, or ownership of a hardware tile. */
    if (CACHED_VIEW(view_mode)) {
        typedef struct { uint8_t index,size; ProjectedPose pose; } Entry;
        typedef char PoseEntrySize[sizeof(Entry)==8 ? 1 : -1];
        uint8_t hash=(index^size)&15;
        Entry *e=((Entry *)0xd700u)+hash;
        if (e->index!=index || e->size!=size) {
            copy_rom(flat_poses+index,(uint16_t)size*sizeof(ProjectedPose),&e->pose,sizeof(ProjectedPose));
            e->index=index;
            e->size=size;
        }
        if (!e->pose.shape) { p->raw=1; return; }
        p->x+=e->pose.dx;
        p->foot+=e->pose.dy;
        p->cols=e->pose.shape>>4;
        p->rows=e->pose.shape&15;
        p->width=p->cols*8;
        p->height=p->rows*16;
        p->key=size;
        p->image=e->pose.image;
        return;
    }
    ProjectedPose sample;
    copy_rom(flat_poses + index, (uint16_t)size*sizeof(sample), &sample, sizeof(sample));
    if (sample.shape) {
        p->x += sample.dx;
        p->foot += sample.dy;
        p->cols = sample.shape >> 4;
        p->rows = sample.shape & 15;
        p->width = p->cols*8;
        p->height = p->rows*16;
        p->key = size;
        p->image = sample.image;
        /* The native strips use the original patch's selected ramp, including
           the Imp's brown ramp. The compositor must choose that same ramp. */
        copy_rom(&flat_originals, (uint16_t)index*sizeof(Patch)+offsetof(Patch,ramp), &p->palette, 1);
        return;
    }
    /* Very near patches exceed one native OBJ slot. Clip the projected
       rectangle before sampling its original pixels in the BG compositor. */
    Patch patch;
    copy_rom(&flat_originals, (uint16_t)index*sizeof(patch), &patch, sizeof(patch));
    p->width = (patch.w*80u + z/2) / z;
    p->height = (patch.h*107u + z/2) / z;
    p->x += ((int16_t)patch.w - 2*patch.left)*40/(int16_t)z;
    p->foot += ((int16_t)patch.h - patch.top)*107/(int16_t)z;
    p->source_width = patch.w;
    p->source_height = patch.h;
    p->palette = patch.ramp;
    p->image = patch.image;
    p->raw = 1;
    p->cols = p->rows = p->key = 0;
}
