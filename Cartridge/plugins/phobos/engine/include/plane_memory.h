#ifndef PLANE_MEMORY_H
#define PLANE_MEMORY_H

/* Fixed-WRAM contract shared with the sound mixer and renderer assembly.
   CE10..CE8B belongs to PCM: extra voices, mixer state/buffer, and the
   executable bank-switch trampoline at CE80..CE8B. Never stage render data
   there, even while sound appears idle. Hitscan owns CE8C..CE99.
   Chase borrows the inactive aim box at CE90..CE95 between attacks.

   Shared-plane scratch occupies CEA0..CECB. The stack starts at CFF0 and
   must remain above CECB during frame rendering, including interrupts.
   Mission setup may use deeper stack space; it invalidates this scratch
   before rendering resumes. Assembly consumers use these same addresses
   explicitly; keep both in sync. */
#define PLANE_EXACT_DEPTH_ADDR 0xcea0u /* Fifteen source depths. */
#define PLANE_RECORD_CURSOR_ADDR 0xceafu
#define PLANE_GRID_DEPTH_ADDR 0xceb0u  /* Fifteen grid depths. */
#define PLANE_OPAQUE_DEPTH_ADDR 0xcebfu
#define PLANE_CURRENT_DEPTH_ADDR 0xcec0u
#define PLANE_OWNER_ADDR 0xcec1u
#define PLANE_FINE_ACTIVE_ADDR 0xcec2u
#define PLANE_QUERY_NEAR_ADDR 0xcec3u /* Actual near owner returned with depth. */
#define PLANE_GEOMETRY_COLUMN_ADDR 0xcec4u /* Reconciled diagnostic column, or255. */
#define PLANE_CACHE_VALID_ADDR 0xcec5u
#define PLANE_CACHE_X_ADDR 0xcec6u
#define PLANE_CACHE_Y_ADDR 0xcec8u
#define PLANE_CACHE_MISSION_ADDR 0xcecau
#define PLANE_CACHE_COUNT_ADDR 0xcecbu

/* Current render-buffer WRAM bank only. D407..D40F is the working portal;
   D40D is an unused hit byte, D410..D413 hold native portal bookkeeping,
   and D414..D41F are source staging before saved hits begin at D420. These annotations are
   reset for every column/query and never change immutable cached hits. */
#define PLANE_SOURCE_ANCHOR_ADDR 0xd40du
#define PLANE_SOURCE_ANCHOR_VALID_ADDR 0xd414u /* bit7/6 old anchors; bit5/4 source lower/upper. */
#define PLANE_SOURCE_LOWER_MATERIAL_ADDR 0xd415u
#define PLANE_SOURCE_LOWER_ANCHOR_ADDR 0xd416u
#define PLANE_SOURCE_UPPER_MATERIAL_ADDR 0xd417u
#define PLANE_SOURCE_UPPER_ANCHOR_ADDR 0xd418u
#define PLANE_SOURCE_AXIS_ADDR 0xd419u
/* Draw activation is reset at every wall offer and consumed by its material
   hook. The query descriptor survives a paired upper/lower D407 offer. An
   intervening opaque/far offer clears it, so later offers fall back safely. */
#define PLANE_SOURCE_DRAW_ACTIVE_ADDR 0xd41au
#define PLANE_SOURCE_ID_ADDR 0xd41bu
/* D41B/C is a16-bit diagnostic source ID only after native marching ends.
   The next bearing expires it before opaque CELL reuses D41C/D. The stage
   helper commits both ID bytes after consuming its raw descriptor scratch.
   SRAM3 AB80..ABFF holds64 projected16-bit source IDs between projection and
   finish_plane_edges(). AE7C gates that phase. Fine prepare then compacts
   PLANES; paint's RISER_BOTTOM reuses AB80, followed by actor scratch. No
   material query may use that sidecar after the phase gate is cleared. */

/* The assembly cursor points one byte past the current depth entry. */
#define PLANE_RECORD_CURSOR_BASE 0xa1u

#endif
