package domain

import "time"

type Centen int64

func EuroNaarCenten(euro float64) Centen {
	return Centen(euro*100 + 0.5)
}

func (c Centen) Euro() float64 {
	return float64(c) / 100.0
}

type Adres struct {
	Straat     string `json:"straat"`
	Huisnummer string `json:"huisnummer"`
	Postcode   string `json:"postcode"`
	Plaats     string `json:"plaats"`
}

type Betaaltype string

const (
	BetaalWB Betaaltype = "WB"
	BetaalWC Betaaltype = "WC"
	BetaalMB Betaaltype = "MB"
	BetaalMC Betaaltype = "MC"
)

func (b Betaaltype) IsWeek() bool {
	return len(b) > 0 && (b[0] == 'W' || b[0] == 'w')
}

func (b Betaaltype) IsMaand() bool {
	return len(b) > 0 && (b[0] == 'M' || b[0] == 'm')
}

func (b Betaaltype) IsContant() bool {
	return len(b) > 1 && (b[1] == 'C' || b[1] == 'c')
}

func (b Betaaltype) IsBank() bool {
	return len(b) > 1 && (b[1] == 'B' || b[1] == 'b')
}

func (b Betaaltype) Geldig() bool {
	if len(b) != 2 {
		return false
	}
	switch Betaaltype([]byte{byteUpper(b[0]), byteUpper(b[1])}) {
	case BetaalWB, BetaalWC, BetaalMB, BetaalMC:
		return true
	default:
		return false
	}
}

func byteUpper(c byte) byte {
	if c >= 'a' && c <= 'z' {
		return c - 32
	}
	return c
}

type Klant struct {
	ID                     int64      `json:"id"`
	Aanhef                 string     `json:"aanhef"`
	Voornaam               string     `json:"voornaam"`
	Achternaam             string     `json:"achternaam"`
	Telefoon               string     `json:"telefoon"`
	Email                  string     `json:"email"`
	BezorgAdres            Adres      `json:"bezorgAdres"`
	FactuurAdres           Adres      `json:"factuurAdres"`
	Betaaltype             Betaaltype `json:"betaaltype"`
	BetaalmethodeDefaultID int64      `json:"betaalmethodeDefaultId"`
	VasteKlant             bool       `json:"vasteKlant"`
	MenuElkeWeek           bool       `json:"menuElkeWeek"`
	FactuurPerEmail        bool       `json:"factuurPerEmail"`
	BezorggebiedID         int64      `json:"bezorggebiedId"`
	VolgordeRoute          int        `json:"volgordeRoute"`
	Opmerkingen            string     `json:"opmerkingen"`
	StartDatum             time.Time  `json:"startDatum"`
	Actief                 bool       `json:"actief"`
}

func (k Klant) WeergaveNaam() string {
	if k.Voornaam != "" {
		return k.Aanhef + " " + k.Voornaam + " " + k.Achternaam
	}
	return k.Aanhef + " " + k.Achternaam
}

type Producttype struct {
	ID           int64   `json:"id"`
	Code         string  `json:"code"`
	Naam         string  `json:"naam"`
	PrijsEuro    float64 `json:"prijsEuro"`
	IsMenu       bool    `json:"isMenu"`
	IsKlein      bool    `json:"isKlein"`
	IsGratis     bool    `json:"isGratis"`
	IsBijgerecht bool    `json:"isBijgerecht"`
	Actief       bool    `json:"actief"`
}

type Bestelling struct {
	ID                int64     `json:"id"`
	KlantID           int64     `json:"klantId"`
	Datum             time.Time `json:"datum"`
	ProducttypeID     int64     `json:"producttypeId"`
	Aantal            int       `json:"aantal"`
	PrijsEuro         float64   `json:"prijsEuro"`
	BoxTerug          bool      `json:"boxTerug"`
	OpmerkingKeuken   string    `json:"opmerkingKeuken"`
	OpmerkingBezorger string    `json:"opmerkingBezorger"`
}

type KortingStaffel struct {
	ID                   int64   `json:"id"`
	BestellingenPerMaand int     `json:"bestellingenPerMaand"`
	KortingEuro          float64 `json:"kortingEuro"`
}

type Periode struct {
	ID        int64     `json:"id"`
	StartDate time.Time `json:"startDate"`
	EndDate   time.Time `json:"endDate"`
}

type Factuur struct {
	ID                int64      `json:"id"`
	JaarMaand         string     `json:"jaarMaand"`
	KlantID           int64      `json:"klantId"`
	StartDate         time.Time  `json:"startDate"`
	EndDate           time.Time  `json:"endDate"`
	SubtotaalEuro     float64    `json:"subtotaalEuro"`
	KortingEuro       float64    `json:"kortingEuro"`
	TotaalEuro        float64    `json:"totaalEuro"`
	Betaald           bool       `json:"betaald"`
	BetaalDatum       *time.Time `json:"betaalDatum,omitempty"`
	Betaalmethode     string     `json:"betaalmethode"`
	VerstuurdPerEmail bool       `json:"verstuurdPerEmail"`
}

type Bezorggebied struct {
	ID             int64  `json:"id"`
	Naam           string `json:"naam"`
	VolgordeGebied int    `json:"volgordeGebied"`
}

type Bezorger struct {
	ID   int64  `json:"id"`
	Naam string `json:"naam"`
}

type BezorgerGebied struct {
	ID         int64 `json:"id"`
	BezorgerID int64 `json:"bezorgerId"`
	GebiedID   int64 `json:"gebiedId"`
}

type Bedrijf struct {
	Naam     string `json:"naam"`
	Adres    string `json:"adres"`
	Postcode string `json:"postcode"`
	Plaats   string `json:"plaats"`
	Telefoon string `json:"telefoon"`
	Email    string `json:"email"`
	Website  string `json:"website"`
	KvK      string `json:"kvk"`
	BTW      string `json:"btw"`
	IBAN     string `json:"iban"`
}

type OudeKlant struct {
	ID                  int64  `json:"id"`
	BronID              int64  `json:"bronId"`
	Aanhef              string `json:"aanhef"`
	Voornaam            string `json:"voornaam"`
	Achternaam          string `json:"achternaam"`
	Telefoon            string `json:"telefoon"`
	Email               string `json:"email"`
	StartDatum          string `json:"startDatum"`
	LaatsteBestelling   string `json:"laatsteBestelling"`
	Opmerkingen         string `json:"opmerkingen"`
	BezorgAdres         Adres  `json:"bezorgAdres"`
	FactuurAdres        Adres  `json:"factuurAdres"`
	Betaaltype          string `json:"betaaltype"`
	FactuurPerEmail     bool   `json:"factuurPerEmail"`
	VolgordeRoute       int    `json:"volgordeRoute"`
	BezorggebiedNaam    string `json:"bezorggebiedNaam"`
	MenuElkeWeek        bool   `json:"menuElkeWeek"`
	VasteKlant          bool   `json:"vasteKlant"`
	GeimporteerdKlantID int64  `json:"geimporteerdKlantId"`
}

func (o OudeKlant) WeergaveNaam() string {
	if o.Voornaam != "" {
		return o.Aanhef + " " + o.Voornaam + " " + o.Achternaam
	}
	return o.Aanhef + " " + o.Achternaam
}

type OudeKlantFilter struct {
	Zoek            string `json:"zoek"`
	Plaats          string `json:"plaats"`
	Betaaltype      string `json:"betaaltype"`
	AlleenVaste     bool   `json:"alleenVaste"`
	AlleenNietGeimp bool   `json:"alleenNietGeimp"`
	LaatsteNa       string `json:"laatsteNa"`
	LaatsteVoor     string `json:"laatsteVoor"`
	Limit           int    `json:"limit"`
	Offset          int    `json:"offset"`
}

type RouteProduct struct {
	Code   string `json:"code"`
	Naam   string `json:"naam"`
	Aantal int    `json:"aantal"`
}

type RouteRegel struct {
	Producten             []RouteProduct `json:"producten,omitempty"`
	VolgordeGebied        int            `json:"volgordeGebied"`
	GebiedID              int64          `json:"gebiedId"`
	GebiedNaam            string         `json:"gebiedNaam"`
	VolgordeRoute         int            `json:"volgordeRoute"`
	KlantID               int64          `json:"klantId"`
	KlantNaam             string         `json:"klantNaam"`
	Adres                 string         `json:"adres"`
	Telefoon              string         `json:"telefoon"`
	ProductenSamenvatting string         `json:"productenSamenvatting"`
	OpmerkingBezorger     string         `json:"opmerkingBezorger"`
	BoxTerug              bool           `json:"boxTerug"`
	AantalRegels          int            `json:"aantalRegels"`
}
