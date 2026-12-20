package server

import (
	"container/list"
	"sync"
)

const (
	defaultCacheMaxBytes   = 32 << 20 // 32 MiB
	defaultCacheMaxEntries = 4096
	defaultCacheMaxEntry   = 2 << 20 // 2 MiB per cached response
	defaultCacheMaxKeyLen  = 1024
)

// depStamp holds exact revision watermarks for collision-free cache validation.
type depStamp struct {
	n uint8
	v [18]uint64
}

func (a depStamp) equal(b depStamp) bool {
	if a.n != b.n {
		return false
	}
	for i := uint8(0); i < a.n; i++ {
		if a.v[i] != b.v[i] {
			return false
		}
	}
	return true
}

func (a depStamp) strictlyOlderThan(b depStamp) bool {
	if a.n != b.n {
		return false
	}
	older := false
	for i := uint8(0); i < a.n; i++ {
		if a.v[i] > b.v[i] {
			return false
		}
		if a.v[i] < b.v[i] {
			older = true
		}
	}
	return older
}

func makeDep1(v0 uint64) depStamp {
	var d depStamp
	d.n = 1
	d.v[0] = v0
	return d
}

func makeDep2(v0, v1 uint64) depStamp {
	var d depStamp
	d.n = 2
	d.v[0] = v0
	d.v[1] = v1
	return d
}

func makeDep4(v0, v1, v2, v3 uint64) depStamp {
	var d depStamp
	d.n = 4
	d.v[0] = v0
	d.v[1] = v1
	d.v[2] = v2
	d.v[3] = v3
	return d
}

type cacheKey struct {
	op   string
	args string
}

type flightKey struct {
	op   string
	args string
	deps depStamp
}

type cacheEntry struct {
	key     cacheKey
	deps    depStamp
	payload []byte
	elem    *list.Element
}

type flight struct {
	done    chan struct{}
	payload []byte
	err     error
}

type responseCache struct {
	mu         sync.Mutex
	items      map[cacheKey]*cacheEntry
	order      *list.List
	bytes      int
	maxBytes   int
	maxEntries int

	flightsMu sync.Mutex
	flights   map[flightKey]*flight
}

func newResponseCache() *responseCache {
	return &responseCache{
		items:      make(map[cacheKey]*cacheEntry, 256),
		order:      list.New(),
		maxBytes:   defaultCacheMaxBytes,
		maxEntries: defaultCacheMaxEntries,
		flights:    make(map[flightKey]*flight),
	}
}

func (c *responseCache) get(k cacheKey, deps depStamp) ([]byte, bool) {
	if len(k.args) > defaultCacheMaxKeyLen {
		return nil, false
	}
	c.mu.Lock()
	e, ok := c.items[k]
	if !ok || !e.deps.equal(deps) {
		c.mu.Unlock()
		return nil, false
	}
	c.order.MoveToFront(e.elem)
	p := e.payload
	c.mu.Unlock()
	return p, true
}

func (c *responseCache) set(k cacheKey, deps depStamp, payload []byte) {
	if len(k.args) > defaultCacheMaxKeyLen || len(payload) > defaultCacheMaxEntry {
		return
	}
	c.mu.Lock()
	if e, ok := c.items[k]; ok {
		if e.deps.equal(deps) || deps.strictlyOlderThan(e.deps) {
			c.order.MoveToFront(e.elem)
			c.mu.Unlock()
			return
		}
		c.bytes -= len(e.payload)
		e.deps = deps
		e.payload = payload
		c.bytes += len(payload)
		c.order.MoveToFront(e.elem)
	} else {
		e := &cacheEntry{
			key:     k,
			deps:    deps,
			payload: payload,
		}
		e.elem = c.order.PushFront(e)
		c.items[k] = e
		c.bytes += len(payload)
	}
	for (c.bytes > c.maxBytes || c.order.Len() > c.maxEntries) && c.order.Len() > 0 {
		back := c.order.Back()
		if back == nil {
			break
		}
		ev := back.Value.(*cacheEntry)
		c.order.Remove(back)
		delete(c.items, ev.key)
		c.bytes -= len(ev.payload)
	}
	c.mu.Unlock()
}

// beginFlight registers or joins an in-flight computation for the exact (op, args, deps).
// Returns (f, true) if the caller is the leader and must call endFlight(fk, f, ...).
// Returns (f, false) if the caller should wait on <-f.done.
func (c *responseCache) beginFlight(fk flightKey) (*flight, bool) {
	c.flightsMu.Lock()
	if f, ok := c.flights[fk]; ok {
		c.flightsMu.Unlock()
		return f, false
	}
	f := &flight{done: make(chan struct{})}
	c.flights[fk] = f
	c.flightsMu.Unlock()
	return f, true
}

func (c *responseCache) endFlight(fk flightKey, f *flight, payload []byte, err error) {
	f.payload = payload
	f.err = err
	c.flightsMu.Lock()
	delete(c.flights, fk)
	c.flightsMu.Unlock()
	close(f.done)
}
