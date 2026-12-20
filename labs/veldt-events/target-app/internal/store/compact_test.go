package store

import (
	"encoding/json"
	"math"
	"path/filepath"
	"testing"
	"time"
	"unsafe"

	"veldt-events/internal/domain"
	"veldt-events/internal/eventlog"
)

func TestCompactStructSizes(t *testing.T) {
	if sz := unsafe.Sizeof(OrderRec{}); sz != 24 {
		t.Fatalf("expected OrderRec size 24, got %d", sz)
	}
	if sz := unsafe.Sizeof(FactuurRec{}); sz != 36 {
		t.Fatalf("expected FactuurRec size 36, got %d", sz)
	}
}

func TestDateArithmeticParity(t *testing.T) {
	dates := []string{
		"1970-01-01", "1970-01-04", "1970-01-05",
		"1999-12-31", "2000-01-01", "2000-02-29",
		"2017-01-02", "2020-02-29", "2024-02-29",
		"2026-12-14", "2026-12-18", "2026-12-20",
		"2026-12-31", "2050-12-31", "2099-07-15",
	}
	for _, s := range dates {
		d, ok := parseDayString(s)
		if !ok {
			t.Fatalf("parseDayString(%q) failed", s)
		}
		tm, err := domain.ParseDatum(s)
		if err != nil {
			t.Fatalf("domain.ParseDatum(%q): %v", s, err)
		}
		if got := formatDay(d); got != s {
			t.Fatalf("formatDay(%d) = %q, want %q", d, got, s)
		}
		if got := formatYearMonth(d); got != tm.Format("200601") {
			t.Fatalf("formatYearMonth(%q) = %q, want %q", s, got, tm.Format("200601"))
		}
		if got, want := weekdayISO(d), domain.WeekdayISO(tm); got != want {
			t.Fatalf("weekdayISO(%q) = %d, want %d", s, got, want)
		}
		ws := weekStartDay(d)
		wantWS := timeToDay(domain.WeekStartMaandag(tm))
		if ws != wantWS {
			t.Fatalf("weekStartDay(%q) = %s, want %s", s, formatDay(ws), formatDay(wantWS))
		}
	}
	if _, ok := parseDayString("2023-02-29"); ok {
		t.Fatalf("expected invalid leap day 2023-02-29 to fail")
	}
}

func TestParseCentsFast(t *testing.T) {
	cases := []struct {
		in   string
		want int32
		ok   bool
	}{
		{"0", 0, true},
		{"0.0", 0, true},
		{"0.00", 0, true},
		{"11.25", 1125, true},
		{"48.0", 4800, true},
		{"48.000", 4800, true},
		{"-3.5", -350, true},
		{"123456.78", 12345678, true},
		{"11.255", 0, false},
		{"1e5", 0, false},
		{"99999999.00", 0, false},
		{"", 0, false},
		{"abc", 0, false},
	}
	for _, tc := range cases {
		got, ok := parseCentsFast([]byte(tc.in))
		if ok != tc.ok || (ok && got != tc.want) {
			t.Fatalf("parseCentsFast(%q) = (%d, %v), want (%d, %v)", tc.in, got, ok, tc.want, tc.ok)
		}
	}
}

func TestFastScannersParityAndFallback(t *testing.T) {
	// Standard export line.
	oLine := []byte(`{"id":"0300000000000001","seq":7,"name":"bestelling.saved","occurred_at":"2026-12-18T12:00:00Z","via":"export","by":"export","payload":{"b":{"id":1,"klantId":1000,"datum":"2017-01-02","producttypeId":3,"aantal":2,"prijsEuro":22.5,"boxTerug":true,"opmerkingKeuken":"Extra jus","opmerkingBezorger":"Bel aan"}}}`)
	rec, seq, keuken, bezorger, ok := scanOrderSavedLine(oLine)
	if !ok {
		t.Fatalf("expected fast scan success for standard order line")
	}
	if seq != 7 || rec.ID != 1 || rec.KlantID != 1000 || rec.ProdID != 3 || rec.Aantal != 2 || rec.PrijsCents != 2250 || !rec.boxTerug() {
		t.Fatalf("unexpected order scan result: seq=%d rec=%+v", seq, rec)
	}
	if string(keuken) != "Extra jus" || string(bezorger) != "Bel aan" {
		t.Fatalf("unexpected notes: %q %q", keuken, bezorger)
	}

	// Reordered keys line still hits fast path!
	reord := []byte(`{"id":"aa","seq":9,"name":"bestelling.saved","occurred_at":"2026-12-18T12:00:00Z","via":"api","by":"server","payload":{"b":{"aantal":1,"boxTerug":false,"datum":"2026-12-14","id":42,"klantId":5,"opmerkingBezorger":"","opmerkingKeuken":"","prijsEuro":9.5,"producttypeId":1}}}`)
	rec2, seq2, _, _, ok2 := scanOrderSavedLine(reord)
	if !ok2 || seq2 != 9 || rec2.ID != 42 || rec2.KlantID != 5 || rec2.PrijsCents != 950 {
		t.Fatalf("reordered scan failed: ok=%v seq=%d rec=%+v", ok2, seq2, rec2)
	}

	// Spaced Python json.dumps style + null optional strings still hit fast path!
	spaced := []byte(`{"id": "0300000000000002", "seq": 11, "name": "bestelling.saved", "occurred_at": "2026-12-18T12:00:00Z", "via": "export", "by": "export", "payload": {"b": {"id": 44, "klantId": 7, "datum": "2026-12-14", "producttypeId": 2, "aantal": 3, "prijsEuro": 31.5, "boxTerug": false, "opmerkingKeuken": null, "opmerkingBezorger": null}}}`)
	recS, seqS, kS, bS, okS := scanOrderSavedLine(spaced)
	if !okS || seqS != 11 || recS.ID != 44 || recS.KlantID != 7 || recS.PrijsCents != 3150 || len(kS) != 0 || len(bS) != 0 {
		t.Fatalf("spaced order scan failed: ok=%v seq=%d rec=%+v k=%q b=%q", okS, seqS, recS, kS, bS)
	}

	spacedF := []byte(`{"id": "0400000000000002", "seq": 13, "name": "factuur.made", "occurred_at": "2026-12-18T12:00:00Z", "via": "export", "by": "export", "payload": {"f": {"id": 2, "jaarMaand": null, "klantId": 7, "startDate": "2026-12-07", "endDate": "2026-12-13", "subtotaalEuro": 31.5, "kortingEuro": 0.0, "totaalEuro": 31.5, "betaald": false, "betaalDatum": null, "betaalmethode": null, "verstuurdPerEmail": false}}}`)
	fRecS, fSeqS, methS, fokS := scanFactuurMadeLine(spacedF)
	if !fokS || fSeqS != 13 || fRecS.ID != 2 || fRecS.KlantID != 7 || fRecS.TotaalCents != 3150 || fRecS.betaald() || fRecS.BetaalDay != noDay || len(methS) != 0 {
		t.Fatalf("spaced factuur scan failed: ok=%v seq=%d rec=%+v meth=%q", fokS, fSeqS, fRecS, methS)
	}

	// Escaped quote triggers fallback cleanly.
	escaped := []byte(`{"id":"aa","seq":10,"name":"bestelling.saved","occurred_at":"2026-12-18T12:00:00Z","via":"api","by":"server","payload":{"b":{"id":43,"klantId":5,"datum":"2026-12-14","producttypeId":1,"aantal":1,"prijsEuro":9.5,"boxTerug":false,"opmerkingKeuken":"Zonder \"ui\"","opmerkingBezorger":""}}}`)
	if _, _, _, _, ok3 := scanOrderSavedLine(escaped); ok3 {
		t.Fatalf("expected escaped order line to fall back to encoding/json")
	}

	// Factuur fast scan.
	fLine := []byte(`{"id":"0400000000000001","seq":12,"name":"factuur.made","occurred_at":"2026-12-18T12:00:00Z","via":"export","by":"export","payload":{"f":{"id":1,"jaarMaand":"201701","klantId":1000,"startDate":"2017-01-02","endDate":"2017-01-08","subtotaalEuro":23.75,"kortingEuro":0.0,"totaalEuro":23.75,"betaald":true,"betaalDatum":"2017-01-13","betaalmethode":"Bankoverschrijving","verstuurdPerEmail":true}}}`)
	fRec, fSeq, meth, fok := scanFactuurMadeLine(fLine)
	if !fok {
		t.Fatalf("expected fast scan success for standard factuur line")
	}
	if fSeq != 12 || fRec.ID != 1 || fRec.KlantID != 1000 || fRec.SubtotaalCents != 2375 || fRec.TotaalCents != 2375 || !fRec.betaald() || !fRec.verstuurd() || string(meth) != "Bankoverschrijving" {
		t.Fatalf("unexpected factuur scan: seq=%d rec=%+v meth=%q", fSeq, fRec, meth)
	}
	if formatDay(fRec.BetaalDay) != "2017-01-13" {
		t.Fatalf("unexpected betaalDay: %s", formatDay(fRec.BetaalDay))
	}

	// Verify round-trip encoding produces valid fast-scannable lines.
	orig := domain.Bestelling{
		ID: 55, KlantID: 9, Datum: dayToTime(mustDay(t, "2026-12-15")),
		ProducttypeID: 2, Aantal: 3, PrijsEuro: 33.75, BoxTerug: true,
		OpmerkingKeuken: "Geen zout", OpmerkingBezorger: "Achterom",
	}
	p := encodeBestellingSavedPayload(orig)
	var wrap struct {
		B bestellingJSON `json:"b"`
	}
	if err := json.Unmarshal(p, &wrap); err != nil {
		t.Fatalf("unmarshal encoded order: %v", err)
	}
	if got := wrap.B.toDomain(); got.ID != orig.ID || got.PrijsEuro != orig.PrijsEuro || got.OpmerkingKeuken != orig.OpmerkingKeuken || !got.Datum.Equal(orig.Datum) {
		t.Fatalf("order round-trip mismatch: got=%+v orig=%+v", got, orig)
	}
}

func TestOverlappingInvoicesAndWeekOmzetLiveUpdates(t *testing.T) {
	dir := t.TempDir()
	ords := eventlog.Open(filepath.Join(dir, "sub", "orders", "events.jsonl"))
	facs := eventlog.Open(filepath.Join(dir, "sub", "facturen", "events.jsonl"))

	// Seed 2 orders in week 2026-12-14..2026-12-18 + 1 weekend order (must be excluded from omzetReeks).
	_, _ = ords.Append(
		eventlog.EventInput{Name: "bestelling.saved", Payload: map[string]any{"b": map[string]any{"id": 1, "klantId": 1, "datum": "2026-12-14", "producttypeId": 1, "aantal": 2, "prijsEuro": 20.00}}},
		eventlog.EventInput{Name: "bestelling.saved", Payload: map[string]any{"b": map[string]any{"id": 2, "klantId": 1, "datum": "2026-12-15", "producttypeId": 1, "aantal": 1, "prijsEuro": 10.50}}},
		eventlog.EventInput{Name: "bestelling.saved", Payload: map[string]any{"b": map[string]any{"id": 3, "klantId": 1, "datum": "2026-12-19", "producttypeId": 1, "aantal": 1, "prijsEuro": 99.00}}},
		// Update order 1 price from 20.00 to 25.00
		eventlog.EventInput{Name: "bestelling.saved", Payload: map[string]any{"b": map[string]any{"id": 1, "klantId": 1, "datum": "2026-12-14", "producttypeId": 1, "aantal": 2, "prijsEuro": 25.00}}},
	)
	_ = ords.Close()

	// Seed overlapping invoices: [2026-11-01..2026-11-30] and [2026-11-10..2026-11-15] and [2026-12-01..2026-12-07].
	_, _ = facs.Append(
		eventlog.EventInput{Name: "factuur.made", Payload: map[string]any{"f": map[string]any{"id": 1, "jaarMaand": "202611", "klantId": 1, "startDate": "2026-11-01", "endDate": "2026-11-30", "subtotaalEuro": 10.0, "kortingEuro": 0.0, "totaalEuro": 10.0}}},
		eventlog.EventInput{Name: "factuur.made", Payload: map[string]any{"f": map[string]any{"id": 2, "jaarMaand": "202611", "klantId": 1, "startDate": "2026-11-10", "endDate": "2026-11-15", "subtotaalEuro": 5.0, "kortingEuro": 0.0, "totaalEuro": 5.0}}},
		eventlog.EventInput{Name: "factuur.made", Payload: map[string]any{"f": map[string]any{"id": 3, "jaarMaand": "202612", "klantId": 1, "startDate": "2026-12-01", "endDate": "2026-12-07", "subtotaalEuro": 5.0, "kortingEuro": 0.0, "totaalEuro": 5.0}}},
	)
	_ = facs.Close()

	st, err := Open(dir)
	if err != nil {
		t.Fatalf("Open: %v", err)
	}
	defer st.Close()

	// Overlapping check: 2026-11-25 is AFTER invoice 2 ends (11-15), BEFORE invoice 1 ends (11-30)!
	if !st.DatumGefactureerd(1, "2026-11-25") {
		t.Fatalf("expected 2026-11-25 to be covered by overlapping invoice 1")
	}
	if st.DatumGefactureerd(1, "2026-12-08") {
		t.Fatalf("expected 2026-12-08 NOT to be billed")
	}

	// Omzet check after update (25.00 + 10.50 = 35.50, weekend 99.00 excluded).
	ws, _ := domain.ParseDatum("2026-12-14")
	reeks := st.WeekOmzetReeks(ws, 1)
	if math.Abs(reeks[0].OmzetEuro-35.50) > 1e-6 {
		t.Fatalf("expected week omzet 35.50, got %.2f", reeks[0].OmzetEuro)
	}

	// Live DeleteBestelling updates weekOmzetCents immediately.
	if err := st.DeleteBestelling(2); err != nil {
		t.Fatalf("DeleteBestelling: %v", err)
	}
	reeks = st.WeekOmzetReeks(ws, 1)
	if math.Abs(reeks[0].OmzetEuro-25.00) > 1e-6 {
		t.Fatalf("expected week omzet 25.00 after delete, got %.2f", reeks[0].OmzetEuro)
	}

	// Live SaveBestelling with sub-cent float triggers dirty fallback cleanly!
	_, err = st.SaveBestelling(domain.Bestelling{
		KlantID: 1, Datum: dayToTime(mustDay(t, "2026-12-16")),
		ProducttypeID: 1, Aantal: 1, PrijsEuro: 1.235,
	})
	if err != nil {
		t.Fatalf("SaveBestelling sub-cent: %v", err)
	}
	reeks = st.WeekOmzetReeks(ws, 1)
	if math.Abs(reeks[0].OmzetEuro-26.24) > 1e-6 {
		t.Fatalf("expected week omzet 26.24 after sub-cent insert, got %.2f", reeks[0].OmzetEuro)
	}
	_ = time.Second
}

func mustDay(t *testing.T, s string) int32 {
	t.Helper()
	d, ok := parseDayString(s)
	if !ok {
		t.Fatalf("bad day %q", s)
	}
	return d
}
