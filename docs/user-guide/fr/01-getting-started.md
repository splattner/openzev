# Premiers pas avec openZEV

![Vue d’ensemble du gestionnaire](../screenshots/02-dashboard.png)

Si openZEV est déjà installé, [connectez-vous](#1-se-connecter) ou consultez les
[rôles et autorisations](11-roles-and-permissions.md). Pour découvrir l’application, essayez les
[comptes de démo](#comptes-de-démo).

## Choisir le type d’installation

| Votre objectif | Fichier ou outil à utiliser | Section |
|---|---|---|
| Essayer openZEV avec des données fictives | `scripts/start-demo-environment.sh` | [Démo et développement en local](#démo-et-développement-en-local) |
| Travailler sur le code | `docker-compose.dev.yml` | [Démo et développement en local](#démo-et-développement-en-local) |
| Exploiter une communauté sur un serveur | `docker-compose.yml` de la version publiée | [Mise en production avec Docker Compose](#mise-en-production-avec-docker-compose) |
| Installer openZEV sur un NAS Synology | `docker-compose.yml` de la version publiée dans Container Manager | [NAS Synology](#nas-synology-container-manager) |
| Construire les images de production à partir des sources | `docker-compose.yml` ou `docker-compose.fullstack.yml` | [Compilation à partir du code source](#compilation-à-partir-du-code-source) |
| Déployer sur Kubernetes | Chart Helm `charts/openzev` | [Mise en production sur Kubernetes (Helm)](#mise-en-production-sur-kubernetes-helm) |

Au premier démarrage, une instance de production ne contient ni compte ni communauté. Après l’installation,
[créez le premier compte administrateur](#créer-le-premier-compte-administrateur).

## Prérequis

- **Docker Compose** — Docker avec le plugin Compose ou Podman avec `podman compose`. Pour compiler les
  sources, clonez le dépôt avec `git clone https://github.com/splattner/openzev.git`.
- **Kubernetes** — un cluster, `helm`, `kubectl`, une base de données PostgreSQL 14 ou ultérieure et une instance
  Valkey (ou Redis), toutes deux accessibles depuis le cluster.
- Pour une instance publique, prévoyez un nom de domaine, une terminaison TLS (proxy inverse ou Ingress avec
  certificat) et un compte SMTP pour les e-mails sortants.
- Dans tous les cas, prévoyez un navigateur récent et des connaissances de base du terminal.

## Démo et développement en local

Depuis la racine du dépôt, lancez la démo et chargez les données d’exemple. Si vous utilisez Podman, faites
précéder la commande de `COMPOSE_CMD="podman compose"`.

```bash
scripts/start-demo-environment.sh
```

Si nécessaire, le script crée `backend/.env` à partir de l’exemple de développement. Il refuse de charger les
données de démo si `DEBUG=False`.

Pour développer avec rechargement automatique, lancez les services suivants.

```bash
cd /path/to/openzev
docker compose -f docker-compose.dev.yml up -d --build
```

Après le démarrage, utilisez les adresses suivantes.

- **Interface web :** http://localhost:8080 (pile de développement : http://localhost:5173)
- **API du serveur :** http://localhost:8080/api/v1/ (pile de développement : http://localhost:8001/api/v1/)
- **Base de données :** `127.0.0.1:5432` (PostgreSQL, pile de développement uniquement)
- **Serveur de messages :** `127.0.0.1:6379` (Valkey, pile de développement uniquement)

Ces deux ports ne sont accessibles que depuis la machine hôte. Pour y accéder depuis une autre machine,
utilisez un tunnel SSH.

Pour arrêter les services de développement :

```bash
docker compose -f docker-compose.dev.yml down
```

**N’utilisez jamais ces deux configurations avec des données réelles.** Toutes deux fonctionnent avec
`DEBUG=True` et les mots de passe de la démo sont publics.

## Mise en production avec Docker Compose

Chaque version fournit un fichier `docker-compose.yml` prêt à l’emploi qui utilise les images publiées
d’openZEV. Vous n’avez rien à compiler sur votre serveur. Sur une seule machine, Compose démarre l’application
(dans le conteneur `app`, nginx sert l’interface et relaie `/api/` vers Django/gunicorn), un worker Celery, un
planificateur Celery Beat, PostgreSQL et Valkey. Seul le port `127.0.0.1:8080` est publié sur l’interface de
bouclage. PostgreSQL et Valkey restent accessibles uniquement depuis le réseau Compose. Les images sont signées
avec cosign et accompagnées d’une nomenclature logicielle (SBOM).

Conservez le cache Valkey partagé fourni par Compose. Les workers du serveur doivent partager les réservations
d’inscription et les limites de fréquence des requêtes. Un cache en mémoire est propre à chaque processus.

### 1. Télécharger les fichiers de la version publiée

Sur la [page des versions](https://github.com/splattner/openzev/releases), choisissez la plus récente et
téléchargez `docker-compose.yml` et `env.production.example` dans un répertoire vide.

```bash
mkdir openzev && cd openzev
VERSION=vX.Y.Z   # étiquette de la version publiée la plus récente
curl -LO https://github.com/splattner/openzev/releases/download/$VERSION/docker-compose.yml
curl -LO https://github.com/splattner/openzev/releases/download/$VERSION/env.production.example
```

Le fichier Compose télécharge l’image de la version avec laquelle il a été publié. Pour utiliser une autre
version sans modifier le fichier Compose, ajoutez `OPENZEV_VERSION=vX.Y.Z` à `.env`.

### 2. Configurer `.env`

```bash
cp env.production.example .env
```

Renseignez chaque paramètre. Les exemples supposent que l’adresse de l’instance est `https://zev.example.ch`.
Par défaut, le port de l’interface est publié uniquement sur l’adresse de bouclage (`127.0.0.1:8080`) pour un
proxy TLS sur le même hôte. L’[étape 4](#4-configurer-laccès-https) décrit aussi la configuration sur un réseau
privé de conteneurs.

| Paramètre | Exemple | Remarques |
|---|---|---|
| `SECRET_KEY` | *(à générer, voir ci-dessous)* | Le backend refuse de démarrer sans cette clé. |
| `DJANGO_ADMIN_ENABLED` | `False` | Désactive la connexion distincte à l’administration Django sous `/admin/`. Pour l’administration courante, utilisez les pages de la plateforme. N’activez l’administration Django que derrière un réseau privé ou une liste d’adresses autorisées dans Ingress ou nginx. |
| `API_DOCS_ENABLED` | `False` | Désactive Swagger UI et ReDoc. **Leur activation présente un risque.** Les deux pages exécutent les dernières versions de scripts provenant d’un CDN public. Ces scripts pourraient agir au nom de toute personne connectée qui ouvre ces pages. |
| `ALLOWED_HOSTS` | `zev.example.ch` | Nom(s) d’hôte, séparés par des virgules, sans schéma ni port |
| `CSRF_TRUSTED_ORIGINS` | `https://zev.example.ch` | Origine publique complète à préciser même si la liste CORS reste vide. |
| `CORS_ALLOWED_ORIGINS` | *(vide)* | Laissez vide : nginx sert l’interface utilisateur et l’API de la même origine |
| `FRONTEND_URL` | `https://zev.example.ch` | Utilisé pour les liens dans les e-mails et pour les redirections |
| `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_USE_TLS`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, `DEFAULT_FROM_EMAIL` | votre compte SMTP | Nécessaire pour les invitations, les réinitialisations de mot de passe et les e-mails de facturation – voir [Configuration des e-mails](10-email-configuration.md) |
| `JOB_FAILURE_ALERT_EMAIL` | *(vide)* | Adresse facultative à laquelle l’exploitant reçoit les [alertes en cas d’échec d’une tâche critique](10-email-configuration.md#alertes-destinées-à-lexploitant). |
| `SDAT_TRANSPORTS` | `{}` | Collecte automatique facultative des fichiers pour la [réception SDAT](05-metering-import.md#réception-sdat). Consultez les [paramètres destinés à l’exploitant](https://github.com/splattner/openzev/blob/main/docs/specs/2026-12-sdat-transport.md#operator-contract). |
| `WEBAUTHN_RP_ID` | `zev.example.ch` | Nom de domaine seul, sans protocole ni port, pour les clés d’accès. Toute modification ultérieure invalide les clés d’accès enregistrées. |
| `WEBAUTHN_ORIGIN` | `https://zev.example.ch` | Origine complète pour les clés d’accès. |
| `MFA_ENCRYPTION_KEYS` | *(à générer, voir ci-dessous)* | Sert au chiffrement des secrets d’authentification à deux facteurs. Sans cette clé, personne ne peut enregistrer d’application d’authentification. |
| `BACKUP_ENCRYPTION_KEYS` | *(à générer, voir ci-dessous)* | Chiffre les archives de sauvegarde. En production, openZEV refuse de créer des sauvegardes sans clé, sauf si vous définissez explicitement `BACKUP_REQUIRE_ENCRYPTION=False` pour autoriser les sauvegardes non chiffrées. Voir [Sauvegardes](18-backups.md). |
| `INTEGRATION_ENCRYPTION_KEYS` | *(facultatif, clé Fernet comme pour `MFA_ENCRYPTION_KEYS`)* | Chiffre les clés API que les participants saisissent pour connecter Solar Manager. Ce paramètre active aussi [Vos données énergétiques](20-energy-data.md). Un administrateur peut désactiver cette fonction. Sans clé, seules les sources par envoi de données ou par fichier fonctionnent. |

**Mise à niveau OAuth.** Pour les nouveaux comptes, openZEV exige `email_verified: true`, sauf si un
administrateur active **Accepter les réponses sans champ email_verified** pour un fournisseur de confiance
qui vérifie l’adresse e-mail mais omet ce champ. Avant de mettre à niveau une installation existante, consultez les
[instructions relatives à OAuth](14-admin-console.md#oauth).

Générez les trois clés avec Python (toute machine avec Python 3 ; le package `cryptography` n’est nécessaire
que pour la deuxième ligne) :

```bash
python3 -c "import secrets; print(secrets.token_urlsafe(50))"                               # SECRET_KEY
python3 -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"  # MFA_ENCRYPTION_KEYS
python3 -c "import base64, os; print(base64.urlsafe_b64encode(os.urandom(32)).decode())"    # BACKUP_ENCRYPTION_KEYS
```

Stockez une copie des trois clés en dehors du serveur. La perte de `MFA_ENCRYPTION_KEYS` rend les applications
d’authentification enregistrées inutilisables, et la perte de `BACKUP_ENCRYPTION_KEYS` rend les sauvegardes
chiffrées illisibles.

Le tableau indique ce que protège chaque clé et les conséquences de sa perte.

| Clé | Protège | En cas de perte |
|---|---|---|
| `BACKUP_ENCRYPTION_KEYS` | Archives de sauvegarde **et identifiants enregistrés pour les destinations** | Les archives chiffrées et les secrets S3 qui dépendent de cette clé deviennent inaccessibles. Conservez les anciennes clés tant qu’une archive ou un secret en dépend. Une nouvelle sauvegarde ne rechiffre pas les identifiants enregistrés. Voir [Sauvegardes](18-backups.md). |
| `INTEGRATION_ENCRYPTION_KEYS` | Clés API Solar Manager des participants | Les connexions concernées affichent *Reconnexion nécessaire*. Chaque participant doit saisir à nouveau sa clé. Les autres fonctions restent disponibles. Conservez les anciennes clés dans la liste pendant la rotation (`manage.py rotate_integration_key`). |
| `MFA_ENCRYPTION_KEYS` | Secrets d’authentification à deux facteurs (TOTP) | Vous avez besoin de cette clé pour rétablir l’accès aux applications d’authentification. L’ouverture des archives de sauvegarde utilise une autre clé. |
| `SECRET_KEY` | Signatures et état de l’authentification | Son remplacement peut invalider sessions et jetons. Les données métier sauvegardées restent déchiffrables. |

Le backend vérifie cette configuration à chaque démarrage. Si une valeur requise est manquante ou pointe
toujours vers un hôte de développement, l’étape de migration de la base de données s’arrête avec une erreur
telle que `accounts.E003` (hôtes), `accounts.E005` (origines fiables) ou `accounts.E006` (backend de
messagerie). Le conteneur `app` continue alors de redémarrer et affiche à nouveau la même erreur. Consultez le journal avec
`docker compose logs app`, corrigez `.env` et exécutez `docker compose up -d`.

#### Proxys pour les connexions sortantes

La connexion par OAuth et le téléchargement des tarifs nécessitent un accès direct. Si `HTTP_PROXY` ou
`HTTPS_PROXY` s’applique à la requête, ou si `ALL_PROXY` est défini, la requête est bloquée sauf si `NO_PROXY`
couvre l’hôte concerné. Le journal indique alors `proxy_required`. Les variables en minuscules ont la priorité.
Si Docker définit `no_proxy`, mettez aussi cette liste à jour.

Si votre politique réseau autorise l’accès direct, ajoutez à la liste `NO_PROXY` de l’application les hôtes des
services de jetons, d’informations utilisateur et de tarifs. Incluez les destinations des redirections lors du
téléchargement des tarifs. Pour les mises à jour planifiées, configurez les mêmes exceptions pour ces hôtes sur le worker.

Utilisez des noms d’hôtes séparés par des virgules. Chaque entrée correspond également aux sous-domaines, donc
`example.org` couvre `login.example.org`. Python ne prend ici en charge ni les plages CIDR ni les noms de
domaine avec caractères génériques tels que `*.example.org`.

#### Journaux de l’application

Recréez les conteneurs de l’API, du worker et du planificateur après toute modification de l’un ou l’autre
des deux paramètres de journalisation.

| Paramètre | Par défaut | Valeurs acceptées |
|---|---|---|
| `LOG_LEVEL` | `INFO` | `DEBUG`, `INFO`, `WARNING`, `ERROR`, `CRITICAL` |
| `LOG_FORMAT` | `json` en production, `plain` avec `DEBUG=True` | `json`, `plain` |

Sur une installation à partir d’une version publiée, exécutez `docker compose logs --no-log-prefix app worker beat`.
Collectez les flux stderr (journaux de l’application) et stdout (accès). Configurez votre collecteur pour lire
des objets JSON imbriqués conformes à Elastic Common Schema, à raison d’un objet par ligne (JSONL). Les commandes
de démarrage peuvent aussi afficher du texte. Conservez le niveau `INFO` pour suivre les requêtes abouties,
la génération de factures et les envois réussis.

Trouvez une facture par `openzev.invoice_id`, puis suivez `http.request.id` dans le worker. Utilisez
`openzev.task_id` pour suivre les nouvelles tentatives. Les identifiants générés par le serveur sont identiques
à ceux du journal d’audit. Les identifiants fournis par le client, y compris les UUID, apparaissent sous la forme
`sha256-` suivie des 32 premiers chiffres hexadécimaux de l’empreinte SHA-256 de l’identifiant d’origine.

Le serveur nginx fourni utilise toujours JSONL. Recherchez les erreurs de proxy dans `nginx.access` et les
transferts incomplets avec `openzev.completed=false`. Les erreurs natives du serveur sont masquées pour
protéger les données des requêtes. Les erreurs de socket et les autres détails des pannes de proxy ne sont donc
pas disponibles. Configurez séparément les proxys externes pour exclure les chemins, les paramètres des
requêtes et les en-têtes. Limitez l’accès aux journaux et leur durée de conservation, car ils peuvent contenir
des identifiants de compte et de communauté. **En production, désactivez l’écriture des e-mails dans la
console.**

#### Métriques Prometheus privées

Les métriques sont désactivées par défaut. **Quiconque peut accéder au port d’écoute peut consulter les totaux
de l’instance pour toutes les communautés.** Réservez l’accès aux collecteurs. N’exposez pas le port sur
l’hôte, via un proxy public ou via un Ingress.

Définissez `METRICS_ENABLED=true` dans le fichier d’environnement et recréez le conteneur web. En
développement, définissez la variable dans le shell utilisé pour le lancement. Sur le réseau privé, configurez
une seule cible de collecte par installation. Utilisez `backend:9100` si le backend et l’interface sont
séparés, ou la configuration ci-dessous si vous utilisez la version publiée. Reportez dans Prometheus toute
modification de `METRICS_PORT` ou `METRICS_PATH` (`/metrics` par défaut).

```yaml
scrape_configs:
  - job_name: openzev
    scrape_interval: 30s
    scrape_timeout: 10s
    static_configs:
      - targets: ["app:9100"]
```

Configurez des alertes pour `up{job="openzev"} == 0` et
`openzev_metrics_collection_success{job="openzev"} == 0`. La première signale les échecs de collecte. La
seconde détecte les mesures manquantes, même en cas de réponse HTTP 200. Pour les échecs d’envoi, utilisez
`openzev_invoice_emails{status="failed"}`. Dès qu’une nouvelle tentative réussit, la facture sort du décompte
des échecs. `status="unknown"` compte les messages dont l’envoi a été interrompu et qui ont pu parvenir à leurs
destinataires. Voir la
[référence des métriques](../../specs/2026-09-observability-logging-and-metrics.md#7-private-prometheus-exporter-phase-2a).

#### Métriques des requêtes, des tâches et du planificateur

Pour inclure les
[métriques de charge de travail](../../specs/2026-09-observability-logging-and-metrics.md#73-workload-metrics-phase-2b),
définissez aussi `METRICS_WORKLOADS_ENABLED=true` et recréez les conteneurs web, worker et beat. Le service web
expose la latence HTTP, le nombre de requêtes et les refus dus à la limitation de fréquence. Ajoutez
`worker:9100` et `beat:9100` aux cibles privées pour suivre les tentatives d’exécution des tâches et l’activité
du planificateur. Collectez les métriques de chaque réplique. Seule la cible web inclut les indicateurs de
l’ensemble de l’instance.

Avec Compose, les compteurs sont stockés en mémoire partagée. Si le stockage est défaillant ou manque de place,
l’exportateur web signale `openzev_metrics_collection_success{collector="workload"} 0`. La collecte échoue pour
les cibles qui n’exposent que les métriques de charge de travail. Vérifiez les droits et la mémoire disponible, augmentez au besoin la mémoire partagée,
puis redémarrez le service concerné. Le redémarrage réinitialise les compteurs de cette réplique.

Calculez le taux pour chaque cible avant d’additionner les taux des différentes répliques. La requête suivante
donne, par vue, le nombre moyen d’erreurs serveur par seconde sur les cinq dernières minutes :

```promql
sum by (view) (rate(openzev_http_request_duration_seconds_count{status=~"5.."}[5m]))
```

Surveillez la disponibilité des cibles et alertez lorsque
`time() - openzev_celery_beat_last_tick_timestamp_seconds > 60` ou
`absent(openzev_celery_beat_last_tick_timestamp_seconds)` persiste au-delà du démarrage. Ajustez le seuil si
vous personnalisez l’intervalle de planification.

### 3. Démarrer les services

```bash
docker compose up -d
docker compose ps
```

Au premier démarrage, Compose télécharge les images. L’application exécute les migrations de la base de données
à chaque démarrage. Lors du premier lancement, `app` peut s’arrêter pendant la création de la base de données,
et `beat` tant que les migrations n’ont pas créé ses tables. Les deux services redémarrent automatiquement.

#### Redémarrages et état des services

Les services redémarrent automatiquement après une panne ou un redémarrage de Docker ou du serveur.
Après un arrêt volontaire avec `docker compose stop`, relancez-les avec `docker compose up -d`.
Configurez Docker pour qu’il démarre avec le serveur (`sudo systemctl enable docker` sur la plupart des
systèmes Linux).

Avec Podman, activez son service
`podman-restart` et vérifiez que votre version prend en charge la stratégie `unless-stopped`.

`docker compose ps` montre l’état de `app` :

| Statut | Signification |
|---|---|
| `Up … (healthy)` | openZEV répond aux requêtes et accède à sa base de données. |
| `Up … (health: starting)` | Démarrage en cours. Les grandes migrations peuvent prendre plusieurs minutes. |
| `Up … (unhealthy)` | Le conteneur fonctionne, mais les requêtes échouent. Consultez `docker compose logs app db`. Cet état ne suffit pas à déclencher un redémarrage par Docker. |
| `Restarting` | Le conteneur s’arrête en boucle, généralement à cause d’une erreur de configuration. Consultez `docker compose logs app`. |

La vérification s’exécute une fois par minute et apparaît dans le journal d’accès sous le nom
`oauth-providers-public`.

L’arrêt ou la mise à jour de la pile peut prendre jusqu’à cinq minutes, car le worker termine d’abord le lot de
factures, l’e-mail ou la sauvegarde sur lesquels il travaille.

### 4. Configurer l’accès HTTPS

Avec `DEBUG=False`, le navigateur n’envoie les cookies de connexion et de protection CSRF marqués `Secure`
que via HTTPS. La configuration de production redirige HTTP vers HTTPS (`SECURE_SSL_REDIRECT=True`).
Prévoyez une terminaison TLS pour toute instance publique.

- Sur le même hôte, dirigez le proxy vers `http://127.0.0.1:8080`.
- Si le proxy s’exécute dans un conteneur, utilisez `app:8080` sur un réseau privé de conteneurs et
  supprimez la publication du port de l’application sur l’hôte.

Réservez l’accès à nginx aux proxys de confiance. Ils doivent remplacer `X-Forwarded-Proto` par le protocole
de la requête externe (`https` pour HTTPS) pour éviter les boucles de redirection. Ouvrez l’URL publique
`https://` de l’application. Utilisez `SECURE_SSL_REDIRECT=False` uniquement pour un essai local isolé.

Pour la première mise en service, réglez explicitement `SECURE_HSTS_SECONDS=0` dans `.env`. Le fichier
d’exemple prévoit déjà `31536000`. Rétablissez cette valeur après avoir vérifié l’accès HTTPS public.
Dès qu’un navigateur reçoit cet en-tête via une connexion HTTPS valide, il exige une connexion HTTPS pendant un an.

**Caddy** obtient et renouvelle lui-même le certificat. Avec Caddy installé sur le même hôte, voici tout le
`Caddyfile` :

```caddyfile
zev.example.ch {
    reverse_proxy 127.0.0.1:8080
}
```

Si Caddy s’exécute en tant que conteneur dans ce projet Compose, placez-le sur le même réseau privé, supprimez
le mappage `ports` de l’application et pointez-le sur le service : `reverse_proxy app:8080`.

**Traefik** (v2 ou v3) achemine les requêtes en fonction des labels des conteneurs. Cet exemple suppose que
vous avez déjà configuré le fournisseur Docker, un point d’entrée HTTPS et un résolveur de certificats. Ajoutez
le fichier `docker-compose.override.yml` ci-dessous à côté de `docker-compose.yml`. Compose fusionne les deux
fichiers automatiquement. Le service `app` rejoint le réseau de Traefik et le port `8080` n’est plus publié sur
l’hôte. Traefik devient ainsi le seul point d’accès.

```yaml
services:
  app:
    ports: !reset []            # nécessite Docker Compose 2.24 ou une version ultérieure
    networks:
      - default
      - proxy
    labels:
      - traefik.enable=true
      - traefik.docker.network=proxy
      - traefik.http.routers.openzev.rule=Host(`zev.example.ch`)
      - traefik.http.routers.openzev.entrypoints=websecure
      - traefik.http.routers.openzev.tls.certresolver=letsencrypt
      - traefik.http.services.openzev.loadbalancer.server.port=8080

networks:
  proxy:
    external: true              # réseau auquel Traefik est connecté
```

Remplacez `proxy`, `websecure` et `letsencrypt` par les noms du réseau, du point d’entrée et du résolveur de
votre configuration Traefik, et `zev.example.ch` par votre domaine. Sur les anciennes versions de Compose,
supprimez la ligne `ports` et supprimez manuellement le mappage `127.0.0.1:8080:8080` de `docker-compose.yml`.

Le serveur nginx fourni filtre `X-Forwarded-For` et la configuration de production conserve `NUM_PROXIES=1`. La
terminaison TLS externe fait donc partie du périmètre de confiance. Tous ses utilisateurs partagent la même
adresse dans le journal d’audit et la même limite de requêtes par adresse IP. Augmenter `NUM_PROXIES` ne permet
pas de retrouver les adresses que nginx a écartées. Consultez la
[documentation des proxys](../../../charts/openzev/README.md#reverse-proxies-and-num_proxies) avant de modifier
cette configuration.

Conservez l’en-tête `Cache-Control: private, no-store` défini par openZEV. Si votre proxy ou votre CDN met les
réponses en cache, contournez le cache pour l’API (`/api/`), le site d’administration facultatif (`/admin/`) et
les pages à jeton, y compris les redirections et les réponses d’erreur. Ne tenez pas compte de la casse pour les pages
à jeton (`/i/`, `/join/`, `/signin/`, `/verify-email`, `/reset-password`, `/confirm-email-change` et
`/oauth/callback`). Les fichiers sous `/assets/`, dont le nom contient une empreinte, peuvent rester en cache pendant un an.

> **Gardez les médias privés.** La configuration de production fournie ne sert pas `/media/`. Les proxys personnalisés et le stockage doivent également empêcher l’accès direct aux fichiers de factures et aux ZIP d’exportation. openZEV sert les téléchargements via l’API. Un [lien de la facture du participant](02-zev-setup.md#accès-du-participant-depuis-la-facture) valide permet également à son titulaire de télécharger cette facture sans se connecter.

### 5. Créer le premier compte administrateur

Suivez les [instructions de création du compte](#créer-le-premier-compte-administrateur).

### 6. Sauvegarder et mettre à jour

Avant la mise à niveau, vérifiez les [paramètres des proxys sortants](#proxys-pour-les-connexions-sortantes) et
conservez une
[sauvegarde vérifiée pour revenir à la version précédente](18-backups.md#mise-à-niveau-et-retour-à-la-version-précédente).
Si vous utilisez un cache HTTP partagé, activez d’abord les [règles de contournement du cache](#4-configurer-laccès-https).

**PostgreSQL est obligatoire en production.** Si `DEBUG=False`, attribuez à `DATABASE_URL` une URL commençant
par `postgres://` ou `postgresql://` avant la mise à niveau. Compose le fait automatiquement. Avec Helm,
utilisez `database.url` ou le secret existant de la base de données. Les deux images de l’application ne
contiennent plus le pilote MySQL.

**Reprise après interruption de l’envoi des factures.** Avant une mise à niveau qui inclut `invoices.0036`,
laissez les tâches de facturation en attente se terminer. Le premier contrôle porte aussi sur les anciennes
factures. Si la dernière entrée du journal indique que le message est parti au moment de l’approbation ou après
celle-ci et que l’envoi remonte à au moins 30 minutes, openZEV marque la facture approuvée comme envoyée, sauf
si la participation est archivée. Lors de la première remise, cela peut ajouter le PDF enregistré dans la rubrique **Mes documents**
du participant et déclencher une notification. Ce contrôle ne renvoie jamais la facture par e-mail.

> **Mise à niveau liée à la provenance des identifiants.** Si la mise à niveau inclut `accounts.0028` ou `0029`, suivez la [procédure de maintenance](../../credential-provenance-upgrade.md) à la place des commandes de redémarrage habituelles ci-dessous. Les anciens et les nouveaux processus d’authentification ne doivent jamais fonctionner en même temps.

- Configurez des sauvegardes de la base de données **et du volume** `backend_media` (PDF des factures) avant
  de commencer à facturer en production. Voir [Sauvegardes](18-backups.md).
- Avant la mise à jour, lisez les notes de version et effectuez une sauvegarde. Remplacez l’ancien fichier
  `docker-compose.yml` par celui de la nouvelle version (ou définissez `OPENZEV_VERSION=vX.Y.Z` dans `.env`),
  puis téléchargez les images et redémarrez les services. Les migrations s’exécutent automatiquement au démarrage
  de l’application.

  ```bash
  docker compose pull
  docker compose up -d
  ```

Si votre proxy ou votre CDN a mis en cache des réponses privées, videz ce cache une fois que toutes les anciennes
instances du backend et de nginx sont arrêtées.

**Si vous conservez votre propre copie du fichier**, `OPENZEV_VERSION` ne met à jour que les images. Reprenez les
paramètres suivants du fichier `docker-compose.yml` de la nouvelle version, puis exécutez `docker compose up -d` :

- `restart: unless-stopped` sur tous les services, y compris `db` et `valkey`.
- Le bloc `healthcheck` de `app`. Si vous avez changé le port de conteneur, changez-le là aussi.
- `stop_grace_period: 5m` sur `worker`.

Le conteneur `app` s’arrête désormais dès que le serveur web ou le processus de l’application s’arrête. Sans
règle de redémarrage, il reste à l’arrêt.

Depuis le remplacement de Redis par Valkey, le service Compose de messagerie et de cache s’appelle `valkey` au
lieu de `redis`. Valkey est compatible avec Redis. Aucune migration n’est nécessaire. Les tâches en attente ont
une courte durée de vie, le cache se reconstitue automatiquement et les URL de connexion conservent le schéma
`redis://`. Exécutez une fois `docker compose up -d --remove-orphans` pour supprimer l’ancien conteneur
`redis`. Si vous utilisez votre propre serveur Redis, vous pouvez le conserver. Dans les valeurs Helm pour
Kubernetes, `valkey.url` et `valkey.cacheUrl` remplacent `redis.url` et `redis.cacheUrl`. Les anciennes clés
restent prises en charge si elles sont définies. Voir le
[README du chart Helm](../../../charts/openzev/README.md#upgrading-from-redis).

Lors de la mise à niveau vers la protection des liens d’accès des participants, les comptes indépendants existants conservent
leurs mots de passe, leurs sessions et leurs clés API. Si la mise à jour a lieu entre la saisie du mot de passe et
celle du deuxième facteur, recommencez la connexion. La demande de vérification précédente n’est plus acceptée.

**Premier passage aux images renforcées.** Le port HTTP du conteneur passe de 80 à 8080. L’hôte ne publie le
port que sur l’adresse de bouclage et les processus utilisent l’UID et le GID 10001. Remplacez le fichier
Compose par celui de la nouvelle version et adaptez les ports de vos proxys personnalisés. Utilisez le proxy
HTTPS décrit plus haut à la place de l’accès direct depuis le réseau local via `http://server:8080`. Par défaut, HTTP
redirige vers HTTPS et la durée HSTS est d’un an. Vérifiez le fonctionnement de HTTPS avec
`SECURE_HSTS_SECONDS=0` avant d’activer HSTS.

Sauvegardez la base de données et les médias. Arrêtez ensuite tous les processus de l’application susceptibles
d’écrire des données avant de changer le propriétaire des fichiers existants. Pour la version publiée, exécutez
les commandes suivantes.

```bash
docker compose stop app worker beat
docker compose pull
docker compose run --rm --no-deps --user root app chown -R 10001:10001 /app/media
docker compose up -d
docker compose ps
```

Vérifiez que vous pouvez vous connecter via HTTPS, téléverser un fichier et générer une facture PDF. Si vous
compilez vous-même les images, suivez les [instructions de migration](#compilation-à-partir-du-code-source).
Pour Kubernetes, consultez aussi le [guide de mise à niveau du chart Helm](../../../charts/openzev/README.md#production-hardening).

### NAS Synology (Container Manager)

Sur un NAS Synology, le fichier Compose de la version publiée s’exécute en tant que *Projet* dans **Container Manager**
(appelé *Docker* avant DSM 7.2). Vous avez besoin de DSM 7.2 ou d’une version ultérieure sur un modèle qui prend en
charge Container Manager.

1. Dans **File Station**, créez un dossier pour la pile, par exemple `docker/openzev`, et copiez-y
   `docker-compose.yml` (téléchargez-le comme indiqué à l’[étape 1](#1-télécharger-les-fichiers-de-la-version-publiée)).
2. Renseignez les paramètres de l’[étape 2](#2-configurer-env) et enregistrez le fichier sous le nom `.env`
   dans le même dossier. Vous pouvez par exemple modifier `env.production.example` sur votre ordinateur, puis
   le transférer sous le nom `.env`. File Station masque les fichiers dont le nom commence par un point. Même
   si vous ne le voyez pas, le fichier est bien là.
3. Ouvrez **Container Manager → Projet → Créer** et entrez un nom tel que `openzev`. Dans le champ **Chemin**,
   indiquez ce dossier et sélectionnez l’option permettant d’utiliser le fichier `docker-compose.yml` existant.
   Parcourez les pages suivantes de l’assistant et cliquez sur **Terminé**. DSM télécharge les images et démarre les services.
4. Suivez les [instructions de création du premier compte administrateur](#créer-le-premier-compte-administrateur). Utilisez le
   conteneur `app` du projet : connectez-vous au NAS par SSH et exécutez `sudo docker compose exec app …` à partir du dossier
   du projet, ou ouvrez un terminal sur le conteneur `app` sous **Container Manager → Conteneur**.

Ce qui diffère d’un simple serveur Linux :

- **Port.** La pile publie `8080`. Si un autre paquet l’utilise déjà, changez le port hôte dans
  `"127.0.0.1:8080:8080"` dans `docker-compose.yml`, par exemple `"127.0.0.1:8088:8080"`, et utilisez ce port
  ci-dessous.
- **HTTPS.** Confiez la terminaison TLS à DSM. Obtenez un certificat sous **Panneau de configuration → Sécurité
  → Certificat**, puis ajoutez une règle sous **Panneau de configuration → Portail de connexion → Avancé →
  Proxy inversé** de `https://zev.example.ch` (port 443) à `http://localhost:8080`. Dans `.env`, adaptez
  `ALLOWED_HOSTS`, `CSRF_TRUSTED_ORIGINS`, `FRONTEND_URL` et les paramètres des clés d’accès à cette adresse
  comme à l’étape 2. Configurez le nom de domaine et la redirection des ports sur votre routeur. Pour les
  requêtes HTTPS, le proxy doit transmettre `X-Forwarded-Proto: https` comme indiqué à
  l’[étape 4](#4-configurer-laccès-https).
- **Redémarrage.** Le projet utilise les mêmes [paramètres de redémarrage](#redémarrages-et-état-des-services)
  que sur tout autre serveur. Après un redémarrage du NAS, vérifiez son état sous **Container Manager →
  Projet**.
- **Mise à jour.** Faites d’abord une sauvegarde et tenez compte des
  [précautions de mise à niveau](#6-sauvegarder-et-mettre-à-jour) avant de redémarrer. Remplacez
  `docker-compose.yml` par celui de la nouvelle version (ou définissez `OPENZEV_VERSION` dans `.env`), puis
  connectez-vous au NAS par SSH et exécutez `sudo docker compose pull` et `sudo docker compose up -d` dans le répertoire du projet. Au premier
  passage à l’UID 10001, suivez aussi les
  [instructions de changement de propriétaire des médias](#6-sauvegarder-et-mettre-à-jour).
- **Sauvegardes.** La base de données et les factures sont stockées dans des volumes Docker que les outils
  de sauvegarde de DSM n’incluent pas par défaut. Configurez les sauvegardes décrites dans
  [Sauvegardes](18-backups.md) et envoyez-les à un emplacement en dehors du NAS.

### Compilation à partir du code source

Si vous avez appliqué un correctif à votre copie du code source ou si les images publiées ne prennent pas en
charge votre plateforme, créez les images vous-même à partir d’une copie du dépôt :

```bash
git clone https://github.com/splattner/openzev.git
cd openzev
git checkout vX.Y.Z   # choisissez la dernière version publiée, main peut être instable
cp backend/.env.production.example backend/.env   # complétez ensuite le fichier comme à l’étape 2
docker compose -f docker-compose.fullstack.yml up -d --build
```

Le fichier `docker-compose.fullstack.yml` reprend l’architecture de la version publiée, avec un seul conteneur
pour l’application. La compilation se fait en local et la configuration provient de `backend/.env`. Le dépôt
contient aussi `docker-compose.yml`, qui sépare l’interface (nginx) et le backend en deux conteneurs. Les deux
configurations utilisent les [paramètres du proxy HTTPS](#4-configurer-laccès-https) et les
[paramètres de redémarrage](#redémarrages-et-état-des-services) décrits plus haut. Avec deux conteneurs,
`backend` indique l’état du service à la place de `app`. Avec le conteneur unique, ajoutez
`-f docker-compose.fullstack.yml` à chaque commande `docker compose`. Pour une mise à jour, sauvegardez la base
de données et les médias, passez à la nouvelle étiquette de version, puis recompilez et redémarrez en tenant
compte des [précautions de mise à niveau](#6-sauvegarder-et-mettre-à-jour).

Lors de la première mise à jour depuis une version dont les conteneurs s’exécutaient en tant que `root`,
changez le propriétaire des fichiers après avoir arrêté les services qui y écrivent. Pour la version fullstack
compilée localement, exécutez les commandes suivantes.

```bash
docker compose -f docker-compose.fullstack.yml stop app worker beat
docker compose -f docker-compose.fullstack.yml build
docker compose -f docker-compose.fullstack.yml run --rm --no-deps --user root app chown -R 10001:10001 /app/media
docker compose -f docker-compose.fullstack.yml up -d
```

Pour la configuration avec des conteneurs distincts pour l’interface et le backend :

```bash
docker compose stop backend worker beat
docker compose build
docker compose run --rm --no-deps --user root backend chown -R 10001:10001 /app/media
docker compose up -d
```

Après chaque migration, vérifiez que vous pouvez téléverser un fichier et générer le PDF d’une facture.

## Mise en production sur Kubernetes (Helm)

Le chart Helm déploie l’interface, le serveur, un worker Celery, un planificateur Celery Beat, un Ingress et un
volume pour les factures. Il **ne déploie ni PostgreSQL ni Valkey** (Redis convient aussi). Prévoyez les deux,
sous forme de services gérés ou de charts distincts.

1. Créez des secrets pour l’URL de la base de données, la clé Django `SECRET_KEY`, le mot de passe SMTP et les
   clés de chiffrement. Générez ces dernières comme indiqué à l’[étape 2](#2-configurer-env).
2. Préparez un fichier `values-prod.yaml` avec votre domaine, les origines de confiance, le domaine des clés
   d’accès, les adresses de la base de données et de Valkey, les paramètres SMTP et l’Ingress. Partez de
   l’exemple complet du [guide du chart](../../../charts/openzev/README.md#example-values).
3. Lancez l’installation.

   ```bash
   helm repo add openzev https://splattner.github.io/openzev
   helm repo update
   helm upgrade --install openzev openzev/openzev -n openzev --create-namespace -f values-prod.yaml
   ```

4. [Créez le premier compte administrateur](#créer-le-premier-compte-administrateur).

Si la mise à niveau inclut les migrations de provenance des identifiants, suivez la
[procédure de maintenance](../../credential-provenance-upgrade.md). Une mise à niveau progressive ordinaire
avec Helm ne suffit pas.

L’Ingress doit utiliser TLS pour les cookies `Secure`. Le serveur effectue les mêmes contrôles de configuration
au démarrage. Le [guide du chart](../../../charts/openzev/README.md) décrit toutes les valeurs, notamment TLS,
les secrets existants et `NUM_PROXIES` derrière un Ingress.

Pour activer les [métriques Prometheus privées](#métriques-prometheus-privées), utilisez les
[paramètres du chart](../../../charts/openzev/README.md#private-prometheus-metrics). L’exportateur dispose de
son propre service interne.

Si vous avez déjà un volume de médias (PVC), consultez le
[guide de mise à niveau des médias](../../../charts/openzev/README.md#media-pvc) avant de transférer la
propriété des fichiers de root à l’UID 10001.

## Créer le premier compte administrateur

Une nouvelle instance de production ne contient aucun compte. La page de connexion ne permet pas de créer un
administrateur. Dans le conteneur du backend, exécutez la commande Django `createsuperuser`. Elle vous demande
un nom d’utilisateur, une adresse e-mail et un mot de passe :

```bash
# Docker Compose (docker-compose.yml de la version publiée)
docker compose exec app python manage.py createsuperuser

# Compilation à partir des sources avec le fichier docker-compose.yml à deux conteneurs
docker compose exec backend python manage.py createsuperuser

# Kubernetes (déploiement Helm nommé « openzev » dans l’espace de noms « openzev »)
kubectl -n openzev exec -it deploy/openzev-backend -- python manage.py createsuperuser
```

Ce compte reçoit le rôle **Administrateur**. Pour vous connecter, utilisez votre **adresse e-mail** à la place du
nom d’utilisateur. Le mot de passe doit comporter au moins huit caractères. Les mots de passe courants ou composés
uniquement de chiffres sont refusés.

Pour créer le compte à partir d’un script au lieu de le faire de manière interactive, passez le mot de passe
dans l’environnement :

```bash
docker compose exec -e DJANGO_SUPERUSER_PASSWORD='choose-a-strong-password' app \
  python manage.py createsuperuser --noinput --username admin --email admin@example.ch
```

Ensuite :

1. Ouvrez l’instance dans le navigateur et connectez-vous avec cette adresse e-mail et ce mot de passe.
2. Sous **Compte → Sécurité**, activez l’authentification à deux facteurs ou ajoutez une clé d’accès pour le
   compte administrateur.
3. Créez les comptes des autres personnes dans **Plateforme → Comptes → Utilisateurs**, ou créez une communauté
   et son premier gestionnaire avec l’assistant dans **Plateforme → RCP** — voir
   [Administration de la plateforme](14-admin-console.md).
4. **L’inscription autonome est activée par défaut.** Toute personne pouvant accéder à la page de connexion
   peut s’inscrire, vérifier son adresse e-mail et créer une communauté en tant qu’émetteur et gestionnaire.
   Pour limiter l’inscription, désactivez-la sous **Plateforme → Paramètres → Fonctionnalités** ou définissez
   `FEATURE_ZEV_SELF_REGISTRATION_ENABLED=false` dans `.env`.

Utilisez à nouveau `createsuperuser` chaque fois que vous avez besoin d’un autre administrateur et que vous ne
pouvez pas vous connecter, par exemple si le seul compte d’administrateur a été verrouillé.

## Comptes de démo

Pour essayer ces comptes, exécutez `scripts/start-demo-environment.sh` ou
[rechargez les données de démo](#réinitialiser-les-données-de-démo). Le RCP 1 s’appelle **ZEV STWEG Sonnenhof**
et le RCP 2 **ZEV Sonnenfirma AG**. Connectez-vous comme émetteur ou comme gérant immobilier pour passer de
l’un à l’autre.

- Admin : `admin@openzev.local` / `admin1234`
- Émetteur et gestionnaire : `owner@openzev.local` / `owner1234`
- Participant (RCP 1) : `anna@openzev.local` / `anna1234`
- Participant (RCP 1, appartement 2 et place de stationnement avec borne de recharge) : `ben@openzev.local` / `ben1234`
- Participant (RCP 2) : `clara@openzev.local` / `clara1234`
- Consultation (RCP 1, lecture seule) : `viewer@openzev.local` / `viewer1234`
- Gérant immobilier (les deux RCP) : `manager@openzev.local` / `manager1234`
- Ancienne participante (RCP 1, a déménagé) : `former@openzev.local` / `former1234`
- Deux personnes du même ménage (RCP 1) : `household@openzev.local` / `household1234`
- Organisation participante (RCP 1) : `organisation@openzev.local` / `organisation1234`
- Gestionnaire du RCP 1 par autorisation explicite + participant du RCP 2 : `mixed@openzev.local` / `mixed1234`
- Consultation du RCP 1 jusqu’au 31 mars de l’année prochaine (fiduciaire) : `treuhand@openzev.local` /
  `treuhand1234`
- Compte sans RCP, avec possibilité d’en créer un : `newcomer@openzev.local` / `newcomer1234`
- Invitation en attente (consultation du RCP 2 en lecture seule, pas encore de mot de passe) : `invitee@openzev.local`

Dans les exemples suivants, « l’année dernière » désigne l’année précédant `--end-date`.

- **Changement d’émetteur** — Otto Vorbesitzer (sans compte) a émis les factures de la communauté principale
  jusqu’au 30 juin de l’année dernière. Paula Producer a pris le relais le 1er juillet.
- **Changement de locataire** — Maria a quitté l’appartement 3 à la fin du premier trimestre de l’année
  dernière. La famille Muster a repris le même compteur. Si vous vous connectez avec le compte de Maria, vous
  ne voyez qu’une facture. Malgré son déménagement, l’ancienne adresse figure toujours sur cette facture.
- **Personnes et organisations sans participation** — Verwaltung Muster AG représente la communauté principale
  et la gère à ce titre. Hans Hauswart est une personne de contact sans droit d’accès.
- **Propriétaires fonciers** — dans le deuxième RCP, chaque maison a son propre propriétaire (Paula, Clara ou
  Lukas). Ce rôle ne confère aucun droit d’accès.

### Explorer la démo

- Comparez **ZEV STWEG Sonnenhof** (facturation trimestrielle, TVA comprise) et **ZEV Sonnenfirma AG**
  (facturation mensuelle, périodes tarifaires détaillées et frais communs).
- Dans Sonnenhof, ouvrez **Points de mesure** en tant que gestionnaire. La ligne de l’appartement 3
  (`CH-DEMO-CONS-0004`) indique la locataire précédente. Pour le compteur de l’atelier (`CH-DEMO-CONS-0006`),
  choisissez **Historique (20)** pour retrouver les locations précédentes.
- Ouvrez **Qualité des données** pour repérer une lacune de 12 jours dans les relevés d’un compteur de
  Sonnenhof. La démo ne crée pas cette lacune si les dates chevauchent une période facturée.
- Connectez-vous avec le compte d’Anna et ouvrez **Mes documents** pour consulter ses factures et son décompte
  annuel.

Sonnenhof possède aussi un tarif **Netznutzung dynamisch** lié à une source de prix fictive. Elle fournit des
prix par quart d’heure du début du trimestre qui comprend `--end-date` au lendemain de cette date. Le tarif
prend effet après toutes les périodes facturées de la démo. Les totaux ne changent donc pas. La récupération
est désactivée et l’adresse de la source utilise le domaine réservé `.invalid`. Le chargement de la démo
n’appelle ainsi aucune API tarifaire. Un nouveau chargement conserve les prix enregistrés.

L’exemple de correction SDAT modifie deux relevés déjà facturés et conserve leurs valeurs avant et après
correction. Les factures concernées sont signalées pour vérification. Les factures de remplacement peuvent
ainsi afficher les montants recalculés, tandis que les originaux conservent leurs totaux.

Si le chargement des données de démo échoue pendant la transaction, les factures et les PDF existants restent
inchangés. La génération des PDF et le nettoyage s’effectuent séparément une fois la transaction validée.

### Réinitialiser les données de démo

Pour recharger le jeu de données de démonstration :

```bash
docker compose exec backend python manage.py seed_demo
```

Cette commande actualise les relevés, les factures, les PDF d’Anna, les journaux d’importation et d’envoi
d’e-mails ainsi que les événements d’audit. Elle prolonge la série de prix fictifs jusqu’au lendemain de
`--end-date`. L’historique des prix et les versions des contrats déjà émis sont conservés.

Par défaut, `--end-date` correspond à aujourd’hui et `--start-date` au début du dernier trimestre complet avant
cette date. Les deux dates acceptent le format `YYYY-MM-DD`. Utilisez `--end-date` pour reproduire une période
passée et `--start-date` pour modifier sa date de début par défaut.


## Configuration initiale

Cette visite utilise les comptes de démonstration. En production, connectez-vous avec le compte administrateur
que vous avez [créé précédemment](#créer-le-premier-compte-administrateur). Les pages sont identiques, mais
elles ne contiennent pas encore de données.

### 1. Se connecter

1. Accédez à http://localhost:8080 (ou à l’URL `https://` de votre instance).
2. Connectez-vous avec votre adresse e-mail et votre mot de passe. Si vous avez oublié votre mot de passe,
   sélectionnez [**Mot de passe oublié ?**](12-troubleshooting.md#mot-de-passe-oublié).
3. Les gestionnaires arrivent sur la **Vue d’ensemble** et les participants sur leur tableau de bord personnel.
   Les titulaires d’un compte sans lien avec une communauté ou un participant voient une explication et un lien
   vers les **Paramètres du compte**.

![Page de connexion](../screenshots/01-login.png)

Pour configurer votre propre communauté, choisissez **Créer un compte** si
l’[inscription autonome](02-zev-setup.md#option-a--inscription-autonome) est activée. Si vous avez reçu une
invitation, ouvrez le lien envoyé par e-mail et définissez votre mot de passe pour accéder directement à votre
page d’accueil.

Si vous vous connectez ou associez votre compte par l’intermédiaire d’un fournisseur OAuth, terminez la
procédure dans le même navigateur avant d’en commencer une autre. Si vous lancez une deuxième tentative dans un
autre onglet, elle remplace la tentative en attente dans ce navigateur. Recommencez alors depuis la page de
connexion. Si openZEV a déjà accepté la réponse du fournisseur, la première tentative peut encore aboutir.

L’interface reprend la langue du navigateur (allemand, français, italien ou anglais). Sélectionnez votre nom ou
vos initiales au bas de la barre latérale pour changer de **Langue**, ouvrir **Compte** ou choisir
**Déconnexion**. Le menu indique aussi la version d’openZEV et propose des liens vers le code source. Votre
choix de langue est enregistré dans ce navigateur. Les PDF des factures et des contrats utilisent la **Langue
de facturation** de la communauté.

Pour changer de communauté, sélectionnez son nom au-dessus du titre de la page. Une coche identifie la
communauté sélectionnée. La mention **Consultation (lecture seule)** indique que vous ne pouvez pas modifier
ses données. La [cloche des notifications](22-notifications.md) apparaît à droite ou, sur un téléphone, dans la
barre supérieure.

Faites défiler les onglets ou balayez l’écran pour afficher ceux qui sont masqués. Utilisez les flèches
**Gauche** et **Droite** pour passer d’un onglet à l’autre. Sous **Rapports**, appuyez sur **Entrée** ou sur la
**barre d’espace** pour ouvrir le document sélectionné au clavier.

Si la liste des communautés ne se charge pas, sélectionnez **Réessayer**. Cette option est disponible dans la
vue d’ensemble, le bilan énergétique (y compris l’analyse), les rapports, la facturation, les paramètres de la
communauté et les mesures. En cas d’échec de l’actualisation, la communauté précédemment chargée et son contenu
restent visibles avec un avertissement.

Si aucune communauté n’est disponible, un administrateur peut ouvrir **RCP** pour en créer une. Si votre compte
n’a accès à aucune communauté, demandez à un administrateur de vous accorder l’accès.

### 2. Découvrir les fonctions d’administration

Si vous êtes connecté en tant qu’administrateur :

- Allez sur **Plateforme → Vue d’ensemble** pour voir les indicateurs clés de la plateforme.
- Consultez **RCP**, **Comptes**, **Factures** et **Paramètres** (paramètres régionaux et TVA).
- Pour travailler au sein d’une communauté, ouvrez **Plateforme → Vue d’ensemble → RCP** et cliquez sur
  **Gérer** sur la ligne du RCP pour accéder à sa vue d’ensemble. Sur les pages sous `/admin`, la mention
  **Administration de la plateforme** remplace le nom de la communauté au-dessus du titre.
- Pour naviguer au clavier, placez le focus sur le nom de la communauté ou le bouton du compte, puis appuyez
  sur Entrée ou Espace. Utilisez les flèches dans la liste des communautés et Tab dans le menu du compte.
  Appuyez sur Échap pour fermer la liste ou le menu. Après la sélection d’une communauté, le focus revient
  à son nom. Sur mobile, Échap ferme le volet de navigation et ramène le focus sur le bouton du menu.
- Une fois connecté, appuyez sur Tab une première fois pour atteindre le lien **Aller au contenu principal**
  et passer directement au contenu. À l’ouverture d’une autre page, le focus se place sur son titre. Un changement
  d’onglet ou de filtre ne déplace pas le focus. L’onglet du navigateur affiche la page et la communauté, par exemple
  *Facturation · Muster RCP – openZEV*.

### 3. Explorer la vue du gestionnaire

Si vous êtes connecté en tant que gestionnaire d’une communauté :

- Ouvrez la **Vue d’ensemble** pour consulter les conseils de configuration et les tâches de facturation
  regroupées par période.
- Accédez à **Bilan énergétique** pour analyser la production, la consommation, l’autoconsommation et les échanges
  avec le réseau sur une période donnée.
- Ouvrez [**Bilan énergétique → Analyse**](06-metering-analysis.md#analyse) pour étudier l’évolution de
  l’utilisation du réseau et voir quand le RCP a injecté de l’électricité dans le réseau.
- Ouvrez **Paramètres** pour configurer votre communauté (Général · Personnes et accès · Facturation et paiement ·
  Documents et e-mails · Journal d’audit · **Export / transfert**). Si la fonction est activée, vous y trouverez
  aussi l’onglet **Données énergétiques**.
- Allez à **Participants** pour voir la liste des membres.
- Allez à **Points de mesure** pour voir les compteurs des participants.
- Accédez à **Mesures** pour consulter les graphiques de consommation, la qualité des données et l’historique
  des importations.
- Accédez à **Tarifs** pour configurer la tarification de l’énergie.
- Accédez à **Facturation** pour générer et gérer les factures, vérifier l’envoi des e-mails et le relancer si nécessaire.
- Ouvrez **Rapports** pour consulter le rapport annuel (autoconsommation, autarcie et économies des
  participants), les décomptes annuels et les aperçus fiscaux.
- Ouvrez **Documents** pour consulter les documents remis aux participants, en émettre ou en téléverser.
- Si vous êtes également participant ou si vous êtes vous-même titulaire d’un point de mesure, la rubrique
  **Personnel** du menu contient **Mes points de mesure** et **Mes documents**.

La **Vue d’ensemble** présente les
[tâches de facturation par période](09-invoice-management.md#tâches-de-facturation-par-période-dans-la-vue-densemble),
en commençant par la période la plus ancienne. Dépliez la rubrique **Contrôles terminés** pour savoir quels
contrôles ont été réussis.

![Rubrique « Contrôles terminés » dépliée](../screenshots/02d-dashboard-completed-checks.png)

![Bilan énergétique du gestionnaire](../screenshots/02c-energy-balance.png)

Les cartes de flux d’énergie indiquent le nom de la communauté sélectionnée à la fois dans le bilan énergétique et dans le
tableau de bord des participants.

Dans **Par participant**, des barres plus longues signifient une consommation mesurée plus élevée. Les couleurs
montrent la répartition entre **Du RCP** et **Du réseau**. Les deux colonnes indiquent les quantités en kWh.

Les graphiques de consommation et de production dans **Bilan énergétique** s’affichent l’un sous l’autre lorsque le panneau est
étroit.

Les sélecteurs de dates du **Bilan énergétique** et du tableau de bord du participant mettent à jour l’adresse
de la page. Ajoutez le lien à vos favoris ou partagez-le. Les paramètres `period_start` et `period_end`
permettent de retrouver exactement la période choisie, même personnalisée, après une actualisation ou un retour
en arrière. Par défaut, la vue d’ensemble affiche la période de facturation en cours, **Analyse** les 28
derniers jours complets et **Économies** la période de facturation précédente. Si vous changez de communauté ou
de fréquence de facturation, l’onglet actif reprend sa période par défaut. Un changement de communauté efface
aussi la sélection du participant.

Dans le tableau des participants, accédez à un nom avec la touche Tab, puis appuyez sur Entrée ou Espace pour
filtrer les graphiques. Sur un écran étroit, faites défiler le tableau horizontalement pour voir toutes les
colonnes. Dès que le tableau comporte deux lignes, vous pouvez cliquer sur un en-tête de colonne pour trier les
lignes. Pour les nombres, la valeur la plus élevée apparaît en premier. Au-delà de 100 participants, les
boutons de navigation apparaissent sous le tableau. Le nom du participant sélectionné reste visible pendant le
chargement du bilan énergétique et en cas d’échec. Si le profil de consommation ne se charge pas, cliquez sur
**Réessayer**.

### 4. Consulter la vue du participant

Connectez-vous avec le compte d’Anna ou de Ben.

- Le **Tableau de bord** présente le bilan énergétique de la communauté sélectionnée.
- [**Tableau de bord → Analyse**](06-metering-analysis.md#analyse) montre quand vous avez consommé de l’électricité
  et quelle part provenait du RCP.
- [**Tableau de bord → Économies**](06-metering-analysis.md#estimer-vos-économies) compare vos coûts
  d’électricité avec et sans le RCP.
- **Mes documents** répertorie les documents remis, y compris les factures avec leurs montants et leur statut
  de paiement.
- **Décompte annuel** donne accès au décompte annuel et à l’aperçu fiscal que votre communauté vous a remis.

![Tableau de bord du participant](../screenshots/02b-participant-dashboard.png)

Les deux reçoivent un aperçu des tarifs et un avis. Anna reçoit également ses factures au format PDF et un décompte annuel.
Les factures de Ben n’ont pas de PDF et n’apparaissent donc pas dans **Mes documents**.

Si le profil de consommation ne se charge pas, sélectionnez **Réessayer**.

Les cartes de consommation, le graphique et le diagramme des flux d’énergie tiennent compte des relevés de vos
compteurs personnels et de votre part pondérée de la consommation mesurée par les compteurs communautaires, même si vous n’avez pas de
compteur personnel. Si plusieurs participations en cours enregistrent une consommation, le diagramme les
regroupe sous **Consommation totale**. La consommation des communautés désactivées est exclue.

Dans le menu utilisateur, choisissez **Compte**. L’onglet **Profil** s’ouvre sur vos données personnelles.
Utilisez **Sécurité** pour gérer la connexion et **Jetons et clés** pour gérer vos identifiants.
L’[onglet Équipes](11-roles-and-permissions.md#équipes) affiche vos équipes et permet aux responsables
d’équipe de gérer leurs membres.

![Profil du compte](../screenshots/16-account-profile.png)

Dans les listes, la légende **À vérifier** explique le triangle d’avertissement. Le texte à côté de chaque
triangle précise le problème. Si le message est souligné, cliquez dessus pour ouvrir la page où le résoudre.

## Boîtes de dialogue et actions

Utilisez **Tab** ou **Maj + Tab** pour passer d’un champ ou d’un bouton à l’autre. **Échap** ferme d’abord
la liste déroulante ou le calendrier ouvert. Sinon, **Échap** ou **Fermer** ferme la boîte de dialogue.
Les commandes à l’arrière-plan restent inaccessibles jusque-là.

Si vous avez des modifications non enregistrées, openZEV demande confirmation quand vous choisissez **Fermer**,
**Annuler** ou **Échap**, cliquez à l’extérieur ou utilisez **Retour** dans le navigateur. Choisissez
**Continuer la modification** pour conserver vos saisies. Si vous rechargez la page, le navigateur affiche
son propre avertissement.

Avant de confirmer une action, **Annuler** permet de quitter sans la lancer. Une fois l’action lancée,
**Fermer** masque la boîte de dialogue sans interrompre le traitement. En cas d’échec, vous recevez un
message. Rouvrez la boîte de dialogue pour réessayer.

## Tri des tableaux

Cliquez sur un en-tête, par exemple **Participant** dans **Bilan énergétique** ou **Facturation**, ou
**Document** dans **Documents**. Un deuxième clic inverse le tri et un troisième rétablit l’ordre initial.
Une flèche indique le sens du tri. Les montants sont triés par valeur numérique. Les colonnes d’actions,
les lignes d’une facture et la grille des relevés par heure et par minute gardent un ordre fixe.

Les commandes de tri apparaissent lorsqu’il reste au moins deux lignes après filtrage. Le tri reste en mémoire si un filtre ne laisse
qu’une ligne ou si vous réduisez la fenêtre. Sur petit écran, les participants et les factures apparaissent
sous forme de cartes sans en-têtes de colonnes. Les cartes tarifaires gardent le titre de la catégorie.
Élargissez la fenêtre pour changer le tri. Dans l’administration, la barre au bas d’un tableau large permet
de le faire défiler horizontalement.

Utilisez les flèches pour changer de page. Si le numéro est modifiable, saisissez le numéro voulu puis
appuyez sur **Entrée** ou cliquez sur **Aller**. **Échap** annule la saisie.

## Accès à l’API

L’API REST d’openZEV permet d’accéder aux données depuis vos programmes. Elle est disponible à l’adresse
`http://localhost:8080` pour la démo, `http://localhost:8001` pour le développement (`docker-compose.dev.yml`)
et sur votre propre domaine en production.

- **Chemin de base de l’API** — `/api/v1/`
- **Schéma OpenAPI** — `/api/schema/` (voir
  [Trouver les points de terminaison](16-api-keys.md#trouver-les-points-de-terminaison))
- **Swagger UI et ReDoc** — `/api/docs/` et `/api/redoc/` dans les environnements de démo et de développement.
  En production, ces adresses renvoient le code 404, sauf si vous définissez `API_DOCS_ENABLED=True`. Consultez
  les [risques liés à ce réglage](#2-configurer-env).

Authentifiez-vous avec vos identifiants habituels (JWT) ou une [clé API](16-api-keys.md). Les comptes de démo
permettent aussi d’accéder à l’API.

## Images de conteneurs prêtes à l’emploi

Si vous préférez ne pas construire localement, des images préconstruites sont disponibles sur GitHub Container
Registry :

- `ghcr.io/splattner/openzev-backend` — l’API Django
- `ghcr.io/splattner/openzev-frontend` — le frontend statique servi par nginx
- `ghcr.io/splattner/openzev-fullstack` — interface et backend dans un seul conteneur. C’est l’image utilisée
  par le fichier `docker-compose.yml` fourni avec la version publiée.

Tags disponibles :

- `latest` — dernière version publiée
- `vX.Y.Z` — version spécifique
- `main` — dernière version de la branche `main`
- `main-<short-sha>` — image créée à partir d’un commit précis de la branche `main`

Les images portant le tag `main` sont recréées à chaque commit sur `main`. Elles peuvent contenir des fonctions
inachevées ou des changements incompatibles avec une version antérieure. Réservez-les aux essais. Pour pouvoir
reproduire un déploiement, utilisez le tag d’une version publiée, par exemple `v1.2.3`.

### Nomenclatures logicielles (SBOM) et signatures

Les images des versions publiées et celles de `main` sont accompagnées de manifestes de conteneurs signés et
d’attestations SBOM signées. Les fichiers SBOM des versions publiées sont joints à la version correspondante
sur GitHub. Ceux de `main` sont disponibles parmi les artefacts du workflow `Container Build Check`. Pour
vérifier une nomenclature logicielle (SBOM), utilisez l’attestation signée liée à l’image. Il n’y a pas de
signature détachée du fichier `.spdx.json` brut.

Une fois [`cosign`](https://docs.sigstore.dev/cosign/) installé, vérifiez la signature de l’image obtenue via GitHub OIDC sans clé permanente.
Pour une version publiée, remplacez `:main` par le tag correspondant, par exemple `:v1.2.3`.

```bash
cosign verify \
  --certificate-identity-regexp "https://github.com/splattner/openzev/.github/workflows/.*" \
  --certificate-oidc-issuer "https://token.actions.githubusercontent.com" \
  ghcr.io/splattner/openzev-backend:main
```

Vérifiez l’attestation SBOM signée de la même manière :

```bash
cosign verify-attestation \
  --certificate-identity-regexp "https://github.com/splattner/openzev/.github/workflows/.*" \
  --certificate-oidc-issuer "https://token.actions.githubusercontent.com" \
  --type spdxjson \
  ghcr.io/splattner/openzev-backend:main
```

Pour inspecter le prédicat attesté, ajoutez `| jq '.payload | @base64d | fromjson'` ou téléchargez le fichier
`.spdx.json` à partir de la version ou du flux de travail exécuté.

### Proxys inverses et NUM_PROXIES

Pour Compose, suivez l’[étape 4](#4-configurer-laccès-https). Pour les proxys personnalisés et Kubernetes,
consultez la [documentation des proxys](../../../charts/openzev/README.md#reverse-proxies-and-num_proxies). En
développement, `NUM_PROXIES=0` reste en vigueur, car le backend est directement accessible. Les requêtes qui
passent par Vite peuvent être soumises à une même limite de fréquence.

## Et ensuite ?

- **Exploitants :** Voir [Configurer le RCP](02-zev-setup.md)
- **Gestion des données :** Voir [Importation des données de mesure](05-metering-import.md)
- **Facturation :** Voir [Configuration des tarifs](07-tariff-configuration.md)
- **Comprendre les rôles :** Voir [Rôles et autorisations](11-roles-and-permissions.md)

## Dépannage

### Prometheus ne parvient pas à collecter les métriques ou certaines valeurs manquent

Testez la cible depuis le réseau du collecteur. Si vous recevez du HTML, vous avez atteint le port web.
Consultez `docker compose logs app` ou le déploiement des métriques sous Kubernetes. Si l’ouverture du port
échoue, l’application web continue de fonctionner. Corrigez le port et recréez le conteneur concerné. Une
réponse 503 peut signaler un dépassement de la limite de huit secondes pour la collecte.

Si la mesure `database` échoue, vérifiez les migrations, les droits d’accès et les requêtes lentes. Pour
`workers_responding` ou `queue_depth`, vérifiez l’accès au serveur de messages et les autorisations. La valeur 0
indique, respectivement, qu’aucune réponse au ping n’a été reçue ou que la file est vide. Les mesures indisponibles
sont omises.

### Les services ne démarrent pas

Vérifiez les journaux Docker :

```bash
docker compose logs
```

### Impossible d’accéder à l’interface web

- Assurez-vous que le port 8080 n’est pas utilisé : `lsof -i :8080`
- Vérifiez que le conteneur Docker fonctionne : `docker compose ps`

### Erreurs de connexion à la base de données

Consultez les journaux du conteneur PostgreSQL :

```bash
docker compose logs db
```

### La base de données semble vide après un changement de fichier Compose

Les trois fichiers Compose (`docker-compose.yml`, `docker-compose.dev.yml` et `docker-compose.fullstack.yml`)
utilisent le volume `postgres_data` monté sur `/var/lib/postgresql/data`. La variable `PGDATA` désigne le
sous-répertoire `pgdata`. Vous retrouvez donc la même base de données en passant d’un fichier à l’autre **au
sein du même projet Compose**.

Les anciennes révisions utilisaient différents chemins de montage. Au premier démarrage avec un nouveau chemin,
PostgreSQL peut initialiser un cluster vide alors que les données d’origine sont toujours présentes.

1. Arrêtez les écritures et revenez au projet Compose, au chemin de montage et à la version
   de PostgreSQL d’origine. Vérifiez que vous pouvez voir les enregistrements attendus.
2. Suivez
   [Transférer la base de données et les fichiers multimédias d’un projet Compose vers de nouveaux volumes](12-troubleshooting.md#transférer-la-base-de-données-et-les-fichiers-multimédias-dun-projet-compose-vers-de-nouveaux-volumes)
   pour enregistrer un dump SQL et une archive des fichiers médias correspondants en dehors des anciens volumes.
3. Restaurez les deux dans un nouveau projet avant de démarrer l’application et les workers.
4. Vérifiez les enregistrements de la communauté et ouvrez quelques PDF de facture. Conservez les volumes
   originaux jusqu’à ce que vous ayez vérifié la migration.

Pour réinitialiser un environnement de démo sans données à conserver, exécutez
`scripts/start-demo-environment.sh` afin de recharger les données d’exemple.

Voir [Dépannage](12-troubleshooting.md) pour plus d’aide.

## Limitation de responsabilité

Vous hébergez vous-même openZEV, qui est fourni sans garantie. Il vous incombe de vérifier les importations,
les calculs et les factures avant d’envoyer ces dernières aux participants.

Avant utilisation en production :

- Testez soigneusement la configuration avec des données d’exemple.
- Vérifiez que tous les calculs correspondent à vos accords tarifaires.
- Configurez des sauvegardes régulières de votre base de données **et des fichiers PDF des factures**. Voir
  [Sauvegardes](18-backups.md).
- Vérifiez les rôles des utilisateurs et les contrôles d’accès.
