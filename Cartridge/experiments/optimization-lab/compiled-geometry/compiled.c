static uint8_t project_segment(void) {
    read_vertex(SEG->a,A);
    read_vertex(SEG->b,B);
    if (A->z<=0 && B->z<=0) return 0;
    S->nx=DESC->nx;S->ny=DESC->ny;
    S->plane=DESC->plane-shore_multiply16(S->nx,(int16_t)G.x)-shore_multiply16(S->ny,(int16_t)G.y);
    if (S->plane<=0) return 0;
    S->start=A->z>0?A->screen:-64;
    S->end=B->z>0?B->screen:224;
    if (S->start>=S->end || S->end<=4 || S->start>156) return 0;
    S->along=shore_multiply16(S->nx,S->cs)+shore_multiply16(S->ny,S->sn);
    S->across=shore_multiply16(S->ny,S->cs)-shore_multiply16(S->nx,S->sn);
    return 1;
}
