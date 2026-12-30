# Fehlerbehebung

## Allgemeine Probleme

### Anwendung startet nicht

**Problem:** openZEV-Dienste starten nicht oder stürzen beim Start ab.

**Diagnose:**
```bash
docker compose logs
```

**Häufige Ursachen:**

| Symptom | Ursache | Behebung |
| --- | --- | --- |
| Port bereits belegt | Andere App auf 8080 (Dev-Stack: 5173, 8001, 5432, 6379) | `lsof -i :8080` und den blockierenden Prozess stoppen oder Portzuordnung in der Compose-Datei ändern |
| App startet dauernd neu, Log nennt `accounts.E0xx`, `SECRET_KEY` oder `JWT_SIGNING_KEY` | Eine Produktiveinstellung fehlt oder ist ungültig | Prüfen Sie die [Konfiguration](01-getting-started.md#2-env-konfigurieren) und die [Signaturschlüssel](01-getting-started.md#signaturschlüssel-wechseln). Ersetzen Sie mehrfach verwendete Signaturschlüssel und behalten Sie die Verschlüsselungsschlüssel. |
| Datenbankverbindungsfehler | PostgreSQL läuft nicht | Dienst `db` mit `docker compose ps` prüfen |
| «permission denied» | Dateiberechtigungsproblem | `docker compose down && docker compose up -d` |

### Kein Zugriff auf das Frontend

**Problem:** http://localhost:8080 lädt nicht.

**Prüfungen:**
1. Läuft der Anwendungscontainer und ist `healthy`? `docker compose ps` — siehe
   [Neustarts und Zustand](01-getting-started.md#neustarts-und-zustand)
2. Neustart versuchen: `docker compose restart app`
3. Logs prüfen: `docker compose logs app`
4. Portkonflikt? Ist Port 8080 belegt? `lsof -i :8080`

### Kein Zugriff auf die API

**Problem:** API-Anfragen liefern einen Fehler oder keine Verbindung.

**Diagnose:** Rufen Sie einen Endpunkt auf, der keine Anmeldung braucht und die Datenbank liest:

```bash
curl -i https://your-openzev.example.com/api/v1/auth/privacy-notice/
```

Wenn Backend und Datenbank funktionieren, liefert er `200` und einen Eintrag pro Sprache, etwa
`{"en":"","de":"","fr":"","it":""}`. Im Produktivbetrieb nutzen Sie die öffentliche Adresse:
`localhost` liefert `400`, sofern es nicht in `ALLOWED_HOSTS` steht. Der Demo-Stack antwortet unter
`http://localhost:8080`, der Dev-Stack (`docker-compose.dev.yml`) unter `http://localhost:8001`.

**Prüfungen** bei jeder anderen Antwort:

1. Läuft das Backend? `docker compose ps`
2. Logs prüfen: `docker compose logs app` (`backend` beim Zwei-Container-Quellcode-Build)
3. Datenbank verbunden? `docker compose logs db`
4. Weitere Fehlersuche: Valkey für Celery prüfen

## Authentifizierung & Zugriff

### Anmeldung nicht möglich

| Symptom | Wahrscheinliche Ursache | Lösung |
| --- | --- | --- |
| «Anmeldung fehlgeschlagen» | Falsche Anmeldedaten oder kurze Wartezeit nach mehreren Versuchen | Prüfen Sie Ihre E-Mail-Adresse und Ihr Passwort. Warten Sie nach mehreren Versuchen auch bei richtigem Passwort 30 Sekunden. Prüfen Sie die [Demo-Konten](01-getting-started.md#demo-konten). Bei einer neuen Produktivinstanz [das erste Admin-Konto anlegen](01-getting-started.md#erstes-admin-konto-anlegen) |
| Teilnehmer haben nie ein Passwort gesetzt | Einladungslink nicht genutzt oder abgelaufen | Bei einem reinen Teilnehmer-Konto sendet die Verwaltung über **⋯** in der Zeile einen neuen Einladungslink. Bei Verwaltungs-/Einsichtsrechten nutzen Sie stattdessen die Zugangseinladung |
| «Rechnungslink nicht verfügbar» oder «Dieser Link ist nicht mehr gültig» | Der Link ist möglicherweise unvollständig oder der Zugang beendet. Einladungslinks laufen zudem nach 30 Tagen ab | Zugangs-QR-Code auf der Rechnung erneut scannen oder die ursprüngliche Einladungs-E-Mail öffnen. Funktioniert der Link weiterhin nicht, an den Rechnungssteller oder die Verwaltung wenden. Den vollständigen Link nicht weitergeben |
| Teilnehmer haben selbst gewähltes Passwort vergessen | Aktuelles Passwort unbekannt | Über Einladungs- oder Rechnungs-Anmeldelink anmelden, allfällige Zwei-Faktor-Prüfung abschliessen und innerhalb von 15 Minuten **Konto → Sicherheit → Passwort zurücksetzen** öffnen. Siehe [Passwort vergessen](03-participant-management.md#passwort-vergessen) |
| Passwort-Wiederherstellung abgelaufen | Mehr als 15 Minuten seit Abschluss der Link-Anmeldung | Erneut über einen Teilnehmer-Link anmelden und wiederholen. Konten mit eigenständigem Zugriff nutzen ihr normales Login |
| Passwort gespeichert, aber Kontodetails konnten nicht aktualisiert werden | Das Passwort wurde gespeichert, die Aktualisierung der Kontoseite schlug danach fehl | Seite neu laden. Bei Anmeldeaufforderung das neue Passwort verwenden |
| Zugriff verweigert («Permission denied») | Ihr Konto hat keinen oder nur Lesezugriff auf diese Gemeinschaft | Verwaltung des ZEV (oder Admin) unter **ZEV-Einstellungen → Personen & Zugang** um Zugriff bitten |
| «Codes aus Ihrer Authenticator-App können zurzeit nicht geprüft werden.» | Der Server kann die Konfiguration Ihrer Authenticator-App nicht lesen, etwa nach einer Wiederherstellung oder einem Schlüsselwechsel | Verwenden Sie einen Wiederherstellungscode oder einen Passkey. Falls beides fehlt, wenden Sie sich an die Administration. Siehe [Ausgesperrt?](11-roles-and-permissions.md#ausgesperrt) |
| Auf allen Geräten abgemeldet, ohne sich abzumelden | Passwort oder E-Mail geändert, Zwei-Faktor zurückgesetzt oder **Überall abmelden** für Ihr Konto ausgeführt | Erneut anmelden; falls unerwartet, Passwort ändern und Administrator informieren |
| Link zur E-Mail-Änderung «funktioniert nicht» | Link bereits genutzt, älter als 24 Stunden oder Passwort/Adresse danach geändert | Änderung unter **Mein Konto → Profil** erneut anfordern |
| Rechnung oder Einladung lässt sich nach dem Neuladen nicht öffnen | Der Browser hat den privaten Teil der Adresse entfernt | QR-Code erneut scannen oder die vollständige Einladung mit dem Teil nach `#` öffnen. Für einen verbrauchten Anmeldelink einen neuen anfordern. |
| Die Anmeldung dauert ungewöhnlich lange | Eine frühere Anmeldung im selben Tab wartet auf eine Antwort | Verbindung prüfen, Tab schliessen, Link erneut öffnen und angemeldetes Konto prüfen. |
| E-Mail bestätigt, Passwort noch nicht gesetzt | Die Einrichtung wurde unterbrochen | Bei bestehender Anmeldung **Mein Konto öffnen** wählen, sonst **Passwort vergessen?** verwenden. |
| Link zum Passwort-Zurücksetzen «funktioniert nicht» | Link bereits genutzt, älter als eine Stunde oder Passwort/Adresse danach geändert | Auf der Anmeldeseite unter **Passwort vergessen?** neuen Link anfordern |
| «Die Anfrage ist fehlgeschlagen. Bitte versuchen Sie es erneut.» | Verbindungs- oder Serverproblem unterbrach die Anfrage | Verbindung prüfen. Wurde ein E-Mail-Link bereits genutzt, zur Anmeldung zurückkehren oder neuen Link anfordern |
| «Zu viele Anfragen» (HTTP 429) | Zu viele Versuche in kurzer Zeit | Angezeigte Wartezeit abwarten oder später erneut versuchen. Bei Anmelde- oder Bestätigungslinks den E-Mail-Link nach der Wartezeit erneut öffnen. Erreichen verschiedene Konten in unterschiedlichen Netzen dasselbe Limit, soll der Betreiber die [Proxy-Einstellungen prüfen](#gemeinsame-429-fehler) |
| «Die Anmeldung ist vorübergehend nicht verfügbar» | Passwörter können derzeit nicht geprüft werden | Versuchen Sie es später erneut oder nutzen Sie einen registrierten Passkey |
| «Die Registrierung ist vorübergehend nicht verfügbar.» | Der Dienst zur Begrenzung von Registrierungsversuchen ist vorübergehend nicht verfügbar | Registrierung später erneut versuchen |

Nach mehreren Fehlversuchen wartet openZEV bis zu 30 Sekunden, bevor es
das Passwort erneut prüft. Das gilt auch bei einem Netzwechsel.
Sie können weiterhin einen registrierten Passkey
oder **Passwort vergessen?** nutzen. Das Zurücksetzen des Passworts verkürzt
die angezeigte Wartezeit nicht. Für das Netz kann eine längere Wartezeit
gelten.

### Passwort vergessen

Wählen Sie auf der Anmeldeseite **Passwort vergessen?**, geben Ihre Konto-E-Mail-Adresse ein und
klicken auf **Link zum Zurücksetzen senden**. Der Link funktioniert einmalig und läuft nach einer
Stunde ab. Sie können ihn auch nutzen, wenn Sie Ihr Konto über Registrierung oder Zugangseinladung
aktiviert, aber noch kein Passwort gewählt haben. Das gilt auch, wenn Ihr temporäres Passwort
abgelaufen ist. Ohne E-Mail-Adresse wenden Sie sich für die
[Kontowiederherstellung](11-roles-and-permissions.md#eine-person-kann-sich-nicht-anmelden)
an den Betreiber.

Das Setzen eines neuen Passworts meldet Sie auf allen Geräten ab. Melden Sie sich erneut mit dem
neuen Passwort an. Falls Sie einen zweiten Faktor eingerichtet haben, verwenden Sie ihn wie gewohnt.

Die Bestätigung ist für jede Adresse gleich. Kommt keine E-Mail an, prüfen Sie Adresse und
Spam-Ordner. Haben Sie in den letzten 15 Minuten bereits einen Link angefordert, nutzen Sie diesen
oder warten vor einer neuen Anfrage. Haben Sie das Konto noch nicht aktiviert, nutzen Sie die
ursprüngliche Bestätigungs- oder Einladungs-E-Mail.

- **Reine Teilnehmer-Konten ohne Passwort:** Bitten Sie eine Verwaltung, den Einladungslink erneut
  zu senden (**Teilnehmer → ⋯ → Einladungslink senden**). Er meldet Sie an, und Sie wählen ein
  Passwort. Hat Ihre Rechnung einen Teilnehmer-QR-Code, können Sie über die geöffnete Seite
  ebenfalls einen Anmeldelink anfordern.
- **Konten mit ausschliesslicher Anmeldung über externen Anbieter:** Nutzen Sie diesen Anbieter.

### «Unauthorized»-/«403 Forbidden»-Fehler

**Problem:** Sie können eine Seite nicht öffnen oder eine Aktion nicht ausführen.

**Ursache:** Ihr Zugriff auf diese Gemeinschaft erlaubt dies nicht (z. B. Einsicht-Rolle).

**Behebung:**
1. Verwaltung des ZEV (oder Admin) bitten, Ihren Zugriff unter **ZEV-Einstellungen → Personen &
   Zugang** zu prüfen
2. Bei Bedarf erweiterten Zugriff anfragen
3. Sicherstellen, dass der richtige ZEV ausgewählt ist (falls verfügbar, die Gemeinschaftsauswahl nutzen)

### Andere ZEVs nicht sichtbar

**Erwartetes Verhalten:** Sie sehen nur die Gemeinschaften, auf die Sie Zugriff haben oder an denen
Sie teilnehmen.

**Falls Sie Zugriff brauchen:** Bitten Sie eine Verwaltung dieses ZEV (oder einen Admin) um Zugriff.

### Gemeinsame 429-Fehler

Personen hinter demselben Bürorouter teilen sich oft eine öffentliche IP-Adresse und damit dieselben
Anmelde- und Registrierungslimits. Bei der Anmeldung mit Passwort teilen sich alle im selben
IPv6-Netz (/64) das Netzlimit. Der Header `Retry-After` nennt, sofern vorhanden, die Wartezeit
in Sekunden. Erreichen verschiedene Konten in unterschiedlichen Netzen gleichzeitig das Limit,
zählt openZEV ihre Anfragen möglicherweise gegen eine Proxy-Adresse.

Vergleichen Sie als Plattform-Admin `ip_address` in neueren `auth.login`-Ereignissen aus
verschiedenen Netzen in der [Audit-API](14-admin-console.md#audit-logs). Erscheint
dort eine Proxy-Adresse, fehlt möglicherweise die Client-Adresse oder sie konnte nicht
geprüft werden. Eine ungültige Verbindungsadresse erscheint als `null`.

Belassen Sie `NUM_PROXIES=0` bei direkten Verbindungen. Prüfen Sie bei
[Compose im Produktivbetrieb](01-getting-started.md#4-https-vorschalten) nach Netzwerkänderungen
beide vertrauenswürdigen Proxys und `TRUSTED_PROXY_CIDRS`. Prüfen Sie bei
[Kubernetes](../../../charts/openzev/README.md#reverse-proxies-and-num_proxies)
die tatsächliche Ingress-Quelladresse und die Anzahl der weitergeleiteten Adressen.

Suchen Sie in den JSON-Protokollen des Backends nach `proxy-chain-rejected`.
Die Warnung nennt in `error.code` den Grund und in `openzev.proxy_hop` die
Position des Proxys, vom Backend aus gezählt. Sie erscheint höchstens einmal
pro Minute und Middleware-Instanz. Prüfen Sie bei wiederholten Weiterleitungen
ohne Warnung, ob der TLS-Proxy `X-Forwarded-Proto: https` sendet. Der Wert
`http` löst eine Weiterleitung ohne Warnung aus. Lassen Sie die Ratenlimits
aktiviert und protokollieren Sie keine unverarbeiteten Header.

## Datenimport & Messung

### «Metering point not found» beim Import

Der Import schlägt fehl, weil eine Messpunkt-ID in der Datei nicht existiert. Siehe
[Messdaten importieren → Umgang mit Importfehlern](05-metering-import.md#umgang-mit-importfehlern).

### Messwerte importiert, aber nicht abgerechnet

Importe prüfen keine Zuweisungsfenster: Ein Messwert an einem Tag ohne Zuweisungsinhaber wird
gespeichert, aber niemandem abgerechnet. **Messdaten → Datenqualität** zeigt für solche Zähler die
Warnung **Nicht zugewiesene Messwerte**. Korrigieren Sie die Gültigkeitsdaten der Zuweisung — siehe
[Messpunkte → Gültigkeitszeiträume von Zuweisungen](04-metering-points.md#gültigkeitszeiträume-von-zuweisungen) —
und generieren Sie betroffene Entwürfe neu.

### Ein Archiv-Upload schlägt fehl

Ist die Datei zu gross, laden Sie ein kleineres Archiv hoch. Schlug die Anfrage fehl, prüfen Sie
Ihre Verbindung und versuchen die Vorschau erneut. Haben Sie den Import bereits gestartet, prüfen
Sie die ZEV-Liste vor erneutem Absenden.

### Import hängt oder läuft in einen Timeout

**Problem:** Upload einer grossen Datei bleibt hängen.

**Ursachen:**
- Datei zu gross (Limit: 50 MB pro Datei)
- Netzwerk-Timeout
- Langsame Backend-Verarbeitung

**Behebung:**
1. Grosse Dateien in Monatsstücke aufteilen
2. Stabile Internetverbindung sicherstellen
3. Backend-Logs prüfen: `docker compose logs backend`
4. Dienst neu starten: `docker compose restart backend`

### Datenqualität zeigt meist «Fehlt»

Viele Zähler zeigen «Fehlt». Untersuchen Sie die Lücken mit
[Messdatenanalyse](06-metering-analysis.md) vor dem erneuten Import.

## Abrechnung & Rechnungen

### «Rechnungen können nicht generiert werden»

**Problem:** Die Generieren-Aktion fehlt oder liefert einen Fehler.

**Prüfungen:**
1. Messdaten importiert? Prüfen unter **Messdaten → Diagramme**
2. Tarife konfiguriert? Prüfen unter **Tarife**
3. Teilnehmer aktiv? Prüfen unter **Teilnehmer**
4. Datenqualität in Ordnung? Prüfen unter **Messdaten → Datenqualität**
5. Meldet die Zeile, dass eine bestehende Rechnung die Periode abdeckt oder überlappt? Rechnungen
   aus einem früheren Abrechnungsintervall blockieren die Erstellung — folgen Sie ihrem Link zur
   blockierenden Rechnung

### Rechnungstotale wirken falsch

**Fehlerbehebung:**
1. Prüfen Sie das [Abrechnungs-Aufteilungsmodell](08-billing-allocation-explained.md) zur Berechnung
2. Prüfen Sie die Tarifpreise unter **Tarife**
3. Prüfen Sie die Datenqualität auf Lücken
4. Prüfen Sie eine Beispielzeile von Hand:
   - Energie (kWh) × Preis (CHF/kWh) = Zeilentotal (CHF)
   - Mit Rechnung vergleichen

**Falls weiterhin falsch:**
- Teilen Sie Rechnungs-**Nummer und Abrechnungsperiode** mit dem Support oder Entwickler zur Prüfung
- Stellen Sie Rohmesswerte und Tarifkonfiguration für diese Periode bereit

### «Rechnung kann nicht gesendet werden» / E-Mail fehlgeschlagen

Prüfen Sie Empfänger und Fehler im [E-Mail-Verlauf](09-invoice-management.md#e-mail-verlauf).
Befolgen Sie die
[Schritte bei Zustellfehlern](10-email-configuration.md#e-mail-fehlgeschlagen-oder-nicht-erhalten),
um erneut zu versuchen, an eine korrigierte Adresse zu senden oder das PDF manuell zuzustellen.

### Rechnung erscheint, aber Teilnehmer haben keine E-Mail erhalten

**Problem:** Status zeigt **Versandt**, Teilnehmer haben aber keine E-Mail erhalten.

**Prüfung:**
1. Teilnehmer bitten, den Spam-/Junk-Ordner zu prüfen
2. E-Mail-Adresse unter **Teilnehmer** prüfen
3. Zustellstatus unter **Abrechnung → E-Mails** prüfen
4. Bei Status **Fehlgeschlagen**: manuell erneut senden oder Adresse korrigieren und erneut senden

## Leistung

### Anwendung ist langsam

**Problem:** Seiten laden langsam oder Erstellvorgänge laufen in Timeouts.

**Prüfungen:**
1. Datenbank zu gross? Speicher prüfen: `docker compose exec db du -sh /var/lib/postgresql/data`
2. Speichernutzung? `docker stats`
3. Dienste neu starten: `docker compose restart`

### Diagrammdarstellung ist langsam

**Problem:** Das Messdatendiagramm lädt langsam.

**Behebung:**
1. Zeitraum eingrenzen (7 Tage statt eines Jahres)
2. Gröbere Auflösung wählen (täglich statt stündlich)
3. Einzelnen Messpunkt statt Gesamt-ZEV wählen

## Datenbank

### Datenbank startet nicht

```bash
docker compose logs db
```

Häufige Fehler:
- **Permission denied:** Besitzrechte des Datenbank-Volumes
  ```bash
  docker compose down
  docker compose up -d  # Frischer Start
  ```
- **Datenträger voll:** Alte Daten bereinigen oder Volume vergrössern
- **Beschädigung:** Eventuell Wiederherstellung aus einer Sicherung nötig
  ([wie](18-backups.md#instanz-wiederherstellen))

### Datenbanksicherung

Nutzen Sie die eingebauten Sicherungen: Sie umfassen Datenbank **und** Rechnungs-PDFs, lassen sich
verschlüsseln und überprüfen. Siehe [Sicherungen](18-backups.md). Zur Wiederherstellung — auf einer
frischen Installation, über eine bestehende oder nur für eine Gemeinschaft — siehe
[Eine Instanz wiederherstellen](18-backups.md#instanz-wiederherstellen) und
[Eine einzelne Gemeinschaft wiederherstellen](18-backups.md#eine-gemeinschaft-wiederherstellen).

Meldet die Sicherungsseite **Die Sicherungen sind im Rückstand**, prüfen Sie in dieser Reihenfolge:
Läuft der Celery-**Worker** (Übersicht → Systemintegrität)? Läuft der **Scheduler (Beat)**? Schlug
der letzte Lauf fehl (der Grund steht in der Zeile)? Ist das Ziel erreichbar (**Testen**)? Schlägt
eine Sicherung oder Wiederherstellung mit *Die Sicherungsdatei ist nicht mehr verfügbar* fehl,
blicken Worker und Webprozess nicht auf dasselbe lokale Verzeichnis: Nutzen Sie ein gemeinsames
Volume oder ein S3-Ziel. Siehe
[Sicherungen planen und aufbewahren](18-backups.md#sicherungen-planen-und-aufbewahren).

### Compose-Datenbank und Medien auf neue Volumes verschieben

Nutzen Sie dieses Verfahren, um eine bestehende Installation auf demselben Docker-Host zwischen
Compose-Projekten zu verschieben. Ein SQL-Dump allein lässt Rechnungs-PDFs zurück. Für eine in
openZEV erstellte Sicherung nutzen Sie stattdessen die
[Instanz-Wiederherstellung](18-backups.md#instanz-wiederherstellen).

Diese Befehle gehen von der Standard-Datenbank, dem Standard-Benutzer und den benannten
Standard-Volumes aus. Führen Sie sie in einer einzigen Shell aus. **Stoppen Sie bei jedem Fehler.**
Behalten Sie ursprüngliche Compose-Datei, Umgebung, PostgreSQL-Version und Mount-Pfad verfügbar.
Übernehmen Sie die ursprünglichen Anwendungs-Secrets und Verschlüsselungsschlüssel in die neue
Konfiguration.

#### 1. Quelle prüfen und Schreibvorgänge stoppen

Wählen Sie im ursprünglichen Projektverzeichnis die bisher genutzte Datei. Ersetzen Sie die
Beispiel-Projektnamen. Prüfen Sie zuerst `docker compose ls -a` und `docker volume ls`. Die
Quell-Volumes müssen existieren, neuer Projektname und beide Ziel-Volumes müssen unbenutzt sein.

Geben Sie in `COMPOSE_FILE` für beide Projekte die jeweils verwendeten Dateien an.
Mit Netzwerk-Override verwenden Sie in der folgenden Shell `docker-compose.yml:docker-compose.override.yml`.
Das alte Netz bleibt nach dem Stoppen bestehen. Wählen Sie für das neue Projekt ein freies
Subnetz und passen Sie die [Proxy-Adressen](01-getting-started.md#proxy-adressen-reservieren) an.

```bash
old=openzev
new=openzev-migrated
export COMPOSE_FILE=docker-compose.yml
if [ -f docker-compose.override.yml ]; then
  COMPOSE_FILE="$COMPOSE_FILE:docker-compose.override.yml"
fi
docker compose ls -a
docker volume ls
docker volume inspect "${old}_postgres_data" "${old}_backend_media"
docker compose -p "$old" ps -a
```

Blockieren Sie eingehenden Verkehr und stoppen Sie externe Schreiber. Stoppen Sie den Stack und
starten Sie dann nur die ursprüngliche Datenbank. Warten Sie, bis `pg_isready`
Verbindungsbereitschaft meldet.

```bash
docker compose -p "$old" stop
docker compose -p "$old" start db
docker compose -p "$old" exec -T db pg_isready -h 127.0.0.1 -U openzev
```

#### 2. Beide Volumes sichern

Prüfen Sie vor dem Dump, ob die Gemeinschaftsnamen den Erwartungen entsprechen. Bewahren Sie
SQL-Dump und Medienarchiv zusammen in einem privaten Verzeichnis ausserhalb der Volumes auf.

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

#### 3. In das neue Projekt wiederherstellen

Wechseln Sie ins Verzeichnis der neuen Konfiguration und setzen `COMPOSE_FILE` auf die neue Dateiliste.
Starten Sie nur die Datenbank. Erstellen Sie das Medien-Volume mit den Projektlabels, damit Compose
es vor dem Start eines Workers wiederverwendet.

```bash
export COMPOSE_FILE=docker-compose.yml
if [ -f docker-compose.override.yml ]; then
  COMPOSE_FILE="$COMPOSE_FILE:docker-compose.override.yml"
fi
docker compose -p "$new" up -d db
docker volume create --label "com.docker.compose.project=$new" \
  --label com.docker.compose.volume=backend_media "${new}_backend_media"
docker volume inspect "${new}_postgres_data" "${new}_backend_media"
docker compose -p "$new" exec -T db pg_isready -h 127.0.0.1 -U openzev
```

Warten Sie, bis die Datenbank Verbindungen annimmt. Prüfen Sie, ob die Volumes zum neuen Projekt
gehören, die Datenbank keine Tabellen hat und das Medien-Volume leer ist.

```bash
docker compose -p "$new" exec -T db psql -U openzev -c '\dt'
docker run --rm -v "${new}_backend_media:/media:ro" postgres:19-alpine ls -A /media
```

Enthält eines davon Daten, stoppen Sie und wählen einen frischen Projektnamen. Stellen Sie sonst
beide Sicherungen wieder her und vergleichen die Gemeinschaftsliste mit dem Original.

```bash
docker compose -p "$new" exec -T db psql -X -v ON_ERROR_STOP=1 -U openzev openzev < "$backup/database.sql"
docker run --rm -i -v "${new}_backend_media:/media" postgres:19-alpine \
  tar -C /media -xf - < "$backup/media.tar"
docker compose -p "$new" exec -T db psql -U openzev -c 'SELECT name FROM zev_zev ORDER BY name'
```

#### 4. Wiederhergestellte Anwendung prüfen

Starten Sie den neuen Stack mit `docker compose -p "$new" up -d`. Melden Sie sich an, prüfen Sie
aktuelle Rechnungen und öffnen Sie mehrere PDFs, bevor Sie wieder Datenverkehr zulassen. Nutzen Sie für künftige
Compose-Befehle weiter den neuen Projektnamen. Behalten Sie die alten Volumes bis zur
abgeschlossenen Prüfung. Schlagen Prüfungen fehl, stoppen Sie das neue Projekt und starten das
ursprüngliche mit Originaldatei, Projektname und Umgebung neu.

## E-Mail & asynchrone Jobs

### E-Mail wird nicht gesendet

Rechnungen zeigen **Ausstehend**, **Fehlgeschlagen** oder **Zustellung unklar**. Siehe
[E-Mail-Konfiguration → Umgang mit E-Mail-Fehlern](10-email-configuration.md#umgang-mit-e-mail-fehlern).
Häufige Ursache ist ein nicht laufender Celery-Worker — prüfen Sie `docker compose logs worker`.

### Hintergrund-Jobs hängen

**Problem:** Import oder Rechnungserstellung werden nie abgeschlossen.

Wurde der Worker während der Arbeit beendet (oft, weil dem Server der Arbeitsspeicher ausging),
bemerkt openZEV das selbst. Begonnene Jobs werden nach etwa einer halben Stunde markiert, wartende
nach vier Stunden oder später. Nichts wird automatisch wiederholt:

| Sie sehen | Das können Sie tun |
| --- | --- |
| **PDF fehlgeschlagen** bei einer Rechnung | **PDF generieren** bei der Rechnung oder **Alle PDFs neu erstellen** für die Periode |
| **PDF fehlgeschlagen** bei einer Gutschrift | **PDF erstellen** daneben auf der Rechnungsseite |
| Benachrichtigung, dass die Rechnungserstellung fehlgeschlagen ist | Periode öffnen und fehlende Rechnungen erneut generieren |
| E-Mail **Fehlgeschlagen**, *Vor dem Versand unterbrochen* | **Erneut senden** unter **Abrechnung → E-Mails** |
| E-Mail **Zustellung unklar** | [Nachfragen, bevor Sie erneut senden](10-email-configuration.md#zustellung-unklar) |

Diese Prüfung benötigt den Scheduler (Beat).

**Falls sich nichts ändert:**

1. Worker neu starten: `docker compose restart worker`
2. Valkey prüfen: `docker compose logs valkey`
3. Worker- und Scheduler-Status unter **Plattform → Übersicht → Systemintegrität** prüfen

## Hilfe erhalten

### Logs

Die meisten Probleme lassen sich über Logs diagnostizieren:

```bash
# Alle Dienste
docker compose logs

# Spezifischer Dienst
docker compose logs backend
docker compose logs frontend
docker compose logs worker
docker compose logs db

# Mit Zeitstempeln
docker compose logs -t

# Live verfolgen (tail)
docker compose logs -f backend
```

### Logs für Support exportieren

```bash
docker compose logs > openzev_logs.txt
```

Entfernen Sie vor der Weitergabe Zugangsdaten, persönliche Abrechnungsdaten und private Links. Jede
Person mit einem gültigen
[Teilnehmer-Rechnungslink](02-zev-setup.md#teilnehmer-zugang-über-die-rechnung) kann diese Rechnung
ohne Anmeldung öffnen.
[Widerrufen Sie einen offengelegten Link](09-invoice-management.md#link-widerrufen) auf der
betroffenen Rechnung.

### Systeminformationen

Geben Sie bei Fehlermeldungen bitte an:
- Docker-Version: `docker --version`
- Docker-Compose-Version: `docker compose --version`
- Betriebssystem: Linux, Mac, Windows
- Datenmenge: Anzahl Teilnehmer, Rechnungen, Messpunkte
- Reproduzierbarkeit: Immer? Manchmal? Nach Import?

## Nächste Schritte

- Lesen Sie das passende Kapitel für Ihr Problem (z. B.
  [Messdaten importieren](05-metering-import.md))
- Prüfen Sie [E-Mail-Konfiguration](10-email-configuration.md) bei E-Mail-Problemen
- Besuchen Sie [GitHub Issues](https://github.com/splattner/openzev/issues), um nach Ihrem Problem
  zu suchen oder ein neues zu melden
