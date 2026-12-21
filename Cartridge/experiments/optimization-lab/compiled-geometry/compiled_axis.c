static uint8_t project_segment(void) {
    read_vertex(SEG->a,A);
    read_vertex(SEG->b,B);
    if (A->z<=0 && B->z<=0) return 0;
    S->nx=DESC->nx;S->ny=DESC->ny;
    if (!DESC->ny) {
        S->plane=DESC->plane;
        if (DESC->nx<0) S->plane+=(int32_t)G.x; else S->plane-=(int32_t)G.x;
    } else if (!DESC->nx) {
        S->plane=DESC->plane;
        if (DESC->ny<0) S->plane+=(int32_t)G.y; else S->plane-=(int32_t)G.y;
    } else S->plane=DESC->plane-shore_multiply16(S->nx,(int16_t)G.x)-shore_multiply16(S->ny,(int16_t)G.y);
    if (S->plane<=0) return 0;
    S->start=A->z>0?A->screen:-64;
    S->end=B->z>0?B->screen:224;
    if (S->start>=S->end || S->end<=4 || S->start>156) return 0;
    if (!S->ny) {
        S->along=S->nx<0 ? -(int32_t)S->cs : S->cs;
        S->across=S->nx<0 ? S->sn : -(int32_t)S->sn;
    } else if (!S->nx) {
        S->along=S->ny<0 ? -(int32_t)S->sn : S->sn;
        S->across=S->ny<0 ? -(int32_t)S->cs : S->cs;
    } else {
        S->along=shore_multiply16(S->nx,S->cs)+shore_multiply16(S->ny,S->sn);
        S->across=shore_multiply16(S->ny,S->cs)-shore_multiply16(S->nx,S->sn);
    }
    return 1;
}
