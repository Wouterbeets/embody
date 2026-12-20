package domain

func FactuurTotalen(regels []Bestelling, kortingEuro float64) (subtotaal, korting, totaal float64) {
	for _, r := range regels {
		subtotaal += r.PrijsEuro
	}
	subtotaal = rondEuro(subtotaal)
	if kortingEuro < 0 {
		kortingEuro = 0
	}
	korting = rondEuro(kortingEuro)
	totaal = rondEuro(subtotaal - korting)
	if totaal < 0 {
		totaal = 0
	}
	return subtotaal, korting, totaal
}

func BouwFactuur(klantID int64, periode Periode, subtotaal, korting, totaal float64) Factuur {
	return Factuur{
		JaarMaand:     periode.EndDate.Format("200601"),
		KlantID:       klantID,
		StartDate:     periode.StartDate,
		EndDate:       periode.EndDate,
		SubtotaalEuro: subtotaal,
		KortingEuro:   korting,
		TotaalEuro:    totaal,
		Betaald:       false,
	}
}
