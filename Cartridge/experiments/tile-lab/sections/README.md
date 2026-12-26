# Expanding the paired camera cache

The [previous paired build](../four/paired.md) stored 324 exact camera poses on the cartridge. This trial keeps that set and tests adding the remaining fixed inspection cameras, samples from forward movement, and more turning angles. The generator uses camera coordinates from the audit. It never reads PC image values to select a tile. Scores on these cameras therefore measure known views. Coverage measured against a separate playthrough serves a different purpose.

[The input collector](samples.py) starts from the pinned v90 ROM and P, takes independent live depth and clipping records from v90 and asks the existing projector for each background. The candidate pool has 1,264 entries including 116 new inspection views, 31 movement samples, 35 stair samples, 251 more computer room headings, 251 more walkway headings and 256 headings at the shifted start. The pool is larger than the free cartridge space.

At one stair camera the step records exceed the previous 255-byte limit. The wide collector checks the full length from the 20 lane counts and keeps the low byte only as a consistency tag. Legacy builds still use the earlier guard. No step is truncated.

## First layout

A [map stream](strips.py) reuses strips from the preceding row or the last decoded cell, with 16 shared local tile books and a larger common dictionary. Each tile carries its bank, flip bits and palette. A [geometry stream](zipdepth.py) reconstructs each depth using its face bin, stores exceptions explicitly and run-length encodes the material and clip counts. Backward references share matching step sections within a 4,000-byte chunk. They point at data in the cartridge itself, so jumping between poses requires no previous frame.

The directory in bank 505 checks both coordinates, heading, sector, eye, door and all 85 live height pairs. On a miss the game renders the frame normally. The assembler restores mapper state between groups of reads. A best-fit allocator leaves a guard block at the end of existing data. All addresses depend on the exact v90 build.

Before the additional depth differences and hazard changes, 757 views occupied 219,659 map bytes including 12,288 bytes of dictionaries, 69,027 bytes of geometry and 13,220 bytes of index and guards. In PyBoy, [the joint check](checks.py) verified all 1,514 observed draws for those views, including both live coordinates changing independently and a distant floor, ceiling and door changing and reverting. The held-out route had 15 exact matches in 1,734 draws, up from 11. A guard test that changed the high byte of Y by 17 moved the player outside the level. The corrected test changes the low byte in bounds.

## Depth differences and staging

The [SM83 depth reader](zipdepth.asm) decodes two face-bin differences per byte. Values 1–15 represent signed changes of −7 through +7 relative to the previous lane. Zero selects an absolute face, including each first lane. An absent face retains the explicit depth that controls sprite clipping. For the same 757 cameras, this cut the depth stream from 69,027 to 65,535 bytes. All 123 measured backgrounds were pixel-identical. The 253-byte kernel fits in the 256-byte WRAM reservation.

A separate [SRAM trial](turbo.asm) stages tokens before switching to the shared dictionary. It costs an extra byte per camera. At 757 cameras, firing while turning went from 32.25 to 32.45 world FPS, but fighting in the computer room fell from 23.69 to 23.49. The final build uses the direct reader.

## Why the liquid disappeared

The native material lookup translated liquid cells through a general brightness fit. Against the dark wall ramp there was very little green left to see. The [native compiler](../native.py) now preserves the wet half of mixed cells across eight profiles. It maps liquid, ripples, dry earth and shadow to a dedicated four-color ramp. The Shared Tiles loader uploads it once with the LCD off. All 39 changed lookup entries use existing tile patterns. This fix is in the normal project for all nine maps. It works on cache misses.

[The projection pass](liquid.cpp) uses the current sector heights and material tags to trace four subpixels per LCD pixel. This accounts for cameras directly on portal boundaries. The projected backgrounds use the same wet and dry shapes. At the bend, a second problem was a gray vertical face between the path and pool. Checking the facing lower wall lets the compiler tint the high part brown and the bottom eight world units green. The lower-wall treatment is specific to the projected path. The ordinary renderer continues to draw the floor using its existing 20 samples.

Three projected variants used the same 773 poses. Applying color to the floor alone scored 36.2090% PC agreement. Adding a ten-unit green band to the lower wall scored 36.1986% and still left a gray upper face. The brown upper face with an eight-unit green border scored 36.2026%. The small color difference was worth keeping to remove the gray patch.

The [angle sweep](walkway.py) reads background pixels directly from the emulated LCD at (3824, 1278). It counts visible green inside the geometric liquid floor footprint where the five-bit green channel is at least 5 and exceeds both other channels by 3 or more. This is a visibility test. It does not score the color of the original PC game. A correctly colored lower wall lies outside the horizontal footprint.

- The regular ROM went from 0 to 256 headings with visible green. The expanded ROM showed green for every heading, including 21 hits and 235 misses. The old paired ROM produced one qualifying pixel over the whole sweep.
- The [offline mask check](validate.py) includes both the floor and the green wall border. Of 1,264 candidate projections, 991 dry views were identical before and after. One of 273 wet views showed only a 1.5-pixel sliver, below the threshold of six pixels per tile. Closing the liquid sectors removed the visible floor at the test camera.
- The rebuilt regular game and the equivalent overlay on v90 produced identical background captures for all 123 poses. Compared with original v90 the change alone affected eight views. The walkway improved from 63.50% to 63.59% PC agreement. The average fell from 31.78% to 31.68%. These measurements are separate from cache expansion.
