/* The walking body as a program: one line of numbers in, twelve motor commands out. A line that starts with "s" starts a new walk; "r" says
   that the motors are off and gets no answer. The 13th number out is the delay the body has measured, in ms. */
#include <stdio.h>
#include <stdlib.h>
#include "walk.h"
#include "gait.h"

int main(void) {
  static char line[4096]; Walk b; walk_init(&b, GAIT);
  while (fgets(line, sizeof line, stdin)) {
    if (*line == 'r') { walk_rest(&b); continue; }
    char *p = line; double v[39], u[12]; int fresh = *p == 's', first = 0; State s;
    if (fresh) first = strtol(p + 1, &p, 10);
    for (int i = 0; i < 39; i++) v[i] = strtod(p, &p);
    s.x = v[0]; s.y = v[1]; s.z = v[2]; s.vx = v[3]; s.vy = v[4]; s.roll = v[5]; s.pitch = v[6]; s.yaw = v[7]; s.wx = v[8]; s.wy = v[9]; s.wz = v[10];
    memcpy(s.q, v + 11, 96); memcpy(s.dq, v + 23, 96); s.goal[0] = v[35]; s.goal[1] = v[36]; s.c[0] = v[37]; s.c[1] = v[38];
    if (fresh) { b.first = first; walk_start(&b, &s); }
    walk_act(&b, &s, u);
    for (int i = 0; i < 12; i++) printf(i ? " %.4f" : "%.4f", u[i]);
    printf(" %.1f\n", b.ear.lag); fflush(stdout);
  }
}
