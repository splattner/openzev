# Vos données énergétiques

En cas de [production derrière le compteur](04-metering-points.md#production-derrière-le-compteur), le compteur
au point de raccordement ne mesure que le surplus injecté et l’énergie prélevée sur le réseau. Il ne mesure pas
l’énergie solaire que vous consommez directement. Connectez Solar Manager ou transmettez les relevés de votre
installation pour consulter votre production, votre consommation, votre autoconsommation et votre taux
d’autarcie.

![Statistiques de votre propre système](../screenshots/24-energy-data-dashboard.png)

!!! note "Uniquement pour les statistiques"
    openZEV utilise les relevés du gestionnaire de réseau pour la facturation. Les données manquantes ou
    erronées de votre installation ne peuvent pas modifier une facture.

Par défaut, la fonction est activée si la clé de chiffrement des intégrations (`INTEGRATION_ENCRYPTION_KEYS`)
est configurée. Sous **Plateforme → Paramètres → Fonctionnalités**, l’administrateur peut la désactiver avec le
réglage `supplementary_energy_data_enabled`. Les éléments décrits ci-dessous sont alors masqués.

## Qui peut connecter une source

Les sources que vous pouvez connecter dépendent du **type de données** et du **titulaire du point de mesure**.

| Type de données | Conditions à remplir | Qui connecte la source ? |
|---|---|---|
| **Historique** (valeurs par quart d’heure pour la production et l’autarcie) | Le point de mesure vous est personnellement affecté et porte la mention **Production derrière le compteur (comptage du surplus)** | Le titulaire |
| **En direct** (puissance actuelle) | Tout compteur qui vous est personnellement affecté, y compris un compteur de consommation ordinaire ou une borne de recharge pour véhicule électrique | Le titulaire |
| **Prévision** (production attendue) | Compteur de production ou compteur bidirectionnel pour lequel les pans de toit et l’emplacement du bâtiment ont été renseignés (voir [Prévisions de production](#prévisions-de-production)) | Le titulaire |

Si vous êtes titulaire du compteur, vous pouvez connecter une source personnelle ou remplacer sa clé. Un
administrateur de la plateforme peut le faire pour vous. Un gestionnaire n’en a pas le droit. Une quote-part
d’un compteur communautaire ne vous en rend pas titulaire. Pour l’historique, demandez à un gestionnaire
d’activer **Production derrière le compteur (comptage du surplus)**.

Un gestionnaire connecte les sources gérées par la communauté, telles que les compteurs non attribués et le
point de raccordement au réseau, sous **Paramètres → Données énergétiques**. Voir
[Les sources de la communauté](#sources-de-la-communauté-pour-les-gestionnaires).

| | Titulaire de la source personnelle | Gestionnaire du RCP | Consultation du RCP | Autres participants |
|---|---|---|---|---|
| Connecter, tester, synchroniser, remplacer la clé ou importer des données pour un compteur **affecté personnellement** | oui | non | non | non |
| Connecter, tester ou remplacer la clé pour un compteur **géré par la communauté** ou le raccordement au réseau | sans objet | oui | non | non |
| Voir le statut et les chiffres | oui | oui | oui (lecture seule) | non |
| Activer ou désactiver la source **d’un participant**, effacer ses données ou supprimer la source | oui | oui | non | non |
| Déconnecter la source **d’un participant** | oui | API uniquement | non | non |

Sous **Mes points de mesure**, la fiche de chaque point comporte deux sections. Dans la section
**Compteur du gestionnaire de réseau**, cliquez sur **Voir les données du compteur** pour ouvrir le graphique des relevés utilisés pour la facturation. La section **Vos
données énergétiques** regroupe les sources que vous connectez ici (historique, données en direct, prévisions).
Les données de vos propres sources servent uniquement à l’affichage et aux statistiques. Elles ne figurent pas
dans ce graphique.

Si vous gérez le RCP et qu’un point de mesure vous est affecté personnellement, utilisez **Mes points de
mesure** comme tout autre participant. Pour les prévisions de votre propre installation, openZEV vous indique
où saisir les pans de toit et l’emplacement du bâtiment. Un bouton mène aux points de mesure. Les autres
participants sont invités à s’adresser à leur gestionnaire.

À la fin de votre affectation au point de mesure, openZEV désactive automatiquement la connexion, supprime la
clé et cesse de collecter de nouvelles données. Les données déjà collectées sont conservées jusqu’à ce que
vous ou un gestionnaire les supprimiez.

## Connecter Solar Manager

![Mes points de mesure](../screenshots/24-energy-data-metering-points.png)

1. Créez une **Clé API** dans votre compte Solar Manager.
2. Dans openZEV, ouvrez **Mes points de mesure**. Vous pouvez configurer les données énergétiques pour les
   points qui vous sont affectés personnellement. Pour l’**historique**, le compteur doit aussi porter la
   mention *Production derrière le compteur (comptage du surplus)*. Cette mention n’est pas nécessaire pour les données en direct et
   les prévisions.
3. Choisissez **Connecter** sur le point de mesure.
4. Choisissez **Solar Manager**, saisissez votre **ID Solar Manager** (3 à 24 lettres ou chiffres) et votre
   **Clé API**, puis lisez les conditions de consentement.
5. Cochez la case de consentement et choisissez **Connecter**.

openZEV vérifie la clé auprès de Solar Manager **avant** d’enregistrer la connexion. Si la clé n’est pas
valide, aucune source n’est enregistrée. openZEV stocke la clé sous forme chiffrée, l’utilise uniquement pour
récupérer vos données et ne l’affiche plus. Les premières données arrivent en quelques minutes. Ensuite,
openZEV récupère les nouvelles données toutes les heures et relit les deux derniers jours pour intégrer les
corrections tardives.

Lorsque Solar Manager renouvelle votre clé, openZEV enregistre automatiquement la nouvelle. Si la connexion
affiche **Reconnexion nécessaire**, la clé ne fonctionne plus, par exemple parce que vous l’avez révoquée.
Choisissez **Reconnecter** et saisissez une nouvelle clé.

### Données en direct de Solar Manager

Votre connexion Solar Manager peut aussi fournir des **données en direct**. Cochez **En direct (maintenant)**,
avec ou sans **Historique (15 min)**. Pour une connexion existante, utilisez **Envoyer aussi des données en
direct avec cette source**. openZEV réutilise la clé enregistrée. Il vous suffit de consentir à la transmission
en direct.

openZEV interroge Solar Manager sur la **puissance actuelle** environ toutes les 30 secondes tant qu’au moins
une personne garde la page des données en direct du RCP ouverte. Les requêtes cessent peu après le départ de
la dernière personne. Dès lors, aucune requête en direct n’est décomptée de votre quota. Les valeurs en direct
ne sont jamais enregistrées dans l’historique. Si Solar Manager limite les requêtes, openZEV attend puis
réessaie automatiquement.

Pour les compteurs gérés par le RCP et le raccordement au réseau, les valeurs en direct doivent toujours être
envoyées par une source externe. La clé Solar Manager est personnelle. Un gestionnaire ne peut pas l’utiliser
en votre nom.

### Données en direct de votre propre système

Un compteur qui ne transmet que la puissance instantanée n’a pas besoin d’historique. Sous **Mes points de
mesure**, sa ligne indique *En direct (maintenant)* et *Non connectée*, avec un bouton **Connecter**.
Choisissez **Système propre / fichier** pour que votre système (Home Assistant, Shelly ou un script) transmette
la puissance instantanée à l’aide d’un jeton d’envoi (**Jeton push**), comme décrit sous
[Envoyer la puissance en direct](#envoyer-la-puissance-en-direct-par-requête).

Si un point de mesure permet de transmettre à la fois l’historique et les données en direct et qu’aucune source
n’est encore connectée, le bouton **Connecter les données énergétiques** au bas de la fiche permet de
configurer les deux ensemble. S’il ne manque qu’une connexion, seul le bouton **Connecter** de la ligne
correspondante apparaît. Pour les compteurs sans titulaire personnel et le point de raccordement au réseau, le
gestionnaire configure les données en direct dans l’onglet **Données énergétiques** des paramètres (voir plus
bas).

### Données enregistrées

Pour l’historique, openZEV relève dans votre compte Solar Manager quatre valeurs en kWh par quart d’heure, soit la
**consommation**, la **production**, le **prélèvement sur le réseau** et l’**injection dans le réseau**. Seules
les données de la période pendant laquelle le point de mesure vous était affecté sont conservées.

## Envoyer vos données par requête ou par fichier

Si vous utilisez Home Assistant, n8n ou un script, choisissez **Système propre / fichier** à la connexion.
À la création de la source, le **Jeton push** ne s’affiche qu’**une fois**. Copiez-le avant de sélectionner **Terminé** pour fermer la
fenêtre et ouvrir la nouvelle source. Envoyez vos données aux adresses indiquées sous le jeton.
Si vous ajoutez les données en direct à une source existante, utilisez le même jeton.

openZEV ne conserve qu’une empreinte du jeton. Si vous perdez le jeton, choisissez **Nouveau jeton push**.
L’ancien jeton cesse immédiatement de fonctionner. Sous **Compte → Jetons et clés**, vous trouverez le
**Jeton de données énergétiques**, sa date d’émission et sa dernière utilisation. Vous pouvez y créer un
nouveau jeton ou révoquer le jeton actuel. La révocation conserve la source et ses relevés. Pour que
l’appareil puisse à nouveau transmettre des données, configurez-le avec un nouveau jeton.

Envoyez les relevés au moyen d’une requête HTTP `POST`.

```bash
curl -X POST "https://your-openzev.example.com/api/v1/metering/supplementary/ingest/" \
  -H "Authorization: Bearer ozs_abcd1234_yourtoken" \
  -H "Content-Type: application/json" \
  -d '{"readings": [
        {"timestamp": "2026-07-01T10:00:00+02:00",
         "consumption_kwh": 0.42, "production_kwh": 1.31,
         "import_kwh": 0.05, "export_kwh": 0.94}
      ]}'
```

Pour transmettre des relevés exploitables, respectez les règles suivantes.

- **Un relevé par quart d’heure** avec l’horodatage du **début** de l’intervalle (`10:00` pour la période de
  10:00 à 10:15). Indiquez un quart d’heure exact (`:00`, `:15`, `:30`, `:45`) et le décalage par rapport à
  UTC.
- Envoyez la **quantité d’énergie en kWh pour le quart d’heure concerné**. Si votre système fournit un index
  cumulé, envoyez la différence entre deux index successifs. Une puissance instantanée en watts ne convient
  pas.
- Les valeurs négatives et les horodatages dans le futur ne sont pas admis. La limite est de 2 000 relevés par
  requête et d’environ 120 requêtes par heure.
- Si vous renvoyez un relevé avec le même horodatage, la nouvelle valeur remplace la précédente. Vous pouvez
  donc réessayer sans créer de doublon.
- Si un relevé n’est pas valide, openZEV le rejette en indiquant sa position et le motif du rejet. Les autres
  relevés valides de la requête sont tout de même enregistrés.

### Exemple avec Home Assistant

Configurez un `utility_meter` par grandeur avec le cycle `quarter-hourly`. Dans cet exemple, l’automatisation
envoie les valeurs du quart d’heure écoulé 30 secondes après sa fin. Remplacez les identifiants d’entité
donnés en exemple par ceux de vos capteurs.

```yaml
rest_command:
  openzev_push:
    url: "https://your-openzev.example.com/api/v1/metering/supplementary/ingest/"
    method: POST
    headers:
      Authorization: "Bearer ozs_abcd1234_yourtoken"
      Content-Type: "application/json"
    payload: >
      {"readings": [{
        "timestamp": "{{ timestamp }}",
        "consumption_kwh": {{ consumption }}, "production_kwh": {{ production }},
        "import_kwh": {{ import_kwh }}, "export_kwh": {{ export }}
      }]}

automation:
  - alias: Send energy data to openZEV
    trigger:
      - platform: time_pattern
        minutes: "/15"
        seconds: 30
    action:
      - service: rest_command.openzev_push
        data:
          timestamp: >
            {{ (now().replace(second=0, microsecond=0, minute=(now().minute // 15) * 15) - timedelta(minutes=15)).isoformat() }}
          consumption: "{{ state_attr('sensor.house_consumption_quarter_hour', 'last_period') | float(0) }}"
          production: "{{ state_attr('sensor.pv_production_quarter_hour', 'last_period') | float(0) }}"
          import_kwh: "{{ state_attr('sensor.grid_import_quarter_hour', 'last_period') | float(0) }}"
          export: "{{ state_attr('sensor.grid_export_quarter_hour', 'last_period') | float(0) }}"
```

### Importer un fichier CSV

Pour une importation unique ou pour compléter des relevés manquants, choisissez **Importer un CSV** sur la
source. Utilisez les colonnes suivantes.

```text
timestamp,consumption_kwh,production_kwh,import_kwh,export_kwh
2026-07-01T10:00:00+02:00,0.42,1.31,0.05,0.94
```

Les points-virgules et les virgules décimales sont acceptés, notamment dans les fichiers exportés depuis Excel
avec les paramètres régionaux suisses. Choisissez d’abord **Vérifier le fichier** pour repérer les problèmes
ligne par ligne sans importer les données. **Importer** enregistre les données uniquement si **toutes les
lignes** sont valides.

## Envoyer la puissance en direct par requête

Une source en direct envoie la **puissance actuelle** au lieu de l’énergie en kWh par quart d’heure. Choisissez
**En direct (maintenant)** puis **Système propre / fichier**. Comme pour l’historique, le jeton push ne
s’affiche qu’une fois. Transmettez une valeur toutes les 10 secondes. Le serveur accepte au maximum une
valeur toutes les 5 secondes. Si vous envoyez des valeurs plus souvent, le serveur répond par le code HTTP
`429`. L’en-tête `Retry-After` indique le délai à respecter.

```bash
curl -X POST "https://your-openzev.example.com/api/v1/metering/live/ingest/" \
  -H "Authorization: Bearer ozs_abcd1234_yourtoken" \
  -H "Content-Type: application/json" \
  -d '{"meter_power_w": -3120.5}'
```

- **`meter_power_w`** (obligatoire) indique la **puissance au compteur en watts, avec le même signe que sur le
  compteur**. Elle est positive lorsque vous prélevez de l’énergie sur le réseau ou dans le RCP et **négative
  lorsque vous injectez de l’énergie**. Une installation de production transmet donc une valeur négative, un
  appartement une valeur positive et un ménage avec installation photovoltaïque derrière le compteur le solde
  des deux. Pour le **point de raccordement au réseau**, indiquez la puissance nette à cet endroit. Elle est
  positive lorsque le RCP dans son ensemble prélève de l’énergie sur le réseau.
- `timestamp` (facultatif, avec décalage par rapport à UTC) indique l’instant de la mesure. Si vous l’omettez,
  openZEV utilise l’heure de réception sur le serveur. Une mesure de plus de 60 secondes est refusée. Après 60
  secondes sans mise à jour, la valeur apparaît comme manquante.
- `production_w` et `consumption_w` (facultatifs, positifs ou nuls) indiquent les puissances brutes de votre
  installation pour la vue *Votre propre système*. Les chiffres du RCP reposent uniquement sur `meter_power_w`.
- openZEV conserve brièvement ces valeurs pour tracer la courbe du jour. Elles **ne font pas partie de
  l’historique** et ne servent jamais à la facturation.

### Envoyer la puissance depuis Home Assistant

Utilisez le capteur qui indique la puissance au compteur en watts, avec une valeur positive pour le prélèvement
et négative pour l’injection. Remplacez le nom donné en exemple par celui de votre capteur. Quand le capteur
est indisponible, la condition empêche l’envoi de la mesure. Une valeur manquante reste ainsi une lacune au
lieu d’apparaître comme un zéro.

```yaml
rest_command:
  openzev_live:
    url: "https://your-openzev.example.com/api/v1/metering/live/ingest/"
    method: POST
    headers:
      Authorization: "Bearer ozs_abcd1234_yourtoken"
      Content-Type: "application/json"
    payload: '{"meter_power_w": {{ power }}}'

automation:
  - alias: Send live power to openZEV
    trigger:
      - platform: time_pattern
        seconds: "/10"
    condition:
      - condition: template
        value_template: "{{ states('sensor.grid_power') | is_number }}"
    action:
      - service: rest_command.openzev_live
        data:
          power: "{{ states('sensor.grid_power') | float }}"
```

### Envoyer la puissance par script depuis un Shelly (Gen2 ou version ultérieure)

Sur un Shelly Pro 3EM, ouvrez **Scripts**, créez un script et collez le code ci-dessous. Activez l’exécution
au démarrage (*Run on startup*). Le script lit la puissance active totale au compteur toutes les 10 secondes.
La valeur est positive pour le prélèvement et négative pour l’injection.

```javascript
let URL = "https://your-openzev.example.com/api/v1/metering/live/ingest/";
let TOKEN = "ozs_abcd1234_yourtoken";

Timer.set(10000, true, function () {
  let em = Shelly.getComponentStatus("em:0");
  if (!em || typeof em.total_act_power !== "number") {
    return; // Aucune donnée à transmettre. Ne pas envoyer de zéro.
  }
  Shelly.call("HTTP.Request", {
    method: "POST",
    url: URL,
    headers: { "Authorization": "Bearer " + TOKEN, "Content-Type": "application/json" },
    body: JSON.stringify({ meter_power_w: em.total_act_power }),
    timeout: 5,
  });
});
```

D’autres appareils indiquent la même valeur sous un autre nom. Un Shelly EM Gen3 ou Pro EM utilise `em1:0` et
`act_power`, un Plug ou Pro 1PM utilise `switch:0` et `apower` (consommateur, valeur toujours positive ou
nulle). Vérifiez le signe. Lorsque seule l’installation de production fonctionne, la valeur doit être négative.
Si le signe est inversé, envoyez `-em.total_act_power`. L’appareil Shelly nécessite une connexion `https` avec
un certificat public, comme celle fournie par openZEV.

## Lire les données pour vos automatisations

Pour enclencher un appareil en fonction de la puissance excédentaire, consultez vos propres données en direct
avec votre [clé API personnelle](16-api-keys.md). Une clé en **lecture seule** suffit.

```bash
curl -H "Authorization: Api-Key ozv_3f9a1c04b7e2_kR8vN2pQ..." \
     https://your-openzev.example.com/api/v1/metering/live/me/
```

```json
{"zevs": [{
  "zev_id": "…", "zev_name": "ZEV Sonnenhof", "tier": "exact", "as_of": "2026-11-03T11:02:10Z",
  "production_w": 8000.0, "surplus_w": 3000.0, "local_share_pct": 100.0,
  "own_consumption_w": 1200.0, "own_local_w": 1200.0,
  "forecast_next_peak": {"from": "2026-11-03T10:00:00Z", "to": "2026-11-03T14:00:00Z", "peak_w": 7900.0}
}]}
```

La réponse contient une entrée par RCP auquel vous participez.
Les champs `surplus_w`, `local_share_pct` et `own_local_w` valent `null` sauf si `tier` vaut `exact`. Si `tier`
vaut `none`, `production_w` vaut aussi `null`. **Vérifiez la valeur de `tier`** pour éviter de confondre une
valeur manquante et un zéro. Le champ `forecast_next_peak` indique la plage horaire du prochain pic de
production prévu. Il vaut `null` en l’absence de prévision. Chaque clé permet d’effectuer 720 requêtes par
heure. Une requête toutes les 30 secondes suffit largement.

### Lire le surplus dans Home Assistant

L’exemple Home Assistant lit la première entrée (`zevs[0]`). Si vous participez à plusieurs RCP, vérifiez
qu’elle correspond au RCP voulu.

```yaml
rest:
  - resource: https://your-openzev.example.com/api/v1/metering/live/me/
    scan_interval: 30
    headers:
      Authorization: "Api-Key ozv_3f9a1c04b7e2_kR8vN2pQ..."
    sensor:
      - name: openZEV surplus
        unique_id: openzev_surplus
        value_template: "{{ value_json.zevs[0].surplus_w }}"
        unit_of_measurement: W
        device_class: power
        json_attributes_path: "$.zevs[0]"
        json_attributes: [tier, local_share_pct, production_w, own_local_w, forecast_next_peak, as_of]
```

Tant que le surplus n’est pas connu avec précision, le capteur renvoie `unknown`. Pour démarrer automatiquement
le lave-linge ou lancer la recharge de la voiture, utilisez un déclencheur `numeric_state` sur ce capteur, par
exemple lorsque le surplus dépasse 2 000 W pendant deux minutes. Vérifiez aussi que
`state_attr('sensor.openzev_surplus', 'tier') == 'exact'`. Dans n8n, utilisez un nœud HTTP Request avec le même
en-tête. Les gestionnaires et les personnes ayant un accès en lecture seule peuvent aussi interroger un
[assistant IA](19-ai-assistants.md) avec l’outil `live_energy`.

## Données affichées

### Mon système énergétique

Dans la barre latérale, ouvrez **Mon système énergétique** pour consulter les données de vos appareils. Pour
les gestionnaires et les personnes disposant d’un accès en lecture seule, la page s’appelle **Énergie en
direct**. Elle présente l’ensemble de la communauté et permet de choisir le participant dont vous souhaitez
consulter l’installation. Le tableau de bord (**Bilan énergétique** pour les gestionnaires) conserve les
valeurs officielles du gestionnaire de réseau. Un lien permet d’ouvrir la page des données de vos appareils
pour la même période.

La rubrique **En ce moment**, en haut de la page, affiche la production et la consommation de la communauté
mesurées en direct par vos appareils. Ces données ne servent jamais à la facturation. Si vous avez connecté une
source en direct, vous voyez d’abord votre consommation et votre production, avec la part locale, les
prélèvements sur le réseau et l’injection. Viennent ensuite les indicateurs **Production du RCP**,
**Consommation du RCP**, **Disponible maintenant** et **Part locale**. Sur petit écran, les cartes se
répartissent sur plusieurs lignes. Si la consommation du RCP est inconnue, l’icône d’information précise que
les données des autres participants manquent. Aucune valeur n’est estimée. Si votre source cesse de transmettre
des données, suivez le lien **Mes points de mesure** dans l’avertissement sous **En ce moment** pour vérifier
la connexion. Si aucune source de données en direct n’est connectée, les gestionnaires et les participants
voient un bouton pour en connecter une. Les personnes ayant accès en lecture seule sont invitées à s’adresser
au gestionnaire du RCP.

Les gestionnaires et les personnes disposant d’un accès en lecture seule voient aussi les **Valeurs en direct
par point de mesure**. Ce tableau reste déployé et indique la puissance, le temps écoulé depuis la mesure et
l’état de chaque point. Sur un téléphone, chaque point a sa propre carte. La puissance est accompagnée d’une
indication du sens (*Production : 6.2 kW*, *2.0 kW vers le réseau*) au lieu du signe négatif du compteur. Pour un point
de la communauté sans source, le tableau propose **Connecter**. Pour un point individuel, il indique que la
connexion incombe au participant.

Les onglets **Aujourd’hui**, **Demain** (si une prévision est disponible), **7 jours** et **Période** (avec le
sélecteur de période de facturation habituel) se trouvent en dessous. Si vous participez au RCP sans
installation derrière votre compteur, vous ne disposez pas d’un historique et seul **Aujourd’hui** apparaît.
Les gestionnaires et les personnes en lecture seule choisissent un participant au-dessus des onglets. Si vous
gérez le RCP et y participez avec une source connectée ou un compteur en direct, votre installation est
présélectionnée. En l’absence de sélection, les onglets **7 jours** et **Période** vous invitent à choisir un
participant. Si la communauté n’a aucune source d’historique, de données en direct ou de prévisions, les
indications de connexion remplacent les onglets et le sélecteur. Lorsque vous consultez l’installation d’une
autre personne, le graphique et les notes se réfèrent à cette personne.

**Aujourd’hui** présente une courbe par grandeur, à savoir votre consommation et, si vous avez
une installation photovoltaïque, votre production. Le trait est plein pour l’**historique** jusqu’à la dernière
synchronisation, puis pointillé pour les valeurs **en direct**. Un repère indique la transition. En l’absence
de données, la courbe s’interrompt sans estimation. Les totaux du RCP proviennent uniquement des données en
direct. Si une prévision est disponible, la production attendue apparaît sous forme de barres horaires, comme
sous **Demain**. Le pic de production prévu pour la journée est indiqué au-dessus du graphique. Si vos valeurs
sont très inférieures à celles du RCP, votre courbe utilise un axe distinct à droite, indiqué dans la légende.
**7 jours** et **Période** présentent la carte décrite ci-dessous. Sur petit écran, certaines dates du
graphique sur sept jours sont masquées pour faciliter la lecture.

Une fois la source connectée, la carte **Votre propre système** présente la production, la consommation,
l’autoconsommation, les prélèvements sur le réseau, l’injection, les taux **d’autarcie** et
**d’autoconsommation** ainsi qu’un graphique. La carte précise toujours la période couverte et signale que les
chiffres **proviennent de votre propre installation** et non du compteur.

- **Autarcie** — part de votre consommation qui ne provient pas du réseau. Le taux est égal à 1 moins le
  rapport entre le prélèvement sur le réseau et la consommation totale.
- **Autoconsommation** — part de votre production que vous avez consommée directement.

Les deux taux sont calculés exclusivement à partir des données de votre installation. Le numérateur et le
dénominateur sont ainsi mesurés de la même manière. Les valeurs du compteur servent uniquement au *contrôle*.

Dans le **Profil de consommation journalier moyen (24 h)**, sous les cartes, la courbe en pointillés
**Consommation (système propre)** indique la consommation horaire moyenne de votre installation. Les barres
correspondent aux valeurs du compteur. Une note sous le graphique précise l’origine des données de la courbe.
Comme les taux, la courbe n’apparaît que si la période comporte suffisamment de données.

La mention **Comptage du surplus** explique pourquoi les taux ne peuvent pas être affichés sans source
connectée. Si vous en avez connecté une, elle rappelle que le compteur ne mesure que le surplus et le
prélèvement sur le réseau. La consommation, la production et les taux proviennent de votre installation.

### Tirets en cas de données manquantes

Par défaut, openZEV affiche les taux dès qu’au moins **95 %** des relevés attendus par quart d’heure sont
disponibles. Seuls les intervalles couverts par la source pendant lesquels le compteur vous était
personnellement affecté entrent dans le calcul. En dessous du seuil, un tiret **—** apparaît avec une
explication. Les totaux d’énergie restent visibles.

### Rapports et décomptes de la communauté

- Dans le **Bilan énergétique**, le gestionnaire voit le même taux d’autarcie dans le tableau des participants,
  avec une icône d’information. Les colonnes **Consommation** et **Production/Injection** indiquent les valeurs
  mesurées au compteur. Si les données sont suffisantes, la valeur de l’installation du participant apparaît en
  dessous (**Système propre : x kWh**), avec une icône d’information. La barre indique la répartition de la
  consommation mesurée au compteur. Le pourcentage calculé à partir des données de l’installation peut donc
  différer de la part du RCP affichée dans la barre. Sélectionnez un participant pour afficher la courbe de son
  installation dans le profil sur 24 heures. Un lien mène à la fiche complète sous **Énergie en direct** (**Mon
  système énergétique** pour un participant). Si vous gérez le RCP et en êtes aussi membre, la mention **Vous**
  identifie votre ligne. Cliquez à nouveau sur la ligne sélectionnée pour la désélectionner.
- Le **rapport annuel** indique le taux d’autarcie de chaque participant.
- Le **décompte annuel** au format PDF indique votre taux d’autarcie pour chaque mois où les données sont
  suffisantes. Un tiret **—** apparaît pour les autres mois. Une note précise que les données proviennent de
  votre propre installation.
- Les [outils des assistants IA](19-ai-assistants.md) indiquent le taux d’autarcie dans
  `gross_self_sufficiency_pct` et le taux d’autoconsommation dans `gross_self_consumption_pct`.

## Prévisions de production

Pour aujourd’hui et demain, openZEV estime à quelle heure la production sera maximale. Les heures sont indiquées
en heure suisse. Un pic de production ne garantit pas un excédent. Les prévisions n’ont aucun effet sur la
facturation.

Configurez les trois éléments suivants.

1. **Pans de toit** de l’installation. Saisissez la puissance crête (kWc), l’inclinaison et l’orientation. Dans la
   liste des points de mesure, ouvrez le menu du point de production puis choisissez **Pans de toit**. Pour une
   installation orientée est et ouest, saisissez deux pans. L’orientation vaut 0 pour le sud, 90 pour l’ouest,
   -90 pour l’est et 180 pour le nord. Utilisez le crayon pour modifier un pan ou la corbeille pour le
   supprimer. Toute suppression exige une confirmation.
2. **Emplacement du bâtiment.** Saisissez la latitude et la longitude dans les paramètres du bâtiment ou
   choisissez **Localiser depuis l’adresse** pour lancer une
   [recherche externe](14-admin-console.md#confidentialité). Si l’emplacement manque, la fenêtre des pans de
   toit propose un lien vers le bâtiment.
3. **Source des prévisions** du point de mesure de production. Avec **Connecter la prévision**, vous pouvez
   utiliser [forecast.solar](https://forecast.solar/pricing) gratuitement, sans inscription. Seuls l’emplacement
   arrondi à environ un kilomètre et les caractéristiques des pans de toit (puissance crête, inclinaison et
   orientation) sont transmis. Si l’installation est déjà connectée à Solar Manager, vous pouvez utiliser ses
   prévisions à la place (**Utiliser aussi la prévision Solar Manager**).

Les gestionnaires connectent les prévisions des installations exploitées par le RCP. Pour un compteur
personnel, le participant connecte les prévisions et le gestionnaire saisit les pans de toit et l’emplacement.
Une fois la connexion établie, openZEV récupère les prévisions chaque heure. L’onglet **Demain** apparaît dès
qu’une prévision est disponible pour le lendemain.

## Concordance avec les relevés du compteur

![État de la source et comparaison avec le compteur](../screenshots/24-energy-data-status.png)

Après chaque synchronisation, openZEV compare les valeurs d’injection et de prélèvement de votre installation
aux relevés du gestionnaire de réseau pour les derniers jours communs aux deux sources. Cette comparaison ne
modifie aucune donnée. Les relevés du gestionnaire de réseau font toujours foi. Le résultat apparaît sur la
fiche de la source.

- **Concorde avec le compteur** — les écarts de prélèvement et d’injection ne dépassent pas le seuil fixé
  (10 % par défaut) et aucun décalage n’est détecté.
- **Diffère du compteur** — au moins un écart dépasse le seuil ou les horodatages semblent décalés. Vérifiez
  notamment si votre système a envoyé des Wh à la place des kWh.
- **Les horodatages semblent décalés** — les relevés de votre installation concordent mieux avec ceux du
  compteur si on les décale de 15 ou 30 minutes dans un sens ou dans l’autre. Vous avez probablement confondu
  le début et la fin de l’intervalle.
- **Insuffisant pour comparer** — les deux sources ont moins de deux jours de relevés en commun, par exemple
  parce que les données du compteur n’ont pas encore été importées.

## Ouvrir une source

Sous **Mes points de mesure**, sélectionnez une source sur la carte du compteur ou choisissez **Ouvrir** dans
**Mes connexions** (dès deux connexions). Les détails s’affichent **à côté des cartes**. Sur petit écran, ils
les remplacent jusqu’à ce que vous les fermiez avec **Fermer** (×) ou le bouton **Retour** du navigateur. La carte
sélectionnée est mise en évidence. L’adresse de la page conserve votre choix après actualisation ou partage du
lien. Chaque fonction de la source (historique, données en direct, prévisions) a sa propre rubrique. L’action
principale est **Synchroniser maintenant** ou, si la clé ne fonctionne plus, **Reconnecter**. Le menu **⋯**
permet de tester la connexion, de remplacer la clé, de créer un jeton push, d’activer ou de désactiver un type
de données, de déconnecter la source, de supprimer ses données ou de retirer la source. La rubrique **Détails
techniques** affiche, selon la source, l’ID Solar Manager ou le préfixe du jeton push et les adresses
d’envoi des données. Seuls les problèmes,
par exemple une interruption de la transmission, sont signalés en couleur. Si vous fermez le volet sans avoir
enregistré une nouvelle clé Solar Manager, une confirmation vous est demandée. Après la connexion d’une source, son volet s’ouvre
automatiquement.

## Sources de la communauté pour les gestionnaires

La liste des points de mesure n’affiche pas les sources de données énergétiques. Pour les gérer, ouvrez
**Paramètres → Données énergétiques**. Cet onglet apparaît si la fonction est activée. Il répertorie les
sources de la communauté en commençant par le point de raccordement au réseau. Pour chaque source, la liste
indique le titulaire et les données fournies. Si une source ne transmet plus de valeurs ou rencontre une erreur,
le problème apparaît en rouge. Une source qui fonctionne normalement n’est pas mise en évidence. Sélectionnez
une source pour afficher ses détails à côté de la liste.

Tant qu’aucune source n’est connectée, l’onglet présente une explication et le bouton **Connecter une source**.
Dès que la première source est connectée, le texte d’introduction et le bouton de la barre d’outils
apparaissent. Dans les deux cas, une indication précise que les participants connectent leurs propres sources
sous **Mes points de mesure**. Si vous êtes vous-même titulaire d’un compteur et avez accès à cette page, son
nom sert de lien.

Si la fonction est désactivée, la page des paramètres comporte six onglets. L’onglet **Données énergétiques**
est masqué. Seul un administrateur de la plateforme peut activer `supplementary_energy_data_enabled` sous
**Plateforme → Paramètres → Fonctionnalités**.

- **Sources de votre communauté.** Choisissez **Connecter une source**. Sous *Quelles données voulez-vous
  afficher ?*, sélectionnez le raccordement au réseau ou un point de mesure sans titulaire personnel (parties
  communes, compteur de réserve, etc.). openZEV indique alors les données que vous pouvez encore connecter, par
  exemple les données en direct ou les prévisions d’une installation de production. Vous disposez des mêmes
  actions que le participant pour sa propre source.
- **Source d’un participant.** Vous pouvez consulter son état, la **désactiver** ou la **réactiver**,
  **supprimer les données** ou **retirer la source**. Vous ne pouvez ni tester la connexion, ni remplacer la
  clé, ni créer un nouveau jeton push. Les gestionnaires peuvent aussi déconnecter la source via l’API.
  Cette opération efface la clé ou le jeton enregistré et conserve les relevés. Si vous êtes vous-même
  titulaire du compteur, la fiche vous renvoie à **Mes points de mesure**.
- **Accès en lecture seule.** Vous pouvez consulter la liste et l’état des sources. Aucune action n’est
  disponible.

## Déconnecter une source, effacer ses données ou la supprimer

| Action | Arrêt de la collecte | Suppression des données | Maintien de la connexion |
|---|---|---|---|
| **Déconnecter** | oui | non (les données restent utilisées pour les statistiques) | non (la clé et le jeton sont supprimés) |
| **Supprimer les données** | non | oui, tous les relevés | oui |
| **Retirer la source** | oui | oui, tous les relevés | non |

Chaque opération nécessite une confirmation. Si plusieurs actions sont possibles, vous les trouverez dans la
dernière section du menu **⋯** de la fiche de la source. Si seule l’action **Retirer la source** est
disponible, elle a son propre bouton.

Tant qu’une source est associée à un participant, vous ne pouvez pas supprimer sa fiche. Si vous
[effacez ses coordonnées après son départ](03-participant-management.md#effacer-les-coordonnées-après-le-départ),
ses sources sont déconnectées et ses relevés conservés. Vous ne pourrez plus reconnecter ces sources ni créer
de nouveau jeton push. Les gestionnaires pourront encore supprimer les données ou retirer une source
séparément. Le compteur et son ancienne affectation restent enregistrés.

## Dépannage

**Le bouton Connecter n’apparaît pas sur mon point de mesure.** Vérifiez que la fonction est activée et que le
compteur vous est affecté personnellement. Une part d’un compteur communautaire ne suffit pas. Ces conditions
suffisent pour les **données en direct**. Pour l’**historique** (production et autarcie), demandez en plus à un
gestionnaire du RCP d’activer *Production derrière le compteur (comptage du surplus)*. Cette indication figure aussi sous les
compteurs dans **Mes points de mesure**. Pour un compteur sans titulaire personnel, un gestionnaire doit
établir la connexion sous **Paramètres → Données énergétiques**.

**Solar Manager refuse la connexion.** Vérifiez votre clé API et l’ID Solar Manager de votre installation.
Veillez à saisir cet ID et non votre nom de connexion.

**Solar Manager indique « Aucune donnée » en direct.** La collecte commence uniquement à l’ouverture de la page
des données en direct. Ouvrez-la et attendez 30 secondes. Si le message **Reconnexion nécessaire** apparaît, la
clé ne fonctionne plus pour l’historique ni pour les données en direct. Choisissez **Reconnecter** et saisissez
une nouvelle clé. **Tester la connexion** relève la puissance instantanée pour vérifier la connexion.

**Le point de terminaison des données en direct renvoie `429`.** Vous envoyez plus d’une valeur toutes les 5
secondes ou plusieurs scripts utilisent le même jeton. Utilisez un seul script par jeton et envoyez une valeur
toutes les 10 secondes. Une réponse `403` indique que la source est désactivée ou que le compteur ne vous est
plus affecté. Si la réponse `400` indique *Sample is older than 60 seconds.* (mesure datant de plus de
60 secondes), vérifiez l’horloge de l’appareil.

**Le serveur indique que la clé ne peut pas être enregistrée.** L’administrateur de la plateforme n’a pas
configuré la clé de chiffrement des intégrations (`INTEGRATION_ENCRYPTION_KEYS`). L’importation de fichiers et
l’envoi de données restent possibles sans cette clé.

**Un tiret s’affiche à la place du taux.** Vérifiez *Période couverte* sur la source. Si les relevés sont manquants,
utilisez **Synchroniser maintenant** ou **Importer un CSV** pour combler les lacunes.

**Un délai d’attente s’affiche après un clic sur « Synchroniser maintenant ».** Vous pouvez lancer une
synchronisation manuelle toutes les cinq minutes. La synchronisation automatique se poursuit chaque heure.

## Étapes suivantes

- [Points de mesure](04-metering-points.md) — signaler une installation de production derrière le compteur
- [Analyse des données de mesure](06-metering-analysis.md) — les graphiques et la vue de qualité des données
- [Rôles et autorisations](11-roles-and-permissions.md)
