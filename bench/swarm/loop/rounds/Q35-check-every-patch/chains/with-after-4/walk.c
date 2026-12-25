/* The walking body as a program: one line of numbers in, twelve motor commands out. A line that starts with "s" starts a new walk. */
#include <stdio.h>
#include <stdlib.h>
#include "walk.h"
#include "gait.h"

int main(void) {
  static char line[4096]; Walk b; memset(&b, 0, sizeof b); memcpy(b.p, GAIT, sizeof b.p);
  while (fgets(line, sizeof line, stdin)) {
    char *p = line; double v[45], u[12]; int fresh = *p == 's', first = 0; State s;
    if (fresh) first = strtol(p + 1, &p, 10);
    for (int i = 0; i < 45; i++) v[i] = strtod(p, &p);
    s.x = v[0]; s.y = v[1]; s.z = v[2]; s.vx = v[3]; s.vy = v[4]; s.roll = v[5]; s.pitch = v[6]; s.yaw = v[7]; s.wx = v[8]; s.wy = v[9]; s.wz = v[10];
    memcpy(s.q, v + 11, 96); memcpy(s.dq, v + 23, 96); s.goal[0] = v[35]; s.goal[1] = v[36]; s.c[0] = v[37]; s.c[1] = v[38]; s.sticky[0] = v[39]; s.sticky[1] = v[40]; s.lean[0] = v[41]; s.lean[1] = v[42]; s.late[0] = (int)v[43]; s.late[1] = (int)v[44];
    if (fresh) { b.first = first; walk_start(&b, &s); }
    walk_act(&b, &s, u);
    for (int i = 0; i < 12; i++) printf(i ? " %.4f" : "%.4f", u[i]);
    putchar('\n'); fflush(stdout);
  }
}
