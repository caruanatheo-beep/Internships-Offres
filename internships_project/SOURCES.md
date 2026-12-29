# Sources d'offres : règles et pièges

Ce fichier ne garde que ce que le code ne dit pas. L'état de chaque source (statut,
adresse, date et motif de vérification) est dans [`source_coverage.py`](source_coverage.py),
qui fait foi. L'historique des audits de 2026 reste dans Git
(`git log -- internships_project/SOURCES.md`).

Statuts : `connected` (flux lu et annonces vérifiées), `shared` (porté par le
connecteur du groupe), `indirect` (flux tiers, fiches employeur non lues), `portal`
(page officielle sans extraction fiable), `blocked` (accès public refusé),
`unverified` (aucun flux officiel confirmé). Une source `connected` sans offre
n'est ni en panne ni à retirer.

## Décisions de Théo

- Banque Palatine et Palatine AM sont exclues, même via BPCE ou un ancien cache.
  Aucune autre exclusion n'est déduite d'un nom de société ou de dirigeant.
- Tradition, TSAF OTC, Aurel BGC et Citadel Securities ne sont plus proposés à
  l'intégration automatique (17/11/2026). Reprise manuelle possible si un flux
  public apparaît ; les liens restent dans `source_coverage.py`.

## Règles de sélection

- Garder les stages, VIE et programmes graduate de finance de marché : Sales, Trading,
  Structuring, Pricing, Valuation, Market Risk, gestion de portefeuille, recherche,
  Treasury Sales, repo, FX swaps, DCM/ECM.
- Exclure : back et middle office, opérations, conformité, KYC, trésorerie
  d'entreprise, private equity, finance d'entreprise, crédit corporate, immobilier,
  retail, postes seniors (trois ans d'expérience ou plus). Citer le middle office
  ne suffit pas à exclure un stage de desk ; y être rattaché, si.
- « Marché » seul ne qualifie pas un poste. Un intitulé générique exige une
  description qui confirme le desk.
- Un Summer Analyst/Associate est un stage. Un graduate peut être en CDI ou en CDD
  (programmes BNP).
- Une offre valide sans lieu lisible reste affichée avec « Non précisé ».
  Paris est une priorité de classement, pas une condition.

## Règles de données

- Ne rien inventer : une date, un lieu, une échéance ou un employeur absent reste
  inconnu. La date de modification, de diplôme ou de vérification n'est ni une date
  de publication ni une date de début. Sans date de publication, la première
  détection est gardée et affichée « Détectée ».
- Le lien employeur prime sur les agrégateurs. Une filiale n'est nommée que si
  l'annonce la nomme. Des références distinctes restent distinctes.
- Une liste tronquée, une page en échec ou un catalogue anormalement vide est
  signalé comme partiel ou en panne, et les offres en cache sont conservées.
- Pas de compte, de contournement anti-robot ni de nouvelle tentative immédiate
  après un 403 ou un 429 ; `Retry-After` est respecté.
- Une source ajoutée a sa fiche, son logo PNG officiel (sinon les initiales) et la
  date de sa première publication réelle, pas celle du code.

## Pièges par source

- **BNP Paribas** : 403 en HTTP simple et en Chromium sans écran. Lecture en Chromium
  graphique (`xvfb-run`), sinon relais `relay/bnp.json` écrit par le PC de Théo.
  BNP Paribas APAC et CIB sont des portails distincts.
- **Workday** : résultats d'une recherche par mot-clé coupés à 400 ; beaucoup de tableaux
  limitent les serveurs GitHub (429), d'où `relay/workday.json`. Wells Fargo exige
  1,5 s entre les pages.
- **BPCE (Natixis, BRED, Ostrum, Mirova)** : l'ancien portail Open Data ne répond plus
  depuis décembre 2026 ; lecture par `/wp-json/bpce/v1/search/jobs/`. Le catalogue est
  complet : une annonce JobTeaser qui n'y est pas est fermée.
- **CACEIS** : arrêtée le 3/12/2026, connexions coupées à chaque collecte.
- **JobTeaser** : seul le sitemap public est lu, jamais les fiches (contrôle anti-robot).
  Une URL ne prouve pas que l'annonce est ouverte.
- **Société Générale** : lire l'index mondial anglais, pas l'ancienne liste française.
- **Optiver** : API de son site ; son ancien tableau Greenhouse est vide.
- **UBS, Tikehau** : pages en JavaScript, Playwright requis. **ODDO** : liste Altays
  parfois en erreur, fiches PDF lues avec `pypdf`.
- **HSBC** : catalogue mondial de plus de 60 pages, collecte lente.
- **Welcome to the Jungle** : pas de flux public, conditions restrictives ; ABC
  arbitrage n'est donc pas collecté.

## Pistes examinées, non retenues

- Mizuho EMEA et APAC, Clearstream : aucune offre débutante ouverte trouvée en
  novembre 2026.
- Euroclear : 403. Goldman Sachs hors campus (`higher.gs.com`) : pas de catalogue
  lisible. Deutsche Bank : second portail débutants (Yello) non collecté.

## Vérifier une source en réel

Les contrôles sur les vrais sites sont désactivés par défaut. Exemple :
`INTERNSHIPS_MUREX_LIVE=1 python -m pytest -s tests/test_internships_murex.py`
(le nom de la variable est dans chaque fichier de test).
