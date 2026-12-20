package store

import (
	"bytes"
	"encoding/json"
	"path/filepath"
	"reflect"
	"testing"

	"veldt-events/internal/domain"
	"veldt-events/internal/eventlog"
)

func TestFastReadsExactParity(t *testing.T) {
	dir := t.TempDir()
	root := eventlog.Open(filepath.Join(dir, "events.jsonl"))
	ords := eventlog.Open(filepath.Join(dir, "sub", "orders", "events.jsonl"))
	facs := eventlog.Open(filepath.Join(dir, "sub", "facturen", "events.jsonl"))

	_, _ = root.Append(
		eventlog.EventInput{Name: "product.saved", Payload: map[string]any{"p": domain.Producttype{ID: 1, Code: "A", Naam: "Menu A", PrijsEuro: 10, IsMenu: true, Actief: true}}},
		eventlog.EventInput{Name: "product.saved", Payload: map[string]any{"p": domain.Producttype{ID: 2, Code: "AK", Naam: "Menu A", PrijsEuro: 8, IsMenu: true, IsKlein: true, Actief: true}}},
		eventlog.EventInput{Name: "product.saved", Payload: map[string]any{"p": domain.Producttype{ID: 3, Code: "B", Naam: "Menu B", PrijsEuro: 11, IsMenu: true, Actief: true}}},
		eventlog.EventInput{Name: "product.saved", Payload: map[string]any{"p": domain.Producttype{ID: 4, Code: "SOEP", Naam: "Soep & Brood", PrijsEuro: 4, IsBijgerecht: true, Actief: true}}},
		eventlog.EventInput{Name: "gebied.saved", Payload: map[string]any{"g": domain.Bezorggebied{ID: 1, Naam: "Noord", VolgordeGebied: 1}}},
		eventlog.EventInput{Name: "klant.saved", Payload: map[string]any{"k": klantToEventMap(domain.Klant{ID: 1, Aanhef: "Dhr.", Voornaam: "Jan", Achternaam: "De Vries", Telefoon: "0612", Email: "a@b.nl", BezorgAdres: domain.Adres{Straat: "Kerkstraat", Huisnummer: "1", Postcode: "1000AA", Plaats: "Ams"}, Betaaltype: domain.BetaalWB, BezorggebiedID: 1, VolgordeRoute: 2, Actief: true})}},
		eventlog.EventInput{Name: "klant.saved", Payload: map[string]any{"k": klantToEventMap(domain.Klant{ID: 2, Aanhef: "Mevr.", Voornaam: "Piet", Achternaam: "Bakker", Telefoon: "0699", Email: "p@b.nl", BezorgAdres: domain.Adres{Straat: "Laan", Huisnummer: "2", Postcode: "1000AB", Plaats: "Ams"}, Betaaltype: domain.BetaalMB, BezorggebiedID: 1, VolgordeRoute: 1, Actief: true})}},
	)
	_ = root.Close()

	_, _ = ords.Append(
		eventlog.EventInput{Name: "bestelling.saved", Payload: map[string]any{"b": map[string]any{"id": 1, "klantId": 1, "datum": "2026-12-14", "producttypeId": 1, "aantal": 2, "prijsEuro": 20.0, "boxTerug": true, "opmerkingBezorger": "Bel <aan> & wacht"}}},
		eventlog.EventInput{Name: "bestelling.saved", Payload: map[string]any{"b": map[string]any{"id": 2, "klantId": 1, "datum": "2026-12-14", "producttypeId": 4, "aantal": 1, "prijsEuro": 4.0, "opmerkingBezorger": "Bel <aan> & wacht"}}},
		eventlog.EventInput{Name: "bestelling.saved", Payload: map[string]any{"b": map[string]any{"id": 3, "klantId": 2, "datum": "2026-12-14", "producttypeId": 3, "aantal": 1, "prijsEuro": 11.0, "opmerkingBezorger": "Achterom"}}},
		eventlog.EventInput{Name: "bestelling.saved", Payload: map[string]any{"b": map[string]any{"id": 4, "klantId": 2, "datum": "2026-12-15", "producttypeId": 2, "aantal": 3, "prijsEuro": 24.0}}},
	)
	_ = ords.Close()

	_, _ = facs.Append(
		eventlog.EventInput{Name: "factuur.made", Payload: map[string]any{"f": map[string]any{"id": 1, "jaarMaand": "202612", "klantId": 1, "startDate": "2026-12-07", "endDate": "2026-12-13", "subtotaalEuro": 24.0, "kortingEuro": 0.0, "totaalEuro": 24.0, "betaald": false, "betaalmethode": ""}}},
		eventlog.EventInput{Name: "factuur.made", Payload: map[string]any{"f": map[string]any{"id": 2, "jaarMaand": "202612", "klantId": 2, "startDate": "2026-12-07", "endDate": "2026-12-13", "subtotaalEuro": 11.0, "kortingEuro": 1.5, "totaalEuro": 9.5, "betaald": true, "betaalDatum": "2026-12-14", "betaalmethode": "bank"}}},
	)
	_ = facs.Close()

	st, err := Open(dir)
	if err != nil {
		t.Fatalf("Open: %v", err)
	}
	defer st.Close()

	ws, _ := domain.ParseDatum("2026-12-14")
	ctxWeek := st.ListBestellingenMetContextRange("2026-12-14", "2026-12-18")
	wantStat := domain.BouwWeekstatistiek(ws, ctxWeek)
	wantStat.OmzetReeks = st.WeekOmzetReeks(ws, domain.WeekOmzetVenster)
	gotStat := st.BuildWeekstatistiek(ws)
	if !reflect.DeepEqual(gotStat, wantStat) {
		t.Fatalf("BuildWeekstatistiek mismatch:\ngot:  %+v\nwant: %+v", gotStat, wantStat)
	}

	wantKookW := domain.BouwKookLijstPerDag(ctxWeek)
	gotKookW := st.BuildKookLijst(ws, true)
	if !reflect.DeepEqual(gotKookW, wantKookW) {
		t.Fatalf("BuildKookLijst(week) mismatch:\ngot:  %+v\nwant: %+v", gotKookW, wantKookW)
	}

	ctxDay := st.ListBestellingenMetContextRange("2026-12-14", "2026-12-14")
	wantRoute := domain.BouwRouteLijst(ctxDay)
	var wantRouteBuf bytes.Buffer
	_ = json.NewEncoder(&wantRouteBuf).Encode(map[string]any{"data": wantRoute})
	gotRouteBuf := st.RouteLijstJSON(ws)
	if !bytes.Equal(gotRouteBuf, wantRouteBuf.Bytes()) {
		t.Fatalf("RouteLijstJSON byte mismatch:\ngot:  %s\nwant: %s", gotRouteBuf, wantRouteBuf.Bytes())
	}

	wantKlanten := st.ListKlanten("de", true)
	var wantKlantBuf bytes.Buffer
	_ = json.NewEncoder(&wantKlantBuf).Encode(map[string]any{"data": wantKlanten})
	gotKlantBuf := st.KlantenJSON("de", true)
	if !bytes.Equal(gotKlantBuf, wantKlantBuf.Bytes()) {
		t.Fatalf("KlantenJSON byte mismatch:\ngot:  %s\nwant: %s", gotKlantBuf, wantKlantBuf.Bytes())
	}

	wantFacs := st.ListFacturen(true)
	var wantFacBuf bytes.Buffer
	_ = json.NewEncoder(&wantFacBuf).Encode(map[string]any{"data": wantFacs})
	gotFacBuf := st.OpenFacturenJSON()
	if !bytes.Equal(gotFacBuf, wantFacBuf.Bytes()) {
		t.Fatalf("OpenFacturenJSON byte mismatch:\ngot:  %s\nwant: %s", gotFacBuf, wantFacBuf.Bytes())
	}

	// Verify cache invalidation on live mutation (toggle boxTerug on order 1)!
	b1, _ := st.GetBestelling(1)
	b1.BoxTerug = false
	if _, err := st.SaveBestelling(b1); err != nil {
		t.Fatalf("SaveBestelling: %v", err)
	}
	gotRouteAfter := st.RouteLijstJSON(ws)
	if !bytes.Contains(gotRouteAfter, []byte(`"boxTerug":false`)) {
		t.Fatalf("expected RouteLijstJSON cache invalidation after SaveBestelling, got: %s", gotRouteAfter)
	}

	// Verify cache invalidation on MarkeerFactuurBetaald!
	if err := st.MarkeerFactuurBetaald(1, "bank", ws); err != nil {
		t.Fatalf("MarkeerFactuurBetaald: %v", err)
	}
	if got := string(st.OpenFacturenJSON()); got != "{\"data\":[]}\n" {
		t.Fatalf("expected empty OpenFacturenJSON after paying invoice 1, got: %s", got)
	}

	// Verify backwards CSR ListBestellingen matches descending (Datum DESC, ID DESC).
	hist := st.ListBestellingen("2026-12-01", "2026-12-31", 1)
	if len(hist) != 2 || hist[0].ID != 2 || hist[1].ID != 1 {
		t.Fatalf("unexpected ListBestellingen order: %+v", hist)
	}
}
