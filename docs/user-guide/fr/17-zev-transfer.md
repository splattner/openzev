# Exportation et importation d’un RCP

Pour transférer une communauté entre deux instances d’openZEV, utilisez une archive. Pour transférer uniquement
les tarifs, ne laissez cochée que la section **Tarifs**.

![Fenêtre d’exportation avec les sections à inclure](../screenshots/06e-zev-export.png)

## Quand exporter un RCP

- **Transférer une communauté d’une instance à une autre** — d’une installation d’essai à une installation de
  production, ou entre fournisseurs d’hébergement.
- **Conserver une copie hors de l’instance** — l’archive contient une copie lisible des données. Par défaut,
  l’exportation comprend les paramètres, les participants, les points de mesure, les tarifs et les frais.
  Cochez aussi les relevés et les factures pour conserver l’historique de facturation. Ajoutez les PDF si vous
  avez besoin des documents originaux.
- **Créer une communauté sur le modèle d’une autre** — exportez les tarifs, importez-les puis ajoutez les
  participants et les points de mesure manuellement. Pour transférer aussi les points de mesure et leurs
  affectations, vous devez inclure les participants.

Chaque importation crée un **nouveau RCP** avec de nouveaux identifiants internes. Les signets, les entrées du journal
d’audit et les références dans d’autres systèmes pointent toujours vers l’original. Pour restaurer les données
en place, utilisez [Sauvegardes](18-backups.md).

## Exporter

1. Ouvrez **Configuration → Paramètres → Export / transfert** pour la communauté.
2. Dans la carte **Archive de transfert**, cliquez sur **Exporter le RCP**.
3. Choisissez les sections à inclure. Par défaut, les paramètres du RCP, les participants, les points de
   mesure, les tarifs et les frais sont sélectionnés. Les relevés, les factures, les PDF des factures et les
   documents des participants sont volumineux et leur transfert peut prendre du temps. Ces sections sont donc
   désélectionnées par défaut.
4. Cliquez sur **Télécharger l’archive**.

Vérifiez le nom de la communauté dans le volet d’exportation. Si vous changez d’onglet, les modifications en
cours sont conservées et le bouton **Enregistrer** reste disponible. Les administrateurs, les gestionnaires et
les utilisateurs disposant d’un accès en lecture seule peuvent exporter les données même si la communauté est
désactivée. Seuls les administrateurs peuvent importer une archive, depuis la liste des RCP de la plateforme.

Dans ce même onglet, cliquez sur **Désactiver** pour désactiver la communauté sans supprimer ses données.
Les gestionnaires et les utilisateurs en lecture seule
conservent l’accès en lecture. Les participants peuvent toujours ouvrir les documents déjà reçus dans **Mes
documents** mais perdent l’accès aux autres données de la communauté. Seul un administrateur peut réactiver la
communauté.

Vous obtenez un fichier nommé `openzev-export-<community>-<date>.zip`.

> **L’archive contient des données personnelles.** Elle regroupe dans un seul fichier les noms, adresses postales et électroniques et profils de consommation complets des participants. Protégez-la comme la liste des participants. Chiffrez-la pendant le transfert et supprimez-la ensuite. Le journal d’audit indique les sections exportées.

### Sections

| Section | Données transférées |
|---|---|
| **Paramètres du RCP** | Nom, type, gestionnaire de réseau, fréquence de facturation, préfixe et langue des factures, délai de paiement, coordonnées bancaires, numéro de TVA, notes, modèle d’e-mail de facturation et notes pour les PDF des contrats |
| **Participants** | Noms, adresses, coordonnées et périodes de validité |
| **Points de mesure et affectations** | Bâtiments, compteurs de chaque bâtiment et participants auxquels chaque compteur était affecté avec les périodes correspondantes |
| **Tarifs** | Chaque tarif, toutes ses versions et leurs périodes tarifaires |
| **Frais supplémentaires** | [Frais supplémentaires](07-tariff-configuration.md#frais-supplémentaires) ponctuels de la communauté et participants auxquels ils sont facturés. Nécessite **Participants**. |
| **Relevés de compteur** | Relevés facturables par compteur, avec la provenance et la qualité des données SDAT-CH. Les valeurs retenues en quarantaine figurent dans des fichiers CSV distincts. |
| **Données énergétiques propres (statistiques)** | Sources personnelles et communautaires avec l’historique enregistré par quart d’heure. À sélectionner explicitement (voir ci-dessous). |
| **Factures** | Factures, lignes de facture, paiements (y compris ceux des [fichiers bancaires](09-invoice-management.md#importer-les-paiements-de-la-banque)), signalements des corrections de relevés à vérifier et pièces attestant l’origine de ces corrections |
| **PDF des factures** | Document original de chaque facture dont le PDF a été généré. Nécessite **Factures**. |
| **Documents des participants** | Tous les documents reçus par les participants (factures, contrats, décomptes et documents de l’exploitant), avec les fichiers tels qu’ils ont été remis. Nécessite **Participants**. |

### Paiements bancaires sur un compte commun

Si plusieurs communautés utilisent le même compte, exportez-les toutes avant de reprendre l’importation des
paiements. L’archive conserve les montants déjà attribués au moment de l’exportation. Une deuxième communauté
exportée au même moment apporte ses propres écritures sans les déduire deux fois. Des installations distinctes ne
voient pas leurs écritures ultérieures respectives. Si une importation devait utiliser deux fois le même paiement,
openZEV refuse le transfert. Consultez le relevé bancaire et rapprochez les changements intervenus entre les
exportations.

Pour retrouver les écritures antérieures après un transfert, choisissez le statut **Comptabilisés** sous
**Facturation → Paiements reçus**. L’historique des fichiers importés reste sur l’ancienne installation.

### Vos données énergétiques

Pour transférer les sources et leur historique, cochez **[Données énergétiques propres (statistiques)](20-energy-data.md)**,
**Participants** et **Points de mesure et affectations**. Une requête sans liste de sections exclut ces données.

L’archive contient les informations sur les sources, par exemple le nom ou l’identifiant Solar Manager. Elle
exclut les clés, les jetons d’envoi et les connexions en direct. Les sources importées sont déconnectées au
départ.

- Les participants reconnectent leurs propres sources sous **Mes points de mesure**.
- Les gestionnaires reconnectent les sources gérées par la communauté, y compris le point de raccordement au
  réseau, sous **Paramètres → Données énergétiques**.

La boîte de dialogue désactive les sections dont les conditions ne sont pas remplies et explique ce qu’il faut
sélectionner. Par exemple, **PDF des factures** nécessite **Factures**.

Après l’importation, l’option **Code QR pour les participants sur la facture** est désactivée par défaut.
Si nécessaire, réactivez-la dans le nouveau RCP. Ce réglage ne concerne pas le code QR de la section paiement.

Les tarifs et les factures sont **indépendants**. Chaque facture conserve les prix effectivement facturés, sans
dépendre des tarifs actuels. Vous pouvez donc transférer l’historique de facturation sans les tarifs et
inversement.

### Éléments volontairement exclus

- **Équipes et droits d’accès.** La composition des équipes et leurs liens avec les organisations restent sur
  l’instance d’origine. Vérifiez les accès après l’importation.
- **Comptes utilisateurs.** Les participants sont exportés sans lien avec un compte. L’archive ne peut donc
  conférer aucun droit d’accès.
- **PDF des factures.** Si vous ne cochez pas **PDF des factures**, les factures importées n’ont pas encore de
  PDF. openZEV générera les PDF à partir du modèle actuel. Ils pourront donc différer des fichiers remis aux
  participants. Cochez cette section pour conserver les originaux, notamment si vous fermez la communauté.
- **Modèles d’e-mails et de PDF de la plateforme.** Ces personnalisations s’appliquent à toute l’instance. En
  revanche, l’archive inclut le modèle d’e-mail de facturation du RCP et les notes de contrat dans les
  paramètres du RCP.
- **Événements d’audit, journaux d’importation et paramètres système.** Ces données appartiennent à l’instance.

## Importer

L’importation est **réservée aux administrateurs**, car elle crée un nouveau RCP sur l’instance.

1. Ouvrez **Plateforme → Vue d’ensemble → RCP**.
2. Cliquez sur **Importer un RCP**.
3. Choisissez l’archive `.zip`. openZEV lit son manifeste et affiche le contenu de l’archive et le
   nombre d’entrées par section.
4. Si vous le souhaitez, modifiez le **Nom du nouveau RCP**.
5. Décochez les sections à exclure.
6. Cliquez sur **Importer**.

L’administrateur qui effectue l’importation devient gestionnaire du nouveau RCP. La section des participants
comprend également les personnes et organisations de la communauté, même si elles n’y participent pas, ainsi
que les rôles d’émetteur, de représentant et de propriétaire foncier et leur date de début. Les archives des
anciennes versions d’openZEV ne précisent pas l’émetteur. Les documents portent alors le nom de la communauté
jusqu’à ce que vous en désigniez un.

> **Chaque importation réussie crée une nouvelle communauté.** En cas de doute sur le résultat de l’importation, consultez la liste des RCP avant de réessayer.

### Participants importés sans compte associé

Même si un compte existe déjà sur l’instance avec la même adresse e-mail, openZEV **ne lui associe pas
automatiquement les participants importés**. Sinon, toute personne capable de modifier le fichier pourrait
donner accès aux données de la communauté à un compte existant. Associez les comptes manuellement après
l’importation. Voir [Gestion des participants](03-participant-management.md).

### Numéros de facture

La numérotation reprend au-dessus du numéro de facture importé le plus élevé. Sans factures à importer, la
numérotation commence à 1.

Les factures importées conservent leurs références de paiement et les coordonnées des comptes des créanciers.
Si la même référence est déjà utilisée pour le même compte sur l’instance cible, openZEV indique la facture
concernée et annule toute l’importation.
Pour une copie d’essai sur la même instance, décochez **Factures**. Cela désélectionne également **PDF des factures**.
Vérifiez aussi
[si des identifiants de compteur sont utilisés en double](#unicité-des-identifiants-des-points-de-mesure-dans-linstance).
Pour conserver l’historique complet, importez-le dans une instance distincte.

## En cas de refus de l’importation

Une erreur de validation annule l’importation entière. La boîte de dialogue regroupe les problèmes qu’elle a
trouvés par section et par entrée et explique chaque erreur.

### Chevauchement de périodes tarifaires

Si un tarif comporte à la fois un prix uniforme et un prix variable selon l’heure pour le même mois, openZEV
indique à l’importation le tarif et les mois concernés. Dans la communauté d’origine, modifiez les périodes
tarifaires pour que les deux prix s’appliquent à des mois différents ou définissez des tranches horaires pour
ces mois. Exportez ensuite la communauté et importez la nouvelle archive.

### Unicité des identifiants des points de mesure dans l’instance

C’est le motif de refus le plus fréquent. Chaque identifiant de point de mesure doit être unique dans
l’instance. Si une autre communauté utilise déjà l’un des identifiants à importer, openZEV refuse l’importation.

Exemple de message renvoyé par l’API en anglais :

```
Metering point 'CH-DEMO-CONS-0001' already exists on this instance.
Meter ids are unique instance-wide, so this ZEV cannot be imported
alongside the one that already holds this meter.
```

La boîte de dialogue nomme chaque compteur en conflit. Pour une copie d’essai, décochez **Points de mesure et
affectations**. Pour conserver les compteurs et leurs relevés, importez dans une instance différente.

### Versions du format

Chaque archive indique la version de son format. Si l’instance cible ne prend pas en charge cette version,
openZEV refuse l’archive entière. Voici un exemple de message sur une ancienne instance qui ne lit que la
version 1 du format.

```
Unsupported archive format version 2. This instance reads version(s): 1.
```

Mettez à niveau l’instance cible et réessayez.

**Archives sans bâtiments.** Vous pouvez importer les archives créées avant l’introduction des bâtiments
(format 5 ou antérieur). openZEV crée un seul bâtiment pour un RCP et un bâtiment par adresse de
facturation distincte pour un RCPv. Cette attribution est approximative. Vérifiez les
[bâtiments](04-metering-points.md#bâtiments) après l’importation. Sans la section des points de mesure, la
nouvelle communauté ne comprend qu’un bâtiment.

### Archives endommagées ou incohérentes

openZEV vérifie le fichier ZIP, le manifeste et les fichiers de relevés avant de créer la communauté.
Si un fichier est illisible ou si le nombre d’entrées d’une section diffère de celui indiqué dans le
manifeste, openZEV refuse l’archive et indique la cause du problème.

### Noms des fichiers de relevés

Dans l’archive, les relevés de chaque compteur se trouvent dans un fichier qui porte l’identifiant du compteur
suivi d’une courte somme de contrôle. Ainsi, même si deux identifiants comme `A/B` et `A_B` donnent le même nom
après remplacement des caractères spéciaux, les fichiers restent distincts.

## Contenu de l’archive

Ouvrez l’archive ZIP pour vérifier les données avant le transfert.

```
openzev-export-demo-community-2026-08-04.zip
  manifest.json          version du format, date et heure d’exportation, sections et nombre de lignes
  zev.json               paramètres de la communauté
  participants.json
  buildings.json         bâtiments de la communauté
  metering_points.json   points de mesure, affectations et bâtiment de chaque compteur
  tariffs.json           versions et périodes tarifaires
  invoices.json          factures, lignes de facture et paiements
  bank_transactions.json paiements bancaires, soldes communs et identifiants des écritures groupées
  readings/<meter>.csv   un fichier par compteur (nom avec somme de contrôle abrégée)
  supplementary_sources.json            sources de données énergétiques, si sélectionnées
  supplementary_readings/<meter>.csv    relevés par quart d’heure, un fichier par compteur avec historique
  invoices/pdf/<invoice>.pdf   un fichier par facture avec PDF généré, si sélectionné
  delivered_documents.json     documents des participants, si sélectionnés
  delivered_documents/<id>.pdf fichiers remis, un par document
```

Les frais supplémentaires figurent dans `charges.json` et les valeurs retenues non facturables dans
`quarantine/` si l’archive contient ces données.

Les relevés facturables de `readings/` reprennent les colonnes de l’[importation des données de mesure](05-metering-import.md)
(`meter_id`, `timestamp`, `energy_kwh`, `direction`). Les colonnes `resolution` et `import_source` permettent
de conserver la résolution et la source lors du transfert de l’archive. Pour récupérer les relevés facturables
d’un seul compteur, vous pouvez importer son fichier CSV comme d’habitude.

## Taille et durée

Les relevés se compressent bien. À titre indicatif, pour trois compteurs et quatre mois de relevés au quart
d’heure (34 848 relevés), l’archive occupe 180 Ko. Dans cet exemple, l’exportation a pris environ une seconde
et l’importation environ sept secondes.

Plus la communauté compte de compteurs et d’années de relevés, plus l’exportation prend de temps.
Gardez la page ouverte pendant l’exportation. Si le délai expire, demandez à
l’administrateur de vérifier les délais d’attente du serveur et du proxy avant de réessayer.

> **Chaque importation crée un nouveau RCP.** Vous ne pouvez pas compléter une communauté en important
> plusieurs archives successives. La présence des mêmes identifiants de compteur bloque l’importation suivante.

## Sujets connexes

- [Configurer le RCP](02-zev-setup.md) — créer une communauté à partir de zéro
- [Gestion des participants](03-participant-management.md) — lier des comptes après une importation
- [Importation des données de mesure](05-metering-import.md) — importer uniquement des relevés de compteur
- [Administration de la plateforme](14-admin-console.md) — accéder à l’importation d’un RCP depuis la rubrique
  **Plateforme** de la barre latérale

## Remarques sur l’importation

Les messages d’importation courants s’affichent dans la langue de l’interface. Cliquez sur **Détails
techniques** pour consulter les précisions supplémentaires, parfois en anglais.
