package store

import (
	"bytes"
	"encoding/json"
	"math"
	"runtime"
	"sort"
	"strconv"
	"sync"
	"time"

	"veldt-events/internal/domain"
	"veldt-events/internal/eventlog"
)

const (
	noDay int32 = math.MinInt32

	orderFlagDeleted  uint32 = 1 << 31
	orderFlagBoxTerug uint32 = 1 << 30
	orderFlagOverflow uint32 = 1 << 29
	orderNoteMask     uint32 = (1 << 29) - 1

	facFlagBetaald   uint8 = 1 << 0
	facFlagVerstuurd uint8 = 1 << 1
	facFlagOverflow  uint8 = 1 << 2

	minCacheYear = 2000
	maxCacheYear = 2050
	minCacheDay  = 10957 // 2000-01-01
	maxCacheDay  = 29584 // 2050-12-31
)

var (
	dayStrCache []string
	ymStrCache  map[int32]string
)

func init() {
	dayStrCache = make([]string, maxCacheDay-minCacheDay+1)
	ymStrCache = make(map[int32]string, (maxCacheYear-minCacheYear+1)*12)
	for d := int32(minCacheDay); d <= maxCacheDay; d++ {
		t := time.Unix(int64(d)*86400, 0).UTC()
		dayStrCache[d-minCacheDay] = t.Format("2006-01-02")
		ymKey := int32(t.Year()*100 + int(t.Month()))
		if _, ok := ymStrCache[ymKey]; !ok {
			ymStrCache[ymKey] = t.Format("200601")
		}
	}
}

// daysFromCivil computes days since 1970-01-01 (Howard Hinnant's algorithm).
func daysFromCivil(y, m, d int) int32 {
	if m <= 2 {
		y--
	}
	era := y / 400
	if y < 0 && y%400 != 0 {
		era--
	}
	yoe := y - era*400
	mp := m
	if mp > 2 {
		mp -= 3
	} else {
		mp += 9
	}
	doy := (153*mp+2)/5 + d - 1
	doe := yoe*365 + yoe/4 - yoe/100 + doy
	return int32(era*146097 + doe - 719468)
}

func civilFromDays(z int32) (y, m, d int) {
	zz := int64(z) + 719468
	era := zz / 146097
	if zz < 0 && zz%146097 != 0 {
		era--
	}
	doe := zz - era*146097
	yoe := (doe - doe/1460 + doe/36524 - doe/146096) / 365
	yy := yoe + era*400
	doy := doe - (365*yoe + yoe/4 - yoe/100)
	mp := (5*doy + 2) / 153
	dd := doy - (153*mp+2)/5 + 1
	mm := mp + 3
	if mp >= 10 {
		mm = mp - 9
	}
	if mm <= 2 {
		yy++
	}
	return int(yy), int(mm), int(dd)
}

func parseDayBytes(b []byte) (int32, bool) {
	if len(b) != 10 || b[4] != '-' || b[7] != '-' {
		return 0, false
	}
	y0, y1, y2, y3 := b[0]-'0', b[1]-'0', b[2]-'0', b[3]-'0'
	m0, m1 := b[5]-'0', b[6]-'0'
	d0, d1 := b[8]-'0', b[9]-'0'
	if y0 > 9 || y1 > 9 || y2 > 9 || y3 > 9 || m0 > 9 || m1 > 9 || d0 > 9 || d1 > 9 {
		return 0, false
	}
	y := int(y0)*1000 + int(y1)*100 + int(y2)*10 + int(y3)
	m := int(m0)*10 + int(m1)
	d := int(d0)*10 + int(d1)
	if m < 1 || m > 12 || d < 1 || d > 31 {
		return 0, false
	}
	// Quick exact month-day validation.
	if d > daysInMonth(y, m) {
		return 0, false
	}
	return daysFromCivil(y, m, d), true
}

func parseDayString(s string) (int32, bool) {
	if len(s) != 10 || s[4] != '-' || s[7] != '-' {
		return 0, false
	}
	y0, y1, y2, y3 := s[0]-'0', s[1]-'0', s[2]-'0', s[3]-'0'
	m0, m1 := s[5]-'0', s[6]-'0'
	d0, d1 := s[8]-'0', s[9]-'0'
	if y0 > 9 || y1 > 9 || y2 > 9 || y3 > 9 || m0 > 9 || m1 > 9 || d0 > 9 || d1 > 9 {
		return 0, false
	}
	y := int(y0)*1000 + int(y1)*100 + int(y2)*10 + int(y3)
	m := int(m0)*10 + int(m1)
	d := int(d0)*10 + int(d1)
	if m < 1 || m > 12 || d < 1 || d > 31 {
		return 0, false
	}
	if d > daysInMonth(y, m) {
		return 0, false
	}
	return daysFromCivil(y, m, d), true
}

func daysInMonth(y, m int) int {
	switch m {
	case 4, 6, 9, 11:
		return 30
	case 2:
		if (y%4 == 0 && y%100 != 0) || y%400 == 0 {
			return 29
		}
		return 28
	default:
		return 31
	}
}

// TimeToDay converts a time.Time to int32 days since 1970-01-01.
func TimeToDay(t time.Time) int32 {
	return timeToDay(t)
}

func timeToDay(t time.Time) int32 {
	if t.IsZero() {
		return noDay
	}
	y, m, d := t.Date()
	return daysFromCivil(y, int(m), d)
}

func dayToTime(d int32) time.Time {
	if d == noDay {
		return time.Time{}
	}
	return time.Unix(int64(d)*86400, 0).UTC()
}

func formatDay(d int32) string {
	if d == noDay {
		return ""
	}
	if d >= minCacheDay && d <= maxCacheDay {
		return dayStrCache[d-minCacheDay]
	}
	return dayToTime(d).Format("2006-01-02")
}

func formatYearMonth(d int32) string {
	if d == noDay {
		return ""
	}
	y, m, _ := civilFromDays(d)
	key := int32(y*100 + m)
	if s, ok := ymStrCache[key]; ok {
		return s
	}
	return dayToTime(d).Format("200601")
}

// weekdayISO returns Monday=1 .. Sunday=7.
func weekdayISO(d int32) int {
	// 1970-01-01 (d=0) was Thursday (4).
	r := (int(d) + 3) % 7
	if r < 0 {
		r += 7
	}
	return r + 1
}

func weekStartDay(d int32) int32 {
	return d - int32(weekdayISO(d)-1)
}

// parseCentsFast parses a JSON decimal number representing euros into exact integer cents.
// Returns (0, false) for scientific notation, >2 significant decimals, or overflow.
func parseCentsFast(b []byte) (int32, bool) {
	if len(b) == 0 {
		return 0, false
	}
	neg := false
	i := 0
	if b[0] == '-' {
		neg = true
		i = 1
		if i >= len(b) {
			return 0, false
		}
	}
	var whole int64
	hasDigit := false
	for i < len(b) && b[i] >= '0' && b[i] <= '9' {
		hasDigit = true
		whole = whole*10 + int64(b[i]-'0')
		if whole > 20_000_000 { // guard int32 overflow well below ±21.47M
			return 0, false
		}
		i++
	}
	if !hasDigit {
		return 0, false
	}
	var frac int64
	if i < len(b) && b[i] == '.' {
		i++
		if i >= len(b) {
			return 0, false
		}
		if b[i] < '0' || b[i] > '9' {
			return 0, false
		}
		frac = int64(b[i]-'0') * 10
		i++
		if i < len(b) && b[i] >= '0' && b[i] <= '9' {
			frac += int64(b[i] - '0')
			i++
			// Any remaining digits must all be '0' to stay exact.
			for i < len(b) && b[i] == '0' {
				i++
			}
		}
	}
	if i != len(b) {
		return 0, false
	}
	total := whole*100 + frac
	if total > math.MaxInt32 {
		return 0, false
	}
	if neg {
		total = -total
	}
	return int32(total), true
}

func euroToCentsExact(v float64) (int32, bool) {
	if math.IsNaN(v) || math.IsInf(v, 0) {
		return 0, false
	}
	scaled := v * 100.0
	if scaled > 2_000_000_000 || scaled < -2_000_000_000 {
		return 0, false
	}
	r := math.Round(scaled)
	if math.Abs(r/100.0-v) > 1e-12 {
		return 0, false
	}
	return int32(r), true
}

// ---------- Compact zero-pointer fact records ----------

// OrderRec is exactly 24 bytes with zero pointers (invisible to Go GC scanner).
type OrderRec struct {
	ID         int32
	KlantID    int32
	Day        int32
	PrijsCents int32
	ProdID     int16
	Aantal     int16
	Meta       uint32 // bit31=deleted, bit30=boxTerug, bit29=overflow, bits0..28=noteIdx
}

func (r OrderRec) deleted() bool  { return r.Meta&orderFlagDeleted != 0 }
func (r OrderRec) boxTerug() bool { return r.Meta&orderFlagBoxTerug != 0 }
func (r OrderRec) overflow() bool { return r.Meta&orderFlagOverflow != 0 }
func (r OrderRec) noteIdx() uint32 {
	return r.Meta & orderNoteMask
}

type notePair struct {
	keuken   string
	bezorger string
}

type orderExt struct {
	id        int64
	klantID   int64
	prodID    int64
	aantal    int
	prijsEuro float64
}

// FactuurRec is exactly 36 bytes with zero pointers (invisible to Go GC scanner).
type FactuurRec struct {
	ID             int32
	KlantID        int32
	StartDay       int32
	EndDay         int32
	BetaalDay      int32
	SubtotaalCents int32
	KortingCents   int32
	TotaalCents    int32
	MethodeIdx     uint16
	Flags          uint8
	_              uint8
}

func (r FactuurRec) betaald() bool   { return r.Flags&facFlagBetaald != 0 }
func (r FactuurRec) verstuurd() bool { return r.Flags&facFlagVerstuurd != 0 }
func (r FactuurRec) overflow() bool  { return r.Flags&facFlagOverflow != 0 }

type factuurExt struct {
	id        int64
	klantID   int64
	jaarMaand string
	subtotaal float64
	korting   float64
	totaal    float64
}

// ---------- Fast zero-reflection JSONL scanners ----------

func skipWS(b []byte, i int) int {
	for i < len(b) && (b[i] == ' ' || b[i] == '\t') {
		i++
	}
	return i
}

func scanJSONStringNoEscape(b []byte, i int) (start, end, next int, ok bool) {
	if i >= len(b) || b[i] != '"' {
		return 0, 0, 0, false
	}
	i++
	start = i
	for i < len(b) {
		c := b[i]
		if c == '"' {
			return start, i, i + 1, true
		}
		if c == '\\' || c < 0x20 {
			return 0, 0, 0, false
		}
		i++
	}
	return 0, 0, 0, false
}

func scanInt64Fast(b []byte, i int) (val int64, next int, ok bool) {
	if i >= len(b) {
		return 0, 0, false
	}
	neg := false
	if b[i] == '-' {
		neg = true
		i++
		if i >= len(b) {
			return 0, 0, false
		}
	}
	if b[i] < '0' || b[i] > '9' {
		return 0, 0, false
	}
	var v uint64
	for i < len(b) && b[i] >= '0' && b[i] <= '9' {
		d := uint64(b[i] - '0')
		if v > (math.MaxInt64-d)/10 {
			return 0, 0, false
		}
		v = v*10 + d
		i++
	}
	if neg {
		return -int64(v), i, true
	}
	return int64(v), i, true
}

func scanBoolFast(b []byte, i int) (val bool, next int, ok bool) {
	if i+4 <= len(b) && b[i] == 't' && b[i+1] == 'r' && b[i+2] == 'u' && b[i+3] == 'e' {
		return true, i + 4, true
	}
	if i+5 <= len(b) && b[i] == 'f' && b[i+1] == 'a' && b[i+2] == 'l' && b[i+3] == 's' && b[i+4] == 'e' {
		return false, i + 5, true
	}
	return false, 0, false
}

func scanNumberToken(b []byte, i int) (start, end, next int, ok bool) {
	start = i
	if i < len(b) && b[i] == '-' {
		i++
	}
	if i >= len(b) || b[i] < '0' || b[i] > '9' {
		return 0, 0, 0, false
	}
	for i < len(b) && b[i] >= '0' && b[i] <= '9' {
		i++
	}
	if i < len(b) && b[i] == '.' {
		i++
		if i >= len(b) || b[i] < '0' || b[i] > '9' {
			return 0, 0, 0, false
		}
		for i < len(b) && b[i] >= '0' && b[i] <= '9' {
			i++
		}
	}
	if i < len(b) && (b[i] == 'e' || b[i] == 'E') {
		return 0, 0, 0, false
	}
	return start, i, i, true
}

var (
	markerBestelling = []byte(`"bestelling.saved"`)
	markerFactuur    = []byte(`"factuur.made"`)
	markerPayloadKey = []byte(`"payload"`)
	markerSeq        = []byte(`"seq":`)
)

// findInnerPayload locates `"payload" : { "<innerKey>" : {` allowing optional whitespace
// so both compact Go json.Marshal and spaced Python json.dumps lines hit the fast path.
func findInnerPayload(line []byte, innerKey byte) (pIdx, innerStart int, ok bool) {
	idx := bytes.Index(line, markerPayloadKey)
	if idx < 0 {
		return 0, 0, false
	}
	i := skipWS(line, idx+len(markerPayloadKey))
	if i >= len(line) || line[i] != ':' {
		return 0, 0, false
	}
	i = skipWS(line, i+1)
	if i >= len(line) || line[i] != '{' {
		return 0, 0, false
	}
	i = skipWS(line, i+1)
	if i+3 >= len(line) || line[i] != '"' || line[i+1] != innerKey || line[i+2] != '"' {
		return 0, 0, false
	}
	i = skipWS(line, i+3)
	if i >= len(line) || line[i] != ':' {
		return 0, 0, false
	}
	i = skipWS(line, i+1)
	if i >= len(line) || line[i] != '{' {
		return 0, 0, false
	}
	return idx, i + 1, true
}

func scanOptionalStringNoEscape(b []byte, i int) (start, end, next int, ok bool) {
	if i+4 <= len(b) && b[i] == 'n' && b[i+1] == 'u' && b[i+2] == 'l' && b[i+3] == 'l' {
		return 0, 0, i + 4, true
	}
	return scanJSONStringNoEscape(b, i)
}

func extractSeqFast(line []byte) (int64, bool) {
	idx := bytes.Index(line, markerSeq)
	if idx < 0 {
		return 0, false
	}
	i := skipWS(line, idx+len(markerSeq))
	seq, _, ok := scanInt64Fast(line, i)
	return seq, ok
}

// scanOrderSavedLine parses a standard bestelling.saved JSONL line with zero heap allocations.
// Returns ok=false if the line should fall back to encoding/json.
func scanOrderSavedLine(line []byte) (rec OrderRec, seq int64, keuken, bezorger []byte, ok bool) {
	if !bytes.Contains(line, markerBestelling) {
		return rec, 0, nil, nil, false
	}
	pIdx, i, pok := findInnerPayload(line, 'b')
	if !pok {
		return rec, 0, nil, nil, false
	}
	var seqOK bool
	seq, seqOK = extractSeqFast(line[:pIdx])
	if !seqOK {
		return rec, 0, nil, nil, false
	}

	var id, klantID, prodID, aantal int64
	var day int32
	var cents int32
	var box bool
	var fields uint16

	for {
		i = skipWS(line, i)
		if i >= len(line) {
			return rec, 0, nil, nil, false
		}
		if line[i] == '}' {
			break
		}
		ks, ke, next, sok := scanJSONStringNoEscape(line, i)
		if !sok {
			return rec, 0, nil, nil, false
		}
		i = skipWS(line, next)
		if i >= len(line) || line[i] != ':' {
			return rec, 0, nil, nil, false
		}
		i = skipWS(line, i+1)
		key := line[ks:ke]
		if len(key) == 0 {
			return rec, 0, nil, nil, false
		}
		switch key[0] {
		case 'i': // id
			if len(key) == 2 && key[1] == 'd' {
				v, n, vok := scanInt64Fast(line, i)
				if !vok || v <= 0 || v > math.MaxInt32 {
					return rec, 0, nil, nil, false
				}
				id = v
				i = n
				fields |= 1 << 0
			} else {
				return rec, 0, nil, nil, false
			}
		case 'k': // klantId
			if len(key) == 7 && string(key) == "klantId" {
				v, n, vok := scanInt64Fast(line, i)
				if !vok || v < 0 || v > math.MaxInt32 {
					return rec, 0, nil, nil, false
				}
				klantID = v
				i = n
				fields |= 1 << 1
			} else {
				return rec, 0, nil, nil, false
			}
		case 'd': // datum
			if len(key) == 5 && string(key) == "datum" {
				vs, ve, n, vok := scanJSONStringNoEscape(line, i)
				if !vok {
					return rec, 0, nil, nil, false
				}
				d, dok := parseDayBytes(line[vs:ve])
				if !dok {
					return rec, 0, nil, nil, false
				}
				day = d
				i = n
				fields |= 1 << 2
			} else {
				return rec, 0, nil, nil, false
			}
		case 'p': // producttypeId, prijsEuro
			if len(key) == 13 && string(key) == "producttypeId" {
				v, n, vok := scanInt64Fast(line, i)
				if !vok || v < 0 || v > math.MaxInt16 {
					return rec, 0, nil, nil, false
				}
				prodID = v
				i = n
				fields |= 1 << 3
			} else if len(key) == 9 && string(key) == "prijsEuro" {
				ns, ne, n, nok := scanNumberToken(line, i)
				if !nok {
					return rec, 0, nil, nil, false
				}
				c, cok := parseCentsFast(line[ns:ne])
				if !cok {
					return rec, 0, nil, nil, false
				}
				cents = c
				i = n
				fields |= 1 << 4
			} else {
				return rec, 0, nil, nil, false
			}
		case 'a': // aantal
			if len(key) == 6 && string(key) == "aantal" {
				v, n, vok := scanInt64Fast(line, i)
				if !vok || v < 0 || v > math.MaxInt16 {
					return rec, 0, nil, nil, false
				}
				aantal = v
				i = n
				fields |= 1 << 5
			} else {
				return rec, 0, nil, nil, false
			}
		case 'b': // boxTerug
			if len(key) == 8 && string(key) == "boxTerug" {
				v, n, vok := scanBoolFast(line, i)
				if !vok {
					return rec, 0, nil, nil, false
				}
				box = v
				i = n
			} else {
				return rec, 0, nil, nil, false
			}
		case 'o': // opmerkingKeuken, opmerkingBezorger
			if len(key) == 15 && string(key) == "opmerkingKeuken" {
				vs, ve, n, vok := scanOptionalStringNoEscape(line, i)
				if !vok {
					return rec, 0, nil, nil, false
				}
				if ve > vs {
					keuken = line[vs:ve]
				}
				i = n
			} else if len(key) == 17 && string(key) == "opmerkingBezorger" {
				vs, ve, n, vok := scanOptionalStringNoEscape(line, i)
				if !vok {
					return rec, 0, nil, nil, false
				}
				if ve > vs {
					bezorger = line[vs:ve]
				}
				i = n
			} else {
				return rec, 0, nil, nil, false
			}
		default:
			return rec, 0, nil, nil, false
		}

		i = skipWS(line, i)
		if i < len(line) && line[i] == ',' {
			i++
			continue
		}
		if i < len(line) && line[i] == '}' {
			break
		}
		return rec, 0, nil, nil, false
	}

	if fields != 0x3f {
		return rec, 0, nil, nil, false
	}

	var meta uint32
	if box {
		meta |= orderFlagBoxTerug
	}
	rec = OrderRec{
		ID:         int32(id),
		KlantID:    int32(klantID),
		Day:        day,
		PrijsCents: cents,
		ProdID:     int16(prodID),
		Aantal:     int16(aantal),
		Meta:       meta,
	}
	return rec, seq, keuken, bezorger, true
}

// scanFactuurMadeLine parses a standard factuur.made JSONL line with zero heap allocations.
func scanFactuurMadeLine(line []byte) (rec FactuurRec, seq int64, methode []byte, ok bool) {
	if !bytes.Contains(line, markerFactuur) {
		return rec, 0, nil, false
	}
	pIdx, i, pok := findInnerPayload(line, 'f')
	if !pok {
		return rec, 0, nil, false
	}
	var seqOK bool
	seq, seqOK = extractSeqFast(line[:pIdx])
	if !seqOK {
		return rec, 0, nil, false
	}

	var id, klantID int64
	var startDay, endDay, betaalDay int32 = noDay, noDay, noDay
	var subCents, kortCents, totCents int32
	var betaald, verstuurd bool
	var jaarMaand []byte
	var fields uint16

	for {
		i = skipWS(line, i)
		if i >= len(line) {
			return rec, 0, nil, false
		}
		if line[i] == '}' {
			break
		}
		ks, ke, next, sok := scanJSONStringNoEscape(line, i)
		if !sok {
			return rec, 0, nil, false
		}
		i = skipWS(line, next)
		if i >= len(line) || line[i] != ':' {
			return rec, 0, nil, false
		}
		i = skipWS(line, i+1)
		key := line[ks:ke]
		if len(key) == 0 {
			return rec, 0, nil, false
		}
		switch key[0] {
		case 'i':
			if len(key) == 2 && key[1] == 'd' {
				v, n, vok := scanInt64Fast(line, i)
				if !vok || v <= 0 || v > math.MaxInt32 {
					return rec, 0, nil, false
				}
				id = v
				i = n
				fields |= 1 << 0
			} else {
				return rec, 0, nil, false
			}
		case 'j':
			if len(key) == 9 && string(key) == "jaarMaand" {
				vs, ve, n, vok := scanOptionalStringNoEscape(line, i)
				if !vok {
					return rec, 0, nil, false
				}
				if ve > vs {
					jaarMaand = line[vs:ve]
				}
				i = n
			} else {
				return rec, 0, nil, false
			}
		case 'k':
			if len(key) == 7 && string(key) == "klantId" {
				v, n, vok := scanInt64Fast(line, i)
				if !vok || v < 0 || v > math.MaxInt32 {
					return rec, 0, nil, false
				}
				klantID = v
				i = n
				fields |= 1 << 1
			} else if len(key) == 11 && string(key) == "kortingEuro" {
				ns, ne, n, nok := scanNumberToken(line, i)
				if !nok {
					return rec, 0, nil, false
				}
				c, cok := parseCentsFast(line[ns:ne])
				if !cok {
					return rec, 0, nil, false
				}
				kortCents = c
				i = n
			} else {
				return rec, 0, nil, false
			}
		case 's':
			if len(key) == 9 && string(key) == "startDate" {
				vs, ve, n, vok := scanJSONStringNoEscape(line, i)
				if !vok {
					return rec, 0, nil, false
				}
				d, dok := parseDayBytes(line[vs:ve])
				if !dok {
					return rec, 0, nil, false
				}
				startDay = d
				i = n
				fields |= 1 << 2
			} else if len(key) == 13 && string(key) == "subtotaalEuro" {
				ns, ne, n, nok := scanNumberToken(line, i)
				if !nok {
					return rec, 0, nil, false
				}
				c, cok := parseCentsFast(line[ns:ne])
				if !cok {
					return rec, 0, nil, false
				}
				subCents = c
				i = n
			} else {
				return rec, 0, nil, false
			}
		case 'e':
			if len(key) == 7 && string(key) == "endDate" {
				vs, ve, n, vok := scanJSONStringNoEscape(line, i)
				if !vok {
					return rec, 0, nil, false
				}
				d, dok := parseDayBytes(line[vs:ve])
				if !dok {
					return rec, 0, nil, false
				}
				endDay = d
				i = n
				fields |= 1 << 3
			} else {
				return rec, 0, nil, false
			}
		case 't':
			if len(key) == 10 && string(key) == "totaalEuro" {
				ns, ne, n, nok := scanNumberToken(line, i)
				if !nok {
					return rec, 0, nil, false
				}
				c, cok := parseCentsFast(line[ns:ne])
				if !cok {
					return rec, 0, nil, false
				}
				totCents = c
				i = n
			} else {
				return rec, 0, nil, false
			}
		case 'b':
			if len(key) == 7 && string(key) == "betaald" {
				v, n, vok := scanBoolFast(line, i)
				if !vok {
					return rec, 0, nil, false
				}
				betaald = v
				i = n
			} else if len(key) == 11 && string(key) == "betaalDatum" {
				vs, ve, n, vok := scanOptionalStringNoEscape(line, i)
				if !vok {
					return rec, 0, nil, false
				}
				if ve > vs {
					d, dok := parseDayBytes(line[vs:ve])
					if !dok {
						return rec, 0, nil, false
					}
					betaalDay = d
				}
				i = n
			} else if len(key) == 13 && string(key) == "betaalmethode" {
				vs, ve, n, vok := scanOptionalStringNoEscape(line, i)
				if !vok {
					return rec, 0, nil, false
				}
				if ve > vs {
					methode = line[vs:ve]
				}
				i = n
			} else {
				return rec, 0, nil, false
			}
		case 'v':
			if len(key) == 17 && string(key) == "verstuurdPerEmail" {
				v, n, vok := scanBoolFast(line, i)
				if !vok {
					return rec, 0, nil, false
				}
				verstuurd = v
				i = n
			} else {
				return rec, 0, nil, false
			}
		default:
			return rec, 0, nil, false
		}

		i = skipWS(line, i)
		if i < len(line) && line[i] == ',' {
			i++
			continue
		}
		if i < len(line) && line[i] == '}' {
			break
		}
		return rec, 0, nil, false
	}

	if fields != 0x0f {
		return rec, 0, nil, false
	}
	// Verify jaarMaand matches derived endDay YYYYMM (else fall back to overflow path).
	if len(jaarMaand) > 0 && string(jaarMaand) != formatYearMonth(endDay) {
		return rec, 0, nil, false
	}

	var flags uint8
	if betaald {
		flags |= facFlagBetaald
	}
	if verstuurd {
		flags |= facFlagVerstuurd
	}
	rec = FactuurRec{
		ID:             int32(id),
		KlantID:        int32(klantID),
		StartDay:       startDay,
		EndDay:         endDay,
		BetaalDay:      betaalDay,
		SubtotaalCents: subCents,
		KortingCents:   kortCents,
		TotaalCents:    totCents,
		Flags:          flags,
	}
	return rec, seq, methode, true
}

// ---------- Fast zero-reflection JSON writers ----------

func appendJSONStr(dst []byte, s string) []byte {
	dst = append(dst, '"')
	for i := 0; i < len(s); i++ {
		c := s[i]
		if c >= 0x20 && c != '"' && c != '\\' {
			dst = append(dst, c)
			continue
		}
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
		default:
			const hd = "0123456789abcdef"
			dst = append(dst, '\\', 'u', '0', '0', hd[c>>4], hd[c&0x0f])
		}
	}
	dst = append(dst, '"')
	return dst
}

func appendBestellingObj(dst []byte, b domain.Bestelling) []byte {
	dst = append(dst, `{"id":`...)
	dst = strconv.AppendInt(dst, b.ID, 10)
	dst = append(dst, `,"klantId":`...)
	dst = strconv.AppendInt(dst, b.KlantID, 10)
	dst = append(dst, `,"datum":"`...)
	dst = append(dst, formatDay(timeToDay(b.Datum))...)
	dst = append(dst, `","producttypeId":`...)
	dst = strconv.AppendInt(dst, b.ProducttypeID, 10)
	dst = append(dst, `,"aantal":`...)
	dst = strconv.AppendInt(dst, int64(b.Aantal), 10)
	dst = append(dst, `,"prijsEuro":`...)
	dst = strconv.AppendFloat(dst, b.PrijsEuro, 'f', -1, 64)
	dst = append(dst, `,"boxTerug":`...)
	if b.BoxTerug {
		dst = append(dst, "true"...)
	} else {
		dst = append(dst, "false"...)
	}
	dst = append(dst, `,"opmerkingKeuken":`...)
	dst = appendJSONStr(dst, b.OpmerkingKeuken)
	dst = append(dst, `,"opmerkingBezorger":`...)
	dst = appendJSONStr(dst, b.OpmerkingBezorger)
	dst = append(dst, '}')
	return dst
}

func encodeBestellingSavedPayload(b domain.Bestelling) []byte {
	buf := make([]byte, 0, 220)
	buf = append(buf, `{"b":`...)
	buf = appendBestellingObj(buf, b)
	buf = append(buf, '}')
	return buf
}

func encodeWeekBestellingenPayload(klantID int64, weekStart string, rows []domain.Bestelling, deletes []int64) []byte {
	buf := make([]byte, 0, 96+len(rows)*180+len(deletes)*12)
	buf = append(buf, `{"klantId":`...)
	buf = strconv.AppendInt(buf, klantID, 10)
	buf = append(buf, `,"weekStart":"`...)
	buf = append(buf, weekStart...)
	buf = append(buf, `","regels":[`...)
	for i, b := range rows {
		if i > 0 {
			buf = append(buf, ',')
		}
		buf = appendBestellingObj(buf, b)
	}
	buf = append(buf, `],"verwijderd":[`...)
	for i, id := range deletes {
		if i > 0 {
			buf = append(buf, ',')
		}
		buf = strconv.AppendInt(buf, id, 10)
	}
	buf = append(buf, `]}`...)
	return buf
}

func encodeFactuurMadePayload(f domain.Factuur) []byte {
	buf := make([]byte, 0, 280)
	buf = append(buf, `{"f":{"id":`...)
	buf = strconv.AppendInt(buf, f.ID, 10)
	buf = append(buf, `,"jaarMaand":`...)
	buf = appendJSONStr(buf, f.JaarMaand)
	buf = append(buf, `,"klantId":`...)
	buf = strconv.AppendInt(buf, f.KlantID, 10)
	buf = append(buf, `,"startDate":"`...)
	buf = append(buf, formatDay(timeToDay(f.StartDate))...)
	buf = append(buf, `","endDate":"`...)
	buf = append(buf, formatDay(timeToDay(f.EndDate))...)
	buf = append(buf, `","subtotaalEuro":`...)
	buf = strconv.AppendFloat(buf, f.SubtotaalEuro, 'f', -1, 64)
	buf = append(buf, `,"kortingEuro":`...)
	buf = strconv.AppendFloat(buf, f.KortingEuro, 'f', -1, 64)
	buf = append(buf, `,"totaalEuro":`...)
	buf = strconv.AppendFloat(buf, f.TotaalEuro, 'f', -1, 64)
	buf = append(buf, `,"betaald":`...)
	if f.Betaald {
		buf = append(buf, "true"...)
	} else {
		buf = append(buf, "false"...)
	}
	buf = append(buf, `,"betaalDatum":"`...)
	if f.BetaalDatum != nil && !f.BetaalDatum.IsZero() {
		buf = append(buf, formatDay(timeToDay(*f.BetaalDatum))...)
	}
	buf = append(buf, `","betaalmethode":`...)
	buf = appendJSONStr(buf, f.Betaalmethode)
	buf = append(buf, `,"verstuurdPerEmail":`...)
	if f.VerstuurdPerEmail {
		buf = append(buf, "true"...)
	} else {
		buf = append(buf, "false"...)
	}
	buf = append(buf, `}}`...)
	return buf
}

// ---------- Parallel Orders Replay & CSR Index Builder ----------

type orderAuxEvent struct {
	beforeLocalIdx int32
	env            eventlog.Envelope
}

type orderChunkResult struct {
	recs      []OrderRec
	notes     []notePair
	noteMap   map[notePair]uint32
	aux       []orderAuxEvent
	maxSeq    int64
	zeroSeqs  int64
	minDay    int32
	maxDay    int32
	maxKlant  int32
	maxID     int32
	hasDay    bool
	err       error
}

func (s *Store) replayOrdersParallel(path string) error {
	numWorkers := runtime.GOMAXPROCS(0)
	if numWorkers < 1 {
		numWorkers = 1
	}
	f, fileSize, ranges, err := eventlog.PlanChunks(path, numWorkers, 2*1024*1024)
	if err != nil {
		return err
	}
	if f == nil {
		return nil
	}
	defer f.Close()
	if fileSize == 0 || len(ranges) == 0 {
		return nil
	}

	results := make([]orderChunkResult, len(ranges))
	var wg sync.WaitGroup
	wg.Add(len(ranges))
	for wi, rng := range ranges {
		go func(idx int, br eventlog.ByteRange) {
			defer wg.Done()
			res := &results[idx]
			res.minDay = math.MaxInt32
			res.maxDay = math.MinInt32
			chunkBytes := br.End - br.Start
			estCap := int(chunkBytes/300) + 16
			if estCap < 16 {
				estCap = 16
			}
			res.recs = make([]OrderRec, 0, estCap)
			buf := make([]byte, 512*1024)

			var auxBuf []orderAuxEvent
			res.err = eventlog.ReadRangeLines(f, br, buf, func(line []byte) error {
				rec, seq, keuken, bezorger, ok := scanOrderSavedLine(line)
				if ok {
					if seq > res.maxSeq {
						res.maxSeq = seq
					} else if seq == 0 {
						res.zeroSeqs++
					}
					if len(keuken) > 0 || len(bezorger) > 0 {
						if res.noteMap == nil {
							res.noteMap = make(map[notePair]uint32, 32)
							res.notes = append(res.notes, notePair{}) // slot 0 = empty
						}
						np := notePair{keuken: string(keuken), bezorger: string(bezorger)}
						nIdx, exists := res.noteMap[np]
						if !exists {
							nIdx = uint32(len(res.notes))
							res.notes = append(res.notes, np)
							res.noteMap[np] = nIdx
						}
						rec.Meta = (rec.Meta &^ orderNoteMask) | nIdx
					}
					res.recs = append(res.recs, rec)
					if rec.Day < res.minDay {
						res.minDay = rec.Day
					}
					if rec.Day > res.maxDay {
						res.maxDay = rec.Day
					}
					res.hasDay = true
					if rec.KlantID > res.maxKlant {
						res.maxKlant = rec.KlantID
					}
					if rec.ID > res.maxID {
						res.maxID = rec.ID
					}
					return nil
				}

				// Fallback to encoding/json for rare/updated/deleted/escaped events.
				var env eventlog.Envelope
				if err := json.Unmarshal(line, &env); err != nil {
					return err
				}
				if env.Seq > res.maxSeq {
					res.maxSeq = env.Seq
				} else if env.Seq == 0 {
					res.zeroSeqs++
				}
				auxBuf = append(auxBuf, orderAuxEvent{
					beforeLocalIdx: int32(len(res.recs)),
					env:            env,
				})
				return nil
			})
			res.aux = auxBuf
			res.noteMap = nil // free worker map before merge
		}(wi, rng)
	}
	wg.Wait()

	// Check errors and compute global bounds + merged note table.
	var maxSeq int64
	var totalZero int64
	var totalRecs int
	minDay := int32(math.MaxInt32)
	maxDay := int32(math.MinInt32)
	var maxKlant int32
	var maxID int32
	hasDay := false

	for i := range results {
		res := &results[i]
		if res.err != nil {
			return res.err
		}
		if res.maxSeq > maxSeq {
			maxSeq = res.maxSeq
		}
		totalZero += res.zeroSeqs
		totalRecs += len(res.recs)
		if res.hasDay {
			hasDay = true
			if res.minDay < minDay {
				minDay = res.minDay
			}
			if res.maxDay > maxDay {
				maxDay = res.maxDay
			}
		}
		if res.maxKlant > maxKlant {
			maxKlant = res.maxKlant
		}
		if res.maxID > maxID {
			maxID = res.maxID
		}
	}
	if maxSeq == 0 && totalZero > 0 {
		maxSeq = totalZero
	}
	s.ordersLog.SetSeq(maxSeq)

	// Merge worker note tables into store note table.
	noteRemaps := make([][]uint32, len(results))
	for i := range results {
		res := &results[i]
		if len(res.notes) <= 1 {
			continue
		}
		remap := make([]uint32, len(res.notes))
		for ni := 1; ni < len(res.notes); ni++ {
			remap[ni] = s.internNote(res.notes[ni].keuken, res.notes[ni].bezorger)
		}
		noteRemaps[i] = remap
		res.notes = nil
	}

	// Store worker slices directly as orderChunks (zero copy -> minimal peak RSS!).
	s.orderChunks = make([][]OrderRec, len(results)+1)
	s.orderBases = make([]int32, len(results)+1)
	var base int32
	hasAux := false
	for i := range results {
		res := &results[i]
		if len(res.aux) > 0 {
			hasAux = true
		}
		s.orderChunks[i] = res.recs
		s.orderBases[i] = base
		if remap := noteRemaps[i]; remap != nil {
			recs := res.recs
			for j := range recs {
				ni := recs[j].Meta & orderNoteMask
				if ni > 0 {
					recs[j].Meta = (recs[j].Meta &^ orderNoteMask) | remap[ni]
				}
			}
		}
		base += int32(len(res.recs))
	}
	// Reserve final chunk for live post-startup writes.
	s.orderBases[len(results)] = base
	s.orderLastBase = base
	s.orderChunks[len(results)] = nil

	// Pre-size dense ID -> slot+1 table.
	denseCap := int64(maxID) + 1
	if denseCap > 64_000_000 {
		denseCap = int64(totalRecs)*2 + 1024
		if denseCap > 64_000_000 {
			denseCap = 64_000_000
		}
	}
	if denseCap < 1024 {
		denseCap = 1024
	}
	s.orderSlotByID = make([]int32, denseCap)
	if int64(maxID) > s.nextOrderID {
		s.nextOrderID = int64(maxID)
	}

	// Populate ID lookup table & detect duplicates deterministically in chunk order.
	// Also apply any aux events (bestelling.removed, bestellingen.week, fallback saved) in exact seq order.
	if !hasAux {
		for ci := 0; ci < len(results); ci++ {
			recs := s.orderChunks[ci]
			cBase := s.orderBases[ci]
			for j := range recs {
				id := recs[j].ID
				slot := cBase + int32(j)
				if int(id) < len(s.orderSlotByID) {
					if prev := s.orderSlotByID[id]; prev > 0 {
						s.markOrderDeleted(prev - 1)
					}
					s.orderSlotByID[id] = slot + 1
				} else {
					if prev, ok := s.orderSlotOverflow[int64(id)]; ok {
						s.markOrderDeleted(prev - 1)
					}
					if s.orderSlotOverflow == nil {
						s.orderSlotOverflow = make(map[int64]int32)
					}
					s.orderSlotOverflow[int64(id)] = slot + 1
				}
			}
		}
	} else {
		for ci := 0; ci < len(results); ci++ {
			recs := s.orderChunks[ci]
			cBase := s.orderBases[ci]
			aux := results[ci].aux
			ai := 0
			for j := 0; j < len(recs); j++ {
				for ai < len(aux) && aux[ai].beforeLocalIdx <= int32(j) {
					if err := s.applyOrderEnv(aux[ai].env); err != nil {
						return err
					}
					ai++
				}
				id := recs[j].ID
				slot := cBase + int32(j)
				if int(id) < len(s.orderSlotByID) {
					if prev := s.orderSlotByID[id]; prev > 0 {
						s.markOrderDeleted(prev - 1)
					}
					s.orderSlotByID[id] = slot + 1
				} else {
					if prev, ok := s.orderSlotOverflow[int64(id)]; ok {
						s.markOrderDeleted(prev - 1)
					}
					if s.orderSlotOverflow == nil {
						s.orderSlotOverflow = make(map[int64]int32)
					}
					s.orderSlotOverflow[int64(id)] = slot + 1
				}
			}
			for ; ai < len(aux); ai++ {
				if err := s.applyOrderEnv(aux[ai].env); err != nil {
					return err
				}
			}
		}
	}

	// Build CSR indexes (dayOrderSlots, klantOrderSlots) and weekOmzetCents in parallel!
	s.buildOrderIndexes(minDay, maxDay, hasDay, maxKlant)
	return nil
}

func (s *Store) buildOrderIndexes(minDay, maxDay int32, hasDay bool, maxKlant int32) {
	// Include liveOrders (in case aux events added orders during replay).
	numChunks := len(s.orderChunks) - 1 // static chunks
	if hasDay && maxDay >= minDay && (maxDay-minDay) < 20_000 {
		s.orderDayBase = minDay
		numDays := int(maxDay-minDay) + 1
		// Parallel per-chunk histogram.
		dayCounts := make([][]int32, numChunks)
		var wg sync.WaitGroup
		wg.Add(numChunks)
		for ci := 0; ci < numChunks; ci++ {
			go func(c int) {
				defer wg.Done()
				recs := s.orderChunks[c]
				cnt := make([]int32, numDays)
				for j := range recs {
					r := recs[j]
					if r.deleted() || r.overflow() {
						continue
					}
					di := int(r.Day - minDay)
					if di >= 0 && di < numDays {
						cnt[di]++
					}
				}
				dayCounts[c] = cnt
			}(ci)
		}
		wg.Wait()

		// Prefix sums across chunks.
		s.orderDayOffsets = make([]int32, numDays+1)
		chunkDayPos := make([][]int32, numChunks)
		for c := 0; c < numChunks; c++ {
			chunkDayPos[c] = make([]int32, numDays)
		}
		var total int32
		for d := 0; d < numDays; d++ {
			s.orderDayOffsets[d] = total
			for c := 0; c < numChunks; c++ {
				chunkDayPos[c][d] = total
				total += dayCounts[c][d]
			}
		}
		s.orderDayOffsets[numDays] = total
		s.orderDaySlots = make([]int32, total)

		// Parallel scatter into disjoint regions!
		wg.Add(numChunks)
		for ci := 0; ci < numChunks; ci++ {
			go func(c int) {
				defer wg.Done()
				recs := s.orderChunks[c]
				cBase := s.orderBases[c]
				pos := chunkDayPos[c]
				for j := range recs {
					r := recs[j]
					if r.deleted() || r.overflow() {
						continue
					}
					di := int(r.Day - minDay)
					if di >= 0 && di < numDays {
						s.orderDaySlots[pos[di]] = cBase + int32(j)
						pos[di]++
					}
				}
			}(ci)
		}
		wg.Wait()
	}

	// Build Klant CSR index (sorted by Day, ID within each klant).
	if maxKlant >= 0 && maxKlant < 2_000_000 {
		numKlanten := int(maxKlant) + 1
		klantCounts := make([][]int32, numChunks)
		var wg sync.WaitGroup
		wg.Add(numChunks)
		for ci := 0; ci < numChunks; ci++ {
			go func(c int) {
				defer wg.Done()
				recs := s.orderChunks[c]
				cnt := make([]int32, numKlanten)
				for j := range recs {
					r := recs[j]
					if r.deleted() || r.overflow() {
						continue
					}
					if r.KlantID >= 0 && int(r.KlantID) < numKlanten {
						cnt[r.KlantID]++
					}
				}
				klantCounts[c] = cnt
			}(ci)
		}
		wg.Wait()

		s.orderKlantOffsets = make([]int32, numKlanten+1)
		chunkKlantPos := make([][]int32, numChunks)
		for c := 0; c < numChunks; c++ {
			chunkKlantPos[c] = make([]int32, numKlanten)
		}
		var total int32
		for k := 0; k < numKlanten; k++ {
			s.orderKlantOffsets[k] = total
			for c := 0; c < numChunks; c++ {
				chunkKlantPos[c][k] = total
				total += klantCounts[c][k]
			}
		}
		s.orderKlantOffsets[numKlanten] = total
		s.orderKlantSlots = make([]int32, total)

		wg.Add(numChunks)
		for ci := 0; ci < numChunks; ci++ {
			go func(c int) {
				defer wg.Done()
				recs := s.orderChunks[c]
				cBase := s.orderBases[c]
				pos := chunkKlantPos[c]
				for j := range recs {
					r := recs[j]
					if r.deleted() || r.overflow() {
						continue
					}
					k := int(r.KlantID)
					if k >= 0 && k < numKlanten {
						s.orderKlantSlots[pos[k]] = cBase + int32(j)
						pos[k]++
					}
				}
			}(ci)
		}
		wg.Wait()

		// Ensure each klant slice is sorted by (Day, ID) in parallel (O(N) if already sorted!).
		nw := runtime.GOMAXPROCS(0)
		if nw > numKlanten {
			nw = numKlanten
		}
		if nw < 1 {
			nw = 1
		}
		wg.Add(nw)
		for w := 0; w < nw; w++ {
			go func(worker int) {
				defer wg.Done()
				for k := worker; k < numKlanten; k += nw {
					lo := s.orderKlantOffsets[k]
					hi := s.orderKlantOffsets[k+1]
					if hi-lo <= 1 {
						continue
					}
					sl := s.orderKlantSlots[lo:hi]
					sorted := true
					prev := s.orderAt(sl[0])
					for i := 1; i < len(sl); i++ {
						cur := s.orderAt(sl[i])
						if cur.Day < prev.Day || (cur.Day == prev.Day && cur.ID < prev.ID) {
							sorted = false
							break
						}
						prev = cur
					}
					if !sorted {
						sort.Slice(sl, func(i, j int) bool {
							a, b := s.orderAt(sl[i]), s.orderAt(sl[j])
							if a.Day != b.Day {
								return a.Day < b.Day
							}
							return a.ID < b.ID
						})
					}
				}
			}(w)
		}
		wg.Wait()
	}

	// Build exact weekly revenue map (cents) for O(1) 12-week omzetReeks!
	s.weekOmzetCents = make(map[int32]int64, 600)
	s.weekOmzetDirty = make(map[int32]bool)
	for c := 0; c < numChunks; c++ {
		recs := s.orderChunks[c]
		for j := range recs {
			s.addOrderToWeekOmzet(recs[j], 1)
		}
	}
	// Include any orders added via aux fallback during replay into live indexes & weekOmzet.
	liveRecs := s.orderChunks[s.orderLastChunk()]
	for j := range liveRecs {
		r := liveRecs[j]
		if r.deleted() {
			continue
		}
		slot := s.orderLastBase + int32(j)
		if !r.overflow() {
			s.addLiveOrderIndex(slot, r.KlantID, r.Day)
		}
		s.addOrderToWeekOmzet(r, 1)
	}
}

// ---------- Parallel Facturen Replay & CSR Index Builder ----------

type factuurAuxEvent struct {
	beforeLocalIdx int32
	env            eventlog.Envelope
}

type factuurChunkResult struct {
	recs       []FactuurRec
	methodes   []string
	methodeMap map[string]uint16
	aux        []factuurAuxEvent
	maxSeq     int64
	zeroSeqs   int64
	maxID      int32
	err        error
}

func (s *Store) replayFacturenParallel(path string) error {
	numWorkers := runtime.GOMAXPROCS(0)
	if numWorkers < 1 {
		numWorkers = 1
	}
	f, fileSize, ranges, err := eventlog.PlanChunks(path, numWorkers, 2*1024*1024)
	if err != nil {
		return err
	}
	if f == nil {
		return nil
	}
	defer f.Close()
	if fileSize == 0 || len(ranges) == 0 {
		return nil
	}

	results := make([]factuurChunkResult, len(ranges))
	var wg sync.WaitGroup
	wg.Add(len(ranges))
	for wi, rng := range ranges {
		go func(idx int, br eventlog.ByteRange) {
			defer wg.Done()
			res := &results[idx]
			chunkBytes := br.End - br.Start
			estCap := int(chunkBytes/380) + 16
			if estCap < 16 {
				estCap = 16
			}
			res.recs = make([]FactuurRec, 0, estCap)
			buf := make([]byte, 512*1024)

			var auxBuf []factuurAuxEvent
			res.err = eventlog.ReadRangeLines(f, br, buf, func(line []byte) error {
				rec, seq, methode, ok := scanFactuurMadeLine(line)
				if ok {
					if seq > res.maxSeq {
						res.maxSeq = seq
					} else if seq == 0 {
						res.zeroSeqs++
					}
					if len(methode) > 0 {
						if res.methodeMap == nil {
							res.methodeMap = make(map[string]uint16, 8)
							res.methodes = append(res.methodes, "") // slot 0 = empty
						}
						ms := string(methode)
						mIdx, exists := res.methodeMap[ms]
						if !exists {
							mIdx = uint16(len(res.methodes))
							res.methodes = append(res.methodes, ms)
							res.methodeMap[ms] = mIdx
						}
						rec.MethodeIdx = mIdx
					}
					res.recs = append(res.recs, rec)
					if rec.ID > res.maxID {
						res.maxID = rec.ID
					}
					return nil
				}

				var env eventlog.Envelope
				if err := json.Unmarshal(line, &env); err != nil {
					return err
				}
				if env.Seq > res.maxSeq {
					res.maxSeq = env.Seq
				} else if env.Seq == 0 {
					res.zeroSeqs++
				}
				auxBuf = append(auxBuf, factuurAuxEvent{
					beforeLocalIdx: int32(len(res.recs)),
					env:            env,
				})
				return nil
			})
			res.aux = auxBuf
			res.methodeMap = nil
		}(wi, rng)
	}
	wg.Wait()

	var maxSeq int64
	var totalZero int64
	var totalRecs int
	var maxID int32
	for i := range results {
		res := &results[i]
		if res.err != nil {
			return res.err
		}
		if res.maxSeq > maxSeq {
			maxSeq = res.maxSeq
		}
		totalZero += res.zeroSeqs
		totalRecs += len(res.recs)
		if res.maxID > maxID {
			maxID = res.maxID
		}
	}
	if maxSeq == 0 && totalZero > 0 {
		maxSeq = totalZero
	}
	s.facturenLog.SetSeq(maxSeq)

	// Remap interned payment methods.
	methRemaps := make([][]uint16, len(results))
	for i := range results {
		res := &results[i]
		if len(res.methodes) <= 1 {
			continue
		}
		remap := make([]uint16, len(res.methodes))
		for mi := 1; mi < len(res.methodes); mi++ {
			remap[mi] = s.internMethode(res.methodes[mi])
		}
		methRemaps[i] = remap
		res.methodes = nil
	}

	// Flatten into single slice (only ~19 MB on 10y, so contiguous slice is super cache-friendly!).
	s.facturen = make([]FactuurRec, 0, totalRecs+2048)
	denseCap := int64(maxID) + 1
	if denseCap > 32_000_000 {
		denseCap = int64(totalRecs)*2 + 1024
	}
	if denseCap < 1024 {
		denseCap = 1024
	}
	s.factuurSlotByID = make([]int32, denseCap)
	if int64(maxID) > s.nextFactuurID {
		s.nextFactuurID = int64(maxID)
	}

	for ci := range results {
		res := &results[ci]
		remap := methRemaps[ci]
		aux := res.aux
		ai := 0
		for j := range res.recs {
			for ai < len(aux) && aux[ai].beforeLocalIdx <= int32(j) {
				if err := s.applyFactuurEnv(aux[ai].env); err != nil {
					return err
				}
				ai++
			}
			r := res.recs[j]
			if remap != nil && r.MethodeIdx > 0 {
				r.MethodeIdx = remap[r.MethodeIdx]
			}
			s.putFactuurRec(r, nil)
		}
		for ; ai < len(aux); ai++ {
			if err := s.applyFactuurEnv(aux[ai].env); err != nil {
				return err
			}
		}
		res.recs = nil
	}

	// Recompute bounds across s.facturen (includes any aux fallback inserts).
	s.rebuildFactuurIndexes()
	return nil
}

func (s *Store) rebuildFactuurIndexes() {
	if len(s.facturen) == 0 {
		return
	}
	// Only index the active slot per ID (avoid duplicate historical overwrites).
	minEnd := int32(math.MaxInt32)
	maxEnd := int32(math.MinInt32)
	var maxKlant int32
	s.openFactuurSlots = s.openFactuurSlots[:0]
	for slot := int32(0); int(slot) < len(s.facturen); slot++ {
		r := s.facturen[slot]
		if !s.isActiveFactuurSlot(slot, r) {
			continue
		}
		if !r.betaald() {
			s.openFactuurSlots = append(s.openFactuurSlots, slot)
		}
		if !r.overflow() {
			if r.EndDay < minEnd {
				minEnd = r.EndDay
			}
			if r.EndDay > maxEnd {
				maxEnd = r.EndDay
			}
			if r.KlantID > maxKlant {
				maxKlant = r.KlantID
			}
		}
	}
	if len(s.openFactuurSlots) > 1 {
		sort.Slice(s.openFactuurSlots, func(i, j int) bool {
			ri, rj := s.facturen[s.openFactuurSlots[i]], s.facturen[s.openFactuurSlots[j]]
			if ri.EndDay != rj.EndDay {
				return ri.EndDay > rj.EndDay
			}
			var idi, idj int64
			if ri.overflow() {
				idi = s.facOverflowExt[s.openFactuurSlots[i]].id
			} else {
				idi = int64(ri.ID)
			}
			if rj.overflow() {
				idj = s.facOverflowExt[s.openFactuurSlots[j]].id
			} else {
				idj = int64(rj.ID)
			}
			return idi > idj
		})
	}

	// Build factuurByKlant CSR sorted by (StartDay, EndDay, ID) + prefix maxEnd array!
	if maxKlant >= 0 && maxKlant < 2_000_000 {
		nk := int(maxKlant) + 1
		counts := make([]int32, nk)
		for slot := int32(0); int(slot) < len(s.facturen); slot++ {
			r := s.facturen[slot]
			if !s.isActiveFactuurSlot(slot, r) || r.overflow() {
				continue
			}
			if r.KlantID >= 0 && int(r.KlantID) < nk {
				counts[r.KlantID]++
			}
		}
		s.facKlantOffsets = make([]int32, nk+1)
		pos := make([]int32, nk)
		var total int32
		for k := 0; k < nk; k++ {
			s.facKlantOffsets[k] = total
			pos[k] = total
			total += counts[k]
		}
		s.facKlantOffsets[nk] = total
		s.facKlantSlots = make([]int32, total)
		s.facKlantMaxEnd = make([]int32, total)
		for slot := int32(0); int(slot) < len(s.facturen); slot++ {
			r := s.facturen[slot]
			if !s.isActiveFactuurSlot(slot, r) || r.overflow() {
				continue
			}
			k := int(r.KlantID)
			if k >= 0 && k < nk {
				s.facKlantSlots[pos[k]] = slot
				pos[k]++
			}
		}
		for k := 0; k < nk; k++ {
			lo, hi := s.facKlantOffsets[k], s.facKlantOffsets[k+1]
			if hi <= lo {
				continue
			}
			sl := s.facKlantSlots[lo:hi]
			if len(sl) > 1 {
				sort.Slice(sl, func(i, j int) bool {
					a, b := s.facturen[sl[i]], s.facturen[sl[j]]
					if a.StartDay != b.StartDay {
						return a.StartDay < b.StartDay
					}
					if a.EndDay != b.EndDay {
						return a.EndDay < b.EndDay
					}
					return a.ID < b.ID
				})
			}
			maxE := int32(math.MinInt32)
			for i := lo; i < hi; i++ {
				e := s.facturen[s.facKlantSlots[i]].EndDay
				if e > maxE {
					maxE = e
				}
				s.facKlantMaxEnd[i] = maxE
			}
		}
	}

	// Build factuurByEndDay CSR for O(range) Excel export!
	if maxEnd >= minEnd && (maxEnd-minEnd) < 20_000 {
		s.facEndDayBase = minEnd
		nd := int(maxEnd-minEnd) + 1
		counts := make([]int32, nd)
		for slot := int32(0); int(slot) < len(s.facturen); slot++ {
			r := s.facturen[slot]
			if !s.isActiveFactuurSlot(slot, r) || r.overflow() {
				continue
			}
			counts[r.EndDay-minEnd]++
		}
		s.facEndDayOffsets = make([]int32, nd+1)
		pos := make([]int32, nd)
		var total int32
		for d := 0; d < nd; d++ {
			s.facEndDayOffsets[d] = total
			pos[d] = total
			total += counts[d]
		}
		s.facEndDayOffsets[nd] = total
		s.facEndDaySlots = make([]int32, total)
		for slot := int32(0); int(slot) < len(s.facturen); slot++ {
			r := s.facturen[slot]
			if !s.isActiveFactuurSlot(slot, r) || r.overflow() {
				continue
			}
			di := r.EndDay - minEnd
			s.facEndDaySlots[pos[di]] = slot
			pos[di]++
		}
	}
}
