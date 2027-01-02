# Administration de la plateforme

Les administrateurs peuvent ouvrir **Plateforme** dans la barre latérale. Ces pages s’appliquent à toutes les
communautés. Pour reprendre le travail dans une communauté, choisissez **Vue d’ensemble → RCP → Gérer**.
openZEV se souvient de votre sélection précédente.

![Tableau de bord administrateur](../screenshots/10-admin-dashboard.png)

- **Vue d’ensemble** (`/admin`) — Vue d’ensemble · RCP · Factures · Prix dynamiques · Journaux d’audit · État du système
- **Comptes** (`/admin/accounts`) — Utilisateurs · Jetons et clés
- **Modèles** (`/admin/templates`) — PDF · E-mail
- **Paramètres** (`/admin/system-settings`) — Paramètres régionaux · Fonctionnalités · OAuth · Sécurité ·
  Confidentialité · TVA · Sauvegarde

Les adresses `/admin/zevs` et `/admin/invoices` ouvrent les onglets correspondants de la vue d’ensemble. Les
anciennes adresses (`/admin/audit-logs`, `/admin/api-keys`, `/admin/pdf-templates`, `/admin/email-templates`)
redirigent vers l’onglet correspondant.

Pour des informations générales sur le rôle, voir [Rôles et autorisations](11-roles-and-permissions.md).

La **Vue d’ensemble** présente les totaux de toutes les communautés. Pour chaque statut, elle indique le nombre
de factures et leur part du total, factures annulées comprises. Les statistiques d’envoi par e-mail comptent
chaque tentative séparément. **Remise incertaine** indique qu’au moins un message a pu parvenir à son
destinataire sans confirmation. Ouvrez **Factures**
pour consulter les envois individuels ou **État du système** pour rechercher la cause d’un problème d’envoi.

Dans les listes des RCP, des comptes, des fournisseurs OAuth et des taux de TVA, cliquez sur le crayon pour
**Modifier** ou sur la corbeille pour **Supprimer** si cette action est disponible. Utilisez **⋯** pour accéder
aux autres actions.

## Gestion des RCP

1. Allez à **Plateforme → Vue d’ensemble → RCP**
2. La liste affiche tous les RCP avec leur nom, leur type, leur personne responsable et leur statut. La mention
   **IBAN manquant ou invalide** signale les RCP pour lesquels vous ne pouvez pas encore émettre de QR-facture
   payable. Elle concerne uniquement l’IBAN. Elle ne vous indique pas si la configuration est terminée ni si la
   période est prête à être facturée.
3. Cliquez sur **Gérer** sur la ligne du RCP pour le sélectionner et ouvrir son tableau de bord.

### Créer un RCP avec l’assistant de configuration

Confiez la gestion du RCP à un nouveau compte ou à un compte existant.

![Gestion des RCP par l’administrateur](../screenshots/15-admin-zevs.png)

1. Cliquez sur **Nouveau RCP** ou, si la liste est vide, sur **Créer un RCP**.
2. **Étape 1** — renseignez les détails du RCP (nom, date de début, type, intervalle de facturation, etc.).
3. **Étape 2** — indiquez le nom, l’adresse et l’adresse e-mail de la personne responsable ou sélectionnez **Compte
   existant** si elle dispose déjà d’un compte. Choisissez un compte sans droits d’administration, avec un
   moyen de connexion indépendant ou une invitation en attente. Les coordonnées de paiement concernent cette
   personne, car sa fiche de participant fournit le nom et l’adresse du créancier sur les QR-factures.
   Vous pouvez remplir les champs **Nom de la banque du compte de paiement (optionnel)** et **IBAN pour
   QR-facture (optionnel)**. Sans IBAN, la mention **IBAN manquant ou invalide** et l’avertissement relatif
   au code QR restent visibles jusqu’à ce que vous indiquiez un IBAN valide sous **Configuration →
   Paramètres → Facturation et paiement**.
4. **Étape 3** — ajoutez au moins un point de mesure pour la personne responsable.
5. **Étape 4** — vérifiez les données et cliquez sur **Créer le RCP**.

openZEV crée la communauté, une fiche de participant pour l’émetteur et les points de mesure indiqués. Le
compte de l’émetteur dispose des droits de gestion de la communauté.

Pour un **nouveau compte**, copiez le mot de passe temporaire qui s’affiche une seule fois à la fin et
transmettez-le à la personne responsable. Elle choisit son propre mot de passe à la première connexion. Pour un
**compte existant**, openZEV conserve le nom et l’adresse e-mail et ne crée pas de mot de passe temporaire. Une
invitation en attente doit encore être acceptée. Lorsqu’openZEV protège un compte pour la première fois en vue
d’un accès de gestion, il conserve les moyens de connexion indépendants, supprime les identifiants configurés
par des liens de participant, ferme les sessions et révoque les clés API, les
[jetons de flux de prix](23-price-feed.md) et les liens de connexion des participants.

Les administrateurs peuvent également créer un RCP vide via l’API, sans passer par l’assistant. Personne ne le gère
jusqu’à ce qu’un administrateur accorde l’accès dans **Configuration → Paramètres → Personnes et accès**.

La liste des RCP indique l’**émetteur** des factures et des contrats de chaque communauté.

## Sources de prix dynamiques

L’onglet **Plateforme → Vue d’ensemble → Prix dynamiques** (`/admin/dynamic-sources`) est le seul où vous
pouvez gérer ensemble toutes les [sources de prix dynamiques](07-tariff-configuration.md#tarifs-dynamiques)
de la plateforme. Les RCP qui utilisent le même produit d’un gestionnaire de réseau partagent la même série
de prix par quart d’heure. openZEV ne récupère ces prix qu’une fois pour l’ensemble de ces RCP.

![Gestion des sources de prix dynamiques](../screenshots/17b-admin-dynamic-sources.png)

Dans la liste vide, cliquez sur **Nouvelle source** pour ajouter la première source. Le bouton apparaît ensuite
au-dessus du tableau. En cas d’échec de la récupération des prix, le nombre de sources en échec s’affiche au-dessus de la
liste concernée. Pour chaque source, le tableau indique la version du protocole, la composante ou le produit
facturé, l’état et l’heure de la dernière récupération, le nombre de valeurs enregistrées et l’utilisation de
la source. La colonne **Utilisation sur la plateforme** recense toutes les versions de tarif qui utilisent la
source, y compris comme prix de référence trimestriel. Chaque communauté ne compte qu’une fois, même si
plusieurs versions utilisent la même source. Cliquez sur l’en-tête pour trier le tableau par nombre total
décroissant.

Depuis le détail d’un tarif, **Gérer la source dans l’administration de la plateforme** ouvre cet onglet en
affichant uniquement la source concernée. **Afficher toutes les sources** rétablit la liste complète. Le filtre
est conservé après actualisation de la page. Si la source est introuvable, un message l’explique et le même
bouton permet de revenir à la liste complète. Le nombre d’utilisations inclut toutes les communautés de la
plateforme.

Dans **Voir le journal**, le lien **Voir l’activité de la source** ouvre le journal d’audit de la plateforme.
Le type et l’identifiant de l’objet sont déjà renseignés pour cette source. Ces filtres sont conservés au
rechargement de la page. **Effacer les filtres** les supprime sans modifier les autres paramètres du lien
enregistré. Si l’activité ne se charge pas, cliquez sur **Réessayer**. En cas d’échec de l’actualisation, les
derniers événements chargés restent visibles avec un avertissement.

Le menu de chaque ligne offre :

- **Voir les prix** — consultez l’historique des prix récupérés. Vous y trouverez un graphique pour la plage de
  dates choisie, un tableau des intervalles, les prix minimum, maximum et moyen, le nombre de prix négatifs et
  les éventuelles lacunes.
- **Voir le journal** — consultez les événements d’audit propres à cette source (résultats des récupérations,
  modifications et suppressions).
- **Récupérer maintenant** / **Récupérer l’historique disponible** — mettez en file d’attente une actualisation immédiate ou la
  récupération de tout l’historique encore disponible auprès de la source. La deuxième action apparaît
  uniquement si la source accepte les requêtes sur une plage de dates.
- **Revérifier les capacités** — interrogez à nouveau la source pour qu’openZEV adapte ses requêtes, notamment
  pour l’historique et les plages de dates. L’URL, la version du protocole et la composante facturée restent
  inchangées. Si la source était vide lors de sa création, openZEV a pu conclure à tort qu’elle ne proposait
  aucun historique. Utilisez alors cette action si **Récupérer l’historique disponible** manque.
- **Modifier** — changez le libellé de la source. Pour modifier le point de terminaison, la version du
  protocole ou la composante ou le produit facturé, créez une nouvelle source. Vous éviterez de mélanger deux
  séries de prix sous le même libellé.
- **Supprimer les prix récupérés** — effacez les prix enregistrés tout en conservant la source. Les prix seront
  rechargés lors de la prochaine récupération planifiée. Cette action permet de corriger une erreur de
  configuration du produit ou du point de terminaison.
- **Supprimer la source** — supprimez définitivement la source. Tant qu’un tarif l’utilise, cette action reste
  désactivée et une mention en indique la raison.

Pour chacune des deux suppressions, vous devez saisir le libellé de la source avant de confirmer. Cette
précaution vous oblige à vérifier la ligne concernée et évite de supprimer la mauvaise source. Aucun champ de
justification supplémentaire n’est prévu. Les deux actions sont bloquées pendant la récupération des prix de
cette source. Vous ne pouvez pas non plus effacer les prix si une facture non annulée repose sur un tarif lié à
cette source. Ces prix servent de justificatifs pour la facture.



## Paramètres

**Plateforme → Paramètres** regroupe les formats régionaux, les fonctions à activer, les fournisseurs OAuth et
les taux de TVA.

Les sauvegardes sont configurées dans **Plateforme → Paramètres → Sauvegarde** ; voir
[Sauvegardes](18-backups.md).

### Paramètres régionaux

Configurez les paramètres régionaux d’affichage sous **Plateforme → Paramètres → Paramètres régionaux**.

![Paramètres régionaux](../screenshots/12-admin-regional-settings.png)

- **Format de date court** — Affichage compact de la date (par ex. `DD.MM.YYYY`)
- **Format de date long** — Date au format long (par exemple 5 janvier 2026 pour `D MMMM YYYY`)
- **Format date et heure** — Affichage combiné de la date et de l’heure

> **Remarque :** L’ancienne adresse `/admin/settings/regional` redirige ici.

### Fonctionnalités

Vous pouvez activer ou désactiver certaines fonctions sous **Plateforme → Paramètres → Fonctionnalités**. Voir
[Activation des fonctions](#activation-des-fonctions).

### OAuth

Configurez les fournisseurs OAuth externes sous **Plateforme → Paramètres → OAuth**.

- **Slug du fournisseur** — identifiant du fournisseur, par exemple `github`.
- **Nom d’affichage** — nom qui apparaît sur la page de connexion.
- **ID client / Secret client** — identifiants fournis par le fournisseur. Saisissez le secret lors de la
  création du fournisseur. Il ne sera plus affiché après l’enregistrement. Pour conserver le secret lors d’une
  modification, laissez ce champ vide.
- **URL d’autorisation**, **URL d’obtention du jeton** et **URL userinfo** — adresses des services du fournisseur.
- **URL de redirection** — adresse de rappel enregistrée auprès du fournisseur, par exemple
  `https://app.example.com/api/v1/auth/oauth/callback/github/`. Le chemin doit respecter le format
  `/api/v1/auth/oauth/callback/<slug>/`. Le navigateur n’envoie le cookie de liaison que pour les chemins
  commençant par `/api/v1/auth/oauth/callback/`. Si un proxy inverse réécrit ce préfixe, le cookie n’est pas
  transmis et la connexion échoue avec l’erreur `invalid_state`.
- **Portée** — portées OIDC séparées par des espaces (par défaut `openid email profile`).
- **Activé** — permet d’activer ou de désactiver le fournisseur.

Par défaut, pour créer un compte ou associer un compte existant d’après son adresse e-mail, openZEV exige que
le fournisseur renvoie `email_verified: true`. L’option **Accepter les réponses sans champ email_verified**
permet de créer un compte si un fournisseur de confiance vérifie que l’adresse appartient bien à
l’utilisateur mais omet cette information. **Laissez l’option désactivée tant que vous n’avez pas vérifié
cette garantie.** La valeur explicite `email_verified: false` est toujours refusée. Cette option ne permet jamais
d’associer un compte existant sur la seule base de son adresse e-mail. Les utilisateurs peuvent d’abord
s’inscrire ou se connecter par e-mail, puis associer le fournisseur depuis leur compte.

Utilisez les URL HTTPS finales pour le jeton et les informations utilisateur. openZEV refuse les redirections,
vérifie chaque adresse pour chaque point de terminaison et se connecte directement à une adresse vérifiée. Il
vérifie le certificat TLS par rapport au nom d’hôte du fournisseur. La production nécessite des adresses
publiques par défaut.

**Avant une mise à jour**, vérifiez les URL HTTPS finales du fournisseur, les garanties de vérification de
l’adresse e-mail et l’option de confiance. Assurez-vous aussi qu’un administrateur dispose d’un autre moyen de
connexion fonctionnel. Si le fournisseur omet l’indication de vérification, la création de nouveaux comptes
peut être bloquée. Les comptes déjà liés n’ont pas à satisfaire cette condition, mais la connexion nécessite
toujours des services accessibles et autorisés. Les adresses privées, les URL HTTP et les redirections peuvent
donc empêcher la connexion.

Pour autoriser un fournisseur privé de confiance avec Compose, définissez `OAUTH_ALLOW_PRIVATE_HOSTS=True` dans
le fichier `.env` de la version publiée (`backend/.env` pour une compilation à partir des sources). Avec Helm,
utilisez `backend.extraEnv.OAUTH_ALLOW_PRIVATE_HOSTS: "True"`. Ce réglage s’applique à tous les fournisseurs.
En production, HTTPS reste obligatoire.

Vérifiez les
[paramètres de proxy pour les connexions sortantes](01-getting-started.md#proxys-pour-les-connexions-sortantes)
vers les hôtes des services de délivrance des jetons et d’information sur l’utilisateur, y compris ceux des fournisseurs privés.

> **Remarque :** Les anciennes adresses `/admin/features`, `/admin/oauth` et `/admin/settings/vat` redirigent vers l’onglet correspondant sur la page Paramètres.

### Sécurité

Sous **Plateforme → Paramètres → Sécurité**, indiquez si l’authentification à deux facteurs est obligatoire
pour tous les comptes et fixez le délai accordé pour l’activer. Voir
[Imposer le deuxième facteur à tous les comptes (administrateurs)](11-roles-and-permissions.md#imposer-le-deuxième-facteur-à-tous-les-comptes-administrateurs).

Si la politique ne peut pas être chargée à l’ouverture de la page, les commandes restent désactivées. Cliquez
sur **Réessayer** dans le message d’erreur pour relancer le chargement sans actualiser toute la page.

### Confidentialité

L’annexe B du [contrat de participation](03-participant-management.md#contrat-de-participation) standard traite
de la participation, du comptage et de la facturation. Sous **Plateforme → Paramètres → Confidentialité**,
expliquez comment le portail traite les données pour la connexion, les journaux de sécurité et les services
externes utilisés. Veillez à la cohérence des deux textes. La modification de l’avis public ne change rien au
contrat.

Précisez qui est responsable du traitement, comment contacter cette personne, à quelles fins vous traitez les
données et qui les reçoit. L’avis est public. N’y faites figurer ni renseignements sur les comptes ni
identifiants de connexion.

Si vous exploitez la plateforme en Suisse, vous pouvez écrire « Cette plateforme est exploitée en Suisse » (en
allemand, « Diese Plattform wird in der Schweiz betrieben »). Vérifiez séparément chaque service externe. Si
vous transmettez des données personnelles à l’étranger, indiquez les pays de destination ainsi que les
garanties ou les exceptions applicables.

Entrez jusqu’à 4 000 caractères de texte brut par langue et choisissez **Enregistrer**. Les invitations
utilisent la langue du lecteur et les factures utilisent la langue de la facture. Si une traduction est
manquante, openZEV essaie l’anglais, l’allemand, le français, puis l’italien. Si tous les champs sont vides,
les lecteurs voient que l’opérateur n’a pas encore publié d’avis. Passez en revue chaque traduction via **Avis
de confidentialité** dans le pied de page de l’écran de connexion ou le menu du compte.

Sous **Tuiles de la carte des bâtiments**, indiquez un modèle d’URL HTTPS tel que
`https://tiles.example.org/{z}/{x}/{y}.png` et la mention de la source exigée par le fournisseur. Le
sous-domaine `{s}.` et le suffixe `{r}` sont facultatifs. Les personnes qui consultent la carte peuvent voir
l’URL. N’y insérez aucune clé secrète. Le fournisseur voit leur adresse IP et la zone consultée. Choisissez un
fournisseur qui accepte une mention en texte brut sur la carte à côté de celle d’OpenStreetMap. Les liens et
logos personnalisés ne sont pas pris en charge.

Pour restaurer la valeur par défaut, choisissez **Utiliser OpenStreetMap** pour effacer les deux champs, puis
**Enregistrer**. Les cartes ouvertes récupèrent les modifications lors de la prochaine mise à jour des
paramètres. Rechargez la page des participants pour actualiser immédiatement.

Activez la [carte des participants](03-participant-management.md#carte) sous **Fonctionnalités**. La recherche
automatique transmet la rue, le numéro postal et la localité du bâtiment à OpenStreetMap Nominatim, quel que
soit le fournisseur de tuiles. **Localiser depuis l’adresse** transmet les mêmes données, même si la carte est
désactivée. Pour éviter cette requête, saisissez les coordonnées manuellement. N’incluez aucune donnée
personnelle ou confidentielle dans les
[requêtes au service public Nominatim](https://operations.osmfoundation.org/policies/nominatim/).

### TVA

Configurez les taux sous **Plateforme → Paramètres → TVA**. La section [Paramètres de TVA](#paramètres-de-tva) explique comment définir les périodes de validité et quel taux s’applique à une facture.

## Journaux d’audit

Le journal d’audit consigne les opérations privilégiées, les actions qui influent sur la facturation et les
opérations destructrices dans l’ensemble de la plateforme. Les entrées s’ajoutent au fil du temps sans
réécriture de l’historique.

- **Plateforme → Vue d’ensemble → Journaux d’audit** (`/admin/audit`) — Les administrateurs peuvent consulter
  **tous les événements** de la plateforme.
- **Configuration → Paramètres → Journal d’audit** (`/zev-settings/audit`) — Les administrateurs, les
  gestionnaires et les utilisateurs en lecture seule voient les événements du RCP sélectionné au-dessus du
  titre de la page. Les gestionnaires et les utilisateurs en lecture seule ne voient ni les événements propres
  à la plateforme ni ceux des communautés auxquelles ils n’ont pas accès. La barre d’outils permet de rechercher
  des événements et de les filtrer par catégorie, acteur, **Statut** et plage de dates. L’ancienne adresse
  `/audit-logs` redirige ici.

Sous **Plateforme → Vue d’ensemble → Journaux d’audit**, vous pouvez aussi choisir une communauté (RCP) et
déplier les **Filtres techniques** sous la barre d’outils pour filtrer par **Code d’action**, **Type d’objet**
et **ID de l’objet**. La recherche porte sur le résumé, l’objet et le type d’action. Elle accepte 50
caractères au maximum et ne distingue pas les majuscules des minuscules. Pour appliquer un filtre de texte,
appuyez sur **Entrée** ou quittez le champ.

Dans **Configuration → Paramètres → Journal d’audit**, la recherche s’efface si vous changez de communauté.
Dans le journal de la plateforme, elle est conservée lorsque vous filtrez par communauté. **Effacer les
filtres** supprime également le texte en cours de saisie. Les événements sont en lecture seule. Si vous
atteignez la [limite de fréquence des requêtes](16-api-keys.md#limites-de-fréquence), attendez le délai indiqué
avant de réessayer.

Cliquez sur le résumé d’un événement ou sélectionnez-le au clavier et appuyez sur **Entrée** ou **Espace**. Un
volet affiche l’heure, le statut, la catégorie, l’action, l’auteur, l’objet, les identifiants de la requête et
de l’événement, le motif, les champs modifiés et les métadonnées. Sur un grand écran, les colonnes qui
permettent d’identifier chaque événement restent visibles à côté du volet. Cliquez sur une autre ligne pour en
afficher les détails dans le même volet. Sur un écran étroit, le volet remplace le journal. Fermez-le avec
**×** ou **Échap** pour revenir à la liste.

Pour consulter rapidement l’activité d’un compte, ouvrez **Plateforme → Comptes → Utilisateurs** et cliquez
sur **Voir l’activité** sur la ligne du compte. Le journal affiche alors uniquement ses actions.

Filtrez par compte et par **Code d’action** (`auth.login`) pour retrouver les connexions réussies. Les métadonnées
indiquent la méthode et l’éventuel deuxième facteur. La vérification de l’adresse e-mail, les retours OAuth et
les connexions par lien font l’objet d’événements distincts. Pour les anciennes connexions, il peut n’y avoir
qu’un de ces événements.

Si l’e-mail de confirmation du changement d’adresse n’arrive pas, filtrez le journal par code d’action
`auth.email_change.failed` et par statut **Échec**. Les métadonnées de l’événement indiquent `mail_failed`.
Surveillez ces événements ainsi que les erreurs consignées lors de l’émission, de l’envoi et du nettoyage des
demandes d’inscription. Pour des raisons de confidentialité, la réponse publique de confirmation ne signale pas
les échecs d’envoi. Prévoyez aussi une alerte pour les réponses `503` dues à l’indisponibilité du cache lors de
l’inscription.

### Télécharger un journal d’audit filtré

Les dates **Du** et **Au** délimitent des journées entières, heure suisse, dates comprises. Vous pouvez laisser
l’une ou l’autre de ces dates, voire les deux, en blanc. Appliquez vos filtres et choisissez **Télécharger le
JSON**. Le fichier contient tous les événements correspondants, du plus récent au plus ancien. Depuis le
journal d’une communauté, vous exportez uniquement ses événements. Pour obtenir le même résultat depuis le
journal de la plateforme, sélectionnez le RCP concerné.

Si plus de **5 000 événements** correspondent aux filtres, réduisez la plage de dates ou ajoutez des filtres. Le fichier est toujours complet. Le téléchargement reste désactivé tant que les filtres ne sont pas appliqués ou si aucun événement ne correspond.

Le fichier inclut les identifiants d’événement, de compte et de communauté, les horodatages, les rôles et les
codes. Il omet les noms, les ID d’objet, le texte libre, les détails du réseau, les modifications et les
métadonnées. Traitez les identifiants comme confidentiels. openZEV enregistre chaque exportation non vide
lorsqu’il prépare le fichier.

L’API fournit `GET /api/v1/audit/events/` (liste), `GET /api/v1/audit/events/export/` (téléchargement JSON) et
`GET /api/v1/audit/events/{id}/` (détail). Voir la spécification d’accès
[2026-05-audit-log-and-operational-traceability.md](../../specs/2026-05-audit-log-and-operational-traceability.md)
pour le modèle de données et les règles de masquage des données.

### Durée de conservation des adresses IP

Chaque événement enregistre l’adresse IP et le navigateur (agent utilisateur) à l’origine de la requête.
Une tâche quotidienne efface définitivement ces données après le délai de conservation. L’événement reste
enregistré avec son auteur, l’action, l’objet concerné et la date. La même tâche efface les adresses e-mail et
les messages d’erreur des tentatives d’envoi de factures sans modifier leur statut. Pour les
[paiements bancaires importés](09-invoice-management.md#importer-les-paiements-de-la-banque), elle efface le nom
et le message du payeur et conserve la date, le montant et la référence. Elle supprime aussi les
liens de connexion, de vérification et d’invitation utilisés, révoqués ou expirés ainsi que les notifications.

L’exploitant règle chaque durée de conservation par une variable d’environnement. La valeur `0` désactive
l’étape correspondante du nettoyage.

| Variable | Délai en jours |
|---|---|
| `PRIVACY_AUDIT_NETWORK_RETENTION_DAYS` | Délai avant l’effacement de l’adresse IP et de l’agent utilisateur d’un événement d’audit (par défaut 365 jours). |
| `PRIVACY_EMAIL_LOG_RETENTION_DAYS` | Délai avant l’effacement de l’adresse du destinataire et du message d’erreur associés à une tentative d’envoi de facture par e-mail (par défaut 730 jours). |
| `PRIVACY_BANK_PAYER_RETENTION_DAYS` | Délai avant l’effacement du nom et du message du payeur d’un paiement bancaire importé (par défaut 730 jours). |
| `PRIVACY_TOKEN_GRACE_DAYS` | Délai entre la fin de validité d’un lien à usage unique et sa suppression (par défaut 30 jours). |
| `PRIVACY_NOTIFICATION_READ_RETENTION_DAYS` | Délai entre la lecture d’une notification et sa suppression (par défaut 30 jours). |
| `PRIVACY_NOTIFICATION_UNREAD_RETENTION_DAYS` | Délai à compter de la réception d’une notification avant sa suppression si elle reste non lue (par défaut 180 jours). |

Utilisez `manage.py openzev_privacy_sweep --dry-run` pour simuler le nettoyage quotidien. Sans planificateur,
lancez-le vous-même avec `manage.py openzev_privacy_sweep`. **L’effacement est irréversible.** Si l’adresse du
destinataire a été effacée après un échec d’envoi, vous ne pouvez plus relancer cette tentative. Renvoyez la
facture.

## État du système

**Plateforme → Vue d’ensemble → État du système** (`/admin/health`) affiche un instantané en lecture seule de
l’infrastructure de la plateforme :

![État du système](../screenshots/10b-admin-health.png)

- **Base de données** — moteur utilisé (PostgreSQL ou SQLite) et taille de la base. Si le contrôle échoue,
  l’état passe à `degraded`.
- **Celery** — processus de traitement Celery (workers) qui répondent au ping et nombre de messages dans la file d’attente par défaut. Zéro
  indique que la file est vide. Si le nombre manque, la longueur de la file n’a pas pu être déterminée. Si le
  ping échoue, l’état passe à `unknown`.
- **Authentification à deux facteurs** — cette carte indique si `MFA_ENCRYPTION_KEYS` est défini. L’état est
  `unknown` sans clé et `degraded` si une clé est mal formée.
- **E-mail** — mode d’envoi configuré (SMTP, console, mémoire ou autre service personnalisé).
- **Données énergétiques** — cette carte indique si la collecte des
  [données énergétiques des participants](20-energy-data.md) est activée, combien de sources sont configurées
  (sources déconnectées comprises), si la clé de chiffrement est définie et quelles sources n’ont pas été
  synchronisées depuis longtemps. Si l’état est `unknown`, la carte précise si la fonction est désactivée ou si
  le contrôle n’a pas pu être effectué.

Les informations sont relevées à l’ouverture de l’onglet et ne s’actualisent pas automatiquement. La page reste
disponible même si un contrôle échoue.

### Alertes relatives aux tâches critiques

[Activez les alertes par e-mail destinées à l’exploitant](10-email-configuration.md#alertes-destinées-à-lexploitant)
pour les échecs définitifs des sauvegardes, des restaurations, de la facturation, des envois d’e-mails, des
exportations, de l’effacement des données personnelles, des mises à jour des sources de données et de la
[réception SDAT](05-metering-import.md#réception-sdat). Parmi les
[tâches surveillées](https://github.com/splattner/openzev/blob/main/docs/specs/2026-09-observability-logging-and-metrics.md#61-critical-job-alerts)
figurent aussi le nettoyage des fichiers de sauvegarde ou d’exportation et le traitement des flux de prix.
Vous recevez une alerte si ce nettoyage échoue ou si un flux de prix est mal formé. Les opérations ignorées
et les refus d’écraser des prix déjà facturés ne déclenchent pas d’alerte.

Chaque e-mail indique l’heure UTC, le type de tâche, l’identifiant permettant de retrouver la tâche dans les
journaux du worker et une piste de vérification. Il ne contient ni les arguments de la tâche, ni le texte de
l’erreur, ni les données des clients, ni les fichiers. Avant de relancer la facturation, consultez le
[journal d’audit](#journaux-daudit), les brouillons enregistrés, les PDF et l’historique des envois. Le
destinataire a peut-être déjà reçu la facture.

Les workers qui partagent un cache émettent au maximum une alerte par type de tâche toutes les 15 minutes.
Ce délai passe à 24 heures pour les tarifs, les sources de données énergétiques et la collecte des fichiers SDAT.
Si la mise en file échoue, le créneau reste réservé une minute. Une seule tentative d’envoi a lieu par
identifiant et type de tâche en 24 heures. Si le
cache évince une entrée, ces limites peuvent être réinitialisées. Le message peut arriver en retard. openZEV ne renvoie pas les alertes manquées.

**Si aucun e-mail n’arrive**, vérifiez le destinataire, le cache partagé, le courtier de messages et la
configuration SMTP. Dans les journaux du worker, recherchez `Could not queue job failure alert` ou
`Could not deliver job failure alert`. Si seul un processus enfant s’arrête, le processus parent peut signaler
l’arrêt. Si le worker entier s’arrête, l’alerte ne peut être envoyée que plus tard, lors de la détection des
tâches interrompues. Surveillez donc aussi ces services séparément.

## Clés API

Les scripts d’importation et de surveillance utilisent une clé API liée à un compte. Sous **Compte → Jetons
et clés**, chacun peut [nommer ses clés, choisir leur durée de validité et les révoquer](16-api-keys.md).

Sous **Plateforme → Comptes → Jetons et clés** (`/admin/accounts/tokens`), filtrez la liste par utilisateur,
type ou statut et **révoquez** au besoin un jeton ou une clé. Les totaux et les filtres apparaissent dès
qu’il existe un jeton ou une clé. Si la recherche ne donne aucun résultat, choisissez **Effacer les filtres**.
Seul le titulaire du compte peut créer ses jetons et ses clés. Les anciennes adresses de gestion des clés
API redirigent vers cette page.

> **Sécurité.** Une clé ne donne jamais plus de droits que son compte. Certaines opérations lui sont interdites et vous pouvez limiter son usage à la lecture. Protégez vos clés comme vos mots de passe et révoquez sans délai celles qui ne servent plus ou qui ont été divulguées.

## Paramètres de TVA

Les administrateurs configurent les taux de TVA dans **Plateforme → Paramètres → TVA**.

![Paramètres TVA](../screenshots/13-admin-vat-settings.png)

Cliquez sur **Ajouter un taux de TVA** ou sur le crayon. Saisissez le **Taux (%)** et la date **Valable à
partir du**. Cliquez dans un champ de date pour ouvrir le calendrier. Si aucune date de fin n’est prévue,
laissez le champ **Valable jusqu’au (facultatif)** vide.

Le taux de TVA actuel porte la mention **En vigueur aujourd’hui**. Si des taux sont définis mais qu’aucun ne
s’applique aujourd’hui, une note apparaît au-dessus du tableau. Le taux utilisé pour la facturation est celui
en vigueur le dernier jour de la période de facturation.

### Fonctionnement de la TVA

1. Dans les [paramètres du RCP](02-zev-setup.md#configuration-de-la-tva), choisissez le **Traitement de la TVA**
   en tant que gestionnaire. Si vous choisissez *Assujetti à la TVA*, indiquez aussi le **Numéro de TVA**.
2. Un administrateur configure les taux de TVA applicables dans **Plateforme → Paramètres → TVA**.
3. Lorsque les factures sont générées, le système recherche le taux actif à la date de fin de la période de
   facturation.

Si le RCP n’est pas assujetti à la TVA, ses factures ne comportent pas de ligne de TVA distincte. Si aucun taux ne s’applique le dernier jour de la période, openZEV utilise **0 %**, quel que soit le mode choisi.

## Modèles PDF des factures

Sous **Plateforme → Modèles**, la rangée **PDF** (`/admin/templates/pdf`) comporte quatre onglets.
Les administrateurs y gèrent les modèles HTML/CSS utilisés pour générer les PDF.

![Modèles PDF](../screenshots/14-admin-pdf-templates.png)

- Modifiez les modèles PDF dans les onglets consacrés aux factures, aux contrats de participation, aux
  décomptes annuels et aux avoirs.
- Le volet **Champs disponibles** présente les champs utilisables et des exemples de valeurs. En mode source,
  recherchez un champ par son nom ou sa description et cliquez dessus pour l’insérer à l’emplacement du
  curseur. Avec Maj + clic, le curseur reste à sa position initiale. Les balises de boucle insèrent un bloc
  prêt à compléter.
- **Aperçu** génère un PDF avec des données d’exemple selon le même procédé que pour les documents émis. Passez
  en mode source pour voir le code du modèle.
- **Modèle intégré** indique qu’aucune personnalisation n’a été enregistrée pour la plateforme. La mention
  **Personnalisé** indique le contraire. La mention **Modifications non enregistrées** concerne uniquement les
  changements en cours dans l’éditeur.
- **Rétablir le modèle intégré** apparaît si une personnalisation a été enregistrée. Si vous confirmez, openZEV
  la supprime immédiatement et remplace le contenu de l’éditeur, y compris les modifications en cours, par la
  version intégrée du modèle. Si vous annulez, le contenu de l’éditeur reste inchangé.
- Les modifications du modèle s’appliquent aux prochains PDF générés. Les PDF déjà enregistrés restent
  inchangés jusqu’à ce que vous les **régénériez**. Vous pouvez régénérer le PDF d’une seule facture. Les
  administrateurs peuvent aussi régénérer tous les PDF d’une période de facturation.

Sur les écrans étroits, le volet **Champs disponibles** apparaît sous l’éditeur de PDF ou d’e-mail.
L’aperçu PDF est moins haut pour faciliter l’accès au volet.

Affichez l’aperçu PDF à 100 % pour vérifier la mise en page au format A4. La section paiement avec code QR ne
figure pas dans l’aperçu. Pour signaler les coordonnées de paiement incomplètes dans les brouillons, ajoutez
`{% if draft_payment_warning %}{{ tr.draft_payment_warning }}{% endif %}` à vos modèles de facture
personnalisés.

Le PDF de facture par défaut inclut la deuxième ligne d’adresse facultative du destinataire. Pour les modèles
personnalisés, insérez ceci après la première ligne d’adresse, ou réinitialisez le modèle à la valeur par
défaut :

```html
{% if participant.address_line2 %}{{ participant.address_line2 }}<br>{% endif %}
```

Pour les ventes locales et l’injection exclues de la base de calcul de la TVA, conservez le signe du montant
`producer_credit_chf`. Utilisez `pass_through_chf` pour les débours. Affichez le sous-total des prestations si l’un
de ces montants est non nul. Rétablissez le modèle par défaut ou utilisez les lignes suivantes.

```html
<tr>
  {% if producer_credit_chf or pass_through_chf %}
  <td>{{ tr.supplies_subtotal }}</td><td>CHF {{ invoice.vat_base_chf|floatformat:2 }}</td>
  {% else %}
  <td>{{ tr.subtotal }}</td><td>CHF {{ invoice.subtotal_chf|floatformat:2 }}</td>
  {% endif %}
</tr>
{% if invoice.vat_rate > 0 %}
<tr><td>{{ tr.vat }} ({{ vat_rate_percent|floatformat:1 }}%)</td><td>CHF {{ invoice.vat_chf|floatformat:2 }}</td></tr>
{% endif %}
{% if pass_through_chf %}
<tr><td>{{ tr.pass_through }}</td><td>CHF {{ pass_through_chf|floatformat:2 }}</td></tr>
{% endif %}
{% if producer_credit_chf %}
<tr><td>{{ tr.producer_credit }}</td><td>CHF {{ producer_credit_chf|floatformat:2 }}</td></tr>
{% endif %}
```

## Modèles d’e-mails

Sous **Plateforme → Modèles**, les administrateurs gèrent les modèles par défaut de toute la plateforme
dans la rangée **E-mail** (`/admin/templates/email`).

> **Remarque.** Les gestionnaires peuvent aussi personnaliser les modèles d’e-mails de leur communauté sous **Configuration → Paramètres → Documents et e-mails**. Voir [Configurer le RCP](02-zev-setup.md#modèles-de-mails) pour la personnalisation par RCP et [Configuration des e-mails](10-email-configuration.md) pour les paramètres SMTP et le suivi des envois.

### Présentation des modèles

openZEV utilise huit modèles d’e-mails.

| Modèle | Objet |
| --- | --- |
| **Facture** | Envoyé aux participants lors de l’envoi des factures |
| **Invitation** | Envoyé lorsqu’un gestionnaire choisit **Envoyer le lien d’invitation** dans la fiche du participant, avec un lien d’invitation réutilisable |
| **Vérification** | Vérification de l’adresse e-mail lors de l’inscription |
| **Lien de connexion** | Envoyé lorsqu’un participant demande un lien de connexion à partir du code QR figurant sur sa facture (voir [Accès du participant depuis la facture](02-zev-setup.md#accès-du-participant-depuis-la-facture)) |
| **Invitation à une équipe** | Invite un nouveau membre à créer son compte. Utilisez `{team_name}`, `{link_url}` et `{valid_days}`. |
| **Invitation d’accès** | Envoyé lorsqu’une personne reçoit l’accès à une communauté (en tant que gestionnaire ou utilisateur en lecture seule) et n’a pas encore de compte ; son lien, valide pendant 7 jours, active le compte et demande un mot de passe |
| **Avis d’accès** | Envoyé lorsqu’un compte existant reçoit l’accès à une communauté |
| **Envoi de document** | Lorsque le gestionnaire coche **Prévenir aussi les participants par e-mail** lors de la [remise d’un document](09-invoice-management.md#documents-remis), les destinataires reçoivent un lien vers **Mes documents**, sans pièce jointe. |

Par défaut, openZEV utilise la langue de facturation de la communauté pour le lien de connexion, les deux
e-mails d’accès et l’avis de remise d’un document. Pour les invitations à une équipe, il utilise la langue
choisie dans openZEV par l’expéditeur. Si vous personnalisez l’un de ces modèles, votre texte remplace les quatre
versions linguistiques de ce modèle.

L’invitation d’un participant et l’e-mail de vérification à l’inscription sont en français ou en italien si la
personne à l’origine de l’envoi utilise openZEV dans cette langue, sinon en anglais. Si vous personnalisez l’un de
ces modèles, votre texte remplace toutes les traductions. L’éditeur affiche le modèle par défaut en anglais.

Les messages de changement d’adresse e-mail, de réinitialisation du mot de passe et de sécurité du compte
suivent la même règle, selon la langue de la personne qui a effectué l’opération. Vous ne pouvez pas les personnaliser.

Le modèle **Lien de connexion** sert uniquement à transmettre `{link_url}`. Le destinataire
ne reçoit dans ce message aucune copie de vos autres envois. Si votre modèle contient une variable inconnue,
openZEV envoie le texte intégré par défaut afin que le lien reste utilisable.

Les administrateurs peuvent modifier l’objet et le corps par défaut pour chaque modèle. Les gestionnaires
peuvent remplacer l’objet et le corps de l’e-mail de facturation indépendamment pour leur communauté.

### Accéder aux modèles d’e-mails

Ouvrez **Plateforme → Modèles**. La rangée **E-mail** comporte huit onglets, un par modèle.

![Modèles d’e-mails d’administrateur](../screenshots/14b-admin-email-templates.png)

### Modifier un modèle

1. Dans la rangée **E-mail**, sélectionnez l’onglet voulu, par exemple **Facture**.
2. Modifiez les champs **Objet** et **Message**.
3. Cliquez sur **Enregistrer**.

L’éditeur du corps du message utilise une police à chasse fixe pour faciliter la lecture et la modification des
variables.

### Variables des modèles

Dans chaque modèle, utilisez la syntaxe `{variable_name}` pour insérer une variable dans l’objet ou le corps du
message. openZEV la remplace par la valeur correspondante au moment de l’envoi.

Le panneau **Champs disponibles** indique les variables utilisables dans le modèle sélectionné, leur
description traduite, un exemple de valeur et le nombre d’utilisations. Vous pouvez accéder au panneau au
clavier et le faire défiler. Filtrez les variables par nom ou description, puis cliquez sur une variable pour
l’insérer à l’emplacement du curseur dans l’éditeur. Maintenez la touche Maj enfoncée pendant le clic pour
conserver la position initiale du curseur.

#### Variables de l’e-mail de facturation

Voir [Configuration des e-mails → Modèles d’e-mails](10-email-configuration.md#modèles-de-mails) pour les
variables de l’e-mail de facturation.

#### Variables de l’e-mail d’invitation

| Variable | Description |
| --- | --- |
| `{participant_name}` | Nom complet du participant |
| `{inviter_name}` | Nom de la personne qui a ajouté le participant |
| `{zev_name}` | Nom du RCP |
| `{link_url}` | Lien d’invitation réutilisable |
| `{expiry_date}` | Date d’expiration du lien d’invitation, au format prévu |

#### Variables de l’avis de remise d’un document

| Variable | Description |
| --- | --- |
| `{participant_name}` | Nom complet du participant |
| `{zev_name}` | Nom du RCP |
| `{title}` | Titre du document remis |
| `{inbox_url}` | Lien vers la page **Mes documents** du participant |

#### Variables de l’e-mail de vérification

| Variable | Description |
| --- | --- |
| `{verify_url}` | URL du lien de vérification de l’adresse e-mail |

#### Variables de l’e-mail de connexion

| Variable | Description |
| --- | --- |
| `{participant_name}` | Nom complet du participant |
| `{zev_name}` | Nom du RCP |
| `{link_url}` | Lien de connexion à usage unique |
| `{valid_minutes}` | Durée de validité du lien de connexion, en minutes |

Si l’enregistrement échoue, l’éditeur conserve vos modifications et affiche le message de validation du serveur
lorsqu’il est disponible, afin que vous puissiez corriger le modèle et réessayer.

### Indicateur de personnalisation

Chaque éditeur affiche **Modèle intégré** si aucune personnalisation n’a été enregistrée pour la plateforme et
**Personnalisé** dans le cas contraire. La mention **Modifications non enregistrées** signale les changements
en cours. La saisie seule ne modifie pas le modèle enregistré.

### Rétablir le modèle par défaut

Pour les modèles personnalisés, **Rétablir le modèle intégré** apparaît à côté d’**Enregistrer**. La fenêtre de
confirmation indique le nom du modèle. Si vous confirmez, openZEV supprime immédiatement la personnalisation de
la plateforme, abandonne les modifications en cours et charge le texte du modèle intégré. Les modèles d’e-mails
de facturation propres à chaque RCP et les messages déjà envoyés restent inchangés.

Les modèles qui n’ont pas été personnalisés n’affichent pas le bouton de réinitialisation.

## Gestion des factures

Sous **Plateforme → Vue d’ensemble → Factures** (`/admin/invoices`), les administrateurs peuvent consulter
et gérer les factures de **tous les RCP**.

![Gestion des factures](../screenshots/17-admin-invoices.png)

### Vue d’ensemble

Le tableau permet de rechercher et de trier les factures.

| Colonne | Description |
|---|---|
| **Numéro** | Cliquez sur le numéro (par exemple `INV-00001`) pour ouvrir la facture. Le lien de retour vous ramène à l’onglet **Factures** de la plateforme. |
| **RCP** | Le RCP auquel la facture appartient |
| **Participant** | Nom du participant |
| **Période** | Dates de début et de fin de la période facturée |
| **Total (CHF)** | Seul le montant figure dans la cellule, la devise étant indiquée dans l’en-tête. |
| **Statut** | Brouillon, Approuvée, Envoyée, Payée ou Annulée |
| **Actions** | La corbeille apparaît si vous pouvez supprimer la facture. |

### Recherche et filtres

- Utilisez le champ **Rechercher des factures…** au-dessus du tableau pour trouver des factures par numéro, RCP, participant
  ou période.
- Utilisez la liste déroulante **Tous les statuts** pour afficher uniquement les factures dans un seul état.
- Cliquez sur un en-tête pour trier les factures selon cette colonne.

### Supprimer des factures

Les administrateurs peuvent supprimer une facture depuis cette page. Si un paiement a déjà été enregistré ou un avoir émis pour cette facture, la corbeille ne s’affiche pas. Pour corriger la facture, établissez un avoir.

1. Sélectionnez l’icône de corbeille dans la colonne **Actions**.
2. Vérifiez le numéro de facture, la communauté et le participant avant de confirmer la suppression.

> **Attention :** La suppression d’une facture est permanente et ne peut être annulée. La facture et le PDF associé sont supprimés.

## Activation des fonctions

Sous **Plateforme → Paramètres → Fonctionnalités**, vous pouvez activer ou désactiver les fonctions ci-dessous
sans redémarrer openZEV. Une [variable d’environnement](#forcer-un-réglage-par-variable-denvironnement)
a priorité sur le réglage de la plateforme.
Le serveur et l’interface utilisent le même réglage. Si vous désactivez la collecte des données énergétiques
sous **Fonctionnalités**, le fait de définir `INTEGRATION_ENCRYPTION_KEYS` ne la réactive pas.

### Fonctions disponibles

| Nom de la fonction | Par défaut | Objet |
| --- | --- | --- |
| `zev_self_registration_enabled` | `true` | Permet l’inscription autonome (configuration de son propre RCP) depuis la page de connexion |
| `feasibility_calculator_enabled` | `false` | Donne accès au [calculateur de rentabilité](13-feasibility-calculator.md) aux administrateurs, aux gestionnaires et aux personnes disposant d’un accès en lecture seule. |
| `participant_geocoding_enabled` | `false` | Recherche les contours des bâtiments sur OpenStreetMap pour la [carte des participants](03-participant-management.md#carte). Les adresses des bâtiments sont transmises au service public Nominatim. |
| `supplementary_energy_data_enabled` | `true` si `INTEGRATION_ENCRYPTION_KEYS` est défini, sinon `false` | Permet aux participants qui disposent d’une installation photovoltaïque derrière leur compteur de transmettre [leurs données énergétiques](20-energy-data.md) par Solar Manager, par envoi direct ou par fichier. Ces données servent uniquement aux statistiques, jamais à la facturation. Les sources Solar Manager accèdent au service en ligne du fournisseur et nécessitent `INTEGRATION_ENCRYPTION_KEYS`. |
| `price_feed_enabled` | `false` | Permet aux membres de chaque communauté activée de créer des [jetons de flux de prix](23-price-feed.md) en lecture seule, valables pour une communauté. Désactiver cette fonction bloque la création et l’utilisation des jetons. Les jetons existants restent visibles et peuvent être révoqués. |
| `mcp_server_enabled` | `false` | Permet aux assistants IA de lire les données openZEV via le [point de terminaison MCP](19-ai-assistants.md) avec la clé API d’un utilisateur. Les réponses sont transmises au fournisseur du modèle de langage de l’assistant. |

### Détermination de l’état d’une fonction

openZEV retient la première valeur définie dans cet ordre de priorité :

1. Variable d’environnement `FEATURE_<FLAG_NAME_IN_UPPERCASE>`
2. Valeur enregistrée sous **Plateforme → Paramètres → Fonctionnalités**
3. Valeur par défaut définie dans le code (pour `supplementary_energy_data_enabled`, la valeur est `true`
   si `INTEGRATION_ENCRYPTION_KEYS` est défini)
4. À défaut, `false` (fonction désactivée)

Pour `zev_self_registration_enabled`, la clé de variable d’environnement est :

```dotenv
FEATURE_ZEV_SELF_REGISTRATION_ENABLED=true
```

### Gérer les fonctions dans l’interface

Lisez la description de la fonction, puis activez ou désactivez son interrupteur. La modification prend
effet immédiatement, sauf si une variable d’environnement impose déjà une valeur.

### Forcer un réglage par variable d’environnement

Utilisez une variable d’environnement pour imposer un réglage qui prime sur celui de l’interface. Sous
**Fonctionnalités**, le nom de la variable s’affiche et le bouton correspondant est désactivé, car toute modification
dans l’interface serait sans effet.

Exemple :

```dotenv
FEATURE_ZEV_SELF_REGISTRATION_ENABLED=false
```

Après avoir modifié les variables d’environnement, recréez les conteneurs concernés. Pour la configuration
Compose du dépôt, utilisez la commande suivante. Adaptez les noms des services à votre déploiement.

```bash
docker compose up -d --force-recreate backend worker beat
```

### Exemple de désactivation de l’inscription autonome

Si `zev_self_registration_enabled` est désactivé :

- Le panneau **Première visite ?** disparaît de la page de connexion.
- Le bouton et la fenêtre d’inscription ne s’affichent pas.
- `POST /api/v1/auth/register/` est bloqué par le backend (HTTP 403)

L’inscription est donc désactivée dans l’interface et dans l’API.

### Accès à l’API

#### Consulter l’état des fonctions

- `GET /api/v1/auth/feature-flags/`
- Réservé aux administrateurs. Renvoie la liste complète des fonctions utilisée par les paramètres de la plateforme.

#### Consulter publiquement l’état de l’inscription autonome

- `GET /api/v1/auth/registration-enabled/`
- Ce point de terminaison public, utilisé par la page de connexion, renvoie uniquement `{"enabled": bool}`.
  Il ne communique pas la liste des autres fonctions.

#### Modifier l’état d’une fonction

- `PATCH /api/v1/auth/feature-flags/<id>/`
- Réservé aux administrateurs

Exemple de charge utile :

```json
{
  "enabled": false
}
```

### Notes pour les développeurs

Les fonctions sont déclarées dans le code du serveur et synchronisées avec la base de données.

Déclarez une nouvelle fonction dans `backend/accounts/models.py` :

```python
FeatureFlag.register(
    "my_new_feature",
    default=False,
    description="Explain what this feature controls.",
)
```

Vérifiez si la fonction est activée :

```python
if FeatureFlag.is_enabled("my_new_feature"):
    # Code exécuté lorsque la fonction est activée
    ...
```

Les pages d’administration de l’interface lisent la liste complète via `GET /api/v1/auth/feature-flags/` (admin
uniquement). Le code public non authentifié (par exemple, la page de connexion) doit utiliser le point de
terminaison minimal `GET /api/v1/auth/registration-enabled/`.
