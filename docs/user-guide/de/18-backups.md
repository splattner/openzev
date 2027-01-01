# Sicherungen

Sichern Sie die ganze Instanz oder eine einzelne Gemeinschaft in ein lokales Verzeichnis oder einen
S3-kompatiblen Speicher. Administratoren verwalten Sicherungen unter **Plattform → Einstellungen →
Datensicherung** (`/admin/system-settings?tab=backup`).

> [Eine einzelne Gemeinschaft wiederherstellen](#eine-gemeinschaft-wiederherstellen) können Sie auf
> dem Tab Datensicherung, [eine ganze Instanz](#instanz-wiederherstellen) auf der Kommandozeile des
> Servers. [Planen Sie regelmässige Sicherungen](#sicherungen-planen-und-aufbewahren) und
> [prüfen Sie Ihre Archive](#sicherung-prüfen).

**Systemintegrität** zeigt den aktuellen Zustand. **Systemaktivität** öffnet das Audit-Log der
Plattform, gefiltert auf Systemereignisse einschliesslich Sicherungen und Wiederherstellungen. Lässt
sich ein Abschnitt nicht laden, wählen Sie dort **Erneut versuchen**. Schlägt eine Aktualisierung
fehl, bleibt der letzte bekannte Zustand mit einer Warnung sichtbar.

[Sortieren](01-getting-started.md#tabellen-sortieren) Sie nach **Status** oder in der Liste der
Sicherungen nach **Integrität**, um Fehler zuerst zu sehen. Tabellen zeigen bis zu 100 Zeilen pro
Seite. Im Verlauf stellt **Sicherung vom** die neuesten Sicherungen an den Anfang und Archive ohne
Datum ans Ende.

## Was eine Sicherung enthält

Eine Sicherung der ganzen Instanz umfasst die Daten aller Gemeinschaften und die gemeinsamen Daten
der Plattform.

| Daten der Plattform | Daten der Gemeinschaften |
|---|---|
| Konten, API-Schlüssel, Passkeys und Zwei-Faktor-Geräte | Einstellungen, Zugriffsrechte, Parteien, Rollen, Teilnehmer und Einladungslinks |
| Regionale Einstellungen, Feature-Flags, MWST-Sätze, OAuth-Anbieter | Gebäude, Messpunkte, Dachflächen und Zuweisungen |
| PDF- und E-Mail-Vorlagen | Tarife, Tarifperioden und einmalige Zusatzkosten |
| Dynamische Preisreihen und Quellen | Messwerte, zurückgehaltene Werte und Import-Verlauf |
| Audit-Ereignisse ohne Gemeinschaft | Eigene Energiedatenquellen und deren Messwerte, Analyse-Tokens |
| Ausgestellte Verträge gelöschter Gemeinschaften | Rechnungen, Zahlungen, Gutschriften, PDFs, Zugangslinks und E-Mail-Verlauf |
| | Ausgestellte Verträge, zugestellte Dokumente und der Audit-Pfad der Gemeinschaft |

openZEV kopiert Rechnungs-PDFs, Gutschrift-PDFs und zugestellte Dateien ins Archiv. Ein einfacher
`pg_dump` enthält die Dateien im Medien-Volume nicht.

Nicht enthalten sind Sitzungen, kurzlebige Anmelde- und Bestätigungs-Tokens, temporäre
Export-Downloads, Benachrichtigungen, Sicherungsziele, Zeitpläne und Verschlüsselungsschlüssel.
Bewahren Sie die Schlüssel separat auf, damit Sie das Archiv wiederherstellen können.
Nach der Wiederherstellung müssen Verwalter die
[E-Mail-Benachrichtigungen bei Messdatenlücken](06-metering-analysis.md#benachrichtigungen-für-die-verwaltung)
erneut aktivieren.

Die Sicherung enthält importierte Messwerte und ihren Importverlauf. Dateien, Empfangsbestätigungen,
Übermittlungswege (SDAT-Routen), Mandate und Nachweise des
[SDAT-Eingangs](05-metering-import.md#sdat-eingang) sind davon ausgenommen. Bitten Sie den Betreiber
vor der Wiederherstellung, ausstehende Lieferungen zu prüfen und die benötigten Originaldateien
aufzubewahren.

Sicherungen enthalten importierte Messwerte, alle Versionen der Netzmesswerte und die
Einstellungen für den Netzabgleich. Wenn Sie eine Sicherung aus der Zeit vor Einführung des
Netzabgleichs wiederherstellen, verlieren die wiederhergestellten Gemeinschaften ihre Netzdaten.
Erstellen Sie deshalb zuerst eine aktuelle Sicherung.

## Sicherungen verschlüsseln

**Eine Sicherung ist die heikelste Datei, die openZEV erzeugen kann.** Unverschlüsselt enthält sie
Passwort-Hashes, Namen, Adressen und Verbrauchsprofile der Teilnehmer, alle Rechnungen und
lesbare Zugangslinks in Rechnungs-PDFs. Ältere Sicherungen können auch OAuth-Client-Secrets
und Links im Klartext enthalten.

> **Hinweis zum Upgrade.** Produktive Installationen (`DEBUG=False`) **verlangen** jetzt
> standardmässig eine Verschlüsselung: Ohne Sicherungsschlüssel wird keine neue Sicherung erstellt.
> Bestehende Archive bleiben unverändert; eine Wiederherstellung, die eine neue Sicherheitssicherung
> braucht, benötigt trotzdem einen Schlüssel. Entwicklungsinstallationen (`DEBUG=True`) erlauben
> unverschlüsselte Sicherungen weiterhin, sofern nichts anderes eingestellt ist.
>
> 1. Erzeugen Sie mit dem Befehl unten einen Sicherungsschlüssel. Behalten Sie bereits eingerichtete
>    Schlüssel; ersetzen Sie keinen Schlüssel nur wegen dieser Vorgabe.
> 2. Bewahren Sie eine geschützte Kopie ausserhalb dieses Servers auf, zum Beispiel im
>    Passwortmanager der Betreiber. Die Anleitung zur Wiederherstellung muss auch bei einem Verlust
>    des Servers zugänglich sein.
> 3. Richten Sie dieselbe Schlüsselliste und dieselbe Vorgabe für Backend, Worker, Beat und
>    administrative Kommandozeilen ein. Erstellen oder starten Sie die betroffenen Prozesse auf dem
>    üblichen Weg Ihrer Installation neu; eine geänderte env-Datei wirkt nicht auf laufende
>    Prozesse. Passen Sie jede Stelle an, an der diese Umgebungen definiert sind (Compose-Dateien,
>    Helm-Werte), damit ein neues Deployment die Änderung nicht rückgängig macht.
> 4. Erstellen Sie eine Sicherung, kontrollieren Sie ihren Eintrag `encrypted` und prüfen Sie sie.
>    Testen Sie die Wiederherstellung gemäss der Anleitung zum [Üben](#üben-sie-den-ernstfall) auf
>    einer Wegwerf-Instanz, bevor Sie sich darauf verlassen.
> 5. Behalten Sie alte Sicherungen, bis ein Ersatz geprüft ist; die Einstellung verschlüsselt
>    frühere Dateien nicht nachträglich.
>
> Um unverschlüsselte Sicherungen bewusst zu erlauben, setzen Sie `BACKUP_REQUIRE_ENCRYPTION=False`.
> Für einen einmaligen unverschlüsselten Lauf, ohne die Einstellungen von Web oder Worker zu ändern,
> setzen Sie den Wert nur für diesen Befehl (das Verzeichnis müssen die Betreiber selbst abgesichert
> haben):
>
> ```bash
> BACKUP_REQUIRE_ENCRYPTION=False python manage.py openzev_backup --path /secure/backups
> ```
>
> Die Ausnahme erlaubt in jedem Prozess, der sie verwendet, auch unverschlüsselte
> Sicherheitssicherungen. Eingerichtete gültige Schlüssel verschlüsseln weiterhin; ungültige
> Schlüssel führen weiterhin zu einem Fehler.

Die Verschlüsselung schalten Sie ein, indem Sie auf dem Server `BACKUP_ENCRYPTION_KEYS` setzen.
Erzeugen Sie einen Schlüssel mit:

```bash
python -c "import base64, os; print(base64.urlsafe_b64encode(os.urandom(32)).decode())"
```

- Sind unverschlüsselte Sicherungen erlaubt, warnt die Seite davor, unterhalb einer allfälligen
  dringenden Warnung zu veralteten Sicherungen. Fehlende, aber verlangte oder unbrauchbare Schlüssel
  bleiben ein blockierender Fehler. Jede Sicherung hält fest, ob sie verschlüsselt wurde.
- Sicherungen werden mit AES-256-GCM verschlüsselt. Sie können mehrere Schlüssel durch Kommas
  getrennt angeben: Der erste verschlüsselt, alle können entschlüsseln. Für einen Schlüsselwechsel
  stellen Sie den neuen Schlüssel **an den Anfang** und erstellen neue Sicherungen. Entfernen Sie
  den alten erst, wenn keine noch benötigte Sicherung damit erstellt wurde und kein gespeichertes
  Secret eines Ziels ihn mehr braucht, denn neue Sicherungen verschlüsseln gespeicherte Zugangsdaten
  nicht neu.
- **Bewahren Sie eine Kopie des Schlüssels ausserhalb des Servers auf.** Ohne ihn kann niemand eine
  verschlüsselte Sicherung öffnen, auch wir nicht. Er ist ein eigenes Geheimnis neben
  `MFA_ENCRYPTION_KEYS`, `INTEGRATION_ENCRYPTION_KEYS`, `SECRET_KEY` und `JWT_SIGNING_KEY`.
  Er ist nicht in der Sicherung enthalten.
- Behalten Sie die ursprünglichen `MFA_ENCRYPTION_KEYS` für Authenticator-Apps und
  `INTEGRATION_ENCRYPTION_KEYS` für gespeicherte Zugangsdaten von Energiequellen. Die
  [Wiederherstellung einer Instanz](#instanz-wiederherstellen) kann ohne diese Schlüssel
  abschliessen. openZEV kann dann die betroffenen Authenticator-Geheimnisse oder Zugangsdaten nicht
  lesen.

### OAuth und wiederverwendbare Links schützen

**Bewahren Sie die Schlüssel getrennt von den Sicherungen auf.** Ein einziger
unlesbarer Eintrag, selbst ein widerrufener Link, blockiert den Schlüsselwechsel
und die gesamte betroffene Wiederherstellung samt Rechnungen, Verträgen und
Messwerten. Auch `--force` hilft nicht. Sicherung und Integritätsprüfung können
dennoch gelingen. Prüfen Sie die Wiederherstellung im Probelauf. Die gemeldeten
Fingerabdrücke geben Hinweise auf fehlende Schlüssel. Ältere können fehlen.

#### Aktualisierung

1. Sperren Sie den Zugriff, lassen Sie laufende Aufträge abschliessen und
   pausieren Sie den Versand. Erstellen und prüfen Sie eine verschlüsselte
   native Datenbanksicherung und eine Kopie der zugehörigen Mediendateien.
2. Erzeugen Sie einen eigenen Schlüssel wie in der [Einführung](01-getting-started.md).
   Setzen Sie dieselben `CREDENTIAL_ENCRYPTION_KEYS` für Migration, Backend und Worker.
3. Stoppen Sie die alten Prozesse. Führen Sie beim veröffentlichten Compose-Stack
   `docker compose stop app worker beat` mit der alten Konfiguration aus.

Folgen Sie beim ersten Wechsel auf getrennte PostgreSQL-Rollen der Anleitung zur
[Übernahme der Datenbank](12-troubleshooting.md#bestehende-compose-datenbank-übernehmen)
oder zum [Umzug auf neue Volumes](12-troubleshooting.md#compose-datenbank-und-medien-auf-neue-volumes-verschieben)
bis einschliesslich `adopt`. **Starten Sie die Anwendung noch nicht.**

##### Migration und Schlüsselprüfung mit Compose

Bleiben Sie nach `adopt` in derselben Shell und im Zielverzeichnis.
Führen Sie bei der Übernahme `export COMPOSE_PROJECT_NAME="$old"` aus,
nach einem Umzug `export COMPOSE_PROJECT_NAME="$new"`.

Verwenden Sie die Compose-Datei des neuen Releases und setzen Sie
`CREDENTIAL_ENCRYPTION_KEYS` in der zugehörigen `.env`. Der Job `migrate` läuft
als Tabelleneigentümer. Die beiden folgenden Befehle prüfen, ob App und Worker
die gespeicherten Zugangsdaten lesen können. Brechen Sie bei Fehlern ab und
beheben Sie die Ursache vor dem nächsten Versuch.

```bash
docker compose pull &&
docker compose up -d --wait --wait-timeout 120 db valkey &&
docker compose run --rm migrate &&
docker compose run --rm --no-deps app python manage.py rotate_credential_key --check-only &&
docker compose run --rm --no-deps worker python manage.py rotate_credential_key --check-only
```

Starten Sie die Dienste erst, wenn **beide Prüfungen erfolgreich sind**.

```bash
docker compose up -d app worker beat
```

##### Helm

Setzen Sie bei Helm die Replikazahl für Backend, Worker und Scheduler auf null.
Führen Sie die Migration und beide Prüfungen als einmalige Jobs mit dem neuen
Image und den jeweiligen Einstellungen aus. Starten Sie die Pods erst nach
erfolgreichen Prüfungen.

#### Schlüsselwechsel und Wiederherstellung

Prüfen Sie die Schlüssel jährlich und wechseln Sie diese bei Verdacht auf
Missbrauch. Ersetzen Sie offengelegte Zugangsdaten separat. Die erneute
Verschlüsselung lässt bestehende Links gültig.

1. Pausieren Sie Schreibzugriffe und Wiederherstellungen. Setzen Sie den
   neuen Schlüssel an die erste Stelle, gefolgt von den benötigten alten
   Schlüsseln, durch Kommas getrennt. Erstellen Sie die Prozesse neu.
2. Führen Sie im Backend einmal `python manage.py rotate_credential_key` aus.
   Bei Fehlern bleiben alle Einträge unverändert.
3. Setzen Sie die endgültige Liste und erstellen Sie Backend und Worker neu.
   Führen Sie vor der Freigabe in beiden
   `python manage.py rotate_credential_key --check-only` aus. Bewahren Sie
   alte Schlüssel für vorhandene Archive offline auf.

Die Wiederherstellung prüft auch die Zugangsdaten der Sicherheitskopie beim
Ersetzen einer Gemeinschaft. Die ursprüngliche Verschlüsselung bleibt erhalten.
**Wiederholen Sie nach einer Wiederherstellung mit alten Schlüsseln den
Schlüsselwechsel, bevor Sie diese entfernen.** Er betrifft die ganze Instanz,
auch nach Wiederherstellung einer einzelnen Gemeinschaft. Lassen Sie die
Schlüssel bis zur Wartung konfiguriert. Prüfen Sie spätere Widerrufe.
Ältere Archive stellen Sie isoliert mit der ursprünglichen Version wieder her.
Aktualisieren Sie diese und sichern Sie erneut. Bei einer einzelnen Gemeinschaft
müssen Konten und Preisquellen übereinstimmen.

#### Endgültiger Schlüsselverlust

Verwenden Sie eine geprüfte Datenbank- und Medienkopie. Ein neuer Schlüssel
kann alte Links und logische Archive nicht wiederherstellen. Arbeiten Sie
isoliert oder sperren Sie den Zugriff und sichern Sie zuerst den aktuellen Stand.
Stellen Sie alle verfügbaren Schlüssel wieder her. Die Prüfung zeigt unlesbare
Einträge sowie die betroffenen Rechnungen oder Teilnehmer. Setzen Sie einen
neuen Hauptschlüssel und ersetzen Sie betroffene OAuth-Secrets in der
Administration. **Nur bei bestätigtem Verlust** ersetzen Sie `LINK_ID` durch
die UUID eines unlesbaren Links und wählen den passenden Befehl.

```bash
python manage.py retire_unreadable_link invoice LINK_ID --confirm-key-loss
python manage.py retire_unreadable_link onboarding LINK_ID --confirm-key-loss
```

Der Befehl lehnt lesbare Links ab, erhält frühere Widerrufe und protokolliert
den endgültigen Widerruf. Erstellen Sie betroffene Rechnungs-PDFs und Links neu.
Wiederholen Sie die Prüfung und testen Sie die Wiederherstellung einer neuen Sicherung.

#### Rückkehr zur früheren Version

Verwenden Sie die alte Version mit der Datenbank- und Medienkopie vor dem
Upgrade. In logischen Sicherungen fehlen ausstehende Registrierungen und
Einladungen. Prüfen Sie spätere Änderungen, Zustellungen, Linknutzungen und
Widerrufe. Löschen Sie die Kopie nach Ablauf der Aufbewahrungsfrist sicher.
Verschlüsseln Sie den Speicher. Dateien, Protokolle, Replikate und physische
Sicherungen können Klartext enthalten. Bei PostgreSQL 19 ersetzt
[REPACK](https://www.postgresql.org/docs/19/sql-repack.html) das veraltete
`VACUUM FULL`. Das Umschreiben erfordert exklusive Sperren und zusätzlichen
Platz und garantiert keine sichere Löschung.

### Upgrade und Rückkehr zur früheren Version

Prüfen Sie vor einem Rollback die [Kompatibilität der Links](01-getting-started.md#6-sicherungen-und-updates).
Das erneute Erstellen einer Rechnung ändert kein bereits zugestelltes PDF. Kann die frühere Version
den neuen QR-Code nicht lesen, stellen Sie dem Teilnehmer separat Ersatz zu und senden Sie bei Bedarf
neue Links per E-Mail.

**MFA-Wiederherstellungscodes.** Stellen Sie Sicherungen aus der Zeit vor
`accounts.0036_wrap_recovery_codes` in einer separaten Installation der ursprünglichen
Version wieder her. Aktualisieren Sie diese gemäss dem
[Wartungsverfahren](../../credential-provenance-upgrade.md). Setzen Sie die aktuelle
Datenbank dafür nicht zurück. Seit der Sicherung verwendete oder ersetzte Codes können
wieder gültig werden. Gleichen Sie diese Änderungen ab und
[machen Sie die betroffenen Codes ungültig](../../credential-provenance-upgrade.md#rollback-after-traffic-has-resumed),
bevor Sie den Zugriff freigeben.

Für **eine einzelne Gemeinschaft** benötigen Sie in der separaten Installation zuerst
eine passende Instanzsicherung oder die erforderlichen Konten und Preisquellen.
Prüfen Sie die Vorschau vor der Wiederherstellung auf fehlende Verknüpfungen.
Aktualisieren Sie die separate Installation, sichern Sie die Gemeinschaft erneut
und prüfen Sie die Vorschau auf dem Zielsystem. In einer leeren Installation
können optionale Kontoverknüpfungen verloren gehen.

Neue verschlüsselte Sicherungen, auch Sicherheitssicherungen, verwenden **OZBK2**. Jede Sicherung
erhält einen eigenen Schlüssel, der aus Ihrem bestehenden Sicherungsschlüssel abgeleitet wird. Der
Dateiname endet weiterhin auf `.zip.enc`. openZEV kann auch ältere **OZBK1**-Sicherungen mit ihren
ursprünglichen Schlüsseln prüfen und wiederherstellen. Schlüsselliste und gespeicherte
S3-Zugangsdaten können unverändert bleiben.

1. **Vor dem Upgrade** erstellen und prüfen Sie eine Sicherung mit der alten Version. Bewahren Sie
   eine geschützte Kopie ausserhalb der automatischen Aufbewahrung auf, und den Schlüssel separat,
   bis eine Rückkehr zur früheren Version nicht mehr nötig ist. Versionen, die nur OZBK1 lesen,
   können OZBK2-Dateien weder prüfen noch wiederherstellen.
2. Aktualisieren Sie Backend, Worker und allfällige separate Installationen für Kommandozeile oder
   Notfallwiederherstellung gemeinsam. Ein alter Worker soll keine Sicherungen eines aktualisierten
   prüfen oder wiederherstellen.
3. **Nach dem Upgrade** erstellen Sie eine neue Sicherung, [prüfen sie](#sicherung-prüfen) und üben
   die Wiederherstellung. Halten Sie die aktualisierte Version bereit, um neuere Sicherungen
   wiederherzustellen. Stellen Sie die Kopie von vor dem Upgrade wieder her, gehen spätere
   Änderungen verloren.

## Ziele

Mit dem Stift bearbeiten Sie ein Ziel, mit **Testen** prüfen Sie es und mit dem Papierkorb löschen
Sie es.

In ein Ziel werden fertige Sicherungen geschrieben. Fügen Sie eines mit **Ziel hinzufügen** hinzu.

**Lokales Verzeichnis** — ein absoluter Pfad auf dem Server. Er muss ausserhalb des
Medienverzeichnisses liegen (Archive enthalten vertrauliche Daten, und das Medienverzeichnis wird an
Browser ausgeliefert). Fehlt das Verzeichnis, wird es angelegt. Nur der Benutzer des Servers kann
die Dateien lesen. Hängen Sie bei einem Container dort ein Volume ein, sonst verschwinden die
Sicherungen mit dem Container. Der Hintergrund-Worker schreibt das Archiv und liest es später für
die Wiederherstellung, und der Webprozess liefert den Download aus. Das Verzeichnis muss daher **für
Worker und Webprozess derselbe Speicher** sein — ein gemeinsames Volume, nicht zwei Container mit je
einer eigenen Kopie des Pfads. Schlägt eine Wiederherstellung mit *Die Sicherungsdatei ist nicht
mehr verfügbar* fehl, prüfen Sie dies zuerst.

**S3-kompatibler Speicher** — Amazon S3, MinIO, Garage, Wasabi, Backblaze B2 und ähnliche. Geben Sie
einen Bucket an, optional ein Schlüsselpräfix und eine Region, und für alles ausser Amazon S3 die
Endpoint-URL.

Für die S3-Zugangsdaten gilt die erste zutreffende Quelle:

1. **Die Umgebung des Servers** — `BACKUP_S3_ACCESS_KEY_ID` und `BACKUP_S3_SECRET_ACCESS_KEY`. Diese
   haben Vorrang vor allem anderen, und das Secret gelangt gar nicht in die Datenbank.
2. **Am Ziel gespeichert** — das Secret wird mit `BACKUP_ENCRYPTION_KEYS` verschlüsselt und nie
   wieder angezeigt. Es lässt sich erst speichern, wenn dieser Schlüssel gesetzt ist.
3. **Eine Instanzrolle** — lassen Sie beide Felder für Zugangsdaten leer (zum Beispiel für
   IAM-Rollen von Service-Accounts auf Kubernetes).

**Testen** schreibt und löscht ein kleines Testobjekt am Ziel. Nutzen Sie es, bevor Sie sich auf das
Ziel verlassen. Für künftige Sicherungen an einem anderen Ort fügen Sie ein neues Ziel
hinzu und deaktivieren das alte. Die bisherigen Archive bleiben lesbar. Aufbewahrungs-
und Ablauffristen gelten weiterhin. Wenn Sie den S3-Endpunkt oder die Region ändern,
müssen alle gespeicherten Sicherungen über die neue Verbindung erreichbar sein. Wählen Sie für
eine neue Sicherheitssicherung ein aktives Ziel.

## Sicherung erstellen

Wählen Sie in der Liste der Sicherungen **Jetzt sichern**, dann *Ganze Instanz* oder *Eine
Gemeinschaft* und ein Ziel, und bestätigen Sie. Die Sicherung läuft im Hintergrund, und die Liste
zeigt den Fortschritt. **Details** zeigt den Inhalt einer fertigen Sicherung, einschliesslich
Rechnungs-PDFs, auf die verwiesen wird, die im Speicher aber fehlten. **Herunterladen** gibt es für
Archive in einem lokalen Verzeichnis; Archive in S3 holen Sie aus dem Bucket.

**Auf der Kommandozeile** — dafür braucht es keinen Hintergrund-Worker, es funktioniert also auch
mit cron:

```bash
python manage.py openzev_backup --destination nightly
python manage.py openzev_backup --path /var/backups/openzev
python manage.py openzev_backup --destination nightly --zev "Sonnenhof"
```

Der Befehl warnt auf der Standardfehlerausgabe, wenn das Archiv nicht verschlüsselt wird, gibt Ort,
Grösse und SHA-256 des Ergebnisses aus und endet bei einem Fehler mit einem Exit-Code ungleich null.

Die Sicherung beruht auf einem konsistenten Stand der Datenbank. Halten Sie im temporären
Verzeichnis des Servers genügend Platz für ein Archiv frei, oder legen Sie mit `BACKUP_WORK_DIR` ein
anderes Verzeichnis fest.

## Sicherung prüfen

Prüfen Sie das Archiv, nachdem Sie es auf den Speicher kopiert haben, von dem aus Sie es
wiederherstellen möchten.

**In der App:** Klicken Sie bei einer Sicherung auf **Prüfen**. openZEV liest die gespeicherte Datei
erneut — aus dem lokalen Verzeichnis oder per Download aus S3 — und hält das Ergebnis bei der
Sicherung fest: *Intakt* mit Datum oder *Prüfung fehlgeschlagen* mit Grund. Zuerst wird verglichen,
ob die Bytes noch den geschriebenen entsprechen (anhand der damals gespeicherten Prüfsumme; so fällt
eine beschädigte oder manipulierte Datei auch dann auf, wenn Sie sie nicht entschlüsseln können).
Danach wird die Datei entschlüsselt und jeder Teil geprüft: ob nichts hinzugefügt oder entfernt
wurde und ob alle vorgeschriebenen Bereiche vorhanden sind. Geändert wird dabei nichts.

**Auf der Kommandozeile**, für eine Kopie der Datei:

```bash
python manage.py openzev_backup_verify /var/backups/openzev/openzev-backup-….zip.enc
```

Verwenden Sie dafür eine Kopie, die denselben Weg genommen hat wie im Notfall (aus dem Bucket
heruntergeladen, vom Server kopiert). So entdecken Sie Fehler bei der Übertragung ebenso wie bei der
Speicherung.

## Sicherungen planen und aufbewahren

### Zeitplan

Unter **Datensicherung → Zeitplan** schalten Sie automatische Sicherungen ein: täglich oder
wöchentlich, zu einer Uhrzeit in der Zeitzone des Servers (neben dem Feld angezeigt). Jeder Lauf
sichert die **ganze Instanz auf jedes aktive Ziel**. Ein Ziel, das noch mit der vorherigen Sicherung
beschäftigt ist, wird übersprungen und nicht eingereiht.

Damit der Zeitplan überhaupt läuft, müssen zwei Bedingungen erfüllt sein; die Seite weist auf beide
hin:

- **Der Scheduler (Beat) muss** neben dem Worker **laufen.** Ohne ihn wird der Zeitplan zwar
  gespeichert, aber nie ausgelöst. Die Seite Datensicherung und der Tab *Systemintegrität* werden
  rot, wenn er nicht mehr arbeitet — siehe unten.
- **Setzen Sie zuerst `BACKUP_ENCRYPTION_KEYS`.** Ohne Schlüssel können geplante Sicherungen nicht
  laufen, wo Verschlüsselung verlangt ist (sie schlagen mit einem klaren Fehler fehl); wo
  unverschlüsselte Sicherungen noch erlaubt sind, werden sie unverschlüsselt geschrieben. Bei
  eingeschaltetem Zeitplan sagt die Seite, was zutrifft, und
  `python manage.py check --database default` meldet es als `backups.W001`.

Änderungen gelten ohne Neustart.

### Aufbewahrung: wie viele Sicherungen bleiben

Jedes Ziel hat das Feld **Die neuesten behalten**. Bei `7` behält das Ziel nach jeder
abgeschlossenen neuen Sicherung die sieben neuesten jeder Art — die ganze Instanz und jede
Gemeinschaft für sich — und löscht die Dateien der älteren.
Auch endgültig gelöschte Gemeinschaften zählen einzeln.

- **Der Standard ist `0`: alles behalten.** Es wird nie etwas gelöscht, solange Sie das nicht
  einschalten.
- Gelöscht wird erst, *nachdem* eine neue Sicherung abgeschlossen ist, nie vorher. Ein Ziel, das nur
  eine Sicherung behält, steht also nie ohne da.
- Die neueste Sicherung jeder Art wird nie gelöscht, ebenso wenig eine, die gerade für eine
  Wiederherstellung oder Prüfung gelesen wird.
- Eine gelöschte Sicherung **bleibt** als Verlauf **in der Liste** («Datei entfernt: über der
  Aufbewahrung»), lässt sich aber nicht mehr wiederherstellen, herunterladen oder prüfen.
- Sicherungen mit `--path` (ohne gespeichertes Ziel) verwalten Sie selbst: openZEV kennt die Grenzen
  dieses Verzeichnisses nicht und löscht dort nie etwas.

So sehen Sie, was eine Einstellung löschen *würde*, bevor Sie sich darauf verlassen:

```bash
python manage.py openzev_backup_sweep --dry-run
```

Dieselbe Bereinigung läuft stündlich von selbst sowie zu Beginn und am Ende jeder Sicherung. Führen
Sie `openzev_backup_sweep` mit cron aus, wenn Sie keinen Scheduler haben.

**Sicherheitssicherungen** — die Sicherung einer Gemeinschaft unmittelbar vor deren
Wiederherstellung — sind keine regulären Sicherungen und zählen deshalb nie zur Aufbewahrung. Sie **laufen
nach 30 Tagen ab** (mit `BACKUP_SAFETY_RETENTION_DAYS` auf `0` bleiben sie erhalten). Mit einer
Sicherheitssicherung stellen Sie die Daten der Gemeinschaft wieder her. Zugangsdaten von Konten,
API-Schlüssel, Preisfeed-Tokens oder Sitzungen, die bei der Wiederherstellung widerrufen wurden,
bringt sie nicht zurück.

### Datei selbst löschen

**Datei löschen** entfernt die Datei einer Sicherung nach einer Rückfrage vom Ziel und behält den
Eintrag. Das geht nicht, solange eine Wiederherstellung oder Prüfung die Sicherung verwendet. Ein
Ziel, das noch Sicherungsdateien enthält, lässt sich nicht löschen — löschen Sie zuerst die Dateien
oder deaktivieren Sie das Ziel einfach.

### Funktioniert es? Veraltete Sicherungen

Die Seite Datensicherung und **Übersicht → Systemintegrität** zeigen, ob die Instanz tatsächlich
geschützt ist. Bei eingeschaltetem Zeitplan gelten Sicherungen als **im Rückstand**, wenn die letzte
abgeschlossene Sicherung der ganzen Instanz älter ist als das **Doppelte des Intervalls** — ein
verpasster Lauf wird toleriert, zwei sind ein Problem — oder wenn noch nie eine abgeschlossen wurde.
Die Karte ist auch rot, wenn der letzte Lauf nach dem letzten Erfolg fehlgeschlagen ist oder ein
Ziel aktiv ist, aber noch nie etwas erfolgreich war. Sie ist grau (nicht eingerichtet), wenn gar
kein Ziel aktiv ist. Bei aktivem Ziel unterscheidet die Karte zwischen blockierter Sicherung und
erlaubten unverschlüsselten Sicherungen.

Es zählen nur Sicherungen der ganzen Instanz. Die Sicherung einer Gemeinschaft oder eine
Sicherheitssicherung schützt nur diese eine Gemeinschaft.

## Instanz wiederherstellen

Die Wiederherstellung einer ganzen Instanz baut alles wieder auf, was eine Sicherung enthält —
Konten, Einstellungen, Vorlagen, Preisreihen, alle Gemeinschaften mit Messwerten und Rechnungen **samt
PDF-Dateien**, ausgestellte Verträge und den Audit-Pfad —, und alle Kennungen bleiben gleich. Sie
ist für zwei Situationen gedacht: **eine neue Installation aus einer Sicherung aufsetzen** und **eine
Installation durch einen früheren Stand ihrer selbst ersetzen**.

Dafür gibt es bewusst einen Befehl auf dem Server und keine Schaltfläche: Die Wiederherstellung
ersetzt alle Konten, auch jenes des Admins, der die Schaltfläche drücken würde.

Verwenden Sie nach einer Wiederherstellung neue [Signaturschlüssel](01-getting-started.md#signaturschlüssel-wechseln)
und zum Entschlüsseln die ursprünglichen Verschlüsselungsschlüssel.
Eine ältere Sitzungsversion kann zusammen mit dem alten Signaturschlüssel
noch nicht abgelaufene JWTs wieder gültig machen.

### Auf einer neuen Installation

1. **Installieren Sie openZEV und legen Sie eine leere Datenbank an.** Verwenden Sie wenn möglich
   die Version, mit der die Sicherung erstellt wurde. `openzev_backup_verify` gibt diese
   Version aus. Der Wiederherstellungsbefehl prüft die Kompatibilität. Verlangt er
   eine separate Installation, stellen Sie die Sicherung dort wieder her und
   aktualisieren Sie anschliessend diese Installation.
2. **Setzen Sie die nötigen Schlüssel** in der Umgebung der neuen Installation:
   - `BACKUP_ENCRYPTION_KEYS` — der Schlüssel, mit dem die Sicherung verschlüsselt wurde, falls
     zutreffend.
   - `CREDENTIAL_ENCRYPTION_KEYS` — alle ursprünglichen Schlüssel für OAuth und wiederverwendbare Links.
   - `MFA_ENCRYPTION_KEYS` — die ursprünglichen Schlüssel für die Authenticator-Apps der Mitglieder.
     Haben Sie Schlüssel rotiert, braucht eine ältere Sicherung möglicherweise noch einen älteren
     Schlüssel.
   - `INTEGRATION_ENCRYPTION_KEYS` — die ursprünglichen Schlüssel für verbundene Energiequellen.
     Ohne sie müssen die Benutzer ihre API-Schlüssel neu eingeben, damit die Synchronisierung
     weiterläuft.
3. **Legen Sie die Datenbankstruktur an**, und sonst nichts:

   ```bash
   python manage.py migrate
   ```

   Für den Produktivbetrieb mit Compose richten Sie die [PostgreSQL-Passwörter](01-getting-started.md#postgresql-passwörter)
   ein und nutzen stattdessen `docker compose up -d valkey migrate`. Prüfen Sie mit
   `docker compose ps -a`, ob `bootstrap` und `migrate` erfolgreich beendet wurden.
   Lassen Sie Webdienst, Worker und Beat gestoppt. Verwenden Sie für Sicherung,
   Prüfung und Wiederherstellung die Anwendungsrolle. Sie darf die Zähler anpassen.

   Legen Sie keine Benutzer oder Gemeinschaften an. Ein für die Einrichtung erstellter Superuser
   stört nicht; er wird durch die Konten der Sicherung ersetzt.
4. **Bringen Sie das Archiv auf den Server** — kopieren Sie die Datei, oder lesen Sie sie direkt aus
   dem S3-kompatiblen Speicher (Schritt 6).

   Beim Helm-Chart kopieren Sie es in den Backend-Pod; nur er hat die Authenticator-Schlüssel.
   Betreiben Sie bis zum Ende der Wiederherstellung nur einen Backend-Pod. Ein Neustart löscht die
   Kopie. Für Release und Namespace `openzev`:

   ```bash
   kubectl -n openzev exec -i deploy/openzev-backend -- \
       sh -c 'cat > /tmp/backup.zip.enc' < openzev-backup-….zip.enc
   ```
5. **Prüfen Sie zuerst.** Ein Probelauf macht alles ausser schreiben:

   ```bash
   python manage.py openzev_restore --mode instance \
       --from /var/backups/openzev/openzev-backup-….zip.enc --dry-run
   ```

   Binden Sie für Compose ein privates, für UID 10001 lesbares Archivverzeichnis
   schreibgeschützt ein. Ersetzen Sie beim Zwei-Container-Build `app` durch `backend`.
   Wiederholen Sie den Befehl in Schritt 6 ohne `--dry-run`.

   ```bash
   docker compose run --rm --no-deps -v "$PWD/recovery:/recovery:ro" app \
       python manage.py openzev_restore --mode instance --from /recovery/backup.zip.enc --dry-run
   ```

   Der Befehl prüft das Archiv und ob es zu dieser Installation passt, liest jeden Datensatz und listet auf,
   was wiederhergestellt würde. Stimmt etwas nicht, stoppt er hier und nennt den Grund. Auf
   Kubernetes führen Sie ihn im Backend-Pod aus:

   ```bash
   kubectl -n openzev exec -it deploy/openzev-backend -- python manage.py openzev_restore \
       --mode instance --from /tmp/backup.zip.enc --dry-run
   ```

   Eine Warnung nennt, wie viele Authenticator-Geheimnisse nicht lesbar sind. Sie stoppt die
   Wiederherstellung nicht. Damit sie lesbar werden, ergänzen Sie die ursprünglichen Schlüssel in
   `MFA_ENCRYPTION_KEYS` und starten das Backend neu, vor oder nach der Wiederherstellung. Sind die
   Schlüssel verloren, brauchen diese Benutzer einen Wiederherstellungscode oder ein Admin muss ihre
   Zwei-Faktor-Anmeldung zurücksetzen.
6. **Stellen Sie wieder her.** Stoppen Sie zuerst die Web- und Worker-Prozesse und führen Sie dann
   denselben Befehl ohne `--dry-run` aus:

   ```bash
   python manage.py openzev_restore --mode instance \
       --from /var/backups/openzev/openzev-backup-….zip.enc
   ```

   Auf Kubernetes muss der Backend-Pod für den Befehl weiterlaufen. Sperren Sie den Zugriff von
   aussen und skalieren Sie `openzev-beat` auf null. Sind laufende Jobs beendet, skalieren Sie
   `openzev-worker` auf null.

   Bei S3-kompatiblem Speicher geben Sie die Adresse des Objekts an. Die Zugangsdaten stammen aus
   `BACKUP_S3_ACCESS_KEY_ID` / `BACKUP_S3_SECRET_ACCESS_KEY` oder aus der Rolle des Servers:

   ```bash
   python manage.py openzev_restore --mode instance \
       --from s3://my-bucket/openzev/openzev-backup-….zip.enc \
       --region eu-central-1 [--endpoint-url https://s3.example.com]
   ```
7. Benötigt das Archiv alte Schlüssel,
   [wechseln Sie die Schlüssel der Instanz](#schlüsselwechsel-und-wiederherstellung),
   bevor Sie diese entfernen. Prüfen Sie spätere Widerrufe.
8. **Setzen Sie neue Werte für `SECRET_KEY` und `JWT_SIGNING_KEY`.** Behalten
   Sie alle Verschlüsselungsschlüssel. Erstellen Sie die Anwendungscontainer oder
   Pods neu und stellen Sie die Anzahl Replikate wieder her. Melden Sie sich mit
   einem wiederhergestellten Konto an. Prüfen Sie vor der Freigabe, welche
   API-Schlüssel seit der Sicherung widerrufen wurden, und [widerrufen Sie sie
   erneut](16-api-keys.md#schlüssel-widerrufen).

Die Wiederherstellung geschieht in einem einzigen Schritt: Schlägt etwas fehl, wird nichts geändert,
und bereits geschriebene Rechnungs-PDFs werden wieder entfernt. Am Ende gibt der Befehl aus, wie
viele Datensätze jeder Art er wiederhergestellt hat, und hält die Wiederherstellung im Audit-Log
fest.

### Was Sie erwartet

- **Alles ist so wie zum Zeitpunkt der Sicherung** — auch der Audit-Pfad, sodass eine
  wiederhergestellte Instanz ihre ganze Geschichte mitbringt. Was danach entstand, ist nicht in der
  Sicherung.
- **Rechnungs-PDFs erhalten wieder dieselben Namen.** Ein PDF, das schon bei der Sicherung fehlte,
  lässt sich nicht wiederherstellen. Der Befehl nennt die Anzahl; wenn Sie das PDF der Rechnung neu
  erzeugen, entsteht es wieder.
- **Neue Datensätze funktionieren danach normal.** Die Wiederherstellung setzt die Zähler der
  Datenbank hinter die wiederhergestellten Datensätze, damit der nächste neue Benutzer oder Satz
  nicht mit einem alten kollidiert.
- **[Preisfeed-Tokens](23-price-feed.md) sind nicht enthalten.** Stellen Sie nach der
  Wiederherstellung einer Installation neue aus.
- **Die Wiederherstellung der ganzen Instanz leert den SDAT-Eingang und löscht die Übermittlungswege.**
  Gleichen Sie die Lieferungen mit dem Betreiber ab, bevor Sie die Übermittlungswege neu einrichten.
- **Ziele und Zeitpläne werden nicht wiederhergestellt.** Sicherungsziele gehören zur Konfiguration
  der Instanz (sie können Zugangsdaten der alten Umgebung enthalten). Fügen Sie sie unter **Datensicherung**
  neu hinzu.

### Installation mit bestehenden Daten ersetzen

Standardmässig rührt der Befehl keine Installation an, die bereits Gemeinschaften oder Konten hat:
Die Wiederherstellung einer ganzen Instanz ersetzt **alles**, und auf dem falschen Server wäre das
verheerend. Wenn Sie es bewusst tun möchten, ergänzen Sie `--force`. Führen Sie zuerst
`--dry-run --force` aus; damit sehen Sie, wie viele bestehende Datensätze gelöscht würden.

Sichern Sie zuerst den aktuellen Stand, falls Sie ihn vielleicht noch brauchen.

### Wenn der Befehl ablehnt

Der Befehl gibt seine Meldungen auf Englisch aus.

| Meldung enthält | Bedeutung | Was zu tun ist |
|---|---|---|
| *not a backup* | Es ist ein Transfer-Archiv einer Gemeinschaft, keine Sicherung | Importieren Sie es stattdessen als [ZEV-Archiv](17-zev-transfer.md) |
| *single community* | Es ist die Sicherung einer einzelnen Gemeinschaft | Für eine ganze Instanz braucht es eine Instanzsicherung; stellen Sie diese Gemeinschaft unter **Datensicherung → Gemeinschaft wiederherstellen** wieder her |
| *newer version of openZEV* | Die Sicherung stammt aus einer neueren Version als dieser | Aktualisieren Sie openZEV und stellen Sie dann wieder her |
| *has not applied migrations* | Die Datenbankstruktur ist älter als jene der Sicherung | Führen Sie `python manage.py migrate` oder den Compose-Job `migrate` aus |
| *predates migrations required by SDAT reception* | Eine Rückkehr zur Datenbankstruktur der Sicherung würde den SDAT-Eingang und seine Routen löschen | Stellen Sie die Sicherung in einer separaten Installation mit der openZEV-Version wieder her, mit der die Sicherung erstellt wurde. Aktualisieren Sie anschliessend diese Installation. |
| *lacks migrations required by stored credential protection* | Eine Migration zum Schutz der Zugangsdaten oder eine Voraussetzung fehlt | Stellen Sie die Sicherung isoliert mit der bisherigen Version wieder her, aktualisieren Sie diese und sichern Sie erneut |
| *Cannot read stored provider or link credentials* | Ein Eintrag ist beschädigt oder ein Schlüssel fehlt | Prüfen Sie die ursprünglichen `CREDENTIAL_ENCRYPTION_KEYS` und [testen Sie die Wiederherstellung](#oauth-und-wiederverwendbare-links-schützen) |
| *predates migrations required by browser sessions* | Eine Rückkehr würde erforderliche Sitzungstabellen entfernen | Stellen Sie die Sicherung separat mit der ursprünglichen Version wieder her und aktualisieren Sie diese anschliessend. |
| *schema is newer than the backup* | Die Datenbankstruktur ist neuer als jene der Sicherung | Stellen Sie die Sicherung mit der passenden Version auf separaten Volumes wieder her. |
| *predates the MFA recovery code upgrade* oder *remove MFA recovery code storage* | Die Strukturen für Wiederherstellungscodes lassen sich nicht sicher abgleichen | [Mit der ursprünglichen Version wiederherstellen](#upgrade-und-rückkehr-zur-früheren-version) und im Wartungsfenster aktualisieren. |
| *already has data* | Die Installation ist nicht leer | Stellen Sie in eine neue wieder her oder ergänzen Sie bewusst `--force` |
| *encrypted under a key this instance does not have* | In `BACKUP_ENCRYPTION_KEYS` fehlt der Schlüssel | Fügen Sie den Schlüssel hinzu (sein Fingerabdruck steht in der Meldung) |
| *failed verification* | Die Datei ist beschädigt oder unvollständig | Verwenden Sie eine andere Kopie; die Probleme sind aufgelistet |

Bei älterem Schema verwenden Sie separate Volumes sowie das Release und die Compose-Datei,
mit denen die Sicherung erstellt wurde. [Ersetzen Sie fest eingetragene Passwörter](12-troubleshooting.md#bestehende-compose-datenbank-übernehmen)
älterer Releases. Führen Sie das Upgrade nach der Wiederherstellung durch. Vermeiden Sie
`manage.py migrate APP NAME` auf der laufenden Installation. Eine Rückwärtsmigration kann
Daten löschen oder Tabellen ohne Zugriffsrechte für die Anwendung anlegen. Übertragen Sie
der Anwendung niemals das Eigentum an den Tabellen.

### Üben Sie den Ernstfall

Üben Sie die Wiederherstellung einer aktuellen Sicherung auf einer Wegwerf-Installation. Halten Sie
fest, wie lange sie dauert, welche Schlüssel Sie brauchen und wo diese zu finden sind, wenn der
ursprüngliche Server nicht verfügbar ist.

## Eine Gemeinschaft wiederherstellen

Stellen Sie eine einzelne Gemeinschaft nach einem Importfehler, einer Sammelbearbeitung oder einer
Löschung wieder her. Der Audit-Verlauf bleibt erhalten, und die Daten anderer Gemeinschaften bleiben
unangetastet. Lesen Sie zuerst, [wie Konten behandelt werden](#wie-konten-behandelt-werden), wenn
die Gemeinschaft einen Rechnungssteller oder eine Vertretung hat.

Wenn die Sicherung vor `invoices.0040` erstellt wurde, verwenden Sie eine separate
Installation der ursprünglichen Version. Wenn Sie die gemeinsame Datenbank zurücksetzen,
können gedruckte Links anderer Gemeinschaften ungültig werden. Klären Sie in der
Vorschau fehlende oder mehrdeutige Kontozuordnungen und ergänzen Sie fehlende
Preisquellen mit den ursprünglichen IDs. Stellen Sie die Gemeinschaft wieder her,
aktualisieren Sie die Installation und sichern Sie die Gemeinschaft erneut.
Prüfen Sie die Zuordnungen auch auf dem Zielsystem, damit Teilnehmer den Zugang
zu **Meine Dokumente** behalten.

Die Wiederherstellung leert den SDAT-Eingang dieser Gemeinschaft und widerruft ihre SDAT-Mandate.
Andere Gemeinschaften behalten ihren Eingang und ihre Mandate. Bitten Sie den Betreiber, die
Mandate zu erneuern und alle Lieferungen erneut anzufordern, deren Messwerte nach der
Wiederherstellung fehlen.

Sie finden die Funktion unter **Plattform → Einstellungen → Datensicherung → Gemeinschaft
wiederherstellen** und auf der Kommandozeile (unten). Sie brauchen eine abgeschlossene Sicherung mit
dieser Gemeinschaft: Eine Instanzsicherung enthält alle, die Sicherung einer einzelnen Gemeinschaft
nur diese.

### Schritt für Schritt

1. Wählen Sie die **Sicherung** und die **Gemeinschaft** darin und klicken Sie auf **Wiederherstellung
   prüfen**. Dabei wird nichts geändert. Die Prüfung vergleicht mit den aktuellen Daten und zeigt
   für jede Datenart, wie viele Datensätze die Sicherung enthält und wie viele es jetzt gibt. Beim
   Audit-Pfad steht *wird nie wiederhergestellt, nur ergänzt*.
2. **Lesen Sie die Probleme.** Es gibt zwei Arten:
   - *erfordert Ihre Bestätigung* — ausgestellte Dokumente, die verloren gingen: eine **versandte
     oder bezahlte Rechnung**, die gelöscht oder deren Status geändert würde, oder ein **ausgestellter
     Vertrag** oder **zugestelltes Dokument**, das gelöscht würde. Bestätigen Sie nur, wenn Sie
     diese Verluste in Kauf nehmen.
   - *nicht übersteuerbar* — ein Fortfahren würde etwas anderes beschädigen: eine **Messpunkt-ID**
     der Sicherung, die inzwischen zu einer anderen Gemeinschaft gehört, eine **Bankzahlung** auf
     einem gemeinsamen Konto, die doppelt verwendet würde, eine Preisquelle, auf die
     die Sicherung verweist und die nicht mehr existiert, oder ein **laufender Export oder eine
     andere laufende Wiederherstellung** dieser Gemeinschaft. Beheben Sie dies zuerst und prüfen Sie
     dann erneut.
3. **Wählen Sie das Ziel der Sicherheitssicherung.** Bevor etwas geändert wird, sichert openZEV dort
   den *aktuellen Stand* der Gemeinschaft. Schlägt diese Sicherung fehl, wird nichts
   wiederhergestellt. Verhindern die Verschlüsselungseinstellungen neue Sicherungen, bleibt die
   Schaltfläche gesperrt, bis die Serverkonfiguration korrigiert ist. Eine Prüfung und das
   Neuanlegen einer gelöschten Gemeinschaft brauchen keine Sicherheitssicherung. Mit der
   Sicherheitssicherung lassen sich die Daten der Gemeinschaft zurückholen; die unten beschriebenen
   Änderungen an der Kontosicherheit bleiben jedoch bestehen.
4. **Geben Sie den Namen der Gemeinschaft ein** und klicken Sie auf **Jetzt wiederherstellen**. Die
   ganze Wiederherstellung geschieht in einem Schritt. Schlägt etwas fehl, bleibt die Gemeinschaft
   genau, wie sie war.
5. Benötigt das Archiv alte Schlüssel,
   [wechseln Sie die Schlüssel der Instanz](#schlüsselwechsel-und-wiederherstellung),
   bevor Sie diese entfernen. Prüfen Sie spätere Widerrufe.

### Wie Konten behandelt werden

openZEV ordnet jede Person per E-Mail-Adresse einem bestehenden Konto zu, und wenn keine passt, per
Benutzername. Kontrollieren Sie in der Prüfung jede fehlende oder mehrdeutige Zuordnung. Optionale
Verknüpfungen bleiben leer. Fehlt ein zwingend nötiges Konto, etwa jenes der Person, die ein
Analyse-Token erstellt hat, kann die Wiederherstellung trotz erfolgreicher Prüfung fehlschlagen. Die
Wiederherstellung einer einzelnen Gemeinschaft erstellt oder löscht nie Konten.

Bestehende Zugriffsrechte und offene Team-Angebote bleiben erhalten. Nennt die Prüfung eine mit
einem Team verknüpfte Organisation, lösen Sie die Verknüpfung vor der Wiederherstellung unter **Konfiguration
→ Einstellungen → Personen & Zugang**. Bestimmen Sie bei Bedarf zuerst eine andere Verwaltung.
Kontrollieren Sie danach die Rollen und verknüpfen Sie die Organisationen neu. Die Wiederherstellung
einer ganzen Instanz umfasst Teams, Mitgliedschaften, Angebote und Verknüpfungen von Organisationen.

Eine neu angelegte Gemeinschaft beginnt ohne einzeln erteilte Zugriffsrechte. Die wiederhergestellte
Rolle **Rechnungssteller** oder **Vertretung** kann einem verknüpften Konto Verwaltungszugriff
geben. Kontrollieren Sie das Ergebnis unter **Konfiguration → Einstellungen → Personen & Zugang**.

Ein Konto, das Verwaltungszugriff erhält, braucht eine eigenständige Anmeldemethode oder eine offene
Einladung. Meldet die Prüfung ein fehlendes Login, beheben Sie dies zuerst. Schützt openZEV ein
verwaltendes Konto zum ersten Mal, behält es eigenständige Anmeldemethoden, entfernt aber
Zugangsdaten, die über Teilnehmer-Links eingerichtet wurden, einschliesslich Passwörtern und
Zwei-Faktor-Geräten. Es beendet Sitzungen und widerruft API-Schlüssel,
[Preisfeed-Tokens](23-price-feed.md) und Anmeldelinks für Teilnehmer in allen Gemeinschaften des
Kontos.

### Was Sie sonst noch wissen sollten

- **Kontrollieren Sie wiederhergestellte Links und Tokens.** Die Sicherung enthält, ob
  Analyse-Tokens, Einladungslinks und Rechnungs-Zugangslinks widerrufen waren. Beim Wiederherstellen
  einer Gemeinschaft werden nach Zwei-Faktor-Anmeldung ausgestellte Analyse-Tokens widerrufen.
  So bleiben sie auch nach einem Zurücksetzen der Faktoren gesperrt. Ersetzen Sie diese Tokens in
  verbundenen Dashboards. Prüfen Sie alle anderen Zugangsdaten, insbesondere nach Wiederherstellung
  der gesamten Installation, und widerrufen Sie wieder aktiv gewordene Zugangsdaten.
- **Eine gelöschte Gemeinschaft wird** mit allem, was die Sicherung enthält, **neu angelegt**. Ihre
  alten Audit-Ereignisse bleiben unverändert bestehen.
- **Rechnungs-PDFs** werden unter ihren ursprünglichen Namen wiederhergestellt. Dateien zu
  Rechnungen, die es nicht mehr gibt, bleiben im Speicher.
- **Stellen Sie nicht wieder her, während für diese Gemeinschaft Rechnungen in grosser Zahl erstellt
  werden.** openZEV kann das nicht erkennen; Sie müssen selbst darauf achten. Ein laufender
  Jahresexport wird erkannt und blockiert die Wiederherstellung.
- Die Wiederherstellung erscheint im **Verlauf** auf derselben Seite und im Audit-Pfad
  (`restore.created`, `restore.started`, `zev.restored` oder `restore.failed`). Eine Prüfung wird
  als `restore.previewed` festgehalten.

### Auf der Kommandozeile

```bash
# Was würde geschehen? (Exit-Code ungleich null, wenn abgelehnt würde)
python manage.py openzev_restore --mode zev --from /var/backups/openzev/openzev-backup-….zip.enc \
    --zev "Sonnenhof" --dry-run

# Ausführen, mit der Sicherheitssicherung in einem Verzeichnis Ihrer Wahl
python manage.py openzev_restore --mode zev --from /var/backups/openzev/openzev-backup-….zip.enc \
    --zev "Sonnenhof" --path /var/backups/openzev/safety
```

`--zev` nimmt den Namen oder die ID der Gemeinschaft; eine **gelöschte** Gemeinschaft geben Sie per
ID an (`openzev_backup_verify` listet die IDs einer Sicherung auf). Für ein gespeichertes Ziel
verwenden Sie `--destination NAME` statt `--path`. Mit `--force` fahren Sie trotz Problemen fort,
die *Ihre Bestätigung erfordern*. `--from` kann auch eine `s3://`-Adresse sein, wie beim
[Wiederherstellen einer Instanz](#instanz-wiederherstellen).

### Wenn die Wiederherstellung abgelehnt wird

| Meldung enthält | Bedeutung | Was zu tun ist |
|---|---|---|
| *does not contain that community* | Die Sicherung enthält andere Gemeinschaften | Wählen Sie eine andere Sicherung |
| *predates invoice link cleanup* | Eine erneute Bereinigung kann gedruckte Links anderer Gemeinschaften deaktivieren | [Aktualisieren Sie die Sicherung separat](#eine-gemeinschaft-wiederherstellen) und prüfen Sie vor der erneuten Sicherung die Zuordnungen. |
| *would delete or roll back N issued record(s)* | Versandte oder bezahlte Rechnungen, ausgestellte Verträge oder zugestellte Dokumente gingen verloren | Lesen Sie die Liste in der Prüfung; fahren Sie nur fort, wenn Sie das wirklich möchten |
| *cannot be overridden* | Siehe Schritt 2 oben | Beheben Sie das Problem und prüfen Sie erneut |
| *safety backup failed* | Die Sicherheitssicherung konnte nicht geschrieben werden | Korrigieren Sie das Ziel (**Testen** unter Ziele); es wurde nichts wiederhergestellt |
| *Backups require encryption* / *BACKUP_ENCRYPTION_KEYS entry is shorter* | Mit den aktuellen Schlüsseleinstellungen lässt sich keine Sicherheitssicherung erstellen | Setzen Sie einen gültigen Wert für `BACKUP_ENCRYPTION_KEYS` und starten Sie Backend und Worker neu; es wurde nichts wiederhergestellt |
| *newer version* / *migrations* | Die Sicherung stammt aus einer anderen Version | Wie beim [Wiederherstellen einer Instanz](#wenn-der-befehl-ablehnt) |

## Was eine Sicherung nicht leistet

- **Änderungen nach dem Sicherungszeitpunkt sind verloren**, soweit die Wiederherstellung die
  Datensätze ersetzt. Häufigere Sicherungen verkleinern diese Lücke. Für eine feinere
  Wiederherstellung ergänzen Sie die Datenbank um eine Point-in-Time-Recovery mit WAL-Archivierung,
  zum Beispiel mit pgBackRest oder wal-g.
- **Sie beweist nicht, dass die Wiederherstellung klappt.** Das Ergebnis *Intakt* bestätigt nur das
  Archiv. [Üben Sie die Wiederherstellung](#üben-sie-den-ernstfall), bevor Sie sich darauf
  verlassen.
- **Sie stellt den Zeitplan nicht wieder her.** Fügen Sie nach der Wiederherstellung einer ganzen
  Instanz die Ziele neu hinzu und schalten Sie Zeitplan und Aufbewahrung wieder ein.

## Übersicht der Einstellungen

| Einstellung | Zweck |
|---|---|
| `BACKUP_ENCRYPTION_KEYS` | Durch Kommas getrennte Schlüssel mit je mindestens 32 Zeichen. Der erste verschlüsselt, alle entschlüsseln. In produktiven Installationen standardmässig für neue Sicherungen nötig (siehe oben); ohne Schlüssel wird die Erstellung abgelehnt, sofern dies nicht ausdrücklich erlaubt ist. |
| `CREDENTIAL_ENCRYPTION_KEYS` | Schlüssel für OAuth und wiederverwendbare Links, neuester zuerst. Alte Schlüssel für aufbewahrte Archive behalten. |
| `BACKUP_REQUIRE_ENCRYPTION` | Neue Sicherungen ablehnen, wenn kein brauchbarer Schlüssel eingerichtet ist. Standard `True` in Produktion (`DEBUG=False`), `False` in der Entwicklung; ein ausdrücklich gesetzter Wert hat in beiden Fällen Vorrang. |
| `BACKUP_S3_ACCESS_KEY_ID`, `BACKUP_S3_SECRET_ACCESS_KEY` | S3-Zugangsdaten aus der Umgebung; sie haben Vorrang vor den am Ziel gespeicherten. |
| `BACKUP_WORK_DIR` | Wo Archive vor dem Speichern zusammengestellt werden. Braucht Platz für ein vollständiges Archiv. |
| `BACKUP_RUNNER_TIMEOUT_S` | Zeitbudget für einen Sicherungslauf. Standard 10800 (3 Stunden). Ein Lauf, der deutlich länger auf `running` steht, wird von der Bereinigung als fehlgeschlagen markiert. |
| `BACKUP_SAFETY_RETENTION_DAYS` | Wie lange eine Sicherheitssicherung (vor der Wiederherstellung einer Gemeinschaft) bleibt. Standard 30; mit `0` bleibt sie bis zur Löschung. |
