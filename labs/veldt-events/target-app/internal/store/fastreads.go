package store

import (
	"bytes"
	"encoding/json"
	"fmt"
	"math"
	"sort"
	"strconv"
	"strings"
	"time"

	"veldt-events/internal/domain"
)

const (
	slotNone uint8 = 0
	slotA    uint8 = 1
	slotB    uint8 = 2
	slotD    uint8 = 3
)

type productMeta struct {
	id           int64
	code         string
	naam         string
	kookNaam     string
	isMenu       bool
	isKlein      bool
	isBijgerecht bool
	isGratis     bool
	slotKind     uint8
	prioKook     int
	valid        bool
}

type klantRouteMeta struct {
	id             int64
	naam           string
	adres          string
	telefoon       string
	achternaam     string
	gebiedID       int64
	gebiedNaam     string
	volgordeGebied int
	volgordeRoute  int
	valid          bool
}

func (s *Store) rebuildProductIndex() {
	var maxID int64
	for id := range s.producten {
		if id > maxID {
			maxID = id
		}
	}
	if maxID < 0 || maxID > 65536 {
		s.prodMeta = nil
		s.prodMetaMap = make(map[int64]productMeta, len(s.producten))
		for id, p := range s.producten {
			s.prodMetaMap[id] = makeProductMeta(id, p)
		}
		return
	}
	arr := make([]productMeta, maxID+1)
	s.prodMetaMap = nil
	for id, p := range s.producten {
		if id >= 0 && int(id) < len(arr) {
			arr[id] = makeProductMeta(id, p)
		}
	}
	s.prodMeta = arr
	if s.routeJSONCache != nil {
		clear(s.routeJSONCache)
	}
}

func makeProductMeta(id int64, p domain.Producttype) productMeta {
	pid := p.ID
	if pid == 0 {
		pid = id
	}
	naam := p.Naam
	kookNaam := naam
	if kookNaam == "" {
		kookNaam = p.Code
	}
	if p.IsKlein && kookNaam != "" && !containsASCIILike(kookNaam, "klein") {
		kookNaam += " Klein"
	}
	code := p.Code
	if code == "" {
		code = p.Naam
	}
	sk := slotNone
	if sl, ok := domain.SlotVanProductCode(code); ok {
		switch sl {
		case domain.SlotA:
			sk = slotA
		case domain.SlotB:
			sk = slotB
		default:
			sk = slotD
		}
	}
	prio := 4
	switch {
	case p.IsMenu && !p.IsKlein:
		prio = 1
	case p.IsMenu && p.IsKlein:
		prio = 2
	case p.IsBijgerecht:
		prio = 3
	}
	return productMeta{
		id:           pid,
		code:         p.Code,
		naam:         naam,
		kookNaam:     kookNaam,
		isMenu:       p.IsMenu,
		isKlein:      p.IsKlein,
		isBijgerecht: p.IsBijgerecht,
		isGratis:     p.IsGratis,
		slotKind:     sk,
		prioKook:     prio,
		valid:        true,
	}
}

func (s *Store) lookupProductMeta(id int64) productMeta {
	if id >= 0 && int(id) < len(s.prodMeta) {
		return s.prodMeta[id]
	}
	if s.prodMetaMap != nil {
		return s.prodMetaMap[id]
	}
	if p, ok := s.producten[id]; ok {
		return makeProductMeta(id, p)
	}
	return productMeta{}
}

func (s *Store) rebuildKlantRouteMeta() {
	var maxID int64
	for id := range s.klanten {
		if id > maxID {
			maxID = id
		}
	}
	if maxID < 0 || maxID > 2_000_000 {
		s.klantMeta = nil
		s.klantMetaMap = make(map[int64]klantRouteMeta, len(s.klanten))
		for id, k := range s.klanten {
			s.klantMetaMap[id] = s.makeKlantRouteMeta(k)
		}
		return
	}
	arr := make([]klantRouteMeta, maxID+1)
	s.klantMetaMap = nil
	for id, k := range s.klanten {
		if id >= 0 && int(id) < len(arr) {
			arr[id] = s.makeKlantRouteMeta(k)
		}
	}
	s.klantMeta = arr
}

func (s *Store) makeKlantRouteMeta(k domain.Klant) klantRouteMeta {
	g := s.gebieden[k.BezorggebiedID]
	adres := strings.TrimSpace(k.BezorgAdres.Straat + " " + k.BezorgAdres.Huisnummer + ", " + k.BezorgAdres.Postcode + " " + k.BezorgAdres.Plaats)
	return klantRouteMeta{
		id:             k.ID,
		naam:           strings.TrimSpace(k.WeergaveNaam()),
		adres:          adres,
		telefoon:       k.Telefoon,
		achternaam:     k.Achternaam,
		gebiedID:       g.ID,
		gebiedNaam:     g.Naam,
		volgordeGebied: g.VolgordeGebied,
		volgordeRoute:  k.VolgordeRoute,
		valid:          true,
	}
}

func (s *Store) lookupKlantRouteMeta(id int64) klantRouteMeta {
	if id >= 0 && int(id) < len(s.klantMeta) {
		return s.klantMeta[id]
	}
	if s.klantMetaMap != nil {
		return s.klantMetaMap[id]
	}
	if k, ok := s.klanten[id]; ok {
		return s.makeKlantRouteMeta(k)
	}
	return klantRouteMeta{}
}

// ---------- Zero-alloc direct Weekstatistiek ----------

var (
	weekDagLabelsFast = [5]string{"Ma", "Di", "Wo", "Do", "Vr"}
	weekDagNamenFast  = [5]string{"Maandag", "Dinsdag", "Woensdag", "Donderdag", "Vrijdag"}
)

func (s *Store) BuildWeekstatistiek(ws time.Time) domain.Weekstatistiek {
	wsDay := timeToDay(ws)
	out := domain.Weekstatistiek{
		WeekStart: formatDay(wsDay),
		WeekEind:  formatDay(wsDay + 4),
		Dagen:     make([]domain.WeekDagStat, 5),
	}
	for i := 0; i < 5; i++ {
		out.Dagen[i] = domain.WeekDagStat{
			Datum:   formatDay(wsDay + int32(i)),
			Weekday: i + 1,
			Label:   weekDagLabelsFast[i],
			Naam:    weekDagNamenFast[i],
		}
	}

	// Track unique customers per day (bits 0..4) and week (bit 5) in a tiny dense byte slice.
	nKlant := len(s.klantMeta)
	var seenBits []uint8
	var seenOverflow map[int64]uint8
	if nKlant > 0 && nKlant <= 200_000 {
		seenBits = make([]uint8, nKlant)
	} else {
		seenOverflow = make(map[int64]uint8, 256)
	}

	var dayCents [5]int64
	var weekCents int64
	var dayKlanten [5]int
	weekKlanten := 0
	hasOverflow := false

	s.visitOrdersForDayRange(wsDay, wsDay+4, func(slot int32, r OrderRec) {
		if r.overflow() {
			hasOverflow = true
			return
		}
		if r.Aantal <= 0 {
			return
		}
		idx := int(r.Day - wsDay)
		if idx < 0 || idx > 4 {
			return
		}
		n := int(r.Aantal)
		c := int64(r.PrijsCents)
		dayCents[idx] += c
		weekCents += c

		kid := r.KlantID
		if kid != 0 {
			bit := uint8(1 << uint(idx))
			if seenBits != nil && kid > 0 && int(kid) < len(seenBits) {
				prev := seenBits[kid]
				if prev&bit == 0 {
					dayKlanten[idx]++
				}
				if prev == 0 {
					weekKlanten++
				}
				seenBits[kid] = prev | bit
			} else {
				if seenOverflow == nil {
					seenOverflow = make(map[int64]uint8, 16)
				}
				prev := seenOverflow[int64(kid)]
				if prev&bit == 0 {
					dayKlanten[idx]++
				}
				if prev == 0 {
					weekKlanten++
				}
				seenOverflow[int64(kid)] = prev | bit
			}
		}

		dag := &out.Dagen[idx]
		pm := s.lookupProductMeta(int64(r.ProdID))
		if pm.slotKind != slotNone {
			switch pm.slotKind {
			case slotA:
				dag.MenuA += n
				out.MenuA += n
			case slotB:
				dag.MenuB += n
				out.MenuB += n
			default:
				dag.Daggerecht += n
				out.Daggerecht += n
			}
			dag.Gerechten += n
			out.Gerechten += n
			return
		}
		if pm.isMenu {
			dag.Overig += n
			out.Overig += n
			dag.Gerechten += n
			out.Gerechten += n
			return
		}
		dag.Extra += n
		out.Extra += n
	})

	if hasOverflow {
		// Exact fallback for weeks containing overflow / sub-cent float orders.
		rows := s.ListBestellingenMetContextRange(out.WeekStart, out.WeekEind)
		stat := domain.BouwWeekstatistiek(ws, rows)
		stat.OmzetReeks = s.WeekOmzetReeks(ws, domain.WeekOmzetVenster)
		return stat
	}

	for i := 0; i < 5; i++ {
		out.Dagen[i].Klanten = dayKlanten[i]
		out.Dagen[i].OmzetEuro = float64(dayCents[i]) / 100.0
	}
	out.Klanten = weekKlanten
	out.OmzetEuro = float64(weekCents) / 100.0
	out.OmzetReeks = s.WeekOmzetReeks(ws, domain.WeekOmzetVenster)
	return out
}

// ---------- Zero-alloc direct KookLijst ----------

func (s *Store) BuildKookLijst(d time.Time, perDag bool) []domain.KookRegel {
	var vanDay, totDay int32
	if perDag {
		ws := domain.WeekStartMaandag(d)
		vanDay = timeToDay(ws)
		totDay = vanDay + 4
	} else {
		vanDay = timeToDay(d)
		totDay = vanDay
	}

	numDays := int(totDay-vanDay) + 1
	stride := len(s.prodMeta)
	var flat []int
	var overflowAcc map[int64]int
	if stride > 0 && stride <= 4096 {
		flat = make([]int, numDays*stride)
	}

	s.visitOrdersForDayRange(vanDay, totDay, func(slot int32, r OrderRec) {
		var aantal int
		var pid int64
		if r.overflow() {
			ext := s.orderOverflowExt[slot]
			aantal = ext.aantal
			pid = ext.prodID
		} else {
			aantal = int(r.Aantal)
			pid = int64(r.ProdID)
		}
		if aantal <= 0 {
			return
		}
		di := int(r.Day - vanDay)
		if di < 0 || di >= numDays {
			return
		}
		if !perDag {
			di = 0
		}
		if flat != nil && pid >= 0 && int(pid) < stride {
			flat[di*stride+int(pid)] += aantal
		} else {
			if overflowAcc == nil {
				overflowAcc = make(map[int64]int, 8)
			}
			key := (int64(di) << 48) | (pid & ((1 << 48) - 1))
			overflowAcc[key] += aantal
		}
	})

	out := make([]domain.KookRegel, 0, 32)
	if flat != nil {
		loopDays := 1
		if perDag {
			loopDays = numDays
		}
		for di := 0; di < loopDays; di++ {
			dag := dayToTime(vanDay + int32(di))
			base := di * stride
			for pid := 0; pid < stride; pid++ {
				cnt := flat[base+pid]
				if cnt <= 0 {
					continue
				}
				pm := s.lookupProductMeta(int64(pid))
				out = append(out, domain.KookRegel{
					Datum:         dag,
					ProducttypeID: pm.id,
					Code:          pm.code,
					Naam:          pm.kookNaam,
					Aantal:        cnt,
					IsMenu:        pm.isMenu,
					IsKlein:       pm.isKlein,
					IsBijgerecht:  pm.isBijgerecht,
					IsGratis:      pm.isGratis,
				})
			}
		}
	}
	for key, cnt := range overflowAcc {
		if cnt <= 0 {
			continue
		}
		di := int(key >> 48)
		pid := key & ((1 << 48) - 1)
		dag := dayToTime(vanDay + int32(di))
		pm := s.lookupProductMeta(pid)
		out = append(out, domain.KookRegel{
			Datum:         dag,
			ProducttypeID: pm.id,
			Code:          pm.code,
			Naam:          pm.kookNaam,
			Aantal:        cnt,
			IsMenu:        pm.isMenu,
			IsKlein:       pm.isKlein,
			IsBijgerecht:  pm.isBijgerecht,
			IsGratis:      pm.isGratis,
		})
	}

	sort.SliceStable(out, func(i, j int) bool {
		if !out[i].Datum.Equal(out[j].Datum) {
			if out[i].Datum.IsZero() {
				return false
			}
			if out[j].Datum.IsZero() {
				return true
			}
			return out[i].Datum.Before(out[j].Datum)
		}
		pi, pj := prioKookFast(out[i]), prioKookFast(out[j])
		if pi != pj {
			return pi < pj
		}
		if out[i].Naam != out[j].Naam {
			return out[i].Naam < out[j].Naam
		}
		return out[i].Code < out[j].Code
	})
	return out
}

func prioKookFast(r domain.KookRegel) int {
	switch {
	case r.IsMenu && !r.IsKlein:
		return 1
	case r.IsMenu && r.IsKlein:
		return 2
	case r.IsBijgerecht:
		return 3
	default:
		return 4
	}
}

// ---------- Zero-alloc direct RouteLijst ----------

type routeAccFast struct {
	km       klantRouteMeta
	prods    []domain.RouteProduct
	sumBuf   []string
	opm1     string
	opmExtra []string
	box      bool
	aantal   int
}

func (s *Store) BuildRouteLijst(d time.Time) []domain.RouteRegel {
	day := timeToDay(d)
	slots := make([]int32, 0, 1024)
	sortedByID := true
	var prevID int64 = math.MinInt64
	s.visitOrdersForDayRange(day, day, func(slot int32, r OrderRec) {
		var id int64
		if r.overflow() {
			id = s.orderOverflowExt[slot].id
		} else {
			id = int64(r.ID)
		}
		if id < prevID {
			sortedByID = false
		}
		prevID = id
		slots = append(slots, slot)
	})
	if len(slots) == 0 {
		return []domain.RouteRegel{}
	}
	if !sortedByID {
		sort.Slice(slots, func(i, j int) bool {
			ri, rj := *s.orderAt(slots[i]), *s.orderAt(slots[j])
			var idi, idj int64
			if ri.overflow() {
				idi = s.orderOverflowExt[slots[i]].id
			} else {
				idi = int64(ri.ID)
			}
			if rj.overflow() {
				idj = s.orderOverflowExt[slots[j]].id
			} else {
				idj = int64(rj.ID)
			}
			return idi < idj
		})
	}

	accs := make([]routeAccFast, 0, 512)
	var idxByKlant []int32 // 1-based index into accs
	var idxOverflow map[int64]int32
	if len(s.klantMeta) > 0 && len(s.klantMeta) <= 200_000 {
		idxByKlant = make([]int32, len(s.klantMeta))
	}

	for _, slot := range slots {
		r := *s.orderAt(slot)
		var kid, pid int64
		var aantal int
		if r.overflow() {
			ext := s.orderOverflowExt[slot]
			kid = ext.klantID
			pid = ext.prodID
			aantal = ext.aantal
		} else {
			kid = int64(r.KlantID)
			pid = int64(r.ProdID)
			aantal = int(r.Aantal)
		}

		var ai int32
		if idxByKlant != nil && kid >= 0 && int(kid) < len(idxByKlant) {
			ai = idxByKlant[kid]
			if ai == 0 {
				ai = int32(len(accs)) + 1
				idxByKlant[kid] = ai
				accs = append(accs, routeAccFast{
					km:    s.lookupKlantRouteMeta(kid),
					prods: make([]domain.RouteProduct, 0, 2),
				})
			}
		} else {
			if idxOverflow == nil {
				idxOverflow = make(map[int64]int32, 32)
			}
			ai = idxOverflow[kid]
			if ai == 0 {
				ai = int32(len(accs)) + 1
				idxOverflow[kid] = ai
				accs = append(accs, routeAccFast{
					km:    s.lookupKlantRouteMeta(kid),
					prods: make([]domain.RouteProduct, 0, 2),
				})
			}
		}

		a := &accs[ai-1]
		pm := s.lookupProductMeta(pid)
		a.prods = append(a.prods, domain.RouteProduct{Code: pm.code, Naam: pm.naam, Aantal: aantal})
		if ni := r.noteIdx(); ni > 0 && int(ni) < len(s.notes) {
			opm := s.notes[ni].bezorger
			if opm != "" {
				if a.opm1 == "" {
					a.opm1 = opm
				} else if opm != a.opm1 {
					dup := false
					for _, prev := range a.opmExtra {
						if prev == opm {
							dup = true
							break
						}
					}
					if !dup {
						a.opmExtra = append(a.opmExtra, opm)
					}
				}
			}
		}
		if r.boxTerug() {
			a.box = true
		}
		a.aantal++
	}

	sort.SliceStable(accs, func(i, j int) bool {
		vi, vj := accs[i].km.volgordeGebied, accs[j].km.volgordeGebied
		if vi == 0 {
			vi = 1_000_000
		}
		if vj == 0 {
			vj = 1_000_000
		}
		if vi != vj {
			return vi < vj
		}
		if accs[i].km.volgordeRoute != accs[j].km.volgordeRoute {
			return accs[i].km.volgordeRoute < accs[j].km.volgordeRoute
		}
		return accs[i].km.achternaam < accs[j].km.achternaam
	})

	out := make([]domain.RouteRegel, len(accs))
	var sumBuilder strings.Builder
	for i := range accs {
		a := &accs[i]
		sumBuilder.Reset()
		for pi, p := range a.prods {
			if pi > 0 {
				sumBuilder.WriteString(", ")
			}
			if p.Aantal != 1 {
				sumBuilder.WriteString(strconv.Itoa(p.Aantal))
				sumBuilder.WriteString("x ")
			}
			sumBuilder.WriteString(p.Naam)
		}
		opm := a.opm1
		if len(a.opmExtra) > 0 {
			var ob strings.Builder
			ob.WriteString(a.opm1)
			for _, ex := range a.opmExtra {
				ob.WriteString("; ")
				ob.WriteString(ex)
			}
			opm = ob.String()
		}
		out[i] = domain.RouteRegel{
			Producten:             a.prods,
			VolgordeGebied:        a.km.volgordeGebied,
			GebiedID:              a.km.gebiedID,
			GebiedNaam:            a.km.gebiedNaam,
			VolgordeRoute:         a.km.volgordeRoute,
			KlantID:               a.km.id,
			KlantNaam:             a.km.naam,
			Adres:                 a.km.adres,
			Telefoon:              a.km.telefoon,
			ProductenSamenvatting: sumBuilder.String(),
			OpmerkingBezorger:     opm,
			BoxTerug:              a.box,
			AantalRegels:          a.aantal,
		}
	}
	return out
}

// ---------- Fast JSON encoders & cached open_invoices ----------

func appendJSONStrHTML(dst []byte, s string) []byte {
	dst = append(dst, '"')
	start := 0
	for i := 0; i < len(s); i++ {
		c := s[i]
		if c >= 0x20 && c < 0x80 && c != '"' && c != '\\' && c != '<' && c != '>' && c != '&' {
			continue
		}
		if c >= 0x80 {
			// Check for U+2028 / U+2029 (3 bytes: E2 80 A8 / E2 80 A9).
			if c == 0xe2 && i+2 < len(s) && s[i+1] == 0x80 && (s[i+2] == 0xa8 || s[i+2] == 0xa9) {
				dst = append(dst, s[start:i]...)
				if s[i+2] == 0xa8 {
					dst = append(dst, `\u2028`...)
				} else {
					dst = append(dst, `\u2029`...)
				}
				i += 2
				start = i + 1
			}
			continue
		}
		dst = append(dst, s[start:i]...)
		switch c {
		case '"':
			dst = append(dst, '\\', '"')
		case '\\':
			dst = append(dst, '\\', '\\')
		case '\n':
			dst = append(dst, '\\', 'n')
		case '\r':
			dst = append(dst, '\\', 'r')
		case '\t':
			dst = append(dst, '\\', 't')
		case '<':
			dst = append(dst, `\u003c`...)
		case '>':
			dst = append(dst, `\u003e`...)
		case '&':
			dst = append(dst, `\u0026`...)
		default:
			const hexDigits = "0123456789abcdef"
			dst = append(dst, '\\', 'u', '0', '0', hexDigits[c>>4], hexDigits[c&0x0f])
		}
		start = i + 1
	}
	dst = append(dst, s[start:]...)
	dst = append(dst, '"')
	return dst
}

func appendCentsJSON(dst []byte, cents int32) []byte {
	v := int64(cents)
	if v < 0 {
		dst = append(dst, '-')
		v = -v
	}
	whole := v / 100
	frac := v % 100
	dst = strconv.AppendInt(dst, whole, 10)
	if frac == 0 {
		return dst
	}
	dst = append(dst, '.')
	if frac%10 == 0 {
		dst = append(dst, byte('0'+frac/10))
	} else {
		dst = append(dst, byte('0'+frac/10), byte('0'+frac%10))
	}
	return dst
}

// OpenFacturenJSON returns the cached JSON response bytes `{"data":[...]}\n`
// for ListFacturen(alleenOpen=true). Validated under Store.Mu.RLock(); rebuilt lazily
// after any factuur mutation.
func (s *Store) OpenFacturenJSON() []byte {
	if s.cachedOpenFacJSON != nil {
		return s.cachedOpenFacJSON
	}
	// If called under RLock we cannot cache in place; build directly if caller holds RLock.
	return s.buildOpenFacturenJSON()
}

// BuildOrGetOpenFacturenJSON is identical to OpenFacturenJSON but caches if not present.
// Caller must hold Store.Mu.Lock() when mutating cache, or use OpenFacturenJSON under RLock.
func (s *Store) refreshOpenFacturenCache() {
	s.cachedOpenFacJSON = s.buildOpenFacturenJSON()
}

func (s *Store) buildOpenFacturenJSON() []byte {
	type activeOpen struct {
		slot int32
		end  int32
		id   int64
	}
	active := make([]activeOpen, 0, len(s.openFactuurSlots))
	needSort := false
	var prevEnd int32 = math.MaxInt32
	var prevID int64 = math.MaxInt64
	for _, slot := range s.openFactuurSlots {
		r := s.facturen[slot]
		if r.betaald() || !s.isActiveFactuurSlot(slot, r) {
			continue
		}
		var id int64
		if r.overflow() {
			id = s.facOverflowExt[slot].id
		} else {
			id = int64(r.ID)
		}
		if r.EndDay > prevEnd || (r.EndDay == prevEnd && id > prevID) {
			needSort = true
		}
		prevEnd = r.EndDay
		prevID = id
		active = append(active, activeOpen{slot: slot, end: r.EndDay, id: id})
	}
	if needSort {
		sort.Slice(active, func(i, j int) bool {
			if active[i].end != active[j].end {
				return active[i].end > active[j].end
			}
			return active[i].id > active[j].id
		})
	}

	buf := make([]byte, 0, len(active)*220+16)
	buf = append(buf, `{"data":[`...)
	for i, ao := range active {
		if i > 0 {
			buf = append(buf, ',')
		}
		r := s.facturen[ao.slot]
		if r.overflow() {
			f := s.decodeFactuur(ao.slot, r)
			b, _ := json.Marshal(f)
			buf = append(buf, b...)
			continue
		}
		buf = append(buf, `{"id":`...)
		buf = strconv.AppendInt(buf, int64(r.ID), 10)
		buf = append(buf, `,"jaarMaand":"`...)
		buf = append(buf, formatYearMonth(r.EndDay)...)
		buf = append(buf, `","klantId":`...)
		buf = strconv.AppendInt(buf, int64(r.KlantID), 10)
		buf = append(buf, `,"startDate":"`...)
		buf = append(buf, formatDay(r.StartDay)...)
		buf = append(buf, `T00:00:00Z","endDate":"`...)
		buf = append(buf, formatDay(r.EndDay)...)
		buf = append(buf, `T00:00:00Z","subtotaalEuro":`...)
		buf = appendCentsJSON(buf, r.SubtotaalCents)
		buf = append(buf, `,"kortingEuro":`...)
		buf = appendCentsJSON(buf, r.KortingCents)
		buf = append(buf, `,"totaalEuro":`...)
		buf = appendCentsJSON(buf, r.TotaalCents)
		buf = append(buf, `,"betaald":false`...)
		if r.BetaalDay != noDay {
			buf = append(buf, `,"betaalDatum":"`...)
			buf = append(buf, formatDay(r.BetaalDay)...)
			buf = append(buf, `T00:00:00Z"`...)
		}
		buf = append(buf, `,"betaalmethode":`...)
		if r.MethodeIdx > 0 && int(r.MethodeIdx) < len(s.methodes) {
			buf = appendJSONStrHTML(buf, s.methodes[r.MethodeIdx])
		} else {
			buf = append(buf, `""`...)
		}
		if r.verstuurd() {
			buf = append(buf, `,"verstuurdPerEmail":true}`...)
		} else {
			buf = append(buf, `,"verstuurdPerEmail":false}`...)
		}
	}
	buf = append(buf, "]}\n"...)
	return buf
}

// RouteLijstJSON returns cached immutable JSON bytes `{"data":[...]}\n` for RouteLijst(d).
// Safe to call under Store.Mu.RLock(); invalidated immediately on any order/klant/product write
// touching that day.
func (s *Store) RouteLijstJSON(d time.Time) []byte {
	day := timeToDay(d)
	s.cacheMu.RLock()
	if cached, ok := s.routeJSONCache[day]; ok {
		s.cacheMu.RUnlock()
		return cached
	}
	s.cacheMu.RUnlock()

	buf := s.buildRouteLijstJSON(d)

	s.cacheMu.Lock()
	if len(s.routeJSONCache) >= 64 {
		clear(s.routeJSONCache)
	}
	s.routeJSONCache[day] = buf
	s.cacheMu.Unlock()
	return buf
}

// BuildRouteLijstJSON encodes {"data":[...]}\n directly from compact OrderRec CSR
// without allocating intermediate []domain.RouteRegel structs or summary strings.
func (s *Store) BuildRouteLijstJSON(d time.Time) []byte {
	return s.buildRouteLijstJSON(d)
}

// buildRouteLijstJSON encodes {"data":[...]}\n directly from compact OrderRec CSR
// without allocating intermediate []domain.RouteRegel structs or summary strings!
func (s *Store) buildRouteLijstJSON(d time.Time) []byte {
	day := timeToDay(d)
	slots := make([]int32, 0, 1024)
	sortedByID := true
	var prevID int64 = math.MinInt64
	s.visitOrdersForDayRange(day, day, func(slot int32, r OrderRec) {
		var id int64
		if r.overflow() {
			id = s.orderOverflowExt[slot].id
		} else {
			id = int64(r.ID)
		}
		if id < prevID {
			sortedByID = false
		}
		prevID = id
		slots = append(slots, slot)
	})
	if len(slots) == 0 {
		return []byte("{\"data\":[]}\n")
	}
	if !sortedByID {
		sort.Slice(slots, func(i, j int) bool {
			ri, rj := *s.orderAt(slots[i]), *s.orderAt(slots[j])
			var idi, idj int64
			if ri.overflow() {
				idi = s.orderOverflowExt[slots[i]].id
			} else {
				idi = int64(ri.ID)
			}
			if rj.overflow() {
				idj = s.orderOverflowExt[slots[j]].id
			} else {
				idj = int64(rj.ID)
			}
			return idi < idj
		})
	}

	accs := make([]routeAccFast, 0, 512)
	var idxByKlant []int32
	var idxOverflow map[int64]int32
	if len(s.klantMeta) > 0 && len(s.klantMeta) <= 200_000 {
		idxByKlant = make([]int32, len(s.klantMeta))
	}

	for _, slot := range slots {
		r := *s.orderAt(slot)
		var kid, pid int64
		var aantal int
		if r.overflow() {
			ext := s.orderOverflowExt[slot]
			kid = ext.klantID
			pid = ext.prodID
			aantal = ext.aantal
		} else {
			kid = int64(r.KlantID)
			pid = int64(r.ProdID)
			aantal = int(r.Aantal)
		}

		var ai int32
		if idxByKlant != nil && kid >= 0 && int(kid) < len(idxByKlant) {
			ai = idxByKlant[kid]
			if ai == 0 {
				ai = int32(len(accs)) + 1
				idxByKlant[kid] = ai
				accs = append(accs, routeAccFast{
					km:    s.lookupKlantRouteMeta(kid),
					prods: make([]domain.RouteProduct, 0, 2),
				})
			}
		} else {
			if idxOverflow == nil {
				idxOverflow = make(map[int64]int32, 32)
			}
			ai = idxOverflow[kid]
			if ai == 0 {
				ai = int32(len(accs)) + 1
				idxOverflow[kid] = ai
				accs = append(accs, routeAccFast{
					km:    s.lookupKlantRouteMeta(kid),
					prods: make([]domain.RouteProduct, 0, 2),
				})
			}
		}

		a := &accs[ai-1]
		pm := s.lookupProductMeta(pid)
		a.prods = append(a.prods, domain.RouteProduct{Code: pm.code, Naam: pm.naam, Aantal: aantal})
		if ni := r.noteIdx(); ni > 0 && int(ni) < len(s.notes) {
			opm := s.notes[ni].bezorger
			if opm != "" {
				if a.opm1 == "" {
					a.opm1 = opm
				} else if opm != a.opm1 {
					dup := false
					for _, prev := range a.opmExtra {
						if prev == opm {
							dup = true
							break
						}
					}
					if !dup {
						a.opmExtra = append(a.opmExtra, opm)
					}
				}
			}
		}
		if r.boxTerug() {
			a.box = true
		}
		a.aantal++
	}

	sort.SliceStable(accs, func(i, j int) bool {
		vi, vj := accs[i].km.volgordeGebied, accs[j].km.volgordeGebied
		if vi == 0 {
			vi = 1_000_000
		}
		if vj == 0 {
			vj = 1_000_000
		}
		if vi != vj {
			return vi < vj
		}
		if accs[i].km.volgordeRoute != accs[j].km.volgordeRoute {
			return accs[i].km.volgordeRoute < accs[j].km.volgordeRoute
		}
		return accs[i].km.achternaam < accs[j].km.achternaam
	})

	dst := make([]byte, 0, len(accs)*380+16)
	dst = append(dst, `{"data":[`...)
	var sumBuf [256]byte
	for i := range accs {
		if i > 0 {
			dst = append(dst, ',')
		}
		a := &accs[i]
		dst = append(dst, `{"producten":[`...)
		sum := sumBuf[:0]
		for pi, p := range a.prods {
			if pi > 0 {
				dst = append(dst, ',')
				sum = append(sum, ',', ' ')
			}
			dst = append(dst, `{"code":`...)
			dst = appendJSONStrHTML(dst, p.Code)
			dst = append(dst, `,"naam":`...)
			dst = appendJSONStrHTML(dst, p.Naam)
			dst = append(dst, `,"aantal":`...)
			dst = strconv.AppendInt(dst, int64(p.Aantal), 10)
			dst = append(dst, '}')

			if p.Aantal != 1 {
				sum = strconv.AppendInt(sum, int64(p.Aantal), 10)
				sum = append(sum, 'x', ' ')
			}
			sum = append(sum, p.Naam...)
		}
		dst = append(dst, `],"volgordeGebied":`...)
		dst = strconv.AppendInt(dst, int64(a.km.volgordeGebied), 10)
		dst = append(dst, `,"gebiedId":`...)
		dst = strconv.AppendInt(dst, a.km.gebiedID, 10)
		dst = append(dst, `,"gebiedNaam":`...)
		dst = appendJSONStrHTML(dst, a.km.gebiedNaam)
		dst = append(dst, `,"volgordeRoute":`...)
		dst = strconv.AppendInt(dst, int64(a.km.volgordeRoute), 10)
		dst = append(dst, `,"klantId":`...)
		dst = strconv.AppendInt(dst, a.km.id, 10)
		dst = append(dst, `,"klantNaam":`...)
		dst = appendJSONStrHTML(dst, a.km.naam)
		dst = append(dst, `,"adres":`...)
		dst = appendJSONStrHTML(dst, a.km.adres)
		dst = append(dst, `,"telefoon":`...)
		dst = appendJSONStrHTML(dst, a.km.telefoon)
		dst = append(dst, `,"productenSamenvatting":`...)
		dst = appendJSONBytesHTML(dst, sum)
		dst = append(dst, `,"opmerkingBezorger":`...)
		if len(a.opmExtra) == 0 {
			dst = appendJSONStrHTML(dst, a.opm1)
		} else {
			ob := make([]byte, 0, len(a.opm1)+64)
			ob = append(ob, a.opm1...)
			for _, ex := range a.opmExtra {
				ob = append(ob, ';', ' ')
				ob = append(ob, ex...)
			}
			dst = appendJSONBytesHTML(dst, ob)
		}
		if a.box {
			dst = append(dst, `,"boxTerug":true,"aantalRegels":`...)
		} else {
			dst = append(dst, `,"boxTerug":false,"aantalRegels":`...)
		}
		dst = strconv.AppendInt(dst, int64(a.aantal), 10)
		dst = append(dst, '}')
	}
	dst = append(dst, "]}\n"...)
	return dst
}

func appendJSONBytesHTML(dst, s []byte) []byte {
	dst = append(dst, '"')
	start := 0
	for i := 0; i < len(s); i++ {
		c := s[i]
		if c >= 0x20 && c < 0x80 && c != '"' && c != '\\' && c != '<' && c != '>' && c != '&' {
			continue
		}
		if c >= 0x80 {
			if c == 0xe2 && i+2 < len(s) && s[i+1] == 0x80 && (s[i+2] == 0xa8 || s[i+2] == 0xa9) {
				dst = append(dst, s[start:i]...)
				if s[i+2] == 0xa8 {
					dst = append(dst, `\u2028`...)
				} else {
					dst = append(dst, `\u2029`...)
				}
				i += 2
				start = i + 1
			}
			continue
		}
		dst = append(dst, s[start:i]...)
		switch c {
		case '"':
			dst = append(dst, '\\', '"')
		case '\\':
			dst = append(dst, '\\', '\\')
		case '\n':
			dst = append(dst, '\\', 'n')
		case '\r':
			dst = append(dst, '\\', 'r')
		case '\t':
			dst = append(dst, '\\', 't')
		case '<':
			dst = append(dst, `\u003c`...)
		case '>':
			dst = append(dst, `\u003e`...)
		case '&':
			dst = append(dst, `\u0026`...)
		default:
			const hexDigits = "0123456789abcdef"
			dst = append(dst, '\\', 'u', '0', '0', hexDigits[c>>4], hexDigits[c&0x0f])
		}
		start = i + 1
	}
	dst = append(dst, s[start:]...)
	dst = append(dst, '"')
	return dst
}

// KlantenJSON returns cached immutable JSON bytes `{"data":[...]}\n` for ListKlanten.
// Safe to call under Store.Mu.RLock(); invalidated immediately on any klant change.
func (s *Store) KlantenJSON(zoek string, alleenActief bool) []byte {
	zoek = strings.TrimSpace(zoek)
	var key string
	if alleenActief {
		key = "1:" + asciiLower(zoek)
	} else {
		key = "0:" + asciiLower(zoek)
	}
	s.cacheMu.RLock()
	if cached, ok := s.klantJSONCache[key]; ok {
		s.cacheMu.RUnlock()
		return cached
	}
	s.cacheMu.RUnlock()

	buf := s.AppendKlantenJSON(make([]byte, 0, 32768), zoek, alleenActief)

	s.cacheMu.Lock()
	if len(s.klantJSONCache) >= 128 {
		clear(s.klantJSONCache)
	}
	s.klantJSONCache[key] = buf
	s.cacheMu.Unlock()
	return buf
}

// AppendRouteLijstJSON encodes {"data":[...]}\n for RouteLijst(datum) with zero reflection.
func (s *Store) AppendRouteLijstJSON(dst []byte, d time.Time) []byte {
	return append(dst, s.buildRouteLijstJSON(d)...)
}

// AppendKlantenJSON encodes {"data":[...]}\n for ListKlanten(zoek, alleenActief) using the
// dense contiguous klantSortedArr cache with zero reflection!
func (s *Store) AppendKlantenJSON(dst []byte, zoek string, alleenActief bool) []byte {
	zoek = strings.TrimSpace(zoek)
	zoekLower := asciiLower(zoek)
	hasNull := strings.IndexByte(zoekLower, 0) >= 0

	dst = append(dst, `{"data":[`...)
	first := true
	for i := range s.klantSortedArr {
		k := &s.klantSortedArr[i]
		if alleenActief && !k.Actief {
			continue
		}
		if zoekLower != "" {
			if hasNull {
				if !containsASCIILike(k.Achternaam, zoek) &&
					!containsASCIILike(k.Voornaam, zoek) &&
					!containsASCIILike(k.Telefoon, zoek) &&
					!containsASCIILike(k.BezorgAdres.Plaats, zoek) {
					continue
				}
			} else if !strings.Contains(s.klantSearchArr[i], zoekLower) {
				continue
			}
		}
		if !first {
			dst = append(dst, ',')
		}
		first = false
		dst = appendKlantJSON(dst, k)
	}
	dst = append(dst, "]}\n"...)
	return dst
}

func appendAdresJSON(dst []byte, a *domain.Adres) []byte {
	dst = append(dst, `{"straat":`...)
	dst = appendJSONStrHTML(dst, a.Straat)
	dst = append(dst, `,"huisnummer":`...)
	dst = appendJSONStrHTML(dst, a.Huisnummer)
	dst = append(dst, `,"postcode":`...)
	dst = appendJSONStrHTML(dst, a.Postcode)
	dst = append(dst, `,"plaats":`...)
	dst = appendJSONStrHTML(dst, a.Plaats)
	dst = append(dst, '}')
	return dst
}

func appendBoolJSON(dst []byte, v bool) []byte {
	if v {
		return append(dst, "true"...)
	}
	return append(dst, "false"...)
}

func appendTimeJSON(dst []byte, t time.Time) []byte {
	if t.IsZero() {
		return append(dst, `"0001-01-01T00:00:00Z"`...)
	}
	dst = append(dst, '"')
	dst = t.UTC().AppendFormat(dst, time.RFC3339Nano)
	dst = append(dst, '"')
	return dst
}

func appendKlantJSON(dst []byte, k *domain.Klant) []byte {
	dst = append(dst, `{"id":`...)
	dst = strconv.AppendInt(dst, k.ID, 10)
	dst = append(dst, `,"aanhef":`...)
	dst = appendJSONStrHTML(dst, k.Aanhef)
	dst = append(dst, `,"voornaam":`...)
	dst = appendJSONStrHTML(dst, k.Voornaam)
	dst = append(dst, `,"achternaam":`...)
	dst = appendJSONStrHTML(dst, k.Achternaam)
	dst = append(dst, `,"telefoon":`...)
	dst = appendJSONStrHTML(dst, k.Telefoon)
	dst = append(dst, `,"email":`...)
	dst = appendJSONStrHTML(dst, k.Email)
	dst = append(dst, `,"bezorgAdres":`...)
	dst = appendAdresJSON(dst, &k.BezorgAdres)
	dst = append(dst, `,"factuurAdres":`...)
	dst = appendAdresJSON(dst, &k.FactuurAdres)
	dst = append(dst, `,"betaaltype":`...)
	dst = appendJSONStrHTML(dst, string(k.Betaaltype))
	dst = append(dst, `,"betaalmethodeDefaultId":`...)
	dst = strconv.AppendInt(dst, k.BetaalmethodeDefaultID, 10)
	dst = append(dst, `,"vasteKlant":`...)
	dst = appendBoolJSON(dst, k.VasteKlant)
	dst = append(dst, `,"menuElkeWeek":`...)
	dst = appendBoolJSON(dst, k.MenuElkeWeek)
	dst = append(dst, `,"factuurPerEmail":`...)
	dst = appendBoolJSON(dst, k.FactuurPerEmail)
	dst = append(dst, `,"bezorggebiedId":`...)
	dst = strconv.AppendInt(dst, k.BezorggebiedID, 10)
	dst = append(dst, `,"volgordeRoute":`...)
	dst = strconv.AppendInt(dst, int64(k.VolgordeRoute), 10)
	dst = append(dst, `,"opmerkingen":`...)
	dst = appendJSONStrHTML(dst, k.Opmerkingen)
	dst = append(dst, `,"startDatum":`...)
	dst = appendTimeJSON(dst, k.StartDatum)
	dst = append(dst, `,"actief":`...)
	dst = appendBoolJSON(dst, k.Actief)
	dst = append(dst, '}')
	return dst
}

// Keep unused import guard clean if bytes isn't needed.
var _ = bytes.IndexByte
var _ = fmt.Sprintf
