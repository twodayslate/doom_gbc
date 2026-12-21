/* Independent finite-domain retirement coverage check. This models interval
 * sets, not colors or traversal. Compile with cc -O3 and run without arguments.
 * No assumed ordering among projected nc,nf,fc,ff is needed. A sky portal is
 * the fc=nc subset: its disabled upper draw then has zero length anyway. */
#include <stdint.h>
#include <stdio.h>

static unsigned mn(unsigned a,unsigned b) {return a<b?a:b;}
static unsigned mx(unsigned a,unsigned b) {return a>b?a:b;}
static uint32_t span(unsigned a,unsigned b) {
    return a<b ? ((UINT32_C(1)<<b)-1)^((UINT32_C(1)<<a)-1) : 0;
}
int main(void) {
    uint64_t portals=0,opaque=0;
    for(unsigned lo=0;lo<28;lo++) for(unsigned hi=lo+1;hi<=28;hi++) {
        const uint32_t old=span(lo,hi);
        for(unsigned nc=0;nc<=28;nc++) for(unsigned nf=0;nf<=28;nf++) {
            unsigned c=mn(hi,mx(lo,nc)),f=mn(hi,mx(c,nf));
            uint32_t written=span(lo,c)|span(c,f)|span(f,hi);
            if((old&~written)!=0) {puts("opaque uncovered");return 1;}
            opaque++;
            for(unsigned fc=0;fc<=28;fc++) for(unsigned ff=0;ff<=28;ff++) {
                uint32_t common=span(lo,mn(hi,nc))|span(mx(lo,nf),hi);
                if(ff<nf) common|=span(mx(lo,mx(nc,ff)),mn(hi,nf));
                unsigned top=mx(lo,nc),bottom=mn(hi,mn(nf,ff));
                for(unsigned upper=0;upper<2;upper++) {
                    uint32_t writes=common;
                    unsigned nexttop=top;
                    if(upper) {
                        nexttop=mx(top,fc);
                        if(fc>nc) writes|=span(mx(lo,nc),mn(hi,mn(nf,fc)));
                    }
                    uint32_t retired=old&~span(nexttop,bottom);
                    if((retired&~writes)!=0) {
                        printf("portal uncovered lo=%u hi=%u nc=%u nf=%u fc=%u ff=%u upper=%u mask=%08x\n",
                               lo,hi,nc,nf,fc,ff,upper,retired&~writes);
                        return 1;
                    }
                    portals++;
                }
            }
        }
    }
    printf("{\"opaque_cases\":%llu,\"portal_cases\":%llu,\"failures\":0,\"domain\":\"all lo<hi in [0,28], all nc,nf,fc,ff in [0,28], both upper flags; sky is fc=nc subset\"}\n",
           (unsigned long long)opaque,(unsigned long long)portals);
    return 0;
}
