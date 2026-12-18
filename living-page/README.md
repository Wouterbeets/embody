# Living Landing Page

> **Pages are the body, traffic is the world; every variant carries a falsifiable conversion bet and auto-falls back if conversion drops.**

Built directly on the **188-line cognitive substrate** — unmodified `kernels/self.py` (98 lines) + `kernels/embody.py` (90 lines) — with zero external dependencies (Python 3 stdlib only).

## Architecture

| Layer | File | Role |
|---|---|---|
| **Continuity** | `kernels/self.py` (98 lines, verbatim) | Append-only `events.jsonl` + incremental fold views (`propose`, `scoreboard`) + validated commands (`author_variant`, `retire_variant`) |
| **Consequence** | `kernels/embody.py` (90 lines, verbatim) | One traffic window in, at most one bet out (`hold:<incumbent>` or `try:<challenger>`), Laplace trust scoring, automatic `embody.wake` on miss |
| **Capabilities** | `body.py` | Incremental fold views, variant validation (XSS/CSS guards), source-in-prompt wake brief |
| **Soma (HTTP)** | `server.py` | Standalone landing page, reverse-proxy auto-injector, 1-line `<script>` snippet, live dashboard, wake hook |

### How the conversion bet loop works
1. **Baseline establishes health**: `hold:<incumbent>` bets `expect: {"window": N+1, "healthy": true}` (`rate >= floor_rate`, `want = 0.45`).
2. **Challenger gets a 2-window trial**: authoring a new variant queues `try:<id>` with `expect: {"variant": id, "lifted": true}` (`rate >= incumbent_rate + min_lift`, `within = 2`, `want = 0.95`). Fresh prior `0.95 × 0.5 = 0.475` beats `hold` (`< 0.45`), so every challenger runs immediately.
3. **Auto-promotion or auto-rollback**:
   - **Lifts** → `try:<id>` is **kept** → promoted to new `incumbent`, prior incumbent marked `superseded`.
   - **Fails over 2 windows** → `try:<id>` **misses** → marked `falsified`, live traffic **immediately rolls back** to `incumbent`, `embody.wake` logged, and `last_wake_prompt.md` (with verbatim `self.py` + `embody.py` + scoreboard) is written and passed to `--mind-cmd` if configured.
4. **World drift detection**: if real-world traffic degrades on the incumbent (`rate < floor_rate`), `hold:<incumbent>` misses and fires `embody.wake` while keeping the page live.
5. **Cold-restart durability**: all durable state lives in `<home>/events.jsonl`. Restarting mid-bet resumes the exact active challenger, remaining window budget, and Laplace trust scores.

## Quickstart (3 Modes)

### 1. Standalone landing page
```bash
python3 -B server.py --home ./data serve --port 8080 --window-size 20 --admin-token secret
# Live page:      http://127.0.0.1:8080/
# Live dashboard: http://127.0.0.1:8080/_llp/dashboard
```

### 2. Reverse-proxy any existing URL (zero code changes to target site)
```bash
python3 -B server.py --home ./data serve --port 8080 --upstream https://your-site.example
```
Automatically injects `/_llp/snippet.js` before `</body>` on HTML responses and tracks deduplicated visitor impressions and conversions.

### 3. 1-line `<script>` snippet on any static site
Add `data-llp="headline"`, `data-llp="subhead"`, `data-llp="cta_text"`, `data-llp-href="cta"`, or `data-llp-convert` attributes to your page and include:
```html
<script src="https://llp.beets.cloud/_llp/snippet.js" async></script>
```

## Authoring Challengers & Connecting a Visiting Mind

Via CLI (appends to `<home>/events.jsonl`):
```bash
python3 -B server.py --home ./data author '{"id":"v2","headline":"Ship 2x faster with verifiable bets","cta_text":"Start free","cta_href":"#signup"}'
python3 -B server.py --home ./data status
python3 -B server.py --home ./data wake-prompt --reason miss
```

Via HTTP API (live, no restart):
```bash
curl -X POST http://127.0.0.1:8080/_llp/admin/variant \
  -H 'Content-Type: application/json' \
  -H 'X-LLP-Token: secret' \
  -d '{"id":"v2","headline":"Cut cloud bills 40% in 5 minutes","cta_text":"Scan free","cta_href":"#signup"}'
```

Via `--mind-cmd`: pass any command (local Qwen, Claude, Codex, custom script) that reads the wake prompt on `stdin` and prints a single variant JSON object on `stdout`.

## Deploy to `beets-host` (`34.172.59.183` / `*.beets.cloud`)

```bash
# Copy repo to /opt/living-page on beets-host, then:
sudo mkdir -p /var/lib/living-page
sudo cp deploy/living-page.service /etc/systemd/system/living-page.service
sudo cp deploy/nginx-llp.conf /etc/nginx/sites-available/llp.beets.cloud
sudo ln -sf /etc/nginx/sites-available/llp.beets.cloud /etc/nginx/sites-enabled/llp.beets.cloud
sudo systemctl daemon-reload && sudo systemctl enable --now living-page
sudo nginx -t && sudo systemctl reload nginx
```

## Verify
```bash
sha256sum -c kernels/SHA256SUMS
python3 -B -m unittest discover -v
```
