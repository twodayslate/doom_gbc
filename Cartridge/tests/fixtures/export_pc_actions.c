/* Entry point for the reference executable. Call once from P_Ticker after a
   level has started. PARITY_OUT receives one record per original special line.
   The probe reloads the level before each activation. */
#include "g_game.h"
#include "r_state.h"
#include "p_spec.h"
#include <stdio.h>
#include <stdlib.h>

static void activate(player_t *player, int index)
{
    line_t *line = &lines[index];
    switch (line->special) {
    case 48:
        break;  /* Continuous wall scroller. */
    case 46:
        P_ShootSpecialLine(player->mo, line);
        break;
    case 1: case 7: case 9: case 11: case 18: case 20: case 23:
    case 26: case 27: case 28: case 31: case 32: case 33: case 34:
    case 51: case 62: case 63: case 70: case 103:
        P_UseSpecialLine(player->mo, line, 0);
        break;
    default:
        P_CrossSpecialLine(index, 0, player->mo);
    }
}

static void record_mover(FILE *out, int sector)
{
    sector_t *s = &sectors[sector];
    thinker_t *t = s->specialdata;
    if (!t) return;
    fixed_t height, speed;
    char kind;
    if (t->function.acp1 == (actionf_p1)T_MoveFloor) {
        floormove_t *floor = (void *)t;
        kind = 'F';
        height = floor->floordestheight;
        speed = floor->speed;
    } else if (t->function.acp1 == (actionf_p1)T_PlatRaise) {
        plat_t *lift = (void *)t;
        kind = 'L';
        height = lift->status == down ? lift->low : lift->high;
        speed = lift->speed;
    } else if (t->function.acp1 == (actionf_p1)T_VerticalDoor) {
        vldoor_t *door = (void *)t;
        kind = 'D';
        height = door->direction == 1 ? door->topheight : s->floorheight;
        speed = door->speed;
    } else {
        return;
    }
    fprintf(out, " %d,%c,%d,%d", sector, kind, height >> 16, speed >> 14);
}

void export_actions(void)
{
    FILE *out = fopen(getenv("PARITY_OUT"), "w");
    if (!out) exit(1);
    for (int map = 1; map <= 9; ++map) {
        G_InitNew(sk_medium, 1, map);
        int action = 0;
        for (int i = 0; i < numlines; ++i) {
            if (!lines[i].special) continue;
            G_InitNew(sk_medium, 1, map);
            player_t *player = &players[0];
            for (int k = 0; k < NUMCARDS; ++k) player->cards[k] = 1;
            fprintf(out, "%d %d %d", map, action++, lines[i].special);
            activate(player, i);
            for (int j = 0; j < numsectors; ++j) record_mover(out, j);
            fputc('\n', out);
        }
    }
    if (fclose(out) != 0) exit(1);
    exit(0);
}
