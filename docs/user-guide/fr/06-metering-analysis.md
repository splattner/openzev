# Analyse des données de mesure

Dans **Analyse**, repérez vos habitudes de consommation et comparez plusieurs périodes. Sous **Mesures**,
examinez chaque compteur et contrôlez la qualité des données.

## Analyse

Si vous disposez de droits d’administration, de gestion ou de consultation, ouvrez **Bilan énergétique →
Analyse**. Sélectionnez un participant pour examiner sa consommation mesurée. En tant que participant, ouvrez
**Tableau de bord → Analyse** pour consulter vos relevés, y compris votre part des compteurs communs.
L’électricité consommée directement derrière le compteur est exclue.

![Analyse des périodes comparables, de l’injection du RCP et des profils de consommation par jour de la semaine](../screenshots/02e-analysis.png)

### Comparer les mêmes jours de la semaine

Sauf si vous avez déjà choisi des dates, l’analyse porte sur les **28 derniers jours** jusqu’à hier inclus. Les
deux onglets utilisent la même période et le même filtre de participant. Un changement de communauté
réinitialise cette sélection. Choisissez une période de 1 à 100 jours dans le calendrier ou utilisez les
raccourcis **7**, **28** ou **91** jours.

Pour un nombre entier de semaines, la comparaison porte sur les jours qui précèdent immédiatement la période
choisie. Sinon, openZEV recherche la période antérieure la plus proche qui commence le même jour de la semaine
et ne chevauche pas les dates choisies. Les deux périodes figurent au-dessus du résultat.

Par exemple, si vous sélectionnez la période **du 1er au 30 novembre**, chaque comparaison couvre 30 jours.

- **5 semaines plus tôt** — Par défaut, la comparaison porte sur la période du 27 septembre au 26 octobre.
  Chaque lundi est comparé à un lundi.
- **30 jours précédents** — La comparaison porte sur la période du 2 au 31 octobre. Les jours de la semaine
  peuvent différer.
- **52 semaines plus tôt** — Vous comparez les mêmes jours de la semaine à la même saison.

### Quand est-ce que je prélève de l’électricité sur le réseau ?

La vue personnelle présente d’abord votre journée moyenne. Comparez, heure par heure, l’énergie prélevée
sur le réseau et celle fournie par le RCP. Les barres tiennent compte de toutes les heures
enregistrées pendant la période sélectionnée, même si la période de comparaison ne contient aucune donnée. Pour
l’heure où le prélèvement moyen sur le réseau est le plus élevé, le nombre de valeurs utilisées est indiqué.

Dans la vue de la communauté, **Injection · ensemble du RCP** classe les heures selon la médiane de l’énergie
injectée, valeurs nulles mesurées comprises. Ce classement concerne toujours tout le RCP, même si vous
sélectionnez un participant. Les heures avec production mais sans relevé de consommation figurent parmi les
exclusions. Ces profils ne permettent pas de déterminer quelle demande supplémentaire pourrait être couverte ni
à quel coût.

### Comment mes prélèvements sur le réseau ont-ils évolué ?

Vérifiez les dates des deux périodes et le nombre d’heures comparées dans l’en-tête. Un seul relevé suffit pour
prendre en compte une heure, même si des données manquent pour d’autres compteurs ou intervalles. Les heures
sans correspondance sont exclues. Le calendrier comprend aussi les jours en dehors de la période de
participation. Si très peu d’heures sont comparables, sélectionnez **Écart** pour vérifier les dates
disponibles.

Dans la vue de la communauté, le résumé distingue l’effet d’une variation de la consommation de celui d’un
changement de la répartition entre énergie locale et énergie du réseau. Par exemple, si la consommation passe
de 100 à 80 kWh et que la part du réseau reste à 60 %, le prélèvement baisse de 12 kWh. Si la répartition
évolue et ajoute 8 kWh de prélèvement, la baisse nette est de **4 kWh**.

Sélectionnez une heure sous **Principaux écarts de prélèvement** pour consulter les dates, les deux valeurs et
chaque écart. La liste présente les **totaux** et la carte thermique les **moyennes** par jour de la semaine et
par heure. Cliquez sur une heure ou utilisez la touche Tab, les flèches et la touche Entrée. Échap vous ramène
à votre sélection. Un tableau est disponible sous la carte.

Si les relevés de trois lundis à 08:00 sont de 2, 4 et 0 kWh et que le quatrième lundi n’a aucun relevé, la
moyenne est de **2 kWh**. Les rayures et les tirets indiquent les lacunes. En Suisse, le passage à l’heure
d’été supprime une heure. Lors du passage à l’heure d’hiver, la deuxième occurrence de 02:00 ne peut être
comparée qu’à une autre deuxième occurrence de 02:00.

Ouvrez **Comparer les profils horaires** pour examiner les heures communes aux deux périodes ou **12 derniers
mois complets** pour suivre l’évolution sur un an. Si les totaux vous paraissent faibles, vérifiez d’abord le
nombre de jours pour lesquels vous disposez de relevés.

## Estimer vos économies

Ouvrez **Tableau de bord → Économies** ou, si vous gérez également la communauté, **Bilan énergétique →
Économies**. La période de facturation précédente s’ouvre par défaut. Vous pouvez également choisir l’année
dernière, les 12 derniers mois complets ou une période personnalisée de 366 jours maximum. Si vous payez
séparément pour un appartement et une place de parking, par exemple, choisissez quel **Lieu de consommation**
comparer. L’estimation comprend tous ses compteurs personnels et sa part de compteurs communs.

![Estimation des économies à CHF 0.32 par kWh selon la part locale observée, les achats d’électricité sur le réseau et une hausse de 20 points de la part locale](../screenshots/02f-participant-savings.png)

1. Sous **Prix sans RCP**, vérifiez le prix et l’année proposés ou sélectionnez **Mon propre prix**. Si aucune
   référence ne correspond à votre lieu de consommation et à la période, saisissez votre tarif dans **Prix de
   l’électricité sans RCP (CHF/kWh)**. Incluez les frais de réseau variables, les taxes et la TVA. Excluez les
   frais fixes. Pour 32 centimes par kWh, saisissez **0.32**.
2. Indiquez de combien de points de pourcentage vous souhaitez augmenter la part locale. La valeur par défaut
   de **20** fait passer une part de 25 % à 45 %. Une part de 95 % est plafonnée à 100 %. La simulation suppose
   que l’énergie locale supplémentaire est disponible même la nuit.
3. Sélectionnez **Estimer les économies**. Après avoir modifié les dates ou un champ, sélectionnez à nouveau
   **Estimer les économies**.

Chaque ligne correspond à un mois. Pour les périodes plus longues, la dernière ligne indique le total. Dans
l’exemple ci-dessus, le coût estimé avec le RCP est de CHF 230.93. Au prix sans RCP, la même quantité
d’électricité aurait coûté CHF 292.20. L’économie estimée est donc de **CHF 61.27**. Avec davantage d’énergie
locale, le coût estimé passe à CHF 213.50, soit une économie supplémentaire de **CHF 17.43**. Une économie
négative indique un surcoût.

Sur un téléphone, ouvrez **Avec plus d’énergie locale** pour consulter la comparaison mensuelle. Saisissez
**0** pour comparer les coûts avec et sans RCP sans augmenter la part locale. Ouvrez **Électricité achetée en
kWh** pour connaître les quantités prélevées sur le réseau et fournies par le RCP.

S’il manque des relevés, l’estimation indique les mois concernés et ne tient compte que des achats enregistrés.
Les frais fixes, les frais liés à la puissance, les frais ponctuels et la rétribution de l’injection peuvent modifier
le montant de votre facture.

### Choisir un prix de référence

Ouvrez **Prix sans RCP** pour consulter le prix en CHF/kWh de chaque année. La Commission fédérale de
l’électricité [ElCom](https://energy.ld.admin.ch/elcom/electricityprice) compare les prix pour des profils
types de ménages (H1 à H8) et d’entreprises (C1 à C7). Par exemple, **C1** correspond à une très petite
entreprise qui consomme 8 000 kWh par an.

Choisissez un profil proche de votre consommation annuelle et vérifiez sa description. Les profils **H3** et
**H4** correspondent tous deux à une consommation de 4 500 kWh par an. Le ménage H3 dispose d’un chauffe-eau
électrique. Le ménage H4 dispose d’un sèche-linge, mais pas d’un chauffe-eau électrique. L’estimation repose
toujours sur vos achats enregistrés, même si votre consommation diffère de celle du profil.

openZEV propose **H4** lorsqu’il est disponible. Choisissez **Mon propre prix** pour saisir votre tarif réel.
Seuls les profils couvrant toute la période apparaissent. Pour chaque mois, openZEV applique le tarif de
l’année correspondante, TVA comprise, hors frais fixes, frais de comptage et frais liés à la puissance.
Les prix affichés sont arrondis pour faciliter la lecture.

### Comparer les coûts pour un participant

Les administrateurs et les gestionnaires peuvent ouvrir **Bilan énergétique → Économies** et sélectionner un
participant par nom et lieu de consommation. L’estimation utilise uniquement des relevés officiels. Si vous
participez également au RCP, sélectionnez votre propre entrée marquée **Vous** pour voir vos données solaires.

![Comparaison par l’administrateur de l’appartement de Ben avec le profil ElCom H4](../screenshots/02g-managed-savings.png)

### Si vous avez vos propres panneaux solaires

Dans le scénario **Sans RCP**, votre autoconsommation solaire reste inchangée. L’électricité que vous avez dû
acheter en complément est valorisée au prix sans RCP. Avec [vos données énergétiques](20-energy-data.md),
vous pouvez aussi estimer les achats d’électricité sur le réseau que vous avez évités en consommant
directement votre production solaire. Pour les périodes plus longues, ouvrez **Autoconsommation solaire**
pour vérifier les dates et la couverture de chaque mois si les données solaires sont disponibles. Les relevés
de votre compteur solaire et ceux du compteur officiel peuvent couvrir des intervalles différents. Les deux
estimations sont donc présentées séparément.

Par défaut, chaque source doit couvrir au moins 95 % des intervalles attendus sur la période considérée. Si les
données manquent ou sont insuffisantes, un tiret remplace la valeur solaire du mois et le total solaire. Vous
pouvez toujours comparer les achats et vérifier les autres mois.

## Visualiser les données

Ouvrez **Mesures** pour afficher les courbes de consommation et de production de chaque point de mesure.

![Graphiques des données de mesure](../screenshots/05-metering-data.png)

### Filtrer les données affichées

Utilisez les sélecteurs au-dessus du graphique :

| Sélecteur | Objet | Par défaut |
| --- | --- | --- |
| **Point de mesure** | Un compteur ou **Total (tous les compteurs)** | Total communautaire pour les administrateurs, les gestionnaires et les utilisateurs en lecture seule. Les participants avec un compteur le voient automatiquement. |
| **Plage de dates** | Période à afficher | Période de facturation en cours du RCP |
| **Résolution** | Regroupement par heure, jour ou mois | Journalière |

Si un seul compteur vous est affecté, son ID et son type apparaissent sous **Point de mesure**. Si vous en avez
plusieurs, choisissez-en un. Si la communauté n’a encore aucun compteur, les administrateurs, les gestionnaires
et les personnes qui ont accès en lecture seule voient un lien vers **Points de mesure**. Le tableau des
relevés bruts apparaît uniquement lorsque vous sélectionnez un compteur individuel.

Les graphiques individuels présentent tous les relevés enregistrés. Le total de la communauté, les tableaux de
bord et le rapport annuel excluent, comme la facturation, les relevés dont le sens ne correspond pas au type de
compteur. Si les totaux diffèrent, vérifiez le type de compteur et le sens des flux enregistrés.

Pour retrouver ou partager le graphique avec les mêmes dates et le même point de mesure (ou le total de la
communauté), enregistrez son adresse dans vos favoris ou transmettez le lien. L’adresse contient les paramètres
`period_start` et `period_end`. Les anciens liens avec `from` et `to` restent valables et sont actualisés au
prochain changement de période. Vous conservez vos dates personnalisées lorsque vous actualisez la page,
revenez en arrière ou passez du graphique à la qualité des données. Si vous changez de communauté, les dates
restent les mêmes. Une fois la nouvelle liste chargée, la sélection du compteur est effacée s’il n’y figure
pas.

Si le point de mesure sélectionné ne comporte aucun relevé pour la période choisie, mais qu’il en existe pour
d’autres dates, un bouton vous permet d’accéder directement à une période pour laquelle des relevés sont
disponibles.

#### Périodes prédéfinies

Utilisez les raccourcis du sélecteur de dates ou choisissez une période personnalisée.

- **Période actuelle** — période de facturation en cours du RCP
- **Ce mois-ci** / **Mois dernier**
- **Ce trimestre** / **Trimestre dernier**
- **Cette année** / **Année dernière**
- Un calendrier pour choisir les dates de début et de fin

Faites défiler le contenu du sélecteur pour accéder au calendrier. Appuyez sur **Échap** pour fermer le
sélecteur sans modifier les dates.

Lorsque vous choisissez une période, l’adresse de la page est mise à jour. Vous pouvez ainsi partager ou
enregistrer dans vos favoris le lien vers le point de mesure et la période choisis.

#### Résolution

Choisissez **Horaire**, **Journalière** ou **Mensuelle** pour n’importe quelle plage de dates. Le graphique
s’ouvre en mode **Journalière** et conserve votre choix lorsque vous modifiez les dates.

### Affichage des graphiques

Le graphique indique l’énergie en kWh. Lorsque les barres deviennent trop fines, des courbes les remplacent.
Les intervalles sans relevé interrompent les courbes. Survolez ou touchez le graphique pour voir les valeurs
exactes. Zoomez pour distinguer davantage de relevés.

- En **vert**, la consommation (`IN`).
- En **doré**, la production ou l’injection (`OUT`) si le compteur a enregistré de l’énergie sortante pendant
  la période. La légende indique « Production » pour un compteur de production et « Injection » pour un
  compteur bidirectionnel.

Le résumé indique la consommation totale ainsi que la production ou l’injection éventuelle. Seuls les
intervalles avec relevés (heures, jours ou mois) sont pris en compte pour le décompte, la consommation
moyenne et la consommation maximale.

### Zoom

Faites glisser le pointeur sur le graphique pour sélectionner une plage. Relâchez pour zoomer ou appuyez sur
**Échap** pour annuler. Pour fixer les limites sans faire glisser le pointeur, cliquez sur **Choisir la plage**, ajustez **Début**
et **Fin** avec les flèches ou les curseurs, puis appuyez sur **Appliquer**.

Utilisez les loupes pour zoomer ou dézoomer et les flèches à côté des dates pour consulter les relevés
précédents ou suivants. **Tout afficher** rétablit la vue complète du graphique.

Le résumé et les relevés bruts du compteur couvrent toujours la période complète. Le zoom se réinitialise
lorsque vous changez de compteur, de période ou de résolution.

### Tableau des relevés bruts

Sélectionnez un compteur pour afficher **Données brutes par jour**. Chaque ligne indique la consommation,
la production ou l’injection éventuelle et le nombre de relevés. Pour chaque sens, les barres comparent le
total du jour au total journalier le plus élevé de la période. Chaque page couvre jusqu’à 31 jours.

Les deux téléchargements CSV couvrent toutes les pages pour le compteur et les dates sélectionnés. Les
participants ne voient que les relevés de leurs périodes d’affectation.

- **Télécharger les totaux journaliers (CSV)** enregistre la date, la consommation, l’injection ou la
  production d’électricité et le nombre de relevés pour chaque jour avec des relevés.
- **Télécharger les relevés (CSV)** enregistre une ligne par relevé accepté, sur une période de 3 660 jours
  au maximum. Chaque ligne indique le début de l’intervalle en heure suisse avec le décalage par rapport à
  UTC, le sens du flux (`in` pour la consommation, `out` pour l’injection ou la production), l’énergie en kWh,
  la résolution d’origine, la source et le code de qualité. Dans la colonne `condition`, `56` signale une
  estimation. Une cellule vide signifie qu’aucune indication de qualité n’a été fournie. Les
  [valeurs retenues](#valeurs-retenues) sont exclues.

Si Excel place toutes les valeurs dans une seule colonne, utilisez **Données → À partir d’un fichier texte/CSV** et choisissez
la virgule comme délimiteur.

Pour connaître la répartition entre l’énergie locale et celle du réseau, utilisez le fichier CSV
[Données analytiques](21-analytics-and-grafana.md).

Deux indicateurs peuvent apparaître à côté de chaque date :

- **Consommation nulle** — le compteur était affecté à un participant ce jour-là, mais n’a enregistré aucune
  énergie. Cela signale souvent un problème de compteur ou d’importation. Seuls les administrateurs, les
  gestionnaires et les utilisateurs en lecture seule voient cet avertissement, car les participants n’ont pas
  accès aux données des titulaires des affectations. Les compteurs de production ne l’affichent jamais.
- **Valeur négative** — le total journalier de la consommation ou de l’injection est inférieur à zéro, ce qui
  ne devrait pas se produire avec un relevé normal.

Les totaux qui s’écartent nettement de la plage habituelle du compteur apparaissent en **gras**. Sur téléphone,
la mention **Élevé** ou **Bas** remplace la barre sous le total. La liste au-dessus du tableau couvre toutes
les pages. Si plus de trois jours se distinguent, cliquez sur **N jours inhabituels** pour déplier la liste.
Choisissez une date pour consulter les relevés et voir la médiane correspondant à chaque valeur signalée.

openZEV compare séparément la consommation et l’injection (ou la production). Les indicateurs n’ont aucun
effet sur la facturation ni sur les fichiers CSV téléchargés. Chaque comparaison exige au moins 14 jours dont
les totaux sont positifs et les nombres de relevés comparables. Les totaux nuls ou négatifs sont ignorés.
Le seul nombre de relevés ne permet pas de détecter toutes les lacunes. Les indicateurs peuvent changer
selon les dates choisies, surtout si la consommation ou la production varie d’une saison à l’autre.

Cliquez sur une date pour afficher le détail de la journée. Vous pouvez déplier plusieurs jours à la fois.
Chaque journée présente un graphique et un tableau avec une ligne par heure. Pour les relevés par quart
d’heure, le tableau comporte quatre colonnes et le total de l’heure (Σ). Une cellule vide indique un relevé
manquant. Le tableau permet de repérer une valeur inhabituelle qui passerait inaperçue dans le graphique des
données agrégées.

Si le compteur mesure à la fois la consommation et la production ou l’injection, les deux totaux journaliers
apparaissent en haut. Utilisez les deux boutons au-dessus du tableau pour choisir les relevés à afficher. Le
détail de la journée signale aussi les relevés négatifs et les doublons (même horodatage et même sens).

Les relevés sont regroupés par jour civil en heure suisse, comme pour la facturation et les tarifs. La journée
du passage à l’heure d’été compte 92 quarts d’heure et la ligne de 02:00 reste vide. Au passage à l’heure
d’hiver, la journée en compte 100. Chaque cellule de 02:00 à 02:45 regroupe deux relevés. Ouvrez-la pour voir
les deux valeurs avec leur décalage par rapport à UTC.

### Qualité des relevés

Ouvrez le détail d’une cellule pour consulter la qualité enregistrée pour le quart d’heure concerné. Chaque
valeur estimée est signalée séparément, même si les autres valeurs de l’heure sont de qualité différente.

| Marqueur | Signification |
| --- | --- |
| *(sans symbole ≈)* | Aucune estimation n’est signalée. Consultez le détail de l’intervalle pour vérifier la qualité enregistrée. |
| **≈** | La valeur de remplacement est une estimation (condition SDAT-CH `56`). Elle compte tout de même pour la facturation. |
| **·2** | La cellule additionne plusieurs relevés correspondant à la même heure suisse, par exemple entre 02:00 et 02:45 le jour du passage à l’heure d’hiver. |

Cliquez sur une cellule pour ouvrir le **Détail de l’intervalle**. Chaque relevé y figure avec son horodatage
en heure suisse et le décalage par rapport à UTC, sa valeur, sa qualité (**Sans indication**, **Estimée**,
**Provisoire** ou **Condition `<code>`** pour un code inconnu) et le code enregistré. Le tableau restitue la
qualité enregistrée sans la réinterpréter et ne change rien à la facturation.

### Valeurs retenues

Les valeurs SDAT-CH provisoires (`21`) ou communiquées à titre indicatif ne sont pas facturables. openZEV les
conserve en quarantaine, séparément des relevés acceptés. Sous le tableau des données brutes, ouvrez
**Relevés en quarantaine** pour consulter la liste paginée du compteur et de la période sélectionnés.
La rubrique reste masquée si la liste est vide.

| Colonne | Signification |
| --- | --- |
| **Début de l’intervalle** | Compteur et horodatage en heure suisse avec décalage par rapport à UTC, pour distinguer les intervalles qui se répètent au passage à l’heure d’hiver. |
| **Sens** | Consommation (IN) ou production / injection d’électricité (OUT) |
| **Valeur exclue (kWh)** | Quantité d’énergie en quarantaine, exclue des totaux |
| **Qualité** | L’état stocké et sa signification |
| **Relevé actuellement accepté** | Valeur acceptée pour le même intervalle à la date de consultation ou mention **Aucun relevé accepté**. Une valeur acceptée de `0.0000` apparaît comme un zéro. |
| **Objet de la livraison** | Énergie de facturation (`E88`) ou livraison à titre informatif (`C38`). La qualité est indiquée séparément. |
| **Source** | Identifiants de la livraison et du document, s’ils sont disponibles, et date de création de la livraison. |
| **Enregistrée** | Date à laquelle openZEV a enregistré la valeur retenue. Cette date est conservée si une livraison ultérieure met la valeur à jour. |

Les valeurs retenues ne contribuent jamais aux totaux de consommation, d’injection ou de facturation. Elles ne
remplacent pas un relevé accepté pour le même intervalle. Si les deux existent, les deux s’affichent. Les
livraisons suivantes peuvent remplacer les valeurs retenues ou les faire passer au statut de valeurs acceptées.
Le journal affiche les valeurs encore retenues pour ce lot et les totaux calculés lors de l’importation. Voir
[Valeurs retenues non facturables](05-metering-import.md#valeurs-retenues-non-facturables).

## Consulter la qualité des données

Dans l’onglet **Qualité des données**, laissez le champ **Point de mesure** vide pour afficher tous les
points auxquels vous avez accès. Sélectionnez un point pour en vérifier la couverture et repérer les lacunes.

### Cartes récapitulatives

En haut, trois cartes résument la période sélectionnée :

| Carte | Part des jours complets |
| --- | --- |
| 🟢 Complet | 100 % |
| 🟡 Partiel | Au moins 50 % mais moins de 100 % |
| 🔴 Lacunes importantes | Moins de 50 %, y compris les points de mesure sans relevé |

Le pourcentage indique la proportion de **jours complets**. Si un compteur transmet chaque jour 95 des 96
relevés attendus, il affiche 0 % de jours complets. La colonne **Lacunes** signale chacun de ces jours comme
incomplet.

Chaque carte sert aussi de filtre. Cliquez sur une carte pour limiter le tableau au niveau de gravité
correspondant. Cliquez une deuxième fois pour retirer le filtre. La couleur du nombre indique la gravité. Une
bordure signale le filtre actif. Au clavier, utilisez la touche **Tab** pour atteindre une carte et **Entrée**
ou la **barre d’espace** pour l’activer.

Si aucun point de mesure ne correspond à votre sélection, suivez le lien **Points de mesure** pour consulter
l’inventaire. Les gestionnaires peuvent y ajouter des points de mesure. Si vous disposez d’un accès en lecture
seule, demandez à un gestionnaire de les ajouter. Un point de mesure existant sans relevé figure sous **Lacunes
importantes**.

### Tableau d’état

Dès que le tableau contient deux lignes, cliquez sur un en-tête de colonne pour trier. **Statut** affiche
d’abord les problèmes les plus graves. **Lacunes** classe les lignes selon le nombre total de jours manquants
et de jours incomplets, par ordre décroissant. Si un filtre réduit la liste à une ligne, les commandes de tri
disparaissent. L’ordre est conservé lorsque vous retirez le filtre.

| Colonne | Affiche |
| --- | --- |
| **ID du point de mesure** | Cliquez sur l’identifiant pour ouvrir l’onglet **Graphiques** de ce compteur pour la même période. |
| **Participant** | Dernier titulaire du point de mesure pendant la période sélectionnée, ou **Sans affectation** si le point n’a été affecté à personne pendant toute cette période. |
| **Jours complets** | Pourcentage de jours complets, arrondi à l’entier inférieur. |
| **Statut** | 🟢 Complet, 🟡 Partiel, 🔴 Lacunes importantes |
| **Lacunes** | Cliquez sur les nombres pour connaître les dates des jours manquants ou incomplets. |

La fenêtre indique le compteur et son titulaire pour la période choisie. Elle affiche les trois premières
plages de données manquantes. Cliquez sur **N lacunes supplémentaires** pour voir les autres. **Accéder aux
imports** ouvre l’onglet **Historique des imports** en conservant la période et les filtres. Les gestionnaires
peuvent importer un fichier couvrant les dates concernées pour plusieurs compteurs à la fois. En lecture seule,
vous pouvez consulter l’historique et demander à un gestionnaire d’importer les données.

Deux avertissements supplémentaires peuvent apparaître sous le statut d’un compteur, indépendamment de sa
couverture :

- **Des périodes d’affectation se chevauchent.** Vérifiez et corrigez les dates des deux affectations du point
  de mesure pour assurer une facturation correcte.
- **Relevés non facturés faute d’affectation** — L’avertissement indique le nombre de relevés et de jours
  concernés. Voir
  [Incidence de la qualité des données sur la facturation](#incidence-de-la-qualité-des-données-sur-la-facturation).

### Détection des lacunes

Le contrôle porte sur chaque jour de la période en heure suisse, même si le compteur n’est pas affecté. Une
**journée manquante** ne comporte aucun relevé accepté. Une **journée partielle** comporte trop peu de relevés
ou des intervalles différents. Un zéro mesuré compte comme un relevé. Le contrôle repose sur le nombre de
relevés. Un relevé supplémentaire à une heure inattendue peut donc masquer un intervalle manquant.

| Intervalle enregistré | Jour ordinaire | Passage à l’heure d’été | Passage à l’heure d’hiver |
| --- | ---: | ---: | ---: |
| 15 minutes | 96 | 92 | 100 |
| 1 heure | 24 | 23 | 25 |
| 1 jour | 1 | 1 | 1 |

Par exemple, un compteur qui mesure l’énergie par quart d’heure transmet 48 relevés le 6 janvier et aucun
le 7 janvier. Si tous les autres jours sont complets, la couverture de janvier est de **93 %** (29 jours
sur 31). openZEV arrondit le pourcentage à l’entier inférieur. Sous **Lacunes**, le 6 janvier apparaît
comme partiel et le 7 janvier comme manquant.

Un compteur bidirectionnel peut transmettre une seule valeur par intervalle, dont le sens change selon le flux
d’énergie. Si, au cours d’une journée, des relevés existent simultanément dans les deux sens, chaque sens doit
avoir le nombre complet de relevés pour la journée. Si un seul sens apparaît sur toute la journée, openZEV ne
peut pas déterminer si un deuxième flux était attendu. Vérifiez le fichier d’origine si vous attendez les deux.

Si des **relevés horaires importés depuis un fichier CSV** ont été enregistrés avec un intervalle de 15
minutes, les jours concernés apparaissent comme incomplets (24 relevés sur 96 un jour ordinaire). Sélectionnez
le point de mesure, choisissez [Télécharger les relevés (CSV)](#tableau-des-relevés-bruts) et comparez la
colonne `resolution` avec le fichier d’origine. Si l’intervalle est incorrect, consultez
[Corriger les anciennes importations de relevés horaires](05-metering-import.md#corriger-les-anciennes-importations-de-relevés-horaires).

### Alertes pour les gestionnaires

Chaque jour à 8 h, heure suisse, openZEV recherche les journées entières sans relevé. La
[cloche](22-notifications.md#journées-sans-relevé) signale les nouvelles lacunes, que vous importiez les
données chaque jour, chaque semaine ou chaque mois.

- **Il manque les relevés d’un compteur.** openZEV signale la lacune si un autre compteur du RCP a fourni
  des relevés pour cette journée ou si au moins un compteur du RCP, même le compteur concerné, en a fourni
  pour une journée ultérieure. Vous disposez d’au moins deux jours complets pour importer les relevés.
- **Aucun compteur n’a fourni de nouveaux relevés.** openZEV considère que la livraison est encore attendue.
  Il signale le retard 45 jours après la première journée sans relevé.

Le contrôle porte sur 62 jours au maximum. Seuls les jours où le point de mesure était affecté à un
participant à facturer sont pris en compte. Le tableau ci-dessus peut donc indiquer davantage de lacunes. Il recense
aussi les journées incomplètes. Un seul relevé dans la journée suffit à éviter une alerte. Avant la
facturation, vérifiez ces journées sous **Qualité des données**.

Vous recevez une seule notification par RCP pour l’ensemble des points concernés. Si une lacune persiste,
openZEV ne la signale pas à nouveau. Le contrôle ne modifie ni les relevés ni les factures.

Pour recevoir aussi un e-mail, cochez **Me signaler par e-mail les nouvelles lacunes dans ce RCP** sous le
tableau de la page **Qualité des données**. Ce choix vaut pour votre compte et ce RCP, dès la prochaine
lacune. Si vous modifiez votre adresse e-mail, cochez à nouveau la case. L’e-mail est rédigé dans la langue
de facturation du RCP. L’[envoi d’e-mails](10-email-configuration.md#alertes-sur-les-relevés-manquants)
doit être configuré.

## Résoudre les problèmes de qualité des données

### Lacunes importantes pour plusieurs compteurs

**Causes possibles**

- Données de mesure non encore importées
- Aucun relevé reçu pour ce point de mesure, par exemple s’il vient d’être créé et qu’aucune importation ne le
  couvre encore
- Relevés enregistrés avec un intervalle incorrect

**Marche à suivre**

1. Vérifiez sous **Points de mesure** que le point existe et qu’il est actif.
2. Consultez l’[historique des importations](05-metering-import.md) pour vérifier si les relevés ont bien été
   importés.
3. Comparez l’intervalle des relevés bruts avec celui du fichier d’origine.

### Couverture partielle

**Causes possibles**

- Dysfonctionnement du compteur ou coupure de courant
- Envoi du fichier interrompu
- Format des horodatages mal interprété lors de l’importation

**Marche à suivre**

1. Demandez aux participants de vérifier l’état du compteur.
2. Consultez le journal d’importation pour analyser les erreurs.
3. Réimportez les relevés concernés avec le bon format d’horodatage.

### Hausses ou baisses soudaines

Dans le [tableau des relevés bruts](#tableau-des-relevés-bruts), cliquez sur la date et comparez les relevés
de chaque intervalle à ceux des jours voisins. La recharge d’une voiture ou une journée ensoleillée peuvent
expliquer un total inhabituel. À l’inverse, un pic de courte durée peut passer inaperçu dans un total
journalier. Vérifiez les valeurs inhabituelles à la source avant de les corriger.

## Incidence de la qualité des données sur la facturation

Les relevés manquants déclenchent un avertissement, mais vous pouvez tout de même générer les factures. **Des
intervalles différents bloquent la facturation** tant que les relevés de consommation et de production utilisés
pour la période n’ont pas tous le même intervalle.

Les contrôles préalables à la facturation et le tableau des factures recherchent les lacunes uniquement pour
les jours où le point de mesure était affecté à un participant. **Qualité des données** vérifie tous les jours
de la période sélectionnée, y compris les jours sans affectation.

Vérifiez les lacunes avant d’approuver les factures. Des relevés de consommation manquants peuvent réduire
la facture d’un participant. Des relevés de production manquants peuvent réduire la part d’énergie locale
attribuée à chacun. Si vous importez des corrections, examinez les factures concernées.

## Étapes suivantes

- **Corriger les problèmes d’importation :** [Importation des données de mesure](05-metering-import.md)
- **Définir les détails du point de mesure :** [Points de mesure](04-metering-points.md)
- **Configurer les tarifs :** [Configuration des tarifs](07-tariff-configuration.md)
- **Générer les factures :** [Gestion des factures](09-invoice-management.md)
