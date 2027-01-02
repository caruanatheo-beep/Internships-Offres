# MarketDesk — offres publiques

Site statique consacré aux stages, VIE et programmes graduate en finance de marché.
Les règles de sélection des offres et les pièges par source sont dans
[`internships_project/SOURCES.md`](internships_project/SOURCES.md).

## Collecte

GitHub Pages sert uniquement les fichiers HTML/CSS/JS, logos PNG et offres publiques.
La collecte est prévue trois fois par heure (h 13, h 33, h 53), de 8 h à Paris jusqu'à
22 h à New York inclus. Elle est ignorée si les données publiées ont moins de
55 minutes ; les lancements manuels restent possibles à toute heure.
GitHub retarde ou omet la plupart de ces déclenchements (mesuré en décembre 2026).
L'essentiel des mises à jour vient d'un secours Windows, fourni par le dépôt
MarketVillage : toutes les 15 minutes, il peut relancer ce workflow (mode `recovery`)
si le catalogue a plus d'une heure. Il exige un PC allumé et une session ouverte.
Le workflow « Keep the site refreshed » (`relance.yml`) fait le même rattrapage sans PC :
chaque exécution attend 15 minutes, relance la collecte si les données ont plus de
55 minutes, puis lance la suivante. L'attente vient du minuteur de l'environnement
`relance-auto` (Settings → Environments, « Wait timer » à 15). Sans ce minuteur, la
chaîne s'arrête d'elle-même. L'horaire du workflow ne sert qu'à relancer une chaîne cassée.
Pour l'arrêter, désactiver ce workflow dans l'onglet Actions.
Le PC publie aussi dans `relay/` les offres BNP et Workday que GitHub ne peut pas lire ;
elles sont ignorées après 30 heures.

## Sécurité

- Aucun compte, CV, contact, suivi de candidature, outil IA ou clé IA dans ce dépôt.
- Aucun fichier `.env`, historique Git du projet principal ou base utilisateur transféré.
- Aucune clé IA. Les seuls paramètres privés nécessaires sont les paramètres SMTP
  et les adresses, chiffrés dans l'environnement GitHub `email-alerts`, limité à
  la branche `main`. Ils ne sont fournis qu'à l'étape d'envoi, après publication.
- Le collecteur, le site public et les artefacts de publication ne reçoivent pas
  ces secrets. Les jetons temporaires GitHub sont gérés par la plateforme.
- Actions officielles épinglées par SHA ; aucun workflow de pull request privilégié.
- Le job de collecte n'a pas de droit d'écriture sur le dépôt et ne conserve pas
  les identifiants Git dans sa copie de travail.
- Publication limitée au répertoire `_site` construit depuis une liste explicite.
- Contrôle des motifs de clés et des variables secrètes avant l'export, validation
  des liens HTTPS, affichage des textes via `textContent`, politique CSP restrictive.
- Les descriptions, erreurs brutes et diagnostics internes ne sont pas publiés.
- Les données des offres sont publiques. Aucun faux écran de connexion ne protège
  ce site : les données personnelles restent dans l'application locale.

## Mise en service

Dans Settings → Pages, choisir « GitHub Actions ». Activer HTTPS. Le workflow
« Collect and publish public offers » peut être lancé manuellement depuis Actions.
Il n'utilise que des endpoints publics et un navigateur sur écran virtuel.
L'actualisation manuelle se lance uniquement depuis GitHub Actions, en étant
connecté avec un compte disposant des droits d'écriture sur le dépôt, puis en
confirmant « Run workflow ». Le site public ne contient aucun bouton de lancement,
jeton GitHub, lien d'administration ou suivi des exécutions. Les collectes
automatiques restent actives aux horaires configurés.
Une collecte manuelle contourne les caches des sources ; les collectes planifiées
conservent leurs délais de cache pour éviter de surcharger les sites carrières.
Certaines sources peuvent refuser les IP des centres de données : l'état affiché
signale les indisponibilités et le cache conserve les offres précédentes.
Une collecte sans aucune offre bloque la publication et conserve l'ancien site.

## Alertes email

Après chaque publication réussie (planifiée ou manuelle), une étape séparée compare
les offres à l'historique des alertes. Elle envoie un seul récapitulatif s'il y a
de nouvelles offres employeurs et aucun mail sinon. Les liens issus uniquement
du sitemap JobTeaser, dont l'ouverture n'est pas confirmée, ne déclenchent pas
d'alerte. Le même poste retrouvé chez une autre source n'est pas renvoyé.

L'historique durable est conservé sur la branche `notification-state`. Il contient
uniquement des empreintes SHA-256 d'offres publiques et une date, jamais d'adresse,
de mot de passe ou de profil. Cette branche ne déclenche pas de collecte. En cas
de réinitialisation de cet historique, la première exécution établit une référence
silencieuse pour éviter l'envoi massif d'anciennes offres.

L'objet nomme l'offre ou les employeurs. Le mail liste d'abord Paris et
l'Île-de-France, puis les autres lieux. Un même poste publié sur deux sites d'un
employeur n'y figure qu'une fois, avec ses deux liens. Gmail coupe les messages de
plus de 102 Ko : au-delà d'une quarantaine d'offres, le mail indique combien
restent à voir et renvoie vers le site. La mise en page est dans
`internships_project/email_digest.py`.

L'envoi utilise SMTP avec TLS vérifié. Une erreur de mail reste visible dans le
job `notify`, mais ne retire pas le site publié. Les offres ne sont enregistrées
comme notifiées qu'après acceptation du message par le serveur SMTP ; un refus
d'envoi peut donc être retenté à la mise à jour suivante. Une interruption entre
l'acceptation SMTP et l'enregistrement peut exceptionnellement causer un doublon.

Le lancement manuel peut cocher « Envoyer un mail de test » pour vérifier la
configuration sans marquer d'offre comme notifiée.

L'envoi reste désactivé tant que la variable GitHub `EMAIL_ALERTS_ENABLED` n'est
pas définie à `true`. Ne l'activer qu'après avoir configuré les sept secrets SMTP
dans l'environnement `email-alerts`, limité à `main`, et initialisé la branche
`notification-state`. Les valeurs doivent être chiffrées avec la clé publique
GitHub avant leur transfert. Ne jamais les placer dans le code ou les artefacts.

GitHub peut désactiver les horaires après 60 jours sans activité sur un dépôt
public. Vérifier périodiquement l'onglet Actions et réactiver le workflow au besoin.
Les caches GitHub peuvent être évincés ; `public_seed.json` constitue une base
initiale publique, pas une garantie de fraîcheur. La date affichée fait foi.

## Catalogue des sources et suggestions

L’onglet Sources est construit à partir du registre des collecteurs actifs.
Les portails d’une même entreprise sont regroupés ; le catalogue n’annonce
pas de disponibilité en temps réel et ne publie aucun diagnostic privé.

Le formulaire est activé par la variable publique `SOURCE_REQUEST_ENDPOINT`,
limitée à `https://marketdesk-source-suggestions.source-suggestions.workers.dev/suggestions`.
Le récepteur Cloudflare stocke les suggestions dans D1,
hors du dépôt Git, avec des limites atomiques de 3 dépôts par IP et par jour,
50 dépôts par jour au total et un dédoublonnage. Seule une empreinte HMAC de
l’IP est conservée, avec une clé privée et une rotation journalière. Les liens
reçus ne sont jamais ouverts par le récepteur. Les propositions apparaissent
publiquement dans Sources : entreprise, lien et commentaire uniquement.
Les empreintes réseau restent privées. Le formulaire l’annonce
avant l’envoi et refuse les adresses email dans le texte.
`POST /archive`, protégé par le même secret, retire les propositions intégrées.
Les archives de plus de 30 jours sont purgées lors du prochain archivage authentifié.

Les suggestions ne déclenchent aucun email. Elles sont consultables dans Sources
après enregistrement par le récepteur public. Les alertes des nouvelles offres
continuent séparément avec le SMTP GitHub existant.

Le code du récepteur n'est pas dans ce dépôt. `SOURCE_REQUEST_ENDPOINT` vide
désactive le formulaire ; ne la renseigner qu'après validation d'une écriture réelle.

## Développement

    python -m pip install -r deploy/github-pages/requirements.txt pytest
    python -m playwright install chromium
    python -m pytest -q
    python scripts/build_internships_pages.py --collect --output _site

Le répertoire de sortie doit être vide. Sans `--collect`, la page est construite
depuis le cache d'offres existant. Sur GitHub Actions, la collecte tourne sous
`xvfb-run`, car BNP refuse un navigateur sans écran.

`scripts/run_internships_gate.py` lance les tests avant chaque collecte : un test
partagé en échec bloque tout, un test propre à une source n'écarte que cette source.
La même vérification avec 30 jours d'avance signale les dates de test bientôt périmées.

La pertinence compte 50 points pour le poste et le lieu, 35 pour un début entre avril
et septembre 2027 et 15 pour la proximité d'avril 2027 ; la publication la plus récente
départage les égalités.
