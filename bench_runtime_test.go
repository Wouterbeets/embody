package main

import (
	"bufio"
	"bytes"
	"fmt"
	"io"
	"os"
	"path/filepath"
	"testing"

	"github.com/wouterbeets/embody/resident"
)

const benchRoboState = `{"t":1234,"x":1.23456,"y":-0.12345,"z":0.85123,"vx":0.51234,"vy":-0.01234,"vz":0.00123,"roll":0.02123,"pitch":-0.03456,"yaw":0.11234,"wx":0.05,"wy":-0.04,"wz":0.01,"q":[0.1,-0.2,0.3,-0.4,0.5,-0.6,0.1,-0.2,0.3,-0.4,0.5,-0.6],"dq":[0.01,-0.02,0.03,-0.04,0.05,-0.06,0.01,-0.02,0.03,-0.04,0.05,-0.06],"contact":[1,0],"goal":[5.0,0.0],"status":"ok"}`

const benchWalkSrc = `
static const char *const embody_in[] = {
	"roll", "pitch", "wx", "wy",
	"q.0", "q.1", "q.2", "q.3", "q.4", "q.5", "q.6", "q.7", "q.8", "q.9", "q.10", "q.11",
	"dq.0", "dq.1", "dq.2", "dq.3", "dq.4", "dq.5", "dq.6", "dq.7", "dq.8", "dq.9", "dq.10", "dq.11",
	"embody.mine"
};
static const char *const embody_out[] = {
	"u0", "u1", "u2", "u3", "u4", "u5", "u6", "u7", "u8", "u9", "u10", "u11",
	"predict.expect.z", "predict.tol.z", "predict.horizon"
};
static void embody_step(const double *in, double *out) {
	for (int i = 0; i < 12; i++) out[i] = -10.0 * in[4+i] - 1.0 * in[16+i];
	out[12] = 0.85;
	out[13] = 0.25;
	out[14] = 5;
}
#include "embody_resident.h"
`

func setupBenchAgent(b *testing.B, proto resident.Protocol, nReflexes int) *agent {
	b.Helper()
	dir := b.TempDir()
	a, err := open(dir)
	if err != nil {
		b.Fatal(err)
	}
	srcDir := b.TempDir()
	if err := os.WriteFile(filepath.Join(srcDir, resident.HeaderName), []byte(resident.Header), 0o644); err != nil {
		b.Fatal(err)
	}
	cPath := filepath.Join(srcDir, "walk.c")
	if err := os.WriteFile(cPath, []byte(benchWalkSrc), 0o644); err != nil {
		b.Fatal(err)
	}
	files, err := resident.Gather(cPath)
	if err != nil {
		b.Fatal(err)
	}
	script, err := resident.SourceScript("walk", files, resident.DefaultBuild(cPath))
	if err != nil {
		b.Fatal(err)
	}
	first, rest, _ := bytes.Cut([]byte(script), []byte("\n"))
	for i := range nReflexes {
		name := fmt.Sprintf("r%d", i)
		hdr := fmt.Sprintf("\n# when: always\n# want: 0.1\n# resident: %s\n", proto)
		if i == 0 {
			name = "walk"
			hdr = fmt.Sprintf("\n# when: status=ok z>0.4\n# want: 0.9\n# expect: z>0.4\n# within: 5\n# fallback: stand\n# resident: %s\n", proto)
		} else if i == 1 {
			name = "stand"
		}
		full := string(first) + hdr + string(rest)
		if _, err := self(a.home, []byte(full), "make", "command", name, name, "--resident", string(proto)); err != nil {
			b.Fatal(err)
		}
	}
	g, err := loadGraph(a.home)
	if err != nil {
		b.Fatal(err)
	}
	a.graph = g
	a.slots = slotOrder(g)
	a.tissue = newTissue(a.limits.Field, g)
	for _, e := range a.graph {
		if err := a.pool.Start(e.name, a.target(e)); err != nil {
			b.Fatal(err)
		}
	}
	b.Cleanup(func() { a.pool.Close() })
	return a
}

func BenchmarkStepSHM2(b *testing.B) {
	a := setupBenchAgent(b, resident.SHM, 2)
	line := []byte(benchRoboState)
	reply := make([]byte, 0, 256)
	b.ReportAllocs()
	b.ResetTimer()
	for range b.N {
		r, _ := a.stepLine(line)
		reply = answer(reply, r.acts)
	}
	_ = reply
}

func BenchmarkStepSHM4(b *testing.B) {
	a := setupBenchAgent(b, resident.SHM, 4)
	line := []byte(benchRoboState)
	reply := make([]byte, 0, 256)
	b.ReportAllocs()
	b.ResetTimer()
	for range b.N {
		r, _ := a.stepLine(line)
		reply = answer(reply, r.acts)
	}
	_ = reply
}

func BenchmarkStepJSONL2(b *testing.B) {
	a := setupBenchAgent(b, resident.JSONL, 2)
	line := []byte(benchRoboState)
	reply := make([]byte, 0, 256)
	b.ReportAllocs()
	b.ResetTimer()
	for range b.N {
		r, _ := a.stepLine(line)
		reply = answer(reply, r.acts)
	}
	_ = reply
}

func BenchmarkFullLoopSHM2(b *testing.B) {
	a := setupBenchAgent(b, resident.SHM, 2)
	line := append([]byte(benchRoboState), '\n')
	pr, pw := io.Pipe()
	frames := drain(pr)
	trace := bufio.NewWriterSize(io.Discard, 1<<16)
	worldIn, worldOut := io.Pipe()
	done := make(chan struct{})
	go func() {
		a.loop(frames, worldOut, trace)
		close(done)
	}()
	rd := bufio.NewReader(worldIn)
	b.ReportAllocs()
	b.ResetTimer()
	for range b.N {
		if _, err := pw.Write(line); err != nil {
			b.Fatal(err)
		}
		if _, err := rd.ReadBytes('\n'); err != nil {
			b.Fatal(err)
		}
	}
	b.StopTimer()
	pw.Close()
	worldOut.Close()
	<-done
}
