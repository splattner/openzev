# Prix de l’électricité pour evcc et Home Assistant

openZEV fournit les prix actuels et les prévisions de prix de l’électricité à des outils externes. Chaque jeton
permet de consulter les prix d’**une seule communauté**. Il ne permet ni de consulter les relevés ni de modifier
les paramètres.

Si vous appliquez une [part fixe du producteur](07-tariff-configuration.md#part-fixe-du-producteur),
`component=local` nécessite le prix de l’énergie du réseau, le tarif d’injection de base et tous les
suppléments compris dans le tarif. Si le prix de référence trimestriel n’est pas encore publié, les
prévisions du prix de l’énergie locale peuvent être absentes.

## Connecter un appareil

1. Demandez à un administrateur d’activer `price_feed_enabled` sous **Plateforme → Paramètres → Fonctionnalités**.
   Les membres de **toutes les communautés actives** peuvent alors créer des jetons.
2. Ouvrez **Compte → Jetons et clés → Nouveau jeton de flux de prix**. Nommez la connexion, choisissez votre
   communauté et une date d’expiration, puis cliquez sur **Créer le jeton**.
3. Copiez le jeton tant qu’il est visible. Utilisez un jeton distinct pour chaque outil et gardez-le secret.
   Transmettez-le par HTTPS dans l’en-tête `Authorization`. Ne le placez jamais dans une URL et ne partagez
   aucune configuration qui le contient.
4. Dans les exemples ci-dessous, remplacez l’hôte et le jeton par vos valeurs. Utilisez le jeton complet avec
   le préfixe `ozp_`.

Choisissez **Révoquer** dans le même onglet pour déconnecter un outil. Un administrateur peut également
révoquer un jeton. La prochaine requête échouera si le jeton expire, si votre accès prend fin ou si
l’administrateur désactive la communauté ou le flux. Si vous avez perdu un jeton ou si quelqu’un d’autre a pu
en prendre connaissance, remplacez-le et révoquez l’ancien.

## evcc

Intégrez ces [tarifs personnalisés](https://docs.evcc.io/en/reference/configuration/tariffs) dans votre
configuration evcc. Pour les deux tarifs, utilisez le même jeton de flux de prix créé dans openZEV pour evcc.
Omettez `feedin` si vous n’avez pas de tarif d’injection. **Conservez la ligne `jq`** dans chaque tarif. Elle copie le prix
fourni par openZEV (`price`) dans le champ attendu par evcc (`value`). Si ce champ manque, evcc risque
d’afficher un prix de zéro.

```yaml
tariffs:
  currency: CHF
  grid:
    type: custom
    interval: 15m  # Actualiser les prévisions toutes les 15 minutes
    forecast:
      source: http
      jq: 'map({start, end, value: .price}) | tostring'
      uri: "https://openzev.example.org/api/v1/price-feed/series/?component=grid&vat=incl&resolution=15m"
      headers:
        - Authorization: "Bearer ozp_REPLACE_ME"
  feedin:
    type: custom
    interval: 15m  # Actualiser les prévisions toutes les 15 minutes
    forecast:
      source: http
      jq: 'map({start, end, value: .price}) | tostring'
      uri: "https://openzev.example.org/api/v1/price-feed/series/?component=feed_in&vat=incl&resolution=15m"
      headers:
        - Authorization: "Bearer ozp_REPLACE_ME"
```

Avec `resolution=15m`, evcc ne demande que des quarts d’heure complets à prix constant. Si le tarif change à
12:05, evcc ne reçoit aucun prix pour la plage de 12:00 à 12:15. Sans cette option, des intervalles plus courts
peuvent empêcher le chargement des prévisions.

Exécutez `evcc tariff`. Pour un intervalle dont le prix a été publié, comparez le prix affiché par evcc à celui
d’openZEV. Les deux valeurs sont en CHF par kWh. Vérifiez que les heures dont vous avez besoin sont présentes.
evcc peut charger une prévision vide ou incomplète sans signaler d’erreur. N’ajoutez ni taxes ni frais à ces
tarifs pour éviter de les compter deux fois.

## Home Assistant

Dans Home Assistant, choisissez le franc suisse (**CHF**) comme devise. Enregistrez la valeur de
l’en-tête `Authorization` dans `secrets.yaml`.

```yaml
openzev_price_header: "Bearer ozp_REPLACE_ME"
```

Ajoutez un [capteur REST](https://www.home-assistant.io/integrations/rest/) dans `configuration.yaml`. Si vous
avez déjà une liste `rest`, ajoutez cette entrée à la fin de la liste existante.

```yaml
rest:
  - resource: "https://openzev.example.org/api/v1/price-feed/current/?component=grid&vat=incl"
    headers:
      Authorization: !secret openzev_price_header
    scan_interval: 60
    sensor:
      - name: "openZEV grid price"
        unique_id: openzev_grid_price
        unit_of_measurement: "CHF/kWh"
        value_template: "{{ value_json.price | default(none) if value_json is defined else none }}"
```

1. Sous **Paramètres → Outils → YAML**, rechargez les entités REST et les services de notification associés,
   ou redémarrez Home Assistant. Sous **Paramètres → Outils → États** (**Outils de développement → États** dans
   les anciennes versions), vérifiez que `sensor.openzev_grid_price` affiche une valeur numérique en `CHF/kWh`.
2. Sous **Paramètres → Tableaux de bord → Énergie**, ouvrez **Électricité** et ajoutez ou modifiez un
   raccordement au réseau. Sélectionnez votre compteur de kWh existant sous **Énergie importée du réseau**.
3. Sous **Suivi des coûts**, choisissez **Utiliser une entité avec le prix actuel** et sélectionnez le nouveau
   capteur **openZEV grid price**. Enregistrez.
4. Pour l’injection, ajoutez une deuxième entrée REST avec `component=feed_in`. Donnez au capteur un autre nom
   et une valeur distincte pour `unique_id`. Dans les réglages de rémunération de l’injection, choisissez l’option qui
   utilise une entité indiquant le tarif actuel, puis sélectionnez ce deuxième capteur.

Si le prix manque, openZEV renvoie HTTP 404. Le capteur affiche `unknown` et le tableau de bord Énergie peut
signaler un prix non numérique jusqu’à la prochaine requête réussie. Conservez l’intervalle d’une minute pour
respecter la limite de requêtes du jeton.

Si un compteur mesure aussi l’énergie locale, le prix du réseau ne permet qu’une estimation de vos coûts. Pour
la facturation, openZEV calcule la répartition réelle.

## Prix et disponibilité

- `component=grid` (par défaut) correspond au prix de prélèvement sur le réseau, `local` au prix de l’énergie de la communauté
  et `feed_in` au tarif d’injection. Si ce tarif est négatif, vous payez pour injecter votre électricité dans
  le réseau.
- Le prix total correspond à la somme des tarifs applicables par kWh, compte tenu des périodes tarifaires,
  des pourcentages, des frais et des redevances. Il exclut les frais fixes et les frais supplémentaires
  ponctuels. Les tarifs sont les mêmes pour toute la communauté.
- `vat=incl` (par défaut) applique les règles de TVA de la communauté pour la date concernée en Suisse.
  `vat=excl` utilise les prix saisis avant correction de la TVA. Le montant final peut varier selon les règles
  d’arrondi et le taux de TVA à la fin de la période de facturation.
- `GET /api/v1/price-feed/current/` renvoie `price`, `unit`, `valid_from`, `valid_until`, `component` et `vat`.
  Ajoutez `?format=plain` pour obtenir uniquement le nombre. Si le prix actuel est indisponible, la réponse est
  HTTP 404.
- `GET /api/v1/price-feed/series/` renvoie un tableau à une dimension dont chaque entrée contient `start`,
  `end` et un prix numérique `price`. La série commence au quart d’heure en cours et couvre 48 heures par défaut.
  Pour une journée en heure suisse, utilisez `?from=2026-10-25&to=2026-10-26`. La borne de fin est exclue.
  Vous pouvez aussi indiquer des horodatages avec décalage par rapport à UTC. Encodez le signe plus avec `%2B`. La limite
  est de 168 heures effectives. Scindez en deux toute requête de sept jours qui comprend le passage à l’heure d’hiver.
- Les prix non publiés sont omis. Même si la série est incomplète ou le tableau vide, la réponse est HTTP 200
  avec `X-Price-Feed-Complete: false`. Si le prix de référence trimestriel n’est pas encore publié, les prix
  d’injection peuvent aussi manquer. Évitez de remplacer automatiquement un prix inconnu par zéro.
- HTTP 401 indique que le jeton ou ses droits d’accès ne sont plus valables. HTTP 429 signifie que l’outil doit
  espacer ses requêtes. La limite par défaut est de 240 requêtes par heure et par jeton, les deux points de
  terminaison confondus.
