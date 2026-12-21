#ifndef OPAQUE_MEMORY_H
#define OPAQUE_MEMORY_H
#include "doom.h"
/* Column-only SRAM3 aliases. SOFTWARE[A000..A3FF], the projected planes,
   source pose cache, stationary ray cache and DEPTHS[B390..B3CF] stay live.
   prepare_tiles rebuilds A400..A7FF and invalidates the B400 dictionary
   before the actor/fine compositor uses these bytes. Restore the physical
   SRAM0 grid before leaving native columns, including probes and retries. */
#define OPAQUE_BITMAP ((uint8_t *)0xa400u)
#define OPAQUE_GROUP_PREFIX ((uint16_t *)0xa600u)
#define OPAQUE_ROW_PREFIX ((uint8_t *)0xa620u)
#define OPAQUE_SAVED_FIRST ((uint8_t *)0xa660u)
#define OPAQUE_SAVED_SECOND ((uint8_t *)0xb300u)
#define OPAQUE_SAVED_THIRD ((uint8_t *)0xb400u)
#define OPAQUE_SAVED_FIRST_SIZE 416u
#define OPAQUE_SAVED_SECOND_SIZE 144u
#define OPAQUE_SAVED_THIRD_SIZE 512u
#define OPAQUE_SAVED_CAPACITY 1072u
#define OPAQUE_OVERLAY_ACTIVE (*(uint8_t *)0xaf90u)
#define OPAQUE_OVERLAY_COUNT (*(uint16_t *)0xaf92u)
/* D414 is reset to the native cache boolean at every heading. Bits2/3 are
   consumed before source portal staging replaces the working metadata. */
#define OPAQUE_TESTED 2u
#define OPAQUE_PENDING 4u
#define OPAQUE_ORIGIN_CHECKED 8u
#define OPAQUE_WORK_FLAGS (*(uint8_t *)0xd414u)
/* Exact floor-event clipping survives source-query arithmetic. These eight
   bytes are private to the native-column phase, before fine composition. */
#define OPAQUE_Q_LIMIT (*(uint32_t *)0xaf80u)
#define OPAQUE_Q_CENTER (*(int32_t *)0xaf84u)
/* Retained ceil(524288 / true perpendicular hit depth). Unlike AF80..87,
   these four bytes survive floor-reconcile counters until the next ray. */
#define OPAQUE_HIT_RECIPROCAL (*(uint32_t *)0xaf88u)
/* AF00..AF6B is shared source arithmetic scratch; opaque refinement owns it
   only while the copied marcher is suspended. AF90..AF9F and AFB0..AFBF
   survive the later source queries until native columns finish. */
#define OPAQUE_HIT_STATE (*(uint8_t *)0xafb0u)
#define OPAQUE_HIT_BEARING (*(uint8_t *)0xafb1u)
#define OPAQUE_HIT_CELL (*(uint16_t *)0xafb2u)
#define OPAQUE_HIT_RADIAL (*(uint16_t *)0xafb4u)
#define OPAQUE_HIT_DEPTH (*(uint16_t *)0xafb6u)
#define OPAQUE_HIT_DESCRIPTOR (*(uint16_t *)0xafb8u)
#define OPAQUE_HIT_OWNER (*(uint8_t *)0xafbau)
#define OPAQUE_HIT_MATERIAL (*(uint8_t *)0xafbbu)
#define OPAQUE_HIT_ANCHOR (*(uint8_t *)0xafbcu)
#define OPAQUE_HIT_AXIS (*(uint8_t *)0xafbdu)
/* Exact source/wall ordering is cached only during the native-column phase.
   prepare_opaque_portal_depths clears both bitsets for each new terminal.
   Fine PROJECT_ROWS may reuse AD00..ADFF after native columns finish. */
#define OPAQUE_SOURCE_CHECKED ((uint8_t *)0xada0u)
#define OPAQUE_SOURCE_BEFORE ((uint8_t *)0xada8u)
/* ADB0..ADB4 are the shared predicate's scalar workspace. ADB5 selects
   the transactional exact-bearing retry; all expire before PROJECT_ROWS. */
#define OPAQUE_SOURCE_EXACT (*(uint8_t *)0xadb5u)
/* Opaque retry precedes collect_plane_crossings: event output AE00..AE3F
   can hold the original64 depth bytes until retry commits or rolls back. */
#define OPAQUE_SOURCE_DEPTH_BACKUP ((uint8_t *)0xae00u)
/* ADB0..ADB4 are transient predicate near/far/slot/bit/index scalars. */
void mark_opaque_cells(void) BANKED;
void restore_opaque_cells(void) BANKED;
/* SRAM3 is selected on entry and return. Prefix checks capacity before
   either linear grid traversal; the caller owns the ACTIVE lifetime. */
uint8_t prefix_opaque_overlay(void) BANKED;
void stamp_opaque_overlay(void) BANKED;
void unstamp_opaque_overlay(void) BANKED;
void finalize_opaque_hit(void) BANKED;
uint8_t rebuild_opaque_portals(void) BANKED;
void prepare_opaque_portal_depths(void) BANKED;
void retry_opaque_portal_depths(uint8_t enabled) BANKED;
uint8_t opaque_portal_pair_present(uint16_t pair) BANKED;
/* SRAM3 on entry and return. Uses the exact emitted bearing and original
   finite edge, rejecting uncertain same-integer-radial terminal ties. */
uint8_t opaque_source_before_wall(uint8_t index) BANKED;
#endif
