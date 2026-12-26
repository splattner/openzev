# Importation des données de mesure

## Vue d’ensemble des importations

- **CSV ou Excel** — chargez le fichier, vérifiez la correspondance des colonnes et examinez l’aperçu. openZEV
  n’enregistre les relevés qu’après votre confirmation.
- **SDAT-CH via Nouvel import** — openZEV importe immédiatement le fichier XML ebIX. Si des données sont ignorées ou si une
  erreur survient, le journal d’importation s’ouvre automatiquement.
- **[Réception SDAT](#réception-sdat)** — suivez les livraisons reçues automatiquement ou envoyez un fichier
  pour vérification et traitement en arrière-plan.

![Page d’importation](../screenshots/09-imports.png)

Chaque importation dispose de son propre journal dans l’historique. Si vous changez de communauté ou perdez
l’accès en écriture, openZEV réinitialise l’assistant et ferme les fenêtres de confirmation de suppression et
d’écrasement. Une importation ou une suppression en cours peut se terminer dans la communauté d’origine sans
modifier les fenêtres ouvertes dans la nouvelle communauté.

Dans un RCP désactivé, les gestionnaires peuvent consulter l’aperçu CSV, mais seuls les administrateurs
peuvent encore utiliser **Nouvel import** pour importer des fichiers CSV, Excel ou SDAT-CH.
Les envois via **Réception SDAT** exigent une communauté active, même pour les administrateurs.

## Importation de fichiers CSV ou Excel

### Fichiers d’exemple

L’assistant d’importation offre deux exemples téléchargeables qui correspondent aux données de démonstration
(`CH-DEMO-CONS-0001`, `CH-DEMO-CONS-0002`, `CH-DEMO-PROD-0001`) :

- `standard-readings.csv` — relevés de 15 minutes, un par ligne (`meter_id,timestamp,energy_kwh,direction`)
- `daily-15min-profile.csv` — un jour par ligne avec 96 valeurs à intervalles de 15 minutes. Après avoir
  sélectionné le fichier, réglez **Première colonne d’intervalle** sur `00:00`.

Les anciens fichiers `.xls` ne sont pas acceptés. Enregistrez-les d’abord au format `.xlsx` ou CSV. La taille
maximale par fichier est de 50 Mio.

### Format du fichier

Préparez vos données au format CSV ou Excel. L’assistant propose deux formats sous **Format des lignes**.

**Format standard — un relevé par ligne**

Sous **Options**, laissez **Intervalle** sur **Automatique**. L’aperçu analyse tout le fichier par compteur et
par sens. Les valeurs positives et négatives d’un compteur bidirectionnel forment une seule série. Les lignes
peuvent être dans le désordre, sauf pour l’heure qui se répète lors du passage à l’heure d’hiver.

- Si une série a des lacunes ou un seul horodatage, vérifiez la source et sélectionnez **15 minutes** ou **1
  heure**. Les relevés manquants restent manquants. Votre choix doit correspondre à l’espacement le plus court
  de chaque série avec deux ou plusieurs horodatages. Les intervalles plus longs doivent être des multiples
  entiers de cet intervalle.
- Importez différents intervalles séparément. Pour un espacement non pris en charge tel que 30 minutes,
  demandez une nouvelle exportation. Pour les totaux quotidiens, utilisez **Profil journalier** avec une valeur
  par jour et **1 jour**.

| Colonne | Obligatoire | Format | Exemple |
| --- | --- | --- | --- |
| `meter_id` | ✓ | ID principal du point de mesure | `CH-DEMO-CONS-0001` |
| `timestamp` | ✓ | ISO 8601 ou **Format date/heure** ci-dessous | `2026-01-15 14:00:00` |
| `energy_kwh` | ✓ | Nombre décimal en kWh (virgule ou point) | `1.2500` |
| `direction` | ✗ | `in`, `out` ou un code OBIS. Si la cellule est vide, openZEV déduit le sens du flux du type de compteur. | `in` |

**Profil journalier — un jour par ligne, avec N valeurs**

| Colonne | Obligatoire | Format | Exemple |
| --- | --- | --- | --- |
| `meter_id` | ✓ | ID principal du point de mesure | `CH-DEMO-CONS-0001` |
| `date` | ✓ | Date civile (voir **Format date/heure**) | `15.01.2026` |
| `direction` | ✗ | `in`, `out` ou un code OBIS — s’applique à la ligne entière | `1-1:1.29.0*255` |
| `00:00` … `23:45` | ✓ | N valeurs décimales, une par intervalle (par défaut 96 × 15 min) | `0.2500` |

Si les en-têtes de colonnes indiquent des heures, utilisez des heures de début ou de fin consécutives. Donnez
un nom à la colonne du total en fin de ligne (par exemple `Total` ou `Summe`). Si le fichier n’a pas
d’en-têtes, supprimez cette colonne. Toute valeur numérique supplémentaire en dehors des intervalles
sélectionnés provoque une erreur sur la ligne.

openZEV ignore les intervalles dont la cellule est vide. Si toute la journée est vide, l’aperçu et
l’importation rejettent la ligne avec le message `Row contains no interval values.`

Le délimiteur doit être un seul caractère, par exemple une virgule, un point-virgule, une barre verticale
ou une tabulation. Pour une tabulation, vous pouvez aussi saisir `\t`.

### Importer pas à pas

1. Sous **Mesures**, ouvrez l’onglet **Historique des imports** (ou accédez directement à `/metering/imports`).
   Cliquez sur le nom de la communauté au-dessus du titre de la page pour sélectionner le RCP concerné. Cette
   sélection est obligatoire pour l’aperçu et l’importation CSV. Sans `zev_id`, l’API renvoie le code 400.
   Seuls les compteurs du RCP sélectionné sont pris en compte. Les autres sont signalés comme manquants.

2. **Sélectionner les fichiers**
   - Cliquez sur **Nouvel import** à côté des filtres ou dans l’historique vide. En lecture seule, vous pouvez
     consulter les journaux, mais vous ne pouvez ni lancer ni supprimer une importation.
   - Choisissez un ou plusieurs fichiers CSV ou Excel (Ctrl ou Maj avec un clic). Chaque fichier apparaît
     sur une carte avec un bouton **Retirer**. Une nouvelle sélection remplace la précédente.
   - Cliquez sur **Suivant : Configuration**. Sur un téléphone, faites défiler le tableau pour voir les six
     colonnes de l’aperçu.

   Regroupez les fichiers de même structure et de même intervalle. Ils partagent les paramètres de
   correspondance des colonnes, de date et d’écrasement. Chaque fichier a sa propre entrée dans l’historique
   et son propre journal.

3. **Vérifier les paramètres détectés**
   - openZEV lit le premier fichier. Un message au-dessus des paramètres indique ce qu’openZEV a détecté.
     Vérifiez le séparateur, la ligne d’en-tête, le format des lignes, l’identifiant du point de mesure, les colonnes
     de date, d’heure et de sens du flux ainsi que le format de date.
     Pour un profil journalier, vérifiez aussi le nombre de valeurs et choisissez l’intervalle du fichier
     source si **Intervalle** est vide.
   - Vos corrections sont conservées d’une étape à l’autre. **Détecter à nouveau** les efface et relit le
     fichier. L’aperçu signale pour chaque fichier les horaires incompatibles dans les en-têtes et les
     colonnes d’intervalle en trop.

   **Correspondance des colonnes** (si la détection automatique est incorrecte)

   Associez chaque champ à la colonne correspondante du fichier.

   - **Colonne de l’ID du point de mesure**.
   - **Colonne horodatage** ou **Colonne date** selon le format du fichier.
   - **Colonne énergie** ou **Première colonne d’intervalle** selon la disposition des relevés.
   - **Colonne du sens du flux (facultative)** pour distinguer le prélèvement de l’injection.

   - Indiquez le nom ou l’indice de la colonne pour chaque correspondance obligatoire. Dans l’aperçu, un champ
     qui contient uniquement des espaces est considéré comme vide.
   - Dans **Format date/heure**, utilisez la syntaxe Python `strptime`, par exemple `%d.%m.%Y` ou
     `%Y-%m-%dT%H:%M:%S%z`. Le format doit indiquer une date complète. Précisez l’année et le
     jour dans l’année (`%Y-%j`) ou l’année, le mois et le jour. openZEV refuse `%d.%m`. Laissez le champ vide pour activer la détection
     automatique.
   - Sous **Horodatages sans fuseau horaire en**, choisissez *Heure suisse (HNEC/HAEC)* (par défaut) ou *UTC* —
     voir [Traitement des horodatages](#traitement-des-horodatages).
   - Pour les profils journaliers, définissez **Intervalles par ligne** et **Intervalle**. Choisissez **15
     minutes**, **1 heure** ou **1 jour**. Mettez un total quotidien dans la première colonne d’intervalle.
     Définissez **Intervalles par ligne** sur **1** ou laissez toutes les autres cellules d’intervalle vides.
     Lors du passage à l’heure d’été en Suisse, choisissez explicitement **1 heure** si le fichier contient
     23 valeurs horaires sans indication des heures dans les en-têtes. Pour d’autres intervalles, tels que 30 minutes,
     demandez au fournisseur un fichier avec un intervalle pris en charge.

   Les cellules Excel de type date et heure sont lues directement dans le fuseau horaire choisi. Le **Format
   date/heure** s’applique uniquement aux cellules de texte.

4. **Aperçu obligatoire pour les fichiers CSV et Excel**
   - Cliquez sur **Charger l’aperçu**. Rechargez l’aperçu avant d’importer les données si vous changez un
     réglage (y compris l’option d’écrasement), ajoutez un fichier ou en retirez un. Chaque fichier dispose de
     sa propre section. Une erreur dans un seul fichier bloque toute l’importation. Chaque compteur manquant
     n’apparaît qu’une fois dans la liste.
   - Comparez l’**Intervalle** de chaque fichier avec celui de l’exportation d’origine. La détection
     automatique vous avertit si le dernier relevé enregistré utilise un autre intervalle. Si trois relevés sur quatre
     manquent dans une série de relevés par quart d’heure, elle peut sembler horaire. Si l’intervalle est
     incorrect, demandez une exportation complète.
   - Vérifiez la colonne **Statut** de chaque ligne (**Présent** ou **Manquant**). Vous pouvez copier ou
     télécharger la liste des identifiants manquants. **Démarrer l’importation** reste désactivé tant que les
     compteurs correspondants n’existent pas.
   - Vérifiez le **Sens**. Les compteurs de consommation acceptent `in`, les compteurs de production `out` et
     les compteurs bidirectionnels les deux. Si une valeur non nulle est associée à un sens incompatible, la
     ligne entière est rejetée, y compris tous les intervalles du jour. Le bouton **Démarrer l’importation**
     est alors bloqué pour tous les fichiers sélectionnés. Vérifiez la colonne associée au sens et le type de
     compteur, puis rechargez l’aperçu. Si le sens est incompatible mais que toutes les valeurs de la ligne
     sont nulles, openZEV ignore simplement la ligne.
   - Vérifiez **Données existantes**. Pour les lignes standard, cette indication signifie que la base contient
     déjà le relevé. Pour les lignes journalières, des relevés existent déjà pour ce compteur, ce jour et ce
     sens de circulation de l’énergie. Si vous autorisez le remplacement, l’aperçu indique le nombre de relevés
     correspondants. Dans les deux formats, seuls les relevés dont la quantité d’énergie ou l’intervalle a
     changé sont remplacés. Les autres conservent leur source et leur lot d’origine.
   - Consultez les messages d’erreur au-dessus du tableau pour repérer les valeurs illisibles et les lignes
     journalières vides. openZEV rejette les valeurs supérieures à 99999999.9999 kWh. Si une partie
     seulement des relevés du jour existe déjà, aucune erreur n’est signalée. openZEV ignore les intervalles
     déjà couverts et importe les relevés manquants.

5. **Revoir les options d’importation**
   - **Écraser les relevés existants** concerne les relevés ayant le même point de mesure, le même horodatage
     et le même sens de circulation de l’énergie. Par défaut, la case est décochée. Les relevés existants sont
     alors conservés et les doublons ignorés pour chaque intervalle. Si vous cochez la case, les nouvelles
     valeurs remplacent les anciennes en cas de différence. Le journal signale ces remplacements sous
     **Remarques** (`Overwrote N existing readings.`). Il ne s’agit pas d’une erreur.
   - Après avoir modifié cette option, rechargez l’aperçu. Par défaut, openZEV ignore les lignes dont tous les
     relevés existent déjà. Si vous activez l’écrasement, il remplace les valeurs modifiées. Les valeurs
     non valides bloquent l’importation dans les deux cas.

6. **Confirmer l’importation**
   - Cliquez sur **Démarrer l’importation**. Le bouton reste désactivé si l’aperçu manque, n’est plus à jour ou
     signale des erreurs ou des compteurs manquants.
   - Si l’écrasement est activé, une fenêtre de confirmation indique le nom du fichier ou le nombre de
     fichiers, le RCP et, s’il est disponible, le nombre total de relevés correspondants dans l’aperçu.
     Cliquez sur **Importer et écraser** pour continuer.
   - openZEV enregistre les données et affiche le résultat. En cas d’erreur ou de remarque sur l’écrasement,
     le **Journal d’import** s’ouvre automatiquement. Vous pouvez consulter les autres journaux dans l’historique.

### Corriger les anciennes importations de relevés horaires

Il se peut que des relevés horaires aient été enregistrés avec un intervalle de 15 minutes lors d’anciennes
importations. Vérifiez l’exportation d’origine. Conservez le RCP, le format des lignes, la correspondance des
colonnes, le sens et le fuseau horaire de la première importation. Sélectionnez **1 heure**, activez **Écraser
les relevés existants** et rechargez l’aperçu. Vérifiez les relevés concernés avant de confirmer.

L’écrasement corrige uniquement les relevés dont les horodatages correspondent. Pour un fichier au format
standard, openZEV vérifie les relevés enregistrés pour le même jour civil en heure suisse, le même compteur
et le même sens. Si un relevé a un intervalle différent et que son horodatage ne figure pas dans le fichier,
openZEV bloque l’importation. Par exemple, un fichier de relevés horaires ne peut pas supprimer un relevé
enregistré à 00:15. Vérifiez le lot d’origine et traitez ces relevés séparément.

Avant de relancer la facturation, vérifiez que les intervalles sont uniformes sur toute la période.
L’importation signale les
[factures à vérifier](09-invoice-management.md#corrections-de-relevés-après-émission-dune-facture). Un relevé
SDAT modifié de cette manière devient une correction CSV qu’une importation SDAT ultérieure ne pourra plus
remplacer.

### Journal d’importation

Dans le tableau de l’historique, cliquez sur **Ouvrir le journal** (icône en forme d’œil). Pour quitter le
journal, cliquez sur **Fermer** ou appuyez sur **Échap**.

![Journal d’import SDAT-CH avec le résultat d’une correction](../screenshots/09b-import-protocol.png)

Le **Journal d’import** indique le nombre total de lignes, le nombre de relevés enregistrés et le nombre
de lignes ignorées. Une ligne de profil journalier peut donner plusieurs relevés. Les remplacements sont
compris dans le nombre de relevés enregistrés et détaillés sous **Remarques**. Le tableau **Raisons des
lignes ignorées** indique le numéro de ligne, le compteur et la raison. Un remplacement réussi déclenche un
message de confirmation. Seul un échec déclenche un message d’erreur. En cas d’erreur ou de remarque concernant
un remplacement, le journal s’ouvre automatiquement.

Pour les fichiers SDAT-CH, le journal indique le résultat de l’importation à la place des totaux par ligne.

- **Accepté — données facturables importées** indique que des relevés facturables ont été enregistrés.
- **Accepté — relevés en quarantaine** indique que tous les relevés ont été mis en quarantaine.
  L’importation a réussi, mais aucun de ces relevés n’est facturable.
- **Accepté — sans changement** indique qu’une nouvelle importation du fichier valide n’a rien changé.
- **Accepté — corrections appliquées** indique que des valeurs ont été remplacées sans création de lignes.
- **Rejeté — rien n’a été écrit** indique qu’aucun relevé n’a été enregistré.

Le récapitulatif distingue les valeurs nouvelles, remplacées, retenues, devenues facturables, reçues en double,
dépassées, exclues ou rejetées. Les valeurs passées de la quarantaine à la facturation sont déjà comprises dans
les lignes créées ou remplacées. Elles ne s’ajoutent pas au total d’énergie. Chaque constat comprend un code
stable indiquant la cause et les références nécessaires pour le traiter (compteur d’origine, bloc ou document,
livraison et position). Le journal indique aussi l’identifiant de la livraison, sa date de création,
l’expéditeur et le destinataire pour assurer la traçabilité.

Chaque combinaison de point de mesure, d’horodatage et de sens ne peut être enregistrée qu’une fois. Si tous
les relevés d’une journée existent déjà, l’aperçu le signale sans bloquer l’importation. Vous pouvez donc
importer un fichier contenant à la fois des jours déjà enregistrés et de nouveaux jours. Sans écrasement,
openZEV conserve les intervalles existants et importe les relevés manquants. Les lignes entièrement en double
sont ignorées avec le message `Duplicate reading`.

## Réception SDAT

Ouvrez **Mesures → Historique des imports → Réception SDAT**. Cette rubrique apparaît si la communauté
sélectionnée a déjà reçu des livraisons ou dispose d’un canal d’envoi. Un accès en lecture suffit pour
consulter le statut. Les gestionnaires et les administrateurs peuvent envoyer un fichier si la communauté
est active et qu’un canal est configuré.

1. Choisissez l’expéditeur et le profil SDAT, puis indiquez le premier et le dernier jour de la livraison,
   tous deux compris. En cas d’envoi tardif, saisissez la référence du reçu fournie par l’exploitant si
   celui-ci a pu vérifier une réception antérieure.
2. Sélectionnez un seul fichier XML destiné exclusivement à cette communauté (500 Mio au maximum avant
   compression et 50 Mio au maximum si vous utilisez gzip). Cliquez sur **Envoyer pour vérification**.
3. En cas d’interruption, sélectionnez le même fichier dans l’envoi incomplet et cliquez sur **Reprendre
   l’envoi**. Si le fichier est déjà arrivé en entier, choisissez **Soumettre pour vérification**.
   En cas d’échec, utilisez **Relancer la vérification** ou **Relancer le traitement** selon l’étape concernée.
4. Si un point de mesure reste à associer, vérifiez la source et le sens de l’énergie avant de sélectionner
   un point de mesure de la communauté. Cliquez sur **Vérifier l’association**, comparez les deux identifiants
   complets, puis choisissez **Confirmer l’association**. Ce choix ne vaut que pour cette livraison.

Avant de confirmer **Annuler l’envoi**, vérifiez la référence abrégée. **L’annulation supprime les données
transmises et les associations de cet envoi.**

openZEV suit le traitement des relevés et actualise l’historique à la fin de l’importation.
Cliquez sur **Actualiser le statut** pour voir les nouvelles livraisons. Lorsque le statut passe à
**Traitement terminé**, choisissez **Ouvrir le journal** pour consulter le résultat. Si le statut indique
**Rejeté — rien n’a été écrit**, le journal explique pourquoi aucun relevé n’a été importé.

### Si une livraison reste en attente ou est refusée

- **En attente d’autorisation** — l’autorisation de la communauté pour ce canal manque ou a expiré.
  Si le canal est toujours actif, openZEV réessaie dans l’heure qui suit le renouvellement. Si le canal
  lui-même a expiré ou a été révoqué, demandez à l’exploitant une nouvelle livraison des relevés manquants.
- **En suspens** — si la personne qui a envoyé le fichier ne peut plus gérer la communauté, choisissez
  **Annuler l’envoi**, puis envoyez le fichier à nouveau. Si l’identifiant ou le sens d’un point de mesure
  a changé depuis la réception, vérifiez les points et choisissez **Relancer le traitement**. openZEV
  vous demandera d’associer les points introuvables.
- **Fichier d’origine supprimé** — openZEV le supprime dès que tous les relevés sont importés ou, à défaut,
  après 30 jours. Si aucun résultat n’est disponible au bout de ce délai, vous pouvez le renvoyer.
- **Capacité atteinte** — terminez ou annulez les envois en cours. Chaque communauté peut avoir jusqu’à
  quatre envois incomplets et conserver jusqu’à 1 Gio de fichiers à la fois.
- **Livraison trop volumineuse** — la limite de 100 Mio de relevés par communauté correspond à environ
  370 points de mesure sur un mois, par quarts d’heure. Demandez à l’expéditeur des périodes plus courtes.
- **Points d’échange** — utilisez **Nouvel import** pour ces fichiers.

## Format SDAT-CH

Pour la facturation des RCP et des RCPv, openZEV importe les **fichiers E66 `ValidatedMeteredData`**.
Envoyez les données validées d’énergie active des consommateurs et des producteurs au format XML (`.xml`)
ou XML compressé avec gzip (`.xml.gz`, `.gz`). Cette section décrit l’importation immédiate via
**Nouvel import**. La [réception SDAT](#réception-sdat) se fait séparément. L’assistant
ne gère ni les accusés de réception du marché ni le décompte des communautés électriques locales (CEL, `LEG`).
Cette restriction sur les CEL ne concerne pas la facturation des RCP et des RCPv.

1. Allez dans **Mesures → Historique des imports** et cliquez sur **Nouvel import**.
2. Choisissez le format **SDAT-CH (ebIX XML)**.
3. Sélectionnez un ou plusieurs fichiers SDAT-CH (une importation par fichier).
4. openZEV lit les identifiants des points de mesure, les horodatages UTC (se terminant par `Z`) et les valeurs en kWh.
5. L’importation démarre immédiatement, sans aperçu. Si openZEV ignore des lignes ou rencontre une erreur,
   le journal d’importation s’ouvre automatiquement. openZEV traite les fichiers les uns après les autres.
   En cas d’échec, les données déjà importées sont conservées et seuls les fichiers dont l’importation a
   échoué restent sélectionnés pour un nouvel essai.

### Profil pris en charge

openZEV reconnaît les deux versions du message E66. Selon le
[calendrier des échanges de l’AES](https://www.strom.ch/de/media/13631/download), **SDAT-CH 2025 (1p6)**
s’applique du 24 mars 2026 au 12 avril 2027 et **SDAT-CH 2026 (2p0)** dès le 13 avril 2027. Après le
changement, vous pouvez toujours importer d’anciens relevés et leurs corrections dans les deux formats.

| Aspect | Pris en charge par l’assistant | Hors du périmètre de l’assistant |
| --- | --- | --- |
| Message | E66 original (`9`) ou de remplacement (`5`) | Annulations (`1`), agrégats E31, accusés de réception, rapports d’erreur, autres racines |
| Expéditeur et secteur | MDR, ASP ou DEC envoyant des données d’électricité (`23`) | Autres rôles ou secteurs d’expéditeur |
| Motif métier | Facturation `E88`, information `C38` | Gestion de communauté `C40`, demandes, changement de fournisseur, données de base |
| Produit / unité | Énergie active (`8716867000030`) en kWh | Énergie réactive, produits des CEL (LEG), autres unités |
| Sens | Consommation du client ou du producteur (`IN`) et production (`OUT`) | Points d’interconnexion entre réseaux (échanges) |
| Résolution | Intervalles de 15 minutes | Horaire et autres résolutions |
| Qualité | Les valeurs E88 sans indication particulière et les estimations (`56`) sont facturables | Les valeurs provisoires (`21`) et toutes les valeurs C38 sont retenues |
| Transmission | Envoi manuel de fichiers (XML, gzip) | Échange automatique, messages ACK et messages d’erreur |

Les deux versions du message exigent un identifiant de 1 à 35 caractères pour la livraison et chaque bloc. Les
fichiers avec une déclaration de type de document (`DOCTYPE`) sont rejetés. Si le journal signale un ID, un
expéditeur ou un secteur invalide, demandez au gestionnaire de réseau une exportation corrigée.

Les types de messages, motifs, produits et unités non pris en charge entraînent le rejet du fichier. Le
journal signale les blocs d’énergie réactive, de CEL (LEG) et d’échange entre réseaux. L’importation manuelle
ne prend en charge ni les échanges automatisés, ni les accusés de réception, ni les autres rôles du marché.

Les variantes de fichiers réellement utilisées par les GRD et le volume d’échange maximal de 50 Mio n’ont pas
encore été testés en production.

### Intervalles complets et rejet du fichier entier

Chaque bloc destiné à la facturation doit comporter **toutes les positions de l’intervalle déclaré** et tenir
dans la période `ReportPeriod` de l’envoi. Le sens du flux doit correspondre au type de compteur configuré. Les
points bidirectionnels acceptent les deux sens. Une erreur (compteur inconnu ou ambigu, unité incompatible,
position manquante ou hors limites, valeurs contradictoires, produit inconnu) entraîne le **rejet du fichier
entier**. Aucune observation n’est enregistrée et les données existantes restent intactes. Le journal précise
la cause, le compteur, le bloc et la position concernés. Les blocs d’énergie réactive, ceux des communautés
électriques locales (CEL, `LEG`) et les blocs d’échange sont ignorés volontairement. Le journal le signale
par des remarques. Si vous importez plusieurs fichiers à la fois, chacun est traité indépendamment.

### Corrections

Un simple changement de version du schéma n’a aucun effet sur les relevés existants.

Une livraison de remplacement (`Status 5`) avec un horodatage `Creation` plus récent écrase les valeurs
facturables concernées. Une nouvelle livraison identique ne change rien. Si les valeurs diffèrent alors que
`Creation` est identique, openZEV rejette le fichier et indique les identifiants des deux documents. Un
chevauchement avec des relevés issus d’un CSV ou saisis manuellement entraîne aussi le rejet du fichier, sans
modification des données existantes. Pour les périodes déjà facturées, openZEV signale les factures à vérifier
sans les modifier. Voir
[Gestion des factures](09-invoice-management.md#corrections-de-relevés-après-émission-dune-facture).

Les livraisons d’annulation (`Status 1`) sont rejetées. Le journal signale l’erreur. Les relevés et les
factures restent inchangés et la facturation n’est pas bloquée. Pour corriger des relevés, demandez une
livraison de remplacement (`Status 5`) à votre gestionnaire de réseau.

À la fin d’une importation SDAT-CH, le journal s’ouvre même si le fichier contient uniquement des valeurs
retenues ou si un nouvel envoi n’a rien modifié. Le récapitulatif indique séparément le nombre de relevés
enregistrés pour la facturation, de valeurs retenues et de données volontairement ignorées. Si vous importez
plusieurs fichiers à la fois, un seul journal s’ouvre. Les autres restent accessibles dans l’historique.

### Historique des modifications de relevés

Ouvrez le **Journal d’import** et consultez la rubrique **Modifications de relevés**. L’historique indique le
compteur, l’horodatage, le sens, les quantités d’énergie et le document d’origine si ces informations sont
disponibles. En cas de correction de l’intervalle, l’ancien et le nouvel intervalle apparaissent s’ils ont été
enregistrés. La mention **Relevé sorti de quarantaine et admis à la facturation** indique qu’une valeur
jusque-là exclue est devenue facturable.

Chaque page affiche jusqu’à 50 événements et le nombre d’événements conservés. Si un avertissement signale que
l’historique est incomplet, certains événements n’ont pas été enregistrés. Leur nombre est inconnu et vous ne
les retrouverez pas sur les pages suivantes. Un historique vide ne garantit pas qu’aucune modification n’a eu
lieu. Une mention distingue les importations pour lesquelles l’absence de changement est confirmée des
historiques qui ne contiennent que des métadonnées.

Si le chargement échoue, utilisez **Réessayer**. En cas d’échec temporaire de l’actualisation, l’historique
déjà chargé reste visible. Il est masqué si l’importation est supprimée ou si l’accès est refusé. Les
administrateurs, les gestionnaires et les utilisateurs en lecture seule peuvent consulter l’historique.

### Valeurs retenues non facturables

Les valeurs livrées à titre d’information (`C38`) et les valeurs provisoires (condition `21`) sont **mises
en quarantaine**. Ces valeurs non facturables sont exclues des graphiques, des factures et des calculs.
Même si le fichier contient uniquement de telles valeurs, l’importation réussit (statut `held`). Une livraison
validée suffisamment récente peut enregistrer une valeur facturable pour le même intervalle et supprimer la
valeur retenue qu’elle remplace. Une valeur plus récente peut rester en quarantaine.

Vous pouvez consulter les valeurs retenues à deux endroits.

- **Dans le journal d’importation**, consultez les relevés encore en quarantaine pour cette importation.
  Les totaux du journal correspondent à l’importation d’origine. Les livraisons ultérieures peuvent
  remplacer les valeurs retenues ou les faire passer au statut de valeurs acceptées. La
  liste peut donc diminuer, voire se vider. La valeur acceptée affichée en regard correspond également à la
  situation actuelle.
- **Sous le tableau des relevés bruts.** Ouvrez **Mesures → Graphiques**, choisissez le point de mesure et la
  période, puis consultez les **Relevés en quarantaine** sous le tableau. Voir
  [Qualité des relevés et valeurs retenues](06-metering-analysis.md#qualité-des-relevés).

Les valeurs retenues n’entrent jamais dans les totaux de consommation, d’injection ou de facturation. Elles ne
remplacent pas les relevés acceptés pour le même intervalle. Vous ne pouvez pas les modifier dans l’interface.
Pour les corriger, demandez un envoi de remplacement validé par votre gestionnaire de réseau. La liste est
accessible en lecture seule aux administrateurs, aux gestionnaires et aux personnes disposant d’un accès en
consultation. Les participants n’y ont pas accès.

Dans **Nouvel import**, la taille des fichiers XML ou gzip est limitée à 50 Mio, et à 100 Mio après décompression.

## Traitement des horodatages

openZEV enregistre chaque relevé à un instant précis. Les jours, les périodes de facturation, les plages
tarifaires et les graphiques sont tous déterminés selon **l’heure suisse**. À l’importation, l’interprétation
de l’horodatage dépend de son format.

- Un horodatage **avec** un décalage (`2026-01-15T14:00:00+01:00`, comme dans les fichiers SDAT-CH, ou `…Z`
  pour UTC) est lu exactement comme écrit.
- Pour un horodatage **sans** décalage (`2026-01-15 14:00:00`), le fuseau choisi sous **Horodatages sans fuseau
  horaire en** s’applique. Par défaut, c’est l’*heure suisse (HNEC/HAEC)*, utilisée dans les fichiers des
  compteurs et des gestionnaires de réseau suisses. Choisissez *UTC* uniquement si la source utilise l’heure
  UTC sans l’indiquer.
- Une ligne de profil journalier couvre un jour civil en heure suisse. Le premier intervalle commence à 00:00.

Pour les fichiers en heure suisse, openZEV tient compte des **changements d’heure**.

- Le dernier dimanche d’**octobre**, la plage de 02:00 à 02:59 se présente deux fois. Si le fichier contient
  deux fois cette heure pour un compteur, openZEV interprète la première occurrence en heure d’été et la
  seconde en heure d’hiver. Il importe les deux.
- Le dernier dimanche de **mars**, les heures de 02:00 à 02:59 n’existent pas. openZEV ignore les lignes de
  cette plage dont l’énergie vaut zéro et le signale dans le journal. Une valeur non nulle entraîne une
  erreur.
- Une ligne de profil journalier comporte 92 quarts d’heure lors du passage à l’heure d’été, 96 les jours
  ordinaires et 100 lors du retour à l’heure d’hiver. En mars, si la ligne comporte 96 colonnes, vous pouvez
  laisser vides les quatre cellules de l’heure manquante (02:00) ou y saisir des zéros. Vous pouvez aussi
  laisser les quatre dernières colonnes vides.
- Pour la journée de 25 heures en octobre, prévoyez 100 colonnes si les relevés sont effectués tous les quarts
  d’heure ou 25 colonnes s’ils sont effectués toutes les heures. Respectez l’ordre chronologique et incluez les
  deux occurrences de 02:00. Conservez une cellule vide pour chaque relevé manquant. Un total journalier tel
  que `Summe` ne remplace pas un relevé manquant.
- Si les heures figurent dans l’ordre dans les en-têtes, par exemple `02:00 CEST` puis `02:00 CET` dans un
  fichier horaire, vous pouvez conserver le réglage habituel d’**Intervalles par ligne**. Si les en-têtes
  n’indiquent pas les heures, vérifiez que la ligne d’octobre contient tous les intervalles, puis importez-la
  séparément en réglant **Intervalles par ligne** sur 100 ou 25. Si une colonne de total est prévue, conservez
  son champ même lorsqu’il est vide.

Le journal de chaque importation CSV indique le fuseau horaire utilisé.

Le **Format date/heure** suit la syntaxe Python `strptime`. Laissez ce champ vide pour détecter automatiquement
le format des horodatages en texte. openZEV essaie d’abord le format ISO, puis le format européen avec le jour
en premier, par exemple `07.01.2026`. Le format doit inclure la date complète. Les formats `%d.%m.%Y`,
`%Y-%m-%dT%H:%M:%S%z` et `%Y-%j` sont acceptés, contrairement à `%d.%m` et `%H:%M`.

Choisissez le fuseau horaire du fichier. Si vous interprétez des heures UTC comme des heures suisses, les
relevés sont enregistrés une ou deux heures trop tôt. Dans le cas inverse, ils sont enregistrés une ou deux
heures trop tard.

### Importations antérieures à octobre 2026

Les anciennes versions interprétaient les horodatages sans décalage comme des heures UTC. Si le fichier
indiquait l’heure suisse, les relevés ont été enregistrés une heure trop tard en hiver et deux heures trop tard
en été. Ce décalage touche les tranches tarifaires et les limites de période, notamment lors du passage d’un
mois à l’autre. Le journal de ces importations indique *UTC (import antérieur à octobre 2026)*.

La personne qui administre le serveur peut corriger les horodatages avec la commande de gestion suivante. Elle
permet de lister les importations concernées et de prévisualiser les corrections. Seule l’option `--apply` les
enregistre.

```bash
python manage.py reanchor_readings --list
python manage.py reanchor_readings --batch <batch-id> --batch <batch-id>
python manage.py reanchor_readings --batch <batch-id> --batch <batch-id> --apply
```

Sélectionnez tous les mois d’un même compteur en une seule fois. Après correction, les premières heures d’un
mois peuvent se retrouver à la fin du mois précédent. Chaque importation ne peut être corrigée qu’une fois de
cette manière. Si une facture approuvée, envoyée ou payée couvre les relevés concernés, la commande exige
l’option `--allow-invoiced`. Ces factures restent inchangées. Régénérez ensuite les brouillons de facture.

## Cas d’importation courants

### Scénario 1 – Production solaire et consommation par heure

**Fichier :** `readings_2026-01.csv`

```
meter_id,timestamp,energy_kwh
CH12345-solar,2026-01-15 00:00:00,0.000
CH12345-solar,2026-01-15 01:00:00,0.000
CH12345-solar,2026-01-15 12:00:00,2.150
CH12346-load,2026-01-15 00:00:00,0.750
CH12346-load,2026-01-15 01:00:00,0.630
```

1. Sélectionnez le fichier CSV.
2. Associez les colonnes `meter_id`, `timestamp` et `energy_kwh` aux trois champs correspondants.
3. Sélectionnez **1 heure**, car les relevés de production solaire présentent une lacune. Vérifiez le format de
   l’horodatage et l’aperçu (2 compteurs, une ligne par relevé).
4. Lancez l’importation.

### Scénario 2 – Fichier SDAT-CH du gestionnaire de réseau

Le gestionnaire de réseau vous fournit le fichier `20260315_metering.xml` (ou `.xml.gz`).

1. Sélectionnez le RCP, cliquez sur **Nouvel import**, choisissez **SDAT-CH (ebIX XML)** et sélectionnez le fichier.
2. openZEV analyse les métadonnées et importe le fichier sans aperçu.
3. Consultez le journal pour vérifier les lignes ignorées.

## Résoudre les erreurs d’importation

### Point de mesure introuvable ou inaccessible

L’identifiant indiqué dans la colonne `meter_id` du fichier CSV ne correspond à aucun point de mesure accessible dans le RCP sélectionné.

1. Vérifiez l’identifiant du point de mesure dans le fichier CSV.
2. Dans la bannière de l’aperçu, choisissez **Copier les ID** ou **Télécharger les ID**, puis **Ouvrir les
   points de mesure** pour créer les points manquants.
3. Rechargez l’aperçu. **Démarrer l’importation** reste désactivé tant qu’il manque des compteurs.

### « Duplicate reading for metering_point + timestamp + direction »

Le relevé existe déjà. Sans écrasement, openZEV ignore les lignes entièrement dupliquées et complète les
intervalles manquants dans les lignes journalières partiellement dupliquées. Si vous cochez **Écraser les
relevés existants**, les valeurs qui diffèrent remplacent celles qui étaient enregistrées. Le journal indique
`Overwrote N existing readings.`

**Deux fichiers pour le même compteur, l’un pour la consommation et l’autre pour l’injection ?** Les
gestionnaires de réseau fournissent souvent un fichier par code OBIS, `1.29.0` pour le prélèvement et `2.29.0`
pour l’injection. Les deux fichiers utilisent le même identifiant de point de mesure et des valeurs positives.
Sans colonne indiquant le sens du flux, le deuxième fichier semble faire double emploi et toutes ses lignes sont
ignorées.

Pour un compteur bidirectionnel, utilisez la colonne OBIS pour indiquer le sens du flux (deuxième colonne,
indice `1` dans ces fichiers). Vérifiez que l’aperçu indique la consommation pour un fichier et l’injection
pour l’autre.

**N’utilisez jamais** l’option **Écraser les relevés existants** pour forcer l’importation du second fichier.
Les valeurs du second remplaceraient celles du premier en conservant le sens du premier fichier. Vous perdriez
les données déjà importées sans avertissement.

### « Row contains no interval values. »

Une ligne du profil journalier ne contient aucun relevé. L’aperçu et l’importation rejettent tous deux les
lignes vides. Renseignez au moins un intervalle avec une valeur mesurée.

### Date hors limites dans un profil journalier

La date indiquée sur la ligne ou l’horodatage de l’un des intervalles est en dehors de la plage admise.
Dans l’assistant, corrigez la date et rechargez l’aperçu avant de lancer l’importation. Lors d’un envoi direct
via l’API, openZEV peut ignorer la ligne et importer les autres lignes valides.

### Valeur numérique non valide

Le relevé contient une valeur non numérique, par exemple « N/A ».

1. Recherchez la valeur mesurée dans le fichier d’origine ou demandez-la au gestionnaire de réseau.
2. Corrigez les lignes signalées dans le journal d’importation. Dans un profil journalier, laissez la cellule
   vide pour ignorer un intervalle sans relevé.
3. Relancez l’importation et contrôlez les lacunes restantes.

> **Ne saisissez `0.000` que si la valeur mesurée est nulle.** Un zéro enregistré masque une lacune et peut
> remplacer un relevé valable si vous autorisez l’écrasement des données.

## Réimporter après des corrections ou des mises à jour

1. Préparez le CSV corrigé.
2. Ouvrez **Mesures → Historique des imports**.
3. Cochez **Écraser les relevés existants** uniquement pour remplacer les valeurs dont le point de mesure,
   l’horodatage et le sens correspondent. Par défaut, cette case est décochée. openZEV ajoute les nouveaux
   relevés, conserve les valeurs existantes et ignore les doublons pour chaque intervalle.
4. Transférez le fichier et vérifiez l’aperçu.
5. Confirmez l’importation.

> **Bonne pratique.** Laissez l’option d’écrasement désactivée, sauf si vous souhaitez modifier l’historique. Pour supprimer entièrement une importation erronée, supprimez son entrée dans l’historique, individuellement ou par période. La suppression par période porte sur les **jours civils en Suisse** où les importations ont été créées, comme dans l’historique.

## Supprimer des importations

Sur la ligne concernée, choisissez **Supprimer l’import** pour effacer l’entrée de l’historique et tous les relevés
encore liés au lot, y compris les valeurs SDAT-CH retenues. La suppression groupée efface les mêmes données
pour chaque importation sélectionnée. Dans les deux cas, openZEV actualise les données de mesure et signale les
[factures à vérifier](09-invoice-management.md#corrections-de-relevés-après-émission-dune-facture).

**Vous ne pouvez pas supprimer une importation qui a remplacé des valeurs facturables ou retenues.** openZEV ne
peut pas rétablir les anciennes valeurs. Le journal explique pourquoi la suppression n’est pas proposée. Pour
rectifier les relevés, importez les valeurs corrigées en activant l’écrasement ou demandez à votre gestionnaire
de réseau une correction SDAT-CH plus récente.

- Une seule importation protégée bloque toute la suppression groupée. La fenêtre répertorie jusqu’à cinq
  fichiers concernés avec leur date et heure de création et indique le nombre de fichiers restants. Choisissez
  une plage de dates qui exclut toutes les importations protégées. Les filtres du tableau n’ont aucune
  incidence sur la plage de suppression.
- La prévisualisation et la suppression utilisent la date de création de l’importation en Suisse, y compris le
  premier et le dernier jour sélectionnés.
- Les gestionnaires ne peuvent pas supprimer les importations d’une communauté désactivée.

## Contrôler la qualité des données

Après l’importation, ouvrez **Mesures → Qualité des données** (`/metering/quality`) pour vérifier les éléments suivants.

- Couverture par point de mesure
- Relevés manquants
- Lacunes pendant les périodes d’affectation ou de participation
- Relevés sans affectation et chevauchements d’affectations

Voir [Analyse des données de mesure](06-metering-analysis.md) pour plus de détails.

## Générer des données d’exemple en ligne de commande

Utilisez la commande de gestion ci-dessous pour générer des exemples de relevés selon des profils de
consommation journaliers.

### Utilisation

```bash
python manage.py generate_metering_data <meter_id> <type> --start <date> --days <n> [--interval <interval>]
```

| Argument | Obligatoire | Description |
| --- | --- | --- |
| `meter_id` | ✓ | ID du point de mesure (par exemple `CH1234567890120000000006666665030`) ou UUID principal du point de mesure |
| `type` | ✓ | `consumption`, `production` ou `bidirectional` |
| `--start` | ✓ | Date de début au format `YYYY-MM-DD` |
| `--days` | ✓ | Nombre de jours à générer |
| `--interval` | | `15min` (par défaut) ou `hourly` |
| `--peak-kwh` | | Remplace la valeur de pointe calculée automatiquement (kWh par intervalle) |
| `--net-metering` | | Simule un compteur au point de raccordement au réseau. La production vient en déduction de la consommation. Option activée automatiquement pour le type `bidirectional` |
| `--dry-run` | | Affiche les statistiques sans écrire dans la base de données |

### Exemples

```bash
# 30 jours de consommation par quart d’heure
python manage.py generate_metering_data CH1234567890120000000006666665030 consumption \
    --start 2026-01-01 --days 30 --interval 15min

# 90 jours de production solaire par heure
python manage.py generate_metering_data CH9876543210987000000000044440859 production \
    --start 2026-01-01 --days 90 --interval hourly

# 60 jours de données bidirectionnelles (comptage net activé automatiquement)
python manage.py generate_metering_data CH1234567890120000000006666665030 bidirectional \
    --start 2026-01-01 --days 60

# Compteur de consommation avec installation solaire en aval (compteur de raccordement au réseau)
python manage.py generate_metering_data CH1234567890120000000006666665030 consumption \
    --start 2026-01-01 --days 30 --net-metering

# Aperçu sans enregistrement
python manage.py generate_metering_data CH1234567890120000000006666665030 consumption \
    --start 2026-01-01 --days 7 --dry-run
```

Pour exécuter la commande dans Docker, utilisez l’exemple suivant.

```bash
docker compose exec backend python manage.py generate_metering_data \
    CH1234567890120000000006666665030 consumption --start 2026-01-01 --days 30
```

### Profils de données

La commande simule les profils suivants.

- **Consommation** — profil de charge d’un ménage avec des pics le matin et le soir, une faible consommation
  la nuit et des variations entre la semaine et le week-end.
- **Production** — courbe de production solaire en cloche, avec un maximum vers 13 h. La production varie
  selon la saison (plus élevée en été) et des passages nuageux simulés de manière aléatoire.
- **Bidirectionnel** — relevés de consommation et de production. Le comptage net est activé automatiquement.
- **Comptage net (`--net-metering`)** — simule un compteur de raccordement au réseau. La production solaire
  locale compense la consommation. Seule la différence est enregistrée. Les relevés `IN` représentent le
  prélèvement sur le réseau (consommation supérieure à la production) et les relevés `OUT` l’injection
  (production supérieure à la consommation).

Les relevés de compteur en double (même point de mesure, même horodatage et même sens) sont ignorés
automatiquement.

## Restrictions applicables aux corrections

Les relevés individuels et les indications sur leur provenance sont en lecture seule dans l’API et
l’administration Django. Pour corriger une quantité, autorisez explicitement le remplacement des valeurs lors
de l’importation CSV ou utilisez une livraison SDAT de remplacement dont l’horodatage `Creation` est plus
récent. Même plus récente, une livraison initiale (`Status 9`) ne peut pas écraser les valeurs existantes.
Le journal distingue ces livraisons ignorées des doublons.

Le journal SDAT affiche les résultats traduits ainsi que les identifiants, les valeurs et les
emplacements des erreurs XML qui ont été enregistrés. Les anciens journaux peuvent être moins détaillés. Le
texte de diagnostic d’origine reste dans le journal de l’API sans être ajouté en anglais au message traduit.
Pour les anomalies inconnues, un message générique indique le code. Le nom du fichier et le résultat figurent
en premier. Une correction acceptée compte comme une importation réussie. Les modifications des relevés
précèdent le récapitulatif par compteur, les identifiants techniques et les anomalies.

Les livraisons d’annulation ne sont pas prises en charge. À titre exceptionnel, un administrateur peut effacer
les relevés d’un point de mesure sur une période donnée avec **Supprimer les données**. Cette action ne
rétablit pas les valeurs qui avaient été remplacées. Les factures concernées restent à vérifier. Demandez à
votre gestionnaire de réseau des données corrigées avant de relancer l’importation.

Le profil E66 pris en charge exige une résolution explicite de 15 minutes et une position pour chaque
intervalle. Les autres volumes E66 conformes au schéma mais sans résolution, les séries horaires et les
observations par période tarifaire ne sont pas pris en charge. Les valeurs retenues restent disponibles à titre
de justificatif et ne sont pas facturées. Consultez le fichier d’origine importé ou l’archive de la communauté.
Un envoi validé peut faire passer ces valeurs au statut de relevés acceptés. Vous ne pouvez pas les valider
manuellement.

Les tentatives de création, de modification ou de suppression directe de relevés via l’API renvoient le code
`405`. Pour corriger les données, utilisez une importation ou la procédure de suppression protégée. En
production, PostgreSQL est nécessaire pour garantir l’intégrité des corrections et l’unicité des identifiants
en cas d’opérations simultanées.

Si l’énergie et l’intervalle n’ont pas changé, l’écrasement par CSV conserve les informations sur la provenance
des relevés et leur lot d’origine. Si vous modifiez l’énergie ou l’intervalle d’un relevé SDAT, ce relevé est
désormais rattaché au CSV. Sa provenance SDAT est effacée et une livraison SDAT ultérieure ne peut plus le
remplacer. La fenêtre de confirmation vous en avertit avant l’importation. Pour identifier les compteurs dans
un CSV, utilisez leurs identifiants principaux. Les alias SDAT secondaires ne sont pas reconnus.

Le message de fin distingue les nouveaux relevés, les corrections, les valeurs retenues et les fichiers
inchangés. Pour une importation par lot, chaque catégorie a son propre total. La modification ou la suppression
de relevés actualise les signalements sur les factures à vérifier et les contrôles préalables à la facturation.
**Supprimer les données** efface les relevés facturables et les valeurs retenues de la période
sélectionnée et indique séparément le nombre de valeurs supprimées pour chaque catégorie.

Les corrections d’affectations passées sont gérées séparément. Les signalements décrits ici concernent les
importations, les suppressions protégées et les corrections d’horodatage. Ils ne couvrent pas toutes les
modifications des périodes d’affectation. Si vous modifiez une ancienne affectation, vérifiez les périodes de
facturation concernées.

## Étapes suivantes

- **Vérifier la qualité des données :** [Analyse des données de mesure](06-metering-analysis.md)
- **Mettre en place des tarifs :** [Configuration des tarifs](07-tariff-configuration.md)
- **Générer les factures :** [Gestion des factures](09-invoice-management.md)
