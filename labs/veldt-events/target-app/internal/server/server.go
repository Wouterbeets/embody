package server

import (
	"bytes"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"net/http"
	"net/url"
	"os"
	"strconv"
	"strings"
	"sync"

	"veldt-events/internal/domain"
	"veldt-events/internal/service"
	"veldt-events/internal/store"
	"veldt-events/internal/xlsx"
)

const (
	sessionCookieName = "veldt_session"
	maxJSONBody       = 2 << 20
	xlsxContentType   = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
)

type Server struct {
	st    *store.Store
	svc   *service.Service
	mux   *http.ServeMux
	cache *responseCache
}

func New(st *store.Store) *Server {
	s := &Server{
		st:    st,
		svc:   service.New(st),
		mux:   http.NewServeMux(),
		cache: newResponseCache(),
	}
	s.mux.HandleFunc("GET /healthz", s.handleHealthz)
	s.mux.HandleFunc("POST /login", s.handleLogin)
	s.mux.HandleFunc("POST /logout", s.handleLogout)
	s.mux.HandleFunc("POST /api/v1/operations/", s.handleOperation)
	return s
}

func (s *Server) ServeHTTP(w http.ResponseWriter, r *http.Request) {
	s.mux.ServeHTTP(w, r)
}

func (s *Server) handleHealthz(w http.ResponseWriter, _ *http.Request) {
	w.Header().Set("Content-Type", "text/plain; charset=utf-8")
	w.WriteHeader(http.StatusOK)
	_, _ = w.Write([]byte("ok"))
}

func (s *Server) handleLogin(w http.ResponseWriter, r *http.Request) {
	if !originHostMatches(r, "Origin") {
		writeError(w, http.StatusForbidden, "forbidden", "origin mismatch")
		return
	}
	if err := r.ParseForm(); err != nil {
		writeError(w, http.StatusBadRequest, "bad_request", "invalid form")
		return
	}
	username := strings.TrimSpace(r.FormValue("username"))
	password := r.FormValue("password")

	s.st.Mu.RLock()
	u, err := s.st.Authenticate(username, password)
	s.st.Mu.RUnlock()
	if err != nil {
		http.Redirect(w, r, "/login?error=1", http.StatusSeeOther)
		return
	}

	s.st.Mu.Lock()
	token, err := s.st.CreateSession(u)
	s.st.Mu.Unlock()
	if err != nil {
		writeError(w, http.StatusInternalServerError, "internal", err.Error())
		return
	}

	http.SetCookie(w, &http.Cookie{
		Name:     sessionCookieName,
		Value:    token,
		Path:     "/",
		HttpOnly: true,
		SameSite: http.SameSiteLaxMode,
		Secure:   os.Getenv("VELDT_INSECURE_COOKIES") != "1" && r.TLS != nil,
	})
	http.Redirect(w, r, "/", http.StatusSeeOther)
}

func (s *Server) handleLogout(w http.ResponseWriter, r *http.Request) {
	if !sameOriginCheck(r) {
		writeError(w, http.StatusForbidden, "forbidden", "origin mismatch")
		return
	}
	if c, err := r.Cookie(sessionCookieName); err == nil && c.Value != "" {
		s.st.Mu.Lock()
		_ = s.st.EndSession(c.Value)
		s.st.Mu.Unlock()
	}
	http.SetCookie(w, &http.Cookie{
		Name:     sessionCookieName,
		Value:    "",
		Path:     "/",
		MaxAge:   -1,
		HttpOnly: true,
	})
	http.Redirect(w, r, "/login", http.StatusSeeOther)
}

func (s *Server) handleOperation(w http.ResponseWriter, r *http.Request) {
	op := strings.TrimPrefix(r.URL.Path, "/api/v1/operations/")
	if op == "" || strings.Contains(op, "/") {
		writeError(w, http.StatusNotFound, "not_found", "unknown operation")
		return
	}

	if r.Header.Get("X-Veldt-Request") != "1" {
		writeError(w, http.StatusForbidden, "forbidden", "missing X-Veldt-Request header")
		return
	}
	if !sameOriginCheck(r) {
		writeError(w, http.StatusForbidden, "forbidden", "origin mismatch")
		return
	}

	cookie, err := r.Cookie(sessionCookieName)
	if err != nil || cookie.Value == "" {
		writeError(w, http.StatusUnauthorized, "unauthorized", "login required")
		return
	}

	body, err := io.ReadAll(io.LimitReader(r.Body, maxJSONBody+1))
	if err != nil {
		writeError(w, http.StatusBadRequest, "bad_request", "failed reading request body")
		return
	}
	if len(body) > maxJSONBody {
		writeError(w, http.StatusRequestEntityTooLarge, "too_large", "request body too large")
		return
	}
	body = bytes.TrimSpace(body)
	if len(body) == 0 {
		body = []byte("{}")
	}

	ifMatchVals, hasIfMatch := r.Header["If-Match"]

	switch op {
	case "ListProducttypen", "ListKlanten", "GetKlant", "ListOudeKlanten",
		"ListBestellingen", "GetWeekbestellingen", "GetWeekstatistiek",
		"KookLijst", "RouteLijst", "ListFacturen":
		s.handleReadJSON(w, op, cookie.Value, body, ifMatchVals, hasIfMatch)
		return
	case "ExportFacturenExcel":
		s.handleExportXLSX(w, cookie.Value, body, ifMatchVals, hasIfMatch)
		return
	case "SaveWeekbestellingen":
		s.handleSaveWeekbestellingen(w, cookie.Value, body, ifMatchVals, hasIfMatch)
		return
	case "SaveKlant", "SaveBestelling", "DeleteBestelling",
		"GenereerFacturenVoorDatum", "MarkeerFactuurBetaald":
		s.handleWriteJSON(w, op, cookie.Value, body, ifMatchVals, hasIfMatch)
		return
	default:
		s.st.Mu.RLock()
		_, ok := s.st.LookupSession(cookie.Value)
		currentRev := s.st.GlobalRev()
		s.st.Mu.RUnlock()
		if !ok {
			writeError(w, http.StatusUnauthorized, "unauthorized", "invalid session")
			return
		}
		if hasIfMatch && !etagMatches(ifMatchVals, currentRev) {
			w.Header().Set("ETag", formatETag(currentRev))
			writeError(w, http.StatusConflict, "conflict", "conflict")
			return
		}
		w.Header().Set("ETag", formatETag(currentRev))
		writeError(w, http.StatusNotFound, "not_found", fmt.Sprintf("%s: %s", errUnknownOp.Error(), op))
	}
}

type parsedReadArgs struct {
	alleenActief bool
	alleenOpen   bool
	zoek         string
	id           int64
	oudeFilter   domain.OudeKlantFilter
	van          string
	tot          string
	klantID      int64
	refDatum     string
	datum        string
	modus        string
}

func decodeReadArgs(op string, raw []byte) (parsedReadArgs, error) {
	var a parsedReadArgs
	switch op {
	case "ListProducttypen":
		var x struct {
			AlleenActief bool `json:"alleenActief"`
		}
		if err := decode(raw, &x); err != nil {
			return a, err
		}
		a.alleenActief = x.AlleenActief
	case "ListKlanten":
		var x struct {
			Zoek         string `json:"zoek"`
			AlleenActief bool   `json:"alleenActief"`
		}
		if err := decode(raw, &x); err != nil {
			return a, err
		}
		a.zoek = x.Zoek
		a.alleenActief = x.AlleenActief
	case "GetKlant":
		var x struct {
			ID int64 `json:"id"`
		}
		if err := decode(raw, &x); err != nil {
			return a, err
		}
		a.id = x.ID
	case "ListOudeKlanten":
		var x struct {
			F domain.OudeKlantFilter `json:"f"`
		}
		if err := decode(raw, &x); err != nil {
			return a, err
		}
		a.oudeFilter = x.F
	case "ListBestellingen":
		var x struct {
			Van     string `json:"van"`
			Tot     string `json:"tot"`
			KlantID int64  `json:"klantID"`
		}
		if err := decode(raw, &x); err != nil {
			return a, err
		}
		a.van = x.Van
		a.tot = x.Tot
		a.klantID = x.KlantID
	case "GetWeekbestellingen":
		var x struct {
			RefDatum string `json:"refDatum"`
			KlantID  int64  `json:"klantID"`
		}
		if err := decode(raw, &x); err != nil {
			return a, err
		}
		a.refDatum = x.RefDatum
		a.klantID = x.KlantID
	case "GetWeekstatistiek":
		var x struct {
			RefDatum string `json:"refDatum"`
		}
		if err := decode(raw, &x); err != nil {
			return a, err
		}
		a.refDatum = x.RefDatum
	case "KookLijst":
		var x struct {
			Datum string `json:"datum"`
			Modus string `json:"modus"`
		}
		if err := decode(raw, &x); err != nil {
			return a, err
		}
		a.datum = x.Datum
		a.modus = x.Modus
	case "RouteLijst":
		var x struct {
			Datum string `json:"datum"`
		}
		if err := decode(raw, &x); err != nil {
			return a, err
		}
		a.datum = x.Datum
	case "ListFacturen":
		var x struct {
			AlleenOpen bool `json:"alleenOpen"`
		}
		if err := decode(raw, &x); err != nil {
			return a, err
		}
		a.alleenOpen = x.AlleenOpen
	}
	return a, nil
}

func (s *Server) computeDeps(op string, a parsedReadArgs) (depStamp, bool) {
	switch op {
	case "ListProducttypen":
		return makeDep1(s.st.DimRev()), true
	case "ListKlanten", "GetKlant":
		return makeDep1(s.st.KlantRev()), true
	case "ListOudeKlanten":
		return makeDep1(s.st.ArchiveRev()), true
	case "ListFacturen":
		return makeDep1(s.st.FacturenRev()), true
	case "RouteLijst":
		dimRev, rRev, ok := s.st.RouteDayDeps(a.datum)
		if !ok {
			return depStamp{}, false
		}
		return makeDep2(dimRev, rRev), true
	case "KookLijst":
		if strings.ToLower(strings.TrimSpace(a.modus)) == "week" {
			var d depStamp
			d.n = 10
			if !s.st.KookWeekDeps(a.datum, d.v[:10]) {
				return depStamp{}, false
			}
			return d, true
		}
		dimRev, menuRev, wmRev, dayRev, ok := s.st.KookDayDeps(a.datum)
		if !ok {
			return depStamp{}, false
		}
		return makeDep4(dimRev, menuRev, wmRev, dayRev), true
	case "GetWeekstatistiek":
		var d depStamp
		d.n = 18
		if !s.st.WeekstatDeps(a.refDatum, d.v[:18]) {
			return depStamp{}, false
		}
		return d, true
	case "GetWeekbestellingen":
		if a.klantID <= 0 {
			return depStamp{}, false
		}
		return makeDep1(s.st.KlantOrdersRev(a.klantID)), true
	case "ListBestellingen":
		if a.klantID > 0 {
			return makeDep1(s.st.KlantOrdersRev(a.klantID)), true
		}
		return makeDep1(s.st.OrdersRev()), true
	default:
		return depStamp{}, false
	}
}

func (s *Server) runRead(op string, a parsedReadArgs) (data any, raw []byte, err error) {
	switch op {
	case "ListProducttypen":
		data, err = s.svc.ListProducttypen(a.alleenActief)
		return data, nil, err
	case "ListKlanten":
		return nil, s.st.AppendKlantenJSON(make([]byte, 0, 32768), a.zoek, a.alleenActief), nil
	case "GetKlant":
		data, err = s.svc.GetKlant(a.id)
		return data, nil, err
	case "ListOudeKlanten":
		data, err = s.svc.ListOudeKlanten(a.oudeFilter)
		return data, nil, err
	case "ListBestellingen":
		data, err = s.svc.ListBestellingen(a.van, a.tot, a.klantID)
		return data, nil, err
	case "GetWeekbestellingen":
		data, err = s.svc.GetWeekbestellingen(a.refDatum, a.klantID)
		return data, nil, err
	case "GetWeekstatistiek":
		data, err = s.svc.GetWeekstatistiek(a.refDatum)
		return data, nil, err
	case "KookLijst":
		data, _, err = s.svc.KookLijst(a.datum, a.modus)
		return data, nil, err
	case "RouteLijst":
		d, derr := domain.ParseDatum(a.datum)
		if derr != nil {
			return nil, nil, fmt.Errorf("ongeldige datum: %w", derr)
		}
		return nil, s.st.BuildRouteLijstJSON(d), nil
	case "ListFacturen":
		if a.alleenOpen {
			return nil, s.st.OpenFacturenJSON(), nil
		}
		data, err = s.svc.ListFacturen(false)
		return data, nil, err
	default:
		return nil, nil, fmt.Errorf("%w: %s", errUnknownOp, op)
	}
}

func (s *Server) handleReadJSON(w http.ResponseWriter, op, sessionToken string, body []byte, ifMatchVals []string, hasIfMatch bool) {
	// Pre-decode request payload completely outside RLock.
	args, decErr := decodeReadArgs(op, body)

	s.st.Mu.RLock()
	if _, ok := s.st.LookupSession(sessionToken); !ok {
		s.st.Mu.RUnlock()
		writeError(w, http.StatusUnauthorized, "unauthorized", "invalid session")
		return
	}
	currentRev := s.st.GlobalRev()
	if hasIfMatch && !etagMatches(ifMatchVals, currentRev) {
		s.st.Mu.RUnlock()
		w.Header().Set("ETag", formatETag(currentRev))
		writeError(w, http.StatusConflict, "conflict", "conflict")
		return
	}
	if decErr != nil {
		s.st.Mu.RUnlock()
		w.Header().Set("ETag", formatETag(currentRev))
		writeError(w, http.StatusBadRequest, "bad_request", decErr.Error())
		return
	}

	ck := cacheKey{op: op, args: string(body)}
	deps, cacheable := s.computeDeps(op, args)

	// Fast cache hit path: release RLock before any socket write.
	if cacheable {
		if payload, ok := s.cache.get(ck, deps); ok {
			s.st.Mu.RUnlock()
			writeRawJSON(w, currentRev, payload)
			return
		}
		fk := flightKey{op: op, args: ck.args, deps: deps}
		fl, leader := s.cache.beginFlight(fk)
		if !leader {
			s.st.Mu.RUnlock()
			<-fl.done
			if fl.err != nil {
				w.Header().Set("ETag", formatETag(currentRev))
				writeOpError(w, fl.err)
				return
			}
			writeRawJSON(w, currentRev, fl.payload)
			return
		}
		var (
			resPayload []byte
			resErr     error
		)
		defer func() {
			s.cache.endFlight(fk, fl, resPayload, resErr)
		}()

		data, raw, opErr := s.runRead(op, args)
		// Early unlock: marshal JSON and write response completely lock-free.
		s.st.Mu.RUnlock()

		if opErr != nil {
			resErr = opErr
			w.Header().Set("ETag", formatETag(currentRev))
			writeOpError(w, opErr)
			return
		}
		encoded := raw
		if encoded == nil {
			var merr error
			encoded, merr = marshalDataEnvelope(data)
			if merr != nil {
				resErr = merr
				w.Header().Set("ETag", formatETag(currentRev))
				writeError(w, http.StatusInternalServerError, "internal", merr.Error())
				return
			}
		}
		resPayload = encoded
		s.cache.set(ck, deps, encoded)
		writeRawJSON(w, currentRev, encoded)
		return
	}

	// Non-cacheable read (e.g., invalid date or unkeyed args).
	data, raw, opErr := s.runRead(op, args)
	s.st.Mu.RUnlock()

	if opErr != nil {
		w.Header().Set("ETag", formatETag(currentRev))
		writeOpError(w, opErr)
		return
	}
	encoded := raw
	if encoded == nil {
		var merr error
		encoded, merr = marshalDataEnvelope(data)
		if merr != nil {
			w.Header().Set("ETag", formatETag(currentRev))
			writeError(w, http.StatusInternalServerError, "internal", merr.Error())
			return
		}
	}
	writeRawJSON(w, currentRev, encoded)
}

func (s *Server) handleExportXLSX(w http.ResponseWriter, sessionToken string, body []byte, ifMatchVals []string, hasIfMatch bool) {
	var x struct {
		Van        string `json:"van"`
		Tot        string `json:"tot"`
		AlleenOpen bool   `json:"alleenOpen"`
	}
	decErr := decode(body, &x)

	s.st.Mu.RLock()
	if _, ok := s.st.LookupSession(sessionToken); !ok {
		s.st.Mu.RUnlock()
		writeError(w, http.StatusUnauthorized, "unauthorized", "invalid session")
		return
	}
	currentRev := s.st.GlobalRev()
	if hasIfMatch && !etagMatches(ifMatchVals, currentRev) {
		s.st.Mu.RUnlock()
		w.Header().Set("ETag", formatETag(currentRev))
		writeError(w, http.StatusConflict, "conflict", "conflict")
		return
	}
	if decErr != nil {
		s.st.Mu.RUnlock()
		w.Header().Set("ETag", formatETag(currentRev))
		writeError(w, http.StatusBadRequest, "bad_request", decErr.Error())
		return
	}
	rijen, opErr := s.svc.PrepareExportFacturenExcel(x.Van, x.Tot, x.AlleenOpen)
	// Release read lock BEFORE XML building and DEFLATE compression.
	s.st.Mu.RUnlock()

	w.Header().Set("ETag", formatETag(currentRev))
	if opErr != nil {
		writeOpError(w, opErr)
		return
	}
	bin, err := xlsx.ExportFacturen(rijen, x.Van, x.Tot, x.AlleenOpen)
	if err != nil {
		writeOpError(w, err)
		return
	}
	name := "facturen.xlsx"
	if x.Van != "" || x.Tot != "" {
		van, tot := x.Van, x.Tot
		if van == "" {
			van = "x"
		}
		if tot == "" {
			tot = "x"
		}
		name = "facturen-" + strings.NewReplacer("/", "-", "\\", "-").Replace(van) + "-" + strings.NewReplacer("/", "-", "\\", "-").Replace(tot) + ".xlsx"
	}
	w.Header().Set("Content-Type", xlsxContentType)
	w.Header().Set("Content-Disposition", fmt.Sprintf(`attachment; filename="%s"`, name))
	w.Header().Set("Content-Length", strconv.Itoa(len(bin)))
	w.WriteHeader(http.StatusOK)
	_, _ = w.Write(bin)
}

func (s *Server) handleSaveWeekbestellingen(w http.ResponseWriter, sessionToken string, body []byte, ifMatchVals []string, hasIfMatch bool) {
	var x struct {
		In service.WeekbestellingenInvoer `json:"in"`
	}
	if err := decode(body, &x); err != nil {
		s.st.Mu.RLock()
		_, ok := s.st.LookupSession(sessionToken)
		newETag := formatETag(s.st.GlobalRev())
		s.st.Mu.RUnlock()
		if !ok {
			writeError(w, http.StatusUnauthorized, "unauthorized", "invalid session")
			return
		}
		w.Header().Set("ETag", newETag)
		writeError(w, http.StatusBadRequest, "bad_request", err.Error())
		return
	}

	// Lock order is strictly: inFlightMu -> Store.Mu -> eventlog.gcMu.
	// Concurrent SaveWeekbestellingen for different customers release Store.Mu
	// while waiting on durable group-commit fdatasync.
	s.st.AcquireKlantWrite(x.In.KlantID, hasIfMatch)
	defer s.st.ReleaseKlantWrite(x.In.KlantID, hasIfMatch)

	s.st.Mu.Lock()
	if _, ok := s.st.LookupSession(sessionToken); !ok {
		s.st.Mu.Unlock()
		writeError(w, http.StatusUnauthorized, "unauthorized", "invalid session")
		return
	}
	currentRev := s.st.GlobalRev()
	if hasIfMatch && !etagMatches(ifMatchVals, currentRev) {
		s.st.Mu.Unlock()
		w.Header().Set("ETag", formatETag(currentRev))
		writeError(w, http.StatusConflict, "conflict", "conflict")
		return
	}
	prep, prepErr := s.svc.PrepareWeekbestellingen(x.In)
	if prepErr != nil {
		newRev := s.st.GlobalRev()
		s.st.Mu.Unlock()
		w.Header().Set("ETag", formatETag(newRev))
		writeOpError(w, prepErr)
		return
	}
	s.st.Mu.Unlock()

	// Durable group-commit append + fdatasync without holding Store.Mu.
	seq, appendErr := s.st.AppendOrdersRawSeq("bestellingen.week", prep.Payload)

	s.st.Mu.Lock()
	if appendErr == nil {
		s.st.ApplyReplaceWeekBestellingenSeq(prep.FinalRows, prep.Deletes, seq)
	}
	newRev := s.st.GlobalRev()
	s.st.Mu.Unlock()

	w.Header().Set("ETag", formatETag(newRev))
	if appendErr != nil {
		writeOpError(w, appendErr)
		return
	}
	res := service.WeekbestellingenResult{
		WeekStart: prep.WeekStart,
		Revision:  service.RevisionBestellingen(prep.FinalRows),
	}
	encoded, merr := marshalDataEnvelope(res)
	if merr != nil {
		writeError(w, http.StatusInternalServerError, "internal", merr.Error())
		return
	}
	writeRawJSON(w, newRev, encoded)
}

func (s *Server) handleWriteJSON(w http.ResponseWriter, op, sessionToken string, body []byte, ifMatchVals []string, hasIfMatch bool) {
	// Pre-decode request payload outside the write lock.
	var (
		saveKlant struct{ K domain.Klant `json:"k"` }
		saveBest  struct{ In service.BestellingInvoer `json:"in"` }
		delBest   struct{ ID int64 `json:"id"` }
		genFact   struct{ RefDatum string `json:"refDatum"` }
		payFact   struct {
			ID      int64  `json:"id"`
			Methode string `json:"methode"`
			Datum   string `json:"datum"`
		}
		decErr error
	)
	switch op {
	case "SaveKlant":
		decErr = decode(body, &saveKlant)
	case "SaveBestelling":
		decErr = decode(body, &saveBest)
	case "DeleteBestelling":
		decErr = decode(body, &delBest)
	case "GenereerFacturenVoorDatum":
		decErr = decode(body, &genFact)
	case "MarkeerFactuurBetaald":
		decErr = decode(body, &payFact)
	}

	s.st.AcquireKlantWrite(0, true)
	defer s.st.ReleaseKlantWrite(0, true)

	s.st.Mu.Lock()
	if _, ok := s.st.LookupSession(sessionToken); !ok {
		s.st.Mu.Unlock()
		writeError(w, http.StatusUnauthorized, "unauthorized", "invalid session")
		return
	}
	currentRev := s.st.GlobalRev()
	if hasIfMatch && !etagMatches(ifMatchVals, currentRev) {
		s.st.Mu.Unlock()
		w.Header().Set("ETag", formatETag(currentRev))
		writeError(w, http.StatusConflict, "conflict", "conflict")
		return
	}
	if decErr != nil {
		s.st.Mu.Unlock()
		w.Header().Set("ETag", formatETag(currentRev))
		writeError(w, http.StatusBadRequest, "bad_request", decErr.Error())
		return
	}

	var (
		data  any
		opErr error
	)
	switch op {
	case "SaveKlant":
		data, opErr = s.svc.SaveKlant(saveKlant.K)
	case "SaveBestelling":
		data, opErr = s.svc.SaveBestelling(saveBest.In)
	case "DeleteBestelling":
		opErr = s.svc.DeleteBestelling(delBest.ID)
	case "GenereerFacturenVoorDatum":
		data, opErr = s.svc.GenereerFacturenVoorDatum(genFact.RefDatum)
	case "MarkeerFactuurBetaald":
		opErr = s.svc.MarkeerFactuurBetaald(payFact.ID, payFact.Methode, payFact.Datum)
	}
	newRev := s.st.GlobalRev()
	// Release write lock before JSON marshaling and socket write.
	s.st.Mu.Unlock()

	w.Header().Set("ETag", formatETag(newRev))
	if opErr != nil {
		writeOpError(w, opErr)
		return
	}
	encoded, merr := marshalDataEnvelope(data)
	if merr != nil {
		writeError(w, http.StatusInternalServerError, "internal", merr.Error())
		return
	}
	writeRawJSON(w, newRev, encoded)
}

var errUnknownOp = errors.New("unknown operation")

func decode(raw []byte, dst any) error {
	dec := json.NewDecoder(bytes.NewReader(raw))
	if err := dec.Decode(dst); err != nil && !errors.Is(err, io.EOF) {
		return err
	}
	return nil
}

func sameOriginCheck(r *http.Request) bool {
	return originHostMatches(r, "Origin") && originHostMatches(r, "Referer")
}

func originHostMatches(r *http.Request, header string) bool {
	val := strings.TrimSpace(r.Header.Get(header))
	if val == "" {
		return true
	}
	u, err := url.Parse(val)
	if err != nil || u.Host == "" {
		return false
	}
	return strings.EqualFold(u.Host, r.Host)
}

func formatETag(rev int64) string {
	var buf [24]byte
	buf[0] = '"'
	b := strconv.AppendInt(buf[:1], rev, 10)
	b = append(b, '"')
	return string(b)
}

func etagMatches(headerValues []string, currentRev int64) bool {
	cur := strconv.FormatInt(currentRev, 10)
	for _, hv := range headerValues {
		for _, part := range strings.Split(hv, ",") {
			tok := strings.TrimSpace(part)
			if tok == "*" {
				return true
			}
			tok = strings.TrimPrefix(tok, "W/")
			tok = strings.Trim(tok, `"`)
			if tok == cur {
				return true
			}
		}
	}
	return false
}

var jsonBufPool = sync.Pool{
	New: func() any {
		return bytes.NewBuffer(make([]byte, 0, 4096))
	},
}

func marshalDataEnvelope(data any) ([]byte, error) {
	buf := jsonBufPool.Get().(*bytes.Buffer)
	buf.Reset()
	buf.WriteString(`{"data":`)
	err := json.NewEncoder(buf).Encode(data)
	if err != nil {
		jsonBufPool.Put(buf)
		return nil, err
	}
	b := buf.Bytes()
	// json.Encoder.Encode appends '\n'; replace it with "}\n"
	out := make([]byte, len(b)+1)
	copy(out, b)
	if len(b) > 0 && b[len(b)-1] == '\n' {
		out[len(b)-1] = '}'
		out[len(b)] = '\n'
	} else {
		out[len(b)] = '}'
	}
	if buf.Cap() <= 1<<20 {
		jsonBufPool.Put(buf)
	}
	return out, nil
}

func writeRawJSON(w http.ResponseWriter, rev int64, payload []byte) {
	h := w.Header()
	h.Set("ETag", formatETag(rev))
	h.Set("Content-Type", "application/json; charset=utf-8")
	h.Set("Content-Length", strconv.Itoa(len(payload)))
	w.WriteHeader(http.StatusOK)
	_, _ = w.Write(payload)
}

func writeOpError(w http.ResponseWriter, opErr error) {
	status := http.StatusBadRequest
	code := "bad_request"
	if errors.Is(opErr, store.ErrNotFound) || errors.Is(opErr, errUnknownOp) {
		status = http.StatusNotFound
		code = "not_found"
	}
	writeError(w, status, code, opErr.Error())
}

func writeJSON(w http.ResponseWriter, status int, payload any) {
	buf := jsonBufPool.Get().(*bytes.Buffer)
	buf.Reset()
	err := json.NewEncoder(buf).Encode(payload)
	if err != nil {
		jsonBufPool.Put(buf)
		http.Error(w, "json encode error", http.StatusInternalServerError)
		return
	}
	w.Header().Set("Content-Type", "application/json; charset=utf-8")
	w.Header().Set("Content-Length", strconv.Itoa(buf.Len()))
	w.WriteHeader(status)
	_, _ = w.Write(buf.Bytes())
	if buf.Cap() <= 1<<20 {
		jsonBufPool.Put(buf)
	}
}

func writeError(w http.ResponseWriter, status int, code, message string) {
	writeJSON(w, status, map[string]any{
		"error": map[string]string{
			"code":    code,
			"message": message,
		},
	})
}
