# Gestion des participants

## Qu’est-ce qu’un participant ?

Un **participant** est une personne ou une organisation qui consomme ou produit de l’énergie dans la
communauté. L’affectation des points de mesure détermine les relevés pris en compte sur ses factures.

![Liste des participants avec les affectations de points de mesure et les contrats émis](../screenshots/03-participants.png)

## Ajouter un participant

En tant que gestionnaire, ouvrez **Participants** dans la communauté concernée. Si la liste ne peut pas
être actualisée, sélectionnez **Réessayer** dans le formulaire. Un échec temporaire n’efface pas vos
modifications. Si l’actualisation échoue après l’enregistrement, sélectionnez **Réessayer** avant de modifier
un participant existant.

![Formulaire de participation pour une organisation](../screenshots/03c-participant-organisation.png)

Enregistrez vos modifications avant de changer de communauté. Un changement de communauté ou la perte des
droits d’écriture ferme les formulaires et les demandes de confirmation. Un enregistrement en cours peut se
terminer dans la communauté initiale sans fermer le nouveau brouillon ouvert dans une autre communauté.

1. Cliquez sur **Nouveau participant** ou **Créer le premier participant** si la liste est vide.
2. Saisissez les données du participant :
   - **Type** — choisissez **Personne** ou **Organisation** (entreprise, association). Pour une organisation,
     les factures sont établies au **Nom de l’organisation**. Le prénom et le nom de la personne de contact
     sont alors facultatifs.
   - **Titre** (facultatif), **Prénom** et **Nom de famille** (obligatoires pour une personne).
   - **Deuxième ligne de nom** (facultative) — indiquez par exemple un autre membre du ménage ou « c/o … ».
     Cette ligne figure sous le nom sur les factures, les contrats et la QR-facture.
   - **E-mail** (obligatoire) — adresse à laquelle envoyer les liens d’invitation et les factures.
   - **Téléphone** (facultatif)
   - **Adresse** — indiquez la rue, le code postal et la localité à faire figurer sur la facture. L’adresse de
     facturation peut différer de celle du [bâtiment](04-metering-points.md#bâtiments) où se trouvent les
     compteurs. Si une adresse a été enregistrée pour un bâtiment de la communauté, **Reprendre l’adresse d’un
     bâtiment** remplit ces champs.
   - **Notes** (facultatives, à usage interne)

3. Définissez la période de validité.
   - **Date de début** — date d’entrée du participant (par défaut, aujourd’hui).
   - **Date de fin** — date de départ. Laissez ce champ vide si la participation se poursuit.

   > **Conseil** — la période de validité délimite les jours de participation à facturer.

4. Indiquez la **Pondération** ou laissez le champ vide pour utiliser la valeur par défaut `1`. Voir
   [Pondération](#pondération).

5. Cliquez sur **Enregistrer le participant**.

Si une personne ou une organisation participe déjà au RCP, utilisez **Même personne ou organisation que** en
haut du formulaire pour ajouter une deuxième participation, par exemple après un déménagement au sein du RCP.
Le nom, les coordonnées et l’adresse restent communs aux deux fiches. Si vous modifiez ces données, la modification
s’applique à toutes les participations de cette personne ou organisation.

La nouvelle ligne affiche le nom, les rôles, les coordonnées, l’adresse et les dates de participation. Les
icônes **E-mail**, **Adresse** et **Point de mesure** indiquent en vert les données présentes et en rouge
celles qui manquent. Une coche sous **Invitation** indique que le participant a utilisé son lien d’invitation
(voir ci-dessous). Sur une ligne marquée **À vérifier**, cliquez sur le texte rouge pour compléter les données.
Pour l’e-mail ou l’adresse, le formulaire du participant s’ouvre. Pour un compteur manquant, vous accédez aux
**Points de mesure**.

Les onglets au-dessus de la liste affichent le nombre de résultats et permettent de filtrer la liste : **Actuels et à venir** (par
défaut), **À vérifier**, **Sans point de mesure** et **Terminée**. Les participants dont la participation a
pris fin apparaissent seulement sous **Terminée**. Sélectionnez à nouveau l’onglet actif ou choisissez
**Actuels et à venir** pour revenir à la liste par défaut.

Si une personne a plusieurs participations, l’emplacement ou l’identifiant du point de mesure figure sous son
nom pour chaque participation associée à un seul point de mesure. Vous pouvez ainsi distinguer un appartement
d’une place de stationnement.

Dans l’onglet sélectionné, recherchez un nom, une adresse e-mail, une adresse postale ou le libellé du compteur
affiché sur la ligne. Vous pouvez saisir le nom et la localité dans n’importe quel ordre, avec ou sans accents.
Si seul un autre onglet contient des résultats, choisissez **Afficher les participations terminées** ou **Afficher les
participants actuels et à venir** pour conserver votre recherche. **Effacer les filtres** rétablit la liste par
défaut ou ouvre l’onglet **Terminée** si toutes les participations sont terminées.

## Importer des participants depuis un fichier CSV

Les gestionnaires et les administrateurs peuvent ajouter jusqu’à 100 participants à la fois dans une communauté active.

1. Dans **Participants**, vérifiez le nom de la communauté et cliquez sur **Importer un CSV**.
2. Cliquez sur **Télécharger le CSV d’exemple** et remplacez les lignes d’exemple. Conservez les noms des
   colonnes. Vous pouvez supprimer les colonnes facultatives inutiles. Une colonne sans en-tête doit rester
   vide sur toutes les lignes.
3. Sélectionnez votre fichier et cliquez sur **Aperçu**. À ce stade, aucun participant n’est créé.
   Les lignes à corriger apparaissent en premier. Les dates suivent le format de la liste des participants.
   Corrigez les erreurs dans le fichier, puis sélectionnez-le à nouveau.
4. **Vérifiez les adresses e-mail.** Si un compte existe déjà à l’une de ces adresses, son titulaire aura
   accès à la participation correspondante. Cochez la case de confirmation et cliquez sur **Créer les
   participants** dans les 15 minutes qui suivent l’aperçu.

| Colonnes | Contenu |
|---|---|
| `email`, `valid_from` | Adresse e-mail et date d’entrée obligatoires. Saisissez les dates au format `2026-01-31` ou `31.01.2026`. |
| `kind`, `last_name`, `first_name`, `organisation_name` | Pour une personne, indiquez au moins le nom de famille (`last_name`). Pour une organisation, saisissez `organisation` dans `kind` et renseignez `organisation_name`. Le nom et le prénom désignent alors la personne de contact. |
| `valid_to` | Date de fin facultative. Laissez la case vide pour une durée indéterminée. |
| `title`, `name_addition` | Titre (`mr`, `mrs`, `ms`, `dr` ou `prof`) et deuxième ligne de nom, tous deux facultatifs. |
| `phone`, `address_line1`, `address_line2`, `postal_code`, `city`, `notes` | Téléphone, adresse de facturation et remarques internes, facultatifs. |

Les colonnes `kind` et `title` acceptent les majuscules et les minuscules, par exemple `Person` et `Dr`.
Dans Excel, choisissez le format **Texte** pour les numéros de téléphone et les codes postaux afin de
conserver les zéros initiaux. Enregistrez le fichier au format **CSV UTF-8** (256 Kio au maximum).

openZEV importe toutes les lignes ou aucune. Pour chaque nouvelle adresse, il crée un compte sans mot de passe.
Il n’envoie aucune invitation. Si une adresse correspond à un compte disposant de son propre accès, seul un
administrateur peut effectuer l’importation.

Dans une communauté, une même adresse e-mail ne peut figurer qu’une fois avec la même date d’entrée.
Pour créer volontairement une deuxième participation, utilisez **Nouveau participant** et **Même personne
ou organisation que**. Si la connexion s’interrompt, vérifiez la liste avant de réessayer. Après l’importation,
[affectez les points de mesure](04-metering-points.md) et [envoyez les liens d’invitation](#e-mail-dinvitation).

## Exporter les données d’un participant

Les administrateurs et les gestionnaires peuvent préparer une archive ZIP pour une participation. Si la
communauté est désactivée, seuls les administrateurs le peuvent. Pour télécharger l’archive, utilisez le compte
qui l’a demandée. Il doit toujours disposer des droits nécessaires. Si vous avez besoin de l’archive après la fin de la participation,
téléchargez-la avant d’[effacer les coordonnées](#effacer-les-coordonnées-après-le-départ).

1. Dans **Participants**, vérifiez les dates de participation. Utilisez **Terminée** pour un ancien
   participant.
2. Choisissez **Plus** (⋯) → **Exporter les données du participant** → **Préparer le ZIP**. Rouvrez le même
   menu pour vérifier la progression.
3. Choisissez **Télécharger le ZIP** avant l’expiration affichée (24 heures par défaut). Préparez un nouveau
   ZIP si les données ont changé.
4. Dans `manifest.json`, vérifiez les champs masqués et les documents omis. Vérifiez l’identité du
   destinataire et examinez les notes et les PDF avant de partager les fichiers en toute sécurité.

Les données du compte et de connexion sont exclues. Vérifiez séparément si la demande porte aussi sur ces
données. L’archive inclut les relevés uniquement pour les périodes où les points de mesure étaient affectés
personnellement au participant. Consultez le
[contenu de l’archive](https://github.com/splattner/openzev/blob/main/docs/specs/2026-12-participant-data-export.md)
pour plus de détails.

### Vérifier les affectations et les contrats émis

Sélectionnez la flèche ou l’adresse sur la ligne du participant. La rubrique **Affectations de points de mesure**
indique les dates de chaque affectation ainsi que l’identifiant et l’emplacement actuels du point de mesure.
Cliquez sur l’identifiant pour retrouver ce point sous **Points de mesure**.

Sous **Contrats émis**, recherchez le numéro, la version et la date du document. Toute personne ayant accès à
la page peut télécharger le PDF exact sans émettre une nouvelle version ou envoyer quoi que ce soit au
participant.

## Accès au compte du participant

Les participants peuvent consulter leurs relevés, télécharger les factures reçues et modifier leur profil de
compte. Un lien de participant seul ne donne pas accès aux données des autres participants, aux paramètres de
la communauté, à la modification des tarifs ou à la génération de factures.

Les nouveaux participants ont un compte. Pour les comptes réservés aux participants, gérez le lien d’invitation
dans le menu **⋯** sur la ligne du participant. Vous pouvez envoyer les factures sans inviter le participant.

- **Envoyer le lien d’invitation** nécessite une adresse e-mail. **Copier le lien d’invitation** reste
  possible sans adresse e-mail.
- La réexpédition ou la copie réutilise le lien pendant 30 jours au maximum. Un lien expiré est automatiquement remplacé.
- **Révoquer le lien d’invitation** demande une confirmation, puis invalide immédiatement le lien. La
  révocation laisse le compte inchangé.

L’icône **Invitation** affiche *Non invité*, *Invité* (avec expiration), *Lien d’invitation utilisé*, **Invitation expirée**
ou **Invitation révoquée**. La page d’invitation affiche l’[avis de confidentialité](14-admin-console.md#confidentialité)
de l’opérateur. Après la connexion directe, choisissez **Ouvrir mon compte** pour continuer. Les participants
peuvent définir un mot de passe sous **Compte → Sécurité**. Cette action révoque le lien d’invitation. La
modification de la fiche et les connexions par lien n’effacent pas le mot de passe choisi par le participant.
Si une ancienne version l’a supprimé, le participant doit en définir un nouveau. Les gestionnaires mettent à
jour l’adresse e-mail dans la fiche du participant.

Les personnes dont le
[compte dispose d’un accès indépendant](11-roles-and-permissions.md#accorder-un-accès-indépendant-à-un-participant)
utilisent leur mode de connexion habituel. Vous ne pouvez ni leur envoyer ni copier de lien d’invitation.

Les administrateurs peuvent utiliser **Lier un compte existant** pour associer un compte sans droits
d’administration, même s’il est déjà utilisé dans une autre communauté. **Dissocier** révoque également l’ancien lien d’invitation. **Plateforme →
Comptes** répertorie les communautés de chaque compte.

Si l’envoi ou la copie d’un lien échoue parce que la fiche du participant a été modifiée entre-temps, actualisez la liste et
réessayez. Si le participant a été supprimé, il n’apparaîtra plus.

Si la dissociation échoue, une notification d’erreur apparaît même si vous avez fermé la fenêtre de
confirmation pendant l’opération. Choisissez à nouveau **Dissocier** pour réessayer.

La fiche indique aussi les rôles actuels du participant dans la communauté. L’**Émetteur** établit les factures
et les contrats, le **Représentant** agit auprès du gestionnaire de réseau et le **Propriétaire foncier**
possède le bien. L’émetteur figure en premier.

### Un participant a oublié son mot de passe

**Par e-mail.** Si le compte est actif et dispose d’un mot de passe ou d’un moyen de connexion indépendant,
choisissez **Mot de passe oublié ?**. Un compte indépendant permet d’utiliser le
[lien de réinitialisation](12-troubleshooting.md#mot-de-passe-oublié) même avant la définition du premier mot
de passe. Le lien est valable une heure et ne peut servir qu’une fois. La réinitialisation ferme les sessions
du participant sur tous ses appareils. Il se reconnecte avec le nouveau mot de passe et, si nécessaire, un
deuxième facteur.

**Par un lien de participant.** Pour les comptes réservés aux participants, envoyez ou copiez un lien
d’invitation depuis **⋯**. Les participants peuvent aussi demander un lien de connexion au moyen du
[code QR figurant sur la facture](02-zev-setup.md#accès-du-participant-depuis-la-facture), si disponible. Après
la connexion et la vérification éventuelle du deuxième facteur, ils disposent de **15 minutes**
pour réinitialiser leur mot de passe sous **Compte → Sécurité → Réinitialiser le mot de passe**. Une fois ce
délai écoulé, ils doivent se reconnecter au moyen d’un lien de participant. La réinitialisation maintient la
session sur l’appareil utilisé et ferme les autres sessions.

Si un administrateur exige un changement de mot de passe, la connexion par un lien de participant supprime
l’ancien mot de passe. Sous **Compte → Sécurité**, choisissez **Définir le mot de passe**. Dans ce cas, le
délai de 15 minutes ne s’applique pas.

Dans toutes les communautés du compte, les deux méthodes révoquent les liens d’invitation encore valables et
les liens de connexion encore valables demandés depuis une facture. Pour une connexion externe ou une
récupération sans e-mail, voir
[Rôles et autorisations](11-roles-and-permissions.md#un-utilisateur-ne-parvient-pas-à-se-connecter).

### Accorder un accès indépendant à un participant

Les moyens de connexion créés à l’aide d’un lien destiné à un participant ne permettent pas d’exercer des
droits indépendants. Si vous accordez un accès de gestion ou de consultation, openZEV envoie une invitation,
sauf si la personne dispose déjà d’un moyen de connexion indépendant. Pour connaître les étapes nécessaires et
les conséquences d’une mise à jour, consultez
[Accorder un accès indépendant à un participant](11-roles-and-permissions.md#accorder-un-accès-indépendant-à-un-participant).

## Contrat de participation

Si vous disposez de droits d’écriture, **Contrat (PDF)** émet et télécharge un contrat de participation à partir
des données du participant, des tarifs et des paramètres du RCP, y compris les notes contractuelles de l’onglet
**Documents et e-mails**. Si le contenu a changé, openZEV émet une nouvelle version numérotée lors du prochain
téléchargement. Sinon, vous téléchargez le PDF existant.

Pour les utilisateurs en lecture seule et les participations archivées, **Contrat (PDF)** télécharge la dernière
version émise. Pour récupérer une version particulière, développez la ligne et consultez la rubrique
[Contrats émis](#vérifier-les-affectations-et-les-contrats-émis).

## Modifier les données d’un participant

1. Ouvrez **Participants**.
2. Cliquez sur le nom du participant (ou sur **Modifier** dans son menu **⋯**).
3. Mettez à jour les champs au besoin.
4. Cliquez sur **Enregistrer le participant**.

Si une personne ou une organisation a plusieurs participations, toute modification de son nom, de ses coordonnées
ou de son adresse s’applique à chacune d’elles.

### Modifier les périodes de validité

- **Participation en cours** — Laissez le champ **Date de fin** vide.
- **Fin de participation** — Indiquez le dernier jour de participation dans **Date de fin**.

Les deux dates sont incluses. La date de fin doit être égale ou postérieure à la date de début. Si les dates
sont inversées dans une ancienne fiche, la facturation par lots exclut ce participant. Corrigez les dates avant
de générer des factures.

> **Important :** La modification des dates de validité ne modifie pas les factures existantes. La régénération d’une facture **brouillon** la recalcule avec les nouvelles dates ; les factures qui ont été approuvées, envoyées ou payées restent en l’état.

## Pondération

La **pondération** détermine la part des coûts communs que paie un participant. Elle s’applique dans les cas
suivants.

- [Points de mesure des parties communes](04-metering-points.md#points-de-mesure-des-parties-communes),
  dans tous les cas.
- Frais communs si vous avez choisi la clé de répartition *Selon la pondération* (voir
  [Configuration des tarifs](07-tariff-configuration.md#répartition-des-frais-communs)).

![Pondération dans le formulaire du participant](../screenshots/03b-participant-allocation-weight.png)

**Saisissez un nombre qui exprime le poids relatif de la participation. Ne saisissez pas de pourcentage.**
Avec les pondérations `1`, `1` et `2`, le troisième participant paie deux
fois plus que chacun des deux autres. Les parts s’élèvent à 25 %, 25 % et 50 %. Les valeurs `10`, `10` et `20`
donnent exactement le même résultat. Vous n’avez pas de total à respecter.

> **Différence avec la quote-part de propriété.** La pondération n’a pas la valeur juridique de la quote-part au sens de l’art. 712e du Code civil suisse (CC, en allemand ZGB). Si votre communauté a décidé de répartir les frais des parties communes selon les quotes-parts de propriété, vous pouvez les saisir comme pondérations. openZEV les traite comme de simples valeurs numériques.

La valeur par défaut est `1`. Si vous laissez le champ vide pour tous les participants, les coûts communs sont
répartis à parts égales.

La colonne **Pondération** indique la part actuelle de chaque participant et, en dessous, sa pondération et la
somme des pondérations. Par exemple, avec trois participants actifs de pondérations `1`, `1` et `2`, les deux
premières lignes affichent `25 %` au-dessus de `1 / 4`.

Le calcul tient compte des participations valables aujourd’hui en heure suisse, premier et dernier jours
compris. Pour les participations terminées ou à venir, un tiret (`–`) apparaît au-dessus de la pondération. La
recherche et les filtres ne modifient pas le total.

La part facturée peut différer. Pour l’énergie des parties communes, la participation à la date de chaque
relevé est déterminante. Pour les frais fixes communs, openZEV tient compte des participants concernés chaque
mois facturé.

### Choisir les pondérations

Votre communauté peut par exemple retenir l’un des critères suivants.

| Critère | Exemple de pondération |
| --- | --- |
| Répartition à parts égales (par défaut) | `1` pour tous |
| Surface habitable en m² | `85`, `120`, `64` |
| Nombre de pièces | `2.5`, `4.5`, `3.5` |
| Quote-part convenue | `142`, `210`, `98` |

Suivez le règlement de votre communauté. Vous pouvez attribuer une seule pondération par participant. Il n’est
donc pas possible de répartir les frais d’ascenseur selon les quotes-parts et les frais de buanderie selon la
surface habitable.

> **La nouvelle pondération s’applique aussi aux brouillons que vous régénérez pour une période passée.** Les factures déjà envoyées restent inchangées. Convenez donc des pondérations avant de lancer la facturation.

## Points de mesure du participant

Sous **Points de mesure**, vous affectez chaque point à un participant pour une période de validité donnée. La
mention **À vérifier** signale les participants sans point de mesure. Voir
[Points de mesure](04-metering-points.md).

## Carte

La carte présente les [bâtiments](04-metering-points.md#bâtiments) de la communauté. Elle est désactivée par
défaut. Un administrateur peut l’activer sous **Plateforme → Paramètres → Fonctionnalités**. Si elle est activée,
openZEV recherche le contour du bâtiment sur OpenStreetMap lorsque vous ajoutez ou modifiez son adresse. Les
adresses de facturation des participants ne sont jamais transmises. Pour savoir quelles données sont
communiquées à des services externes, voir [Confidentialité](14-admin-console.md#confidentialité).

- Cliquez sur le contour d’un bâtiment pour afficher son nom, son adresse et les participants auxquels ses
  compteurs sont actuellement affectés. Si aucun participant n’est concerné, un message le précise. Deux
  bâtiments situés au même endroit partagent un seul contour.
- Si une adresse manque, est incomplète ou comporte une erreur qui empêche de localiser le bâtiment, celui-ci
  n’apparaît pas sur la carte. Une note sous la carte indique combien de bâtiments sont absents. Vous ne pouvez
  pas les placer manuellement.
- Après l’ajout ou la modification d’une adresse, la localisation s’effectue en arrière-plan et peut prendre un
  instant. Si le bâtiment n’apparaît pas encore, actualisez la page.

Si la carte ne se charge pas, vous pouvez toujours gérer les participants. Utilisez **Réessayer** si
disponible, ou enregistrez votre travail et rechargez la page.

## Supprimer un participant

Lorsqu’un participant quitte la communauté, **mettez fin à sa participation sans supprimer sa fiche**.

1. Allez à **Participants**.
2. Cliquez sur le nom du participant (ou sur **Modifier** dans son menu **⋯**).
3. Dans **Date de fin**, indiquez le dernier jour de participation.
4. Cliquez sur **Enregistrer le participant**.

Les factures et les données passées restent intactes. Le participant n’est plus facturé pour les périodes
suivant la **Date de fin**. Il conserve l’accès aux documents antérieurs.

Terminez également les affectations correspondantes sous **Points de mesure**.

### Supprimer une fiche créée par erreur

Réservez **⋯ → Supprimer** aux participations créées par erreur. Cette action supprime définitivement la
participation, mais conserve le contact et le compte de connexion. openZEV refuse la suppression si la
participation est liée à une facture (même à l’état de brouillon ou annulée), à un avoir, à une affectation de
compteur, à une source de données énergétiques personnelle, à un contrat émis ou à un document remis. Des frais
supplémentaires bloquent aussi la suppression s’ils concernent explicitement la personne ou l’ensemble des
participants à une date comprise dans sa période de participation.

### Effacer les coordonnées après le départ

Une fois la participation terminée, les gestionnaires et les administrateurs de la plateforme peuvent effacer
les coordonnées du participant. **Cette opération est irréversible.** Vous ne pourrez plus créer de factures ni
modifier les affectations pour cette participation.
[Certains documents permettent encore d’identifier la personne](#conservation-des-données-des-participants).

1. Attendez le lendemain de la **Date de fin**. Faites en sorte que toutes les affectations prennent
   fin pendant la période de participation.
2. Terminez la facturation. Les factures payées doivent couvrir les affectations de compteurs personnels et
   partagés ainsi que les frais récurrents. Si vous annulez un brouillon, les dates concernées restent à
   facturer. Lors de la génération de la dernière facture, openZEV impute les avoirs ouverts. S’il reste un
   solde, versez-le et [enregistrez le remboursement](09-invoice-management.md#rembourser-un-avoir).
3. Vérifiez les [frais supplémentaires](07-tariff-configuration.md#frais-supplémentaires). Une part arrondie à
   CHF 0.00 ne nécessite aucune facture. Chaque part positive doit correspondre à une ligne distincte et vérifiée sur une
   facture payée. Si les anciennes factures ne comportent pas de lien vers les frais d’origine, l’absence de
   justificatif peut bloquer durablement l’effacement. Conservez la participation et examinez les pièces
   disponibles. Ne facturez pas ces frais une deuxième fois.
4. Transférez à une autre personne les éventuels rôles d’émetteur ou de représentant liés à cette
   participation.
5. Ouvrez **Participants → Terminée** et choisissez **⋯ → Retirer les coordonnées**. Lisez l’avertissement,
   tapez le nom affiché et confirmez.

La ligne porte la mention **Archivée**, une date et un identifiant court. openZEV efface les notes sur la
participation, dissocie le compte et révoque les liens d’invitation et d’accès aux factures. Les sources
personnelles de données énergétiques sont déconnectées. Les droits liés à cette participation prennent fin, y
compris l’accès aux documents reçus. Les autres rôles, droits d’accès et participations restent valables.

Pour cette participation, openZEV annule les demandes d’archives ZIP en attente et empêche toute nouvelle
demande ou tout nouveau téléchargement, y compris pour les administrateurs. Une fois la modification
enregistrée, openZEV supprime les archives déjà créées et réessaie en cas d’échec. Les téléchargements en cours
peuvent encore aboutir.

## Communication avec les participants

### E-mail d’invitation

Lorsque vous ajoutez un participant, openZEV ne lui envoie pas automatiquement d’invitation. Sur la ligne du
participant, choisissez **⋯ → Envoyer le lien d’invitation**. L’administrateur gère le modèle de cet e-mail.
Voir [Configuration des e-mails](10-email-configuration.md).

### Envoi des factures par e-mail

Un participant reçoit un e-mail avec la facture PDF lorsque vous envoyez la facture (état **Envoyée**). Aucun
e-mail n’est envoyé lorsqu’une facture est marquée comme payée. La
[fréquence de facturation](02-zev-setup.md#fréquence-de-facturation) dépend des paramètres du RCP.

## Conservation des données des participants

Vérifiez ce qui reste avant de répondre à une demande d’effacement de données personnelles.

- openZEV remplace le nom, l’adresse et les autres champs de contact par un identifiant et efface les notes de
  contact lorsque seule cette participation utilise le contact. Si une autre participation, un rôle daté ou un
  lien de compte distinct l’utilise, openZEV conserve le contact partagé et crée pour la participation archivée
  une fiche de remplacement avec un identifiant distinct. Le compte de connexion et ses données sont conservés.
- Les dates de participation, les pondérations, les affectations de compteurs et les relevés permettent de
  reconstituer les calculs antérieurs. Les factures, les avoirs, les paiements et les coordonnées du
  destinataire enregistrées à l’époque garantissent la traçabilité comptable.
- Les documents PDF, les contrats, les documents remis et leurs titres sont conservés tels quels. Ils peuvent
  encore identifier la personne. Le personnel autorisé conserve l’accès à ces documents.
- Le journal d’audit enregistre qui a effectué l’action et quand. Les journaux, les messages, les exportations
  annuelles, les sauvegardes et les copies déjà téléchargés ou envoyés peuvent encore contenir des noms.

openZEV ne détermine ni les données que vous devez conserver ni leur durée de conservation. Examinez les
données conservées et les droits d’accès distincts conformément à votre politique de conservation.

## Dépannage

**Le participant ne peut pas se connecter**

- Vérifiez l’adresse e-mail du participant. Elle lui sert d’identifiant de connexion.
- Survolez l’icône **Invitation** dans la colonne **Statut**. Si elle indique **Invitation expirée** ou
  **Invitation révoquée**, envoyez un nouveau lien.
- Pour un mot de passe oublié, voir [ci-dessus](#un-participant-a-oublié-son-mot-de-passe)

**Les factures des participants sont erronées**

- Vérifiez la période de validité du participant (**Date de début** et **Date de fin**)
- Vérifiez que les points de mesure sont correctement affectés
- Voir [Analyse des données de mesure](06-metering-analysis.md) pour vérifier la qualité des données

## Étapes suivantes

- **Affecter des points de mesure :** [Points de mesure](04-metering-points.md)
- **Importer des données de consommation :** [Importation des données de mesure](05-metering-import.md)
- **Vérifier la facturation :** [Répartition de l’énergie](08-billing-allocation-explained.md)
