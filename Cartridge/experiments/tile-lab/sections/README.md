# Expanding the paired camera cache

The [previous paired build](../four/paired.md) stored 324 exact camera poses on the cartridge. This trial keeps that set and tests adding the remaining fixed inspection cameras, samples from forward movement, and more turning angles. The generator uses camera coordinates from the audit. It never reads PC image values to select a tile. Scores on these cameras therefore measure known views. Coverage measured against a separate playthrough serves a different purpose.

[The input collector](samples.py) starts from the pinned v90 ROM and P, takes independent live depth and clipping records from v90 and asks the existing projector for each background. The candidate pool has 1,264 entries including 116 new inspection views, 31 movement samples, 35 stair samples, 251 more computer room headings, 251 more walkway headings and 256 headings at the shifted start. The pool is larger than the free cartridge space.

At one stair camera the step records exceed the previous 255-byte limit. The wide collector checks the full length from the 20 lane counts and keeps the low byte only as a consistency tag. Legacy builds still use the earlier guard. No step is truncated.
