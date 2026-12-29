# E-Mail-Konfiguration

## E-Mail-Übersicht

openZEV versendet Rechnungs-E-Mails im Hintergrund. Jede Gemeinschaft kann Betreff und Text
anpassen. openZEV protokolliert jeden Versuch. Lehnt der Mailserver die Nachricht ab oder ist
er nicht erreichbar, wiederholt openZEV den Versand bis zu dreimal.

![E-Mail-Versand und Wiederholungen](../screenshots/08e-billing-emails.png)

## SMTP-Konfiguration (Umgebungsvariablen)

Der E-Mail-Versand wird vollständig über Umgebungsvariablen in Ihrer `.env`-Datei (oder
Docker-Umgebung) konfiguriert. Für SMTP-Einstellungen gibt es keine Admin-Oberfläche.

### Erforderliche Variablen

| Variable | Zweck | Beispiel |
| --- | --- | --- |
| `EMAIL_BACKEND` | Django-E-Mail-Backend-Klasse | `django.core.mail.backends.smtp.EmailBackend` |
| `EMAIL_HOST` | Hostname des SMTP-Servers | `smtp.gmail.com` |
| `EMAIL_PORT` | Port des SMTP-Servers | `587` |
| `EMAIL_USE_TLS` | TLS-Verschlüsselung aktivieren | `True` |
| `EMAIL_HOST_USER` | Benutzername für SMTP-Authentifizierung | `your-email@gmail.com` |
| `EMAIL_HOST_PASSWORD` | Passwort oder App-Token für SMTP-Authentifizierung | `app-specific-password` |
| `DEFAULT_FROM_EMAIL` | Absenderadresse für alle ausgehenden E-Mails | `openzev@example.com` |
| `EMAIL_TIMEOUT` | Wartezeit auf eine Antwort des SMTP-Servers in Sekunden (optional) | `20` |

### Entwicklung vs. Produktion

| Umgebung | Wert von `EMAIL_BACKEND` | Wirkung |
| --- | --- | --- |
| Entwicklung | `django.core.mail.backends.console.EmailBackend` | Schreibt E-Mails in Konsole/Logs (kein echter Versand) |
| Produktion | `django.core.mail.backends.smtp.EmailBackend` | Sendet E-Mails über den konfigurierten SMTP-Server |

Beispiel-`.env` für die Produktion:

```dotenv
EMAIL_BACKEND=django.core.mail.backends.smtp.EmailBackend
EMAIL_HOST=smtp.gmail.com
EMAIL_PORT=587
EMAIL_USE_TLS=True
EMAIL_HOST_USER=your-email@gmail.com
EMAIL_HOST_PASSWORD=your-app-password
DEFAULT_FROM_EMAIL=openzev@example.com
```

Bei `DEBUG=False` lehnt `manage.py check` das Konsolen-Backend sowie eine SMTP-Konfiguration ohne
`EMAIL_HOST` oder `DEFAULT_FROM_EMAIL` ab. Die Produktivvorlage enthält diese Variablen, damit der
Versand nicht stillschweigend in Container-Logs landet.

Erstellen Sie nach Änderungen an den E-Mail-Einstellungen die Dienste neu, die E-Mails versenden.
Für ein Release führen Sie den Befehl im Verzeichnis der heruntergeladenen Compose-Datei aus; bei
Quellcode-Builds im Hauptverzeichnis des Repositorys.

| Stack | Umgebungsdatei | Befehl |
| --- | --- | --- |
| Release | `.env` | `docker compose up -d app worker` |
| Fullstack-Quellcode-Build | `backend/.env` | `docker compose -f docker-compose.fullstack.yml -f docker-compose.override.yml up -d app worker` |
| Getrenntes Frontend und Backend | `backend/.env` | `docker compose up -d backend worker` |

Bei einem Fullstack-Build ohne Zusatzdatei lassen Sie `-f docker-compose.override.yml` weg.

Der Entwicklungs-Stack nutzt das Konsolen-Backend. Lesen Sie Nachrichten in den Backend- und
Worker-Logs mit `docker compose -f docker-compose.dev.yml logs backend worker`. Behalten Sie
SMTP-Zugangsdaten ausserhalb der getrackten Beispieldatei.

### Betreiber-Warnmeldungen

Setzen Sie `JOB_FAILURE_ALERT_EMAIL=operations@example.org` auf jedem Worker. Verwenden Sie dafür ein
einziges Postfach, auf das nur die Betreiber der Installation Zugriff haben. Lassen Sie die
Einstellung leer, um
[kritische Job-Warnungen](14-admin-console.md#warnmeldungen-bei-kritischen-jobs) zu deaktivieren
(Standard). Erstellen Sie nach Änderungen alle Worker neu. Prüfen Sie deren Startlogs auf Warnungen,
falls die Einstellung fehlerhaft ist oder mehrere Adressen enthält. Nutzen Sie auf jedem Worker
dieselbe Valkey-Cache-Datenbank und dasselbe Schlüsselpräfix für die Duplikatunterdrückung.
Warnmeldungen nutzen das obige E-Mail-Backend und festen Text unabhängig von Gemeinschaftsvorlagen.

## E-Mail-Vorlagen

Verwalter passen Rechnungs-E-Mails unter **ZEV-Einstellungen → Dokumente & E-Mails** an.

![Einstellungen zu Dokumenten und E-Mails](../screenshots/06c-zev-documents-settings.png)

Admins legen die Plattform-Standards unter **Plattform → Vorlagen → E-Mail-Vorlagen** fest. Sechs
weitere Vorlagen gelten plattformweit: für Einladung, E-Mail-Bestätigung, Rechnungs-QR-Anmeldelinks,
Gemeinschaftseinladungen, Zugangsbenachrichtigungen und Dokumentenzustellung. Ihre Platzhalter
finden Sie unter [E-Mail-Vorlagen](14-admin-console.md#e-mail-vorlagen).

### Vorlagenfelder

| Feld | Zweck | Standard |
| --- | --- | --- |
| **Betreff** | E-Mail-Betreffzeile | `Rechnung {invoice_number} – {zev_name}` (in der Rechnungssprache der Gemeinschaft, siehe unten) |
| **Text** | Nachrichtentext der E-Mail | Siehe Standardvorlage unten |

Setzen Sie Betreff und Text unabhängig voneinander. **Anpassen** startet mit dem Plattformtext. **Plattform-Standard
verwenden** löscht die Überschreibung beim Speichern.

Eine gespeicherte Überschreibung hat Vorrang, auch wenn sie dem aktuellen Plattform-Standard
entspricht. Spätere Plattformänderungen betreffen nur geerbte Felder. **Änderungen verwerfen**
stellt den gespeicherten Text oder die geerbte Vorschau wieder her.

### Vorlagenvariablen

Nutzen Sie Platzhalter zur Personalisierung:

| Platzhalter | Ersetzt durch | Beispiel |
| --- | --- | --- |
| `{invoice_number}` | Rechnungsnummer | `INV-2026-001` |
| `{zev_name}` | Name der ZEV-Gemeinschaft | `Solar Cooperative` |
| `{participant_name}` | Vollständiger Name des Teilnehmers | `Alice Mueller` |
| `{period_start}` | Startdatum der Abrechnungsperiode (gemäss regionalen Einstellungen) | `01.01.2026` |
| `{period_end}` | Enddatum der Abrechnungsperiode (gemäss regionalen Einstellungen) | `31.01.2026` |
| `{due_date}` | Fälligkeitsdatum (gemäss regionalen Einstellungen; leer, wenn nicht gesetzt) | `14.02.2026` |
| `{total_chf}` | Rechnungstotal in CHF | `123.45` |
| `{amount_due_chf}` | Noch zu zahlender Betrag in CHF: Total abzüglich verrechneter Gutschriften | `98.45` |
| `{inbox_url}` | Link zu **Meine Dokumente** des Teilnehmers; leer ohne Konto | `https://app.example.com/me/documents` |

### Standardvorlage

Der mitgelieferte Text folgt der **Rechnungssprache** der Gemeinschaft (Tab Abrechnung & Zahlung):
Deutsch, Französisch, Italienisch oder Englisch. **Plattform-Standard verwenden** zeigt ihn in
dieser Sprache an. Ein von Ihnen oder dem Plattform-Administrator gespeicherter Text wird
unverändert für jede Sprache genutzt und schaltet die Übersetzung damit ab. Der deutsche Text ist
unten abgebildet.

**Betreff:**
```
Rechnung {invoice_number} – {zev_name}
```

**Text:**
```
Guten Tag {participant_name}

Im Anhang finden Sie Ihre Energierechnung für den Zeitraum {period_start} bis {period_end}.

Zu zahlender Betrag: CHF {amount_due_chf}

Freundliche Grüsse
{zev_name}
```

Enthält eine Vorlage einen ungültigen Platzhalter (Tippfehler oder nicht unterstützte Variable),
protokolliert das System eine Warnung und fällt auf die obige Standardvorlage zurück.

Die Betreffvorlage darf einschliesslich der Platzhalter bis zu 500 Zeichen enthalten.

Nutzen Sie einfache benannte Platzhalter. Attribut- und Indexausdrücke werden abgelehnt.
Die Vorlage für den Nachrichtentext darf bis zu 20'000 Zeichen enthalten. Formatbreiten
und -genauigkeiten dürfen höchstens vier Ziffern umfassen und nicht grösser als 1'000 sein.
Bei grösseren Werten verwendet openZEV für das betroffene Feld den Standard.

## Warnmeldungen bei Messdatenlücken

Starten Sie den Scheduler und den Worker und konfigurieren Sie SMTP. Setzen Sie `FRONTEND_URL`
auf die öffentliche Adresse der Anwendung, damit die Links in den E-Mails die Seite
**Datenqualität** öffnen. Jede Person mit aktivem Verwaltungszugriff
[aktiviert die E-Mail-Benachrichtigungen für sich selbst](06-metering-analysis.md#benachrichtigungen-für-die-verwaltung).

openZEV verwendet einen festen Nachrichtentext und sendet die Warnmeldung nur an die
E-Mail-Adresse des jeweiligen Kontos. Es gibt nur einen Zustellversuch. Schlägt er fehl,
bleibt die Meldung unter der Glocke sichtbar.

## Rechnungen versenden

Wenn Sie
[eine freigegebene Rechnung versenden](09-invoice-management.md#rechnungen-per-e-mail-versenden),
erstellt openZEV einen E-Mail-Logeintrag mit Status `pending` und reiht Empfänger und Rechnung für
einen Celery-Worker ein.

### Zustellprozess

1. Der Worker generiert das PDF bei Bedarf. Pro Feld nutzt er in dieser Reihenfolge die
   Gemeinschafts-Überschreibung, die Plattform-Überschreibung oder den eingebauten Text.
2. Er hängt `invoice_<number>.pdf` an und sendet die Nachricht per SMTP.
3. Akzeptiert der Server die Nachricht, speichert openZEV die Versandzeit und setzt eine
   freigegebene Rechnung auf `Versandt`. Lehnt der Server die Nachricht ab oder ist er nicht
   erreichbar, speichert openZEV den Fehler und
   [wiederholt den Versand automatisch](#wiederholungsverhalten). Geht die Antwort des Servers
   verloren, ist die [Zustellung unklar](#zustellung-unklar).

## E-Mail-Zustellstatus

| Status | Bedeutung | Aktion |
| --- | --- | --- |
| **Ausstehend** (`pending`) | Eingereiht oder wird gerade gesendet | Warten, bis sich der Status aktualisiert |
| **Gesendet** (`sent`) | Der SMTP-Server hat die Nachricht akzeptiert | Spam-Ordner prüfen, falls sie nicht ankam |
| **Fehlgeschlagen** (`failed`) | Der Mailserver hat die E-Mail abgelehnt oder war nicht erreichbar, oder der Versand hat nicht begonnen | Fehler prüfen, erneut versuchen oder die Adresse korrigieren |
| **Zustellung unklar** (`unknown`) | Der Versand wurde unterbrochen, die E-Mail ist möglicherweise angekommen | [Entscheiden, wie es weitergeht](#zustellung-unklar) |

Wenn Sie über eine Warnung die betroffenen Rechnungen anzeigen, ändert sich nur der
Statusfilter. Es wird keine E-Mail erneut versendet.

### E-Mail-Verlauf

Wählen Sie **Verlauf anzeigen** unter **Abrechnung → E-Mails** oder **E-Mail-Verlauf anzeigen** in
der [Rechnungszeile](09-invoice-management.md#e-mail-verlauf). Jeder Versuch zeigt Empfänger,
Betreff, Zeit, Status und allfällige Fehler.

Unter **Abrechnung → E-Mails → Verlauf anzeigen** können Verwalter und Admins mit Schreibrechten den
letzten Versuch wiederholen, falls er bei einer freigegebenen, versandten oder bezahlten Rechnung
fehlschlug. **Erneut senden** nutzt die ursprüngliche Adresse. Es ist nicht verfügbar, wenn diese
Adresse entfernt oder der Teilnehmer anonymisiert wurde.

## Umgang mit E-Mail-Fehlern

### E-Mail fehlgeschlagen oder nicht erhalten

Öffnen Sie **Abrechnung → E-Mails → Verlauf anzeigen** und prüfen Sie den letzten Versuch.
Vergleichen Sie den Empfänger mit der Adresse unter [Teilnehmer](03-participant-management.md).

- **Fehlgeschlagen, korrekte Adresse.** Warten Sie das Ende der
  [automatischen Wiederholungen](#wiederholungsverhalten) ab und wählen dann **Erneut senden** für
  dieselbe Adresse. Das funktioniert auch bei bezahlten Rechnungen, sofern der fehlgeschlagene
  Versuch noch einen Empfänger hat.
- **Falsche oder fehlende Adresse.** Prüfen und korrigieren Sie die E-Mail-Adresse des Teilnehmers.
  Bereits eingereihte Sendungen, automatische Wiederholungen und **Erneut senden** nutzen weiterhin
  die ursprüngliche Adresse. Für die aktuelle Adresse wählen Sie **E-Mail senden** bei einer
  freigegebenen Rechnung oder **Mehr → E-Mail erneut senden** bei einer versandten Rechnung. Bei
  bezahlten Rechnungen senden Sie das PDF manuell.
- **Gesendet, keine Nachricht erhalten.** Bitten Sie den Teilnehmer, den Spam-Ordner zu prüfen. Die
  Annahme durch SMTP bestätigt nicht den Eingang im Postfach.
- **Manuelle Zustellung.** Laden Sie das PDF herunter und stellen es dem Teilnehmer zu. Ist die
  Rechnung noch freigegeben, wählen Sie **Mehr → Als versendet markieren**.

### Zustellung unklar

Wird openZEV während des Versands beendet oder bricht die Verbindung ab, bevor der Mailserver
antwortet, lässt sich nicht feststellen, ob die E-Mail verschickt wurde. openZEV sendet eine solche
E-Mail nie von selbst erneut, weil der Teilnehmer die Rechnung sonst doppelt erhalten könnte. Auch **Alle
senden** lässt die Rechnung aus.

Die Rechnung zeigt in der Periodenliste und auf der **Übersicht** **E-Mail-Zustellung unklar**: nach
einem Verbindungsabbruch sofort, nach einem Abbruch von openZEV nach etwa einer halben Stunde. So
klären Sie es:

1. Fragen Sie den Teilnehmer, ob die E-Mail angekommen ist, oder prüfen Sie das Log Ihres
   Mailservers.
2. Öffnen Sie die Rechnung mit **Zustellung prüfen**. Müssen auch die Messwerte geprüft werden,
   stehen die Zustelloptionen unter dem Korrekturhinweis.
3. Klicken Sie auf **Als versendet markieren**, wenn sie angekommen ist, sonst auf **E-Mail erneut
   senden**.

Wurde eine E-Mail schon vor der Übergabe an den Mailserver unterbrochen, erscheint sie als **Fehlgeschlagen**
mit dem Hinweis *Vor dem Versand unterbrochen*. Sie wurde nicht gesendet, Sie können sie also erneut
senden. Wartete der Job noch in der Warteschlange, kann das vier Stunden oder länger dauern.

### Häufige Probleme

| Problem | Wahrscheinliche Ursache | Behebung |
| --- | --- | --- |
| Versand bleibt auf `pending` | Der Worker wartet oder hat noch kein Ergebnis erfasst | Worker-, Scheduler- und SMTP-Logs prüfen, bevor Sie erneut senden. openZEV [markiert unterbrochene E-Mails](#zustellung-unklar) automatisch |
| Alle E-Mails schlagen fehl | SMTP falsch konfiguriert oder Zugangsdaten falsch | `.env` prüfen und Anwendungs- sowie Worker-Container neu erstellen |
| E-Mails schlagen für einzelne Teilnehmer fehl | Ungültige E-Mail-Adresse | E-Mail unter [Teilnehmer](03-participant-management.md) aktualisieren |
| E-Mails schlagen für eine ganze Domain fehl | Anbieter blockiert oder drosselt | Anbieter kontaktieren, SPF/DKIM/DMARC-Einträge prüfen |

## Wiederholungsverhalten

Lehnt der Mailserver eine E-Mail ab oder ist er nicht erreichbar, wiederholt Celery den Versand bis
zu dreimal im Abstand von etwa 60 Sekunden. Jeder Versuch erhält einen eigenen Logeintrag. Solange
der nächste Versuch wartet, zeigt die Rechnung **Wird gesendet...**. Nach fünf Minuten prüft die
Rechnungsseite nicht mehr automatisch. Den Status dort zu aktualisieren, sendet keine weitere
E-Mail. Schlägt auch der letzte Versuch fehl, prüfen Sie die Adresse vor einer manuellen
Wiederholung. Eine E-Mail mit [unklarer Zustellung](#zustellung-unklar) wird nie automatisch
wiederholt.

Nach einer manuellen Wiederholung aktualisiert sich der Status automatisch. Hat er sich nach 90
Sekunden nicht geändert, wählen Sie **Status prüfen**, um ohne erneutes Senden zu aktualisieren.
Eine Verzögerung allein bedeutet keinen Versandfehler.

## Archivierung und Compliance

Der Zustellverlauf listet die neuesten Versuche zuerst. Die tägliche Datenschutzbereinigung löscht
Empfänger und Fehlermeldungen standardmässig nach 730 Tagen (`PRIVACY_EMAIL_LOG_RETENTION_DAYS`).
Fehlt im Logeintrag die Empfängeradresse, können Sie die E-Mail nicht erneut senden. Siehe
[Plattformverwaltung](14-admin-console.md).

## Bewährte Vorgehensweisen

- Prüfen Sie Nachrichten **nur in der Entwicklung** mit dem Konsolen-E-Mail-Backend.
- Nutzen Sie ein App-spezifisches Passwort, wenn der E-Mail-Anbieter eines anbietet.
- Fehlgeschlagene Rechnungszustellungen erscheinen auf der **Übersicht**. Prüfen Sie den Verlauf
  unter **Abrechnung → E-Mails** und halten Sie Adressen unter
  [Teilnehmer](03-participant-management.md) aktuell.

## Nächste Schritte

- **Rechnungen versenden:**
  [Rechnungsverwaltung](09-invoice-management.md#rechnungen-per-e-mail-versenden)
- **Teilnehmer verwalten:** [Teilnehmer verwalten](03-participant-management.md)
- **ZEV einrichten:** [ZEV-Einrichtung und Konfiguration](02-zev-setup.md)
