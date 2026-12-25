/* The walking body as a program: one line of numbers in, twelve motor commands out. A line that starts with "s" starts a new walk. */
#include <stdio.h>
#include <stdlib.h>
#include "walk.h"
#include "gait.h"
#include "fix.h"

int main(void) {
  static char line[4096]; Walk b; memset(&b, 0, sizeof b); memcpy(b.p, GAIT, sizeof b.p); memcpy(b.fx, FIX, sizeof b.fx);
  while (fgets(line, sizeof line, stdin)) {
    char *p = line; double v[40], u[12]; int fresh = *p == 's', first = 0; State s;
    if (fresh) first = strtol(p + 1, &p, 10);
    for (int i = 0; i < 40; i++) v[i] = strtod(p, &p);
    s.x = v[0]; s.y = v[1]; s.z = v[2]; s.vx = v[3]; s.vy = v[4]; s.roll = v[5]; s.pitch = v[6]; s.yaw = v[7]; s.wx = v[8]; s.wy = v[9]; s.wz = v[10];
    memcpy(s.q, v + 11, 96); memcpy(s.dq, v + 23, 96); s.goal[0] = v[35]; s.goal[1] = v[36]; s.c[0] = v[37]; s.c[1] = v[38]; s.vz = v[39];
    if (fresh) { b.first = first; walk_start(&b, &s); }
    walk_act(&b, &s, u);
    for (int i = 0; i < 12; i++) printf(i ? " %.4f" : "%.4f", u[i]);
    printf(" %.3f %.3f %d %d %d %.2f %.2f %.2f %d %d", b.gain[0], b.gain[1], b.bad[0] + 2 * b.bad[1], b.took[0], b.took[1], b.wind[0], b.wind[1], b.load, b.late[0], b.late[1]);
    putchar('\n'); fflush(stdout);
  }
}
