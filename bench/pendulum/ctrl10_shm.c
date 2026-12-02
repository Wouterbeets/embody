#include <stdio.h>
#include <stdlib.h>
#include "dyn.h"
#include "traj.h"
#include "policy.h"
#ifndef FMODE
#define FMODE 3
#endif
#ifndef KFH
#define KFH "kfl.h"
#endif
#include "filt.h"
#ifndef PMOD
#define PMOD 5
#endif
#ifndef TOLV
#define TOLV 0.06
#endif
#ifndef TOLZ
#define TOLZ 0.0001
#endif

static void rk4h(const double *s, double u, double *o, double h) {
	double k1[NX], k2[NX], k3[NX], k4[NX], t[NX];
	deriv(s, u, k1);
	for (int i = 0; i < NX; i++) t[i] = s[i] + 0.5 * h * k1[i];
	deriv(t, u, k2);
	for (int i = 0; i < NX; i++) t[i] = s[i] + 0.5 * h * k2[i];
	deriv(t, u, k3);
	for (int i = 0; i < NX; i++) t[i] = s[i] + h * k3[i];
	deriv(t, u, k4);
	for (int i = 0; i < NX; i++) o[i] = s[i] + h / 6 * (k1[i] + 2 * k2[i] + 2 * k3[i] + k4[i]);
}

static double tipz(const double *s) {
	double th = 0, z = 0;
	for (int i = 0; i < NL; i++) {
		th += s[1 + i];
		z += P_L[i] * cos(th);
	}
	return z;
}

static double places(double v, double scale) { return round(v * scale) / scale; }

static const char *const embody_in[] = {
	"t", "x", "vx",
	"q.0", "q.1", "q.2", "q.3", "q.4", "q.5", "q.6", "q.7", "q.8", "q.9",
	"dq.0", "dq.1", "dq.2", "dq.3", "dq.4", "dq.5", "dq.6", "dq.7", "dq.8", "dq.9",
};
static const char *const embody_out[] = {
	"u", "predict.expect.vx", "predict.expect.tip_z", "predict.tol.vx", "predict.tol.tip_z", "predict.horizon",
};

static void embody_step(const double *in, double *out) {
	double s[NX];
	int tk = (int)in[0];
	s[0] = in[1];
	s[NQ] = in[2];
	for (int i = 0; i < NL; i++) {
		s[1 + i] = in[3 + i];
		s[NQ + 1 + i] = in[3 + NL + i];
	}
	if (tk == 0) F_init = 0;
	filt(s, s);
	double u = policy(tk, s);
	F_u = u;
	out[0] = places(u, 1e6);
	if (tk % PMOD) return;
	double p[NX], o[NX];
	memcpy(p, s, sizeof p);
	for (int h = 0; h < 10; h++) {
		double uu = policy(tk + h, p);
		rk4h(p, uu, o, DT);
		memcpy(p, o, sizeof p);
	}
	out[1] = places(p[NQ], 1e5);
	out[2] = places(tipz(p), 1e5);
	out[3] = TOLV;
	out[4] = TOLZ;
	out[5] = 10;
}

#include "embody_resident.h"
