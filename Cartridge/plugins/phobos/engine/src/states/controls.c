#pragma bank 255
#include "doom.h"
void frame_wait(void) BANKED {
    if (LCDC_REG & 128) {
        /* Rendering a crowd can cross VBlank before we wait for the next
           one. Sample that refresh's input while a one-frame tap is held. */
        if (IF_REG & 1) poll_controls();
        while (LY_REG >= 144) {
        }
        while (LY_REG < 144) {
        }
    }
}
/* A short tap can begin and end between two VBlank polls during a crowded
   draw. Credit it on release only if the clock never counted its hold. */
static uint8_t track_turn(uint8_t direction) {
    /* Gameplay consumes the timer's complete command FIFO. Physical polls
       may latch UI edges but must never add an unhistorical camera turn. */
    G.sampled_turn=direction;
    G.unclocked_turn=0;
    G.turn_pending=0;
    return direction;
}
void sample_aim(void) BANKED {
    if (IF_REG & 1) poll_controls();
    else if (G.mode == PLAY) track_turn(joypad() & (J_LEFT | J_RIGHT | J_B));
}
void poll_controls_banked(void) BANKED {
    uint8_t refreshes=1;
    if (IE_REG & VBL_IFLAG) {
        uint8_t now=GEOMETRY_REFRESH;
        refreshes=now-GEOMETRY_SEEN;
        if (!refreshes) return;
        GEOMETRY_SEEN=now;
    } else if (!(IF_REG & 1)) return;
    {
        uint8_t keys = joypad();
        __asm
            push hl
            ld hl,#0xff0f
            res 0,(hl)
            pop hl
        __endasm;
        uint8_t direction = keys & (J_LEFT | J_RIGHT | J_B);
        if (G.mode == PLAY) direction = track_turn(direction);
        G.latched |= keys & ~G.clock_keys;
        G.clock_keys = keys;
        G.clock+=refreshes;
    }
}

void finish_frame_banked(void) BANKED {
    if (G.pending_buffer && !geometry_only) {
        uint8_t wram = SVBK_REG;
        video_present();
        SVBK_REG = wram;
    }
}
