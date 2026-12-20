package main

import (
	"archive/zip"
	"bytes"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"io"
	"math"
	"net/http"
	"net/http/httptest"
	"net/url"
	"os"
	"path/filepath"
	"strings"
	"testing"

	"veldt-events/internal/domain"
	"veldt-events/internal/eventlog"
	"veldt-events/internal/server"
	"veldt-events/internal/service"
	"veldt-events/internal/store"
)

const (
	testSalt     = "veldt_test_salt"
	testPassword = "veldt-stress-admin-pass-2026"
)

func seedTestHome(t *testing.T, withNestedHome bool) (string, string) {
	t.Helper()
	base := t.TempDir()
	homeDir := base
	if withNestedHome {
		homeDir = filepath.Join(base, "home")
	}

	root := eventlog.Open(filepath.Join(homeDir, "events.jsonl"))
	auth := eventlog.Open(filepath.Join(homeDir, "sub", "auth", "events.jsonl"))
	arch := eventlog.Open(filepath.Join(homeDir, "sub", "archive", "events.jsonl"))
	ords := eventlog.Open(filepath.Join(homeDir, "sub", "orders", "events.jsonl"))
	facs := eventlog.Open(filepath.Join(homeDir, "sub", "facturen", "events.jsonl"))

	mustAppend := func(l *eventlog.Log, name string, payload any) {
		t.Helper()
		if _, err := l.Append(eventlog.EventInput{Name: name, Via: "test", By: "test", Payload: payload}); err != nil {
			t.Fatalf("append %s: %v", name, err)
		}
	}

	mustAppend(root, "bedrijf.saved", map[string]any{"b": map[string]any{"naam": "Brasserie Veldt"}})
	mustAppend(root, "product.saved", map[string]any{"p": map[string]any{"id": 1, "code": "a", "naam": "Menu A", "prijsEuro": 9.50, "isMenu": true, "actief": true}})
	mustAppend(root, "product.saved", map[string]any{"p": map[string]any{"id": 2, "code": "b", "naam": "Menu B", "prijsEuro": 10.00, "isMenu": true, "actief": true}})
	mustAppend(root, "product.saved", map[string]any{"p": map[string]any{"id": 3, "code": "dag", "naam": "Daggerecht", "prijsEuro": 8.75, "isMenu": true, "actief": true}})
	mustAppend(root, "product.saved", map[string]any{"p": map[string]any{"id": 4, "code": "m", "naam": "Appelmoes", "prijsEuro": 1.50, "isBijgerecht": true, "actief": true}})
	mustAppend(root, "product.saved", map[string]any{"p": map[string]any{"id": 99, "code": "tmp", "naam": "Temp", "prijsEuro": 1.0, "actief": true}})
	mustAppend(root, "product.removed", map[string]any{"id": 99})

	mustAppend(root, "staffel.saved", map[string]any{"k": map[string]any{"id": 1, "bestellingenPerMaand": 11, "kortingEuro": 5.0}})
	mustAppend(root, "staffel.saved", map[string]any{"k": map[string]any{"id": 2, "bestellingenPerMaand": 15, "kortingEuro": 7.5}})
	mustAppend(root, "staffel.saved", map[string]any{"k": map[string]any{"id": 3, "bestellingenPerMaand": 19, "kortingEuro": 10.0}})

	mustAppend(root, "gebied.saved", map[string]any{"g": map[string]any{"id": 1, "naam": "Centrum", "volgordeGebied": 1}})
	mustAppend(root, "gebied.saved", map[string]any{"g": map[string]any{"id": 2, "naam": "Noord", "volgordeGebied": 2}})
	mustAppend(root, "gebied.saved", map[string]any{"g": map[string]any{"id": 3, "naam": "Onbekend", "volgordeGebied": 0}})

	mustAppend(root, "bezorger.saved", map[string]any{"b": map[string]any{"id": 1, "naam": "Piet"}})
	mustAppend(root, "bezorger.gebieden", map[string]any{"bezorgerId": 1, "gebiedIds": []int64{1, 2}})
	mustAppend(root, "betaalmethode.saved", map[string]any{"b": map[string]any{"id": 1, "naam": "Incasso", "actief": true}})

	// Active customers: 1 (MB, vasteKlant), 2 (WB, non-vaste), 3 (WC), 4 (archived).
	mustAppend(root, "klant.saved", map[string]any{"k": map[string]any{
		"id": 1, "aanhef": "Dhr.", "voornaam": "Jan", "achternaam": "Bakker",
		"telefoon": "072-1111111", "email": "jan@bakker.nl",
		"bezorgAdres": map[string]any{"straat": "Hoofdstraat", "huisnummer": "1", "postcode": "1851 AA", "plaats": "Heiloo"},
		"factuurAdres": map[string]any{"straat": "Hoofdstraat", "huisnummer": "1", "postcode": "1851 AA", "plaats": "Heiloo"},
		"betaaltype": "MB", "betaalmethodeDefaultId": 1, "vasteKlant": true,
		"bezorggebiedId": 1, "volgordeRoute": 2, "startDatum": "2025-01-01", "actief": true,
	}})
	mustAppend(root, "klant.saved", map[string]any{"k": map[string]any{
		"id": 2, "aanhef": "Mevr.", "voornaam": "Anna", "achternaam": "de Vries",
		"telefoon": "072-2222222", "email": "anna@vries.nl",
		"bezorgAdres": map[string]any{"straat": "Kerkweg", "huisnummer": "5", "postcode": "1811 BB", "plaats": "Alkmaar"},
		"factuurAdres": map[string]any{"straat": "Kerkweg", "huisnummer": "5", "postcode": "1811 BB", "plaats": "Alkmaar"},
		"betaaltype": "WB", "vasteKlant": false,
		"bezorggebiedId": 1, "volgordeRoute": 1, "startDatum": "2025-02-01", "actief": true,
	}})
	mustAppend(root, "klant.saved", map[string]any{"k": map[string]any{
		"id": 3, "aanhef": "Dhr.", "voornaam": "Kees", "achternaam": "Jansen",
		"telefoon": "072-3333333",
		"bezorgAdres": map[string]any{"straat": "Parklaan", "huisnummer": "9", "postcode": "1851 CC", "plaats": "Heiloo"},
		"betaaltype": "WC", "vasteKlant": true,
		"bezorggebiedId": 3, "volgordeRoute": 1, "startDatum": "2025-03-01", "actief": true,
	}})
	mustAppend(root, "klant.saved", map[string]any{"k": map[string]any{
		"id": 4, "aanhef": "Mevr.", "voornaam": "Oud", "achternaam": "Archief",
		"betaaltype": "MC", "startDatum": "2024-01-01", "actief": true,
	}})
	mustAppend(root, "klant.gearchiveerd", map[string]any{"id": 4})

	mustAppend(root, "recept.saved", map[string]any{"r": map[string]any{"id": 10, "naam": "Lasagne bolognese", "actief": true}})
	mustAppend(root, "recept.saved", map[string]any{"r": map[string]any{"id": 11, "naam": "Stamppot boerenkool", "actief": true}})
	mustAppend(root, "recept.saved", map[string]any{"r": map[string]any{"id": 12, "naam": "Draadjesvlees", "actief": true}})
	mustAppend(root, "weekmenu.saved", map[string]any{
		"weekStart": "2026-12-14",
		"a":         10,
		"b":         11,
		"dag":       map[string]int64{"1": 12},
		"notitie":   "Week 51",
	})
	mustAppend(root, "weekmenu.saved", map[string]any{
		"weekStart": "2026-01-05",
		"a":         10,
		"b":         11,
		"dag":       map[string]int64{},
		"notitie":   "clear me",
	})
	mustAppend(root, "weekmenu.cleared", map[string]any{"weekStart": "2026-01-05"})

	// Auth user with sha256$<salt>$<sha256(salt+password)>
	sum := sha256.Sum256([]byte(testSalt + testPassword))
	pwHash := "sha256$" + testSalt + "$" + hex.EncodeToString(sum[:])
	mustAppend(auth, "auth.user_created", map[string]any{
		"id": 1, "username": "admin", "name": "Admin", "role": "eigenaar", "hash": pwHash, "active": true,
	})

	// Archive customers for LIKE & filter tests (all 6 columns).
	mustAppend(arch, "oudeklant.saved", map[string]any{"o": map[string]any{
		"id": 1, "bronId": 101, "voornaam": "Piet", "achternaam": "Jansen",
		"telefoon": "072-9990001", "email": "piet@example.com", "laatsteBestelling": "2024-06-01",
		"bezorgAdres": map[string]any{"straat": "Dorpsstraat", "postcode": "1851 AA", "plaats": "Heiloo"},
		"betaaltype": "MB", "vasteKlant": true, "geimporteerdKlantId": 0,
	}})
	mustAppend(arch, "oudeklant.saved", map[string]any{"o": map[string]any{
		"id": 2, "bronId": 102, "voornaam": "Klaas", "achternaam": "Aalbers",
		"telefoon": "072-9990002", "email": "jansen-fan@example.com", "laatsteBestelling": "2023-05-01",
		"bezorgAdres": map[string]any{"straat": "Molenweg", "postcode": "1811 XX", "plaats": "Alkmaar"},
		"betaaltype": "WB", "vasteKlant": false, "geimporteerdKlantId": 7,
	}})
	mustAppend(arch, "oudeklant.saved", map[string]any{"o": map[string]any{
		"id": 3, "bronId": 103, "voornaam": "Mieke", "achternaam": "Zwart",
		"telefoon": "072-9990003", "email": "mieke@example.com", "laatsteBestelling": "2024-09-01",
		"bezorgAdres": map[string]any{"straat": "Jansenlaan", "postcode": "1851 ZZ", "plaats": "Heiloo"},
		"betaaltype": "MB", "vasteKlant": true, "geimporteerdKlantId": 0,
	}})

	// Orders in week 2026-12-14..2026-12-18 (plus historical 11 menu orders in Dec for klant 1 -> staffel 11 -> €5 discount!).
	// Klant 1 (MB, vasteKlant):
	//   - 2026-12-07..2026-12-11: 5x Menu A (5 * 9.50 = 47.50) + 1x Appelmoes (1.50)
	//   - 2026-12-14: 3x Menu A with historical price 27.00 (unit 9.00, NOT current 9.50!)
	//   - 2026-12-15: 3x Menu B (30.00)
	//   - 2026-12-16: 1x Daggerecht (8.75) -> total menu count = 5+3+3+1 = 12 >= 11 -> €5.00 korting!
	// Total klant 1 Dec subtotal = 47.50 + 1.50 + 27.00 + 30.00 + 8.75 = 114.75; korting = 5.00; totaal = 109.75.
	mustAppend(ords, "bestelling.saved", map[string]any{"b": map[string]any{"id": 1, "klantId": 1, "datum": "2026-12-07", "producttypeId": 1, "aantal": 5, "prijsEuro": 47.50}})
	mustAppend(ords, "bestelling.saved", map[string]any{"b": map[string]any{"id": 2, "klantId": 1, "datum": "2026-12-08", "producttypeId": 4, "aantal": 1, "prijsEuro": 1.50}})
	mustAppend(ords, "bestelling.saved", map[string]any{"b": map[string]any{"id": 3, "klantId": 1, "datum": "2026-12-14", "producttypeId": 1, "aantal": 3, "prijsEuro": 27.00}})
	mustAppend(ords, "bestelling.saved", map[string]any{"b": map[string]any{"id": 4, "klantId": 1, "datum": "2026-12-15", "producttypeId": 2, "aantal": 3, "prijsEuro": 30.00}})
	mustAppend(ords, "bestelling.saved", map[string]any{"b": map[string]any{"id": 5, "klantId": 1, "datum": "2026-12-16", "producttypeId": 3, "aantal": 1, "prijsEuro": 8.75}})

	// Klant 2 (WB, non-vaste):
	mustAppend(ords, "bestelling.saved", map[string]any{"b": map[string]any{"id": 6, "klantId": 2, "datum": "2026-12-14", "producttypeId": 3, "aantal": 2, "prijsEuro": 17.50}})
	mustAppend(ords, "bestelling.saved", map[string]any{"b": map[string]any{"id": 7, "klantId": 2, "datum": "2026-12-14", "producttypeId": 4, "aantal": 1, "prijsEuro": 1.50}})

	// Klant 3 (WC, vasteKlant) has an ALREADY-BILLED order in week 2026-12-07..2026-12-13.
	mustAppend(ords, "bestelling.saved", map[string]any{"b": map[string]any{"id": 8, "klantId": 3, "datum": "2026-12-09", "producttypeId": 1, "aantal": 1, "prijsEuro": 9.50}})
	mustAppend(ords, "bestelling.saved", map[string]any{"b": map[string]any{"id": 9, "klantId": 3, "datum": "2026-12-14", "producttypeId": 2, "aantal": 1, "prijsEuro": 10.00}})

	// Deleted order should not appear after replay.
	mustAppend(ords, "bestelling.saved", map[string]any{"b": map[string]any{"id": 10, "klantId": 2, "datum": "2026-12-18", "producttypeId": 1, "aantal": 1, "prijsEuro": 9.50}})
	mustAppend(ords, "bestelling.removed", map[string]any{"id": 10})

	// Billed invoice for klant 3 covering 2026-12-07..2026-12-13.
	mustAppend(facs, "factuur.made", map[string]any{"f": map[string]any{
		"id": 1, "jaarMaand": "202612", "klantId": 3,
		"startDate": "2026-12-07", "endDate": "2026-12-13",
		"subtotaalEuro": 9.50, "kortingEuro": 0.0, "totaalEuro": 9.50,
		"betaald": false, "betaalDatum": "", "betaalmethode": "", "verstuurdPerEmail": false,
	}})

	return base, homeDir
}

func TestReplayReportsAndArchiveFilter(t *testing.T) {
	// Pass parent tier dir (containing home/) to verify ResolveHomeDir.
	tierDir, _ := seedTestHome(t, true)
	st, err := store.Open(tierDir)
	if err != nil {
		t.Fatalf("open store: %v", err)
	}
	svc := service.New(st)

	// Product removed event was replayed.
	prods, _ := svc.ListProducttypen(false)
	if len(prods) != 4 {
		t.Fatalf("expected 4 products after removal, got %d", len(prods))
	}

	// Klant archived event was replayed.
	klanten, _ := svc.ListKlanten("", true)
	if len(klanten) != 3 {
		t.Fatalf("expected 3 active klanten, got %d", len(klanten))
	}
	if klanten[0].Achternaam != "Bakker" || klanten[1].Achternaam != "Jansen" || klanten[2].Achternaam != "de Vries" {
		t.Fatalf("unexpected klant sort order: %s, %s, %s", klanten[0].Achternaam, klanten[1].Achternaam, klanten[2].Achternaam)
	}

	// ListOudeKlanten ASCII case-insensitive LIKE across the exact 6 columns + sort order.
	oude, _ := svc.ListOudeKlanten(domain.OudeKlantFilter{Zoek: "jansen", Limit: 50})
	if oude.Totaal != 3 || len(oude.Items) != 3 {
		t.Fatalf("expected 3 oude klanten matching 'jansen', got totaal=%d len=%d", oude.Totaal, len(oude.Items))
	}
	if oude.Items[0].Achternaam != "Aalbers" || oude.Items[1].Achternaam != "Jansen" || oude.Items[2].Achternaam != "Zwart" {
		t.Fatalf("unexpected oude klanten order: %+v", oude.Items)
	}
	// AlleenNietGeimp + AlleenVaste + Plaats
	filtered, _ := svc.ListOudeKlanten(domain.OudeKlantFilter{Zoek: "jansen", Plaats: "Heiloo", AlleenVaste: true, AlleenNietGeimp: true})
	if filtered.Totaal != 2 {
		t.Fatalf("expected 2 filtered oude klanten, got %d", filtered.Totaal)
	}

	// KookLijst dag & week with recipe enrichment.
	kd, _, err := svc.KookLijst("2026-12-14", "dag")
	if err != nil {
		t.Fatalf("KookLijst dag: %v", err)
	}
	if len(kd) != 4 {
		t.Fatalf("expected 4 kook dag rows, got %d: %+v", len(kd), kd)
	}
	if kd[0].Naam != "Daggerecht — Draadjesvlees" || kd[1].Naam != "Menu A — Lasagne bolognese" || kd[2].Naam != "Menu B — Stamppot boerenkool" {
		t.Fatalf("unexpected kook enrichment/order: %+v", kd)
	}
	if kd[0].Datum.IsZero() {
		t.Fatalf("expected non-zero datum on dag kookregel")
	}

	kw, _, err := svc.KookLijst("2026-12-14", "week")
	if err != nil {
		t.Fatalf("KookLijst week: %v", err)
	}
	if len(kw) < 6 {
		t.Fatalf("expected >=6 kook week rows, got %d", len(kw))
	}

	// RouteLijst sorting: gebied 1 (route 1=de Vries, route 2=Bakker), gebied 0 last (Jansen).
	rl, err := svc.RouteLijst("2026-12-14")
	if err != nil {
		t.Fatalf("RouteLijst: %v", err)
	}
	if len(rl) != 3 {
		t.Fatalf("expected 3 route stops, got %d", len(rl))
	}
	if rl[0].KlantID != 2 || rl[1].KlantID != 1 || rl[2].KlantID != 3 {
		t.Fatalf("unexpected route order: %d, %d, %d", rl[0].KlantID, rl[1].KlantID, rl[2].KlantID)
	}

	// GetWeekstatistiek 12-week omzetReeks.
	ws, err := svc.GetWeekstatistiek("2026-12-14")
	if err != nil {
		t.Fatalf("GetWeekstatistiek: %v", err)
	}
	if len(ws.OmzetReeks) != 12 {
		t.Fatalf("expected 12 omzetReeks buckets, got %d", len(ws.OmzetReeks))
	}
	if len(ws.Dagen) != 5 {
		t.Fatalf("expected 5 days in weekstat, got %d", len(ws.Dagen))
	}
	if ws.MenuA != 3 || ws.MenuB != 4 || ws.Daggerecht != 3 || ws.Extra != 1 {
		t.Fatalf("unexpected weekstat totals: %+v", ws)
	}
}

func TestSaveWeekbestellingenImmutabilityAndHistoricalPrice(t *testing.T) {
	_, homeDir := seedTestHome(t, false)
	st, err := store.Open(homeDir)
	if err != nil {
		t.Fatalf("open: %v", err)
	}
	svc := service.New(st)

	// Mandatory revision check.
	if _, err := svc.SaveWeekbestellingen(service.WeekbestellingenInvoer{KlantID: 1, RefDatum: "2026-12-14"}); err == nil {
		t.Fatalf("expected error on missing revision")
	}

	wb, err := svc.GetWeekbestellingen("2026-12-14", 1)
	if err != nil {
		t.Fatalf("GetWeekbestellingen: %v", err)
	}
	if len(wb.Regels) != 3 {
		t.Fatalf("expected 3 rules for klant 1 week 2026-12-14, got %d", len(wb.Regels))
	}

	// Historical unit price preservation: order 3 has producttypeId=1, aantal=3, prijsEuro=27.00 (unit=9.00).
	// Catalog price is 9.50. Changing aantal to 4 must yield 36.00, NOT 38.00!
	regels := make([]service.BestellingInvoer, len(wb.Regels))
	for i, r := range wb.Regels {
		regels[i] = service.BestellingInvoer{
			ID:                r.ID,
			KlantID:           r.KlantID,
			Datum:             domain.FormatDatum(r.Datum),
			ProducttypeID:     r.ProducttypeID,
			Aantal:            r.Aantal,
			BoxTerug:          r.BoxTerug,
			OpmerkingKeuken:   r.OpmerkingKeuken,
			OpmerkingBezorger: r.OpmerkingBezorger,
		}
		if r.ID == 3 {
			regels[i].Aantal = 4
		}
	}

	// Weekend rejection.
	badRegels := append([]service.BestellingInvoer(nil), regels...)
	badRegels = append(badRegels, service.BestellingInvoer{Datum: "2026-12-19", ProducttypeID: 1, Aantal: 1})
	if _, err := svc.SaveWeekbestellingen(service.WeekbestellingenInvoer{
		KlantID: 1, RefDatum: "2026-12-14", Revision: wb.Revision, Regels: badRegels,
	}); err == nil {
		t.Fatalf("expected weekend order rejection")
	}

	res, err := svc.SaveWeekbestellingen(service.WeekbestellingenInvoer{
		KlantID: 1, RefDatum: "2026-12-14", Revision: wb.Revision, Regels: regels,
	})
	if err != nil {
		t.Fatalf("SaveWeekbestellingen: %v", err)
	}
	if res.Revision == wb.Revision {
		t.Fatalf("expected revision to change after save")
	}

	// Stale revision rejected.
	if _, err := svc.SaveWeekbestellingen(service.WeekbestellingenInvoer{
		KlantID: 1, RefDatum: "2026-12-14", Revision: wb.Revision, Regels: regels,
	}); err == nil {
		t.Fatalf("expected stale revision rejection")
	}

	// Verify persistence across full restart from event logs!
	st2, err := store.Open(homeDir)
	if err != nil {
		t.Fatalf("reopen: %v", err)
	}
	svc2 := service.New(st2)
	after, err := svc2.GetWeekbestellingen("2026-12-14", 1)
	if err != nil {
		t.Fatalf("GetWeekbestellingen after restart: %v", err)
	}
	var found bool
	for _, r := range after.Regels {
		if r.ID == 3 {
			found = true
			if r.Aantal != 4 || math.Abs(r.PrijsEuro-36.00) > 1e-6 {
				t.Fatalf("expected historical unit price 4*9.00=36.00, got aantal=%d prijs=%.2f", r.Aantal, r.PrijsEuro)
			}
		}
	}
	if !found {
		t.Fatalf("order 3 missing after restart")
	}

	// Billed-order immutability checks on klant 3 (order 8 in 2026-12-07..2026-12-13).
	if err := svc2.DeleteBestelling(8); err == nil {
		t.Fatalf("expected DeleteBestelling on billed order 8 to fail")
	}
	if _, err := svc2.SaveBestelling(service.BestellingInvoer{
		KlantID: 3, Datum: "2026-12-10", ProducttypeID: 1, Aantal: 1,
	}); err == nil {
		t.Fatalf("expected SaveBestelling onto billed date to fail")
	}
	wbBilled, err := svc2.GetWeekbestellingen("2026-12-07", 3)
	if err != nil {
		t.Fatalf("GetWeekbestellingen billed: %v", err)
	}
	if _, err := svc2.SaveWeekbestellingen(service.WeekbestellingenInvoer{
		KlantID: 3, RefDatum: "2026-12-07", Revision: wbBilled.Revision, Regels: []service.BestellingInvoer{},
	}); err == nil {
		t.Fatalf("expected SaveWeekbestellingen deleting billed order to fail")
	}
	if _, err := svc2.SaveWeekbestellingen(service.WeekbestellingenInvoer{
		KlantID: 3, RefDatum: "2026-12-07", Revision: wbBilled.Revision, Regels: []service.BestellingInvoer{
			{ID: 8, KlantID: 3, Datum: "2026-12-09", ProducttypeID: 1, Aantal: 2},
		},
	}); err == nil {
		t.Fatalf("expected SaveWeekbestellingen modifying billed order to fail")
	}
	// Keeping the billed row identical succeeds.
	if _, err := svc2.SaveWeekbestellingen(service.WeekbestellingenInvoer{
		KlantID: 3, RefDatum: "2026-12-07", Revision: wbBilled.Revision, Regels: []service.BestellingInvoer{
			{ID: 8, KlantID: 3, Datum: "2026-12-09", ProducttypeID: 1, Aantal: 1},
		},
	}); err != nil {
		t.Fatalf("expected identical billed order save to succeed: %v", err)
	}
}

func TestBillingDiscountsDuplicateGuardAndPersistence(t *testing.T) {
	_, homeDir := seedTestHome(t, false)
	st, err := store.Open(homeDir)
	if err != nil {
		t.Fatalf("open: %v", err)
	}
	svc := service.New(st)

	res, err := svc.GenereerFacturenVoorDatum("2026-12-14")
	if err != nil {
		t.Fatalf("GenereerFacturenVoorDatum: %v", err)
	}
	// Klant 1 (MB), klant 2 (WB), klant 3 (WC) -> 3 new invoices!
	if res.Aangemaakt != 3 || res.Overgeslagen != 0 {
		t.Fatalf("expected 3 created / 0 skipped, got %+v", res)
	}

	// Second run must skip all 3.
	res2, err := svc.GenereerFacturenVoorDatum("2026-12-14")
	if err != nil {
		t.Fatalf("second billing run: %v", err)
	}
	if res2.Aangemaakt != 0 || res2.Overgeslagen != 3 {
		t.Fatalf("expected 0 created / 3 skipped, got %+v", res2)
	}

	// Verify exact cent totals after restart.
	st2, err := store.Open(homeDir)
	if err != nil {
		t.Fatalf("reopen: %v", err)
	}
	svc2 := service.New(st2)
	facs, _ := svc2.ListFacturen(true)
	if len(facs) != 4 {
		t.Fatalf("expected 4 open facturen after restart, got %d", len(facs))
	}
	var foundK1, foundK2 bool
	for _, f := range facs {
		if f.KlantID == 1 {
			foundK1 = true
			if math.Abs(f.SubtotaalEuro-114.75) > 1e-6 || math.Abs(f.KortingEuro-5.00) > 1e-6 || math.Abs(f.TotaalEuro-109.75) > 1e-6 {
				t.Fatalf("unexpected klant 1 MB invoice totals: %+v", f)
			}
			if domain.FormatDatum(f.StartDate) != "2026-12-01" || domain.FormatDatum(f.EndDate) != "2026-12-31" {
				t.Fatalf("unexpected klant 1 MB period: %s..%s", f.StartDate, f.EndDate)
			}
			if err := svc2.MarkeerFactuurBetaald(f.ID, "", "2026-12-18"); err != nil {
				t.Fatalf("MarkeerFactuurBetaald: %v", err)
			}
		}
		if f.KlantID == 2 {
			foundK2 = true
			if math.Abs(f.SubtotaalEuro-19.00) > 1e-6 || math.Abs(f.KortingEuro-0.0) > 1e-6 || math.Abs(f.TotaalEuro-19.00) > 1e-6 {
				t.Fatalf("unexpected klant 2 WB invoice totals: %+v", f)
			}
			if domain.FormatDatum(f.StartDate) != "2026-12-14" || domain.FormatDatum(f.EndDate) != "2026-12-20" {
				t.Fatalf("unexpected klant 2 WB period: %s..%s", f.StartDate, f.EndDate)
			}
		}
	}
	if !foundK1 || !foundK2 {
		t.Fatalf("missing generated invoices: k1=%v k2=%v", foundK1, foundK2)
	}

	// Reopen again to confirm MarkeerFactuurBetaald persisted (using default betaalmethode "Incasso").
	st3, err := store.Open(homeDir)
	if err != nil {
		t.Fatalf("reopen 3: %v", err)
	}
	svc3 := service.New(st3)
	openAfter, _ := svc3.ListFacturen(true)
	if len(openAfter) != 3 {
		t.Fatalf("expected 3 open facturen after paying 1, got %d", len(openAfter))
	}
	allAfter, _ := svc3.ListFacturen(false)
	for _, f := range allAfter {
		if f.KlantID == 1 && (!f.Betaald || f.Betaalmethode != "Incasso") {
			t.Fatalf("expected klant 1 invoice paid with Incasso, got %+v", f)
		}
	}

	// ExportFacturenExcel returns valid PK zip OOXML.
	xlsxBytes, err := svc3.ExportFacturenExcel("2026-12-01", "2026-12-31", false)
	if err != nil {
		t.Fatalf("ExportFacturenExcel: %v", err)
	}
	if !bytes.HasPrefix(xlsxBytes, []byte("PK")) {
		t.Fatalf("expected PK zip prefix")
	}
	zr, err := zip.NewReader(bytes.NewReader(xlsxBytes), int64(len(xlsxBytes)))
	if err != nil {
		t.Fatalf("invalid xlsx zip: %v", err)
	}
	var hasSheet1 bool
	for _, zf := range zr.File {
		if zf.Name == "xl/worksheets/sheet1.xml" {
			hasSheet1 = true
			rc, err := zf.Open()
			if err != nil {
				t.Fatalf("open sheet1: %v", err)
			}
			b, _ := io.ReadAll(rc)
			_ = rc.Close()
			if !strings.Contains(string(b), "Bakker") {
				t.Fatalf("expected Bakker in exported sheet1.xml")
			}
		}
	}
	if !hasSheet1 {
		t.Fatalf("missing xl/worksheets/sheet1.xml in xlsx")
	}
}

func TestHTTPContractAuthETagAndIfMatch(t *testing.T) {
	t.Setenv("VELDT_INSECURE_COOKIES", "1")
	tierDir, homeDir := seedTestHome(t, true)
	st, err := store.Open(tierDir)
	if err != nil {
		t.Fatalf("open: %v", err)
	}
	srv := httptest.NewServer(server.New(st))
	defer srv.Close()

	// Healthz.
	resp, err := http.Get(srv.URL + "/healthz")
	if err != nil || resp.StatusCode != 200 {
		t.Fatalf("healthz failed: err=%v status=%v", err, resp)
	}
	_ = resp.Body.Close()

	client := &http.Client{
		CheckRedirect: func(_ *http.Request, _ []*http.Request) error {
			return http.ErrUseLastResponse
		},
	}

	// Unauthenticated -> 401.
	req, _ := http.NewRequest("POST", srv.URL+"/api/v1/operations/ListKlanten", strings.NewReader(`{}`))
	req.Header.Set("X-Veldt-Request", "1")
	resp, _ = client.Do(req)
	if resp.StatusCode != 401 {
		t.Fatalf("expected 401 unauth, got %d", resp.StatusCode)
	}
	_ = resp.Body.Close()

	// Login with mismatched Origin -> 403.
	form := url.Values{"username": {"admin"}, "password": {testPassword}}
	req, _ = http.NewRequest("POST", srv.URL+"/login", strings.NewReader(form.Encode()))
	req.Header.Set("Content-Type", "application/x-www-form-urlencoded")
	req.Header.Set("Origin", "http://evil.example")
	resp, _ = client.Do(req)
	if resp.StatusCode != 403 {
		t.Fatalf("expected 403 bad origin on login, got %d", resp.StatusCode)
	}
	_ = resp.Body.Close()

	// Login success -> 303 + veldt_session cookie.
	req, _ = http.NewRequest("POST", srv.URL+"/login", strings.NewReader(form.Encode()))
	req.Header.Set("Content-Type", "application/x-www-form-urlencoded")
	req.Header.Set("Origin", srv.URL)
	resp, err = client.Do(req)
	if err != nil {
		t.Fatalf("login: %v", err)
	}
	_ = resp.Body.Close()
	if resp.StatusCode != http.StatusSeeOther || resp.Header.Get("Location") != "/" {
		t.Fatalf("expected 303 -> /, got %d %q", resp.StatusCode, resp.Header.Get("Location"))
	}
	var sessCookie *http.Cookie
	for _, c := range resp.Cookies() {
		if c.Name == "veldt_session" {
			sessCookie = c
		}
	}
	if sessCookie == nil || sessCookie.Value == "" {
		t.Fatalf("missing veldt_session cookie")
	}

	// Missing X-Veldt-Request -> 403.
	req, _ = http.NewRequest("POST", srv.URL+"/api/v1/operations/ListKlanten", strings.NewReader(`{}`))
	req.AddCookie(sessCookie)
	resp, _ = client.Do(req)
	if resp.StatusCode != 403 {
		t.Fatalf("expected 403 missing header, got %d", resp.StatusCode)
	}
	_ = resp.Body.Close()

	// Bad Referer -> 403.
	req, _ = http.NewRequest("POST", srv.URL+"/api/v1/operations/ListKlanten", strings.NewReader(`{}`))
	req.AddCookie(sessCookie)
	req.Header.Set("X-Veldt-Request", "1")
	req.Header.Set("Referer", "http://evil.example/page")
	resp, _ = client.Do(req)
	if resp.StatusCode != 403 {
		t.Fatalf("expected 403 bad referer, got %d", resp.StatusCode)
	}
	_ = resp.Body.Close()

	// Valid read -> 200 + ETag.
	req, _ = http.NewRequest("POST", srv.URL+"/api/v1/operations/ListKlanten", strings.NewReader(`{"zoek":"Bakker","alleenActief":true}`))
	req.AddCookie(sessCookie)
	req.Header.Set("X-Veldt-Request", "1")
	req.Header.Set("Origin", srv.URL)
	resp, err = client.Do(req)
	if err != nil {
		t.Fatalf("ListKlanten: %v", err)
	}
	etag1 := resp.Header.Get("ETag")
	raw, _ := io.ReadAll(resp.Body)
	_ = resp.Body.Close()
	if resp.StatusCode != 200 || etag1 == "" {
		t.Fatalf("expected 200 + ETag, got %d etag=%q body=%s", resp.StatusCode, etag1, raw)
	}
	var wrap struct {
		Data []domain.Klant `json:"data"`
	}
	if err := json.Unmarshal(raw, &wrap); err != nil || len(wrap.Data) != 1 || wrap.Data[0].Achternaam != "Bakker" {
		t.Fatalf("unexpected ListKlanten response: err=%v body=%s", err, raw)
	}

	// Write bumps ETag.
	req, _ = http.NewRequest("POST", srv.URL+"/api/v1/operations/SaveKlant", strings.NewReader(`{"k":{"achternaam":"Nieuw","voornaam":"Test","betaaltype":"WB"}}`))
	req.AddCookie(sessCookie)
	req.Header.Set("X-Veldt-Request", "1")
	req.Header.Set("Origin", srv.URL)
	req.Header.Set("If-Match", etag1)
	resp, err = client.Do(req)
	if err != nil {
		t.Fatalf("SaveKlant: %v", err)
	}
	etag2 := resp.Header.Get("ETag")
	_ = resp.Body.Close()
	if resp.StatusCode != 200 || etag2 == etag1 {
		t.Fatalf("expected 200 and bumped ETag (%s -> %s), got %d", etag1, etag2, resp.StatusCode)
	}

	// Stale If-Match -> 409 conflict.
	req, _ = http.NewRequest("POST", srv.URL+"/api/v1/operations/SaveKlant", strings.NewReader(`{"k":{"achternaam":"Stale"}}`))
	req.AddCookie(sessCookie)
	req.Header.Set("X-Veldt-Request", "1")
	req.Header.Set("Origin", srv.URL)
	req.Header.Set("If-Match", etag1)
	resp, err = client.Do(req)
	if err != nil {
		t.Fatalf("stale SaveKlant: %v", err)
	}
	conflictBody, _ := io.ReadAll(resp.Body)
	_ = resp.Body.Close()
	if resp.StatusCode != http.StatusConflict || !strings.Contains(string(conflictBody), `"code":"conflict"`) {
		t.Fatalf("expected 409 conflict, got %d body=%s", resp.StatusCode, conflictBody)
	}

	// ExportFacturenExcel over HTTP returns xlsx content-type and PK zip bytes.
	req, _ = http.NewRequest("POST", srv.URL+"/api/v1/operations/ExportFacturenExcel", strings.NewReader(`{"van":"2026-12-01","tot":"2026-12-31","alleenOpen":false}`))
	req.AddCookie(sessCookie)
	req.Header.Set("X-Veldt-Request", "1")
	resp, err = client.Do(req)
	if err != nil {
		t.Fatalf("ExportFacturenExcel: %v", err)
	}
	expBytes, _ := io.ReadAll(resp.Body)
	_ = resp.Body.Close()
	if resp.StatusCode != 200 || !bytes.HasPrefix(expBytes, []byte("PK")) || !strings.Contains(resp.Header.Get("Content-Type"), "spreadsheetml.sheet") {
		t.Fatalf("unexpected ExportFacturenExcel response: status=%d ct=%q len=%d", resp.StatusCode, resp.Header.Get("Content-Type"), len(expBytes))
	}

	// Verify auth event was appended to sub/auth/events.jsonl.
	authBytes, err := os.ReadFile(filepath.Join(homeDir, "sub", "auth", "events.jsonl"))
	if err != nil || !strings.Contains(string(authBytes), "auth.session_started") {
		t.Fatalf("expected auth.session_started in sub/auth/events.jsonl")
	}

	// Logout ends session.
	req, _ = http.NewRequest("POST", srv.URL+"/logout", nil)
	req.AddCookie(sessCookie)
	req.Header.Set("Origin", srv.URL)
	resp, _ = client.Do(req)
	_ = resp.Body.Close()

	req, _ = http.NewRequest("POST", srv.URL+"/api/v1/operations/ListKlanten", strings.NewReader(`{}`))
	req.AddCookie(sessCookie)
	req.Header.Set("X-Veldt-Request", "1")
	resp, _ = client.Do(req)
	_ = resp.Body.Close()
	if resp.StatusCode != 401 {
		t.Fatalf("expected 401 after logout, got %d", resp.StatusCode)
	}
}
