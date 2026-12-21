static uint8_t project_segment(void) {
    read_vertex(SEG->a,A);
    read_vertex(SEG->b,B);
    if (A->z<=0 && B->z<=0) return 0;
    S->dx=(int16_t)(B->x-A->x);
    S->dy=(int16_t)(B->y-A->y);
    if (!S->dx && !S->dy) return 0;
    if (!S->dx) { S->nx=S->dy<0?-1:1;S->ny=0; }
    else if (!S->dy) { S->nx=0;S->ny=S->dx<0?1:-1; }
    else {
        uint16_t a=S->dx<0?-S->dx:S->dx;
        uint16_t b=S->dy<0?-S->dy:S->dy;
        while (b) { uint16_t remainder=a%b;a=b;b=remainder; }
        S->nx=S->dy/(int16_t)a;
        S->ny=-S->dx/(int16_t)a;
    }
    if (!S->ny) {
        S->plane=(int16_t)(A->x-G.x);
        if (S->nx<0) S->plane=-S->plane;
    } else if (!S->nx) {
        S->plane=(int16_t)(A->y-G.y);
        if (S->ny<0) S->plane=-S->plane;
    } else {
        S->plane=shore_multiply16(S->nx,(int16_t)(A->x-G.x))+
                 shore_multiply16(S->ny,(int16_t)(A->y-G.y));
    }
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
