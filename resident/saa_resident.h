#ifndef SAA_RESIDENT_H
#define SAA_RESIDENT_H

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

#define SAA_COUNT(a) (sizeof(a) / sizeof((a)[0]))
#define SAA_MAX 512
#define SAA_SHM_MAGIC 0x31414153u
#define SAA_SHM_SIZE (64 + 4096 + SAA_MAX * 8 * 2)

#if defined(__x86_64__) || defined(__i386__)
#define SAA_PAUSE() __builtin_ia32_pause()
#elif defined(__aarch64__)
#define SAA_PAUSE() __asm__ __volatile__("yield")
#else
#define SAA_PAUSE() ((void)0)
#endif

static void saa_step(const double *in, double *out);

typedef struct {
	char key[256];
	double v;
} saa_kv;

static saa_kv saa_kvs[2048];
static int saa_nkv;
static const char *saa_p;

static void saa_ws(void) {
	while (*saa_p == ' ' || *saa_p == '\t' || *saa_p == '\n' || *saa_p == '\r')
		saa_p++;
}

static void saa_put(const char *k, double v) {
	if (saa_nkv >= (int)SAA_COUNT(saa_kvs))
		return;
	snprintf(saa_kvs[saa_nkv].key, sizeof saa_kvs[saa_nkv].key, "%s", k);
	saa_kvs[saa_nkv].v = v;
	saa_nkv++;
}

static void saa_string(char *out, size_t cap) {
	size_t n = 0;
	saa_p++;
	while (*saa_p && *saa_p != '"') {
		if (*saa_p == '\\' && saa_p[1])
			saa_p++;
		if (out && n + 1 < cap)
			out[n++] = *saa_p;
		saa_p++;
	}
	if (*saa_p == '"')
		saa_p++;
	if (out)
		out[n] = 0;
}

static void saa_value(char *key, size_t klen) {
	saa_ws();
	char c = *saa_p;
	if (c == '{') {
		saa_p++;
		for (;;) {
			saa_ws();
			if (*saa_p == '}') {
				saa_p++;
				return;
			}
			if (!*saa_p)
				return;
			if (*saa_p != '"') {
				saa_p++;
				continue;
			}
			char k[128];
			saa_string(k, sizeof k);
			saa_ws();
			if (*saa_p == ':')
				saa_p++;
			int n = snprintf(key + klen, 256 - klen, klen ? ".%s" : "%s", k);
			saa_value(key, n > 0 && klen + n < 256 ? klen + n : klen);
			key[klen] = 0;
			saa_ws();
			if (*saa_p == ',')
				saa_p++;
		}
	} else if (c == '[') {
		saa_p++;
		for (int i = 0;; i++) {
			saa_ws();
			if (*saa_p == ']') {
				saa_p++;
				return;
			}
			if (!*saa_p)
				return;
			int n = snprintf(key + klen, 256 - klen, klen ? ".%d" : "%d", i);
			saa_value(key, n > 0 && klen + n < 256 ? klen + n : klen);
			key[klen] = 0;
			saa_ws();
			if (*saa_p == ',')
				saa_p++;
		}
	} else if (c == '"') {
		saa_string(NULL, 0);
	} else if (c == 't') {
		saa_p += strncmp(saa_p, "true", 4) == 0 ? 4 : 1;
		saa_put(key, 1);
	} else if (c == 'f') {
		saa_p += strncmp(saa_p, "false", 5) == 0 ? 5 : 1;
		saa_put(key, 0);
	} else if (c == 'n') {
		saa_p += strncmp(saa_p, "null", 4) == 0 ? 4 : 1;
		saa_put(key, NAN);
	} else if (c) {
		char *end;
		double v = strtod(saa_p, &end);
		if (end == saa_p) {
			saa_p++;
			return;
		}
		saa_p = end;
		saa_put(key, v);
	}
}

static void saa_num(double v) {
	if (isnan(v) || isinf(v))
		fputs("null", stdout);
	else
		printf("%.12g", v);
}

static int saa_pred(const char *name, const char *group, const char **field) {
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

static void saa_emit(const double *out, int n) {
	const char *sep = "", *field;
	int expect = 0;
	putchar('{');
	for (int i = 0; i < n; i++) {
		if (strncmp(saa_out[i], "predict.", 8) == 0) {
			if (saa_pred(saa_out[i], "expect", &field) && field && !isnan(out[i]))
				expect = 1;
			continue;
		}
		if (isnan(out[i]))
			continue;
		printf("%s\"%s\":", sep, saa_out[i]);
		saa_num(out[i]);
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
				if (!saa_pred(saa_out[i], groups[g], &field) || !field || isnan(out[i]))
					continue;
				if (!open) {
					printf("%s\"%s\":{", psep, groups[g]);
					psep = ",";
					open = 1;
				}
				printf("%s\"%s\":", gsep, field);
				saa_num(out[i]);
				gsep = ",";
			}
			if (open)
				putchar('}');
		}
		for (int i = 0; i < n; i++) {
			if (saa_pred(saa_out[i], "horizon", &field) && !field && !isnan(out[i])) {
				printf("%s\"horizon\":", psep);
				saa_num(out[i]);
			}
		}
		putchar('}');
	}
	fputs("}\n", stdout);
	fflush(stdout);
}

static int saa_serve_jsonl(void) {
	int nin = SAA_COUNT(saa_in), nout = SAA_COUNT(saa_out);
	static double in[SAA_MAX], out[SAA_MAX];
	static int guess[SAA_MAX];
	size_t cap = 1 << 16;
	char *buf = malloc(cap);
	if (!buf || nin > SAA_MAX || nout > SAA_MAX)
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
		saa_nkv = 0;
		saa_p = buf;
		saa_value(key, 0);
		for (int i = 0; i < nin; i++) {
			int g = guess[i];
			if (g >= saa_nkv || strcmp(saa_kvs[g].key, saa_in[i]) != 0) {
				for (g = 0; g < saa_nkv && strcmp(saa_kvs[g].key, saa_in[i]) != 0; g++)
					;
				guess[i] = g;
			}
			in[i] = g < saa_nkv ? saa_kvs[g].v : NAN;
		}
		for (int i = 0; i < nout; i++)
			out[i] = NAN;
		saa_step(in, out);
		saa_emit(out, nout);
	}
}

static int saa_serve_shm(const char *path) {
	int nin = SAA_COUNT(saa_in), nout = SAA_COUNT(saa_out);
#ifdef __linux__
	prctl(PR_SET_PDEATHSIG, SIGKILL);
#endif
	pid_t parent = getppid();
	int fd = open(path, O_RDWR);
	if (fd < 0) {
		perror("saa_resident: open SAA_SHM");
		return 1;
	}
	unsigned char *m = mmap(NULL, SAA_SHM_SIZE, PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0);
	close(fd);
	if (m == MAP_FAILED) {
		perror("saa_resident: map SAA_SHM");
		return 1;
	}
	if (*(uint32_t *)m != SAA_SHM_MAGIC || nin > SAA_MAX || nout > SAA_MAX) {
		fputs("saa_resident: SAA_SHM is not a saa v1 segment, or too many fields\n", stderr);
		return 1;
	}
	char *names = (char *)m + 64;
	size_t off = 0;
	for (int i = 0; i < nin + nout; i++) {
		const char *s = i < nin ? saa_in[i] : saa_out[i - nin];
		size_t l = strlen(s) + 1;
		if (off + l > 4096) {
			fputs("saa_resident: field names exceed 4096 bytes\n", stderr);
			return 1;
		}
		memcpy(names + off, s, l);
		off += l;
	}
	*(uint32_t *)(m + 32) = (uint32_t)nin;
	*(uint32_t *)(m + 36) = (uint32_t)nout;
	uint64_t *req = (uint64_t *)(m + 16), *resp = (uint64_t *)(m + 24);
	double *in = (double *)(m + 64 + 4096), *out = (double *)(m + 64 + 4096 + SAA_MAX * 8);
	uint64_t last = __atomic_load_n(req, __ATOMIC_ACQUIRE);
	__atomic_store_n((uint32_t *)(m + 8), 1u, __ATOMIC_RELEASE);
	unsigned long spins = 0;
	for (;;) {
		uint64_t r = __atomic_load_n(req, __ATOMIC_ACQUIRE);
		if (r == last) {
			SAA_PAUSE();
			if ((++spins & 0xFFFFFul) == 0 && getppid() != parent)
				return 0;
			continue;
		}
		last = r;
		for (int i = 0; i < nout; i++)
			out[i] = NAN;
		saa_step(in, out);
		__atomic_store_n(resp, r, __ATOMIC_RELEASE);
	}
}

int main(void) {
	const char *shm = getenv("SAA_SHM");
	if (shm && *shm)
		return saa_serve_shm(shm);
	return saa_serve_jsonl();
}

#endif
