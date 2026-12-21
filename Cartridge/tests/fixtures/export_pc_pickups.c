/* Call export_pickups() once from P_Ticker after level startup. */
#include "g_game.h"
#include "p_local.h"
#include <stdio.h>
#include <stdlib.h>

void export_pickups(void)
{
    const int things[] = {2007,2048,2008,2049,2012,2018,2019,5,6,13,
        2001,2002,2003,2005,2010,2046,2014,2015,2011,2013,2025,8,2024,2026,2045,
        -2007,-2001};
    const weapontype_t weapons[] = {wp_fist,wp_pistol,wp_shotgun,wp_chaingun,wp_missile,wp_chainsaw};
    FILE *out = fopen(getenv("PARITY_OUT"), "w");
    if (!out) exit(1);
    for (int setup=0; setup<3; ++setup) {
        for (unsigned j=0; j<sizeof(things)/sizeof(things[0]); ++j) {
            G_InitNew(sk_medium,1,1);
            player_t *p=&players[0];
            p->health=p->mo->health=setup==0 ? 50 : setup==1 ? 200 : 99;
            p->armortype=setup==0 ? 0 : setup==1 ? 2 : 1;
            p->armorpoints=setup==0 ? 0 : setup==1 ? 200 : 99;
            p->backpack=setup==2;
            for (int a=0; a<NUMAMMO; ++a) {
                p->maxammo[a]=maxammo[a]*(1+p->backpack);
                p->ammo[a]=setup==0 ? 0 : p->maxammo[a]-(setup==2);
            }
            for (int k=0; k<NUMCARDS; ++k) p->cards[k]=(setup==1);
            for (int w=0; w<6; ++w) p->weaponowned[weapons[w]]=(setup!=0 || w<2);
            int type=0;
            while (type<NUMMOBJTYPES && mobjinfo[type].doomednum!=abs(things[j])) ++type;
            if (type==NUMMOBJTYPES) exit(2);
            mobj_t *item=P_SpawnMobj(p->mo->x,p->mo->y,p->mo->z,type);
            if (things[j]<0) item->flags |= MF_DROPPED;
            P_TouchSpecialThing(item,p->mo);
            int owned=0,keys=0;
            for (int w=0; w<6; ++w) if (p->weaponowned[weapons[w]]) owned |= 1<<w;
            for (int k=0; k<3; ++k) if (p->cards[k]) keys |= 1<<k;
            fprintf(out,"%d %d %d %d %d %d %d %d %d %d %d %d\n",
                setup,things[j],item->thinker.function.acv==(actionf_v)(-1),p->health,
                p->armorpoints,p->armortype==2,keys,p->ammo[am_clip],p->ammo[am_shell],
                p->ammo[am_misl],owned,p->backpack);
        }
    }
    if (fclose(out)!=0) exit(1);
    exit(0);
}
