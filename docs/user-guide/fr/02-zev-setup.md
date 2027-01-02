# Configurer le RCP

![Paramètres du RCP](../screenshots/06-zev-settings.png)

## Qu’est-ce qu’un RCP ?

Le regroupement dans le cadre de la consommation propre (RCP) permet à ses participants de partager
l’électricité produite sur place. Il peut être classique ou virtuel (RCPv).

- Les membres du RCP (participants) se partagent l’électricité solaire locale.
- La répartition tient compte de la consommation de chacun pendant chaque intervalle de mesure.
- Les membres de la communauté peuvent vérifier le calcul de leurs factures.

Vous pouvez gérer plusieurs RCP dans openZEV. Chacun a ses propres participants, points de mesure et tarifs.
Vous choisissez la fréquence de facturation séparément pour chaque RCP.

Les deux formes de regroupement se distinguent par le raccordement au réseau.

- **RCP** (*Zusammenschluss zum Eigenverbrauch*, ZEV) — les participants partagent un même raccordement au
  réseau.
- **RCPv** (*virtueller Zusammenschluss zum Eigenverbrauch*, vZEV) — chaque participant conserve son
  raccordement. Le regroupement repose sur les compteurs du gestionnaire de réseau.

## Créer un RCP

Il y a deux façons de créer un RCP :

### Option A – Inscription autonome

Les nouveaux utilisateurs peuvent s’inscrire eux-mêmes et créer leur RCP sans intervention de l’administrateur.

**Étape 1 : Inscrivez-vous sur la page de connexion**

1. Sur la page de connexion, sélectionnez **Créer un compte**.
2. Entrez votre **Adresse e-mail**. C’est votre nom de connexion.
3. Sélectionnez **Demander le lien de vérification**.

La confirmation est identique pour toutes les demandes acceptées. Si l’inscription est encore en attente, vous
pouvez demander un nouveau lien de vérification. En règle générale, openZEV envoie au maximum un lien par
adresse toutes les 15 minutes. Les comptes déjà activés ne reçoivent pas d’e-mail d’inscription.

**Créer un compte** apparaît uniquement si l’inscription autonome est activée. Un administrateur peut la
désactiver sous **Plateforme → Paramètres → Fonctionnalités**.

**Étape 2 : Vérifiez votre adresse e-mail**

1. Ouvrez l’e-mail de vérification de votre compte openZEV. Si vous utilisez openZEV en
   français, l’objet par défaut est « Confirmez votre adresse e-mail pour openZEV ».
   L’administrateur peut personnaliser cet objet.
2. Cliquez sur le lien de vérification (valable 24 heures).
3. openZEV ouvre la page **Définir votre mot de passe**. Si un message indique que le lien est incomplet,
   ouvrez le lien d’origine directement dans l’e-mail.

**Étape 3 : Définissez votre mot de passe (étape 1 sur 2)**

1. Saisissez un nouveau mot de passe d’au moins huit caractères.
2. Confirmez le mot de passe.
3. Cliquez sur **Définir le mot de passe et continuer**.

**Étape 4 : Créez votre RCP (étape 2 sur 2)**

1. Sous **Configurer votre RCP**, renseignez les champs suivants.

    - **Nom du RCP** — nom qui identifie votre communauté (obligatoire).
    - **Date de début** — date à laquelle le RCP entre en activité (par défaut aujourd’hui).
    - **Type de RCP** — choisissez **RCP** ou **RCPv**.
    - **Intervalle de facturation** — choisissez **Mensuel**, **Trimestriel**, **Semestriel** ou **Annuel**.
    - **Code postal (optionnel)** — numéro postal du lieu de raccordement au réseau. Il permet à openZEV de
      proposer le gestionnaire de réseau d’après le registre officiel de l’ElCom.
    - **Gestionnaire de réseau (optionnel)** — nom du gestionnaire de réseau de distribution (GRD).
    - **Bénéficiaire et coordonnées bancaires** — indiquez votre adresse. Elle figure sur la QR-facture comme
      adresse du créancier. Deux champs complètent cette rubrique.

        - **Nom de la banque du compte de paiement (optionnel)** — banque auprès de laquelle vous détenez le compte.
        - **IBAN pour QR-facture (optionnel)** — IBAN du compte sur lequel les participants effectuent leurs
          versements. Il est nécessaire pour les informations de paiement par code QR.

2. Cliquez sur **Créer le RCP et terminer**.
3. Vous accédez au tableau de bord en tant qu’émetteur et gestionnaire de votre nouveau RCP.

> **Remarque.** Si vous vous êtes inscrit vous-même, vous pouvez créer un seul RCP de cette manière. Vous en devenez gestionnaire. Pour gérer d’autres RCP, demandez à un administrateur de les créer ou à un autre gestionnaire de vous en donner l’accès.
>
> Indiquez l’IBAN du compte sur lequel les participants versent leurs paiements. Si vous saisissez un IBAN, indiquez aussi l’adresse du bénéficiaire pour pouvoir générer des QR-factures. Si vous passez cette étape, les coordonnées de paiement manqueront sur les factures jusqu’à ce que vous les ajoutiez dans **Facturation et paiement** dans les paramètres du RCP.

### Option B – Création par un administrateur avec l’assistant de configuration

Les administrateurs peuvent créer le RCP et le compte de la personne responsable dans le même assistant. Voir
[Plateforme → Vue d’ensemble → RCP](14-admin-console.md#gestion-des-rcp).

## Paramètres du RCP

Les **gestionnaires** configurent leur communauté dans les **Paramètres du RCP**. Dans la barre latérale,
choisissez **Configuration → Paramètres** (`/zev-settings`). Les paramètres sont regroupés par onglet.

- **Général** — nom, date de début, type de RCP, raccordement au réseau
- **Personnes et accès** — l’émetteur des factures, le représentant auprès du gestionnaire de réseau,
  les propriétaires fonciers, les personnes autorisées à gérer ou à consulter le RCP et les autres contacts (voir
  [Onglet Personnes et accès](#onglet-personnes-et-accès))
- **Facturation et paiement** — intervalle de facturation, langue de la facture, délai de paiement,
  présentation de la facture, code QR du participant, préfixe de la facture, coordonnées bancaires, TVA
- **Documents et e-mails** — modèle d’e-mail de facture, notes, notes contractuelles
- **Données énergétiques** — gestion des sources de données énergétiques du RCP et des participants
  lorsque cette fonction est activée (voir [Vos données énergétiques](20-energy-data.md))
- **Journal d’audit** — les événements d’audit de ce RCP (voir
  [Journaux d’audit](14-admin-console.md#journaux-daudit))
- **Export / transfert** — exportation d’une archive complète du RCP. Voir
  [Exportation et importation d’un RCP](17-zev-transfer.md).

Les onglets **Général**, **Facturation et paiement** et **Documents et e-mails** partagent la même barre
d’enregistrement. Un point repère chaque onglet modifié et la barre indique où des changements restent à
enregistrer. Vous pouvez changer d’onglet sans perdre vos modifications. Cliquez sur **Enregistrer** pour
vérifier tous les paramètres et accéder au premier champ non valide. Si vous changez de communauté ou quittez
les paramètres sans avoir enregistré vos modifications, openZEV vous demande de confirmer. Dans les onglets
**Personnes et accès** et **Données énergétiques**, chaque action est enregistrée immédiatement. Si vous
disposez d’un accès en lecture seule, les valeurs apparaissent sous forme de texte.

### Onglet Général

La première ligne regroupe le nom, la date de début et le type de RCP. La date de début est obligatoire.
Aucun bouton ne permet de l’effacer.

| Paramètre | Objet | Requis |
| --- | --- | --- |
| **Nom** | Nom de la communauté | Oui |
| **Date de début** | Date de mise en service du RCP | Oui |
| **Type de RCP** | **RCP** ou **RCPv** | Oui |

#### Raccordement au réseau

Dans **Raccordement au réseau**, le texte d’aide figure sous chaque champ.

| Paramètre | Objet | Requis |
| --- | --- | --- |
| **Code postal** | Le numéro postal du raccordement au réseau permet à openZEV de proposer un gestionnaire de réseau et l’URL de son fichier tarifaire. Voir [Comparer les tarifs importés avec les prix de l’ElCom](07-tariff-configuration.md#comparer-votre-sélection-avec-les-prix-de-lelcom). | Non |
| **Gestionnaire de réseau** | Nom du GRD (*Verteilnetzbetreiber*, VNB) | Non |
| **URL du fichier tarifaire** | Adresse à laquelle le gestionnaire de réseau publie ses tarifs dans un format lisible par machine (art. 7b OApEl). Elle sert à [importer les tarifs](07-tariff-configuration.md#importer-les-tarifs-du-gestionnaire-de-réseau). Un lien vers l’importation figure à la fin de l’aide du champ, sauf pour les personnes disposant d’un accès en lecture seule. | Non |
| **Point de raccordement au réseau** | Identifiant EAN du point de raccordement (*Verknüpfungspunkt*) | Non |

> **Conseil.** Saisissez un **Code postal**. openZEV propose les gestionnaires de réseau répertoriés pour ce
> numéro postal dans le registre officiel de l’ElCom. Cliquez sur le nom de votre gestionnaire pour remplir
> le champ **Gestionnaire de réseau**.
>
> Si le registre indique l’adresse du fichier tarifaire, cliquez sur **Tester cette URL**. Le gestionnaire
> peut avoir déplacé le fichier depuis la dernière mise à jour du registre. Si le test réussit, cliquez sur
> **Utiliser cette URL** pour remplir le champ **URL du fichier tarifaire**. openZEV ne remplace jamais une
> adresse déjà saisie.

### Onglet Personnes et accès

Sous **Personnes et accès**, vous voyez sur une seule page toutes les personnes liées à la communauté. Chaque
ligne précise si la personne peut gérer la communauté, la consulter ou n’y a pas accès. Les boutons permettant
de modifier ses droits figurent sur la même ligne. Consultez les rubriques **Rôles**, **Équipes** et **Autres
personnes**. L’onglet est accessible en lecture seule, mais seuls les gestionnaires et les administrateurs de
la plateforme peuvent y consulter la liste des membres des équipes ou modifier les accès.

![Onglet Personnes et accès](../screenshots/06d-zev-people.png)

#### Rôles

Chaque rôle a une date de début et, le cas échéant, une date de fin. Les documents mentionnent la personne qui
exerçait le rôle à la date déterminante.

| Rôle | Fonction | Date déterminante |
|---|---|---|
| **Émetteur** | Établit les factures, les contrats et les décomptes annuels. Son nom et son adresse figurent en tête du document. Il est le créancier indiqué sur la QR-facture. Son compte permet de gérer le RCP. | Facture, dernier jour de la période. Contrat, date d’émission. Décompte annuel, 31 décembre. |
| **Représentant auprès du gestionnaire de réseau** | Représente la communauté auprès du gestionnaire de réseau de distribution (GRD). Son compte donne accès à la gestion de la communauté. | — |
| **Propriétaires fonciers** | Propriétaires des parcelles ou bâtiments de la communauté. Un RCPv s’étend souvent sur plusieurs parcelles. Vous pouvez associer chaque propriétaire à son [bâtiment](04-metering-points.md#bâtiments). | — |

- Avec **Changer d’émetteur** ou **Changer de représentant** (**Définir l’émetteur** ou **Définir le
  représentant** si le rôle est vacant), choisissez une personne ou une organisation et une date. Le rôle du
  titulaire actuel prend fin la veille. Les factures des périodes antérieures gardent le nom de l’émetteur
  précédent. Une facture déjà approuvée ne change jamais.
- **L’émetteur et le représentant gèrent la communauté.** Pendant la durée du rôle, le compte de la personne ou
  de l’organisation, ou celui associé à sa fiche de participant, dispose des droits de gestion indiqués sur sa ligne (voir
  [Droits d’accès indiqués sur chaque ligne](#droits-daccès-indiqués-sur-chaque-ligne)). Ces droits prennent
  fin avec le rôle. Avant le changement, une confirmation indique quel compte reçoit les droits ou précise
  qu’aucun compte n’est associé. Un changement qui laisserait la communauté sans gestionnaire est refusé.
  Accordez d’abord les droits de gestion à une autre personne. Si le participant n’a pas de mot de passe, invitez-le avant de lui
  attribuer le rôle. Voir
  [Accès au compte du participant](11-roles-and-permissions.md#donner-un-compte-à-un-participant).
- **Le rôle de propriétaire foncier ne confère aucun droit d’accès.** Il ne permet pas de voir les données des
  autres participants.
- Si vous n’avez pas défini d’émetteur, seul le nom de la communauté figure sur les documents. La page vous le
  signale tant que le rôle reste vacant.
- Avec **Ajouter un propriétaire**, sélectionnez une personne ou une organisation, la date de début et, si vous
  le souhaitez, le bâtiment. Sur la ligne du propriétaire, choisissez **Définir le bâtiment** ou **Changer le
  bâtiment**, sélectionnez le bâtiment puis cliquez sur **Enregistrer**. Pour mettre fin au rôle, choisissez
  **Terminer**, indiquez le dernier jour et confirmez. Si la ligne contient aussi des actions liées aux accès,
  **Terminer** se trouve dans le menu **⋯**. Un propriétaire de deux bâtiments apparaît sur deux lignes. Si vous
  mettez fin à un rôle avant son début, il est supprimé.
- La personne pour laquelle le RCP est créé, par inscription autonome ou via l’assistant d’administration,
  devient émettrice et propriétaire foncière à la date de début du RCP. Le rôle d’émetteur lui donne les droits
  de gestion. Si le RCP entre en activité plus tard, elle dispose déjà de ces droits avant la date de début
  pour pouvoir le configurer.

#### Droits d’accès indiqués sur chaque ligne

Dans cet onglet, les droits d’accès de chaque personne figurent sur sa ligne.

- **Émetteur et représentant** — La ligne indique le compte qui dispose des droits de gestion pour la durée du
  mandat. Ces droits suivent le rôle. Si la personne n’a pas de compte, la ligne le précise. Choisissez
  **Inviter** pour lui proposer de créer un compte de gestionnaire.
- **Propriétaires et autres personnes** — La ligne indique **Gère dans openZEV** (en vertu d’un rôle),
  **Gérer** ou **Lecture seule** avec le compte associé, ou encore **Pas d’accès à openZEV**. Pour
  donner accès, choisissez **Donner accès** ou, si la personne n’a pas encore de compte, **Inviter**.
  L’invitation est envoyée à son adresse e-mail. Dans la fenêtre qui s’ouvre, la personne est déjà
  sélectionnée. Indiquez le niveau d’accès (**Gérer** ou **Lecture seule**) et, si nécessaire, une date
  de fin. Si la personne a déjà accès, utilisez le menu **⋯** pour **Passer en gestion**, **Passer en
  consultation**, **Renvoyer l’invitation** si elle est encore en attente ou **Retirer l’accès**. Vous devez
  confirmer la réduction ou le retrait des droits.

Un changement de niveau d’accès conserve les dates prévues. Pour avancer la prise d’effet d’un accès futur,
choisissez **Commencer aujourd’hui** dans le menu **⋯** et confirmez.

La mention **Invitation en attente** indique que le compte n’est pas encore configuré. Un RCP garde toujours au
moins un gestionnaire, par attribution directe ou en vertu d’un rôle, sauf si un administrateur désactive son
compte. Vous ne pouvez pas retirer l’accès du dernier gestionnaire ni le restreindre à la lecture seule.
openZEV refuse aussi toute autre action qui laisserait le RCP sans gestionnaire (transfert ou fin du mandat de
l’émetteur, dissociation du compte de participant de l’émetteur, suppression du participant ou du compte).
Accordez d’abord les droits de gestion à une autre personne. Avant de renoncer à vos propres droits,
assurez-vous qu’un autre gestionnaire peut se connecter. Si vous lui avez envoyé une invitation, attendez qu’il
l’accepte. Chaque modification figure dans le journal d’audit du RCP.

#### Accès des équipes

1. Ouvrez le [lien de l’équipe](11-roles-and-permissions.md#équipes) et vérifiez la communauté sélectionnée. Ou
   choisissez **Donner accès → Équipe** sous **Autres personnes** et sélectionnez l’équipe ou collez le
   lien.
2. Choisissez **Lecture seule** ou **Gérer** et indiquez la durée. Pour une régie immobilière,
   choisissez **Selon le rôle d’une organisation** et sélectionnez l’organisation. Les membres de l’équipe
   gèrent la communauté pendant les mandats actuels et futurs de l’organisation en tant qu’émetteur ou
   représentant.
3. Choisissez **Envoyer l’offre**. Demandez à un responsable de l’équipe de l’accepter sous **Compte →
   Équipes** au plus tard à la date indiquée. Aucun e-mail n’est envoyé. Tant que l’offre est en attente, vous
   pouvez choisir **Retirer l’offre**.

Dès que l’offre est acceptée, **tous les membres actuels et futurs** bénéficient de l’accès. Cliquez sur le
nombre de membres pour voir qui a accès à la communauté. En accordant l’accès à une équipe, vous confiez à ses
responsables le choix des personnes autorisées à consulter les données personnelles des résidents.

Un changement de niveau ne modifie pas les dates prévues. L’équipe doit à nouveau accepter l’offre si vous lui
accordez des droits plus étendus ou avancez la date de début. **Passer en consultation** et **Retirer l’accès**
prennent effet immédiatement. **Dissocier l’équipe** supprime uniquement le lien avec l’organisation, qui
conserve ses rôles. Si l’équipe dispose de plusieurs accès, **Mettre fin à l’accès** les supprime tous. Les
droits personnels et ceux accordés par d’autres équipes restent valables.

#### Autres personnes

La rubrique **Autres personnes** réunit les contacts sans participation au RCP, par exemple une régie, et
les autres personnes qui disposent d’un accès, comme un participant autorisé à consulter le RCP ou un
comptable invité par e-mail.

- **Ajouter un contact** crée une personne ou une organisation avec une personne de contact.
- Cliquez sur le crayon pour modifier le contact. Si celui-ci n’a ni rôle ni accès, la corbeille
  **Supprimer** permet de le retirer.
- Dans la liste de sélection d’un rôle, choisissez **Nouveau contact…** pour créer un contact sur place.

**Donner accès**, dans l’en-tête, ouvre la même fenêtre. Pour ajouter une personne, choisissez **Un participant
ou un contact du RCP** ou **Une adresse e-mail**. Sélectionnez **Gérer** ou **Lecture seule** et, si
l’accès est temporaire, indiquez le dernier jour de validité. Les personnes qui disposent déjà d’un compte
openZEV obtiennent immédiatement l’accès et reçoivent un avis par e-mail. Les autres reçoivent une invitation à
créer leur compte. Si vous avez sélectionné un participant ou un contact, openZEV envoie l’invitation à son
adresse e-mail et associe le nouveau compte à sa fiche.

### Onglet Facturation et paiement

![Paramètres de facturation et de paiement](../screenshots/06b-zev-billing-settings.png)

L’onglet comporte trois sections.

#### Factures

| Paramètre | Objet | Requis |
| --- | --- | --- |
| **Intervalle de facturation** | Fréquence de facturation (voir ci-dessous) | Oui |
| **Langue de facturation** | Langue pour les PDF générés (de/fr/it/en) | Oui |
| **Délai de paiement (jours)** | Nombre de jours entre la date de la facture et l’échéance (de 1 à 365, 30 par défaut). La facture porte la date de son approbation. | Oui |
| **Préfixe des numéros de facture** | De 1 à 10 caractères (lettres majuscules, chiffres ou traits d’union). Par défaut, openZEV utilise `INV`. | Non |
| **Préfixe des numéros d’avoir** | Préfixe pour les numéros d’avoir | Non |
| **Détailler les périodes tarifaires sur la facture** | Affiche une ligne par période tarifaire si un tarif en comporte plusieurs. Voir [Périodes tarifaires sur la facture](#périodes-tarifaires-sur-la-facture). | Non |
| **Code QR pour les participants sur la facture** | Imprime un code QR qui ouvre la facture en ligne (voir [ci-dessous](#accès-du-participant-depuis-la-facture)) | Non |

#### Bénéficiaire du paiement

| Paramètre | Objet | Requis |
| --- | --- | --- |
| **Nom de la banque (interne)** | Le nom de la banque sert de référence interne et ne figure pas sur les factures. | Non |
| **IBAN bancaire** | Compte sur lequel les participants versent leurs paiements. Sans IBAN, les factures ne comportent ni coordonnées de paiement ni section paiement avec code QR. Si l’IBAN est invalide, un message apparaît à côté du champ et vous ne pouvez pas enregistrer vos modifications. | Non |

Avec un IBAN ordinaire suisse ou liechtensteinois, l’option **Ajouter une référence de paiement aux nouvelles
factures** imprime une référence RF dans la section paiement de la QR-facture pour faciliter le rapprochement
des paiements. L’option est activée par défaut pour les nouveaux RCP. Les RCP existants conservent leur
réglage.

Un QR-IBAN utilise toujours une référence QR (QRR). Si votre banque vous fournit un préfixe, saisissez
ses six chiffres dans **Préfixe bancaire de la référence**, y compris les éventuels zéros initiaux.

Après un changement d’émetteur ou de compte bancaire, vérifiez dans la **Vue d’ensemble** quels brouillons vous
devez régénérer avant l’approbation.

Une référence structurée nécessite les deux adresses avant l’approbation. Modifiez l’adresse de l’émetteur sous
**Personnes et accès** et celle du destinataire dans son dossier de participant.

#### TVA et arrondi

| Paramètre | Objet | Requis |
| --- | --- | --- |
| **Traitement de la TVA** | Mode d’application de la TVA aux factures des participants. Voir [Configuration de la TVA](#configuration-de-la-tva). | Non |
| **Numéro de TVA** | Numéro d’identification des entreprises (IDE) suisse. Ce champ apparaît uniquement si vous sélectionnez *Assujetti à la TVA*. | Si le RCP est assujetti |
| **Arrondi des montants** | Arrondir les montants à payer à 5 centimes (voir [ci-dessous](#arrondi-à-5-centimes)) | Non |

#### Numérotation des documents

Les numéros de facture et de contrat de participation sont attribués automatiquement. Leurs compteurs ne
peuvent pas être réinitialisés via les paramètres ou l’API standard.

### Onglet Documents et e-mails

Trois sections :

- **E-mail de facture** — objet et texte du message qui accompagne chaque facture. Si vous ne les personnalisez
  pas, openZEV utilise le modèle par défaut dans la langue de facturation de la communauté. Voir
  [Modèles d’e-mails](#modèles-de-mails).
- **PDF du contrat** — les textes saisis dans les champs suivants figurent dans le contrat remis aux participants.

    | Paramètre | Utilisation |
    | --- | --- |
    | **Notes sur le tarif local** | Conditions du tarif local, en texte libre |
    | **Notes contractuelles supplémentaires** | Texte complémentaire du contrat de participation |

- **Notes** — vos notes sur la communauté. Elles n’apparaissent sur aucun document.

### Fréquence de facturation

Choisissez la fréquence de génération des factures :

- **Mensuel** — Une facture par mois
- **Trimestriel** — Une facture tous les trois mois
- **Semestriel** — Une facture tous les 6 mois
- **Annuel** — Une facture par an

> **Conseil.** La facturation mensuelle est la plus courante. La facturation annuelle convient aux petites communautés et aux coopératives qui établissent un décompte annuel.

### Configuration de la TVA

Sous **Traitement de la TVA**, choisissez l’une des trois options.

- **Non assujetti à la TVA** (par défaut) — les tarifs sont facturés exactement comme vous les avez entrés.
  Aucune ligne TVA n’apparaît. Choisissez cette option lorsque les prix que vous avez entrés sont déjà les montants finaux
  que vos participants devraient payer.

- **Assujetti à la TVA** — saisissez votre **Numéro de TVA** (au format IDE) et demandez à un administrateur de
  configurer les taux de TVA sous [Plateforme → Paramètres → TVA](14-admin-console.md#paramètres-de-tva).
  openZEV applique le taux en vigueur aux prestations fournies par le RCP au participant. Voir les
  [exemples de facturation](08-billing-allocation-explained.md#arrondi-et-tva).

- **Non assujetti — intégrer la TVA dans les prix** — cette option convient notamment à un petit RCP non
  assujetti dont le gestionnaire de réseau facture une **TVA que le RCP ne peut pas récupérer**. Saisissez les
  prix nets publiés par le gestionnaire de réseau.
  L’[importation des tarifs](07-tariff-configuration.md#importer-les-tarifs-du-gestionnaire-de-réseau) reprend
  ces mêmes prix. Lors de la facturation, openZEV ajoute la TVA au taux en vigueur au prix de l’énergie du réseau,
  aux frais de réseau, aux taxes et aux frais de comptage. Les prix de l’énergie solaire locale et de l’injection restent
  inchangés. Quelle que soit la catégorie du tarif, si le prix d’injection est négatif, le producteur paie le
  prix net. Les montants facturés sont bruts et couvrent ainsi les coûts facturés par le gestionnaire de
  réseau. L’émetteur non assujetti ne doit pas faire apparaître la TVA sur une ligne distincte. openZEV
  enregistre la TVA intégrée à chaque facture pour votre comptabilité.

  Un administrateur doit configurer le taux de TVA pour que cette option prenne effet. Sans taux actif, les
  prix restent inchangés.

En l’absence de taux actif pour la période de facturation, openZEV applique **0 %** dans les trois cas.

### Arrondi à 5 centimes

En Suisse, la plus petite pièce vaut 5 centimes. Sous **Arrondi des montants**, choisissez *Arrondir à 5
centimes* pour arrondir les montants suivants au multiple de CHF 0.05 le plus proche.

- le **total de la facture**,
- le **montant dû** après déduction d’un avoir,
- chaque **avoir**.

Un paiement net à un producteur (un total négatif) est arrondi de la même façon.

Les montants des lignes de la facture et la TVA restent inchangés. L’écart d’arrondi, qui ne dépasse pas CHF
0.02, figure sur une ligne distincte de la facture et de l’avoir. Aucune TVA n’est calculée sur cet écart. La
section paiement de la QR-facture indique le montant arrondi, qui sert au règlement. L’option est désactivée
par défaut. Tout changement ne concerne que les factures et les avoirs créés par la suite.

### Périodes tarifaires sur la facture

Un même tarif peut comporter plusieurs périodes tarifaires, par exemple les heures pleines et les heures
creuses, le week-end ou la saison d’hiver. Par défaut, la facture présente ce tarif sur **une seule ligne**. Le
prix indiqué correspond à la moyenne des prix appliqués, pondérée par la quantité d’énergie consommée par le
participant dans chaque période tarifaire.

Cette moyenne peut différer des prix publiés et varier d’un participant à l’autre. Par exemple, une
personne qui fait sa lessive la nuit peut obtenir un prix moyen inférieur à celui de son voisin, alors que le
même tarif s’applique aux deux. Ni l’un ni l’autre ne peut vérifier directement ce prix moyen sur la fiche
tarifaire.

Cochez **Détailler les périodes tarifaires sur la facture** pour faire apparaître chaque période utilisée sur
une ligne distincte avec son prix. Dans cet exemple de facture en allemand, *Netznutzung* désigne
l’utilisation du réseau, *HT* les heures pleines (HP) et *NT* les heures creuses (HC).

```
Netznutzung – HT (Hochtarif)    412.0000 kWh × 0.28400   117.01
Netznutzung – NT (Niedertarif)  638.0000 kWh × 0.19100   121.86
```

Les périodes tarifaires portent le même nom sur la facture et dans les contrats de participation.

Le montant de la facture reste identique dans les deux cas. openZEV calcule d’abord le total du tarif, puis le
répartit entre les lignes des différentes périodes tarifaires. Un tarif à période unique tient toujours sur une
seule ligne.

Ce réglage ne concerne ni les frais fixes mensuels et annuels, qui ne comportent pas de périodes tarifaires, ni
les tarifs en pourcentage, dont le prix dépend du tarif du réseau.

Ce réglage s’applique aux factures **générées à partir de maintenant**. Les factures existantes restent
inchangées. Si une facture est encore à l’état de brouillon, vous pouvez la régénérer pour appliquer la
nouvelle présentation.

### Accès du participant depuis la facture

Activez **Code QR pour les participants sur la facture** sous **Paramètres → Facturation et paiement** pour
ajouter un deuxième code QR aux factures nouvellement générées. Le réglage est désactivé par défaut. Les PDF
existants restent inchangés.

**Avant de diffuser les liens**, demandez à l’exploitant de la plateforme de tester un lien de facture fictif.
Les URL de la page, du détail de la facture, des graphiques et du PDF contiennent un jeton secret. Lors d’une
demande de lien de connexion, ce jeton est transmis dans le corps de la requête. Vérifiez que les proxys, les
journaux d’application et les outils de surveillance omettent ou masquent le jeton, même en cas d’échec de la
requête. Quiconque trouve un lien valide dans un journal peut l’utiliser.

Le code d’accès apparaît sur la page des informations, séparé du code QR de paiement. Les factures qui ne
comportent que des frais, sans consommation, et celles des participants anonymisés n’ont pas de code d’accès.

**Toute personne possédant une copie du code peut ouvrir cette facture sans se connecter.**
Les personnes disposant du lien peuvent consulter le montant, l’état du paiement, les lignes de la facture, la
consommation et les graphiques, et télécharger le PDF s’il est disponible. Elles ne peuvent ni modifier la
facture ni ouvrir d’autres factures. Le lien n’expire pas, mais il reste bloqué tant que la communauté ou
l’accès des participants aux factures est désactivé. Pour empêcher qu’un code déjà communiqué fonctionne à
nouveau après la réactivation de l’accès,
[révoquez le lien](09-invoice-management.md#liens-daccès-des-participants).

**Facture en PDF** ouvre la copie transmise si elle est disponible, sinon le PDF enregistré avec la facture. Si
aucun des deux n’est disponible, la page masque le lien de téléchargement.

**Envoyer le lien de connexion** permet au participant de demander un lien à usage unique. openZEV l’envoie
uniquement à l’adresse enregistrée et seulement si le compte peut utiliser les liens destinés aux participants.
La page affiche la même réponse dans tous les cas. Si l’authentification à deux facteurs est activée, le
participant doit aussi valider le deuxième facteur avant d’accéder au portail.

### Modèles d’e-mails

Les **gestionnaires** peuvent personnaliser les modèles d’e-mails de facturation sous **Paramètres du RCP →
Documents et e-mails**.

![Paramètres de document et d’e-mail](../screenshots/06c-zev-documents-settings.png)

- **Objet** — Objet de l’e-mail envoyé avec les factures
- **Corps de l’e-mail** — Corps du message envoyé avec une pièce jointe PDF

Les deux champs acceptent des variables telles que `{invoice_number}`, `{zev_name}`, `{participant_name}`,
`{period_start}`, `{period_end}`, `{total_chf}` et `{amount_due_chf}`. Vous trouverez la liste complète sous
[Configuration des e-mails → Modèles d’e-mails](10-email-configuration.md#modèles-de-mails).

Pour l’objet et le corps du message, vous pouvez choisir séparément entre le modèle de la plateforme et votre
propre texte. Une mention indique le choix enregistré pour chaque champ. **Modifications non enregistrées**
signale un changement en attente. **Utiliser le standard de la plateforme** prend effet quand vous cliquez sur
**Enregistrer**. Voir [Configuration des e-mails](10-email-configuration.md#modèles-de-mails).

Si le modèle contient une variable non valide, openZEV utilise automatiquement les valeurs par défaut.

Pour plus de détails sur l’envoi des e-mails, voir [Configuration des e-mails](10-email-configuration.md).
Pour les modèles d’e-mails par défaut gérés par les administrateurs, voir
[Plateforme → Modèles → Modèles d’e-mails](14-admin-console.md#modèles-de-mails).

## Contrôle des accès

Dans l’[onglet Personnes et accès](#onglet-personnes-et-accès), vous définissez qui peut gérer le RCP ou
consulter ses données. Les administrateurs gèrent les comptes sous **Plateforme → Comptes**.

| Rôle | Accès |
| --- | --- |
| **Administrateur** | Accès à tous les RCP, comptes et paramètres de la plateforme. |
| **Gestionnaire** | Le gestionnaire peut administrer ce RCP. La personne pour laquelle le RCP est créé le gère en tant qu’émetteur. |
| **Consultation (lecture seule)** | Consultation des données, téléchargement des rapports et des archives de transfert. L’export ZIP des données d’un participant exige des droits de gestion. |
| **Participant** | Consultation de ses propres relevés et factures. |

## Propriété et confidentialité des données

Chaque RCP dispose de ses propres données de mesure. La participation seule ne donne pas accès aux relevés
des autres membres. Les factures sont accessibles à leur destinataire, aux personnes autorisées à gérer ou
à consulter le RCP et aux administrateurs de la plateforme. Ces derniers peuvent consulter les données de tous
les RCP à des fins de surveillance et de contrôle de conformité.

## Gestion de plusieurs RCP

Si vous gérez plusieurs RCP :

1. **Choisir le RCP.** Le nom de la communauté sélectionnée apparaît au-dessus du titre de chaque page. Une
   petite flèche apparaît si vous avez accès à plusieurs communautés. Cliquez sur le nom pour en choisir une
   autre. Les pages de la plateforme (`/admin/*`) affichent **Administration de la plateforme** à cet
   emplacement. Pour ouvrir un RCP, choisissez **Plateforme → Vue d’ensemble → RCP → Gérer**.
2. **Indépendance des RCP.** Chaque RCP a ses propres tarifs, participants et factures.
3. **Un compte, plusieurs communautés.** Avec le même compte, vous pouvez gérer ou consulter plusieurs RCP et
   participer à d’autres. Cliquez sur le nom de la communauté pour afficher la liste des RCP et votre rôle dans chacun d’eux.

## Étapes suivantes

- **Ajouter des participants :** [Gestion des participants](03-participant-management.md)
- **Configurer les points de mesure :** [Points de mesure](04-metering-points.md)
- **Importer des relevés :** [Importation des données de mesure](05-metering-import.md)
- **Mettre en place des tarifs :** [Configuration des tarifs](07-tariff-configuration.md)
- **Configurer les e-mails :** [Configuration des e-mails](10-email-configuration.md)
