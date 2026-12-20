package domain

import (
	"fmt"
	"sort"
	"strings"
	"time"
)

type BestellingMetContext struct {
	Bestelling
	Klant   Klant
	Product Producttype
	Gebied  Bezorggebied
}

func BouwRouteLijst(regels []BestellingMetContext) []RouteRegel {
	type key struct {
		klantID int64
	}
	type acc struct {
		klant          Klant
		gebied         Bezorggebied
		producten      []string
		printProducten []RouteProduct
		opm            []string
		box            bool
		aantal         int
	}
	m := map[key]*acc{}
	order := []key{}

	for _, r := range regels {
		k := key{klantID: r.KlantID}
		a, ok := m[k]
		if !ok {
			a = &acc{klant: r.Klant, gebied: r.Gebied}
			m[k] = a
			order = append(order, k)
		}
		label := r.Product.Naam
		if r.Aantal != 1 {
			label = fmt.Sprintf("%dx %s", r.Aantal, r.Product.Naam)
		}
		a.producten = append(a.producten, label)
		a.printProducten = append(a.printProducten, RouteProduct{Code: r.Product.Code, Naam: r.Product.Naam, Aantal: r.Aantal})
		if r.OpmerkingBezorger != "" {
			a.opm = append(a.opm, r.OpmerkingBezorger)
		}
		if r.BoxTerug {
			a.box = true
		}
		a.aantal++
	}

	sort.SliceStable(order, func(i, j int) bool {
		ai, aj := m[order[i]], m[order[j]]
		vi, vj := ai.gebied.VolgordeGebied, aj.gebied.VolgordeGebied
		if vi == 0 {
			vi = 1_000_000
		}
		if vj == 0 {
			vj = 1_000_000
		}
		if vi != vj {
			return vi < vj
		}
		if ai.klant.VolgordeRoute != aj.klant.VolgordeRoute {
			return ai.klant.VolgordeRoute < aj.klant.VolgordeRoute
		}
		return ai.klant.Achternaam < aj.klant.Achternaam
	})

	out := make([]RouteRegel, 0, len(order))
	for _, k := range order {
		a := m[k]
		adres := strings.TrimSpace(fmt.Sprintf("%s %s, %s %s",
			a.klant.BezorgAdres.Straat,
			a.klant.BezorgAdres.Huisnummer,
			a.klant.BezorgAdres.Postcode,
			a.klant.BezorgAdres.Plaats,
		))
		out = append(out, RouteRegel{
			VolgordeGebied:        a.gebied.VolgordeGebied,
			GebiedID:              a.gebied.ID,
			GebiedNaam:            a.gebied.Naam,
			VolgordeRoute:         a.klant.VolgordeRoute,
			KlantID:               a.klant.ID,
			KlantNaam:             strings.TrimSpace(a.klant.WeergaveNaam()),
			Adres:                 adres,
			Telefoon:              a.klant.Telefoon,
			ProductenSamenvatting: strings.Join(a.producten, ", "),
			Producten:             a.printProducten,
			OpmerkingBezorger:     strings.Join(unique(a.opm), "; "),
			BoxTerug:              a.box,
			AantalRegels:          a.aantal,
		})
	}
	return out
}

func unique(ss []string) []string {
	seen := map[string]bool{}
	var out []string
	for _, s := range ss {
		if s == "" || seen[s] {
			continue
		}
		seen[s] = true
		out = append(out, s)
	}
	return out
}

func FilterBestellingenOpDatum(regels []BestellingMetContext, dag time.Time) []BestellingMetContext {
	dag = dateOnly(dag)
	var out []BestellingMetContext
	for _, r := range regels {
		if dateOnly(r.Datum).Equal(dag) {
			out = append(out, r)
		}
	}
	return out
}
