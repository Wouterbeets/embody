package service

import (
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"fmt"
	"math"
	"sort"
	"strings"
	"time"

	"veldt-events/internal/domain"
	"veldt-events/internal/store"
	"veldt-events/internal/xlsx"
)

type Service struct {
	Store *store.Store
}

func New(st *store.Store) *Service {
	return &Service{Store: st}
}

// ---------- Producten ----------

func (s *Service) ListProducttypen(alleenActief bool) ([]domain.Producttype, error) {
	return s.Store.ListProducttypen(alleenActief), nil
}

// ---------- Klanten ----------

func (s *Service) ListKlanten(zoek string, alleenActief bool) ([]domain.Klant, error) {
	return s.Store.ListKlanten(zoek, alleenActief), nil
}

func (s *Service) GetKlant(id int64) (domain.Klant, error) {
	return s.Store.GetKlant(id)
}

func (s *Service) SaveKlant(k domain.Klant) (int64, error) {
	if k.Achternaam == "" {
		return 0, fmt.Errorf("achternaam is verplicht")
	}
	if k.Betaaltype != "" && len(k.Betaaltype) == 2 {
		k.Betaaltype = domain.Betaaltype([]byte{toUpper(k.Betaaltype[0]), toUpper(k.Betaaltype[1])})
	} else if k.Betaaltype == "" {
		k.Betaaltype = domain.BetaalWB
	}
	if k.FactuurAdres.Straat == "" {
		k.FactuurAdres = k.BezorgAdres
	}
	if k.ID == 0 {
		k.Actief = true
		if k.StartDatum.IsZero() {
			now := time.Now().UTC()
			k.StartDatum = time.Date(now.Year(), now.Month(), now.Day(), 0, 0, 0, 0, time.UTC)
		}
	}
	if k.ID > 0 {
		if prev, err := s.Store.GetKlant(k.ID); err == nil && prev.BezorggebiedID != k.BezorggebiedID && k.VolgordeRoute == prev.VolgordeRoute {
			k.VolgordeRoute = 0
		}
	}
	return s.Store.SaveKlant(k)
}

func toUpper(c byte) byte {
	if c >= 'a' && c <= 'z' {
		return c - 32
	}
	return c
}

// ---------- Oude klanten ----------

type OudeKlantLijst struct {
	Items  []domain.OudeKlant `json:"items"`
	Totaal int                `json:"totaal"`
}

func (s *Service) ListOudeKlanten(f domain.OudeKlantFilter) (OudeKlantLijst, error) {
	items, totaal := s.Store.ListOudeKlanten(f)
	if items == nil {
		items = []domain.OudeKlant{}
	}
	return OudeKlantLijst{Items: items, Totaal: totaal}, nil
}

// ---------- Bestellingen ----------

type BestellingInvoer struct {
	ID                int64    `json:"id"`
	KlantID           int64    `json:"klantId"`
	Datum             string   `json:"datum"`
	ProducttypeID     int64    `json:"producttypeId"`
	Aantal            int      `json:"aantal"`
	BoxTerug          bool     `json:"boxTerug"`
	OpmerkingKeuken   string   `json:"opmerkingKeuken"`
	OpmerkingBezorger string   `json:"opmerkingBezorger"`
	PrijsEuro         *float64 `json:"prijsEuro,omitempty"`
}

func (s *Service) ListBestellingen(van, tot string, klantID int64) ([]domain.Bestelling, error) {
	return s.Store.ListBestellingen(van, tot, klantID), nil
}

func (s *Service) SaveBestelling(in BestellingInvoer) (int64, error) {
	if in.KlantID == 0 {
		return 0, fmt.Errorf("klant is verplicht")
	}
	if in.ProducttypeID == 0 {
		return 0, fmt.Errorf("product is verplicht")
	}
	if in.Aantal <= 0 {
		in.Aantal = 1
	}
	datum, err := domain.ParseDatum(in.Datum)
	if err != nil {
		return 0, fmt.Errorf("ongeldige datum: %w", err)
	}
	if domain.WeekdayISO(datum) > 5 {
		return 0, fmt.Errorf("bestellingen zijn alleen toegestaan van maandag t/m vrijdag")
	}
	if in.ID > 0 {
		old, err := s.Store.GetBestelling(in.ID)
		if err != nil {
			return 0, fmt.Errorf("bestelling niet gevonden")
		}
		if s.Store.BestellingGefactureerd(in.ID) {
			return 0, fmt.Errorf("bestelling is al gefactureerd")
		}
		if s.Store.DatumGefactureerd(in.KlantID, in.Datum) {
			return 0, fmt.Errorf("doeldatum is al gefactureerd")
		}
		if old.KlantID != in.KlantID && s.Store.DatumGefactureerd(old.KlantID, domain.FormatDatum(old.Datum)) {
			return 0, fmt.Errorf("bestaande bestelling is al gefactureerd")
		}
	} else if s.Store.DatumGefactureerd(in.KlantID, in.Datum) {
		return 0, fmt.Errorf("datum is al gefactureerd")
	}
	prod, err := s.Store.GetProducttype(in.ProducttypeID)
	if err != nil {
		return 0, fmt.Errorf("product niet gevonden: %w", err)
	}
	prijs := domain.PrijsUitProducttype(prod, in.Aantal)
	if in.PrijsEuro != nil {
		prijs = *in.PrijsEuro
	}
	b := domain.Bestelling{
		ID:                in.ID,
		KlantID:           in.KlantID,
		Datum:             datum,
		ProducttypeID:     in.ProducttypeID,
		Aantal:            in.Aantal,
		PrijsEuro:         prijs,
		BoxTerug:          in.BoxTerug,
		OpmerkingKeuken:   in.OpmerkingKeuken,
		OpmerkingBezorger: in.OpmerkingBezorger,
	}
	return s.Store.SaveBestelling(b)
}

func (s *Service) DeleteBestelling(id int64) error {
	if s.Store.BestellingGefactureerd(id) {
		return fmt.Errorf("bestelling is al gefactureerd")
	}
	return s.Store.DeleteBestelling(id)
}

type WeekbestellingenInvoer struct {
	KlantID  int64              `json:"klantId"`
	RefDatum string             `json:"refDatum"`
	Regels   []BestellingInvoer `json:"regels"`
	Revision string             `json:"revision"`
}

type WeekbestellingenDTO struct {
	WeekStart string              `json:"weekStart"`
	Regels    []domain.Bestelling `json:"regels"`
	Revision  string              `json:"revision"`
}

type WeekbestellingenResult struct {
	WeekStart string `json:"weekStart"`
	Revision  string `json:"revision"`
}

type PreparedWeekWrite struct {
	WeekStart string
	FinalRows []domain.Bestelling
	Deletes   []int64
	Payload   []byte
}

func weekWerkdagen(refDatum string) (time.Time, string, error) {
	d, err := domain.ParseDatum(refDatum)
	if err != nil {
		return time.Time{}, "", fmt.Errorf("ongeldige datum: %w", err)
	}
	ws := domain.WeekStartMaandag(d)
	return ws, domain.FormatDatum(ws), nil
}

func revisionBestellingen(rows []domain.Bestelling) string {
	cp := make([]domain.Bestelling, len(rows))
	copy(cp, rows)
	sort.Slice(cp, func(i, j int) bool {
		if cp[i].ID != cp[j].ID {
			return cp[i].ID < cp[j].ID
		}
		return cp[i].Datum.Before(cp[j].Datum)
	})
	b, _ := json.Marshal(cp)
	h := sha256.Sum256(b)
	return hex.EncodeToString(h[:])
}

func (s *Service) GetWeekbestellingen(refDatum string, klantID int64) (WeekbestellingenDTO, error) {
	ws, wsStr, err := weekWerkdagen(refDatum)
	if err != nil {
		return WeekbestellingenDTO{}, err
	}
	if klantID <= 0 {
		return WeekbestellingenDTO{}, fmt.Errorf("klant is verplicht")
	}
	rows := s.Store.ListBestellingen(wsStr, domain.FormatDatum(ws.AddDate(0, 0, 4)), klantID)
	return WeekbestellingenDTO{
		WeekStart: wsStr,
		Regels:    rows,
		Revision:  revisionBestellingen(rows),
	}, nil
}

func (s *Service) GetWeekstatistiek(refDatum string) (domain.Weekstatistiek, error) {
	ws, _, err := weekWerkdagen(refDatum)
	if err != nil {
		return domain.Weekstatistiek{}, err
	}
	return s.Store.BuildWeekstatistiek(ws), nil
}

// PrepareWeekbestellingen validates and encodes a SaveWeekbestellingen write under Store.Mu.Lock.
func (s *Service) PrepareWeekbestellingen(in WeekbestellingenInvoer) (*PreparedWeekWrite, error) {
	ws, wsStr, err := weekWerkdagen(in.RefDatum)
	if err != nil {
		return nil, err
	}
	if in.KlantID <= 0 {
		return nil, fmt.Errorf("klant is verplicht")
	}
	if strings.TrimSpace(in.Revision) == "" {
		return nil, fmt.Errorf("revision is verplicht")
	}
	if _, err := s.Store.GetKlant(in.KlantID); err != nil {
		return nil, fmt.Errorf("klant niet gevonden")
	}
	end := ws.AddDate(0, 0, 4)
	endStr := domain.FormatDatum(end)
	current := s.Store.ListBestellingen(wsStr, endStr, in.KlantID)
	if got := revisionBestellingen(current); got != in.Revision {
		return nil, fmt.Errorf("weekbestellingen zijn intussen gewijzigd; laad opnieuw")
	}
	currentByID := make(map[int64]domain.Bestelling, len(current))
	for _, b := range current {
		currentByID[b.ID] = b
	}
	seen := make(map[int64]bool, len(in.Regels))
	rows := make([]domain.Bestelling, 0, len(in.Regels))
	for _, r := range in.Regels {
		if r.KlantID != 0 && r.KlantID != in.KlantID {
			return nil, fmt.Errorf("regel hoort bij een andere klant")
		}
		d, err := domain.ParseDatum(r.Datum)
		if err != nil {
			return nil, fmt.Errorf("ongeldige regel-datum: %w", err)
		}
		if d.Before(ws) || d.After(end) || domain.WeekdayISO(d) > 5 {
			return nil, fmt.Errorf("weekbestellingen mogen alleen maandag t/m vrijdag van dezelfde week bevatten")
		}
		if r.ProducttypeID <= 0 {
			return nil, fmt.Errorf("product is verplicht")
		}
		prod, err := s.Store.GetProducttype(r.ProducttypeID)
		if err != nil {
			return nil, fmt.Errorf("product niet gevonden")
		}
		if r.Aantal <= 0 {
			return nil, fmt.Errorf("aantal moet groter dan nul zijn")
		}
		b := domain.Bestelling{
			ID:                r.ID,
			KlantID:           in.KlantID,
			Datum:             d,
			ProducttypeID:     r.ProducttypeID,
			Aantal:            r.Aantal,
			BoxTerug:          r.BoxTerug,
			OpmerkingKeuken:   r.OpmerkingKeuken,
			OpmerkingBezorger: r.OpmerkingBezorger,
		}
		if r.ID > 0 {
			old, ok := currentByID[r.ID]
			if !ok {
				return nil, fmt.Errorf("bestelling %d hoort niet bij deze week", r.ID)
			}
			if seen[r.ID] {
				return nil, fmt.Errorf("bestelling %d staat dubbel", r.ID)
			}
			seen[r.ID] = true
			if !prod.Actief && old.ProducttypeID != r.ProducttypeID {
				return nil, fmt.Errorf("product is niet actief")
			}
			if s.Store.BestellingGefactureerd(r.ID) {
				if !old.Datum.Equal(b.Datum) || old.ProducttypeID != b.ProducttypeID || old.Aantal != b.Aantal || old.BoxTerug != b.BoxTerug || old.OpmerkingKeuken != b.OpmerkingKeuken || old.OpmerkingBezorger != b.OpmerkingBezorger {
					return nil, fmt.Errorf("bestelling %d is al gefactureerd", r.ID)
				}
				rows = append(rows, old)
				continue
			}
			if s.Store.DatumGefactureerd(in.KlantID, r.Datum) {
				return nil, fmt.Errorf("datum %s is al gefactureerd", r.Datum)
			}
			// Keep historical unit price when producttypeId is unchanged.
			if old.ProducttypeID == r.ProducttypeID {
				unit := old.PrijsEuro / float64(maxInt(old.Aantal, 1))
				b.PrijsEuro = domain.RegelPrijs(unit, b.Aantal)
			} else {
				b.PrijsEuro = domain.PrijsUitProducttype(prod, b.Aantal)
			}
		} else {
			if !prod.Actief {
				return nil, fmt.Errorf("product is niet actief")
			}
			if s.Store.DatumGefactureerd(in.KlantID, r.Datum) {
				return nil, fmt.Errorf("datum %s is al gefactureerd", r.Datum)
			}
			b.PrijsEuro = domain.PrijsUitProducttype(prod, b.Aantal)
		}
		rows = append(rows, b)
	}
	var deletes []int64
	for _, old := range current {
		if seen[old.ID] {
			continue
		}
		if s.Store.BestellingGefactureerd(old.ID) {
			return nil, fmt.Errorf("bestelling %d is al gefactureerd en mag niet verwijderd worden", old.ID)
		}
		deletes = append(deletes, old.ID)
	}
	finalRows, payload := s.Store.PrepareReplaceWeekBestellingen(in.KlantID, wsStr, rows, deletes)
	return &PreparedWeekWrite{
		WeekStart: wsStr,
		FinalRows: finalRows,
		Deletes:   deletes,
		Payload:   payload,
	}, nil
}

func (s *Service) SaveWeekbestellingen(in WeekbestellingenInvoer) (WeekbestellingenResult, error) {
	prep, err := s.PrepareWeekbestellingen(in)
	if err != nil {
		return WeekbestellingenResult{}, err
	}
	if err := s.Store.AppendOrdersRaw("bestellingen.week", prep.Payload); err != nil {
		return WeekbestellingenResult{}, err
	}
	s.Store.ApplyReplaceWeekBestellingen(prep.FinalRows, prep.Deletes)
	return WeekbestellingenResult{WeekStart: prep.WeekStart, Revision: revisionBestellingen(prep.FinalRows)}, nil
}

// RevisionBestellingen computes the canonical optimistic-concurrency revision hash.
func RevisionBestellingen(rows []domain.Bestelling) string {
	return revisionBestellingen(rows)
}

func maxInt(a, b int) int {
	if a > b {
		return a
	}
	return b
}

// ---------- Kooklijst & Routelijst ----------

func (s *Service) KookLijst(datum, modus string) ([]domain.KookRegel, domain.Periode, error) {
	d, err := domain.ParseDatum(datum)
	if err != nil {
		return nil, domain.Periode{}, fmt.Errorf("ongeldige datum: %w", err)
	}
	var p domain.Periode
	var regels []domain.KookRegel
	switch strings.ToLower(strings.TrimSpace(modus)) {
	case "week":
		p = domain.WeekPeriode(d)
		regels = s.Store.BuildKookLijst(d, true)
		wsStr := domain.FormatDatum(p.StartDate)
		tw := s.Store.ListWeekmenuToewijzingen(wsStr)
		tw = append(tw, s.Store.ListWeekmenuVasteEnDagtoewijzingen(wsStr)...)
		regels = domain.VerrijkKookMetWeekmenu(regels, tw)
		return regels, p, nil
	default:
		p = domain.Periode{StartDate: d, EndDate: d}
		regels = s.Store.BuildKookLijst(d, false)
		wsStr := domain.FormatDatum(domain.WeekStartMaandag(d))
		tw := s.Store.ListWeekmenuToewijzingen(wsStr)
		tw = append(tw, s.Store.ListWeekmenuVasteEnDagtoewijzingen(wsStr)...)
		regels = domain.VerrijkKookMetWeekmenu(regels, tw)
		return regels, p, nil
	}
}

func (s *Service) RouteLijst(datum string) ([]domain.RouteRegel, error) {
	d, err := domain.ParseDatum(datum)
	if err != nil {
		return nil, fmt.Errorf("ongeldige datum: %w", err)
	}
	return s.Store.BuildRouteLijst(d), nil
}

// ---------- Facturen ----------

type FactuurGeneratieResultaat struct {
	Aangemaakt   int      `json:"aangemaakt"`
	Overgeslagen int      `json:"overgeslagen"`
	FactuurIDs   []int64  `json:"factuurIds"`
	Meldingen    []string `json:"meldingen"`
}

func (s *Service) GenereerFacturenVoorDatum(refDatum string) (FactuurGeneratieResultaat, error) {
	res := FactuurGeneratieResultaat{
		FactuurIDs: []int64{},
		Meldingen:  []string{},
	}
	ref, err := domain.ParseDatum(refDatum)
	if err != nil {
		return res, fmt.Errorf("ongeldige datum: %w", err)
	}
	staffels := s.Store.ListKortingStaffels()
	klanten := s.Store.ListKlanten("", true)

	// Precompute week & maand periods once!
	weekP := domain.WeekPeriode(ref)
	weekSD := store.TimeToDay(weekP.StartDate)
	weekED := store.TimeToDay(weekP.EndDate)
	maandP := domain.MaandPeriode(ref)
	maandSD := store.TimeToDay(maandP.StartDate)
	maandED := store.TimeToDay(maandP.EndDate)

	batch := make([]domain.Factuur, 0, len(klanten))
	klantNames := make([]string, 0, len(klanten))

	for _, k := range klanten {
		periode := weekP
		sd, ed := weekSD, weekED
		if k.Betaaltype.IsMaand() {
			periode = maandP
			sd, ed = maandSD, maandED
		}

		if s.Store.HeeftFactuurVoorDays(k.ID, sd, ed) {
			res.Overgeslagen++
			continue
		}
		count, menuAantal, sub := s.Store.BillingTotalsForKlant(k.ID, sd, ed)
		if count == 0 {
			continue
		}
		korting := domain.BerekenVasteKlantKorting(k.VasteKlant, menuAantal, staffels)
		if korting < 0 {
			korting = 0
		}
		kort := math.Round(korting*100) / 100
		tot := math.Round((sub-kort)*100) / 100
		if tot < 0 {
			tot = 0
		}
		f := domain.BouwFactuur(k.ID, periode, sub, kort, tot)
		batch = append(batch, f)
		klantNames = append(klantNames, k.WeergaveNaam())
	}

	if len(batch) == 0 {
		return res, nil
	}
	// Single durable write + single fsync for the entire billing batch!
	ids, err := s.Store.InsertFacturen(batch)
	if err != nil {
		return res, err
	}
	res.Aangemaakt = len(ids)
	res.FactuurIDs = ids
	res.Meldingen = make([]string, len(ids))
	for i, id := range ids {
		res.Meldingen[i] = fmt.Sprintf("Factuur #%d voor %s: €%.2f (korting €%.2f)", id, klantNames[i], batch[i].TotaalEuro, batch[i].KortingEuro)
	}
	return res, nil
}

func (s *Service) ListFacturen(alleenOpen bool) ([]domain.Factuur, error) {
	return s.Store.ListFacturen(alleenOpen), nil
}

func (s *Service) MarkeerFactuurBetaald(id int64, methode, datum string) error {
	if methode == "" {
		if f, err := s.Store.GetFactuur(id); err == nil && f.KlantID > 0 {
			if k, err := s.Store.GetKlant(f.KlantID); err == nil && k.BetaalmethodeDefaultID > 0 {
				if naam := s.Store.NaamVanBetaalmethode(k.BetaalmethodeDefaultID); naam != "" {
					methode = naam
				}
			}
		}
	}
	if methode == "" {
		methode = "bank"
	}
	d := time.Now().UTC()
	if datum != "" {
		var err error
		d, err = domain.ParseDatum(datum)
		if err != nil {
			return err
		}
	}
	return s.Store.MarkeerFactuurBetaald(id, methode, d)
}

// PrepareExportFacturenExcel gathers rows under the caller's read lock so
// XML building and DEFLATE compression can run completely lock-free.
func (s *Service) PrepareExportFacturenExcel(van, tot string, alleenOpen bool) ([]xlsx.FactuurRij, error) {
	if van != "" {
		if _, err := domain.ParseDatum(van); err != nil {
			return nil, fmt.Errorf("ongeldige van-datum")
		}
	}
	if tot != "" {
		if _, err := domain.ParseDatum(tot); err != nil {
			return nil, fmt.Errorf("ongeldige tot-datum")
		}
	}
	filtered := s.Store.ListFacturenRange(van, tot, alleenOpen)
	rijen := make([]xlsx.FactuurRij, 0, len(filtered))
	for _, f := range filtered {
		k, _ := s.Store.GetKlant(f.KlantID)
		plaats := k.FactuurAdres.Plaats
		if plaats == "" {
			plaats = k.BezorgAdres.Plaats
		}
		rijen = append(rijen, xlsx.FactuurRij{
			Factuur:    f,
			KlantNaam:  strings.TrimSpace(k.WeergaveNaam()),
			Betaaltype: string(k.Betaaltype),
			Plaats:     plaats,
		})
	}
	return rijen, nil
}

func (s *Service) ExportFacturenExcel(van, tot string, alleenOpen bool) ([]byte, error) {
	rijen, err := s.PrepareExportFacturenExcel(van, tot, alleenOpen)
	if err != nil {
		return nil, err
	}
	return xlsx.ExportFacturen(rijen, van, tot, alleenOpen)
}
