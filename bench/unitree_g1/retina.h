#ifndef EMBODY_G1_RETINA_H
#define EMBODY_G1_RETINA_H

#include <stdint.h>

#define G1_RETINA_MAGIC 0x41544552u /* "RETA" */
#define G1_RETINA_W     480
#define G1_RETINA_H     360
#define G1_RETINA_C     3
#define G1_RETINA_BYTES (G1_RETINA_W * G1_RETINA_H * G1_RETINA_C)

typedef struct {
    uint32_t magic;    /* G1_RETINA_MAGIC */
    uint32_t version;  /* 1 */
    uint64_t seq;      /* monotonic frame sequence number */
    uint32_t width;    /* 480 */
    uint32_t height;   /* 360 */
    uint32_t channels; /* 3 (RGB24, top-down, row-major) */
    uint32_t reserved;
    uint64_t t_ms;     /* wall-clock ms since world start */
    uint8_t  pad[24];  /* pad header to 64 bytes */
    uint8_t  pixels[G1_RETINA_BYTES];
} G1RetinaShm;

#endif
