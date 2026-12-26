# Points de mesure

## Définition d’un point de mesure

Un **point de mesure** désigne l’endroit où l’on mesure un flux d’énergie. Il reste distinct du compteur
physique qui fournit les relevés.

- Vous l’affectez à un participant pour une [période de validité](#périodes-de-validité-des-affectations).
  Cette affectation ne crée aucun droit de propriété.
- Il mesure la consommation ou la production d’énergie.
- Il enregistre des relevés à intervalles réguliers, généralement toutes les 15 minutes.
- Ses relevés servent au calcul des factures.

![Page des points de mesure](../screenshots/04-metering-points.png)

Vous pouvez affecter plusieurs points de mesure à un même participant, par exemple un pour la production
photovoltaïque en toiture et un pour la consommation du ménage.

Chaque point de mesure est rattaché au **bâtiment** où il se trouve. Son emplacement précise quelle unité du
bâtiment il dessert. La liste regroupe les points de mesure par [bâtiment](#bâtiments). Si la communauté en
compte plusieurs, un filtre **Bâtiment** apparaît dans la barre d’outils.

Les onglets au-dessus de la liste indiquent le nombre de points de mesure dans chaque catégorie. Choisissez
**Tous**, **Actifs**, **Inactifs**, **À vérifier** ou **Non affectés** (aucun participant affecté aujourd’hui).
Un seul onglet est actif à la fois. Cliquez à nouveau dessus pour afficher tous les points de mesure.

Le nombre affiché en doré dans l’onglet **À vérifier** tient compte des avertissements et des erreurs graves.
Cet onglet regroupe les points de mesure actifs qui n’ont aucun relevé, présentent des lacunes de données
confirmées ou ont des relevés mais **aucune affectation en cours**. Si les informations sur la qualité des
données ou les affectations sont indisponibles, openZEV ne les compte pas comme des problèmes confirmés. Des
messages indiquent si le chargement est en cours ou s’il faut réessayer et vous avertissent que les résultats
peuvent être incomplets.

**Cet onglet sert à contrôler l’inventaire des points de mesure actifs.** Il ne permet pas de savoir si toutes
les conditions sont réunies pour facturer une période donnée. Pour le vérifier, consultez les
[contrôles de facturation par période](09-invoice-management.md#tâches-de-facturation-par-période-dans-la-vue-densemble)
dans la **Vue d’ensemble**.

Dans la colonne **Qualité des données**, un libellé rouge ou orange précise le problème. Cliquez sur le statut
souligné pour en consulter le détail. La colonne **Affectation** indique **Aucune affectation actuelle** si
aucun participant n’est affecté au point de mesure aujourd’hui. Ces indications permettent de repérer les
points comptés sous **À vérifier**. Les identifiants des points de mesure ne sont pas cliquables.

Les onglets vides sont masqués. Vous pouvez rechercher l’identifiant principal ou secondaire d’un point de mesure,
un emplacement, un bâtiment ou un participant. Combinez les mots dans l’ordre de votre choix, même sans accents.
Par exemple, saisissez le nom d’un bâtiment et une partie de l’ID d’un point de mesure. Si la communauté utilise
plusieurs types de compteurs, une deuxième rangée d’onglets permet de filtrer la liste par type.

Si les filtres masquent tous les résultats, choisissez **Afficher les points de mesure correspondants** pour
conserver la recherche et supprimer les autres filtres. **Réinitialiser les filtres** efface aussi la
recherche. Dans les deux cas, l’ordre de tri est conservé.

Dans le menu **Trier**, choisissez **ID du point de mesure** (par défaut), **Affectation**, **Emplacement** ou **Dernier
relevé**. Ce dernier tri place en tête les points de mesure sans relevé, puis les autres en commençant par le
relevé le plus ancien. Vous pouvez inverser chaque ordre de tri. Même sur un téléphone, vous pouvez aussi
sélectionner **Point de mesure**, **Affectation** ou **Dernier relevé** en haut de la liste. La flèche apparaît
au premier clic et indique un tri croissant. Cliquez à nouveau pour inverser l’ordre. Le tri s’applique à
chaque bâtiment séparément. Si un groupe ne contient qu’un point de mesure, les en-têtes ne sont pas
cliquables. L’adresse de la page conserve le tri et les filtres. Un favori ou un lien partagé ouvre donc la
même vue.

Si l’actualisation échoue, la dernière liste chargée et tout formulaire ouvert restent disponibles.
Utilisez **Réessayer** dans l’avertissement pour actualiser la liste.

Les points de mesure inactifs apparaissent en gris avec la mention **Inactif**. Les actions restent
disponibles.

![Point de mesure inactif](../screenshots/04c-metering-point-inactive.png)

## Actions groupées sur les points de mesure

Les gestionnaires et les administrateurs peuvent modifier plusieurs points de mesure à la fois et exporter
l’inventaire de la communauté sélectionnée. Dans une communauté désactivée, seuls les administrateurs peuvent
le faire.

1. Filtrez la liste, ouvrez le menu **…** à côté de **Nouveau point de mesure** et choisissez **Sélectionner**
   pour afficher les cases à cocher. Cochez la case à côté de l’ID ou cliquez sur la ligne. **Sélectionner tous
   les points visibles** s’applique à tous les bâtiments affichés. Un tiret indique que seule une partie des
   points visibles est sélectionnée. Si vous masquez une ligne, elle sort de la sélection. **Annuler** ou la
   touche Échap efface la sélection et masque les cases.
2. Choisissez **Activer** ou **Désactiver**. Vérifiez le nombre et confirmez. Les points de mesure déjà dans l’état
   demandé sont ignorés.
3. Si certaines mises à jour échouent, consultez les motifs indiqués à côté des identifiants concernés. Les
   modifications qui ont abouti sont enregistrées. Les points dont la mise à jour a échoué et qui sont toujours
   visibles restent sélectionnés pour une nouvelle tentative.

Les points de mesure inactifs sont exclus des données en direct et des prévisions de production. Les affectations et
la facturation restent inchangées. Pour arrêter la facturation,
[mettez fin à l’affectation](#mettre-un-compteur-hors-service).

Dans le même menu **…**, choisissez **Exporter en CSV** pour télécharger la liste de tous les points de mesure visibles
dans l’ordre affiché, quelle que soit votre sélection. Le fichier contient l’ID, le type, le statut,
l’emplacement, le titulaire actuel, les dates d’affectation et le mode de répartition. Si le chargement des
données échoue, cliquez sur **Réessayer**.

Si Excel affiche toutes les données dans une seule colonne, utilisez **Données → À partir d’un fichier
texte/CSV**. Choisissez l’encodage UTF-8 et la virgule comme séparateur. Conservez le format texte pour les
champs de texte. Si vous enregistrez le CSV et le rouvrez, vous risquez de perdre la protection contre
l’interprétation du contenu comme formule par le tableur.

## Types de points de mesure

openZEV prend en charge trois types de points de mesure :

| Type | Objet | Utilisation |
| --- | --- | --- |
| **Consommation** | Mesure l’énergie fournie par le réseau ou la communauté | Ménages, bureaux |
| **Production** | Mesure l’énergie injectée dans le réseau ou fournie à la communauté | Installations photovoltaïques |
| **Bidirectionnel** | Mesure la consommation et la production | Ménage avec sa propre installation photovoltaïque et un seul compteur |

## Bâtiments

Chaque point de mesure appartient à un **bâtiment** défini par un nom, une adresse et, le cas échéant, un
identificateur fédéral de bâtiment (**EGID**). Enregistrez l’adresse où se trouvent les compteurs, même si le
participant reçoit sa facture à une autre adresse. openZEV conserve les deux adresses. Vous gérez les bâtiments
sur cette page.

- Un nouveau RCP comprend au départ un bâtiment. Si le numéro postal de l’émetteur correspond à celui du
  raccordement, openZEV reprend son adresse. Tant qu’il n’existe qu’un bâtiment, le formulaire du compteur ne
  demande pas de le choisir.
- Cliquez sur **Ajouter un bâtiment** à côté de **Nouveau point de mesure**. Vous pouvez reprendre l’adresse
  d’un participant ou d’un autre contact. Les propriétaires fonciers associés au bâtiment (voir
  [Personnes et accès](02-zev-setup.md#onglet-personnes-et-accès)) figurent dans son en-tête.
- Les points de mesure sont **regroupés par bâtiment**. Les bâtiments sont classés par nom et chacun figure dans
  un encadré distinct, même si la communauté n’en compte qu’un. L’en-tête indique l’adresse, l’EGID, les propriétaires
  fonciers et le nombre de points de mesure. Il commence par le crayon **Modifier le bâtiment**, suivi de
  **Ajouter un point de mesure** (le bâtiment est présélectionné). Si le bâtiment est vide, la mention « Pas
  encore de point de mesure dans ce bâtiment. » apparaît. La recherche et les autres filtres s’appliquent au
  sein de chaque groupe. Le filtre **Bâtiment** limite l’affichage à un seul groupe.
- Pour supprimer un bâtiment, déplacez ou supprimez d’abord tous ses compteurs. La corbeille **Supprimer le
  bâtiment** apparaît alors dans l’en-tête. Les propriétaires fonciers qui lui étaient associés restent
  enregistrés, sans indication de bâtiment.

> **Vérifiez les bâtiments des communautés existantes.** Lors de l’introduction de cette fonction, openZEV a automatiquement regroupé tous les points de mesure d’un RCP dans un bâtiment. Pour les RCPv, il a créé un bâtiment par adresse distincte et y a rattaché les points de mesure des participants concernés. Les compteurs sans titulaire identifiable ont été rattachés au bâtiment de l’émetteur. Ces regroupements reposent sur les **adresses de facturation**, qui ne correspondent pas toujours au lieu de mesure (propriétaire d’un appartement vacant, résidence secondaire). Vérifiez les groupes, déplacez au besoin les points de mesure et supprimez les bâtiments vides.

## Créer un point de mesure

En tant que **gestionnaire**, créez les points de mesure de la communauté sélectionnée sous **Points de
mesure**. Si la communauté est désactivée, vous disposez uniquement d’un accès en lecture. Les administrateurs
peuvent toujours effectuer des modifications. Si la liste des communautés ne se charge pas, sélectionnez **Réessayer** avant de
travailler sur les compteurs.

1. Cliquez sur **Nouveau point de mesure** ou, si la page ne contient encore ni bâtiment ni point de mesure,
   sur **Créer un point de mesure**.
2. Saisissez les informations suivantes :
   - **ID du point de mesure** — identifiant unique obligatoire qui permet de rattacher les relevés importés
     au point de mesure. Reprenez l’identifiant utilisé par la source de données. Pour les données SDAT-CH,
     reprenez la désignation du point de mesure transmise par le gestionnaire de réseau.
   - **ID secondaire du point de mesure** — deuxième identifiant facultatif. Dans les données SDAT-CH,
     un même compteur peut avoir deux identifiants, l’un pour le soutirage et l’autre pour l’injection. Laissez ce
     champ vide si le compteur n’a qu’un identifiant ou pour effacer un identifiant secondaire. Les fichiers
     SDAT-CH peuvent utiliser l’un ou l’autre. Pour les fichiers CSV, utilisez l’identifiant principal.
   - **Type de compteur** — **Consommation**, **Production** ou **Bidirectionnel**.
   - **Actif** — statut dans l’inventaire. La case est cochée par défaut.
   - **Bâtiment** — ce champ apparaît uniquement si la communauté compte plusieurs [bâtiments](#bâtiments).
     Sinon, openZEV rattache automatiquement le compteur au seul bâtiment disponible.
   - **Unité dans le bâtiment** — indication facultative, par exemple « appartement 3 », « parties communes »
     ou « installation photovoltaïque en toiture ».
   - **Production derrière le compteur** — uniquement pour les compteurs de type **Bidirectionnel** ou
     **Production**. Voir [Production derrière le compteur](#production-derrière-le-compteur).

3. Cliquez sur **Créer le point de mesure**.

4. Pour que les relevés entrent dans la facturation, cliquez sur **Affecter un participant** sur la ligne du
   point de mesure et définissez la
   [période de validité de l’affectation](#périodes-de-validité-des-affectations).

Chaque identifiant de point de mesure, principal ou secondaire, doit être unique dans toute l’instance, toutes
communautés confondues. openZEV refuse les doublons à la création et à la modification d’un point de mesure, y
compris dans l’assistant de configuration. Si une importation SDAT signale un identifiant ambigu dans
d’anciennes données, demandez à un administrateur de résoudre le conflit avant de relancer l’importation.

> **Conseil.** Pour ne plus facturer les relevés d’un compteur, [mettez fin à son affectation](#mettre-un-compteur-hors-service). La désactivation du compteur ne change rien à la facturation.

## Production derrière le compteur

Dans un RCPv, l’installation photovoltaïque d’un producteur se trouve généralement **derrière** le compteur
bidirectionnel de son raccordement au réseau. Ce compteur ne mesure que les échanges avec le réseau. Le ménage
**injecte le surplus** une fois ses besoins couverts et **prélève le solde** lorsque sa production ne suffit
pas. Ce **comptage du surplus**, aussi appelé mesure de l’excédent (*Überschussmessung*), se distingue de la
**mesure de la production brute**, qui nécessite un compteur de production distinct et porte sur la totalité de
la production photovoltaïque.

L’électricité solaire consommée directement par le ménage ne passe pas par le compteur du raccordement. Elle ne
figure donc ni dans la production ni dans l’autoconsommation affichées par openZEV. Cela ne change rien à la
facturation, puisque seule l’énergie qui transite par le raccordement peut être partagée au sein du RCPv. Le
taux d’autarcie du producteur peut toutefois sembler trop bas. Le calcul tient compte de l’énergie tirée de la
production commune, mais exclut l’électricité solaire consommée directement par le ménage.

Si, pour la production, le compteur ne mesure que le surplus injecté, cochez **Production derrière le compteur (comptage
du surplus)** sur le point de mesure de type **Bidirectionnel** ou **Production**. La case est masquée pour le type
**Consommation**, qui ne mesure que les prélèvements. Une fois l’option activée, les changements suivants
s’appliquent.

- Pour le participant auquel ce compteur est affecté personnellement, openZEV cesse d’afficher un taux
  d’autarcie calculé à partir des seuls relevés du compteur. Tant que le participant n’a pas connecté sa propre
  installation, le **Bilan énergétique**, son tableau de bord, le **rapport annuel** et le PDF de son
  **décompte annuel** affichent un tiret **—** avec une brève explication.
- Les totaux en kWh et les taux du RCP **restent inchangés**. La facturation tient compte de l’énergie
  réellement mesurée. Si un compteur du RCP porte cette indication, une remarque explicative accompagne les
  chiffres de l’ensemble du RCP.
- Les listes de points de mesure et les tableaux affichent un badge **Comptage du surplus** à côté de l’ID du
  point de mesure.

Si vous installez par la suite un compteur distinct qui mesure toute la production photovoltaïque, laissez
cette case décochée pour le nouveau compteur.

Pour connaître son taux d’autarcie réel, le participant peut connecter son installation derrière le compteur au
moyen de Solar Manager ou transmettre ses données par envoi direct (requête HTTP POST) ou par fichier. openZEV affiche les valeurs
fournies par l’installation uniquement à des fins statistiques. Elles ne servent jamais à la facturation. Voir
[Vos données énergétiques](20-energy-data.md).

Les connexions ne figurent pas dans la liste des points de mesure. Vous les trouverez dans l’onglet **Données
énergétiques** des paramètres. En tant que gestionnaire, vous pouvez y désactiver ou supprimer une connexion,
ou en effacer les données. Vous n’avez jamais accès à la clé du participant et vous ne la saisissez pas à sa
place.

## Périodes de validité des affectations

Les points de mesure eux-mêmes n’ont pas de champs `valid_from` et `valid_to`. Vous définissez la période de
validité lorsque vous **affectez le point de mesure** à un participant.

- **Début de validité** — premier jour de l’affectation, par exemple 2026-01-01.
- **Fin de validité** — dernier jour de l’affectation. Laissez ce champ vide si la durée est indéterminée.

![Fenêtre d’affectation d’un participant](../screenshots/04b-metering-points-assign.png)

Les dates de l’affectation servent à déterminer :

- quel participant est titulaire du point de mesure à une date donnée,
- si les relevés importés peuvent être attribués à un participant pour la facturation,
- quels jours de la période de facturation sont couverts par l’affectation. Seuls ces jours entrent dans le
  calcul.

Si vous changez de compte ou de communauté, ou si vos droits d’écriture changent, les formulaires de point de
mesure et d’affectation se ferment, même si vous n’avez pas enregistré vos modifications. Si l’actualisation de
la même communauté échoue, votre brouillon reste ouvert. La désactivation de la communauté ferme aussi les
fenêtres de modification des gestionnaires. Si vous avez déjà demandé un enregistrement, changer de communauté
ne l’annule pas. Vérifiez le résultat dans la communauté d’origine.

### Exemples de périodes de validité

**Scénario 1 : nouvelle installation solaire en milieu d’année**

- Compteur installé : 2026-06-15
- Créez une affectation et saisissez 2026-06-15 dans **Début de validité**.
- Laissez **Fin de validité** vide pour une affectation à durée indéterminée.
- La production solaire entre dans la facturation dès le 15 juin.

**Scénario 2 : changement d’identifiant dans les données reçues**

- La source utilise l’ancien identifiant pour la dernière fois le 2026-12-31.
- Créez un point de mesure pour le nouvel identifiant, utilisé dès le 2027-01-01.
- Dans l’ancienne affectation, saisissez 2026-12-31 dans **Fin de validité**.
- Dans la nouvelle affectation, saisissez 2027-01-01 dans **Début de validité**.
- La facturation se poursuit sans interruption ni chevauchement.

Le remplacement d’un compteur physique seul ne nécessite pas un nouveau point de mesure ou une nouvelle
affectation si la source de données continue d’utiliser le même identifiant du point de mesure.

## Points de mesure des parties communes

Un compteur des parties communes (*Allgemeinstrom*) mesure l’électricité consommée collectivement, par exemple
pour l’éclairage de la cage d’escalier, l’ascenseur, la buanderie, la pompe à chaleur ou le raccordement commun
au réseau. Le paramètre **Répartition** de chaque affectation détermine qui paie cette électricité.

| Répartition | Qui paie |
| --- | --- |
| **Personnelle** (par défaut) | Seul le participant auquel le compteur est affecté paie. Ce mode correspond au fonctionnement antérieur à l’introduction de ce paramètre. |
| **Communautaire** | Tous les participants du RCP paient selon leur [pondération](03-participant-management.md#pondération). |

> **Le compteur reste affecté au même participant.** Son titulaire, généralement la régie (*Verwaltung*) ou la personne chargée de la conciergerie, reste responsable du compteur dans l’interface, les contrôles de qualité et le journal d’audit. Le mode **Communautaire** change uniquement **la répartition de la facture**. Le titulaire paie sa part selon sa pondération, comme les autres participants.

Dans la liste des points de mesure, la mention **Communautaire** signale les affectations dont les coûts sont répartis entre les participants.
Voir le compteur des parties communes dans la [capture d’écran ci-dessus](#définition-dun-point-de-mesure).

### Passer à une répartition communautaire

1. Ouvrez **Points de mesure**.
2. Choisissez **⋯ → Modifier l’affectation** sur la ligne du point de mesure.
3. Sous **Répartition**, choisissez **Communautaire**.
4. Cliquez sur **Enregistrer l’affectation**.

Régénérez toutes les factures à l’état de **brouillon** pour les périodes concernées afin de tenir compte de la
modification. Les factures déjà envoyées sont protégées et restent inchangées. Voir
[Gestion des factures](09-invoice-management.md).

### Changer de mode en cours de période

openZEV détermine la répartition **pour chaque relevé**. Si la répartition est **Personnelle** en janvier et
**Communautaire** dès février, le titulaire paie toute la consommation de janvier. Celle de février est répartie entre
les participants. Aucun relevé n’est perdu ni facturé deux fois.

### Éléments à répartir

Pour un compteur en mode **Communautaire**, la répartition selon la pondération s’applique aux éléments suivants.

- L’énergie consommée (énergie solaire locale et énergie prélevée sur le réseau), y compris les taxes et les tarifs en pourcentage
- L’énergie produite, pour un compteur de production ou un compteur bidirectionnel. Les montants crédités sont
  répartis selon les mêmes pondérations que les frais.
- Les frais par point de mesure (voir [Configuration des tarifs](07-tariff-configuration.md))

Sur la facture, la mention **Part communautaire** distingue la part des compteurs communs de la consommation
individuelle.

### Détermination des participants concernés pour chaque jour

Seuls les relevés des jours de participation entrent dans le calcul de la part de chaque personne. Si vous
rejoignez le RCP en cours de période, vous ne payez rien pour l’énergie des parties communes mesurée avant
votre arrivée. Si vous quittez le RCP, votre part s’arrête à la date de votre départ.

Les messages de qualité des données tels que **Aucun relevé** et **Lacunes de données** utilisent un triangle
d’avertissement. Les gestionnaires, les administrateurs et les utilisateurs en lecture seule peuvent
sélectionner un message souligné pour ouvrir **Qualité des données**. Pour les participants, ce message n’est
pas cliquable.

> **Remarque.** La case **Actif** indique le statut du point de mesure dans l’inventaire. Même si vous désactivez un point de mesure personnel ou communautaire, l’énergie et les frais par point de mesure continuent d’être facturés selon les dates de l’affectation. Les relevés antérieurs restent disponibles.

## Informations affichées par point de mesure

Chaque ligne affiche l’ID du point de mesure, le type, l’emplacement et tout ID secondaire. La légende sous la liste
explique les icônes de type et le triangle **À vérifier**. Vous pouvez copier l’ID et les noms des participants
à partir de la ligne.

**Dernier relevé** et **Premier relevé** indiquent la date et l’heure. Un tiret indique qu’aucun relevé n’est
disponible. **Qualité des données** présente le bilan des 30 derniers jours complets (**En ordre**, **Lacunes
de données**, **Données à risque**, **Aucun relevé** ou **Indisponible**) et le nombre total de relevés. Les
administrateurs, les gestionnaires et les personnes disposant d’un accès en lecture seule peuvent sélectionner
le statut pour examiner les données. Choisissez **Graphique** pour suivre l’évolution des mesures.

Les colonnes **Affectation** et **Validité** indiquent le titulaire actuel et la personne qui lui succédera. La
mention **Communautaire** désigne une affectation partagée. Les participants voient les relevés de leurs
compteurs sans les colonnes d’affectation.

S’il n’y a qu’une affectation antérieure, la ligne indique directement le titulaire et les dates. À partir de
deux affectations antérieures, choisissez **Historique** pour consulter la liste des titulaires, du plus récent
au plus ancien. Recherchez un nom ou une année. Par exemple, `2024` permet de retrouver toutes les affectations
qui couvrent au moins une partie de 2024. Sur petit écran, l’historique remplace la liste. Choisissez
**Fermer** ou utilisez le bouton **Retour** du navigateur pour revenir au compteur.

Les gestionnaires et les administrateurs peuvent ajouter une affectation avec **⋯ → Affecter un participant**
ou modifier l’affectation en cours avec **⋯ → Modifier l’affectation**. Une affectation antérieure affichée sur
la ligne dispose de son propre menu **⋯**. Pour les affectations à venir ou les entrées de l’**Historique**,
utilisez le crayon ou la corbeille. L’action **Supprimer l’affectation** vous demande de confirmer le
participant, le compteur et les dates avant la suppression. Lorsqu’un locataire déménage, indiquez une date de
fin pour conserver son historique.

## Gestion des points de mesure

### Modifier un point de mesure

1. Allez à **Points de mesure**
2. Ouvrez **⋯ Plus → Modifier**
3. Mettez à jour son ID, son ID secondaire, son type, son statut, son emplacement ou son indicateur
   [Production derrière le compteur](#production-derrière-le-compteur)
4. Cliquez sur **Enregistrer les modifications**

Si l’ID secondaire correspond à l’ID principal ou secondaire d’un autre point de mesure, un message à côté du champ
indique l’identifiant en conflit et rien n’est enregistré. Videz le champ pour supprimer l’ID secondaire.
Lorsqu’il est défini, l’ID secondaire apparaît sur la ligne du point de mesure et peut être utilisé pour la
recherche au même titre que l’ID principal.

> **Attention.** Modifier un ID change le rattachement des relevés importés au point de mesure. Si la source commence à transmettre un autre identifiant de point de mesure, créez un nouveau point et adaptez les dates des affectations. Si vous remplacez le compteur physique sans changer l’identifiant utilisé par la source, conservez le même point de mesure.

Tant qu’un point de mesure contient des relevés facturables ou des relevés en quarantaine (non facturables), vous ne pouvez ni le
supprimer, ni le transférer à une autre communauté, ni changer son type de compteur. Si le point comporte des
relevés ou une source de données énergétiques connectée, la commande **Supprimer** du menu **⋯** est désactivée
et un message en indique la raison. Cette restriction préserve l’historique de facturation.

Si vous devez vraiment supprimer les données, suivez la procédure protégée de suppression d’une importation ou
demandez à un administrateur d’utiliser d’abord **Supprimer les données**. Les factures touchées par une
suppression de relevés sont signalées pour vérification. Pour mettre un compteur hors service tout en
conservant son historique, mettez fin à son affectation puis désactivez-le comme indiqué ci-dessous.

L’affectation liée à une [participation archivée](03-participant-management.md#effacer-les-coordonnées-après-le-départ)
reste associée au point de mesure pour préserver l’historique de facturation. Vous ne pouvez ni modifier
l’affectation, ni la supprimer, ni supprimer le point de mesure, même s’il ne comporte aucun relevé.

### Mettre un compteur hors service

Pour arrêter de facturer un compteur :

1. Choisissez **⋯ → Modifier l’affectation** sur la ligne du point de mesure.
2. Dans **Fin de validité**, indiquez le dernier jour à facturer.
3. Cliquez sur **Enregistrer l’affectation**.

Si le compteur a ensuite été démonté, ouvrez **⋯ Plus → Modifier**, décochez **Actif** et cliquez sur
**Enregistrer les modifications**. Le point de mesure disparaît de l’onglet **À vérifier**. **La désactivation
seule ne met fin ni à la facturation de l’énergie ni aux frais par point de mesure.** C’est la date de fin de
l’affectation qui détermine le dernier jour facturé. Dans les deux cas, les données historiques restent
disponibles.

## Points de mesure et facturation

Pour établir une facture, openZEV procède en quatre étapes.

1. Pour chaque date, il détermine les points de mesure affectés au participant.
2. Il charge les relevés de chaque point pour la période de facturation.
3. Il distingue l’énergie locale de celle prélevée sur le réseau (voir
   [Répartition de l’énergie](08-billing-allocation-explained.md)).
4. Il crée les lignes de facture selon le type de point de mesure.

S’il **manque des relevés** pendant une période de facturation, openZEV ne fait aucune estimation. Les
intervalles manquants ne contribuent pas au total de l’énergie. La vérification de la période sous **Vue
d’ensemble** signale les lacunes avant la génération des factures. Importez d’abord les données manquantes.
Voir [Qualité des données](06-metering-analysis.md).

## Étapes suivantes

- **Importer des relevés :** [Importation des données de mesure](05-metering-import.md)
- **Vérifier la qualité des données :** [Analyse des données de mesure](06-metering-analysis.md)
- **Configurer les tarifs :** [Configuration des tarifs](07-tariff-configuration.md)
- **Comprendre la facturation :** [Répartition de l’énergie](08-billing-allocation-explained.md)
