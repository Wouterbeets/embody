package domain

import (
	"math"
	"time"
)

var weekDagLabels = []string{"Ma", "Di", "Wo", "Do", "Vr"}
var weekDagNamen = []string{"Maandag", "Dinsdag", "Woensdag", "Donderdag", "Vrijdag"}

type WeekDagStat struct {
	Datum      string  `json:"datum"`
	Weekday    int     `json:"weekday"`
	Label      string  `json:"label"`
	Naam       string  `json:"naam"`
	MenuA      int     `json:"menuA"`
	MenuB      int     `json:"menuB"`
	Daggerecht int     `json:"daggerecht"`
	Overig     int     `json:"overig"`
	Gerechten  int     `json:"gerechten"`
	Extra      int     `json:"extra"`
	Klanten    int     `json:"klanten"`
	OmzetEuro  float64 `json:"omzetEuro"`
}

const WeekOmzetVenster = 12

type WeekOmzetPunt struct {
	WeekStart string  `json:"weekStart"`
	WeekEind  string  `json:"weekEind"`
	OmzetEuro float64 `json:"omzetEuro"`
}

type Weekstatistiek struct {
	WeekStart  string          `json:"weekStart"`
	WeekEind   string          `json:"weekEind"`
	Dagen      []WeekDagStat   `json:"dagen"`
	MenuA      int             `json:"menuA"`
	MenuB      int             `json:"menuB"`
	Daggerecht int             `json:"daggerecht"`
	Overig     int             `json:"overig"`
	Gerechten  int             `json:"gerechten"`
	Extra      int             `json:"extra"`
	Klanten    int             `json:"klanten"`
	OmzetEuro  float64         `json:"omzetEuro"`
	OmzetReeks []WeekOmzetPunt `json:"omzetReeks"`
}

func BouwWeekstatistiek(weekStart time.Time, regels []BestellingMetContext) Weekstatistiek {
	ws := dateOnly(weekStart)
	out := Weekstatistiek{
		WeekStart: FormatDatum(ws),
		WeekEind:  FormatDatum(ws.AddDate(0, 0, 4)),
		Dagen:     make([]WeekDagStat, 5),
	}
	seenWeek := map[int64]struct{}{}
	seenDay := make([]map[int64]struct{}, 5)
	for i := 0; i < 5; i++ {
		d := ws.AddDate(0, 0, i)
		out.Dagen[i] = WeekDagStat{
			Datum:   FormatDatum(d),
			Weekday: i + 1,
			Label:   weekDagLabels[i],
			Naam:    weekDagNamen[i],
		}
		seenDay[i] = map[int64]struct{}{}
	}
	for _, r := range regels {
		if r.Aantal <= 0 {
			continue
		}
		day := dateOnly(r.Datum)
		idx := int(day.Sub(ws).Hours()/24 + 0.5)
		if idx < 0 || idx > 4 {
			continue
		}
		n := r.Aantal
		omzet := roundEuro(r.PrijsEuro)
		dag := &out.Dagen[idx]
		dag.OmzetEuro = roundEuro(dag.OmzetEuro + omzet)
		out.OmzetEuro = roundEuro(out.OmzetEuro + omzet)
		if r.KlantID != 0 {
			seenDay[idx][r.KlantID] = struct{}{}
			seenWeek[r.KlantID] = struct{}{}
		}
		code := r.Product.Code
		if code == "" {
			code = r.Product.Naam
		}
		if slot, ok := SlotVanProductCode(code); ok {
			switch slot {
			case SlotA:
				dag.MenuA += n
				out.MenuA += n
			case SlotB:
				dag.MenuB += n
				out.MenuB += n
			default:
				dag.Daggerecht += n
				out.Daggerecht += n
			}
			dag.Gerechten += n
			out.Gerechten += n
			continue
		}
		if r.Product.IsMenu {
			dag.Overig += n
			out.Overig += n
			dag.Gerechten += n
			out.Gerechten += n
			continue
		}
		dag.Extra += n
		out.Extra += n
	}
	for i := range out.Dagen {
		out.Dagen[i].Klanten = len(seenDay[i])
	}
	out.Klanten = len(seenWeek)
	return out
}

func roundEuro(v float64) float64 {
	return math.Round(v*100) / 100
}

func BouwWeekomzetReeks(eind time.Time, weken int, regels []Bestelling) []WeekOmzetPunt {
	if weken < 1 {
		weken = 1
	}
	eind = dateOnly(eind)
	acc := map[string]float64{}
	for _, r := range regels {
		if r.Aantal <= 0 || WeekdayISO(r.Datum) > 5 {
			continue
		}
		key := FormatDatum(WeekStartMaandag(r.Datum))
		acc[key] = roundEuro(acc[key] + r.PrijsEuro)
	}
	out := make([]WeekOmzetPunt, weken)
	for i := 0; i < weken; i++ {
		start := eind.AddDate(0, 0, -7*(weken-1-i))
		ws := FormatDatum(start)
		out[i] = WeekOmzetPunt{
			WeekStart: ws,
			WeekEind:  FormatDatum(start.AddDate(0, 0, 4)),
			OmzetEuro: acc[ws],
		}
	}
	return out
}
