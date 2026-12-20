package domain

import "sort"

func BerekenVasteKlantKorting(vasteKlant bool, aantalMenuBestellingen int, staffels []KortingStaffel) float64 {
	if !vasteKlant || aantalMenuBestellingen <= 0 || len(staffels) == 0 {
		return 0
	}
	sorted := make([]KortingStaffel, len(staffels))
	copy(sorted, staffels)
	sort.Slice(sorted, func(i, j int) bool {
		return sorted[i].BestellingenPerMaand < sorted[j].BestellingenPerMaand
	})

	korting := 0.0
	for _, s := range sorted {
		if aantalMenuBestellingen >= s.BestellingenPerMaand {
			korting = s.KortingEuro
		}
	}
	return rondEuro(korting)
}

func TeltMenuAantal(regels []Bestelling, producten map[int64]Producttype) int {
	totaal := 0
	for _, r := range regels {
		p, ok := producten[r.ProducttypeID]
		if !ok || !p.IsMenu {
			continue
		}
		if r.Aantal > 0 {
			totaal += r.Aantal
		}
	}
	return totaal
}
