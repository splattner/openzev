# Configuration des tarifs

Dans **Tarifs → Composantes tarifaires**, [créez un tarif](#créer-un-tarif) ou
[importez ceux du gestionnaire de réseau](#importer-les-tarifs-du-gestionnaire-de-réseau).

- Lors d’une importation, vérifiez les prix et la [répartition des frais fixes](#choisir-le-mode-de-facturation-des-frais)
  dans l’aperçu avant de confirmer.
- Pour un tarif saisi manuellement, vérifiez les dates et les [périodes tarifaires](#périodes-tarifaires)
  dans le formulaire avant de cliquer sur **Créer le tarif**.
- Pour un changement de prix, [ajoutez une version](#ajouter-une-version) au tarif existant.

[Vérifiez la couverture de la période de facturation](#comparer-les-dates-de-validité-pour-une-période-de-facturation).
Ouvrez **Évolution des prix** pour examiner le prix total au fil du temps.

![Page Tarifs](../screenshots/07-tariffs.png)

Sélectionnez un en-tête de colonne pour trier les tarifs au sein de chaque catégorie. **Prix** retient le prix
en CHF le plus bas de toutes les périodes tarifaires et place les prix indisponibles à la fin. **Unité** trie
les tarifs par kWh, par mois ou par année. La colonne **Application** peut indiquer plusieurs horaires et ne
permet pas le tri.

Sur petit écran, la liste s’affiche sous forme de cartes sans option de tri. Dans l’aperçu d’une importation,
le tri conserve vos sélections et les modes de facturation choisis.

## Qu’est-ce qu’un tarif ?

Un **tarif** définit la manière de facturer l’énergie aux participants.

Chaque tarif comporte les éléments suivants.

- une **catégorie** — **Énergie**, **Frais de réseau**, **Taxes** ou **Tarif de mesure**. La catégorie détermine le regroupement des lignes sur la facture.
- un **mode de facturation** — prix par kWh (*Par énergie (kWh)*), *Pourcentage du prix total de l’électricité du réseau*, *Part fixe
  du producteur* pour l’énergie locale ou forfait (mensuel, annuel, par point de mesure ou réparti entre les
  participants).
- pour les tarifs au kWh, un **type d’énergie** qui précise à quelle énergie s’applique le prix.
  - **Local** — énergie produite et consommée dans la communauté, par exemple l’énergie solaire.
  - **Réseau** — énergie prélevée sur le réseau externe.
  - **Injection** — rétribution de l’énergie injectée.

La liste comporte une ligne par tarif. Le premier groupe, sans titre, affiche les versions en vigueur
aujourd’hui. **À venir** regroupe les tarifs qui ne sont pas encore entrés en vigueur, par exemple le tarif du
réseau de l’année prochaine après son importation. Développez **Tarifs terminés** pour consulter un ancien
tarif ou corriger une date de fin saisie par erreur.

Si une nouvelle version est déjà prévue pour un tarif en vigueur, elle figure sous les dates de validité.
Lorsque seuls les prix changent, vous voyez par exemple *Dès le 01.01.2027 : 0.315 par kWh (+6,8 %)*. Les
variations figurent entre parenthèses, une par période tarifaire, dans l’ordre des prix. Si les périodes
changent aussi, vous voyez *Prix et horaires changent dès le 01.01.2027*. Cliquez sur cette indication
pour ouvrir la future version. Si vous suivez un lien vers une ancienne version d’un tarif terminé, la rubrique
**Tarifs terminés** se déploie automatiquement.

Si la communauté répercute la TVA en amont, une note précise que les prix affichés sont hors TVA.
Sur la facture, openZEV intègre cette TVA aux prix des composantes concernées, sans ligne de TVA distincte.

Comme dans l’aperçu PDF, chaque catégorie a sa propre carte avec une ligne par tarif.

- **Tarif** — le nom et la première ligne de la note. Une icône indique le type d’énergie (une prise pour
  le réseau, un panneau solaire pour l’énergie locale, une flèche pour l’injection). Survolez l’icône pour
  afficher le type d’énergie.
- **Application** — horaires de chaque période tarifaire (par exemple *Heures pleines (HP) lun.–ven.,
  07:00–21:00*, une ligne par période tarifaire), le pourcentage et le prix du réseau utilisé comme base (avec
  « moyenne de base incomplète » lorsque la couverture dynamique est partielle), ou la base de répartition des
  frais
- **Prix (CHF)** et **Unité** — le taux de la version affichée, par kWh, par mois ou par an
- **Validité** — les dates de la version : depuis quand elle s’applique (*depuis le 01.07.2026*), jusqu’à
  quand (*jusqu’au ...*), à partir de quand elle s’appliquera (*dès le 01.01.2027*, avec l’année en gras, et le
  mois aussi quand elle commence cette année), ou quand elle a pris fin (*terminé le …*)

Si une période tarifaire n’a pas de nom, sa plage horaire ne s’affiche qu’une fois. Pour les heures pleines,
les heures creuses ou une période personnalisée, laissez les deux heures vides si la période doit couvrir
les heures restantes. La mention **toutes les
autres heures** indique que la période s’applique aux heures que les autres périodes ne couvrent pas pour
les mois et jours de semaine choisis. Pour « HP du lundi au vendredi de 07:00 à
21:00, HC le reste du temps », saisissez uniquement la plage HP. Une seule période sans horaire est admise par
saison et par jour de semaine.

Si aucune période ne couvre certaines heures et qu’aucune période sans horaire ne les englobe, openZEV applique
le prix d’une autre période de la même saison (ou du même tarif si aucune saison ne correspond). Le volet de
détail et le formulaire indiquent les heures concernées et le prix retenu. Par exemple, aucun tarif n’est
défini spécifiquement pour les heures de minuit à 7 h et de 21 h à minuit chaque jour, ni de 7 h à 21 h
le samedi et le dimanche. Pour toutes ces heures, openZEV applique le prix des heures pleines, soit
CHF 0.295/kWh. Si plusieurs périodes couvrent la même heure, un avertissement le signale. La première
s’applique.

En tant que gestionnaire, choisissez **Ajouter une période tarifaire pour ces heures** sous l’avertissement
puis saisissez un prix. Le formulaire présélectionne les jours de semaine et les mois concernés et laisse les
heures vides pour couvrir toutes les heures restantes. Si cette option entre en conflit avec une autre période
sans horaire, le bouton n’apparaît pas. Ajoutez ou modifiez alors une période vous-même. Pendant la saisie, le
formulaire indique si la version couvre toutes les heures de l’année. Pour une version valable quelques
semaines, le contrôle se limite aux jours où elle peut s’appliquer.

Les avertissements à côté du nom signalent un intervalle entre deux versions, un échec de la récupération des prix
ou des **Heures sans période tarifaire** facturées au prix de remplacement (voir ci-dessous). Les lignes des
**Tarifs terminés** restent lisibles en gris. Cliquez sur une ligne pour ouvrir le volet de détail à côté de la
liste. Vous y trouverez **Modifier** et les autres actions. Depuis **À venir**, le volet s’ouvre sur la future
version. Sur un téléphone ou dans une petite fenêtre, le volet occupe tout l’écran. Pour revenir à la liste,
utilisez **X** ou le bouton **Retour** du navigateur.

La liste s’affiche une fois la communauté chargée. Si le chargement échoue, cliquez sur **Réessayer**. Si
l’actualisation échoue pendant une modification, cliquez sur **Réessayer** dans l’avertissement. Votre brouillon
reste ouvert. Si l’enregistrement réussit mais que la liste ne peut pas être actualisée, cliquez sur
**Réessayer** avant de modifier un tarif existant.

## Comparer les dates de validité pour une période de facturation

Dans l’onglet **Composantes tarifaires**, faites défiler la page jusqu’au graphique **Validité par période
de facturation**, sous la liste.
Le graphique commence par la période de facturation en cours. Utilisez les flèches pour changer de période ou
choisissez-en une récente dans le menu. La liste ci-dessus reste inchangée.

Chaque barre représente un tarif. Vous pouvez ainsi repérer une taxe manquante même si une autre reste en
vigueur. Les rayures et une étiquette **Lacune** marquent les dates entre les versions.
L’espace vide avant le début ou après la fin d’un tarif est normal. Faites défiler latéralement si les barres
ont besoin de plus d’espace pour afficher les versions courtes.

Sélectionnez un nom souligné ou une plage de dates pour vérifier les prix et les périodes tarifaires de cette
version. Si la lacune couvre toute la période, cliquez sur **Voir la version précédente** pour consulter
la dernière version en vigueur avant cette lacune.

## Créer un tarif

En tant que **gestionnaire**, ouvrez **Tarifs**. Les formulaires de création et de modification s’ouvrent
dans le volet de détail.

Si vous quittez un formulaire modifié (**×**, **Annuler**, **Échap**, **Retour**, rechargement ou choix
d’un autre tarif ou d’une autre version), openZEV demande confirmation. **Continuer la modification**
conserve vos saisies et votre sélection.

Un changement de communauté demande aussi confirmation si vous avez des modifications en attente ou si
l’enregistrement est en cours. Si vous changez de communauté ou perdez vos droits de modification, le volet
et les fenêtres d’importation ou de confirmation de suppression se ferment.

1. Cliquez sur **Nouveau tarif**.
2. Saisissez les informations suivantes.
   - **Nom** — nom du tarif imprimé sur les lignes de la facture, par exemple « Solaire local ».
   - **Catégorie**, **Mode de facturation** et, pour les tarifs par kWh, **Type d’énergie** (voir plus haut).
   - **Notes** (facultatif).

3. Définissez la période de validité.
   - **Début de validité** — date de début.
   - **Fin de validité** — laissez ce champ vide si vous ne connaissez pas encore la date de fin.

   > Si le prix change, choisissez [Planifier un changement de prix](#ajouter-une-version). Vous conserverez l’historique sans modifier la version en vigueur ni créer un deuxième tarif.

4. Selon le tarif, configurez la [part fixe du producteur](#part-fixe-du-producteur), le montant fixe des
   frais, le **Pourcentage initial (%)** ou, pour un tarif au kWh, la
   [source de prix dynamique](#tarifs-dynamiques) éventuelle. Le pourcentage initial s’applique d’abord à toute
   la journée. Vous pourrez ensuite définir des périodes tarifaires par tranche horaire. Voir
   [Pourcentage du prix total de l’électricité du réseau](#pourcentage-du-prix-total-de-lélectricité-du-réseau).

5. Pour un tarif **Par énergie (kWh)** sans source dynamique, définissez les **Périodes tarifaires**
   directement dans le formulaire. Cliquez sur **Ajouter une période tarifaire**, saisissez le prix, les
   heures, les jours de la semaine et les mois, puis cliquez sur **Conserver la période tarifaire**. Vous
   pouvez modifier ou supprimer une période avant d’enregistrer le tarif. Le formulaire signale les heures qui
   ne sont couvertes par aucune période. Voir [Périodes tarifaires](#périodes-tarifaires).

   ![Formulaire de création avec les périodes d’heures pleines et d’heures creuses avant l’enregistrement](../screenshots/07f-tariff-create-bands.png)

6. Cliquez sur **Créer le tarif**. openZEV enregistre le tarif avec toutes ses périodes. Si le serveur refuse
   une période, rien n’est enregistré. Le motif du refus apparaît sur la ligne concernée. Corrigez la période,
   puis enregistrez à nouveau le tarif. Une fois créé, le tarif s’ouvre dans le volet.

   Si vous créez un tarif au kWh sans période tarifaire, aucun prix ne s’applique tant que vous n’avez pas
   ajouté de [période tarifaire](#périodes-tarifaires). Un tarif en pourcentage comprend dès sa création une
   période à taux unique. Vous pouvez ensuite en ajouter d’autres.

## Importer les tarifs du gestionnaire de réseau

Les gestionnaires de réseau suisses publient chaque année leurs tarifs dans un format lisible par machine (art.
7b, al. 1, OApEl). Pour préparer les tarifs de l’année prochaine, indiquez l’adresse de ce fichier dans openZEV. Vous
pourrez vérifier exactement ce qui sera créé avant de confirmer l’importation.

### Lancer l’importation

1. Allez dans **Tarifs** et cliquez sur **Importer les tarifs du gestionnaire de réseau**.
2. Collez l’**URL du fichier tarifaire**. Il s’agit généralement d’un fichier `.json` accessible depuis la page
   des tarifs de votre gestionnaire de réseau. Si vous avez déjà enregistré cette adresse sous **Paramètres →
   Raccordement au réseau → URL du fichier tarifaire**, le champ est prérempli.
3. Cliquez sur **Lire le fichier**. **Rien n’est encore enregistré.** Le tableau présente tous les tarifs du
   fichier et indique le **Statut** de chaque ligne.
4. Vérifiez la sélection proposée. Toutes les lignes ne sont pas cochées d’office. Le fichier peut contenir
   bien plus de tarifs que ceux qui s’appliquent à votre RCP. Cochez les tarifs dont vous avez besoin.
   **Sélectionner les tarifs standard** coche uniquement les tarifs
   que le gestionnaire de réseau a désignés comme produit standard. Il se peut par exemple que seules quatre
   lignes sur 35 concernent votre RCP. Si le fichier contient les tarifs de plusieurs années, par exemple ceux
   de l’année en cours et de l’année prochaine, filtrez la liste par année. À chaque changement d’année, la
   sélection revient aux tarifs standard de l’année choisie.
5. Cliquez sur **Importer N tarifs**. Le bouton indique le nombre de tarifs sélectionnés.

En cas de problème, consultez la [signification des statuts](#signification-des-statuts) et le
[diagnostic de l’importation](#diagnostic-de-limportation).

Laissez la case **Mémoriser cette adresse pour les tarifs de l’année prochaine** cochée pour enregistrer l’URL
dans les paramètres du RCP. Vous pourrez ainsi actualiser les tarifs en un clic l’année suivante.

### Comparer votre sélection avec les prix de l’ElCom

L’aperçu compare votre sélection au prix du produit standard de votre gestionnaire de réseau
[publié par l’ElCom](https://energy.ld.admin.ch/elcom/electricityprice) pour le profil de consommation H4
dans votre commune. Il répartit les frais de base mensuels sur une consommation annuelle de 4 500 kWh.
Les deux prix s’entendent hors TVA et hors frais de mesure.

Le contrôle du supplément perçu sur le réseau compare les coûts de l’énergie et du réseau hors redevances
régionales. Si l’écart correspond à peu près au supplément fédéral de l’année concernée, vérifiez si le prix du
réseau inclut bien ce supplément. L’aperçu ne modifie jamais les prix importés.

La comparaison n’est possible que si le gestionnaire de réseau, le numéro postal et l’année tarifaire
concordent et que les prix sont uniformes et valables sans restriction toute l’année.

### Un tarif publié peut donner lieu à deux tarifs

Un tarif peut comprendre un **prix de base mensuel** (Grundpreis) et une **composante variable par kWh**
(Arbeitspreis). Ici, les deux composantes concernent l’utilisation du réseau. Comme chaque tarif openZEV
ne permet qu’un seul mode de facturation, l’importation crée alors **deux tarifs**.

```
Netznutzung Basis (Grundpreis)     CHF 7.00/mois
Netznutzung Basis (Arbeitspreis)   CHF 0.284/kWh
```

Lors de l’importation, openZEV ajoute « Grundpreis » ou « Arbeitspreis » au nom du tarif. Ces mentions figurent
aussi sur les lignes de la facture.

### Choisir le mode de facturation des frais

Le fichier indique le prix de base en CHF par mois. La personne qui doit le payer dépend du contrat conclu avec
le gestionnaire de réseau. Pour chaque ligne de frais, choisissez le mode de facturation sous **Facturé
comme**.

| Facturé comme | Quand choisir cette option |
| --- | --- |
| **Frais mensuels répartis entre les participants** *(par défaut)* | Le gestionnaire de réseau facture le raccordement une seule fois au RCP ou au RCPv. Les participants se partagent ce montant. |
| **Frais mensuels** | Chaque participant doit payer le montant entier, par exemple pour des frais de gestion individuels. |
| **Frais mensuels par point de mesure** | Le gestionnaire de réseau facture chaque point de mesure séparément, par exemple pour la mesure. |

> **Contrôlez la facture du gestionnaire de réseau.** Si le raccordement est facturé une seule fois, choisir
> **Frais mensuels** multiplie le montant par le nombre de participants. La présence de plusieurs compteurs
> dans un RCPv ne justifie pas ce choix.

### Signification des statuts

| Statut | Signification | Importé ? |
| --- | --- | --- |
| **Nouveau** | Ce tarif n’existe pas encore dans la communauté. | Oui |
| **Nouvelle version** | Le tarif existe et le fichier indique un prix applicable à une date ultérieure. Voir [Versions d’un tarif](#versions-dun-tarif). | Oui |
| **Déjà importé** | Une version du tarif commence déjà à cette date, par exemple à la suite d’une importation précédente. | Non |
| **Conflit de nom** | Un tarif porte le même nom mais sa catégorie ou son type d’énergie diffère. openZEV ne peut pas résoudre ce conflit automatiquement. | Non |
| **Non pris en charge** | openZEV ne peut pas importer ce tarif. La ligne en indique la raison. | Non |

Seules les lignes **Nouveau** et **Nouvelle version** peuvent être cochées.

### Importer le document de l’année suivante

Vous pouvez répéter l’importation chaque année. Si vous importez deux fois le même fichier, aucun doublon n’est
créé.

- Les lignes portant la mention **Déjà importé** restent inchangées.
- Si un nouveau prix s’applique à une date ultérieure, la ligne indique **Nouvelle version**. En cas de
  chevauchement, la version existante prend fin la veille de l’entrée en vigueur de la nouvelle.
- **Si vous avez renommé un tarif après l’importation**, openZEV le reconnaît grâce à la référence du prix
  publié qu’il a enregistrée. Le message *Sera ajouté à « votre nom »* indique que la nouvelle version sera
  rattachée au tarif renommé. Le nom choisi est conservé.
- **Le mode de facturation des frais est conservé.** Même si le fichier de l’année suivante propose à nouveau
  le mode par défaut, openZEV reprend votre choix et accepte la ligne.

### Éléments exclus de l’importation

L’aperçu précise pour chaque ligne exclue pourquoi elle ne peut pas être importée.

- **Tarif de puissance** (CHF/kW) — openZEV ne facture pas la puissance appelée et ne dispose pas des données
  de mesure correspondantes.
- **Frais pour l’énergie réactive** (CHF/kVarh).
- **Remboursements de la rémunération pour l’utilisation du réseau liés au stockage.**
- **Tarif dynamique sans URL permettant de récupérer les prix** ou composante sans prix de l’énergie facturable
  en CHF/kWh. Les composantes de comptage V2 sont prises en charge lorsqu’elles comportent un prix de
  l’énergie.
- Prix négatifs ou exprimés dans une unité incompatible. Les prix de l’énergie doivent être en CHF/kWh et les
  prix de base en CHF/mois.

Si le prix publié contient plus de décimales qu’openZEV ne peut en enregistrer, il est arrondi. La ligne
concernée le signale.

### Tarifs dynamiques

Certains gestionnaires de réseau publient une URL qui fournit un nouveau prix tous les quarts d’heure. Si vous
importez ce tarif, openZEV le relie à la source de prix au lieu de créer des périodes à prix fixe. Il récupère
les prix à intervalles réguliers et applique à chaque relevé le prix en vigueur au moment de la mesure, même
s’il est négatif.

![Détail d’un tarif dynamique et informations sur sa source](../screenshots/07d-tariff-dynamic-source.png)

- Dans l’aperçu de l’importation, le badge **Dynamique** identifie les lignes concernées. Comme les prix ne
  sont pas encore connus, l’aperçu indique l’URL qui servira à les récupérer.
- Le fichier n’indique pas quel *produit* de la source utiliser. Certains gestionnaires de réseau comme Groupe
  E proposent plusieurs produits à des prix très différents. Saisissez le nom du produit voulu dans l’aperçu.
  Laisser le champ du produit vide lorsqu’il est visible revient à accepter explicitement le produit par défaut
  du service. Les noms de produits V2 obtenus lors de la détection automatique sont enregistrés avec la source.
- Sous **Tarifs**, la colonne **Application** indique **Dynamique, moyenne** et les dates prises en compte dans
  le calcul du prix moyen (les 30 derniers jours). La période de validité du tarif figure dans la colonne
  **Validité**. Si la dernière récupération automatique a échoué, la mention **Échec de la récupération des
  prix** apparaît à côté du nom. L’infobulle en précise la cause.
- Dans le formulaire de modification d’un tarif d’énergie, vous pouvez aussi lui associer manuellement une
  source dynamique existante, par exemple une source créée lors d’une importation précédente.

Les gestionnaires peuvent choisir une source partagée existante ou créer une nouvelle source à partir du
formulaire de tarif énergétique. Les utilisateurs en lecture seule peuvent consulter les sources liées et
l’historique des prix. Cliquez sur un tarif dynamique. Le volet affiche le nom de la source, l’état de la
récupération et la date de la dernière récupération réussie. Vous y trouverez aussi l’adresse du service,
le protocole, le produit, la période couverte par les prix enregistrés et le nombre d’utilisations sur toute
la plateforme.

Sous les informations sur la source, le volet présente les prix récupérés pour les 30 derniers jours de
validité du tarif. Selon la largeur de l’écran, le graphique indique jusqu’à six dates, en heure suisse. Si des
prix manquent pour une période déjà écoulée, le résumé précise les dates concernées, par exemple du 03.10.2026
au 05.10.2026. Ces plages apparaissent en rouge et la courbe s’interrompt. Si un prix nécessaire à la
facturation manque, la génération des factures est bloquée. Relancez la récupération ou attendez que les prix
soient disponibles. Les dates futures ne sont pas signalées, car les prix ne sont peut-être pas encore publiés.

Modifiez les dates au-dessus du graphique pour remonter plus loin dans le temps. **Prix importés par
intervalle** ouvre les statistiques et le tableau des intervalles, à raison de douze lignes par page. Utilisez
les flèches sous le tableau ou saisissez un numéro de page et cliquez sur **Aller**. L’infobulle du graphique
indique les prix avec cinq décimales, par exemple `CHF 0.08450/kWh`. Le lien **Gérer la source dans
l’administration de la plateforme** mène les administrateurs à la ligne de cette source. Les gestionnaires
créent et réutilisent les sources dans le formulaire du tarif.

### Lire le prix d’un tarif dynamique

Le prix du gestionnaire de réseau peut changer tous les quarts d’heure. La page Tarifs affiche donc une
**moyenne représentative** (par exemple `Moy. CHF 0.123/kWh`). Une infobulle précise la période de référence. Le
calcul porte sur les 30 derniers jours compris dans la période de validité du tarif et pondère chaque prix
selon la durée de l’intervalle. Une note au bas du contrat et de l’aperçu des tarifs précise qu’il s’agit d’une
moyenne.

Pour la série trimestrielle, l’OFEN publie normalement le prix de marché de référence au plus tard le dixième
jour ouvrable suivant la fin du trimestre, à midi. Si la qualité des données est insuffisante, la publication
peut être retardée. openZEV calcule la moyenne sur les 30 jours se terminant au
dernier jour pour lequel tous les prix sont disponibles. Les dates à côté de la moyenne indiquent la période
couverte.

Pour l’[injection au prix du marché avec prime légale](#injection-au-prix-du-marché-avec-prime-légale), vérifiez le
trimestre et les dates à côté de la moyenne. La moyenne porte sur un trimestre compris dans la période de
validité du tarif et inclut la prime trimestrielle. L’historique des prix présente les prix du marché
avant prime. La facture tient compte de l’énergie effectivement injectée à chaque intervalle. Le prix
moyen obtenu peut donc différer de la moyenne pondérée dans le temps affichée sur la page des tarifs.

Pour un tarif en pourcentage, la base de calcul correspond aux tarifs et prix du réseau en vigueur aujourd’hui
ou, si cette date se situe hors de la période de validité de la version affichée, à la date de validité la plus
proche. Une ancienne version utilise ainsi sa base historique, même si le tarif du réseau est toujours en
vigueur et que sa moyenne a changé.

- La mention « moyenne incomplète » ou « série incomplète » indique qu’il manque des prix sur la période
  de référence. La moyenne tient compte uniquement des prix disponibles.
- **Prix indisponible** signifie qu’aucun prix n’a pu être récupéré pour la plage choisie. Si une composante
  dynamique est indisponible, openZEV ne donne pas d’estimation partielle du prix de référence d’un tarif
  en pourcentage.

Pour facturer un relevé, il faut un prix valable sur tout l’intervalle. Pour un relevé horaire, vous pouvez
utiliser un prix horaire ou quatre prix consécutifs par quart d’heure qui donnent le même prix facturé.
L’[injection au prix du marché avec prime légale](#injection-au-prix-du-marché-avec-prime-légale) exige toujours des
relevés par quart d’heure. Si le prix change pendant l’intervalle, importez des relevés dont les intervalles
correspondent aux changements de prix. Si un prix manque pour une partie de l’intervalle, actualisez la source
ou attendez la publication des prix par le fournisseur. À défaut de relevés plus précis, choisissez un tarif
adapté à la fréquence de vos relevés.

Le contrôle des tarifs vérifie la disponibilité des prix et, pour une prime légale, la confirmation de la
convention de rétribution et les intervalles de mesure. Lors de la génération des factures, openZEV vérifie le
prix de chaque relevé. Avant d’ajouter un lot de factures à la file d’attente, openZEV vérifie les quantités
d’énergie avant arrondi. Même si la part d’électricité du réseau d’un participant s’arrondit à zéro sur la
facture, il faut un prix pour cette part. Sans prix d’injection, la
facturation du surplus injecté est bloquée. Le mode à part fixe nécessite aussi un tarif d’injection de base
dès que les participants se partagent de l’énergie locale, même sans injection dans le réseau.

### Injection au prix de marché de référence de l’OFEN

Choisissez ce modèle si le gestionnaire de réseau verse **le montant le plus élevé** entre le minimum garanti
et le prix de marché de référence publié par la Confédération pour la période. Vérifiez le produit et la date
d’entrée en vigueur dans votre convention. Pour un prix de marché par quart d’heure assorti d’une prime
trimestrielle, voir [Injection au prix du marché avec prime légale](#injection-au-prix-du-marché-avec-prime-légale).

La configuration se fait en deux étapes.

1. **Ajoutez le prix de référence comme source.** Dans la fenêtre de création d’une source dynamique,
   choisissez **Prix de marché de référence de l’OFEN** à la place du point de terminaison d’un gestionnaire de
   réseau. Sélectionnez la série applicable à votre installation (**trimestrielle** ou **mensuelle**) et la
   **technologie** (photovoltaïque pour une installation solaire en toiture). Vous n’avez aucune URL à saisir
   et aucune recherche à lancer. Dès l’enregistrement, openZEV télécharge la publication fédérale et enregistre
   tout l’historique depuis le troisième trimestre 2023.
2. **Associez cette source à un tarif d’injection et saisissez le minimum.** Lorsque vous sélectionnez la
   source, le champ **Prix minimum (CHF/kWh)** apparaît. Laissez-le vide si le gestionnaire de réseau applique
   le prix de référence sans minimum garanti.

Chaque kWh injecté est rétribué au plus élevé des deux prix à l’instant considéré. Dans la liste des tarifs, le
minimum figure à côté de la moyenne de référence, par exemple `min. CHF 0.080/kWh`. Il apparaît avec la
précision saisie, jusqu’à cinq décimales, comme dans la note de l’historique des prix. L’aperçu des tarifs au
format PDF indique le prix et le minimum garanti.

- **Si vous utilisez la série trimestrielle, attendez la publication du prix du trimestre avant de le
  facturer.** D’ici là, les contrôles préalables signalent les jours concernés
  et openZEV bloque la génération des factures. Appliquer provisoirement le minimum risquerait de léser le
  producteur si le prix de référence publié ensuite était plus élevé.
- La rétribution minimale est propre à chaque version du tarif. Si vous renégociez le minimum, créez une
  nouvelle version à la date d’entrée en vigueur du nouveau prix.
- Ces chiffres sont des données publiques de la Confédération (`Opendata BY`). Si vous les réutilisez en dehors
  d’openZEV, par exemple dans une lettre d’information ou un rapport, citez la source, l’Office fédéral de
  l’énergie (OFEN).

### Injection au prix du marché avec prime légale

> **Aperçu.** Les prix avec prime seront disponibles dès qu’openZEV pourra importer les prix de marché de l’OFEN par quart d’heure et que le décompte aura été vérifié.

Si le gestionnaire de réseau et le producteur ont convenu d’un tarif, appliquez ce tarif. À défaut d’accord,
dès le 1er janvier 2027, c’est le prix du marché suisse du jour pour le lendemain correspondant à
l’intervalle d’injection qui fait foi. Pour les installations dépourvues d’un système de mesure intelligent
au 1er janvier 2027, le
[prix de référence trimestriel avec un minimum](#injection-au-prix-de-marché-de-référence-de-lofen) continue de
s’appliquer jusqu’à la pose du compteur, au plus tard jusqu’au 31 décembre 2027.

**Vérifiez d’abord qui reçoit la rétribution.** Utilisez ce tarif uniquement si le gestionnaire de réseau a
convenu de rémunérer le RCP, si toutes les installations concernées utilisent la même technologie et
bénéficient du même minimum et si les producteurs acceptent la répartition calculée par openZEV. Si le
gestionnaire de réseau paie directement un producteur, la prise en compte de cette injection ici le
rémunérerait deux fois.

Avec **Prix du marché plus prime légale**, la rétribution de chaque quart d’heure correspond au prix de marché
de cet intervalle majoré d’une prime par kWh identique pour tout le trimestre. La prime correspond à la
différence entre le minimum légal et le prix de référence trimestriel, sans jamais être négative. La prime
est calculée après la fin du trimestre. Elle ne garantit pas le minimum pour chaque quart d’heure.
Saisissez les éventuels suppléments convenus séparément du minimum légal.

![Exemple de tarif d’injection solaire avec un prix du marché OFEN, référence solaire trimestrielle et minimum légal](../screenshots/07h-tariff-feed-in-premium.png)

1. Dans **Nouveau tarif**, choisissez **Par énergie (kWh)** et définissez **Type d’énergie** sur **Injection**.
   Choisissez **Prix du marché plus prime légale** au-dessus du sélecteur de source.
2. Sous **Source du prix du marché**, sélectionnez la source de l’OFEN qui fournit les prix par quart d’heure.
3. Sous **Prix de marché de référence de l’OFEN (trimestriel)**, choisissez **Photovoltaïque** ou **Force
   hydraulique** selon votre installation. Si la technologie manque, choisissez **Ajouter une référence
   trimestrielle**, saisissez un libellé, sélectionnez la technologie et enregistrez.
4. Saisissez la **Rétribution minimale (CHF/kWh)** après vérification ou utilisez le calculateur facultatif
   ci-dessous. Le passage au modèle avec prime efface tout prix plancher contractuel. Comparez la valeur
   proposée aux conditions du gestionnaire de réseau et adaptez-la si nécessaire.
5. Définissez les dates et confirmez l’accord à chaque enregistrement, y compris lors d’une modification, d’une
   copie ou de la création d’une nouvelle version. Si vous modifiez la rétribution minimale ou une source, vous
   devez cocher à nouveau la case.

**Calculer le minimum.** Vérifiez chaque installation reconnue séparément avant d’appliquer un taux commun.
openZEV enregistre seulement le minimum, arrondi à cinq décimales. Pour une installation solaire, saisissez
la puissance en kilowatts-crête dans le champ **Puissance crête photovoltaïque en courant continu (kWc)**.

| Installation | Valeur à saisir | Minimum suggéré en CHF/kWh |
|---|---|---|
| Installation solaire de moins de 30 kWc | Puissance de crête de la face avant en courant continu, en kWc | 0.06000 |
| Installation solaire de 30 à moins de 150 kWc | Même puissance en courant continu et indication de l’autoconsommation éventuelle | Avec autoconsommation, 1.80 divisé par la puissance en kWc. En cas d’injection intégrale, 0.06200 |
| Installation hydroélectrique de moins de 150 kW | Puissance mécanique brute moyenne en kW | 0.12000 |

Par exemple, pour une installation solaire de 70 kWc avec autoconsommation, le minimum s’élève à
CHF 0.02571/kWh. Dès 150 kW, le calculateur refuse le modèle avec prime. Pour appliquer uniquement le prix de
marché, choisissez **Prix récupéré, minimum facultatif**, sélectionnez la source du prix de marché et laissez
le minimum vide. Le passage à ce modèle efface la référence trimestrielle. Si vous laissez un montant dans le
champ du minimum, il sert de prix plancher.

Un tarif avec prime constitue la **Rétribution de base**. Fixez la fin du tarif de base précédent à la veille
de l’entrée en vigueur du nouveau tarif.

#### Ajouter un supplément fixe pour l’électricité injectée

Créez un tarif distinct pour chaque supplément, par exemple les garanties d’origine (GO). Avant d’utiliser un
montant fixe, vérifiez qu’il s’applique aussi en cas de prix négatifs.

1. Choisissez **Nouveau tarif**, donnez-lui un nom distinct tel que **GO**, et sélectionnez **Par énergie
   (kWh)** et **Injection**.
2. Gardez **Prix récupéré, minimum facultatif**. Sous **Source de prix dynamique**, sélectionnez
   **— Utiliser des périodes tarifaires fixes —**. Sous **Part de la rétribution**, choisissez
   **Supplément, p. ex. garanties d’origine (GO)**.
3. Indiquez les dates d’application du supplément. Choisissez **Ajouter une période tarifaire**, puis **Tarif
   unique**. Pour 2 ct./kWh, saisissez **0.02** en CHF/kWh. Choisissez **Conserver la période tarifaire** et
   enregistrez.

Avec un minimum de 6 ct./kWh et une référence trimestrielle de 4 ct./kWh, la prime est de 2 ct./kWh. Pour un
prix de marché de 3 ct./kWh, le producteur reçoit **3 + 2 + 2 = 7 ct./kWh** (prix de marché + prime +
supplément pour les GO). Le supplément reste à 2 ct./kWh même si le prix de marché change.

Le mode **Pourcentage du prix total de l’électricité du réseau** prend pour base la somme des prix
du réseau facturés au kWh. Il ne permet pas de calculer un pourcentage de la
rétribution de l’injection.

#### Modifier et facturer un tarif avec prime

Utilisez **Planifier un changement de prix** pour remplacer les périodes à prix fixe ou le prix du gestionnaire
de réseau à la date convenue. Sélectionnez le prix de marché et la référence trimestrielle pour la nouvelle
version. Les prix antérieurs restent inchangés. **Dupliquer** laisse le tarif d’origine actif. Faites donc
coïncider la fin du tarif de base d’origine avec la veille du début de la copie. Le retour à **Prix récupéré,
minimum facultatif** rétablit les périodes tarifaires ou la source d’origine. Vérifiez le prix plancher,
surtout si vous conservez la même source.

Vous pouvez enregistrer une version confirmée même si la précédente n’est pas confirmée. Confirmez la version
précédente séparément avant de facturer sa période.

Lors d’une correction, vous pouvez conserver une source de prix du marché désactivée. Pour créer une version ou
dupliquer un tarif, choisissez une source active ou demandez de l’aide à l’administrateur de la plateforme. Si
vous désactivez une source de prix de référence trimestriels, les prix enregistrés sont conservés et les
actualisations automatiques cessent.

Pour facturer, importez les relevés d’origine par quart d’heure de tous les compteurs de consommation et de
production du RCP, y compris les compteurs sans affectation dont les valeurs entrent dans les totaux de la
communauté. Les deux prix doivent être disponibles avant la facturation. Si des prix ou des relevés manquent,
consultez les
[contrôles préalables à la facturation](09-invoice-management.md#tâches-de-facturation-par-période-dans-la-vue-densemble).

### Gérer une source de prix en tant qu’administrateur

Ouvrez [Plateforme → Vue d’ensemble → Prix dynamiques](14-admin-console.md#sources-de-prix-dynamiques).
Pour deux RCP qui partagent une source, openZEV ne récupère les prix qu’une fois.

- La colonne **État** indique **Opérationnelle**, **Échec**, **Pas encore récupérée** ou **Désactivée**.
  En cas d’échec, consultez le message affiché. La mention **Nouvelle tentative depuis le…** indique à partir
  de quelle date il manque encore des prix.
- Si un point de terminaison ne répond plus, désactivez **Activer les récupérations planifiées**. Conservez la
  source pour garder une trace des prix utilisés pour la facturation. Une fois la source désactivée,
  openZEV ne l’interroge plus automatiquement mais peut toujours facturer les intervalles pour lesquels
  des prix sont déjà enregistrés.
- Les prix sont actualisés **toutes les 4 heures**, de la veille à après-demain. Les gestionnaires de réseau
  peuvent republier des prix en journée et les prix du lendemain arrivent l’après-midi. Pour une nouvelle
  source active, openZEV récupère aussi jusqu’à 400 jours d’historique en une fois, juste après l’importation.
  Les administrateurs peuvent lancer une récupération manuelle même si la source est désactivée. Après sa
  réactivation, chaque récupération planifiée permet de rattraper jusqu’à 14 jours de données manquantes. Pour les lacunes plus
  anciennes, utilisez **Récupérer l’historique disponible**.
- **Une réponse 404 est considérée comme un échec par défaut.** Si la documentation du gestionnaire indique
  qu’un code 404 à cette URL correspond à une publication vide, un administrateur peut activer
  **empty_on_not_found** pour la source dans l’administration Django. Toute réponse 404 sera alors interprétée
  comme une publication vide, même en cas de suppression d’un produit. Vérifiez l’URL si les lacunes
  persistent. Une nouvelle vérification des capacités conserve ce réglage. Une réponse **410** reste toujours
  un échec.

Dans le détail du tarif, les infobulles et l’administration de la source, les messages d’erreur s’affichent
dans la langue de votre interface. Pour les anciens échecs, un message général peut s’afficher jusqu’à ce
que la prochaine récupération enregistre une cause spécifique. Le message d’origine reste disponible sous
**Détails techniques**.

### Rétablir une série de prix rejetée

- **BilledPriceChanged** — Le gestionnaire de réseau a modifié un prix ou un intervalle déjà utilisé sur une
  facture. openZEV conserve la valeur d’origine. Vérifiez la publication et les factures concernées avec le
  responsable de la facturation. Une nouvelle tentative ne suffit pas à résoudre le conflit entre les
  justificatifs. Pour une source **Prix de marché de référence de l’OFEN**, le conflit bloque aussi les prix des
  trimestres *nouvellement publiés*, car chaque actualisation relit tout l’historique fédéral et échoue en
  bloc. Traitez le trimestre révisé sans attendre la prochaine actualisation.
- **PriceIntervalConflict** — Les données de remplacement se chevauchent ou sont incomplètes. Récupérez
  l’ensemble de la période non facturée. Un remplacement complet permet de modifier la résolution des
  intervalles en une seule opération tout en préservant les intervalles déjà facturés. Si un remplacement
  partiel modifie un prix, openZEV le refuse sans raccourcir les intervalles existants. Si la réponse est
  tronquée à la limite de la période demandée et que le prix est identique, seule la partie manquante est
  ajoutée. La limite enregistrée est conservée. Si la source ne fournit plus l’intervalle complet, conservez
  l’ancienne série et créez une nouvelle source ou version pour les prix futurs.
- **PriceSeriesConflict** — Une ou plusieurs modifications ont été refusées. Des intervalles valides
  indépendants peuvent avoir été enregistrés, mais la source reste en échec. Examinez l’historique des prix et
  le premier conflit signalé. Une fois la cause éliminée, relancez la récupération manuellement. Les erreurs
  systématiques de schéma ou de produit nécessitent aussi une correction de la configuration ou des données en
  amont. Celery ne relance pas automatiquement ces opérations comme il le ferait en cas de panne.
- Une fois le conflit réglé, vous ne pouvez utiliser **Supprimer les prix récupérés** que si aucun brouillon
  ni aucune facture non annulée ne renvoie encore à cette source, y compris dans les autres RCP.
  La modification ou la suppression d’un tarif ne change pas la
  provenance des prix enregistrée sur les factures. Avant de vérifier à nouveau si les prix sont protégés,
  openZEV attend la fin des transactions de facturation qui utilisent la source.

Si les mêmes prix sont republiés avec un intervalle différent, les valeurs d’origine restent enregistrées comme
justificatifs. Une facture annulée ne bloque plus la suppression des prix, mais conserve un lien avec la
source. Désactivez les sources obsolètes pour préserver la traçabilité des factures. Par précaution, la
protection couvre toutes les périodes tarifaires applicables, même si un tarif n’a donné lieu à aucune ligne de
facture. Pour une source partagée par plusieurs RCP, la génération des factures et les opérations de
maintenance ont lieu successivement. Une longue opération de facturation peut donc retarder la récupération ou
la suppression des prix.

### Si la migration 0014 rejette des intervalles existants

1. Laissez tourner la version précédente, mais suspendez les tâches de génération des factures et de
   récupération des prix. Sauvegardez la base de données avant de corriger les prix enregistrés.
2. Utilisez les identifiants des lignes ou de la source indiqués dans l’erreur pour inspecter la source affectée. Par exemple, dans
   `python manage.py shell`, lisez
   `DynamicPricePoint.objects.filter(source_id=source_id).order_by("valid_from").values("pk", "valid_from", "valid_to", "price_chf_per_kwh")`
   après avoir importé le modèle de `tariffs.dynamic.models` et défini `source_id` sur l’UUID signalé. Pour les
   erreurs de plage invalide qui ne nomment que les identifiants des lignes, inspectez d’abord ces lignes pour trouver leur
   source.
3. Comparez les intervalles qui se chevauchent ou dont les bornes sont inversées avec la publication d’origine
   du gestionnaire de réseau et les factures conservées. Ne supprimez pas de données en bloc et ne tronquez pas
   l’historique facturé pour forcer la migration. Si vous ne parvenez pas à reconstituer les données
   historiques exactes, conservez la sauvegarde et vérifiez avec le gestionnaire de réseau quelles données
   justifient les montants facturés avant de poursuivre. Il n’existe pas de correction générale sans risque.
4. Si les données ont été vérifiées et n’ont pas encore été facturées, demandez à l’administrateur d’appliquer
   la correction convenue sans réactiver les autres écritures dans la base de données. Consignez les lignes d’origine et la
   correction. Relancez `python manage.py migrate`. Le contrôle préalable s’exécute à nouveau avant l’ajout des
   contraintes. Ne relancez les tâches qu’une fois la migration réussie.

La migration 0015 peut aussi refuser une source à URL fixe qui indique à tort prendre en charge les requêtes
par plage. L’erreur indique l’UUID et l’URL de la source. Vérifiez que l’adresse doit être utilisée telle
quelle, définissez `supports_range=False` pour cette source et relancez la migration. Ne modifiez ni l’URL de
la source ni l’identifiant du tarif.

Les sources V2 exigent le nom explicite du produit du gestionnaire de réseau, même si aucun prix n’a encore
été publié. Désactivez les anciennes sources V2 sans nom de produit. Remplacez-les par des sources pour
lesquelles vous avez renseigné le nom du produit du gestionnaire de réseau. Une réponse V2 sans métadonnées
de produit indique une erreur du fournisseur ou de schéma. Ce cas est distinct de celui où le fournisseur
renvoie un autre produit.

Les transferts conservent les totaux des factures et la provenance des prix, mais pas les prix d’origine. Si
vous devez conserver les prix récupérés qui ont servi à la facturation, gardez une sauvegarde de la base de
données. Le gestionnaire de réseau pourrait ne plus publier cet historique.

> **Conseil.** Importez les prix tels qu’ils sont publiés, hors TVA. Réglez le traitement de la TVA dans les [paramètres du RCP](02-zev-setup.md#configuration-de-la-tva). Vous éviterez ainsi de devoir corriger chaque nouvelle version importée.

### Contrôle des URL sortantes

Les téléchargements de tarifs nécessitent des adresses publiques. Pour chaque URL, y compris les redirections,
openZEV vérifie toutes les adresses IP associées au nom de domaine et se connecte directement à l’une d’elles.
Cela s’applique aux importations et aux mises à jour planifiées des prix.

Si un téléchargement échoue après une mise à niveau, vérifiez pour chaque destination de redirection les
[paramètres du proxy utilisé pour les connexions sortantes](01-getting-started.md#proxys-pour-les-connexions-sortantes),
tant dans l’application que dans le processus de traitement en arrière-plan (worker).

## Types de tarifs de l’énergie

### Tarif de l’énergie locale

Le tarif local s’applique à l’électricité produite dans le RCP et consommée sur place.

**Options de prix :**
- **Tarif unique** — Prix unique par kWh (par exemple, CHF 0.12/kWh)
- **Double tarif (HP/HC)** — Taux différents selon l’heure
  - Heures pleines (HP), par exemple de 06:00 à 22:00
  - Heures creuses (HC), par exemple de 22:00 à 06:00

Exemple :
```
Tarif de l’énergie locale « Énergie locale en été »
├─ HP (06:00–22:00) : CHF 0.10/kWh
├─ HC (22:00–06:00) : CHF 0.05/kWh
```

### Part fixe du producteur

Pour chaque intervalle où les participants se partagent de l’énergie locale, le producteur reçoit une part fixe
de l’écart entre le prix du réseau et le tarif d’injection, en plus du tarif d’injection. Si le prix du réseau
est de 27.6 ct./kWh et celui de l’injection de 8 ct./kWh, une part de **50 %** donne 8 + 9.8 = **17.8
ct./kWh**. Avant application du plancher et du plafond, une part de 0 % donne le tarif d’injection et une
part de 100 % le prix du réseau.

1. Conservez un seul tarif d’injection de base. Marquez les rémunérations distinctes, par exemple pour les GO,
   comme **Supplément**. Mettez fin aux autres tarifs d’injection de base qui couvrent la même période.
2. Terminez le tarif local précédent la veille du changement. Ensuite, créez un **Nouveau tarif** sous
   **Énergie**, choisissez **Part fixe du producteur** et entrez la part du producteur avec deux décimales
   au maximum.
3. Activez **Inclure les suppléments d’injection dans le prix de référence** si le producteur renonce à ces
   suppléments en vendant son électricité localement. Dans l’exemple, un supplément de 2 ct./kWh pour les GO
   porte le prix local à **18.8 ct./kWh**. Chaque supplément actif est pris en compte et doit avoir un prix. La
   rétribution de l’énergie injectée dans le réseau reste inchangée.
4. Pour autoriser les prix négatifs, laissez l’option **Limiter le prix local à un minimum de zéro**
   désactivée.
5. Pour limiter le prix local, renseignez le champ **Plafond de prix (% du prix du réseau)**. À **100 %**,
   ce tarif ne dépasse pas le prix du réseau. Les frais locaux distincts s’y ajoutent. Laissez le champ
   vide si vous ne souhaitez pas fixer de plafond.

Pour modifier ces paramètres ultérieurement, utilisez **Planifier un changement de prix**.

Pour chaque intervalle, openZEV additionne les prix des tarifs en vigueur de type **Réseau** et de mode
**Par énergie (kWh)**, y compris les frais de réseau, taxes et frais de mesure facturés au kWh. Les forfaits
et les autres tarifs en pourcentage sont exclus de cette somme. Le prix du réseau inclut la TVA en amont
si votre RCP l’intègre aux prix facturés.

Le plafond s’applique à chaque intervalle, tant au prix payé par les acheteurs qu’à la rétribution des
producteurs. Par exemple, avec un tarif d’injection de 30 ct./kWh, un prix du réseau de 20 ct./kWh et une
part de 50 %, le prix local atteint 25 ct./kWh sans plafond. Il passe à **20 ct./kWh** avec un plafond
de 100 % et à **16 ct./kWh** avec un plafond de 80 %.

Sans plafond, le plancher à zéro peut aussi porter le prix local au-dessus du prix du réseau. **Le plafond
prime sur le plancher.** Si vous fixez les deux et que le prix du réseau est négatif, le prix local ne
peut pas dépasser ce prix négatif, même avec un plafond de 80 %. Le contrat de participation indique le
plafond convenu ou précise qu’il n’y en a pas.
Vérifiez séparément les limites applicables à votre communauté.

La liste des tarifs indique la moyenne du jour affiché uniquement si tous les prix de la journée sont
disponibles. La facturation tient compte des kWh de chaque intervalle. Consultez la **Vue d’ensemble** pour
repérer les prix manquants. Les deux prix de référence sont nécessaires même en l’absence d’injection.
Pour établir la facture mensuelle, vous devrez parfois attendre que l’OFEN publie le prix de référence
après la fin du trimestre.

### Tarif de l’énergie du réseau

Le tarif du réseau s’applique à la part de la consommation que la production locale ne couvre pas.
Il est généralement plus élevé que le tarif local en raison du coût du réseau.

Exemple :
```
Tarif du réseau « Réseau 2026 »
├─ HP : CHF 0.28/kWh (distribution comprise dans cet exemple, à ne pas compter une deuxième fois)
├─ HC : CHF 0.18/kWh
```

### Tarif d’injection

Le tarif d’injection rémunère le surplus injecté dans le réseau public. Pour l’énergie vendue aux autres
participants du RCP, openZEV applique le [tarif de l’énergie locale](#tarif-de-lénergie-locale).

Le tarif d’injection est souvent inférieur au tarif de l’énergie locale, ce qui encourage l’autoconsommation.

Exemple :
```
Tarif d’injection « Rétribution solaire »
├─ Tarif unique : CHF 0.08/kWh
```

### Pourcentage du prix total de l’électricité du réseau

Un tarif en pourcentage permet de calculer le prix du kWh à partir d’autres tarifs en vigueur.

Saisissez un **Pourcentage** (0 à 100 %). Pour chaque intervalle, openZEV additionne les prix des tarifs
en vigueur de type **Réseau** et de mode **Par énergie (kWh)**, y compris les frais de réseau, taxes et
frais de mesure facturés au kWh. Les forfaits et les autres tarifs en pourcentage sont exclus de cette
somme. openZEV y applique le pourcentage pour obtenir le prix effectif du kWh.

Avec le réglage **Non assujetti — intégrer la TVA dans les prix**, le tarif local de la catégorie **Énergie**
prend pour base le prix du réseau TVA comprise. Par exemple, avec un prix net de CHF 0.2000/kWh, une TVA
de 8,1 % et un taux de 65 %, le prix facturé est de CHF 0.1405/kWh au lieu de CHF 0.1300/kWh.
La facture indique « 65% de CHF 0.2162/kWh ». Aucune TVA supplémentaire ne s’ajoute à la ligne d’énergie
locale. Si la TVA en amont s’applique au tarif en pourcentage lui-même, openZEV calcule le pourcentage
sur le prix net, puis ajoute cette TVA une seule fois.

Pour l’**Injection**, avec un prix du réseau de CHF 0.20/kWh et un taux de 50 %, vous recevez CHF 1.00 pour
10 kWh injectés. Pour chaque relevé, le prix du réseau et le pourcentage de la période tarifaire s’appliquent à
votre propre injection et à votre part de l’injection commune. Si le prix est négatif, l’injection vous est
facturée. Dans la catégorie **Énergie**, les communautés qui intègrent la TVA dans leurs prix utilisent le prix
du réseau TVA comprise.

Définissez un prix du réseau pour chaque intervalle d’injection dont le pourcentage est différent de zéro. Un
tarif d’injection en pourcentage ne peut ni servir de supplément ni s’appliquer en même temps qu’un tarif
avec prime légale. En cas de chevauchement, adaptez les dates de validité.

**Configuration**

- **Mode de facturation** — choisissez **Pourcentage du prix total de l’électricité du réseau**.
- **Type d’énergie** — choisissez **Local**, **Réseau** ou **Injection** selon le flux concerné.
- **Pourcentage initial** — indiquez le pourcentage de départ (par exemple 50 %). Ce champ apparaît uniquement
  à la création du tarif.

Lorsque vous enregistrez le tarif, openZEV crée une période à pourcentage unique. Comme pour un tarif au kWh,
vous pouvez définir **plusieurs périodes tarifaires selon l’heure d’utilisation**. Pour proposer l’énergie
locale moins cher à midi, modifiez la période initiale pour couvrir la première plage (00:00–10:00 à 90 %).
Cliquez sur **Ajouter une période tarifaire** pour chacune des deux autres plages (10:00–16:00 à 60 %,
16:00–00:00 à 90 %). Choisissez les heures pleines, les heures creuses ou une période personnalisée et
saisissez un **Pourcentage** à la place du prix en CHF/kWh. Vérifiez qu’aucune période à tarif unique ne
couvre encore toute la journée. Les règles de combinaison des heures, des jours de semaine et des mois
décrites sous [Périodes tarifaires](#périodes-tarifaires) s’appliquent aussi aux tarifs en pourcentage.

Exemple :
```
Tarif en pourcentage « Énergie locale 50 % »
├─ Type d’énergie : Local
├─ Période : tarif unique, 50 %
├─ Prix effectif : 50 % du prix total de l’électricité du réseau
│   (si réseau HP = CHF 0.28/kWh → local = CHF 0.14/kWh)
│   (si réseau HC = CHF 0.18/kWh → local = CHF 0.09/kWh)
```

Exemple avec plusieurs périodes tarifaires :
```
Tarif en pourcentage « Supplément solaire local »
├─ Type d’énergie : Local
├─ Période « Matin » :  00:00–10:00, 90 %
├─ Période « Midi » :   10:00–16:00, 60 %
├─ Période « Soir » :   16:00–00:00, 90 %
```

> **Veillez à couvrir les 24 heures.** Indiquez une plage horaire pour chaque période ou laissez les deux heures vides pour une période afin qu’elle s’applique à **toutes les autres heures**. Sinon, openZEV facture les heures non couvertes au prix d’une autre période, ce qui risque de ne pas correspondre au tarif souhaité. Le volet de détail indique la période utilisée.

Ce mode permet de fixer le prix de l’énergie locale en pourcentage du prix total de l’électricité du réseau. Toute
modification du prix du réseau se répercute automatiquement sur le prix local.

### Tarif à frais fixes

Les frais fixes sont indépendants de la consommation d’énergie. Pour **Frais mensuels** et **Frais annuels répartis par mois**,
openZEV facture un mois complet si le participant était membre au moins un jour couvert par la période de
facturation et la version tarifaire. Si ces trois périodes n’ont aucun jour en commun, les frais n’apparaissent pas.

Pour des frais de CHF 12.– par mois de janvier à mars, un participant qui quitte la communauté le 15 janvier
paie CHF 12.–. Si le tarif entre en vigueur le 16 janvier, ce participant ne paie rien.

**Modes de facturation des frais fixes**

- **Frais mensuels** — CHF X par mois et par participant.
- **Frais annuels répartis par mois** — CHF X par an et par participant, soit CHF X/12 par mois.
- **Frais mensuels par point de mesure** — CHF Y par point de mesure affecté et par mois. Pour un
  [point de mesure communautaire](04-metering-points.md#points-de-mesure-des-parties-communes),
  les frais sont facturés une seule fois et répartis entre les participants selon leur pondération. Le
  titulaire ne paie donc pas l’intégralité des frais.
- **Frais annuels par point de mesure répartis par mois** — CHF Y par point de mesure affecté et par an, soit CHF Y/12
  par mois. La répartition suit les mêmes règles que pour les frais mensuels.
- **Frais mensuels répartis entre les participants** — CHF X par mois pour *toute la communauté*, à répartir
  entre les participants.
- **Frais annuels répartis entre les participants, par mois** — CHF X par an pour toute la communauté. La part
  mensuelle est répartie entre les participants.

Exemple :
```
Frais fixes 2026
├─ Gestion de la communauté : CHF 50/mois (chaque participant paie CHF 50)
├─ Entretien des compteurs :  CHF 5 par compteur et par mois
├─ Conciergerie :             CHF 90/mois à répartir (3 participants → CHF 30 chacun)
```

### Frais communs

Choisissez des frais communs pour les dépenses assumées **collectivement**, par exemple un contrat de
conciergerie, une prime d’assurance ou les frais d’administration du RCP. Ces dépenses sont indépendantes de la
consommation ou des compteurs de chaque participant.

> **Pour les frais communs, saisissez le montant total pour le RCP.** Le montant s’entend par participant pour **Frais mensuels** et **Frais annuels répartis par mois**, par point de mesure pour les deux modes correspondants et pour tout le RCP dans le cas des frais communs. Si vous indiquez CHF 20.– de frais communs, openZEV répartit CHF 20.– entre tous les participants. Pour facturer CHF 20.– par mois à chacun, choisissez **Frais mensuels**.

#### Répartition des frais communs

- Le montant est réparti entre les participants **actifs pendant chaque mois facturé**.
- La répartition est recalculée chaque mois. L’arrivée d’un participant en février ne change donc pas les
  montants de janvier.
- Chaque participant est facturé uniquement pour les mois pendant lesquels il a été membre.

**Clé de répartition.** Quand vous sélectionnez l’un des deux modes de facturation de frais communs, le champ
**Clé de répartition** propose deux options.

![Choix de la clé de répartition des frais communs](../screenshots/07c-tariff-split-key.png)

| Clé de répartition | Base de calcul |
| --- | --- |
| **Égale (par participant)** (par défaut) | Nombre de participants. Chacun paie la même part. |
| **Selon la pondération** | [Pondération](03-participant-management.md#pondération) de chaque participant |

Les frais communs existants restent répartis à parts égales. Choisissez *Selon la pondération* si la communauté a décidé d’utiliser la même clé que pour l’énergie
des parties communes, par exemple pour répartir les frais de conciergerie en fonction de la surface des
logements.

Si tous les participants conservent la pondération par défaut de `1`, les deux clés donnent les mêmes montants.

> **Une modification de la clé peut changer la part de chacun.** Le sélecteur apparaît uniquement pour les deux modes de facturation de frais communs. Le journal d’audit consigne le changement avec les autres modifications du tarif. Régénérez les brouillons de facture pour appliquer la nouvelle clé.

Cette clé s’applique **uniquement** aux deux modes de facturation de frais communs. Pour un
[point de mesure communautaire](04-metering-points.md#points-de-mesure-des-parties-communes),
les frais par point de mesure sont toujours répartis selon la pondération. Ce réglage est automatique, car les
frais concernent un *compteur* partagé.

Pour un exemple de répartition des frais communs en cas d’arrivée ou de départ et de calcul des arrondis, voir
[Répartition de l’énergie et facturation](08-billing-allocation-explained.md#frais-communs-en-cas-darrivée-ou-de-départ).

**Cas de l’émetteur.** Si l’émetteur est aussi inscrit comme participant du RCP, il entre dans le calcul au
même titre que les autres participants. Dans le cas contraire, par exemple si une régie immobilière émet les
factures sans participer au RCP, il n’entre pas dans le calcul et ne reçoit pas de facture.

**Rabais.** Pour répartir un rabais accordé à l’ensemble de la communauté, saisissez un montant négatif. La
déduction apparaît sur une ligne distincte de chaque facture.

## Périodes tarifaires

Pour un tarif au kWh sans source dynamique, créez au moins une **période tarifaire**. Sans période,
ce tarif ne facture rien. Un [tarif en pourcentage](#pourcentage-du-prix-total-de-lélectricité-du-réseau) utilise les mêmes périodes et le
même formulaire **Ajouter une période tarifaire**. Saisissez alors un **Pourcentage** à la place du prix en
**CHF/kWh**.

Choisissez le type de période tarifaire selon l’horaire à couvrir.

| Type de période tarifaire | Quand choisir ce type |
| --- | --- |
| **Tarif unique** | Un seul prix à toute heure |
| **Heures pleines (HP)** / **Heures creuses (HC)** | Double tarif, par exemple HP de 06:00 à 22:00 et HC le reste du temps |
| **Plage horaire** | Pour un tarif de week-end ou d’hiver, par exemple, indiquez un nom dans le champ **Nom de la période tarifaire**. |

Pour ajouter une période tarifaire :

1. Cliquez sur le tarif pour ouvrir son volet de détail
2. Cliquez sur **Ajouter une période tarifaire** sous les périodes tarifaires de la version
3. Renseignez les champs suivants :
   - **Type de période tarifaire** (voir ci-dessus) et, pour une plage horaire personnalisée, le **Nom de la
     période tarifaire**
   - **Heure de début** / **Heure de fin** — utilisez le format HH:MM sur 24 heures. Quel que soit le format
     des relevés importés, 06:00 correspond à six heures du matin en Suisse, en hiver comme en été.
   - **Jours de la semaine** et **Mois** durant lesquels la période s’applique. Sélectionnez tout pour
     l’appliquer tous les jours de l’année.
   - **CHF/kWh** (tarif par kWh), ou **Pourcentage** (tarif en pourcentage)
4. Cliquez sur **Créer la période tarifaire**. Pour une période existante, cliquez sur **Enregistrer la période tarifaire**.

> **Passage à minuit.** Si l’heure de fin est antérieure ou égale à l’heure de début, la période se prolonge au-delà de minuit. Ainsi, 22:00–06:00 couvre la nuit. Une heure de fin à 00:00 désigne la fin de la journée (16:00–00:00 couvre la soirée). Le jour de la semaine s’applique à chaque heure séparément. Une période de 22:00 à 06:00 du lundi au vendredi couvre le vendredi soir jusqu’à minuit et les premières heures du lundi au vendredi, mais pas le samedi matin.

## Configurer plusieurs tarifs

La plupart des RCP utilisent plusieurs tarifs simultanément :

| Tarif | Objet | Prix typique |
| --- | --- | --- |
| Énergie locale (HP) | Approvisionnement communautaire, jour | CHF 0.10/kWh |
| Énergie locale (HC) | Approvisionnement communautaire, nuit | CHF 0.05/kWh |
| Énergie du réseau (HP) | Réseau externe, jour | CHF 0.28/kWh |
| Énergie du réseau (HC) | Réseau externe, nuit | CHF 0.18/kWh |
| Injection | Rétribution de l’énergie solaire injectée par les participants | CHF 0.08/kWh |
| Frais fixes | Coût d’administration mensuel, par participant | CHF 50/mois |
| Frais communs | Frais à répartir entre les participants | CHF 90/mois au total |

Pour chaque relevé, openZEV détermine automatiquement les tarifs applicables selon la date, l’heure et le
type d’énergie. Plusieurs composantes peuvent [s’additionner pour le même relevé](#plusieurs-tarifs-peuvent-sappliquer-en-même-temps).

## Versions d’un tarif

Les prix changent, souvent chaque année. Ajoutez alors une **version** au tarif existant.

Toutes les versions d’un tarif portent le même **nom**. Le nom identifie le tarif et les dates de validité
déterminent quelle version s’applique à un moment donné.

```
Énergie locale                                  ← un tarif, trois versions
├─ 2025-01-01 → 2025-12-31   0.10 CHF/kWh
├─ 2026-01-01 → 2026-12-31   0.11 CHF/kWh
└─ 2027-01-01 → (sans fin)   0.12 CHF/kWh       ← version en vigueur dès le 01.01.2027
```

### Ajouter une version

1. Cliquez sur le tarif pour ouvrir son volet de détail, puis cliquez sur **Planifier un changement de prix**
2. Saisissez la date d’entrée en vigueur des nouveaux prix. Par défaut, c’est la date du jour.
3. Ajustez les prix préremplis à partir de la version actuelle. Chacun indique les heures, les jours de
   semaine et la saison de la période tarifaire. Si vous passez à
   l’[injection au prix du marché avec prime légale](#injection-au-prix-du-marché-avec-prime-légale), choisissez les
   sources OFEN et entrez le minimum applicable.
4. Cliquez sur **Planifier un changement de prix**

Si les dates de validité des deux versions se chevauchent, openZEV termine la version précédente la veille
du changement. Si elle s’est terminée plus tôt, le formulaire indique les dates qui resteraient à découvert.

**Vérifiez les lacunes avant de facturer.** Si aucune version du tarif ne couvre certaines dates, les frais ou
les montants à créditer correspondants risquent de manquer sur la facture. Les autres tarifs peuvent continuer
à s’appliquer. Un forfait peut couvrir un mois entier même si la version n’est valable qu’une partie du mois.

Trouvez les dates sous
[Validité par période de facturation](#comparer-les-dates-de-validité-pour-une-période-de-facturation). Si
l’ancien prix devait rester en vigueur, cliquez sur **Modifier la version précédente** à côté de la lacune
et ajustez la date **Fin de validité**. Si le prix a changé, planifiez le changement de prix à compter du
premier jour non couvert.

Vous pouvez également insérer une version *entre* deux versions existantes. openZEV adapte alors les dates de
validité de part et d’autre.

### Comparer les versions

La liste affiche **une entrée par tarif**. La version affichée dépend de la vue sélectionnée. Cliquez sur la
ligne pour ouvrir le volet de détail et consulter les autres versions à côté de la liste.

En haut du volet, **Planifier un changement de prix**, **Renommer** et **Dupliquer** s’appliquent à l’ensemble
du tarif. Chaque version en vigueur ou planifiée a sa propre carte. La version en vigueur figure en premier.

![La version actuelle d’un tarif et le changement prévu](../screenshots/07e-tariff-scheduled-change.png)

- Le haut de chaque carte indique l’état (**En vigueur** ou **À venir**) et la période de validité. Survolez le
  crayon (**Modifier**) ou sélectionnez-le au clavier pour voir l’action et les dates concernées. Plus bas
  figurent la source dynamique, le cas échéant, ou les périodes tarifaires avec un crayon pour chacune et le
  bouton **Ajouter une période tarifaire** en dessous. Une note ne s’affiche que si elle diffère de celle déjà
  visible dans la liste.
- Pour une version **planifiée**, une seule ligne présente les prix, leur variation par rapport à la version
  précédente (par exemple *−1.7 % / −2.2 %*) et, le cas échéant, la mention rouge **Heures sans période
  tarifaire**. Cliquez sur cette ligne pour déployer la carte et modifier les périodes tarifaires. Si vous avez
  sélectionné *Dès le 01.01.2027 : ...* dans la liste, la carte est déjà ouverte.
- À côté du prix de chaque période tarifaire, la carte de la version planifiée indique l’écart par rapport à la
  version précédente (*−0.005 (−1.7 %)*). Pour les frais fixes, elle indique le montant.

La rubrique **Historique** apparaît sous les cartes dès qu’une version est échue. Elle s’ouvre automatiquement
si vous consultez une version échue. Elle présente les versions antérieures avec leurs dates de validité et
leurs prix. Cliquez sur une version pour afficher sa carte en dessous.
Le choix d’une version dans le volet ne change pas celle qui apparaît dans la liste.

![Historique des versions tarifaires et graphique des prix](../screenshots/07b-tariff-versions.png)

Cliquez sur le crayon pour modifier une version ou une période tarifaire, ou sur la corbeille pour la
supprimer. Pour afficher les dates de la version ou le nom de la période, survolez une icône ou sélectionnez-la
avec la touche Tab. Appuyez sur **F2** pour masquer l’infobulle sans déplacer le focus. Avant de supprimer une
version ou une période enregistrée, openZEV vous demande confirmation et rappelle que les factures existantes
ne seront pas recalculées. Vous pouvez modifier toutes les versions, y compris la date de fin d’une version
remplacée.

Le volet reste ouvert si vous rechargez la page ou suivez un lien partagé vers le tarif. Pour le fermer,
cliquez sur **×** ou appuyez sur **Échap** lorsque le focus se trouve dans le volet. Si vous l’avez ouvert
depuis la liste ou la comparaison, vous pouvez aussi utiliser **Retour**. Le focus revient à l’élément qui a
servi à ouvrir le volet, même si vous avez changé de version. Si cet élément a disparu après un changement de
période de facturation, le focus revient à **Validité par période de facturation**. En mode de couleurs
forcées, un cadre entoure le tarif sélectionné à côté du volet.

Pendant la modification, **Échap** ferme d’abord le calendrier s’il est ouvert. Appuyez à nouveau sur **Échap**
pour annuler la modification. Si vous avez saisi des changements, vous pouvez reprendre la saisie ou abandonner
ces changements.

### Évolution du prix d’un tarif

Si le tarif compte plusieurs versions, la rubrique **Historique** du volet de détail contient aussi le
graphique des prix. Elle apparaît dès qu’une version est échue.

- Pour une période à prix fixe, la courbe est **en escalier**. Le prix de cette période reste constant
  pendant toute la durée de validité d’une version et change à la date d’entrée en vigueur de la suivante.
- Les **courbes distinctes** des heures pleines (HP) et des heures creuses (HC) permettent de voir si l’écart
  se creuse ou se resserre.
- L’infobulle du graphique affiche les prix de la période tarifaire enregistrée avec trois à cinq décimales,
  tout comme le volet de détail (par exemple, `CHF 0.295/kWh`).
- **Une zone rouge et une interruption de la courbe** signalent une lacune entre deux versions du tarif. Elle
  apparaît aussi dans la liste et dans la comparaison des dates. Pour les tarifs en pourcentage, le graphique
  signale également les intervalles où tous les prix calculés des périodes tarifaires sont nuls.
- Pour un **tarif en pourcentage**, chaque courbe indique le prix *effectif* d’une période tarifaire, calculé à
  partir des tarifs du réseau en vigueur à chaque date. Ce prix évolue donc avec les tarifs du réseau, même si
  le tarif en pourcentage reste inchangé. Une note sous le titre le précise. Un tarif à taux unique n’a qu’une seule courbe.

### Évolution du prix total

L’historique ci-dessus retrace les prix **d’un seul tarif**. Pour suivre l’évolution du prix total par kWh,
sélectionnez **Évolution des prix**. Cet onglet en lecture seule additionne les tarifs au kWh applicables selon
les mêmes règles que celles de la facturation.

![Évolution des prix](../screenshots/07g-tariff-progression.png)

- **Un type d’énergie à la fois.** Choisissez le réseau, l’énergie locale ou l’injection. Le total regroupe
  l’énergie, les frais de réseau, les taxes et les tarifs de mesure du type choisi. La rétribution de
  l’injection a ainsi sa propre vue.
- **Une courbe par période tarifaire.** Comme le prix dépend de l’heure de consommation, chaque plage (par
  exemple *lun.–ven. 07:00–20:00* et *toutes les autres heures*) a sa propre courbe en escalier. Si l’horaire
  change, la courbe s’arrête et une autre commence.
- **Prix nets et bruts.** Les options dépendent du régime de TVA de la communauté. Si le RCP est *assujetti à
  la TVA*, choisissez **Hors TVA** ou **TVA incluse**. Le prix de l’**Injection** est identique dans les deux
  vues, car openZEV exclut l’injection de la base de calcul de la TVA du participant. Le choix s’applique
  toutefois aux frais fixes imposables. Le prix local correspond à ce que paie le consommateur. Si le RCP
  *n’est pas assujetti mais intègre la TVA en amont aux prix*, comparez **Prix publié** et **Prix facturé
  (TVA incluse)**. Seules les composantes concernées (énergie du réseau, frais de réseau, taxes et mesure)
  sont majorées. Si le RCP *n’est pas assujetti* et facture les prix tels quels, une seule valeur apparaît.
  Le graphique utilise le taux de TVA en vigueur chaque jour. Un changement de taux peut donc modifier les
  prix TVA comprise sans modification des tarifs. Pour toute la [facture](08-billing-allocation-explained.md#arrondi-et-tva),
  openZEV utilise le taux du dernier jour de la période.
- **Prix à une date donnée.** Sous le graphique, le tableau détaille le prix d’une courbe pour le jour choisi,
  avec les **sous-totaux par catégorie** et les tarifs correspondants. Cliquez sur le graphique ou sélectionnez
  une courbe pour modifier le détail affiché. Pour un tarif en pourcentage, le tableau indique le pourcentage
  et le prix du réseau qui sert de base.
- **Lacunes signalées.** Si aucune version d’une catégorie n’est en vigueur entre deux versions successives ou
  si un prix ne peut pas être calculé dans cette vue, la zone apparaît en rouge. Une explication sous le
  graphique en précise la cause. Lorsqu’une composante manque, le total affiché peut différer du prix réel.
  Une catégorie qui débute plus tard ou qui a été supprimée ne constitue pas une lacune.
- **Les tarifs dynamiques sont représentés par une moyenne mensuelle.** Les prix varient par quart d’heure ou
  par heure. Le graphique indique donc la **moyenne des prix récupérés pour chaque ligne et chaque mois**. Le
  tableau indique le pourcentage des heures du mois pour lesquelles un prix est disponible. Si le mois est
  incomplet, une indication le signale et la moyenne porte uniquement sur les prix disponibles. Un mois sans
  prix est signalé et exclu.
  Pour un tarif en pourcentage du prix dynamique du réseau, le pourcentage s’applique à cette moyenne. Un prix
  valable pour toute une période, comme le prix de marché de référence trimestriel, s’applique à chacun des
  mois concernés. Si le prix de référence n’est pas encore publié, il apparaît comme manquant. L’OFEN publie
  normalement le prix trimestriel au plus tard le dixième jour ouvrable suivant la fin du trimestre, à midi.
- **Frais fixes à part.** Les frais mensuels, annuels, par point de mesure ou partagés ne dépendent pas des
  kWh. Ils figurent sous le graphique avec leur propre unité et ne sont jamais ajoutés au prix par kWh. Pour
  les frais partagés, le montant affiché correspond au total pour **toute la communauté**, avant la répartition
  à parts égales ou selon les pondérations.

Copiez l’adresse de la page pour partager la vue sélectionnée. La plage de dates s’applique au graphique
et aux frais fixes.

### Renommer un tarif

Le nom regroupe les versions d’un même tarif. Le changement de nom porte donc sur **l’ensemble du tarif**.
Renommer une seule version créerait deux tarifs distincts. Cliquez sur **Renommer** en haut du volet de
détail pour voir combien de versions sont concernées.

### Dupliquer un tarif

Pour créer un tarif distinct en reprenant les valeurs existantes, cliquez sur **Dupliquer** en haut du volet de
détail. Donnez un nouveau nom à la copie. Le tarif d’origine reste inchangé. Si seul le prix du même tarif
change, choisissez **Planifier un changement de prix**.

### Version appliquée à la facture

Pour l’énergie, openZEV choisit la version en vigueur **au moment de chaque relevé de compteur**. Si le prix
change le 1er février, une facture de janvier à mars utilise l’ancien prix pour janvier et le nouveau à partir de
février.

Pour tous les frais fixes, openZEV compte les mois séparément pour chaque version. Si vous changez les frais en
cours de mois, le mois risque d’être facturé deux fois, une fois à chaque prix. Faites donc entrer la nouvelle
version en vigueur le premier jour du mois.

## Validation des tarifs

Lors de l’enregistrement d’un tarif, openZEV vérifie :

| Contrôle | Condition à remplir |
| --- | --- |
| **Début de validité / Fin de validité** | Si vous indiquez une date de fin, elle doit être égale ou postérieure à la date de début. |
| **Pas de chevauchement pour un même nom** | Deux versions portant le même nom ne peuvent pas être valables à la même date (voir ci-dessous). |
| **Une seule rétribution de base en cas de prime** | Un tarif d’[injection au prix du marché avec prime légale](#injection-au-prix-du-marché-avec-prime-légale) peut se cumuler avec un supplément pour l’injection, mais pas avec un autre tarif de base pour l’injection. |
| **Caractéristiques communes aux versions** | Toutes les versions portant le même nom doivent avoir la même catégorie, le même mode de facturation et le même type d’énergie. |
| **Format des prix** | Numérique, jusqu’à 5 décimales (par exemple, `0.12345` CHF/kWh) |
| **Champs obligatoires** | Nom, catégorie, mode de facturation, date de début et champs propres au mode choisi. Pour un tarif au kWh sans source dynamique, ajoutez une période pour que le prix puisse s’appliquer. |

Si la validation échoue, vous verrez un message d’erreur clair. Corrigez les champs signalés et réessayez.

### Plusieurs tarifs peuvent s’appliquer en même temps

Plusieurs tarifs peuvent s’appliquer simultanément, y compris dans la même catégorie, avec le même mode de
facturation et le même type d’énergie. Voici quatre composantes d’une fiche tarifaire en allemand.

```
Frais de réseau
├─ Netznutzung Arbeit         0.09000 CHF/kWh
└─ Systemdienstleistung SDL   0.00750 CHF/kWh

Taxes
├─ Netzzuschlag               0.02300 CHF/kWh
└─ Kantonale Abgabe           0.00500 CHF/kWh
```

Les quatre tarifs s’appliquent en parallèle. Chacun figure sur une ligne distincte de la facture pour que les
participants puissent voir le détail de ce qu’ils paient.

openZEV traite les tarifs de **même nom** comme des versions d’un seul tarif. Il interdit tout chevauchement de
dates pour éviter de facturer deux fois la même journée.

```
✗ Énergie locale   2026-01-01 → (sans fin)   ← ancienne version jamais clôturée
  Énergie locale   2026-04-01 → (sans fin)   ← nouvelle version
    Chevauchement refusé, car les deux versions factureraient la même énergie.

✓ Énergie locale   2026-01-01 → 2026-03-31  ← clôture automatique
  Énergie locale   2026-04-01 → (sans fin)
```

Choisissez **Planifier un changement de prix** pour mettre automatiquement fin à la version précédente. Donnez
des noms distincts aux différentes composantes pour que les participants puissent les identifier sur la
facture. La règle qui interdit le cumul de plusieurs rétributions de base avec une prime légale s’applique
même si les tarifs portent des noms différents.

Deux tarifs de même nom sont considérés comme deux versions du même tarif. Ils doivent donc avoir **la même
catégorie, le même mode de facturation et le même type d’énergie**. En cas de différence, openZEV refuse la
version et indique la valeur utilisée par les autres versions. Si vous souhaitez créer un tarif distinct,
choisissez un autre nom.

## Copier des tarifs dans une autre communauté

Pour transférer les tarifs vers une autre instance, [exportez le RCP](17-zev-transfer.md) en ne sélectionnant
que les tarifs. L’importation crée un nouveau RCP avec ces tarifs. Elle ne permet pas de les ajouter à une
communauté existante. Cette procédure remplace l’ancien export JSON réservé aux tarifs.

## Modifier et désactiver des tarifs

### Mettre à jour un tarif

Ouvrez le tarif et repérez la version concernée dans le volet de détail.

- Pour corriger un prix fixe au kWh ou un horaire, cliquez sur le crayon de la période tarifaire concernée.
- Pour corriger la validité ou les notes, cliquez sur le crayon de la version. Dans **Corriger cette version**,
  le nom et les dates s’affichent sous le titre. Le curseur se place dans le premier champ. Le nom, la
  catégorie, le mode de facturation et le type d’énergie ne se modifient pas ici. Le champ **Notes** accepte
  plusieurs lignes. Cliquez sur **Enregistrer le tarif**.

En cas d’erreur, le formulaire conserve vos saisies et indique le numéro des périodes à corriger.
Les messages d’erreur, y compris dans **Évolution des prix**, s’affichent dans la langue de l’interface
si la traduction est disponible. La correction s’applique à toute la durée de la version pour les prochaines
factures. Les factures existantes conservent les prix d’origine.

Le nom est commun à toutes les versions. Utilisez **Renommer** pour le changer. Pour changer de catégorie,
de mode de facturation ou de type d’énergie, créez un tarif distinct.

> **Le nouveau prix s’applique à partir d’une date précise ?** Choisissez
> [Planifier un changement de prix](#ajouter-une-version) pour conserver les prix antérieurs.

### Désactiver un tarif

1. Cliquez sur le tarif pour ouvrir son volet de détail.
2. Cliquez sur **Modifier** sur la carte de la version.
3. Dans **Fin de validité**, indiquez le dernier jour où le tarif doit s’appliquer.
4. Cliquez sur **Enregistrer le tarif**. Vérifiez aussi les versions à venir.

> **Important.** Pour conserver l’historique, ne supprimez pas une version qui a servi à la facturation.

**Supprimer cette version** peut créer une lacune et faire disparaître des frais ou des montants à créditer.
Utilisez cette action uniquement pour une version créée par erreur qui n’a jamais servi à la facturation.

## Application des tarifs lors de la facturation

Pour chaque intervalle, openZEV détermine la part locale et la part prélevée sur le réseau. Il multiplie les
kWh de chaque part par les prix de la [version en vigueur](#version-appliquée-à-la-facture) et de la
[période tarifaire](#périodes-tarifaires) correspondante. Chaque mois, il tient compte des participations
et des points de mesure affectés pour calculer les [frais fixes](#tarif-à-frais-fixes), puis répartit les
[frais communs](#frais-communs). Il additionne les lignes, applique le régime de TVA et reprend les montants
sur la facture PDF. Voir [Répartition de l’énergie et facturation](08-billing-allocation-explained.md).

## Imprimer l’aperçu des tarifs

Dans la barre d’outils des tarifs, cliquez sur **Aperçu des tarifs (PDF)** et choisissez **Tarifs en vigueur**
pour télécharger tous les tarifs en vigueur aujourd’hui. Le document reprend les catégories et l’ordre des
lignes de la facture (énergie, frais de réseau, taxes et comptage).

- Chaque période tarifaire figure sur une ligne avec le même libellé que dans le contrat de participation
  (HP/HC, mois pour une période saisonnière ou plage horaire pour une période ordinaire).
- Pour un **tarif en pourcentage**, chaque période occupe une ligne. Une période à taux unique donne une seule
  formule (par exemple `18.00 % × 29.50 ct./kWh`). Si le pourcentage varie selon l’heure, chaque période porte
  le même nom que pour un tarif au kWh. Le calcul utilise les mêmes tarifs du réseau que le contrat de
  participation. Si le tarif de référence comporte plusieurs périodes, une note précise que le prix de base
  affiché peut différer du prix effectivement appliqué à chaque relevé.
- Pour les **frais communs**, le document précise la clé de répartition (à parts égales ou selon la
  pondération). Le montant indiqué est le total à répartir entre tous les participants.
- Le document précise le traitement de la TVA du RCP. Avec le réglage **Non assujetti — intégrer la TVA
  dans les prix**, l’aperçu porte la mention **TVA incluse**. Les prix indiqués sont nets. La facture
  répercute la TVA en amont sur les composantes concernées.
- **Toutes les versions, y compris remplacées et futures** inclut aussi les versions qui ne sont pas en vigueur
  aujourd’hui. Elles apparaissent en gris avec leurs dates de début et de fin au lieu de la mention « dès
  le… ». Pour les tarifs en pourcentage passés ou futurs, les prix sont indicatifs et se fondent sur les tarifs
  du réseau en vigueur à la date du document.

L’aperçu reflète toujours la situation du jour. Vous ne pouvez pas encore choisir une autre date. Seuls les
gestionnaires, les personnes disposant d’un accès en lecture seule à la communauté et les administrateurs
peuvent le télécharger. Les participants retrouvent déjà ces informations dans leur contrat de participation ou
sur leur facture.

## Frais supplémentaires

Les tarifs couvrent les coûts récurrents. Pour répercuter une dépense **ponctuelle**, par exemple les frais de
port d’un envoi de factures, une réparation ou un émolument unique, ouvrez **Facturation → Factures** et
choisissez la période. Saisissez la dépense sous **Frais supplémentaires**, en dessous des factures. openZEV
l’ajoute sur une ligne distincte de la facture concernée, sous **Autres frais**.

![Frais supplémentaires de la période avec avertissement de verrouillage dès la première approbation](../screenshots/08j-period-charges.png)

Les frais sont enregistrés séparément de la facture. Ils sont donc **conservés lors de la régénération**. La
ligne réapparaît chaque fois que vous régénérez le brouillon.

### Ajouter des frais supplémentaires

Cliquez sur **Ajouter des frais supplémentaires** et renseignez les champs suivants.

| Champ | Signification |
| --- | --- |
| **Description** | Ce qui apparaît sur la ligne de facture, par exemple *Frais de port, mars* |
| **Montant total (CHF)** | Le coût total, supérieur à zéro |
| **Date** | Détermine qui paie les frais (voir ci-dessous). Elle doit se situer dans la période de facturation sélectionnée. |
| **Qui paie** | *Tous les participants*, ou *Participants choisis* |
| **Répartition** | *À parts égales* ou *Selon la pondération* des participants (voir [Pondération](03-participant-management.md#pondération)). Ce champ apparaît uniquement si plusieurs personnes paient. |
| **TVA** | *Imposable* ou *Débours* (voir ci-dessous) |

Le tableau **Qui paie quoi** sous le formulaire actualise la part de chaque participant au fil de la saisie.
Vous pouvez ainsi vérifier la répartition avant l’enregistrement. Le calcul est le même que sur la facture.

### Date déterminante

La **date** des frais détermine la période de facturation et les personnes concernées. Seules les personnes qui
participaient au RCP à cette date paient leur part. Les personnes arrivées plus tard ou parties plus tôt ne
paient rien. La répartition est identique, que vous génériez une seule facture ou toutes les factures de la
période.

Si l’option **Tous les participants** inclut une personne dont la participation a été
[archivée](03-participant-management.md#effacer-les-coordonnées-après-le-départ), openZEV bloque la saisie de
nouveaux frais. Choisissez **Participants choisis** si les frais incombent à d’autres participants. La
répartition des frais déjà enregistrés reste inchangée.

### Arrondi

Comme pour les [frais communs](#répartition-des-frais-communs), chaque part est arrondie séparément au centime.
Ainsi, pour CHF 10.00 répartis entre trois personnes, chaque facture indique CHF 3.33, soit CHF 9.99 au total.
Le formulaire vous avertit si l’arrondi laisse un solde à recouvrer ou si la somme facturée dépasse légèrement
le total. Une part arrondie à zéro est omise.

### TVA

| Traitement | À utiliser pour | Effet pour une communauté assujettie à la TVA |
| --- | --- | --- |
| **Imposable** (par défaut) | Une prestation ou une dépense propre à la communauté | Le montant entre dans la base imposable. La TVA s’y ajoute. |
| **Débours** | Frais engagés au nom et pour le compte du participant, refacturés séparément au prix coûtant (postes neutres). | Aucune TVA n’est ajoutée. |

> **Vérifiez auprès de votre conseiller fiscal** qu’une dépense peut être traitée comme un débours. openZEV applique le traitement choisi sans en vérifier le bien-fondé.

Si la communauté n’est pas assujettie à la TVA ou intègre la TVA en amont dans les prix, les frais sont
facturés tels que vous les avez saisis.

### Modification et suppression

Utilisez le menu d’actions de la ligne pour modifier ou supprimer des frais. Les brouillons qui comportent
déjà ces frais conservent l’ancienne ligne jusqu’à leur régénération. La
[Vue d’ensemble](09-invoice-management.md#tâches-de-facturation-par-période-dans-la-vue-densemble) signale ces
brouillons à l’étape **Frais supplémentaires**.

### Verrouillage de la période dès la première approbation

Dès qu’**une seule facture** de la période est approuvée, envoyée ou payée, tous les frais supplémentaires de
cette période sont **verrouillés**. Les factures annulées ne comptent pas. Vous ne pouvez plus ajouter,
modifier ou supprimer de frais et un avertissement remplace le bouton **Ajouter des frais supplémentaires**. Le
verrouillage s’applique à toute la communauté, même aux participants qui ne paient pas ces frais. Toutes les
factures de la période reposent ainsi sur les mêmes frais. Pour apporter une modification par la suite,
corrigez la facture concernée. Si elle est déjà payée, consultez la procédure de
[correction au moyen d’un avoir](09-invoice-management.md#corriger-une-facture-payée-au-moyen-dun-avoir).
Vous pouvez aussi enregistrer la dépense sur une période ultérieure.

Saisissez tous les frais **avant d’approuver la première facture de la période**, puis régénérez les
brouillons.

Les frais supplémentaires sont inclus dans l’[archive d’exportation du RCP](17-zev-transfer.md) et dans les
sauvegardes.

## Conseils pour configurer les tarifs

- Choisissez des noms explicites comme `Énergie locale HP 2026-T2`, `Énergie du réseau 2026` et
  `Frais fixes mensuels`. Évitez les noms vagues comme `Tarif1`, `FraisX` ou `nouveau_prix`.
- Préparez les tarifs saisonniers avant leur entrée en vigueur. Vérifiez le résultat sur un brouillon de facture.
- À la fin de chaque trimestre, comparez les montants facturés aux coûts réels du RCP.

## Étapes suivantes

- **Vérifier la qualité des données :** [Analyse des données de mesure](06-metering-analysis.md)
- **Comprendre la répartition :** [Répartition de l’énergie](08-billing-allocation-explained.md)
- **Facturer une dépense ponctuelle :** [Frais supplémentaires](#frais-supplémentaires)
- **Générer les factures :** [Gestion des factures](09-invoice-management.md)

## Diagnostic de l’importation

Les messages d’importation s’affichent dans la langue de l’interface. Pour comprendre une erreur, ouvrez
**Détails techniques**. Certaines précisions peuvent apparaître en anglais.
