import csv
import math
import html
import os
import shutil
import subprocess
import sys

import model

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "out")

INK = "#191919"
INK2 = "#555a63"
INK3 = "#8a8f98"
RULE = "#e3e5e9"
S1, S2, S3, S4 = "#257de0", "#f47230", "#00b894", "#f2a600"
MARGIN_FILL = "#d5d9df"

M = model.build()
B = M["projections"]["base"]


def esc(s):
    return html.escape(str(s))


def eur(x, d=0):
    s = f"{abs(x):,.{d}f}"
    return ("−€" if x < 0 else "€") + s


def eurk(x):
    if abs(x) >= 1000:
        return ("−€" if x < 0 else "€") + f"{abs(x) / 1000:,.1f}k"
    return eur(x)


def pct(x, d=1):
    return f"{x * 100:.{d}f}%"


def usd(x, d=4):
    return f"${x:,.{d}f}"


def nice_step(span, target=5):
    raw = span / target
    mag = 10 ** len(str(int(raw))) / 10 if raw >= 1 else 1
    for m in (1, 2, 2.5, 5, 10):
        if raw <= m * mag:
            return m * mag
    return 10 * mag


def line_chart(series, w=720, h=250, y_min=0.0, y_max=None, fmt=eurk, marker=None, zero=False):
    pl, pr, pt, pb = 58, 128, 12, 30
    iw, ih = w - pl - pr, h - pt - pb
    allv = [v for _, _, vals in series for v in vals]
    lo = min(y_min, min(allv))
    hi = max(allv) if y_max is None else y_max
    step = nice_step(hi - lo)
    lo_t = math.floor(lo / step) * step
    lo = lo * 1.25 if lo < 0 and lo - lo_t > 0.5 * step else lo_t
    hi_t = step * (int(hi / step) + 1)
    n = len(series[0][2])

    def X(i):
        return pl + iw * i / (n - 1)

    def Y(v):
        return pt + ih * (1 - (v - lo) / (hi_t - lo))

    out = [f'<svg viewBox="0 0 {w} {h}" xmlns="http://www.w3.org/2000/svg" font-family="Plex, sans-serif">']
    t = math.ceil(lo / step - 1e-9) * step
    while t <= hi_t + 1e-9:
        y = Y(t)
        col = INK3 if (zero and abs(t) < 1e-9) else RULE
        sw = 1.2 if (zero and abs(t) < 1e-9) else 1
        out.append(f'<line x1="{pl}" x2="{pl + iw}" y1="{y:.1f}" y2="{y:.1f}" stroke="{col}" stroke-width="{sw}"/>')
        out.append(f'<text x="{pl - 8}" y="{y + 3.5:.1f}" font-size="10" fill="{INK2}" text-anchor="end">{esc(fmt(t))}</text>')
        t += step
    for i in range(n):
        m = i + 1
        if m == 1 or m % 3 == 0:
            out.append(f'<text x="{X(i):.1f}" y="{h - 12}" font-size="10" fill="{INK2}" text-anchor="middle">M{m}</text>')
    out.append(f'<line x1="{pl}" x2="{pl + iw}" y1="{pt + ih}" y2="{pt + ih}" stroke="{INK3}" stroke-width="1"/>')
    if marker:
        mi, mlabel = marker
        x = X(mi - 1)
        out.append(f'<line x1="{x:.1f}" x2="{x:.1f}" y1="{pt}" y2="{pt + ih}" stroke="{INK}" stroke-width="1" stroke-dasharray="3 3"/>')
        out.append(f'<text x="{x + 5:.1f}" y="{pt + 10}" font-size="10" fill="{INK}" font-weight="600">{esc(mlabel)}</text>')
    labels = []
    for name, color, vals in series:
        d = " ".join(f"{'M' if i == 0 else 'L'}{X(i):.1f},{Y(v):.1f}" for i, v in enumerate(vals))
        out.append(f'<path d="{d}" fill="none" stroke="{color}" stroke-width="2" stroke-linejoin="round" stroke-linecap="round"/>')
        out.append(f'<circle cx="{X(n - 1):.1f}" cy="{Y(vals[-1]):.1f}" r="4" fill="{color}" stroke="#fff" stroke-width="2"/>')
        labels.append([Y(vals[-1]), name, vals[-1], color])
    labels.sort()
    for i in range(1, len(labels)):
        if labels[i][0] - labels[i - 1][0] < 24:
            labels[i][0] = labels[i - 1][0] + 24
    for y, name, v, color in labels:
        out.append(f'<text x="{pl + iw + 10}" y="{y - 1:.1f}" font-size="10.5" fill="{INK}" font-weight="600">{esc(name)}</text>')
        out.append(f'<text x="{pl + iw + 10}" y="{y + 11:.1f}" font-size="10" fill="{INK2}">{esc(fmt(v))}</text>')
    out.append("</svg>")
    return "".join(out)


def stacked_bars(rows, w=760):
    pl, pr = 118, 150
    bh, gap = 24, 14
    h = 10 + len(rows) * (bh + gap)
    iw = w - pl - pr
    out = [f'<svg viewBox="0 0 {w} {h}" xmlns="http://www.w3.org/2000/svg" font-family="Plex, sans-serif">']
    for k, r in enumerate(rows):
        y = 6 + k * (bh + gap)
        out.append(f'<text x="0" y="{y + 13}" font-size="11" font-weight="600" fill="{INK}">{esc(r["name"])}</text>')
        out.append(f'<text x="0" y="{y + 26}" font-size="9.5" fill="{INK2}">{esc(eur(r["price"]))}/mo · {r["wakes"]} wakes</text>')
        segs = [
            ("AI", r["totals"]["AI"], S1),
            ("Infra", r["totals"]["Infra"] + r["totals"]["Email"], S2),
            ("MoR", r["totals"]["MoR"], S3),
            ("Margin", r["gross"], MARGIN_FILL),
        ]
        x = pl
        for j, (nm, v, col) in enumerate(segs):
            sw = iw * v / r["price"]
            rx = 4 if j == len(segs) - 1 else 0
            out.append(f'<rect x="{x:.1f}" y="{y}" width="{max(sw - 2, 0.8):.1f}" height="{bh}" fill="{col}" rx="{rx}"/>')
            share = v / r["price"]
            if sw > 34:
                tc = INK if col in (MARGIN_FILL, S3, S4, S2) else "#fff"
                out.append(f'<text x="{x + sw / 2 - 1:.1f}" y="{y + bh / 2 + 3.8:.1f}" font-size="9.5" fill="{tc}" text-anchor="middle" font-weight="600">{pct(share, 0) if share >= 0.1 else pct(share)}</text>')
            x += sw
        out.append(f'<text x="{pl + iw + 10}" y="{y + 13}" font-size="10.5" font-weight="600" fill="{INK}">GM {pct(r["gross_pct"])}</text>')
        out.append(f'<text x="{pl + iw + 10}" y="{y + 26}" font-size="9.5" fill="{INK2}">COGS {eur(r["cogs"], 2)}</text>')
    out.append("</svg>")
    return "".join(out)


def legend(items):
    return '<div class="legend">' + "".join(f'<span><i style="background:{c}"></i>{esc(n)}</span>' for n, c in items) + "</div>"


def table(head, rows, cls="", num_from=1, row_cls=None):
    th = "".join(f'<th class="{"n" if i >= num_from else ""}">{h}</th>' for i, h in enumerate(head))
    body = []
    for ri, r in enumerate(rows):
        rc = row_cls[ri] if row_cls else ""
        tds = "".join(f'<td class="{"n" if i >= num_from else ""}">{c}</td>' for i, c in enumerate(r))
        body.append(f'<tr class="{rc}">{tds}</tr>')
    return f'<table class="{cls}"><thead><tr>{th}</tr></thead><tbody>{"".join(body)}</tbody></table>'


def signed(x):
    return f'<span class="{"pos" if x >= 0 else "neg"}">{eur(x)}</span>'


def section_cover():
    u = B["unit"]
    bl = M["blended"]
    last = B["rows"][-1]
    return f"""
<div class="cover">
  <div class="brand">embody · Living Landing Page</div>
  <h1>Business Plan<br><span>v1</span>, locked baseline</h1>
  <p class="sub">Landing pages that test themselves, keep only what a holdout proves and roll back on their own.
  This plan covers the pitch, the pricing, the AI and infrastructure cost per client line by line, and a 24-month
  projection laid out for a French prévisionnel. The last part is the operating blueprint for running up to 50 sites with one human.</p>
  <div class="stamp">V1 LOCKED BASELINE · {model.LOCKED_ON} · ASSUMPTIONS SUBJECT TO ITERATION</div>
  <p class="howto"><strong>How to read this plan.</strong> Every figure is computed by one script (<code>model.py</code>) from the assumptions it states.
  Each is a <strong>v1 locked baseline</strong>: frozen so the prévisionnel has one consistent set of numbers, then revised against measured data
  from the first paying clients. Projections exclude founder remuneration and corporate tax (IS) unless a line says otherwise.</p>
  <div class="tiles">
    <div class="tile"><div class="k">Pricing (HT / month)</div><div class="v sm">€59 · €169 · €449</div><div class="d">Starter · Growth · Agency. Free 7-day Drop-Off X-Ray.</div></div>
    <div class="tile"><div class="k">Blended gross margin</div><div class="v">{pct(bl["gross_pct"], 0)}</div><div class="d">AI + infra + email + MoR fees = {eur(bl["cogs"], 2)} per {eur(bl["arpa"])} ARPA (base wakes).</div></div>
    <div class="tile"><div class="k">Break-even (clients)</div><div class="v">{u["be_steady"]} · {u["be_founder"]}</div><div class="d">Operating break-even · with a {eur(model.FOUNDER_PAY_PLACEHOLDER)}/mo founder cost (base).</div></div>
    <div class="tile"><div class="k">Base case MRR, month 24</div><div class="v">{eurk(last["mrr"])}</div><div class="d">{last["active"]} paying clients; LTV:CAC {u["ltv_cac"]:.1f}; CAC payback {u["payback"]:.1f} months.</div></div>
  </div>
  <div class="foot"><span>Prepared for expert-comptable review (prévisionnel) and as the executive pitch</span><span>All amounts EUR HT unless stated · FX {model.FX_EUR_PER_USD} EUR/USD</span></div>
</div>"""


def section_summary():
    u = B["unit"]
    bl = M["blended"]
    toc = [
        ("1", "Executive summary & 30-second pitch"), ("2", "Positioning & the live-teardown pitch"),
        ("3", "Target ICP & traffic qualification"), ("4", "Locked pricing & Proof-of-Lift guarantee"),
        ("5", "AI & infrastructure spend per client"), ("6", "Gross & contribution margin per tier"),
        ("7", "Fixed overhead, CAC & unit economics"), ("8", "24-month projections & break-even"),
        ("9", "Sensitivity"), ("10", "Autonomous operating blueprint (the 50-site template)"),
        ("11", "Notes for the expert-comptable"), ("A–C", "Annex: monthly prévisionnel, three scenarios"),
    ]
    toc_html = "".join(f"<div><span><b>{n}</b>{esc(t)}</span></div>" for n, t in toc)
    return f"""
<section>
  <div class="kicker">Contents</div>
  <div class="toc">{toc_html}</div>
  <h2 style="margin-top:7mm"><span class="num">1</span>Executive summary</h2>
  <p class="lede">Living Landing Page (LLP) attaches to a page that already gets paid traffic. It watches where visitors drop off,
  writes one challenger variant at a time, runs it against the incumbent on live traffic and keeps it only when the conversion lift
  holds up against a holdout. A failed challenger is rolled back automatically. Each month the client gets a
  <strong>Proof-of-Lift receipt</strong> computed from an append-only event log, so neither side has to argue about attribution.</p>
  <div class="callout"><div class="kicker">30-second pitch</div>
  <p class="pitch">“Your landing page should earn its keep without a CRO team. Paste one line of script (or just point us at the URL)
  and Living Landing Page shows you within a week where visitors drop off. After that it tests one change at a time on real traffic,
  keeps only what beats a held-out control and rolls back anything that hurts. Every month you get a receipt with the measured lift and
  its p-value. If the first 30 days show no verified lift, the next month is credited automatically.”</p></div>
  <h3>What already exists in the product (branch <code>embody/living-page</code>)</h3>
  <div class="grid2">
  <ul>
    <li><strong>188-line substrate, unmodified:</strong> <code>self.py</code> (98 lines: append-only <code>events.jsonl</code>, folded views, validated commands) and <code>embody.py</code> (90 lines: one traffic window in, at most one bet out, Laplace trust, automatic wake on a miss). SHA-256 pinned, Python stdlib only.</li>
    <li><strong>Three install modes:</strong> standalone page; zero-markup reverse proxy that injects the snippet before <code>&lt;/body&gt;</code>; or a single <code>&lt;script&gt;</code> tag with <code>data-llp</code> attributes.</li>
    <li><strong>Drop-off telemetry:</strong> scroll depth (25/50/75/100%), rage clicks, form abandons, overlay unlocks and device split, folded per window.</li>
  </ul>
  <ul>
    <li><strong>Canary A/B with holdout:</strong> deterministic hash bucketing, 50% canary split for the challenger and a 10% holdout kept on the original baseline after promotion.</li>
    <li><strong>Auto-promotion and auto-rollback:</strong> a challenger gets two windows to beat the incumbent by the minimum lift. If it misses, it is marked falsified, traffic returns to the incumbent and a visiting mind is woken with the source and scoreboard in its prompt.</li>
    <li><strong>Proof-of-Lift receipt:</strong> paired holdout comparison, Wilson intervals, two-proportion z-test p-value and the SHA-256 of the ledger it was folded from. Variants pass XSS/CSS guards before they go live.</li>
  </ul>
  </div>
  <div class="kpis">
    <div class="kpi"><div class="k">Blended ARPA</div><div class="v">{eur(bl["arpa"])}</div><div class="d">mix 50% Starter · 35% Growth · 15% Agency</div></div>
    <div class="kpi"><div class="k">Contribution / client / mo</div><div class="v">{eur(bl["contribution"])}</div><div class="d">{pct(bl["contribution_pct"], 0)} after COGS, escalations, guarantee</div></div>
    <div class="kpi"><div class="k">LTV : CAC (base)</div><div class="v">{u["ltv_cac"]:.1f}×</div><div class="d">LTV {eur(u["ltv"])} · CAC {eur(u["cac"])} · churn {pct(u["churn"], 0)}/mo</div></div>
    <div class="kpi"><div class="k">Peak cash need (base)</div><div class="v">{eur(-u["trough"])}</div><div class="d">cash-positive cumulatively by M{u["cash_positive_month"]}</div></div>
  </div>
</section>"""


def section_positioning():
    rows = [
        ["<strong>Living Landing Page</strong>", "1-line script or proxy; no code changes", "The system (visiting mind, bounded)", "Holdout + p-value receipt from the ledger", "Automatic, per window", "Flat per page, €59–449"],
        ["VWO / Optimizely", "Tag + experiment setup in the tool", "Your team or agency", "Dashboard stats inside the vendor tool", "Manual stop", "Traffic (MTU)-based plans; enterprise contracts"],
        ["Unbounce (Smart Traffic)", "Rebuild the page in their builder", "Your team writes the variants", "Routing optimisation, no holdout receipt", "Implicit (routing)", "Page-builder subscription"],
        ["AI CRO wrappers", "Paste URL, get suggestions", "LLM suggestions you implement", "None: suggestions are untested", "None", "Per seat / per audit"],
    ]
    f = M["funnel"]
    return f"""
<section>
  <h2><span class="num">2</span>Selling pitch & positioning</h2>
  <p class="lede">Hero positioning: <strong>“The landing page that proves its own lift.”</strong> Incumbents sell testing
  <em>tools</em> that still need someone to write the variants. AI wrappers write variants but never prove them. LLP does both, and the receipt turns the result into a number a CFO will sign off on.</p>
  {table(["", "Install", "Who writes variants", "Proof of result", "Rollback", "Pricing model"], rows, num_from=99)}
  <p class="tiny">Competitor descriptions are qualitative and indicative (December 2026); check current offers before quoting them to a client.</p>
  <div class="grid3">
    <div class="card"><div class="tag">Against VWO / Optimizely</div><h4>No CRO team required</h4><p class="small">Same statistical discipline (holdout, p-value), but the system writes the variants, ships them and pulls them back. The price is flat per page, not per tracked user.</p></div>
    <div class="card"><div class="tag">Against Unbounce</div><h4>Keep your stack</h4><p class="small">No rebuild in a page builder: works on the page that already ranks and already receives the ads, via one script or a reverse proxy.</p></div>
    <div class="card"><div class="tag">Against AI CRO wrappers</div><h4>Suggestions vs. receipts</h4><p class="small">A wrapper’s output is an opinion. LLP’s output is a measured lift against a holdout, or an automatic rollback when there is none.</p></div>
  </div>
  <h3>The automated live-teardown cold email</h3>
  <p>The sales motion uses the product itself. For each qualified prospect the system <strong>loads the prospect’s own landing page through the
  reverse proxy</strong> (no install), runs the DOM and visual audit, authors one challenger, renders both through the headless Chromium gate and sends
  a private, expiring link showing their page next to the challenger, with the reasoning. The prospect sees their own page improved before anyone asks for a call.</p>
  <div class="grid2">
  <div class="email">
    <div class="hdr">Subject: your /pricing page, rewritten (live preview inside)</div>
    <p>Hi Claire, I ran <strong>acme-ads.com/pricing</strong> through Living Landing Page. Three things stood out: the CTA sits below the fold on mobile,
    the headline is about you rather than the buyer, and the plan table has no anchor price.</p>
    <p>Here is your page with one challenger applied (private link, expires in 7 days, not indexed):<br><code>llp.beets.cloud/t/acme-7f3c</code></p>
    <p>If you add one line of script, we will measure your real drop-off for 7 days for free and then test this change on live traffic against a holdout. If it does not lift, it rolls back by itself.</p>
    <p class="muted">Reply “stop” and you will not hear from us again.</p>
  </div>
  <div>
    <h4>Why it converts</h4>
    <ul class="small">
      <li>Value is shown before it is asked for: the prospect’s own page, improved, in one click.</li>
      <li>Each teardown costs about <strong>{eur(f["cost_per_prospect"], 2)}</strong> all-in (proxy render, audit, authoring, data, sending).</li>
      <li>Base funnel per 1,000 teardowns: {pct(model.FUNNEL["base"]["install_rate"])} install the free X-Ray ({f["installs"]:.0f}), {pct(model.FUNNEL["base"]["paid_rate"], 0)} of those convert ({f["customers"]:.2f} clients), giving a pipeline CAC of {eur(f["cac_pipeline"])}, plus {eur(f["partner"])} partner/affiliate share = <strong>{eur(f["cac"])}</strong> (locked at {eur(model.SCENARIOS["base"]["cac"])}).</li>
    </ul>
    <h4>Guardrails (compliance)</h4>
    <ul class="small">
      <li>B2B only, to a professional address, on a subject tied to the recipient’s job, with a one-word opt-out (CNIL rules for B2B email prospecting; GDPR legitimate interest).</li>
      <li>Previews are private, <code>noindex</code>, watermarked, expire after 7 days and are never served on the prospect’s domain.</li>
      <li>Sending is volume-capped per domain and governed by a bet (§10): a missed reply-rate bet cuts the volume automatically.</li>
    </ul>
  </div>
  </div>
</section>"""


def section_icp_pricing():
    t = {x["key"]: x for x in model.TIERS}
    qual = [
        ["Paid-ads performance agencies", "5–30 client landing pages under management; spends client ad budget monthly", "Agency", "Highest LTV; white-label receipts give them something to show at each client review"],
        ["SMB SaaS (seed–Series A)", "≥ 3,000 visitors/mo on the page; a signup or demo form as the conversion", "Starter / Growth", "Fast decision cycle, founder-led purchase"],
        ["D2C brands", "≥ 3,000 visitors/mo; product landing pages behind paid social", "Starter / Growth", "Clear revenue per conversion"],
    ]
    excl = [
        ["Enterprise (> 500 staff, procurement, SSO/SLA asks)", "Long sales cycles, custom security reviews and legal redlines would break the zero-touch model"],
        ["Sites with < 1,500 visitors/mo on the page", "Too little traffic to reach a verified lift in 30 days, which means guarantee credits and early churn"],
        ["1,500–3,000 visitors/mo", "Accepted only on the free X-Ray; upgrade offered once traffic is above 3,000/mo for 2 consecutive weeks"],
        ["Regulated claims (health, finance promises, gambling)", "Generated copy needs a human legal review, which the zero-touch model cannot supply"],
    ]
    return f"""
<section>
  <h2><span class="num">3</span>Target ICP & traffic qualification</h2>
  <p class="lede">The guarantee is only safe when there is enough traffic to prove a lift inside 30 days. Qualification is therefore
  <strong>automatic and traffic-based</strong>: the free X-Ray measures real visitors before anyone is billed.</p>
  {table(["Segment", "Qualifies when", "Tier", "Why"], qual, num_from=99)}
  <h4>Explicitly excluded (to prevent churn and guarantee losses)</h4>
  {table(["Excluded", "Reason"], excl, num_from=99)}
  <div class="callout small"><strong>Automatic gate.</strong> At the end of the 7-day X-Ray the system extrapolates monthly visitors from the beacon count.
  Below 1,500/mo, checkout is not offered. Between 1,500 and 3,000 the X-Ray report says so honestly and offers a reminder. At 3,000 or more, the matching tier is pre-selected.</div>

</section>
<section>
  <h2><span class="num">4</span>Locked-in pricing</h2>
  <p class="lede">Four tiers, priced per page rather than per tracked visitor, so the bill does not grow when an ad campaign succeeds. Each paid tier
  has a hard cap on wakes, which is what lets the AI cost per client in §5 be stated as a ceiling.</p>
  <div class="tiers">
    <div class="tier"><div class="nm">Drop-Off X-Ray</div><div class="pr">€0 <small>/ 7 days</small></div><div class="usd">no card</div>
      <ul><li>1 page, snippet or proxy</li><li>Scroll, rage-click, form-abandon and device funnel</li><li>1 audited challenger, previewed (not run)</li><li>Traffic qualification verdict</li></ul></div>
    <div class="tier"><div class="nm">Starter</div><div class="pr">€{t["starter"]["price"]:.0f} <small>/ mo HT</small></div><div class="usd">US ${t["starter"]["usd"]}/mo</div>
      <ul><li>1 page</li><li>Up to 25k visitors/mo</li><li>Up to {t["starter"]["wake_cap"]} authoring wakes/mo</li><li>Canary + holdout, auto-rollback</li><li>Monthly Proof-of-Lift receipt</li></ul></div>
    <div class="tier feat"><div class="nm">Growth</div><div class="pr">€{t["growth"]["price"]:.0f} <small>/ mo HT</small></div><div class="usd">US ${t["growth"]["usd"]}/mo</div>
      <ul><li>5 pages</li><li>Up to 150k visitors/mo (pooled)</li><li>Up to {t["growth"]["wake_cap"]} wakes/mo</li><li>Weekly lift digests</li><li>Priority rollback alerts</li></ul></div>
    <div class="tier"><div class="nm">Agency</div><div class="pr">€{t["agency"]["price"]:.0f} <small>/ mo HT</small></div><div class="usd">US ${t["agency"]["usd"]}/mo</div>
      <ul><li>25 client pages</li><li>Up to 500k visitors/mo (pooled)</li><li>Up to {t["agency"]["wake_cap"]} wakes/mo</li><li>White-label Proof-of-Lift links per client</li><li>Client-ready monthly report</li></ul></div>
  </div>
  <div class="grid2">
  <div class="callout"><div class="kicker">Automated 30-day Proof-of-Lift credit guarantee</div>
  <p class="small">If the receipt for the first 30 paid days shows no promoted variant with a verified lift over the holdout, the second month is
  <strong>credited automatically</strong>, with no ticket and no negotiation. Both sides read the same receipt, folded from the same ledger, so there is nothing to dispute.
  The model books it as a revenue reduction (credit note) on {pct(model.SCENARIOS["base"]["guarantee"], 0)} of new clients in the base case
  ({pct(model.SCENARIOS["conservative"]["guarantee"], 0)} conservative / {pct(model.SCENARIOS["optimistic"]["guarantee"], 0)} optimistic).</p></div>
  <div class="small">
    <h4 style="margin-top:0">Pricing rules (locked)</h4>
    <ul>
      <li>EUR is the price of record; USD list prices are rounded equivalents for US buyers. Prices are exclusive of VAT, which the Merchant of Record adds and remits.</li>
      <li>Over-cap traffic is still served and measured, but tests run on a sample; the upgrade is suggested, never forced.</li>
      <li>Wake caps are a hard governor on AI spend per tier (§5), so a client can never cost more than its tier’s ceiling.</li>
      <li>Annual billing (10× monthly) is allowed but <strong>not modelled</strong> in v1, which keeps the cash view conservative.</li>
    </ul>
  </div>
  </div>
</section>"""


def section_ai_spend():
    calls = M["calls"]
    p = M["prices"]
    price_rows = [[f"Claude {k.split('-')[0].title()} 5.5", f"${v['in']:.2f}", f"${v['cached']:.2f}", f"${v['out']:.2f}"] for k, v in p.items()]
    call_rows = []
    for k in ("author_sonnet", "author_opus", "audit", "onboard_turn", "triage_screen", "triage_draft", "digest"):
        c = calls[k]
        call_rows.append([esc(c["label"]), f"{c['in']:,}", f"{c['cached']:,}", f"{c['out']:,}", usd(c["usd"]), eur(c["eur"], 4)])
    blend = M["author_wake_eur"]
    pair = M["wake_pair_eur"]
    wrows = []
    for t in model.TIERS:
        cells = [f"<strong>{t['name']}</strong> ({t['pages']} page{'s' if t['pages'] > 1 else ''}, cap {t['wake_cap']})"]
        for s in ("low", "base", "high"):
            r = next(x for x in M["tiers"][s] if x["key"] == t["key"])
            cells.append(f"{r['wakes']} · {eur(r['totals']['AI'], 2)}")
        wrows.append(cells)
    return f"""
<section>
  <h2><span class="num">5</span>AI & infrastructure spend per client</h2>
  <p class="lede">This is the line the expert-comptable needs most: what one client costs to serve each month. AI is billed per token by
  the model provider in USD, converted at a locked {model.FX_EUR_PER_USD} EUR/USD. A <strong>wake</strong> is one moment where the system calls a
  model: after a falsified challenger, after a promotion, or when the world drifts. Each authoring wake is paired with one DOM/visual audit
  of the rendered variant before it can go live.</p>
  <div class="grid2">
  <div><h4>Model price list used (USD per million tokens, Dec 2026)</h4>
  {table(["Model", "Input", "Cached input", "Output"], price_rows)}
  <p class="tiny">First-party API list prices. The substrate source, contract and system prompt (about 14k tokens) are sent as a cached prefix on every wake.</p></div>
  <div><h4>Routing rule (locked)</h4>
  <ul class="small">
    <li><strong>{pct(1 - model.OPUS_SHARE, 0)} of authoring wakes on Sonnet 5.5</strong>; {pct(model.OPUS_SHARE, 0)} escalate to Opus 5.5 (two consecutive falsified challengers on the same page, or a world-drift wake).</li>
    <li>Audits on Sonnet 5.5 with two screenshots (mobile + desktop) from the Chromium gate.</li>
    <li>Support is screened by Haiku 5.5 first (classification and prompt-injection detection), and only then drafted by Sonnet 5.5.</li>
    <li>Blended authoring wake: <strong>{eur(blend, 4)}</strong>; wake + audit pair: <strong>{eur(pair, 4)}</strong>.</li>
  </ul></div>
  </div>
  <h4>Token budget per call (locked v1 estimates)</h4>
  {table(["Call", "Input tok", "Cached tok", "Output tok", "USD / call", "EUR / call"], call_rows)}
  <p class="tiny">Output tokens include adaptive thinking. Onboarding runs {model.ONBOARD_TURNS} turns once per new client ({eur(M["blended"]["onboard_one_off"], 3)} one-off), amortised over the expected lifetime in the per-tier tables.</p>
  <h4>Wake scenarios: AI cost per client per month (wakes · EUR)</h4>
  <p class="small">Low / base / high = {model.WAKE_SCENARIOS["low"]} / {model.WAKE_SCENARIOS["base"]} / {model.WAKE_SCENARIOS["high"]} authoring wakes per page per month, capped by the tier governor. Values include audits, support, digests and amortised onboarding.</p>
  {table(["Tier", "Low", "Base", "High"], wrows)}
  <h4>Infrastructure assumptions</h4>
  <ul class="small">
    <li><strong>Compute:</strong> GCP VM (e2-standard-4, 100 GB disk) at {eur(model.INFRA["vm_eur_month"])}/mo hosts about {model.INFRA["vm_page_capacity"]} live pages (one stdlib process and log per page), which is {eur(model.INFRA["vm_eur_month"] / model.INFRA["vm_page_capacity"], 3)} per page. The control plane is in fixed overhead.</li>
    <li><strong>Bandwidth:</strong> {model.INFRA["kb_per_visitor_snippet"]} KB per visitor in snippet mode, {model.INFRA["kb_per_visitor_proxy"]} KB in reverse-proxy mode, assuming {pct(model.INFRA["proxy_share"], 0)} of pages are proxied; egress at {eur(model.INFRA["egress_eur_per_gb"], 2)}/GB.</li>
    <li><strong>Screenshot gate:</strong> headless Chromium renders every variant at two viewports before it is eligible ({eur(model.INFRA["gate_eur_per_wake"], 3)} per wake in burst CPU).</li>
    <li><strong>Email:</strong> Postmark/Resend transactional at {eur(model.INFRA["email_eur_each"], 4)} per email (base plan in fixed overhead). <strong>MoR:</strong> Paddle 5% + $0.50 per transaction (Lemon Squeezy is equivalent; Polar is slightly cheaper). The MoR collects and remits VAT worldwide.</li>
  </ul>
</section>"""


def tier_table(rows):
    head = ["Line (EUR / client / month)"] + [f"{r['name']} {eur(r['price'])}" for r in rows]
    body, cls = [], []
    body.append(["Price HT"] + [eur(r["price"], 2) for r in rows]); cls.append("hl")
    body.append(["Authoring wakes / month"] + [str(r["wakes"]) for r in rows]); cls.append("sub")
    for g, label in (("AI", "AI (model tokens)"), ("Infra", "Hosting & bandwidth"), ("Email", "Email"), ("MoR", "Merchant of Record")):
        body.append([label] + [eur(r["totals"][g], 2) for r in rows]); cls.append("group")
        for line in rows[0]["groups"][g]:
            body.append([esc(line)] + [eur(r["groups"][g][line], 2) for r in rows]); cls.append("sub")
    body.append(["Total COGS"] + [eur(r["cogs"], 2) for r in rows]); cls.append("total")
    body.append(["Gross margin (€)"] + [eur(r["gross"], 2) for r in rows]); cls.append("")
    body.append(["Gross margin (%)"] + [pct(r["gross_pct"]) for r in rows]); cls.append("hl")
    body.append(["Human escalation reserve (2% of tickets × 20 min × €60/h)"] + [eur(r["escalation"], 2) for r in rows]); cls.append("sub")
    body.append(["Guarantee credit reserve (amortised)"] + [eur(r["guarantee_reserve"], 2) for r in rows]); cls.append("sub")
    body.append(["Contribution margin (€)"] + [eur(r["contribution"], 2) for r in rows]); cls.append("total")
    body.append(["Contribution margin (%)"] + [pct(r["contribution_pct"]) for r in rows]); cls.append("hl")
    return table(head, body, cls="compact", row_cls=cls)


def section_margins():
    base = M["tiers"]["base"]
    summ = []
    for s in ("low", "base", "high"):
        rs = M["tiers"][s]
        summ.append([s.title()] + [f"{eur(r['cogs'], 2)} · {pct(r['gross_pct'])} · {eur(r['contribution'], 0)}" for r in rs])
    return f"""
<section>
  <h2><span class="num">6</span>Gross & contribution margin per tier</h2>
  <p class="small">Base wake scenario ({model.WAKE_SCENARIOS["base"]} wakes per page, tier-capped). COGS = AI + hosting + email + MoR fees.
  Contribution margin also deducts the human escalation reserve and the amortised guarantee credit (base: {pct(model.SCENARIOS["base"]["guarantee"], 0)} of new clients, over a {1 / model.SCENARIOS["base"]["churn"]:.1f}-month lifetime).</p>
  {tier_table(base)}
  {legend([("AI", S1), ("Infra + email", S2), ("MoR fees", S3), ("Gross margin", MARGIN_FILL)])}
  <figure>{stacked_bars(base)}<figcaption>Where each euro of price goes, base wakes. Agency carries the most AI per euro because it runs 25 pages; the wake cap is what keeps its margin above 75%.</figcaption></figure>
  <h4>Low / base / high wake scenarios (COGS · gross margin · contribution €)</h4>
  {table(["Scenario", "Starter", "Growth", "Agency"], summ)}
</section>"""


def section_unit():
    fx = [[esc(n), eur(v), c] for n, v, c in model.FIXED]
    fx.append(["<strong>Total fixed overhead / month</strong>", f"<strong>{eur(M['fixed_total'])}</strong>", ""])
    fx_cls = [""] * len(model.FIXED) + ["total"]
    urows = []
    labels = [("ARPA (blended)", lambda u: eur(u["arpa"], 2)), ("Gross margin %", lambda u: pct(u["gross_pct"])),
              ("Contribution / client / mo", lambda u: eur(u["contribution"], 2)), ("Monthly churn", lambda u: pct(u["churn"], 0)),
              ("Expected lifetime (months)", lambda u: f"{u['lifetime']:.1f}"), ("CAC (variable)", lambda u: eur(u["cac"])),
              ("LTV (contribution ÷ churn)", lambda u: eur(u["ltv"])), ("LTV : CAC", lambda u: f"{u['ltv_cac']:.1f}×"),
              ("CAC payback (months)", lambda u: f"{u['payback']:.1f}"),
              ("Break-even, fixed overhead only (clients)", lambda u: str(u["be_operational"])),
              ("Break-even incl. replacing churn at CAC (clients)", lambda u: str(u["be_steady"])),
              (f"Break-even incl. {eur(model.FOUNDER_PAY_PLACEHOLDER)}/mo founder cost (clients)", lambda u: str(u["be_founder"])),
              ("First month with a positive result", lambda u: f"M{u['first_positive_month']}"),
              ("Cumulative cash positive from", lambda u: f"M{u['cash_positive_month']}"),
              ("Peak cumulative cash need", lambda u: eur(-u["trough"]))]
    for lab, fn in labels:
        urows.append([lab] + [fn(M["projections"][k]["unit"]) for k in ("conservative", "base", "optimistic")])
    sc = model.SCENARIOS
    return f"""
<section>
  <h2><span class="num">7</span>Fixed overhead, CAC & unit economics</h2>
  <div class="grid2">
  <div>
  <h4 style="margin-top:0">Fixed monthly overhead (EUR HT), with suggested PCG accounts</h4>
  {table(["Line", "€ / mo", "PCG"], fx, cls="compact", row_cls=fx_cls)}
  <p class="tiny">PCG accounts are suggestions to validate. One-off launch costs of {eur(model.LAUNCH_ONE_OFF)} (company formalities, legal templates, trademark, domain warm-up) are booked in M1.
  Founder remuneration is <strong>not</strong> included; it is shown as a separate break-even line.</p>
  </div>
  <div>
  <h4 style="margin-top:0">How the break-even count is computed</h4>
  <p class="small"><strong>Fixed only:</strong> N = F ÷ c, where F = {eur(M["fixed_total"])} and c = contribution per client.<br>
  <strong>Steady state:</strong> each month churn × N clients must be replaced at CAC, so N = F ÷ (c − churn × CAC).<br>
  <strong>With founder cost:</strong> N = (F + {eur(model.FOUNDER_PAY_PLACEHOLDER)}) ÷ (c − churn × CAC). The {eur(model.FOUNDER_PAY_PLACEHOLDER)} is a placeholder for a loaded founder cost, to be set by the expert-comptable according to legal form (salary vs. dividends).</p>
  <h4>Scenario drivers (locked)</h4>
  {table(["Driver", "Cons.", "Base", "Opt."], [
      ["New clients in month m", f"{sc['conservative']['new_a']:.0f} + {sc['conservative']['new_b']:.2f}·m", f"{sc['base']['new_a']:.0f} + {sc['base']['new_b']:.2f}·m", f"{sc['optimistic']['new_a']:.0f} + {sc['optimistic']['new_b']:.2f}·m"],
      ["Monthly churn", pct(sc['conservative']['churn'], 0), pct(sc['base']['churn'], 0), pct(sc['optimistic']['churn'], 0)],
      ["CAC (variable)", eur(sc['conservative']['cac']), eur(sc['base']['cac']), eur(sc['optimistic']['cac'])],
      ["Guarantee credit rate", pct(sc['conservative']['guarantee'], 0), pct(sc['base']['guarantee'], 0), pct(sc['optimistic']['guarantee'], 0)],
      ["M24 teardowns needed / mo", f"{round(sc['conservative']['new_a'] + 24 * sc['conservative']['new_b']) / M['funnel']['customers'] * 1000 * 1.0:,.0f}", f"{round(sc['base']['new_a'] + 24 * sc['base']['new_b']) / M['funnel']['customers'] * 1000:,.0f}", f"{round(sc['optimistic']['new_a'] + 24 * sc['optimistic']['new_b']) / M['funnel']['customers'] * 1000:,.0f}"],
  ], cls="compact")}
  <p class="tiny">Teardown volume uses the base funnel conversion ({M["funnel"]["customers"]:.2f} clients per 1,000) for comparison; the conservative case’s higher CAC assumes a worse funnel.</p>
  </div>
  </div>
  <h4>Unit economics by scenario</h4>
  {table(["Metric", "Conservative", "Base", "Optimistic"], urows)}
</section>"""


def annual(rows, y):
    rs = rows[(y - 1) * 12: y * 12]
    keys = ["mrr", "credits", "revenue", "cogs", "escalation", "contribution", "acquisition", "fixed", "one_off", "result"]
    return {k: sum(r[k] for r in rs) for k in keys} | {"active_end": rs[-1]["active"], "new": sum(r["new"] for r in rs)}


def section_projections():
    ps = M["projections"]
    names = [("conservative", "Conservative", S2), ("base", "Base", S1), ("optimistic", "Optimistic", S3)]
    mrr = line_chart([(n, c, [r["mrr"] for r in ps[k]["rows"]]) for k, n, c in names], h=230)
    pl_rows = []
    lines = [("Paying clients at year end", "active_end", False), ("New clients in year", "new", False),
             ("Billed subscriptions (MRR sum)", "mrr", True), ("Guarantee credits (709)", "credits", True),
             ("Revenue HT, net of credits (706)", "revenue", True), ("COGS: AI, hosting, email, MoR (604/6222)", "cogs", True),
             ("Human escalation reserve", "escalation", True), ("Contribution", "contribution", True),
             ("Acquisition spend (623)", "acquisition", True), ("Fixed overhead", "fixed", True), ("Launch one-off", "one_off", True),
             ("Operating result before founder pay & IS", "result", True)]
    ann = {k: (annual(ps[k]["rows"], 1), annual(ps[k]["rows"], 2)) for k, _, _ in names}
    cls = []
    for lab, key, money in lines:
        cells = [lab]
        for k, _, _ in names:
            for y in (0, 1):
                v = ann[k][y][key]
                if key == "credits":
                    v = -v
                cells.append(eur(v) if money else str(v))
        pl_rows.append(cells)
        cls.append("total" if key in ("revenue", "result") else ("hl" if key == "contribution" else ""))
    ms = []
    for m in (6, 12, 18, 24):
        cells = [f"M{m}"]
        for k, _, _ in names:
            r = ps[k]["rows"][m - 1]
            cells.append(f"{r['active']} · {eurk(r['mrr'])} · {eurk(r['result'])}")
        ms.append(cells)
    return f"""
<section>
  <h2><span class="num">8</span>24-month projections & break-even</h2>
  <p class="small">M1 is the first commercial month. Clients are integers (churn is accumulated and applied whole). A client is billed in the month it converts; credits for the guarantee land the following month. The full monthly lines are in Annexes A–C and in <code>previsionnel.csv</code>.</p>
  <h4>MRR ramp by scenario</h4>
  <figure>{mrr}<figcaption>Monthly recurring revenue (EUR HT), end of month. Base reaches {eurk(ps["base"]["rows"][11]["mrr"])} at M12 and {eurk(ps["base"]["rows"][-1]["mrr"])} at M24.</figcaption></figure>
  <h4>Checkpoints (paying clients · MRR · monthly result)</h4>
  {table(["Month", "Conservative", "Base", "Optimistic"], ms)}
  <h4>Annual P&L view for the prévisionnel (EUR HT)</h4>
  {table(["Line", "Cons. Y1", "Cons. Y2", "Base Y1", "Base Y2", "Opt. Y1", "Opt. Y2"], pl_rows, cls="compact", row_cls=cls)}
</section>"""


def section_breakeven():
    ps = M["projections"]
    br = ps["base"]["rows"]
    u = ps["base"]["unit"]
    be = line_chart([("Revenue", S1, [r["revenue"] for r in br]), ("Total cost", S2, [r["total_cost"] for r in br])],
                    h=220, marker=(u["first_positive_month"], f"Break-even M{u['first_positive_month']}"))
    cum = line_chart([(n, c, [r["cumulative"] for r in ps[k]["rows"][:12]]) for k, n, c in
                      [("conservative", "Conservative", S2), ("base", "Base", S1), ("optimistic", "Optimistic", S3)]],
                     h=220, zero=True)
    return f"""
<section>
  <h3 style="margin-top:0">Monthly break-even, base case</h3>
  <p class="small">Total cost = COGS + escalation reserve + acquisition spend + fixed overhead (+ launch one-off in M1). Revenue is net of guarantee credits.
  The base case covers all monthly costs, growth acquisition included, from <strong>M{u["first_positive_month"]}</strong>, at {br[u["first_positive_month"] - 1]["active"]} paying clients.
  Without new acquisition, {u["be_steady"]} clients already cover the fixed overhead and churn replacement (§7).</p>
  <figure>{be}<figcaption>Revenue vs. total monthly cost (EUR HT), base scenario. The gap after break-even is the operating result before founder pay and IS.</figcaption></figure>
  <h3>Cumulative cash (financing need)</h3>
  <p class="small">The lowest point of each curve is the financing need. Base: <strong>{eur(-u["trough"])}</strong>; conservative: <strong>{eur(-ps["conservative"]["unit"]["trough"])}</strong>.
  Payments arrive within days through the MoR (no client receivables), and AI and hosting are billed monthly in arrears, so working capital stays small.</p>
  <figure>{cum}<figcaption>Cumulative operating cash over the first 12 months (EUR), before founder pay, IS and VAT timing. Zero line emphasised; months 13–24 are in the annexes.</figcaption></figure>
</section>"""


def section_sensitivity():
    rows = []
    for s in M["sensitivity"]:
        u = s["unit"]
        rows.append([esc(s["label"]).replace(" + CAC", "<br>+ CAC"), pct(u["gross_pct"]), eur(u["contribution"]), eur(u["ltv"]), f"{u['ltv_cac']:.1f}×",
                     f"{u['payback']:.1f}", str(u["be_steady"]), str(u["be_founder"]), f"M{u['cash_positive_month']}",
                     eurk(s["m24_mrr"]), eurk(s["m24_cum"])])
    cls = ["hl"] + [""] * (len(rows) - 2) + ["total"]
    return f"""
<section>
  <h2><span class="num">9</span>Sensitivity (base scenario, one change at a time)</h2>
  <p class="lede">Each row changes one locked assumption and reruns the full 24-month base model. The last row stacks the three worst moves at once.</p>
  {table(["Case", "GM %", "Contrib.", "LTV", "LTV:CAC", "Payback mo", "BE clients", "BE + founder", "Cash-positive", "M24 MRR", "M24 cum. cash"], rows, cls="sens", row_cls=cls)}
  <div class="grid2 small">
    <div><strong>Reading it.</strong> Doubling AI spend (tokens per wake ×2 or prices ×2) takes {(M["sensitivity"][0]["unit"]["gross_pct"] - M["sensitivity"][1]["unit"]["gross_pct"]) * 100:.0f} points off gross margin, but the business stays profitable and is cash-positive from M{M["sensitivity"][1]["unit"]["cash_positive_month"]} instead of M{M["sensitivity"][0]["unit"]["cash_positive_month"]}.
    AI is the largest variable cost after the MoR fee, which is why the wake cap per tier is a hard rule and not a soft target.</div>
    <div><strong>Most dangerous combination.</strong> Higher churn together with higher CAC: LTV:CAC falls from {M["sensitivity"][0]["unit"]["ltv_cac"]:.1f}× to {M["sensitivity"][-1]["unit"]["ltv_cac"]:.1f}×.
    It is still above the 3× threshold usually expected, but traffic qualification (§3) and the guarantee’s honesty become the levers that protect the plan.</div>
  </div>
  <h3>Tripwires: when the locked baseline must be revised</h3>
  <p class="small">The v1 numbers stay locked until one of these measured signals crosses its threshold. Each tripwire is itself a bet logged by the system, so a crossing is visible on the monthly portfolio receipt.</p>
  {table(["Signal (rolling 60 days)", "Locked v1", "Tripwire", "Automatic response"], [
      ["AI cost per client (blended)", eur(M["blended"]["ai"], 2), eur(2 * M["blended"]["ai"], 2), "Opus share drops from 20% to 10%; the audit reuses the cached DOM when the page has not changed"],
      ["Monthly churn", pct(model.SCENARIOS["base"]["churn"], 0), "9% for 2 months", "Traffic floor raised from 3,000 to 5,000 visitors/mo; exit reasons go to the authoring mind"],
      ["Guarantee credit rate", pct(model.SCENARIOS["base"]["guarantee"], 0), "35%", "The X-Ray verdict requires a measured drop-off hotspot before checkout is offered"],
      ["Blended CAC", eur(model.SCENARIOS["base"]["cac"]), eur(1.5 * model.SCENARIOS["base"]["cac"]), "Outbound volume halves; budget moves to the best-paying vertical page (organ 06)"],
      ["Escalations to the founder", "2% of tickets", "5% of tickets", "The support agent switches to draft-only; tool bounds are reviewed"],
  ], num_from=99)}
</section>"""


def section_blueprint():
    organs = [
        ("01", "Billing & ledger (Merchant of Record)", [
            "Paddle (or Lemon Squeezy / Polar) is the seller of record: checkout, VAT/GST worldwide, invoices, dunning, chargebacks.",
            "MoR webhooks are written as events into the append-only ledger; MRR, churn and credits are views folded from that ledger, never hand-kept spreadsheets.",
            "The guarantee credit is a validated command: it fires only when the 30-day receipt shows no verified lift."],
         "Bet: every MoR payout reconciles to the ledger view to the cent each month; a miss wakes the ops mind and freezes credits."),
        ("02", "Zero-touch provisioning + 24h beacon bet", [
            "Checkout creates the site home (its own event log), issues the snippet and the proxy hostname, and emails the install link.",
            "At provisioning the system places a bet: a first beacon from the client’s domain arrives within 24 hours.",
            "A missed bet wakes the onboarding helper, which sends a tailored fix (CMS-specific instructions or a switch to proxy mode)."],
         "Bet: ≥ 85% of new clients send a beacon within 24h; the rest get the helper, then the ntfy escalation."),
        ("03", "Tiered email & support agent", [
            "Haiku 5.5 screens every inbound message: classifies it and flags prompt-injection attempts. Message text is data, never an instruction.",
            "Tool bounds: read account, resend snippet, explain receipt, pause/resume tests, apply the rule-based credit. It cannot change prices, issue refunds or export data.",
            "About 2% of tickets (billing disputes, legal, anything unclear) escalate to the founder’s phone via ntfy, with a drafted reply."],
         "Bet: ≤ 2% escalation and zero out-of-bounds tool calls; an out-of-bounds attempt locks the agent to draft-only mode."),
        ("04", "Self-healing + auto-rollback", [
            "Per page: a challenger that misses its lift bet is falsified and traffic returns to the incumbent within the same window.",
            "Per fleet: health probes on the snippet, JS error beacons and proxy upstream status. Proxy mode fails open (passes the original page through untouched).",
            "Drift: an incumbent below its floor rate wakes the mind while the page stays live."],
         "Bet: no client page is ever served broken for more than one window; every rollback appears on the receipt."),
        ("05", "Bet-governed outbound & SEO acquisition", [
            "Teardown campaigns run in batches; each batch carries a bet on its reply and install rate.",
            "A missed bet halves the next batch’s volume and wakes the mind to rewrite targeting and copy; a kept bet raises the volume one step.",
            "SEO: each vertical page (for example /for-shopify-agencies) is itself a Living Landing Page that tests its own copy."],
         "Bet: blended CAC ≤ the locked scenario CAC over a rolling 60 days, otherwise spend ratchets down."),
        ("06", "Portfolio capital-allocation ratchet (50 sites)", [
            "The template runs up to 50 sites (LLP verticals, languages and later sister products), each with its own log and bets.",
            "Each month the AI and outbound budget moves toward the sites with the best verified CAC payback (≤ 3 months) and away from the rest.",
            "A site whose bets miss for 3 months in a row is retired; its learnings stay in the shared log."],
         "Bet: portfolio-level payback ≤ 3 months; the ratchet only moves budget on receipts, never on forecasts."),
    ]
    cards = "".join(
        f'<div class="organ"><div class="no">ORGAN {n}</div><h4>{esc(t)}</h4><ul>{"".join(f"<li>{esc(x)}</li>" for x in items)}</ul><div class="bet">{esc(bet)}</div></div>'
        for n, t, items, bet in organs)
    return f"""
<section>
  <h2><span class="num">10</span>Autonomous operating blueprint: the 50-site template</h2>
  <p class="lede">The business runs on the same substrate as the product: <code>self.py</code> keeps an append-only log and its views, while <code>embody.py</code> makes one
  falsifiable bet per window and wakes a mind when a bet misses. Six organs cover the whole company. Living Landing Page is site #1, and the same
  template is meant to carry up to 50 sites with one human who answers about 2% of escalations.</p>
  <div class="organs">{cards}</div>
  <div class="callout small" style="margin-top:3.5mm"><strong>What the human does.</strong> Answers ntfy escalations (target: a few per week), approves any change to prices or tool bounds,
  and reads one monthly portfolio receipt. Everything else is a bet the system keeps or misses on its own, with the receipt to show for it.</div>
</section>"""


def section_notes():
    q = [
        ("Revenue recognition with a Merchant of Record", "Paddle resells to the end client, so the company invoices Paddle. Should CA be the gross price HT with the commission in 6222 (as modelled), or the net payout? Gross vs. net changes the margin % but not the contribution in euros."),
        ("VAT", "The MoR collects and remits VAT to end clients. Remaining question: VAT treatment of the company’s supply to Paddle (Paddle Ltd is UK/Paddle.com; reverse charge, autoliquidation) and of US-dollar AI invoices from abroad."),
        ("Guarantee credits", "Modelled as rabais/avoirs in 709, in the month after acquisition. Should a provision be booked at each closing for credits not yet granted?"),
        ("Legal form & founder pay", "The €4,000/mo founder cost is a placeholder. Salary vs. dividends, social charges and the IS rate (15% reduced rate up to €42,500, then 25%) are left out of the result lines."),
        ("Capitalisation", "Can product development be capitalised (production immobilisée), or should all of it be expensed? v1 expenses everything and books launch costs in M1."),
        ("FX", f"AI and Postmark are billed in USD; the model locks {model.FX_EUR_PER_USD} EUR/USD. A ±10% FX move shifts AI cost by about ±{eur(M['blended']['ai'] * 0.1, 2)} per client per month."),
    ]
    reg = [
        ["Prices", "€59 / €169 / €449 HT; USD $65 / $185 / $495"], ["Mix", "50% Starter, 35% Growth, 15% Agency (constant)"],
        ["Wakes", f"{model.WAKE_SCENARIOS['low']}/{model.WAKE_SCENARIOS['base']}/{model.WAKE_SCENARIOS['high']} per page per month; caps 30 / 150 / 500"],
        ["Routing", f"{pct(1 - model.OPUS_SHARE, 0)} Sonnet 5.5 / {pct(model.OPUS_SHARE, 0)} Opus 5.5 for authoring; Sonnet audits; Haiku screening"],
        ["Token prices", "Opus $4/$20, Sonnet $2/$10, Haiku $0.10/$0.50 per M tok (input/output)"],
        ["FX", f"{model.FX_EUR_PER_USD} EUR per USD"], ["MoR", "5% + $0.50 per transaction"],
        ["Traffic", "Avg 12k / 70k / 220k visitors per client per month"], ["Fixed overhead", f"{eur(M['fixed_total'])}/mo; launch {eur(model.LAUNCH_ONE_OFF)} in M1"],
        ["Churn", "7% / 6% / 5% monthly (cons. / base / opt.)"], ["CAC", "€320 / €180 / €110"], ["Guarantee", "30% / 20% / 12% of new clients credited one month"],
    ]
    qs = "".join(f"<li><strong>{esc(a)}.</strong> {esc(b)}</li>" for a, b in q)
    return f"""
<section>
  <h2><span class="num">11</span>Notes for the expert-comptable</h2>
  <p class="lede">Points to settle before the numbers go into the prévisionnel. The model is built so that each one is a single parameter to change in <code>model.py</code>.</p>
  <ol class="small">{qs}</ol>
  <div class="grid2">
  <div><h4>Assumption register (v1 locked baseline)</h4>{table(["Assumption", "Value"], reg, cls="compact", num_from=99)}</div>
  <div><h4>Files delivered with this plan</h4>
  <ul class="small">
    <li><code>model.py</code>: every assumption and formula, stdlib Python, deterministic.</li>
    <li><code>previsionnel.csv</code>: 72 monthly lines (3 scenarios × 24 months), ready to import into a spreadsheet.</li>
    <li><code>businessplan.md</code>: the same tables in Markdown.</li>
    <li><code>build.py</code>: rebuilds the HTML, PDF and page previews from the model.</li>
  </ul>
  <h4>What will move these numbers first</h4>
  <ul class="small">
    <li>Measured tokens per wake from the first 10 clients, replacing the v1 estimates.</li>
    <li>Measured X-Ray install and conversion rates from the first 2,000 teardowns, replacing the base funnel.</li>
    <li>The real share of clients credited under the guarantee.</li>
  </ul>
  <h4>Glossary</h4>
  <p class="small"><strong>Wake</strong>: one model call cycle triggered by a missed or kept bet. <strong>Bet</strong>: a falsifiable expectation logged before the outcome. <strong>Receipt</strong>: the Proof-of-Lift report folded from the ledger. <strong>MoR</strong>: Merchant of Record. <strong>ARPA</strong>: average revenue per account. <strong>CAC</strong>: acquisition cost per paying client. <strong>LTV</strong>: contribution over the expected lifetime.</p>
  </div>
  </div>
</section>"""


def monthly_table(key):
    rows = M["projections"][key]["rows"]
    body = [[f"M{r['month']}", str(r["start"]), str(r["new"]), str(r["churned"]), str(r["active"]), eur(r["mrr"]), eur(-r["credits"]),
             eur(r["revenue"]), eur(r["cogs"] + r["escalation"]), eur(r["acquisition"]), eur(r["fixed"] + r["one_off"]),
             signed(r["result"]), signed(r["cumulative"])] for r in rows]
    return table(["Month", "Start", "New", "Churn", "End", "MRR", "Credits", "Revenue", "COGS+esc.", "Acquis.", "Fixed", "Result", "Cumulative"], body, cls="compact")


def section_annex():
    out = []
    for letter, key in (("A", "base"), ("B", "conservative"), ("C", "optimistic")):
        sc = model.SCENARIOS[key]
        out.append(f"""
<section>
  <h2><span class="num">{letter}</span>Monthly prévisionnel: {sc["name"]} scenario</h2>
  <p class="small">New clients = {sc["new_a"]:.0f} + {sc["new_b"]:.2f}·m · churn {pct(sc["churn"], 0)}/mo · CAC {eur(sc["cac"])} · guarantee {pct(sc["guarantee"], 0)} · ARPA {eur(M["blended"]["arpa"], 2)}. All EUR HT; result before founder pay and IS.</p>
  {monthly_table(key)}
</section>""")
    return "".join(out)


def render_html():
    with open(os.path.join(HERE, "style.css"), encoding="utf-8") as f:
        css = f.read()
    body = "".join([section_cover(), section_summary(), section_positioning(), section_icp_pricing(), section_ai_spend(),
                    section_margins(), section_unit(), section_projections(), section_breakeven(), section_sensitivity(),
                    section_blueprint(), section_notes(), section_annex()])
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>Living Landing Page · Business Plan v1</title>
<style>{css}</style></head><body>{body}</body></html>"""


def md_table(head, rows):
    out = ["| " + " | ".join(head) + " |", "|" + "|".join("---" for _ in head) + "|"]
    out += ["| " + " | ".join(str(c) for c in r) + " |" for r in rows]
    return "\n".join(out)


def render_md():
    bl = M["blended"]
    u = B["unit"]
    parts = [f"# Living Landing Page: Business Plan {model.VERSION} (locked baseline, {model.LOCKED_ON})",
             "All amounts EUR HT unless stated. Every figure comes from `model.py`; this file and `businessplan.pdf` are generated by `build.py`.",
             "## 30-second pitch",
             "Your landing page should earn its keep without a CRO team. Paste one line of script (or just point us at the URL) and Living Landing Page shows you within a week where visitors drop off. After that it tests one change at a time on real traffic, keeps only what beats a held-out control and rolls back anything that hurts. Every month you get a receipt with the measured lift and its p-value. If the first 30 days show no verified lift, the next month is credited automatically.",
             "## Pricing",
             md_table(["Tier", "EUR/mo HT", "USD", "Pages", "Visitors/mo", "Wake cap"],
                      [[t["name"], t["price"], t["usd"], t["pages"], f"{t['visitors_cap']:,}", t["wake_cap"]] for t in model.TIERS]),
             f"Free 7-day Drop-Off X-Ray. Automated 30-day Proof-of-Lift credit guarantee.",
             "## AI calls (token budget per call)",
             md_table(["Call", "Model", "Input", "Cached", "Output", "USD", "EUR"],
                      [[c["label"], c["model"], c["in"], c["cached"], c["out"], f"{c['usd']:.4f}", f"{c['eur']:.4f}"] for c in M["calls"].values()])]
    for s in ("low", "base", "high"):
        rs = M["tiers"][s]
        rows = [["Wakes"] + [r["wakes"] for r in rs]]
        for g in ("AI", "Infra", "Email", "MoR"):
            for line in rs[0]["groups"][g]:
                rows.append([f"{g}: {line}"] + [f"{r['groups'][g][line]:.2f}" for r in rs])
        rows += [["Total COGS"] + [f"{r['cogs']:.2f}" for r in rs], ["Gross margin %"] + [pct(r["gross_pct"]) for r in rs],
                 ["Contribution €"] + [f"{r['contribution']:.2f}" for r in rs], ["Contribution %"] + [pct(r["contribution_pct"]) for r in rs]]
        parts += [f"## Per-tier COGS, {s} wakes", md_table(["Line"] + [r["name"] for r in rs], rows)]
    parts += ["## Fixed overhead", md_table(["Line", "EUR/mo", "PCG"], [[n, v, c] for n, v, c in model.FIXED] + [["Total", M["fixed_total"], ""]]),
              f"Blended ARPA {bl['arpa']:.2f}, COGS {bl['cogs']:.2f}, gross margin {pct(bl['gross_pct'])}, contribution {bl['contribution']:.2f}.",
              "## Unit economics"]
    keys = ["arpa", "gross_pct", "contribution", "churn", "cac", "ltv", "ltv_cac", "payback", "be_operational", "be_steady", "be_founder", "first_positive_month", "cash_positive_month", "trough"]
    parts.append(md_table(["Metric", "Conservative", "Base", "Optimistic"],
                          [[k] + [(f"{M['projections'][s]['unit'][k]:.2f}" if isinstance(M['projections'][s]['unit'][k], float) else M['projections'][s]['unit'][k]) for s in ("conservative", "base", "optimistic")] for k in keys]))
    parts += ["## Sensitivity (base)", md_table(["Case", "GM %", "LTV:CAC", "BE clients", "BE + founder", "Cash + from", "M24 MRR", "M24 cum."],
                                                 [[s["label"], pct(s["unit"]["gross_pct"]), f"{s['unit']['ltv_cac']:.1f}", s["unit"]["be_steady"], s["unit"]["be_founder"], f"M{s['unit']['cash_positive_month']}", f"{s['m24_mrr']:.0f}", f"{s['m24_cum']:.0f}"] for s in M["sensitivity"]])]
    for key in ("base", "conservative", "optimistic"):
        parts += [f"## Monthly, {key}", md_table(["M", "Start", "New", "Churn", "End", "MRR", "Credits", "Revenue", "COGS", "Escalation", "Acquisition", "Fixed", "One-off", "Result", "Cumulative"],
                                                  [[r["month"], r["start"], r["new"], r["churned"], r["active"]] + [f"{r[k]:.0f}" for k in ("mrr", "credits", "revenue", "cogs", "escalation", "acquisition", "fixed", "one_off", "result", "cumulative")] for r in M["projections"][key]["rows"]])]
    parts.append(f"Base: operating break-even at {u['be_steady']} clients, {u['be_founder']} with founder cost; cash-positive from M{u['cash_positive_month']}.")
    return "\n\n".join(parts) + "\n"


def write_csv(path):
    cols = ["scenario", "month", "start", "new", "churned", "active", "mrr", "credits", "revenue", "cogs", "escalation", "contribution", "acquisition", "fixed", "one_off", "result", "cumulative"]
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(cols)
        for key in ("conservative", "base", "optimistic"):
            for r in M["projections"][key]["rows"]:
                w.writerow([key] + [r[c] if isinstance(r[c], int) else f"{r[c]:.2f}" for c in cols[1:]])


def chromium():
    for name in ("chromium", "chromium-browser", "google-chrome-stable", "google-chrome"):
        p = shutil.which(name)
        if p:
            return p
    sys.exit("build: no chromium found")


def main():
    os.makedirs(OUT, exist_ok=True)
    html_path = os.path.join(HERE, "businessplan.html")
    with open(html_path, "w", encoding="utf-8") as f:
        f.write(render_html())
    with open(os.path.join(HERE, "businessplan.md"), "w", encoding="utf-8") as f:
        f.write(render_md())
    write_csv(os.path.join(HERE, "previsionnel.csv"))
    pdf = os.path.join(OUT, "businessplan.pdf")
    subprocess.run([chromium(), "--headless=new", "--disable-gpu", "--no-sandbox", "--no-pdf-header-footer",
                    "--run-all-compositor-stages-before-draw", "--virtual-time-budget=5000",
                    f"--print-to-pdf={pdf}", "file://" + html_path], check=True, capture_output=True)
    if "--png" in sys.argv:
        for old in os.listdir(OUT):
            if old.startswith("page-") and old.endswith(".png"):
                os.remove(os.path.join(OUT, old))
        subprocess.run(["pdftoppm", "-png", "-r", "80", pdf, os.path.join(OUT, "page")], check=True)
    print(pdf)


if __name__ == "__main__":
    main()
