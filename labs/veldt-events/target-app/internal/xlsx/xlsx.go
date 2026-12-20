package xlsx

import (
	"archive/zip"
	"bytes"
	"compress/flate"
	"fmt"
	"io"
	"strconv"
	"strings"
	"time"

	"veldt-events/internal/domain"
)

type FactuurRij struct {
	Factuur    domain.Factuur
	KlantNaam  string
	Betaaltype string
	Plaats     string
}

// ExportFacturen produces a valid OOXML .xlsx workbook using only the Go stdlib.
func ExportFacturen(rijen []FactuurRij, van, tot string, alleenOpen bool) ([]byte, error) {
	var buf bytes.Buffer
	buf.Grow(len(rijen)*120 + 2048)
	zw := zip.NewWriter(&buf)
	zw.RegisterCompressor(zip.Deflate, func(out io.Writer) (io.WriteCloser, error) {
		return flate.NewWriter(out, flate.BestSpeed)
	})

	files := []struct {
		name string
		body string
	}{
		{"[Content_Types].xml", contentTypesXML},
		{"_rels/.rels", rootRelsXML},
		{"xl/workbook.xml", workbookXML},
		{"xl/_rels/workbook.xml.rels", workbookRelsXML},
		{"xl/styles.xml", stylesXML},
		{"xl/worksheets/sheet1.xml", buildFacturenSheet(rijen)},
		{"xl/worksheets/sheet2.xml", buildMetaSheet(rijen, van, tot, alleenOpen)},
	}

	for _, f := range files {
		w, err := zw.Create(f.name)
		if err != nil {
			_ = zw.Close()
			return nil, err
		}
		if _, err := w.Write([]byte(f.body)); err != nil {
			_ = zw.Close()
			return nil, err
		}
	}
	if err := zw.Close(); err != nil {
		return nil, err
	}
	return buf.Bytes(), nil
}

func buildFacturenSheet(rijen []FactuurRij) string {
	var b strings.Builder
	b.Grow(len(rijen)*520 + 2048)
	b.WriteString(`<?xml version="1.0" encoding="UTF-8" standalone="yes"?>`)
	b.WriteString(`<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>`)

	headers := []string{
		"Factuur-ID", "Jaar-maand", "Klant-ID", "Klant", "Betaaltype", "Plaats",
		"Periode van", "Periode tot",
		"Subtotaal EUR", "Korting EUR", "Totaal EUR",
		"Betaald", "Betaaldatum", "Betaalmethode", "E-mail verstuurd",
	}
	b.WriteString(`<row r="1">`)
	for c, h := range headers {
		writeInlineStr(&b, colName(c+1)+"1", h, 1)
	}
	b.WriteString(`</row>`)

	var somOpen, somTotaal, somKorting float64
	var numBuf [32]byte
	for i, r := range rijen {
		row := i + 2
		rowBytes := strconv.AppendInt(numBuf[:0], int64(row), 10)
		rowStr := string(rowBytes)
		fct := r.Factuur
		bd := ""
		if fct.BetaalDatum != nil && !fct.BetaalDatum.IsZero() {
			bd = domain.FormatDatum(*fct.BetaalDatum)
		}
		b.WriteString(`<row r="`)
		b.WriteString(rowStr)
		b.WriteString(`">`)
		writeInt(&b, "A", rowStr, fct.ID, 0)
		writeInlineStrCol(&b, "B", rowStr, fct.JaarMaand, 0)
		writeInt(&b, "C", rowStr, fct.KlantID, 0)
		writeInlineStrCol(&b, "D", rowStr, r.KlantNaam, 0)
		writeInlineStrCol(&b, "E", rowStr, r.Betaaltype, 0)
		writeInlineStrCol(&b, "F", rowStr, r.Plaats, 0)
		writeInlineStrCol(&b, "G", rowStr, domain.FormatDatum(fct.StartDate), 0)
		writeInlineStrCol(&b, "H", rowStr, domain.FormatDatum(fct.EndDate), 0)
		writeNumCol(&b, "I", rowStr, fct.SubtotaalEuro, 2)
		writeNumCol(&b, "J", rowStr, fct.KortingEuro, 2)
		writeNumCol(&b, "K", rowStr, fct.TotaalEuro, 2)
		writeInlineStrCol(&b, "L", rowStr, jaNee(fct.Betaald), 0)
		writeInlineStrCol(&b, "M", rowStr, bd, 0)
		writeInlineStrCol(&b, "N", rowStr, fct.Betaalmethode, 0)
		writeInlineStrCol(&b, "O", rowStr, jaNee(fct.VerstuurdPerEmail), 0)
		b.WriteString(`</row>`)

		somTotaal += fct.TotaalEuro
		somKorting += fct.KortingEuro
		if !fct.Betaald {
			somOpen += fct.TotaalEuro
		}
	}

	tr := len(rijen) + 3
	writeSummaryRow(&b, tr, "Som korting EUR", somKorting)
	writeSummaryRow(&b, tr+1, "Som totaal EUR", somTotaal)
	writeSummaryRow(&b, tr+2, "Som open EUR", somOpen)

	b.WriteString(`</sheetData></worksheet>`)
	return b.String()
}

func buildMetaSheet(rijen []FactuurRij, van, tot string, alleenOpen bool) string {
	var somOpen, somTotaal float64
	for _, r := range rijen {
		somTotaal += r.Factuur.TotaalEuro
		if !r.Factuur.Betaald {
			somOpen += r.Factuur.TotaalEuro
		}
	}
	pairs := [][2]string{
		{"Export", "Facturen"},
		{"Gegenereerd", time.Now().Format("2006-01-02 15:04")},
		{"Periode-filter van", van},
		{"Periode-filter tot", tot},
		{"Alleen open", jaNee(alleenOpen)},
		{"Filter-logica", "Facturen waarvan de periode overlapt met [van, tot] (op einddatum in bereik als van/tot gezet)"},
		{"Aantal facturen", strconv.Itoa(len(rijen))},
		{"Som totaal EUR", fmt.Sprintf("%.2f", somTotaal)},
		{"Som open EUR", fmt.Sprintf("%.2f", somOpen)},
	}
	var b strings.Builder
	b.WriteString(`<?xml version="1.0" encoding="UTF-8" standalone="yes"?>`)
	b.WriteString(`<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>`)
	for i, p := range pairs {
		r := strconv.Itoa(i + 1)
		b.WriteString(`<row r="` + r + `">`)
		writeInlineStr(&b, "A"+r, p[0], 1)
		writeInlineStr(&b, "B"+r, p[1], 0)
		b.WriteString(`</row>`)
	}
	b.WriteString(`</sheetData></worksheet>`)
	return b.String()
}

func writeSummaryRow(b *strings.Builder, row int, label string, val float64) {
	rs := strconv.Itoa(row)
	b.WriteString(`<row r="` + rs + `">`)
	writeInlineStr(b, "J"+rs, label, 0)
	writeNum(b, "K"+rs, val, 2)
	b.WriteString(`</row>`)
}

func writeInlineStr(b *strings.Builder, ref, val string, style int) {
	b.WriteString(`<c r="` + ref + `"`)
	if style > 0 {
		b.WriteString(` s="` + strconv.Itoa(style) + `"`)
	}
	b.WriteString(` t="inlineStr"><is><t xml:space="preserve">`)
	escapeXML(b, val)
	b.WriteString(`</t></is></c>`)
}

func writeInlineStrCol(b *strings.Builder, col, rowStr, val string, style int) {
	b.WriteString(`<c r="`)
	b.WriteString(col)
	b.WriteString(rowStr)
	b.WriteByte('"')
	if style > 0 {
		b.WriteString(` s="`)
		b.WriteString(strconv.Itoa(style))
		b.WriteByte('"')
	}
	b.WriteString(` t="inlineStr"><is><t xml:space="preserve">`)
	escapeXML(b, val)
	b.WriteString(`</t></is></c>`)
}

func writeInt(b *strings.Builder, col, rowStr string, val int64, style int) {
	b.WriteString(`<c r="`)
	b.WriteString(col)
	b.WriteString(rowStr)
	b.WriteByte('"')
	if style > 0 {
		b.WriteString(` s="`)
		b.WriteString(strconv.Itoa(style))
		b.WriteByte('"')
	}
	b.WriteString(`><v>`)
	var tmp [24]byte
	b.Write(strconv.AppendInt(tmp[:0], val, 10))
	b.WriteString(`</v></c>`)
}

func writeNumCol(b *strings.Builder, col, rowStr string, val float64, style int) {
	b.WriteString(`<c r="`)
	b.WriteString(col)
	b.WriteString(rowStr)
	b.WriteByte('"')
	if style > 0 {
		b.WriteString(` s="`)
		b.WriteString(strconv.Itoa(style))
		b.WriteByte('"')
	}
	b.WriteString(`><v>`)
	var tmp [32]byte
	b.Write(strconv.AppendFloat(tmp[:0], val, 'f', -1, 64))
	b.WriteString(`</v></c>`)
}

func writeNum(b *strings.Builder, ref string, val float64, style int) {
	b.WriteString(`<c r="`)
	b.WriteString(ref)
	b.WriteByte('"')
	if style > 0 {
		b.WriteString(` s="`)
		b.WriteString(strconv.Itoa(style))
		b.WriteByte('"')
	}
	b.WriteString(`><v>`)
	var tmp [32]byte
	b.Write(strconv.AppendFloat(tmp[:0], val, 'f', -1, 64))
	b.WriteString(`</v></c>`)
}

func escapeXML(b *strings.Builder, s string) {
	for i := 0; i < len(s); i++ {
		switch s[i] {
		case '&':
			b.WriteString("&amp;")
		case '<':
			b.WriteString("&lt;")
		case '>':
			b.WriteString("&gt;")
		case '"':
			b.WriteString("&quot;")
		case '\'':
			b.WriteString("&apos;")
		default:
			if s[i] < 0x20 && s[i] != '\t' && s[i] != '\n' && s[i] != '\r' {
				continue
			}
			b.WriteByte(s[i])
		}
	}
}

func colName(n int) string {
	var buf [8]byte
	i := len(buf)
	for n > 0 {
		n--
		i--
		buf[i] = byte('A' + n%26)
		n /= 26
	}
	return string(buf[i:])
}

func jaNee(b bool) string {
	if b {
		return "ja"
	}
	return "nee"
}

const contentTypesXML = `<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
  <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
  <Default Extension="xml" ContentType="application/xml"/>
  <Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>
  <Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>
  <Override PartName="/xl/worksheets/sheet2.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>
  <Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>
</Types>`

const rootRelsXML = `<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>
</Relationships>`

const workbookXML = `<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">
  <sheets>
    <sheet name="Facturen" sheetId="1" r:id="rId1"/>
    <sheet name="Export-info" sheetId="2" r:id="rId2"/>
  </sheets>
</workbook>`

const workbookRelsXML = `<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>
  <Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet2.xml"/>
  <Relationship Id="rId3" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>
</Relationships>`

const stylesXML = `<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">
  <fonts count="2">
    <font><sz val="11"/><name val="Calibri"/></font>
    <font><b/><sz val="11"/><color rgb="FF1A1408"/><name val="Calibri"/></font>
  </fonts>
  <fills count="3">
    <fill><patternFill patternType="none"/></fill>
    <fill><patternFill patternType="gray125"/></fill>
    <fill><patternFill patternType="solid"><fgColor rgb="FFC4A35A"/></patternFill></fill>
  </fills>
  <borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders>
  <cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>
  <cellXfs count="3">
    <xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>
    <xf numFmtId="0" fontId="1" fillId="2" borderId="0" xfId="0" applyFont="1" applyFill="1"/>
    <xf numFmtId="4" fontId="0" fillId="0" borderId="0" xfId="0" applyNumberFormat="1"/>
  </cellXfs>
</styleSheet>`
