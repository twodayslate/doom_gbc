# Original-map shoreline experiment

The current source replaces the single selected shoreline with every original
boundary between FLOOR5_2 and a hazardous liquid. The previous selection could
leave an 18-LCD-pixel rectangular notch in Hangar's brown walkway. The new pass
projects shared endpoints consistently, combines multiple crossings within a
tile, retains foreground wall coverage, and renders the actual vertical bank
between the dry and liquid floor heights. It applies to Hangar, Command Control
and Central Processing rather than to one camera position.

This is a visual correctness experiment, not the recommended performance build.
The existing browser preview has deliberately not been replaced: the new pass
is substantially slower in the toxic-pool room.

## Exact build

- Official native GB Studio build: `build/doom-shore-final.gbc`.
- SHA-256: `b706967af78af97e6f0138b1bb440f62dd1863baf0416cd891ec0f664c48770a`.
- Matching symbols: `build/doom-shore-final.gbc.debug/symbols.noi`.
- Previous playable comparison: `build/doom-ledge-final.gbc`.
- Before / experimental / original: `build/shoreline-before-after.png`.

The source retains four-pixel horizontal samples. Consequently a correctly
projected diagonal still has ordinary pixel steps; it is not a smooth line.

## Visual checks

The independent PC fixtures retain the original map geometry and floor heights.
They identify dry-floor and vertical-bank interiors separately, without using
the native renderer's projected values as their expected result.

- 48 Hangar contours, all three modes: boundary delay no greater than three LCD
  pixels, with guards against liquid cracks, filling liquid with dry floor, and
  painting over foreground walls.
- 258 additional views across the three affected maps: dry interiors and
  independent liquid/wall exclusions.
- 24 bank views: the original 24- and 64-unit drops, including a tall bank
  previously painted as liquid.
- Elevated Imp, opaque-wall, stairs, sprite overflow, grille and HUD regressions
  are checked separately.

The focused moving-corpse test now samples the camera at actual LCD publication.
The earlier test read mutable camera metadata during the next draw and could
report a missing corpse while the LCD still correctly displayed the preceding
camera. Both presentation paths are hooked using symbols from the exact ROM.

## Performance limitation

A 600-refresh right turn uses the same camera at original coordinates
`(3024, -3278)`, heading 28. Actors are hidden to isolate the renderer. Counts
include only distinct 160 x 112 gameplay images, using the native CGB clock.

| View | Previous ROM | Experimental ROM |
| --- | ---: | ---: |
| Dithered + color | 11.45 FPS | 4.38 FPS |
| Textured | 10.35 FPS | 4.18 FPS |
| Dithered | 11.35 FPS | 4.38 FPS |

The optimized pass uses native integer projection, packed vertical masks,
register-held clipping searches, direct solid-tile dispatch, an immutable
45-pattern flat atlas, and a 13-pattern pool per display page reclaimed from
duplicate HUD art. Exact cache comparisons preserve collisions. Its private
profiling build still spends approximately seven LCD refreshes in the new floor
pass; it therefore does not meet the game's frame-rate target.

## Scratch lifetime

All following addresses refer to SRAM bank 3 during the shoreline pass:

- A800..AE3F: ten rasterized original edges, released before sprite sampling.
- AE80..AE9F: dry and riser masks; AEC0..AECF: valid masks.
- AF00..AF0F: raster record; AF10..AF47: projected bank bottoms after setup.
- AF20..AF3F: arithmetic staging during setup only, before AF10 lookup loading.
- AF50..AF66: tile/column staging; AF80: edge directions; AF90/AFA0: sorted cuts.
- AFE0..AFEF: native helper scratch with non-overlapping live ranges.
- B000..B0FF: pool hash heads, released before native actor palette staging.
- B2D7..B2DC: pool/static-use metadata; B2E0..B2EC: pool collision links.
- B300..B3CF: thirteen cached patterns, released before actor row packing.

B400..B5FF belongs to the general compositor's pattern dictionary and must not
be used by this pool, including after pool exhaustion. Mixed pool/fallback
publication was validated against actual VRAM, in addition to unit tests.

Flat-only static IDs are 69..79, 81..84 and 86..115. They are outside the union
of source-produced flat world IDs, are reserved from tile borrowing, and are
never installed or used by the textured view. Textured walls retain their atlas.
