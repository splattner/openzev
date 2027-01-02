# Dépannage

## Problèmes généraux

### L’application ne démarre pas

**Problème.** Les services openZEV ne démarrent pas ou s’arrêtent pendant le démarrage.

**Diagnostic :**
```bash
docker compose logs
```

**Causes courantes :**

| Symptôme | Cause | Solution |
| --- | --- | --- |
| Port déjà utilisé | Une autre application utilise le port 8080 (en développement, 5173, 8001, 5432 ou 6379) | Exécutez `lsof -i :8080` et arrêtez le processus concerné ou modifiez la correspondance des ports dans le fichier Compose. |
| L’application redémarre en boucle et les journaux mentionnent `accounts.E0xx` ou `SECRET_KEY` | Un paramètre de production obligatoire manque ou est incorrect dans `.env` (`backend/.env` pour une compilation à partir des sources) | Corrigez le paramètre indiqué. Voir [Mise en production avec Docker Compose](01-getting-started.md#2-configurer-env). |
| Erreur de connexion à la base de données | PostgreSQL ne fonctionne pas | Vérifiez l’état du service `db` avec `docker compose ps`. |
| `permission denied` (autorisation refusée) | Problème d’autorisations de fichier | `docker compose down && docker compose up -d` |

### Impossible d’accéder à l’interface web

**Problème :** http://localhost:8080 ne se charge pas.

**Contrôles :**

1. Le conteneur de l’application est-il en cours d’exécution et son état est-il `healthy` ? Vérifiez avec
   `docker compose ps`. Voir [Redémarrages et état des services](01-getting-started.md#redémarrages-et-état-des-services).
2. Essayez de redémarrer l’application avec `docker compose restart app`.
3. Consultez les journaux avec `docker compose logs app`.
4. Vérifiez si le port 8080 est déjà utilisé avec `lsof -i :8080`.

### Impossible d’accéder à l’API

**Problème.** Les requêtes adressées à l’API échouent ou la connexion ne s’établit pas.

**Diagnostic.** Interrogez un point de terminaison qui lit la base de données sans exiger de connexion.

```bash
curl -i https://your-openzev.example.com/api/v1/auth/privacy-notice/
```

Si le backend et la base de données fonctionnent, la réponse contient le code `200` et une entrée par langue,
par exemple `{"en":"","de":"","fr":"","it":""}`. En production, utilisez l’adresse publique. Une requête à
`localhost` renvoie le code `400` sauf si `localhost` figure dans `ALLOWED_HOSTS`. La pile de démonstration
répond à `http://localhost:8080`, la pile de développement (`docker-compose.dev.yml`) à `http://localhost:8001`.

**Contrôles** pour toute autre réponse :

1. Backend en cours d’exécution ? `docker compose ps`
2. Consultez les journaux avec `docker compose logs app`. Si vous avez compilé l’application à partir des
   sources et utilisez deux conteneurs, remplacez `app` par `backend`.
3. Vérifiez la connexion à la base de données avec `docker compose logs db`.
4. Si le problème persiste, vérifiez le fonctionnement de Valkey, utilisé par Celery.

## Authentification et accès

### Connexion impossible

| Symptôme | Cause probable | Solution |
| --- | --- | --- |
| « Échec de la connexion. Vérifiez votre adresse e-mail et votre mot de passe. » | Adresse e-mail ou mot de passe incorrect | Connectez-vous avec votre adresse e-mail plutôt qu’avec votre nom d’utilisateur. Vérifiez les identifiants des [comptes de démo](01-getting-started.md#comptes-de-démo). Sur une nouvelle instance de production, [créez le premier compte administrateur](01-getting-started.md#créer-le-premier-compte-administrateur). |
| Le participant n’a jamais défini de mot de passe | Le lien d’invitation est resté inutilisé ou a expiré. | Si le compte sert uniquement à participer au RCP, un gestionnaire peut envoyer un nouveau lien d’invitation depuis le menu **⋯** sur la ligne du participant. Si des droits de gestion ou de consultation ont été accordés au participant, utilisez l’invitation reçue pour activer cet accès. |
| Le participant a oublié son mot de passe et son compte sert uniquement à participer au RCP | Le mot de passe actuel est inconnu. | Connectez-vous à l’aide du lien d’invitation ou du lien de connexion de la facture. Effectuez la vérification à deux facteurs si elle est demandée, puis ouvrez **Compte → Sécurité → Réinitialiser le mot de passe** dans les 15 minutes qui suivent. Voir [Récupérer un mot de passe oublié](03-participant-management.md#un-participant-a-oublié-son-mot-de-passe). |
| Le délai de récupération du mot de passe a expiré | Plus de 15 minutes se sont écoulées depuis la connexion par lien. | Reconnectez-vous à l’aide d’un lien destiné aux participants et réessayez. Si votre compte dispose aussi de droits d’accès indépendants, utilisez votre mode de connexion habituel. |
| Le mot de passe a été enregistré, mais les données du compte n’ont pas pu être actualisées | L’actualisation de la page du compte a échoué après l’enregistrement. | Rechargez la page. Si vous devez vous reconnecter, utilisez le nouveau mot de passe. |
| Accès refusé | Vous n’avez pas accès à cette communauté ou votre accès est limité à la lecture. | Demandez à un gestionnaire ou à un administrateur de vous accorder les droits nécessaires sous **Configuration → Paramètres → Personnes et accès**. |
| Impossible de vérifier les codes de votre application d’authentification | Le serveur ne peut pas lire la configuration, souvent après une restauration ou un changement de clé. | Utilisez un code de récupération ou une clé d’accès, ou contactez un administrateur. Voir [Vous n’avez plus accès à votre compte ?](11-roles-and-permissions.md#vous-navez-plus-accès-à-votre-compte-). |
| Déconnexion inattendue sur tous les appareils | Votre mot de passe ou votre adresse e-mail a changé, l’authentification à deux facteurs a été réinitialisée ou quelqu’un a choisi **Déconnecter partout** pour votre compte. | Reconnectez-vous. Si vous ne vous attendiez pas à cette déconnexion, changez votre mot de passe et contactez votre administrateur. |
| « Ce lien ne fonctionne pas » lors du changement d’adresse e-mail | Le lien a déjà été utilisé, il date de plus de 24 heures ou votre adresse ou mot de passe a changé depuis la demande. | Refaites la demande sous **Compte → Profil**. |
| « Ce lien ne fonctionne pas » lors de la réinitialisation du mot de passe | Le lien a déjà été utilisé, il date de plus d’une heure ou votre adresse ou mot de passe a changé depuis la demande. | Sur la page de connexion, choisissez **Mot de passe oublié ?** pour demander un nouveau lien. |
| « La requête a échoué. Veuillez réessayer. » | Un problème de connexion ou de serveur a interrompu la requête. | Vérifiez votre connexion. Si vous avez déjà utilisé le lien reçu par e-mail, revenez à la page de connexion ou demandez un nouveau lien. |
| « Trop de requêtes » (HTTP 429) | Trop de tentatives en peu de temps. | Attendez le délai indiqué ou réessayez plus tard. Pour vous connecter ou confirmer une demande, rouvrez ensuite le lien reçu par e-mail. Si plusieurs personnes sur des réseaux différents atteignent la même limite, demandez à la personne qui exploite la plateforme de [vérifier les paramètres du proxy](#plusieurs-personnes-reçoivent-une-erreur-429). |
| « L’inscription est temporairement indisponible. Réessayez plus tard. » | Le service qui limite les tentatives d’inscription est temporairement indisponible. | Réessayez de vous inscrire plus tard. |

### Mot de passe oublié

Sur la page de connexion, choisissez **Mot de passe oublié ?**, entrez l’adresse e-mail de votre compte et
sélectionnez **Envoyer le lien**. Le lien est à usage unique et expire après une heure. Il fonctionne aussi
si vous avez activé votre compte lors de l’inscription ou à la suite d’une invitation d’accès sans avoir
encore défini de mot de passe.

Définir un nouveau mot de passe vous déconnecte sur chaque appareil. Connectez-vous à nouveau avec le nouveau
mot de passe et votre deuxième facteur habituel, si vous en utilisez un.

La confirmation est la même pour chaque adresse. Si aucun e-mail n’arrive, vérifiez l’adresse saisie et votre
dossier de courrier indésirable. Si vous avez déjà demandé un lien au cours des 15 dernières minutes, utilisez
ce lien ou attendez avant d’en demander un autre. Si vous n’avez pas encore activé le compte, utilisez
l’e-mail de vérification ou d’invitation reçu initialement.

- **Compte réservé à la participation, sans mot de passe.** Demandez à un gestionnaire de vous renvoyer le lien d’invitation
  (**Participants → ⋯ → Envoyer le lien d’invitation**). Il vous permet de vous connecter et de choisir un mot
  de passe. Si votre facture comporte un code QR du participant, vous pouvez aussi demander un lien de
  connexion sur la page qui s’ouvre lorsque vous le scannez.
- **Compte accessible uniquement par un fournisseur externe.** Connectez-vous par l’intermédiaire de ce
  fournisseur.

### Erreurs « Unauthorized » ou « 403 Forbidden »

**Problème :** Vous ne pouvez pas ouvrir une page ou effectuer une action.

**Cause :** Votre accès à cette communauté ne le permet pas (par exemple, vous êtes un utilisateur en lecture
seule).

**Solution :**

1. Demandez à un gestionnaire du RCP ou à un administrateur de vérifier vos accès sous **Configuration →
   Paramètres → Personnes et accès**.
2. Demandez un accès supplémentaire si nécessaire.
3. Si le sélecteur de communauté est disponible, vérifiez que vous avez sélectionné le bon RCP.

### Les autres RCP ne sont pas visibles

**Comportement attendu :** vous ne voyez que les communautés auxquelles vous avez accès ou auxquelles vous
participez.

**Si vous avez besoin d’un accès**, demandez à un gestionnaire du RCP ou à un administrateur de vous
l’accorder.

### Plusieurs personnes reçoivent une erreur 429

Les personnes qui utilisent le même routeur au bureau partagent souvent une adresse IP publique et les mêmes
limites de connexion et d’inscription. Si l’en-tête `Retry-After` est présent, il indique le délai d’attente en
secondes. Si des personnes connectées à des réseaux différents atteignent la limite en même temps, il se peut
qu’openZEV attribue leurs requêtes à l’adresse d’un même proxy.

Si vous administrez la plateforme, comparez les valeurs de `ip_address` pour des événements `auth.login`
récents provenant de différents réseaux dans l’[API du journal d’audit](14-admin-console.md#journaux-daudit).
Une adresse non valide apparaît sous la forme `null`. Vérifiez quelles entrées de `X-Forwarded-For` parviennent
au backend et combien d’entre elles sont considérées comme fiables (`NUM_PROXIES`).

- **Connexions directes** — Conservez la valeur par défaut `0` si les clients peuvent accéder directement au
  backend ou si le proxy n’est pas fiable.
- **Compose en production** — La configuration utilise `NUM_PROXIES=1`. C’est donc l’adresse la plus à droite
  qui est retenue. Le serveur nginx fourni
  remplace l’en-tête par l’adresse de la machine qui lui transmet la requête. Si un proxy TLS est placé en
  amont, c’est donc son adresse qui apparaît. Augmenter la valeur ne permet pas de retrouver une adresse client
  qui a été supprimée.

Pour les déploiements personnalisés, comptez uniquement les adresses de confiance en partant de la droite. Une
valeur positive implique aussi que le backend se fie à `X-Forwarded-Proto`. Avant de modifier cette valeur,
limitez l’accès au backend aux proxys de confiance et suivez le
[guide de configuration des proxys](../../../charts/openzev/README.md#reverse-proxies-and-num_proxies).
Conservez les limites de fréquence des requêtes.

## Importation et mesures

### Erreur « Metering point not found » à l’importation

L’un des identifiants du fichier ne correspond à aucun point de mesure dans openZEV. Voir
[Importation des données de mesure → Résoudre les erreurs d’importation](05-metering-import.md#résoudre-les-erreurs-dimportation).

### Relevés importés mais non facturés

L’importation ne vérifie pas les dates des affectations. Si un point de mesure n’était affecté à personne le
jour du relevé, openZEV enregistre la valeur mais ne la facture à personne. Sous **Mesures → Qualité des
données**, un avertissement indique le nombre de relevés et de jours sans affectation ainsi que la mention
**non facturés**. Corrigez les
[dates de validité de l’affectation](04-metering-points.md#périodes-de-validité-des-affectations), puis
régénérez les brouillons de facture concernés.

### Le transfert d’une archive échoue

Si le fichier est trop volumineux, choisissez une archive plus petite. En cas d’échec de la requête, vérifiez
votre connexion et relancez l’aperçu. Si vous aviez déjà lancé l’importation, consultez la liste des RCP avant
de réessayer.

### Importation bloquée ou délai dépassé

**Problème.** Le transfert des fichiers volumineux se bloque.

**Causes possibles**

- Fichier trop grand (la limite est de 50 Mio par fichier)
- Dépassement du délai de connexion
- Lenteur du traitement sur le serveur

**Marche à suivre**

1. Répartissez les relevés dans un fichier par mois.
2. Vérifiez la stabilité de votre connexion Internet.
3. Si vous utilisez la version publiée, remplacez `backend` par `app` dans les deux commandes suivantes.
   Consultez les journaux du backend avec `docker compose logs backend`.
4. Redémarrez le service avec `docker compose restart backend`.

### De nombreux relevés manquent dans Qualité des données

Si les relevés manquent pour de nombreux compteurs, recherchez la cause des lacunes avant de relancer
l’importation. Voir [Analyse des données de mesure](06-metering-analysis.md).

## Facturation et factures

### Impossible de générer les factures

**Problème.** L’action de génération n’apparaît pas ou renvoie une erreur.

**Points à vérifier**

1. Sous **Mesures → Graphiques**, assurez-vous que les relevés ont bien été importés.
2. Sous **Tarifs**, vérifiez la configuration des tarifs.
3. Sous **Participants**, vérifiez que les participants sont actifs.
4. Sous **Mesures → Qualité des données**, recherchez les lacunes éventuelles.
5. Vérifiez si la ligne signale qu’une facture existante couvre tout ou partie de la période. Même une facture
   établie selon l’ancienne fréquence de facturation bloque alors la génération. Suivez le lien pour ouvrir
   la facture concernée.

### Le total des factures semble incorrect

**Marche à suivre**

1. Consultez le chapitre [Répartition de l’énergie et facturation](08-billing-allocation-explained.md) pour
   comprendre le calcul.
2. Sous **Tarifs**, vérifiez les prix appliqués.
3. Recherchez d’éventuelles lacunes dans les relevés sous **Qualité des données**.
4. Refaites le calcul à la main pour une ligne de la facture.

    - Énergie (kWh) × prix (CHF/kWh) = montant de la ligne (CHF).
    - Comparez le résultat au montant facturé.

**Si l’écart persiste**

- Indiquez le **numéro de facture et la période de facturation** au service d’assistance ou à la personne
  chargée du développement.
- Fournissez les relevés bruts des compteurs et la configuration tarifaire de cette période.

### Impossible d’envoyer une facture par e-mail

Vérifiez le destinataire et le message d’erreur dans
l’[historique des e-mails](09-invoice-management.md#historique-des-e-mails). Suivez les
[instructions en cas d’échec de l’envoi](10-email-configuration.md#échec-de-lenvoi-ou-e-mail-non-reçu) pour
réessayer, corriger l’adresse ou remettre vous-même le PDF au participant.

### La facture apparaît mais le participant n’a pas reçu l’e-mail

**Problème.** La facture porte le statut **Envoyée**, mais le participant n’a pas reçu d’e-mail.

**Points à vérifier**

1. Demandez au participant de vérifier son dossier de courrier indésirable.
2. Sous **Participants**, vérifiez son adresse e-mail.
3. Sous **Facturation → E-mails**, consultez le statut de l’envoi.
4. Si le statut est **Échec**, corrigez l’adresse si nécessaire, puis relancez l’envoi.

## Performances

### L’application est lente

**Problème.** Les pages se chargent lentement ou les opérations de création dépassent le délai imparti.

**Marche à suivre**

1. Vérifiez l’espace occupé par la base de données avec
   `docker compose exec db du -sh /var/lib/postgresql/data`.
2. Vérifiez la mémoire utilisée avec `docker stats`.
3. Redémarrez les services avec `docker compose restart`.

### L’affichage des graphiques est lent

**Problème.** Le graphique des données de mesure met du temps à s’afficher.

**Marche à suivre**

1. Réduisez la période à sept jours, par exemple, au lieu d’une année.
2. Affichez les valeurs par jour plutôt que par heure.
3. Sélectionnez un seul point de mesure au lieu du total du RCP.

## Base de données

### La base de données ne démarre pas

```bash
docker compose logs db
```

Erreurs fréquentes

- `permission denied` (autorisation refusée). Vérifiez à qui appartient le volume de la base de données.
  ```bash
  docker compose down
  docker compose up -d  # Redémarrage
  ```
- **Disque plein.** Supprimez les anciennes données devenues inutiles ou augmentez la taille du volume.
- **Données corrompues.** Il peut être nécessaire de
  [restaurer une sauvegarde](18-backups.md#restaurer-une-instance).

### Sauvegarder la base de données

Utilisez les [sauvegardes intégrées](18-backups.md). Elles comprennent la base de données **et** les factures
au format PDF. Vous pouvez les chiffrer et vérifier leur intégrité. Pour restaurer les données sur une
installation neuve ou existante ou pour rétablir les données d’une seule communauté, consultez
[Restaurer une instance](18-backups.md#restaurer-une-instance) et
[Restaurer une communauté](18-backups.md#restaurer-une-communauté).

Si la page indique que **les sauvegardes ont pris du retard**, vérifiez dans l’ordre le fonctionnement du
**worker** Celery (Vue d’ensemble → État du système), celui du **planificateur (beat)**, puis le résultat de la
dernière exécution. En cas d’échec, la ligne correspondante en indique la cause. Vérifiez ensuite si la
destination est accessible (**Tester**). Si une sauvegarde ou une restauration échoue avec le message *le
fichier de sauvegarde n’est plus disponible*, le worker et le processus web n’accèdent pas au même répertoire
local. Utilisez un volume partagé ou une destination S3. Voir
[Planifier et conserver les sauvegardes](18-backups.md#planifier-et-conserver-les-sauvegardes).

### Transférer la base de données et les fichiers multimédias d’un projet Compose vers de nouveaux volumes

Cette procédure permet de transférer une installation d’un projet Compose à un autre sur le même hôte Docker.
Une sauvegarde SQL seule ne contient pas les PDF des factures. Si vous avez effectué la sauvegarde dans
openZEV, suivez la procédure de [restauration d’une instance](18-backups.md#restaurer-une-instance).

Ces commandes supposent que vous utilisez les noms par défaut pour la base de données, l’utilisateur et les volumes.
Exécutez-les dans une seule session du terminal. **Arrêtez-vous à la première erreur.** Gardez à disposition le
fichier Compose d’origine, l’environnement, la version de PostgreSQL et le chemin de montage. Transférez les
secrets de l’application et les clés de chiffrement d’origine dans la nouvelle configuration.

#### 1. Vérifier la source et arrêter les écritures

Dans le répertoire du projet d’origine, sélectionnez le fichier que vous avez utilisé pour l’exécuter.
Remplacez les noms de projet donnés en exemple par les vôtres. Vérifiez d’abord `docker compose ls -a` et `docker volume ls`. Les
volumes sources doivent exister et le nouveau nom du projet et les deux volumes cibles doivent être inutilisés.

```bash
old=openzev
new=openzev-migrated
export COMPOSE_FILE=docker-compose.yml
docker compose ls -a
docker volume ls
docker volume inspect "${old}_postgres_data" "${old}_backend_media"
docker compose -p "$old" ps -a
```

Bloquez le trafic entrant et arrêtez les processus externes qui écrivent des données. Arrêtez les services,
puis relancez uniquement la base de données d’origine. Attendez que `pg_isready` indique qu’elle accepte les
connexions.

```bash
docker compose -p "$old" stop
docker compose -p "$old" start db
docker compose -p "$old" exec -T db pg_isready -h 127.0.0.1 -U openzev
```

#### 2. Sauvegarder les deux volumes

Avant d’exporter la base de données, vérifiez que les noms des communautés correspondent à ceux attendus.
Conservez le fichier SQL et l’archive des médias ensemble dans un répertoire privé, en dehors des volumes.

```bash
docker compose -p "$old" exec -T db psql -U openzev -c 'SELECT name FROM zev_zev ORDER BY name'
umask 077
backup=$(mktemp -d "$HOME/openzev-move.XXXXXXXX")
docker compose -p "$old" exec -T db pg_dump -U openzev openzev > "$backup/database.sql"
docker run --rm -v "${old}_backend_media:/media:ro" postgres:19-alpine \
  tar -C /media -cf - . > "$backup/media.tar"
ls -lh "$backup"
docker compose -p "$old" stop db
```

#### 3. Restaurer dans le nouveau projet

Placez-vous dans le répertoire de la nouvelle configuration et affectez à `COMPOSE_FILE` le nom du fichier
correspondant. Démarrez uniquement la base de données. Avant de lancer les workers, créez le volume des médias
avec les étiquettes du projet pour que Compose puisse le réutiliser.

```bash
export COMPOSE_FILE=docker-compose.yml
docker compose -p "$new" up -d db
docker volume create --label "com.docker.compose.project=$new" \
  --label com.docker.compose.volume=backend_media "${new}_backend_media"
docker volume inspect "${new}_postgres_data" "${new}_backend_media"
docker compose -p "$new" exec -T db pg_isready -h 127.0.0.1 -U openzev
```

Attendez que la base de données accepte les connexions. Vérifiez que les volumes appartiennent au nouveau
projet, que la base de données n’a pas de tables et que le volume des médias est vide.

```bash
docker compose -p "$new" exec -T db psql -U openzev -c '\dt'
docker run --rm -v "${new}_backend_media:/media:ro" postgres:19-alpine ls -A /media
```

Si la base ou le volume contient déjà des données, arrêtez-vous et choisissez un autre nom de projet. Sinon,
restaurez les deux sauvegardes et comparez la liste des communautés à celle du projet d’origine.

```bash
docker compose -p "$new" exec -T db psql -X -v ON_ERROR_STOP=1 -U openzev openzev < "$backup/database.sql"
docker run --rm -i -v "${new}_backend_media:/media" postgres:19-alpine \
  tar -C /media -xf - < "$backup/media.tar"
docker compose -p "$new" exec -T db psql -U openzev -c 'SELECT name FROM zev_zev ORDER BY name'
```

#### 4. Vérifier l’application restaurée

Démarrez la nouvelle pile avec `docker compose -p "$new" up -d`. Connectez-vous, vérifiez les factures récentes et ouvrez plusieurs PDF avant de rétablir le trafic entrant. Continuez à utiliser le nouveau nom du projet pour les futures commandes Compose. Conservez les anciens volumes jusqu’à ce que la migration soit vérifiée. Si les vérifications échouent, arrêtez le nouveau projet et redémarrez l’original avec son fichier d’origine, son nom de projet et son environnement.

## E-mails et tâches asynchrones

### L’e-mail ne part pas

Les factures affichent **En attente**, **Échec** ou **Remise incertaine**. Voir
[Configuration des e-mails → Résoudre les problèmes d’envoi](10-email-configuration.md#résoudre-les-problèmes-denvoi).
Une cause fréquente est l’arrêt du worker Celery. Consultez ses journaux avec `docker compose logs worker`.

### Les tâches en arrière-plan sont bloquées

**Problème :** L’importation ou la génération de factures ne se termine jamais.

Si le worker s’arrête brutalement en cours de traitement, souvent par manque de mémoire sur le serveur, openZEV
le détecte et signale les tâches interrompues. Comptez environ une demi-heure pour les tâches déjà commencées
et au moins quatre heures pour les tâches en attente. Aucune tâche n’est relancée automatiquement.

| Vous voyez | Faites ceci |
| --- | --- |
| **Échec du PDF** sur une facture | Ouvrez la facture et choisissez **Générer le PDF**, ou choisissez **Régénérer tous les PDF** pour la période. |
| **Échec du PDF** sur un avoir | Choisissez **Générer le PDF** à côté de l’avoir sur la page de la facture. |
| Notification que la génération des factures a échoué | Ouvrez la période et générez à nouveau les factures manquantes |
| E-mail **Échec**, *Interrompu avant l’envoi* | Sous **Facturation → E-mails**, choisissez **Renvoyer** dans l’historique. |
| E-mail avec la mention **Remise incertaine** | [Demandez au destinataire s’il l’a reçu avant de le renvoyer](10-email-configuration.md#remise-incertaine). |

Ce contrôle nécessite que le planificateur (beat) fonctionne.

**Si rien ne change :**

1. Redémarrez le service worker : `docker compose restart worker`
2. Vérifiez Valkey : `docker compose logs valkey`
3. Vérifiez le statut du worker et du planificateur sous **Plateforme → Vue d’ensemble → État du système**

## Obtenir de l’aide

### Journaux

Les journaux vous aident à déterminer la cause de la plupart des problèmes. Dans la version publiée,
le service `app` regroupe les services `backend` et `frontend` des exemples ci-dessous.

```bash
# Tous les services
docker compose logs

# Un service précis
docker compose logs backend
docker compose logs frontend
docker compose logs worker
docker compose logs db

# Avec horodatages
docker compose logs -t

# Suivre en direct
docker compose logs -f backend
```

### Exporter les journaux pour l’assistance

```bash
docker compose logs > openzev_logs.txt
```

Avant de partager le fichier, supprimez les identifiants de connexion, les données personnelles de facturation
et les liens privés. Toute personne disposant d’un
[lien d’accès à la facture d’un participant](02-zev-setup.md#accès-du-participant-depuis-la-facture) valide
peut ouvrir cette facture sans se connecter. Si un lien a été divulgué,
[révoquez-le](09-invoice-management.md#révoquer-un-lien) sur la facture concernée.

### Informations système

Lorsque vous signalez un problème, précisez les éléments suivants.

- Version Docker : `docker --version`
- Version de Docker Compose : `docker compose --version`
- Système d’exploitation (Linux, macOS ou Windows)
- Nombre de participants, de factures et de points de mesure
- Le problème survient-il systématiquement, par intermittence ou après une importation ?

## Étapes suivantes

- Consultez le chapitre correspondant à votre problème, par exemple
  [Importation des données de mesure](05-metering-import.md).
- Pour les problèmes de messagerie, consultez [Configuration des e-mails](10-email-configuration.md).
- Consultez les [tickets GitHub](https://github.com/splattner/openzev/issues) pour savoir si le problème
  a déjà été signalé. Sinon, ouvrez un ticket.
