# Analyses et Grafana

!!! warning "Bêta"
    Les colonnes, les limites des requêtes, la configuration des jetons et le tableau de bord d’exemple peuvent
    changer. Lors d’une mise à niveau, consultez les notes de version et signalez les problèmes dans le
    [ticket de suivi](https://github.com/splattner/openzev/issues/1058).

Utilisez le point de terminaison des **séries temporelles** en lecture seule pour connecter Grafana, un tableur ou un
script. openZEV applique vos droits d’accès et distingue l’énergie locale, le prélèvement sur le réseau et
l’injection dans le réseau. Les
[connexions directes à la base de données](#accès-direct-à-la-base-de-données-depuis-grafana-non-pris-en-charge)
ne sont pas prises en charge.

## Structure des données

Chaque ligne correspond à un intervalle et à un sens du flux. Les données sont regroupées par point de
mesure, par participant ou par RCP.

| Colonne | Signification |
| --- | --- |
| `bucket_start` | Début de l’intervalle en heure suisse avec décalage par rapport à UTC (`2026-06-10T12:00:00+02:00`) |
| `metering_point` | Identifiant du compteur (champ **ID du point de mesure** dans openZEV), uniquement en cas de regroupement par point de mesure |
| `participant`, `participant_id` | Participant auquel l’énergie est attribuée |
| `direction` | `in` pour la consommation, `out` pour la production |
| `total_kwh` | Énergie totale pendant l’intervalle |
| `local_kwh` | `in` : consommation couverte par la production de la communauté. `out` : production consommée au sein de la communauté |
| `grid_kwh` | `in` uniquement : énergie prélevée sur le réseau |
| `feed_in_kwh` | `out` uniquement : énergie injectée dans le réseau |
| `source` | `metering` |

Les jours, semaines, mois et années suivent le calendrier suisse. Les jours de changement d’heure comptent donc
23 ou 25 heures. Pour un compteur partagé par tout le RCP, par exemple celui des parties communes, openZEV
répartit la consommation selon la pondération de chaque participant, comme sur les factures.

## Données visibles selon le rôle

- Les **administrateurs, gestionnaires et utilisateurs en lecture seule** d’un RCP voient toutes les lignes de
  ce RCP.
- Les **participants** ne voient que leurs propres lignes. Leur consommation comprend leur part des relevés
  d’un compteur affecté à un voisin, sans mention du compteur.
- Le **total du RCP** (`group_by=zev`) n’est visible pour les participants que si la communauté atteint chaque
  jour de la période le seuil de confidentialité. Dans un RCP de deux ménages, aucun ne peut ainsi déduire la
  consommation de l’autre par simple soustraction.

Le seuil par défaut est de cinq participants. Les administrateurs peuvent l’ajuster sous **Plateforme →
Paramètres → Sécurité → Confidentialité des analyses**. Si le champ est vide, openZEV utilise la valeur de
`ANALYTICS_MIN_PARTICIPANTS_FOR_ZEV_AGGREGATE`. Le seuil minimal est de trois participants.

Les données de votre propre système derrière le compteur (voir [Vos données énergétiques](20-energy-data.md))
ne font pas partie de l’ensemble de données.

## Limites

openZEV calcule les valeurs à la demande. La durée couverte par chaque requête est donc limitée.

| Granularité | Durée maximale |
| --- | --- |
| 15 minutes | 14 jours |
| heure | 100 jours |
| jour | 400 jours |
| semaine, mois, année | 10 ans |

Par défaut, openZEV refuse les requêtes qui couvrent plus de 300 000 relevés dans le RCP ou renvoient plus de
200 000 lignes. À raison d’un relevé par compteur et par quart d’heure, 25 compteurs atteignent la première
limite en quatre mois environ. Si vous atteignez l’une de ces limites, demandez des périodes plus courtes,
même pour les graphiques mensuels ou annuels.

## Lire les données avec votre compte ou une clé API

Utilisez votre compte habituel ou une [clé API](16-api-keys.md). Une clé en lecture seule suffit.

```bash
curl -H "Authorization: Api-Key ozv_3f9a1c04b7e2_kR8vN2pQ..." \
  "https://your-openzev.example.com/api/v1/analytics/series/?zev=<zev-id>&from=2026-01-01&to=2026-12-31&granularity=month&group_by=zev&direction=in"
```

Ajoutez `&format=csv` pour obtenir un fichier CSV à ouvrir dans un tableur.

| Paramètre | Valeurs |
| --- | --- |
| `zev` | l’identifiant du RCP (voir `GET /api/v1/zev/zevs/`) |
| `from`, `to` | Premier et dernier jour, `YYYY-MM-DD` |
| `granularity` | `15min`, `hour`, `day` (par défaut), `week`, `month`, `year` |
| `group_by` | `metering_point` (par défaut), `participant`, `zev` |
| `direction` | `in` ou `out`. Si vous omettez ce paramètre, les deux sens sont inclus. |
| `participant`, `metering_point` | UUID du participant ou du point de mesure. L’UUID du point de mesure est distinct de l’identifiant du compteur renvoyé dans les résultats. Ces filtres sont incompatibles avec `group_by=zev`. |

## Jetons d’analyse

Une clé API donne accès aux données que votre compte peut consulter, même si vous limitez la clé à la lecture
seule. Pour tracer des graphiques, créez un **jeton d’analyse**. Il limite la lecture à ce point de
terminaison pour un seul RCP ou un seul de ses participants. Il expire à la date choisie et peut être révoqué
individuellement.

![Onglet Jetons et clés avec un jeton d’analyse](../screenshots/16c-account-api-keys.png)

Sous **Plateforme → Paramètres → Fonctionnalités**, un administrateur doit d’abord activer `analytics_tokens_enabled`.
Le jeton permet en effet de transférer des données hors d’openZEV vers l’outil de votre choix.

Ouvrez **Compte → Jetons et clés → Nouveau jeton d’analyse**. Nommez le jeton et choisissez sa portée.
Si vous êtes uniquement participant, le jeton se limite à vos propres données. Si vous avez accès à
l’ensemble des données du RCP, vous pouvez créer un jeton pour toute la communauté. Les administrateurs peuvent choisir n’importe quelle communauté. Fixez ensuite une date
d’expiration. Le jeton ne s’affiche qu’**une fois**.

```text
oza_3f9a1c04b7e2_kR8vN2pQ...
```

Copiez-le maintenant. openZEV ne conserve qu’une empreinte. Utilisez-le comme jeton Bearer.

```bash
curl -H "Authorization: Bearer oza_3f9a1c04b7e2_kR8vN2pQ..." \
  "https://your-openzev.example.com/api/v1/analytics/series/?from=2026-06-01&to=2026-06-30"
```

Le jeton identifie son RCP. Vous pouvez donc omettre le paramètre `zev`. Vous pouvez consulter la liste de vos
jetons et les révoquer sous **Compte → Jetons et clés** ou via `GET /api/v1/analytics/tokens/` et
`DELETE /api/v1/analytics/tokens/<id>/`. Les administrateurs peuvent consulter et révoquer tous les jetons. La
création et la révocation apparaissent dans le journal d’audit. Un jeton cesse de fonctionner lorsque son
créateur perd l’accès requis à la communauté ou aux données du participant concerné.

## Grafana

1. Installez la
   [source de données Infinity](https://grafana.com/grafana/plugins/yesoreyeram-infinity-datasource/)
   (`GF_INSTALL_PLUGINS=yesoreyeram-infinity-datasource`).
2. Créez un jeton d’analyse comme indiqué ci-dessus.
3. Ajoutez la source de données avec le fichier
   [`deploy/grafana/provisioning/datasources/openzev.yaml`](https://github.com/splattner/openzev/blob/main/deploy/grafana/provisioning/datasources/openzev.yaml)
   (définissez `OPENZEV_URL` et `OPENZEV_ANALYTICS_TOKEN` dans l’environnement de Grafana) ou configurez-la
   dans l’interface. Dans ce cas, choisissez l’authentification par jeton (**Bearer token**) et ajoutez
   l’adresse de votre instance openZEV aux hôtes autorisés (**Allowed hosts**).
4. Importez l’exemple de tableau de bord
   [`deploy/grafana/dashboards/openzev-analytics.json`](https://github.com/splattner/openzev/blob/main/deploy/grafana/dashboards/openzev-analytics.json)
   et attribuez à la variable `baseUrl` l’adresse de votre instance. Pour automatiser le déploiement,
   utilisez les fichiers de configuration de tout le dossier `deploy/grafana/`.

Les graphiques mensuels du taux d’autarcie et de la consommation par participant suivent la période du tableau
de bord. Le graphique horaire compare l’énergie locale à celle du réseau sur les **7 derniers jours**. Si vous
précisez les deux dates, les trois graphiques reprennent cette période. La
[limite pour les données horaires](#limites) est de **100 jours**, dates de début et de fin comprises.

Pour mettre à jour un tableau de bord importé, saisissez `7d` dans les options de requête du graphique
horaire (**Query options → Relative time**). Pour un tableau de bord déployé automatiquement, ajoutez
`"timeFrom": "7d"` au panneau 3 dans le fichier JSON source.

Pour vos propres panneaux, choisissez le type de requête **JSON** et la source **URL**. Dans **Root selector**,
saisissez `results`. Envoyez une requête à `https://your-openzev.example.com/api/v1/analytics/series/` avec les
paramètres `from` = `${__from:date:YYYY-MM-DD}`, `to` = `${__to:date:YYYY-MM-DD}`, `granularity`, `group_by` et
`direction`. Grafana formate les dates dans le fuseau horaire de votre navigateur. openZEV interprète ces dates
selon le calendrier local suisse.

Attribuez le type **Timestamp** à la colonne `bucket_start` et le type **Number** aux colonnes en kWh. Pour
tracer une courbe par participant, appliquez la transformation *Partition by values* à `participant`.

### Accès direct à la base de données depuis Grafana non pris en charge

L’accès direct à PostgreSQL contourne les droits d’accès aux communautés définis dans openZEV. Utilisez l’API
d’analyse pour bénéficier de ces contrôles et du calcul de la répartition entre énergie locale et énergie du
réseau, avec regroupement selon le calendrier suisse.

## Confidentialité

Chaque demande de graphique transmet vos données à l’outil concerné. Avant de connecter un RCP dont les données
incluent la consommation d’autres personnes, vérifiez si Grafana s’exécute sur votre propre serveur ou dans
Grafana Cloud.
