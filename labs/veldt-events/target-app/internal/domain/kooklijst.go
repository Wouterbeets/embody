package domain

import (
	"sort"
	"time"
)

type KookRegel struct {
	Datum         time.Time `json:"datum,omitempty"`
	ProducttypeID int64     `json:"producttypeId"`
	Code          string    `json:"code"`
	Naam          string    `json:"naam"`
	Aantal        int       `json:"aantal"`
	IsMenu        bool      `json:"isMenu"`
	IsKlein       bool      `json:"isKlein"`
	IsBijgerecht  bool      `json:"isBijgerecht"`
	IsGratis      bool      `json:"isGratis"`
}

type KookDagBlok struct {
	Datum  time.Time   `json:"datum"`
	Regels []KookRegel `json:"regels"`
}

func BouwKookLijst(regels []BestellingMetContext) []KookRegel {
	return bouwKook(regels, false)
}

func BouwKookLijstPerDag(regels []BestellingMetContext) []KookRegel {
	return bouwKook(regels, true)
}

func GroepeerKookPerDag(regels []KookRegel) []KookDagBlok {
	if len(regels) == 0 {
		return nil
	}
	var out []KookDagBlok
	var cur *KookDagBlok
	for _, r := range regels {
		d := dateOnly(r.Datum)
		if cur == nil || !cur.Datum.Equal(d) {
			out = append(out, KookDagBlok{Datum: d})
			cur = &out[len(out)-1]
		}
		cur.Regels = append(cur.Regels, r)
	}
	return out
}

func bouwKook(regels []BestellingMetContext, perDag bool) []KookRegel {
	type key struct {
		day string
		pid int64
	}
	acc := map[key]*KookRegel{}
	for _, r := range regels {
		if r.Aantal <= 0 {
			continue
		}
		pid := r.Product.ID
		if pid == 0 {
			pid = r.ProducttypeID
		}
		k := key{pid: pid}
		var dag time.Time
		if perDag {
			dag = dateOnly(r.Datum)
			k.day = FormatDatum(dag)
		}
		a, ok := acc[k]
		if !ok {
			naam := r.Product.Naam
			if naam == "" {
				naam = r.Product.Code
			}
			if r.Product.IsKlein && naam != "" && !containsFold(naam, "klein") {
				naam = naam + " Klein"
			}
			a = &KookRegel{
				Datum:         dag,
				ProducttypeID: pid,
				Code:          r.Product.Code,
				Naam:          naam,
				IsMenu:        r.Product.IsMenu,
				IsKlein:       r.Product.IsKlein,
				IsBijgerecht:  r.Product.IsBijgerecht,
				IsGratis:      r.Product.IsGratis,
			}
			acc[k] = a
		}
		a.Aantal += r.Aantal
	}
	out := make([]KookRegel, 0, len(acc))
	for _, v := range acc {
		out = append(out, *v)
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
		pi, pj := prioKook(out[i]), prioKook(out[j])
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

func prioKook(r KookRegel) int {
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

func containsFold(s, sub string) bool {
	return len(s) >= len(sub) && (s == sub ||
		len(sub) == 0 ||
		indexFold(s, sub) >= 0)
}

func indexFold(s, sub string) int {
	ls, lsub := len(s), len(sub)
	if lsub == 0 {
		return 0
	}
	for i := 0; i+lsub <= ls; i++ {
		ok := true
		for j := 0; j < lsub; j++ {
			a, b := s[i+j], sub[j]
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
			return i
		}
	}
	return -1
}
