import csv
import os
import re
import subprocess
import sys

import build as en
import model
from build import INK, INK2, S1, S2, S3, MARGIN_FILL, annual, chromium, esc, legend, line_chart, md_table, table

HERE = en.HERE
OUT = en.OUT
M = en.M
B = en.B

NB = "\u00a0"
NN = "\u202f"

SC_FR = {"conservative": "Prudent", "base": "Base", "optimistic": "Optimiste"}
SC_TITLE = {"conservative": "scénario prudent", "base": "scénario de base", "optimistic": "scénario optimiste"}

LINES_FR = {
    "Variant authoring wakes": "Réveils d’écriture de variantes",
    "DOM / visual audit wakes": "Réveils d’audit DOM / visuel",
    "Onboarding helper (amortised)": "Assistant d’onboarding (amorti)",
    "Support triage + drafts": "Tri du support + brouillons",
    "Proof-of-Lift digests": "Synthèses Proof-of-Lift",
    "Compute share (GCP VM, per page)": "Quote-part calcul (VM GCP, par page)",
    "Bandwidth (snippet + proxy blend)": "Bande passante (mix snippet + proxy)",
    "Headless Chromium screenshot gate": "Contrôle par captures Chromium headless",
    "Event log storage + backups": "Stockage du journal + sauvegardes",
    "Transactional + report email": "E-mails transactionnels + rapports",
    "Merchant of Record (5% + $0.50)": "Frais Merchant of Record (5 % + 0,50 $)",
}

CALLS_FR = {
    "author_sonnet": "Écriture de variante (Sonnet 5.5, par défaut)",
    "author_opus": "Écriture de variante (Opus 5.5, escalade)",
    "audit": "Audit DOM + visuel du rendu (Sonnet 5.5, 2 captures)",
    "onboard_turn": "Tour de l’assistant d’onboarding (Sonnet 5.5)",
    "triage_screen": "Tri du support + filtre anti-injection (Haiku 5.5)",
    "triage_draft": "Brouillon de réponse support (Sonnet 5.5)",
    "digest": "Synthèse hebdo Proof-of-Lift par page (Haiku 5.5)",
}

FIXED_FR = {
    "Control-plane VM share, monitoring, uptime probes": "VM du plan de contrôle, supervision, sondes",
    "Domains, DNS, TLS, off-site backups": "Domaines, DNS, TLS, sauvegardes externes",
    "Transactional email base plan (Postmark)": "Forfait e-mail transactionnel (Postmark)",
    "Outbound sending infrastructure (warmed domains, mailboxes)": "Infra d’envoi (domaines chauffés, boîtes mail)",
    "Prospect data & enrichment": "Données de prospection et enrichissement",
    "Office suite & small tools": "Suite bureautique et petits outils",
    "AI for running the business itself (allocator, SEO, ops wakes)": "IA de pilotage interne (allocation, SEO, ops)",
    "Expert-comptable fees (placeholder, to set)": "Honoraires expert-comptable (à fixer)",
    "Bank account & payment tools": "Compte bancaire et outils de paiement",
    "RC Pro + cyber insurance": "RC Pro + assurance cyber",
    "Legal: CGV, DPA, RGPD register (amortised)": "Juridique : CGV, DPA, registre RGPD (amorti)",
    "Contingency": "Divers et imprévus",
}

SENS_FR = {
    "Base case": "Cas de base",
    "AI spend ×2": "Dépense IA ×2",
    "AI spend ×3": "Dépense IA ×3",
    "Churn 9%/mo (vs 6%)": "Attrition 9 %/mois (vs 6 %)",
    "CAC ×1.5 (€270)": "CAC ×1,5 (270 €)",
    "Prices −20%": "Prix −20 %",
    "AI ×2 + churn 9% + CAC ×1.5": "IA ×2 + attrition 9 % + CAC ×1,5",
}

MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre", "décembre"]


def date_fr(iso):
    y, m, d = (int(x) for x in iso.split("-"))
    return f"{d} {MOIS[m - 1]} {y}"


def num(x, d=0):
    s = f"{abs(x):,.{d}f}".replace(",", NB).replace(".", ",")
    return ("−" if x < 0 and float(s.replace(NB, "").replace(",", ".")) != 0 else "") + s


def eur(x, d=0):
    return num(x, d) + NB + "€"


def eurk(x):
    if abs(x) >= 1000:
        return num(x / 1000, 1) + NB + "k€"
    return eur(x)


def pct(x, d=1):
    return num(x * 100, d) + NN + "%"


def usd(x, d=4):
    return num(x, d) + NB + "$"


def signed(x):
    return f'<span class="{"pos" if x >= 0 else "neg"}">{eur(x)}</span>'


def typo_text(s):
    s = re.sub(r"(?<=\d) (?=\d{3}(?!\d))", NB, s)
    s = re.sub(r"(?<=\d) ?%", NN + "%", s)
    s = re.sub(r"(?<=\d) €", NB + "€", s)
    s = re.sub(r"(?<=\S) ([;!?»])", NN + r"\1", s)
    s = re.sub(r"« ", "«" + NB, s)
    s = re.sub(r"(?<=\S) :(?=\s|$)", NB + ":", s)
    s = re.sub(r"§ (?=\d)", "§" + NB, s)
    s = re.sub(r"(?<=\d) (?=(?:mois|jours|semaines|heures|min|Ko|Go|k|pages?|clients?|sites|lignes|tours|réveils)\b)", NB, s)
    return s


def typo_html(h):
    out, skip = [], 0
    for part in re.split(r"(<[^>]+>)", h):
        if part.startswith("<"):
            tag = part[1:].split()[0].rstrip(">").lower() if len(part) > 2 else ""
            if tag in ("code", "style"):
                skip += 1
            elif tag in ("/code", "/style"):
                skip -= 1
            out.append(part)
        else:
            out.append(part if skip else re.sub(r"\b(X-Ray|p-value|SHA-256|Proof-of-Lift)\b", r'<span class="nw">\1</span>', typo_text(part)))
    return "".join(out)


def typo_md(s):
    return "".join(p if p.startswith("`") else typo_text(p) for p in re.split(r"(`[^`]*`)", s))


def stacked_bars(rows, w=760):
    pl, pr = 132, 150
    bh, gap = 24, 14
    h = 10 + len(rows) * (bh + gap)
    iw = w - pl - pr
    out = [f'<svg viewBox="0 0 {w} {h}" xmlns="http://www.w3.org/2000/svg" font-family="Plex, sans-serif">']
    for k, r in enumerate(rows):
        y = 6 + k * (bh + gap)
        out.append(f'<text x="0" y="{y + 13}" font-size="11" font-weight="600" fill="{INK}">{esc(r["name"])}</text>')
        out.append(f'<text x="0" y="{y + 26}" font-size="9.5" fill="{INK2}">{esc(eur(r["price"]))}/mois · {r["wakes"]} réveils</text>')
        segs = [
            ("IA", r["totals"]["AI"], S1),
            ("Infra", r["totals"]["Infra"] + r["totals"]["Email"], S2),
            ("MoR", r["totals"]["MoR"], S3),
            ("Marge", r["gross"], MARGIN_FILL),
        ]
        x = pl
        for j, (nm, v, col) in enumerate(segs):
            sw = iw * v / r["price"]
            rx = 4 if j == len(segs) - 1 else 0
            out.append(f'<rect x="{x:.1f}" y="{y}" width="{max(sw - 2, 0.8):.1f}" height="{bh}" fill="{col}" rx="{rx}"/>')
            share = v / r["price"]
            if sw > 40:
                tc = INK if col in (MARGIN_FILL, S3, S2) else "#fff"
                out.append(f'<text x="{x + sw / 2 - 1:.1f}" y="{y + bh / 2 + 3.8:.1f}" font-size="9.5" fill="{tc}" text-anchor="middle" font-weight="600">{pct(share, 0) if share >= 0.1 else pct(share)}</text>')
            x += sw
        out.append(f'<text x="{pl + iw + 10}" y="{y + 13}" font-size="10.5" font-weight="600" fill="{INK}">MB {pct(r["gross_pct"])}</text>')
        out.append(f'<text x="{pl + iw + 10}" y="{y + 26}" font-size="9.5" fill="{INK2}">Coût des ventes {eur(r["cogs"], 2)}</text>')
    out.append("</svg>")
    return "".join(out)


def section_cover():
    u = B["unit"]
    bl = M["blended"]
    last = B["rows"][-1]
    t = {x["key"]: x for x in model.TIERS}
    return f"""
<div class="cover">
  <div class="brand">embody · Living Landing Page</div>
  <h1>Business plan<br><span>v1</span>, base de référence verrouillée</h1>
  <p class="sub">Des landing pages qui se testent elles-mêmes, ne gardent que ce qu’un groupe témoin prouve et reviennent en arrière toutes seules.
  Ce plan couvre le pitch, les tarifs, le coût IA et infrastructure par client ligne à ligne, et un prévisionnel 24 mois
  présenté pour un expert-comptable. La dernière partie décrit le modèle de fonctionnement qui permet de piloter jusqu’à 50 sites avec une seule personne.</p>
  <div class="stamp">V1 · BASE VERROUILLÉE · {date_fr(model.LOCKED_ON).upper()} · HYPOTHÈSES APPELÉES À ÉVOLUER</div>
  <p class="howto"><strong>Comment lire ce plan.</strong> Chaque chiffre est calculé par un seul script (<code>model.py</code>) à partir des hypothèses qu’il énonce.
  L’ensemble forme une <strong>base de référence v1 verrouillée</strong> : figée pour que le prévisionnel repose sur un jeu de chiffres cohérent, puis révisée sur les données mesurées
  des premiers clients payants. Sauf mention contraire, les projections excluent la rémunération du dirigeant et l’impôt sur les sociétés (IS).</p>
  <div class="tiles">
    <div class="tile"><div class="k">Tarifs (HT / mois)</div><div class="v sm">{eur(t["starter"]["price"])} · {eur(t["growth"]["price"])} · {eur(t["agency"]["price"])}</div><div class="d">Starter · Growth · Agency. Diagnostic Drop-Off X-Ray gratuit 7 jours.</div></div>
    <div class="tile"><div class="k">Marge brute moyenne</div><div class="v">{pct(bl["gross_pct"], 0)}</div><div class="d">IA + infra + e-mail + frais MoR = {eur(bl["cogs"], 2)} pour un ARPA de {eur(bl["arpa"])} (réveils de base).</div></div>
    <div class="tile"><div class="k">Seuil de rentabilité (clients)</div><div class="v">{u["be_steady"]} · {u["be_founder"]}</div><div class="d">Seuil d’exploitation · avec un coût dirigeant de {eur(model.FOUNDER_PAY_PLACEHOLDER)}/mois (base).</div></div>
    <div class="tile"><div class="k">MRR au mois 24 (base)</div><div class="v">{eurk(last["mrr"])}</div><div class="d">{last["active"]} clients payants ; LTV:CAC {num(u["ltv_cac"], 1)} ; récupération du CAC en {num(u["payback"], 1)} mois.</div></div>
  </div>
  <div class="foot"><span>Préparé pour l’expert-comptable (prévisionnel) et comme pitch de direction</span><span>Montants en € HT sauf mention · {num(model.FX_EUR_PER_USD, 2)} EUR/USD</span></div>
</div>"""


def section_summary():
    u = B["unit"]
    bl = M["blended"]
    mix = " · ".join(f"{pct(t['mix'], 0)} {t['name']}" for t in model.TIERS)
    toc = [
        ("1", "Synthèse et pitch en 30 secondes"), ("2", "Positionnement et teardown en direct"),
        ("3", "Clientèle cible (ICP) et qualification par le trafic"), ("4", "Tarifs verrouillés et garantie Proof-of-Lift"),
        ("5", "Dépense IA et infrastructure par client"), ("6", "Marge brute et contribution par offre"),
        ("7", "Charges fixes, CAC et économie unitaire"), ("8", "Prévisionnel 24 mois et seuil de rentabilité"),
        ("9", "Sensibilité"), ("10", "Fonctionnement autonome (modèle 50 sites)"),
        ("11", "Notes pour l’expert-comptable"), ("A–C", "Annexes : prévisionnel mensuel, trois scénarios"),
    ]
    toc_html = "".join(f"<div><span><b>{n}</b>{esc(t)}</span></div>" for n, t in toc)
    return f"""
<section>
  <div class="kicker">Sommaire</div>
  <div class="toc">{toc_html}</div>
  <h2 style="margin-top:5mm"><span class="num">1</span>Synthèse</h2>
  <p class="lede">Living Landing Page (LLP) se greffe sur une page qui reçoit déjà du trafic payant. Il observe où les visiteurs décrochent,
  écrit une variante challenger à la fois, la confronte à la version en place sur le trafic réel et ne la garde que si le gain de conversion
  se confirme face à un groupe témoin. Un challenger qui échoue est retiré automatiquement. Chaque mois, le client reçoit un
  <strong>reçu Proof-of-Lift</strong> calculé à partir d’un journal d’événements en ajout seul : aucune des deux parties n’a à débattre de l’attribution.</p>
  <div class="callout"><div class="kicker">Pitch en 30 secondes</div>
  <p class="pitch">« Votre landing page devrait être rentable sans équipe CRO. Collez une ligne de script (ou donnez-nous simplement l’URL)
  et Living Landing Page vous montre en une semaine où vos visiteurs décrochent. Ensuite, il teste un changement à la fois sur le trafic réel,
  ne garde que ce qui bat un groupe témoin et annule tout ce qui fait baisser la conversion. Chaque mois, vous recevez un reçu avec le gain mesuré et
  sa p-value. Si les 30 premiers jours ne montrent aucun gain vérifié, le mois suivant vous est crédité automatiquement. »</p></div>
  <h3>Ce qui existe déjà dans le produit (branche <code>embody/living-page</code>)</h3>
  <div class="grid2">
  <ul>
    <li><strong>Substrat de 188 lignes, non modifié :</strong> <code>self.py</code> (98 lignes : <code>events.jsonl</code> en ajout seul, vues agrégées, commandes validées) et <code>embody.py</code> (90 lignes : une fenêtre de trafic en entrée, au plus un pari en sortie, confiance de Laplace, réveil sur échec). SHA-256 figés, Python standard uniquement.</li>
    <li><strong>Trois modes d’installation :</strong> page autonome ; reverse proxy sans balisage qui injecte le snippet avant <code>&lt;/body&gt;</code> ; ou une seule balise <code>&lt;script&gt;</code> avec des attributs <code>data-llp</code>.</li>
    <li><strong>Télémétrie des abandons :</strong> défilement (25/50/75/100 %), clics de rage, abandons de formulaire, overlays et appareils, agrégés par fenêtre.</li>
  </ul>
  <ul>
    <li><strong>A/B canari avec groupe témoin :</strong> répartition déterministe par hachage, 50 % du trafic sur le challenger en phase canari et 10 % de témoin maintenus sur la version d’origine après promotion.</li>
    <li><strong>Promotion et retour arrière automatiques :</strong> un challenger dispose de deux fenêtres pour battre la version en place du gain minimal. Sinon, il est réfuté, le trafic revient à la version en place et un modèle est réveillé avec le code source et les scores.</li>
    <li><strong>Reçu Proof-of-Lift :</strong> comparaison appariée au groupe témoin, intervalles de Wilson, p-value d’un test z à deux proportions et SHA-256 du journal dont il est issu. Contrôles XSS/CSS avant toute mise en ligne.</li>
  </ul>
  </div>
  <div class="kpis">
    <div class="kpi"><div class="k">ARPA moyen</div><div class="v">{eur(bl["arpa"])}</div><div class="d">mix {mix}</div></div>
    <div class="kpi"><div class="k">Contribution unitaire / mois</div><div class="v">{eur(bl["contribution"])}</div><div class="d">{pct(bl["contribution_pct"], 0)} après coût des ventes, escalades, garantie</div></div>
    <div class="kpi"><div class="k">LTV : CAC (base)</div><div class="v">{num(u["ltv_cac"], 1)}×</div><div class="d">LTV {eur(u["ltv"])} · CAC {eur(u["cac"])} · attrition {pct(u["churn"], 0)}/mois</div></div>
    <div class="kpi"><div class="k">Pic de besoin de trésorerie</div><div class="v">{eur(-u["trough"])}</div><div class="d">trésorerie cumulée positive dès M{u["cash_positive_month"]} (base)</div></div>
  </div>
</section>"""


def section_positioning():
    lo = min(t["price"] for t in model.TIERS)
    hi = max(t["price"] for t in model.TIERS)
    rows = [
        ["<strong>Living Landing Page</strong>", "1 ligne de script ou proxy ; aucune modification de code", "Le système (modèle réveillé, borné)", "Reçu avec groupe témoin et p-value issu du journal", "Automatique, à chaque fenêtre", f"Forfait par page, de {num(lo)} à {eur(hi)}"],
        ["VWO / Optimizely", "Balise + paramétrage des tests dans l’outil", "Votre équipe ou votre agence", "Statistiques dans le tableau de bord de l’éditeur", "Arrêt manuel", "Forfaits au trafic (MTU) ; contrats grands comptes"],
        ["Unbounce (Smart Traffic)", "Reconstruire la page dans leur éditeur", "Votre équipe écrit les variantes", "Optimisation du routage, sans reçu témoin", "Implicite (routage)", "Abonnement à l’éditeur de pages"],
        ["Surcouches IA de CRO", "Coller l’URL, recevoir des suggestions", "Suggestions d’un LLM, à implémenter soi-même", "Aucune : suggestions non testées", "Aucun", "Par utilisateur / par audit"],
    ]
    f = M["funnel"]
    fb = model.FUNNEL["base"]
    return f"""
<section>
  <h2><span class="num">2</span>Pitch commercial et positionnement</h2>
  <p class="lede">Positionnement principal : <strong>« La landing page qui prouve son propre gain. »</strong> Les acteurs en place vendent des
  <em>outils</em> de test qui exigent quelqu’un pour écrire les variantes ; les surcouches IA les écrivent sans jamais les prouver. LLP fait les deux, et le reçu donne un chiffre qu’un directeur financier peut valider.</p>
  {table(["", "Installation", "Qui écrit les variantes", "Preuve du résultat", "Retour arrière", "Modèle tarifaire"], rows, cls="compact", num_from=99)}
  <p class="tiny">Les descriptions des concurrents sont qualitatives et indicatives (décembre 2026) ; vérifier les offres en vigueur avant de les citer à un client.</p>
  <div class="grid3">
    <div class="card"><div class="tag">Face à VWO / Optimizely</div><h4>Pas besoin d’équipe CRO</h4><p class="small">Même rigueur statistique (témoin, p-value), mais le système écrit, publie et retire les variantes. Forfait par page, pas par utilisateur suivi.</p></div>
    <div class="card"><div class="tag">Face à Unbounce</div><h4>Gardez votre stack</h4><p class="small">Aucune reconstruction dans un éditeur : LLP agit sur la page déjà référencée et déjà ciblée par les publicités, via un script ou un proxy.</p></div>
    <div class="card"><div class="tag">Face aux surcouches IA</div><h4>Des reçus, pas des suggestions</h4><p class="small">Une surcouche produit une opinion. LLP produit un gain mesuré face à un groupe témoin, ou un retour arrière automatique.</p></div>
  </div>
  <h3>Le cold e-mail « teardown en direct », automatisé</h3>
  <p>La prospection utilise le produit lui-même. Pour chaque prospect qualifié, le système <strong>charge la landing page du prospect via le
  reverse proxy</strong> (sans installation), lance l’audit DOM et visuel, écrit un challenger, rend les deux versions dans Chromium headless et envoie
  un lien privé et temporaire montrant sa page à côté du challenger, avec le raisonnement. Le prospect voit sa page améliorée avant qu’on lui demande un rendez-vous.</p>
  <div class="grid2">
  <div class="email">
    <div class="hdr">Objet : votre page /tarifs, réécrite (aperçu en direct à l’intérieur)</div>
    <p>Bonjour Claire, j’ai passé <strong>acme-ads.fr/tarifs</strong> dans Living Landing Page. Trois points ressortent : sur mobile, le bouton d’action est sous la ligne de flottaison,
    le titre parle de vous plutôt que de l’acheteur, et le tableau des offres n’a pas de prix d’ancrage.</p>
    <p>Voici votre page avec un challenger appliqué (lien privé, expire dans 7 jours, non indexé) :<br><code>llp.beets.cloud/t/acme-7f3c</code></p>
    <p>Avec une ligne de script, nous mesurons gratuitement vos abandons réels pendant 7 jours, puis testons ce changement sur le trafic réel face à un groupe témoin. S’il n’apporte rien, il est retiré tout seul.</p>
    <p class="muted">Répondez « stop » et nous ne vous écrirons plus.</p>
  </div>
  <div>
    <h4>Pourquoi cela convertit</h4>
    <ul class="small">
      <li>La valeur est montrée avant d’être demandée : la propre page du prospect, améliorée, en un clic.</li>
      <li>Chaque teardown coûte environ <strong>{eur(f["cost_per_prospect"], 2)}</strong> tout compris (rendu proxy, audit, écriture, données, envoi).</li>
      <li>Entonnoir de base pour {num(f["prospects"])} teardowns : {pct(fb["install_rate"])} installent le X-Ray gratuit ({num(f["installs"])}), {pct(fb["paid_rate"], 0)} d’entre eux deviennent clients ({num(f["customers"], 2)} clients), soit un CAC de pipeline de {eur(f["cac_pipeline"])}, plus {eur(f["partner"])} de commission partenaire/affiliation = <strong>{eur(f["cac"])}</strong> (verrouillé à {eur(model.SCENARIOS["base"]["cac"])}).</li>
    </ul>
    <h4>Garde-fous (conformité)</h4>
    <ul class="small">
      <li>B2B uniquement, vers une adresse professionnelle, sur un sujet lié à la fonction du destinataire, avec une désinscription en un mot (règles CNIL de prospection B2B par e-mail ; intérêt légitime au sens du RGPD).</li>
      <li>Les aperçus sont privés, en <code>noindex</code>, filigranés, expirent après 7 jours et ne sont jamais servis sur le domaine du prospect.</li>
      <li>Les envois sont plafonnés par domaine et pilotés par un pari (§ 10) : un pari manqué sur le taux de réponse réduit automatiquement le volume.</li>
    </ul>
  </div>
  </div>
</section>"""


def section_icp_pricing():
    t = {x["key"]: x for x in model.TIERS}
    qual = [
        ["Agences de performance (paid ads)", "5 à 30 landing pages clients gérées ; dépensent chaque mois le budget publicitaire de leurs clients", "Agency", "LTV la plus élevée ; les reçus en marque blanche leur donnent un résultat à présenter à chaque revue client"],
        ["SaaS PME (seed à série A)", "3 000 visiteurs/mois ou plus sur la page ; un formulaire d’inscription ou de démo comme conversion", "Starter / Growth", "Cycle de décision court, achat porté par le fondateur"],
        ["Marques D2C", "3 000 visiteurs/mois ou plus ; landing pages produit derrière du social payant", "Starter / Growth", "Chiffre d’affaires par conversion clairement identifié"],
    ]
    excl = [
        ["Grands comptes (plus de 500 salariés, achats, exigences SSO/SLA)", "Cycles de vente longs, revues de sécurité sur mesure et négociations juridiques incompatibles avec le modèle sans intervention humaine"],
        ["Pages à moins de 1 500 visiteurs/mois", "Trop peu de trafic pour atteindre un gain vérifié en 30 jours, donc avoirs de garantie et départs précoces"],
        ["1 500 à 3 000 visiteurs/mois", "Acceptés uniquement sur le X-Ray gratuit ; passage à une offre payante proposé dès que le trafic dépasse 3 000/mois pendant 2 semaines consécutives"],
        ["Allégations réglementées (santé, promesses financières, jeux d’argent)", "Le texte généré exigerait une relecture juridique humaine, que le modèle sans intervention ne peut pas fournir"],
    ]
    return f"""
<section>
  <h2><span class="num">3</span>Clientèle cible (ICP) et qualification par le trafic</h2>
  <p class="lede">La garantie n’est tenable que s’il y a assez de trafic pour prouver un gain en 30 jours. La qualification est donc
  <strong>automatique et fondée sur le trafic</strong> : le X-Ray gratuit mesure les vrais visiteurs avant toute facturation.</p>
  {table(["Segment", "Qualifié si", "Offre", "Pourquoi"], qual, num_from=99)}
  <h4>Exclus explicitement (pour éviter l’attrition et les pertes sur la garantie)</h4>
  {table(["Exclu", "Raison"], excl, num_from=99)}
  <div class="callout small"><strong>Filtre automatique.</strong> À la fin du X-Ray de 7 jours, le système extrapole les visiteurs mensuels à partir du nombre de balises reçues.
  Sous 1 500/mois, le paiement n’est pas proposé. Entre 1 500 et 3 000, le rapport X-Ray le dit honnêtement et propose un rappel. À partir de 3 000, l’offre adaptée est présélectionnée.</div>

</section>
<section>
  <h2><span class="num">4</span>Tarifs verrouillés</h2>
  <p class="lede">Quatre offres, tarifées à la page et non au visiteur suivi, pour que la facture n’augmente pas quand une campagne publicitaire réussit. Chaque offre payante
  a un plafond strict de réveils, ce qui permet d’énoncer le coût IA par client du § 5 comme un plafond.</p>
  <div class="tiers">
    <div class="tier"><div class="nm">Drop-Off X-Ray</div><div class="pr">0 € <small>/ 7 jours</small></div><div class="usd">sans carte bancaire</div>
      <ul><li>1 page, snippet ou proxy</li><li>Entonnoir défilement, clics de rage, abandons de formulaire et appareils</li><li>1 challenger audité, en aperçu (non testé)</li><li>Verdict de qualification du trafic</li></ul></div>
    <div class="tier"><div class="nm">Starter</div><div class="pr">{eur(t["starter"]["price"])} <small>/ mois HT</small></div><div class="usd">{t["starter"]["usd"]} $ US/mois</div>
      <ul><li>1 page</li><li>Jusqu’à 25 k visiteurs/mois</li><li>Jusqu’à {t["starter"]["wake_cap"]} réveils d’écriture/mois</li><li>Canari + groupe témoin, retour arrière automatique</li><li>Reçu Proof-of-Lift mensuel</li></ul></div>
    <div class="tier feat"><div class="nm">Growth</div><div class="pr">{eur(t["growth"]["price"])} <small>/ mois HT</small></div><div class="usd">{t["growth"]["usd"]} $ US/mois</div>
      <ul><li>5 pages</li><li>Jusqu’à 150 k visiteurs/mois (mutualisés)</li><li>Jusqu’à {t["growth"]["wake_cap"]} réveils/mois</li><li>Synthèses hebdomadaires des gains</li><li>Alertes de retour arrière prioritaires</li></ul></div>
    <div class="tier"><div class="nm">Agency</div><div class="pr">{eur(t["agency"]["price"])} <small>/ mois HT</small></div><div class="usd">{t["agency"]["usd"]} $ US/mois</div>
      <ul><li>25 pages clients</li><li>Jusqu’à 500 k visiteurs/mois (mutualisés)</li><li>Jusqu’à {t["agency"]["wake_cap"]} réveils/mois</li><li>Liens Proof-of-Lift en marque blanche par client</li><li>Rapport mensuel prêt à présenter au client</li></ul></div>
  </div>
  <div class="grid2">
  <div class="callout"><div class="kicker">Garantie Proof-of-Lift : avoir automatique à 30 jours</div>
  <p class="small">Si le reçu des 30 premiers jours payants ne montre aucune variante promue avec un gain vérifié face au groupe témoin, le deuxième mois est
  <strong>crédité automatiquement</strong>, sans ticket ni négociation. Les deux parties lisent le même reçu, issu du même journal : il n’y a rien à contester.
  Le modèle le comptabilise en réduction du chiffre d’affaires (avoir) sur {pct(model.SCENARIOS["base"]["guarantee"], 0)} des nouveaux clients dans le scénario de base
  ({pct(model.SCENARIOS["conservative"]["guarantee"], 0)} en prudent / {pct(model.SCENARIOS["optimistic"]["guarantee"], 0)} en optimiste).</p></div>
  <div class="small">
    <h4 style="margin-top:0">Règles tarifaires (verrouillées)</h4>
    <ul>
      <li>L’euro est la devise de référence ; les prix en dollars sont des équivalents arrondis pour les acheteurs américains. Les prix s’entendent hors TVA, que le Merchant of Record ajoute et reverse.</li>
      <li>Le trafic au-delà du plafond reste servi et mesuré, mais les tests portent sur un échantillon ; le passage à l’offre supérieure est suggéré, jamais imposé.</li>
      <li>Les plafonds de réveils bornent strictement la dépense IA par offre (§ 5) : un client ne peut jamais coûter plus que le plafond de son offre.</li>
      <li>La facturation annuelle (10 × le mensuel) est possible mais <strong>non modélisée</strong> en v1, ce qui garde une vision de trésorerie prudente.</li>
    </ul>
  </div>
  </div>
</section>"""


def section_ai_spend():
    calls = M["calls"]
    p = M["prices"]
    price_rows = [[f"Claude {k.split('-')[0].title()} 5.5", usd(v["in"], 2), usd(v["cached"], 2), usd(v["out"], 2)] for k, v in p.items()]
    call_rows = []
    for k in ("author_sonnet", "author_opus", "audit", "onboard_turn", "triage_screen", "triage_draft", "digest"):
        c = calls[k]
        call_rows.append([esc(CALLS_FR[k]), num(c["in"]), num(c["cached"]), num(c["out"]), usd(c["usd"]), eur(c["eur"], 4)])
    blend = M["author_wake_eur"]
    pair = M["wake_pair_eur"]
    wrows = []
    for t in model.TIERS:
        cells = [f"<strong>{t['name']}</strong> ({t['pages']} page{'s' if t['pages'] > 1 else ''}, plafond {t['wake_cap']})"]
        for s in ("low", "base", "high"):
            r = next(x for x in M["tiers"][s] if x["key"] == t["key"])
            cells.append(f"{r['wakes']} · {eur(r['totals']['AI'], 2)}")
        wrows.append(cells)
    inf = model.INFRA
    return f"""
<section>
  <h2><span class="num">5</span>Dépense IA et infrastructure par client</h2>
  <p class="lede">C’est la ligne dont l’expert-comptable a le plus besoin : ce que coûte un client à servir chaque mois. L’IA est facturée au token par
  le fournisseur, en dollars, convertis au taux verrouillé de {num(model.FX_EUR_PER_USD, 2)} EUR/USD. Un <strong>réveil</strong> est un moment où le système appelle un
  modèle : après un challenger réfuté, une promotion ou une dérive. Chaque réveil d’écriture est suivi d’un audit DOM/visuel de la variante avant toute mise en ligne.</p>
  <div class="grid2">
  <div><h4>Prix des modèles (USD / million de tokens, déc. 2026)</h4>
  {table(["Modèle", "Entrée", "Entrée en cache", "Sortie"], price_rows)}
  <p class="tiny">Prix catalogue de l’API du fournisseur. Le code source du substrat, le contrat et le prompt système (environ 14 k tokens) sont envoyés comme préfixe en cache à chaque réveil.</p></div>
  <div><h4>Règle de routage (verrouillée)</h4>
  <ul class="small">
    <li><strong>{pct(1 - model.OPUS_SHARE, 0)} des réveils d’écriture sur Sonnet 5.5</strong> ; {pct(model.OPUS_SHARE, 0)} passent à Opus 5.5 (deux challengers réfutés de suite sur la même page, ou réveil pour dérive).</li>
    <li>Audits sur Sonnet 5.5 avec deux captures (mobile + ordinateur) issues du contrôle Chromium.</li>
    <li>Le support est d’abord filtré par Haiku 5.5 (classification et détection d’injection de prompt), puis seulement rédigé par Sonnet 5.5.</li>
    <li>Réveil d’écriture moyen : <strong>{eur(blend, 4)}</strong> ; paire réveil + audit : <strong>{eur(pair, 4)}</strong>.</li>
  </ul></div>
  </div>
  <h4>Budget de tokens par appel (estimations v1 verrouillées)</h4>
  {table(["Appel", "Tokens entrée", "Tokens cache", "Tokens sortie", "USD / appel", "EUR / appel"], call_rows, cls="compact calls")}
  <p class="tiny">Les tokens de sortie incluent la réflexion adaptative. L’onboarding comprend {model.ONBOARD_TURNS} tours, une fois par nouveau client ({eur(M["blended"]["onboard_one_off"], 3)} en ponctuel), amortis sur la durée de vie attendue dans les tableaux par offre.</p>
  <h4>Scénarios de réveils : coût IA par client et par mois (réveils · EUR)</h4>
  <p class="small">Bas / base / haut = {model.WAKE_SCENARIOS["low"]} / {model.WAKE_SCENARIOS["base"]} / {model.WAKE_SCENARIOS["high"]} réveils d’écriture par page et par mois, dans la limite du plafond de l’offre. Les montants incluent audits, support, synthèses et onboarding amorti.</p>
  {table(["Offre", "Bas", "Base", "Haut"], wrows, cls="compact")}
  <h4>Hypothèses d’infrastructure</h4>
  <ul class="small">
    <li><strong>Calcul :</strong> une VM GCP (e2-standard-4, disque de 100 Go) à {eur(inf["vm_eur_month"])}/mois héberge environ {inf["vm_page_capacity"]} pages actives (un processus en bibliothèque standard et un journal par page), soit {eur(inf["vm_eur_month"] / inf["vm_page_capacity"], 3)} par page. Le plan de contrôle figure dans les charges fixes.</li>
    <li><strong>Bande passante :</strong> {inf["kb_per_visitor_snippet"]} Ko par visiteur en mode snippet, {inf["kb_per_visitor_proxy"]} Ko en mode reverse proxy, avec {pct(inf["proxy_share"], 0)} des pages en proxy ; sortie réseau à {eur(inf["egress_eur_per_gb"], 2)}/Go.</li>
    <li><strong>Contrôle par captures :</strong> Chromium headless rend chaque variante sur deux tailles d’écran avant qu’elle soit éligible ({eur(inf["gate_eur_per_wake"], 3)} par réveil en CPU ponctuel).</li>
    <li><strong>E-mail :</strong> transactionnel Postmark/Resend à {eur(inf["email_eur_each"], 4)} par e-mail (forfait de base en charges fixes). <strong>Frais Merchant of Record (TVA internationale incluse) :</strong> Paddle {pct(model.MOR["pct"], 0)} + {usd(model.MOR["fixed_usd"], 2)} par transaction (Lemon Squeezy est équivalent ; Polar un peu moins cher). Le MoR collecte et reverse la TVA dans tous les pays.</li>
  </ul>
</section>"""


def tier_table(rows):
    e = model.ESCALATION
    head = ["Ligne (EUR / client / mois)"] + [f"{r['name']} {eur(r['price'])}" for r in rows]
    body, cls = [], []
    body.append(["Prix HT"] + [eur(r["price"], 2) for r in rows]); cls.append("hl")
    body.append(["Réveils d’écriture / mois"] + [str(r["wakes"]) for r in rows]); cls.append("sub")
    for g, label in (("AI", "IA (tokens des modèles)"), ("Infra", "Hébergement et bande passante"), ("Email", "E-mail"), ("MoR", "Frais Merchant of Record (TVA internationale incluse)")):
        body.append([label] + [eur(r["totals"][g], 2) for r in rows]); cls.append("group")
        for line in rows[0]["groups"][g]:
            body.append([esc(LINES_FR[line])] + [eur(r["groups"][g][line], 2) for r in rows]); cls.append("sub")
    body.append(["Coût des ventes (COGS)"] + [eur(r["cogs"], 2) for r in rows]); cls.append("total")
    body.append(["Marge brute (€)"] + [eur(r["gross"], 2) for r in rows]); cls.append("")
    body.append(["Marge brute (%)"] + [pct(r["gross_pct"]) for r in rows]); cls.append("hl")
    body.append([f"Provision escalade humaine ({pct(e['rate'], 0)} des tickets × {e['minutes']} min × {eur(e['eur_per_hour'])}/h)"] + [eur(r["escalation"], 2) for r in rows]); cls.append("sub")
    body.append(["Provision avoirs de garantie (amortie)"] + [eur(r["guarantee_reserve"], 2) for r in rows]); cls.append("sub")
    body.append(["Contribution unitaire (€)"] + [eur(r["contribution"], 2) for r in rows]); cls.append("total")
    body.append(["Contribution unitaire (%)"] + [pct(r["contribution_pct"]) for r in rows]); cls.append("hl")
    return table(head, body, cls="compact", row_cls=cls)


def section_margins():
    base = M["tiers"]["base"]
    summ = []
    for s, lab in (("low", "Bas"), ("base", "Base"), ("high", "Haut")):
        rs = M["tiers"][s]
        summ.append([lab] + [f"{eur(r['cogs'], 2)} · {pct(r['gross_pct'])} · {eur(r['contribution'], 0)}" for r in rs])
    return f"""
<section>
  <h2><span class="num">6</span>Marge brute et contribution par offre</h2>
  <p class="small">Scénario de réveils de base ({model.WAKE_SCENARIOS["base"]} réveils par page, plafonnés par offre). Coût des ventes = IA + hébergement + e-mail + frais MoR.
  La contribution unitaire déduit en plus la provision pour escalade humaine et l’avoir de garantie amorti (base : {pct(model.SCENARIOS["base"]["guarantee"], 0)} des nouveaux clients, sur une durée de vie de {num(1 / model.SCENARIOS["base"]["churn"], 1)} mois).</p>
  {tier_table(base)}
  {legend([("IA", S1), ("Infra + e-mail", S2), ("Frais MoR", S3), ("Marge brute", MARGIN_FILL)])}
  <figure>{stacked_bars(base)}<figcaption>Répartition de chaque euro de prix, réveils de base. Agency porte le plus d’IA par euro parce qu’elle fait tourner 25 pages ; c’est le plafond de réveils qui maintient sa marge au-dessus de 75 %.</figcaption></figure>
  <h4>Scénarios de réveils bas / base / haut (coût des ventes · marge brute · contribution €)</h4>
  {table(["Scénario", "Starter", "Growth", "Agency"], summ)}
</section>"""


def section_unit():
    fx = [[esc(FIXED_FR[n]), eur(v), c] for n, v, c in model.FIXED]
    fx.append(["<strong>Total des charges fixes / mois</strong>", f"<strong>{eur(M['fixed_total'])}</strong>", ""])
    fx_cls = [""] * len(model.FIXED) + ["total"]
    fp = eur(model.FOUNDER_PAY_PLACEHOLDER)
    urows = []
    labels = [("ARPA (moyen)", lambda u: eur(u["arpa"], 2)), ("Marge brute %", lambda u: pct(u["gross_pct"])),
              ("Contribution unitaire / mois", lambda u: eur(u["contribution"], 2)), ("Attrition mensuelle (churn)", lambda u: pct(u["churn"], 0)),
              ("Durée de vie attendue (mois)", lambda u: num(u["lifetime"], 1)), ("Coût d’acquisition (CAC, variable)", lambda u: eur(u["cac"])),
              ("Valeur vie client (LTV = contribution ÷ attrition)", lambda u: eur(u["ltv"])), ("LTV : CAC", lambda u: f"{num(u['ltv_cac'], 1)}×"),
              ("Délai de récupération du CAC (mois)", lambda u: num(u["payback"], 1)),
              ("Seuil de rentabilité, charges fixes seules (clients)", lambda u: str(u["be_operational"])),
              ("Seuil incl. remplacement de l’attrition au CAC (clients)", lambda u: str(u["be_steady"])),
              (f"Seuil incl. coût dirigeant de {fp}/mois (clients)", lambda u: str(u["be_founder"])),
              ("Premier mois à résultat positif", lambda u: f"M{u['first_positive_month']}"),
              ("Trésorerie cumulée positive à partir de", lambda u: f"M{u['cash_positive_month']}"),
              ("Pic de besoin de trésorerie", lambda u: eur(-u["trough"]))]
    for lab, fn in labels:
        urows.append([lab] + [fn(M["projections"][k]["unit"]) for k in ("conservative", "base", "optimistic")])
    sc = model.SCENARIOS
    cust = M["funnel"]["customers"]

    def need(k):
        return num(round(sc[k]["new_a"] + 24 * sc[k]["new_b"]) / cust * 1000)

    def drv(k):
        return f"{num(sc[k]['new_a'])} + {num(sc[k]['new_b'], 2)}·m"
    return f"""
<section>
  <h2><span class="num">7</span>Charges fixes, CAC et économie unitaire</h2>
  <div class="grid2">
  <div>
  <h4 style="margin-top:0">Charges fixes mensuelles (EUR HT) et comptes PCG</h4>
  {table(["Poste", "€ / mois", "PCG"], fx, cls="compact", row_cls=fx_cls)}
  <p class="tiny">Comptes PCG proposés, à valider. Les frais de lancement ponctuels de {eur(model.LAUNCH_ONE_OFF)} (formalités de création, modèles juridiques, dépôt de marque, chauffe des domaines) sont comptabilisés en M1.
  La rémunération du dirigeant n’est <strong>pas</strong> incluse ; elle fait l’objet d’une ligne de seuil distincte.</p>
  </div>
  <div>
  <h4 style="margin-top:0">Calcul du seuil de rentabilité en nombre de clients</h4>
  <p class="small"><strong>Charges fixes seules :</strong> N = F ÷ c, où F = {eur(M["fixed_total"])} et c = contribution unitaire.<br>
  <strong>Régime de croisière :</strong> chaque mois, attrition × N clients doivent être remplacés au CAC, donc N = F ÷ (c − attrition × CAC).<br>
  <strong>Avec coût dirigeant :</strong> N = (F + {fp}) ÷ (c − attrition × CAC). Les {fp} sont un montant provisoire pour un coût dirigeant chargé, à fixer par l’expert-comptable selon la forme juridique (salaire ou dividendes).</p>
  <h4>Paramètres des scénarios (verrouillés)</h4>
  {table(["Paramètre", "Prudent", "Base", "Optim."], [
      ["Nouveaux clients au mois m", drv("conservative"), drv("base"), drv("optimistic")],
      ["Attrition mensuelle", pct(sc['conservative']['churn'], 0), pct(sc['base']['churn'], 0), pct(sc['optimistic']['churn'], 0)],
      ["CAC (variable)", eur(sc['conservative']['cac']), eur(sc['base']['cac']), eur(sc['optimistic']['cac'])],
      ["Taux d’avoirs de garantie", pct(sc['conservative']['guarantee'], 0), pct(sc['base']['guarantee'], 0), pct(sc['optimistic']['guarantee'], 0)],
      ["Teardowns nécessaires / mois à M24", need("conservative"), need("base"), need("optimistic")],
  ], cls="compact")}
  <p class="tiny">Le volume de teardowns utilise la conversion de l’entonnoir de base ({num(cust, 2)} clients pour 1 000) à titre de comparaison ; le CAC plus élevé du scénario prudent suppose un entonnoir moins performant.</p>
  </div>
  </div>
  <h4>Économie unitaire par scénario</h4>
  {table(["Indicateur", "Prudent", "Base", "Optimiste"], urows)}
</section>"""


def section_projections():
    ps = M["projections"]
    names = [("conservative", "Prudent", S2), ("base", "Base", S1), ("optimistic", "Optimiste", S3)]
    mrr = line_chart([(n, c, [r["mrr"] for r in ps[k]["rows"]]) for k, n, c in names], h=230, fmt=eurk)
    pl_rows = []
    lines = [("Clients payants en fin d’année", "active_end", False), ("Nouveaux clients sur l’année", "new", False),
             ("Abonnements facturés (somme des MRR)", "mrr", True), ("Avoirs de garantie (709)", "credits", True),
             ("Chiffre d’affaires HT, net des avoirs (706)", "revenue", True), ("Coût des ventes : IA, hébergement, e-mail, MoR (604/6222)", "cogs", True),
             ("Provision escalade humaine", "escalation", True), ("Contribution", "contribution", True),
             ("Dépenses d’acquisition (623)", "acquisition", True), ("Charges fixes", "fixed", True), ("Frais de lancement", "one_off", True),
             ("Résultat d’exploitation avant rémunération du dirigeant et IS", "result", True)]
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
  <h2><span class="num">8</span>Prévisionnel 24 mois et seuil de rentabilité</h2>
  <p class="small">M1 est le premier mois commercial. Les clients sont des entiers (l’attrition est cumulée puis appliquée par unité entière). Un client est facturé le mois de sa conversion ; les avoirs de garantie tombent le mois suivant. Le détail mensuel figure en annexes A à C et dans <code>previsionnel-fr.csv</code>.</p>
  <h4>Montée du MRR par scénario</h4>
  <figure>{mrr}<figcaption>Revenu mensuel récurrent (MRR, EUR HT), en fin de mois. Le scénario de base atteint {eurk(ps["base"]["rows"][11]["mrr"])} à M12 et {eurk(ps["base"]["rows"][-1]["mrr"])} à M24.</figcaption></figure>
  <h4>Points d’étape (clients payants · MRR · résultat mensuel)</h4>
  {table(["Mois", "Prudent", "Base", "Optimiste"], ms)}
  <h4>Compte de résultat annuel pour le prévisionnel (EUR HT)</h4>
  {table(["Ligne", "Prud. A1", "Prud. A2", "Base A1", "Base A2", "Opt. A1", "Opt. A2"], pl_rows, cls="compact", row_cls=cls)}
</section>"""


def section_breakeven():
    ps = M["projections"]
    br = ps["base"]["rows"]
    u = ps["base"]["unit"]
    be = line_chart([("CA HT", S1, [r["revenue"] for r in br]), ("Coût total", S2, [r["total_cost"] for r in br])],
                    h=220, fmt=eurk, marker=(u["first_positive_month"], f"Seuil atteint à M{u['first_positive_month']}"))
    cum = line_chart([(n, c, [r["cumulative"] for r in ps[k]["rows"][:12]]) for k, n, c in
                      [("conservative", "Prudent", S2), ("base", "Base", S1), ("optimistic", "Optimiste", S3)]],
                     h=220, fmt=eurk, zero=True)
    return f"""
<section>
  <h3 style="margin-top:0">Seuil de rentabilité mensuel, scénario de base</h3>
  <p class="small">Coût total = coût des ventes + provision escalade + dépenses d’acquisition + charges fixes (+ frais de lancement en M1). Le chiffre d’affaires est net des avoirs de garantie.
  Le scénario de base couvre l’ensemble des coûts mensuels, acquisition de croissance comprise, dès <strong>M{u["first_positive_month"]}</strong>, avec {br[u["first_positive_month"] - 1]["active"]} clients payants.
  Sans nouvelle acquisition, {u["be_steady"]} clients suffisent déjà à couvrir les charges fixes et le remplacement de l’attrition (§ 7).</p>
  <figure>{be}<figcaption>Chiffre d’affaires HT et coût total mensuel (EUR HT), scénario de base. L’écart après le seuil est le résultat d’exploitation avant rémunération du dirigeant et IS.</figcaption></figure>
  <h3>Trésorerie cumulée (besoin de financement)</h3>
  <p class="small">Le point bas de chaque courbe correspond au besoin de financement. Base : <strong>{eur(-u["trough"])}</strong> ; prudent : <strong>{eur(-ps["conservative"]["unit"]["trough"])}</strong>.
  Les encaissements arrivent en quelques jours via le MoR (pas de créances clients), et l’IA comme l’hébergement sont facturés mensuellement à terme échu : le besoin en fonds de roulement reste faible.</p>
  <figure>{cum}<figcaption>Trésorerie d’exploitation cumulée sur les 12 premiers mois (EUR), avant rémunération du dirigeant, IS et décalages de TVA. Ligne zéro mise en évidence ; les mois 13 à 24 figurent en annexes.</figcaption></figure>
</section>"""


def section_sensitivity():
    s0 = M["sensitivity"][0]["unit"]
    s1 = M["sensitivity"][1]["unit"]
    sl = M["sensitivity"][-1]["unit"]
    rows = []
    for s in M["sensitivity"]:
        u = s["unit"]
        rows.append([esc(SENS_FR[s["label"]]).replace(" + CAC", "<br>+ CAC"), pct(u["gross_pct"]), eur(u["contribution"]), eur(u["ltv"]), f"{num(u['ltv_cac'], 1)}×",
                     num(u["payback"], 1), str(u["be_steady"]), str(u["be_founder"]), f"M{u['cash_positive_month']}",
                     eurk(s["m24_mrr"]), eurk(s["m24_cum"])])
    cls = ["hl"] + [""] * (len(rows) - 2) + ["total"]
    base = model.SCENARIOS["base"]
    return f"""
<section>
  <h2><span class="num">9</span>Sensibilité (scénario de base, une variable à la fois)</h2>
  <p class="lede">Chaque ligne modifie une hypothèse verrouillée et relance l’intégralité du modèle de base sur 24 mois. La dernière ligne cumule les trois pires évolutions à la fois.</p>
  {table(["Cas", "MB %", "Contrib.", "LTV", "LTV:CAC", "Récup. (mois)", "Seuil clients", "Seuil + dirigeant", "Tréso. positive", "MRR M24", "Tréso. cumulée M24"], rows, cls="sens", row_cls=cls)}
  <div class="grid2 small">
    <div><strong>Lecture.</strong> Doubler la dépense IA (tokens par réveil ×2 ou prix ×2) retire {num((s0["gross_pct"] - s1["gross_pct"]) * 100)} points de marge brute, mais l’activité reste rentable et la trésorerie cumulée devient positive dès M{s1["cash_positive_month"]} au lieu de M{s0["cash_positive_month"]}.
    L’IA est le premier coût variable après les frais du MoR : c’est pourquoi le plafond de réveils par offre est une règle stricte et non un objectif indicatif.</div>
    <div><strong>Combinaison la plus dangereuse.</strong> Une attrition plus forte cumulée à un CAC plus élevé : le ratio LTV:CAC passe de {num(s0["ltv_cac"], 1)}× à {num(sl["ltv_cac"], 1)}×.
    Il reste au-dessus du seuil de 3× habituellement attendu, mais la qualification par le trafic (§ 3) et l’honnêteté de la garantie deviennent les leviers qui protègent le plan.</div>
  </div>
  <h3>Seuils d’alerte : quand la base de référence doit être révisée</h3>
  <p class="small">Les chiffres v1 restent verrouillés tant qu’aucun de ces signaux mesurés ne franchit son seuil. Chaque seuil d’alerte est lui-même un pari enregistré par le système : un franchissement apparaît sur le reçu mensuel du portefeuille.</p>
  {table(["Signal (60 jours glissants)", "v1 verrouillé", "Seuil d’alerte", "Réponse automatique"], [
      ["Coût IA par client (moyen)", eur(M["blended"]["ai"], 2), eur(2 * M["blended"]["ai"], 2), f"La part Opus passe de {pct(model.OPUS_SHARE, 0)} à 10 % ; l’audit réutilise le DOM en cache quand la page n’a pas changé"],
      ["Attrition mensuelle", pct(base["churn"], 0), "9 % pendant 2 mois", "Plancher de trafic relevé de 3 000 à 5 000 visiteurs/mois ; les motifs de départ sont transmis au modèle d’écriture"],
      ["Taux d’avoirs de garantie", pct(base["guarantee"], 0), "35 %", "Le verdict X-Ray exige un point d’abandon mesuré avant de proposer le paiement"],
      ["CAC moyen", eur(base["cac"]), eur(1.5 * base["cac"]), "Le volume sortant est divisé par deux ; le budget va à la page verticale la plus rentable (organe 06)"],
      ["Escalades vers le fondateur", "2 % des tickets", "5 % des tickets", "L’agent de support passe en mode brouillon seul ; ses limites d’outils sont revues"],
  ], num_from=99)}
</section>"""


def section_blueprint():
    organs = [
        ("01", "Facturation et journal (Merchant of Record)", [
            "Paddle (ou Lemon Squeezy / Polar) est le vendeur officiel : paiement, TVA/GST mondiale, factures, relances, impayés.",
            "Les webhooks du MoR deviennent des événements du journal ; MRR, attrition et avoirs en sont des vues, jamais des tableurs tenus à la main.",
            "L’avoir de garantie est une commande validée, déclenchée seulement si le reçu à 30 jours ne montre aucun gain vérifié."],
         "Pari : chaque reversement du MoR se rapproche au centime de la vue du journal chaque mois ; un écart réveille le modèle ops et gèle les avoirs."),
        ("02", "Provisionnement sans intervention + pari de balise à 24 h", [
            "Le paiement crée l’espace du site (son propre journal d’événements), émet le snippet et le nom d’hôte du proxy, et envoie le lien d’installation par e-mail.",
            "Au provisionnement, le système fait un pari : une première balise arrive du domaine du client dans les 24 heures.",
            "Un pari manqué réveille l’assistant d’onboarding, qui envoie un correctif adapté (instructions propres au CMS ou bascule en mode proxy)."],
         "Pari : au moins 85 % des nouveaux clients envoient une balise sous 24 h ; les autres reçoivent l’assistant, puis l’escalade ntfy."),
        ("03", "Agent e-mail et support à paliers", [
            "Haiku 5.5 classe chaque message entrant et signale les injections de prompt. Un message est une donnée, jamais une instruction.",
            "Outils permis : lire le compte, renvoyer le snippet, expliquer le reçu, suspendre/reprendre les tests, appliquer l’avoir prévu. Ni changement de prix, ni remboursement, ni export de données.",
            "Environ 2 % des tickets (litiges, juridique, cas ambigus) remontent au fondateur via ntfy, avec une réponse pré-rédigée."],
         "Pari : au plus 2 % d’escalades et zéro appel d’outil hors limites ; toute tentative hors limites bascule l’agent en mode brouillon seul."),
        ("04", "Auto-réparation + retour arrière automatique", [
            "Par page : un challenger qui manque son pari de gain est réfuté et le trafic revient à la version en place dans la même fenêtre.",
            "Par parc : sondes du snippet, balises d’erreurs JS, état de l’upstream du proxy. En panne, le proxy sert la page d’origine intacte.",
            "Dérive : une version en place sous son taux plancher réveille le modèle tandis que la page reste en ligne."],
         "Pari : aucune page client n’est servie cassée plus d’une fenêtre ; chaque retour arrière figure sur le reçu."),
        ("05", "Acquisition sortante et SEO pilotées par paris", [
            "Les campagnes de teardowns partent par lots ; chaque lot porte un pari sur son taux de réponse et d’installation.",
            "Un pari manqué divise par deux le lot suivant et réveille le modèle pour revoir ciblage et texte ; un pari tenu augmente le volume d’un cran.",
            "SEO : chaque page verticale (par exemple /pour-agences-shopify) est elle-même une Living Landing Page qui teste son propre texte."],
         "Pari : CAC moyen inférieur ou égal au CAC verrouillé du scénario sur 60 jours glissants, sinon la dépense baisse par paliers."),
        ("06", "Cliquet d’allocation du capital du portefeuille (50 sites)", [
            "Jusqu’à 50 sites (verticales LLP, langues, puis produits frères), chacun avec son journal et ses paris.",
            "Chaque mois, le budget IA et prospection va aux sites au meilleur délai de récupération du CAC vérifié (3 mois au plus).",
            "Un site dont les paris échouent 3 mois de suite est arrêté ; ses enseignements restent dans le journal partagé."],
         "Pari : délai de récupération au niveau du portefeuille de 3 mois au plus ; le cliquet ne déplace le budget que sur des reçus, jamais sur des prévisions."),
    ]
    cards = "".join(
        f'<div class="organ"><div class="no">ORGANE {n}</div><h4>{esc(t)}</h4><ul>{"".join(f"<li>{esc(x)}</li>" for x in items)}</ul><div class="bet">{esc(bet)}</div></div>'
        for n, t, items, bet in organs)
    return f"""
<section>
  <h2><span class="num">10</span>Fonctionnement autonome : le modèle 50 sites</h2>
  <p class="lede">L’entreprise tourne sur le substrat du produit : <code>self.py</code> tient un journal en ajout seul et ses vues, <code>embody.py</code> fait
  un pari réfutable par fenêtre et réveille un modèle quand il échoue. Six organes couvrent toute l’entreprise. LLP est le site n°1 d’un modèle prévu pour 50 sites et une seule personne, qui traite environ 2 % d’escalades.</p>
  <div class="organs">{cards}</div>
  <div class="callout small" style="margin-top:3.5mm"><strong>Le rôle de l’humain.</strong> Il répond aux escalades ntfy (objectif : quelques-unes par semaine), valide toute modification des prix ou des limites d’outils,
  et lit un reçu mensuel du portefeuille. Tout le reste est un pari que le système tient ou manque seul, reçu à l’appui.</div>
</section>"""


def section_notes():
    t = model.TIERS
    sc = model.SCENARIOS
    ws = model.WAKE_SCENARIOS
    pr = model.PRICES_USD_PER_MTOK
    q = [
        ("Reconnaissance du chiffre d’affaires avec un Merchant of Record", "Paddle revend au client final : la société facture donc Paddle. Le CA doit-il être le prix brut HT avec la commission en 6222 (comme modélisé), ou le montant net reversé ? Le choix brut/net change le taux de marge mais pas la contribution en euros."),
        ("TVA", "Le MoR collecte et reverse la TVA aux clients finaux. Reste à valider : le traitement TVA de la prestation de la société à Paddle (Paddle.com Market Ltd, Royaume-Uni ; prestation B2B hors de France, art. 259-1 du CGI) et l’autoliquidation sur les factures IA en dollars reçues de l’étranger (art. 283-2 du CGI)."),
        ("Avoirs de garantie", "Modélisés en rabais, remises et ristournes (709), le mois suivant l’acquisition. Faut-il constater une provision à chaque clôture pour les avoirs non encore accordés ?"),
        ("Forme juridique et rémunération du dirigeant", f"Le coût dirigeant de {eur(model.FOUNDER_PAY_PLACEHOLDER)}/mois est provisoire. Salaire ou dividendes, charges sociales et taux d’IS (taux réduit de 15 % jusqu’à 42 500 €, puis 25 %) sont exclus des lignes de résultat."),
        ("Immobilisation", "Le développement du produit peut-il être immobilisé (production immobilisée, comptes 203/721), ou doit-il être intégralement passé en charges ? La v1 passe tout en charges et comptabilise les frais de lancement en M1."),
        ("Change", f"L’IA et Postmark sont facturés en dollars ; le modèle verrouille {num(model.FX_EUR_PER_USD, 2)} EUR/USD. Une variation de change de ±10 % déplace le coût IA d’environ ±{eur(M['blended']['ai'] * 0.1, 2)} par client et par mois."),
    ]
    reg = [
        ["Prix", " / ".join(eur(x["price"]) for x in t) + " HT ; " + " / ".join(f"{x['usd']} $" for x in t)],
        ["Mix", ", ".join(f"{pct(x['mix'], 0)} {x['name']}" for x in t) + " (constant)"],
        ["Réveils", f"{ws['low']}/{ws['base']}/{ws['high']} par page et par mois ; plafonds " + " / ".join(str(x["wake_cap"]) for x in t)],
        ["Routage", f"{pct(1 - model.OPUS_SHARE, 0)} Sonnet 5.5 / {pct(model.OPUS_SHARE, 0)} Opus 5.5 pour l’écriture ; audits Sonnet ; filtrage Haiku"],
        ["Prix des tokens", ", ".join(f"{k.split('-')[0].title()} {usd(v['in'], 2)}/{usd(v['out'], 2)}" for k, v in pr.items()) + " par M tokens (entrée/sortie)"],
        ["Change", f"{num(model.FX_EUR_PER_USD, 2)} EUR pour 1 USD"], ["MoR", f"{pct(model.MOR['pct'], 0)} + {usd(model.MOR['fixed_usd'], 2)} par transaction"],
        ["Trafic", "Moyenne " + " / ".join(f"{num(x['visitors_avg'] / 1000)} k" for x in t) + " visiteurs par client et par mois"],
        ["Charges fixes", f"{eur(M['fixed_total'])}/mois ; lancement {eur(model.LAUNCH_ONE_OFF)} en M1"],
        ["Attrition", " / ".join(pct(sc[k]["churn"], 0) for k in ("conservative", "base", "optimistic")) + " par mois (prud. / base / opt.)"],
        ["CAC", " / ".join(eur(sc[k]["cac"]) for k in ("conservative", "base", "optimistic"))],
        ["Garantie", " / ".join(pct(sc[k]["guarantee"], 0) for k in ("conservative", "base", "optimistic")) + " des nouveaux clients crédités d’un mois"],
    ]
    qs = "".join(f"<li><strong>{esc(a)}.</strong> {esc(b)}</li>" for a, b in q)
    return f"""
<section>
  <h2><span class="num">11</span>Notes pour l’expert-comptable</h2>
  <p class="lede">Points à trancher avant d’intégrer les chiffres au prévisionnel. Le modèle est construit pour que chacun corresponde à un seul paramètre à modifier dans <code>model.py</code>.</p>
  <ol class="small">{qs}</ol>
  <div class="grid2">
  <div><h4>Registre des hypothèses (base v1 verrouillée)</h4>{table(["Hypothèse", "Valeur"], reg, cls="compact", num_from=99)}</div>
  <div><h4>Fichiers livrés avec ce plan</h4>
  <ul class="small">
    <li><code>model.py</code> : toutes les hypothèses et formules, Python standard, déterministe. Source unique des chiffres des versions anglaise et française.</li>
    <li><code>previsionnel-fr.csv</code> : 72 lignes mensuelles (3 scénarios × 24 mois), séparateur point-virgule et virgule décimale, prêt à ouvrir dans Excel.</li>
    <li><code>businessplan-fr.md</code> : les mêmes tableaux en Markdown.</li>
    <li><code>build_fr.py</code> : régénère le HTML, le PDF et les aperçus de pages à partir du modèle.</li>
  </ul>
  <h4>Ce qui fera bouger ces chiffres en premier</h4>
  <ul class="small">
    <li>Les tokens mesurés par réveil sur les 10 premiers clients, à la place des estimations v1.</li>
    <li>Les taux mesurés d’installation du X-Ray et de conversion sur les 2 000 premiers teardowns, à la place de l’entonnoir de base.</li>
    <li>La part réelle de clients crédités au titre de la garantie.</li>
  </ul>
  <h4>Glossaire</h4>
  <p class="small"><strong>Réveil</strong> : un cycle d’appel au modèle déclenché par un pari manqué ou tenu. <strong>Pari</strong> : une attente réfutable enregistrée avant le résultat. <strong>Reçu</strong> : le rapport Proof-of-Lift calculé à partir du journal. <strong>MoR</strong> : Merchant of Record, revendeur officiel qui facture et reverse la TVA. <strong>ARPA</strong> : revenu moyen par compte. <strong>CAC</strong> : coût d’acquisition par client payant. <strong>LTV</strong> : valeur vie client, contribution sur la durée de vie attendue.</p>
  </div>
  </div>
</section>"""


def monthly_table(key):
    rows = M["projections"][key]["rows"]
    body = [[f"M{r['month']}", str(r["start"]), str(r["new"]), str(r["churned"]), str(r["active"]), eur(r["mrr"]), eur(-r["credits"]),
             eur(r["revenue"]), eur(r["cogs"] + r["escalation"]), eur(r["acquisition"]), eur(r["fixed"] + r["one_off"]),
             signed(r["result"]), signed(r["cumulative"])] for r in rows]
    return table(["Mois", "Début", "Nouv.", "Départs", "Fin", "MRR", "Avoirs", "CA HT", "Ventes + esc.", "Acquis.", "Fixes", "Résultat", "Cumul"], body, cls="compact")


def section_annex():
    out = []
    for letter, key in (("A", "base"), ("B", "conservative"), ("C", "optimistic")):
        sc = model.SCENARIOS[key]
        out.append(f"""
<section>
  <h2><span class="num">{letter}</span>Prévisionnel mensuel : {SC_TITLE[key]}</h2>
  <p class="small">Nouveaux clients = {num(sc["new_a"])} + {num(sc["new_b"], 2)}·m · attrition {pct(sc["churn"], 0)}/mois · CAC {eur(sc["cac"])} · garantie {pct(sc["guarantee"], 0)} · ARPA {eur(M["blended"]["arpa"], 2)}. Montants en EUR HT ; résultat avant rémunération du dirigeant et IS. « Ventes + esc. » = coût des ventes + provision escalade.</p>
  {monthly_table(key)}
</section>""")
    return "".join(out)


def render_html():
    css = ""
    for name in ("style.css", "style-fr.css"):
        with open(os.path.join(HERE, name), encoding="utf-8") as f:
            css += f.read() + "\n"
    body = "".join([section_cover(), section_summary(), section_positioning(), section_icp_pricing(), section_ai_spend(),
                    section_margins(), section_unit(), section_projections(), section_breakeven(), section_sensitivity(),
                    section_blueprint(), section_notes(), section_annex()])
    return f"""<!doctype html>
<html lang="fr"><head><meta charset="utf-8"><title>Living Landing Page · Business plan v1 (FR)</title>
<style>{css}</style></head><body>{typo_html(body)}</body></html>"""


def md_eur(x, d=2):
    return num(x, d)


def render_md():
    bl = M["blended"]
    u = B["unit"]
    group_fr = {"AI": "IA", "Infra": "Infra", "Email": "E-mail", "MoR": "MoR"}
    parts = [f"# Living Landing Page : business plan {model.VERSION} (base de référence verrouillée, {date_fr(model.LOCKED_ON)})",
             "Montants en euros HT sauf mention. Chaque chiffre provient de `model.py` ; ce fichier et `businessplan-fr.pdf` sont générés par `build_fr.py`.",
             "## Pitch en 30 secondes",
             "Votre landing page devrait être rentable sans équipe CRO. Collez une ligne de script (ou donnez-nous simplement l’URL) et Living Landing Page vous montre en une semaine où vos visiteurs décrochent. Ensuite, il teste un changement à la fois sur le trafic réel, ne garde que ce qui bat un groupe témoin et annule tout ce qui fait baisser la conversion. Chaque mois, vous recevez un reçu avec le gain mesuré et sa p-value. Si les 30 premiers jours ne montrent aucun gain vérifié, le mois suivant vous est crédité automatiquement.",
             "## Tarifs",
             md_table(["Offre", "EUR/mois HT", "USD", "Pages", "Visiteurs/mois", "Plafond de réveils"],
                      [[t["name"], eur(t["price"]), f"{t['usd']} $", t["pages"], num(t["visitors_cap"]), t["wake_cap"]] for t in model.TIERS]),
             "Diagnostic Drop-Off X-Ray gratuit 7 jours. Garantie Proof-of-Lift : avoir automatique à 30 jours.",
             "## Appels IA (budget de tokens par appel)",
             md_table(["Appel", "Modèle", "Entrée", "Cache", "Sortie", "USD", "EUR"],
                      [[CALLS_FR[k], c["model"], num(c["in"]), num(c["cached"]), num(c["out"]), num(c["usd"], 4), num(c["eur"], 4)] for k, c in M["calls"].items()])]
    for s, lab in (("low", "bas"), ("base", "de base"), ("high", "haut")):
        rs = M["tiers"][s]
        rows = [["Réveils"] + [r["wakes"] for r in rs]]
        for g in ("AI", "Infra", "Email", "MoR"):
            for line in rs[0]["groups"][g]:
                rows.append([f"{group_fr[g]} : {LINES_FR[line]}"] + [md_eur(r["groups"][g][line]) for r in rs])
        rows += [["Coût des ventes (COGS)"] + [md_eur(r["cogs"]) for r in rs], ["Marge brute %"] + [pct(r["gross_pct"]) for r in rs],
                 ["Contribution unitaire €"] + [md_eur(r["contribution"]) for r in rs], ["Contribution unitaire %"] + [pct(r["contribution_pct"]) for r in rs]]
        parts += [f"## Coût des ventes par offre, scénario de réveils {lab}", md_table(["Ligne"] + [r["name"] for r in rs], rows)]
    parts += ["## Charges fixes", md_table(["Poste", "EUR/mois", "PCG"], [[FIXED_FR[n], num(v), c] for n, v, c in model.FIXED] + [["Total", num(M["fixed_total"]), ""]]),
              f"ARPA moyen {eur(bl['arpa'], 2)}, coût des ventes {eur(bl['cogs'], 2)}, marge brute {pct(bl['gross_pct'])}, contribution unitaire {eur(bl['contribution'], 2)}.",
              "## Économie unitaire"]
    keys = [("arpa", "ARPA (€)"), ("gross_pct", "Marge brute"), ("contribution", "Contribution unitaire (€)"), ("churn", "Attrition mensuelle"),
            ("cac", "Coût d’acquisition (CAC, €)"), ("ltv", "Valeur vie client (LTV, €)"), ("ltv_cac", "LTV : CAC"), ("payback", "Délai de récupération du CAC (mois)"),
            ("be_operational", "Seuil de rentabilité, charges fixes seules (clients)"), ("be_steady", "Seuil incl. remplacement de l’attrition (clients)"),
            ("be_founder", "Seuil incl. coût dirigeant (clients)"), ("first_positive_month", "Premier mois à résultat positif"),
            ("cash_positive_month", "Trésorerie cumulée positive à partir de"), ("trough", "Point bas de trésorerie cumulée (€)")]

    def cell(k, v):
        if k in ("gross_pct", "churn"):
            return pct(v)
        if k in ("first_positive_month", "cash_positive_month"):
            return f"M{v}"
        return num(v, 2) if isinstance(v, float) else v
    parts.append(md_table(["Indicateur", "Prudent", "Base", "Optimiste"],
                          [[lab] + [cell(k, M["projections"][s]["unit"][k]) for s in ("conservative", "base", "optimistic")] for k, lab in keys]))
    parts += ["## Sensibilité (base)", md_table(["Cas", "Marge brute", "LTV:CAC", "Seuil clients", "Seuil + dirigeant", "Tréso. positive dès", "MRR M24", "Tréso. cumulée M24"],
                                               [[SENS_FR[s["label"]], pct(s["unit"]["gross_pct"]), num(s["unit"]["ltv_cac"], 1), s["unit"]["be_steady"], s["unit"]["be_founder"], f"M{s['unit']['cash_positive_month']}", num(s["m24_mrr"]), num(s["m24_cum"])] for s in M["sensitivity"]])]
    for key in ("base", "conservative", "optimistic"):
        parts += [f"## Prévisionnel mensuel, {SC_TITLE[key]}", md_table(["M", "Début", "Nouv.", "Départs", "Fin", "MRR", "Avoirs", "CA HT", "Coût des ventes", "Escalade", "Acquisition", "Fixes", "Lancement", "Résultat", "Cumul"],
                                                  [[r["month"], r["start"], r["new"], r["churned"], r["active"]] + [num(r[k]) for k in ("mrr", "credits", "revenue", "cogs", "escalation", "acquisition", "fixed", "one_off", "result", "cumulative")] for r in M["projections"][key]["rows"]])]
    parts.append(f"Base : seuil de rentabilité d’exploitation à {u['be_steady']} clients, {u['be_founder']} avec coût dirigeant ; trésorerie cumulée positive dès M{u['cash_positive_month']}.")
    return typo_md("\n\n".join(parts) + "\n")


CSV_COLS = [("month", "Mois"), ("start", "Clients début de mois"), ("new", "Nouveaux clients"), ("churned", "Départs (attrition)"),
            ("active", "Clients fin de mois"), ("mrr", "MRR facturé"), ("credits", "Avoirs de garantie"), ("revenue", "Chiffre d’affaires HT"),
            ("cogs", "Coût des ventes"), ("escalation", "Provision escalade"), ("contribution", "Contribution"), ("acquisition", "Dépenses d’acquisition"),
            ("fixed", "Charges fixes"), ("one_off", "Frais de lancement"), ("result", "Résultat d’exploitation"), ("cumulative", "Trésorerie cumulée")]


def write_csv(path):
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(["Scénario"] + [h for _, h in CSV_COLS])
        for key in ("conservative", "base", "optimistic"):
            for r in M["projections"][key]["rows"]:
                w.writerow([SC_FR[key]] + [r[c] if isinstance(r[c], int) else f"{r[c]:.2f}".replace(".", ",") for c, _ in CSV_COLS])


def main():
    os.makedirs(OUT, exist_ok=True)
    html_path = os.path.join(HERE, "businessplan-fr.html")
    with open(html_path, "w", encoding="utf-8") as f:
        f.write(render_html())
    with open(os.path.join(HERE, "businessplan-fr.md"), "w", encoding="utf-8") as f:
        f.write(render_md())
    write_csv(os.path.join(HERE, "previsionnel-fr.csv"))
    pdf = os.path.join(OUT, "businessplan-fr.pdf")
    subprocess.run([chromium(), "--headless=new", "--disable-gpu", "--no-sandbox", "--no-pdf-header-footer",
                    "--run-all-compositor-stages-before-draw", "--virtual-time-budget=5000",
                    f"--print-to-pdf={pdf}", "file://" + html_path], check=True, capture_output=True)
    if "--png" in sys.argv:
        for old in os.listdir(OUT):
            if old.startswith("page-fr-") and old.endswith(".png"):
                os.remove(os.path.join(OUT, old))
        subprocess.run(["pdftoppm", "-png", "-r", "80", pdf, os.path.join(OUT, "page-fr")], check=True)
    print(pdf)


if __name__ == "__main__":
    main()
