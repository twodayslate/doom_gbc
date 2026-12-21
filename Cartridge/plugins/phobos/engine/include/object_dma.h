#ifndef OBJECT_DMA_H
#define OBJECT_DMA_H
#define SMALL_FRONT (*(uint8_t *)0xda8bu) /* WRAM 5, compact pose ownership. */
#define SMALL_NEXT (*(uint8_t *)0xda8cu)
/* Forty crop-key bytes after the cached HUD attributes and before gun art. */
#define SMALL_CROPS ((uint8_t *)0xd5d0u) /* WRAM 5 */
static void dma(const void *source, uint16_t dest, uint8_t count) {
    uint16_t src = (uint16_t)source;
    if (!count)
        return;
    HDMA1_REG = src >> 8;
    HDMA2_REG = src & 0xf0;
    HDMA3_REG = (dest >> 8) & 31;
    HDMA4_REG = dest & 0xf0;
    if (LCDC_REG & 128) {
        /* Start during OAM scan. Starting HDMA in HBlank is undefined on CGB. */
        while ((STAT_REG & 3) != 2) {
        }
        HDMA5_REG = 128 | (count - 1);
        while (!(HDMA5_REG & 128)) {
        }
    } else
        HDMA5_REG = count - 1;
}
#endif
