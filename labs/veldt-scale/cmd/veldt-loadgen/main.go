package main

import (
	"bytes"
	"encoding/json"
	"flag"
	"fmt"
	"io"
	"math"
	"math/rand"
	"net/http"
	"os"
	"sort"
	"strconv"
	"strings"
	"sync"
	"time"
)

type weightedOp struct {
	name   string
	weight int
}

var requestMix = []weightedOp{
	{"dashboard_fanout", 15},
	{"weekstat", 15},
	{"open_invoices", 15},
	{"customer_search", 15},
	{"archive_search", 10},
	{"order_history", 10},
	{"kitchen_week", 5},
	{"route_day", 5},
	{"week_write", 10},
}

var customerSearchTerms = []string{"Bakker", "Jansen", "de Vries", "van Dijk", "Smit", ""}
var archiveSearchTerms = []string{"Jansen", "Bakker", "Peeters", "Visser"}

type endpointStats struct {
	Count     int     `json:"count"`
	Errors    int     `json:"errors"`
	Conflicts int     `json:"conflicts"`
	P50Ms     float64 `json:"p50_ms"`
	P95Ms     float64 `json:"p95_ms"`
	P99Ms     float64 `json:"p99_ms"`
	MaxMs     float64 `json:"max_ms"`
	MeanMs    float64 `json:"mean_ms"`
}

type resultPayload struct {
	Concurrency   int                      `json:"concurrency"`
	DurationS     float64                  `json:"duration_s"`
	TotalRequests int                      `json:"total_requests"`
	RPS           float64                  `json:"rps"`
	ErrorCount    int                      `json:"error_count"`
	ConflictCount int                      `json:"conflict_count"`
	Endpoints     map[string]endpointStats `json:"endpoints"`
	Loadgen       string                   `json:"loadgen"`
}

type weekResp struct {
	Data struct {
		Revision string        `json:"revision"`
		Regels   []bestelRegel `json:"regels"`
	} `json:"data"`
	Error *apiErr `json:"error"`
}

type apiErr struct {
	Code    string `json:"code"`
	Message string `json:"message"`
}

type bestelRegel struct {
	ID                int64   `json:"id"`
	KlantID           int64   `json:"klantId"`
	Datum             string  `json:"datum"`
	ProducttypeID     int64   `json:"producttypeId"`
	Aantal            int     `json:"aantal"`
	BoxTerug          bool    `json:"boxTerug"`
	OpmerkingKeuken   string  `json:"opmerkingKeuken"`
	OpmerkingBezorger string  `json:"opmerkingBezorger"`
	PrijsEuro         float64 `json:"prijsEuro"`
}

type bestelInvoer struct {
	ID                int64   `json:"id"`
	KlantID           int64   `json:"klantId"`
	Datum             string  `json:"datum"`
	ProducttypeID     int64   `json:"producttypeId"`
	Aantal            int     `json:"aantal"`
	BoxTerug          bool    `json:"boxTerug"`
	OpmerkingKeuken   string  `json:"opmerkingKeuken"`
	OpmerkingBezorger string  `json:"opmerkingBezorger"`
	PrijsEuro         float64 `json:"prijsEuro"`
}

type saveWeekReq struct {
	In struct {
		KlantID  int64          `json:"klantId"`
		RefDatum string         `json:"refDatum"`
		Revision string         `json:"revision"`
		Regels   []bestelInvoer `json:"regels"`
	} `json:"in"`
}

func round3(x float64) float64 {
	return math.Round(x*1000) / 1000
}

func round2(x float64) float64 {
	return math.Round(x*100) / 100
}

func percentile(sorted []float64, pct float64) float64 {
	n := len(sorted)
	if n == 0 {
		return 0
	}
	if n == 1 {
		return round3(sorted[0])
	}
	rank := (pct / 100.0) * float64(n-1)
	lo := int(math.Floor(rank))
	hi := int(math.Ceil(rank))
	if lo == hi {
		return round3(sorted[lo])
	}
	frac := rank - float64(lo)
	return round3(sorted[lo] + (sorted[hi]-sorted[lo])*frac)
}

func main() {
	port := flag.Int("port", 0, "Target veldt-server loopback port")
	cookie := flag.String("cookie", "", "veldt_session cookie value")
	concurrency := flag.Int("concurrency", 12, "Concurrent worker goroutines")
	durationS := flag.Float64("duration-s", 8.0, "Stress duration in seconds")
	timeoutS := flag.Float64("timeout-s", 30.0, "Per-request HTTP timeout in seconds")
	goldenMonday := flag.String("golden-monday", "", "Golden week Monday YYYY-MM-DD")
	cidsStr := flag.String("cids", "", "Comma-separated distinct customer IDs")
	flag.Parse()

	if *port <= 0 || *cookie == "" || *goldenMonday == "" || *cidsStr == "" {
		fmt.Fprintln(os.Stderr, "veldt-loadgen: -port, -cookie, -golden-monday, and -cids are required")
		os.Exit(2)
	}

	var cids []int64
	for _, s := range strings.Split(*cidsStr, ",") {
		s = strings.TrimSpace(s)
		if s == "" {
			continue
		}
		v, err := strconv.ParseInt(s, 10, 64)
		if err != nil {
			fmt.Fprintf(os.Stderr, "veldt-loadgen: bad cid %q: %v\n", s, err)
			os.Exit(2)
		}
		cids = append(cids, v)
	}
	if len(cids) == 0 {
		fmt.Fprintln(os.Stderr, "veldt-loadgen: empty cids")
		os.Exit(2)
	}

	baseURL := fmt.Sprintf("http://127.0.0.1:%d/api/v1/operations/", *port)
	origin := fmt.Sprintf("http://127.0.0.1:%d", *port)
	cookieHeader := "veldt_session=" + *cookie

	transport := &http.Transport{
		MaxIdleConns:        512,
		MaxIdleConnsPerHost: 512,
		IdleConnTimeout:     90 * time.Second,
		DisableCompression:  true,
		DisableKeepAlives:   false,
	}
	httpClient := &http.Client{
		Transport: transport,
		Timeout:   time.Duration(*timeoutS * float64(time.Second)),
	}

	callRaw := func(op string, payload []byte) (int, []byte, error) {
		req, err := http.NewRequest(http.MethodPost, baseURL+op, bytes.NewReader(payload))
		if err != nil {
			return 0, nil, err
		}
		req.Header.Set("Content-Type", "application/json")
		req.Header.Set("X-Veldt-Request", "1")
		req.Header.Set("Origin", origin)
		req.Header.Set("Cookie", cookieHeader)
		resp, err := httpClient.Do(req)
		if err != nil {
			return 0, nil, err
		}
		body, readErr := io.ReadAll(resp.Body)
		resp.Body.Close()
		if readErr != nil {
			return resp.StatusCode, nil, readErr
		}
		return resp.StatusCode, body, nil
	}

	callCheck := func(op string, payload []byte) (isErr bool, isConflict bool) {
		req, err := http.NewRequest(http.MethodPost, baseURL+op, bytes.NewReader(payload))
		if err != nil {
			return true, false
		}
		req.Header.Set("Content-Type", "application/json")
		req.Header.Set("X-Veldt-Request", "1")
		req.Header.Set("Origin", origin)
		req.Header.Set("Cookie", cookieHeader)
		resp, err := httpClient.Do(req)
		if err != nil {
			return true, false
		}
		status := resp.StatusCode
		// Read first small chunk to check error envelope, then drain to reuse TCP conn.
		var head [256]byte
		n, _ := io.ReadFull(resp.Body, head[:])
		_, _ = io.Copy(io.Discard, resp.Body)
		resp.Body.Close()
		if status == http.StatusConflict {
			return false, true
		}
		if status < 200 || status >= 300 {
			return true, false
		}
		prefix := head[:n]
		if bytes.Contains(prefix, []byte(`"error":`)) {
			return true, false
		}
		return false, false
	}

	// Pre-encode static payloads.
	pKlantenAll := []byte(`{"zoek":"","alleenActief":true}`)
	pOpenInvoices := []byte(`{"alleenOpen":true}`)
	pProducttypen := []byte(`{"alleenActief":true}`)
	pRouteDay := []byte(fmt.Sprintf(`{"datum":%q}`, *goldenMonday))
	pWeekstat := []byte(fmt.Sprintf(`{"refDatum":%q}`, *goldenMonday))
	pKitchenWeek := []byte(fmt.Sprintf(`{"datum":%q,"modus":"week"}`, *goldenMonday))

	pCustSearch := make([][]byte, len(customerSearchTerms))
	for i, t := range customerSearchTerms {
		pCustSearch[i] = []byte(fmt.Sprintf(`{"zoek":%q,"alleenActief":true}`, t))
	}
	pArchSearch := make([][]byte, len(archiveSearchTerms))
	for i, t := range archiveSearchTerms {
		pArchSearch[i] = []byte(fmt.Sprintf(`{"f":{"zoek":%q,"limit":50,"offset":0}}`, t))
	}
	pOrderHist := make([][]byte, len(cids))
	pGetWeek := make([][]byte, len(cids))
	for i, cid := range cids {
		pOrderHist[i] = []byte(fmt.Sprintf(`{"van":"2026-09-21","tot":"2026-12-18","klantID":%d}`, cid))
		pGetWeek[i] = []byte(fmt.Sprintf(`{"refDatum":%q,"klantID":%d}`, *goldenMonday, cid))
	}

	totalWeight := 0
	for _, w := range requestMix {
		totalWeight += w.weight
	}
	pickOp := func(rng *rand.Rand) string {
		pick := rng.Intn(totalWeight)
		acc := 0
		for _, w := range requestMix {
			acc += w.weight
			if pick < acc {
				return w.name
			}
		}
		return requestMix[len(requestMix)-1].name
	}

	type fanoutItem struct {
		op      string
		payload []byte
	}
	fanoutCalls := []fanoutItem{
		{"ListKlanten", pKlantenAll},
		{"ListFacturen", pOpenInvoices},
		{"ListProducttypen", pProducttypen},
		{"RouteLijst", pRouteDay},
		{"GetWeekstatistiek", pWeekstat},
	}

	doDashboardFanout := func() (bool, bool) {
		var wg sync.WaitGroup
		var anyErr, anyConflict int32
		var flagMu sync.Mutex
		wg.Add(len(fanoutCalls))
		for _, c := range fanoutCalls {
			c := c
			go func() {
				defer wg.Done()
				e, cf := callCheck(c.op, c.payload)
				if e || cf {
					flagMu.Lock()
					if cf {
						anyConflict = 1
					} else if e {
						anyErr = 1
					}
					flagMu.Unlock()
				}
			}()
		}
		wg.Wait()
		return anyErr != 0, anyConflict != 0
	}

	doWeekWrite := func(cidIdx int) (bool, bool) {
		cid := cids[cidIdx]
		st, body, err := callRaw("GetWeekbestellingen", pGetWeek[cidIdx])
		if err != nil {
			return true, false
		}
		if st == http.StatusConflict {
			return false, true
		}
		if st < 200 || st >= 300 {
			return true, false
		}
		var wr weekResp
		if err := json.Unmarshal(body, &wr); err != nil || wr.Error != nil {
			return true, false
		}
		if len(wr.Data.Regels) == 0 || wr.Data.Revision == "" {
			return false, false
		}
		regels := make([]bestelInvoer, len(wr.Data.Regels))
		for i, r := range wr.Data.Regels {
			d := r.Datum
			if len(d) >= 10 {
				d = d[:10]
			}
			regels[i] = bestelInvoer{
				ID:                r.ID,
				KlantID:           r.KlantID,
				Datum:             d,
				ProducttypeID:     r.ProducttypeID,
				Aantal:            r.Aantal,
				BoxTerug:          r.BoxTerug,
				OpmerkingKeuken:   r.OpmerkingKeuken,
				OpmerkingBezorger: r.OpmerkingBezorger,
				PrijsEuro:         r.PrijsEuro,
			}
		}
		// Toggle boxTerug only — leaves pricing and invoice totals untouched.
		regels[0].BoxTerug = !regels[0].BoxTerug
		var sreq saveWeekReq
		sreq.In.KlantID = cid
		sreq.In.RefDatum = *goldenMonday
		sreq.In.Revision = wr.Data.Revision
		sreq.In.Regels = regels
		sb, err := json.Marshal(sreq)
		if err != nil {
			return true, false
		}
		st2, body2, err := callRaw("SaveWeekbestellingen", sb)
		if err != nil {
			return true, false
		}
		if st2 == http.StatusConflict {
			return false, true
		}
		if st2 < 200 || st2 >= 300 || bytes.Contains(body2, []byte(`"error":`)) {
			low := strings.ToLower(string(body2))
			if strings.Contains(low, "gewijzigd") || strings.Contains(low, "conflict") {
				return false, true
			}
			return true, false
		}
		return false, false
	}

	type workerResult struct {
		latencies map[string][]float64
		counts    map[string]int
		errors    map[string]int
		conflicts map[string]int
	}

	stopAt := time.Now().Add(time.Duration(*durationS * float64(time.Second)))
	wallStart := time.Now()
	wres := make([]workerResult, *concurrency)
	var wg sync.WaitGroup
	wg.Add(*concurrency)

	for wid := 0; wid < *concurrency; wid++ {
		wid := wid
		go func() {
			defer wg.Done()
			rng := rand.New(rand.NewSource(int64(10007 + wid*7919)))
			writeIdx := wid % len(cids)
			custIdx := wid % len(pCustSearch)
			archIdx := wid % len(pArchSearch)
			histIdx := wid % len(cids)
			res := workerResult{
				latencies: make(map[string][]float64, 9),
				counts:    make(map[string]int, 9),
				errors:    make(map[string]int, 9),
				conflicts: make(map[string]int, 9),
			}
			for time.Now().Before(stopAt) {
				ep := pickOp(rng)
				t0 := time.Now()
				var isErr, isConflict bool
				switch ep {
				case "dashboard_fanout":
					isErr, isConflict = doDashboardFanout()
				case "weekstat":
					isErr, isConflict = callCheck("GetWeekstatistiek", pWeekstat)
				case "open_invoices":
					isErr, isConflict = callCheck("ListFacturen", pOpenInvoices)
				case "customer_search":
					isErr, isConflict = callCheck("ListKlanten", pCustSearch[custIdx%len(pCustSearch)])
					custIdx++
				case "archive_search":
					isErr, isConflict = callCheck("ListOudeKlanten", pArchSearch[archIdx%len(pArchSearch)])
					archIdx++
				case "order_history":
					isErr, isConflict = callCheck("ListBestellingen", pOrderHist[histIdx%len(pOrderHist)])
					histIdx++
				case "kitchen_week":
					isErr, isConflict = callCheck("KookLijst", pKitchenWeek)
				case "route_day":
					isErr, isConflict = callCheck("RouteLijst", pRouteDay)
				case "week_write":
					isErr, isConflict = doWeekWrite(writeIdx)
				}
				elapsedMs := float64(time.Since(t0).Nanoseconds()) / 1e6
				res.counts[ep]++
				if isErr {
					res.errors[ep]++
				} else if isConflict {
					res.conflicts[ep]++
				} else {
					res.latencies[ep] = append(res.latencies[ep], elapsedMs)
				}
			}
			wres[wid] = res
		}()
	}
	wg.Wait()
	wallS := time.Since(wallStart).Seconds()
	if wallS < 1e-6 {
		wallS = 1e-6
	}

	allLat := make(map[string][]float64, 9)
	allCnt := make(map[string]int, 9)
	allErr := make(map[string]int, 9)
	allConf := make(map[string]int, 9)
	for _, r := range wres {
		for k, v := range r.latencies {
			allLat[k] = append(allLat[k], v...)
		}
		for k, v := range r.counts {
			allCnt[k] += v
		}
		for k, v := range r.errors {
			allErr[k] += v
		}
		for k, v := range r.conflicts {
			allConf[k] += v
		}
	}

	eps := make(map[string]endpointStats, len(allCnt))
	totalReqs, totalErrs, totalConf := 0, 0, 0
	for ep, cnt := range allCnt {
		totalReqs += cnt
		totalErrs += allErr[ep]
		totalConf += allConf[ep]
		vals := allLat[ep]
		sort.Float64s(vals)
		sum, maxV := 0.0, 0.0
		for _, v := range vals {
			sum += v
		}
		mean := 0.0
		if len(vals) > 0 {
			mean = round3(sum / float64(len(vals)))
			maxV = round3(vals[len(vals)-1])
		}
		eps[ep] = endpointStats{
			Count:     cnt,
			Errors:    allErr[ep],
			Conflicts: allConf[ep],
			P50Ms:     percentile(vals, 50),
			P95Ms:     percentile(vals, 95),
			P99Ms:     percentile(vals, 99),
			MaxMs:     maxV,
			MeanMs:    mean,
		}
	}

	out := resultPayload{
		Concurrency:   *concurrency,
		DurationS:     round3(wallS),
		TotalRequests: totalReqs,
		RPS:           round2(float64(totalReqs) / wallS),
		ErrorCount:    totalErrs,
		ConflictCount: totalConf,
		Endpoints:     eps,
		Loadgen:       "go",
	}
	enc := json.NewEncoder(os.Stdout)
	enc.SetIndent("", "  ")
	if err := enc.Encode(out); err != nil {
		fmt.Fprintf(os.Stderr, "veldt-loadgen: encode error: %v\n", err)
		os.Exit(1)
	}
}
