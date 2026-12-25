/* The walking body as a library: one row of numbers in, twelve motor commands out. */
#include "think.h"
#include "gait.h"

static Think B;
void start(void) { think_init(&B, GAIT); }
void rest(void) { think_rest(&B); }
/* v: position 3, velocity 3, roll pitch yaw, gyro 3, joint angles 12, joint speeds 12, goal 2, contacts 2, and how many ticks ago this was seen, or -1 */
void act(const double *v, double *u) {
  State s; memcpy(&s.x, v, 96); memcpy(s.q, v + 12, 96); memcpy(s.dq, v + 24, 96); memcpy(s.goal, v + 36, 16); s.c[0] = v[38] > .5; s.c[1] = v[39] > .5;
  s.age = (int)v[40];
  think_act(&B, &s, u);
}
