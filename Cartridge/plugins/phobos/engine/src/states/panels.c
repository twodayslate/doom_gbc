#pragma bank 255
#include "doom.h"
static const char *const titles[] = {"HANGAR",           "NUCLEAR PLANT",  "TOXIN REFINERY",
                                     "COMMAND CONTROL",  "PHOBOS LAB",     "CENTRAL PROCESSING",
                                     "COMPUTER STATION", "PHOBOS ANOMALY", "MILITARY BASE"};
static void video_text(uint8_t x, uint8_t y, const char *s) {
    uint8_t *dst = (uint8_t *)0x9800 + (uint16_t)y * 32 + x;
    while (*s && x < 20) {
        uint8_t c = *s++;
        if (c < 32 || c > 95)
            c = 32;
        while (STAT_REG & 2) {
        }
        VBK_REG = 0;
        *dst = 180 + c - 32;
        while (STAT_REG & 2) {
        }
        VBK_REG = 1;
        *dst++ = 7;
        ++x;
    }
    VBK_REG = 0;
}
void map_view_label(void) BANKED {
    const char *label = " A  TEXTURED        ";
    if (view_mode == VIEW_DITHERED) label = " A  DITHERED        ";
    if (view_mode == VIEW_DITHERED_COLOR) label = " A  DITHERED + COLOR";
    if (view_mode == VIEW_GEOMETRY) label = " A  GEOMETRY ONLY   ";
    if (view_mode == VIEW_FAST) label = " A  FAST PLAY       ";
    if (view_mode == VIEW_PROJECTED) label = " A  TEXTURED PLAY   ";
    if (view_mode == VIEW_SHARED) label = " A  SHARED TILES    ";
    video_text(0, 16, label);
    if (G.mode == TITLE) video_text(1, 16, "B");
}
void game_panel(void) BANKED {
    IE_REG=TIM_IFLAG;
    G.pending_buffer=0;
    NR12_REG=0;NR22_REG=0;G.last_low=G.last_high=255;
    char label[21] = "E1M1  ";
    uint8_t n = G.mission;
    if (G.mode == MAP) {
        video_screen(&G.level.automap);
        map_view_label();
        video_text(0, 17, "  START  RETURN     ");
        return;
    }
    if (G.mode == TITLE) {
        video_screen(&G.images[0]);
        video_text(2, 15, "START  NEW GAME");
        map_view_label();
        video_text(1, 17, "SELECT MISSION MENU");
        return;
    }
    if (G.mode == ENDING) {
        show_finale();
        return;
    }
    video_screen(&G.images[2]);
    if (G.mode == MENU) {
        n = G.choice;
        label[3] = '1' + n;
        video_text(2, 2, "MISSION SELECT");
        video_text(2, 5, label);
        video_text(1, 7, titles[n]);
        video_text(1, 12, "LEFT / RIGHT  MAP");
        video_text(1, 14, "A DEPLOY  B BACK");
        video_text(1, 16, "SELECT  CONTINUE");
        return;
    }
    if (G.mode == INPUT_FAULT) {
        video_text(1, 5, "GAME CANNOT KEEP UP");
        video_text(2, 12, "A  RESTART MAP");
        video_text(2, 14, "B  TITLE SCREEN");
        return;
    }
    if (G.mode == DEAD) {
        video_text(2, 5, "YOU DIED");
        video_text(2, 12, "A  RESTART MAP");
        video_text(2, 14, "B  TITLE SCREEN");
        return;
    }
    video_text(1, 3, titles[n]);
    video_text(1, 5, "FINISHED");
    video_text(1, 7, "KILLS");
    video_text(1, 8, "ITEMS");
    video_text(1, 9, "SECRETS");
    video_text(1, 11, "TIME");
    video_text(1, 12, "PAR");
    video_text(1, 14, "A/B STATS  START >");
}

#include "episode_totals.inc"
typedef struct {
    uint8_t stage, pause, last, clock;
    uint16_t count, goal[5];
} Tally;
#define TALLY (*(Tally *)0xcdf2u)
static uint8_t percent(uint16_t n, uint16_t total) {
    return total ? (uint32_t)n * 100 / total : 0;
}
void start_tally(void) BANKED {
    static const uint8_t par[] = {30,75,120,90,165,180,180,30,165};
    TALLY.stage = TALLY.clock = 0;
    TALLY.pause = 35;
    TALLY.count = 65535u; /* Doom's first counter starts at -1. */
    TALLY.last = WEAPON.timer_now;
    TALLY.goal[0] = percent(G.kills,G.monsters);
    TALLY.goal[1] = percent(G.items,stat_totals[G.mission][0]);
    TALLY.goal[2] = percent(FOUND_SECRETS,stat_totals[G.mission][1]);
    TALLY.goal[3] = G.seconds;
    TALLY.goal[4] = par[G.mission];
}
static void show_count(uint8_t row, uint16_t value) {
    char label[] = "000%";
    if (row < 3) {
        label[0] = '0' + value/100;
        label[1] = '0' + value/10%10;
        label[2] = '0' + value%10;
        video_text(12,7+row,label);
    } else {
        char time[] = "000:00";
        uint16_t minutes = value/60;
        time[0] = '0' + minutes/100%10;
        time[1] = '0' + minutes/10%10;
        time[2] = '0' + minutes%10;
        time[4] = '0' + value%60/10;
        time[5] = '0' + value%10;
        video_text(12,8+row,time);
    }
}
void tick_tally(void) BANKED {
    if (TALLY.stage>=4) return;
    uint8_t now = WEAPON.timer_now, elapsed = now - TALLY.last;
    TALLY.last = now;
    while (elapsed-- && TALLY.stage < 4) {
        ++TALLY.clock;
        if (TALLY.pause) { --TALLY.pause; continue; }
        uint8_t stage = TALLY.stage;
        uint16_t goal = TALLY.goal[stage];
        if (stage == 3 && TALLY.goal[4] > goal) goal = TALLY.goal[4];
        uint16_t step = stage == 3 ? 3 : 2;
        if (TALLY.count != 65535u && goal - TALLY.count < step) TALLY.count = goal;
        else TALLY.count += step;
        if (TALLY.count > goal) TALLY.count = goal;
        if (!(TALLY.clock & 3)) play_sound(SFX_PISTOL);
        show_count(stage,TALLY.count <= TALLY.goal[stage] ? TALLY.count : TALLY.goal[stage]);
        if (stage == 3) show_count(4,TALLY.count <= TALLY.goal[4] ? TALLY.count : TALLY.goal[4]);
        if (TALLY.count >= goal) {
            play_sound(SFX_BAREXP);
            ++TALLY.stage;
            TALLY.pause = 35;
            TALLY.count = 65535u;
        }
    }
}

/* Attack and Use accelerate the counters, then show the upcoming mission.
   Start remains the cartridge shortcut for players repeating a level. */
uint8_t advance_tally(uint8_t just) BANKED {
    if (just & J_START) return 1;
    uint8_t press = just & (J_A|J_B);
    if (TALLY.stage==5) {
        if (press || (uint8_t)(WEAPON.timer_now-TALLY.last)>=4*35) return 1;
    } else if (press && TALLY.stage==4) {
        TALLY.stage=5;
        TALLY.last=WEAPON.timer_now;
        video_screen(&G.images[2]);
        video_text(1,5,"ENTERING");
        video_text(1,8,titles[G.choice]);
        play_sound(SFX_SGCOCK);
    } else if (press) {
        TALLY.stage=4;
        for (uint8_t i=0;i<5;++i) show_count(i,TALLY.goal[i]);
        play_sound(SFX_BAREXP);
    }
    return 0;
}

#include "map_arrows.inc"
void map_marker(void) BANKED {
    static const palette_color_t colors[] = {0, RGB(3,4,5), RGB(31,22,5), RGB(31,31,24)};
    uint8_t x = G.level.mapx + ((uint32_t)G.x * G.level.mapscale >> 16);
    uint8_t y = G.level.mapy + ((uint32_t)G.y * G.level.mapscale >> 16);
    uint8_t direction = (uint8_t)(G.yaw + 8) >> 4;
    volatile uint8_t *oam = (volatile uint8_t *)0xfe00;

    memcpy((void *)0x8f60, map_arrows[direction], sizeof(map_arrows[0]));
    set_sprite_palette(0, 1, colors);
    memset((void *)oam, 0, 160);
    /* Two 8x16 strips, with pixel (7,7) anchored at the player's map position. */
    oam[0] = oam[4] = y + 9;
    oam[1] = x + 1;
    oam[2] = 246;
    oam[5] = x + 9;
    oam[6] = 248;
}
