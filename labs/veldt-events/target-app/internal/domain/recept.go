package domain

import (
	"strings"
	"time"
)

type MenuSlot string

const (
	SlotA MenuSlot = "A"
	SlotB MenuSlot = "B"
	SlotD MenuSlot = "D"
)

func (s MenuSlot) Geldig() bool {
	return s == SlotA || s == SlotB || s == SlotD
}

type Recept struct {
	ID           int64  `json:"id"`
	Naam         string `json:"naam"`
	Omschrijving string `json:"omschrijving"`
	Actief       bool   `json:"actief"`
}

type Betaalmethode struct {
	ID     int64  `json:"id"`
	Naam   string `json:"naam"`
	Actief bool   `json:"actief"`
}

type WeekmenuToewijzing struct {
	ID        int64     `json:"id"`
	WeekStart time.Time `json:"weekStart"`
	Weekday   int       `json:"weekday"`
	Slot      MenuSlot  `json:"slot"`
	ReceptID  int64     `json:"receptId"`
	Recept    *Recept   `json:"recept,omitempty"`
}

type Weekmenu struct {
	WeekStart    time.Time            `json:"weekStart"`
	Notitie      string               `json:"notitie"`
	Toewijzingen []WeekmenuToewijzing `json:"toewijzingen"`
}

func WeekStartMaandag(ref time.Time) time.Time {
	return WeekPeriode(ref).StartDate
}

func WeekdayISO(t time.Time) int {
	w := int(t.Weekday())
	if w == 0 {
		return 7
	}
	return w
}

func SlotVanProductCode(code string) (MenuSlot, bool) {
	switch strings.ToLower(strings.TrimSpace(code)) {
	case "a", "ap", "ga", "gap", "ka", "kap", "gka", "gkap":
		return SlotA, true
	case "b", "bp", "gb", "gbp", "kb", "kbp", "gkb", "gkbp", "pf", "gpf":
		return SlotB, true
	case "dag":
		return SlotD, true
	default:
		return "", false
	}
}

func ZoekToewijzing(lijst []WeekmenuToewijzing, weekStart time.Time, weekday int, slot MenuSlot) *WeekmenuToewijzing {
	ws := dateOnly(weekStart)
	for i := range lijst {
		t := &lijst[i]
		if dateOnly(t.WeekStart).Equal(ws) && t.Weekday == weekday && t.Slot == slot {
			return t
		}
	}
	return nil
}

func ResolveReceptVoorDag(lijst []WeekmenuToewijzing, dag time.Time, slot MenuSlot) *Recept {
	if !slot.Geldig() {
		return nil
	}
	ws := WeekStartMaandag(dag)
	wd := WeekdayISO(dag)
	t := ZoekToewijzing(lijst, ws, wd, slot)
	if t == nil && (slot == SlotA || slot == SlotB) {
		t = ZoekToewijzing(lijst, ws, 0, slot)
	}
	if t == nil || t.Recept == nil || t.ReceptID == 0 {
		return nil
	}
	return t.Recept
}

func KeukenProductNaam(productNaam, productCode string, recept *Recept) string {
	base := strings.TrimSpace(productNaam)
	if base == "" {
		base = productCode
	}
	if recept == nil || strings.TrimSpace(recept.Naam) == "" {
		return base
	}
	return base + " — " + strings.TrimSpace(recept.Naam)
}

func VerrijkKookMetWeekmenu(regels []KookRegel, toewijzingen []WeekmenuToewijzing) []KookRegel {
	if len(regels) == 0 || len(toewijzingen) == 0 {
		return regels
	}
	out := make([]KookRegel, len(regels))
	copy(out, regels)
	for i := range out {
		slot, ok := SlotVanProductCode(out[i].Code)
		if !ok {
			continue
		}
		dag := out[i].Datum
		if dag.IsZero() {
			continue
		}
		r := ResolveReceptVoorDag(toewijzingen, dag, slot)
		if r != nil {
			out[i].Naam = KeukenProductNaam(out[i].Naam, out[i].Code, r)
		}
	}
	return out
}
