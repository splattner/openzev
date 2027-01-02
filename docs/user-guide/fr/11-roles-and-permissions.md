# Rôles et autorisations

## Comptes et accès

Les **administrateurs** exploitent la plateforme et peuvent gérer toutes les communautés. Les autres personnes
ont le rôle **Utilisateur** sur la plateforme. Vous pouvez gérer une communauté, en consulter une deuxième et
participer à une troisième. Vous pouvez aussi vous connecter avec un
[compte sans communauté](#comptes-sans-communauté).

![Onglet Personnes et accès](../screenshots/06d-zev-people.png)

## Tableau des droits d’accès

| Fonctionnalité | Administrateur | Gestionnaire | Consultation (lecture seule) | Participant |
| --- | --- | --- | --- | --- |
| **Participants** | Gérer dans tous les RCP | Gérer dans le RCP | Consulter dans le RCP | Uniquement son profil |
| [**Archive ZIP des données d’un participant**](03-participant-management.md#exporter-les-données-dun-participant) | Préparer pour toute communauté | Préparer dans une communauté activée | — | — |
| **Points de mesure** | Gérer dans tous les RCP | Gérer dans le RCP | Consulter dans le RCP | Voir ses propres compteurs |
| **Données de mesure** | Importer et consulter dans tous les RCP | Importer et consulter dans le RCP | Consulter dans le RCP | Voir ses propres relevés |
| [**Économies**](06-metering-analysis.md#estimer-vos-économies) | Relevés officiels des RCP activés | Relevés officiels du RCP et, en tant que participant, ses propres données solaires | Sa propre participation uniquement | Sa propre participation uniquement |
| **Tarifs** | Gérer dans tous les RCP | Créer et modifier dans le RCP | Consulter et télécharger l’aperçu | Prix sur les factures et les aperçus tarifaires reçus |
| **Factures** | Gérer dans tous les RCP | Créer, approuver et envoyer dans le RCP | Consulter et télécharger les PDF | Exemplaires reçus dans Mes documents |
| **Modèles d’e-mails** | Gérer les modèles par défaut | Personnaliser dans le RCP | Consulter | — |
| **Paramètres** | Paramètres de la plateforme et des RCP | Paramètres du RCP, attribution des accès | Consulter | Profil du compte |
| **Administration de la plateforme** | Accès complet | — | — | — |

### Accorder un accès

Les gestionnaires et les administrateurs accordent des droits de gestion ou de consultation sous
[Configuration → Paramètres → Personnes et accès](02-zev-setup.md#onglet-personnes-et-accès). L’**émetteur** et
le **représentant auprès du gestionnaire de réseau** disposent aussi de droits de gestion tant qu’ils exercent
ces fonctions. Le seul fait d’être propriétaire foncier ne confère aucun droit d’accès.

Pour permettre aux réviseurs de consulter le journal d’audit ou de télécharger les rapports et les archives de
transfert, accordez-leur un accès en **lecture seule**. La mention *Consultation (lecture seule)* apparaît à
côté du nom de la communauté. Seuls les gestionnaires et les administrateurs peuvent préparer l’archive ZIP des
données d’un participant.

Pour un **participant**, [associez la participation à un compte](#donner-un-compte-à-un-participant). Les
participants qui disposent aussi de droits de gestion ou de consultation retrouvent leurs propres documents
sous **Personnel**.

### Changer de communauté

Pour changer de communauté, sélectionnez son nom au-dessus du titre de la page. La liste indique votre rôle
dans chaque communauté, par exemple *Gestion* ou *Consultation (lecture seule)*. Les menus et les droits
d’accès dépendent de votre choix. Si vous n’avez accès qu’à une seule communauté, son nom s’affiche sans menu.

### Anciens participants

Après la fin de votre participation, les factures, avoirs, décomptes annuels, contrats et avis reçus restent
accessibles dans **Mes documents**, sauf si la communauté les retire. La participation terminée ne donne plus
accès aux relevés de la communauté. Voir aussi [Communautés désactivées](#séparation-des-rcp).

## Équipes

Une équipe permet à plusieurs personnes de travailler pour les mêmes communautés avec leurs propres
identifiants. Ouvrez **Compte → Équipes** et choisissez **Copier le lien** à côté de l’ID de l’équipe. Envoyez
le lien au gestionnaire qui va [accorder l’accès à l’équipe](02-zev-setup.md#accès-des-équipes). Si votre
équipe n’apparaît pas, demandez à son responsable d’ajouter l’adresse e-mail que vous utilisez pour vous
connecter.

![Membres de l’équipe et accès aux communautés](../screenshots/16d-account-teams.png)

Vérifiez la communauté, l’expéditeur, le niveau d’accès et la durée. Jusqu’à la date indiquée, un responsable
d’équipe peut choisir **Accepter l’accès** ou **Refuser**. Si l’offre est acceptée, elle s’applique aux membres
actuels et futurs. Si l’équipe est liée à une organisation, l’accès s’étend aussi aux futurs mandats de cette
organisation en tant qu’émetteur ou représentant. Tant que l’accès est actif, les gestionnaires de la
communauté peuvent consulter les noms et les adresses e-mail des membres.

**Mettre fin à l’accès** retire toutes les autorisations, supprime les liens et annule les offres en attente pour cette équipe dans cette
communauté. L’accès personnel et les autres équipes restent indépendants. Si la communauté est désactivée, vous
pouvez toujours refuser une offre. Seul un administrateur de plateforme peut mettre fin à l’accès jusqu’à ce
que la communauté soit activée à nouveau.

- Les **administrateurs de la plateforme** peuvent créer, renommer et supprimer des équipes. Pour créer une
  équipe, saisissez son nom et l’adresse e-mail de la première personne qui en sera responsable. Choisissez un
  compte actif avec un moyen de connexion indépendant. Les administrateurs de la plateforme ne peuvent pas
  rejoindre une équipe.
- En tant que **responsable d’équipe**, choisissez **Ajouter un membre**, saisissez son adresse e-mail et
  sélectionnez **Membre** ou **Responsable d’équipe**. Une personne disposant déjà d’un compte avec un moyen de
  connexion indépendant rejoint immédiatement l’équipe et reçoit un e-mail. Une nouvelle personne reçoit une
  invitation valable sept jours. Utilisez le menu du membre pour renvoyer l’invitation ou modifier son rôle. Si
  la personne utilise uniquement des liens de participant pour se connecter, demandez de l’aide à un
  administrateur de la plateforme.
- Les **membres et les responsables de l’équipe** disposent des mêmes droits d’accès aux communautés par
  l’intermédiaire de l’équipe. Chaque action est enregistrée au nom de la personne qui l’effectue.

Pour quitter l’équipe, choisissez **Quitter l’équipe** à côté de son nom. Les responsables d’équipe trouvent
cette action dans le menu de leur propre ligne. Pour retirer une autre personne, choisissez **Retirer le
membre** dans son menu. Dans les deux cas, la personne concernée perd immédiatement les droits que lui
conférait l’équipe dans toutes les communautés. Elle conserve ses autres droits d’accès.

La première fois que votre compte nécessite une connexion indépendante, openZEV vous déconnecte sur tous les
appareils et révoque les clés API existantes, les [jetons de flux de prix](23-price-feed.md) et les liens de
connexion des participants. Quitter une équipe ne les restaure pas.

Si vous êtes la dernière personne responsable de l’équipe, choisissez d’abord **Nommer responsable** sur la
ligne d’un autre membre actif. Une invitation en attente ne suffit pas. Si l’équipe est seule à gérer une
communauté, désignez un autre gestionnaire avant de lui retirer l’accès ou de la supprimer. Supprimer l’équipe
efface la liste de ses membres. Les autorisations qui ont pris fin restent dans l’historique des accès.

## Rôle d’administrateur

Réservez les droits d’administration aux exploitants de la plateforme. La
[console d’administration](14-admin-console.md) permet de gérer les comptes, les paramètres et les modèles,
de vérifier l’état du système et de consulter les journaux d’audit.

### Vue d’ensemble de la plateforme

**Plateforme → Vue d’ensemble** affiche le nombre de RCP et de participants, le chiffre d’affaires total, le
nombre et la proportion de factures par statut, ainsi que les statistiques de distribution des e-mails pour
l’ensemble des communautés.

![Tableau de bord administrateur](../screenshots/10-admin-dashboard.png)

## Rôle de participant

Sous [Tableau de bord → Analyse](06-metering-analysis.md#analyse), comparez votre consommation d’électricité
par heure, source et période. **Mes points de mesure** donne accès à vos [relevés](06-metering-analysis.md).
**Mon système énergétique** apparaît si les fonctions correspondantes sont disponibles. **Décompte annuel**
affiche les décomptes et les récapitulatifs fiscaux reçus.

Sous [Tableau de bord → Économies](06-metering-analysis.md#estimer-vos-économies), comparez vos coûts
d’électricité avec et sans RCP. Si vous disposez aussi de droits de gestion ou de consultation dans cette
communauté, ouvrez **Bilan énergétique → Économies**.

Voir aussi
[Définir ou réinitialiser un mot de passe](03-participant-management.md#un-participant-a-oublié-son-mot-de-passe).

### Joindre les participants sans compte

Si l’[accès du participant depuis la facture](02-zev-setup.md#accès-du-participant-depuis-la-facture) est
activé, toute personne disposant du code QR imprimé peut ouvrir cette seule facture, sans ouvrir de session.
Un gestionnaire ou un administrateur peut
[révoquer le lien](09-invoice-management.md#liens-daccès-des-participants).

Pour demander un lien à usage unique à l’adresse enregistrée, choisissez **Envoyer le lien de connexion**. Les personnes
qui doivent [se connecter de manière indépendante](#accorder-un-accès-indépendant-à-un-participant) utilisent
leur propre moyen de connexion.

## Agir au nom d’un utilisateur en tant qu’administrateur

Les administrateurs peuvent utiliser l’interface au nom d’une personne disposant d’un compte actif sans droits
d’administration. Un bandeau doré en haut de la page indique le compte utilisé et reste visible pendant le
défilement. Choisissez **Quitter** pour revenir à votre compte d’administrateur. Si votre session
d’administration a expiré, reconnectez-vous. Les sessions de l’autre personne sur ses appareils restent
ouvertes.

![Consultation des documents au nom d’un participant](../screenshots/08l-my-documents.png)

Lorsque vous agissez au nom d’un utilisateur, vous ne pouvez pas créer d’identifiants, renouveler des jetons,
modifier les paramètres de sécurité du compte ni connecter une nouvelle source de données énergétiques.
Les boutons de création et de renouvellement des jetons et ceux de connexion aux sources de données restent
visibles, mais sont désactivés. Une explication s’affiche au survol. Vous pouvez toujours modifier les noms
du profil, gérer les données énergétiques existantes et révoquer les clés API, les jetons d’analyse,
les [jetons de flux de prix](23-price-feed.md) ou les jetons d’envoi de données énergétiques.

## Comptes sans communauté

Sans accès à une communauté, vous pouvez toujours vous connecter et gérer votre profil sous **Compte**. Si vous
remplissez les conditions, vous pouvez [créer votre propre RCP](02-zev-setup.md). Sinon, demandez à un
gestionnaire de vous donner accès sous **Configuration → Paramètres → Personnes et accès** ou à un
administrateur d’associer votre compte à un participant. La dissociation révoque les liens d’invitation
existants. Le participant peut donc avoir besoin d’un nouveau lien.

Si vos droits ont changé dans une autre session, rechargez la page.

## Gérer les comptes

Seuls les administrateurs gèrent les comptes et les rôles de la plateforme. Les gestionnaires donnent accès à leur
propre communauté sous **Configuration → Paramètres → Personnes et accès**.

### Liste des comptes

![Liste des comptes vue par un administrateur](../screenshots/11-admin-accounts.png)

Sous **Plateforme → Comptes → Utilisateurs**, chaque ligne correspond à un compte de la plateforme, même si
ce compte est associé à plusieurs communautés.

- **Compte** indique le nom, le nom d’utilisateur, l’adresse e-mail et le **rôle sur la plateforme**.
  Les comptes inactifs apparaissent sur fond gris avec la mention **Inactif**. Les actions restent
  disponibles, y compris **Activer** dans le menu.
- **Communautés** affiche une pastille par communauté avec la mention *Gestion*, *Consultation*,
  *Participant* ou *Ancien participant*. Si les droits de gestion découlent d’une fonction, la pastille
  la précise (*Gestion · Émetteur* ou *Gestion · Représentant*). Cliquez sur une pastille pour ouvrir la
  page **Participants** de la communauté.
- **Sécurité** indique les facteurs configurés (application d’authentification, clé d’accès) ou la mention
  *Pas de deuxième facteur*. Si le deuxième facteur est obligatoire, la colonne indique le délai de grâce
  ou son dépassement. Elle affiche aussi la date de la dernière connexion ou *Jamais connecté*.

Utilisez **Recherche** et **Rôle sur la plateforme** pour affiner la liste. Le filtre **Communauté** affiche
tous les comptes qui ont accès à la communauté ou qui y participent. Dans **Deuxième facteur**, choisissez
**Configuration requise** pour repérer les comptes qui doivent encore configurer un deuxième facteur.

En haut de la page, **Jamais connecté** permet de repérer les invitations restées sans suite et les comptes
inutilisés. **Comptes sans communauté** indique combien de comptes doivent encore recevoir un accès ou être
associés à un participant.

> Le **rôle sur la plateforme** (*Administrateur* ou *Utilisateur*) est lié au compte. Les accès se règlent dans chaque communauté, sous **Configuration → Paramètres → Personnes et accès** pour la gestion et la consultation, et sous **Participants** pour la participation.

### Modifier le rôle d’un compte

1. Ouvrez **Plateforme → Comptes → Utilisateurs**.
2. Sur la ligne du compte, cliquez sur **Modifier**.
3. Sous **Rôle sur la plateforme**, choisissez **Administrateur** ou **Utilisateur**. Modifiez au besoin le nom ou l’adresse e-mail.
4. Cliquez sur **Enregistrer le compte**.

Les changements prennent effet immédiatement. Vous ne pouvez pas changer votre propre rôle.

### Créer un compte

Sous **Plateforme → Comptes → Utilisateurs**, cliquez sur **Nouveau compte** pour créer à l’avance un compte
sans communauté, par exemple un deuxième compte d’administrateur ou un compte de service. Saisissez le nom
d’utilisateur, l’adresse e-mail, le prénom et le nom de famille. Choisissez le rôle sur la plateforme, puis
cliquez sur **Créer le compte**.

Si le formulaire signale une erreur, corrigez le champ concerné et renvoyez le formulaire sans le rouvrir.

openZEV génère le mot de passe et ne l’affiche qu’une fois. Utilisez **Copier** et transmettez-le au titulaire
du compte par le moyen habituel, puis cliquez sur **Fermer**. Lors de sa première connexion, le titulaire
du compte choisit son propre mot de passe.

Pour créer un compte **pour un participant spécifique**, utilisez plutôt la page Participants de la communauté
— voir ci-dessous.

### Donner un compte à un participant

Passez à la communauté, ouvrez **Participants** et sélectionnez **⋯** sur la ligne du participant.

- Pour transmettre un lien de connexion à une personne dont le compte sert uniquement à participer au RCP,
  choisissez **Envoyer le lien d’invitation** ou **Copier le lien d’invitation**.
- En tant qu’administrateur, choisissez **Lier un compte existant** pour associer un compte sans droits
  d’administration. Une personne qui loue un logement dans deux communautés peut utiliser le même compte
  dans les deux.
- En tant qu’administrateur, choisissez **Dissocier** pour retirer cette association et révoquer le lien
  d’invitation. Le compte est conservé.

### Accorder un accès indépendant à un participant

Une connexion indépendante est requise pour les administrateurs, les personnes autorisées à créer une
communauté, les membres d’une équipe et les personnes qui disposent ou ont disposé de droits de gestion ou de
consultation ou d’un mandat d’émetteur ou de représentant. Ces personnes utilisent leur moyen de connexion
habituel. Les liens de participant sont refusés, même après le retrait d’un accès accepté, des droits
d’administration ou de l’autorisation de créer une communauté.

Avant d’attribuer un rôle de gestion à une personne dont le compte est déjà associé à une participation,
vérifiez si elle dispose d’un moyen de connexion indépendant (mot de passe, fournisseur de connexion actif ou
clé d’accès). Les identifiants créés par l’intermédiaire d’un lien de participant ne suffisent pas. En
l’absence d’un moyen de connexion indépendant, envoyez d’abord une invitation. Vous pouvez attribuer un rôle à
une personne ou à une organisation sans compte et l’inviter ensuite à activer son accès.

L’octroi d’un accès en gestion ou en consultation déclenche l’envoi de cette invitation et révoque les anciens
liens de participant, les sessions et les clés API. Les mots de passe, les paramètres de l’application
d’authentification, les clés d’accès et les codes de récupération créés au moyen de liens de participant sont
aussi supprimés. Le participant ouvre l’invitation dans sa propre messagerie et configure de nouveaux
identifiants.

Les moyens de connexion établis indépendamment restent valables après l’extension des droits. Un fournisseur
externe qui a vérifié l’adresse e-mail du compte est accepté, même si le compte ne servait qu’à la
participation au moment de l’association. Cette preuve est nécessaire pour associer le fournisseur depuis une
session de participant. Une identité externe sans lien avec le compte ne suffit pas à prouver que ce compte
appartient à la personne.

Lors de la mise à niveau, openZEV déconnecte une fois les comptes existants réservés aux participants. Si ces
comptes ne disposent que d’anciens identifiants locaux, une invitation est nécessaire avant d’étendre leurs
droits, sauf si une identité indépendante est reconnue. Les comptes qui disposaient déjà d’un accès indépendant
conservent leur moyen de connexion. Les codes de récupération créés au moyen des liens de participant sont
supprimés même si un facteur indépendant reste valable. Connectez-vous avec ce facteur et générez de nouveaux
codes de récupération avant d’en avoir besoin.

Les gestionnaires ne peuvent lancer cette procédure que pour les comptes de participants limités à leur propre
communauté. Pour les autres comptes, adressez-vous à un administrateur. Si l’envoi échoue, l’invitation reste
en attente. Choisissez **Renvoyer l’invitation** sur la ligne de l’accès.

Si une invitation n’a jamais été acceptée et qu’aucun autre droit, rôle de gestion ou motif n’impose une
connexion indépendante, son annulation rétablit la connexion par lien de participant, même si l’invitation date
de plusieurs jours. Envoyez un nouveau lien d’invitation. Si d’autres droits exigent encore une connexion
indépendante, le compte reste soumis à la procédure d’invitation.

Si vous annulez une nouvelle invitation pour un compte qui exigeait déjà une connexion indépendante, le compte
redevient actif dès qu’il ne reste plus d’accès en attente. Les liens de participant restent refusés. Si la
personne n’a pas d’identifiants indépendants, suivez la
[procédure de récupération du compte](#un-utilisateur-ne-parvient-pas-à-se-connecter).

### Autres actions sur les comptes

Le menu **Plus** affiche les actions disponibles pour le compte sélectionné.

- **Agir au nom de** permet d’utiliser la plateforme au nom du titulaire du compte dans toutes ses communautés.
  Cette action est disponible pour les comptes actifs sans droits d’administration.
- **Réinitialiser le deuxième facteur** supprime les clés d’accès, la configuration de l’application
  d’authentification et les codes de récupération associés au compte. La personne qui n’a plus accès à son
  compte peut alors se reconnecter avec son mot de passe.
- **Voir l’activité** ouvre le journal d’audit de la plateforme et affiche uniquement les actions de ce compte.
- **Déconnecter partout** ferme toutes les sessions du compte sur tous les navigateurs et appareils. Le
  titulaire devra se reconnecter. Utilisez cette commande si vous soupçonnez un accès non autorisé.
  L’action est consignée dans le journal d’audit. Pour votre propre compte, utilisez **Déconnecter les autres appareils**.
- **Désactiver** ferme immédiatement toutes les sessions du compte et empêche toute nouvelle connexion.
  Les données et l’historique sont conservés. Vous pouvez réactiver le compte avec **Activer**.
  Vous ne pouvez pas désactiver votre propre compte, car il faudrait alors qu’un autre administrateur le
  réactive pour que vous puissiez vous reconnecter.
- **Supprimer** est disponible uniquement si le compte n’est rattaché à aucune communauté. Dans le cas
  contraire, le menu vous invite à le retirer de toutes les communautés. Dissociez-le d’abord du participant.
  Si le titulaire est le dernier gestionnaire d’une communauté, accordez d’abord des droits de gestion à une
  autre personne. Si les liens du compte changent entre-temps, openZEV refuse la suppression. Vérifiez ses
  accès et réessayez.

## Protection et séparation des données

### Confidentialité des données des participants

Les participants peuvent voir leurs propres relevés et les documents reçus. Les clés API héritent des
autorisations du compte. Le
[point de terminaison analytique](21-analytics-and-grafana.md#données-visibles-selon-le-rôle) peut également
afficher les totaux de la communauté lorsque le seuil de confidentialité est atteint.

### Séparation des RCP

Gérer ou consulter une communauté ne donne aucun accès aux tarifs, aux compteurs ou aux factures
d’une autre communauté. L’accès est accordé séparément pour chaque communauté. Les administrateurs peuvent voir
toutes les communautés.

Lorsqu’une communauté est désactivée, les gestionnaires et les utilisateurs en lecture seule conservent l’accès
en lecture. Les participants peuvent toujours ouvrir les documents reçus dans **Mes documents** mais perdent
l’accès aux autres données de la communauté. Seuls les administrateurs peuvent modifier ses paramètres ou la
réactiver. Les gestionnaires peuvent toujours révoquer les liens d’accès aux factures. La suppression en bloc
de l’historique d’importation échoue si la sélection inclut une communauté désactivée.

### Journal d’audit

openZEV enregistre l’auteur et la date de chaque action ainsi que, lorsque ces informations sont disponibles,
le détail des modifications. Le statut précise si l’action a été refusée ou si elle a échoué.

- **Plateforme → Vue d’ensemble → Journaux d’audit** affiche tous les événements aux administrateurs.
- **Configuration → Paramètres → Journal d’audit** montre les événements pour la communauté sélectionnée aux
  administrateurs, aux gestionnaires et aux utilisateurs en lecture seule.

Lancez une recherche ou filtrez les événements par catégorie, auteur, statut ou date. Sélectionnez un événement
pour en consulter le détail. La rubrique **Détails techniques** contient les codes, les identifiants et le
texte enregistré dans le journal. Les administrateurs peuvent aussi filtrer le journal de la plateforme par
code d’action, type d’objet ou identifiant.

## Bonnes pratiques

- Donnez à chaque personne son propre compte afin que vous puissiez suivre les actions dans le journal d’audit.
- Accordez seulement l’accès dont chaque personne a besoin. Révisez-le régulièrement et supprimez l’accès
  lorsque les responsabilités changent.
- Utilisez un mot de passe fort et activez l’authentification à deux facteurs sous **Compte → Sécurité**.

## Authentification à deux facteurs

Vous pouvez protéger votre compte avec une **clé d’accès**, une **application d’authentification** ou les deux.
Configurez-les sous **Compte → Sécurité → Authentification à deux facteurs**.

![Onglet Sécurité du compte](../screenshots/16b-account-security.png)

### Clés d’accès sans mot de passe

Une clé d’accès vous permet de vous connecter sans mot de passe avec votre empreinte digitale, la
reconnaissance faciale ou le code PIN de votre appareil. Elle vous protège contre l’hameçonnage, car elle ne
fonctionne qu’à l’adresse authentique de votre instance openZEV.

1. Cliquez sur **Ajouter une clé d’accès**, donnez-lui un nom (par exemple « MacBook Touch ID »), choisissez
   **Continuer** et confirmez sur votre appareil.
2. Ajoutez une deuxième clé sur un autre appareil pour conserver l’accès à votre compte en cas de perte de
   votre téléphone.
3. Conservez les **codes de récupération**. Ils ne s’affichent qu’une seule fois, lorsque vous ajoutez votre
   premier facteur.

Pour vous connecter, cliquez sur **Se connecter avec une clé d’accès** sur la page de connexion. Le bouton
n’apparaît que dans les navigateurs qui prennent en charge les clés d’accès.

### Application d’authentification

1. Cliquez sur **Configurer l’authentification à deux facteurs**, scannez le code QR avec votre application
   d’authentification (Google Authenticator, Aegis, 1Password…) ou saisissez la clé manuellement.
2. Pour confirmer, saisissez le code à six chiffres affiché par l’application.
3. Conservez les dix **codes de récupération** si vous n’avez pas encore d’autre facteur. Chaque code est à usage unique.

Lorsque vous vous connectez ensuite par mot de passe, openZEV vous demande le code à six chiffres dans un
deuxième temps. Si vous n’avez pas votre téléphone, choisissez **Utiliser un code de récupération à la place**.
Ce deuxième facteur est aussi demandé si vous suivez un lien de facture reçu par e-mail ou un lien
d’invitation. La connexion par un fournisseur d’identité externe reste inchangée, sauf si l’administrateur
exige que le fournisseur confirme un deuxième facteur.

Sous **Codes de récupération**, choisissez **Régénérer les codes** et confirmez. Les anciens codes cessent
aussitôt de fonctionner et les nouveaux ne s’affichent qu’une fois.

> **Remarque.** L’ajout d’une clé d’accès protège aussi les connexions par mot de passe ou par lien reçu par e-mail. Dans ces deux cas, vous devez ensuite saisir un code de récupération si vous avez uniquement une clé d’accès, ou le code à six chiffres si vous avez aussi une application d’authentification. À cette étape, vous pouvez encore choisir **Se connecter avec une clé d’accès**. Conservez vos codes de récupération en lieu sûr. Ils vous permettront d’accéder à votre compte avec votre mot de passe si vous ne pouvez plus utiliser votre clé.

### Imposer le deuxième facteur à tous les comptes (administrateurs)

Sous **Plateforme → Paramètres → Sécurité**, cochez **Exiger l’authentification à deux facteurs pour chaque
compte** et fixez un délai de grâce en jours. Les utilisateurs voient un rappel dans leur compte et un écran
de configuration. Ils peuvent reporter cette étape jusqu’à l’échéance. Le délai court à partir de la plus
récente des deux dates suivantes, la création du compte ou la dernière modification de la règle. L’activation ne bloque donc personne
immédiatement. Tant que cette obligation est en vigueur, personne ne peut supprimer son dernier facteur.

Pour savoir qui doit encore configurer un deuxième facteur, ouvrez **Plateforme → Comptes → Utilisateurs**. La
colonne Sécurité indique « 2FA requise · échéance le `<date>` » pendant le délai de grâce, puis « 2FA en
retard ». Le filtre **Deuxième facteur** permet de limiter la liste aux comptes concernés. L’indicateur
**Deuxième facteur requis**, en haut de la page, en donne le nombre.

Une fois le délai écoulé, si aucun deuxième facteur n’est configuré pour le compte, openZEV refuse les
modifications dans l’application web comme dans l’API. La lecture des données reste possible. Les clés API sont des identifiants distincts et
ne permettent pas de configurer un deuxième facteur. Elles échappent donc à cette règle. Une personne qui
utilise uniquement une clé API créée avant l’entrée en vigueur de l’obligation peut continuer à s’en servir
sans configurer de deuxième facteur.

### Vous n’avez plus accès à votre compte ?

À la deuxième étape de la connexion par mot de passe, saisissez un code de récupération. Si vous avez perdu vos
appareils et vos codes, demandez à un administrateur d’ouvrir **Plateforme → Comptes → Utilisateurs → Plus →
Réinitialiser le deuxième facteur**. Cette action supprime les clés d’accès, la configuration de l’application
d’authentification et les codes de récupération associés au compte. Elle est consignée dans le journal d’audit.
L’administrateur ne peut ni consulter ni récupérer vos secrets, ni configurer un facteur à votre place.

Si openZEV indique que **les codes de votre application d’authentification ne peuvent pas être vérifiés
pour le moment**, le problème ne vient pas du code saisi. Le serveur ne peut pas lire la configuration de
votre application d’authentification. Utilisez un code de récupération
sur le même écran ou connectez-vous avec une clé d’accès. Si vous avez suivi un lien reçu par e-mail,
choisissez d’abord **Retour à la connexion** pour utiliser une clé d’accès. Si vous ne disposez ni de
l’un ni de l’autre, contactez un administrateur.

> **Pour l’exploitant.** Après une restauration ou un changement de clé, le paramètre `MFA_ENCRYPTION_KEYS`
> peut manquer, être mal formé ou ne plus contenir la clé d’origine. Recherchez `Could not read authenticator secret`
> dans le journal du serveur. Le code `mfa_key_missing`, `mfa_key_invalid` ou `mfa_key_mismatch` précise la cause.
> Il figure aussi dans l’événement d’audit *Échec de la vérification à deux facteurs*. Corrigez le paramètre
> en veillant à inclure la clé d’origine, puis redémarrez le serveur d’application. Ne réinitialisez le
> deuxième facteur du compte que si la configuration reste illisible.

La configuration des applications d’authentification et l’activation de l’obligation exigent une clé de
chiffrement sur le serveur (`MFA_ENCRYPTION_KEYS`). Les paramètres de domaine des clés d’accès
(`WEBAUTHN_RP_ID`, `WEBAUTHN_ORIGIN`) doivent correspondre à l’adresse utilisée pour ouvrir openZEV. Si la clé
de chiffrement manque ou est mal formée, les paramètres de sécurité l’indiquent au-dessus des options désactivées. Voir
`backend/.env.example` et le README du chart Helm.

## Adresse e-mail et sessions

### Modifier votre adresse e-mail

Vous vous connectez avec votre adresse e-mail. Les liens de connexion sont envoyés à cette adresse.
Pour la modifier, ouvrez **Compte → Profil → Adresse e-mail**.

1. Cliquez sur **Modifier l’adresse e-mail** et saisissez la nouvelle adresse et votre **mot de passe actuel**.
   Cliquez sur **Envoyer le lien de confirmation**.
2. Ouvrez le lien qu’openZEV envoie à la **nouvelle adresse**. Il reste valable 24 heures.
3. Reconnectez-vous avec la nouvelle adresse. Le changement ferme toutes vos sessions.

openZEV envoie ensuite un avis à l’ancienne adresse pour vous alerter en cas de changement non autorisé. Le
lien de confirmation est à usage unique. Il expire si vous modifiez entre-temps votre mot de passe ou votre
adresse.

Si votre compte sert uniquement à participer à un RCP, le gestionnaire reste responsable de votre adresse
e-mail, même après que vous avez choisi un mot de passe. Pour les autres comptes, vous ne pouvez pas non
plus modifier vous-même votre adresse sans mot de passe établi de manière indépendante. Un administrateur
peut modifier l’adresse d’un compte sous **Plateforme → Comptes → Utilisateurs → Modifier**.

### Fermer les sessions sur les autres appareils

Sous **Compte → Sécurité → Sessions**, choisissez **Déconnecter les autres appareils** pour fermer toutes les
sessions sauf celle que vous utilisez. Faites-le si vous perdez un appareil ou si vous soupçonnez qu’une
autre personne a accès à votre compte. Vous ne pouvez pas sélectionner les appareils individuellement.

openZEV vous avertit aussi par e-mail en cas d’ajout ou de suppression d’une clé d’accès ou d’une application
d’authentification, de régénération des codes de récupération ou de modification de votre mot de passe,
ou lorsqu’un administrateur réinitialise votre deuxième facteur ou vous déconnecte de tous vos appareils. Chaque avis indique la
modification et sa date. Ces e-mails sont toujours envoyés à votre propre adresse et vous ne pouvez pas les
désactiver. Si vous ne reconnaissez pas l’opération, changez votre mot de passe et contactez votre
administrateur.

Les sessions sur vos autres appareils se ferment aussi automatiquement dans les cas suivants.

- Vous modifiez votre mot de passe (vous restez connecté sur l’appareil utilisé).
- Vous confirmez un changement d’adresse e-mail.
- Un administrateur réinitialise votre deuxième facteur ou désactive votre compte.

Dans le menu utilisateur, **Déconnexion** ferme toutes vos sessions, y compris sur l’appareil que vous
utilisez. Vous devrez vous reconnecter partout. Les [clés API](16-api-keys.md) sont des identifiants
distincts et restent valides.

## Dépannage

### Accès refusé à une fonction

Demandez à un administrateur de vérifier le **Rôle sur la plateforme** et les communautés de votre compte sous
**Plateforme → Comptes → Utilisateurs**. Si le rôle est incorrect, l’administrateur peut le modifier sur cette page.

### Les autres RCP ne sont pas visibles

Vous ne voyez que les communautés que vous gérez, celles que vous pouvez consulter et celles auxquelles
vous participez. Pour obtenir un accès, demandez à un gestionnaire du RCP ou à un administrateur de vous
l’accorder sous **Configuration → Paramètres → Personnes et accès**.

### Un utilisateur ne parvient pas à se connecter

Vérifiez si le compte est actif sous **Plateforme → Comptes → Utilisateurs** et si la personne s’est déjà
connectée. Si le compte est actif, choisissez la procédure de récupération qui correspond au mode de
connexion de son titulaire.

1. **Lien du participant.** Pour un compte réservé à la participation, le gestionnaire peut envoyer ou copier
   un lien d’invitation depuis le menu **⋯** du participant. Connectez-vous avec ce lien et effectuez la
   vérification à deux facteurs si elle est demandée. Sous **Compte → Sécurité**, choisissez **Réinitialiser
   le mot de passe** dans les 15 minutes pour remplacer votre mot de passe. Passé ce délai, reconnectez-vous
   avec le lien. Ce délai ne s’applique pas si vous choisissez votre premier mot de passe avec **Définir le mot de passe**.
2. **E-mail.** Si votre compte dispose d’un mot de passe ou d’un moyen d’accès indépendant, utilisez **Mot de
   passe oublié ?** sur la page de connexion. Cette option fonctionne aussi si vous avez activé un compte
   indépendant sans avoir encore choisi de mot de passe. Elle nécessite la
   [configuration de l’envoi d’e-mails](10-email-configuration.md).
3. **Fournisseur externe.** Pour un compte externe, utilisez le processus de récupération de mot de passe du
   fournisseur.
4. **Intervention de l’exploitant.** Si vous ne pouvez ni recevoir d’e-mail ni vous connecter par un autre
   moyen, une personne disposant d’un accès au serveur doit vérifier l’identité du titulaire du compte avant de
   définir un nouveau mot de passe. Dans une installation à deux conteneurs compilée à partir des sources,
   remplacez `app` par `backend` dans la commande suivante.

   ```bash
   docker compose exec app python manage.py recover_password <username>
   ```

   Le nom d’utilisateur figure dans la colonne **Compte** de la liste des comptes. Cette opération définit un
   mot de passe indépendant et ferme les sessions ouvertes. Le formulaire de changement de mot de passe de
   l’interface d’administration de Django permet la même récupération. La commande standard de Django
   `changepassword` modifie uniquement le hachage du mot de passe. Elle ne permet pas à openZEV de vérifier
   de manière indépendante que le compte appartient à la personne concernée.
5. **Accès bloqué à la deuxième étape de connexion.** Voir [Vous n’avez plus accès à votre compte ?](#vous-navez-plus-accès-à-votre-compte-).

## Étapes suivantes

- **Gestion des utilisateurs** — les administrateurs disposent des commandes nécessaires sous **Plateforme → Comptes**.
- **Paramètres du RCP :** [Configurer le RCP](02-zev-setup.md)
- **Gestion des participants :** [Gestion des participants](03-participant-management.md)
