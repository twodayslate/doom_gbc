// Offline pinhole camera. Intersect at subpixel X, then walk the intervals
// front to back, resolving floor, soffit and ledge before crossing a portal.
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <vector>

struct Sector {int floor, ceil, ground, roof, light;};
struct Side {int sec, upper, lower, middle, offset;};
struct MappedSide {int sec, upper, lower, middle, offset, yoffset;};
struct Wall {int x,y,dx,dy,a,b;};
struct Camera {int x,y,angle,sec,eye;};
struct Hit {double z,u,length; int near, far; bool axial;};
struct RGB {unsigned char r,g,b;};

template<class Panel, bool aligned>
static void project(const Sector* sectors,const Panel* side,const Wall* wall,int nw,
                       const RGB* art,const Camera* view,int count,int ss,RGB* image,
                       double aspect, int cylindrical, int width, int pass) {
    constexpr double Pi = 3.141592653589793;
    // The desktop baseline supersamples each physical pixel in both axes.
    // The width experiments trace one center ray per strip and keep exactly
    // the same vertical sampling. No full-resolution color pass precedes it.
    if (width != 0 && width != 20 && width != 40 && width != 80 && width != 160) return;
    const int pitch = width ? 160 / width : 1;
    const int xsamples = width ? 1 : ss;
    std::vector<Hit> hits;
    std::vector<double> accum(112*3);
    for (int frame=0;frame<count;frame++) {
        auto cam=view[frame];
        double ang=cam.angle*Pi/128.0, c=cos(ang),s=sin(ang);
        for(int x=0;x<160;x+=pitch){
            std::fill(accum.begin(),accum.end(),0.);
            for(int fx=0;fx<xsamples;fx++){
                double offset=(x+(fx+.5)*pitch/xsamples-80)/80.;
                double theta=ang+atan(offset);
                double rx=c-offset*s, ry=s+offset*c;
                if (cylindrical) {
                    // Four quarter-turn strips. Pixel centers advance uniformly.
                    theta=ang+offset*Pi/4.;
                    rx=cos(theta);
                    ry=sin(theta);
                }
                hits.clear();
                for (int w=0;w<nw;w++) {
                    auto line=wall[w];
                    double div=rx*line.dy-ry*line.dx;
                    if(fabs(div)<1e-8) continue;
                    double ux=line.x-cam.x,uy=line.y-cam.y;
                    double z=(ux*line.dy-uy*line.dx)/div;
                    if(z>=5000) continue;
                    if(z<.00001) {
                        // On an exact boundary, only outward rays cross it.
                        // Keep the hit so the normal vertical span test can
                        // still stop at a raised step or a closed door.
                        if(pass<2 || z<0 || line.b<0) continue;
                        int origin=div>0 ? line.a : line.b;
                        if(side[origin].sec!=cam.sec) continue;
                        z=.00001;
                    }
                    double t=(ux*ry-uy*rx)/div;
                    if(t<0 || t>=1) continue;
                    int a=line.a,b=line.b;
                    if(b>=0 && side[a].sec==side[b].sec)continue;
                    double length=hypot(line.dx,line.dy);
                    hits.push_back({z,t*length,length,a,b,abs(line.dx)>abs(line.dy)});
                }
                std::sort(hits.begin(),hits.end(),[](Hit a,Hit b){return a.z<b.z;});
                for (int iy=0;iy<112*ss;iy++){
                    double slope=(56.-(iy+.5)/ss)/aspect;
                    int id=cam.sec,kind=0;
                    double u=0,v=0,dist=0,gain=1.,prev=0.;
                    for(auto hit:hits) {
                        int a=hit.near,b=hit.far;
                        double p=hit.u;
                        if(b>=0 && side[b].sec==id) {
                            std::swap(a,b);p=hit.length-p;
                        }
                        auto sec=sectors[id];
                        double h=cam.eye+hit.z*slope;
                        if(h<=sec.floor || h>=sec.ceil) {
                            bool up=slope>0;
                            dist=((up?sec.ceil:sec.floor)-cam.eye)/slope;
                            kind=up?sec.roof:sec.ground;
                            u=cam.x+rx*dist;v=cam.y+ry*dist;
                            double occ=std::min(dist-prev,hit.z-dist);
                            bool corner=b<0 || (up?sectors[side[b].sec].ceil<sec.ceil:
                                                     sectors[side[b].sec].floor>sec.floor);
                            gain=up?.77:1.06;
                            if(corner) gain*=.76+.24*std::clamp(occ/12.,0.,1.);
                            break;
                        }
                        auto panel=side[a];
                        dist=hit.z;
                        u=p+panel.offset;
                        v=sec.ceil-h;
                        gain=(hit.axial?.92:1.08);
                        double rim=std::min(h-sec.floor,sec.ceil-h);
                        gain*=.76+.24*std::min(rim/10.,1.);
                        if (b<0) {
                            kind=panel.middle;
                            if constexpr (aligned) {
                                // Single-sided doors have a stationary bottom. Keep
                                // the track's vertical grain fixed as its roof lifts.
                                if (kind==9 || kind==19 || kind==20 || kind==23)
                                    v=sec.floor-h+panel.yoffset;
                                if (kind==21) v+=panel.yoffset;
                            }
                            break;
                        }
                        int next=side[b].sec;
                        auto far=sectors[next];
                        if (h<=far.floor) {
                            kind=panel.lower;v=far.floor-h;break;
                        }
                        if (h>=far.ceil){
                            if (sec.roof==15 && far.roof==15) {kind=15;break;}
                            kind=panel.upper;
                            if constexpr (aligned) {
                                if (kind==9 || kind==19 || kind==22) {
                                    // Row 127 is the seal. U already accounts for
                                    // which side of the line the viewer occupies.
                                    v=far.ceil-h+panel.yoffset;
                                    break;
                                }
                            }
                            v=far.floor==far.ceil?sec.ceil-h:h-far.ceil;break;
                        }
                        id=next;
                        prev=dist;
                    }
                    if(kind==15) {u=theta*(512./(2.*Pi));v=iy*1./ss;}
                    RGB pixel=art[(kind*128+(int(floor(v))&127))*128+(int(floor(u))&127)];
                    double light=std::clamp((sectors[id].light-128.)/127.,0.,1.);
                    double lum=(.58+.52*light)*gain*(.14+.86/(1+dist*.0038));
                    if (pass==2) {
                        // Bright sectors stay lit across a courtyard. Recesses
                        // lose their fill light with distance, never their rim.
                        double depth=1./(1.+dist*.0055);
                        double exposure=.44+.68*light;
                        double falloff=(1.-light)*(.84-.60*depth);
                        lum=(exposure+.26*depth*(1.-light))*(1.-falloff)*gain;
                    }
                    if(kind==15 || kind==13 || kind==14) lum=1.;
                    if(kind==11 || kind==12) lum=.22+lum*.54;
                    if(kind==8 && pixel.b>134) lum=.21+lum*.64;
                    unsigned char channels[3]={pixel.r,pixel.g,pixel.b};
                    if (pass==1 || pass==3) {
                        for(int k=0;k<3;k++)accum[3*(iy/ss)+k]+=channels[k];
                        continue;
                    }
                    for(int k=0;k<3;k++)
                        accum[3*(iy/ss)+k]+=std::min(248.,lum*channels[k]);
                }
            }
            for(int y=0;y<112;y++){
                auto rgb=reinterpret_cast<unsigned char*>(image+(frame*112+y)*160+x);
                for(int k=0;k<3;k++)rgb[k]=std::lround(accum[3*y+k]/(ss*xsamples));
                for(int j=1;j<pitch;j++)std::copy_n(rgb,3,rgb+3*j);
            }
        }
    }
}

extern "C" void render_aligned(const Sector* sectors,const MappedSide* side,const Wall* wall,int nw,
                       const RGB* art,const Camera* view,int count,int ss,RGB* image,
                       double aspect, int cylindrical, int width, int pass) {
    project<MappedSide, true>(sectors,side,wall,nw,art,view,count,ss,image,aspect,cylindrical,width,pass);
}

extern "C" void render_columns(const Sector* sectors,const Side* side,const Wall* wall,int nw,
                       const RGB* art,const Camera* view,int count,int ss,RGB* image,
                       double aspect, int cylindrical, int width) {
    project<Side, false>(sectors,side,wall,nw,art,view,count,ss,image,aspect,cylindrical,width,false);
}

extern "C" void render(const Sector* sectors,const Side* side,const Wall* wall,int nw,
                       const RGB* art,const Camera* view,int count,int ss,RGB* image,
                       double aspect, int cylindrical) {
    render_columns(sectors,side,wall,nw,art,view,count,ss,image,aspect,cylindrical,0);
}
