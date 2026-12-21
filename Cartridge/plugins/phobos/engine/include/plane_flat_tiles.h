#ifndef PLANE_STATIC_H
#define PLANE_STATIC_H
/* These flat-view-only patterns occupy otherwise unused signed BG IDs.
   The union of all flat renderer IDs excludes 69..79, 81..84 and 86..115.
   These are signed BG addresses at 9450..973F, above native OBJ art. */
#define STATIC_PLANE_USED (*(uint8_t *)0xb2dbu)
#define IS_PLANE_STATIC(id) ((uint8_t)((id)-69)<11 || (uint8_t)((id)-81)<4 || (uint8_t)((id)-86)<30)
void load_static_plane(void) BANKED;
void reserve_static_plane(void) BANKED;
uint8_t try_static_plane(uint16_t cell,uint16_t dry) BANKED;
uint8_t plane_contours_active(void) BANKED;
#endif
