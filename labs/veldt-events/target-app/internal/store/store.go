package store

import (
	"crypto/rand"
	"crypto/sha256"
	"crypto/subtle"
	"encoding/hex"
	"encoding/json"
	"errors"
	"fmt"
	"math"
	"os"
	"path/filepath"
	"sort"
	"strconv"
	"strings"
	"sync"
	"time"

	"veldt-events/internal/domain"
	"veldt-events/internal/eventlog"
)

var ErrNotFound = errors.New("not found")

type User struct {
	ID       int64  `json:"id"`
	Username string `json:"username"`
	Name     string `json:"name"`
	Role     string `json:"role"`
	Hash     string `json:"hash"`
	Active   bool   `json:"active"`
}

type weekmenuAB struct {
	A int64
	B int64
}

// Store is a high-performance pure append-only JSONL event-log store.
// All state is rebuilt deterministically from *.jsonl alone on startup with
// compact zero-pointer fact arrays and parallel chunked replay.
type Store struct {
	// Mu protects all in-memory state. Read-only operations hold RLock concurrently
	// across all cores; mutating operations hold Lock (except durable group-commit
	// fsync in ReplaceWeekBestellingen which releases Mu while waiting on fsync).
	Mu sync.RWMutex

	homeDir string

	rootLog     *eventlog.Log
	authLog     *eventlog.Log
	archiveLog  *eventlog.Log
	ordersLog   *eventlog.Log
	facturenLog *eventlog.Log

	bedrijf        domain.Bedrijf
	producten      map[int64]domain.Producttype
	staffels       map[int64]domain.KortingStaffel
	gebieden       map[int64]domain.Bezorggebied
	bezorgers      map[int64]domain.Bezorger
	bezorgerGeb    map[int64][]int64
	betaalmethoden map[int64]domain.Betaalmethode
	klanten        map[int64]domain.Klant
	klantSorted    []int64
	klantSearch    map[int64]string
	klantSortedArr []domain.Klant
	klantSearchArr []string
	klantMeta      []klantRouteMeta
	klantMetaMap   map[int64]klantRouteMeta
	prodMeta       []productMeta
	prodMetaMap    map[int64]productMeta
	recepten       map[int64]domain.Recept
	weekmenus      map[string]string
	weekmenuFixed  map[string]weekmenuAB
	weekmenuDag    map[string]map[int]int64
	weekmenuLegacy map[string][]domain.WeekmenuToewijzing

	usersByName map[string]User
	usersByID   map[int64]User
	sessions    map[string]int64

	oudeKlanten     []domain.OudeKlant
	oudeKlantIdx    map[int64]int
	oudeSearchLower []string

	// Compact zero-pointer order storage (chunked to avoid double-allocation on cold boot).
	orderChunks       [][]OrderRec
	orderBases        []int32
	orderLastBase     int32
	orderSlotByID     []int32 // id -> slot+1 (0 = absent)
	orderSlotOverflow map[int64]int32
	orderOverflowExt  map[int32]orderExt
	overflowOrders    []int32

	notes    []notePair
	noteMap  map[notePair]uint32
	methodes []string
	methMap  map[string]uint16

	// Order CSR indexes built in parallel at startup.
	orderDayBase      int32
	orderDayOffsets   []int32
	orderDaySlots     []int32
	orderKlantOffsets []int32
	orderKlantSlots   []int32

	// Live post-startup delta indexes for O(1) immediate read-after-write visibility.
	liveOrdersByDay   map[int32][]int32
	liveOrdersByKlant map[int32][]int32

	// Exact weekly revenue cache in euro cents for O(1) 12-week omzetReeks.
	weekOmzetCents map[int32]int64
	weekOmzetDirty map[int32]bool

	// Compact zero-pointer factuur storage (36 bytes/invoice).
	facturen          []FactuurRec
	factuurSlotByID   []int32 // id -> slot+1 (0 = absent)
	facSlotOverflow   map[int64]int32
	facOverflowExt    map[int32]factuurExt
	overflowFacturen  []int32
	openFactuurSlots  []int32
	facKlantOffsets   []int32
	facKlantSlots     []int32
	facKlantMaxEnd    []int32
	facEndDayBase     int32
	facEndDayOffsets  []int32
	facEndDaySlots    []int32
	liveFacByKlant    map[int32][]int32
	liveFacByEndDay   map[int32][]int32
	cachedOpenFacJSON []byte

	// Read-through JSON caches protected by Store.Mu (readers coordinate via cacheMu).
	// Writers hold Store.Mu.Lock exclusively and invalidate immediately on mutation.
	cacheMu        sync.RWMutex
	klantJSONCache map[string][]byte
	routeJSONCache map[int32][]byte

	// Per-customer in-flight guard for lock-released group-commit week writes.
	inFlightMu      sync.Mutex
	inFlightKlant   map[int64]bool
	inFlightCond    *sync.Cond
	inFlightWrites  int
	inFlightBarrier bool

	// Fine-grained revision watermarks for lock-free LRU cache validation.
	dimRev         uint64
	klantRev       uint64
	archiveRev     uint64
	facturenRev    uint64
	ordersRev      uint64
	menuRev        uint64
	weekMenuRev    map[int32]uint64
	routeDayRev    map[int32]uint64
	kookDayRev     map[int32]uint64
	statDayRev     map[int32]uint64
	weekRev        map[int32]uint64
	klantOrdersRev map[int64]uint64
	ordersPubSeq   int64

	nextProductID       int64
	nextStaffelID       int64
	nextGebiedID        int64
	nextBezorgerID      int64
	nextBetaalmethodeID int64
	nextKlantID         int64
	nextReceptID        int64
	nextOudeKlantID     int64
	nextOrderID         int64
	nextFactuurID       int64
}

// ResolveHomeDir accepts either a tier directory containing home/ or the home directory itself.
func ResolveHomeDir(input string) string {
	clean := filepath.Clean(input)
	if exists(filepath.Join(clean, "events.jsonl")) || isDir(filepath.Join(clean, "sub")) {
		return clean
	}
	nested := filepath.Join(clean, "home")
	if exists(filepath.Join(nested, "events.jsonl")) || isDir(filepath.Join(nested, "sub")) {
		return nested
	}
	return clean
}

func exists(path string) bool {
	_, err := os.Stat(path)
	return err == nil
}

func isDir(path string) bool {
	fi, err := os.Stat(path)
	return err == nil && fi.IsDir()
}

func Open(homeInput string) (*Store, error) {
	homeDir := ResolveHomeDir(homeInput)
	s := &Store{
		homeDir:           homeDir,
		rootLog:           eventlog.Open(filepath.Join(homeDir, "events.jsonl")),
		authLog:           eventlog.Open(filepath.Join(homeDir, "sub", "auth", "events.jsonl")),
		archiveLog:        eventlog.Open(filepath.Join(homeDir, "sub", "archive", "events.jsonl")),
		ordersLog:         eventlog.Open(filepath.Join(homeDir, "sub", "orders", "events.jsonl")),
		facturenLog:       eventlog.Open(filepath.Join(homeDir, "sub", "facturen", "events.jsonl")),
		producten:         make(map[int64]domain.Producttype),
		staffels:          make(map[int64]domain.KortingStaffel),
		gebieden:          make(map[int64]domain.Bezorggebied),
		bezorgers:         make(map[int64]domain.Bezorger),
		bezorgerGeb:       make(map[int64][]int64),
		betaalmethoden:    make(map[int64]domain.Betaalmethode),
		klanten:           make(map[int64]domain.Klant),
		klantSearch:       make(map[int64]string),
		recepten:          make(map[int64]domain.Recept),
		weekmenus:         make(map[string]string),
		weekmenuFixed:     make(map[string]weekmenuAB),
		weekmenuDag:       make(map[string]map[int]int64),
		weekmenuLegacy:    make(map[string][]domain.WeekmenuToewijzing),
		usersByName:       make(map[string]User),
		usersByID:         make(map[int64]User),
		sessions:          make(map[string]int64),
		oudeKlantIdx:      make(map[int64]int),
		orderChunks:       [][]OrderRec{nil},
		orderBases:        []int32{0},
		orderSlotByID:     make([]int32, 1024),
		factuurSlotByID:   make([]int32, 1024),
		notes:             []notePair{{}},
		noteMap:           make(map[notePair]uint32),
		methodes:          []string{""},
		methMap:           make(map[string]uint16),
		liveOrdersByDay:   make(map[int32][]int32),
		liveOrdersByKlant: make(map[int32][]int32),
		weekOmzetCents:    make(map[int32]int64),
		weekOmzetDirty:    make(map[int32]bool),
		liveFacByKlant:    make(map[int32][]int32),
		liveFacByEndDay:   make(map[int32][]int32),
		klantJSONCache:    make(map[string][]byte, 16),
		routeJSONCache:    make(map[int32][]byte, 16),
		inFlightKlant:     make(map[int64]bool),
		weekMenuRev:       make(map[int32]uint64),
		routeDayRev:       make(map[int32]uint64),
		kookDayRev:        make(map[int32]uint64),
		statDayRev:        make(map[int32]uint64),
		weekRev:           make(map[int32]uint64),
		klantOrdersRev:    make(map[int64]uint64),
	}
	s.inFlightCond = sync.NewCond(&s.inFlightMu)

	// Replay small root/auth logs, plus archive/orders/facturen in parallel!
	var (
		errRoot     error
		errAuth     error
		errArchive  error
		errOrders   error
		errFacturen error
	)
	var wg sync.WaitGroup
	wg.Add(5)
	go func() {
		defer wg.Done()
		errRoot = s.rootLog.Replay(s.applyRoot)
	}()
	go func() {
		defer wg.Done()
		errAuth = s.authLog.Replay(s.applyAuth)
	}()
	go func() {
		defer wg.Done()
		errArchive = s.archiveLog.Replay(s.applyArchive)
	}()
	go func() {
		defer wg.Done()
		errOrders = s.replayOrdersParallel(s.ordersLog.Path())
	}()
	go func() {
		defer wg.Done()
		errFacturen = s.replayFacturenParallel(s.facturenLog.Path())
	}()
	wg.Wait()

	for _, err := range []error{errRoot, errAuth, errArchive, errOrders, errFacturen} {
		if err != nil {
			_ = s.Close()
			return nil, err
		}
	}

	s.rebuildProductIndex()
	s.rebuildKlantIndex()
	s.rebuildOudeKlantIndex()
	s.refreshOpenFacturenCache()
	s.ordersPubSeq = s.ordersLog.Seq()
	return s, nil
}

// Close closes any open append-only log file handles.
func (s *Store) Close() error {
	var firstErr error
	for _, l := range []*eventlog.Log{s.rootLog, s.authLog, s.archiveLog, s.ordersLog, s.facturenLog} {
		if err := l.Close(); err != nil && firstErr == nil {
			firstErr = err
		}
	}
	return firstErr
}

func (s *Store) HomeDir() string {
	return s.homeDir
}

// GlobalRev returns the sum of committed and published seq across home, sub/orders, sub/facturen, sub/archive.
func (s *Store) GlobalRev() int64 {
	return s.rootLog.Seq() + s.ordersPubSeq + s.facturenLog.Seq() + s.archiveLog.Seq()
}

// ---------- Fine-grained revision watermarks ----------

func (s *Store) DimRev() uint64      { return s.dimRev }
func (s *Store) KlantRev() uint64    { return s.klantRev }
func (s *Store) ArchiveRev() uint64  { return s.archiveRev }
func (s *Store) FacturenRev() uint64 { return s.facturenRev }
func (s *Store) OrdersRev() uint64   { return s.ordersRev }
func (s *Store) MenuRev() uint64     { return s.menuRev }

func (s *Store) KlantOrdersRev(klantID int64) uint64 {
	return s.klantOrdersRev[klantID]
}

func (s *Store) RouteDayDeps(datum string) (uint64, uint64, bool) {
	d, ok := parseDayString(datum)
	if !ok {
		return 0, 0, false
	}
	return s.dimRev, s.routeDayRev[d], true
}

func (s *Store) KookDayDeps(datum string) (dimRev, menuRev, wmRev, dayRev uint64, ok bool) {
	d, okd := parseDayString(datum)
	if !okd {
		return 0, 0, 0, 0, false
	}
	ws := weekStartDay(d)
	return s.dimRev, s.menuRev, s.weekMenuRev[ws], s.kookDayRev[d], true
}

func (s *Store) KookWeekDeps(datum string, out []uint64) bool {
	d, ok := parseDayString(datum)
	if !ok {
		return false
	}
	ws := weekStartDay(d)
	out[0] = s.dimRev
	out[1] = s.menuRev
	out[2] = s.weekMenuRev[ws]
	for i := 0; i < 7; i++ {
		out[3+i] = s.kookDayRev[ws+int32(i)]
	}
	return true
}

func (s *Store) WeekstatDeps(refDatum string, out []uint64) bool {
	d, ok := parseDayString(refDatum)
	if !ok {
		return false
	}
	ws := weekStartDay(d)
	out[0] = s.dimRev
	for i := 0; i < 5; i++ {
		out[1+i] = s.statDayRev[ws+int32(i)]
	}
	for i := 0; i < domain.WeekOmzetVenster; i++ {
		offset := int32(7 * (domain.WeekOmzetVenster - 1 - i))
		out[6+i] = s.weekRev[ws-offset]
	}
	return true
}

func (s *Store) orderNoteBezorger(r OrderRec) string {
	if ni := r.noteIdx(); ni > 0 && int(ni) < len(s.notes) {
		return s.notes[ni].bezorger
	}
	return ""
}

func (s *Store) bumpAllDayWatermarks(day int32) {
	s.routeDayRev[day]++
	s.kookDayRev[day]++
	s.statDayRev[day]++
	if day != noDay {
		s.weekRev[weekStartDay(day)]++
	}
}

// ---------- Flexible JSON event structs ----------

type flexDate time.Time

func (fd *flexDate) UnmarshalJSON(data []byte) error {
	if len(data) == 12 && data[0] == '"' && data[11] == '"' {
		if d, ok := parseDayBytes(data[1:11]); ok {
			*fd = flexDate(dayToTime(d))
			return nil
		}
	}
	var raw string
	if err := json.Unmarshal(data, &raw); err != nil {
		return err
	}
	t, err := parseFlexTime(raw)
	if err != nil {
		return err
	}
	*fd = flexDate(t)
	return nil
}

func (fd flexDate) Time() time.Time {
	return time.Time(fd)
}

func parseFlexTime(s string) (time.Time, error) {
	s = strings.TrimSpace(s)
	if s == "" {
		return time.Time{}, nil
	}
	if len(s) == 10 {
		if d, ok := parseDayString(s); ok {
			return dayToTime(d), nil
		}
		return domain.ParseDatum(s)
	}
	if t, err := time.Parse(time.RFC3339, s); err == nil {
		return time.Date(t.Year(), t.Month(), t.Day(), 0, 0, 0, 0, time.UTC), nil
	}
	if t, err := time.Parse(time.RFC3339Nano, s); err == nil {
		return time.Date(t.Year(), t.Month(), t.Day(), 0, 0, 0, 0, time.UTC), nil
	}
	if len(s) >= 10 {
		return domain.ParseDatum(s[:10])
	}
	return time.Time{}, fmt.Errorf("invalid date %q", s)
}

type klantJSON struct {
	ID                     int64             `json:"id"`
	Aanhef                 string            `json:"aanhef"`
	Voornaam               string            `json:"voornaam"`
	Achternaam             string            `json:"achternaam"`
	Telefoon               string            `json:"telefoon"`
	Email                  string            `json:"email"`
	BezorgAdres            domain.Adres      `json:"bezorgAdres"`
	FactuurAdres           domain.Adres      `json:"factuurAdres"`
	Betaaltype             domain.Betaaltype `json:"betaaltype"`
	BetaalmethodeDefaultID int64             `json:"betaalmethodeDefaultId"`
	VasteKlant             bool              `json:"vasteKlant"`
	MenuElkeWeek           bool              `json:"menuElkeWeek"`
	FactuurPerEmail        bool              `json:"factuurPerEmail"`
	BezorggebiedID         int64             `json:"bezorggebiedId"`
	VolgordeRoute          int               `json:"volgordeRoute"`
	Opmerkingen            string            `json:"opmerkingen"`
	StartDatum             flexDate          `json:"startDatum"`
	Actief                 bool              `json:"actief"`
}

func (k klantJSON) toDomain() domain.Klant {
	return domain.Klant{
		ID:                     k.ID,
		Aanhef:                 k.Aanhef,
		Voornaam:               k.Voornaam,
		Achternaam:             k.Achternaam,
		Telefoon:               k.Telefoon,
		Email:                  k.Email,
		BezorgAdres:            k.BezorgAdres,
		FactuurAdres:           k.FactuurAdres,
		Betaaltype:             k.Betaaltype,
		BetaalmethodeDefaultID: k.BetaalmethodeDefaultID,
		VasteKlant:             k.VasteKlant,
		MenuElkeWeek:           k.MenuElkeWeek,
		FactuurPerEmail:        k.FactuurPerEmail,
		BezorggebiedID:         k.BezorggebiedID,
		VolgordeRoute:          k.VolgordeRoute,
		Opmerkingen:            k.Opmerkingen,
		StartDatum:             k.StartDatum.Time(),
		Actief:                 k.Actief,
	}
}

type bestellingJSON struct {
	ID                int64    `json:"id"`
	KlantID           int64    `json:"klantId"`
	Datum             flexDate `json:"datum"`
	ProducttypeID     int64    `json:"producttypeId"`
	Aantal            int      `json:"aantal"`
	PrijsEuro         float64  `json:"prijsEuro"`
	BoxTerug          bool     `json:"boxTerug"`
	OpmerkingKeuken   string   `json:"opmerkingKeuken"`
	OpmerkingBezorger string   `json:"opmerkingBezorger"`
}

func (b bestellingJSON) toDomain() domain.Bestelling {
	return domain.Bestelling{
		ID:                b.ID,
		KlantID:           b.KlantID,
		Datum:             b.Datum.Time(),
		ProducttypeID:     b.ProducttypeID,
		Aantal:            b.Aantal,
		PrijsEuro:         b.PrijsEuro,
		BoxTerug:          b.BoxTerug,
		OpmerkingKeuken:   b.OpmerkingKeuken,
		OpmerkingBezorger: b.OpmerkingBezorger,
	}
}

type factuurJSON struct {
	ID                int64    `json:"id"`
	JaarMaand         string   `json:"jaarMaand"`
	KlantID           int64    `json:"klantId"`
	StartDate         flexDate `json:"startDate"`
	EndDate           flexDate `json:"endDate"`
	SubtotaalEuro     float64  `json:"subtotaalEuro"`
	KortingEuro       float64  `json:"kortingEuro"`
	TotaalEuro        float64  `json:"totaalEuro"`
	Betaald           bool     `json:"betaald"`
	BetaalDatum       string   `json:"betaalDatum"`
	Betaalmethode     string   `json:"betaalmethode"`
	VerstuurdPerEmail bool     `json:"verstuurdPerEmail"`
}

func (f factuurJSON) toDomain() domain.Factuur {
	var bd *time.Time
	if strings.TrimSpace(f.BetaalDatum) != "" {
		if t, err := parseFlexTime(f.BetaalDatum); err == nil && !t.IsZero() {
			bd = &t
		}
	}
	return domain.Factuur{
		ID:                f.ID,
		JaarMaand:         f.JaarMaand,
		KlantID:           f.KlantID,
		StartDate:         f.StartDate.Time(),
		EndDate:           f.EndDate.Time(),
		SubtotaalEuro:     f.SubtotaalEuro,
		KortingEuro:       f.KortingEuro,
		TotaalEuro:        f.TotaalEuro,
		Betaald:           f.Betaald,
		BetaalDatum:       bd,
		Betaalmethode:     f.Betaalmethode,
		VerstuurdPerEmail: f.VerstuurdPerEmail,
	}
}

func klantToEventMap(k domain.Klant) map[string]any {
	return map[string]any{
		"id":                     k.ID,
		"aanhef":                 k.Aanhef,
		"voornaam":               k.Voornaam,
		"achternaam":             k.Achternaam,
		"telefoon":               k.Telefoon,
		"email":                  k.Email,
		"bezorgAdres":            k.BezorgAdres,
		"factuurAdres":           k.FactuurAdres,
		"betaaltype":             k.Betaaltype,
		"betaalmethodeDefaultId": k.BetaalmethodeDefaultID,
		"vasteKlant":             k.VasteKlant,
		"menuElkeWeek":           k.MenuElkeWeek,
		"factuurPerEmail":        k.FactuurPerEmail,
		"bezorggebiedId":         k.BezorggebiedID,
		"volgordeRoute":          k.VolgordeRoute,
		"opmerkingen":            k.Opmerkingen,
		"startDatum":             domain.FormatDatum(k.StartDatum),
		"actief":                 k.Actief,
	}
}

// ---------- Interning helpers ----------

func (s *Store) internNote(keuken, bezorger string) uint32 {
	if keuken == "" && bezorger == "" {
		return 0
	}
	np := notePair{keuken: keuken, bezorger: bezorger}
	if idx, ok := s.noteMap[np]; ok {
		return idx
	}
	idx := uint32(len(s.notes))
	s.notes = append(s.notes, np)
	s.noteMap[np] = idx
	return idx
}

func (s *Store) internMethode(m string) uint16 {
	if m == "" {
		return 0
	}
	if idx, ok := s.methMap[m]; ok {
		return idx
	}
	idx := uint16(len(s.methodes))
	s.methodes = append(s.methodes, m)
	s.methMap[m] = idx
	return idx
}

// ---------- Compact OrderRec helpers ----------

func (s *Store) orderLastChunk() int {
	return len(s.orderChunks) - 1
}

func (s *Store) orderAt(slot int32) *OrderRec {
	if slot >= s.orderLastBase {
		return &s.orderChunks[len(s.orderChunks)-1][slot-s.orderLastBase]
	}
	lo, hi := 0, len(s.orderBases)-2
	for lo <= hi {
		mid := (lo + hi) >> 1
		if s.orderBases[mid] <= slot {
			if mid+1 >= len(s.orderBases)-1 || s.orderBases[mid+1] > slot {
				return &s.orderChunks[mid][slot-s.orderBases[mid]]
			}
			lo = mid + 1
		} else {
			hi = mid - 1
		}
	}
	return nil
}

func (s *Store) orderSlotLookup(id int64) (int32, bool) {
	if id >= 0 && id < int64(len(s.orderSlotByID)) {
		v := s.orderSlotByID[id]
		if v > 0 {
			return v - 1, true
		}
		return 0, false
	}
	if s.orderSlotOverflow != nil {
		if v, ok := s.orderSlotOverflow[id]; ok && v > 0 {
			return v - 1, true
		}
	}
	return 0, false
}

func (s *Store) setOrderSlot(id int64, slotPlusOne int32) {
	if id >= 0 && id < int64(len(s.orderSlotByID)) {
		s.orderSlotByID[id] = slotPlusOne
		return
	}
	if id >= 0 && id < 64_000_000 && id < int64(len(s.orderSlotByID))*2 {
		newLen := int(id) + 1024
		if newLen > 64_000_000 {
			newLen = 64_000_000
		}
		grown := make([]int32, newLen)
		copy(grown, s.orderSlotByID)
		s.orderSlotByID = grown
		if id < int64(len(s.orderSlotByID)) {
			s.orderSlotByID[id] = slotPlusOne
			return
		}
	}
	if s.orderSlotOverflow == nil {
		s.orderSlotOverflow = make(map[int64]int32)
	}
	if slotPlusOne == 0 {
		delete(s.orderSlotOverflow, id)
	} else {
		s.orderSlotOverflow[id] = slotPlusOne
	}
}

func (s *Store) markOrderDeleted(slot int32) {
	r := s.orderAt(slot)
	if r != nil {
		r.Meta |= orderFlagDeleted
	}
}

func (s *Store) encodeOrder(b domain.Bestelling) (OrderRec, *orderExt) {
	var rec OrderRec
	var ext *orderExt
	overflow := false
	if b.ID < 0 || b.ID > math.MaxInt32 {
		overflow = true
	} else {
		rec.ID = int32(b.ID)
	}
	if b.KlantID < 0 || b.KlantID > math.MaxInt32 {
		overflow = true
	} else {
		rec.KlantID = int32(b.KlantID)
	}
	rec.Day = timeToDay(b.Datum)
	if b.ProducttypeID < 0 || b.ProducttypeID > math.MaxInt16 {
		overflow = true
	} else {
		rec.ProdID = int16(b.ProducttypeID)
	}
	if b.Aantal < 0 || b.Aantal > math.MaxInt16 {
		overflow = true
	} else {
		rec.Aantal = int16(b.Aantal)
	}
	if c, ok := euroToCentsExact(b.PrijsEuro); ok {
		rec.PrijsCents = c
	} else {
		overflow = true
	}
	var meta uint32
	if b.BoxTerug {
		meta |= orderFlagBoxTerug
	}
	if b.OpmerkingKeuken != "" || b.OpmerkingBezorger != "" {
		meta |= s.internNote(b.OpmerkingKeuken, b.OpmerkingBezorger)
	}
	if overflow {
		meta |= orderFlagOverflow
		ext = &orderExt{
			id:        b.ID,
			klantID:   b.KlantID,
			prodID:    b.ProducttypeID,
			aantal:    b.Aantal,
			prijsEuro: b.PrijsEuro,
		}
	}
	rec.Meta = meta
	return rec, ext
}

func (s *Store) decodeOrder(slot int32, r OrderRec) domain.Bestelling {
	var out domain.Bestelling
	if r.overflow() {
		if ext, ok := s.orderOverflowExt[slot]; ok {
			out.ID = ext.id
			out.KlantID = ext.klantID
			out.ProducttypeID = ext.prodID
			out.Aantal = ext.aantal
			out.PrijsEuro = ext.prijsEuro
		}
	} else {
		out.ID = int64(r.ID)
		out.KlantID = int64(r.KlantID)
		out.ProducttypeID = int64(r.ProdID)
		out.Aantal = int(r.Aantal)
		out.PrijsEuro = float64(r.PrijsCents) / 100.0
	}
	out.Datum = dayToTime(r.Day)
	out.BoxTerug = r.boxTerug()
	if ni := r.noteIdx(); ni > 0 && int(ni) < len(s.notes) {
		np := s.notes[ni]
		out.OpmerkingKeuken = np.keuken
		out.OpmerkingBezorger = np.bezorger
	}
	return out
}

func (s *Store) orderKlantID(slot int32, r OrderRec) int64 {
	if r.overflow() {
		return s.orderOverflowExt[slot].klantID
	}
	return int64(r.KlantID)
}

func (s *Store) orderAantal(slot int32, r OrderRec) int {
	if r.overflow() {
		return s.orderOverflowExt[slot].aantal
	}
	return int(r.Aantal)
}

func (s *Store) addOrderToWeekOmzet(r OrderRec, sign int64) {
	if r.deleted() || r.Day == noDay || r.Aantal <= 0 {
		return
	}
	if weekdayISO(r.Day) > 5 {
		return
	}
	ws := weekStartDay(r.Day)
	if r.overflow() {
		s.weekOmzetDirty[ws] = true
		return
	}
	s.weekOmzetCents[ws] += sign * int64(r.PrijsCents)
}

func (s *Store) addLiveOrderIndex(slot int32, klantID, day int32) {
	s.liveOrdersByKlant[klantID] = append(s.liveOrdersByKlant[klantID], slot)
	s.liveOrdersByDay[day] = append(s.liveOrdersByDay[day], slot)
}

// putLiveOrder appends an order to the live chunk and optionally updates live indexes, weekOmzet,
// and fine-grained cache watermarks. When updating an existing non-overflow order on the same
// (klantID, day), it updates the slot in-place (under Store.Mu.Lock) so live index slices never
// accumulate tombstones.
func (s *Store) putLiveOrder(b domain.Bestelling, updateIndexes bool) {
	rec, ext := s.encodeOrder(b)
	var prevRec OrderRec
	var prevSlot int32
	hadPrev := false
	if ps, ok := s.orderSlotLookup(b.ID); ok {
		prevSlot = ps
		prevRec = *s.orderAt(ps)
		hadPrev = true
		if updateIndexes && !prevRec.deleted() {
			s.addOrderToWeekOmzet(prevRec, -1)
			delete(s.routeJSONCache, prevRec.Day)
		}
		if updateIndexes && ext == nil && !prevRec.overflow() && prevRec.KlantID == rec.KlantID && prevRec.Day == rec.Day && !prevRec.deleted() {
			*s.orderAt(prevSlot) = rec
			if b.ID > s.nextOrderID {
				s.nextOrderID = b.ID
			}
			s.addOrderToWeekOmzet(rec, 1)
			delete(s.routeJSONCache, rec.Day)
			s.bumpOrderUpdateWatermarks(prevSlot, prevRec, b.KlantID, rec)
			return
		}
		s.markOrderDeleted(prevSlot)
	}
	lastIdx := s.orderLastChunk()
	slot := s.orderLastBase + int32(len(s.orderChunks[lastIdx]))
	s.orderChunks[lastIdx] = append(s.orderChunks[lastIdx], rec)
	if ext != nil {
		if s.orderOverflowExt == nil {
			s.orderOverflowExt = make(map[int32]orderExt)
		}
		s.orderOverflowExt[slot] = *ext
		s.overflowOrders = append(s.overflowOrders, slot)
	}
	s.setOrderSlot(b.ID, slot+1)
	if b.ID > s.nextOrderID {
		s.nextOrderID = b.ID
	}
	if updateIndexes {
		if !rec.overflow() {
			s.addLiveOrderIndex(slot, rec.KlantID, rec.Day)
		}
		s.addOrderToWeekOmzet(rec, 1)
		delete(s.routeJSONCache, rec.Day)
		if hadPrev && !prevRec.deleted() {
			s.bumpOrderUpdateWatermarks(prevSlot, prevRec, b.KlantID, rec)
		} else {
			s.ordersRev++
			s.klantOrdersRev[b.KlantID]++
			s.bumpAllDayWatermarks(rec.Day)
		}
	}
}

func (s *Store) bumpOrderUpdateWatermarks(prevSlot int32, prevRec OrderRec, newKlantID int64, rec OrderRec) {
	s.ordersRev++
	prevKlantID := s.orderKlantID(prevSlot, prevRec)
	s.klantOrdersRev[prevKlantID]++
	if newKlantID != prevKlantID {
		s.klantOrdersRev[newKlantID]++
	}
	if prevRec.overflow() || rec.overflow() || prevRec.Day != rec.Day {
		s.bumpAllDayWatermarks(prevRec.Day)
		if rec.Day != prevRec.Day {
			s.bumpAllDayWatermarks(rec.Day)
		}
		return
	}
	// Same day, non-overflow: bump only the exact affected view watermarks!
	if prevRec.KlantID != rec.KlantID ||
		prevRec.ProdID != rec.ProdID ||
		prevRec.Aantal != rec.Aantal ||
		prevRec.boxTerug() != rec.boxTerug() ||
		s.orderNoteBezorger(prevRec) != s.orderNoteBezorger(rec) {
		s.routeDayRev[rec.Day]++
	}
	if prevRec.ProdID != rec.ProdID || prevRec.Aantal != rec.Aantal {
		s.kookDayRev[rec.Day]++
	}
	if prevRec.KlantID != rec.KlantID ||
		prevRec.ProdID != rec.ProdID ||
		prevRec.Aantal != rec.Aantal ||
		prevRec.PrijsCents != rec.PrijsCents {
		s.statDayRev[rec.Day]++
	}
	if (prevRec.Aantal > 0) != (rec.Aantal > 0) || prevRec.PrijsCents != rec.PrijsCents {
		if rec.Day != noDay {
			s.weekRev[weekStartDay(rec.Day)]++
		}
	}
}

// ---------- Compact FactuurRec helpers ----------

func (s *Store) facSlotLookup(id int64) (int32, bool) {
	if id >= 0 && id < int64(len(s.factuurSlotByID)) {
		v := s.factuurSlotByID[id]
		if v > 0 {
			return v - 1, true
		}
		return 0, false
	}
	if s.facSlotOverflow != nil {
		if v, ok := s.facSlotOverflow[id]; ok && v > 0 {
			return v - 1, true
		}
	}
	return 0, false
}

func (s *Store) setFacSlot(id int64, slotPlusOne int32) {
	if id >= 0 && id < int64(len(s.factuurSlotByID)) {
		s.factuurSlotByID[id] = slotPlusOne
		return
	}
	if id >= 0 && id < 32_000_000 && id < int64(len(s.factuurSlotByID))*2 {
		newLen := int(id) + 1024
		if newLen > 32_000_000 {
			newLen = 32_000_000
		}
		grown := make([]int32, newLen)
		copy(grown, s.factuurSlotByID)
		s.factuurSlotByID = grown
		if id < int64(len(s.factuurSlotByID)) {
			s.factuurSlotByID[id] = slotPlusOne
			return
		}
	}
	if s.facSlotOverflow == nil {
		s.facSlotOverflow = make(map[int64]int32)
	}
	if slotPlusOne == 0 {
		delete(s.facSlotOverflow, id)
	} else {
		s.facSlotOverflow[id] = slotPlusOne
	}
}

func (s *Store) isActiveFactuurSlot(slot int32, r FactuurRec) bool {
	var id int64
	if r.overflow() {
		id = s.facOverflowExt[slot].id
	} else {
		id = int64(r.ID)
	}
	cur, ok := s.facSlotLookup(id)
	return ok && cur == slot
}

func (s *Store) encodeFactuur(f domain.Factuur) (FactuurRec, *factuurExt) {
	var rec FactuurRec
	var ext *factuurExt
	overflow := false
	if f.ID < 0 || f.ID > math.MaxInt32 {
		overflow = true
	} else {
		rec.ID = int32(f.ID)
	}
	if f.KlantID < 0 || f.KlantID > math.MaxInt32 {
		overflow = true
	} else {
		rec.KlantID = int32(f.KlantID)
	}
	rec.StartDay = timeToDay(f.StartDate)
	rec.EndDay = timeToDay(f.EndDate)
	if f.BetaalDatum != nil && !f.BetaalDatum.IsZero() {
		rec.BetaalDay = timeToDay(*f.BetaalDatum)
	} else {
		rec.BetaalDay = noDay
	}
	if c, ok := euroToCentsExact(f.SubtotaalEuro); ok {
		rec.SubtotaalCents = c
	} else {
		overflow = true
	}
	if c, ok := euroToCentsExact(f.KortingEuro); ok {
		rec.KortingCents = c
	} else {
		overflow = true
	}
	if c, ok := euroToCentsExact(f.TotaalEuro); ok {
		rec.TotaalCents = c
	} else {
		overflow = true
	}
	if f.JaarMaand != "" && f.JaarMaand != formatYearMonth(rec.EndDay) {
		overflow = true
	}
	rec.MethodeIdx = s.internMethode(f.Betaalmethode)
	if f.Betaald {
		rec.Flags |= facFlagBetaald
	}
	if f.VerstuurdPerEmail {
		rec.Flags |= facFlagVerstuurd
	}
	if overflow {
		rec.Flags |= facFlagOverflow
		ext = &factuurExt{
			id:        f.ID,
			klantID:   f.KlantID,
			jaarMaand: f.JaarMaand,
			subtotaal: f.SubtotaalEuro,
			korting:   f.KortingEuro,
			totaal:    f.TotaalEuro,
		}
	}
	return rec, ext
}

func (s *Store) decodeFactuur(slot int32, r FactuurRec) domain.Factuur {
	var f domain.Factuur
	if r.overflow() {
		if ext, ok := s.facOverflowExt[slot]; ok {
			f.ID = ext.id
			f.KlantID = ext.klantID
			f.JaarMaand = ext.jaarMaand
			f.SubtotaalEuro = ext.subtotaal
			f.KortingEuro = ext.korting
			f.TotaalEuro = ext.totaal
		}
	} else {
		f.ID = int64(r.ID)
		f.KlantID = int64(r.KlantID)
		f.JaarMaand = formatYearMonth(r.EndDay)
		f.SubtotaalEuro = float64(r.SubtotaalCents) / 100.0
		f.KortingEuro = float64(r.KortingCents) / 100.0
		f.TotaalEuro = float64(r.TotaalCents) / 100.0
	}
	f.StartDate = dayToTime(r.StartDay)
	f.EndDate = dayToTime(r.EndDay)
	f.Betaald = r.betaald()
	f.VerstuurdPerEmail = r.verstuurd()
	if r.BetaalDay != noDay {
		t := dayToTime(r.BetaalDay)
		f.BetaalDatum = &t
	}
	if r.MethodeIdx > 0 && int(r.MethodeIdx) < len(s.methodes) {
		f.Betaalmethode = s.methodes[r.MethodeIdx]
	}
	return f
}

func (s *Store) putFactuurRec(r FactuurRec, ext *factuurExt) int32 {
	slot := int32(len(s.facturen))
	s.facturen = append(s.facturen, r)
	var id int64
	if ext != nil {
		id = ext.id
		if s.facOverflowExt == nil {
			s.facOverflowExt = make(map[int32]factuurExt)
		}
		s.facOverflowExt[slot] = *ext
		s.overflowFacturen = append(s.overflowFacturen, slot)
	} else {
		id = int64(r.ID)
	}
	s.setFacSlot(id, slot+1)
	if id > s.nextFactuurID {
		s.nextFactuurID = id
	}
	return slot
}

func (s *Store) putLiveFactuur(f domain.Factuur) {
	rec, ext := s.encodeFactuur(f)
	slot := s.putFactuurRec(rec, ext)
	if !rec.betaald() {
		s.openFactuurSlots = append(s.openFactuurSlots, slot)
	}
	if !rec.overflow() {
		s.liveFacByKlant[rec.KlantID] = append(s.liveFacByKlant[rec.KlantID], slot)
		s.liveFacByEndDay[rec.EndDay] = append(s.liveFacByEndDay[rec.EndDay], slot)
	}
	s.cachedOpenFacJSON = nil
}

// ---------- Replay handlers ----------

func (s *Store) applyRoot(env eventlog.Envelope) error {
	switch env.Name {
	case "bedrijf.saved":
		var p struct {
			B domain.Bedrijf `json:"b"`
		}
		if err := json.Unmarshal(env.Payload, &p); err != nil {
			return err
		}
		s.bedrijf = p.B
	case "product.saved":
		var p struct {
			P domain.Producttype `json:"p"`
		}
		if err := json.Unmarshal(env.Payload, &p); err != nil {
			return err
		}
		s.producten[p.P.ID] = p.P
		if p.P.ID > s.nextProductID {
			s.nextProductID = p.P.ID
		}
	case "product.removed":
		var p struct {
			ID int64 `json:"id"`
		}
		if err := json.Unmarshal(env.Payload, &p); err != nil {
			return err
		}
		delete(s.producten, p.ID)
	case "staffel.saved":
		var p struct {
			K domain.KortingStaffel `json:"k"`
		}
		if err := json.Unmarshal(env.Payload, &p); err != nil {
			return err
		}
		s.staffels[p.K.ID] = p.K
		if p.K.ID > s.nextStaffelID {
			s.nextStaffelID = p.K.ID
		}
	case "gebied.saved":
		var p struct {
			G domain.Bezorggebied `json:"g"`
		}
		if err := json.Unmarshal(env.Payload, &p); err != nil {
			return err
		}
		s.gebieden[p.G.ID] = p.G
		if p.G.ID > s.nextGebiedID {
			s.nextGebiedID = p.G.ID
		}
	case "bezorger.saved":
		var p struct {
			B domain.Bezorger `json:"b"`
		}
		if err := json.Unmarshal(env.Payload, &p); err != nil {
			return err
		}
		s.bezorgers[p.B.ID] = p.B
		if p.B.ID > s.nextBezorgerID {
			s.nextBezorgerID = p.B.ID
		}
	case "bezorger.gebieden":
		var p struct {
			BezorgerID int64   `json:"bezorgerId"`
			GebiedIDs  []int64 `json:"gebiedIds"`
		}
		if err := json.Unmarshal(env.Payload, &p); err != nil {
			return err
		}
		cp := make([]int64, len(p.GebiedIDs))
		copy(cp, p.GebiedIDs)
		s.bezorgerGeb[p.BezorgerID] = cp
	case "betaalmethode.saved":
		var p struct {
			B domain.Betaalmethode `json:"b"`
		}
		if err := json.Unmarshal(env.Payload, &p); err != nil {
			return err
		}
		s.betaalmethoden[p.B.ID] = p.B
		if p.B.ID > s.nextBetaalmethodeID {
			s.nextBetaalmethodeID = p.B.ID
		}
	case "klant.saved":
		var p struct {
			K klantJSON `json:"k"`
		}
		if err := json.Unmarshal(env.Payload, &p); err != nil {
			return err
		}
		k := p.K.toDomain()
		s.klanten[k.ID] = k
		if k.ID > s.nextKlantID {
			s.nextKlantID = k.ID
		}
	case "klant.gearchiveerd":
		var p struct {
			ID int64 `json:"id"`
		}
		if err := json.Unmarshal(env.Payload, &p); err != nil {
			return err
		}
		if k, ok := s.klanten[p.ID]; ok {
			k.Actief = false
			s.klanten[p.ID] = k
		}
	case "recept.saved":
		var p struct {
			R domain.Recept `json:"r"`
		}
		if err := json.Unmarshal(env.Payload, &p); err != nil {
			return err
		}
		s.recepten[p.R.ID] = p.R
		if p.R.ID > s.nextReceptID {
			s.nextReceptID = p.R.ID
		}
	case "weekmenu.saved":
		var p struct {
			WeekStart string          `json:"weekStart"`
			A         int64           `json:"a"`
			B         int64           `json:"b"`
			Dag       json.RawMessage `json:"dag"`
			Notitie   string          `json:"notitie"`
		}
		if err := json.Unmarshal(env.Payload, &p); err != nil {
			return err
		}
		ws := p.WeekStart
		if len(ws) >= 10 {
			ws = ws[:10]
		}
		s.weekmenus[ws] = p.Notitie
		s.weekmenuFixed[ws] = weekmenuAB{A: p.A, B: p.B}
		dagMap := make(map[int]int64)
		if len(p.Dag) > 0 && string(p.Dag) != "null" {
			var asObj map[string]int64
			if err := json.Unmarshal(p.Dag, &asObj); err == nil {
				for k, rid := range asObj {
					if wd, err := strconv.Atoi(k); err == nil && rid > 0 {
						dagMap[wd] = rid
					}
				}
			} else {
				var asArr []struct {
					Weekday  int   `json:"weekday"`
					ReceptID int64 `json:"receptId"`
				}
				if err := json.Unmarshal(p.Dag, &asArr); err == nil {
					for _, x := range asArr {
						if x.Weekday > 0 && x.ReceptID > 0 {
							dagMap[x.Weekday] = x.ReceptID
						}
					}
				}
			}
		}
		s.weekmenuDag[ws] = dagMap
	case "weekmenu.legacy":
		var p struct {
			WeekStart string `json:"weekStart"`
			Weekday   int    `json:"weekday"`
			Slot      string `json:"slot"`
			ReceptID  int64  `json:"receptId"`
		}
		if err := json.Unmarshal(env.Payload, &p); err != nil {
			return err
		}
		ws := p.WeekStart
		if len(ws) >= 10 {
			ws = ws[:10]
		}
		wsTime, _ := domain.ParseDatum(ws)
		slot := domain.MenuSlot(strings.ToUpper(strings.TrimSpace(p.Slot)))
		list := s.weekmenuLegacy[ws]
		updated := false
		for i := range list {
			if list[i].Weekday == p.Weekday && list[i].Slot == slot {
				if p.ReceptID == 0 {
					list = append(list[:i], list[i+1:]...)
				} else {
					list[i].ReceptID = p.ReceptID
				}
				updated = true
				break
			}
		}
		if !updated && p.ReceptID > 0 {
			list = append(list, domain.WeekmenuToewijzing{
				WeekStart: wsTime,
				Weekday:   p.Weekday,
				Slot:      slot,
				ReceptID:  p.ReceptID,
			})
		}
		s.weekmenuLegacy[ws] = list
	case "weekmenu.cleared":
		var p struct {
			WeekStart string `json:"weekStart"`
		}
		if err := json.Unmarshal(env.Payload, &p); err != nil {
			return err
		}
		ws := p.WeekStart
		if len(ws) >= 10 {
			ws = ws[:10]
		}
		delete(s.weekmenus, ws)
		delete(s.weekmenuFixed, ws)
		delete(s.weekmenuDag, ws)
		delete(s.weekmenuLegacy, ws)
	}
	return nil
}

func (s *Store) applyAuth(env eventlog.Envelope) error {
	switch env.Name {
	case "auth.user_created":
		var u User
		if err := json.Unmarshal(env.Payload, &u); err != nil {
			return err
		}
		s.usersByName[u.Username] = u
		s.usersByID[u.ID] = u
	case "auth.session_started":
		var p struct {
			Token  string `json:"token"`
			UserID int64  `json:"userId"`
		}
		if err := json.Unmarshal(env.Payload, &p); err != nil {
			return err
		}
		if p.Token != "" && p.UserID > 0 {
			s.sessions[p.Token] = p.UserID
		}
	case "auth.session_ended":
		var p struct {
			Token string `json:"token"`
		}
		if err := json.Unmarshal(env.Payload, &p); err != nil {
			return err
		}
		delete(s.sessions, p.Token)
	}
	return nil
}

func (s *Store) applyArchive(env eventlog.Envelope) error {
	switch env.Name {
	case "oudeklant.saved":
		var p struct {
			O domain.OudeKlant `json:"o"`
		}
		if err := json.Unmarshal(env.Payload, &p); err != nil {
			return err
		}
		if p.O.ID > s.nextOudeKlantID {
			s.nextOudeKlantID = p.O.ID
		}
		if idx, ok := s.oudeKlantIdx[p.O.ID]; ok {
			s.oudeKlanten[idx] = p.O
			return nil
		}
		s.oudeKlantIdx[p.O.ID] = len(s.oudeKlanten)
		s.oudeKlanten = append(s.oudeKlanten, p.O)
	}
	return nil
}

func (s *Store) applyOrderEnv(env eventlog.Envelope) error {
	switch env.Name {
	case "bestelling.saved":
		var p struct {
			B bestellingJSON `json:"b"`
		}
		if err := json.Unmarshal(env.Payload, &p); err != nil {
			return err
		}
		s.putLiveOrder(p.B.toDomain(), false)
	case "bestelling.removed":
		var p struct {
			ID int64 `json:"id"`
		}
		if err := json.Unmarshal(env.Payload, &p); err != nil {
			return err
		}
		if slot, ok := s.orderSlotLookup(p.ID); ok {
			s.markOrderDeleted(slot)
			s.setOrderSlot(p.ID, 0)
		}
	case "bestellingen.week":
		var p struct {
			Regels     []bestellingJSON `json:"regels"`
			Verwijderd []int64          `json:"verwijderd"`
		}
		if err := json.Unmarshal(env.Payload, &p); err != nil {
			return err
		}
		for _, id := range p.Verwijderd {
			if slot, ok := s.orderSlotLookup(id); ok {
				s.markOrderDeleted(slot)
				s.setOrderSlot(id, 0)
			}
		}
		for _, rj := range p.Regels {
			s.putLiveOrder(rj.toDomain(), false)
		}
	}
	return nil
}

func (s *Store) applyFactuurEnv(env eventlog.Envelope) error {
	switch env.Name {
	case "factuur.made":
		var p struct {
			F factuurJSON `json:"f"`
		}
		if err := json.Unmarshal(env.Payload, &p); err != nil {
			return err
		}
		rec, ext := s.encodeFactuur(p.F.toDomain())
		s.putFactuurRec(rec, ext)
	case "factuur.paid":
		var p struct {
			ID      int64  `json:"id"`
			Methode string `json:"methode"`
			Datum   string `json:"datum"`
		}
		if err := json.Unmarshal(env.Payload, &p); err != nil {
			return err
		}
		if slot, ok := s.facSlotLookup(p.ID); ok {
			r := &s.facturen[slot]
			r.Flags |= facFlagBetaald
			r.MethodeIdx = s.internMethode(p.Methode)
			if t, err := parseFlexTime(p.Datum); err == nil && !t.IsZero() {
				r.BetaalDay = timeToDay(t)
			}
			s.cachedOpenFacJSON = nil
		}
	case "factuur.email":
		var p struct {
			ID        int64 `json:"id"`
			Verstuurd bool  `json:"verstuurd"`
		}
		if err := json.Unmarshal(env.Payload, &p); err != nil {
			return err
		}
		if slot, ok := s.facSlotLookup(p.ID); ok {
			if p.Verstuurd {
				s.facturen[slot].Flags |= facFlagVerstuurd
			} else {
				s.facturen[slot].Flags &^= facFlagVerstuurd
			}
			s.cachedOpenFacJSON = nil
		}
	}
	return nil
}

// ---------- Search Index Builders ----------

func asciiLower(s string) string {
	var b []byte
	for i := 0; i < len(s); i++ {
		c := s[i]
		if c >= 'A' && c <= 'Z' {
			if b == nil {
				b = []byte(s)
			}
			b[i] = c + 32
		}
	}
	if b == nil {
		return s
	}
	return string(b)
}

func klantSearchKey(k domain.Klant) string {
	return asciiLower(k.Achternaam) + "\x00" +
		asciiLower(k.Voornaam) + "\x00" +
		asciiLower(k.Telefoon) + "\x00" +
		asciiLower(k.BezorgAdres.Plaats)
}

func oudeSearchKey(o domain.OudeKlant) string {
	return asciiLower(o.Achternaam) + "\x00" +
		asciiLower(o.Voornaam) + "\x00" +
		asciiLower(o.Telefoon) + "\x00" +
		asciiLower(o.BezorgAdres.Postcode) + "\x00" +
		asciiLower(o.BezorgAdres.Straat) + "\x00" +
		asciiLower(o.Email)
}

func (s *Store) rebuildKlantIndex() {
	ids := make([]int64, 0, len(s.klanten))
	for id, k := range s.klanten {
		ids = append(ids, id)
		s.klantSearch[id] = klantSearchKey(k)
	}
	sort.Slice(ids, func(i, j int) bool {
		a, b := s.klanten[ids[i]], s.klanten[ids[j]]
		if a.Achternaam != b.Achternaam {
			return a.Achternaam < b.Achternaam
		}
		if a.Voornaam != b.Voornaam {
			return a.Voornaam < b.Voornaam
		}
		return a.ID < b.ID
	})
	s.klantSorted = ids
	sortedArr := make([]domain.Klant, len(ids))
	searchArr := make([]string, len(ids))
	for i, id := range ids {
		sortedArr[i] = s.klanten[id]
		searchArr[i] = s.klantSearch[id]
	}
	s.klantSortedArr = sortedArr
	s.klantSearchArr = searchArr
	s.rebuildKlantRouteMeta()
	if s.klantJSONCache != nil {
		clear(s.klantJSONCache)
	}
	if s.routeJSONCache != nil {
		clear(s.routeJSONCache)
	}
}

func (s *Store) rebuildOudeKlantIndex() {
	sort.Slice(s.oudeKlanten, func(i, j int) bool {
		a, b := s.oudeKlanten[i], s.oudeKlanten[j]
		if a.Achternaam != b.Achternaam {
			return a.Achternaam < b.Achternaam
		}
		if a.Voornaam != b.Voornaam {
			return a.Voornaam < b.Voornaam
		}
		return a.ID < b.ID
	})
	s.oudeSearchLower = make([]string, len(s.oudeKlanten))
	for i := range s.oudeKlanten {
		s.oudeKlantIdx[s.oudeKlanten[i].ID] = i
		s.oudeSearchLower[i] = oudeSearchKey(s.oudeKlanten[i])
	}
}

// ---------- Auth ----------

func VerifyPasswordHash(stored, password string) bool {
	parts := strings.Split(stored, "$")
	if len(parts) != 3 || parts[0] != "sha256" {
		return false
	}
	salt := parts[1]
	wantHex := strings.ToLower(parts[2])
	sum := sha256.Sum256([]byte(salt + password))
	gotHex := hex.EncodeToString(sum[:])
	if len(gotHex) != len(wantHex) {
		return false
	}
	return subtle.ConstantTimeCompare([]byte(gotHex), []byte(wantHex)) == 1
}

func (s *Store) Authenticate(username, password string) (User, error) {
	u, ok := s.usersByName[username]
	if !ok || !u.Active {
		return User{}, ErrNotFound
	}
	if !VerifyPasswordHash(u.Hash, password) {
		return User{}, ErrNotFound
	}
	return u, nil
}

func (s *Store) CreateSession(u User) (string, error) {
	var raw [32]byte
	if _, err := rand.Read(raw[:]); err != nil {
		return "", err
	}
	token := hex.EncodeToString(raw[:])
	_, err := s.authLog.Append(eventlog.EventInput{
		Name: "auth.session_started",
		Via:  "auth",
		By:   u.Username,
		Payload: map[string]any{
			"token":     token,
			"userId":    u.ID,
			"username":  u.Username,
			"createdAt": time.Now().UTC().Format(time.RFC3339),
		},
	})
	if err != nil {
		return "", err
	}
	s.sessions[token] = u.ID
	return token, nil
}

func (s *Store) LookupSession(token string) (User, bool) {
	uid, ok := s.sessions[token]
	if !ok {
		return User{}, false
	}
	u, ok := s.usersByID[uid]
	if !ok || !u.Active {
		return User{}, false
	}
	return u, true
}

func (s *Store) EndSession(token string) error {
	if token == "" {
		return nil
	}
	if _, ok := s.sessions[token]; !ok {
		return nil
	}
	_, err := s.authLog.Append(eventlog.EventInput{
		Name: "auth.session_ended",
		Via:  "auth",
		By:   "logout",
		Payload: map[string]any{
			"token": token,
		},
	})
	if err != nil {
		return err
	}
	delete(s.sessions, token)
	return nil
}

// ---------- Reads ----------

func (s *Store) ListProducttypen(alleenActief bool) []domain.Producttype {
	out := make([]domain.Producttype, 0, len(s.producten))
	for _, p := range s.producten {
		if alleenActief && !p.Actief {
			continue
		}
		out = append(out, p)
	}
	sort.Slice(out, func(i, j int) bool {
		if out[i].IsMenu != out[j].IsMenu {
			return out[i].IsMenu
		}
		if out[i].IsBijgerecht != out[j].IsBijgerecht {
			return !out[i].IsBijgerecht
		}
		return out[i].Naam < out[j].Naam
	})
	return out
}

func (s *Store) GetProducttype(id int64) (domain.Producttype, error) {
	p, ok := s.producten[id]
	if !ok {
		return domain.Producttype{}, ErrNotFound
	}
	return p, nil
}

func (s *Store) ListKortingStaffels() []domain.KortingStaffel {
	out := make([]domain.KortingStaffel, 0, len(s.staffels))
	for _, k := range s.staffels {
		out = append(out, k)
	}
	sort.Slice(out, func(i, j int) bool {
		return out[i].BestellingenPerMaand < out[j].BestellingenPerMaand
	})
	return out
}

func (s *Store) ProductMap() map[int64]domain.Producttype {
	return s.producten
}

func (s *Store) NaamVanBetaalmethode(id int64) string {
	if b, ok := s.betaalmethoden[id]; ok {
		return b.Naam
	}
	return ""
}

func (s *Store) ListKlanten(zoek string, alleenActief bool) []domain.Klant {
	zoek = strings.TrimSpace(zoek)
	zoekLower := asciiLower(zoek)
	hasNull := strings.IndexByte(zoekLower, 0) >= 0

	initCap := len(s.klantSortedArr)
	if zoekLower != "" {
		initCap = 16
	}
	out := make([]domain.Klant, 0, initCap)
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
		out = append(out, *k)
	}
	return out
}

func (s *Store) GetKlant(id int64) (domain.Klant, error) {
	k, ok := s.klanten[id]
	if !ok {
		return domain.Klant{}, ErrNotFound
	}
	return k, nil
}

func (s *Store) SaveKlant(k domain.Klant) (int64, error) {
	if k.ID == 0 {
		k.ID = s.nextKlantID + 1
	} else if prev, ok := s.klanten[k.ID]; ok && k.StartDatum.IsZero() {
		k.StartDatum = prev.StartDatum
	}
	_, err := s.rootLog.Append(eventlog.EventInput{
		Name:    "klant.saved",
		Via:     "api",
		By:      "server",
		Payload: map[string]any{"k": klantToEventMap(k)},
	})
	if err != nil {
		return 0, err
	}
	s.klanten[k.ID] = k
	if k.ID > s.nextKlantID {
		s.nextKlantID = k.ID
	}
	s.rebuildKlantIndex()
	s.klantRev++
	s.dimRev++
	return k.ID, nil
}

func (s *Store) ListOudeKlanten(f domain.OudeKlantFilter) ([]domain.OudeKlant, int) {
	zoek := strings.TrimSpace(f.Zoek)
	zoekLower := asciiLower(zoek)
	hasNull := strings.IndexByte(zoekLower, 0) >= 0
	plaats := strings.TrimSpace(f.Plaats)
	btUpper := strings.ToUpper(strings.TrimSpace(f.Betaaltype))

	limit := f.Limit
	if limit <= 0 || limit > 500 {
		limit = 100
	}
	offset := f.Offset
	if offset < 0 {
		offset = 0
	}

	// s.oudeKlanten is pre-sorted by (Achternaam, Voornaam, ID): no per-query sort!
	out := make([]domain.OudeKlant, 0, min(limit, 64))
	total := 0
	for i := range s.oudeKlanten {
		o := &s.oudeKlanten[i]
		if f.AlleenVaste && !o.VasteKlant {
			continue
		}
		if f.AlleenNietGeimp && o.GeimporteerdKlantID != 0 {
			continue
		}
		if plaats != "" && o.BezorgAdres.Plaats != plaats {
			continue
		}
		if btUpper != "" && strings.ToUpper(o.Betaaltype) != btUpper {
			continue
		}
		if f.LaatsteNa != "" && (o.LaatsteBestelling == "" || o.LaatsteBestelling < f.LaatsteNa) {
			continue
		}
		if f.LaatsteVoor != "" && (o.LaatsteBestelling == "" || o.LaatsteBestelling > f.LaatsteVoor) {
			continue
		}
		if zoekLower != "" {
			if hasNull {
				if !containsASCIILike(o.Achternaam, zoek) &&
					!containsASCIILike(o.Voornaam, zoek) &&
					!containsASCIILike(o.Telefoon, zoek) &&
					!containsASCIILike(o.BezorgAdres.Postcode, zoek) &&
					!containsASCIILike(o.BezorgAdres.Straat, zoek) &&
					!containsASCIILike(o.Email, zoek) {
					continue
				}
			} else if !strings.Contains(s.oudeSearchLower[i], zoekLower) {
				continue
			}
		}
		if total >= offset && len(out) < limit {
			out = append(out, *o)
		}
		total++
	}
	return out, total
}

// ---------- Indexed Order Reads ----------

func (s *Store) visitOrdersForKlantDays(klantID int64, vanDay, totDay int32, fn func(slot int32, r OrderRec)) {
	if klantID >= 0 && int(klantID)+1 < len(s.orderKlantOffsets) {
		lo := int(s.orderKlantOffsets[klantID])
		hi := int(s.orderKlantOffsets[klantID+1])
		if hi > lo {
			sl := s.orderKlantSlots[lo:hi]
			startIdx := 0
			if vanDay != noDay {
				startIdx = sort.Search(len(sl), func(i int) bool {
					return s.orderAt(sl[i]).Day >= vanDay
				})
			}
			for i := startIdx; i < len(sl); i++ {
				slot := sl[i]
				r := *s.orderAt(slot)
				if totDay != noDay && r.Day > totDay {
					break
				}
				if r.deleted() {
					continue
				}
				fn(slot, r)
			}
		}
	}
	if klantID >= 0 && klantID <= math.MaxInt32 {
		if live := s.liveOrdersByKlant[int32(klantID)]; len(live) > 0 {
			for _, slot := range live {
				r := *s.orderAt(slot)
				if r.deleted() {
					continue
				}
				if vanDay != noDay && r.Day < vanDay {
					continue
				}
				if totDay != noDay && r.Day > totDay {
					continue
				}
				fn(slot, r)
			}
		}
	}
	if len(s.overflowOrders) > 0 {
		for _, slot := range s.overflowOrders {
			r := *s.orderAt(slot)
			if r.deleted() || s.orderKlantID(slot, r) != klantID {
				continue
			}
			if vanDay != noDay && r.Day < vanDay {
				continue
			}
			if totDay != noDay && r.Day > totDay {
				continue
			}
			fn(slot, r)
		}
	}
}

func (s *Store) visitOrdersForDayRange(vanDay, totDay int32, fn func(slot int32, r OrderRec)) {
	if len(s.orderDayOffsets) > 1 && vanDay != noDay && totDay != noDay {
		startD := vanDay - s.orderDayBase
		if startD < 0 {
			startD = 0
		}
		endD := totDay - s.orderDayBase
		maxD := int32(len(s.orderDayOffsets) - 2)
		if endD > maxD {
			endD = maxD
		}
		for d := startD; d <= endD; d++ {
			lo := s.orderDayOffsets[d]
			hi := s.orderDayOffsets[d+1]
			for i := lo; i < hi; i++ {
				slot := s.orderDaySlots[i]
				r := *s.orderAt(slot)
				if r.deleted() {
					continue
				}
				fn(slot, r)
			}
		}
		if len(s.liveOrdersByDay) > 0 {
			for day := vanDay; day <= totDay; day++ {
				if live := s.liveOrdersByDay[day]; len(live) > 0 {
					for _, slot := range live {
						r := *s.orderAt(slot)
						if r.deleted() {
							continue
						}
						fn(slot, r)
					}
				}
			}
		}
	} else {
		// Unbounded scan fallback.
		for ci := range s.orderChunks {
			recs := s.orderChunks[ci]
			cBase := s.orderBases[ci]
			for j := range recs {
				r := recs[j]
				if r.deleted() {
					continue
				}
				if vanDay != noDay && r.Day < vanDay {
					continue
				}
				if totDay != noDay && r.Day > totDay {
					continue
				}
				fn(cBase+int32(j), r)
			}
		}
		return
	}
	if len(s.overflowOrders) > 0 {
		for _, slot := range s.overflowOrders {
			r := *s.orderAt(slot)
			if r.deleted() {
				continue
			}
			if vanDay != noDay && r.Day < vanDay {
				continue
			}
			if totDay != noDay && r.Day > totDay {
				continue
			}
			fn(slot, r)
		}
	}
}

func parseBoundDay(s string) int32 {
	if s == "" {
		return noDay
	}
	if d, ok := parseDayString(s); ok {
		return d
	}
	if t, err := parseFlexTime(s); err == nil && !t.IsZero() {
		return timeToDay(t)
	}
	return noDay
}

func (s *Store) ListBestellingen(van, tot string, klantID int64) []domain.Bestelling {
	vanDay := parseBoundDay(van)
	totDay := parseBoundDay(tot)
	if klantID > 0 && len(s.overflowOrders) == 0 && (klantID > math.MaxInt32 || len(s.liveOrdersByKlant[int32(klantID)]) == 0) {
		if int(klantID)+1 < len(s.orderKlantOffsets) {
			lo := int(s.orderKlantOffsets[klantID])
			hi := int(s.orderKlantOffsets[klantID+1])
			if hi <= lo {
				return []domain.Bestelling{}
			}
			sl := s.orderKlantSlots[lo:hi]
			startIdx := 0
			if vanDay != noDay {
				startIdx = sort.Search(len(sl), func(i int) bool {
					return s.orderAt(sl[i]).Day >= vanDay
				})
			}
			endIdx := len(sl)
			if totDay != noDay {
				endIdx = startIdx + sort.Search(len(sl)-startIdx, func(i int) bool {
					return s.orderAt(sl[startIdx+i]).Day > totDay
				})
			}
			out := make([]domain.Bestelling, 0, endIdx-startIdx)
			for i := endIdx - 1; i >= startIdx; i-- {
				slot := sl[i]
				r := *s.orderAt(slot)
				if r.deleted() {
					continue
				}
				out = append(out, s.decodeOrder(slot, r))
			}
			return out
		}
		return []domain.Bestelling{}
	}
	out := make([]domain.Bestelling, 0, 16)
	cb := func(slot int32, r OrderRec) {
		out = append(out, s.decodeOrder(slot, r))
	}
	if klantID > 0 {
		s.visitOrdersForKlantDays(klantID, vanDay, totDay, cb)
	} else {
		s.visitOrdersForDayRange(vanDay, totDay, cb)
	}
	sort.Slice(out, func(i, j int) bool {
		if !out[i].Datum.Equal(out[j].Datum) {
			return out[i].Datum.After(out[j].Datum)
		}
		return out[i].ID > out[j].ID
	})
	return out
}

// ListBestellingenRawDays returns matching orders using pre-parsed day bounds without sorting
// (used by billing batch for maximum speed).
func (s *Store) ListBestellingenRawDays(klantID int64, vanDay, totDay int32) []domain.Bestelling {
	out := make([]domain.Bestelling, 0, 24)
	s.visitOrdersForKlantDays(klantID, vanDay, totDay, func(slot int32, r OrderRec) {
		out = append(out, s.decodeOrder(slot, r))
	})
	return out
}

// BillingTotalsForKlant computes exact subtotal (euro) and menu count for billing without allocating slices!
func (s *Store) BillingTotalsForKlant(klantID int64, vanDay, totDay int32) (count int, menuAantal int, subtotaal float64) {
	var subCents int64
	hasOverflow := false
	s.visitOrdersForKlantDays(klantID, vanDay, totDay, func(slot int32, r OrderRec) {
		count++
		var prodID int64
		var aantal int
		if r.overflow() {
			hasOverflow = true
			ext := s.orderOverflowExt[slot]
			prodID = ext.prodID
			aantal = ext.aantal
			subtotaal += ext.prijsEuro
		} else {
			prodID = int64(r.ProdID)
			aantal = int(r.Aantal)
			subCents += int64(r.PrijsCents)
		}
		if p, ok := s.producten[prodID]; ok && p.IsMenu && aantal > 0 {
			menuAantal += aantal
		}
	})
	if !hasOverflow {
		subtotaal = float64(subCents) / 100.0
	} else {
		subtotaal += float64(subCents) / 100.0
	}
	subtotaal = math.Round(subtotaal*100) / 100
	return count, menuAantal, subtotaal
}

// WeekOmzetReeks returns the exact 12-week rolling revenue series in O(weken) time!
func (s *Store) WeekOmzetReeks(eind time.Time, weken int) []domain.WeekOmzetPunt {
	if weken < 1 {
		weken = 1
	}
	endDay := timeToDay(eind)
	out := make([]domain.WeekOmzetPunt, weken)
	for i := 0; i < weken; i++ {
		ws := endDay - int32(7*(weken-1-i))
		var omzet float64
		if s.weekOmzetDirty[ws] {
			// Exact fallback for any week containing overflow/sub-cent floats.
			var acc float64
			s.visitOrdersForDayRange(ws, ws+4, func(slot int32, r OrderRec) {
				b := s.decodeOrder(slot, r)
				if b.Aantal <= 0 || weekdayISO(r.Day) > 5 {
					return
				}
				acc = math.Round((acc+b.PrijsEuro)*100) / 100
			})
			omzet = acc
		} else {
			omzet = float64(s.weekOmzetCents[ws]) / 100.0
		}
		out[i] = domain.WeekOmzetPunt{
			WeekStart: formatDay(ws),
			WeekEind:  formatDay(ws + 4),
			OmzetEuro: omzet,
		}
	}
	return out
}

func (s *Store) GetBestelling(id int64) (domain.Bestelling, error) {
	slot, ok := s.orderSlotLookup(id)
	if !ok {
		return domain.Bestelling{}, ErrNotFound
	}
	r := *s.orderAt(slot)
	if r.deleted() {
		return domain.Bestelling{}, ErrNotFound
	}
	return s.decodeOrder(slot, r), nil
}

func (s *Store) ListBestellingenMetContextRange(van, tot string) []domain.BestellingMetContext {
	vanDay := parseBoundDay(van)
	totDay := parseBoundDay(tot)
	out := make([]domain.BestellingMetContext, 0, 1024)
	s.visitOrdersForDayRange(vanDay, totDay, func(slot int32, r OrderRec) {
		b := s.decodeOrder(slot, r)
		k := s.klanten[b.KlantID]
		p := s.producten[b.ProducttypeID]
		g := s.gebieden[k.BezorggebiedID]
		out = append(out, domain.BestellingMetContext{
			Bestelling: b,
			Klant:      k,
			Product:    p,
			Gebied:     g,
		})
	})
	sort.Slice(out, func(i, j int) bool {
		if !out[i].Datum.Equal(out[j].Datum) {
			return out[i].Datum.Before(out[j].Datum)
		}
		return out[i].ID < out[j].ID
	})
	return out
}

func (s *Store) ListWeekmenuToewijzingen(weekStart string) []domain.WeekmenuToewijzing {
	raw := s.weekmenuLegacy[weekStart]
	out := make([]domain.WeekmenuToewijzing, 0, len(raw))
	for _, t := range raw {
		tw := t
		if r, ok := s.recepten[tw.ReceptID]; ok {
			rc := r
			tw.Recept = &rc
		}
		out = append(out, tw)
	}
	return out
}

func (s *Store) ListWeekmenuVasteEnDagtoewijzingen(weekStart string) []domain.WeekmenuToewijzing {
	wsTime, _ := domain.ParseDatum(weekStart)
	var out []domain.WeekmenuToewijzing
	if ab, ok := s.weekmenuFixed[weekStart]; ok {
		if ab.A > 0 {
			tw := domain.WeekmenuToewijzing{WeekStart: wsTime, Weekday: 0, Slot: domain.SlotA, ReceptID: ab.A}
			if r, ok := s.recepten[ab.A]; ok {
				rc := r
				tw.Recept = &rc
			}
			out = append(out, tw)
		}
		if ab.B > 0 {
			tw := domain.WeekmenuToewijzing{WeekStart: wsTime, Weekday: 0, Slot: domain.SlotB, ReceptID: ab.B}
			if r, ok := s.recepten[ab.B]; ok {
				rc := r
				tw.Recept = &rc
			}
			out = append(out, tw)
		}
	}
	if dagMap, ok := s.weekmenuDag[weekStart]; ok {
		keys := make([]int, 0, len(dagMap))
		for wd := range dagMap {
			keys = append(keys, wd)
		}
		sort.Ints(keys)
		for _, wd := range keys {
			rid := dagMap[wd]
			tw := domain.WeekmenuToewijzing{WeekStart: wsTime, Weekday: wd, Slot: domain.SlotD, ReceptID: rid}
			if r, ok := s.recepten[rid]; ok {
				rc := r
				tw.Recept = &rc
			}
			out = append(out, tw)
		}
	}
	return out
}

// ---------- Order Writes (fast zero-reflection JSON + group commit) ----------

func (s *Store) SaveBestelling(b domain.Bestelling) (int64, error) {
	if b.ID == 0 {
		s.nextOrderID++
		b.ID = s.nextOrderID
	}
	payload := encodeBestellingSavedPayload(b)
	seq, err := s.ordersLog.AppendRawSeq(eventlog.RawEvent{
		Name:    "bestelling.saved",
		Via:     "api",
		By:      "server",
		Payload: payload,
	})
	if err != nil {
		return 0, err
	}
	s.putLiveOrder(b, true)
	if seq > s.ordersPubSeq {
		s.ordersPubSeq = seq
	}
	return b.ID, nil
}

func (s *Store) DeleteBestelling(id int64) error {
	payload := make([]byte, 0, 24)
	payload = append(payload, `{"id":`...)
	payload = strconv.AppendInt(payload, id, 10)
	payload = append(payload, '}')
	seq, err := s.ordersLog.AppendRawSeq(eventlog.RawEvent{
		Name:    "bestelling.removed",
		Via:     "api",
		By:      "server",
		Payload: payload,
	})
	if err != nil {
		return err
	}
	if slot, ok := s.orderSlotLookup(id); ok {
		prevRec := *s.orderAt(slot)
		if !prevRec.deleted() {
			s.addOrderToWeekOmzet(prevRec, -1)
			delete(s.routeJSONCache, prevRec.Day)
			s.ordersRev++
			s.klantOrdersRev[s.orderKlantID(slot, prevRec)]++
			s.bumpAllDayWatermarks(prevRec.Day)
		}
		s.markOrderDeleted(slot)
		s.setOrderSlot(id, 0)
	}
	if seq > s.ordersPubSeq {
		s.ordersPubSeq = seq
	}
	return nil
}

// ReplaceWeekBestellingen durably replaces one customer's week orders and returns the final rows.
func (s *Store) ReplaceWeekBestellingen(klantID int64, weekStart string, rows []domain.Bestelling, deletes []int64) ([]domain.Bestelling, error) {
	finalRows, payload := s.PrepareReplaceWeekBestellingen(klantID, weekStart, rows, deletes)
	seq, err := s.ordersLog.AppendRawSeq(eventlog.RawEvent{
		Name:    "bestellingen.week",
		Via:     "api",
		By:      "server",
		Payload: payload,
	})
	if err != nil {
		return nil, err
	}
	s.ApplyReplaceWeekBestellingenSeq(finalRows, deletes, seq)
	return finalRows, nil
}

func (s *Store) PrepareReplaceWeekBestellingen(klantID int64, weekStart string, rows []domain.Bestelling, deletes []int64) ([]domain.Bestelling, []byte) {
	finalRows := make([]domain.Bestelling, len(rows))
	for i, b := range rows {
		if b.ID == 0 {
			s.nextOrderID++
			b.ID = s.nextOrderID
		}
		finalRows[i] = b
	}
	payload := encodeWeekBestellingenPayload(klantID, weekStart, finalRows, deletes)
	return finalRows, payload
}

func (s *Store) AppendOrdersRaw(name string, payload []byte) error {
	_, err := s.AppendOrdersRawSeq(name, payload)
	return err
}

func (s *Store) AppendOrdersRawSeq(name string, payload []byte) (int64, error) {
	return s.ordersLog.AppendRawSeq(eventlog.RawEvent{
		Name:    name,
		Via:     "api",
		By:      "server",
		Payload: payload,
	})
}

func (s *Store) ApplyReplaceWeekBestellingen(finalRows []domain.Bestelling, deletes []int64) {
	s.ApplyReplaceWeekBestellingenSeq(finalRows, deletes, s.ordersLog.Seq())
}

func (s *Store) ApplyReplaceWeekBestellingenSeq(finalRows []domain.Bestelling, deletes []int64, seq int64) {
	for _, id := range deletes {
		if slot, ok := s.orderSlotLookup(id); ok {
			prevRec := *s.orderAt(slot)
			if !prevRec.deleted() {
				s.addOrderToWeekOmzet(prevRec, -1)
				delete(s.routeJSONCache, prevRec.Day)
				s.ordersRev++
				s.klantOrdersRev[s.orderKlantID(slot, prevRec)]++
				s.bumpAllDayWatermarks(prevRec.Day)
			}
			s.markOrderDeleted(slot)
			s.setOrderSlot(id, 0)
		}
	}
	for _, b := range finalRows {
		s.putLiveOrder(b, true)
	}
	if seq > s.ordersPubSeq {
		s.ordersPubSeq = seq
	}
}

// AcquireKlantWrite serializes concurrent SaveWeekbestellingen for the SAME customer
// while allowing different customers to group-commit their fsync in parallel!
func (s *Store) AcquireKlantWrite(klantID int64, barrier bool) {
	s.inFlightMu.Lock()
	defer s.inFlightMu.Unlock()
	if barrier {
		for s.inFlightWrites > 0 {
			s.inFlightCond.Wait()
		}
		s.inFlightBarrier = true
		s.inFlightWrites++
		return
	}
	for s.inFlightBarrier || s.inFlightKlant[klantID] {
		s.inFlightCond.Wait()
	}
	s.inFlightKlant[klantID] = true
	s.inFlightWrites++
}

func (s *Store) ReleaseKlantWrite(klantID int64, barrier bool) {
	s.inFlightMu.Lock()
	if barrier {
		s.inFlightBarrier = false
	} else {
		delete(s.inFlightKlant, klantID)
	}
	s.inFlightWrites--
	s.inFlightCond.Broadcast()
	s.inFlightMu.Unlock()
}

// WaitAllInFlightWrites ensures no lock-released group-commit write is still mid-fsync.
func (s *Store) WaitAllInFlightWrites() {
	s.inFlightMu.Lock()
	for s.inFlightWrites > 0 {
		s.inFlightCond.Wait()
	}
	s.inFlightMu.Unlock()
}

// ---------- Indexed Facturen Reads & Batched Writes ----------

func (s *Store) ListFacturen(alleenOpen bool) []domain.Factuur {
	var out []domain.Factuur
	if alleenOpen {
		out = make([]domain.Factuur, 0, len(s.openFactuurSlots))
		for _, slot := range s.openFactuurSlots {
			r := s.facturen[slot]
			if r.betaald() || !s.isActiveFactuurSlot(slot, r) {
				continue
			}
			out = append(out, s.decodeFactuur(slot, r))
		}
	} else {
		out = make([]domain.Factuur, 0, len(s.facturen))
		for slot := int32(0); int(slot) < len(s.facturen); slot++ {
			r := s.facturen[slot]
			if !s.isActiveFactuurSlot(slot, r) {
				continue
			}
			out = append(out, s.decodeFactuur(slot, r))
		}
	}
	sort.Slice(out, func(i, j int) bool {
		if !out[i].EndDate.Equal(out[j].EndDate) {
			return out[i].EndDate.After(out[j].EndDate)
		}
		return out[i].ID > out[j].ID
	})
	return out
}

// ListFacturenRange returns facturen with endDate in [van, tot], sorted by (EndDate ASC, ID ASC).
func (s *Store) ListFacturenRange(van, tot string, alleenOpen bool) []domain.Factuur {
	vanDay := parseBoundDay(van)
	totDay := parseBoundDay(tot)

	var out []domain.Factuur
	appendIfMatch := func(slot int32) {
		r := s.facturen[slot]
		if alleenOpen && r.betaald() {
			return
		}
		if !s.isActiveFactuurSlot(slot, r) {
			return
		}
		if vanDay != noDay && r.EndDay < vanDay {
			return
		}
		if totDay != noDay && r.EndDay > totDay {
			return
		}
		out = append(out, s.decodeFactuur(slot, r))
	}

	if alleenOpen {
		out = make([]domain.Factuur, 0, len(s.openFactuurSlots))
		for _, slot := range s.openFactuurSlots {
			appendIfMatch(slot)
		}
	} else if len(s.facEndDayOffsets) > 1 && vanDay != noDay && totDay != noDay {
		out = make([]domain.Factuur, 0, 256)
		sd := vanDay - s.facEndDayBase
		if sd < 0 {
			sd = 0
		}
		ed := totDay - s.facEndDayBase
		maxD := int32(len(s.facEndDayOffsets) - 2)
		if ed > maxD {
			ed = maxD
		}
		for d := sd; d <= ed; d++ {
			lo, hi := s.facEndDayOffsets[d], s.facEndDayOffsets[d+1]
			for i := lo; i < hi; i++ {
				appendIfMatch(s.facEndDaySlots[i])
			}
		}
		if len(s.liveFacByEndDay) > 0 {
			for day := vanDay; day <= totDay; day++ {
				for _, slot := range s.liveFacByEndDay[day] {
					appendIfMatch(slot)
				}
			}
		}
		for _, slot := range s.overflowFacturen {
			appendIfMatch(slot)
		}
	} else {
		out = make([]domain.Factuur, 0, len(s.facturen))
		for slot := int32(0); int(slot) < len(s.facturen); slot++ {
			appendIfMatch(slot)
		}
	}
	sort.Slice(out, func(i, j int) bool {
		if !out[i].EndDate.Equal(out[j].EndDate) {
			return out[i].EndDate.Before(out[j].EndDate)
		}
		return out[i].ID < out[j].ID
	})
	return out
}

func (s *Store) GetFactuur(id int64) (domain.Factuur, error) {
	slot, ok := s.facSlotLookup(id)
	if !ok {
		return domain.Factuur{}, ErrNotFound
	}
	return s.decodeFactuur(slot, s.facturen[slot]), nil
}

func (s *Store) HeeftFactuurVoorDays(klantID int64, startDay, endDay int32) bool {
	if klantID >= 0 && int(klantID)+1 < len(s.facKlantOffsets) {
		lo := int(s.facKlantOffsets[klantID])
		hi := int(s.facKlantOffsets[klantID+1])
		if hi > lo {
			sl := s.facKlantSlots[lo:hi]
			idx := sort.Search(len(sl), func(i int) bool {
				return s.facturen[sl[i]].StartDay >= startDay
			})
			for i := idx; i < len(sl); i++ {
				r := s.facturen[sl[i]]
				if r.StartDay > startDay {
					break
				}
				if r.EndDay == endDay && s.isActiveFactuurSlot(sl[i], r) {
					return true
				}
			}
		}
	}
	if klantID >= 0 && klantID <= math.MaxInt32 {
		for _, slot := range s.liveFacByKlant[int32(klantID)] {
			r := s.facturen[slot]
			if r.StartDay == startDay && r.EndDay == endDay && s.isActiveFactuurSlot(slot, r) {
				return true
			}
		}
	}
	for _, slot := range s.overflowFacturen {
		r := s.facturen[slot]
		if !s.isActiveFactuurSlot(slot, r) {
			continue
		}
		if s.facOverflowExt[slot].klantID == klantID && r.StartDay == startDay && r.EndDay == endDay {
			return true
		}
	}
	return false
}

func (s *Store) HeeftFactuurVoor(klantID int64, start, end string) bool {
	sd := parseBoundDay(start)
	ed := parseBoundDay(end)
	if sd == noDay || ed == noDay {
		return false
	}
	return s.HeeftFactuurVoorDays(klantID, sd, ed)
}

func (s *Store) DatumGefactureerdDay(klantID int64, day int32) bool {
	if day == noDay {
		return false
	}
	if klantID >= 0 && int(klantID)+1 < len(s.facKlantOffsets) {
		lo := int(s.facKlantOffsets[klantID])
		hi := int(s.facKlantOffsets[klantID+1])
		if hi > lo {
			sl := s.facKlantSlots[lo:hi]
			// Find first index with StartDay > day, then scan backwards while maxEnd >= day.
			idx := sort.Search(len(sl), func(i int) bool {
				return s.facturen[sl[i]].StartDay > day
			}) - 1
			for i := idx; i >= 0; i-- {
				if s.facKlantMaxEnd[lo+i] < day {
					break
				}
				r := s.facturen[sl[i]]
				if r.EndDay >= day && s.isActiveFactuurSlot(sl[i], r) {
					return true
				}
			}
		}
	}
	if klantID >= 0 && klantID <= math.MaxInt32 {
		for _, slot := range s.liveFacByKlant[int32(klantID)] {
			r := s.facturen[slot]
			if day >= r.StartDay && day <= r.EndDay && s.isActiveFactuurSlot(slot, r) {
				return true
			}
		}
	}
	for _, slot := range s.overflowFacturen {
		r := s.facturen[slot]
		if !s.isActiveFactuurSlot(slot, r) {
			continue
		}
		if s.facOverflowExt[slot].klantID == klantID && day >= r.StartDay && day <= r.EndDay {
			return true
		}
	}
	return false
}

func (s *Store) DatumGefactureerd(klantID int64, datum string) bool {
	d := parseBoundDay(datum)
	return s.DatumGefactureerdDay(klantID, d)
}

func (s *Store) BestellingGefactureerd(id int64) bool {
	slot, ok := s.orderSlotLookup(id)
	if !ok {
		return false
	}
	r := *s.orderAt(slot)
	if r.deleted() {
		return false
	}
	return s.DatumGefactureerdDay(s.orderKlantID(slot, r), r.Day)
}

func (s *Store) InsertFactuur(f domain.Factuur) (int64, error) {
	ids, err := s.InsertFacturen([]domain.Factuur{f})
	if err != nil {
		return 0, err
	}
	return ids[0], nil
}

// InsertFacturen atomically appends a batch of invoices to sub/facturen/events.jsonl
// with a SINGLE write + fsync call!
func (s *Store) InsertFacturen(fs []domain.Factuur) ([]int64, error) {
	if len(fs) == 0 {
		return nil, nil
	}
	nextID := s.nextFactuurID
	ids := make([]int64, len(fs))
	raws := make([]eventlog.RawEvent, len(fs))
	final := make([]domain.Factuur, len(fs))
	for i, f := range fs {
		if f.ID == 0 {
			nextID++
			f.ID = nextID
		} else if f.ID > nextID {
			nextID = f.ID
		}
		ids[i] = f.ID
		final[i] = f
		raws[i] = eventlog.RawEvent{
			Name:    "factuur.made",
			Via:     "api",
			By:      "server",
			Payload: encodeFactuurMadePayload(f),
		}
	}
	if err := s.facturenLog.AppendRaw(raws...); err != nil {
		return nil, err
	}
	for _, f := range final {
		s.putLiveFactuur(f)
	}
	s.refreshOpenFacturenCache()
	s.facturenRev++
	return ids, nil
}

func (s *Store) MarkeerFactuurBetaald(id int64, methode string, datum time.Time) error {
	slot, ok := s.facSlotLookup(id)
	if !ok {
		return ErrNotFound
	}
	dStr := formatDay(timeToDay(datum))
	payload := make([]byte, 0, 64)
	payload = append(payload, `{"id":`...)
	payload = strconv.AppendInt(payload, id, 10)
	payload = append(payload, `,"methode":`...)
	payload = appendJSONStr(payload, methode)
	payload = append(payload, `,"datum":"`...)
	payload = append(payload, dStr...)
	payload = append(payload, `"}`...)
	err := s.facturenLog.AppendRaw(eventlog.RawEvent{
		Name:    "factuur.paid",
		Via:     "api",
		By:      "server",
		Payload: payload,
	})
	if err != nil {
		return err
	}
	r := &s.facturen[slot]
	r.Flags |= facFlagBetaald
	r.MethodeIdx = s.internMethode(methode)
	r.BetaalDay = timeToDay(datum)
	s.refreshOpenFacturenCache()
	s.facturenRev++
	return nil
}

// containsASCIILike implements ASCII case-insensitive substring matching.
func containsASCIILike(haystack, needle string) bool {
	if len(needle) == 0 {
		return true
	}
	if len(needle) > len(haystack) {
		return false
	}
	for i := 0; i+len(needle) <= len(haystack); i++ {
		ok := true
		for j := 0; j < len(needle); j++ {
			a, b := haystack[i+j], needle[j]
			if a >= 'A' && a <= 'Z' {
				a += 32
			}
			if b >= 'A' && b <= 'Z' {
				b += 32
			}
			if a != b {
				ok = false
				break
			}
		}
		if ok {
			return true
		}
	}
	return false
}
