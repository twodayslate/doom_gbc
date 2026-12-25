/* Isolated native projection check. Original test patterns only. */
#include <gb/gb.h>
#include <gb/cgb.h>
#include "optics.h"
#include "patterns.h"

static const palette_color_t room[] = {
    RGB(2,3,6), RGB(5,9,13), RGB(9,17,19), RGB(13,30,27),
    RGB(2,3,6), RGB(3,6,9), RGB(14,23,25), RGB(25,29,30),
    RGB(2,3,6), RGB(3,6,9), RGB(14,23,25), RGB(13,30,27)
};
static const palette_color_t amber[] = {RGB(0,0,0),RGB(13,5,2),RGB(31,13,3),RGB(31,28,15)};
static uint8_t window_map[80], inks[80];
static void text(uint8_t offset,const char *s) {
    while (*s) window_map[offset++]=glyph[(uint8_t)*s++];
}
static uint8_t age, before, barrier;
static int8_t pan;
static uint16_t range;
static void hud(void) {
    uint8_t i;
    for (i=0;i<80;i++) {
        window_map[i]=glyph[' '];
        inks[i]=i<20 ? 2 : 1;
    }
    text(1,before?"PINHOLE":"ANGULAR");
    text(10,"RANGE");
    text(21,"A MODE    B WALL");
    text(41,"LR PAN    UD DEPTH");
    text(61,barrier?"GATE CLOSED":"GATE OPEN");
    window_map[16]=glyph['0'+range/100];
    window_map[17]=glyph['0'+(range/10)%10];
    window_map[18]=glyph['0'+range%10];
    VBK_REG=1;
    set_win_tiles(0,0,20,4,inks);
    VBK_REG=0;
    set_win_tiles(0,0,20,4,window_map);
}
static void beacon(uint8_t i,int8_t angle,uint16_t z,uint8_t span) {
    int16_t screen=80+(int16_t)planar[112+angle];
    uint8_t n=4*i;
    uint8_t j;
    uint8_t visible=before ? z<=176 : scenery_in_range(z,z,scenery_limit(span));
    if (!before) screen=panorama_x(screen);
    /* The central gate is opaque at depth 192. Never draw through it. */
    if (i==1 && barrier && z>192) visible=0;
    if (!visible || screen< -8 || screen>=168) {
        for(j=0;j<4;j++) hide_sprite(n+j);
        return;
    }
    uint16_t projected=80u*span/z;
    uint8_t model=projected<9 ? 0 : projected>=16 ? 4 : (projected-7)>>1;
    uint8_t y= (uint8_t)(48+2200u/z);
    for(j=0;j<4;j++) {
        set_sprite_tile(n+j,192+model*4+j);
        move_sprite(n+j,(uint8_t)(screen+8*(j&1)),y+8+4*(j&2));
    }
}
static void gate(void) {
    uint8_t x,y;
    uint8_t wall[20];
    for(y=0;y<5;y++) for(x=0;x<4;x++)
        wall[4*y+x]=barrier ? GATE_TILE : panels[(5+y)*32+14+x];
    set_bkg_tiles(14,5,4,5,wall);
}
static void view(void) {
    int8_t shift=pan*5>>1;
    SCX_REG=48+shift;
    beacon(0,-56-shift,160,26);
    beacon(1,-shift,range,52);
    beacon(2,56-shift,160,26);
}
void main(void) {
    uint8_t held,last=0;
    DISPLAY_OFF;
    set_bkg_palette(0,3,room);
    set_sprite_palette(0,1,amber);
    set_bkg_data(0,sizeof(patterns)/16,patterns);
    set_sprite_data(192,sizeof(beacons)/16,beacons);
    set_bkg_tiles(0,0,32,14,panels);
    move_win(7,112);
    range=352;
    view(); hud();
    SHOW_BKG; SHOW_WIN; SHOW_SPRITES;
    DISPLAY_ON;
    for (;;) {
        vsync();
        held=joypad();
        if ((held&~last)&J_A) {before^=1;hud();}
        if ((held&~last)&J_B) {barrier^=1;gate();hud();}
        if (held!=last) age=0;
        if (!(age++&3)) {
            if ((held&J_LEFT) && pan>-16) --pan;
            if ((held&J_RIGHT) && pan<16) ++pan;
            if ((held&J_UP) && range>128) {range-=8;hud();}
            if ((held&J_DOWN) && range<400) {range+=8;hud();}
            if (held&J_START) {pan=0;range=352;before=0;barrier=0;gate();hud();}
        }
        view();
        last=held;
    }
}
