#ifndef EMBODY_KITCHEN_RETINA_H
#define EMBODY_KITCHEN_RETINA_H

#include <stdint.h>

#define KITCHEN_RETINA_MAGIC 0x41544552u /* "RETA" */
#define KITCHEN_RETINA_W     480
#define KITCHEN_RETINA_H     360
#define KITCHEN_RETINA_C     3
#define KITCHEN_RETINA_BYTES (KITCHEN_RETINA_W * KITCHEN_RETINA_H * KITCHEN_RETINA_C)

typedef struct {
    uint32_t magic;    /* KITCHEN_RETINA_MAGIC ("RETA") */
    uint32_t version;  /* 1 */
    uint64_t seq;      /* monotonic frame seq; bit 63 is busy flag during write */
    uint32_t width;    /* 480 */
    uint32_t height;   /* 360 */
    uint32_t channels; /* 3 (RGB24, top-down, row-major) */
    uint32_t reserved;
    uint64_t t_ms;     /* wall-clock ms since world start */
    uint8_t  pad[24];  /* pad header to 64 bytes */
    uint8_t  pixels[KITCHEN_RETINA_BYTES];
} KitchenRetinaShm;

#endif
