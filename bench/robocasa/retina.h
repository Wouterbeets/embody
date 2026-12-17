#ifndef EMBODY_ROBOCASA_RETINA_H
#define EMBODY_ROBOCASA_RETINA_H

#include <stdint.h>

/*
 * Live 960x240 RGB24 tri-camera shared-memory framebuffer at /run/robot/retina.bin:
 *   Left   panel [x =   0..319, y = 0..239]: robot0_head_camera (G1 egocentric torso/head POV)
 *   Middle panel [x = 320..639, y = 0..239]: 3rd-person wall-avoiding spring-arm overview
 *   Right  panel [x = 640..959, y = 0..239]: top-down bird's-eye kitchen map (robot + open floor)
 *
 * Tear-free read protocol:
 *   1. Read seq1 = shm->seq; if (seq1 & (1ULL << 63)) retry (writer active).
 *   2. Copy pixels (width * height * 3 bytes, RGB24 top-down row-major).
 *   3. Read seq2 = shm->seq; if (seq1 != seq2) retry.
 */
#define ROBOCASA_RETINA_MAGIC 0x41544552u /* "RETA" */
#define ROBOCASA_RETINA_W     960
#define ROBOCASA_RETINA_H     240
#define ROBOCASA_RETINA_C     3
#define ROBOCASA_RETINA_BYTES (ROBOCASA_RETINA_W * ROBOCASA_RETINA_H * ROBOCASA_RETINA_C)

typedef struct {
    uint32_t magic;    /* ROBOCASA_RETINA_MAGIC ("RETA") */
    uint32_t version;  /* 1 */
    uint64_t seq;      /* monotonic frame seq; bit 63 is busy flag during write */
    uint32_t width;    /* 960 (3 x 320) */
    uint32_t height;   /* 240 */
    uint32_t channels; /* 3 (RGB24, top-down, row-major) */
    uint32_t reserved;
    uint64_t t_ms;     /* wall-clock ms since world start */
    uint8_t  pad[24];  /* pad header to 64 bytes */
    uint8_t  pixels[ROBOCASA_RETINA_BYTES];
} RobocasaRetinaShm;

#endif
