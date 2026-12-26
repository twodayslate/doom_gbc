#ifndef DOOM_H
#define DOOM_H
#include <gb/gb.h>
#include <gb/cgb.h>
#include <stdint.h>
#include "doom_sounds.h"
#include <stddef.h>
#include <string.h>

typedef struct {
    uint8_t bank;
    const uint8_t *ptr;
} Rom;
typedef struct { Rom rom; uint8_t pad; } SurfaceBlock;
typedef struct {
    uint8_t width, height;
    uint16_t objects, actions;
    uint8_t sectors;
    uint16_t startx, starty;
    uint8_t angle, mapx, mapy;
    uint16_t mapscale;
    Rom index, sector_data, things, specials, automap, song, blocks[32];
} Level;
typedef struct {
    int8_t floor, ceil, open_ceil;
    uint8_t flags, lock, palette, tag, light_ramp;
} Sector;
#define SECTOR_LIGHT_RAMP_MASK 31u
#define SECTOR_CEILING_RED 32u
typedef struct {
    uint16_t x, y;
    uint8_t kind, state;
} Thing;
typedef struct {
    Thing t;
    int8_t dx, dy;
} Shot;
typedef struct {
    int8_t low, next, upper, stair, original;
    uint8_t stair_tag, platform, next_door;
} Mover;
#define MOVERS ((Mover *)0xd000u)    /* WRAM 6 */
#define TRIGGERS ((Action *)0xd000u) /* WRAM 7 */
#define LINE_EXTENT ((int16_t *)0xd400u)
#define NEAR_ACTIONS ((uint8_t *)0xd700u) /* WRAM 7 */
#define WALK_ACTIONS ((uint8_t *)0xd800u) /* WRAM 7, automatic triggers only */
#define SHOT_ACTIONS ((uint8_t *)0xd600u) /* WRAM 7, indexed once on mission load */
#define ACTIVE ((uint16_t *)0xd900u)
#define SHOTS ((Shot *)0xdde0u)
#define SHOT_BASE ((int8_t *)0xddd0u) /* WRAM 4, world-space sprite elevations. */
typedef struct {
    uint16_t x, y;
    uint8_t type, tag, front, back;
} Action;
typedef struct {
    uint16_t id, depth;
    int16_t screen;
    uint8_t kind, pose;
    int8_t floor;
} Seen;
/* Read-only continuation of a crowded view, ordered by depth and then by
   reverse insertion order. The main simulation keeps its own six records. */
typedef struct { uint16_t depth, last_id; uint8_t active, more, offset, length; } SpriteCursor;
/* SRAM 3 BB00..BF7F holds 128 complete projected actors. */
#define SPILL_CACHE ((Seen *)0xbb00u)
#define SPILL_CACHE_CAPACITY 128
void save_spill_projection(uint8_t index, uint16_t depth, int16_t x) BANKED;
void sort_spill(uint8_t count) BANKED;
uint8_t read_spill_batch(SpriteCursor *cursor) BANKED;
#define SPRITE_OVERFLOW (*(uint8_t *)0xdbf0u) /* WRAM 5, after the saved candidate list. */
uint8_t next_sprite_batch(SpriteCursor *cursor) BANKED;
void restore_sprite_batch(void) BANKED;
typedef struct {
    Level level;
    uint16_t x, y;
    int16_t cx, cy;
    uint16_t ticks, kills, monsters, items, songpos, songlen;
    uint8_t mission, yaw, weapon, owned, keys, hp, armor, ammo[3], firing, delay, hurt, walk, mode,
        prev, redraw, pg;
    uint8_t music_delay, last_low, last_high, pulse, sfx, skill, choice, zone, door_anim, door_sector,
        door_mode;
    uint16_t sector_time, seconds;
    uint8_t time_frac;
    uint16_t depth[40];
    Seen seen[6];
    uint8_t seen_count, bosses;
    Rom gun, images[4];
    uint8_t gun_cache, object_cache[3], pose_cache[3], size_cache[3];
    uint8_t hudhp, hudarmor, hudammo, hudkeys;
    Rom faces[5];
    uint8_t face_cache;
    uint8_t latched, clock, clock_keys, light;
    uint16_t active_count;
    uint8_t sprite_tiles[4];
    Rom performance_map, performance_atlas, performance_flats;
    uint8_t near_actions, actor_phase, gun_dest;
    uint16_t actor_ticks;
    uint8_t walk_actions;
    Rom performance_far;
    uint8_t performance_buffer, pending_buffer, last_object_count;
    Rom deck_extra;
    uint16_t struck_id;
    uint8_t struck_ticks, prompt, hud_prompt;
    int16_t cache_anchor_x, cache_anchor_y;
    uint8_t used_switches[32], exit_delay, exit_secret, button_count;
    Rom panel_images[10];
    int8_t view_floor; /* Camera base in eight-unit sectors, independent of collision. */
    uint8_t cache_yaw;
    uint8_t front_buffer, sprite_bg, bg_pending;
    Rom wall_edges;
    uint8_t palette_live, palette_next, overlay_colors[8], can_spare_palette;
    uint8_t sprite_back_live, sprite_back_next;
    int8_t turn_pending;
    uint8_t turn_age, priority_objects, sampled_turn, unclocked_turn, shot_actions;
    uint16_t attacking_groups, footing_block;
    uint8_t fog_count;
    uint8_t support_sector, trial_support; /* Highest floor touching the marine at each position. */
    uint8_t fast_bright; /* Palette 5 lighting, reset when Fast Play is installed. */
} Game;
typedef char GameMustFitFixedRam[(sizeof(Game) <= 508) ? 1 : -1];
typedef char GameAssemblyOffsets[(offsetof(Game,yaw) == 0x97 && offsetof(Game,depth) == 0xb8) ? 1 : -1];
#define G (*(Game *)0xc100u)
/* Bit zero selects the dithered tile set in the SM83 wall painter. */
enum { VIEW_TEXTURED = 0, VIEW_DITHERED_COLOR = 1, VIEW_GEOMETRY = 2, VIEW_DITHERED = 3, VIEW_FAST = 5, VIEW_PROJECTED = 7, VIEW_SHARED = 9 };
#define GEOMETRY_REFRESH (*(volatile uint8_t *)0xc2fdu)
#define GEOMETRY_SEEN (*(uint8_t *)0xc2fcu)
extern __at (0xc2fe) uint8_t geometry_only;
extern __at (0xc2ff) uint8_t view_mode;
/* Modes 5, 7 and 9 share cached posts, actor projection and live heights.
   All retain bit zero for the shared SM83 kernels. */
#define CACHED_VIEW(mode) ((mode) >= VIEW_FAST)
#define RAPID_GRID (geometry_only || CACHED_VIEW(view_mode))
void geometry_tiles(void) BANKED;
void geometry_present(void) BANKED;
void geometry_column(void) BANKED;
void grayscale_palette(uint8_t *colors, uint8_t entries) BANKED;
#define DEPTH_TILE_BASE 8       /* Thirteen bank-zero tiles in geometry view. */
void read_atlas_tile(uint8_t id, uint8_t *pixels) BANKED;
void begin_ray_frame(void) BANKED;
void cache_sight_portals(void) BANKED;
void apply_sight_portals(uint8_t restore) BANKED;
void flat_sky_tile(uint8_t id, uint8_t *pixels) BANKED;
void use_flat_landmarks(void) BANKED;
void paint_flat_door(uint8_t u) BANKED;
void load_sky_lookup(void) BANKED;
#define SECT ((Sector *)0xc500u)
#define CACHE ((uint8_t *)0xa000u)
#define THINGS ((Thing *)0xd000u)  /* WRAM bank 4 */
#define HUD_BUF ((uint8_t *)0xd000u) /* WRAM bank 5 */
#define TMP ((uint8_t *)0xb200u) /* SRAM 0, palette staging after asset setup */
#define OAM_BUF ((uint8_t *)0xc000u)
#define PLAY 1
#define MAP 2
#define TITLE 3
#define MENU 4
#define INTER 5
#define DEAD 6
#define ENDING 7
#define INPUT_FAULT 8
#define NO_SECTOR 255
#define TECH_PILLAR 27
/* Keep opponents, shots, keys and the floor corpse visible past scenery. */
#define PRIORITY_OBJECT(kind, id) ((kind) < 6 || ((kind) >= 10 && (kind) <= 12) || (kind) == 33 || ((id) & 0x8000))
enum { PROMPT_NONE, PROMPT_OPEN, PROMPT_USE, PROMPT_EXIT, PROMPT_LOCK };

#define PERF_PAL ((uint8_t *)0xb200u)
#define ACTOR_BIN(z) ((z) < 128 ? (z) : 128u + (((z)-128u) >> 2))
#define PERF_SKY ((uint8_t *)0xb700u)
#define PERF_TILES ((uint8_t *)0xd000u) /* WRAM bank 2, two 32 x 14 background maps */
#define PERF_ATTR ((uint8_t *)0xd200u)
typedef struct {
    uint16_t cell;
    uint8_t range, u, sector, axis, fog;
} RayHit;
void stage_sprite_tiles(const Rom *image, uint16_t slot_count) NONBANKED NAKED;
/* Number of eight-pixel wall lanes sharing a ray in the current render page. */
#define POST_WIDTH (*(uint8_t *)0xd1bcu)
#define WALL_TOP ((uint8_t *)0xd5b0u)
#define WALL_BOTTOM ((uint8_t *)0xd5d0u)
void finish_edges(uint8_t flags) BANKED;
void load_flat_steps(void) BANKED;
void write_dither_tile(uint8_t *dst, uint8_t light) BANKED;
void paint_flat_step(void) BANKED;
void fill_floor_span(uint16_t rows) BANKED;
void paint_flat_cabinet(uint8_t u) BANKED;
#define SHORE_HEIGHT ((uint8_t *)0xd1c0u)
#define DETAIL_COUNT (*(uint8_t *)0xd5efu)
#define DETAIL_TILES ((uint8_t *)0xd400u)
void draw_recess_sides(void) BANKED;
#define LEDGE_OUTER_Y ((uint8_t *)0xd55cu)
#define LEDGE_INNER_Y ((uint8_t *)0xd570u)
void draw_recess_treads(void) BANKED;
uint8_t terrain_pitch(void) BANKED;
void set_view_pitch(uint8_t pitch) BANKED;
#define VIEW_PITCH_NEG (*(uint8_t *)0xc0b8u)
#define VIEW_TILTING (*(uint8_t *)0xc0bfu)
#define HORIZON_ROW (*(uint8_t *)0xc0b9u)
#define HORIZON_Y (*(uint8_t *)0xc0bau)
void select_door_probe(void) BANKED;
void stage_door_probe(void) BANKED;
void restore_door_column(void) BANKED;
void blend_door_probe(void) BANKED;
void prepare_deck(void) BANKED;
void draw_planes(uint8_t flags) BANKED;
void draw_sky_rows(void) BANKED;
void install_ray_kernels(void) BANKED;
uint8_t source_upper_anchor(uint8_t near,uint8_t far) BANKED;
uint8_t source_lower_anchor(uint8_t near,uint8_t far) BANKED;
void stage_source_plane_surface(uint16_t source_id,uint8_t near,uint8_t far) BANKED;
void apply_source_upper_anchor(void) BANKED;
void prepare_performance(void) BANKED;
void load_view_art(void) BANKED;
void update_projection(int8_t floor, uint8_t rebuild) BANKED;
void refresh_door(uint8_t sector) BANKED;
void draw_switches(void) BANKED;
void draw_performance(void) BANKED;
void scan_horizon(void) BANKED;
void poll_frame(void) NONBANKED;
void finish_frame(void) NONBANKED;
void finish_frame_banked(void) BANKED;
void copy_rom(const Rom *r, uint16_t off, void *dst, uint16_t n) NONBANKED;
void load_level_data(uint8_t n) BANKED;
void save_checkpoint(void) BANKED;
uint8_t load_checkpoint(void) BANKED;
void load_assets(void) BANKED;
/* WRAM 5 holes between the key tiles and the HUD palette attributes. */
#define SPRITE_SHAPES ((uint8_t *)0xd140u)
#define SPRITE_IMAGES ((Rom *)0xd280u)
void load_sprite_directory(void) BANKED;
void get_gun(uint8_t idx, Rom *out) BANKED;
uint16_t filter_actors(void) BANKED;
#define TARGET_PLAYER 0xfffeu
#define TARGET_NONE 0xffffu
#define MAX_SHOTS 16
/* WRAM4 after the 96-entry visibility shortlist. The first six shot
   records keep their original addresses for the OAM projection path. */
/* SDCC emits unused static inline bodies. Only projectile consumers opt in. */
#ifdef DOOM_USE_SHOT_HELPER
static inline Shot *shot_at(uint8_t i) {
    return i < 6 ? SHOTS+i : ((Shot *)0xdd00u)+(i-6);
}
#endif
typedef struct { int16_t z, dz; uint16_t owner; } Flight;
#define FLIGHTS ((Flight *)0xdd50u) /* z and dz in sixteenths of a map unit */
uint8_t player_sector(uint16_t x,uint16_t y,uint8_t from) BANKED;
uint8_t original_sector(uint16_t x,uint16_t y) BANKED;
uint8_t canonical_plane_sector(uint8_t sector) BANKED;
void reset_motion(void) BANKED;
void reset_monsters(void) BANKED;
void advance_monsters(uint8_t elapsed) BANKED;
void alert_monsters(void) BANKED;
void retaliate(uint16_t id,uint16_t source,uint8_t pain) BANKED;
uint8_t monster_pose(uint16_t id) BANKED;
uint8_t actor_sight(uint16_t x,uint16_t y,uint16_t tx,uint16_t ty) BANKED;
void monster_hit_from(Thing *o,uint16_t power,uint16_t source) BANKED;
void launch_missile(uint8_t kind,uint16_t owner,uint8_t yaw,int16_t dz) BANKED;
void rocket_aim(uint8_t *yaw,int16_t *dz) BANKED;
uint8_t actor_bearing(int16_t dx,int16_t dy) BANKED;
void point_sound(uint16_t origin,uint8_t sound,uint16_t x,uint16_t y) BANKED;
void sector_sound(uint8_t sector,uint8_t sound) BANKED;
void hit_barrel_from(Thing *o,uint8_t power,uint16_t source) BANKED;
void origin_sound(uint16_t origin,uint8_t sound,uint16_t distance) BANKED;
void actor_sound(uint16_t id,uint8_t sound) BANKED;
uint8_t chase(Thing *o,uint8_t wanted,uint8_t sector) BANKED;
void refresh_active(void) BANKED;
void fill_cache(void) BANKED;
uint16_t ledge_window(uint8_t x, uint8_t y) BANKED;
void prefetch_window(void) BANKED;
void video_screen(Rom *r) BANKED;
void copy_cache_block(const uint8_t *src, uint8_t *dst) NONBANKED;
void video_game(void) BANKED;
void video_present(void) BANKED;
void video_light(void) BANKED;
void read_panel_column(const uint8_t *src, uint8_t *dst) NONBANKED NAKED;
void video_hud(void) BANKED;
uint8_t video_objects(uint8_t fresh) BANKED;
void video_commit_objects(void) BANKED;
void start_level(uint8_t n, uint8_t fresh) BANKED;
void press_switch(uint8_t line, uint8_t type) BANKED;
void release_buttons(uint8_t elapsed) BANKED;
uint8_t aimed_action(uint8_t shooting, uint16_t reach) BANKED;
uint8_t crossed_action(uint8_t i, int16_t old_x, int16_t old_y) BANKED;
uint8_t clear_to_action(int16_t x, int16_t y) BANKED;
enum { WEAPON_READY, WEAPON_ATTACK, WEAPON_LOWER, WEAPON_RAISE };
/* Fixed WRAM directly after the two sample buffers at CD40..CD5F. */
typedef struct {
    uint8_t mode, index, flash, clock, held, attack_down, pending, travel, drop;
    volatile uint8_t sampled_down, trigger_edge; /* Written by the fixed-ROM timer. */
    uint8_t timer_lo, timer_hi;
    volatile uint8_t timer_now;
} WeaponState;
#define BACKPACK (*(uint8_t *)0xcdcau)
#define BULLET_RESERVE (*(uint8_t *)0xcdcbu)
#define PARTIAL_INVIS (*(uint16_t *)0xcdccu)
#define LIGHT_GOGGLES (*(uint16_t *)0xcdceu)
#define SECRET_VISITED ((uint8_t *)0xcdd1u)
#define FOUND_SECRETS (*(uint8_t *)0xcdf1u)
void start_tally(void) BANKED;
void show_finale(void) BANKED;
uint8_t advance_tally(uint8_t just) BANKED;
void tick_tally(void) BANKED;
#define COMPUTER_MAP (*(uint8_t *)0xcdd0u)
uint8_t extra_picture(uint8_t kind, uint8_t size, Rom *image) BANKED;
void load_pickups(void) BANKED;
uint8_t pickup(uint8_t kind,uint8_t variant) BANKED;
uint8_t give_ammo(uint8_t slot, uint8_t amount) BANKED;
#define BLUE_ARMOR (*(uint8_t *)0xcd6eu)
#define WEAPON (*(WeaponState *)0xcd60u)
#include "command_queue.h"
typedef char TriggerOffsets[(offsetof(WeaponState,sampled_down)==9 && offsetof(WeaponState,trigger_edge)==10 && offsetof(WeaponState,timer_now)==13) ? 1 : -1];
void fire_weapon(void) BANKED;
void weapon_tick(uint8_t keys, uint8_t just) BANKED;
void weapon_reset(void) BANKED;
void game_tick(uint8_t keys, uint8_t just) BANKED;
void game_panel(void) BANKED;
void map_view_label(void) BANKED;
void audio_init(void) BANKED;
void audio_reset_level(void) BANKED;
void play_sound(uint8_t sound) BANKED;
uint8_t doom_random(void) BANKED;
uint8_t monster_feedback(uint16_t id, uint8_t kind, uint8_t event) BANKED;
void player_feedback(uint8_t sound, uint8_t tics) BANKED;
void feedback_tick(uint8_t tics) BANKED;
void damage(uint8_t amount) BANKED;
void hit_barrel(Thing *barrel, uint8_t power) BANKED;
/* The largest imported map uses 250 sectors, ending just before CCD0. */
#define SPECIAL_SECTOR (*(uint8_t *)0xccf8u)
#define TELEPORT_WAIT (*(uint8_t *)0xccf9u)
#define BOSS_WAIT (*(uint8_t *)0xccfau)
#define BARON_PAGES ((uint8_t *)0xbf00u) /* SRAM 2, fourth page of the final ray block */
#define FOG_FIRST 41
#define DISABLED_SPECIALS ((uint8_t *)0xccd0u)
typedef struct { int8_t low, high, next, ceil; } Bounds;
void sector_limits(uint8_t id,Bounds *out) BANKED;
uint8_t donut_ring(uint8_t pillar,uint8_t *outer) BANKED;
void load_interactions(void) BANKED;
void update_special_sector(void) BANKED;
void teleport_player(uint8_t tag) BANKED;
void invalidate_contacts(void) BANKED;
uint8_t step_sector(uint16_t x,uint16_t y) BANKED;
uint8_t effect_picture(uint8_t kind,uint8_t size,Rom *image) BANKED;
void monster_hit(Thing *o, uint16_t power) BANKED;
void spawn_shot(uint8_t kind, uint16_t x, uint16_t y, int8_t dx, int8_t dy) BANKED;
void tick_doom_missiles(uint8_t elapsed) BANKED;
/* Reset blocked-axis retries on an actual collision change. A display
   refresh may span several commands and must never change their physics. */
#define PRESSURE (*(uint8_t *)0xcd3du)
#define LIVE_SHOTS (*(uint8_t *)0xccf7u)
void player_hitscan(uint8_t weapon,uint8_t refire) BANKED;
/* Projection scratch is shared with the monster hearing flood in SRAM 3.
   A zero range forces the next shot to project from the current world. */
#define AIM_BATCH_RANGE (*(uint16_t *)0xce8eu)
#define WEAPON_REFIRE (*(uint8_t *)0xccf6u)
uint8_t blocked_use(void) BANKED;
uint8_t line_has_switch(uint8_t line) BANKED;
void start_door(uint8_t sector, uint8_t returns) BANKED;
void operate(Action *a) BANKED;
void reset_movers(void) BANKED;
void advance_movers(uint8_t elapsed) BANKED;
void reset_combat_clock(void) BANKED;
uint8_t combat_clock(void) BANKED;
void combat_special_tick(void) BANKED;
void combat_world_tick(void) BANKED;
void world_sound(uint8_t sound) BANKED;
void monster_voice(uint16_t id, uint8_t kind, uint8_t event) BANKED;
enum { VOICE_ALERT, VOICE_ATTACK, VOICE_PAIN, VOICE_DEATH, VOICE_ACTIVE, VOICE_CLAW, VOICE_GIB };
void saw_idle(void) BANKED;
void change_saw(uint8_t weapon) BANKED;
void music_tick(uint8_t frames) BANKED;
void poll_controls(void) NONBANKED;
void poll_controls_banked(void) BANKED;
void sample_aim(void) BANKED;
void frame_wait(void) BANKED;
void doom_main(void) BANKED;
#endif
