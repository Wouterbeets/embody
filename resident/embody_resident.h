#ifndef EMBODY_RESIDENT_H
#define EMBODY_RESIDENT_H

#include <fcntl.h>
#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <unistd.h>
#ifdef __linux__
#include <signal.h>
#include <sys/prctl.h>
#endif

#define EMBODY_COUNT(a) (sizeof(a) / sizeof((a)[0]))
#define EMBODY_MAX 512
#define EMBODY_SHM_MAGIC 0x31424D45u
#define EMBODY_SHM_SIZE (64 + 4096 + EMBODY_MAX * 8 * 2)

#if defined(__x86_64__) || defined(__i386__)
#define EMBODY_PAUSE() __builtin_ia32_pause()
#elif defined(__aarch64__)
#define EMBODY_PAUSE() __asm__ __volatile__("yield")
#else
#define EMBODY_PAUSE() ((void)0)
#endif

#ifndef EMBODY_NO_MAIN
static void embody_step(const double *in, double *out);
#endif

typedef void (*embody_step_fn)(const double *in, double *out);

typedef struct {
	char key[256];
	double v;
} embody_kv;

static embody_kv embody_kvs[2048];
static int embody_nkv;
static const char *embody_p;

static void embody_ws(void) {
	while (*embody_p == ' ' || *embody_p == '\t' || *embody_p == '\n' || *embody_p == '\r')
		embody_p++;
}

static void embody_put(const char *k, size_t klen, double v) {
	if (embody_nkv >= (int)EMBODY_COUNT(embody_kvs))
		return;
	if (klen >= sizeof embody_kvs[embody_nkv].key)
		klen = sizeof embody_kvs[embody_nkv].key - 1;
	memcpy(embody_kvs[embody_nkv].key, k, klen);
	embody_kvs[embody_nkv].key[klen] = 0;
	embody_kvs[embody_nkv].v = v;
	embody_nkv++;
}

static size_t embody_string(char *out, size_t cap) {
	size_t n = 0;
	embody_p++;
	while (*embody_p && *embody_p != '"') {
		if (*embody_p == '\\' && embody_p[1])
			embody_p++;
		if (out && n + 1 < cap)
			out[n++] = *embody_p;
		embody_p++;
	}
	if (*embody_p == '"')
		embody_p++;
	if (out)
		out[n] = 0;
	return n;
}

static size_t embody_u32(char *dst, int v) {
	char tmp[16];
	size_t n = 0;
	do {
		tmp[n++] = (char)('0' + (v % 10));
		v /= 10;
	} while (v > 0);
	for (size_t i = 0; i < n; i++)
		dst[i] = tmp[n - 1 - i];
	return n;
}

static void embody_value(char *key, size_t klen) {
	embody_ws();
	char c = *embody_p;
	if (c == '{') {
		embody_p++;
		for (;;) {
			embody_ws();
			if (*embody_p == '}') {
				embody_p++;
				return;
			}
			if (!*embody_p)
				return;
			if (*embody_p != '"') {
				embody_p++;
				continue;
			}
			char k[128];
			size_t kl = embody_string(k, sizeof k);
			embody_ws();
			if (*embody_p == ':')
				embody_p++;
			size_t next = klen;
			if (klen + (klen ? 1 : 0) + kl < 256) {
				if (klen)
					key[next++] = '.';
				memcpy(key + next, k, kl);
				next += kl;
				key[next] = 0;
			}
			embody_value(key, next);
			key[klen] = 0;
			embody_ws();
			if (*embody_p == ',')
				embody_p++;
		}
	} else if (c == '[') {
		embody_p++;
		for (int i = 0;; i++) {
			embody_ws();
			if (*embody_p == ']') {
				embody_p++;
				return;
			}
			if (!*embody_p)
				return;
			char idx[16];
			size_t il = embody_u32(idx, i);
			size_t next = klen;
			if (klen + (klen ? 1 : 0) + il < 256) {
				if (klen)
					key[next++] = '.';
				memcpy(key + next, idx, il);
				next += il;
				key[next] = 0;
			}
			embody_value(key, next);
			key[klen] = 0;
			embody_ws();
			if (*embody_p == ',')
				embody_p++;
		}
	} else if (c == '"') {
		embody_string(NULL, 0);
	} else if (c == 't') {
		embody_p += strncmp(embody_p, "true", 4) == 0 ? 4 : 1;
		embody_put(key, klen, 1);
	} else if (c == 'f') {
		embody_p += strncmp(embody_p, "false", 5) == 0 ? 5 : 1;
		embody_put(key, klen, 0);
	} else if (c == 'n') {
		embody_p += strncmp(embody_p, "null", 4) == 0 ? 4 : 1;
		embody_put(key, klen, NAN);
	} else if (c) {
		char *end;
		double v = strtod(embody_p, &end);
		if (end == embody_p) {
			embody_p++;
			return;
		}
		embody_p = end;
		embody_put(key, klen, v);
	}
}

static void embody_num(double v) {
	if (isnan(v) || isinf(v))
		fputs("null", stdout);
	else
		printf("%.12g", v);
}

static int embody_pred(const char *name, const char *group, const char **field) {
	size_t gl = strlen(group);
	if (strncmp(name, "predict.", 8) || strncmp(name + 8, group, gl))
		return 0;
	if (name[8 + gl] == '.') {
		*field = name + 9 + gl;
		return 1;
	}
	if (name[8 + gl] == 0) {
		*field = NULL;
		return 1;
	}
	return 0;
}

static void embody_emit(const char *const *out_names, const double *out, int n) {
	const char *sep = "", *field;
	int expect = 0;
	putchar('{');
	for (int i = 0; i < n; i++) {
		if (strncmp(out_names[i], "predict.", 8) == 0) {
			if (embody_pred(out_names[i], "expect", &field) && field && !isnan(out[i]))
				expect = 1;
			continue;
		}
		if (isnan(out[i]))
			continue;
		printf("%s\"%s\":", sep, out_names[i]);
		embody_num(out[i]);
		sep = ",";
	}
	if (expect) {
		printf("%s\"predict\":{", sep);
		const char *psep = "";
		const char *groups[2] = {"expect", "tol"};
		for (int g = 0; g < 2; g++) {
			const char *gsep = "";
			int open = 0;
			for (int i = 0; i < n; i++) {
				if (!embody_pred(out_names[i], groups[g], &field) || !field || isnan(out[i]))
					continue;
				if (!open) {
					printf("%s\"%s\":{", psep, groups[g]);
					psep = ",";
					open = 1;
				}
				printf("%s\"%s\":", gsep, field);
				embody_num(out[i]);
				gsep = ",";
			}
			if (open)
				putchar('}');
		}
		for (int i = 0; i < n; i++) {
			if (embody_pred(out_names[i], "horizon", &field) && !field && !isnan(out[i])) {
				printf("%s\"horizon\":", psep);
				embody_num(out[i]);
			}
		}
		putchar('}');
	}
	fputs("}\n", stdout);
	fflush(stdout);
}

static int embody_serve_jsonl_fn(const char *const *in_names, int nin, const char *const *out_names, int nout, embody_step_fn step_fn) {
	static double in[EMBODY_MAX], out[EMBODY_MAX];
	static int guess[EMBODY_MAX];
	size_t cap = 1 << 16;
	char *buf = malloc(cap);
	if (!buf || nin > EMBODY_MAX || nout > EMBODY_MAX)
		return 1;
	for (;;) {
		size_t n = 0;
		int got = 0;
		while (fgets(buf + n, (int)(cap - n), stdin)) {
			got = 1;
			n += strlen(buf + n);
			if (n && buf[n - 1] == '\n')
				break;
			if (n + 1 >= cap) {
				cap *= 2;
				char *grown = realloc(buf, cap);
				if (!grown)
					return 1;
				buf = grown;
			}
		}
		if (!got)
			return 0;
		char key[256] = {0};
		embody_nkv = 0;
		embody_p = buf;
		embody_value(key, 0);
		for (int i = 0; i < nin; i++) {
			int g = guess[i];
			if (g >= embody_nkv || strcmp(embody_kvs[g].key, in_names[i]) != 0) {
				for (g = 0; g < embody_nkv && strcmp(embody_kvs[g].key, in_names[i]) != 0; g++)
					;
				guess[i] = g;
			}
			in[i] = g < embody_nkv ? embody_kvs[g].v : NAN;
		}
		for (int i = 0; i < nout; i++)
			out[i] = NAN;
		step_fn(in, out);
		embody_emit(out_names, out, nout);
	}
}

static int embody_serve_shm_fn(const char *path, const char *const *in_names, int nin, const char *const *out_names, int nout, embody_step_fn step_fn) {
#ifdef __linux__
	prctl(PR_SET_PDEATHSIG, SIGKILL);
#endif
	pid_t parent = getppid();
	int fd = open(path, O_RDWR);
	if (fd < 0) {
		perror("embody_resident: open EMBODY_SHM");
		return 1;
	}
	unsigned char *m = mmap(NULL, EMBODY_SHM_SIZE, PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0);
	close(fd);
	if (m == MAP_FAILED) {
		perror("embody_resident: map EMBODY_SHM");
		return 1;
	}
	if (*(uint32_t *)m != EMBODY_SHM_MAGIC || nin > EMBODY_MAX || nout > EMBODY_MAX) {
		fputs("embody_resident: EMBODY_SHM is not an embody v1 segment, or too many fields\n", stderr);
		return 1;
	}
	char *names = (char *)m + 64;
	size_t off = 0;
	for (int i = 0; i < nin + nout; i++) {
		const char *s = i < nin ? in_names[i] : out_names[i - nin];
		size_t l = strlen(s) + 1;
		if (off + l > 4096) {
			fputs("embody_resident: field names exceed 4096 bytes\n", stderr);
			return 1;
		}
		memcpy(names + off, s, l);
		off += l;
	}
	*(uint32_t *)(m + 32) = (uint32_t)nin;
	*(uint32_t *)(m + 36) = (uint32_t)nout;
	uint64_t *req = (uint64_t *)(m + 16), *resp = (uint64_t *)(m + 24);
	double *in = (double *)(m + 64 + 4096), *out = (double *)(m + 64 + 4096 + EMBODY_MAX * 8);
	uint64_t last = __atomic_load_n(req, __ATOMIC_ACQUIRE);
	__atomic_store_n((uint32_t *)(m + 8), 1u, __ATOMIC_RELEASE);
	unsigned long spins = 0;
	for (;;) {
		uint64_t r = __atomic_load_n(req, __ATOMIC_ACQUIRE);
		if (r == last) {
			EMBODY_PAUSE();
			if ((++spins & 0xFFFFFul) == 0 && getppid() != parent)
				return 0;
			continue;
		}
		last = r;
		for (int i = 0; i < nout; i++)
			out[i] = NAN;
		step_fn(in, out);
		__atomic_store_n(resp, r, __ATOMIC_RELEASE);
	}
}

static int embody_run(const char *const *in_names, int nin, const char *const *out_names, int nout, embody_step_fn step_fn) {
	const char *shm = getenv("EMBODY_SHM");
	if (shm && *shm)
		return embody_serve_shm_fn(shm, in_names, nin, out_names, nout, step_fn);
	return embody_serve_jsonl_fn(in_names, nin, out_names, nout, step_fn);
}

#define EMBODY_MAIN(in_arr, out_arr, step_fn) \
	int main(void) { \
		return embody_run((in_arr), (int)EMBODY_COUNT(in_arr), (out_arr), (int)EMBODY_COUNT(out_arr), (step_fn)); \
	}

#ifndef EMBODY_NO_MAIN
int main(void) {
	return embody_run(embody_in, (int)EMBODY_COUNT(embody_in), embody_out, (int)EMBODY_COUNT(embody_out), embody_step);
}
#endif

#endif
