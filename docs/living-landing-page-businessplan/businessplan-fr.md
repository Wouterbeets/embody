# Living Landing Page : business plan v1.0 (base de référence verrouillée, 20 décembre 2026)

Montants en euros HT sauf mention. Chaque chiffre provient de `model.py` ; ce fichier et `businessplan-fr.pdf` sont générés par `build_fr.py`.

## Pitch en 30 secondes

Votre landing page devrait être rentable sans équipe CRO. Collez une ligne de script (ou donnez-nous simplement l’URL) et Living Landing Page vous montre en une semaine où vos visiteurs décrochent. Ensuite, il teste un changement à la fois sur le trafic réel, ne garde que ce qui bat un groupe témoin et annule tout ce qui fait baisser la conversion. Chaque mois, vous recevez un reçu avec le gain mesuré et sa p-value. Si les 30 premiers jours ne montrent aucun gain vérifié, le mois suivant vous est crédité automatiquement.

## Tarifs

| Offre | EUR/mois HT | USD | Pages | Visiteurs/mois | Plafond de réveils |
|---|---|---|---|---|---|
| Starter | 59 € | 65 $ | 1 | 25 000 | 30 |
| Growth | 169 € | 185 $ | 5 | 150 000 | 150 |
| Agency | 449 € | 495 $ | 25 | 500 000 | 500 |

Diagnostic Drop-Off X-Ray gratuit 7 jours. Garantie Proof-of-Lift : avoir automatique à 30 jours.

## Appels IA (budget de tokens par appel)

| Appel | Modèle | Entrée | Cache | Sortie | USD | EUR |
|---|---|---|---|---|---|---|
| Écriture de variante (Sonnet 5.5, par défaut) | sonnet-5.5 | 18 000 | 14 000 | 4 000 | 0,0774 | 0,0720 |
| Écriture de variante (Opus 5.5, escalade) | opus-5.5 | 18 000 | 14 000 | 4 000 | 0,1548 | 0,1440 |
| Audit DOM + visuel du rendu (Sonnet 5.5, 2 captures) | sonnet-5.5 | 22 000 | 6 000 | 1 500 | 0,0596 | 0,0554 |
| Tour de l’assistant d’onboarding (Sonnet 5.5) | sonnet-5.5 | 12 000 | 4 000 | 1 200 | 0,0364 | 0,0339 |
| Tri du support + filtre anti-injection (Haiku 5.5) | haiku-5.5 | 3 000 | 0 | 200 | 0,0004 | 0,0004 |
| Brouillon de réponse support (Sonnet 5.5) | sonnet-5.5 | 10 000 | 4 000 | 800 | 0,0284 | 0,0264 |
| Synthèse hebdo Proof-of-Lift par page (Haiku 5.5) | haiku-5.5 | 6 000 | 0 | 600 | 0,0009 | 0,0008 |

## Coût des ventes par offre, scénario de réveils bas

| Ligne | Starter | Growth | Agency |
|---|---|---|---|
| Réveils | 10 | 50 | 250 |
| IA : Réveils d’écriture de variantes | 0,86 | 4,32 | 21,59 |
| IA : Réveils d’audit DOM / visuel | 0,55 | 2,77 | 13,86 |
| IA : Assistant d’onboarding (amorti) | 0,01 | 0,01 | 0,01 |
| IA : Tri du support + brouillons | 0,03 | 0,05 | 0,16 |
| IA : Synthèses Proof-of-Lift | 0,00 | 0,02 | 0,08 |
| Infra : Quote-part calcul (VM GCP, par page) | 0,57 | 2,88 | 14,38 |
| Infra : Bande passante (mix snippet + proxy) | 0,06 | 0,35 | 1,11 |
| Infra : Contrôle par captures Chromium headless | 0,02 | 0,10 | 0,50 |
| Infra : Stockage du journal + sauvegardes | 0,05 | 0,15 | 0,40 |
| E-mail : E-mails transactionnels + rapports | 0,04 | 0,07 | 0,38 |
| MoR : Frais Merchant of Record (5 % + 0,50 $) | 3,42 | 8,92 | 22,92 |
| Coût des ventes (COGS) | 5,61 | 19,64 | 75,38 |
| Marge brute % | 90,5 % | 88,4 % | 83,2 % |
| Contribution unitaire € | 52,28 | 146,53 | 365,83 |
| Contribution unitaire % | 88,6 % | 86,7 % | 81,5 % |

## Coût des ventes par offre, scénario de réveils de base

| Ligne | Starter | Growth | Agency |
|---|---|---|---|
| Réveils | 20 | 100 | 500 |
| IA : Réveils d’écriture de variantes | 1,73 | 8,64 | 43,19 |
| IA : Réveils d’audit DOM / visuel | 1,11 | 5,54 | 27,71 |
| IA : Assistant d’onboarding (amorti) | 0,01 | 0,01 | 0,01 |
| IA : Tri du support + brouillons | 0,03 | 0,05 | 0,16 |
| IA : Synthèses Proof-of-Lift | 0,00 | 0,02 | 0,08 |
| Infra : Quote-part calcul (VM GCP, par page) | 0,57 | 2,88 | 14,38 |
| Infra : Bande passante (mix snippet + proxy) | 0,06 | 0,35 | 1,11 |
| Infra : Contrôle par captures Chromium headless | 0,04 | 0,20 | 1,00 |
| Infra : Stockage du journal + sauvegardes | 0,05 | 0,15 | 0,40 |
| E-mail : E-mails transactionnels + rapports | 0,04 | 0,07 | 0,38 |
| MoR : Frais Merchant of Record (5 % + 0,50 $) | 3,42 | 8,92 | 22,92 |
| Coût des ventes (COGS) | 7,05 | 26,83 | 111,33 |
| Marge brute % | 88,0 % | 84,1 % | 75,2 % |
| Contribution unitaire € | 50,84 | 139,34 | 329,88 |
| Contribution unitaire % | 86,2 % | 82,5 % | 73,5 % |

## Coût des ventes par offre, scénario de réveils haut

| Ligne | Starter | Growth | Agency |
|---|---|---|---|
| Réveils | 30 | 150 | 500 |
| IA : Réveils d’écriture de variantes | 2,59 | 12,96 | 43,19 |
| IA : Réveils d’audit DOM / visuel | 1,66 | 8,31 | 27,71 |
| IA : Assistant d’onboarding (amorti) | 0,01 | 0,01 | 0,01 |
| IA : Tri du support + brouillons | 0,03 | 0,05 | 0,16 |
| IA : Synthèses Proof-of-Lift | 0,00 | 0,02 | 0,08 |
| Infra : Quote-part calcul (VM GCP, par page) | 0,57 | 2,88 | 14,38 |
| Infra : Bande passante (mix snippet + proxy) | 0,06 | 0,35 | 1,11 |
| Infra : Contrôle par captures Chromium headless | 0,06 | 0,30 | 1,00 |
| Infra : Stockage du journal + sauvegardes | 0,05 | 0,15 | 0,40 |
| E-mail : E-mails transactionnels + rapports | 0,04 | 0,07 | 0,38 |
| MoR : Frais Merchant of Record (5 % + 0,50 $) | 3,42 | 8,92 | 22,92 |
| Coût des ventes (COGS) | 8,49 | 34,02 | 111,33 |
| Marge brute % | 85,6 % | 79,9 % | 75,2 % |
| Contribution unitaire € | 49,40 | 132,15 | 329,88 |
| Contribution unitaire % | 83,7 % | 78,2 % | 73,5 % |

## Charges fixes

| Poste | EUR/mois | PCG |
|---|---|---|
| VM du plan de contrôle, supervision, sondes | 45 | 6135 / 604 |
| Domaines, DNS, TLS, sauvegardes externes | 12 | 626 / 6135 |
| Forfait e-mail transactionnel (Postmark) | 14 | 604 |
| Infra d’envoi (domaines chauffés, boîtes mail) | 45 | 623 |
| Données de prospection et enrichissement | 45 | 623 |
| Suite bureautique et petits outils | 12 | 651 |
| IA de pilotage interne (allocation, SEO, ops) | 40 | 604 |
| Honoraires expert-comptable (à fixer) | 150 | 6226 |
| Compte bancaire et outils de paiement | 12 | 627 |
| RC Pro + assurance cyber | 45 | 616 |
| Juridique : CGV, DPA, registre RGPD (amorti) | 25 | 6226 |
| Divers et imprévus | 30 | 6288 |
| Total | 475 |  |

ARPA moyen 156,00 €, coût des ventes 29,62 €, marge brute 81,0 %, contribution unitaire 123,67 €.

## Économie unitaire

| Indicateur | Prudent | Base | Optimiste |
|---|---|---|---|
| ARPA (€) | 156,00 | 156,00 | 156,00 |
| Marge brute | 81,0 % | 81,0 % | 81,0 % |
| Contribution unitaire (€) | 122,27 | 123,67 | 124,61 |
| Attrition mensuelle | 7,0 % | 6,0 % | 5,0 % |
| Coût d’acquisition (CAC, €) | 320,00 | 180,00 | 110,00 |
| Valeur vie client (LTV, €) | 1 746,66 | 2 061,20 | 2 492,18 |
| LTV : CAC | 5,46 | 11,45 | 22,66 |
| Délai de récupération du CAC (mois) | 2,62 | 1,46 | 0,88 |
| Seuil de rentabilité, charges fixes seules (clients) | 4 | 4 | 4 |
| Seuil incl. remplacement de l’attrition (clients) | 5 | 5 | 4 |
| Seuil incl. coût dirigeant (clients) | 45 | 40 | 38 |
| Premier mois à résultat positif | M6 | M3 | M2 |
| Trésorerie cumulée positive à partir de | M11 | M6 | M4 |
| Point bas de trésorerie cumulée (€) | −4 295,31 | −2 509,26 | −1 897,92 |

## Sensibilité (base)

| Cas | Marge brute | LTV:CAC | Seuil clients | Seuil + dirigeant | Tréso. positive dès | MRR M24 | Tréso. cumulée M24 |
|---|---|---|---|---|---|---|---|
| Cas de base | 81,0 % | 11,5 | 5 | 40 | M6 | 23 088 | 143 920 |
| Dépense IA ×2 | 70,1 % | 9,9 | 5 | 47 | M7 | 23 088 | 115 787 |
| Dépense IA ×3 | 59,1 % | 8,3 | 7 | 57 | M8 | 23 088 | 87 654 |
| Attrition 9 %/mois (vs 6 %) | 81,0 % | 7,6 | 5 | 43 | M6 | 18 876 | 114 917 |
| CAC ×1,5 (270 €) | 81,0 % | 7,6 | 5 | 42 | M8 | 23 088 | 122 590 |
| Prix −20 % | 77,5 % | 8,7 | 6 | 54 | M8 | 18 470 | 96 571 |
| IA ×2 + attrition 9 % + CAC ×1,5 | 70,0 % | 4,3 | 6 | 56 | M10 | 18 876 | 69 403 |

## Prévisionnel mensuel, scénario de base

| M | Début | Nouv. | Départs | Fin | MRR | Avoirs | CA HT | Coût des ventes | Escalade | Acquisition | Fixes | Lancement | Résultat | Cumul |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 0 | 4 | 0 | 4 | 624 | 0 | 624 | 119 | 3 | 720 | 475 | 1 500 | −2 193 | −2 193 |
| 2 | 4 | 4 | 0 | 8 | 1 248 | 125 | 1 123 | 237 | 7 | 720 | 475 | 0 | −316 | −2 509 |
| 3 | 8 | 5 | 0 | 13 | 2 028 | 125 | 1 903 | 386 | 11 | 900 | 475 | 0 | 132 | −2 378 |
| 4 | 13 | 5 | 1 | 17 | 2 652 | 156 | 2 496 | 504 | 14 | 900 | 475 | 0 | 603 | −1 775 |
| 5 | 17 | 6 | 1 | 22 | 3 432 | 156 | 3 276 | 652 | 18 | 1 080 | 475 | 0 | 1 050 | −725 |
| 6 | 22 | 6 | 1 | 27 | 4 212 | 187 | 4 025 | 800 | 23 | 1 080 | 475 | 0 | 1 647 | 922 |
| 7 | 27 | 7 | 2 | 32 | 4 992 | 187 | 4 805 | 948 | 27 | 1 260 | 475 | 0 | 2 095 | 3 017 |
| 8 | 32 | 7 | 2 | 37 | 5 772 | 218 | 5 554 | 1 096 | 31 | 1 260 | 475 | 0 | 2 691 | 5 708 |
| 9 | 37 | 8 | 2 | 43 | 6 708 | 218 | 6 490 | 1 274 | 36 | 1 440 | 475 | 0 | 3 264 | 8 972 |
| 10 | 43 | 8 | 3 | 48 | 7 488 | 250 | 7 238 | 1 422 | 40 | 1 440 | 475 | 0 | 3 861 | 12 833 |
| 11 | 48 | 9 | 3 | 54 | 8 424 | 250 | 8 174 | 1 600 | 45 | 1 620 | 475 | 0 | 4 434 | 17 267 |
| 12 | 54 | 10 | 3 | 61 | 9 516 | 281 | 9 235 | 1 807 | 51 | 1 800 | 475 | 0 | 5 102 | 22 368 |
| 13 | 61 | 10 | 3 | 68 | 10 608 | 312 | 10 296 | 2 015 | 57 | 1 800 | 475 | 0 | 5 949 | 28 318 |
| 14 | 68 | 11 | 5 | 74 | 11 544 | 312 | 11 232 | 2 192 | 62 | 1 980 | 475 | 0 | 6 522 | 34 840 |
| 15 | 74 | 11 | 4 | 81 | 12 636 | 343 | 12 293 | 2 400 | 68 | 1 980 | 475 | 0 | 7 370 | 42 210 |
| 16 | 81 | 12 | 5 | 88 | 13 728 | 343 | 13 385 | 2 607 | 74 | 2 160 | 475 | 0 | 8 069 | 50 279 |
| 17 | 88 | 12 | 5 | 95 | 14 820 | 374 | 14 446 | 2 814 | 80 | 2 160 | 475 | 0 | 8 916 | 59 195 |
| 18 | 95 | 13 | 6 | 102 | 15 912 | 374 | 15 538 | 3 022 | 86 | 2 340 | 475 | 0 | 9 615 | 68 810 |
| 19 | 102 | 13 | 6 | 109 | 17 004 | 406 | 16 598 | 3 229 | 92 | 2 340 | 475 | 0 | 10 463 | 79 273 |
| 20 | 109 | 14 | 6 | 117 | 18 252 | 406 | 17 846 | 3 466 | 98 | 2 520 | 475 | 0 | 11 287 | 90 560 |
| 21 | 117 | 15 | 8 | 124 | 19 344 | 437 | 18 907 | 3 673 | 104 | 2 700 | 475 | 0 | 11 955 | 102 515 |
| 22 | 124 | 15 | 7 | 132 | 20 592 | 468 | 20 124 | 3 910 | 111 | 2 700 | 475 | 0 | 12 928 | 115 443 |
| 23 | 132 | 16 | 8 | 140 | 21 840 | 468 | 21 372 | 4 147 | 118 | 2 880 | 475 | 0 | 13 752 | 129 195 |
| 24 | 140 | 16 | 8 | 148 | 23 088 | 499 | 22 589 | 4 384 | 124 | 2 880 | 475 | 0 | 14 725 | 143 920 |

## Prévisionnel mensuel, scénario prudent

| M | Début | Nouv. | Départs | Fin | MRR | Avoirs | CA HT | Coût des ventes | Escalade | Acquisition | Fixes | Lancement | Résultat | Cumul |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 0 | 2 | 0 | 2 | 312 | 0 | 312 | 59 | 2 | 640 | 475 | 1 500 | −2 364 | −2 364 |
| 2 | 2 | 3 | 0 | 5 | 780 | 94 | 686 | 148 | 4 | 960 | 475 | 0 | −901 | −3 265 |
| 3 | 5 | 3 | 0 | 8 | 1 248 | 140 | 1 108 | 237 | 7 | 960 | 475 | 0 | −571 | −3 837 |
| 4 | 8 | 3 | 1 | 10 | 1 560 | 140 | 1 420 | 296 | 8 | 960 | 475 | 0 | −320 | −4 157 |
| 5 | 10 | 4 | 0 | 14 | 2 184 | 140 | 2 044 | 415 | 12 | 1 280 | 475 | 0 | −138 | −4 295 |
| 6 | 14 | 4 | 1 | 17 | 2 652 | 187 | 2 465 | 504 | 14 | 1 280 | 475 | 0 | 192 | −4 104 |
| 7 | 17 | 4 | 1 | 20 | 3 120 | 187 | 2 933 | 593 | 17 | 1 280 | 475 | 0 | 568 | −3 535 |
| 8 | 20 | 4 | 2 | 22 | 3 432 | 187 | 3 245 | 652 | 18 | 1 280 | 475 | 0 | 819 | −2 716 |
| 9 | 22 | 5 | 1 | 26 | 4 056 | 187 | 3 869 | 770 | 22 | 1 600 | 475 | 0 | 1 001 | −1 715 |
| 10 | 26 | 5 | 2 | 29 | 4 524 | 234 | 4 290 | 859 | 24 | 1 600 | 475 | 0 | 1 331 | −383 |
| 11 | 29 | 5 | 2 | 32 | 4 992 | 234 | 4 758 | 948 | 27 | 1 600 | 475 | 0 | 1 708 | 1 325 |
| 12 | 32 | 6 | 2 | 36 | 5 616 | 234 | 5 382 | 1 067 | 30 | 1 920 | 475 | 0 | 1 890 | 3 215 |
| 13 | 36 | 6 | 3 | 39 | 6 084 | 281 | 5 803 | 1 156 | 33 | 1 920 | 475 | 0 | 2 220 | 5 435 |
| 14 | 39 | 6 | 3 | 42 | 6 552 | 281 | 6 271 | 1 244 | 35 | 1 920 | 475 | 0 | 2 597 | 8 031 |
| 15 | 42 | 6 | 3 | 45 | 7 020 | 281 | 6 739 | 1 333 | 38 | 1 920 | 475 | 0 | 2 973 | 11 005 |
| 16 | 45 | 7 | 3 | 49 | 7 644 | 281 | 7 363 | 1 452 | 41 | 2 240 | 475 | 0 | 3 155 | 14 160 |
| 17 | 49 | 7 | 3 | 53 | 8 268 | 328 | 7 940 | 1 570 | 45 | 2 240 | 475 | 0 | 3 611 | 17 771 |
| 18 | 53 | 7 | 4 | 56 | 8 736 | 328 | 8 408 | 1 659 | 47 | 2 240 | 475 | 0 | 3 987 | 21 758 |
| 19 | 56 | 8 | 4 | 60 | 9 360 | 328 | 9 032 | 1 778 | 50 | 2 560 | 475 | 0 | 4 169 | 25 927 |
| 20 | 60 | 8 | 4 | 64 | 9 984 | 374 | 9 610 | 1 896 | 54 | 2 560 | 475 | 0 | 4 625 | 30 552 |
| 21 | 64 | 8 | 5 | 67 | 10 452 | 374 | 10 078 | 1 985 | 56 | 2 560 | 475 | 0 | 5 001 | 35 554 |
| 22 | 67 | 9 | 4 | 72 | 11 232 | 374 | 10 858 | 2 133 | 60 | 2 880 | 475 | 0 | 5 309 | 40 863 |
| 23 | 72 | 9 | 5 | 76 | 11 856 | 421 | 11 435 | 2 251 | 64 | 2 880 | 475 | 0 | 5 765 | 46 627 |
| 24 | 76 | 9 | 6 | 79 | 12 324 | 421 | 11 903 | 2 340 | 66 | 2 880 | 475 | 0 | 6 141 | 52 768 |

## Prévisionnel mensuel, scénario optimiste

| M | Début | Nouv. | Départs | Fin | MRR | Avoirs | CA HT | Coût des ventes | Escalade | Acquisition | Fixes | Lancement | Résultat | Cumul |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 0 | 5 | 0 | 5 | 780 | 0 | 780 | 149 | 4 | 550 | 475 | 1 500 | −1 898 | −1 898 |
| 2 | 5 | 6 | 0 | 11 | 1 716 | 94 | 1 622 | 327 | 9 | 660 | 475 | 0 | 152 | −1 746 |
| 3 | 11 | 7 | 0 | 18 | 2 808 | 112 | 2 696 | 534 | 15 | 770 | 475 | 0 | 902 | −845 |
| 4 | 18 | 8 | 1 | 25 | 3 900 | 131 | 3 769 | 741 | 21 | 880 | 475 | 0 | 1 652 | 807 |
| 5 | 25 | 9 | 1 | 33 | 5 148 | 150 | 4 998 | 978 | 28 | 990 | 475 | 0 | 2 527 | 3 334 |
| 6 | 33 | 10 | 2 | 41 | 6 396 | 168 | 6 228 | 1 215 | 34 | 1 100 | 475 | 0 | 3 403 | 6 737 |
| 7 | 41 | 11 | 2 | 50 | 7 800 | 187 | 7 613 | 1 482 | 42 | 1 210 | 475 | 0 | 4 404 | 11 141 |
| 8 | 50 | 12 | 3 | 59 | 9 204 | 206 | 8 998 | 1 749 | 50 | 1 320 | 475 | 0 | 5 405 | 16 546 |
| 9 | 59 | 13 | 3 | 69 | 10 764 | 225 | 10 539 | 2 045 | 58 | 1 430 | 475 | 0 | 6 532 | 23 078 |
| 10 | 69 | 14 | 3 | 80 | 12 480 | 243 | 12 237 | 2 371 | 67 | 1 540 | 475 | 0 | 7 784 | 30 862 |
| 11 | 80 | 15 | 4 | 91 | 14 196 | 262 | 13 934 | 2 696 | 76 | 1 650 | 475 | 0 | 9 036 | 39 898 |
| 12 | 91 | 16 | 5 | 102 | 15 912 | 281 | 15 631 | 3 022 | 86 | 1 760 | 475 | 0 | 10 288 | 50 186 |
| 13 | 102 | 17 | 5 | 114 | 17 784 | 300 | 17 484 | 3 378 | 96 | 1 870 | 475 | 0 | 11 666 | 61 852 |
| 14 | 114 | 18 | 5 | 127 | 19 812 | 318 | 19 494 | 3 763 | 107 | 1 980 | 475 | 0 | 13 169 | 75 022 |
| 15 | 127 | 19 | 7 | 139 | 21 684 | 337 | 21 347 | 4 118 | 117 | 2 090 | 475 | 0 | 14 547 | 89 569 |
| 16 | 139 | 20 | 7 | 152 | 23 712 | 356 | 23 356 | 4 503 | 128 | 2 200 | 475 | 0 | 16 050 | 105 619 |
| 17 | 152 | 21 | 7 | 166 | 25 896 | 374 | 25 522 | 4 918 | 139 | 2 310 | 475 | 0 | 17 679 | 123 299 |
| 18 | 166 | 22 | 9 | 179 | 27 924 | 393 | 27 531 | 5 303 | 150 | 2 420 | 475 | 0 | 19 183 | 142 481 |
| 19 | 179 | 23 | 9 | 193 | 30 108 | 412 | 29 696 | 5 717 | 162 | 2 530 | 475 | 0 | 20 812 | 163 293 |
| 20 | 193 | 24 | 9 | 208 | 32 448 | 431 | 32 017 | 6 162 | 175 | 2 640 | 475 | 0 | 22 566 | 185 859 |
| 21 | 208 | 25 | 11 | 222 | 34 632 | 449 | 34 183 | 6 576 | 186 | 2 750 | 475 | 0 | 24 195 | 210 054 |
| 22 | 222 | 26 | 11 | 237 | 36 972 | 468 | 36 504 | 7 021 | 199 | 2 860 | 475 | 0 | 25 949 | 236 003 |
| 23 | 237 | 27 | 12 | 252 | 39 312 | 487 | 38 825 | 7 465 | 212 | 2 970 | 475 | 0 | 27 704 | 263 707 |
| 24 | 252 | 28 | 12 | 268 | 41 808 | 505 | 41 303 | 7 939 | 225 | 3 080 | 475 | 0 | 29 584 | 293 290 |

Base : seuil de rentabilité d’exploitation à 5 clients, 40 avec coût dirigeant ; trésorerie cumulée positive dès M6.
