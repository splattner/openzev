# Emprims pass cun openZEV

![Survista da l'administraziun](../screenshots/02-dashboard.png)

## Tscherner l'installaziun

| Vus vulais… | Applitgai | Secziun |
|---|---|---|
| Empruvar ora openZEV cun datas d'exempel | `scripts/start-demo-environment.sh` | [Demonstraziun e svilup local](#demonstraziun-e-svilup-local) |
| Lavurar vi dal code | `docker-compose.dev.yml` | [Demonstraziun e svilup local](#demonstraziun-e-svilup-local) |
| Gestiunar ina vaira cuminanza sin in server | `docker-compose.yml` da la versiun publitgada | [Manaschi en producziun cun Docker Compose](#manaschi-en-producziun-cun-docker-compose) |
| Far ir sin in Synology NAS | `docker-compose.yml` da la versiun publitgada en il Container Manager | [Synology NAS (Container Manager)](#synology-nas-container-manager) |
| Construir il stack productiv or dal code da funtauna | `docker-compose.yml` u `docker-compose.fullstack.yml` | [Cumpilar a partir dal code da funtauna](#cumpilar-a-partir-dal-code-da-funtauna) |
| Far ir sin Kubernetes | Chart da Helm `charts/openzev` | [Manaschi en producziun sin Kubernetes (Helm)](#manaschi-en-producziun-sin-kubernetes-helm) |

In'instanza da producziun cumenza senza contos e senza cuminanzas. Suenter l'installaziun stuais Vus
[crear l'emprim conto d'admin](#crear-lemprim-conto-dadministratur).

## Premissas

- Per Docker Compose: Docker cun compose-plugin (u Podman cun `podman compose`). Per construir or
  dal code da funtauna duvrais Vus plinavant ina copia da quest repositori (`git clone
  https://github.com/splattner/openzev.git`)
- Per Kubernetes: in cluster, `helm`, `kubectl` sco er ina banca da datas PostgreSQL (versiun 14 u
  pli nova) ed in'instanza da Valkey (u da Redis) ch'il cluster po cuntanscher
- Per in'instanza cuntanschibla publicamain: in num da domena, terminaziun TLS (reverse proxy u
  ingress cun certificat) ed in conto SMTP per e-mails che van ora
- Enconuschientschas da basa en il diever dal terminal
- In navigatur web modern

## Demonstraziun e svilup local

Lantschai en il register principal dal repositori la demo e chargiai las datas d'exempel. Per Podman
mettais Vus davant il cumond `COMPOSE_CMD="podman compose"`.

```bash
scripts/start-demo-environment.sh
```

Sche necessari creescha il script `backend/.env` or dal model da svilup. El na chargia naginas datas da demonstraziun, sche `DEBUG=False` è definì.

Per il svilup cun live reload duvrais Vus il stack da svilup.

```bash
cd /path/to/openzev
docker compose -f docker-compose.dev.yml up -d --build
```

Spetgai intginas secundas fin che tut ils servetschs èn partids ed avri alura:

- **Frontend (interfatscha):** http://localhost:8080 (stack da svilup: http://localhost:5173)
- **Backend API:** http://localhost:8080/api/v1/ (stack da svilup: http://localhost:8001/api/v1/)
- **Banca da datas:** `127.0.0.1:5432` (PostgreSQL, mo stack da svilup)
- **Message-Broker:** `127.0.0.1:6379` (Valkey, mo stack da svilup)

Omadus ports da datas èn liads a l'interfatscha da loopback. Duvrai in tunnel SSH per acceder dad in
auter computer.

Uschia fermais Vus il stack da svilup:

```bash
docker compose -f docker-compose.dev.yml down
```

Na duvrai nagina da las duas variantas per datas realas: ellas van cun `DEBUG=True` e las demodatas
cuntegnan pleds-clav enconuschents publicamain.

## Manaschi en producziun cun Docker Compose

Mintga versiun cuntegna ina datoteca `docker-compose.yml` pronta per il diever che utilisescha las
images publitgadas dad openZEV. Voss server na sto cumpilar nagut. Ella lantscha l'applicaziun
(`app`: nginx furnescha il frontend e trametta vinavant `/api/` en il medem container a
Django/gunicorn), in Celery-Worker, in Celery Beat, PostgreSQL e Valkey sin in host. I vegn
publitgà mo il port `127.0.0.1:8080` lià a Loopback; PostgreSQL e Valkey èn cuntanschibels mo en la
rait Compose. Las images èn segnadas cun cosign e vegnan furnidas cun in SBOM. Mantegnai il cache
cuminaivel da Valkey mess a disposiziun da Compose. Las reservaziuns da registraziun e las
limitas per il dumber da dumondas per unitad da temp ston vegnir partidas tranter ils workers
dal backend. In cache en memoria vala mo localmain per process.

### 1. Telechargiar las datotecas da la versiun publitgada

Tscherni la versiun publitgada la pli nova sin [Pagina da release](https://github.com/splattner/openzev/releases)
e telechargiai `docker-compose.yml` e `env.production.example` en in ordinatur vid:

```bash
mkdir openzev && cd openzev
VERSION=vX.Y.Z   # il tag da la versiun la pli nova
curl -LO https://github.com/splattner/openzev/releases/download/$VERSION/docker-compose.yml
curl -LO https://github.com/splattner/openzev/releases/download/$VERSION/env.production.example
```

La datoteca Compose telechargia l'image exacta da la release a la quala ella appartegna, la versiun è pia
definida da la datoteca telechargiada. Per far ir in'autra versiun senza midar la datoteca, agiuntai
`OPENZEV_VERSION=vX.Y.Z` en `.env`.

### 2. Configurar `.env`

```bash
cp env.production.example .env
```

Empleni mintga valur. Ils exempels sutvart partan dal fatg che l'instanza è cuntanschibla sut
`https://zev.example.ch`. Sco standard vegn publitgà il frontend-port sin loopback
(`127.0.0.1:8080`) per in proxy TLS sin il medem host. [Pass 4](#4-endrizzar-https-davant-lapplicaziun) descriva era
il manaschi sur ina rait privata da containers.

| Parameter | Exempel | Infurmaziuns |
|---|---|---|
| `SECRET_KEY` | *(generà, vesair sutvart)* | Il backend na cumenza betg senza questa valur |
| `DJANGO_ADMIN_ENABLED` | `False` | Laschai deactivà il login separà `/admin/` da Django. Utilisai las paginas da la plattafurma per l'administraziun normala, activai l'admin da Django mo davos ina rait privata u ina glista d'admissiun d'ingress/nginx. |
| `API_DOCS_ENABLED` | `False` | Laschai deactivà Swagger UI e ReDoc. L'activar questas paginas è **potenzialmain malsegir**: omaduas paginas chargian ils pli novs scripts d'in CDN public che pudessan agir en il context da mintga persuna annunziada che las avra. |
| `ALLOWED_HOSTS` | `zev.example.ch` | Nums da host purs, separads cun commas, senza protocol u port |
| `CSRF_TRUSTED_ORIGINS` | `https://zev.example.ch` | Origin public cumplet da metter er sche CORS resta vid |
| `CORS_ALLOWED_ORIGINS` | *(vid)* | Laschai vid il champ. nginx furnescha l'interfatscha e l'API dal medem origin |
| `FRONTEND_URL` | `https://zev.example.ch` | Vegn duvrà per links en e-mails e per renviaments |
| `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_USE_TLS`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, `DEFAULT_FROM_EMAIL` | Voss conto SMTP | Necessari per invitaziuns, resets da pled-clav ed e-mails da quints — vesair [Configurar ils e-mails](10-email-configuration.md) |
| `JOB_FAILURE_ALERT_EMAIL` | *(vid)* | [Avis d'avertiment tar jobs critics](10-email-configuration.md#avis-da-loperatur) opziunal ad ina chascha postala da l'operatur |
| `WEBAUTHN_RP_ID` | `zev.example.ch` | Mo il num da la domena per las passkeys, senza protocol e senza port; ina midada posteriura fa nunvalaivlas tut las passkeys registradas |
| `WEBAUTHN_ORIGIN` | `https://zev.example.ch` | Origin cumplet per passkeys |
| `SDAT_TRANSPORTS` | `{}` | Per retschaiver automaticamain las furniziuns en la [chascha postala SDAT](05-metering-import.md#chascha-postala-sdat) (opziunal). Vesair las [configuraziuns per il gestiunari](https://github.com/splattner/openzev/blob/main/docs/specs/2026-12-sdat-transport.md#operator-contract) |
| `MFA_ENCRYPTION_KEYS` | *(generà, vesair sutvart)* | Criptescha ils secrets da dus facturs; senza questa clav na po nagin endrizzar in'app d'autentificaziun en openZEV |
| `BACKUP_ENCRYPTION_KEYS` | *(generà, vesair sutvart)* | Criptescha ils archivs da segirezza. En il manaschi productiv refusa openZEV copias da segirezza senza clav, nun che Vus mettais explicitamain `BACKUP_REQUIRE_ENCRYPTION=False` per permetter copias da segirezza betg criptadas. Vesair [Copias da segirezza](18-backups.md). |
| `INTEGRATION_ENCRYPTION_KEYS` | *(opziunal, ina clav da Fernet sco tar `MFA_ENCRYPTION_KEYS`)* | Criptescha las clavs API ch'ils participants dattan en per la colliaziun cun Solar Manager. Il metter en funcziun activescha era la funcziun [Atgnas datas d'energia](20-energy-data.md) (in admin po vinavant metter ord funcziun ella); senza clav funcziunan mo funtaunas da push e da datotecas |

**Upgrades dad OAuth:** contos novs dovran `email_verified: true`, nun ch'in admin activeschia
**Admetter contos novs senza l'indicaziun email_verified** per in purschider fidà che na furnescha
betg questa indicaziun. Examinai las [pretensiuns d'upgrade OAuth](14-admin-console.md#oauth) avant che far in
upgrade d'ina installaziun existenta.

Generai las trais clavs cun Python (sin mintga calculatur cun Python 3; il pachet `cryptography`
vegn duvrà mo per la segunda lingia):

```bash
python3 -c "import secrets; print(secrets.token_urlsafe(50))"                               # SECRET_KEY
python3 -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"  # MFA_ENCRYPTION_KEYS
python3 -c "import base64, os; print(base64.urlsafe_b64encode(os.urandom(32)).decode())"    # BACKUP_ENCRYPTION_KEYS
```

Tegnai en salv ina copia da tut las trais clavs ordaifer il server. Ina perdita da
`MFA_ENCRYPTION_KEYS` fa nunduvrablas las apps d'autentificaziun endrizzadas ed ina perdita da
`BACKUP_ENCRYPTION_KEYS` fa nunlegiblas las copias da segirezza criptadas.

Tge che mintga clav protegia e tge che ina perdita munta:

| Clav | Protegia | En cas da perdita |
|---|---|---|
| `BACKUP_ENCRYPTION_KEYS` | Archivs da segirezza **e datas d'access memorisadas per la destinaziun** | Copias da segirezza criptadas e secrets da S3 memorisads che dovran questa clav na pon betg pli vegnir averts. Mantegnai las clavs veglias uschè ditg ch'ils archivs conservads u ils secrets memorisads las dovran. Crear novas copias da segirezza na criptescha betg da nov las datas d'access memorisadas. Vesair [Copias da segirezza](18-backups.md). |
| `INTEGRATION_ENCRYPTION_KEYS` | Clav da l'API da Solar Manager dals participants | Questas colliaziuns na pon betg pli vegnir legidas e mussan *Colliar danovamain*, mintga persuna pertutgada sto dar en danovamain sia clav. Uschiglio n'è pertutgà nagut. Tegnai clavs veglias durant la rotaziun (`manage.py rotate_integration_key`) en la glista. |
| `MFA_ENCRYPTION_KEYS` | Secrets da dus facturs (TOTP) | L'access Authenticator è pertutgà; quai n'è betg la clav per in archiv da segirezza. Questa clav vegn duvrada per restabilir quests apparats. |
| `SECRET_KEY` | Stadi da signatura e d'autentificaziun | In barat po render nunvalaivels ils tokens e las sesidas; datas da fatschenta segiradas restan vinavant legiblas. |

Il backend controllescha questa configuraziun tar mintga start. Sch'ina valur obligatorica manca u
renviescha anc ad in host da svilup, vegn il pass da migraziun interrut cun in sbagl sco
`accounts.E003` (hosts), `accounts.E005` (trusted Origins) u `accounts.E006` (E-mail-Backend). Il
container `app` cumenza lura adina puspè da nov e repeta il sbagl. Legiai el cun `docker compose logs
app`, curregi `.env` ed exequi `docker compose up -d`.

#### Proxys da partenza

L'annunzia OAuth ed ils downloads da tariffas pretendan colliaziuns directas. In `HTTP_PROXY` u
`HTTPS_PROXY` che vala per il host en dumonda u in `ALL_PROXY` da tge gener ch'i saja blochescha ina dumonda, sche
`NO_PROXY` na cuvra betg il host. Ina dumonda bloccada protocolla `proxy_required`. Variablas cun
bustabs pitschens han prioritad, sche Docker metta `no_proxy`, actualisai er questa glista.

Sche la configuraziun da la rait permetta in access direct, cumplettai `NO_PROXY` da l'app cun hosts
dals servetschs `token` ed `userinfo` e da las tariffas. Integrai er destinaziuns da renviament dals
downloads da tariffas e dai al worker las medemas excepziuns da tariffas per actualisaziuns
planisadas.

Duvrai nums da host separads cun comma. Mintga inscripziun vala era per subdomains, uschia che
`example.org` cuvra era `login.example.org`. Python na sustegna qua ni secturs CIDR ni domenas da
wildcard sco `*.example.org`.

#### Logs d'applicaziun

Creai da nov l'API, worker e scheduler suenter mintga midada d'ina configuraziun da log.

| Parameter | Standard | Valurs admessas |
|---|---|---|
| `LOG_LEVEL` | `INFO` | `DEBUG`, `INFO`, `WARNING`, `ERROR`, `CRITICAL` |
| `LOG_FORMAT` | `json` en il manaschi productiv, `plain` tar `DEBUG=True` | `json`, `plain` |

Exequi `docker compose logs --no-log-prefix app worker beat` sin ina installaziun da release.
Registrai tant stderr (logs d'applicaziun) sco er stdout (logs d'access). Configurai Voss collectur
da logs per lingias JSON (JSONL) cun structuras imbricadas tenor l'Elastic Common Schema. Cumonds da
partenza dattan sut circumstanzas er ora text cler. Mantegnai `INFO` per vesair dumondas,
facturaziuns e distribuziuns reussidas.

Chattai in quint sur `openzev.invoice_id` e suandai `http.request.id` fin en il worker. Duvrai
`openzev.task_id` per emprovas da repetiziun. IDs generadas dal server correspundan directamain cun
il log d'audit. Client-IDs inclusiv UUIDs cumparan sco `sha256-` suandà dals emprims 32 segns hex da
l'impronta dal det SHA-256 da l'ID oriunda.

Il nginx furnì dovra adina JSONL. Controllai `nginx.access` sin sbagls da proxy e
`openzev.completed=false` sin transmissiuns incumplettas. Sbagls da server nativs vegnan supprimids
per proteger las datas da dumonda, uschia che sbagls da socket ed auters detagls da sbagls da proxy
n'èn betg disponibels. Configurai proxys externs separadamain uschia che vias d'access, parameters da
dumonda e headers vegnan exclus. Limitai l'access e la durada da conservaziun, perquai che logs pon
cuntegnair IDs da conto e da cuminanza. Laschai deactivà il backend dad e-mail da la consola en
il manaschi productiv.

#### Metricas da Prometheus privatas

Las metricas èn deactivadas sco standard. **Mintga persuna che po cuntanscher il port da las metricas po leger
las summas da tut las cuminanzas da l'instanza.** Limitai l'access al scraper. Na publitgai betg il port
sin il host, en proxys publics u en l'Ingress.

Mettai `METRICS_ENABLED=true` en la datoteca da l'ambient e creai da nov il container web. En il
svilup mettais Vus la variabla en la shell nua che Vus exequis Compose. Registrai in exportader per
installaziun sur la rait privata. Duvrai `backend:9100` en il stack partì u quest job per il stack
da release. Surpigliai eventualas midadas da `METRICS_PORT` u `METRICS_PATH` (standard `/metrics`)
en Prometheus.

```yaml
scrape_configs:
  - job_name: openzev
    scrape_interval: 30s
    scrape_timeout: 10s
    static_configs:
      - targets: ["app:9100"]
```

Endrizzai alarms tant per `up{job="openzev"} == 0` sco er per
`openzev_metrics_collection_success{job="openzev"} == 0`. L'emprim identifitgescha consultaziuns
betg reussidas, il segund valurs mesiradas mancantas er tar HTTP 200. Per sbagls da consegna duvrais
Vus `openzev_invoice_emails{status="failed"}`. Ina nova emprova reussida annullescha puspè il sbagl
da quest quint. `status="unknown"` dumbra e-mails che han gì ina spediziun interrutta e ch'èn
eventualmain arrivads. Guardar la [Referenza
metrica](../../specs/2026-09-observability-logging-and-metrics.md#7-private-prometheus-exporter-phase-2a).

#### Metricas da dumonda, da task e da planisader

Per includer [Metricas da la chargia da
lavur](../../specs/2026-09-observability-logging-and-metrics.md#73-workload-metrics-phase-2b),
mettai supplementarmain `METRICS_WORKLOADS_ENABLED=true` e creai da nov containers da web, worker e
beat. L'exportader web cuntegna latenza HTTP, dumbers da dumondas e dumondas refusadas perquai che la limita è surpassada.
Agiuntai `worker:9100` e `beat:9100` a las destinaziuns privatas per las emprovas d'exequir
incumbensas e per l'activitad dal planisader. Registrai mintga replica. Mo la destinaziun web
cuntegna gauges da l'entira instanza.

Compose arcunescha ils quintaders en la memoria cuminaivla. Sche l'arcun croda ora u vegn stgars, annunzia
l'exportader da web `openzev_metrics_collection_success{collector="workload"} 0`. Tar las destinaziuns che furneschan mo metricas da la chargia da lavur
na reussescha betg il scraping. Controllai las autorisaziuns e la memoria disponibla, augmentai
sche necessari il budget da la memoria cuminaivla e lantschai da nov il servetsch pertutgà. In nov
start metta enavos ils quintaders da questa replica.

Calculai la rata per finamira avant che summar replicas. Per chattar per exempel views che han furnì
sbagls da server per secunda las ultimas tschintg minutas:

```promql
sum by (view) (rate(openzev_http_request_duration_seconds_count{status=~"5.."}[5m]))
```

Survegliai la disponibladad da la destinaziun ed alarmai, sche `time() -
openzev_celery_beat_last_tick_timestamp_seconds > 60` u
`absent(openzev_celery_beat_last_tick_timestamp_seconds)` resta sur la partenza ora. Adattai la
valur da sava, sche Vus midais l'interval da scheduler.

### 3. Aviar il stack

```bash
docker compose up -d
docker compose ps
```

L'emprim start chargia giu las images. L'applicaziun fa migraziuns da bancas da datas tar mintga
start. Tar l'emprim start insumma po `app` finir durant che la banca da datas vegn anc creada e
`beat` uschè ditg che las migraziuns n'han anc betg creà lur tabellas. Omadus sa reavieschan automaticamain.

#### Nov start e stadi

Mintga servetsch cumenza puspè independentamain suenter ina crudada, in nov start dal docker u in
nov start dal server. In stack fermà cun `docker compose stop` resta fermà fin che Vus exequis
`docker compose up -d`. Per che quai funcziunia suenter in nov start dal server, sto Docker sez
cumenzar cun il boot (sin ils blers servers da Linux `sudo systemctl enable docker`). Tar Podman
activais Vus il servetsch `podman-restart` e controllais, sche Vossa versiun sustegna la directiva
`unless-stopped`.

`docker compose ps` mussa il stadi da `app`:

| Stadi | Muntada |
|---|---|
| `Up … (healthy)` | openZEV respunda dumondas e cuntanscha sia banca da datas |
| `Up … (health: starting)` | Anc cumenza. Migraziuns pli grondas pon durar pliras minutas |
| `Up … (unhealthy)` | Il container è en funcziun, ma las dumondas na reusseschan betg. Controllai `docker compose logs app db`. Docker na reavia betg automaticamain in container pervi da `unhealthy` |
| `Restarting` | Il container finescha adina puspè, per il pli pervi d'in sbagl da configuraziun. Controllai `docker compose logs app` |

L'examinaziun vegn fatga ina giada per minuta e cumpara en il log d'access sco `oauth-providers-public`.

Il stoppar u actualisar il stack po durar fin tschintg minutas, perquai ch'il worker terminescha l'emprim
la lavur en curs (facturaziun, spediziun dad e-mails u copia da segirezza).

### 4. Endrizzar HTTPS davant l'applicaziun

Tar `DEBUG=False` èn ils cookies da login e CSRF marcads cun `Secure`, uschia ch'ils navigaturs als
tramettan mo sur HTTPS e ch'il model productiv sviescha HTTP sin HTTPS (`SECURE_SSL_REDIRECT=True`).
In'instanza publica dovra perquai terminaziun TLS. In proxy installà sin il host cuntanscha
`http://127.0.0.1:8080`; in proxy containerisà cuntanscha `app:8080` en ina rait da containers
privata, allontanond la publicaziun dal port dal host da l'applicaziun. Mo proxys fidabels dastgan
cuntanscher quest punct final da nginx: els ston surscriver `X-Forwarded-Proto` cun il schema extern
(`https` tar dumondas da HTTPS), uschiglio pon resultar latschs da renviament. Avri l'app sur l'URL publica
`https://`. Mo per in test da funcziun (smoke test) local explicitamain isolà duess vegnir mess
`SECURE_SSL_REDIRECT=False`.

Tschentai l'emprim `SECURE_HSTS_SECONDS=0`. Suenter che Vus avais verifitgà l'origin public da
HTTPS, mettai la valur sin `31536000`: navigaturs sforzan lura in onn HTTPS suenter avair survegnì
il header sur ina colliaziun da HTTPS valaivla.

**Caddy** procura e renovescha independentamain il certificat. È Caddy installà sin il medem host,
basta quel entir `Caddyfile`:

```caddyfile
zev.example.ch {
    reverse_proxy 127.0.0.1:8080
}
```

Sche Caddy va enstagl sco container en quest project da Compose, al colliai cun la medema rait
privata, allontanai l'attribuziun `ports` da l'applicaziun e renviai al servetsch: `reverse_proxy
app:8080`.

**Traefik** (v2 u v3, cun provider da Docker, in entrypoint HTTPS ed in Certificate Resolver gia
endrizzà) ruta sur labels da container. Mettai ina `docker-compose.override.yml` sper
`docker-compose.yml`; Compose reunescha automaticamain las duas datotecas. Ella collia `app` cun la rait da
Traefik e terminescha la publicaziun da Port `8080`, uschia che l'unic access maina sur Traefik:

```yaml
services:
  app:
    ports: !reset []            # pretenda Docker Compose 2.24 u pli nov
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
    external: true              # la rait cun la quala Traefik è collià
```

Remplazzai `proxy`, `websecure` e `letsencrypt` cun ils nums da rait, entrypoint e resolver da Vossa
configuraziun da Traefik sco er `zev.example.ch` cun Vossa domena. Tar versiuns da Compose pli veglias
stizzai la lingia `ports` ed allontanai l'attribuziun `127.0.0.1:8080:8080` en
`docker-compose.yml`.

Il nginx furnì purifitgescha `X-Forwarded-For` ed il stack productiv mantegna `NUM_PROXIES=1`. Il
terminatur TLS exteriur fa perquai part dal cunfin da confidenza. Tut ils utilisaders partan sia
adressa d'audit e per tuts vala la medema limita da dumondas per adressa IP. In augment da `NUM_PROXIES` na po
betg restabilir adressas da client che nginx ha sbittà, vesair la [referenza da
proxy](../../../charts/openzev/README.md#reverse-proxies-and-num_proxies) avant che midar questa
topologia.

Laschai senza midada il header HTTP `Cache-Control: private, no-store` dad openZEV. Sche Voss proxy
u CDN memorisescha respostas en il cache, excludai l'API (`/api/`), il sectur d'administraziun opziunal
(`/admin/`) e las paginas cun tokens, er tar renviaments e sbagls. Tar `/i/`, `/join/`, `/signin/`,
`/verify-email`, `/reset-password`, `/confirm-email-change` e `/oauth/callback` na dastga la
scripziun gronda u pitschna far nagina differenza. Datotecas cun in hash en il num sut `/assets/`
pon restar in onn en il cache.

> **Tegnai privatas las medias.** La configuraziun productiva furnida na furnescha `/media/` betg.
> Agens proxys e memoris ston medemamain impedir l'access direct a datotecas da quints e ZIPs
> d'export. openZEV metta a disposiziun downloads sur l'API. In [Link dal quint dal
> participant](02-zev-setup.md#access-per-ils-participants-sur-il-quint) valaivel permetta plinavant a
> sia possessura u a ses possessur da chargiar giu quest quint senza s'annunziar.

### 5. Crear l'emprim conto d'administratur

Vesair [Crear l'emprim conto d'administratur](#crear-lemprim-conto-dadministratur) qua sutvart.

### 6. Copias da segirezza ed actualisaziuns

Controllai avant in upgrade [Configuraziuns per proxys che sortan](#proxys-da-partenza) e salvai ina
[copia da segirezza verifitgada per turnar a la versiun precedenta](18-backups.md#actualisar-e-turnar-a-la-versiun-precedenta).
Sche Vus duvrais in cache HTTP cuminaivel, activai avant l'upgrade las
[excepziuns per respostas privatas](#4-endrizzar-https-davant-lapplicaziun).

**Il manaschi productiv pretenda PostgreSQL.** Tschentai tar `DEBUG=False` `DATABASE_URL` sin ina
URL `postgres://` u `postgresql://` avant che far l'upgrade. Compose metta quai automaticamain.
Tar Helm duvrais Vus `database.url` u il secret da banca da datas existent. Omaduas images
d'applicaziun na cuntegnan betg pli in driver da MySQL.

**Reprender ils e-mails da quints.** Laschai finir las incumbensas da spediziun da quints en la spetga
avant l'upgrade sur `invoices.0036`. L'emprima examinaziun suenter guarda era quints pli vegls. Sche la pli nova
inscripziun en il protocol dad e-mail mussa ch'il quint è vegnì tramess avant almain 30 minutas, il mument da l'approvaziun u suenter, marchescha openZEV il quint approvà sco spedì, nun ch'il participant
saja archivà. Tar l'emprima consegna po il PDF memorisà cumparer en quest connex sut **Mes
documents** ed il participant po vegnir infurmà. La controlla na trametta mai danovamain il quint.

> **Upgrade da la derivanza da las datas d'access (Credential Provenance):** tar in upgrade sur
> `accounts.0028` / `0029` duvrais Vus il [Rollout da
> mantegniment](../../credential-provenance-upgrade.md) empè dals cumonds usitads per reaviar
> sutvart. Workers d'autentificaziun vegls e novs na dastgan betg esser en funcziun a medem temp.

- Endrizzai copias da segirezza da la banca da datas **e** dal volumen `backend_media` (PDF dal
  quint) avant che Vus facturais a participants reals — vesair [Copias da
  segirezza](18-backups.md).
- Per actualisar l'installaziun remplazzai la datoteca veglia cun `docker-compose.yml` da la nova
  versiun (u defini `OPENZEV_VERSION=vX.Y.Z` en `.env`), chargiai las images e reaviai
  l'applicaziun. Las migraziuns vegnan exequidas automaticamain al cumenzament. Legiai l'emprim las
  Notas da release e faschai ina copia da segirezza avant che far l'upgrade:

  ```bash
  docker compose pull
  docker compose up -d
  ```

Sche Voss proxy u CDN ha memorisà respostas privatas, stizzai quellas dal cache, uschespert che tut
las instanzas veglias dal backend e da nginx èn fermadas.

**Sche Vus tgirais in'atgna copia da la datoteca Compose**, actualisescha `OPENZEV_VERSION` mo las
images. Surpigliai questas configuraziuns dal `docker-compose.yml` da la nova release ed exequi
alura `docker compose up -d`:

- `restart: unless-stopped` tar mintga servetsch, inclus `db` e `valkey`.
- Il bloc `healthcheck` da `app`. En cas che Vus avais midà il port dal container, al adattai er là.
- `stop_grace_period: 5m` tar `worker`.

Il container `app` sa ferma uss, sche ses server-web u process d'applicaziun sa ferma. Senza
directiva da nov start resta el lura franà.

Tar l'upgrade d'ina release cun Redis è il message broker e servetsch da cache uss Valkey, in
server cumpatibel cun Redis ed il servetsch da Compose sa numna `valkey` enstagl `redis`. I na sto
vegnir migrà nagut: brokers e cache na tegnan naginas datas che Vus stuais tegnair en salv
(incumbensas inseridas han ina curta vita ed il cache s'emplenescha sez da nov) e las URL da
colliaziun tegnan il schema `redis://`. Faschai ina giada `docker compose up -d --remove-orphans`
per allontanar il vegl container `redis`. Sche Vus avais in agen Redis empè da quel furnì, na stuais
Vus betg remplazzar quel. Sut Kubernetes remplazzan `valkey.url` / `valkey.cacheUrl` las clavs
`redis.url` / `redis.cacheUrl` en las valurs da Helm; las clavs veglias funcziunan vinavant,
sch'ellas èn tschentadas (guardar la [README dal
chart](../../../charts/openzev/README.md#upgrading-from-redis)).

Cun actualisar a la protecziun da links da participants mantegnan contos independents existents lur
pleds-clav, sesidas e clavs API. Sche l'update succeda tranter il pass da pled-clav ed il pass da
dus facturs, cumenzai da nov l'annunzia; la veglia challenge na vegn betg pli acceptada.

**Emprim upgrade sin las images rinforzadas:** Il port HTTP dal container sa mida dad 80 sin 8080. Sin
il host è l'access limità a loopback ed ils process vegnan exequids cun UID/GID 10001. Remplazzai la
datoteca Compose da la versiun publitgada ed actualisai ils ports da Voss agen proxy. Il proxy HTTPS
descrit survart remplazza l'access direct via LAN a `http://server:8080`. HTTP trametta ussa
vinavant sco standard, e HSTS è fixà sco standard sin in onn. Controllai HTTPS cun
`SECURE_HSTS_SECONDS=0` avant che activar HSTS.

Segirai la banca da datas e las medias e fermai lura tut ils process d'applicaziun che scrivan, avant che
migrar ils dretgs da possess da medias existentas. Per il stack telechargià da la release:

```bash
docker compose stop app worker beat
docker compose pull
docker compose run --rm --no-deps --user root app chown -R 10001:10001 /app/media
docker compose up -d
docker compose ps
```

Confermai che l'annunzia via HTTPS funcziuna e ch'in upload e la creaziun d'in PDF d'in quint gartegian. Vesair [Cumpilar a partir dal code da funtauna](#cumpilar-a-partir-dal-code-da-funtauna) per cumonds da
migraziun dal stack da code da funtauna; ils operaturs da Kubernetes duessan plinavant leger ils
[Avis d'upgrade dal chart](../../../charts/openzev/README.md#production-hardening).

### Synology NAS (Container Manager)

Sin in Synology NAS va la datoteca da release sco *Project* en **Container Manager** (avant DSM
7.2 numnà *Docker*). Vus duvrais DSM 7.2 u pli nov sin in model che sustegna Container Manager.

1. Mettai en **File Station** in ordinatur per il stack, per exempel `docker/openzev`, e copiai
   lien `docker-compose.yml` (sco telechargià en [Pass 1](#1-telechargiar-las-datotecas-da-la-versiun-publitgada)).
2. Empleni las configuraziuns da [Pass 2](#2-configurar-env) e las memorisai sut il num `.env` en
   il medem ordinatur per exempel cun elavurar `env.production.example` sin Voss computer e chargiar
   si sco `.env`. La File Station zuppenta nums che cumenzan cun in punct; la datoteca è tuttina
   avant maun.
3. Avri **Container Manager → Project → Create**, dai in num sco `openzev`, tscherni
   l'ordinatur sco **Path** e tscherni **Use existing docker-compose.yml**. Cliccai tras las
   ulteriuras paginas e fini cun **Done**. DSM telechargia las images e lantscha il stack.
4. Creai l'emprim conto d'admin sco descrit sut [Crear l'emprim conto
   d'administratur](#crear-lemprim-conto-dadministratur). Duvrai il container `app` dal project: As colliai
   via SSH cun il NAS ed exequi en l'ordinatur da project `sudo docker compose exec app …`, u avri
   in terminal en il container `app` sut **Container Manager → Container**.

Tge che sa differenziescha d'in server da Linux normal:

- **Port.** Il stack publitgescha `8080`. En cas ch'in auter pachet occupa gia quest port, midai il
  port da host en `"127.0.0.1:8080:8080"` en `docker-compose.yml`, per exempel sin
  `"127.0.0.1:8088:8080"`, e duvrai vinavant quest port sutvart.
- **HTTPS.** Laschai surpigliar a DSM la terminaziun da TLS. Retrai in certificat sut **Control Panel →
  Security → Certificate** ed endatai sut **Control Panel → Login Portal → Advanced → Reverse Proxy**
  ina regla da `https://zev.example.ch` (port 443) sin
  `http://localhost:8080`. Tschentai `ALLOWED_HOSTS`, `CSRF_TRUSTED_ORIGINS`, `FRONTEND_URL` e las
  configuraziuns da passkey en `.env` sco en il pass 2 sin questa adressa e transmettai nums e ports
  sin Voss router. Configurai il proxy uschia ch'el trametta `X-Forwarded-Proto: https` tar dumondas
  da HTTPS, sco pretendì en [Pass 4](#4-endrizzar-https-davant-lapplicaziun).
- **Nov start.** Il project dovra las medemas [configuraziuns per il nov
  start](#nov-start-e-stadi) sco sin mintga auter server. Controllai ina giada suenter in nov
  start dal NAS sut **Container Manager → Project**.
- **Actualisar.** Suandai l'[avis d'upgrade](#6-copias-da-segirezza-ed-actualisaziuns) avant che cumenzar da nov.
  Remplazzai `docker-compose.yml` cun la datoteca da la nova release (u mettai `OPENZEV_VERSION` en
  `.env`) ed exequi per SSH en l'ordinatur da project `sudo docker compose pull` e suenter `sudo
  docker compose up -d`. Faschai ordavant ina copia da segirezza. Observai tar l'emprim upgrade sin
  UID 10001 ultra da quai la [Migraziun dals dretgs da possess da las
  medias](#6-copias-da-segirezza-ed-actualisaziuns).
- **Copias da segirezza.** La banca da datas e las datotecas da quints èn en volums da docker ch'ils agens
  utensils da segirezza da DSM na registreschan betg sco standard. Endrizzai las copias da segirezza
  descrittas sut [Copias da segirezza](18-backups.md) e las memorisai en in lieu ordaifer il NAS.

### Cumpilar a partir dal code da funtauna

Per construir sez las images per in checkout cun patchs u ina plattafurma, per la quala i na vegnan
betg publitgadas images finidas, utilisai ina copia dal repository:

```bash
git clone https://github.com/splattner/openzev.git
cd openzev
git checkout vX.Y.Z   # tscherni il tag da la versiun la pli nova, main po esser instabil
cp backend/.env.production.example backend/.env   # empleni suenter sco en il pass 2
docker compose -f docker-compose.fullstack.yml up -d --build
```

`docker-compose.fullstack.yml` è il medem stack cun in sulet container per l'applicaziun sco la datoteca da release,
dentant construì localmain e cun `backend/.env`. Il repository cuntegna plinavant
`docker-compose.yml` che construescha frontend (nginx) e backend sco dus containers. Omadus
utiliseschan la [Configuraziun dal proxy HTTPS](#4-endrizzar-https-davant-lapplicaziun) e la [Configuraziun per il nov
start](#nov-start-e-stadi) descrittas survart. En il stack da dus containers mussa `backend` il
stadi da funcziun enstagl da `app`. Agiuntai `-f docker-compose.fullstack.yml` a mintga cumond
`docker compose` per il stack fullstack. Per in update segirai la banca da datas e las medias,
midai al nov tag, cumpilai e lantschai da nov tenor l'[avis
d'upgrade](#6-copias-da-segirezza-ed-actualisaziuns).

Sche Vossas images funcziunavan fin ussa cun root, transferi ils dretgs da proprietad
tar l'emprima actualisaziun. Fermai durant quel temp tut ils process che scrivan datas.
Per il stack fullstack cumpilà a partir dal code da funtauna:

```bash
docker compose -f docker-compose.fullstack.yml stop app worker beat
docker compose -f docker-compose.fullstack.yml build
docker compose -f docker-compose.fullstack.yml run --rm --no-deps --user root app chown -R 10001:10001 /app/media
docker compose -f docker-compose.fullstack.yml up -d
```

Per il stack da code da funtauna frontend/backend partì:

```bash
docker compose stop backend worker beat
docker compose build
docker compose run --rm --no-deps --user root backend chown -R 10001:10001 /app/media
docker compose up -d
```

Suenter mintgina da las duas variantas da migraziun controllai il chargiar si datotecas e la creaziun da PDFs da quints.

## Manaschi en producziun sin Kubernetes (Helm)

Il Helm-Chart installescha frontend, backend, in Celery-Worker, in Celery Beat, in Ingress
ed in volumen per datotecas da quints. Il chart n'installescha **ni PostgreSQL ni Valkey** (Redis funcziuna
medemamain). Procurai sez per omadus servetschs (sco servetsch administrà u chart separà).

1. Creai secrets per l'URL da la banca da datas, la clav `SECRET_KEY` da Django, il pled-clav SMTP e las
   clavs da criptaziun (generar las clavs sco mussà sura en [Pass 2](#2-configurar-env)).
2. Scrivai in `values-prod.yaml` cun Vossa domena, Origins fidabels, domena da passkey,
   endpoints da banca da datas e da Valkey, configuraziuns da SMTP ed ingress. [README dal
   chart](../../../charts/openzev/README.md#example-values) cuntegna in exempel cumplet. Cumenzai
   cun quel.
3. Installai il chart:

   ```bash
   helm repo add openzev https://splattner.github.io/openzev
   helm repo update
   helm upgrade --install openzev openzev/openzev -n openzev --create-namespace -f values-prod.yaml
   ```

4. [Crear l'emprim conto d'admin](#crear-lemprim-conto-dadministratur).

Tar ina installaziun existenta che surpassa il cunfin da la derivanza da las datas d'access, suandai
[Rollout da mantegniment](../../credential-provenance-upgrade.md); in upgrade normal da Helm
en pliras etappas (rolling upgrade) na basta betg.

L'Ingress dovra per il medem motiv sco sura TLS (`Secure`-Cookies) ed il backend fa la medema
examinaziun da configuraziun tar l'avertura. Tut las valurs dal chart, inclusiv TLS, secrets
existents e `NUM_PROXIES` davos in Ingress, chattais Vus en il [README dal
chart](../../../charts/openzev/README.md).

Per activar [metricas da Prometheus privatas](#metricas-da-prometheus-privatas) duvrais Vus la
[Configuraziun da la metrica dal
chart](../../../charts/openzev/README.md#private-prometheus-metrics). L'exportader ha in agen
servetsch intern.

Per in PVC da medias existent legiai [Remartgas davart l'upgrade da medias dal
chart](../../../charts/openzev/README.md#media-pvc) avant che midar il proprietari da las datotecas
da root a l'UID 10001.

## Crear l'emprim conto d'administratur

In'instanza da producziun nova n'ha nagins contos e la pagina d'annunzia na porscha nagina
pussaivladad da crear in admin. Creai l'emprim via lingia da cumond cun il cumond `createsuperuser`
da Django en il container da backend. El dumonda suenter num d'utilisader, adressa dad e-mail e
pled-clav:

```bash
# Docker Compose (Release docker-compose.yml)
docker compose exec app python manage.py createsuperuser

# Cumpilà a partir dal code da funtauna cun docker-compose.yml per dus containers
docker compose exec backend python manage.py createsuperuser

# Kubernetes (Release "openzev" en il spazi da nums "openzev")
kubectl -n openzev exec -it deploy/openzev-backend -- python manage.py createsuperuser
```

Il conto survegn la rolla **Admin**. Vus As annunziais cun l'**adressa dad e-mail**, betg
cun il num d'utilisader. Il pled-clav sto ademplir las reglas da fermezza usitadas (almain 8 segns,
betg mo cifras, betg in pled-clav usità).

Per crear il conto enstagl or d'in script, surdai il pled-clav sur la variabla da l'ambient:

```bash
docker compose exec -e DJANGO_SUPERUSER_PASSWORD='choose-a-strong-password' app \
  python manage.py createsuperuser --noinput --username admin --email admin@example.ch
```

Suenter:

1. Avri l'instanza en il navigatur ed As annunziai cun questa adressa dad e-mail e cun quest pled-clav.
2. Activai sut **Conto → Segirezza** l'autentificaziun a dus facturs u agiuntai ina passkey
   per il conto d'admin.
3. Creai ils contos da las autras persunas sut **Plattafurma → Contos → Utilisaders**, u creai ina
   cuminanza cun l'emprima persuna administrativa sur l'assistent sut **Plattafurma → ZEV** —
   [Administraziun da la plattafurma](14-admin-console.md).
4. **L'autoregistraziun è activada sco standard.** Mintga persuna che cuntanscha la pagina
   d'annunzia po sa registrar, confermar ses e-mail e crear ina cuminanza sco emettent dal quint ed
   administraziun. Per restrenscher la registraziun deactivai l'autoregistraziun sut **Plattafurma → Configuraziun
   → Funcziuns** u mettai `FEATURE_ZEV_SELF_REGISTRATION_ENABLED=false` en `.env`.

Duvrai `createsuperuser` danovamain, cura che Vus duvrais in ulteriur admin e na pudais betg As
annunziar per exempel, sche l'unic conto d'admin è vegnì bloccà.

## Contos da demonstraziun

Exequi `scripts/start-demo-environment.sh` u [rechargiai las demodatas](#restabilir-las-datas-da-demonstraziun) per
empruvar ora quests contos. ZEV 1 è **ZEV STWEG Sonnenhof** e ZEV 2 è **ZEV Sonnenfirma AG**. As
annunziai sco emettent dal quint u sco administraziun d'immobiglias per midar tranter quels dus.

- Admin: `admin@openzev.local` / `admin1234`
- Emettent dal quint ed administraziun: `owner@openzev.local` / `owner1234`
- Participant (ZEV 1): `anna@openzev.local` / `anna1234`
- Participant (ZEV 1, abitaziun 2 + parcadi cun staziun da chargiar): `ben@openzev.local` / `ben1234`
- Participant (ZEV 2): `clara@openzev.local` / `clara1234`
- Invista (ZEV 1, mo leger): `viewer@openzev.local` / `viewer1234`
- Administraziun d'immobiglias (omadus ZEV): `manager@openzev.local` / `manager1234`
- Anteriur participant (ZEV 1, tratg ora): `former@openzev.local` / `former1234`
- Tegnairchasa cuminaivel (ZEV 1): `household@openzev.local` / `household1234`
- Organisaziun sco participant (ZEV 1): `organisation@openzev.local` / `organisation1234`
- Administraziun da ZEV 1 per lubientscha + participant da ZEV 2: `mixed@openzev.local` / `mixed1234`
- Invista dal ZEV 1 fin ils 31 da mars da l'onn proxim (fiduziari): `treuhand@openzev.local` / `treuhand1234`
- Anc nagin ZEV, po fundar in: `newcomer@openzev.local` / `newcomer1234`
- Invit avert (ZEV 2 Invista, anc nagin pled-clav): `invitee@openzev.local`

«L'onn passà» inditgescha sutvart l'onn avant `--end-date`.

- **Midada da l'emettent dals quints** — Otto Vorbesitzer (senza login) ha emess ils quints dal
  ZEV d'exempel fin ils 30 da zercladur da l'onn passà, Paula Producer a partir dal 1. da fanadur.
- **Midada da locatari** — Maria ha bandunà l'abitaziun 3 suenter l'emprim quartal da l'onn passà
  e la famiglia Muster ha surpiglià il medem quintader. Cun ses login vesa Maria mo ses unic
  quint. Ella ha midà domicil dapi lura, ma sin il quint resta sia adressa veglia.
- **Partidas che na sa participeschan betg al ZEV** — la Verwaltung Muster AG represchenta il
  ZEV d'exempel ed al administrescha grazia a questa rolla. Hans Hauswart è in contact senza access.
- **Proprietaris da terren:** mintga chasa dal segund ZEV ha in agen (Paula, Clara, Lukas). La rolla
  na dat nagin access.

### Explorar la versiun da demonstraziun

- Cumparegliai **ZEV STWEG Sonnenhof** (quint da quartal, inclusiv TPV) cun **ZEV Sonnenfirma AG**
  (quint mensil, periodas da tariffa inditgadas separadamain e taxas divididas).
- Avri a Sonnenhof cun la rolla **Administraziun** **Puncts da mesiraziun**. L'abitaziun 3 (`CH-DEMO-CONS-0004`)
  mussa l'anteriur locatari directamain en la lingia. Tscherni tar il quintader d'ufficina
  (`CH-DEMO-CONS-0006`) **Cronologia (20)** per tschertgar locaziuns anteriuras.
- Avri **Qualitad da las datas** per chattar ina largia da 12 dis sin in quintader dal Sonnenhof.
  La demo sursiglia la largia, sche quels dis cruschassan ina perioda gia quintada giu.
- As annunziai sco Anna ed avri **Mes documents** per vesair ses quints e ses quint annual.

Sonnenhof ha plinavant la tariffa **Netznutzung dynamisch** (utilisaziun dinamica da la rait), colliada cun ina funtauna da
pretschs sintetica cun pretschs da quart d'ura davent da l'entschatta dal quartal da `--end-date`
fin il di suenter. La tariffa cumenza suenter tut las periodas da quint da seed, uschia che lur
summas restan talas e qualas. La consultaziun è deactivada e la URL da funtauna è in host `.invalid`
reservà, uschia ch'il seeding na consultescha mai in'API da tariffa. In nov seeding mantegna ils
pretschs memorisads.

La correctura d'exempel SDAT mida duas valurs mesiradas effectivamain quintadas giu suenter la
facturaziun e protocollescha lur valurs avant/suenter. Ils quints pertutgads vegnan marcads per
l'examinaziun, uschia ch'ils quints substitutivs pon mussar ils imports calculads da nov; ils
originals emess mantegnan lur summas oriundas.

Sche la transacziun da seed na reussescha betg, restan quints e PDFs existents senza midadas. La
creaziun e l'eliminaziun dals PDFs che na vegnan betg pli duvrads vegnan fatgas separadamain suenter il commit da la banca da datas.

### Restabilir las datas da demonstraziun

Per rechargiar l'unitad da datas da demo:

```bash
docker compose exec backend python manage.py seed_demo
```

Quai actualisescha valurs mesiradas, quints, ils PDFs dad Anna, logs d'import e d'e-mail sco er
eveniments d'audit. El prolunghescha la seria da pretschs sintetics fin il di suenter `--end-date`.
La cronologia dals pretschs memorisada e las copias dals contracts en lur stadi al mument da l'emissiun vegnan mantegnidas.

Sco standard è `--end-date` oz e `--start-date` il cumenzament da l'entir quartal avant questa data
finala. Omaduas indicaziuns da data acceptan `YYYY-MM-DD`; utilisai `--end-date` per reproducir ina
fanestra da temp istorica e `--start-date` per surscriver la partenza da standard.

## Emprima configuraziun

Questa tura fa diever dals contos da demo. Sin in'instanza productiva As annunziais Vus cun il
conto d'admin che Vus [avais endrizzà survart](#crear-lemprim-conto-dadministratur), las paginas vesan ora
tuttina, mo senza datas.

### 1. S'annunziar

1. Avri http://localhost:8080 (u la `https://` URL da Vossa instanza)
2. As annunziai cun Vossa adressa dad e-mail e Voss pled-clav. Sche Vus avais emblidà Voss
   pled-clav, tscherni [**Emblidà il pled-clav?**](12-troubleshooting.md#emblidà-il-pled-clav).
3. Persunas cun la rolla **Administraziun** arrivan sin **Survista** e participants sin lur dashboard persunal. Contos da
   giast betg colliads vesan ina decleraziun ed in link tar las **Configuraziuns dal conto**.

![Pagina d'annunzia](../screenshots/01-login.png)

Per endrizzar Vossa atgna cuminanza tscherni **Crear in conto**, sche la [Registraziun
persunala](02-zev-setup.md#opziun-a-sa-registrar-sez) è activada. Sche Vus avais survegnì in
invit, avri il link da l'e-mail ed endatai Voss pled-clav per arrivar directamain a Vossa pagina
iniziala.

Sche Vus As annunziais u associais in conto sur in purschider dad OAuth, fini il process en il medem
navigatur e faschai mintgamai mo ina emprova. L'avertura d'ina segunda emprova da s'annunziar u da
colliar en in auter tab remplazza l'emprova averta precedenta en quest navigatur; sche quai capita,
cumenzai danovamain l'annunzia sin la pagina d'annunzia. In'emprova, da la quala il callback è gia vegnì
acceptà, po anc vegnir terminada.

L'interfatscha sa drizza tenor la lingua da Voss navigatur (tudestg, franzos, talian, rumantsch
grischun u englais). Tscherni Voss num u Vossas inizialas giudim la trav laterala per midar la
**Lingua**, avrir il **Conto** u tscherner **Sortir**. Il menu mussa er la versiun dad openZEV e
links al code da funtauna. Quest navigatur memorisescha Vossa tscherna da lingua. Ils PDFs dals
quints e dals contracts utiliseschan la **Lingua dals quints** da la cuminanza.

Tscherni il num da la cuminanza sur il titel da la pagina per midar la cuminanza. In crutschet
marchescha la cuminanza actuala. **Invista (mo leger)** fa attent sin access restrenschì. Il [sain
d'avis](22-notifications.md) cumpara a dretga u sin smartphones en la trav sura.

Scrollai u sfruschai per cuntanscher tabs zuppads. Duvrai **Frizza a sanestra** e **Frizza a dretga**
tranter ils tabs. En rapports avra **Enter** u **Tasta da spazi** il document focussà.

Survista, bilantscha d'energia (inclusiv analisa), rapports, rendaquint, configuraziuns da cuminanza
e datas da mesiraziun porschan **Empruvar anc ina giada**, sche la glista da cuminanza na po betg
vegnir chargiada. Sche l'actualisaziun na reussescha betg, restan la cuminanza precedenta e ses
cuntegn visibels ensemen cun in avertiment.

Sche nagina cuminanza n'è disponibla, po in admin avrir **ZEV** per crear ina, in conto senza
access da cuminanza duess dumandar in'administratura u in administratur per lubientscha.

### 2. Explorar sco admin

Sche Vus essas annunziada u annunzià sco admin:
- Avri **Plattafurma → Survista** per vesair indicaturs da tut il sistem
- Controllai **ZEV**, **Contos**, **Quints** e **Configuraziun** (configuraziuns regiunalas/TPV)
- Per lavurar entaifer ina cuminanza: avri **Plattafurma → Survista → ZEV** e cliccai en ina lingia
  sin **Administraziun**. Uschia tschernis Vus il ZEV ed arrivais a sia survista operativa.
  (Sut `/admin` mussan paginas sur il titel **Administraziun da la plattafurma** empè d'ina
  cuminanza.)
- Cun la tastatura avris Vus il menu da la cuminanza u dal conto cun Enter u cun la tasta da spazi.
  Navigai cun las tastas da frizza (glista da las cuminanzas) u cun Tab (menu dal conto). Serrai il
  menu cun Esc. Suenter la tscherna d'ina cuminanza turna il focus tar il num da quella. Sin apparats
  mobils serra Escape la trav da navigaziun e dat enavos il focus al buttun da menu.
- Cura che Vus smatgais per l'emprima giada la tasta Tab suenter l'annunzia, arrivais Vus tar
  **Ir al cuntegn principal**. Uschia pudais Vus sursiglir la navigaziun. Suenter che Vus avais avert
  in'autra pagina, cumenza il focus tar il titel, cun midar tabs u filters resta il focus là nua
  ch'el era. Il tab dal navigatur inditgescha pagina e cuminanza, p.ex. *Facturaziun · Muster ZEV
  – openZEV*.

### 3. Explorar sco administraziun

Sche Vus essas annunziada u annunzià sco administraziun d'ina cuminanza:
- Avri **Survista** per indicaziuns d'installaziun ed incumbensas da facturaziun gruppadas tenor perioda
- Avri **Bilantscha energetica** per analisar producziun, consum, agen consum e barat d'energia cun la rait per ina perioda
- Avri [**Bilantscha energetica → Analisa**](06-metering-analysis.md#analisa) per intercurir
  midadas tar la retratga da la rait e per guardar cura ch'il ZEV ha furnì energia
- Avri **Endrizzar → Configuraziun** per configurar Vossa cuminanza (En general · Persunas ed
  access · Facturaziun e pajament · Documents ed e-mails · Log d'audit · Export / transfer)
- Avri **Participants** per mussar la glista da commembers
- Avri **Puncts da mesiraziun** per vesair ils quintaders dals participants
- Avri **Datas da mesiraziun** per diagrams da consum, qualitad da datas e decurs d'import
- Avri **Tariffas** per configurar pretschs d'energia
- Avri **Facturaziun** per far ed administrar quints e per controllar u repeter la spediziun dad e-mails
- Avri **Rapports** per il rapport annual (agen consum, autonomia, respargn dals participants),
  quints annuals e survistas fiscalas
- Avri **Documents** per vesair tge ch'è vegnì tramess a participants e per emetter u chargiar si documents
- Sche Vus essas sez er participant u sch'in punct da mesiraziun As è attribuì, cuntegna il sectur
  **Persunal** en il menu **Mes puncts da mesiraziun** e **Mes documents**

**Survista** enumerescha [Incumbensas da facturaziun tenor
perioda](09-invoice-management.md#incumbensas-da-facturaziun-tenor-perioda-survista), las pli veglias l'emprim.
Volvai ora **Examinà e liquidà** per vesair tge examens ch'èn reussids.

![Revisiuns dals rendaquints liquidadas](../screenshots/02d-dashboard-completed-checks.png)

![Bilantscha energetica administrativa](../screenshots/02c-energy-balance.png)

Chartas da circulaziun d'energia numnan la cuminanza tschernida tant en la bilantscha d'energia sco
er en il dashboard dals participants.

Sut **Per participant** muntan travs pli lungas in consum mesirà pli aut. Las colurs mussan la
repartiziun tranter **Dal ZEV** e **Da la rait**. Omaduas colonnas inditgeschan las quantitads en
kWh.

Diagrams da consum e da producziun en **Bilantscha energetica** vegnan emplunads in sut l'auter,
sch'il sectur è stretg.

La selecziun da la data en **Bilantscha energetica** ed en il dashboard dal participant
actualisescha l'URL da la pagina. Mettai in segnapagina u dai vinavant in link cun `period_start` e
`period_end` per returnar suenter ina rechargiada u return dal navigatur ad exact quest spazi da
temp inclusiv spazis da temp definids da l'utilisader. La survista dovra sco standard la perioda da
facturaziun actuala, **Analisa** ils ultims 28 dis cumplains e **Respargn** la perioda da rendaquint
precedenta. Ina midada da la cuminanza u da l'interval da facturaziun metta enavos il tab activ sin
il standard. Ina midada da cuminanza abolescha ultra da quai in'eventuala selecziun da participants.

En la tabella dals participants, giai cun la tasta **Tab** fin ad in num e smatgai **Enter**
u la tasta da spazi per filtrar ils diagrams. Sin visurs stretgs pudais Vus sfegliar
orizontalmain per vesair tut las colonnas. Tar almain duas lingias pudais Vus cliccar sin il
titel d'ina colonna per ordinar las lingias. Tar colonnas numericas cumpara la valur la pli auta
l'emprim. En tabellas cun dapli che 100 participants pudais Vus midar pagina giudim la tabella.
Il num dal participant tschernì resta visibel, entant che la survista d'energia chargia u na po betg
vegnir chargiada. Duvrai **Empruvar anc ina giada**, sch'il profil da consum na po betg vegnir chargià.

### 4. Vesair sco participant

As annunziai sco Anna u Ben.

- **Survista persunala** mussa la survista d'energia da Vossa cuminanza tschernida
- [**Survista persunala → Analisa**](06-metering-analysis.md#analisa) mussa cura che Vus avais duvrà
  electricitad e quant bler da quella è vegnida dal ZEV
- [**Survista persunala → Respargn**](06-metering-analysis.md#stimar-il-respargn) cumpareglia Voss
  custs d'electricitad cun e senza ZEV
- **Mes documents** enumerescha ils documents consegnads, inclusiv quints cun imports e stadi dals pajaments.
- **Quint annual** mussa il quint annual e la survista fiscala che Vossa cuminanza ha creà per Vus

![Dashboard dals participants](../screenshots/02b-participant-dashboard.png)

Omadus survegnan ina survista da las tariffas ed ina communicaziun. Anna survegn plinavant PDFs da
quints ed in quint annual. Ils quints da Ben n'han nagins PDFs e na cumparan perquai betg sut
**Mes documents**.

Sche la chargiada dal profil da consum na gartegia betg, tscherni **Empruvar anc ina giada**.

Vossas chartas da consum, Voss diagram e Voss fluss d'energia cumpiglian il consum da quintaders
persunals sco er Vossa part ponderada dal consum dal quintader cuminaivel, er senza agens quintaders. Sche
pliras unitads da datas actualas han consum, vegn lur consum resumà en il diagram dal fluss d'energia en il nuf **Consum total**.
Cuminanzas deactivadas na contribueschan nagin consum.

Tscherni **Conto** en il menu d'utilisader. **Profil** s'avra directamain cun Vossas indicaziuns
persunalas. Sur **Segirezza** administrais Vus l'annunzia e sur **Tokens e clavs** Vossas datas
d'access. Il [register Squadras](11-roles-and-permissions.md#squadras) mussa Vossas squadras e permetta als
admins da la squadra d'administrar commembers.

![Profil dal conto](../screenshots/16-account-profile.png)

Sch'ina glista mussa trianguls d'avertiment, declera la legenda **Basegn d'agir** il simbol.
L'annunzia sper mintga triangul numna il problem. In messadi suttastritgà avra il lieu, nua che Vus
pudais curreger il problem.

## Dialogs ed acziuns

Utilisai Tab u Shift+Tab per midar tranter cumonds da dialog. Escape serra l'emprim in dropdown
avert u in chalender; uschiglio serran Escape u **Serrar** il dialog. Controllas da background èn
bloccadas fin ch'il dialog sisum è serrà. Sch'in formular cuntegna midadas betg memorisadas,
dumondan **Serrar**, **Interrumper**, **Escape**, in clic ordaifer il dialog ed il buttun **Enavos**
dal navigatur sche Vus vulais refusar las midadas. **Cuntinuar a modifitgar** turna tar il formular cun
Vossas endataziuns e cun chargiar da nov la pagina mussa il navigatur ses agen avertiment. Avant che
trametter ina conferma tscherni **Interrumper** per bandunar il dialog senza cumenzar l'acziun.
Durant che l'acziun marscha serra **Serrar** il dialog e l'acziun va vinavant, sbagls vegnan
annunziads vinavant. Sch'ina acziun na gartegia betg, avri danovamain la conferma per empruvar anc
ina giada.

## Zavrar tabellas

En la gronda part da las tabellas pudais Vus ordinar las lingias cun cliccar sin il titel
d'ina colonna, per exempel **Participant** en la bilantscha d'energia u en la facturaziun ed
**Document** en ils documents. Cliccai danovamain per invertir la successiun ed anc ina giada
per restabilir la successiun oriunda. Las valurs che stattan a la basa da la tabella èn
decisivas. Ils imports vegnan pia ordinads numericamain. Ina frizza mussa la direcziun
tschernida. Las colonnas d'acziuns na sa laschan betg ordinar.

Las opziuns per ordinar las lingias cumparan mo sch'i restan almain duas lingias suenter la
filtraziun. Sche mo ina lingia resta visibla, vegn la successiun tschernida mantegnida per cura
ch'i cumparan puspè dapli lingias. En fanestras stretgas daventan las lingias dals participants
e da la facturaziun chartas. Ils titels da las colonnas e las opziuns per ordinar las lingias
svaneschan. Las chartas da tariffas mussan mo il titel da la categoria. La successiun resta la
medema. Schlargiai la fanestra per midar la successiun. Las posiziuns dal quint e la griglia da
las valurs mesiradas tenor ura e minuta han ina successiun fixa.

En tabellas ladas da l'administraziun pudais Vus sfegliar orizontalmain cun la trav da
defilada a l'ur sut da la tabella.

Duvrai las frizzas per midar pagina. Per siglir ad ina pagina determinada, endatai ses numer
nua che quai è pussaivel e smatgai **Enter** u **Ir**. Cun **Escape** interrumpais Vus l'acziun.

## Access API

openZEV porscha ina REST API cumpletta per l'access programmatic. Il stack da demo metta ella a
disposiziun sut `http://localhost:8080`, il stack da svilup (`docker-compose.dev.yml`) sut
`http://localhost:8001` ed in'instanza productiva sut Vossa atgna domena:

- **Senda da basa API:** `/api/v1/`
- **Schema OpenAPI:** `/api/schema/`, vesair [Chattar puncts finals](16-api-keys.md#chattar-puncts-finals)
- **Swagger UI e ReDoc:** `/api/docs/` e `/api/redoc/`, activads en il stack da demonstraziun ed en quel da svilup. En il
  manaschi productiv furneschan els 404, sche Vus na mettais betg `API_DOCS_ENABLED=True`, quai ch'è
  [potenzialmain malsegir](#2-configurar-env).

As autentifitgai cun Vossa annunzia normala (JWT) u cun ina [clav API](16-api-keys.md). Datas
d'access da demo funcziunan er per l'access API.

## Images da containers prontas per il diever

Sche Vus na vulais betg construir localmain, èn disponiblas images da containers gia cumpiladas en il GitHub Container Registry:

- `ghcr.io/splattner/openzev-backend` la Django API
- `ghcr.io/splattner/openzev-frontend` — il frontend static furnì da nginx
- `ghcr.io/splattner/openzev-fullstack` Frontend e backend en in container ch'il `docker-compose.yml`
  da la release dovra

Variantas dal tag:
- `latest` — ultima release publitgada
- `vX.Y.Z` — versiun da release specifica
- `main` — ultima versiun cumpilada da la branscha `main`
- `main-<short-sha>` — versiun cumpilada a partir d'in commit specific da `main`

Images cun il tag `main` vegnan construidas da nov tar mintga commit sin `main` e pon cuntegnair
midadas betg finidas u cumportaments incumpatibels. Las utilisai mo per emprovas; per
in'installaziun reproducibla fixai in tag da release sco `v1.2.3`.

### SBOMs e signaturas

Las images da release e las images da `main` vegnan publitgadas cun manifests da containers suttascrits ed attestaziuns da SBOM suttascrittas. Las datotecas SBOM da la release èn agiuntadas a la
release sin GitHub. Ils SBOM da `main` vegnan chargiads si sco artefacts dal workflow
`Container Build Check`. In SBOM vegn
verifitgà sur l'attestaziun suttascritta ch'è liada a l'image, betg sur ina signatura separada sin
la datoteca criva `.spdx.json`.

Cun [`cosign`](https://docs.sigstore.dev/cosign/) installà controllais Vus la signatura GitHub OIDC
d'in'image senza clav (per in'image da release remplazzai `:main` cun il tag da release,
p.ex. `:v1.2.3`):

```bash
cosign verify \
  --certificate-identity-regexp "https://github.com/splattner/openzev/.github/workflows/.*" \
  --certificate-oidc-issuer "https://token.actions.githubusercontent.com" \
  ghcr.io/splattner/openzev-backend:main
```

Controllai l'attestaziun SBOM suttascritta en la medema moda:

```bash
cosign verify-attestation \
  --certificate-identity-regexp "https://github.com/splattner/openzev/.github/workflows/.*" \
  --certificate-oidc-issuer "https://token.actions.githubusercontent.com" \
  --type spdxjson \
  ghcr.io/splattner/openzev-backend:main
```

Per mussar il predicat attestà, agiuntai `| jq '.payload | @base64d | fromjson'`, u telechargiai la
datoteca `.spdx.json` da la release u dal process da workflow.

### Reverse-Proxy e NUM_PROXIES

Suandai [Pass 4](#4-endrizzar-https-davant-lapplicaziun) per las topologias productivas da Compose u la [referenza da
proxy](../../../charts/openzev/README.md#reverse-proxies-and-num_proxies) per agens proxys e
Kubernetes. Il svilup mantegna `NUM_PROXIES=0`, perquai ch'il backend è cuntanschibel directamain,
per dumondas via Vite vala eventualmain la medema limita da dumondas per adressa IP.

## Co vai vinavant?

- **Administraziun dal ZEV:** vesair [Endrizzar e configurar il ZEV](02-zev-setup.md)
- **Administraziun da datas:** vesair [Importar datas da mesiraziun](05-metering-import.md)
- **Facturaziun:** vesair [Configurar las tariffas](07-tariff-configuration.md)
- **Chapir rollas:** vesair [Rollas e dretgs d'access](11-roles-and-permissions.md)

## Schliar problems

### Prometheus na po betg scrappar u singulas valurs mesiradas mancan

Testai la destinaziun davent da la rait dal scraper. HTML signifitga che Vus avais cuntanschì il port web.
Controllai `docker compose logs app` u il deployment da Kubernetes-Metrics. In sbagl da bind lascha
ir vinavant l'app-web. Curregiai il port e creai da nov il container pertutgà. In 503 po inditgar
la limita da registraziun dad 8 secundas.

Tar ina valur da `database` malgartegiada examinais Vus migraziuns, access e consultaziuns plaunas.
Tar `workers_responding` u `queue_depth` controllais Vus l'access al broker e las autorisaziuns.
Nulla munta naginas respostas da ping u ina colonna da spetga vida. Valurs mesiradas betg
disponiblas vegnan laschadas davent.

### Servetschs na cumenzan betg

Controllai ils logs da Docker:

```bash
docker compose logs
```

### Nagin access al frontend

- Segirai ch'il port 8080 n'è betg occupà: `lsof -i :8080`
- Controllai sch'il container da Docker funcziuna: `docker compose ps`

### Errur da colliaziun cun la banca da datas

Controllai sch'il container da PostgreSQL funcziuna:

```bash
docker compose logs db
```

### La banca da datas para vida suenter la midada da las datotecas da Compose

Tut las trais datotecas da Compose (`docker-compose.yml`, `docker-compose.dev.yml`,
`docker-compose.fullstack.yml`) partan il volumen `postgres_data` ed al lian sut
`/var/lib/postgresql/data`, cun `PGDATA` sin il sutregister `pgdata`. Ina midada tranter ellas mantegna
pia ina banca da datas **entaifer il medem project da Compose**.

Versiuns pli veglias han duvrà autras sendas dal Mount. Tar l'emprim start cun ina nova senda po
PostgreSQL inizialisar in cluster vid, entant che las datas oriundas èn anc avant maun.

1. Fermai ils process che scrivan datas e turnai al project da Compose, a la senda da mount ed a la versiun
   da PostgreSQL oriunds. Controllai, sche las unitads da datas spetgadas èn visiblas.
2. Suandai [Spustar la banca da datas Compose e medias sin novs
   volums](12-troubleshooting.md#spustar-la-banca-da-datas-compose-e-medias-sin-novs-volums) per
   memorisar in SQL dump adattà ed in archiv da medias ordaifer ils volums vegls.
3. Restabili tuts dus en in nov project avant che lantschar applicaziun e worker.
4. Controllai datas da cuminanza ed avri intgins PDFs da quints. Tegnai ils volums oriunds fin che
   Vus avais verifitgà la migraziun.

Per ina demonstraziun cun datas che Vus na duvrais betg pli exequis Vus `scripts/start-demo-environment.sh` per chargiar da nov
las datas d'exempel.

Ulteriur agid chattais Vus sut [Schliar problems](12-troubleshooting.md).

## Exclusiun da responsabladad

Vus gestiunais openZEV sin Vossa atgna infrastructura. Il program vegn mess a disposiziun senza garanzia. Vus essas sezs responsabels per
controllar imports, calculaziuns e quints avant che trametter quels als participants.

Avant l'engaschi productiv:
- Testai da rudent cun datas d'exempel
- Controllai sche tut las calculaziuns correspundan a Vossas cunvegnas da tariffas
- Endrizzai copias da segirezza regularas da la banca da datas **e** da las datotecas da PDF dal
  quint. Vesair [Copias da segirezza](18-backups.md)
- Controllai las rollas d'utilisader e las controllas d'access
