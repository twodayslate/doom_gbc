void clip_flat_faces_to_planes(uint8_t col,uint16_t high_scale) BANKED {
    if (!(FLAT_FACE_PENDING&128)) return;
    uint16_t low_scale=*(uint16_t *)0xafc8u;
    uint8_t low_in_range=*(uint16_t *)0xafcau==0;
    for (uint8_t slot=flat_face_first(col,3);slot<FLAT_FACE_SLOTS;slot=flat_face_next(slot,3)) {
        uint8_t record=*flat_face_field(slot,0);
        if (record&(FLAT_FACE_CONSUMED|FLAT_FACE_CONFLICT)) continue;
        uint8_t row=record&15;
        if (row<7 || row>=14) continue;
        uint8_t shape=*flat_face_field(slot,1),lo=shape&7,hi=((shape>>3)&7)+1;
        uint8_t bin=*flat_face_field(slot,5);
        /* Source inverse-depth lookup truncation can move the stored bin
           past the true face. Bound that error before claiming a floor is
           nearer; direct/native depths receive the same conservative test. */
        uint8_t uncertainty=1+(((uint16_t)bin*bin)>>13);
        uint16_t depth=bin>uncertainty ? (uint16_t)(bin-uncertainty)*4u : 0;
        if (!depth) continue;
        /* Fine rows start at56. The opaque minimum's extra row of coverage
           is not evidence that a horizontal point is in front of a face. */
        uint16_t sample=(uint16_t)(row*8u+lo-56u)*depth;
        for (uint8_t y=lo;y<hi;++y,sample+=depth) {
            uint8_t bit=1u<<y;
            for (uint8_t half=0;half<2;++half) {
                uint8_t at=row-7+half*8;
                if (!(((uint8_t *)0xaec0u)[at]&bit) ||
                    (((uint8_t *)0xae90u)[at]&bit)) continue;
                uint8_t dry=((uint8_t *)0xae80u)[at]&bit;
                if (dry ? sample>high_scale : low_in_range && sample>low_scale) {
                    FLAT_FACE_FLOOR_MASKS[slot*2+half]|=bit;
                    *flat_face_field(slot,0)=record|FLAT_FACE_CURRENT_BG;
                }
            }
        }
    }
}
