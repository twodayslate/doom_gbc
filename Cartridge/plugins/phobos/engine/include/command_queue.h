#ifndef DOOM_COMMAND_QUEUE_H
#define DOOM_COMMAND_QUEUE_H

/* Fixed WRAM formerly used by the32-entry movement-only ring. Producer and
   consumer sequences are16-bit and published atomically. Render code never
   owns this state. SIM_TIC advances only when a queued35Hz command is consumed;
   WEAPON.timer_now remains the interrupt wall clock for non-gameplay screens. */
#define COMMAND_WRITE (*(volatile uint16_t *)0xcd10u)
#define COMMAND_READ (*(volatile uint16_t *)0xcd12u)
#define SIM_TIC (*(uint8_t *)0xcd14u)
#define COMMAND_PREVIOUS (*(uint8_t *)0xcd15u)
#define COMMAND_LEVEL (*(uint8_t *)0xcd16u)
#define COMMAND_ENABLED (*(volatile uint8_t *)0xcd17u)
#define COMMAND_OVERFLOW (*(volatile uint8_t *)0xcd18u)
#define COMMAND_VIEW_DIRTY (*(uint8_t *)0xcd19u)
#define COMMAND_EDGES (*(volatile uint8_t *)0xcd1au)

/*512 bytes,14.63seconds at35Hz. A full queue is a detectable capacity fault;
   the producer never overwrites unread commands. Native timing tests must
   bound the high-water below this limit, including render and IRQ work. */
#define COMMAND_CAPACITY 512u
#define COMMAND_FIFO ((uint8_t *)0xde00u) /* WRAM5 only. */

void reset_command_queue(void) BANKED;
uint16_t pending_commands(void) BANKED;
uint8_t pop_command(void) BANKED;

#endif
