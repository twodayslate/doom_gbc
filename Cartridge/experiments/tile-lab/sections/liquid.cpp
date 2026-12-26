// Material-only pass for v90. Match projector.cpp's 2x2 sample locations,
// but handle cameras on a portal by crossing it only in the outgoing rays.
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <vector>

struct Sector { int floor, ceiling, ground, roof, light; };
struct Side { int sector, upper, lower, middle, offset; };
struct Line { int x, y, dx, dy, a, b; };
struct Camera { int x, y, yaw, sector, eye; };
struct Hit { double distance; int near, far; bool band; };

extern "C" void coverage(const Sector *sectors, const Side *sides, const Line *lines,
                         int nlines, const Camera *views, const int *heights,
                         int nsectors, int count, uint8_t *pixels, int width) {
    constexpr double pi = 3.141592653589793;
    const int columns = width ? width : 320;
    const int stride = width ? width : 160;
    const int weight = width ? 2 : 1;
    std::vector<Hit> hits;
    for (int frame = 0; frame < count; ++frame) {
        const auto cam = views[frame];
        const auto *level = heights + frame * nsectors * 2;
        const double angle = cam.yaw * pi / 128, cs = cos(angle), sn = sin(angle);
        for (int x = 0; x < columns; ++x) {
            const double offset = (x + .5 - columns / 2) / (columns / 2), rx = cs - offset * sn, ry = sn + offset * cs;
            hits.clear();
            for (int i = 0; i < nlines; ++i) {
                auto line = lines[i];
                const double div = rx * line.dy - ry * line.dx;
                if (std::abs(div) < 1e-8) continue;
                const double u = line.x - cam.x, v = line.y - cam.y;
                const double z = (u * line.dy - v * line.dx) / div;
                if (z < 0 || z >= 5000) continue;
                const double t = (u * ry - v * rx) / div;
                if (t < 0 || t >= 1) continue;
                int a = sides[line.a].sector, b = line.b < 0 ? -1 : sides[line.b].sector;
                if (a == b) continue;
                if (div < 0) std::swap(a, b);
                if (a < 0 || (z == 0 && a != cam.sector)) continue;
                const int facing = div < 0 ? line.b : line.a;
                hits.push_back({z, a, b, sides[facing].lower != 0});
            }
            std::sort(hits.begin(), hits.end(), [](auto a, auto b) { return a.distance < b.distance; });
            // Only the downward half of the picture can see horizontal floors.
            for (int y = 112; y < 224; ++y) {
                const double slope = (y + .5 - 112) / (2 * 160.0 * 112 / 168);
                int id = cam.sector;
                // An explicit width contributes one ray per strip, so each
                // vertical subsample covers half a pixel instead of a quarter.
                auto sample = pixels + ((frame * 112 + y / 2) * stride + (width ? x : x / 2)) * 4;
                for (auto hit : hits) {
                    if (hit.near != id) continue;
                    const double height = cam.eye - hit.distance * slope;
                    if (height <= level[2 * id]) {
                        const int kind = sectors[id].ground;
                        if (kind) sample[kind - 1] += weight;
                        break;
                    }
                    if (hit.far < 0 || height >= level[2 * hit.far + 1]) break;
                    if (height <= level[2 * hit.far]) {
                        // Check the facing lower wall separately. Only the
                        // lowest part of an exposed wet riser gets a green
                        // band. Keep it distinct from actual liquid floor.
                        if (hit.band && sectors[id].ground == 1 &&
                            level[2 * hit.far] > level[2 * id]) {
                            sample[height < level[2 * id] + 8 ? 2 : 3] += weight;
                        }
                        break;
                    }
                    id = hit.far;
                }
            }
        }
    }
}
