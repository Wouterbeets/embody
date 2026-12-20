import json
import math

VERSION = "v1.0"
LOCKED_ON = "2026-12-20"
FX_EUR_PER_USD = 0.93

PRICES_USD_PER_MTOK = {
    "opus-5.5": {"in": 4.00, "cached": 0.20, "out": 20.00},
    "sonnet-5.5": {"in": 2.00, "cached": 0.10, "out": 10.00},
    "haiku-5.5": {"in": 0.10, "cached": 0.01, "out": 0.50},
}

TIERS = [
    {"key": "starter", "name": "Starter", "price": 59.0, "usd": 65, "pages": 1, "visitors_cap": 25000,
     "visitors_avg": 12000, "wake_cap": 30, "tickets": 1, "emails": 25, "storage": 0.05, "mix": 0.50},
    {"key": "growth", "name": "Growth", "price": 169.0, "usd": 185, "pages": 5, "visitors_cap": 150000,
     "visitors_avg": 70000, "wake_cap": 150, "tickets": 2, "emails": 50, "storage": 0.15, "mix": 0.35},
    {"key": "agency", "name": "Agency", "price": 449.0, "usd": 495, "pages": 25, "visitors_cap": 500000,
     "visitors_avg": 220000, "wake_cap": 500, "tickets": 6, "emails": 250, "storage": 0.40, "mix": 0.15},
]

WAKE_SCENARIOS = {"low": 10, "base": 20, "high": 30}

CALLS = {
    "author_sonnet": {"label": "Variant authoring (Sonnet 5.5, default route)", "model": "sonnet-5.5",
                      "in": 18000, "cached": 14000, "out": 4000},
    "author_opus": {"label": "Variant authoring (Opus 5.5, escalation route)", "model": "opus-5.5",
                    "in": 18000, "cached": 14000, "out": 4000},
    "audit": {"label": "DOM + visual audit of the gated render (Sonnet 5.5, 2 screenshots)", "model": "sonnet-5.5",
              "in": 22000, "cached": 6000, "out": 1500},
    "onboard_turn": {"label": "Onboarding helper turn (Sonnet 5.5)", "model": "sonnet-5.5",
                     "in": 12000, "cached": 4000, "out": 1200},
    "triage_screen": {"label": "Support triage + injection screen (Haiku 5.5)", "model": "haiku-5.5",
                      "in": 3000, "cached": 0, "out": 200},
    "triage_draft": {"label": "Support reply draft (Sonnet 5.5)", "model": "sonnet-5.5",
                     "in": 10000, "cached": 4000, "out": 800},
    "digest": {"label": "Weekly Proof-of-Lift digest per page (Haiku 5.5)", "model": "haiku-5.5",
               "in": 6000, "cached": 0, "out": 600},
}

OPUS_SHARE = 0.20
ONBOARD_TURNS = 4

INFRA = {
    "vm_eur_month": 115.0,
    "vm_page_capacity": 200,
    "egress_eur_per_gb": 0.11,
    "kb_per_visitor_snippet": 8,
    "kb_per_visitor_proxy": 160,
    "proxy_share": 0.25,
    "gate_eur_per_wake": 0.002,
    "email_eur_each": 0.0015,
}

MOR = {"pct": 0.05, "fixed_usd": 0.50, "name": "Paddle (baseline); Lemon Squeezy / Polar equivalent"}

ESCALATION = {"rate": 0.02, "minutes": 20, "eur_per_hour": 60.0}

FIXED = [
    ("Control-plane VM share, monitoring, uptime probes", 45, "6135 / 604"),
    ("Domains, DNS, TLS, off-site backups", 12, "626 / 6135"),
    ("Transactional email base plan (Postmark)", 14, "604"),
    ("Outbound sending infrastructure (warmed domains, mailboxes)", 45, "623"),
    ("Prospect data & enrichment", 45, "623"),
    ("Office suite & small tools", 12, "651"),
    ("AI for running the business itself (allocator, SEO, ops wakes)", 40, "604"),
    ("Expert-comptable fees (placeholder, to set)", 150, "6226"),
    ("Bank account & payment tools", 12, "627"),
    ("RC Pro + cyber insurance", 45, "616"),
    ("Legal: CGV, DPA, RGPD register (amortised)", 25, "6226"),
    ("Contingency", 30, "6288"),
]
LAUNCH_ONE_OFF = 1500.0
FOUNDER_PAY_PLACEHOLDER = 4000.0

SCENARIOS = {
    "conservative": {"name": "Conservative", "new_a": 2.0, "new_b": 0.30, "churn": 0.07, "cac": 320.0, "guarantee": 0.30},
    "base": {"name": "Base", "new_a": 3.0, "new_b": 0.55, "churn": 0.06, "cac": 180.0, "guarantee": 0.20},
    "optimistic": {"name": "Optimistic", "new_a": 4.0, "new_b": 1.00, "churn": 0.05, "cac": 110.0, "guarantee": 0.12},
}
MONTHS = 24

FUNNEL = {
    "base": {"prospects": 1000, "install_rate": 0.015, "paid_rate": 0.25, "cost_per_prospect": 0.55, "partner_per_customer": 30},
}


def call_cost_usd(c, ai_mult=1.0):
    p = PRICES_USD_PER_MTOK[c["model"]]
    return ai_mult * (c["in"] * p["in"] + c["cached"] * p["cached"] + c["out"] * p["out"]) / 1e6


def call_cost_eur(c, ai_mult=1.0):
    return call_cost_usd(c, ai_mult) * FX_EUR_PER_USD


def author_wake_eur(ai_mult=1.0):
    return (1 - OPUS_SHARE) * call_cost_eur(CALLS["author_sonnet"], ai_mult) + OPUS_SHARE * call_cost_eur(CALLS["author_opus"], ai_mult)


def wake_pair_eur(ai_mult=1.0):
    return author_wake_eur(ai_mult) + call_cost_eur(CALLS["audit"], ai_mult)


def wakes_for(tier, scenario="base"):
    return min(tier["wake_cap"], WAKE_SCENARIOS[scenario] * tier["pages"])


def tier_cogs(tier, scenario="base", ai_mult=1.0, churn=0.06, guarantee=0.20, price_mult=1.0):
    price = tier["price"] * price_mult
    wakes = wakes_for(tier, scenario)
    lifetime = 1.0 / churn
    ai = {
        "Variant authoring wakes": wakes * author_wake_eur(ai_mult),
        "DOM / visual audit wakes": wakes * call_cost_eur(CALLS["audit"], ai_mult),
        "Onboarding helper (amortised)": ONBOARD_TURNS * call_cost_eur(CALLS["onboard_turn"], ai_mult) / lifetime,
        "Support triage + drafts": tier["tickets"] * (call_cost_eur(CALLS["triage_screen"], ai_mult) + call_cost_eur(CALLS["triage_draft"], ai_mult)),
        "Proof-of-Lift digests": tier["pages"] * 4 * call_cost_eur(CALLS["digest"], ai_mult),
    }
    kb = (1 - INFRA["proxy_share"]) * INFRA["kb_per_visitor_snippet"] + INFRA["proxy_share"] * INFRA["kb_per_visitor_proxy"]
    infra = {
        "Compute share (GCP VM, per page)": tier["pages"] * INFRA["vm_eur_month"] / INFRA["vm_page_capacity"],
        "Bandwidth (snippet + proxy blend)": tier["visitors_avg"] * kb / 1e6 * INFRA["egress_eur_per_gb"],
        "Headless Chromium screenshot gate": wakes * INFRA["gate_eur_per_wake"],
        "Event log storage + backups": tier["storage"],
    }
    email = {"Transactional + report email": tier["emails"] * INFRA["email_eur_each"]}
    mor = {"Merchant of Record (5% + $0.50)": price * MOR["pct"] + MOR["fixed_usd"] * FX_EUR_PER_USD}
    groups = {"AI": ai, "Infra": infra, "Email": email, "MoR": mor}
    totals = {g: sum(v.values()) for g, v in groups.items()}
    cogs = sum(totals.values())
    gross = price - cogs
    escalation = tier["tickets"] * ESCALATION["rate"] * ESCALATION["minutes"] / 60 * ESCALATION["eur_per_hour"]
    guarantee_reserve = guarantee * price / lifetime
    contribution = gross - escalation - guarantee_reserve
    return {
        "key": tier["key"], "name": tier["name"], "price": price, "wakes": wakes,
        "groups": groups, "totals": totals, "cogs": cogs, "gross": gross, "gross_pct": gross / price,
        "escalation": escalation, "guarantee_reserve": guarantee_reserve,
        "contribution": contribution, "contribution_pct": contribution / price,
    }


def blended(scenario="base", ai_mult=1.0, churn=0.06, guarantee=0.20, price_mult=1.0):
    rows = [tier_cogs(t, scenario, ai_mult, churn, guarantee, price_mult) for t in TIERS]
    arpa = sum(t["mix"] * r["price"] for t, r in zip(TIERS, rows))
    cogs = sum(t["mix"] * r["cogs"] for t, r in zip(TIERS, rows))
    ai = sum(t["mix"] * r["totals"]["AI"] for t, r in zip(TIERS, rows))
    escalation = sum(t["mix"] * r["escalation"] for t, r in zip(TIERS, rows))
    contribution = sum(t["mix"] * r["contribution"] for t, r in zip(TIERS, rows))
    onboard = ONBOARD_TURNS * call_cost_eur(CALLS["onboard_turn"], ai_mult)
    return {"arpa": arpa, "cogs": cogs, "ai": ai, "gross": arpa - cogs, "gross_pct": (arpa - cogs) / arpa,
            "escalation": escalation, "contribution": contribution, "contribution_pct": contribution / arpa,
            "onboard_one_off": onboard}


def fixed_total():
    return float(sum(v for _, v, _ in FIXED))


def project(sc, ai_mult=1.0, churn=None, cac_mult=1.0, price_mult=1.0):
    churn = sc["churn"] if churn is None else churn
    cac = sc["cac"] * cac_mult
    b = blended("base", ai_mult, churn, sc["guarantee"], price_mult)
    arpa = b["arpa"]
    per_cust_cogs = b["cogs"] - b["onboard_one_off"] * churn
    fixed = fixed_total()
    rows = []
    active = 0
    carry = 0.0
    prev_new = 0
    cum = 0.0
    for m in range(1, MONTHS + 1):
        new = int(round(sc["new_a"] + sc["new_b"] * m))
        carry += active * churn
        churned = int(math.floor(carry + 1e-9))
        carry -= churned
        start = active
        active = start - churned + new
        mrr = active * arpa
        credits = sc["guarantee"] * prev_new * arpa
        revenue = mrr - credits
        cogs = active * per_cust_cogs + new * b["onboard_one_off"]
        escalation = active * b["escalation"]
        contribution = revenue - cogs - escalation
        acquisition = new * cac
        one_off = LAUNCH_ONE_OFF if m == 1 else 0.0
        result = contribution - acquisition - fixed - one_off
        cum += result
        rows.append({
            "month": m, "start": start, "new": new, "churned": churned, "active": active,
            "mrr": mrr, "credits": credits, "revenue": revenue, "cogs": cogs, "escalation": escalation,
            "gross": revenue - cogs, "contribution": contribution, "acquisition": acquisition,
            "fixed": fixed, "one_off": one_off, "result": result, "cumulative": cum,
            "total_cost": cogs + escalation + acquisition + fixed + one_off,
        })
        prev_new = new
    first_positive = next((r["month"] for r in rows if r["result"] > 0), None)
    cash_positive = next((r["month"] for r in rows if r["cumulative"] > 0), None)
    trough = min(r["cumulative"] for r in rows)
    contrib = b["contribution"]
    ltv = contrib / churn
    unit = {
        "arpa": arpa, "gross_pct": b["gross_pct"], "contribution": contrib, "churn": churn, "cac": cac,
        "ltv": ltv, "ltv_cac": ltv / cac, "payback": cac / contrib,
        "lifetime": 1 / churn,
        "be_operational": math.ceil(fixed / contrib),
        "be_steady": math.ceil(fixed / (contrib - churn * cac)) if contrib > churn * cac else None,
        "be_founder": math.ceil((fixed + FOUNDER_PAY_PLACEHOLDER) / (contrib - churn * cac)) if contrib > churn * cac else None,
        "first_positive_month": first_positive, "cash_positive_month": cash_positive, "trough": trough,
    }
    return {"rows": rows, "unit": unit, "blended": b}


def sensitivity():
    base = SCENARIOS["base"]
    cases = [
        ("Base case", {}),
        ("AI spend ×2", {"ai_mult": 2.0}),
        ("AI spend ×3", {"ai_mult": 3.0}),
        ("Churn 9%/mo (vs 6%)", {"churn": 0.09}),
        ("CAC ×1.5 (€270)", {"cac_mult": 1.5}),
        ("Prices −20%", {"price_mult": 0.8}),
        ("AI ×2 + churn 9% + CAC ×1.5", {"ai_mult": 2.0, "churn": 0.09, "cac_mult": 1.5}),
    ]
    out = []
    for label, kw in cases:
        p = project(base, **kw)
        last = p["rows"][-1]
        out.append({"label": label, "unit": p["unit"], "m24_mrr": last["mrr"], "m24_result": last["result"],
                    "m24_cum": last["cumulative"], "m24_active": last["active"]})
    return out


def funnel_cac():
    f = FUNNEL["base"]
    customers = f["prospects"] * f["install_rate"] * f["paid_rate"]
    installs = f["prospects"] * f["install_rate"]
    xray = installs * (wake_pair_eur() + call_cost_eur(CALLS["audit"]))
    variable = f["prospects"] * f["cost_per_prospect"] + xray
    return {"prospects": f["prospects"], "installs": installs, "customers": customers,
            "cost_per_prospect": f["cost_per_prospect"], "xray_cost": xray,
            "cac_pipeline": variable / customers, "partner": f["partner_per_customer"],
            "cac": variable / customers + f["partner_per_customer"]}


def build():
    tiers = {s: [tier_cogs(t, s) for t in TIERS] for s in WAKE_SCENARIOS}
    proj = {k: project(v) for k, v in SCENARIOS.items()}
    return {
        "version": VERSION, "locked_on": LOCKED_ON, "fx": FX_EUR_PER_USD,
        "prices": PRICES_USD_PER_MTOK, "calls": {k: dict(v, usd=call_cost_usd(v), eur=call_cost_eur(v)) for k, v in CALLS.items()},
        "author_wake_eur": author_wake_eur(), "wake_pair_eur": wake_pair_eur(),
        "tiers_def": TIERS, "tiers": tiers, "blended": blended(),
        "fixed": FIXED, "fixed_total": fixed_total(), "launch": LAUNCH_ONE_OFF, "founder": FOUNDER_PAY_PLACEHOLDER,
        "scenarios": SCENARIOS, "projections": proj, "sensitivity": sensitivity(), "funnel": funnel_cac(),
        "infra": INFRA, "mor": MOR, "escalation": ESCALATION, "opus_share": OPUS_SHARE,
    }


if __name__ == "__main__":
    m = build()
    for s in WAKE_SCENARIOS:
        for r in m["tiers"][s]:
            print(s, r["name"], r["wakes"], {g: round(v, 2) for g, v in r["totals"].items()},
                  "cogs", round(r["cogs"], 2), "gm", round(100 * r["gross_pct"], 1), "cm", round(r["contribution"], 2), round(100 * r["contribution_pct"], 1))
    print("blended", {k: round(v, 3) for k, v in m["blended"].items()})
    print("wake pair", round(m["wake_pair_eur"], 4), "author", round(m["author_wake_eur"], 4))
    print("funnel", {k: round(v, 2) for k, v in m["funnel"].items()})
    for k, p in m["projections"].items():
        u = p["unit"]
        last = p["rows"][-1]
        r12 = p["rows"][11]
        print(k, {a: (round(b, 2) if isinstance(b, float) else b) for a, b in u.items()})
        print("   m12 active", r12["active"], "mrr", round(r12["mrr"]), "result", round(r12["result"]), "cum", round(r12["cumulative"]))
        print("   m24 active", last["active"], "mrr", round(last["mrr"]), "result", round(last["result"]), "cum", round(last["cumulative"]))
    for s in m["sensitivity"]:
        print(s["label"], round(s["unit"]["gross_pct"] * 100, 1), round(s["unit"]["ltv_cac"], 1), s["unit"]["be_steady"], s["unit"]["cash_positive_month"], round(s["m24_mrr"]), round(s["m24_cum"]))
    print(json.dumps({"fixed": fixed_total()}))
