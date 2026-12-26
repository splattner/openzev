# Gestion des factures

Dans **Facturation → Factures**, choisissez la période, puis [générez les brouillons](#générer-les-factures).
[Vérifiez les montants](#vérifier-les-factures) avant d’[approuver les factures](#approuver-les-factures).
Vous pouvez [contrôler le PDF](#générer-et-gérer-les-pdf) avant l’[envoi](#envoyer-les-factures-par-e-mail).
Ensuite, [enregistrez les paiements](#enregistrer-les-paiements) ou, si nécessaire,
[corrigez une facture payée](#corriger-une-facture-payée-au-moyen-dun-avoir).

Pour retrouver vos propres factures, ouvrez [Mes documents](#vue-du-participant-dans-mes-documents).

## Tâches de facturation par période dans la vue d’ensemble

Dans la **Vue d’ensemble** du gestionnaire, les périodes de facturation ouvertes apparaissent dans l’ordre
chronologique, en commençant par la plus ancienne. Chaque carte présente la prochaine action et les éventuels
avertissements.

![Vue d’ensemble du gestionnaire](../screenshots/02-dashboard.png)

- Les avertissements **dorés** signalent les relevés corrigés, les lacunes dans les données, les brouillons
  obsolètes, les frais sans destinataire, les retards de paiement et les problèmes de validité des
  participations.
- Les avertissements **rouges** signalent les échecs d’envoi, les problèmes de tarifs ou de prix, les relevés sans
  affectation et les conflits lors de la génération des factures.

Ouvrez **Détails de la période** pour voir ce qui manque.

- **Relevés manquants** — Pour trois points de mesure au maximum, vous voyez l’identifiant, le nombre de jours sans
  relevés et le nombre de jours incomplets. Les dates indiquent le premier et le dernier jour présentant des
  lacunes. Les jours intermédiaires peuvent être complets. Choisissez **Corriger les lacunes de comptage** pour
  vérifier les dates exactes.
- **Couverture tarifaire** — Jusqu’à quatre plages de dates pour lesquelles il manque un tarif ou un prix.
- **Participants sans facture** — Jusqu’à trois participants pour lesquels il reste à établir une facture.

Si la liste est plus longue, le nombre d’entrées restantes s’affiche. Utilisez l’action proposée sur la carte
ou le lien de l’avertissement. Les autres actions figurent dans **Détails de la période**. Développez
**Contrôles terminés** pour consulter les vérifications réussies.

Les avertissements distinguent les **jours manquants** (aucun relevé) des **jours partiels** (relevés
insuffisants ou intervalles différents). Consultez la
[qualité des données](06-metering-analysis.md#détection-des-lacunes) pour connaître les dates concernées. Les
relevés manquants n’empêchent pas à eux seuls la génération des factures. **Des intervalles différents bloquent
la facturation** tant que les relevés de consommation et de production de la période n’ont pas tous le même
intervalle.

La **Période de facturation actuelle** apparaît sous les cartes, sauf si une alerte la place parmi les tâches
ouvertes. Aucune action de contrôle préalable n’est proposée pour la période en cours. Les détails sur les
relevés, les tarifs et les factures manquantes ne s’affichent qu’une fois la période terminée.

Les cartes des périodes ouvertes indiquent combien de participants restent à facturer et signalent les
échecs d’envoi non résolus et les retards de paiement. Sous **Périodes terminées**, les périodes les plus
récentes apparaissent en premier. Choisissez **Ouvrir les factures** à côté de la période voulue.

La génération s’arrête si un prix dynamique requis est manquant. Vérifiez la couverture tarifaire statique
avant de générer des factures. Avec un tarif d’énergie statique sans période tarifaire, le montant facturé
pour l’énergie est nul.

Si des factures verrouillées couvrent tout ou partie de la période, la carte propose un lien vers ces factures.
Des factures mensuelles déjà payées peuvent empêcher la création d’une facture trimestrielle. Si un brouillon
couvre une période plus longue, régénérez les factures pour toute la période du brouillon ou supprimez ce
dernier.

Pour
l’[injection au prix du marché avec prime légale](07-tariff-configuration.md#injection-au-prix-du-marché-avec-prime-légale),
la carte indique les problèmes détectés. Si vous devez intervenir à la fois sur les relevés et sur les prix, le
bouton vous mène d’abord à l’importation des relevés.

- Les prix de l’OFEN sont attendus après la fin du trimestre. Un mois de facturation terminé peut appartenir à
  un trimestre ouvert.
- Si des prix manquent, vérifiez si l’OFEN les a publiés. Si c’est le cas, actualisez la source concernée.
- Si les intervalles de mesure sont trop longs, ouvrez **Importer les relevés** et procurez-vous les valeurs
  d’origine par quart d’heure pour la consommation et la production de tout le RCP. Incluez les compteurs qui
  ne sont affectés à aucun participant. En divisant les valeurs horaires par quatre, vous ne pouvez pas
  reconstituer les quantités réellement injectées chaque quart d’heure.
- Si la convention de rétribution n’est pas confirmée, vérifiez les modalités de paiement et la répartition
  avec les producteurs avant de [confirmer le tarif](07-tariff-configuration.md).

Une période reste ouverte tant qu’elle comporte des factures à l’état de brouillon ou des factures approuvées,
ou qu’il manque une facture pour une personne ayant participé ne serait-ce qu’un jour. Par exemple, après
l’envoi de la facture du titulaire d’un compteur, il peut rester une facture à générer pour un autre
participant qui partage ce compteur. Une facture annulée peut aussi nécessiter une facture de remplacement. Les
étapes d’approbation, d’envoi et de paiement portent sur les factures existantes. Même après l’envoi de toutes
les factures, la carte peut donc signaler un paiement en attente ou un échec d’envoi.

Si la communauté débute en cours de période, il n’y a pas de première facture partielle. La facturation
commence au début de la période calendaire suivante.

Si aucune tâche n’est en attente, la vue d’ensemble distingue trois situations.

- **Première utilisation** — Si vous n’avez encore enregistré aucun participant ou si vous n’avez encore ajouté
  aucun compteur, une liste vous guide dans la configuration. Si des factures demandent déjà votre attention, un lien vers la configuration apparaît
  à côté de la période. Les liens vers les paiements et les frais encore à facturer restent visibles même si
  vous modifiez la fréquence de facturation.
- **En attente de la première période** — Vous avez déjà enregistré des participants et des compteurs, mais la
  première période de facturation est encore en cours. Les avertissements concernant les affectations
  manquantes, l’absence d’IBAN ou d’émetteur et l’adresse incomplète de l’émetteur restent visibles au-dessus
  du message d’attente.
- **À jour** — Pour les périodes écoulées, une facture a été établie pour chaque participant à facturer. Il ne reste ni
  brouillon ni facture approuvée à envoyer. Le message **Aucune tâche de facturation en attente** apparaît et
  la liste des périodes terminées reste repliée en dessous.

Si aucun participant actif n’a d’affectation en cours, la vue d’ensemble vous propose d’affecter les compteurs
ou, s’il n’y en a pas encore, d’en ajouter un. Vous pouvez tout de même générer des factures. L’absence d’IBAN
ou d’émetteur et l’adresse incomplète de l’émetteur restent signalées à côté des tâches de la période sans
bloquer la génération. L’avertissement renvoie aux
[Paramètres du RCP → Personnes et accès](02-zev-setup.md#onglet-personnes-et-accès).

À l’étape de l’approbation, openZEV signale les émetteurs manquants et les adresses à corriger. Jusqu’à trois
destinataires sont nommés, avec le nombre de destinataires restants. Si des brouillons mentionnent encore
l’ancien compte bancaire, leur nombre s’affiche aussi. Régénérez-les pour utiliser le nouveau compte.

Après un nouvel envoi réussi, l’alerte d’échec disparaît. Les alertes sans période de facturation figurent
sous **Informations sur la communauté**, par exemple lorsqu’une participation arrive à échéance alors
qu’un compteur lui est encore affecté.

### Rubrique et étape « Frais supplémentaires »

Sous le tableau des factures, la rubrique **Frais supplémentaires** présente les frais ponctuels de la période.
Tant qu’aucune facture de la période n’a été approuvée, vous pouvez choisir **Ajouter des frais
supplémentaires**. Faites défiler le tableau horizontalement pour afficher les autres colonnes. Dès qu’il
contient deux lignes, vous pouvez le trier en cliquant sur un en-tête. Le tri par **À la charge de** place
d’abord les frais communs à tous les participants, puis les autres frais selon l’ordre alphabétique des noms
des personnes concernées dans la langue de l’interface. Si un nom manque, l’identifiant le remplace.

Si la période comprend des [frais supplémentaires](07-tariff-configuration.md#frais-supplémentaires), une étape
**Frais supplémentaires** apparaît entre la génération et l’approbation. La carte signale les brouillons dont
les frais ne sont plus à jour et indique les frais qui ne peuvent être facturés à personne. Choisissez
**Vérifier les factures** pour examiner ces brouillons. Régénérez-les si les dates de participation le
permettent encore.

## Vue du participant dans Mes documents

Sous **Mes documents** (`/me/documents`), vous retrouvez tous les documents que la communauté vous a remis, du
plus récent au plus ancien. Le tableau regroupe les factures envoyées, les avoirs, les décomptes annuels, les
aperçus fiscaux et tarifaires, le contrat de participation et les avis de l’exploitant. Chaque ligne indique le
type de document, l’année et la date de remise et propose le bouton **Télécharger**. Utilisez les onglets pour
choisir le type de document. Vous pouvez aussi filtrer les documents par année ou par communauté si vous en
avez plusieurs. Si vous changez de communauté et que l’année sélectionnée n’est plus disponible, le filtre
d’année s’efface. Si le type choisi ne donne aucun résultat, sélectionnez **Tous** ou **Effacer le filtre**.
Sur un téléphone, les onglets s’affichent sur plusieurs lignes au-dessus des fiches de documents.

![Mes documents dans l’espace du participant](../screenshots/08l-my-documents.png)

Pour une **facture**, la ligne indique le total, le montant dû après imputation d’un éventuel avoir et l’état
du paiement (à payer, en retard ou payé). Pour un **avoir**, elle indique son montant, le solde et les factures
sur lesquelles il a été imputé. Ces informations restent à jour. Le PDF remis reste inchangé.

Les participants voient les factures dès leur envoi et les avoirs dès que le PDF existe. Les brouillons et les
factures approuvées qui n’ont pas encore été envoyées restent chez l’exploitant. Le PDF contient le détail de
la facture. Les anciens liens vers une facture ou vers **Mes factures** redirigent vers cette page.

- Chaque document est une **copie de l’exemplaire remis**. Pour une facture envoyée par e-mail, vous retrouvez ici
  la pièce jointe du premier envoi, même si le PDF a été régénéré entre-temps.
- Les documents n’expirent pas et ne sont pas supprimés lorsque vous quittez une communauté : un ancien
  participant peut toujours ouvrir ce qui lui a été livré.
- Un **document remis avant que votre compte ne soit lié** apparaît dès qu’il est lié.
- Si un document est remplacé, par exemple lors de la réédition d’un décompte annuel, il reste dans la liste
  avec la mention **Remplacé**. Une facture annulée après son envoi reste visible avec la mention **Annulée**.
  Si l’exploitant **retire** un avis, celui-ci disparaît de votre liste.

## Cycle de vie d’une facture

Le statut détermine les [actions disponibles](#actions-individuelles-et-groupées).

- **Brouillon** — vous venez de générer la facture. Vous pouvez la contrôler, l’approuver, la régénérer ou la
  supprimer.
- **Approuvée** — les montants sont verrouillés. Vous pouvez envoyer la facture par e-mail ou la marquer comme
  envoyée.
- **Envoyée** — la facture a été envoyée par e-mail ou marquée comme envoyée. Vous pouvez la renvoyer,
  enregistrer des paiements et la marquer comme payée. Si une partie seulement du montant dû a été versée, la
  mention **Partiellement payée** apparaît.
- **Payée** — la facture est réglée, compte tenu des éventuels avoirs imputés. Vous pouvez régénérer le PDF
  ou [corriger la facture](#corriger-une-facture-payée-au-moyen-dun-avoir) si elle remplit les conditions.
- **Annulée** — la facture sort du processus de facturation. La carte de la période vous invite à générer une
  facture de remplacement. L’annulation directe est réservée à l’API. L’interface ne propose aucun bouton pour
  cette opération et une facture avec des paiements ne peut pas être annulée directement.

Dans la liste des factures de la plateforme, la mention **Contrôle des données** indique que des données sont à
vérifier. Elle apparaît séparément du statut de la facture.

Une facture approuvée conserve définitivement son numéro. Si vous l’annulez ensuite, la génération des factures
de la période crée une nouvelle facture à côté de l’ancienne. La numérotation reste ainsi continue. Un
gestionnaire peut uniquement remplacer ou supprimer un brouillon ou une facture annulée qui n’a jamais été
approuvée. Les administrateurs peuvent aussi supprimer d’autres factures, sauf si elles ont fait l’objet de
paiements ou d’un avoir.

L’approbation fige les coordonnées de l’émetteur et du destinataire et supprime le PDF du brouillon. Cliquez
sur **Générer le PDF** pour consulter le document approuvé. Si le PDF manque au moment de l’envoi par e-mail,
openZEV le génère automatiquement. **Marquer comme envoyée** enregistre une remise manuelle.
Si la facture n’a pas encore de PDF, openZEV en crée un uniquement pour **Mes documents**. Vous pouvez
ensuite générer le PDF sur la page de détail de la facture. Les changements d’adresse ou de coordonnées bancaires ultérieurs ne
modifient pas le document approuvé.

## Facturation – Factures, paiements et e-mails

Dans la barre latérale, choisissez **Facturation** (`/billing/invoices`). Chaque onglet possède sa propre
adresse et peut donc être ouvert directement.

- **Factures** (`/billing/invoices`) — consultez les factures par période (voir ci-dessous).
- **Paiements reçus** (`/billing/payments`) — importez les fichiers bancaires et
  [attribuez les paiements](#importer-les-paiements-de-la-banque) qui n’ont pas pu être comptabilisés automatiquement.
- **E-mails** (`/billing/emails`) — filtrez les factures approuvées, envoyées et payées selon l’état de
  l’envoi, [consultez les tentatives](#historique-des-e-mails) et relancez les envois qui ont échoué.

![Envois par e-mail et nouvelles tentatives](../screenshots/08e-billing-emails.png)

La rubrique **Documents** de la barre latérale regroupe les
[documents remis aux participants](#documents-remis) par la communauté.

Vous trouverez l’archive ZIP des décomptes annuels de tout le RCP sous **Rapports** (voir
[Rapport annuel, décomptes annuels et aperçus fiscaux](#rapport-annuel-décomptes-annuels-et-aperçus-fiscaux)).
L’ancienne adresse `/billing/statements` y redirige.

Dans la [vue d’ensemble](#tâches-de-facturation-par-période-dans-la-vue-densemble), l’action principale
de chaque carte mène à la prochaine tâche, par exemple sous **Qualité des données** ou **Tarifs**.
**Ouvrir les factures** affiche la période exacte (`/billing/invoices?period_start=…&period_end=…`).
Même après un changement de fréquence, vous pouvez retrouver la facture mensuelle de janvier et celle du
trimestre de janvier à mars. L’ancien lien `/billing/periods` redirige vers la vue d’ensemble.

Si une facture approuvée porte la mention **Remise de l’e-mail incertaine**, choisissez **Vérifier l’envoi** et
[vérifiez si le destinataire a reçu l’e-mail](10-email-configuration.md#remise-incertaine) avant de le
renvoyer.

## Documents remis

Le décompte d’Anna figure-t-il dans **Mes documents** ? Pour le savoir, ouvrez **Documents** (`/documents`), juste après
**Facturation** dans la barre latérale. Cette page répertorie les documents remis aux participants de la
communauté sélectionnée. Elle indique le destinataire, le type de document, la date de remise et la personne
qui l’a remis. La mention **Pas encore de compte** signifie que le participant pourra consulter le document dès
qu’un compte lui sera associé. Filtrez par participant, type et année. **Télécharger** ouvre l’exemplaire remis
au destinataire.

![Documents délivrés](../screenshots/08k-delivered-documents.png)

Les factures apparaissent automatiquement ici après leur envoi par e-mail ou lorsque vous choisissez **Marquer
comme envoyée**. Vous remettez les autres documents vous-même.

- **Téléverser un document** — ajoutez un titre et un PDF (10 Mio au maximum par défaut) pour toute la communauté ou
  certains participants. Seuls les participants **actuels** le reçoivent. Les personnes qui adhèrent plus tard
  ne le reçoivent pas. Le résultat indique le nombre de destinataires et combien d’entre eux n’ont pas encore
  de compte.
- **Établir des documents** — choisissez le **décompte annuel** (un par participant à qui une facture a
  été envoyée pour l’année choisie), l’**aperçu fiscal** (pour les producteurs dont les factures de l’année
  comportent une injection ou une vente d’énergie locale) ou l’**aperçu des tarifs** (tarifs en
  vigueur aujourd’hui, pour chaque participant actuel). Si vous émettez à nouveau le document, l’ancienne
  version reste visible avec la mention qu’elle a été remplacée. Les décomptes et les aperçus sont établis au
  moment de l’émission. Attendez donc que les factures de l’année soient définitives.

Les participants qui disposent d’un compte reçoivent toujours une notification dans l’application. Dans les
deux fenêtres, vous pouvez aussi cocher **Prévenir aussi les participants par e-mail** (désactivé par défaut).
Le bref message comporte un lien vers **Mes documents**, sans pièce jointe. Le résultat indique le nombre
d’e-mails mis en attente et le nombre de participants sans adresse e-mail. Les administrateurs peuvent modifier
le texte sous **Plateforme → Modèles → Modèles d’e-mails**.

- **Retirer**, à côté de **Télécharger**, rend un avis téléversé inaccessible aux participants, par exemple en
  cas d’erreur de destinataire. L’enregistrement et le fichier sont conservés. La ligne reste visible ici avec
  la mention du retrait. Pour corriger une facture, un décompte ou un autre document émis, établissez une
  nouvelle version. Vous ne pouvez pas retirer ces documents.
- **Déposer le contrat dans « Mes documents »** figure dans le menu d’actions sous **Participants**.
  Cette commande remet au participant le dernier contrat établi à son nom. La remise est toujours manuelle, car
  le téléchargement pour consultation ou impression crée lui aussi un contrat. Si vous n’avez encore établi
  aucun contrat, téléchargez-le d’abord.

Les utilisateurs en lecture seule peuvent consulter cette page. Ils ne peuvent ni téléverser, ni établir, ni
retirer, ni remettre de documents.

## Factures par période

L’onglet **Factures** affiche une période de facturation à la fois. Pour chaque période, filtrez la liste
par étape ou affichez uniquement les lignes à vérifier.

### Passer d’une période à l’autre

La barre de commande en haut de l’onglet affiche :

- Le **nom de la période**, par exemple *Septembre 2026* pour un mois ou *Juillet – septembre 2026* pour un
  trimestre. Survolez le nom pour afficher les dates exactes. Cliquez dessus pour
  choisir une période récente dans la liste avec les dates correspondantes.
- Boutons **‹** et **›** de chaque côté pour passer à la période précédente et suivante.
- À droite, les **actions groupées** pour la période (voir
  [Actions individuelles et groupées](#actions-individuelles-et-groupées)).

![Aperçu de la période de facturation](../screenshots/08-invoices.png)

Si vous ouvrez un ancien favori ou si le RCP est passé d’une facturation mensuelle à une facturation
trimestrielle, les dates affichées peuvent ne plus correspondre à une période complète. La mention
**Pas une période de facturation** apparaît alors avec un avertissement au-dessus du tableau.

Vous pouvez toujours approuver, envoyer ou marquer comme payées les factures existantes et régénérer leurs
PDF. Pour créer une facture, ouvrez la période complète avec le bouton de l’avertissement, par exemple
**Afficher Juillet – septembre 2026**. Les boutons **‹** et **›** passent à la période complète précédente
ou suivante.

La période est automatiquement définie en fonction de l’intervalle de facturation du RCP sélectionné.

**Comment la période est choisie et maintenue cohérente :**

- **Par défaut**, la page affiche la dernière période de facturation **terminée**. Vous pouvez revenir aux
  périodes précédentes.
- **Nouvelle communauté.** Si aucune période n’est terminée, la page affiche la **première période**
  correspondant au calendrier de facturation de la communauté.
- **Liens directs.** Un lien qui indique une période (`?period_start=…&period_end=…`, par exemple depuis une
  carte de la vue d’ensemble, un avertissement ou un favori) ouvre la **période exacte**, même si la fréquence
  de facturation a changé depuis. Si la période commence avant la création de la communauté, openZEV affiche la
  période par défaut et met à jour l’adresse.
- **Limite.** La flèche **‹** (**Période précédente**) et le menu s’arrêtent à la première période facturable.
  Après un changement de fréquence, les périodes entièrement payées selon l’ancien calendrier restent closes.
  Un lien mène à la facture correspondante pour éviter une nouvelle facturation. Si une facture verrouillée
  ne couvre qu’une partie de la période, un conflit bloque la génération. Un lien permet d’ouvrir la facture en cause.

Si vous changez de période, de communauté ou de compte, la recherche et le filtre par étape sont réinitialisés.
La période choisie est enregistrée dans l’URL sans modifier les autres paramètres. Vous la retrouvez en
rechargeant la page ou en y revenant avec le navigateur.

Si vous changez de communauté, openZEV conserve la période affichée dans la mesure du possible. Si la fréquence
de facturation change, la période retenue est celle qui comprend le dernier jour de la période précédente. Par
exemple, si vous passez d’une facturation mensuelle à une facturation trimestrielle, septembre devient le
trimestre de juillet à septembre. Dans l’autre sens, vous retrouvez septembre. Si la période précède la
création de la communauté, openZEV revient à la période par défaut. En cas d’échec de l’actualisation, les
lignes déjà chargées restent visibles avec le bouton **Réessayer**.

### Tableau récapitulatif de la période

Le tableau répertorie toutes les personnes qui ont fait partie du RCP pendant la période. Même sans compteur,
un participant peut recevoir une part de l’énergie ou des frais communs, ou un brouillon d’un montant nul si
aucuns frais ne s’appliquent. Si vous modifiez les dates de participation de sorte qu’elles ne couvrent plus la
période, vous pouvez toujours ouvrir la facture existante et gérer son envoi ou son paiement.

Les brouillons portant sur une période en dehors des dates de participation figurent sous **Problèmes**.
Choisissez **Vérifier le brouillon**, puis corrigez les dates de participation ou supprimez le brouillon devenu
inutile. Le bouton **Tout approuver** reste masqué tant que ces cas ne sont pas résolus.

| Colonne | Description |
|---|---|
| **Participant** | Nom actuel du participant, lien vers la facture et dates de participation utiles pour la période. L’emplacement des compteurs permet de distinguer les différentes participations d’une même personne ou organisation. Les problèmes s’affichent sous le nom. |
| **Avancement** | Données de mesure → Facture → Approuvée → Envoyée → Payée. Une coche indique une étape terminée, un cercle animé une tâche en cours et un avertissement rouge un problème. La légende sous le tableau explique les icônes. |
| **Montant (CHF)** | Montant de la facture ou *-* en l’absence de facture valable. |
| **Actions** | Prochaine étape et menu **Plus**. Les utilisateurs en lecture seule et les gestionnaires de communautés désactivées conservent les actions **Examiner le conflit**, **Ouvrir le PDF** et **Voir l’historique des e-mails**. |

- Une icône de bâtiment signale les organisations. Pour les ménages, la deuxième ligne du nom suit la première.
  La liste reprend les noms actuels, tandis que le PDF conserve le nom du destinataire au moment de la
  facturation. Les mentions **Entrée le** et **Sortie le** précisent les dates d’arrivée et de départ en cours
  de période.
- Cliquez sur le numéro pour ouvrir le détail de la facture. Au retour, vous retrouverez la même période. Sans
  facture, la ligne indique **Facture non créée** ou **Création de la facture…**. Si la facture a été annulée, son lien
  reste accessible et le montant disparaît. Après une nouvelle génération, la ligne présente la nouvelle
  facture et un lien vers l’ancienne, par exemple **Remplace OZV-00014 (Annulée)**.
- Les problèmes signalés comprennent les jours sans relevés ou avec des relevés partiels pour chaque compteur
  concerné, les chevauchements qui bloquent la génération (facture déjà émise ou brouillon qui dépasse la
  période), les échecs de génération du PDF ou d’envoi de l’e-mail et l’alerte **Remise de l’e-mail incertaine**.
  Si le participant n’a pas d’adresse e-mail et que sa facture est approuvée, remettez-la-lui
  vous-même, puis choisissez **Marquer comme envoyée**.

  L’étape consacrée aux mesures indique aussi si aucun compteur n’est affecté au participant pendant la
  période. Un compteur partagé et ses lacunes n’apparaissent que sur la ligne de son titulaire. Si
  l’affectation passe de **Personnelle** à **Communautaire**, le compteur n’est compté qu’une fois et les
  lacunes des deux affectations s’additionnent. En cas de changement de titulaire, le contrôle porte pour
  chacun sur les seuls jours où le compteur lui était affecté.
- **Déjà facturé** signifie qu’une ou plusieurs factures envoyées/payées couvrent la période, par exemple des
  factures mensuelles couvrant collectivement un trimestre. Aucune nouvelle facture n’est nécessaire. Le lien
  ouvre une facture connexe.

Sur les écrans étroits, chaque ligne devient une carte : nom et montant (avec *CHF*) en premier, puis
progression et actions.

### Tableau vide

Lorsque la période ne comporte ni participants actifs ni factures existantes, la page propose des liens vers les rubriques suivantes.

- **Ajouter des participants** — pour ajouter un participant ou vérifier ses données.
- **Affecter des points de mesure** — pour vérifier ou modifier les affectations.
- **Vérifier les tarifs** — pour configurer les prix.

## Actions individuelles et groupées

Chaque ligne affiche son étape suivante sous forme de bouton — **Générer la facture**, **Approuver**, **Envoyer
l’e-mail** ou **Marquer comme payée**, selon le statut. Si une autre action est disponible, elle apparaît sous
forme de bouton. Si plusieurs autres actions sont disponibles, elles figurent sous **Plus**.

| Statut | Prochaine étape | Autres actions |
| --- | --- | --- |
| *(aucun)* / Annulée | **Générer la facture** / **Générer à nouveau** | Supprimer une facture (annulée), Ouvrir le PDF, Générer le PDF, Régénérer le PDF |
| Brouillon | **Approuver** | Régénérer la facture (ou examiner le conflit et consulter la facture qui couvre la période, voir ci-dessous), supprimer la facture, ouvrir, générer ou régénérer le PDF |
| Approuvée | **Envoyer l’e-mail** ou **Vérifier l’envoi** en cas de remise incertaine | Marquer comme envoyée, ouvrir, générer ou régénérer le PDF |
| Envoyée | **Marquer comme payée** / **Marquer le solde comme payé** | Saisir un paiement, Ouvrir le PDF, Générer le PDF, Régénérer le PDF, Renvoyer l’e-mail |
| Payée | — | Ouvrir le PDF, Générer le PDF, Régénérer le PDF |

**Plus** regroupe d’abord les actions de facturation, puis les actions PDF et e-mail. **Ouvrir le PDF**
apparaît lorsque la facture contient un document stocké.

Les administrateurs disposent aussi de l’action **Supprimer la facture** pour les factures approuvées,
envoyées ou payées sans paiement ni avoir. Les gestionnaires ne peuvent pas supprimer une facture annulée
après approbation. Elle conserve son numéro.

Si la période comporte plusieurs lignes, recherchez un nom, un numéro de facture ou l’ID d’un compteur dont les
relevés manquent. Si un participant figure sur plusieurs lignes, vous pouvez aussi rechercher l’emplacement du
compteur. L’ordre des mots est libre. Par exemple, `muller 014` permet de retrouver la facture `OZV-00014` de
Müller.

Combinez la recherche avec **Brouillons**, **Approuvées**, **Envoyées** ou **Problèmes**. Ce dernier filtre
inclut les factures approuvées sans adresse e-mail et les factures payées dont les relevés ont été corrigés. Le
nombre de lignes concernées reste visible tant qu’il y a des problèmes, même si le filtre est actif. Pour
conserver uniquement la recherche, choisissez **Toutes** ou cliquez à nouveau sur le filtre actif. Si le filtre
masque tous les résultats, **Afficher les lignes correspondantes** a le même effet. **Afficher toutes les
lignes** efface la recherche et le filtre.

Les nombres de factures affichés et les **actions groupées** portent sur toute la période, y compris les lignes masquées. Le bouton
en couleur indique l’action recommandée et le nombre de factures concernées, par exemple *Approuver 4
factures*. Les autres actions se trouvent à côté ou sous **Plus d’actions groupées**. **Tout envoyer** compte
les factures approuvées pour lesquelles une adresse e-mail est disponible. Ce bouton reste désactivé tant qu’un
envoi ou sa vérification est en cours. Sur chaque ligne, **Envoyer l’e-mail** reste désactivé pendant la
vérification de l’envoi correspondant.

### Exporter les lignes de facture au format CSV

Dans **Facturation → Factures**, choisissez une période et sélectionnez **Lignes (CSV)**. Le fichier contient
la dernière facture de chaque participant pour ces dates, y compris les brouillons, quels que soient les
filtres. Les noms actuels des participants peuvent différer de ceux qui figurent sur le PDF. L’exportation
exclut les factures annulées, les versions antérieures et les avoirs séparés. Les montants crédités sur la
facture conservent leur signe.

L’exportation ne tient compte ni des paiements ni de l’arrondi appliqué au total. Si le RCP est assujetti à la
TVA, celle-ci s’ajoute séparément sur la facture. Si les prix s’entendent TVA comprise, les lignes concernées
l’incluent déjà. La somme des lignes peut donc différer du total de la facture.

Importez le fichier en UTF-8 avec la virgule comme séparateur de champs et le point comme séparateur décimal.
Choisissez le format **Texte** pour les identifiants et les numéros de facture afin de conserver les zéros
initiaux. Une apostrophe peut précéder un texte qui risquerait d’être interprété comme une formule.

Choisissez **Réessayer** si le délai d’attente de la génération est dépassé ou si la vue d’ensemble signale des
données incomplètes. Dès que la vue actualisée contient toutes les lignes, vous pouvez exporter les factures
existantes de la période, même si certaines factures de remplacement n’ont pas été créées.

## Générer les factures

1. Accédez à la période de facturation souhaitée.
2. Si le filtre **Problèmes** apparaît, utilisez-le pour vérifier que les données de mesure sont complètes pour
   tous les participants à facturer. Ce filtre n’apparaît que si des problèmes ont été détectés.
3. Cliquez sur **Générer la facture** sur la ligne du participant pour conserver les autres brouillons.
   Avant de lancer la génération groupée, vérifiez le nombre de factures à créer et le nombre de brouillons
   à remplacer. Par exemple, *Générer 1 facture et remplacer 2 brouillons* recalcule les deux brouillons,
   même si vous les avez déjà vérifiés, et leur attribue de nouveaux numéros de facture.

Chaque ligne en attente affiche *Création de la facture…* jusqu’à ce que la facture soit prête. Pendant ce
temps, vous ne pouvez ni approuver ni supprimer le brouillon depuis la liste. La génération et l’approbation
groupées sont désactivées.

La page suit la génération des factures et de leurs PDF pendant 90 secondes au maximum, même si aucune
facture n’a encore été créée. Si le traitement dure plus longtemps, cliquez sur **Réessayer** pour vérifier le résultat avant
de relancer la génération. Si vous changez de période ou de communauté, le suivi de la période précédente
s’arrête.

openZEV répartit l’énergie, applique les tarifs et crée une facture à l’état de **brouillon**.

Dans une communauté, les relevés de consommation et de production doivent avoir le même intervalle pendant
toute la période de facturation. Pour facturer l’électricité injectée au tarif **Prix du marché plus prime
légale**, il faut des relevés par quart d’heure. Avec des totaux journaliers, openZEV compare la production et la
consommation sur toute la journée, même si elles n’ont pas eu lieu au même moment. Pour les tarifs statiques, le prix au début de
l’intervalle s’applique à tout l’intervalle. Utilisez des intervalles plus courts pour distinguer les périodes
tarifaires ou tenir compte de la simultanéité de la production et de la consommation.

Pour les importations horaires plus anciennes, voir
[Corriger les anciennes importations de relevés horaires](05-metering-import.md#corriger-les-anciennes-importations-de-relevés-horaires).

Les requêtes de génération simultanées pour le même participant s’exécutent en séquence. Les règles de
régénération ci-dessous s’appliquent aux périodes de facturation qui se chevauchent.

En cas de problème lié à la source des prix ou à la convention de rétribution, choisissez **Vérifier les tarifs**.
Si les relevés ne permettent pas d’appliquer ce tarif, choisissez **Importer les relevés**. En cas de dépassement du délai, actualisez
l’état du traitement. Si un
[problème de prix dynamique](07-tariff-configuration.md#lire-le-prix-dun-tarif-dynamique) est déjà connu, le
lot est bloqué avant sa mise en file d’attente.

### Régénérer une facture existante

Tant que la facture est à l’état de **brouillon**, choisissez **Plus → Régénérer la facture** pour la
recalculer après correction des relevés ou des tarifs. Le nouveau brouillon remplace l’ancien. Les factures
approuvées, envoyées ou payées sont verrouillées et ne peuvent plus être régénérées.

Si une facture émise ou un brouillon qui dépasse la période bloque le recalcul, choisissez **Examiner le conflit**.
Si une ou plusieurs factures envoyées ou payées pour d’autres périodes couvrent déjà la période choisie,
le menu propose **Voir la facture qui couvre cette période**.

Les [frais supplémentaires](07-tariff-configuration.md#frais-supplémentaires) sont enregistrés séparément. Lors
de la régénération, openZEV les ajoute au nouveau brouillon.

> **Conseil :** Vous pouvez générer des factures même lorsque les données de mesure sont incomplètes, mais les totaux peuvent être inexacts. Complétez d’abord les relevés manquants.

### Corrections de relevés après émission d’une facture

La validation d’une correction de relevés ou la suppression d’une importation ne modifie jamais les factures
existantes. Les montants, les PDF et l’historique des envois sont conservés. Les factures concernées restent
visibles avec le filtre **Problèmes**. Sous **Avancement**, un point d’exclamation rouge apparaît à l’étape des
données de mesure. Sous **Actions**, choisissez **Vérifier les corrections** pour consulter les justificatifs
et la mesure proposée. Les gestionnaires et les utilisateurs en lecture seule peuvent voir l’origine de la
correction (ID de l’envoi ou nom du fichier CSV) et les intervalles modifiés sur la page de détail. Dans la
**Vue d’ensemble**, une étape **Corrections de données** s’ajoute aux contrôles préalables et renvoie à la
facturation de la période.

Le lien avec une flèche **Ouvrir le journal d’import** mène à
l’[historique des modifications de relevés](05-metering-import.md#historique-des-modifications-de-relevés) de
l’importation d’origine. Les dates concernées sont indiquées à titre de repère. L’historique complet reste
visible. Sa consultation ne supprime pas le signalement sur la facture.

| État de la facture | Que faire ? |
| --- | --- |
| **Brouillon** | **Régénérer la facture** crée un nouveau brouillon en utilisant les valeurs corrigées, après confirmation. |
| **Approuvée / Envoyée** | En l’absence de paiement, **Créer une facture de remplacement** annule l’original et crée un brouillon en une seule opération après confirmation. Pour une facture envoyée ayant déjà fait l’objet de paiements, choisissez d’abord **Corriger la facture → Annuler la facture**. |
| **Payée** | Choisissez **Corriger la facture → Annuler la facture**, puis **Créer une facture de remplacement**. Les paiements et les avoirs partiels ne lèvent pas le signalement de la correction à vérifier. |

Effectuez les corrections avant
d’[effacer les coordonnées d’un participant qui a quitté la communauté](03-participant-management.md#effacer-les-coordonnées-après-le-départ).
Vous pourrez ensuite consulter la facture d’origine, mais vous ne pourrez plus prévisualiser un nouveau calcul,
régénérer la facture ni créer une facture de remplacement.

Avant de choisir **Régénérer la facture** ou **Créer une facture de remplacement**, consultez les changements
prévus sur la page de détail. L’aperçu utilise les relevés et tarifs actuels. Il s’affiche à côté du bouton sur
grand écran et au-dessus sur téléphone. Il indique le montant actuel, le montant prévu et la différence avec
son signe. Un montant inchangé n’apparaît qu’une fois. Un transfert entre énergie locale et énergie du réseau
figure sur une seule ligne. Pour les autres changements, l’aperçu indique les anciennes et les nouvelles
quantités. Le lien vers l’importation d’origine reste sous le bouton.

Pendant le calcul ou en cas d’échec, vous ne pouvez pas valider l’opération. Si l’aperçu échoue, choisissez
**Réessayer** ou, en cas d’erreur de source de prix, **Vérifier les tarifs**. L’aperçu ne modifie ni les
factures ni leur numérotation. Le calcul est refait à la confirmation. Les changements intervenus entre-temps
peuvent donc influer sur le résultat final.

Tant que les relevés corrigés n’ont pas été pris en compte dans un brouillon, son PDF porte la mention **PDF
enregistré – modifications pas encore prises en compte**. La mention **Facture émise – original** identifie le
PDF tel qu’il a été émis. Si vous annulez le recalcul ou que celui-ci échoue, la mention reste visible. Le signalement
disparaît dès qu’openZEV a recalculé le brouillon.

L’original reste enregistré avec son montant et son PDF. Lors du remplacement d’une facture impayée, l’original
reste valable si le calcul échoue. La facture de remplacement s’ouvre pour contrôle avant l’approbation ou
l’envoi. Le message compare les deux montants, précise si le montant est inchangé et énumère les totaux
d’énergie qui ont changé. Les utilisateurs en lecture seule et les gestionnaires des communautés désactivées
peuvent consulter les justificatifs sans effectuer de modification.

Vous pouvez annuler intégralement une facture de montant positif si elle comporte des paiements qui n’ont pas
encore été crédités ou un avoir imputé. Sinon, le signalement reste ouvert pour vérification. Cette annulation
n’est possible ni pour une facture de montant nul ni pour un versement au producteur.

Les participants voient le signalement sur leurs propres factures envoyées ou payées. Ils n’ont accès ni aux
détails internes de l’importation ni aux actions de gestion.

La correction des horodatages d’anciens fichiers CSV signale aussi les factures à vérifier, y compris celles
des deux périodes concernées si la date change en heure suisse. Le justificatif précise qu’il s’agit d’une
correction d’horodatage CSV et non d’un envoi SDAT ou de la suppression d’une importation.

La mention **Contrôle des données** présente les 20 corrections les plus récentes. Si d’autres corrections
restent à vérifier, ouvrez le détail de la facture et cliquez sur **Afficher les … corrections** pour les
consulter toutes. **Afficher les 20 dernières** réduit à nouveau la liste. La vue d’ensemble de la période
indique le nombre total de corrections, mais ne fournit que les 20 entrées les plus récentes par facture.

## Vérifier les factures

Cliquez sur le numéro de facture souligné dans la colonne **Participant** pour afficher la page de détail de
la facture.

### Détail d’une facture

Pour rapprocher un paiement d’une facture, choisissez **Copier** à côté de **Référence de paiement**. La
référence est copiée sans espaces et conserve les zéros initiaux. Dans le PDF, elle figure uniquement sur la
section paiement de la QR-facture.

![Détail d’une facture](../screenshots/08b-invoice-detail.png)

La page de détail propose à droite la prochaine action à effectuer, d’abord **Approuver** pour un brouillon,
puis **Envoyer l’e-mail** pour une facture approuvée. Une seule action est proposée à la fois à cet endroit.
Pour une facture envoyée, **Marquer comme payée** reste disponible dans la carte des paiements. Tant que
l’e-mail est en attente, le bouton d’envoi reste désactivé. Si l’envoi échoue, le bouton redevient disponible
et un message d’erreur apparaît. Les corrections en attente ont la priorité sur ces actions. Les personnes
disposant d’un accès en lecture seule et les gestionnaires des communautés désactivées peuvent ouvrir le PDF,
mais aucune action de modification ne leur est proposée.

Si un PDF stocké ne peut pas être chargé, **Réessayer** le charge à nouveau sans régénérer la facture. Les
utilisateurs en lecture seule ne reçoivent aucune instruction pour générer un document.

L’en-tête indique le numéro de facture, le destinataire, la période de facturation et le **statut**. Les
mentions **Brouillon** et **Partiellement payée** s’affichent en doré foncé, **Approuvée**, **Envoyée** et
**Payée** en vert et **Annulée** en rouge. Les participants voient l’état du paiement (à payer, en retard ou
payé). Le PDF ne comporte plus de ligne de statut. Seuls les brouillons et les factures annulées portent une
mention **Brouillon** ou **Annulée**. Sous l’en-tête, deux rangées de cartes reprennent les chiffres clés du
PDF.

- **Total CHF** (carte sur fond sombre) — montant final facturé.
- **Sous-total CHF** — montant avant TVA.
- **TVA en CHF** — montant de la TVA enregistré sur la facture. Pour un RCP assujetti à la TVA, le PDF indique
  un sous-total des prestations si un décompte du producteur ou un débours figure séparément après la TVA.
  Cette ventilation repose sur la base de calcul de la TVA enregistrée sur la facture. Les avoirs reprennent
  aussi la TVA d’origine.

Si votre RCP est assujetti à la TVA et que certains brouillons datent d’avant la modification du traitement de
la TVA sur l’injection, régénérez les brouillons comportant de l’injection avant de les approuver
individuellement ou en bloc. L’approbation seule ne met pas les montants à jour selon les
[règles de facturation actuelles](08-billing-allocation-explained.md#arrondi-et-tva).

Si le RCP applique l’[arrondi à 5 centimes](02-zev-setup.md#arrondi-à-5-centimes), la carte du total indique la
différence incluse dans ce montant, par exemple *dont arrondi CHF −0.01*.

La carte **Paiements**, accessible aux gestionnaires et aux personnes disposant d’un accès en lecture seule,
indique le montant reçu et le solde dû. Chaque paiement occupe une ligne avec sa date, son montant, une
éventuelle remarque et le nom de la personne qui l’a enregistré. Pour une facture envoyée, les gestionnaires
peuvent choisir **Saisir un paiement** ou **Marquer comme payée** (voir
[Enregistrer les paiements](#enregistrer-les-paiements)). Les participants voient le statut de la facture sans
le détail des paiements.

**Totaux énergétiques :**

| Indicateur | Description |
|---|---|
| **Local** (kWh) | Électricité consommée provenant de la production solaire locale. |
| **Réseau** (kWh) | Électricité prélevée sur le réseau. |
| **Injection** (kWh) | Électricité injectée dans le réseau. |

**Document de facturation** — Sous les chiffres clés, une visionneuse en lecture seule affiche le PDF complet
enregistré. C’est le fichier que le participant reçoit par e-mail. Les lignes sont regroupées par **catégorie
tarifaire** (énergie, frais, etc.), avec un sous-total par groupe. Chaque ligne indique le type, la
description, la quantité, le prix unitaire en CHF et le total. Si aucun PDF n’a encore été généré, les
gestionnaires et les administrateurs voient le bouton **Générer le PDF**. Le participant voit un message
indiquant que le document n’est pas disponible, car l’API ne l’autorise pas à générer le PDF. La visionneuse
apparaît dès que le document existe.

> **Remarque.** Vous ne pouvez pas modifier directement une facture. Corrigez les données d’origine et régénérez le brouillon. Si un participant est arrivé ou parti pendant la période, vérifiez si les anciens brouillons comprennent des [frais mensuels ou annuels](07-tariff-configuration.md#tarif-à-frais-fixes) pour des mois en trop. Régénérez les brouillons concernés avant l’approbation. Les montants des factures déjà émises restent inchangés.

## Approuver les factures

En approuvant la facture, vous confirmez l’avoir vérifiée. openZEV la verrouille. La date d’approbation
devient la date de facturation et marque le début du délai de paiement. Envoyez donc la facture rapidement.
Les dates indiquées sur le brouillon sont provisoires.

1. Trouvez le brouillon de facture dans l’aperçu de la période.
2. Cliquez sur **Approuver** dans la ligne du brouillon ou sur la page de détail de la facture.
   Cliquez sur **Tout approuver** pour approuver les brouillons de la période.

Vous pouvez changer de page pendant l’approbation d’une facture individuelle. La confirmation ou le message
d’erreur ne s’affiche que si vous consultez encore la même facture ou la même période.

**Tout approuver** indique le nombre de factures approuvées et la raison du blocage de chaque brouillon
restant. Vous pouvez ouvrir un brouillon même si les coordonnées de paiement sont incomplètes. Le PDF affiche
alors un avertissement à la place de la section paiement avec code QR.

- Complétez ou rectifiez les adresses, puis relancez l’approbation.
- Régénérez le brouillon si l’émetteur ou le compte associé à la référence de paiement a changé, ou si le
  brouillon indique un QR-IBAN sans référence QR.

## Générer et gérer les PDF

La génération de PDF est une étape distincte de la création de factures.

- **Générer le PDF** — crée le PDF pour une facture qui n’en a pas encore.
- **Régénérer le PDF** — remplace un fichier PDF existant (par exemple, après la mise à jour du modèle HTML).
- **Ouvrir le PDF** — ouvre le PDF généré dans un nouvel onglet du navigateur.

Dans la barre de commandes, **Télécharger tous les PDF** permet de télécharger ensemble les documents de la période.

Si le contenu change pendant la génération, celle-ci peut s’interrompre avec la mention **PDF manquant**.
Une fois les modifications terminées, relancez la génération. En cas de conflit lors de l’envoi par e-mail,
openZEV tente à nouveau de générer le PDF. Si toutes les tentatives échouent, l’échec est consigné dans le
journal d’audit.

Pour les modèles personnalisés qui omettent la deuxième ligne d’adresse, demandez à un administrateur de
[mettre à jour le modèle PDF](14-admin-console.md#modèles-pdf-des-factures), puis régénérez les PDF affectés.

## Liens d’accès des participants

Toute personne qui dispose du [code QR du participant](02-zev-setup.md#accès-du-participant-depuis-la-facture)
peut consulter la facture sans se connecter. Ce code facultatif est distinct du code QR de paiement. Si la [politique de confidentialité de l’exploitant](14-admin-console.md#confidentialité)
est disponible dans la langue de facturation, elle figure sur la page publique.

Pour une facture avec un lien non révoqué, les gestionnaires et les administrateurs voient une carte **Lien
d’accès pour les participants** sur la page de détail de la facture.

- **Imprimé depuis le** montre quand openZEV a créé le lien.
- **Dernière ouverture** affiche la dernière visite enregistrée ou **Jamais ouvert**. openZEV enregistre une
  visite au plus une fois par heure lorsque quelqu’un ouvre les détails de la facture. Ouvrir un graphique ou
  un PDF seul ne compte pas.
- **Révoquer le lien** désactive ce lien même si la communauté active à nouveau l’accès des participants.

### Révoquer un lien

Le lien n’expire pas automatiquement. Choisissez **Révoquer le lien** si la facture a été envoyée à une
mauvaise adresse, si un exemplaire a été perdu ou si le lien figure dans un journal partagé. Le code QR
d’accès à la facture cesse de fonctionner sur tous les exemplaires qui contiennent ce lien. Les autres
factures conservent leurs liens. openZEV enregistre la révocation dans le journal d’audit.

Après la [restauration d’une communauté](18-backups.md#autres-points-à-connaître), vérifiez les liens qui
étaient actifs au moment de la sauvegarde. Révoquez à nouveau ceux qui ont été divulgués.

Si le participant a besoin d’un remplacement, générez à nouveau le PDF avec l’accès du participant activé.
Vérifiez qu’il porte un nouveau code avant d’envoyer le nouveau PDF.

## Envoyer les factures par e-mail

Une fois la facture approuvée, vous pouvez l’envoyer par e-mail au participant.

1. Cliquez sur **Envoyer l’e-mail** sur la ligne d’une facture approuvée (ou **Tout envoyer**).
2. openZEV place l’e-mail dans la file d’attente et vérifie le résultat pendant cinq minutes au maximum, pauses
   entre les tentatives automatiques comprises. **Tout envoyer** suit chaque e-mail mis en file d’attente.
3. Pendant l’attente, le bouton est désactivé et indique **Envoi en cours...**.
4. L’étape **Envoyée** se met à jour dès que le serveur de messagerie accepte l’e-mail ou que l’envoi échoue.
   Un échec apparaît aussi en rouge sous le nom du participant.

Pour une facture à l’état **Envoyée**, **Plus → Renvoyer l’e-mail** envoie une autre copie.

Si vous avez remis la facture autrement, par exemple sur papier, choisissez **Plus → Marquer comme envoyée**
sur la facture approuvée. Elle passe à l’état **Envoyée** sans envoi d’e-mail.

### Historique des e-mails

Après une tentative d’envoi, choisissez **Voir l’historique des e-mails** sur la ligne de facture ou sous
**Plus** pour vérifier le destinataire, l’heure, le statut et toute erreur.

**Voir les e-mails** limite la liste à cette facture. Choisissez **Voir l’historique** pour
[relancer un envoi qui a échoué](10-email-configuration.md#historique-des-e-mails). **Effacer le filtre de
facture** rétablit la liste complète. Lorsque vous revenez sous **Factures**, la période sélectionnée reste la
même.

## Enregistrer les paiements

Si le participant a payé toute la facture, cliquez sur **Marquer comme payée** sur la ligne de la facture
envoyée. En un clic, openZEV enregistre à la date du jour un paiement égal au solde dû et marque la
facture comme payée. Si vous avez déjà enregistré un paiement partiel, le bouton s’intitule **Marquer
le solde comme payé** et seul le solde restant est comptabilisé.

Pour enregistrer un montant ou une date de paiement, choisissez **Saisir un paiement** dans le menu
**Plus** de la ligne ou dans la carte **Paiements** de la facture :

![Fenêtre de saisie d’un paiement](../screenshots/08h-record-payment-dialog.png)

1. Le montant proposé correspond au solde dû. Vous pouvez le réduire, mais pas le dépasser. Saisissez la date
   du paiement, au plus tard aujourd’hui, et, si nécessaire, une remarque comme la référence bancaire.
2. Cliquez sur **Saisir un paiement**.

Pendant qu’un paiement est enregistré, les actions de paiement sont désactivées dans le tableau ou la carte que
vous avez utilisée, même si vous fermez la boîte de dialogue. Après l’enregistrement, le détail de la facture
affiche les paiements mis à jour, le solde et le statut.

Si le versement est inférieur au solde dû, la facture porte la mention **Partiellement payée** et le tableau
de la période indique que le paiement est en cours. Dès que les paiements couvrent le montant dû après
déduction des éventuels avoirs, la facture passe à
l’état **Payée**. **Marquer le solde comme payé** enregistre le solde restant en une seule opération.

![Carte de paiement d’une facture partiellement payée](../screenshots/08f-invoice-payments.png)

Pour une facture de montant négatif (versement au producteur), l’action **Saisir un paiement** n’est pas
disponible. **Marquer comme payée** enregistre la totalité du versement.

Pour corriger un paiement saisi par erreur, cliquez sur la corbeille au bout de sa ligne dans la carte
**Paiements**. Si les autres paiements ne couvrent plus le montant dû, la facture repasse de l’état **Payée**
à l’état **Envoyée**.
Les paiements d’une facture annulée ne peuvent pas être supprimés.

Pour les factures marquées comme payées avant l’introduction du suivi des paiements, openZEV indique un
paiement du montant total à la date de ce changement de statut.

## Importer les paiements de la banque

Au lieu de saisir chaque paiement à la main, importez le fichier de votre banque sous **Facturation → Paiements
reçus**. openZEV comptabilise les paiements en CHF qui correspondent à des factures envoyées. Les doublons
possibles restent en attente de votre contrôle.

> **Avant l’importation**, vérifiez qui a accès à la communauté. Même les utilisateurs en lecture seule voient le
> nom et le message des payeurs. Un compte privé ou commun peut contenir des paiements sans rapport avec le RCP,
> surtout lorsque la référence manque.

### Avant la première importation

Si vous avez déjà saisi des paiements à la main, commencez par les fichiers de la période qui suit votre dernière
saisie. Les paiements antérieurs peuvent exiger un contrôle individuel.

- **Référence pour l’attribution automatique.** Elle est toujours présente avec un QR-IBAN. Avec un IBAN ordinaire,
  activez **Ajouter une référence de paiement aux nouvelles factures** dans les
  [paramètres de facturation](02-zev-setup.md#bénéficiaire-du-paiement).
- **Fichier.** Dans votre e-banking, téléchargez l’avis détaillé des paiements reçus au format **camt.054** (XML,
  version 04 ou 08, 8 Mio au maximum par fichier). Certaines banques exigent que vous activiez cet avis pour
  votre compte. Choisissez la variante avec les paiements individuels et non le seul total des écritures groupées.
  En allemand, PostFinance l’appelle *Detailavisierung* et Raiffeisen *Sammelbuchungsauflösung*. Un relevé de compte
  (**camt.053**) ne peut pas être importé. Décompressez d’abord les fichiers ZIP.

### Importer un fichier

1. Cliquez sur **Importer un fichier bancaire** et choisissez un ou plusieurs fichiers.
2. Vérifiez le nombre de paiements comptabilisés. Le nombre de paiements à vérifier comprend tous ceux qui
   attendent encore une décision dans cette communauté après l’importation du dernier fichier.

![Paiements à vérifier](../screenshots/08n-bank-payments.png)

openZEV ignore les paiements déjà connus et contrôle à nouveau les références restées sans correspondance. Si
l’importation s’interrompt, vous pouvez réimporter le même fichier. openZEV ne conserve pas le fichier.

Utilisez le compte indiqué sur vos factures. openZEV ignore notamment les paiements en attente, les débits
ordinaires et les paiements destinés à d’autres communautés.

> **Important.** De nombreuses banques n’indiquent dans ce fichier que les paiements effectués avec la QR-facture.
> Un paiement saisi avec le seul numéro de compte, sans référence, peut ne figurer que sur le relevé. Comparez avec
> le relevé et [saisissez ce paiement à la main](#enregistrer-les-paiements).

### Traitement des paiements

| Paiement | Résultat |
|---|---|
| Correspond au montant dû | La facture passe à l’état **Payée**. |
| Inférieur au montant dû | La facture passe à l’état **Partiellement payée**. |
| Supérieur au montant dû | La facture passe à l’état **Payée**. Le reste demeure sous **À vérifier**. |
| Référence manquante ou liée à un autre compte | **À vérifier** |
| Doublon possible, y compris avec un paiement identique saisi à la main | Consultez le relevé. Classez le doublon ou attribuez le paiement s’il est distinct. |
| Facture déjà payée, annulée ou pas encore envoyée | **À vérifier** |
| Autre monnaie que le CHF | **À vérifier**. Saisissez à la main le montant crédité sur la facture. |
| Annulé par la banque | openZEV supprime le paiement correspondant et la facture est de nouveau ouverte. Comparez les annulations sans correspondance avec le relevé et les remboursements éventuels. |

### Traiter les paiements à vérifier

Chaque paiement sous **À vérifier** indique ce qu’il faut contrôler. Si la banque n’a fourni qu’un total, plusieurs
monnaies dans une écriture groupée ou des détails qui ne correspondent pas au total, vous pouvez classer l’écriture,
mais pas l’attribuer. Importez l’avis détaillé pour voir les paiements individuels, même après avoir classé le total.

Si la banque relie plus tard deux écritures déjà comptabilisées, vérifiez les deux factures et le relevé. Supprimez
le doublon avant de relancer l’importation. Si la banque indique des montants, des monnaies ou des références
contradictoires pour le même paiement, openZEV refuse tout le fichier. Demandez un fichier corrigé à votre banque.

- **Attribuer** comptabilise le paiement sur une facture. Cette action apparaît à partir de la date de
  comptabilisation de la banque. La liste présente d’abord les factures citées dans le message du paiement, puis
  celles dont le solde correspond. Si le paiement couvre plusieurs factures, réduisez le montant, puis attribuez le
  reste. Si le solde change pendant que la boîte de dialogue est ouverte, fermez-la et vérifiez les écritures avant
  de réessayer.
- **Classer sans facture** convient aux versements sans rapport avec une facture. **Classer le solde** conserve les
  écritures existantes. Ces deux actions suppriment définitivement le nom et le message du payeur.

Si vous supprimez d’une facture un paiement comptabilisé, il revient dans cette liste. openZEV ne le comptabilise
pas une nouvelle fois automatiquement.

Si plusieurs communautés partagent un compte, importez le fichier dans chacune d’elles. Le résultat indique les
autres communautés que vous gérez et pour lesquelles le fichier contient des paiements. Un paiement sans référence
peut apparaître dans plusieurs communautés. Chacune affiche le solde après toutes les écritures. **Attribuer**
disparaît lorsque ce solde est épuisé. Voir le
[transfert de communautés avec un compte commun](17-zev-transfer.md#paiements-bancaires-sur-un-compte-commun).

Par défaut, le nom et le message du payeur sont supprimés après 730 jours, ou plus tôt si les données personnelles
d’un participant sont effacées. N’indiquez aucune donnée personnelle dans les notes de classement ni dans les noms
de fichiers, car ils restent dans l’historique.

## Corriger une facture payée au moyen d’un avoir

Pour corriger une facture payée ou une facture envoyée avec un ou plusieurs paiements, établissez un **avoir**
(*Gutschrift*). Vous ne pouvez plus annuler directement ni supprimer la facture. Ouvrez-la, puis cliquez sur
**Corriger la facture** dans la carte **Avoirs**. Les options dépendent du montant encore à créditer.

- **Annuler la facture** — crédite les sommes versées qui n’ont pas encore fait l’objet d’un avoir
  et annule la facture. La facture annulée conserve son numéro. Relancez la génération pour la
  période afin d’émettre une facture de remplacement. Les deux factures sont liées.
  Sous son titre, la nouvelle facture indique **Remplace…** et la facture annulée
  **Remplacée par…**. Chaque mention renvoie à l’autre facture.
- **Créditer une partie** — émet un avoir du montant saisi, dans la limite des sommes reçues qui n’ont pas
  encore été créditées. La facture reste inchangée. Utilisez cette option pour une réduction portant sur
  l’ensemble de la facture.

![Fenêtre de correction d’une facture](../screenshots/08i-correct-invoice-dialog.png)

Pour un avoir partiel, openZEV répartit la TVA au prorata de la facture entière. Une facture composée
uniquement de débours donne lieu à un avoir sans TVA. Pour corriger des frais précis sur une facture mixte,
annulez la facture au moyen d’un avoir, corrigez les données et générez une facture de remplacement.

Saisissez un **motif**. Il figure sur l’avoir. Les avoirs ont leur propre numérotation (préfixe **CN** par
défaut, modifiable sous *Facturation et paiement* dans les paramètres de la communauté). Vous pouvez ouvrir le
PDF depuis la carte. Les administrateurs peuvent modifier le **Modèle PDF de l’avoir** sous *Modèles*.

Dès que le PDF est disponible, les participants reçoivent une notification et retrouvent l’avoir sous **Mes
documents** (type *Avoir*). Si vous régénérez le PDF, l’exemplaire déjà remis reste inchangé. Si la carte
indique **PDF en échec**, cliquez sur **Générer le PDF**.

![Avoir sur une facture annulée](../screenshots/08g-invoice-credit-note.png)

Dès qu’un avoir existe, il n’est plus possible de supprimer la facture ni ses paiements. Cette correction ne
s’applique pas aux factures sans montant à encaisser (versement à un producteur). Un avoir partiel figure aussi
en négatif dans le décompte annuel du participant.

Pour vérifier la TVA sur des corrections antérieures, ouvrez la facture d’origine et ses avoirs. Comparez la
TVA cumulée des avoirs à la part de TVA de la facture d’origine correspondant au total des avoirs avant
arrondi. En cas d’écart, communiquez à votre comptable les numéros de la facture et des avoirs ainsi que les
montants de TVA pour le rapprochement. Les montants enregistrés sur les avoirs émis restent inchangés.

### Imputer un avoir sur la prochaine facture

Par défaut, **l’avoir est déduit de la prochaine facture du participant**. Lors de la génération de la facture,
openZEV impute les avoirs ouverts au montant total **après TVA**, du plus ancien au plus récent. Les lignes, le
sous-total, la TVA et le total de la facture restent inchangés. La facture indique l’avoir imputé (par exemple
« Avoir CN-00001 imputé ») et le **Montant dû**. Ce montant figure dans la section paiement de la QR-facture,
dans l’e-mail et sous **Saisir un paiement**. Si le RCP applique l’arrondi à 5 centimes, openZEV arrondit
aussi le montant dû après déduction des avoirs.

| | |
| --- | --- |
| Total | CHF 108.10 |
| Avoir CN-00001 imputé | CHF −50.00 |
| **Montant dû** | **CHF 58.10** |

Si l’avoir couvre la totalité de la facture, le montant dû est de CHF 0.00. Le PDF ne comporte alors pas de
section paiement. L’éventuel solde de l’avoir est reporté sur la facture suivante. Une fois la facture
envoyée, cliquez sur **Marquer comme payée**. Cette action n’enregistre aucun paiement.

- **Un brouillon réserve l’avoir.** Tant que le brouillon existe, l’avoir imputé n’est plus disponible. Si vous
  régénérez, supprimez ou annulez le brouillon, le montant redevient disponible et peut être imputé à la
  facture de remplacement.
- **L’annulation libère l’avoir.** Que vous annuliez la facture directement ou au moyen d’un avoir, le montant
  imputé redevient disponible pour la prochaine facture. La facture annulée conserve les indications d’origine.
- **Annulation d’une facture avec un avoir imputé.** openZEV crédite les paiements reçus, déduction faite des
  avoirs partiels déjà émis. L’avoir imputé redevient disponible. L’annulation d’une facture réglée **uniquement
  par un avoir** libère cet avoir sans en émettre un nouveau.
- **Les avoirs partiels** ne peuvent pas dépasser les paiements reçus, déduction faite des avoirs partiels déjà
  émis. Si la facture a été réglée uniquement par un avoir, annulez-la et générez-la à nouveau.

### Rembourser un avoir

Si un participant quitte la communauté ou souhaite un remboursement, versez-lui le solde de l’avoir en dehors
d’openZEV. Dans la carte **Avoirs** de la facture d’origine, cliquez sur l’icône de remboursement de l’avoir.
Saisissez la date du versement et, si vous le souhaitez, une remarque comme la référence bancaire, puis
cliquez sur **Enregistrer le remboursement**. openZEV enregistre le remboursement de la totalité du **solde** et l’avoir passe au statut
**Remboursé**.

La part imputée à un brouillon est déjà considérée comme utilisée. Pour la rembourser, supprimez ou annulez
d’abord le brouillon. Chaque avoir indique son statut (**Ouvert**, **Utilisé** ou **Remboursé**), le solde
disponible et les factures sur lesquelles il a été imputé.

Tant qu’un avoir présente un solde ouvert, vous ne pouvez pas
[effacer les coordonnées d’un ancien participant](03-participant-management.md#effacer-les-coordonnées-après-le-départ),
même si sa dernière facture est payée.

## Supprimer des factures

Les factures peuvent être supprimées pour nettoyer les données incorrectes ou de test.

1. Ouvrez **Plus** sur la ligne et cliquez sur **Supprimer la facture**.
2. Confirmez dans la boîte de dialogue de suppression.

**Qui peut supprimer une facture ?**

- Les gestionnaires disposent de l’action **Plus → Supprimer la facture** pour les brouillons et les factures
  annulées qui n’ont jamais été approuvées.
- Les administrateurs peuvent supprimer une facture quel que soit son état, à condition qu’elle n’ait fait
  l’objet d’aucun paiement ni avoir.

Cette action supprime définitivement la facture de la base de données.

## Rapport annuel, décomptes annuels et aperçus fiscaux

Ouvrez **Rapports** (`/reports`) et sélectionnez une année en haut de la page. La valeur par défaut est la
dernière année terminée.

![Page des rapports](../screenshots/23-reports.png)

Les **administrateurs, les gestionnaires et les utilisateurs en lecture seule** voient d’abord le rapport
annuel du RCP sélectionné.

- **Chiffres clés** — taux d’autoconsommation annuel (part de la production consommée au sein du RCP), taux
  d’autarcie (part de la consommation couverte par la production du RCP), production et consommation totales,
  économies réalisées par l’ensemble des participants et plus-value totale obtenue par les producteurs par
  rapport à l’injection dans le réseau. Si des relevés sont disponibles pour l’année précédente, les taux de
  cette année-là apparaissent en dessous pour comparaison.
- **Évolution sur l’année** — les deux taux sont présentés par mois. Les courbes en pointillés correspondent à
  l’année précédente. Les mois sans données restent vides.
- **Avantage par participant** — Pour chaque participant, vous voyez sa consommation, la part fournie par le
  RCP, son taux d’autarcie et ses économies. Le rapport compare le montant facturé pour l’énergie du RCP au
  montant qu’aurait coûté la même quantité d’énergie au tarif moyen du réseau figurant sur ses factures. Le
  calcul des économies est le même que pour le décompte annuel. Seules les factures approuvées et non
  annulées entrent dans le calcul. Aucune économie ne s’affiche pour les participants qui n’ont pas de facture
  pour l’année.
- **Vente locale ou injection dans le réseau** — pour chaque producteur, cette comparaison présente la
  recette des ventes au sein du RCP, la rétribution qu’il aurait obtenue en injectant la même quantité
  d’électricité dans le réseau et la différence (**Plus-value (CHF)**). Pour chaque intervalle, openZEV tient
  compte des tarifs de reprise applicables, y compris des prix calculés en pourcentage du prix total
  de l’électricité du réseau, des minimums contractuels et des prix récupérés. Une plus-value négative signifie que le prix du
  RCP était inférieur au tarif de reprise. Un tiret **—** indique que la comparaison est impossible pour ce
  producteur. Soit une facture de l’année a été émise avant qu’openZEV enregistre cette information (vous
  pouvez régénérer les brouillons pour l’ajouter), soit il manquait un tarif, un pourcentage ou un prix.
  L’absence d’un prix nécessaire uniquement à cette comparaison ne bloque pas la facturation.

Les taux sont calculés comme dans le **Bilan énergétique**. En l’absence de relevés, le message
« Aucune donnée de mesure pour [année] » s’affiche.

Sélectionnez l’icône de téléchargement à côté d’un graphique ou d’un en-tête de tableau pour enregistrer cette
section en tant que CSV. **Évolution sur l’année** exporte des kWh mensuels et des taux des deux années. Les
mois sans relevés affichent zéro kWh et des taux vides. Les fichiers CSV des tableaux reprennent les noms et
les identifiants des participants dans l’ordre affiché, sans les totaux. Les cases restent vides si la
comparaison est impossible.

Dans Excel, choisissez **Données → À partir d’un texte/CSV**, puis **UTF-8** et **Virgule**. Conservez les noms
au format texte. Le fichier utilise le point comme séparateur décimal. Si Excel attend une virgule décimale,
désactivez la détection automatique des types et choisissez **Transformer les données**. Pour les colonnes
numériques, choisissez
[**Modifier le type → Utiliser les paramètres régionaux**](https://learn.microsoft.com/en-us/power-query/data-types#document-or-project-locale)
avec **Nombre décimal** et **Anglais (États-Unis)**.

Si un point de mesure porte la mention **Production derrière le compteur** (voir
[Points de mesure](04-metering-points.md#production-derrière-le-compteur)), le taux d’autarcie du participant
est calculé à partir des données de sa propre installation, pour autant qu’elles soient suffisantes. Le CSV
indique alors `own_system` comme source. Sinon, le tableau affiche **—** et le champ du CSV reste vide. Les
chiffres de consommation et de production en kWh restent inchangés. Pour ces compteurs, seule la production
excédentaire injectée dans le RCP entre dans les chiffres clés de la communauté. Les taux du RCP se fondent sur
les échanges au point de raccordement et excluent l’électricité consommée directement derrière le compteur.

Sous le rapport, vous trouverez la rubrique **Documents annuels**.

- **Aperçu fiscal** — Téléchargez l’aperçu fiscal annuel du RCP destiné aux producteurs au format PDF.
- **Décompte annuel** — Lancez la préparation d’une archive ZIP contenant les décomptes annuels de tous les
  participants du RCP sélectionné. Téléchargez-la dès qu’elle est prête. Vous pouvez revenir sur la page après
  l’avoir actualisée. Les liens expirent après 24 heures. Si l’exportation est incomplète, le fichier
  `omitted.txt` énumère les décomptes qui n’ont pas pu être générés.

**Si vous participez à un RCP**, ouvrez **Décompte annuel** (`/me/statement`) pour consulter le décompte
**publié** à votre intention par la communauté ou choisissez l’onglet **Aperçu fiscal**. La page indique la
date d’émission. Cliquez sur **Télécharger le PDF**
pour enregistrer le document. **Ouvrir dans un nouvel onglet** affiche le même PDF. Vous pouvez sélectionner
les années pour lesquelles vous avez reçu un document. L’onglet **Aperçu fiscal** n’apparaît que si vous avez
reçu un tel document en tant que producteur. Un message vous indique si la communauté n’a encore rien publié.
Dès sa publication, le document apparaît ici et sous **Mes documents**. En cas d’échec du chargement,
choisissez **Réessayer**. Si la communauté réédite un décompte, le nouveau remplace le précédent sur cette
page. L’ancien reste accessible sous **Mes documents** avec la mention **Remplacé**. L’aperçu fiscal indique
le solde des ventes et des achats d’énergie locale du producteur ainsi que la rétribution de l’injection.
Le revenu imposable affiché est une estimation. Vérifiez le montant à déclarer auprès de votre autorité fiscale.
Le rapport annuel et l’aperçu fiscal prennent en compte les factures approuvées et non annulées, qu’elles
soient payées ou non. Le décompte annuel remis au participant ne tient compte que des factures qui lui ont
déjà été envoyées au moment de son établissement.

Pour les nouvelles factures, l’aperçu fiscal distingue les ventes et les achats d’énergie locale, même si le
prix est nul ou négatif. Si le prix est négatif, le producteur paie l’acheteur.

![Décompte annuel intégré à la page des documents annuels du participant](../screenshots/23b-participant-annual-statement.png)

Ces documents utilisent votre consommation, vos factures et vos économies. Ils sont établis par l’exploitant de
votre communauté, généralement après la facturation de l’année. La communauté sélectionnée apparaît au-dessus
du titre de la page.

## Dépannage

### Aucun participant dans le tableau récapitulatif

**Causes :**
- Personne n’était membre du RCP pendant la période choisie et aucune facture ne correspond exactement à ces
  dates.
- Vous avez sélectionné un autre RCP. Vérifiez le nom de la communauté au-dessus du titre de la page.

**Solution :**
1. Vérifiez le nom de la communauté au-dessus du titre de la page (cliquez dessus pour en choisir une autre).
2. Vérifiez que les dates de début et de fin du participant incluent au moins un jour dans la période. Voir
   [Gestion des participants](03-participant-management.md).

### Le total des factures semble incorrect

1. Vérifiez les [prix des tarifs](07-tariff-configuration.md) pour la période concernée.
2. Vérifiez que les [données de mesure](06-metering-analysis.md) sont complètes. Des relevés manquants peuvent
   entraîner une sous-estimation de la quantité d’énergie.
3. Consultez les [règles de répartition et de facturation](08-billing-allocation-explained.md) pour comprendre
   comment openZEV répartit la consommation entre l’énergie locale et celle du réseau.
4. Si nécessaire, corrigez les données et régénérez la facture tant qu’elle est à l’état de brouillon.

### Le participant n’a pas reçu l’e-mail

Consultez l’[historique des e-mails](#historique-des-e-mails), puis suivez les
[instructions en cas d’échec de l’envoi](10-email-configuration.md#échec-de-lenvoi-ou-e-mail-non-reçu).

## Bonnes pratiques

Avant de générer les factures, utilisez le filtre **Problèmes** pour repérer les compteurs et les jours
sans relevés. Avant d’approuver le brouillon, ouvrez le détail de la facture et vérifiez les lignes et les
totaux dans le PDF. Corrigez les relevés et les tarifs si nécessaire. **Après approbation, vous ne pouvez plus
recalculer la facture.** Vous pouvez encore vérifier le PDF avant l’envoi.

## Étapes suivantes

- **Configurer l’envoi des e-mails :** [Configuration des e-mails](10-email-configuration.md)
- **Comprendre la logique de facturation :**
  [Répartition de l’énergie et facturation](08-billing-allocation-explained.md)
- **Gérer les tarifs :** [Configuration des tarifs](07-tariff-configuration.md)
