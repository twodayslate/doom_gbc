# Retired shoreline overlay

This is a reference archive of the floor-material-specific shoreline painter.
It is outside the engine source tree and is not part of the cartridge build.
Its original generator selected `FLOOR5_2` against `NUK`/`SLIME` boundaries and
assumed one dry height, one drop, and at most ten segments per map.

The production renderer now owns plane crossings through shared map geometry.
The archive retains the old renderer, tile allocator, static patterns, generated
bank510 data, and their generators for comparison. It is not a standalone build.
The engine files moved here are listed in `removed-engine-files.txt`.

The production `shore_math.inc` and `shore_divide.inc` remain shared integer
helpers for the generic plane projector. `SHORE_HEIGHT`, `recess.c`, and
`riser_coverage.inc` also remain because native step contours and door probes
still use them. HUD tile deduplication remains active.
