/* What changes when a knee has become sticky (dry friction of about 150 Nm, found by sticky.py). Order of the gait numbers as in walk.h. */
static const double SWINGS[NG] = {-8, 0, 0, 0, 0, -0.1, 0, -0.1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0};     /* while it swings */
static const double STANDS[NG] = {-8, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0};     /* while it stands */
#define FRICTION 0.8     /* command that cancels the friction */
#define REST_SPEED 0.4     /* rad/s under which it counts as resting */
#define REST_PUSH 0.3
#define STAND_PUSH 0.5
#define STAND_MOVE 1
#define STICKY_SLOW -0.05     /* m/s */
