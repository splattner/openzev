# Primi passi con openZEV

Se openZEV è già installato, passi alla [configurazione iniziale](#configurazione-iniziale).
Per provare la demo usi gli [account di esempio](#account-demo).

## Scelta dell’installazione

| Obiettivo | Istruzioni |
|---|---|
| Provare openZEV con dati di esempio | [Demo locale](#demo-e-sviluppo-locale) |
| Lavorare sul codice | [Ambiente di sviluppo](#demo-e-sviluppo-locale) |
| Gestire un RCP su un solo server | [Docker Compose](#produzione-con-docker-compose) |
| Installare openZEV su un NAS Synology | [Container Manager](#nas-synology-container-manager) |
| Creare le immagini dai sorgenti | [Compilazione](#creazione-delle-immagini-dai-sorgenti) |
| Installare openZEV su Kubernetes | [Helm](#produzione-su-kubernetes-helm) |

Un’istanza di produzione appena installata non contiene né account né comunità. Dopo l’installazione
[crei il primo account amministratore](#creazione-del-primo-account-amministratore).

## Prerequisiti

- Per la produzione usi Docker Compose o un provider Podman Compose che supporti i segreti
  su file, `--wait` e `service_completed_successfully`. Per creare
  le immagini dai sorgenti occorre anche una copia del repository
  (`git clone https://github.com/splattner/openzev.git`).
- Per Kubernetes servono un cluster, `helm`, `kubectl`, una banca dati PostgreSQL (versione 14 o
  successiva) e un’istanza Valkey (o Redis). Entrambe devono essere raggiungibili dal cluster.
- Per un’istanza pubblica servono un nome di dominio, la terminazione TLS (proxy inverso o Ingress
  con certificato) e un account SMTP per la posta in uscita.
- Familiarità di base con il terminale
- Un moderno browser web

## Demo e sviluppo locale

Dalla cartella principale del repository avvii la demo e carichi i dati di esempio. Per Podman
anteponga al comando `COMPOSE_CMD="podman compose"`.

```bash
scripts/start-demo-environment.sh
```

Se necessario, lo script crea `backend/.env` a partire dall’esempio per lo sviluppo. Con
`DEBUG=False` rifiuta di caricare i dati di esempio. Nella demo HTTP locale il file
di override di Compose imposta `NUM_PROXIES=0` per ignorare le intestazioni inoltrate.

Lo script usa OpenSSL e salva le password e il nome univoco del progetto in `.db-secrets-demo`.
Prima di avviarlo arresti eventuali demo sulla porta 8080. Per fermare questa demo usi

```bash
(
  unset COMPOSE_PROJECT_NAME OPENZEV_DB_SECRETS_DIR
  docker compose --env-file .db-secrets-demo/compose.env -f docker-compose.yml -f docker/compose.demo.yml stop
)
```
Per vedere subito le modifiche al codice usi lo stack di sviluppo.

```bash
cd /path/to/openzev
docker compose -f docker-compose.dev.yml up -d --build
```

Attenda qualche secondo che i servizi si avviino. Può quindi accedere ai seguenti indirizzi.

- **Frontend (UI):** http://localhost:8080 (stack di sviluppo: http://localhost:5173)
- **API di backend:** http://localhost:8080/api/v1/ (stack di sviluppo: http://localhost:8001/api/v1/)
- **Banca dati:** localhost:5432 (PostgreSQL, solo stack di sviluppo)
- **Broker messaggi:** localhost:6379 (Valkey, solo stack di sviluppo)

Per fermare lo stack di sviluppo:

```bash
docker compose -f docker-compose.dev.yml down
```

**Non usi mai questi due ambienti per dati reali.** Entrambi funzionano con `DEBUG=True` e le
password degli account demo sono di dominio pubblico.

## Produzione con Docker Compose

Ogni release include un file `docker-compose.yml` pronto all’uso che avvia le immagini pubblicate di
openZEV. Sul server non occorre compilare nulla. L’applicazione (`app`, con nginx che serve il
frontend e inoltra `/api/` a Django/gunicorn nello stesso container), un worker Celery, un solo
processo di pianificazione Celery Beat, PostgreSQL e Valkey girano sullo stesso host. L’unica porta
pubblicata è `127.0.0.1:8080`, accessibile solo in locale. PostgreSQL e Valkey sono raggiungibili
solo sulla rete Compose. Le immagini sono firmate con cosign e corredate di una distinta dei
componenti software (SBOM).

Mantenga la cache Valkey condivisa di Compose. L’API e i worker Celery la usano per le
richieste di registrazione e di reimpostazione della password, le prenotazioni e i limiti
di frequenza. Devono avere gli stessi valori di `CACHE_URL` e `SECRET_KEY`.

### 1. Scaricare i file della release

Dalla [pagina delle release](https://github.com/splattner/openzev/releases) scelga la versione più
recente e scarichi `docker-compose.yml` e `env.production.example` in una cartella vuota.

```bash
mkdir openzev && cd openzev
VERSION=vX.Y.Z   # tag della versione più recente
curl -LO https://github.com/splattner/openzev/releases/download/$VERSION/docker-compose.yml
curl -LO https://github.com/splattner/openzev/releases/download/$VERSION/env.production.example
```

Usi il file Compose della release desiderata e rimuova `OPENZEV_VERSION` dalla shell e da `.env`.
Le vecchie immagini non includono i comandi di configurazione della banca dati.
**Se ha già dei dati**, segua prima la [procedura di aggiornamento](12-troubleshooting.md#aggiornare-postgresql).

### 2. Configurare `.env`

```bash
umask 077
cp env.production.example .env
```

Compili tutti i campi. Gli esempi presuppongono che l’istanza sia raggiungibile all’indirizzo
`https://zev.example.ch`. Per impostazione predefinita la porta del frontend è esposta
sull’interfaccia di loopback (`127.0.0.1:8080`) per un proxy TLS sullo stesso host. Il [passo
4](#4-configurare-laccesso-https) descrive anche il caso di una rete privata di container.

| Impostazione | Esempio | Note |
|---|---|---|
| `SECRET_KEY` | *(da generare, si veda sotto)* | Necessaria per le firme di Django |
| `JWT_SIGNING_KEY` | *(da generare separatamente)* | Necessaria per i token di accesso e di rinnovo. [Istruzioni per l’aggiornamento](#rotazione-delle-chiavi-di-firma) |
| `DJANGO_ADMIN_ENABLED` | `False` | Lasci disattivata l’amministrazione separata di Django. Quando entra in vigore l’obbligo per gli account con privilegi, `/admin/` restituisce 404. Usi le pagine della piattaforma. |
| `API_DOCS_ENABLED` | `False` | Disattiva Swagger UI e ReDoc. Attivarli **può comportare rischi**. Entrambe le pagine eseguono l’ultima versione di script provenienti da una CDN pubblica. Questi script potrebbero agire a nome dell’utente autenticato che apre la pagina. |
| `ALLOWED_HOSTS` | `zev.example.ch` | Nomi host separati da virgole, senza protocollo né porta |
| `CSRF_TRUSTED_ORIGINS` | `https://zev.example.ch` | Origine pubblica completa. La imposti anche se CORS rimane vuoto |
| `TRUSTED_PROXY_CIDRS` | Si veda [Riservare gli indirizzi dei proxy](#riservare-gli-indirizzi-dei-proxy) | Obbligatorio per Compose. Indichi solo gli indirizzi effettivi dei proxy e l’indirizzo di loopback. |
| `CORS_ALLOWED_ORIGINS` | *(vuoto)* | Lasci vuoto il campo. nginx serve l’interfaccia utente e l’API dalla stessa origine |
| `FRONTEND_URL` | `https://zev.example.ch` | Identifica l’emittente dei JWT e serve per i link nelle e-mail e i reindirizzamenti |
| `SECURE_HSTS_SECONDS` | `0` | Imposti questo valore prima del primo avvio e lasci HSTS disattivato sul proxy fino al passaggio 4. |
| `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_USE_TLS`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, `DEFAULT_FROM_EMAIL` | il suo account SMTP | Necessari per inviti, reimpostazione delle password ed e-mail di fatturazione — si veda [Configurazione della posta elettronica](10-email-configuration.md) |
| `JOB_FAILURE_ALERT_EMAIL` | *(vuoto)* | Casella di posta facoltativa del gestore per gli [avvisi sui processi critici](10-email-configuration.md#avvisi-per-il-gestore-dellistanza) |
| `SDAT_TRANSPORTS` | *(vuoto)* | Ritiro automatico facoltativo delle consegne per la [ricezione SDAT](05-metering-import.md#ricezione-sdat). Si vedano le [impostazioni per il gestore dell’istanza](https://github.com/splattner/openzev/blob/main/docs/specs/2026-12-sdat-transport.md#operator-contract). |
| `WEBAUTHN_RP_ID` | `zev.example.ch` | Indichi solo il nome di dominio, senza protocollo né porta. Una modifica successiva invalida tutte le passkey registrate. |
| `WEBAUTHN_ORIGIN` | `https://zev.example.ch` | Origine completa per le passkey |
| `CREDENTIAL_ENCRYPTION_KEYS` | *(da generare separatamente)* | Prima di aggiornare, configuri questa chiave per OAuth, i link di invito e i codici QR delle fatture. |
| `MFA_ENCRYPTION_KEYS` | *(da generare, si veda sotto)* | Cifra i segreti dell’autenticazione a due fattori. Senza questa impostazione nessuno può registrare un’app di autenticazione |
| `PRIVILEGED_MFA_ENFORCE_AT` | *(vuoto per applicare subito la regola)* | Data e ora con fuso orario per un’introduzione graduale. Consulti [Accesso con privilegi](11-roles-and-permissions.md#accesso-con-privilegi) prima di aggiornare. |
| `BACKUP_ENCRYPTION_KEYS` | *(da generare, si veda sotto)* | Cifra gli archivi di backup. In produzione, senza chiave openZEV crea backup solo se ha autorizzato esplicitamente i backup non cifrati con `BACKUP_REQUIRE_ENCRYPTION=False`. Consulti [Backup](18-backups.md). |
| `INTEGRATION_ENCRYPTION_KEYS` | *(facoltativa, una chiave Fernet come per `MFA_ENCRYPTION_KEYS`)* | Cifra le chiavi API inserite dai partecipanti per collegare Solar Manager. Attiva anche la funzione [Dati energetici personali](20-energy-data.md), che un amministratore può comunque disattivare. Senza questa chiave funzionano solo le fonti push e i file. |

Prima di un **aggiornamento OAuth**, verifichi che il fornitore supporti PKCE con `S256`.
Per i nuovi account è necessario `email_verified: true`, salvo se un
amministratore abilita **Consenti l’assenza dell’indicazione di verifica e-mail** per un fornitore
di fiducia che omette il campo. Prima di aggiornare un’installazione esistente, consulti i
[requisiti per l’aggiornamento di OAuth](14-admin-console.md#oauth).

Generi ogni chiave separatamente in un terminale privato con Python 3. I comandi
per l’app di autenticazione e le credenziali richiedono il pacchetto `cryptography`.
Non riporti i valori nei log, nelle richieste di assistenza o nel codice sorgente.

```bash
python3 -c "import secrets; print(secrets.token_urlsafe(50))"                               # SECRET_KEY
python3 -c "import secrets; print(secrets.token_urlsafe(50))"                               # JWT_SIGNING_KEY
python3 -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"  # MFA_ENCRYPTION_KEYS
python3 -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"  # CREDENTIAL_ENCRYPTION_KEYS
python3 -c "import base64, os; print(base64.urlsafe_b64encode(os.urandom(32)).decode())"    # BACKUP_ENCRYPTION_KEYS
```

Generi valori casuali diversi per ogni installazione. Non usi mai la password
della banca dati o una chiave di cifratura per firmare. Conservi le chiavi
in un luogo sicuro fuori dal server. La perdita di
`MFA_ENCRYPTION_KEYS` rende inutilizzabili le app di autenticazione registrate e la perdita di
`BACKUP_ENCRYPTION_KEYS` rende illeggibili i backup crittografati.

Conseguenze della perdita delle singole chiavi

| Chiave | Che cosa protegge | Conseguenze in caso di perdita |
|---|---|---|
| `BACKUP_ENCRYPTION_KEYS` | Archivi di backup **e credenziali salvate per le destinazioni** | I backup e i dati di accesso a S3 cifrati con la chiave persa diventano illeggibili. Conservi le vecchie chiavi finché esistono archivi o credenziali che ne dipendono. Creare nuovi backup non basta per cifrare nuovamente le credenziali già salvate. Consulti [Backup](18-backups.md). |
| `INTEGRATION_ENCRYPTION_KEYS` | Chiavi API di Solar Manager dei partecipanti | openZEV non può più leggere le credenziali dei collegamenti interessati e mostra **Riconnessione necessaria**. Solo i partecipanti interessati devono reinserire la chiave. Durante la rotazione (`manage.py rotate_integration_key`) mantenga le vecchie chiavi nell’elenco. |
| `MFA_ENCRYPTION_KEYS` | Segreti per l’autenticazione a due fattori (TOTP) | La chiave serve a ripristinare l’accesso con i dispositivi di autenticazione registrati. Per aprire l’archivio di backup occorre la chiave di backup. |
| `CREDENTIAL_ENCRYPTION_KEYS` | Segreti dei client OAuth, link di invito e delle fatture | La perdita blocca gli accessi e i link interessati, la rotazione e l’intero [ripristino](18-backups.md#protezione-di-oauth-e-dei-link-riutilizzabili) del backup interessato. |
| `SECRET_KEY` | Sessioni di amministrazione di Django e firme di breve durata, ad esempio per i link di reimpostazione della password | Sostituendo la chiave si invalidano queste firme. Dopo l’aggiornamento, la sostituzione di questa sola chiave mantiene valide le sessioni JWT. |
| `JWT_SIGNING_KEY` | Token di accesso e di rinnovo, anche quando un amministratore assume l’identità di un utente | Tutte le sessioni JWT terminano. Gli utenti devono accedere di nuovo. Non occorre cifrare nuovamente i dati. |

Il backend verifica la configurazione a ogni avvio. Se manca un valore obbligatorio o un’impostazione
punta ancora a un host di sviluppo, la migrazione della banca dati si interrompe con un errore come
`accounts.E003` (host), `accounts.E005` (origine attendibile) o `accounts.E006` (backend di posta
elettronica). Controlli `docker compose logs migrate`, corregga `.env` ed esegua `docker compose up -d`.

#### Segreti di PostgreSQL

Per una nuova installazione esegua questi comandi una sola volta accanto al file Compose.
Se la cartella esiste già, si fermi e verifichi quali credenziali usa la banca dati.

```bash
(
  set -e
  umask 077
  mkdir .db-secrets
  for role in openzev openzev_migrate openzev_runtime; do
    openssl rand -hex 32 > ".db-secrets/$role"
    chmod 0444 ".db-secrets/$role"
  done
)
```

Mantenga privata la cartella (permessi `0700`, senza ACL aggiuntive). I singoli file devono essere
leggibili dai container senza privilegi di root. Protegga l’accesso a Docker e conservi una copia
sicura dei tre file. Non salvi le password in `.env` o nel repository.

- `openzev` amministra il cluster e configura i ruoli.
- `openzev_migrate` possiede le tabelle e modifica lo schema.
- `openzev_runtime` accede ai dati per l’applicazione, Celery, i controlli, i backup e i ripristini.

#### Proxy per le connessioni in uscita

Per accedere tramite OAuth o scaricare le tariffe occorrono connessioni dirette. Se per la
richiesta è configurato `HTTP_PROXY` o `HTTPS_PROXY` oppure è impostato `ALL_PROXY`, la richiesta
viene bloccata a meno che l’host non rientri in `NO_PROXY`. In caso di blocco, nei log compare
`proxy_required`. Le variabili in minuscolo hanno la precedenza. Se Docker imposta `no_proxy`,
aggiorni anche quell’elenco.

Se le regole di rete consentono l’accesso diretto, aggiunga a `NO_PROXY` nell’app gli host degli
endpoint token e userinfo e quelli delle tariffe. Includa anche le destinazioni dei
reindirizzamenti per le tariffe. Per gli aggiornamenti programmati configuri sul worker le stesse
eccezioni relative alle tariffe.

Separi i nomi degli host con virgole. Ogni voce comprende anche i sottodomini, quindi
`example.org` copre `login.example.org`. In questo contesto Python non supporta gli intervalli
CIDR né i caratteri jolly come in `*.example.org`.

#### Caricamento dei documenti per i partecipanti

openZEV verifica localmente la struttura di ogni PDF caricato dal gestore.
Il modulo accetta al massimo 10 MiB. Per ridurre il limite sul server imposti
`INBOX_MAX_UPLOAD_BYTES`. Consenta 11 MiB sul proxy inverso per includere
i campi del modulo. Per impostazione predefinita ogni account può effettuare
sei caricamenti al minuto (`INBOX_UPLOAD_THROTTLE_RATE=6/minute`).

Per richiedere anche una scansione antivirus, monti in ogni container web
la directory del socket Unix di un servizio ClamAV locale fidato.
Conceda l’accesso all’utente web, imposti `INBOX_CLAMD_SOCKET` sul percorso
assoluto del socket nel container e ricrei i container web. Aggiorni le firme,
consenta scansioni fino al limite di caricamento, protegga file, log e risultati
e disattivi l’invio a servizi esterni. Se la scansione fallisce, il documento
non viene consegnato. Lasci vuota l’impostazione per usare solo i controlli PDF.

#### Log dell’applicazione

Dopo una modifica delle impostazioni dei log, ricrei i container dell’API, del worker e del
servizio di pianificazione.

| Impostazione | Valore predefinito | Valori accettati |
|---|---|---|
| `LOG_LEVEL` | `INFO` | `DEBUG`, `INFO`, `WARNING`, `ERROR`, `CRITICAL` |
| `LOG_FORMAT` | `json` in produzione, `plain` con `DEBUG=True` | `json`, `plain` |

Se usa una release, esegua `docker compose logs --no-log-prefix app worker beat`. Raccolga sia
stderr (log dell’applicazione) sia stdout (accessi). Configuri il sistema di raccolta per righe JSON
(JSONL) con campi annidati secondo l’Elastic Common Schema. I comandi di avvio possono produrre
anche testo semplice. Mantenga il livello `INFO` per vedere le richieste riuscite, la generazione
delle fatture e gli invii.

Cerchi la fattura tramite `openzev.invoice_id`, poi segua `http.request.id` nei log del worker. Per
i nuovi tentativi usi `openzev.task_id`. Gli ID generati dal server corrispondono direttamente a
quelli del registro di audit. Gli ID del client, compresi gli UUID, compaiono con il prefisso
`sha256-` seguito dalle prime 32 cifre esadecimali dell’impronta SHA-256 dell’ID originale.

La versione di nginx inclusa usa sempre JSONL. Controlli `nginx.access` per gli errori del proxy e
`openzev.completed=false` per i trasferimenti incompleti. Per proteggere i dati delle richieste, i
messaggi di errore nativi del server sono disattivati. Non sono quindi disponibili gli errori dei
socket e altri dettagli sugli errori del proxy. Configuri separatamente i proxy esterni per
escludere percorsi, parametri di ricerca e intestazioni. Limiti l’accesso e la durata di
conservazione dei log perché possono contenere ID di account e comunità. In produzione disattivi
l’invio di e-mail alla console.

#### Metriche private di Prometheus

Le metriche sono disattivate per impostazione predefinita. **Chiunque possa raggiungere l’endpoint
può leggere i totali dell’istanza per l’insieme delle comunità.** Limiti l’accesso ai servizi di
raccolta delle metriche. Non esponga la porta tramite mappature sull’host, proxy pubblici o
Ingress.

Imposti `METRICS_ENABLED=true` nel file delle variabili d’ambiente e ricrei il container web. In
sviluppo imposti la variabile nella shell da cui esegue Compose. Configuri Prometheus per
raccogliere le metriche di un solo exporter per installazione sulla rete privata. Nello stack con
frontend e backend separati usi `backend:9100`. Per lo stack della release usi la configurazione
seguente. Se ha personalizzato `METRICS_PORT` o `METRICS_PATH` (per impostazione predefinita
`/metrics`), adegui anche la configurazione di Prometheus.

```yaml
scrape_configs:
  - job_name: openzev
    scrape_interval: 30s
    scrape_timeout: 10s
    static_configs:
      - targets: ["app:9100"]
```

Configuri avvisi sia per `up{job="openzev"} == 0` sia per
`openzev_metrics_collection_success{job="openzev"} == 0`. Il primo segnala un tentativo di
raccolta non riuscito. Il secondo segnala valori mancanti anche in caso di risposta HTTP 200. Per
gli errori di consegna usi `openzev_invoice_emails{status="failed"}`. Se un nuovo tentativo
riesce, la fattura non figura più tra gli invii non riusciti. `status="unknown"` conta le e-mail
che potrebbero essere arrivate nonostante l’interruzione dell’invio. Consulti il [riferimento
delle
metriche](../../specs/2026-09-observability-logging-and-metrics.md#7-private-prometheus-exporter-phase-2a).

#### Avvisi di sicurezza

Carichi le [regole facoltative](https://github.com/splattner/openzev/blob/main/deploy/prometheus/README.md)
in Prometheus e configuri Alertmanager. Esegua una prova con dati sintetici
e un destinatario isolato. Verifichi gli avvisi nel
[registro di audit della piattaforma](14-admin-console.md#registro-di-audit).
Segnali subito gli avvisi critici al responsabile della gestione degli incidenti.
Definisca scadenze separate per le copie esterne protette. La pulizia locale
dei dati non le elimina.

#### Metriche delle richieste, delle attività e della pianificazione

Per includere le [metriche del carico di
lavoro](../../specs/2026-09-observability-logging-and-metrics.md#73-workload-metrics-phase-2b),
imposti anche `METRICS_WORKLOADS_ENABLED=true` e ricrei i container web, worker e Beat. L’endpoint
web include la latenza HTTP, il numero di richieste e i rifiuti dovuti al superamento dei limiti
di frequenza. Per monitorare i tentativi di esecuzione delle attività e il servizio di
pianificazione, aggiunga `worker:9100` e `beat:9100` alle destinazioni private. Raccolga le
metriche di ogni replica. Solo l’endpoint web include gli indicatori relativi all’intera istanza.

Compose memorizza i contatori nella memoria condivisa. Se la scrittura non riesce o lo spazio sta
per esaurirsi, l’exporter web segnala `openzev_metrics_collection_success{collector="workload"}
0`. La raccolta non riesce per gli endpoint dedicati esclusivamente al carico di lavoro. Verifichi
i permessi e la memoria disponibile. Se necessario aumenti lo spazio riservato alla memoria
condivisa, poi riavvii il servizio interessato. Il riavvio azzera i contatori della replica.

Calcoli la frequenza per ogni destinazione prima di sommare i risultati delle repliche. Ad
esempio, la seguente query indica per ogni vista il numero di errori del server al secondo negli
ultimi cinque minuti.

```promql
sum by (view) (rate(openzev_http_request_duration_seconds_count{status=~"5.."}[5m]))
```

Controlli la disponibilità delle destinazioni e configuri un avviso se la condizione `time() -
openzev_celery_beat_last_tick_timestamp_seconds > 60` o
`absent(openzev_celery_beat_last_tick_timestamp_seconds)` persiste dopo l’avvio. Se personalizza
l’intervallo di pianificazione, adegui la soglia.

#### Riservare gli indirizzi dei proxy

Scelga indirizzi stabili **prima del primo avvio**. Se il proxy TLS è sull’host di un
server dedicato, crei `docker-compose.override.yml` accanto al file Compose della release.
Scelga una sottorete libera. In questo esempio il proxy raggiunge nginx tramite il
gateway `172.20.0.1`. In `.env` imposti `TRUSTED_PROXY_CIDRS=127.0.0.1,172.20.0.1`.

```yaml
networks:
  default:
    ipam:
      config:
        - subnet: 172.20.0.0/24
          gateway: 172.20.0.1
          ip_range: 172.20.0.128/25
```

Se crea **frontend e backend separati dai sorgenti**, aggiunga questo blocco allo
stesso file. L’indirizzo del frontend resta fuori dall’intervallo di assegnazione
dinamica. Imposti `TRUSTED_PROXY_CIDRS=127.0.0.1,172.20.0.1,172.20.0.5` in `backend/.env`.

```yaml
services:
  frontend:
    networks:
      default:
        ipv4_address: 172.20.0.5
```

Con `docker compose create` prepari rete e container senza avviarli. Verifichi il gateway
con `docker network inspect openzev_default`, sostituendo `openzev` con il nome del progetto.
Se usa questo file di override e specifica i file con `-f`, aggiunga
`-f docker-compose.override.yml` per ultimo a ogni comando. Se il proxy TLS è in un
container, riservi il suo indirizzo sulla rete privata nella configurazione del proxy.
Usi questo indirizzo al posto del gateway dell’host. Prima di pubblicare il servizio
segua il [passo 4](#4-configurare-laccesso-https).

### 3. Avviare lo stack

```bash
docker compose config --images
docker compose run --rm --no-deps bootstrap python compose_postgres.py check
docker compose up -d
docker compose ps -a
```

Verifichi che le immagini corrispondano alla release e si fermi in caso di errore.
`check` controlla i file prima dell’inizializzazione. Quando PostgreSQL è pronto, `bootstrap`
configura i ruoli e `migrate` applica le migrazioni e assegna i diritti. Entrambi devono terminare
con codice 0 prima che si avviino gli altri servizi. In caso di errore consulti
`docker compose logs bootstrap migrate`, corregga la causa e ripeta `docker compose up -d`.

#### Riavvii e stato dei servizi

Ogni servizio permanente si riavvia automaticamente dopo un arresto imprevisto o il riavvio di Docker o del
server. Uno stack arrestato con `docker compose stop` resta fermo fino all’esecuzione di
`docker compose up -d`. Per il riavvio automatico anche Docker deve avviarsi all’accensione del
server (`sudo systemctl enable docker` sulla maggior parte dei server Linux). Con Podman abiliti il
servizio `podman-restart` e verifichi che la versione installata supporti la regola
`unless-stopped`.

`docker compose ps` mostra lo stato di `app`:

| Stato | Significato |
|---|---|
| `Up … (healthy)` | Il controllo locale raggiunge openZEV e la banca dati. Verifichi separatamente il proxy HTTPS pubblico. |
| `Up … (health: starting)` | Migrazioni concluse. Si attende il primo controllo riuscito |
| `Up … (unhealthy)` | Il container è in esecuzione ma le richieste non vanno a buon fine. Controlli `docker compose logs app db`. Docker non riavvia un container per il solo fatto che il controllo dello stato non è riuscito |
| `Restarting` | Il container si arresta di continuo, di solito per un errore di configurazione. Controlli `docker compose logs app` |

Il controllo viene eseguito una volta al minuto e viene visualizzato nel registro di accesso come
`oauth-providers-public`.

L’arresto o l’aggiornamento dello stack può richiedere fino a cinque minuti. Il worker termina
prima l’operazione in corso, ad esempio la generazione di un gruppo di fatture, l’invio di
un’e-mail o un backup.

### 4. Configurare l’accesso HTTPS

Con `DEBUG=False` i cookie di accesso e CSRF sono contrassegnati come `Secure` e i browser li
inviano solo tramite HTTPS. La configurazione di produzione reindirizza le richieste HTTP a HTTPS
(`SECURE_SSL_REDIRECT=True`). Per un’istanza pubblica occorre quindi la terminazione TLS.

Un proxy installato sull’host raggiunge l’applicazione all’indirizzo `http://127.0.0.1:8080`. Se
il proxy è in un container, lo colleghi ad `app:8080` tramite una rete privata di container e
rimuova la pubblicazione della porta sull’host. Con frontend e backend separati usi
`frontend:8080`. Riservi l’accesso a questa porta al proxy TLS. Il proxy deve sovrascrivere
`X-Forwarded-For` con l’IP del client connesso (senza porta) e `X-Forwarded-Proto` con lo
schema esterno (`https` per HTTPS). Inoltri `Host` e `Authorization` senza modificarli.

**Imposti `TRUSTED_PROXY_CIDRS` prima di avviare Compose.** Gli stack Compose di
produzione impostano `NUM_PROXIES=2`. nginx aggiunge all’indirizzo del client quello
del proxy che lo contatta. openZEV verifica entrambi i proxy prima di usare l’IP del
client per il registro di audit e i limiti di richieste o di accettare lo schema HTTPS.
Separi con virgole gli IP o le reti CIDR dedicate ai proxy. Indichi gli indirizzi IPv4
mappati in IPv6 come semplici IPv4. Includa `127.0.0.1` per il controllo locale dello
stato e per nginx nel container fullstack.

| Installazione | Esempio di `TRUSTED_PROXY_CIDRS` |
|---|---|
| Fullstack della release o dai sorgenti, proxy sull’host con gateway `172.20.0.1` | `127.0.0.1,172.20.0.1` |
| Fullstack, proxy TLS in un container privato con IP `172.21.0.5` | `127.0.0.1,172.21.0.5` |
| Container separati con il proxy sull’host e nginx del frontend su `172.20.0.5` | `127.0.0.1,172.20.0.1,172.20.0.5` |
| Container separati con il proxy privato e nginx del frontend indicati sopra | `127.0.0.1,172.21.0.5,172.20.0.5` |

Verifichi l’indirizzo di origine osservato a ogni passaggio. Può differire dal gateway
mostrato da `docker network inspect`, soprattutto in modalità rootless. Ogni indirizzo
elencato è considerato attendibile a ogni passaggio. Si fidi del gateway solo su un host
dedicato, se nessun processo non attendibile può raggiungere la porta tramite il gateway.
Altrimenti isoli il proxy su una rete privata. Non includa un’intera rete condivisa.
Senza elenco l’applicazione non si avvia. Un indirizzo errato o un’intestazione mancante
possono causare reindirizzamenti ciclici.

Apra l’app all’indirizzo pubblico `https://`. Usi `SECURE_SSL_REDIRECT=False` solo
per una prova locale in un ambiente isolato.

Aggiorni insieme il frontend e l’API. Inoltri l’intestazione `Origin` senza
modificarla. Dopo l’aggiornamento, ricarichi le schede aperte e riavvii gli
accessi OAuth in sospeso.

Tutti i siti che possono impostare cookie per il dominio principale devono
essere attendibili. Per `accounts.W003`, confronti `FRONTEND_URL` con
`CSRF_TRUSTED_ORIGINS`. Ometta spazi, percorsi, barre finali e porta 443.
Per `csrf_origin` o `csrf_referer` nei log, verifichi anche l’origine del
browser e lo schema HTTPS inoltrato dal proxy. Per `csrf_cookie` o
`csrf_token`, verifichi le impostazioni dei cookie.

**HSTS sul proxy HTTPS.** Lasci `SECURE_HSTS_SECONDS=0` in Django.
Se modifica `.env`, ricrei i container con `docker compose up -d`. Verifichi i
reindirizzamenti, il rinnovo del certificato e l’accesso, poi tolga i simboli
di commento dalle righe HSTS del suo proxy negli esempi seguenti. Verifichi che
le pagine HTTPS, i file statici, le risposte API e le pagine di errore contengano
una sola intestazione `Strict-Transport-Security` con `max-age=300`. Solo allora
aumenti il valore a `31536000` (un anno).

Lasci disattivato il precaricamento. Attivi `includeSubDomains` solo se tutti i
sottodomini attuali e futuri supportano HTTPS. Per revocare HSTS invii `max-age=0`
tramite HTTPS. Se rimuove solo l’intestazione, il browser conserva la regola fino
alla scadenza. Può restare in vigore la regola di un dominio superiore.

**Caddy** ottiene e rinnova il certificato da solo. Con Caddy installato sullo stesso host, questo è
l’intero `Caddyfile`:

```caddyfile
zev.example.ch {
    # header Strict-Transport-Security "max-age=300"
    reverse_proxy 127.0.0.1:8080
}
```

Se esegue Caddy in un container dello stesso progetto Compose, lo colleghi alla stessa rete privata,
rimuova la mappatura `ports` dell’applicazione e lo faccia puntare al servizio con
`reverse_proxy app:8080`.

**Traefik** (v2 o v3) instrada le richieste in base alle etichette dei container. L’esempio
presuppone che il provider Docker, un punto di ingresso HTTPS e un resolver per i certificati
siano già operativi. Aggiunga `docker-compose.override.yml` accanto a `docker-compose.yml`.
Compose combina automaticamente i due file. La configurazione seguente collega `app` alla rete di
Traefik e rimuove la pubblicazione della porta `8080`. Si accede così all’applicazione solo
tramite Traefik.

```yaml
services:
  app:
    ports: !reset []            # richiede Docker Compose 2.24 o successivo
    networks:
      - default
      - proxy
    labels:
      - traefik.enable=true
      - traefik.docker.network=proxy
      - traefik.http.routers.openzev.rule=Host(`zev.example.ch`)
      - traefik.http.routers.openzev.entrypoints=websecure
      - traefik.http.routers.openzev.tls.certresolver=letsencrypt
      # - traefik.http.middlewares.openzev-hsts.headers.stsseconds=300
      # - traefik.http.routers.openzev.middlewares=openzev-hsts
      - traefik.http.services.openzev.loadbalancer.server.port=8080

networks:
  proxy:
    external: true              # rete a cui è collegato Traefik
```

Sostituisca `proxy`, `websecure` e `letsencrypt` con i nomi della rete, del punto di ingresso e
del resolver configurati in Traefik e `zev.example.ch` con il suo dominio. Con le versioni
precedenti di Compose, elimini la riga `ports` e rimuova manualmente la mappatura
`127.0.0.1:8080:8080` da `docker-compose.yml`.

Riservi l’IP di Traefik sulla rete esterna `proxy` nella configurazione di Traefik.
Lasci `forwardedHeaders.insecure` disattivato ed escluda le origini non attendibili
da `forwardedHeaders.trustedIPs`. Confronti gli indirizzi degli eventi di audit
`auth.login` per accessi da due reti diverse. Chi condivide l’IP pubblico condivide
anche il limite di richieste. In un ambiente di prova isolato, verifichi che il registro
riporti l’IP di origine anche se la richiesta inviata al proxy TLS contiene un
`X-Forwarded-For` diverso. In caso di [reindirizzamenti ciclici o limiti condivisi](12-troubleshooting.md#errori-429-condivisi)
controlli gli avvisi `proxy-chain-rejected` del backend. Per altre configurazioni consulti il
[riferimento sui proxy inversi](../../../charts/openzev/README.md#reverse-proxies-and-num_proxies).

Preservi l’intestazione `Cache-Control: private, no-store` di openZEV. Escluda dalla cache
del proxy o della CDN l’API (`/api/`), l’amministrazione facoltativa (`/admin/`) e le pagine
con token, compresi errori e reindirizzamenti. Per `/i/`, `/join/`, `/signin/`, `/verify-email`,
`/reset-password`, `/confirm-email-change` e `/oauth/callback` ignori le differenze tra
maiuscole e minuscole. Può conservare in cache per un anno i file con hash sotto `/assets/`.

> **Protegga i file multimediali.** La configurazione di produzione fornita non espone `/media/`.
> Anche se usa proxy o sistemi di archiviazione personalizzati, impedisca l’accesso diretto alle
> fatture e agli archivi ZIP esportati. openZEV gestisce i download tramite l’API. Chi dispone di un
> [link valido alla fattura del
> partecipante](02-zev-setup.md#accesso-del-partecipante-tramite-fattura) può anche scaricare la
> fattura senza accedere al proprio account.

### 5. Creare il primo account amministratore

Segua le istruzioni per la [creazione del primo account
amministratore](#creazione-del-primo-account-amministratore).

### 6. Eseguire il backup e aggiornare

**Per gli account con privilegi sono richiesti subito due fattori per impostazione predefinita.** Prima di aggiornare, [verifichi l’accesso, il recupero e la sostituzione delle chiavi](11-roles-and-permissions.md#accesso-con-privilegi). Per introdurre la regola gradualmente, imposti lo stesso valore fisso di `PRIVILEGED_MFA_ENFORCE_AT` su ogni server prima del primo riavvio.

Prima di eseguire l’aggiornamento, verifichi le [impostazioni del proxy in
uscita](#proxy-per-le-connessioni-in-uscita) e conservi un [backup verificato per tornare alla
versione precedente](18-backups.md#aggiornamento-e-ritorno-alla-versione-precedente).

#### Rotazione delle chiavi di firma

**Prima dell’aggiornamento**, aggiunga una nuova `JWT_SIGNING_KEY` come indicato
al [passo 2](#2-configurare-env). Mantenga la `SECRET_KEY` se è robusta e sa
come è stata generata. Ogni chiave di firma richiede almeno 32 byte casuali.
Vanno bene anche 32 byte casuali già codificati in Base64 o in esadecimale.
Conservi la password della banca dati e le chiavi di cifratura.

Imposti i valori direttamente. openZEV non risolve più i riferimenti `$VARIABLE`
per queste chiavi. Nel file `.env` di Compose racchiuda tra apici singoli i
valori contenenti `$` per evitare che Compose li interpreti come variabili.

1. Pianifichi una finestra di manutenzione e chieda agli utenti di salvare il lavoro.
   Blocchi il traffico, attenda la fine delle richieste in corso e arresti i vecchi
   processi applicativi. Il primo aggiornamento termina tutte le sessioni JWT,
   compresi i token Bearer e quelli dell’amministratore conservati durante
   l’accesso con l’identità di un altro utente.
2. Ricrei insieme tutti i processi Django con le stesse chiavi e lo stesso
   `FRONTEND_URL`, compresi i worker, Beat e l’eventuale esportatore di metriche.
   - **Compose** — esegua `docker compose up -d`. `docker compose restart` mantiene il vecchio ambiente.
   - **Kubernetes** — segua le [istruzioni di aggiornamento del chart](../../../charts/openzev/README.md#django-and-jwt-signing-keys).
3. Verifichi l’accesso e il rinnovo dei token prima di riaprire il traffico.

Segua la stessa procedura per la rotazione. Cambiando `JWT_SIGNING_KEY` o
l’emittente, le sessioni JWT terminano subito. Sostituisca separatamente
`SECRET_KEY` per le firme di Django. Se entrambe le chiavi potrebbero essere
state divulgate, le sostituisca entrambe. Le chiavi API restano valide.
[Revochi quelle che non riconosce](16-api-keys.md#revoca-di-una-chiave).

**Ritorno alla versione precedente.** La modifica non richiede migrazioni della
banca dati. Prima di avviare una versione precedente compatibile che firma i JWT
con `SECRET_KEY`, generi una nuova `SECRET_KEY`. La vecchia chiave potrebbe
rendere di nuovo validi i token non ancora scaduti.

#### Altri requisiti per l’aggiornamento

Se usa una cache HTTP condivisa, applichi le [esclusioni dalla cache](#4-configurare-laccesso-https)
prima dell’aggiornamento.

**Aggiornamento da Compose con un solo passaggio.** Prima di aggiornare, faccia
sovrascrivere al proxy TLS **entrambe** le intestazioni `X-Forwarded-For` e
`X-Forwarded-Proto`. In caso contrario il client potrebbe scegliere l’IP usato per
l’audit e i limiti di richieste. Imposti [`TRUSTED_PROXY_CIDRS`](#4-configurare-laccesso-https)
e `NUM_PROXIES=2` nel file di ambiente. Aggiorni insieme il file Compose e le immagini.
La definizione del servizio ha la precedenza sul numero di proxy e include il nuovo
controllo dello stato. Per tornare alla versione precedente ripristini insieme i vecchi
file e le immagini. Gli eventi di audit già registrati conservano gli indirizzi originali.

Se occorre cambiare la sottorete gestita da Compose, pianifichi un’interruzione.
Dopo il backup e la conclusione dei processi in coda, esegua `docker compose down`
con i vecchi file **senza `-v`** per conservare i volumi. Mantenga i nomi del progetto
e dei volumi. [Riservi gli indirizzi dei proxy](#riservare-gli-indirizzi-dei-proxy)
nella nuova configurazione, scarichi o crei le immagini ed esegua `docker compose create`.
Verifichi il gateway e gli indirizzi dei proxy prima di eseguire `docker compose up -d`.
Per ripristinare la vecchia sottorete segua la stessa procedura.

Verifichi chi può leggere gli indirizzi e per quanto tempo restano disponibili. I nuovi
eventi possono mostrare l’IP del client al posto di quello del proxy. Gli amministratori
vedono tutti gli eventi. I gestori e gli utenti con accesso in lettura vedono gli indirizzi
negli eventi delle loro comunità. Le esportazioni del registro omettono gli IP. La pulizia
automatica li cancella dopo `PRIVACY_AUDIT_NETWORK_RETENTION_DAYS` giorni (365 per
impostazione predefinita, 0 per conservarli).

**Quando passa ai nuovi link**, aggiorni insieme frontend, API e tutti i worker. Inoltri
l’intestazione `Authorization`. Escluda le pagine di accesso e le risposte API pubbliche dalle
cache condivise, elimini le copie già salvate e ricarichi le schede aperte. I vecchi codici QR
restano validi e i PDF già consegnati conservano il proprio codice. Per mantenere validi i nuovi
link, torni solo a versioni che supportano i link con `#` e le relative richieste API.

Se il reverse proxy richiede l’autenticazione HTTP Basic, prima dell’aggiornamento verifichi
le regole per `/api/v1/public/invoices/`. Le richieste di fatture, grafici e PDF usano già
`Authorization` per il link alla fattura. Non possono inviare anche le credenziali Basic
nella stessa intestazione.

**Password durante l’aggiornamento.** Anche le password impostate da script con
`createsuperuser` richiedono almeno 15 caratteri. Le versioni precedenti a volte
eliminavano gli spazi iniziali e finali. Se l’accesso non riesce, riprovi senza
questi spazi. Dopo il ritorno a una versione precedente potrebbe essere necessario
reimpostare via e-mail le nuove password contenenti questi spazi. Le sessioni e i
link di accesso revocati restano invalidi.

**In produzione è necessario PostgreSQL.** Con `DEBUG=False`, prima di aggiornare imposti
`DATABASE_URL` su un URL `postgres://` o `postgresql://`. Compose lo fa automaticamente. Con Helm
usi `database.url` o il Secret esistente della banca dati. Nessuna delle due immagini
dell’applicazione include più il driver MySQL.

**E-mail di registrazione e reimpostazione della password.** I worker Celery delle versioni
precedenti scartano la nuova attività di invio. Durante l’aggiornamento con Compose o Helm,
blocchi le richieste a `/api/v1/auth/register/` e `/api/v1/auth/password-reset/` sul proxy
fino al completamento delle migrazioni e dell’aggiornamento di tutti i worker. Verifichi
che le impostazioni SMTP, `FRONTEND_URL` e l’eventuale impostazione per la registrazione
autonoma coincidano per i worker e l’API.

**Recupero degli invii di fatture per e-mail.** Prima di un aggiornamento che comprende
`invoices.0036`, attenda la conclusione dei processi di fatturazione in coda. Il primo controllo
di recupero considera anche le vecchie fatture. Se l’ultima voce del registro e-mail indica che
l’invio è avvenuto al momento dell’approvazione o dopo e sono trascorsi almeno 30 minuti
dall’invio, openZEV contrassegna la fattura approvata come inviata, a meno che la partecipazione
non sia archiviata. Alla prima consegna il PDF salvato può così comparire in **I miei documenti**
e il partecipante può ricevere una notifica. Il controllo non invia mai una seconda e-mail con la
fattura.

**Link stampati sulle fatture.** Prima di `invoices.0040`, blocchi le nuove richieste, sospenda
le attività pianificate e attenda la conclusione dei processi di fatturazione. Arresti poi i vecchi
processi web e i worker. Un vecchio worker potrebbe sostituire un nuovo PDF con una copia che
contiene un codice revocato. L’aggiornamento può disattivare anche i codici sulle ristampe.
Annullare la migrazione non li riattiva. Cerchi `invoice_link.legacy_retired` nel
[registro di audit](14-admin-console.md#registro-di-audit) per individuare le fatture per cui
potrebbe servire un [nuovo PDF](09-invoice-management.md#revoca-di-un-link).

> **Manutenzione necessaria.** Arresti i vecchi processi di scrittura e i worker
> prima della migrazione automatica di Compose. Al posto del normale riavvio,
> per `accounts.0028`, `0029`, `0034` e `0035`–`0036` (codici di recupero MFA) segua la [procedura per la provenienza delle credenziali](../../credential-provenance-upgrade.md)
> e per `accounts.0037_protect_login_credentials` la
> [procedura per OAuth e link](18-backups.md#protezione-di-oauth-e-dei-link-riutilizzabili).
> Mantenga la versione principale di PostgreSQL.
> Il passaggio dalla 18 alla 19 richiede un [aggiornamento separato della banca dati](https://www.postgresql.org/docs/current/upgrading.html).

> **Sessioni del browser.** Per `accounts.0040_browser_session`, [arresti tutti i vecchi processi
> prima dell’aggiornamento e revochi le sessioni prima di tornare alla versione precedente](../../browser-session-upgrade.md).
> Tutti dovranno accedere di nuovo.

- Prima di emettere fatture reali, configuri i backup della banca dati **e** del volume
  `backend_media` con i PDF delle fatture (si veda [Backup](18-backups.md)).
- Al primo passaggio ai ruoli separati segua la [procedura di aggiornamento](12-troubleshooting.md#aggiornare-postgresql).
- Per gli aggiornamenti successivi legga le note della release, blocchi il traffico, attenda la fine
  delle attività ed esegua `docker compose stop app worker beat`. Esegua un backup, installi il nuovo
  file Compose, rimuova `OPENZEV_VERSION` e verifichi le immagini con `docker compose config --images`.
  Riapplichi le impostazioni di rete e le restrizioni delle porte.

  ```bash
  docker compose pull
  docker compose up -d
  ```

Se il proxy o la CDN ha memorizzato risposte private, svuoti la cache una volta arrestate
tutte le vecchie istanze del backend e di nginx.

**Se mantiene una propria copia del file Compose**, la modifica di `OPENZEV_VERSION` aggiorna
solo le immagini. Riprenda dal file `docker-compose.yml` della nuova versione le impostazioni
seguenti ed esegua `docker compose up -d`.

- Imposti `NUM_PROXIES: 2` in `app.environment` (`backend.environment` se i container
  sono separati). Questo valore ha la precedenza sul file di ambiente. Nel file di ambiente
  imposti `TRUSTED_PROXY_CIDRS` come al [passo 4](#4-configurare-laccesso-https).
- I segreti, i servizi di configurazione, le variabili e le dipendenze della banca dati.
- `restart: unless-stopped` per i servizi permanenti, compresi `db` e `valkey`.
- Il blocco `healthcheck` di `app`. Se ha modificato la porta del container, la cambi anche qui.
- `stop_grace_period: 5m` per `worker`.

Ora il container `app` si arresta se si ferma il server web o il processo dell’applicazione.
Senza una regola di riavvio rimane inattivo.

Se aggiorna una versione che includeva Redis, ora il broker e la cache usano Valkey, un server
compatibile con Redis. Il servizio Compose si chiama `valkey` anziché `redis`. Non occorre migrare
dati. Le attività in coda sono di breve durata, la cache si ricostituisce e gli URL di connessione
mantengono lo schema `redis://`. Esegua una volta `docker compose up -d --remove-orphans` per
rimuovere il vecchio container `redis`. Se gestisce una propria istanza Redis può continuare a
usarla. Su Kubernetes i valori Helm `valkey.url` e `valkey.cacheUrl` sostituiscono `redis.url` e
`redis.cacheUrl`. Le vecchie chiavi continuano a funzionare se configurate (si veda il [README del
chart](../../../charts/openzev/README.md#upgrading-from-redis)).

Con l’aggiornamento che introduce le protezioni per i link dei partecipanti, gli account
indipendenti esistenti conservano password, sessioni e chiavi API. Se l’aggiornamento avviene tra
l’inserimento della password e la verifica del secondo fattore, ripeta l’accesso dall’inizio. La
richiesta di verifica precedente non è più valida.

**Primo aggiornamento alle immagini con protezioni aggiuntive.** La porta HTTP del container passa
da 80 a 8080, sull’host viene esposta solo sull’interfaccia di loopback e i processi vengono
eseguiti con UID/GID 10001. Sostituisca il file Compose della release e aggiorni le porte degli
eventuali proxy personalizzati. Per l’accesso dalla rete locale usi il proxy HTTPS descritto sopra
al posto dell’indirizzo diretto `http://server:8080`. Le richieste HTTP vengono reindirizzate per impostazione
predefinita. Prima di pubblicare il sito verifichi le impostazioni HSTS del
[passaggio 4](#4-configurare-laccesso-https). I modelli precedenti attivano HSTS per un anno.

**Passaggio ai cookie con prefisso.** Tolga dal servizio le vecchie istanze
e aggiorni insieme frontend e backend. Ricarichi le schede aperte, acceda di
nuovo e riavvii gli accessi OAuth in corso. Se ripristina la versione precedente,
i vecchi cookie ancora validi possono tornare a funzionare. Cancelli i dati del
sito e revochi le sessioni precedenti se devono rimanere chiuse.

Usi un nome host dedicato per openZEV. Il browser invia i cookie di accesso a
tutti i percorsi di questo host. Escluda i cookie dai registri.

Esegua un backup della banca dati e dei file multimediali. Prima di cambiare la proprietà dei file
esistenti arresti tutti i processi che possono scrivervi. Per lo stack della release scaricata usi i
comandi seguenti.

```bash
docker compose stop app worker beat
docker compose pull
docker compose run --rm --no-deps --user root app chown -R 10001:10001 /app/media
docker compose up -d
docker compose ps
```

Verifichi che l’accesso tramite HTTPS, il caricamento di un file e la generazione del PDF di una
fattura funzionino. Per i comandi di migrazione dello stack creato dai sorgenti consulti [Creazione
delle immagini dai sorgenti](#creazione-delle-immagini-dai-sorgenti). Se usa Kubernetes, legga anche
la [guida all’aggiornamento del chart](../../../charts/openzev/README.md#production-hardening).

### NAS Synology (Container Manager)

Su un NAS Synology il file di release viene eseguito come *Progetto* in **Container Manager**
(chiamato *Docker* prima di DSM 7.2). È necessario DSM 7.2 o versioni successive su un modello che
supporti Container Manager.

1. In **File Station** crei una cartella per lo stack, ad esempio `docker/openzev`, e vi copi il
   file `docker-compose.yml` scaricato come descritto al [passo
   1](#1-scaricare-i-file-della-release).
2. Compili le impostazioni del [passo 2](#2-configurare-env) e le salvi in un file chiamato `.env`
   nella stessa cartella. Ad esempio, modifichi `env.production.example` sul computer e lo carichi
   con il nome `.env`. File Station nasconde i nomi che iniziano con un punto, ma il file è
   presente. Crei anche i [segreti di PostgreSQL](#segreti-di-postgresql) tramite SSH.
   Prima di creare il progetto, inserisca le [impostazioni di rete](#riservare-gli-indirizzi-dei-proxy)
   direttamente nel file Compose del progetto. Ogni processo locale che raggiunge la porta
   tramite il gateway attendibile può dichiarare l’IP del client. Usi DSM solo se può isolare
   l’accesso e sostituire entrambe le intestazioni. Altrimenti usi un container proxy su una
   rete privata con IP riservato ed elimini la pubblicazione della porta sull’host.
3. Apra **Container Manager → Progetto → Crea**, inserisca un nome come `openzev`, selezioni la
   cartella come **Percorso** e scelga di usare il file `docker-compose.yml` esistente.
   Nell’ultima schermata selezioni l’opzione per avviare il progetto e scelga **Fine**.
   DSM scarica le immagini e avvia lo stack.
4. [Crei il primo account amministratore](#creazione-del-primo-account-amministratore) nel container
   `app` del progetto. Si colleghi al NAS tramite SSH ed esegua `sudo docker compose exec app …`
   dalla cartella del progetto oppure apra un terminale sul container `app` in **Container Manager →
   Container**.

Rispetto a un normale server Linux tenga presenti i punti seguenti.

- **Porta.** Lo stack espone la porta `8080`. Se è già occupata da un altro pacchetto, modifichi la
  porta dell’host in `"127.0.0.1:8080:8080"` nel file `docker-compose.yml`, ad esempio impostando
  `"127.0.0.1:8088:8080"`. Per i passi successivi usi la nuova porta.
- **HTTPS.** Affidi a DSM la terminazione TLS. Richieda un certificato in **Pannello di controllo →
  Sicurezza → Certificato**, poi aggiunga in **Pannello di controllo → Portale di accesso → Avanzate
  → Proxy inverso** una regola da `https://zev.example.ch` (porta 443) a `http://localhost:8080`. In
  `.env` configuri `ALLOWED_HOSTS`, `CSRF_TRUSTED_ORIGINS`, `FRONTEND_URL` e le impostazioni delle
  passkey per questo indirizzo come al passo 2. Configuri il nome e l’inoltro delle porte sul
  router. Configuri il proxy per sovrascrivere entrambe le intestazioni e imposti gli indirizzi attendibili come al
  [passo 4](#4-configurare-laccesso-https).
- **Riavvii.** Al progetto si applicano le stesse [impostazioni di
  riavvio](#riavvii-e-stato-dei-servizi) degli altri server. Dopo il riavvio del NAS controlli lo
  stato in **Container Manager → Progetto**.
- **Aggiornamento.** Esegua prima un backup e segua le [indicazioni per
  l’aggiornamento](#6-eseguire-il-backup-e-aggiornare) prima di riavviare. Sostituisca
  `docker-compose.yml` con il file della nuova release e rimuova `OPENZEV_VERSION`.
  Riapplichi le impostazioni di rete e le restrizioni delle porte.
  Tramite SSH esegua `sudo docker compose pull`, poi `sudo docker compose up -d` nella cartella del
  progetto. Al primo passaggio all’UID 10001 segua anche le istruzioni per la [migrazione della
  proprietà dei file multimediali](#6-eseguire-il-backup-e-aggiornare).
- **Backup.** La banca dati e i file delle fatture si trovano in volumi Docker che gli strumenti di
  backup di DSM non includono per impostazione predefinita. Configuri le copie di sicurezza come
  descritto in [Backup](18-backups.md) e le salvi al di fuori del NAS.

### Creazione delle immagini dai sorgenti

Per creare le immagini dai sorgenti, ad esempio se ha modificato il codice o se usa una piattaforma
per cui non sono disponibili immagini precompilate, usi una copia del repository.

```bash
git clone https://github.com/splattner/openzev.git
cd openzev
git checkout vX.Y.Z   # scelga il tag della versione più recente. Il ramo main può essere instabile
umask 077
cp backend/.env.production.example backend/.env   # compili il file e crei l’override di rete come al passo 2
# Crei qui i segreti di PostgreSQL descritti al punto 2.
docker compose -f docker-compose.fullstack.yml -f docker-compose.override.yml build
docker compose -f docker-compose.fullstack.yml -f docker-compose.override.yml run --rm --no-deps bootstrap python compose_postgres.py check
docker compose -f docker-compose.fullstack.yml -f docker-compose.override.yml up -d
```

`docker-compose.fullstack.yml` crea in locale lo stesso stack della release, con un solo container
per l’applicazione, e legge `backend/.env`. Il file `docker-compose.yml` del repository crea invece
due container separati per frontend (nginx) e backend. Per entrambi valgono la [configurazione del
proxy HTTPS](#4-configurare-laccesso-https) e le [impostazioni di
riavvio](#riavvii-e-stato-dei-servizi) descritte sopra. Nello stack con due container lo stato del
servizio compare per `backend` anziché per `app`.

Per lo stack fullstack aggiunga `-f docker-compose.fullstack.yml -f docker-compose.override.yml`
a ogni comando `docker compose`. Ometta `-f docker-compose.override.yml` se ha inserito tutte le
impostazioni nel file di base.
Prima di aggiornare consulti le [indicazioni per
l’aggiornamento](#6-eseguire-il-backup-e-aggiornare). Esegua un backup della banca dati e dei file
multimediali, passi al nuovo tag, ricrei le immagini e riavvii i servizi.

Al primo aggiornamento da immagini eseguite come root, cambi la proprietà dei file dopo aver
arrestato tutti i processi che possono scrivervi. Per lo stack fullstack creato dai sorgenti usi
questi comandi.

```bash
docker compose -f docker-compose.fullstack.yml -f docker-compose.override.yml stop app worker beat
docker compose -f docker-compose.fullstack.yml -f docker-compose.override.yml build
docker compose -f docker-compose.fullstack.yml -f docker-compose.override.yml run --rm --no-deps --user root app chown -R 10001:10001 /app/media
docker compose -f docker-compose.fullstack.yml -f docker-compose.override.yml up -d
```

Per lo stack creato dai sorgenti con frontend e backend separati usi invece questi comandi.

```bash
docker compose stop backend worker beat
docker compose build
docker compose run --rm --no-deps --user root backend chown -R 10001:10001 /app/media
docker compose up -d
```

Dopo la migrazione verifichi il caricamento di file e la generazione dei PDF delle fatture.

## Produzione su Kubernetes (Helm)

Il chart Helm installa il frontend, il backend, un worker Celery, un servizio di pianificazione
Celery Beat, un Ingress e un volume per i file delle fatture. **Non** installa PostgreSQL né Valkey
(è possibile usare anche Redis). Li metta a disposizione separatamente tramite servizi gestiti o
chart dedicati.

Prima di aggiornare un’installazione esistente, verifichi se occorre
[migrare Beat](../../../charts/openzev/README.md#celery-beat) una tantum.

1. Se il namespace non esiste ancora, lo crei con `kubectl create namespace openzev`.
   Per usare un altro namespace, ne cambi il nome qui e dopo ogni `-n`.
2. Copi l’[esempio del chart](../../../charts/openzev/README.md#example-values) in `values-prod.yaml`.
   Specifichi il dominio, le origini attendibili, il dominio delle passkey, gli endpoint
   della banca dati e di Valkey, le impostazioni SMTP e l’Ingress. In produzione i
   [backup](../../../charts/openzev/README.md#backup-encryption-key) richiedono per impostazione
   predefinita una chiave. Aggiunga il riferimento al relativo Secret e, se necessario,
   quelli per le [app di autenticazione](../../../charts/openzev/README.md#two-factor-encryption-key)
   e le [integrazioni pull](../../../charts/openzev/README.md#integration-encryption-key).
3. [Generi le chiavi](#2-configurare-env) e [crei i Secret](../../../charts/openzev/README.md#use-as-a-helm-repo)
   per l’URL della banca dati, `SECRET_KEY`, `JWT_SIGNING_KEY`, la password SMTP e le chiavi
   configurate nel namespace `openzev`.
4. Installi il chart nello stesso namespace.

   ```bash
   helm repo add openzev \
     https://splattner.github.io/openzev
   helm repo update
   helm upgrade --install openzev \
     openzev/openzev -n openzev \
     --wait -f values-prod.yaml
   ```

5. [Crei il primo account amministratore](#creazione-del-primo-account-amministratore).

Prima di aggiornare, verifichi le [chiavi di firma](#rotazione-delle-chiavi-di-firma).
Arresti i vecchi pod prima delle migrazioni. Un aggiornamento
progressivo può lasciare i vecchi pod con colonne incompatibili. Per
`accounts.0028`, `0029`, `0034` e `0035`–`0036` (codici di recupero MFA) segua la [procedura per la provenienza delle credenziali](../../credential-provenance-upgrade.md).
Per `accounts.0037_protect_login_credentials` configuri lo stesso Secret per
migrazione, backend e worker e segua la
[procedura per OAuth e link](18-backups.md#protezione-di-oauth-e-dei-link-riutilizzabili).

Anche con Helm, per `accounts.0040_browser_session` segua la
[procedura di manutenzione delle sessioni](../../browser-session-upgrade.md).

Anche l’Ingress richiede TLS per i cookie `Secure`. All’avvio il backend esegue lo stesso controllo
della configurazione. Per tutti i valori del chart, compresi TLS, i Secret esistenti,
`backend.numProxies` e `backend.trustedProxyCidrs` dietro un Ingress, consulti il [README del chart](../../../charts/openzev/README.md).

Per attivare le [metriche private di Prometheus](#metriche-private-di-prometheus) usi le
[impostazioni delle metriche del
chart](../../../charts/openzev/README.md#private-prometheus-metrics). L’esportatore dispone di un
proprio servizio interno.

Se usa un PVC esistente per i file multimediali, prima di passare da file di proprietà di root
all’UID 10001 consulti la [guida all’aggiornamento del
PVC](../../../charts/openzev/README.md#media-pvc) del chart.

## Creazione del primo account amministratore

Una nuova istanza di produzione non contiene account. Per creare il primo amministratore usi
la riga di comando, poiché la pagina di accesso non offre questa possibilità. Esegua il comando
`createsuperuser` di Django nel container del backend. Le verranno chiesti il nome utente,
l’indirizzo e-mail e la password.

```bash
# Docker Compose (docker-compose.yml della versione pubblicata)
docker compose exec app python manage.py createsuperuser

# Compilazione dai sorgenti con il file docker-compose.yml per due container
docker compose exec backend python manage.py createsuperuser

# Kubernetes (release "openzev" nel namespace "openzev")
kubectl -n openzev exec -it deploy/openzev-backend -- python manage.py createsuperuser
```

L’account ottiene il ruolo di **amministratore**. Per accedere usi l’**indirizzo e-mail** al posto
del nome utente. Scelga una password unica di 15–1024 caratteri. openZEV la verifica
anche se usa uno script. Se la password è debole, openZEV non crea l’account nemmeno se
sceglie di saltare il controllo di Django. Veda [Password](11-roles-and-permissions.md#password).

Per creare l’account da uno script senza interazione, passi la password dal suo gestore di password tramite
la variabile d’ambiente esportata `DJANGO_SUPERUSER_PASSWORD`.

```bash
: "${DJANGO_SUPERUSER_PASSWORD:?Imposti ed esporti DJANGO_SUPERUSER_PASSWORD}"
export DJANGO_SUPERUSER_PASSWORD
docker compose exec -e DJANGO_SUPERUSER_PASSWORD app \
  python manage.py createsuperuser --noinput --username admin --email admin@example.ch
```

Dopo la creazione dell’account proceda come segue.

1. Apra l’istanza nel browser e acceda con l’indirizzo e-mail e la password appena inseriti.
2. Quando richiesto, registri una passkey o un’app di autenticazione, conservi i codici di
   recupero e acceda di nuovo con due fattori. Durante la fase di transizione inizi da
   **Account → Sicurezza**.
3. Crei gli altri account in **Piattaforma → Account → Utenti** oppure crei una comunità e il suo
   primo gestore con la procedura guidata in **Piattaforma → Panoramica → RCP** (si veda
   [Amministrazione della piattaforma](14-admin-console.md)).
4. **La registrazione autonoma è attiva per impostazione predefinita.** Chiunque possa raggiungere
   la pagina di accesso può registrarsi, verificare il proprio indirizzo e-mail e creare una
   comunità di cui diventa emittente e gestore. Per limitare le registrazioni, disattivi la
   funzione in **Piattaforma → Impostazioni → Funzioni** oppure [imposti la variabile
   d’ambiente](14-admin-console.md#precedenza-delle-variabili-dambiente)
   `FEATURE_ZEV_SELF_REGISTRATION_ENABLED=false` e ricrei i container dell’applicazione e del worker Celery.

Prima di aprire l’accesso verifichi che un secondo amministratore possa accedere.
Se ha perso le credenziali segua la [procedura di recupero](11-roles-and-permissions.md#accesso-bloccato).

## Account demo

Nella demo su localhost scelga **Configura più tardi** per accedere con la sola
password. Non renda pubblica la demo.

Per provare questi account, esegua `scripts/start-demo-environment.sh` o [ricarichi i dati
demo](#ripristinare-i-dati-demo). Il primo RCP è **ZEV STWEG Sonnenhof**, il secondo **ZEV
Sonnenfirma AG**. Per passare dall’uno all’altro, acceda come emittente o amministratore
immobiliare.

- Amministratore: `admin@openzev.local` / `admin1234`
- Emittente e gestore: `owner@openzev.local` / `owner1234`
- Partecipante (RCP 1): `anna@openzev.local` / `anna1234`
- Partecipante (RCP 1, appartamento 2 + posteggio con stazione di ricarica): `ben@openzev.local` / `ben1234`
- Partecipante (RCP 2): `clara@openzev.local` / `clara1234`
- Utente con accesso in lettura (RCP 1): `viewer@openzev.local` / `viewer1234`
- Amministratore immobiliare (entrambi i RCP): `manager@openzev.local` / `manager1234`
- Ex partecipante (RCP 1, traslocato): `former@openzev.local` / `former1234`
- Economia domestica congiunta (RCP 1): `household@openzev.local` / `household1234`
- Organizzazione partecipante (RCP 1): `organisation@openzev.local` / `organisation1234`
- Gestore del RCP 1 con autorizzazione esplicita e partecipante al RCP 2: `mixed@openzev.local` /
  `mixed1234`
- Utente con accesso in lettura al RCP 1 fino al 31 marzo del prossimo anno (Treuhand): `treuhand@openzev.local` /
  `treuhand1234`
- Account senza RCP, abilitato a crearne uno: `newcomer@openzev.local` / `newcomer1234`
- Invito in sospeso (accesso in lettura al RCP 2, ancora senza password): `invitee@openzev.local`

Negli esempi seguenti «l’anno scorso» indica l’anno precedente a quello di `--end-date`.

- **Cambio di emittente.** Otto Vorbesitzer (senza account di accesso) ha emesso le fatture di
  Sonnenhof fino al 30 giugno dell’anno scorso. Dal 1° luglio le emette Paula Producer.
- **Cambio di inquilino.** Maria ha lasciato l’appartamento 3 dopo il primo trimestre dell’anno
  scorso. La famiglia Muster ha ripreso lo stesso contatore. Accedendo come Maria vede solo la sua
  unica fattura. Nel frattempo Maria ha traslocato, ma la fattura riporta ancora il vecchio
  indirizzo.
- **Parti che non partecipano al RCP.** La Verwaltung Muster AG rappresenta Sonnenhof e lo
  gestisce in virtù di questo ruolo. Hans Hauswart è un contatto senza accesso.
- **Proprietari del fondo.** Nel secondo RCP ciascuna casa ha un proprietario diverso (Paula,
  Clara, Lukas). Questo ruolo non conferisce diritti di accesso.

### Esplorare la demo

- Confronti **ZEV STWEG Sonnenhof** (fatturazione trimestrale, IVA inclusa) con **ZEV Sonnenfirma
  AG** (fatturazione mensile, fasce tariffarie dettagliate e spese comuni).
- A Sonnenhof apra **Punti di misura** come gestore. Sulla riga dell’appartamento 3
  (`CH-DEMO-CONS-0004`) compare l’inquilina precedente. Sul contatore dell’officina
  (`CH-DEMO-CONS-0006`) scelga **Cronologia (20)** per cercare le locazioni precedenti.
- In **Qualità dei dati** cerchi una lacuna di 12 giorni nelle letture di un contatore di
  Sonnenhof. Se questi giorni coincidono con un periodo già fatturato, la demo non crea la lacuna.
- Acceda come Anna e apra **I miei documenti** per vedere le fatture e il conteggio annuale.

A Sonnenhof la tariffa **Netznutzung dynamisch** è collegata a una fonte di prezzi simulati. I
prezzi sono disponibili per ogni quarto d’ora dall’inizio del trimestre in cui cade `--end-date`
fino al giorno successivo a tale data. La tariffa entra in vigore dopo tutti i periodi di
fatturazione di esempio, i cui totali rimangono invariati. Il recupero è disattivato e l’URL della
fonte usa un host riservato `.invalid`. Il caricamento dei dati demo non interroga quindi alcuna
API tariffaria. Ripetendo il caricamento si conservano i prezzi salvati.

La correzione SDAT di esempio modifica due letture effettivamente fatturate e registra i valori
prima e dopo la modifica. Le fatture interessate sono segnalate per la verifica. Le fatture
sostitutive possono così mostrare gli importi ricalcolati, mentre gli originali emessi mantengono
i totali iniziali.

Se la transazione di caricamento dei dati demo non riesce, le fatture e i PDF esistenti restano
invariati. La generazione e la pulizia dei PDF avvengono separatamente dopo la conferma della
transazione nella banca dati.

### Ripristinare i dati demo

Per ricaricare il set di dati demo:

```bash
(
  unset COMPOSE_PROJECT_NAME OPENZEV_DB_SECRETS_DIR
  docker compose --env-file .db-secrets-demo/compose.env -f docker-compose.yml -f docker/compose.demo.yml exec backend python manage.py seed_demo
)
```

Il comando aggiorna le letture, le fatture, i PDF di Anna, i registri delle importazioni e delle
e-mail e gli eventi di audit. Estende la serie di prezzi simulati fino al giorno successivo a
`--end-date`. Conserva la cronologia dei prezzi salvati e le versioni dei contratti già emessi.

Per impostazione predefinita, `--end-date` corrisponde a oggi e `--start-date` all’inizio
dell’ultimo trimestre completo prima della data di fine. Entrambe le date accettano il formato
`YYYY-MM-DD`. Usi `--end-date` per riprodurre un periodo passato e `--start-date` per scegliere
una data di inizio diversa da quella predefinita.


## Configurazione iniziale

Gli esempi seguenti usano gli account demo. In produzione acceda con l’account amministratore
[creato in precedenza](#creazione-del-primo-account-amministratore). Le pagine sono le stesse,
inizialmente senza dati.

### 1. Accedere

1. Passi a http://localhost:8080 (o all’URL `https://` della sua istanza)
2. Acceda con il suo indirizzo e-mail e la password. Se ha dimenticato la password, selezioni
   [**Password dimenticata?**](12-troubleshooting.md#password-dimenticata).
3. I gestori accedono a **Panoramica**, i partecipanti al **Pannello di controllo** personale.
   Chi si è registrato autonomamente e non fa ancora parte di una comunità può configurare il
   proprio RCP. Gli altri utenti senza comunità vedono un link alle **Impostazioni account**.

![Pagina di accesso](../screenshots/01-login.png)

La password temporanea scade **24 ore dopo la creazione dell’account**. Al primo accesso
completi l’eventuale verifica a due fattori e scelga una password diversa per accedere
all’account o alla comunità. Può anche selezionare **Esci**. Se la password è scaduta,
[richieda un link per reimpostarla](12-troubleshooting.md#password-dimenticata).

Per configurare la sua comunità selezioni **Crea account**, se la [registrazione
autonoma](02-zev-setup.md#opzione-a-registrazione-autonoma) è abilitata. Se ha ricevuto un invito,
apra il link nell’e-mail, completi l’eventuale autenticazione a due fattori e imposti la password.
Per l’[accesso con privilegi](11-roles-and-permissions.md#accesso-con-privilegi)
registri una passkey o un’app di autenticazione, salvi i codici di recupero e acceda di nuovo.
Se il tempo scade prima di impostare la password, selezioni **Password dimenticata?**.

Se il controllo di sicurezza non riesce durante l’accesso tramite link
e vede la richiesta del codice,
riprovi da lì. Altrimenti riapra il link originale dell’e-mail nello stesso
browser. Se il problema persiste, chieda al gestore di verificare l’origine
configurata per il frontend.

Dopo l’accesso, **Riprova** ricarica solo l’account. Il link o il codice
potrebbero essere già stati usati. Se **Verifica disconnessione** riapre
l’account, si disconnetta di nuovo prima di lasciare il dispositivo.

Quando accede o collega un account tramite OAuth, completi l’operazione nello stesso browser,
un tentativo alla volta. Se avvia un secondo tentativo di accesso o di collegamento in un’altra
scheda, questo sostituisce il tentativo in sospeso nello stesso browser. In tal caso ricominci
dalla pagina di accesso. Se il sistema ha già accettato la risposta del fornitore OAuth, il primo
tentativo può ancora concludersi.

L’interfaccia adotta la lingua del browser (tedesco, francese, italiano o inglese). Selezioni il
suo nome o le sue iniziali in fondo alla barra laterale per cambiare la **Lingua**, aprire
**Account** o scegliere **Esci**. Il menu mostra anche la versione di openZEV e i link al codice
sorgente. Il browser memorizza la scelta della lingua. Per i PDF di fatture e contratti fa stato
la **Lingua della fattura** della comunità.

Per cambiare comunità selezioni il nome sopra il titolo della pagina. Un segno di spunta indica
la comunità attiva. **Consultazione (sola lettura)** indica un accesso limitato. La
[campanella delle notifiche](22-notifications.md) si trova a destra, sul telefono nella barra
superiore.

Al termine di una partecipazione, in **I miei documenti** selezioni
**Cambia comunità** per tornare a un’altra comunità. I filtri dei documenti
restano invariati.

Per vedere le schede nascoste faccia scorrere la barra delle schede. Con le frecce **Sinistra** e
**Destra** può spostare il focus della tastiera da una scheda all’altra. In **Rapporti** prema
**Invio** o la **barra spaziatrice** per aprire il documento su cui si trova il focus.

Se l’elenco delle comunità non viene caricato, trova **Riprova** nella panoramica, nel bilancio
energetico (analisi compresa), nei rapporti, nella fatturazione, nelle impostazioni della comunità
e nelle pagine di misura. Se un aggiornamento non riesce, la comunità precedente e i suoi dati
restano visibili insieme a un avviso.

Se non è disponibile alcuna comunità, un amministratore può crearne una in **RCP**. Se il suo
account non ha accesso a nessuna comunità, chieda a un amministratore di concederle l’accesso.

### 2. Esplorare la piattaforma come amministratore

Se ha effettuato l’accesso come amministratore, può procedere come segue.

- Apra **Piattaforma → Panoramica** per consultare gli indicatori dell’intero sistema.
- Esamini **RCP**, **Account**, **Fatture** e **Impostazioni** (regione e IVA).
- Per lavorare in una comunità, apra **Piattaforma → Panoramica → RCP** e selezioni **Gestisci**
  sulla riga corrispondente. Si apre la panoramica operativa del RCP selezionato. Nelle pagine
  sotto `/admin`, sopra il titolo compare **Amministrazione della piattaforma** al posto del nome
  della comunità.
- Per usare la tastiera, prema Invio o la barra spaziatrice sul nome della comunità o sul pulsante
  Account. Si sposti tra le opzioni con le frecce (elenco delle comunità) o con Tab (menu
  dell’account). Prema Esc per chiudere il menu. Dopo la scelta della comunità il focus della tastiera torna sul
  nome. Sul telefono Esc chiude il pannello di navigazione e riporta il focus della tastiera sul pulsante del
  menu.
- Dopo l’accesso, la prima pressione di Tab porta a **Vai al contenuto principale** per saltare il
  menu di navigazione. Quando apre un’altra pagina il focus della tastiera passa al titolo. Se invece cambia
  scheda o modifica i filtri, rimane dov’era. La scheda del browser mostra la pagina e la comunità,
  ad esempio *Fatturazione · Muster ZEV – openZEV*.

### 3. Esplorare la comunità come gestore

![Panoramica del gestore](../screenshots/02-dashboard.png)

Dopo l’accesso come gestore, nella barra laterale trova le pagine seguenti.

- **Panoramica** la guida nella configurazione e mostra le attività di fatturazione per periodo.
- **Bilancio energetico** permette di analizzare produzione, consumo, autoconsumo e scambi con la
  rete in un dato periodo.
- In [**Bilancio energetico → Analisi**](06-metering-analysis.md#analisi) può esaminare le
  variazioni dei prelievi dalla rete e vedere quando il RCP ha immesso energia in rete.
- In **Impostazioni** configura la comunità. Le schede comprendono **Generale**, **Persone e
  accesso**, **Fatturazione e pagamento**, **Documenti ed e-mail**, **Registro di audit** ed
  **Esportazione / trasferimento**.
- In **Partecipanti** trova l’elenco dei membri della comunità.
- **Punti di misura** mostra i contatori dei partecipanti.
- In **Misure** trova i grafici dei consumi, la qualità dei dati e la cronologia delle
  importazioni.
- In **Tariffe** configura i prezzi dell’energia.
- In **Fatturazione** genera e gestisce le fatture, controlla l’esito degli invii per e-mail e può
  ripeterli.
- In **Rapporti** trova il rapporto annuale (autoconsumo, autosufficienza, risparmio dei
  partecipanti), l’[elettricità fatturata](09-invoice-management.md#esportazione-dellelettricità-fatturata-in-excel),
  i conteggi annuali e le panoramiche fiscali.
- In **Documenti** vede quali documenti sono stati consegnati ai partecipanti e può emetterne o
  caricarne altri.
- Se è anche partecipante o titolare di un punto di misura, nella sezione **Personale** del menu
  trova **I miei punti di misura** e **I miei documenti**.

**Panoramica** elenca le [attività di fatturazione per
periodo](09-invoice-management.md#attività-di-fatturazione-per-periodo-panoramica) a partire dal
periodo più vecchio. Espanda **Verificato e completato** per vedere quali controlli hanno avuto
esito positivo.

![Elenco aperto dei controlli di fatturazione completati](../screenshots/02d-dashboard-completed-checks.png)

![Bilancio energetico nella vista del gestore](../screenshots/02c-energy-balance.png)

Sia nel bilancio energetico sia nel pannello di controllo del partecipante, i riquadri dei flussi
di energia indicano la comunità selezionata.

In **Per partecipante**, più lunga è la barra, maggiore è il consumo misurato. I colori distinguono le
quote **Dal RCP** e **Dalla rete**. Entrambe le colonne indicano le quantità in kWh. Se lo spazio
è limitato, in **Bilancio energetico** i grafici di consumo e produzione compaiono uno sotto
l’altro.

I selettori delle date in **Bilancio energetico** e nel pannello di controllo del partecipante
aggiornano l’URL. Salvi nei segnalibri o condivida un link con `period_start` e `period_end` per
ritrovare le stesse date, anche personalizzate, quando ricarica la pagina o torna indietro nel
browser. La panoramica mostra inizialmente il periodo di fatturazione corrente, **Analisi** gli
ultimi 28 giorni completi e **Risparmio** il periodo di fatturazione precedente. Un cambio di
comunità o di frequenza di fatturazione ripristina il periodo predefinito della scheda attiva.
Cambiando comunità si azzera anche la selezione del partecipante.

Nella tabella dei partecipanti raggiunga un nome con **Tab** e prema **Invio** o la barra
spaziatrice per filtrare i grafici. Sugli schermi stretti scorra orizzontalmente per vedere tutte
le colonne. Se ci sono almeno due righe, faccia clic sull’intestazione di una colonna per
ordinarla. Per i numeri compare prima il valore più alto. Se i partecipanti sono più di 100, sotto
la tabella trova i comandi per cambiare pagina. Il nome selezionato resta visibile durante il
caricamento della panoramica energetica e anche in caso di errore. Se il profilo di consumo non si
carica, scelga **Riprova**.

### 4. Vista del partecipante

Acceda come Anna o Ben.

- **Pannello di controllo** mostra il bilancio energetico della comunità selezionata.
- [**Pannello di controllo → Analisi**](06-metering-analysis.md#analisi) mostra quando ha
  consumato elettricità e quanta ne ha fornita il RCP.
- [**Pannello di controllo → Risparmio**](06-metering-analysis.md#stima-del-risparmio) confronta i
  costi dell’elettricità con e senza RCP.
- **I miei documenti** elenca i documenti ricevuti, comprese le fatture con importo e stato del
  pagamento.
- **Conteggio annuale** mostra il conteggio annuale e il riepilogo finanziario emessi dalla
  comunità.

![Pannello di controllo dei partecipanti](../screenshots/02b-participant-dashboard.png)

Entrambi ricevono una panoramica tariffaria e un avviso. Anna riceve anche i PDF delle fatture e un
conteggio annuale. Le fatture di Ben non hanno PDF, quindi non appaiono in **I miei documenti**.

Se il profilo di consumo non si carica, scelga **Riprova**.

I riquadri dei consumi, il grafico e il diagramma dei flussi di energia comprendono sia i consumi
personali misurati sia la quota ponderata dei consumi dei contatori comuni. Quest’ultima figura
anche se non ha un contatore personale. Se ha più partecipazioni attive con consumi, il diagramma
li riunisce in un unico nodo **Consumo totale**. I consumi delle comunità disattivate sono
esclusi.

Scelga **Account** dal menu utente. **Profilo** si apre direttamente sui suoi dati personali. Usi
**Sicurezza** per gestire l’accesso e **Token e chiavi** per gestire le sue credenziali. La [scheda
Team](11-roles-and-permissions.md#team) mostra i suoi team. Gli amministratori di ciascun team
possono gestirne i membri.

![Profilo dell’account](../screenshots/16-account-profile.png)

Quando un elenco contiene triangoli di avviso, la legenda **Da verificare** ne spiega il
significato. Il messaggio accanto a ciascun triangolo indica il problema. Se il messaggio è
sottolineato, lo selezioni per passare alla pagina in cui può risolverlo.

## Finestre di dialogo e azioni

Usi **Tab** o **Maiusc + Tab** per spostarsi tra i comandi della finestra. **Esc** chiude prima un
eventuale menu a discesa o calendario aperto. Altrimenti **Esc** o **Chiudi** chiudono la
finestra. I comandi sullo sfondo non sono disponibili finché non chiude la finestra in primo
piano.

Se ci sono modifiche non salvate, **Chiudi**, **Annulla**, **Esc**, un clic fuori dalla finestra o
**Indietro** nel browser richiedono una conferma prima di scartarle. **Continua a modificare**
riapre il modulo con tutti i dati inseriti. Se ricarica la pagina, compare un avviso del browser.

Prima di confermare, scelga **Annulla** per uscire senza avviare l’operazione. Durante
l’elaborazione, **Chiudi** chiude la finestra, ma l’operazione continua. Eventuali errori vengono
comunque segnalati. Per riprovare, riapra la finestra di conferma.

## Ordinamento delle tabelle

Nella maggior parte delle tabelle può ordinare le righe facendo clic sull’intestazione di una
colonna, ad esempio **Partecipante** nel bilancio energetico o nella fatturazione, oppure
**Documento** in Documenti. Un secondo clic inverte l’ordine, un terzo ripristina quello
originale. L’ordinamento si basa sui valori effettivi, quindi per gli importi è numerico. Una
freccia ne indica la direzione. Non può ordinare le colonne delle azioni.

I comandi di ordinamento compaiono solo se dopo il filtro restano almeno due righe. Se ne rimane
una sola, l’ordine scelto viene conservato per quando le righe torneranno a essere più di una.

L’ordinamento rimane invariato passando dalle schede alla tabella e viceversa.
Per i pagamenti bancari si applica a tutte le pagine e la riporta alla prima.

Le tabelle di calcolo, ad esempio le posizioni delle fatture e la griglia delle letture per ora e
minuto, hanno un ordine fisso. Nelle tabelle di amministrazione molto larghe usi la barra in basso
per scorrere orizzontalmente all’interno del riquadro.

Usi le frecce per cambiare pagina. Se può modificare il numero della pagina, inserisca quello
desiderato e prema **Invio** o **Vai**. Per annullare prema **Esc**.

## Accesso alle API

Per l’accesso da altre applicazioni openZEV offre un’API REST completa. Nella demo è disponibile
su `http://localhost:8080`, nello stack di sviluppo (`docker-compose.dev.yml`) su
`http://localhost:8001` e in produzione sul dominio dell’istanza.

- **Percorso di base dell’API** — `/api/v1/`
- **Schema OpenAPI** — `/api/schema/` (si veda [Ricerca degli
  endpoint](16-api-keys.md#ricerca-degli-endpoint))
- **Swagger e ReDoc** — `/api/docs/` e `/api/redoc/` nella demo e nello stack di sviluppo. In
  produzione restituiscono l’errore 404 a meno che non imposti `API_DOCS_ENABLED=True`, opzione
  che [può comportare rischi](#2-configurare-env).

Si autentichi con il metodo di accesso abituale (JWT) o con una [chiave API](16-api-keys.md). Può
usare le credenziali demo anche per accedere all’API.

## Immagini dei container pronte all’uso

Può scaricare le immagini già pronte da GitHub Container Registry.

- `ghcr.io/splattner/openzev-backend` — API Django
- `ghcr.io/splattner/openzev-frontend` — frontend statico servito da nginx
- `ghcr.io/splattner/openzev-fullstack` — frontend e backend nello stesso container, usato da
  `docker-compose.yml` della release

Sono disponibili i tag seguenti.

- `latest` — ultima release pubblicata
- `vX.Y.Z` — release specifica
- `main` — ultima build del ramo `main`
- `main-<short-sha>` — build di un commit specifico di `main`

Le immagini con tag `main` non vengono ricreate per le modifiche alla sola documentazione e possono
contenere modifiche incomplete o incompatibili. Le usi solo per le anteprime. Per una release
specifica indichi un tag come `v1.2.3`.

### SBOM e firme

Per le immagini delle release e del ramo `main` vengono pubblicati manifesti dei container e
attestazioni SBOM firmati. I file SBOM delle release sono allegati alla relativa release su
GitHub. Quelli di `main` sono disponibili come artefatti del flusso di lavoro `Container Build
Check`. La verifica della SBOM avviene tramite l’attestazione firmata associata all’immagine. Non
è prevista una firma separata del file `.spdx.json`.

Dopo aver installato [`cosign`](https://docs.sigstore.dev/cosign/verifying/verify/), verifichi la
firma dell’immagine e l’attestazione SBOM indicando esattamente il flusso di lavoro GitHub e il
riferimento Git con cui sono state firmate. Per l’anteprima del backend esegua questi comandi.

```bash
image=ghcr.io/splattner/openzev-backend:main
identity=https://github.com/splattner/openzev/.github/workflows/container-build.yml@refs/heads/main
issuer=https://token.actions.githubusercontent.com

cosign verify \
  --certificate-identity "$identity" \
  --certificate-oidc-issuer "$issuer" "$image"
cosign verify-attestation \
  --certificate-identity "$identity" \
  --certificate-oidc-issuer "$issuer" --type spdxjson "$image"
```

Per una release, sostituisca `:main` in `image` con il tag della versione, ad esempio `:v1.2.3`.
Sostituisca anche `container-build.yml@refs/heads/main` in `identity` in base all’esecuzione del
flusso di lavoro che ha pubblicato l’immagine.

- Per Release Please usi `release-images.yml@refs/heads/main`.
- Per una release pubblicata direttamente su GitHub usi `release-images.yml@refs/tags/v1.2.3`
  con il tag della release corrispondente.

Per esaminare il predicato dell’attestazione, aggiunga `| jq '.payload | @base64d | fromjson'`
oppure scarichi il file `.spdx.json` dalla release o dall’esecuzione del flusso di lavoro.

### Proxy inversi e NUM_PROXIES

Per Compose in produzione segua il [punto 4](#4-configurare-laccesso-https). Per i proxy
personalizzati e Kubernetes consulti la [guida ai
proxy](../../../charts/openzev/README.md#reverse-proxies-and-num_proxies). Nell’ambiente di
sviluppo il backend è accessibile direttamente e per questo resta impostato `NUM_PROXIES=0`.
Le richieste che passano da Vite possono quindi condividere lo stesso limite di frequenza.

## Come proseguire

- **Operatori:** Consulti [Configurazione del RCP](02-zev-setup.md)
- **Gestione dei dati:** Consulti [Importazione dei dati di misura](05-metering-import.md)
- **Fatturazione:** Consulti [Configurazione delle tariffe](07-tariff-configuration.md)
- **Capire i ruoli:** Consulti [Ruoli e autorizzazioni](11-roles-and-permissions.md)

## Risoluzione dei problemi

### Prometheus non riesce a raccogliere le metriche o mancano valori

Provi a raggiungere l’endpoint dalla rete del servizio che raccoglie le metriche. Se riceve HTML, ha
raggiunto la porta web. Controlli `docker compose logs app` oppure il deployment delle metriche in
Kubernetes. Se non è possibile associare la porta, l’applicazione web rimane in esecuzione. Corregga
la porta e ricrei il container interessato. Un errore 503 può indicare che è stato raggiunto il
limite di otto secondi per la raccolta.

Se la raccolta di `database` non riesce, controlli le migrazioni, l’accesso e le query lente. Per
`workers_responding` o `queue_depth` controlli l’accesso al broker e i permessi. Il valore zero
indica rispettivamente che nessun worker ha risposto al ping o che la coda è vuota. I valori non
disponibili sono omessi.

### I servizi non si avviano

Controlli i registri Docker:

```bash
docker compose logs
```

### Il frontend non è raggiungibile

- Si assicuri che la porta 8080 non sia in uso: `lsof -i :8080`
- Controlli che il container Docker sia in esecuzione: `docker compose ps`

### Errori di connessione alla banca dati

Controlli lo stato del container PostgreSQL.

```bash
docker compose logs db
```

### La banca dati sembra vuota dopo il cambio di file Compose

I tre file Compose (`docker-compose.yml`, `docker-compose.dev.yml`,
`docker-compose.fullstack.yml`) condividono il volume `postgres_data` montato in
`/var/lib/postgresql/data`, con `PGDATA` impostato sulla sottocartella `pgdata`. Passando da un
file all’altro **nello stesso progetto Compose**, si conserva quindi la stessa banca dati.
Per lo sviluppo usi un progetto separato. Le credenziali sono diverse e la porta è esposta.

Le revisioni precedenti utilizzavano percorsi di montaggio diversi. Al primo avvio con un nuovo
percorso, PostgreSQL può inizializzare un cluster vuoto mentre i dati originali esistono ancora.

1. Interrompa le operazioni di scrittura e torni al progetto Compose, al percorso di montaggio e
   alla versione di PostgreSQL originali. Controlli che siano visibili i dati previsti.
2. Segua le istruzioni per il [trasferimento della banca dati Compose e dei file multimediali su
   nuovi
   volumi](12-troubleshooting.md#trasferimento-della-banca-dati-compose-e-dei-file-multimediali-su-nuovi-volumi)
   e salvi il dump SQL e il corrispondente archivio dei file multimediali fuori dai vecchi volumi.
3. Ripristini entrambi in un nuovo progetto prima di avviare l’applicazione e il worker.
4. Verifichi i dati della comunità e apra alcuni PDF delle fatture. Conservi i volumi originali
   finché non ha verificato la migrazione.

Se si tratta di una demo senza dati da conservare, esegua `scripts/start-demo-environment.sh` per
ricaricare i dati di esempio.

Consulti [Risoluzione dei problemi](12-troubleshooting.md) per ulteriore aiuto.

## Avvertenza

openZEV è installato e gestito sulla propria infrastruttura e viene fornito senza garanzia. È sua
responsabilità verificare le importazioni, i calcoli e le fatture prima di inviare queste ultime
ai partecipanti.

Prima di usare openZEV in produzione segua queste raccomandazioni.

- Esegua prove approfondite con i dati di esempio.
- Verifichi che tutti i calcoli corrispondano agli accordi tariffari della comunità.
- Configuri backup regolari della banca dati **e** dei PDF delle fatture (si veda
  [Backup](18-backups.md)).
- Verifichi i ruoli degli utenti e i controlli di accesso.
