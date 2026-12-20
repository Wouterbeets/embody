package domain

import "math"

func RegelPrijs(catalogusPrijsEuro float64, aantal int) float64 {
	if aantal < 0 {
		aantal = 0
	}
	return rondEuro(catalogusPrijsEuro * float64(aantal))
}

func PrijsUitProducttype(p Producttype, aantal int) float64 {
	if p.IsGratis {
		return 0
	}
	return RegelPrijs(p.PrijsEuro, aantal)
}

func rondEuro(v float64) float64 {
	return math.Round(v*100) / 100
}
