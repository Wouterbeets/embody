package domain

import "time"

func WeekPeriode(ref time.Time) Periode {
	ref = dateOnly(ref)
	weekday := int(ref.Weekday())
	if weekday == 0 {
		weekday = 7
	}
	start := ref.AddDate(0, 0, -(weekday - 1))
	end := start.AddDate(0, 0, 6)
	return Periode{StartDate: start, EndDate: end}
}

func MaandPeriode(ref time.Time) Periode {
	ref = dateOnly(ref)
	start := time.Date(ref.Year(), ref.Month(), 1, 0, 0, 0, 0, time.UTC)
	end := start.AddDate(0, 1, -1)
	return Periode{StartDate: start, EndDate: end}
}

func PeriodeVoorBetaaltype(betaaltype Betaaltype, ref time.Time) Periode {
	if betaaltype.IsMaand() {
		return MaandPeriode(ref)
	}
	return WeekPeriode(ref)
}

func DatumInPeriode(d time.Time, p Periode) bool {
	d = dateOnly(d)
	s := dateOnly(p.StartDate)
	e := dateOnly(p.EndDate)
	return !d.Before(s) && !d.After(e)
}

func dateOnly(t time.Time) time.Time {
	return time.Date(t.Year(), t.Month(), t.Day(), 0, 0, 0, 0, time.UTC)
}

func ParseDatum(s string) (time.Time, error) {
	return time.ParseInLocation("2006-01-02", s, time.UTC)
}

func FormatDatum(t time.Time) string {
	if t.IsZero() {
		return ""
	}
	return t.Format("2006-01-02")
}
