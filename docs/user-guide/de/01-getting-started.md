# Erste Schritte mit openZEV

## Installation wählen

| Vorhaben | Anleitung |
|---|---|
| Mit Beispieldaten testen | [Lokale Demo](#demo-und-lokale-entwicklung) |
| Am Code arbeiten | [Entwicklungsumgebung](#demo-und-lokale-entwicklung) |
| Einen ZEV auf einem Server betreiben | [Docker Compose](#produktivbetrieb-mit-docker-compose) |
| Auf einem Synology NAS installieren | [Container Manager](#synology-nas-container-manager) |
| Eigene Images erstellen | [Aus dem Quellcode bauen](#aus-dem-quellcode-bauen) |
| Auf Kubernetes betreiben | [Helm](#produktivbetrieb-auf-kubernetes-helm) |

Eine Produktivinstanz startet leer: keine Konten, keine Gemeinschaften. Legen Sie nach der
Installation [das erste Admin-Konto an](#erstes-admin-konto-anlegen).

## Voraussetzungen

- Für den Produktivbetrieb benötigen Sie Docker Compose oder einen Podman-Compose-Anbieter
  mit Unterstützung für Datei-Secrets, `--wait` und `service_completed_successfully`. Für das Bauen
  aus dem Quellcode benötigen Sie ausserdem eine Kopie dieses Repositorys
  (`git clone https://github.com/splattner/openzev.git`)
- Für Kubernetes: ein Cluster, `helm`, `kubectl` sowie eine PostgreSQL-Datenbank (Version 14 oder
  neuer) und eine Valkey- (oder Redis-)Instanz, die der Cluster erreichen kann
- Für eine öffentlich erreichbare Instanz: einen Domainnamen, TLS-Terminierung (Reverse-Proxy oder
  Ingress mit Zertifikat) und ein SMTP-Konto für ausgehende E-Mails
- Grundkenntnisse im Umgang mit dem Terminal
- Ein moderner Webbrowser

## Demo und lokale Entwicklung

Starten Sie im Hauptverzeichnis des Repositorys die Demo und laden Sie die Beispieldaten. Für Podman
stellen Sie dem Befehl `COMPOSE_CMD="podman compose"` voran.

```bash
scripts/start-demo-environment.sh
```

Das Skript erstellt bei Bedarf `backend/.env` aus der Entwicklungsvorlage. Es verweigert das
Befüllen mit Demodaten, wenn `DEBUG=False` gesetzt ist. Die lokale HTTP-Demo setzt
`NUM_PROXIES=0` über eine zusätzliche Compose-Datei und ignoriert weitergeleitete Header.
Mit OpenSSL erstellt es einmalig
Passwörter und einen eigenen Projektnamen in `.db-secrets-demo`. Stoppen Sie vorher ältere
Demos auf Port 8080. Ihre Volumes bleiben erhalten. So stoppen Sie nur diese Demo:

```bash
(
  unset COMPOSE_PROJECT_NAME OPENZEV_DB_SECRETS_DIR
  docker compose --env-file .db-secrets-demo/compose.env -f docker-compose.yml -f docker/compose.demo.yml stop
)
```

Für die Entwicklung mit Live-Reload verwenden Sie den Dev-Stack.

```bash
cd /path/to/openzev
docker compose -f docker-compose.dev.yml up -d --build
```

Warten Sie einige Sekunden, bis alle Dienste gestartet sind, und öffnen Sie dann:

- **Frontend (Oberfläche):** http://localhost:8080 (Dev-Stack: http://localhost:5173)
- **Backend-API:** http://localhost:8080/api/v1/ (Dev-Stack: http://localhost:8001/api/v1/)
- **Datenbank:** localhost:5432 (PostgreSQL, nur Dev-Stack)
- **Message-Broker:** localhost:6379 (Valkey, nur Dev-Stack)

So stoppen Sie den Dev-Stack:

```bash
docker compose -f docker-compose.dev.yml down
```

Verwenden Sie keine der beiden Varianten für echte Daten: Sie laufen mit `DEBUG=True`, und die
Demodaten enthalten öffentlich bekannte Passwörter.

## Produktivbetrieb mit Docker Compose

**Sind bereits Daten vorhanden?** Beachten Sie vor dem ersten Start mit getrennten
PostgreSQL-Rollen den [Upgrade-Hinweis](#6-sicherungen-und-updates).

Jedes Release enthält eine fertige `docker-compose.yml`, die die veröffentlichten openZEV-Images
verwendet — auf Ihrem Server wird nichts gebaut. Sie startet die Anwendung (`app`: nginx liefert das
Frontend aus und leitet `/api/` im selben Container an Django/gunicorn weiter), einen Celery-Worker,
einen Celery-Beat-Scheduler, PostgreSQL und Valkey auf einem Host. Es wird nur der auf Loopback
gebundene Port `127.0.0.1:8080` veröffentlicht; PostgreSQL und Valkey sind nur im Compose-Netzwerk
erreichbar. Die Images sind mit cosign signiert und werden mit einem SBOM ausgeliefert.

Behalten Sie den gemeinsamen Valkey-Cache von Compose bei. API und Celery-Worker nutzen ihn
für Registrierungsanfragen, Passwortzurücksetzungen, Reservierungen und Ratenbegrenzungen.
Sie benötigen dieselben Werte für `CACHE_URL` und `SECRET_KEY`.

### 1. Release-Dateien herunterladen

Wählen Sie das neueste Release auf der
[Release-Seite](https://github.com/splattner/openzev/releases) und laden Sie `docker-compose.yml`
und `env.production.example` in ein leeres Verzeichnis herunter:

```bash
mkdir openzev && cd openzev
VERSION=vX.Y.Z   # das neueste Release-Tag
curl -LO https://github.com/splattner/openzev/releases/download/$VERSION/docker-compose.yml
curl -LO https://github.com/splattner/openzev/releases/download/$VERSION/env.production.example
```

Nutzen Sie die Compose-Datei des gewünschten Releases. Sie legt das passende Image fest.
Entfernen Sie `OPENZEV_VERSION` aus der Shell und aus `.env`. Älteren Images fehlen die
Befehle zur Datenbankeinrichtung.

### 2. `.env` konfigurieren

```bash
umask 077
cp env.production.example .env
```

Füllen Sie jeden Wert aus. Die Beispiele unten gehen davon aus, dass die Instanz unter
`https://zev.example.ch` erreichbar ist. Standardmässig wird der Frontend-Port auf Loopback
(`127.0.0.1:8080`) für einen TLS-Proxy auf demselben Host veröffentlicht.
[Schritt 4](#4-https-vorschalten) beschreibt auch den Betrieb über ein privates Container-Netzwerk.

| Einstellung | Beispiel | Hinweise |
|---|---|---|
| `SECRET_KEY` | *(generiert, siehe unten)* | Erforderlich für Django-Signaturen |
| `JWT_SIGNING_KEY` | *(separat generieren)* | Erforderlich für Zugriffs- und Aktualisierungstokens. [Hinweise zum Upgrade](#signaturschlüssel-wechseln) |
| `DJANGO_ADMIN_ENABLED` | `False` | Lassen Sie die separate Django-Administration während der Vorbereitung deaktiviert. Ab dem Stichtag antwortet sie mit 404. Nutzen Sie die Plattformseiten in openZEV. |
| `API_DOCS_ENABLED` | `False` | Lässt Swagger UI und ReDoc deaktiviert. Das Einschalten ist **potenziell unsicher**: Beide Seiten laden die neuesten Skripte von einem öffentlichen CDN, die im Kontext jeder angemeldeten Person agieren könnten, die sie öffnet. |
| `ALLOWED_HOSTS` | `zev.example.ch` | Reine Hostnamen, kommagetrennt, ohne Protokoll oder Port |
| `CSRF_TRUSTED_ORIGINS` | `https://zev.example.ch` | Vollständige öffentliche Origin — auch dann setzen, wenn CORS leer bleibt |
| `TRUSTED_PROXY_CIDRS` | Siehe [Proxy-Adressen](#proxy-adressen-reservieren) | Für Compose erforderlich. Nur die tatsächlichen Proxy-Adressen und Loopback eintragen. |
| `CORS_ALLOWED_ORIGINS` | *(leer)* | Leer lassen: nginx liefert Oberfläche und API von derselben Origin aus |
| `FRONTEND_URL` | `https://zev.example.ch` | JWT-Aussteller, Links in E-Mails und Weiterleitungen |
| `SECURE_HSTS_SECONDS` | `0` | Vor dem ersten Start setzen und HSTS am Proxy bis Schritt 4 deaktiviert lassen. |
| `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_USE_TLS`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, `DEFAULT_FROM_EMAIL` | Ihr SMTP-Konto | Erforderlich für Einladungen, Passwort-Zurücksetzungen und Rechnungs-E-Mails — siehe [E-Mail-Konfiguration](10-email-configuration.md) |
| `JOB_FAILURE_ALERT_EMAIL` | *(leer)* | Optionale [Warnmeldungen bei kritischen Jobs](10-email-configuration.md#betreiber-warnmeldungen) an ein Betreiber-Postfach |
| `SDAT_TRANSPORTS` | `{}` | Optionaler automatischer Abruf für den [SDAT-Eingang](05-metering-import.md#sdat-eingang). Siehe [Einstellungen für Betreiber](https://github.com/splattner/openzev/blob/main/docs/specs/2026-12-sdat-transport.md#operator-contract) |
| `WEBAUTHN_RP_ID` | `zev.example.ch` | Reine Domain für Passkeys; eine spätere Änderung macht alle registrierten Passkeys ungültig |
| `WEBAUTHN_ORIGIN` | `https://zev.example.ch` | Vollständige Origin für Passkeys |
| `CREDENTIAL_ENCRYPTION_KEYS` | *(separat generieren, siehe unten)* | Vor dem Upgrade für OAuth, Einstiegslinks und Rechnungs-QR-Codes einrichten |
| `MFA_ENCRYPTION_KEYS` | *(generiert, siehe unten)* | Verschlüsselt Zwei-Faktor-Geheimnisse; ohne diesen Schlüssel kann niemand eine Authenticator-App einrichten |
| `PRIVILEGED_MFA_ENFORCE_AT` | *(leer für sofortige Aktivierung)* | Optionaler Stichtag bei einem Upgrade. Lesen Sie vorher den Abschnitt [Erweiterte Rechte](11-roles-and-permissions.md#erweiterte-rechte) |
| `BACKUP_ENCRYPTION_KEYS` | *(generiert, siehe unten)* | Verschlüsselt Sicherungsarchive. Im Produktivbetrieb verweigert openZEV Sicherungen ohne Schlüssel, ausser Sie setzen explizit `BACKUP_REQUIRE_ENCRYPTION=False`, um unverschlüsselte Sicherungen zu erlauben. Siehe [Sicherungen](18-backups.md). |
| `INTEGRATION_ENCRYPTION_KEYS` | *(optional, ein Fernet-Schlüssel wie bei `MFA_ENCRYPTION_KEYS`)* | Verschlüsselt die API-Schlüssel, die Teilnehmer für die Verbindung mit Solar Manager eingeben. Das Setzen schaltet auch die Funktion [Eigene Energiedaten](20-energy-data.md) ein (ein Admin kann sie weiterhin ausschalten); ohne Schlüssel funktionieren nur Push- und Dateiquellen |

Prüfen Sie vor **OAuth-Upgrades**, ob der Anbieter PKCE mit `S256` unterstützt.
Neue Konten benötigen `email_verified: true`, ausser ein Admin aktiviert **Fehlende
E-Mail-Verifizierungsangabe zulassen** für einen vertrauenswürdigen Anbieter, der diese Angabe weglässt.
Prüfen Sie vor dem Upgrade einer bestehenden Installation die
[OAuth-Upgrade-Anforderungen](14-admin-console.md#oauth).

Generieren Sie jeden Schlüssel separat in einem privaten Terminal mit Python 3.
Die Befehle für die Authenticator-App und die Zugangsdaten benötigen das Paket `cryptography`.
Halten Sie die Ausgabe aus Logs, Tickets und der Versionsverwaltung fern.

```bash
python3 -c "import secrets; print(secrets.token_urlsafe(50))"                               # SECRET_KEY
python3 -c "import secrets; print(secrets.token_urlsafe(50))"                               # JWT_SIGNING_KEY
python3 -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"  # MFA_ENCRYPTION_KEYS
python3 -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"  # CREDENTIAL_ENCRYPTION_KEYS
python3 -c "import base64, os; print(base64.urlsafe_b64encode(os.urandom(32)).decode())"    # BACKUP_ENCRYPTION_KEYS
```

Verwenden Sie für jede Installation eigene Zufallswerte. Verwenden Sie weder das
Datenbankpasswort noch einen Verschlüsselungsschlüssel zum Signieren.
Bewahren Sie die Schlüssel sicher ausserhalb des Servers auf. Ein Verlust von
`MFA_ENCRYPTION_KEYS` macht eingerichtete Authenticator-Apps unbrauchbar, und ein Verlust von
`BACKUP_ENCRYPTION_KEYS` macht verschlüsselte Sicherungen unlesbar.

Was jeder Schlüssel schützt und was ein Verlust bedeutet:

| Schlüssel | Schützt | Bei Verlust |
|---|---|---|
| `BACKUP_ENCRYPTION_KEYS` | Sicherungsarchive **und gespeicherte Ziel-Zugangsdaten** | Verschlüsselte Sicherungen und gespeicherte S3-Geheimnisse, die diesen Schlüssel benötigen, können nicht mehr geöffnet werden. Behalten Sie alte Schlüssel, solange aufbewahrte Archive oder gespeicherte Geheimnisse davon abhängen; neue Sicherungen allein verschlüsseln gespeicherte Zugangsdaten nicht neu. Siehe [Sicherungen](18-backups.md). |
| `INTEGRATION_ENCRYPTION_KEYS` | Solar-Manager-API-Schlüssel der Teilnehmer | Diese Verbindungen können nicht mehr gelesen werden und zeigen *Neu verbinden*; jede betroffene Person muss ihren Schlüssel erneut eingeben. Sonst ist nichts betroffen. Behalten Sie alte Schlüssel während der Rotation (`manage.py rotate_integration_key`) in der Liste. |
| `MFA_ENCRYPTION_KEYS` | Zwei-Faktor-(TOTP-)Geheimnisse | Der Authenticator-Zugriff ist betroffen; dies ist nicht der Schlüssel für ein Sicherungsarchiv. Er wird beim Wiederherstellen dieser Geräte benötigt. |
| `CREDENTIAL_ENCRYPTION_KEYS` | OAuth-Client-Secrets, Einstiegslinks und Rechnungslinks | Ein fehlender Schlüssel blockiert betroffene Anmeldungen und Links, den Schlüsselwechsel und die gesamte [Wiederherstellung](18-backups.md#oauth-und-wiederverwendbare-links-schützen) einer betroffenen Sicherung. |
| `SECRET_KEY` | Django-Admin-Sitzungen und kurzlebige Signaturen, etwa für Links zum Zurücksetzen des Passworts | Ein Wechsel macht diese Signaturen ungültig. Nach dem Upgrade bleiben JWT-Sitzungen beim alleinigen Wechsel dieses Schlüssels gültig. |
| `JWT_SIGNING_KEY` | Zugriffs- und Aktualisierungstokens, auch beim Benutzerwechsel | Alle JWT-Sitzungen enden. Die Benutzer müssen sich neu anmelden. Gespeicherte Daten müssen nicht neu verschlüsselt werden. |

Das Backend prüft diese Konfiguration bei jedem Start. Fehlt ein Pflichtwert oder verweist er noch
auf einen Entwicklungs-Host, bricht der Migrationsschritt mit einem Fehler wie `accounts.E003`
(Hosts), `accounts.E005` (vertrauenswürdige Origins) oder `accounts.E006` (E-Mail-Backend) ab.
Prüfen Sie `docker compose logs migrate`, korrigieren Sie `.env` und führen Sie
`docker compose up -d` aus.

#### PostgreSQL-Passwörter

Führen Sie diese Befehle bei einer **Neuinstallation** einmal neben der Compose-Datei aus,
beim Bauen aus dem Quellcode im Hauptverzeichnis des Repositorys. Ein bestehendes
Verzeichnis wird nicht überschrieben. Verwenden Sie für die Entwicklung ein separates
Projekt mit eigenen Volumes.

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

Schützen Sie das Verzeichnis (Modus `0700`, keine zusätzlichen ACLs) und den Docker-Zugriff.
Die einzeln eingebundenen Dateien müssen auch für Container ohne Root-Rechte lesbar sein.
Jede enthält ein anderes Passwort aus 64 kleinen Hexadezimalzeichen. Sichern Sie das
Verzeichnis geschützt. Passwörter gehören weder in die gemeinsame `.env` noch in Git.
Zum Wechseln siehe [PostgreSQL-Passwörter ändern](12-troubleshooting.md#postgresql-passwörter-ändern).

| Datei und Rolle | Zugriff |
|---|---|
| `openzev` | Cluster-Administrator für Initialisierung, Rolleneinrichtung und Wiederherstellung des Zugangs |
| `openzev_migrate` | Besitzt die Django-Tabellen und ändert das Schema |
| `openzev_runtime` | Anwendung, Celery, Zustandsprüfung, Sicherung und Wiederherstellung. Kann Daten ändern und Zähler nach einer Wiederherstellung anpassen |

#### Ausgehende Proxys

OAuth-Anmeldung und Tarif-Downloads erfordern direkte Verbindungen. Ein zutreffendes `HTTP_PROXY`
oder `HTTPS_PROXY` oder ein beliebiges `ALL_PROXY` blockiert eine Anfrage, sofern `NO_PROXY` den
Host nicht abdeckt. Eine blockierte Anfrage protokolliert `proxy_required`.
Kleinbuchstaben-Variablen haben Vorrang; falls Docker `no_proxy` setzt, aktualisieren Sie diese
Liste ebenfalls.

Sofern die Netzwerkkonfiguration direkten Zugriff erlaubt, ergänzen Sie `NO_PROXY` der App um
Token-, Userinfo- und Tarif-Hosts. Nehmen Sie auch Weiterleitungsziele der Tarif-Downloads auf und
geben Sie dem Worker dieselben Tarifausnahmen für geplante Aktualisierungen.

Verwenden Sie kommagetrennte Hostnamen. Jeder Eintrag gilt auch für Subdomains, sodass `example.org`
auch `login.example.org` abdeckt. Python unterstützt hier weder CIDR-Bereiche noch Wildcard-Domains
wie `*.example.org`.

#### Dokumente für Teilnehmer hochladen

openZEV prüft die Struktur jedes neu hochgeladenen Betreiber-PDFs lokal.
Die Dateigrösse ist standardmässig auf 10 MiB begrenzt. Mit `INBOX_MAX_UPLOAD_BYTES`
können Sie die Serverlimite senken. Das Formular erlaubt immer höchstens 10 MiB.
Erlauben Sie am Reverse-Proxy 11 MiB für die Datei und die Formularfelder.
Pro Konto sind standardmässig sechs Uploads pro Minute möglich
(`INBOX_UPLOAD_THROTTLE_RATE=6/minute`).

Für eine zusätzliche Malware-Prüfung binden Sie das Verzeichnis des Unix-Sockets
eines vertrauenswürdigen lokalen ClamAV-Dienstes in jeden Webcontainer ein.
Gewähren Sie dem Webbenutzer Zugriff, setzen Sie `INBOX_CLAMD_SOCKET` auf
den absoluten Socket-Pfad im Container und erstellen Sie die Webcontainer neu.
Halten Sie die Signaturen aktuell, erlauben Sie Prüfungen bis zur maximalen
Dateigrösse und schützen Sie Dateien, Protokolle und Prüfergebnisse.
Deaktivieren Sie die externe Übermittlung. Schlägt die Prüfung fehl, erfolgt
keine Zustellung. Bei leerer Einstellung gelten die eingebauten PDF-Prüfungen.

#### Anwendungslogs

Erstellen Sie API, Worker und Scheduler nach jeder Änderung einer Log-Einstellung neu.

| Einstellung | Standard | Zulässige Werte |
|---|---|---|
| `LOG_LEVEL` | `INFO` | `DEBUG`, `INFO`, `WARNING`, `ERROR`, `CRITICAL` |
| `LOG_FORMAT` | `json` im Produktivbetrieb, `plain` bei `DEBUG=True` | `json`, `plain` |

Führen Sie auf einer Release-Installation `docker compose logs --no-log-prefix app worker beat` aus.
Erfassen Sie sowohl stderr (Anwendungslogs) als auch stdout (Zugriffslogs). Konfigurieren Sie Ihren
Log-Collector für verschachtelte Elastic-Common-Schema-JSON-Lines (JSONL). Startbefehle geben unter
Umständen auch Klartext aus. Behalten Sie `INFO` bei, um erfolgreiche Anfragen, Rechnungserstellung
und Zustellungen zu sehen.

Finden Sie eine Rechnung über `openzev.invoice_id` und verfolgen Sie `http.request.id` bis in den
Worker. Verwenden Sie `openzev.task_id` für Wiederholungsversuche. Servergenerierte IDs stimmen
direkt mit dem Audit-Log überein. Client-IDs einschliesslich UUIDs erscheinen als `sha256-` gefolgt
von den ersten 32 Hex-Zeichen des SHA-256-Fingerabdrucks der ursprünglichen ID.

Das mitgelieferte nginx verwendet immer JSONL. Prüfen Sie `nginx.access` auf Proxy-Fehler und
`openzev.completed=false` auf unvollständige Übertragungen. Native Serverfehler werden zum Schutz
von Anfragedaten unterdrückt, sodass Socket-Fehler und andere Proxy-Fehlerdetails nicht verfügbar
sind. Konfigurieren Sie externe Proxys separat so, dass Pfade, Abfrageparameter und Header
ausgeschlossen werden. Beschränken Sie Zugriff und Aufbewahrungsdauer, da Logs Konto- und
Gemeinschafts-IDs enthalten können. Lassen Sie das Konsolen-E-Mail-Backend im Produktivbetrieb
ausgeschaltet.

#### Private Prometheus-Metriken

Metriken sind standardmässig ausgeschaltet. **Jede Person, die den Listener erreichen kann, kann
Instanzsummen über alle Gemeinschaften hinweg lesen.** Beschränken Sie den Zugriff auf Scraper.
Veröffentlichen Sie den Port nicht auf dem Host, in öffentlichen Proxys oder im Ingress.

Setzen Sie `METRICS_ENABLED=true` in der Umgebungsdatei und erstellen Sie den Web-Container neu. In
der Entwicklung setzen Sie die Variable in der Shell, die Compose ausführt. Erfassen Sie einen
Exporter pro Installation über das private Netzwerk. Verwenden Sie `backend:9100` im geteilten Stack
oder diesen Job für den Release-Stack. Übernehmen Sie allfällige Änderungen von `METRICS_PORT` oder
`METRICS_PATH` (Standard `/metrics`) in Prometheus.

```yaml
scrape_configs:
  - job_name: openzev
    scrape_interval: 30s
    scrape_timeout: 10s
    static_configs:
      - targets: ["app:9100"]
```

Richten Sie Alarme sowohl für `up{job="openzev"} == 0` als auch für
`openzev_metrics_collection_success{job="openzev"} == 0` ein. Der erste erkennt fehlgeschlagene
Abfragen, der zweite fehlende Messwerte auch bei HTTP 200. Für Zustellfehler verwenden Sie
`openzev_invoice_emails{status="failed"}`. Ein erfolgreicher erneuter Versuch hebt den Fehler dieser
Rechnung wieder auf. `status="unknown"` zählt E-Mails, deren Versand unterbrochen wurde und die
möglicherweise angekommen sind. Siehe die
[Metrik-Referenz](../../specs/2026-09-observability-logging-and-metrics.md#7-private-prometheus-exporter-phase-2a).

#### Sicherheitswarnungen

Laden Sie die optionalen [Alarmregeln](https://github.com/splattner/openzev/blob/main/deploy/prometheus/README.md)
in Prometheus und konfigurieren Sie Alertmanager. Testen Sie mit synthetischen
Daten und einem isolierten Empfänger. Prüfen Sie Warnungen im
[Audit-Log der Plattform](14-admin-console.md#audit-logs). Melden Sie kritische
Warnungen sofort der Einsatzleitung. Legen Sie für geschützte externe Kopien
eigene Löschfristen fest. Die lokale Datenbereinigung erfasst sie nicht.

#### Anfrage-, Task- und Scheduler-Metriken

Um
[Workload-Metriken](../../specs/2026-09-observability-logging-and-metrics.md#73-workload-metrics-phase-2b)
einzuschliessen, setzen Sie zusätzlich `METRICS_WORKLOADS_ENABLED=true` und erstellen Sie Web-,
Worker- und Beat-Container neu. Der Web-Listener enthält HTTP-Latenz, Anfragezahlen und
Ratenbegrenzungs-Ablehnungen. Ergänzen Sie die privaten Ziele um `worker:9100` und `beat:9100` für
Task-Versuche und Scheduler-Aktivität. Erfassen Sie jede Replica. Nur das Web-Ziel enthält
instanzweite Gauges.

Compose speichert Zähler im Shared Memory. Wenn der Speicher ausfällt oder knapp wird, meldet der
Web-Exporter `openzev_metrics_collection_success{collector="workload"} 0`. Reine Workload-Ziele
schlagen beim Scraping fehl. Prüfen Sie Berechtigungen und verfügbaren Speicher, erhöhen Sie bei
Bedarf das Shared-Memory-Budget und starten Sie den betroffenen Dienst neu. Ein Neustart setzt die
Zähler dieser Replica zurück.

Berechnen Sie die Rate pro Ziel, bevor Sie Replicas addieren. Um beispielsweise Views zu finden, die
in den letzten fünf Minuten pro Sekunde Serverfehler lieferten:

```promql
sum by (view) (rate(openzev_http_request_duration_seconds_count{status=~"5.."}[5m]))
```

Überwachen Sie die Zielverfügbarkeit und alarmieren Sie, wenn
`time() - openzev_celery_beat_last_tick_timestamp_seconds > 60` oder
`absent(openzev_celery_beat_last_tick_timestamp_seconds)` über den Start hinaus bestehen bleibt.
Passen Sie den Schwellenwert an, falls Sie das Scheduler-Intervall verändern.

#### Proxy-Adressen reservieren

Wählen Sie **vor dem ersten Start** feste Adressen. Für einen TLS-Proxy auf einem
dedizierten Host legen Sie neben der Compose-Datei des Releases eine
`docker-compose.override.yml` mit folgendem Inhalt an. Wählen Sie ein freies Subnetz.
In diesem Beispiel erreicht der Host-Proxy nginx über das Gateway `172.20.0.1`.
Setzen Sie in `.env` den Wert `TRUSTED_PROXY_CIDRS=127.0.0.1,172.20.0.1`.

```yaml
networks:
  default:
    ipam:
      config:
        - subnet: 172.20.0.0/24
          gateway: 172.20.0.1
          ip_range: 172.20.0.128/25
```

Beim **getrennten Build aus Quellcode** ergänzen Sie die Override-Datei um
folgenden Block. Die Frontend-Adresse liegt ausserhalb des dynamischen Bereichs.
Setzen Sie in `backend/.env` den Wert `TRUSTED_PROXY_CIDRS=127.0.0.1,172.20.0.1,172.20.0.5`.

```yaml
services:
  frontend:
    networks:
      default:
        ipv4_address: 172.20.0.5
```

Mit `docker compose create` erstellen Sie Netzwerk und Container ohne Start.
Prüfen Sie das Gateway mit `docker network inspect openzev_default` (ersetzen Sie `openzev`
durch den Projektnamen). Wenn Sie diese Zusatzdatei verwenden und `-f` angeben,
fügen Sie bei jedem Befehl zuletzt
`-f docker-compose.override.yml` hinzu. Bei einem TLS-Proxy im Container
reservieren Sie dessen Adresse im privaten Netz in seiner eigenen Compose-Datei.
Vertrauen Sie dann dieser Adresse anstelle des Host-Gateways. Lesen Sie vor der
Freigabe des Dienstes [Schritt 4](#4-https-vorschalten).

### 3. Stack starten

```bash
docker compose config --images
docker compose run --rm --no-deps bootstrap python compose_postgres.py check
docker compose up -d
docker compose ps -a
```

Vergleichen Sie die Images mit dem Release. Stoppen Sie bei jedem Fehler. `check` prüft
die drei Dateien vor der Initialisierung. Sobald PostgreSQL bereit ist, legt `bootstrap`
die Rollen an oder prüft sie. `migrate` führt die Migrationen aus und vergibt die Rechte.
Erst danach starten Anwendung, Worker und Beat. Prüfen Sie bei Problemen
`docker compose ps -a` und `docker compose logs bootstrap migrate`. Beheben Sie
die Ursache und wiederholen Sie `docker compose up -d`. Siehe [Datenbank](12-troubleshooting.md#datenbank).

#### Neustarts und Zustand

Dauerhaft laufende Dienste starten nach Abstürzen und Neustarts wieder.
Ein mit `docker compose stop` gestoppter Stack bleibt bis zu `docker compose up -d`
gestoppt. Damit die Dienste nach einem Neustart wieder laufen, muss Docker
selbst beim Booten starten (auf den meisten Linux-Servern `sudo systemctl enable docker`). Bei
Podman aktivieren Sie den Dienst `podman-restart` und prüfen, ob Ihre Version die Richtlinie
`unless-stopped` unterstützt. Beim Neustart prüfen die Dienste, ob Migrationen ausstehen.
Wiederholen Sie nach einem unterbrochenen Upgrade `docker compose up -d`.

`docker compose ps` zeigt den Zustand von `app`:

| Status | Bedeutung |
|---|---|
| `Up … (healthy)` | Die lokale Prüfung erreicht openZEV und die Datenbank. Prüfen Sie den öffentlichen HTTPS-Proxy separat. |
| `Up … (health: starting)` | Wartet auf die erste erfolgreiche Zustandsprüfung. Die Migrationen sind abgeschlossen |
| `Up … (unhealthy)` | Läuft, aber Anfragen schlagen fehl. Prüfen Sie `docker compose logs app db`. Docker startet einen Container wegen `unhealthy` nicht automatisch neu |
| `Restarting` | Der Container beendet sich immer wieder, meist wegen eines Konfigurationsfehlers. Prüfen Sie `docker compose logs app` |

Die Prüfung läuft einmal pro Minute und erscheint im Zugriffslog als `oauth-providers-public`.

Das Stoppen oder Aktualisieren des Stacks kann bis zu fünf Minuten dauern, da der Worker zuerst den
laufenden Rechnungslauf, E-Mail-Versand oder die Sicherung abschliesst.

### 4. HTTPS vorschalten

Bei `DEBUG=False` sind die Login- und CSRF-Cookies mit `Secure` markiert, sodass Browser sie nur
über HTTPS senden — und die Produktivvorlage leitet HTTP auf HTTPS um (`SECURE_SSL_REDIRECT=True`).
Eine öffentliche Instanz benötigt daher TLS-Terminierung. Ein auf dem Host installierter Proxy
erreicht `http://127.0.0.1:8080`; ein containerisierter Proxy erreicht `app:8080` in einem privaten
Container-Netzwerk ohne veröffentlichten Host-Port. Bei getrennten Containern verwenden Sie
`frontend:8080`. Beschränken Sie den Zugriff auf diesen Port auf den TLS-Proxy. Er muss
`X-Forwarded-For` mit der IP-Adresse des anfragenden Clients (ohne Port) und
`X-Forwarded-Proto` mit dem externen Schema (`https` bei HTTPS) überschreiben.
Leiten Sie `Host` und `Authorization` unverändert weiter.

**Setzen Sie vor dem Start von Compose `TRUSTED_PROXY_CIDRS`.** Alle Produktiv-Stacks
setzen `NUM_PROXIES=2`. Der mitgelieferte nginx hängt die Adresse der Gegenstelle
an die Client-Adresse an. openZEV prüft beide Proxys, bevor es die Client-IP für
Audit und Ratenlimits verwendet oder weitergeleitetes HTTPS akzeptiert. Trennen
Sie die IP-Adressen oder exklusiven Proxy-Netze in CIDR-Schreibweise durch Kommas.
Schreiben Sie in IPv6 eingebettete IPv4-Adressen als reine IPv4-Adressen.
Nehmen Sie `127.0.0.1` für die lokale Zustandsprüfung und den Fullstack-nginx auf.

| Installation | Beispiel für `TRUSTED_PROXY_CIDRS` |
|---|---|
| Fullstack aus Release oder Quellcode, Host-Proxy erreicht nginx über das Bridge-Gateway `172.20.0.1` | `127.0.0.1,172.20.0.1` |
| Fullstack, privater TLS-Proxy-Container mit IP `172.21.0.5` | `127.0.0.1,172.21.0.5` |
| Getrennter Build aus Quellcode mit obigem Host-Proxy und Frontend-nginx unter `172.20.0.5` | `127.0.0.1,172.20.0.1,172.20.0.5` |
| Getrennter Build mit obigem privatem Proxy und Frontend-nginx | `127.0.0.1,172.21.0.5,172.20.0.5` |

Prüfen Sie die Quelladresse bei jedem Empfänger. Besonders im Rootless-Betrieb kann sie
vom Gateway in `docker network inspect` abweichen. Alle eingetragenen Adressen gelten
bei jedem Schritt als vertrauenswürdig. Vertrauen Sie dem Gateway nur auf einem
dedizierten Host, auf dem keine fremden Prozesse darüber auf den Port zugreifen
können. Isolieren Sie den Proxy andernfalls
in einem privaten Netzwerk. Vertrauen Sie nie dem gesamten gemeinsam genutzten Netz.
Eine fehlende Liste verhindert den Start. Eine falsche Adresse oder ein fehlender
Header kann eine HTTPS-Weiterleitungsschleife verursachen.

Öffnen Sie die App über die öffentliche `https://`-URL. Nur für einen explizit isolierten
lokalen Smoke-Test sollte `SECURE_SSL_REDIRECT=False` gesetzt werden.

Aktualisieren Sie Frontend und API gemeinsam. Leiten Sie den `Origin`-Header
unverändert weiter. Laden Sie nach dem Update offene Tabs neu und starten
Sie laufende OAuth-Anmeldungen erneut.

Alle Websites, die Cookies für die übergeordnete Domain setzen können,
müssen vertrauenswürdig sein. Vergleichen Sie bei `accounts.W003` die Werte
von `FRONTEND_URL` und `CSRF_TRUSTED_ORIGINS`. Lassen Sie Leerzeichen, Pfade,
abschliessende Schrägstriche und Port 443 weg. Prüfen Sie bei `csrf_origin`
oder `csrf_referer` zusätzlich die Browser-Origin und das weitergeleitete
HTTPS-Schema, bei `csrf_cookie` oder `csrf_token` die Cookie-Einstellungen.

**HSTS am HTTPS-Proxy.** Belassen Sie `SECURE_HSTS_SECONDS=0` in Django.
Erstellen Sie nach Änderungen an `.env` die Container mit `docker compose up -d` neu.
Prüfen Sie Weiterleitungen, Zertifikatserneuerung und Anmeldung. Entfernen
Sie dann die Kommentarzeichen der HSTS-Zeilen für Ihren Proxy unten.
Prüfen Sie, ob HTTPS-Seiten, statische Dateien, API-Antworten und Fehlerseiten
genau einen Header `Strict-Transport-Security` mit `max-age=300` enthalten.
Erhöhen Sie den Wert erst danach auf `31536000` (ein Jahr).

Verzichten Sie auf Preloading. Aktivieren Sie `includeSubDomains` nur, wenn
alle heutigen und künftigen Subdomains HTTPS unterstützen. Um HSTS zurückzunehmen,
senden Sie `max-age=0` über HTTPS. Entfernen Sie nur den Header, bleibt die Regel
im Browser bis zum Ablauf gültig. Die Regel einer übergeordneten Domain kann weiter gelten.

**Caddy** beschafft und erneuert das Zertifikat selbständig. Ist Caddy auf demselben Host
installiert, genügt dieses gesamte `Caddyfile`:

```caddyfile
zev.example.ch {
    # header Strict-Transport-Security "max-age=300"
    reverse_proxy 127.0.0.1:8080
}
```

Läuft Caddy stattdessen als Container in diesem Compose-Projekt, binden Sie ihn an dasselbe private
Netzwerk, entfernen die `ports`-Zuordnung der Anwendung und verweisen auf den Dienst:
`reverse_proxy app:8080`.

**Traefik** (v2 oder v3, mit Docker-Provider, einem HTTPS-Entrypoint und einem bereits
eingerichteten Certificate Resolver) routet über Container-Labels. Legen Sie eine
`docker-compose.override.yml` neben `docker-compose.yml` ab; Compose führt sie automatisch zusammen.
Sie verbindet `app` mit dem Netzwerk von Traefik und beendet die Veröffentlichung von Port `8080`,
sodass der einzige Zugang über Traefik führt:

```yaml
services:
  app:
    ports: !reset []            # benötigt Docker Compose 2.24 oder neuer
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
    external: true              # das Netzwerk, an dem Traefik hängt
```

Ersetzen Sie `proxy`, `websecure` und `letsencrypt` durch die Namen von Netzwerk, Entrypoint und
Resolver Ihres Traefik-Setups sowie `zev.example.ch` durch Ihre Domain. Bei älteren
Compose-Versionen löschen Sie die Zeile `ports` und entfernen die Zuordnung `127.0.0.1:8080:8080`
von Hand aus `docker-compose.yml`.

Reservieren Sie die IP von Traefik im externen Netzwerk `proxy` in der Traefik-Konfiguration.
Lassen Sie `forwardedHeaders.insecure` deaktiviert und schliessen Sie
nicht vertrauenswürdige Quellen aus `forwardedHeaders.trustedIPs` aus. Vergleichen Sie
nach der Einrichtung die Audit-Adressen aktueller `auth.login`-Ereignisse aus zwei
verschiedenen Netzen. Wer eine öffentliche IP-Adresse teilt, teilt weiterhin das
Ratenlimit. Prüfen Sie in einer isolierten Testumgebung, ob eine synthetische Anfrage
mit abweichendem `X-Forwarded-For` über den TLS-Proxy weiterhin die bekannte
Quelladresse im Audit-Protokoll ergibt. Prüfen Sie bei [wiederholten
Weiterleitungen oder geteilten Ratenlimits](12-troubleshooting.md#gemeinsame-429-fehler)
die Warnungen `proxy-chain-rejected` des Backends. Eigene Proxy-Ketten beschreibt die
[Proxy-Referenz](../../../charts/openzev/README.md#reverse-proxies-and-num_proxies).

Leiten Sie den HTTP-Header `Cache-Control: private, no-store` von openZEV unverändert weiter.
Falls Ihr Proxy oder CDN Antworten zwischenspeichert, nehmen Sie die API (`/api/`), den optionalen
Admin-Bereich (`/admin/`) und Seiten mit Token vom Caching aus. Das gilt auch für Weiterleitungen
und Fehlerantworten. Ignorieren Sie bei `/i/`, `/join/`, `/signin/`, `/verify-email`,
`/reset-password`, `/confirm-email-change` und `/oauth/callback` die Gross- und Kleinschreibung.
Dateien mit einem Hash im Namen unter `/assets/` können Sie weiterhin ein Jahr lang zwischenspeichern.

> **Medien privat halten.** Die mitgelieferte Produktivkonfiguration liefert `/media/` nicht aus.
> Eigene Proxys und Speicher müssen ebenfalls den direkten Zugriff auf Rechnungsdateien und
> Export-ZIPs verhindern. openZEV stellt Downloads über die API bereit. Ein gültiger
> [Teilnehmer-Rechnungslink](02-zev-setup.md#teilnehmer-zugang-über-die-rechnung) erlaubt dessen
> Inhaberin oder Inhaber ausserdem, diese eine Rechnung ohne Anmeldung herunterzuladen.

### 5. Erstes Admin-Konto anlegen

Siehe [Erstes Admin-Konto anlegen](#erstes-admin-konto-anlegen) weiter unten.

### 6. Sicherungen und Updates

**Konten mit erweiterten Rechten benötigen standardmässig sofort zwei Faktoren.** Prüfen Sie vor dem Upgrade [Anmeldung, Wiederherstellung und Schlüsselwechsel](11-roles-and-permissions.md#erweiterte-rechte). Für eine Übergangszeit setzen Sie vor dem ersten Neustart auf allen Servern denselben festen Zeitpunkt für `PRIVILEGED_MFA_ENFORCE_AT`.

**Upgrade von Compose mit einem Proxy-Schritt.** Stellen Sie vor dem Update sicher,
dass der TLS-Proxy **beide** Header `X-Forwarded-For` und `X-Forwarded-Proto` überschreibt.
Andernfalls könnte der Client seine Adresse für Audit und Ratenlimits selbst wählen.
Setzen Sie [`TRUSTED_PROXY_CIDRS`](#4-https-vorschalten) und `NUM_PROXIES=2` in der
Umgebungsdatei. Tauschen Sie die Compose-Datei und die Images gemeinsam aus.
Die Dienstdefinition hat Vorrang bei der Anzahl der Proxys und enthält die neue
Zustandsprüfung. Stellen Sie für einen Rollback die alten Dateien und Images
gemeinsam wieder her. Bestehende Audit-Einträge behalten ihre Adressen.

Falls das von Compose verwaltete Netzwerk ein anderes Subnetz braucht, planen
Sie eine Unterbrechung ein. Erstellen Sie eine Sicherung und lassen Sie laufende
Aufträge abschliessen. Führen Sie mit den bisherigen Dateien `docker compose down`
**ohne `-v`** aus, damit die Volumes erhalten bleiben. Behalten Sie Projekt- und
Volume-Namen bei. [Reservieren Sie die Proxy-Adressen](#proxy-adressen-reservieren)
in der neuen Konfiguration, laden oder bauen Sie die neuen Images und führen Sie
`docker compose create` aus. Prüfen Sie Gateway und Proxy-Adressen vor
`docker compose up -d`. Gehen Sie beim Wiederherstellen des alten Subnetzes
genauso vor.

Überprüfen Sie die Audit-Zugriffsrechte und Aufbewahrungsdauer. Neue Ereignisse können
Client-IPs zeigen, wo bisher eine Proxy-Adresse stand. Admins sehen alle Ereignisse.
Verwaltungen und Personen mit Leserechten sehen die Adressen bei Ereignissen ihrer
Gemeinschaften. Audit-Exporte enthalten keine IPs. Die automatische Bereinigung entfernt
die Adressen nach `PRIVACY_AUDIT_NETWORK_RETENTION_DAYS` Tagen (Standard 365, bei 0
bleiben sie erhalten).

Prüfen Sie vor einem Upgrade die [Einstellungen für ausgehende Proxys](#ausgehende-proxys) und
bewahren Sie eine
[geprüfte Sicherung für ein Rollback](18-backups.md#upgrade-und-rückkehr-zur-früheren-version) auf.
Falls Sie einen gemeinsamen HTTP-Cache verwenden, aktivieren Sie vor dem Upgrade die
[Ausnahmen für private Antworten](#4-https-vorschalten).

#### Signaturschlüssel wechseln

**Vor dem Upgrade** ergänzen Sie `JWT_SIGNING_KEY` mit einem neuen Wert aus
[Schritt 2](#2-env-konfigurieren). Behalten Sie einen starken `SECRET_KEY`,
wenn Sie wissen, wie er erzeugt wurde. Jeder Signaturschlüssel braucht mindestens
32 Zufallsbytes. Bestehende Base64- oder Hex-Werte aus 32 Zufallsbytes sind
geeignet. Behalten Sie das Datenbankpasswort und die Verschlüsselungsschlüssel.

Setzen Sie die Werte direkt ein. openZEV löst `$VARIABLE` für diese Schlüssel
nicht mehr auf. In der Compose-Datei `.env` verhindern einfache Anführungszeichen,
dass Compose ein `$` im Wert als Variablenverweis interpretiert.

1. Planen Sie ein Wartungsfenster und bitten Sie die Benutzer, ihre Arbeit zu speichern.
   Sperren Sie den Zugriff, lassen Sie laufende Anfragen abschliessen und stoppen Sie
   die alten Anwendungsprozesse. Das erste Upgrade beendet alle JWT-Sitzungen,
   einschliesslich Bearer-Tokens und hinterlegter Admin-Tokens beim Benutzerwechsel.
2. Erstellen Sie alle Django-Prozesse mit denselben Schlüsseln und derselben
   `FRONTEND_URL` neu, auch Worker, Beat und den optionalen Metrikexporter.
   - **Compose** — `docker compose up -d` übernimmt die Änderungen. `docker compose restart` behält die alte Umgebung.
   - **Kubernetes** — folgen Sie der [Anleitung zum Chart-Upgrade](../../../charts/openzev/README.md#django-and-jwt-signing-keys).
3. Prüfen Sie Anmeldung und Token-Erneuerung, bevor Sie den Zugriff wieder freigeben.

Gehen Sie beim Schlüsselwechsel gleich vor. Ein Wechsel von `JWT_SIGNING_KEY`
oder des Ausstellers beendet JWT-Sitzungen sofort. Wechseln Sie `SECRET_KEY` für
Django-Signaturen separat. Falls beide offengelegt worden sein könnten, ersetzen
Sie beide. API-Schlüssel bleiben gültig. [Widerrufen Sie unbekannte Schlüssel](16-api-keys.md#schlüssel-widerrufen).

**Rollback.** Diese Änderung erfordert keine Datenbankmigration. Erzeugen Sie vor
dem Start einer kompatiblen älteren Version, die JWTs mit `SECRET_KEY` signiert,
einen neuen `SECRET_KEY`. Der alte Schlüssel kann noch nicht abgelaufene Tokens
wieder gültig machen.

#### Weitere Voraussetzungen für das Upgrade

**Beim Umstieg auf die neuen Links** aktualisieren Sie Frontend, API und alle Worker
gemeinsam. Leiten Sie den Header `Authorization` weiter. Leeren Sie den Cache für Einstiegsseiten
und öffentliche API-Antworten und laden Sie offene Tabs neu. Alte QR-Codes bleiben gültig.
Bereits zugestellte PDFs behalten ihren QR-Code. Damit auch neue Links funktionieren, wechseln
Sie nur auf Versionen zurück, die Links mit `#` und die zugehörigen API-Anfragen unterstützen.

Falls Ihr Reverse Proxy HTTP Basic Authentication verlangt, prüfen Sie vor dem Upgrade
die Regeln für `/api/v1/public/invoices/`. Anfragen für Rechnungen, Diagramme und PDFs
verwenden `Authorization` bereits für den Rechnungslink. Im selben Header können sie
keine zusätzlichen Basic-Zugangsdaten senden.

**Passwörter beim Upgrade.** Auch per Skript mit `createsuperuser`
gesetzte Passwörter benötigen mindestens 15 Zeichen. Ältere Versionen entfernten
teils Leerzeichen am Anfang und Ende. Falls die Anmeldung scheitert, versuchen
Sie es ohne diese Leerzeichen. Nach einem Rollback kann bei neuen Passwörtern mit
solchen Leerzeichen ein Zurücksetzen per E-Mail nötig sein. Widerrufene Sitzungen
und Anmeldelinks bleiben ungültig.

**Der Produktivbetrieb erfordert PostgreSQL.** Setzen Sie bei `DEBUG=False` `DATABASE_URL` vor dem
Upgrade auf eine `postgres://`- oder `postgresql://`-URL. Compose setzt dies automatisch. Bei Helm
verwenden Sie `database.url` oder das bestehende Datenbank-Secret. Beide Anwendungs-Images enthalten
keinen MySQL-Treiber mehr.

**Der Wechsel auf getrennte PostgreSQL-Rollen erfordert ein Wartungsfenster.** Wechseln Sie
von PostgreSQL 18 (auch bei openZEV v1.32.0) auf 19, [verschieben Sie Datenbank und Medien auf neue Volumes](12-troubleshooting.md#compose-datenbank-und-medien-auf-neue-volumes-verschieben).
Bei gleicher Hauptversion und gleichem Mount [übernehmen Sie die bestehende Datenbank](12-troubleshooting.md#bestehende-compose-datenbank-übernehmen).
Eine Änderung von `OPENZEV_VERSION` allein lässt alte Stacks mit Administratorrechten weiterlaufen.

**E-Mails für Registrierung und Passwortzurücksetzung.** Ältere Celery-Worker verwerfen den
neuen Versandauftrag. Sperren Sie bei einem Update mit Compose oder Helm
`/api/v1/auth/register/` und `/api/v1/auth/password-reset/` am Proxy, bis die Migrationen
abgeschlossen und alle Worker aktualisiert sind. Prüfen Sie, ob SMTP-Einstellungen,
`FRONTEND_URL` und die Vorgabe zur Selbstregistrierung bei Workern und API übereinstimmen.

**Wiederaufnahme von Rechnungs-E-Mails.** Lassen Sie vor einem Upgrade über `invoices.0036` hinweg
eingereihte Rechnungs-Jobs fertig laufen. Die erste Prüfung danach betrachtet auch ältere
Rechnungen. Zeigt der neueste E-Mail-Logeintrag einen Versand bei oder nach der Freigabe, der
mindestens 30 Minuten zurückliegt, markiert openZEV die freigegebene Rechnung als versandt, ausser
der Teilnehmer ist archiviert. Bei der ersten Zustellung kann dabei das gespeicherte PDF unter **Meine
Dokumente** erscheinen und der Teilnehmer benachrichtigt werden. Die Prüfung sendet die Rechnung nie
erneut.

**Gedruckte Rechnungslinks.** Sperren Sie vor `invoices.0040` neue Anfragen und pausieren
Sie geplante Jobs. Lassen Sie Rechnungs-Jobs fertig laufen und stoppen Sie die alten
Webprozesse und Worker. Ein alter Worker könnte ein neues PDF durch eine Kopie ersetzen,
deren Code bereits widerrufen wurde. Das Upgrade kann auch Codes auf Nachdrucken deaktivieren.
Ein Zurücksetzen aktiviert sie nicht wieder. Suchen Sie im [Audit-Log](14-admin-console.md#audit-logs)
nach `invoice_link.legacy_retired`, um zu prüfen, wer ein [Ersatz-PDF](09-invoice-management.md#link-widerrufen) braucht.

> **Wartungsfenster erforderlich.** Stoppen Sie alte Schreibprozesse und Worker
> vor der automatischen Compose-Migration. Folgen Sie statt des normalen Neustarts
> für `accounts.0028`, `0029`, `0034` und `0035`–`0036` (MFA-Wiederherstellungscodes) der [Anleitung zur Herkunft der Zugangsdaten](../../credential-provenance-upgrade.md)
> und für `accounts.0037_protect_login_credentials` der
> [Anleitung für OAuth und Links](18-backups.md#oauth-und-wiederverwendbare-links-schützen).
> Behalten Sie die PostgreSQL-Hauptversion bei. Der Wechsel von 18 auf 19 erfordert ein separates
> [Datenbank-Upgrade](https://www.postgresql.org/docs/current/upgrading.html).

> **Browsersitzungen.** Bei `accounts.0033_browser_session` [alle alten Prozesse vor
> dem Upgrade stoppen und vor einem Rollback die Sitzungen widerrufen](../../browser-session-upgrade.md).
> Alle Benutzer müssen sich erneut anmelden.

- Richten Sie Sicherungen der Datenbank **und** des Volumes `backend_media` (Rechnungs-PDFs) ein,
  bevor Sie echte Teilnehmer abrechnen — siehe [Sicherungen](18-backups.md).
- Lesen Sie vor späteren Updates die Release Notes und erstellen Sie eine Sicherung.
  Sperren Sie den Zugriff, lassen Sie Aufträge abschliessen und stoppen Sie die Prozesse
  mit `docker compose stop app worker beat`. Laden Sie die neue `docker-compose.yml` herunter.
  Entfernen Sie Versionsvorgaben und prüfen Sie die Images mit `docker compose config --images`.
  Übernehmen Sie Ihre Netzwerkeinstellungen und Portbeschränkungen wieder.

  ```bash
  docker compose pull
  docker compose up -d
  ```

Falls Ihr Proxy oder CDN private Antworten zwischengespeichert hat, löschen Sie diese aus dem
Cache, sobald alle alten Backend- und nginx-Instanzen gestoppt sind.

**Wenn Sie eine eigene Kopie der Compose-Datei pflegen**, aktualisiert `OPENZEV_VERSION` nur die
Images. Übernehmen Sie diese Einstellungen aus der `docker-compose.yml` des neuen Releases und
führen Sie dann `docker compose up -d` aus:

- Setzen Sie `NUM_PROXIES: 2` unter `app.environment` (beim getrennten Build
  unter `backend.environment`). Dieser Wert hat Vorrang vor der Umgebungsdatei.
  Tragen Sie `TRUSTED_PROXY_CIDRS` in der Umgebungsdatei gemäss [Schritt 4](#4-https-vorschalten) ein.
- Datenbank-Secrets, Einrichtungsjobs, Umgebung und Abhängigkeiten als Einheit.
- `restart: unless-stopped` bei dauerhaft laufenden Diensten, einschliesslich `db` und `valkey`.
- Den Block `healthcheck` von `app`. Falls Sie den Container-Port geändert haben, passen Sie ihn
  dort ebenfalls an.
- `stop_grace_period: 5m` bei `worker`.

Der Container `app` stoppt nun, wenn sein Webserver oder Anwendungsprozess stoppt. Ohne
Neustart-Richtlinie bleibt er dann gestoppt.

Beim Upgrade von einem Release mit Redis ist der Message-Broker und Cache-Dienst nun Valkey, ein
Redis-kompatibler Server, und der Compose-Dienst heisst `valkey` statt `redis`. Es muss nichts
migriert werden: Broker und Cache halten keine Daten, die Sie behalten müssen (eingereihte Aufgaben
sind kurzlebig und der Cache füllt sich selbst neu), und die Verbindungs-URLs behalten das Schema
`redis://`. Führen Sie einmalig `docker compose up -d --remove-orphans` aus, um den alten Container
`redis` zu entfernen. Wenn Sie ein eigenes Redis statt des mitgelieferten betreiben, müssen Sie es
nicht ersetzen. Unter Kubernetes ersetzen `valkey.url` / `valkey.cacheUrl` die Schlüssel `redis.url`
/ `redis.cacheUrl` in den Helm-Werten; die alten Schlüssel funktionieren weiterhin, wenn sie gesetzt
sind (siehe die [Chart-README](../../../charts/openzev/README.md#upgrading-from-redis)).

Beim Upgrade auf den Schutz für Teilnehmer-Links behalten bestehende unabhängige Konten ihre
Passwörter, Sitzungen und API-Schlüssel. Erfolgt das Update zwischen dem Passwort- und dem
Zwei-Faktor-Schritt, starten Sie die Anmeldung neu; die alte Challenge wird nicht mehr akzeptiert.

**Erstes Upgrade auf die gehärteten Images:** Der HTTP-Port des Containers ändert sich von 80 auf
8080, die Host-Veröffentlichung wird auf Loopback beschränkt, und Prozesse laufen unter UID/GID 10001.
Ersetzen Sie die Release-Compose-Datei und aktualisieren Sie eigene Proxy-Ports; der direkte
LAN-Zugriff auf `http://server:8080` wird durch den HTTPS-Proxy oben ersetzt. HTTP leitet standardmässig weiter. Prüfen Sie vor der Freigabe die HSTS-Einstellungen
in [Schritt 4](#4-https-vorschalten). Ältere Vorlagen aktivieren HSTS für ein Jahr.

**Umstellung auf Cookies mit Präfix.** Nehmen Sie alte Instanzen aus dem Betrieb
und aktualisieren Sie Frontend und Backend gemeinsam. Laden Sie offene Tabs neu,
melden Sie sich erneut an und starten Sie laufende OAuth-Anmeldungen neu.
Nach einer Rückkehr zur alten Version können noch gültige alte Cookies wieder
funktionieren. Löschen Sie die Websitedaten und widerrufen Sie frühere Sitzungen,
wenn diese abgemeldet bleiben müssen.

Verwenden Sie für openZEV einen eigenen Hostnamen. Browser senden Anmelde-Cookies
an alle Pfade dieses Hosts. Schliessen Sie Cookies aus den Protokollen aus.

Sichern Sie Datenbank und Medien und stoppen Sie dann alle schreibenden Anwendungsprozesse, bevor
Sie die Besitzrechte bestehender Medien migrieren. Für den heruntergeladenen Release-Stack:

```bash
docker compose stop app worker beat
docker compose pull
docker compose run --rm --no-deps --user root app chown -R 10001:10001 /app/media
docker compose up -d
docker compose ps
```

Bestätigen Sie, dass die Anmeldung über HTTPS funktioniert und dass ein Upload sowie die
PDF-Erstellung einer Rechnung gelingen. Siehe [Aus dem Quellcode bauen](#aus-dem-quellcode-bauen)
für Migrationsbefehle des Quellcode-Stacks; Kubernetes-Betreiber sollten ausserdem die
[Chart-Upgrade-Hinweise](../../../charts/openzev/README.md#production-hardening) lesen.

### Synology NAS (Container Manager)

Auf einem Synology NAS läuft die Release-Datei als *Projekt* im **Container Manager** (vor DSM 7.2 *Docker*
genannt). Sie benötigen DSM 7.2 oder neuer auf einem Modell, das den Container Manager unterstützt.

1. Legen Sie in der **File Station** einen Ordner für den Stack an, zum Beispiel `docker/openzev`,
   und kopieren Sie `docker-compose.yml` hinein (wie in
   [Schritt 1](#1-release-dateien-herunterladen) heruntergeladen).
2. Füllen Sie die Einstellungen aus [Schritt 2](#2-env-konfigurieren) aus und speichern Sie sie
   unter dem Namen `.env` im selben Ordner — beispielsweise indem Sie `env.production.example` auf
   Ihrem Computer bearbeiten und als `.env` hochladen. Die File Station blendet Namen aus, die mit
   einem Punkt beginnen. Erstellen Sie dort auch die [PostgreSQL-Passwörter](#postgresql-passwörter)
   per SSH. Prüfen Sie die Unterstützung für Datei-Secrets und Abhängigkeiten vom erfolgreichen
   Abschluss eines Jobs.
   Tragen Sie vor der Projekterstellung die [Netzwerkeinstellungen](#proxy-adressen-reservieren)
   direkt in die Compose-Datei des Projekts ein. Jeder lokale Prozess, der den Port über das
   vertrauenswürdige Gateway erreicht, könnte die Client-IP vorgeben. Nutzen Sie DSM nur,
   wenn Sie den Zugang isolieren und beide Header überschreiben können. Verwenden Sie sonst
   einen privaten Proxy-Container mit reservierter IP und entfernen Sie die Portfreigabe.
3. Öffnen Sie **Container Manager → Projekt → Erstellen**, vergeben Sie einen Namen wie `openzev`,
   wählen Sie den Ordner als **Pfad** und wählen Sie **Vorhandene docker-compose.yml verwenden**.
   Klicken Sie sich durch die restlichen Seiten und schliessen Sie mit **Fertig** ab. DSM zieht die
   Images und startet den Stack.
4. Legen Sie das erste Admin-Konto an, wie unter
   [Erstes Admin-Konto anlegen](#erstes-admin-konto-anlegen) beschrieben. Verwenden Sie den
   Container `app` des Projekts: Verbinden Sie sich per SSH mit dem NAS und führen Sie im
   Projektordner `sudo docker compose exec app …` aus, oder öffnen Sie ein Terminal im Container
   `app` unter **Container Manager → Container**.

Was sich von einem normalen Linux-Server unterscheidet:

- **Port.** Der Stack veröffentlicht `8080`. Falls ein anderes Paket diesen Port bereits belegt,
  ändern Sie den Host-Port in `"127.0.0.1:8080:8080"` in `docker-compose.yml`, zum Beispiel auf
  `"127.0.0.1:8088:8080"`, und verwenden Sie diesen Port unten weiter.
- **HTTPS.** Lassen Sie DSM die TLS-Terminierung übernehmen: Beziehen Sie ein Zertifikat unter **Systemsteuerung
  → Sicherheit → Zertifikat** und legen Sie unter **Systemsteuerung → Anmeldeportal → Erweitert →
  Reverse Proxy** eine Regel von `https://zev.example.ch` (Port 443) auf `http://localhost:8080` an.
  Setzen Sie `ALLOWED_HOSTS`, `CSRF_TRUSTED_ORIGINS`, `FRONTEND_URL` und die Passkey-Einstellungen
  in `.env` wie in Schritt 2 auf diese Adresse und leiten Sie Namen und Ports auf Ihrem Router
  weiter. Lassen Sie den Proxy beide Header überschreiben und konfigurieren Sie die
  vertrauenswürdigen Adressen wie in [Schritt 4](#4-https-vorschalten) gefordert.
- **Neustarts.** Das Projekt verwendet dieselben [Neustart-Einstellungen](#neustarts-und-zustand)
  wie auf jedem anderen Server. Prüfen Sie es nach einem NAS-Neustart einmal unter **Container
  Manager → Projekt**.
- **Aktualisieren.** Befolgen Sie vor dem Neustart den
  [Upgrade-Hinweis](#6-sicherungen-und-updates). Ersetzen Sie `docker-compose.yml` durch die Datei
  des neuen Releases und entfernen Sie `OPENZEV_VERSION`. Übernehmen Sie Ihre Netzwerkeinstellungen und Portbeschränkungen wieder.
  Führen Sie für spätere Updates per SSH im
  Projektordner `sudo docker compose pull` und danach `sudo docker compose up -d` aus. Erstellen Sie
  vorher eine Sicherung. Befolgen Sie beim ersten Upgrade auf UID 10001 ausserdem die
  [Migration der Medien-Besitzrechte](#6-sicherungen-und-updates).
- **Sicherungen.** Datenbank und Rechnungsdateien liegen in Docker-Volumes, die DSMs eigene
  Sicherungswerkzeuge standardmässig nicht erfassen. Richten Sie die unter
  [Sicherungen](18-backups.md) beschriebenen Sicherungen ein und speichern Sie sie an einem Ort
  ausserhalb des NAS.

### Aus dem Quellcode bauen

Um die Images selbst zu bauen — für einen gepatchten Checkout oder eine Plattform, für die keine
fertigen Images veröffentlicht werden — verwenden Sie stattdessen eine Kopie des Repositorys:

```bash
git clone https://github.com/splattner/openzev.git
cd openzev
git checkout vX.Y.Z   # wählen Sie das neueste Release-Tag; main kann instabil sein
umask 077
cp backend/.env.production.example backend/.env   # ausfüllen und Netzwerk-Override wie in Schritt 2 anlegen
# PostgreSQL-Passwörter aus Schritt 2 neben den Compose-Dateien anlegen.
docker compose -f docker-compose.fullstack.yml -f docker-compose.override.yml build
docker compose -f docker-compose.fullstack.yml -f docker-compose.override.yml run --rm --no-deps bootstrap python compose_postgres.py check
docker compose -f docker-compose.fullstack.yml -f docker-compose.override.yml up -d
```

Mit `docker-compose.fullstack.yml` laufen Frontend und Backend wie beim Release in einem gemeinsamen
Container. Docker Compose baut das Anwendungsimage lokal und liest die Einstellungen aus
`backend/.env`. Mit `docker-compose.yml` laufen Frontend (nginx) und Backend in getrennten
Containern. Beide Varianten nutzen die oben beschriebene
[HTTPS-Proxy-Einrichtung](#4-https-vorschalten) und
[Neustart-Einstellungen](#neustarts-und-zustand). Bei getrennten Containern zeigt `backend` den
Health-Status statt `app`. Verwenden Sie bei jedem `docker compose`-Befehl für den
Fullstack-Stack mit Netzwerk-Override `-f docker-compose.fullstack.yml -f docker-compose.override.yml`.
Wenn Sie alle Einstellungen in der Basisdatei pflegen, lassen Sie `-f docker-compose.override.yml` weg.
Für ein Update sichern Sie Datenbank und Medien,
checken das neue Tag aus und bauen und starten dann unter Beachtung des
[Upgrade-Hinweises](#6-sicherungen-und-updates) neu.

Beim ersten Upgrade von unter root laufenden Images migrieren Sie die Besitzrechte, während alle
schreibenden Prozesse gestoppt sind. Für den aus dem Quellcode gebauten Fullstack-Stack:

```bash
docker compose -f docker-compose.fullstack.yml -f docker-compose.override.yml stop app worker beat
docker compose -f docker-compose.fullstack.yml -f docker-compose.override.yml build
docker compose -f docker-compose.fullstack.yml -f docker-compose.override.yml run --rm --no-deps --user root app chown -R 10001:10001 /app/media
docker compose -f docker-compose.fullstack.yml -f docker-compose.override.yml up -d
```

Für den geteilten Frontend/Backend-Quellcode-Stack:

```bash
docker compose stop backend worker beat
docker compose build
docker compose run --rm --no-deps --user root backend chown -R 10001:10001 /app/media
docker compose up -d
```

Prüfen Sie nach der gewählten Migration, ob Uploads und die Erstellung von Rechnungs-PDFs funktionieren.

## Produktivbetrieb auf Kubernetes (Helm)

Das Helm-Chart installiert Frontend, Backend, einen Celery-Worker, einen Celery-Beat-Scheduler,
einen Ingress und ein Volume für Rechnungsdateien. Es installiert **nicht** PostgreSQL oder Valkey
(Redis funktioniert ebenfalls) — stellen Sie beide selbst bereit (als verwalteten Dienst oder
separates Chart).

Prüfen Sie vor dem Upgrade einer bestehenden Installation die [einmalige Umstellung von Beat](../../../charts/openzev/README.md#celery-beat).

1. Falls der Namespace noch nicht existiert, erstellen Sie ihn mit `kubectl create namespace openzev`.
   Für einen anderen Namespace ändern Sie den Namen hier und nach jedem `-n`.
2. Kopieren Sie das [Chart-Beispiel](../../../charts/openzev/README.md#example-values) in `values-prod.yaml`.
   Tragen Sie Ihre Domain, vertrauenswürdige Origins, Passkey-Domain, Datenbank- und
   Valkey-Endpunkte, SMTP-Einstellungen und Ingress ein. Im Produktivbetrieb benötigen
   [Backups](../../../charts/openzev/README.md#backup-encryption-key) standardmässig einen Schlüssel.
   Ergänzen Sie den Verweis auf das zugehörige Secret und bei Bedarf die Verweise für
   [Authentifizierungs-Apps](../../../charts/openzev/README.md#two-factor-encryption-key) und
   [Pull-Integrationen](../../../charts/openzev/README.md#integration-encryption-key).
3. [Generieren Sie die Schlüssel](#2-env-konfigurieren) und [erstellen Sie die Secrets](../../../charts/openzev/README.md#use-as-a-helm-repo)
   für die Datenbank-URL, `SECRET_KEY`, `JWT_SIGNING_KEY`, das SMTP-Passwort und die
   konfigurierten Schlüssel im Namespace `openzev`.
4. Installieren Sie das Chart im selben Namespace.

   ```bash
   helm repo add openzev \
     https://splattner.github.io/openzev
   helm repo update
   helm upgrade --install openzev \
     openzev/openzev -n openzev \
     --wait -f values-prod.yaml
   ```

5. [Legen Sie das erste Admin-Konto an](#erstes-admin-konto-anlegen).

Prüfen Sie vor einem Upgrade die [Signaturschlüssel](#signaturschlüssel-wechseln).
Stoppen Sie vor den Migrationen die alten Pods. Bei einem rollenden
Upgrade können sie auf umbenannte Spalten zugreifen. Folgen Sie für
`accounts.0028`, `0029`, `0034` und `0035`–`0036` (MFA-Wiederherstellungscodes) der [Anleitung zur Herkunft der Zugangsdaten](../../credential-provenance-upgrade.md).
Setzen Sie für `accounts.0037_protect_login_credentials` dasselbe Secret für
Migration, Backend und Worker und folgen Sie der
[Anleitung für OAuth und Links](18-backups.md#oauth-und-wiederverwendbare-links-schützen).

Auch mit Helm erfordert `accounts.0033_browser_session` das
[Wartungsverfahren für Browsersitzungen](../../browser-session-upgrade.md).

Der Ingress benötigt aus demselben Grund wie oben TLS (`Secure`-Cookies), und das Backend führt beim
Start dieselbe Konfigurationsprüfung aus. Alle Chart-Werte, einschliesslich TLS, bestehender Secrets
sowie `backend.numProxies` und `backend.trustedProxyCidrs`, finden Sie in der
[Chart-README](../../../charts/openzev/README.md).

Um [private Prometheus-Metriken](#private-prometheus-metriken) zu aktivieren, nutzen Sie die
[Metrik-Einstellungen des Charts](../../../charts/openzev/README.md#private-prometheus-metrics). Der
Exporter hat einen eigenen internen Service.

Für ein bestehendes Medien-PVC lesen Sie die
[Medien-Upgrade-Hinweise des Charts](../../../charts/openzev/README.md#media-pvc), bevor Sie von
root-eigenen Dateien auf UID 10001 wechseln.

## Erstes Admin-Konto anlegen

Eine frische Produktivinstanz hat keine Konten, und die Anmeldeseite bietet keine Möglichkeit, einen
Admin anzulegen. Erstellen Sie den ersten über die Kommandozeile mit Djangos Befehl
`createsuperuser` im Backend-Container. Er fragt nach Benutzername, E-Mail-Adresse und Passwort:

```bash
# Docker Compose (Release docker-compose.yml)
docker compose exec app python manage.py createsuperuser

# Aus dem Quellcode mit der Zwei-Container-docker-compose.yml gebaut
docker compose exec backend python manage.py createsuperuser

# Kubernetes (Release "openzev" im Namespace "openzev")
kubectl -n openzev exec -it deploy/openzev-backend -- python manage.py createsuperuser
```

Das Konto erhält die Rolle **Admin**. Sie melden sich mit der **E-Mail-Adresse** an, nicht mit dem
Benutzernamen. Wählen Sie ein eigenes Passwort mit 15 bis 1024 Zeichen. openZEV prüft es
auch bei der Einrichtung per Skript. Bei einem schwachen Passwort legt openZEV kein Konto an,
selbst wenn Sie die Prüfung in Django überspringen. Siehe [Passwörter](11-roles-and-permissions.md#passwörter).

Um das Konto stattdessen aus einem Skript anzulegen, übergeben Sie das Passwort aus Ihrem Passwortmanager über die
exportierte Umgebungsvariable `DJANGO_SUPERUSER_PASSWORD`.

```bash
: "${DJANGO_SUPERUSER_PASSWORD:?DJANGO_SUPERUSER_PASSWORD setzen und exportieren}"
export DJANGO_SUPERUSER_PASSWORD
docker compose exec -e DJANGO_SUPERUSER_PASSWORD app \
  python manage.py createsuperuser --noinput --username admin --email admin@example.ch
```

Danach:

1. Öffnen Sie die Instanz im Browser und melden Sie sich mit dieser E-Mail-Adresse und diesem
   Passwort an.
2. Richten Sie nach Aufforderung einen Passkey oder eine Authenticator-App ein.
   Bewahren Sie die Wiederherstellungscodes sicher auf. Melden Sie sich
   mit zwei Faktoren erneut an. Während der Umstellung starten Sie unter **Konto → Sicherheit**.
3. Legen Sie die Konten der anderen Personen unter **Plattform → Konten → Benutzer** an, oder
   erstellen Sie eine Gemeinschaft samt erster Verwaltungsperson über den Assistenten unter **Plattform
   → ZEVs** — siehe [Plattformverwaltung](14-admin-console.md).
4. **Die Selbstregistrierung ist standardmässig eingeschaltet.** Jede Person, die die Anmeldeseite
   erreicht, kann sich registrieren, ihre E-Mail bestätigen und eine Gemeinschaft als
   Rechnungssteller und Verwaltung anlegen. Um die Registrierung einzuschränken, schalten Sie sie
   unter **Plattform → Einstellungen → Funktionen** aus, oder setzen Sie
   `FEATURE_ZEV_SELF_REGISTRATION_ENABLED=false` in `.env` und erstellen Sie die Container
   für die Anwendung und die Worker neu.

Prüfen Sie vor der Freigabe auch die Anmeldung eines zweiten Administrators.
Bei Verlust der Zugangsdaten hilft die [Anleitung zur Wiederherstellung](11-roles-and-permissions.md#ausgesperrt).

## Demo-Konten

Wählen Sie in der Demo auf localhost **Später einrichten**, um sich nur mit dem
Passwort anzumelden. Machen Sie die Demo nie öffentlich zugänglich.

Führen Sie `scripts/start-demo-environment.sh` aus oder
[laden Sie die Demodaten neu](#demodaten-zurücksetzen), um diese Konten auszuprobieren. ZEV 1 ist **ZEV
STWEG Sonnenhof** und ZEV 2 ist **ZEV Sonnenfirma AG**. Melden Sie sich als Rechnungssteller oder
Liegenschaftsverwaltung an, um zwischen beiden zu wechseln.

- Admin: `admin@openzev.local` / `admin1234`
- Rechnungssteller und Verwaltung: `owner@openzev.local` / `owner1234`
- Teilnehmer (ZEV 1): `anna@openzev.local` / `anna1234`
- Teilnehmer (ZEV 1, Wohnung 2 + Parkplatz mit Ladestation): `ben@openzev.local` / `ben1234`
- Teilnehmer (ZEV 2): `clara@openzev.local` / `clara1234`
- Einsicht (ZEV 1, nur lesen): `viewer@openzev.local` / `viewer1234`
- Liegenschaftsverwaltung (beide ZEVs): `manager@openzev.local` / `manager1234`
- Ehemalige Teilnehmer (ZEV 1, ausgezogen): `former@openzev.local` / `former1234`
- Gemeinsamer Haushalt (ZEV 1): `household@openzev.local` / `household1234`
- Organisation als Teilnehmer (ZEV 1): `organisation@openzev.local` / `organisation1234`
- Verwaltung von ZEV 1 per Freigabe + Teilnehmer von ZEV 2: `mixed@openzev.local` / `mixed1234`
- Einsicht von ZEV 1 bis 31. März des nächsten Jahres (Treuhand): `treuhand@openzev.local` /
  `treuhand1234`
- Noch kein ZEV, darf einen gründen: `newcomer@openzev.local` / `newcomer1234`
- Offene Einladung (ZEV 2 Einsicht, noch kein Passwort): `invitee@openzev.local`

«Letztes Jahr» bezeichnet unten das Jahr vor `--end-date`.

- **Datierte Rechnungssteller:** Otto Vorbesitzer (ohne Login) stellte die Rechnungen des
  Vorzeige-ZEV bis 30. Juni des letzten Jahres aus, Paula Producer ab 1. Juli.
- **Mieterwechsel:** Maria verliess Wohnung 3 nach Q1 des letzten Jahres, und die Musters übernahmen
  denselben Zähler. Marias Login zeigt nur ihre eine Rechnung; sie ist inzwischen weggezogen, und
  diese Rechnung behält ihre alte Adresse.
- **Parteien, die keine Teilnehmer sind:** Die Verwaltung Muster AG vertritt den Vorzeige-ZEV und
  verwaltet ihn über diese Rolle; Hans Hauswart ist ein Kontakt ohne Zugriff.
- **Grundeigentümer:** Jedes Haus des zweiten ZEV hat einen eigenen (Paula, Clara, Lukas). Die Rolle
  verleiht keinen Zugriff.

### Die Demo erkunden

- Vergleichen Sie **ZEV STWEG Sonnenhof** (Quartalsabrechnung, inklusive MWST) mit **ZEV Sonnenfirma
  AG** (Monatsabrechnung, einzeln ausgewiesene Tarifperioden und geteilte Gebühren).
- Öffnen Sie in Sonnenhof als Verwalter **Messpunkte**. Wohnung 3 (`CH-DEMO-CONS-0004`) zeigt den
  früheren Mieter direkt in der Zeile. Wählen Sie beim Werkstattzähler (`CH-DEMO-CONS-0006`) **Verlauf
  (20)**, um frühere Vermietungen zu durchsuchen.
- Öffnen Sie **Datenqualität**, um eine 12-tägige Lücke auf einem Sonnenhof-Zähler zu finden. Die
  Demo überspringt die Lücke, falls diese Tage eine bereits abgerechnete Periode überlappen würden.
- Melden Sie sich als Anna an und öffnen Sie **Meine Dokumente**, um ihre Rechnungen und
  Jahresabrechnung zu sehen.

Sonnenhof hat ausserdem **Netznutzung dynamisch**, verknüpft mit einer synthetischen Preisquelle mit
Viertelstundenpreisen ab Beginn des Quartals von `--end-date` bis zum folgenden Tag. Der Tarif
startet nach allen Seed-Rechnungsperioden, sodass deren Summen unverändert bleiben. Der Abruf ist
deaktiviert und die Quell-URL ist ein reservierter `.invalid`-Host, sodass das Seeding nie eine
Tarif-API aufruft. Ein erneutes Seeding behält die gespeicherten Preise bei.

Die Beispiel-SDAT-Korrektur ändert zwei tatsächlich abgerechnete Messwerte nach der
Rechnungsstellung und protokolliert deren Vorher-/Nachher-Werte. Betroffene Rechnungen werden zur
Prüfung markiert, sodass Ersatzrechnungen die neu berechneten Beträge zeigen können; ausgestellte
Originale behalten ihre ursprünglichen Summen.

Schlägt die Seed-Transaktion fehl, bleiben bestehende Rechnungen und PDFs unverändert.
PDF-Erstellung und Bereinigung laufen separat nach dem Datenbank-Commit.

### Demodaten zurücksetzen

Um den Demo-Datensatz neu zu laden:

```bash
(
  unset COMPOSE_PROJECT_NAME OPENZEV_DB_SECRETS_DIR
  docker compose --env-file .db-secrets-demo/compose.env -f docker-compose.yml -f docker/compose.demo.yml \
    exec backend python manage.py seed_demo
)
```

Dies aktualisiert Messwerte, Rechnungen, Annas PDFs, Import- und E-Mail-Logs sowie Audit-Ereignisse.
Es verlängert die synthetische Preisreihe bis zum Tag nach `--end-date`. Die gespeicherte
Preishistorie und ausgestellte Vertrags-Snapshots bleiben erhalten.

Standardmässig ist `--end-date` heute und `--start-date` der Beginn des vollständigen Quartals vor
diesem Enddatum. Beide Datumsangaben akzeptieren `YYYY-MM-DD`; verwenden Sie `--end-date`, um ein
historisches Zeitfenster zu reproduzieren, und `--start-date`, um den Standardstart zu
überschreiben.

## Ersteinrichtung

Dieser Rundgang nutzt die Demo-Konten. Auf einer Produktivinstanz melden Sie sich mit dem
Admin-Konto an, das Sie [oben angelegt haben](#erstes-admin-konto-anlegen); die Seiten sehen genauso
aus, nur ohne Daten.

### 1. Anmelden

1. Öffnen Sie http://localhost:8080 (oder die `https://`-URL Ihrer Instanz)
2. Melden Sie sich mit Ihrer E-Mail-Adresse und Ihrem Passwort an. Wenn Sie Ihr Passwort vergessen
   haben, wählen Sie [**Passwort vergessen?**](12-troubleshooting.md#passwort-vergessen).
3. Verwalter landen auf **Übersicht** und Teilnehmer auf ihrem persönlichen Dashboard. Nach einer
   Selbstregistrierung ohne Gemeinschaft können Sie Ihren ZEV einrichten. Andere
   Konten ohne Gemeinschaft sehen einen Link zu den **Kontoeinstellungen**.

![Anmeldeseite](../screenshots/01-login.png)

Ein temporäres Passwort gilt 24 Stunden ab Kontoerstellung. Schliessen Sie
eine allfällige Zwei-Faktor-Prüfung ab und wählen Sie ein anderes Passwort,
bevor Sie auf Ihr Konto oder Ihre Gemeinschaft zugreifen. Ist das Passwort
abgelaufen, [fordern Sie einen Link zum Zurücksetzen an](12-troubleshooting.md#passwort-vergessen).
Sie können sich während der Einrichtung auch abmelden.

Um Ihre eigene Gemeinschaft einzurichten, wählen Sie **Konto erstellen**, falls die
[Selbstregistrierung](02-zev-setup.md#option-a-selbstregistrierung) aktiviert ist. Wenn Sie eine
Einladung erhalten haben, öffnen Sie den Link aus der E-Mail, schliessen Sie eine allfällige
Zwei-Faktor-Abfrage ab und setzen Sie Ihr Passwort.
Bei [erweiterten Rechten](11-roles-and-permissions.md#erweiterte-rechte) fügen Sie
auf Aufforderung einen Passkey oder eine Authenticator-App hinzu, sichern die
Wiederherstellungscodes und melden sich erneut an. Läuft die Frist vor
dem Festlegen des Passworts ab, fordern Sie über **Passwort vergessen?** einen neuen Link an.

Wenn die Sicherheitsprüfung beim Anmelden per E-Mail-Link fehlschlägt
und die Code-Eingabe geöffnet ist,
versuchen Sie es dort erneut. Öffnen Sie andernfalls den ursprünglichen
E-Mail-Link im selben Browser. Bleibt das Problem bestehen, bitten Sie den
Betreiber, die konfigurierte Frontend-Origin zu prüfen.

Nach erfolgreicher Anmeldung lädt **Erneut versuchen** nur Ihr Konto neu.
Link oder Code können bereits verbraucht sein. Öffnet **Abmeldung prüfen**
Ihr Konto, melden Sie sich erneut ab, bevor Sie das Gerät verlassen.

Wenn Sie sich über einen OAuth-Anbieter anmelden oder ein Konto verknüpfen, schliessen Sie den
Vorgang im selben Browser ab und starten Sie jeweils nur einen Versuch. Das Starten eines zweiten
Anmelde- oder Verknüpfungsversuchs in einem anderen Tab ersetzt den vorherigen offenen Versuch in
diesem Browser; passiert das, starten Sie die Anmeldung erneut von der Anmeldeseite. Ein Versuch,
dessen Callback bereits akzeptiert wurde, kann noch abgeschlossen werden.

Die Oberfläche folgt der Sprache Ihres Browsers (Deutsch, Französisch, Italienisch oder Englisch).
Wählen Sie Ihren Namen oder Ihre Initialen unten in der Seitenleiste, um die **Sprache** zu ändern, **Konto**
zu öffnen oder **Abmelden** zu wählen. Das Menü zeigt ausserdem die openZEV-Version und Links zum
Quellcode. Dieser Browser merkt sich Ihre Sprachwahl. Rechnungs- und Vertrags-PDFs verwenden die **Rechnungssprache**
der Gemeinschaft.

Wählen Sie den Namen der Gemeinschaft über dem Seitentitel, um die Gemeinschaft zu wechseln. Ein
Häkchen markiert die aktuelle Gemeinschaft. **Einsicht (nur lesen)** weist auf eingeschränkten
Zugriff hin. Die [Benachrichtigungsglocke](22-notifications.md) erscheint rechts oder auf
Smartphones in der oberen Leiste.

Nach Ende einer Teilnahme gelangen Sie unter **Meine Dokumente** mit
**Gemeinschaft wechseln** zurück zu einer anderen Gemeinschaft.
Ihre Dokumentfilter bleiben erhalten.

Scrollen oder wischen Sie, um ausgeblendete Tabs zu erreichen. Verwenden Sie **Pfeil links** und **Pfeil
rechts** zwischen den Tabs. In Berichten öffnet **Eingabe** oder **Leertaste** das fokussierte
Dokument.

Übersicht, Energiebilanz (einschliesslich Analyse), Berichte, Abrechnung, Gemeinschaftseinstellungen
und Messdaten bieten **Erneut versuchen**, falls die Gemeinschaftsliste nicht geladen werden kann.
Eine fehlgeschlagene Aktualisierung hält die vorherige Gemeinschaft samt Inhalt mit einer Warnung
sichtbar.

Wenn keine Gemeinschaft verfügbar ist, kann ein Admin **ZEVs** öffnen, um eine anzulegen; ein Konto
ohne Gemeinschaftszugriff sollte eine Administratorin oder einen Administrator um Freigabe bitten.

### 2. Als Admin erkunden

Wenn Sie als Admin angemeldet sind:
- Öffnen Sie **Plattform → Übersicht**, um systemweite Kennzahlen zu sehen
- Prüfen Sie **ZEVs**, **Konten**, **Rechnungen** und **Einstellungen** (regionale
  Einstellungen/MWST)
- Um innerhalb einer Gemeinschaft zu arbeiten: Öffnen Sie **Plattform → Übersicht → ZEVs** und
  klicken Sie in einer Zeile auf **Verwalten** — dies wählt den ZEV aus und bringt Sie zu dessen
  operativer Übersicht. (Unter `/admin` zeigen Seiten über dem Titel **Plattformverwaltung** statt
  einer Gemeinschaft.)
- Für die Tastaturbedienung öffnen Sie den Gemeinschaftsnamen oder die Konto-Schaltfläche mit
  Eingabe oder Leertaste, bewegen sich mit den Pfeiltasten (Gemeinschaftsliste) oder Tab (Kontomenü)
  durch die Optionen und schliessen mit Escape. Nach der Wahl einer Gemeinschaft kehrt der Fokus zu
  deren Namen zurück. Auf Mobilgeräten schliesst Escape die Navigationsleiste und gibt den Fokus an
  die Menü-Schaltfläche zurück.
- Sobald Sie angemeldet sind, erreicht der erste Tab-Druck auf einer Seite **Zum Hauptinhalt
  springen**, wodurch die Navigation übersprungen wird. Nachdem Sie eine andere Seite geöffnet
  haben, beginnt der Fokus beim Titel; beim Wechseln von Tabs oder Filtern bleibt der Fokus dort, wo
  er war. Der Browser-Tab zeigt Seite und Gemeinschaft an, z. B. *Abrechnung · Muster ZEV –
  openZEV*.

### 3. Als Verwaltung erkunden

![Verwaltungs-Übersicht](../screenshots/02-dashboard.png)

Wenn Sie als Verwaltung einer Gemeinschaft angemeldet sind:
- Öffnen Sie **Übersicht** für Einrichtungshinweise und nach Periode gruppierte Abrechnungsaufgaben
- Öffnen Sie **Energiebilanz**, um Produktion, Verbrauch, Eigenverbrauch und Netzaustausch für eine
  Periode zu analysieren
- Öffnen Sie [**Energiebilanz → Analyse**](06-metering-analysis.md#analyse) zur Untersuchung von
  Veränderungen beim Netzbezug und um zu sehen, wann der ZEV Energie eingespeist hat
- Öffnen Sie **Einstellungen**, um die Parameter Ihrer Gemeinschaft zu konfigurieren (Allgemein ·
  Personen & Zugang · Abrechnung & Zahlung · Dokumente & E-Mails · Audit-Log · Export / Transfer)
- Öffnen Sie **Teilnehmer**, um die Mitgliederliste anzuzeigen
- Öffnen Sie **Messpunkte**, um die Zähler der Teilnehmer zu sehen
- Öffnen Sie **Messdaten** für Verbrauchsdiagramme, Datenqualität und Import-Verlauf
- Öffnen Sie **Tarife**, um Energiepreise zu konfigurieren
- Öffnen Sie **Abrechnung**, um Rechnungen zu erstellen und zu verwalten sowie den E-Mail-Versand zu
  prüfen oder zu wiederholen
- Öffnen Sie **Berichte** für den Jahresbericht (Eigenverbrauch, Autarkie, Ersparnis der
  Teilnehmer), [verrechnete Stromkosten](09-invoice-management.md#verrechnete-stromkosten-als-excel-exportieren),
  Jahresabrechnungen und Steuerübersichten
- Öffnen Sie **Dokumente**, um zu sehen, was an Teilnehmer zugestellt wurde, und um Dokumente
  auszustellen oder hochzuladen
- Wenn Sie selbst ebenfalls Teilnehmer sind (oder einen Messpunkt halten), enthält der Bereich **Persönlich**
  im Menü **Meine Messpunkte** und **Meine Dokumente**

**Übersicht** listet
[Abrechnungsaufgaben nach Periode](09-invoice-management.md#abrechnungsaufgaben-nach-periode-übersicht)
auf, älteste zuerst. Klappen Sie **Geprüft und erledigt** aus, um zu sehen, welche Prüfungen
bestanden wurden.

![Ausgeklappte erledigte Abrechnungsprüfungen](../screenshots/02d-dashboard-completed-checks.png)

![Verwaltungs-Energiebilanz](../screenshots/02c-energy-balance.png)

Energiefluss-Karten nennen die ausgewählte Gemeinschaft sowohl in der Energiebilanz als auch im
Teilnehmer-Dashboard.

Unter **Pro Teilnehmer** bedeuten längere Balken einen höheren gemessenen Verbrauch. Die Farben
zeigen die Aufteilung zwischen **Aus ZEV** und **Aus Netz**. Beide Spalten geben die Mengen in kWh
an.

Verbrauchs- und Produktionsdiagramme in **Energiebilanz** werden untereinander gestapelt, wenn der
Bereich schmal ist.

Die Datumsauswahl in **Energiebilanz** und im Teilnehmer-Dashboard aktualisiert die Seiten-URL.
Setzen Sie ein Lesezeichen oder teilen Sie einen Link mit `period_start` und `period_end`, um nach
einem Neuladen oder Browser-Zurück zu genau diesem Zeitraum — einschliesslich benutzerdefinierter
Zeiträume — zurückzukehren. Die Übersicht verwendet standardmässig die aktuelle Abrechnungsperiode, **Analyse**
die letzten 28 vollständigen Tage und **Ersparnis** die vorherige Abrechnungsperiode. Ein Wechsel
der Gemeinschaft oder des Abrechnungsintervalls setzt den aktiven Tab auf den Standard zurück. Ein
Gemeinschaftswechsel hebt zudem eine allfällige Teilnehmer-Auswahl auf.

In der Teilnehmer-Tabelle wechseln Sie mit Tab auf einen Namen und drücken Eingabe oder Leertaste,
um die Diagramme zu filtern; auf schmalen Bildschirmen wischen Sie die Tabelle horizontal, um alle
Spalten zu sehen. Bei mindestens zwei Zeilen klicken Sie auf einen Spaltenkopf, um zu sortieren;
numerische Spalten starten mit dem höchsten Wert. Tabellen mit mehr als 100 Teilnehmern bieten unten
Seitensteuerungen. Der Name des ausgewählten Teilnehmers bleibt sichtbar, während die
Energieübersicht lädt oder nicht geladen werden kann. Nutzen Sie **Erneut versuchen**, falls das
Verbrauchsprofil fehlschlägt.

### 4. Als Teilnehmer ansehen

Melden Sie sich als Anna oder Ben an.

- **Dashboard** zeigt die Energieübersicht Ihrer ausgewählten Gemeinschaft
- [**Dashboard → Analyse**](06-metering-analysis.md#analyse) zeigt, wann Sie Strom verbraucht haben
  und wie viel davon aus dem ZEV stammte
- [**Dashboard → Ersparnis**](06-metering-analysis.md#ersparnis-schätzen) vergleicht Ihre
  Stromkosten mit und ohne ZEV
- **Meine Dokumente** listet zugestellte Dokumente, einschliesslich Rechnungen mit Beträgen und
  Zahlungsstatus.
- **Jahresabrechnung** zeigt die Jahresabrechnung und Finanzübersicht, die Ihre Gemeinschaft für Sie
  ausgestellt hat

![Teilnehmer-Dashboard](../screenshots/02b-participant-dashboard.png)

Beide erhalten eine Tarifübersicht und eine Mitteilung. Anna erhält zudem Rechnungs-PDFs und eine
Jahresabrechnung. Bens Rechnungen haben keine PDFs und erscheinen daher nicht unter **Meine
Dokumente**.

Schlägt das Laden des Verbrauchsprofils fehl, wählen Sie **Erneut versuchen**.

Ihre Verbrauchskarten, Ihr Diagramm und Ihr Energiefluss umfassen den Verbrauch persönlicher Zähler
sowie Ihren gewichteten Gemeinschaftszähler-Anteil, auch ohne eigenen Zähler. Wenn mehrere aktuelle
Datensätze Verbrauch aufweisen, fasst der Fluss sie zu einem Knoten **Gesamtverbrauch** zusammen.
Deaktivierte Gemeinschaften tragen keinen Verbrauch bei.

Wählen Sie **Konto** im Benutzermenü. **Profil** öffnet sich direkt mit Ihren persönlichen Angaben.
Über **Sicherheit** verwalten Sie die Anmeldung und über **Token & Schlüssel** Ihre Zugangsdaten.
Der [Teams-Tab](11-roles-and-permissions.md#teams) zeigt Ihre Teams und erlaubt Team-Admins,
Mitglieder zu verwalten.

![Kontoprofil](../screenshots/16-account-profile.png)

Wenn eine Liste Warndreiecke anzeigt, erklärt die Legende **Handlungsbedarf** das Symbol. Die
Meldung neben jedem Dreieck nennt das Problem. Eine unterstrichene Meldung öffnet die Stelle, an der
Sie es beheben können.

## Dialoge und Aktionen

Verwenden Sie Tab oder Shift+Tab, um zwischen Dialog-Steuerelementen zu wechseln. Escape schliesst
zuerst ein offenes Dropdown oder einen Kalender; sonst schliessen Escape oder **Schliessen** den
Dialog. Hintergrund-Steuerelemente sind gesperrt, bis der oberste Dialog geschlossen ist. Enthält
ein Formular nicht gespeicherte Änderungen, fragen **Schliessen**, **Abbrechen**, **Escape**, ein
Klick ausserhalb des Dialogs und die **Zurück**-Schaltfläche des Browsers, ob sie verworfen werden
sollen; **Weiter bearbeiten** kehrt mit Ihren Eingaben zum Formular zurück, und beim Neuladen der
Seite zeigt der Browser seine eigene Warnung. Bevor Sie eine Bestätigung absenden, wählen Sie **Abbrechen**,
um den Dialog zu verlassen, ohne die Aktion zu starten. Während die Aktion läuft, schliesst **Schliessen**
den Dialog und die Aktion läuft weiter; Fehler werden weiterhin gemeldet. Schlägt eine Aktion fehl,
öffnen Sie die Bestätigung erneut, um es noch einmal zu versuchen.

## Tabellen sortieren

Die meisten Datensatztabellen lassen sich durch Klick auf eine Spaltenüberschrift sortieren — zum
Beispiel **Teilnehmer** in Energiebilanz oder Abrechnung und **Dokument** in Dokumente. Klicken Sie
erneut, um die Richtung umzukehren, und noch einmal, um die ursprüngliche Reihenfolge
wiederherzustellen. Sortierungen verwenden die zugrundeliegenden Werte, sodass Beträge numerisch
geordnet werden. Ein Pfeil zeigt die gewählte Sortierrichtung. Aktionsspalten lassen sich nicht
sortieren.

Die Sortieroptionen erscheinen nur, wenn nach dem Filtern mindestens zwei Zeilen übrig bleiben.
Filtern Sie auf eine einzige Zeile, bleibt die gewählte Reihenfolge auch dann erhalten, wenn
wieder mehr Zeilen erscheinen.

Beim Wechsel zwischen Karten und Tabelle bleibt die Sortierung erhalten. Bei Zahlungseingängen
gilt sie für alle Seiten und führt Sie zurück auf Seite eins.

Berechnungsansichten wie Rechnungspositionen und das Stunden-/Minuten-Messwertraster behalten ihre
feste Reihenfolge.

Breite Admin-Tabellen scrollen horizontal innerhalb ihres Panels, mit der Bildlaufleiste am unteren
Rand.

Verwenden Sie die Pfeile zum Seitenwechsel. Um zu einer Seite zu springen, bearbeiten Sie deren
Nummer, sofern verfügbar, und drücken **Eingabe** oder **Los**. **Escape** bricht ab.

## API-Zugriff

openZEV bietet eine vollständige REST-API für den programmatischen Zugriff. Der Demo-Stack stellt
sie unter `http://localhost:8080` bereit, der Entwicklungs-Stack (`docker-compose.dev.yml`) unter
`http://localhost:8001` und eine Produktivinstanz unter Ihrer eigenen Domain:

- **API-Basispfad:** `/api/v1/`
- **OpenAPI-Schema:** `/api/schema/`, siehe [Endpunkte finden](16-api-keys.md#endpunkte-finden)
- **Swagger UI und ReDoc:** `/api/docs/` und `/api/redoc/`, im Demo- und Entwicklungs-Stack
  aktiviert. Im Produktivbetrieb liefern sie 404, sofern Sie nicht `API_DOCS_ENABLED=True` setzen,
  was [potenziell unsicher](#2-env-konfigurieren) ist.

Authentifizieren Sie sich mit Ihrer normalen Anmeldung (JWT) oder einem
[API-Schlüssel](16-api-keys.md). Demo-Zugangsdaten funktionieren auch für den API-Zugriff.

## Vorgefertigte Container-Images

Wenn Sie nicht lokal bauen möchten, stehen vorgefertigte Images in der GitHub Container Registry
bereit:

- `ghcr.io/splattner/openzev-backend` — die Django-API
- `ghcr.io/splattner/openzev-frontend` — das statische Frontend, ausgeliefert von nginx
- `ghcr.io/splattner/openzev-fullstack` — Frontend und Backend in einem Container, den die
  Release-`docker-compose.yml` nutzt

Tag-Varianten:
- `latest` — neuestes veröffentlichtes Release
- `vX.Y.Z` — bestimmte Release-Version
- `main` — letzter Build aus dem Branch `main`
- `main-<short-sha>` — Build eines bestimmten `main`-Commits

Images mit dem Tag `main` werden bei reinen Dokumentationsänderungen nicht neu gebaut und können
unfertige Änderungen oder inkompatibles Verhalten enthalten. Verwenden Sie sie nur für Vorschauen.
Für ein bestimmtes Release pinnen Sie ein Tag wie `v1.2.3`.

### SBOMs und Signaturen

Release-Images und `main`-Images werden mit signierten Container-Manifesten und signierten
SBOM-Attestierungen veröffentlicht. Release-SBOM-Dateien sind dem GitHub-Release angehängt;
`main`-SBOMs werden als Artefakte des Workflow-Laufs `Container Build Check` hochgeladen. Ein SBOM
wird über die signierte Attestierung verifiziert, die an das Image gebunden ist, nicht über eine
getrennte Signatur auf der rohen `.spdx.json`-Datei.

Mit installiertem [`cosign`](https://docs.sigstore.dev/cosign/verifying/verify/) prüfen Sie die
Image-Signatur und die SBOM-Attestierung gegen genau den GitHub-Workflow und die Git-Referenz, mit
denen signiert wurde. Für die Vorschau des Backends führen Sie Folgendes aus:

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

Für ein Release ersetzen Sie `:main` in `image` durch das Versions-Tag (z. B. `:v1.2.3`) und
`container-build.yml@refs/heads/main` in `identity` je nach Workflow-Lauf, der das Image
veröffentlicht hat.

- Für Release Please verwenden Sie `release-images.yml@refs/heads/main`.
- Für ein direkt veröffentlichtes GitHub-Release verwenden Sie
  `release-images.yml@refs/tags/v1.2.3` mit dem passenden Release-Tag.

Um das attestierte Prädikat anzuzeigen, hängen Sie `| jq '.payload | @base64d | fromjson'` an, oder
laden Sie die Datei `.spdx.json` aus dem Release oder Workflow-Lauf herunter.

### Reverse-Proxys und NUM_PROXIES

Folgen Sie [Schritt 4](#4-https-vorschalten) für die Produktiv-Compose-Topologien oder der
[Proxy-Referenz](../../../charts/openzev/README.md#reverse-proxies-and-num_proxies) für eigene
Proxys und Kubernetes. Die Entwicklung behält `NUM_PROXIES=0`, weil das Backend direkt erreichbar
ist; Anfragen über Vite teilen sich möglicherweise einen Ratenlimit-Bucket.

## Wie geht es weiter?

- **Betreiber:** Siehe [ZEV-Einrichtung und Konfiguration](02-zev-setup.md)
- **Datenverwaltung:** Siehe [Messdaten importieren](05-metering-import.md)
- **Abrechnung:** Siehe [Tarifkonfiguration](07-tariff-configuration.md)
- **Rollen verstehen:** Siehe [Rollen und Berechtigungen](11-roles-and-permissions.md)

## Fehlerbehebung

### Prometheus kann nicht scrapen oder einzelne Messwerte fehlen

Testen Sie das Ziel aus dem Scraper-Netzwerk. HTML bedeutet, dass Sie den Web-Port erreicht haben.
Prüfen Sie `docker compose logs app` oder das Kubernetes-Metrics-Deployment. Ein Bind-Fehler lässt
die Web-App weiterlaufen. Korrigieren Sie den Port und erstellen Sie den betroffenen Container neu.
Ein 503 kann auf das 8-Sekunden-Erfassungslimit hinweisen.

Bei einem fehlgeschlagenen `database`-Wert prüfen Sie Migrationen, Zugriff und langsame Abfragen.
Bei `workers_responding` oder `queue_depth` prüfen Sie Broker-Zugriff und Berechtigungen. Null
bedeutet keine Ping-Antworten oder eine leere Warteschlange. Nicht verfügbare Messwerte werden
weggelassen.

### Dienste starten nicht

Docker-Logs prüfen:

```bash
docker compose logs
```

### Kein Zugriff auf das Frontend

- Sicherstellen, dass Port 8080 nicht belegt ist: `lsof -i :8080`
- Prüfen, ob der Docker-Container läuft: `docker compose ps`

### Datenbankverbindungsfehler

Prüfen, ob der PostgreSQL-Container gesund ist:

```bash
docker compose logs db
```

### Die Datenbank wirkt nach dem Wechsel der Compose-Dateien leer

Alle drei Compose-Dateien (`docker-compose.yml`, `docker-compose.dev.yml`,
`docker-compose.fullstack.yml`) teilen sich das Volume `postgres_data` und binden es unter
`/var/lib/postgresql/data` ein, mit `PGDATA` auf dem Unterverzeichnis `pgdata` — ein Wechsel
innerhalb desselben Projekts kann also dieselbe Datenbank nutzen. Verwenden Sie für die Entwicklung
ein separates Projekt. Die Zugangsdaten unterscheiden sich und der Datenbank-Port ist veröffentlicht.

Ältere Versionen nutzten andere Mount-Pfade. Beim ersten Start mit einem neuen Pfad kann PostgreSQL
einen leeren Cluster initialisieren, während die ursprünglichen Daten noch vorhanden sind.

1. Stoppen Sie Schreibvorgänge und kehren Sie zum ursprünglichen Compose-Projekt, Mount-Pfad und der
   ursprünglichen PostgreSQL-Version zurück. Prüfen Sie, ob die erwarteten Datensätze sichtbar sind.
2. Folgen Sie
   [Compose-Datenbank und Medien auf neue Volumes verschieben](12-troubleshooting.md#compose-datenbank-und-medien-auf-neue-volumes-verschieben),
   um einen passenden SQL-Dump und ein Medienarchiv ausserhalb der alten Volumes zu speichern.
3. Stellen Sie beides in einem neuen Projekt wieder her, bevor Sie Anwendung und Worker starten.
4. Prüfen Sie Gemeinschaftsdaten und öffnen Sie einige Rechnungs-PDFs. Behalten Sie die
   ursprünglichen Volumes, bis Sie die Migration überprüft haben.

Für eine Wegwerf-Demo führen Sie `scripts/start-demo-environment.sh` aus, um die Beispieldaten neu
zu laden.

Weitere Hilfe finden Sie unter [Fehlerbehebung](12-troubleshooting.md).

## Haftungsausschluss

openZEV ist selbst gehostet und wird ohne Gewährleistung bereitgestellt. Sie sind selbst dafür
verantwortlich, Importe, Berechnungen und Rechnungen vor dem Versand an die Teilnehmer zu prüfen.

Vor dem Produktiveinsatz:
- Gründlich mit Beispieldaten testen
- Prüfen, ob alle Berechnungen Ihren Tarifvereinbarungen entsprechen
- Regelmässige Sicherungen der Datenbank **und** der Rechnungs-PDF-Dateien einrichten — siehe
  [Sicherungen](18-backups.md)
- Benutzerrollen und Zugriffskontrollen überprüfen
