#pragma bank 255
#include "doom.h"

typedef struct { uint8_t bank; const uint8_t *ptr; uint16_t blocks; } Sample;
#include "sound_directory.inc"

/* CD00..CD5F are fixed WRAM below the stack and above all 255 possible
   sector records. Each voice is padded to eight bytes. */
typedef struct { Sample sample; uint8_t id, priority, pad; } Voice;
#define PLAYER (*(volatile Voice *)0xcd00u)
#define WORLD  (*(volatile Voice *)0xcd08u)
#define ALERTED ((uint8_t *)0xd640u) /* WRAM1 */
typedef char VoiceLayout[(sizeof(Voice)==8 && offsetof(Voice,id)==5) ? 1 : -1];

/* The two original slots retain their addresses for the fast one/two
   voice kernel. CE10..CE3F hold the six additional voice cursors. */
#define EXTRA ((volatile Voice *)0xce10u)
#define ORIGINS ((uint16_t *)0xce40u)
#define GAINS ((uint8_t *)0xce50u)
#define MIX_EXTENDED (*(volatile uint8_t *)0xce58u)
static volatile Voice *voice(uint8_t i) {
    return i==0 ? &PLAYER : i==1 ? &WORLD : EXTRA+(i-2);
}
/* Sixteen pending actor-state actions share fixed WRAM above the input clock.
   The mixer only reads CD00..CD5F. Keep every delay in original Doom tics. */
typedef struct { uint16_t actor; uint8_t sound, delay, priority; } Cue;
#define CUES ((Cue *)0xcd70u)
#define cue_count (*(uint8_t *)0xcdc0u)
#define player_sound (*(uint8_t *)0xcdc1u)
#define player_delay (*(uint8_t *)0xcdc2u)
#define rng_index (*(uint8_t *)0xcdc3u)
/* id Software's Doom gameplay random table (m_random.c). */
static const uint8_t random_table[256] = {
    0,   8, 109, 220, 222, 241, 149, 107,  75, 248, 254, 140,  16,  66 ,
    74,  21, 211,  47,  80, 242, 154,  27, 205, 128, 161,  89,  77,  36 ,
    95, 110,  85,  48, 212, 140, 211, 249,  22,  79, 200,  50,  28, 188 ,
    52, 140, 202, 120,  68, 145,  62,  70, 184, 190,  91, 197, 152, 224 ,
    149, 104,  25, 178, 252, 182, 202, 182, 141, 197,   4,  81, 181, 242 ,
    145,  42,  39, 227, 156, 198, 225, 193, 219,  93, 122, 175, 249,   0 ,
    175, 143,  70, 239,  46, 246, 163,  53, 163, 109, 168, 135,   2, 235 ,
    25,  92,  20, 145, 138,  77,  69, 166,  78, 176, 173, 212, 166, 113 ,
    94, 161,  41,  50, 239,  49, 111, 164,  70,  60,   2,  37, 171,  75 ,
    136, 156,  11,  56,  42, 146, 138, 229,  73, 146,  77,  61,  98, 196 ,
    135, 106,  63, 197, 195,  86,  96, 203, 113, 101, 170, 247, 181, 113 ,
    80, 250, 108,   7, 255, 237, 129, 226,  79, 107, 112, 166, 103, 241 ,
    24, 223, 239, 120, 198,  58,  60,  82, 128,   3, 184,  66, 143, 224 ,
    145, 224,  81, 206, 163,  45,  63,  90, 168, 114,  59,  33, 159,  95 ,
    28, 139, 123,  98, 125, 196,  15,  70, 194, 253,  54,  14, 109, 226 ,
    71,  17, 161,  93, 186,  87, 244, 138,  20,  52, 123, 251,  26,  36 ,
    17,  46,  52, 231, 232,  76,  31, 221,  84,  37, 216, 165, 212, 106 ,
    197, 242,  98,  43,  39, 175, 254, 145, 190,  84, 118, 222, 187, 136 ,
    120, 163, 236, 249
};
uint8_t doom_random(void) BANKED { return random_table[++rng_index]; }

void audio_init(void) BANKED {
    TAC_REG = 0;
    rng_index = 0;
    memset(&WEAPON, 0, sizeof(WeaponState));
    memset((void *)0xcd00, 0, 0x40);
    memset((void *)0xce10,0,0x50);
    NR30_REG = 0;
    NR32_REG = 0x20;
    NR33_REG = 0x40;
    TMA_REG = (KEY1_REG & 128) ? 160 : 208;
    TIMA_REG = TMA_REG;
    IF_REG &= ~TIM_IFLAG;
    IE_REG = TIM_IFLAG;
    TAC_REG = 7;
    enable_interrupts();
}

void audio_reset_level(void) BANKED {
    __critical {
        for (uint8_t i=0;i<8;++i) voice(i)->sample.bank=0;
        MIX_EXTENDED=0;
        NR30_REG = 0;
    }
    SVBK_REG=1; memset(ALERTED,0,48); SVBK_REG=4;
    cue_count = player_sound = 0;
}

/* S_StopSound(origin), then the first free channel, then the first
   channel with a numerically equal or lower-priority effect. */
static const uint8_t priorities[]={0,64,64,64,64,118,64,64,64,70,70,100,100,100,100,119,78,78,96,96,96,78,78,96,32,98,98,98,98,98,98,94,70,70,32,70,70,70,70,70,70,32,120,120,120,60,64,60,78,78};
void origin_sound(uint16_t origin,uint8_t id,uint16_t distance) BANKED {
    if (!id || (distance>=1200 && G.mission!=7)) return;
    if (distance>=1200) distance=1199;
    uint8_t free_slot=8,replace=8,slot=8;
    uint8_t priority=priorities[id];
    uint8_t gain=distance<=160 ? 8 : 1+(1199-distance)/130;
    /* The two full-gain slots use the low-cost sample mixer. Keep
       player feedback independent of the world sound priority queue. */
    if (CACHED_VIEW(view_mode)) {
        slot=origin==TARGET_PLAYER ? 0 : 1;
        volatile Voice *v=voice(slot);
        __critical {
            if (!v->sample.bank || ORIGINS[slot]==origin || v->priority>=priority) {
                v->sample=clips[id]; v->id=id; v->priority=priority;
                ORIGINS[slot]=origin;
                GAINS[slot]=8;
            }
        }
        return;
    }
    __critical {
        for (uint8_t j=0;j<8;++j) {
            uint8_t i=j;
            if (origin!=TARGET_PLAYER && j<2) i=1-j;
            volatile Voice *v=voice(i);
            if (!v->sample.bank) { if (free_slot==8) free_slot=i; }
            else if (ORIGINS[i]==origin) { slot=i; break; }
            else if (replace==8 && v->priority>=priority) replace=i;
        }
        if (slot==8) slot=free_slot!=8 ? free_slot : replace;
        if (slot!=8) {
            volatile Voice *v=voice(slot);
            v->sample=clips[id]; v->id=id; v->priority=priority;
            ORIGINS[slot]=origin; GAINS[slot]=gain;
            if (slot>=2 || gain!=8) MIX_EXTENDED=1;
        }
    }
}
void point_sound(uint16_t origin,uint8_t sound,uint16_t x,uint16_t y) BANKED {
    uint16_t dx=x>G.x ? x-G.x : G.x-x,dy=y>G.y ? y-G.y : G.y-y;
    origin_sound(origin,sound,dx>dy ? dx+(dy>>1) : dy+(dx>>1));
}
void sector_sound(uint8_t s,uint8_t sound) BANKED {
    Rom data={184+G.mission,(const uint8_t *)0xc000};
    uint16_t centers,xy[2];
    copy_rom(&data,126,&centers,2);
    copy_rom(&data,centers+4u*s,xy,4);
    point_sound(0x2000u+s,sound,xy[0],xy[1]);
}
void actor_sound(uint16_t id,uint8_t sound) BANKED {
    uint8_t bank=SVBK_REG;
    SVBK_REG=4; uint16_t x=THINGS[id].x,y=THINGS[id].y; SVBK_REG=bank;
    point_sound(id,sound,x,y);
}
void play_sound(uint8_t id) BANKED { origin_sound(TARGET_PLAYER,id,0); }
void world_sound(uint8_t id) BANKED { origin_sound(0xf000u,id,0); }
void change_saw(uint8_t weapon) BANKED {
    if (weapon == 5) play_sound(SFX_SAWUP);
    else for (uint8_t i=0;i<8;++i) {
        volatile Voice *v=voice(i);
        if (ORIGINS[i]==TARGET_PLAYER && (v->id==SFX_SAWIDL || v->id==SFX_SAWUP)) v->sample.bank=0;
    }
}
void saw_idle(void) BANKED {
    for (uint8_t i=0;i<8;++i) if (voice(i)->sample.bank && ORIGINS[i]==TARGET_PLAYER) return;
    play_sound(SFX_SAWIDL);
}
void monster_voice(uint16_t id, uint8_t kind, uint8_t event) BANKED {
    static const uint8_t attacks[] = {SFX_PISTOL,SFX_SHOTGN,SFX_FIRSHT,SFX_SGTATK,SFX_FIRSHT,SFX_PISTOL};
    static const uint8_t active[] = {SFX_POSACT,SFX_POSACT,SFX_BGACT,SFX_DMACT,SFX_DMACT,SFX_POSACT};
    uint8_t sound;
    if (event == VOICE_ALERT) {
        SVBK_REG=1;
        uint8_t *seen = ALERTED + (id >> 3), bit = 1u << (id & 7);
        if (*seen & bit) { SVBK_REG=4; return; }
        *seen |= bit; SVBK_REG=4;
        sound = kind == 3 ? SFX_SGTSIT : kind == 4 ? SFX_BRSSIT :
                kind == 2 ? SFX_BGSIT1 + (doom_random() & 1) : SFX_POSIT1 + doom_random() % 3;
    } else if (event == VOICE_ACTIVE) {
        sound = active[kind];
    } else {
        sound = event == VOICE_CLAW ? SFX_CLAW : attacks[kind];
    }
    actor_sound(id,sound);
}

void player_feedback(uint8_t sound, uint8_t tics) BANKED {
    player_sound = sound;
    player_delay = tics;
}

uint8_t monster_feedback(uint16_t id, uint8_t kind, uint8_t event) BANKED {
    static const uint8_t chance[] = {200,170,200,180,50,200};
    uint8_t sound, wait, priority;
    if (event == VOICE_PAIN) {
        if (doom_random() >= chance[kind]) return 0;
        sound = kind == 3 || kind == 4 ? SFX_DMPAIN : SFX_POPAIN;
        wait = kind < 2 ? 3 : 2;
        priority = 2;
    } else {
        sound = event == VOICE_GIB ? SFX_SLOP : kind == 3 ? SFX_SGTDTH : kind == 4 ? SFX_BRSDTH :
            kind == 2 ? SFX_BGDTH1 + (doom_random() & 1) : SFX_PODTH1 + doom_random()%3;
        wait = (kind < 2 || event == VOICE_GIB ? 5 : 8) - (doom_random() & 3);
        priority = 3;
    }
    uint8_t i;
    for (i = 0; i < cue_count && CUES[i].actor != id; ++i) {}
    if (i == cue_count) {
        if (cue_count == 16) {
            for (i = 0; i < cue_count && CUES[i].priority >= priority; ++i) {}
            if (i == cue_count) return 1;
        } else ++cue_count;
    }
    Cue *c = &CUES[i];
    c->actor = id;
    c->sound = sound;
    c->delay = wait;
    c->priority = priority;
    return 1;
}

void feedback_tick(uint8_t tics) BANKED {
    if (player_sound) {
        if (player_delay > tics) player_delay -= tics;
        else {
            play_sound(player_sound);
            player_sound = 0;
        }
    }
    for (uint8_t i = 0; i < cue_count;) {
        Cue *c = &CUES[i];
        if (c->delay > tics) { c->delay -= tics; ++i; }
        else {
            actor_sound(c->actor,c->sound);
            *c = CUES[--cue_count];
        }
    }
}
