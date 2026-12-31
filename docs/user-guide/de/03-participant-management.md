# Teilnehmer verwalten

## Was ist ein Teilnehmer?

Ein **Teilnehmer** ist eine Person oder Organisation, die in einer Gemeinschaft Energie verbraucht
oder produziert. Zählerzuweisungen legen fest, welche Messwerte in die jeweiligen Rechnungen
einfliessen.

![Teilnehmer mit ausgeklappten Zählerzuweisungen und ausgestellten Verträgen](../screenshots/03-participants.png)

## Teilnehmer hinzufügen

Öffnen Sie als Verwaltung **Teilnehmer** in der gewünschten Gemeinschaft. Schlägt das Laden der
Liste fehl, wählen Sie **Erneut versuchen**. Eine fehlgeschlagene Aktualisierung behält Ihre Auswahl
und Ihren Entwurf bei.

![Teilnehmer-Formular für eine Organisation](../screenshots/03c-participant-organisation.png)

Speichern Sie vor dem Wechsel der Gemeinschaft. Ein Wechsel oder der Verlust von Schreibrechten
schliesst Formulare und Bestätigungen. Ein laufender Speichervorgang kann in der ursprünglichen
Gemeinschaft abgeschlossen werden, ohne einen neuen Entwurf anderswo zu schliessen.

1. Klicken Sie auf **Neuer Teilnehmer**, oder auf **Ersten Teilnehmer erstellen**, falls die Liste
   leer ist.
2. Erfassen Sie die Angaben:
   - **Typ** — eine **Person** oder eine **Organisation** (Firma, Verein). Eine Organisation wird
     unter dem **Namen der Organisation** abgerechnet; Vor- und Nachname bezeichnen dann die
     Kontaktperson und sind optional.
   - **Anrede**, **Vorname** und **Nachname** (Pflichtfelder bei einer Person)
   - **Zweite Namenszeile** (optional) — ein weiteres Haushaltsmitglied oder «c/o …». Wird unter dem
     Namen auf Rechnungen, Verträgen und dem QR-Zahlteil gedruckt.
   - **E-Mail** (an diese Adresse gehen Einladungslinks und Rechnungs-E-Mails)
   - **Telefon** (optional)
   - **Adresse** — Adresszeilen, Postleitzahl und Ort (für die Rechnung benötigt). Dies ist die
     Rechnungsadresse, nicht zwingend der Standort der Zähler: dieser ist das
     [Gebäude](04-metering-points.md#gebäude) des Messpunkts. Wenn die Gemeinschaft ein Gebäude mit
     Adresse hat, übernimmt **Adresse von Gebäude übernehmen** die Felder.
   - **Notizen** (optional, intern)

3. Setzen Sie die **Gültigkeitsdauer**:
   - **Gültig ab:** Eintrittsdatum (Standard: heute)
   - **Gültig bis:** Austrittsdatum (für laufende Mitgliedschaft leer lassen)

   > **Tipp:** Gültigkeitszeiträume stellen sicher, dass Teilnehmer nur während der aktiven
   > Mitgliedschaft abgerechnet werden.

4. Setzen Sie das **Zuteilungsgewicht** (optional — leer lassen für den Standardwert `1`). Siehe
   [Zuteilungsgewicht](#zuteilungsgewicht) unten.

5. Klicken Sie auf **Teilnehmer speichern**

**Gleiche Person oder Organisation wie** (oben im Formular) legt eine zweite Teilnahme einer bereits
in der Gemeinschaft vorhandenen Person an — etwa nach einem Umzug in eine andere Wohnung innerhalb
der Gemeinschaft. Name, Kontakt und Adresse werden dabei vom bestehenden Eintrag übernommen und
bleiben geteilt: Eine Änderung an einem Eintrag wirkt sich auf alle Einträge dieser Partei aus.

Mit **Jemand Neues** sehen Sie wieder die zuvor eingegebenen Kontaktdaten.

Der Teilnehmer erscheint in der Liste. Jede Zeile zeigt Namen, Rollen und Kontaktdaten, Adresse,
Mitgliedschaftsdaten sowie vier Statussymbole: **E-Mail**, **Adresse** und **Messpunkt** tragen ein
grünes Häkchen, wenn vorhanden, und ein rotes Zeichen, wenn sie fehlen; **Einladung** erhält ein
Häkchen, sobald der Teilnehmer den Einladungslink genutzt hat (siehe unten). Eine Zeile mit **Handlungsbedarf**
hat keine E-Mail-Adresse, keine Postadresse oder keinen Messpunkt und nennt das Fehlende rot.
Mit Schreibrechten können Sie den unterstrichenen Hinweis wählen, um die fehlende Angabe
zu ergänzen.

Die Tabs über der Liste zählen die Zeilen und filtern die Ansicht: **Aktuell & künftig** (Standard), **Handlungsbedarf**, **Ohne
Messpunkt** und **Beendet**. Beendete Mitgliedschaften erscheinen nur unter **Beendet**. Wählen Sie
den aktiven Tab erneut oder **Aktuell & künftig**, um zur Standardliste zurückzukehren.

Hat jemand mehrere Einträge, sehen Sie bei Einträgen mit nur einem Messpunkt unter dem Namen
den Standort oder die Messpunkt-ID. So lassen sich Wohnung und Parkplatz leicht unterscheiden.

Durchsuchen Sie den aktiven Tab nach Name, E-Mail, Postadresse oder der in der Zeile angezeigten
Zählerbezeichnung. Ort und Nachname funktionieren in beliebiger Reihenfolge, mit oder ohne Akzente.
Gibt es nur in einem anderen Tab Treffer, wählen Sie **Beendete anzeigen** oder **Aktuelle und
künftige anzeigen**, um die Suche beizubehalten. **Filter zurücksetzen** kehrt zur Standardliste
zurück — oder zu **Beendet**, falls alle Mitgliedschaften beendet sind.

## Teilnehmer aus CSV importieren

Verwalter und Administratoren können bis zu 100 Teilnehmer auf einmal hinzufügen.

1. Prüfen Sie unter **Teilnehmer** den Namen der Gemeinschaft und wählen Sie **CSV importieren**.
2. Wählen Sie **Beispiel-CSV herunterladen** und ersetzen Sie die Beispielzeilen. Behalten Sie
   die Spaltennamen bei. Optionale Spalten können Sie entfernen. Spalten ohne Überschrift
   müssen leer bleiben.
3. Wählen Sie die Datei und dann **Vorschau**. Die Vorschau zeigt fehlerhafte Zeilen zuerst
   und legt noch keine Teilnehmer an. Korrigieren Sie Fehler in der Datei und wählen Sie sie
   erneut aus.
4. Prüfen Sie die E-Mail-Adressen. Wer bereits ein Konto mit einer dieser Adressen hat, erhält
   Zugriff auf die entsprechende Teilnahme. Aktivieren Sie das Kontrollkästchen und wählen Sie
   innerhalb von 15 Minuten **Teilnehmer anlegen**.

| Spalten | Eingabe |
|---|---|
| `email`, `valid_from` | Pflichtfelder. Geben Sie das Datum im Format `2026-01-31` oder `31.01.2026` ein. |
| `kind`, `last_name`, `first_name`, `organisation_name` | Für eine Person ist `last_name` erforderlich. Für eine Organisation setzen Sie `kind` auf `organisation` und geben `organisation_name` an. Vor- und Nachname beziehen sich dann auf die Kontaktperson. |
| `valid_to` | Optionales Enddatum. Lassen Sie das Feld bei unbefristeter Teilnahme leer. |
| `title`, `name_addition` | Optionale Anrede (`mr`, `mrs`, `ms`, `dr` oder `prof`) und zweite Namenszeile. |
| `phone`, `address_line1`, `address_line2`, `postal_code`, `city`, `notes` | Optionale Kontaktdaten, Rechnungsadresse und interne Notizen. |

Bei `kind` und `title` spielt die Gross- und Kleinschreibung keine Rolle (z. B. `Person`, `Dr`).

Speichern Sie die Datei in Excel als **CSV UTF-8**. Formatieren Sie Telefonnummern und
Postleitzahlen als Text, damit führende Nullen erhalten bleiben. Die Datei darf höchstens
256 KiB gross sein.

openZEV importiert alle Zeilen oder keine und verschickt keine Einladungen. Für neue
E-Mail-Adressen legt openZEV Konten ohne Passwort an. Gehört eine Adresse zu einem Konto mit
eigenem Login, muss ein Administrator den Import durchführen.

Die Kombination aus E-Mail-Adresse und Startdatum darf pro Gemeinschaft nur einmal vorkommen.
Für eine zweite Teilnahme derselben Person oder Organisation wählen Sie **Neuer Teilnehmer** und
dann **Gleiche Person oder Organisation wie**. Falls die Verbindung während des Imports abbricht,
prüfen Sie vor einem erneuten Versuch die Teilnehmerliste. Anschliessend können Sie
[Messpunkte zuweisen](04-metering-points.md) und [Einladungslinks versenden](#einladungs-e-mail).

## Teilnehmerdaten exportieren

Administratoren und Verwalter können für eine einzelne Teilnahme ein ZIP erstellen. Bei einer
deaktivierten Gemeinschaft dürfen dies nur Administratoren. Der Download erfordert dasselbe Konto
und weiterhin gültige Berechtigung. Wenn Sie ein ZIP für eine beendete Mitgliedschaft benötigen,
laden Sie es herunter, bevor Sie die
[Kontaktdaten entfernen](#kontaktdaten-nach-austritt-entfernen).

1. Prüfen Sie unter **Teilnehmer** die Mitgliedschaftsdaten. Nutzen Sie **Beendet** für ehemalige
   Teilnehmer.
2. Wählen Sie **Mehr** (⋯) → **Teilnehmerdaten exportieren** → **ZIP erstellen**. Öffnen Sie
   dasselbe Menü erneut, um den Fortschritt zu prüfen.
3. Wählen Sie **ZIP herunterladen**, bevor die angezeigte Frist abläuft (Standard: 24 Stunden).
   Erstellen Sie ein neues ZIP, falls sich die Daten geändert haben.
4. Prüfen Sie **manifest.json** auf zurückgehaltene Felder und weggelassene Dokumente. Überprüfen
   Sie die Identität des Empfängers sowie Notizen und PDFs, bevor Sie die Dateien sicher
   weitergeben.

Bei Überschneidungen korrigieren Sie die Zeiträume unter **Messpunkte**. Bei ungültigen
Messwerten wählen Sie unter **Messdaten** den Messpunkt des Teilnehmers und den Zeitraum.
Prüfen Sie mit **Messwerte als CSV herunterladen** die Zeitstempel, Intervalle und Richtungen.
Öffnen Sie nach der Korrektur dieselbe Teilnahme und wählen Sie **Neue ZIP erstellen**.

Konto- und Anmeldedaten sind ausgeschlossen. Prüfen Sie separat, ob die Anfrage auch diese
Datensätze betrifft. Messwerte umfassen nur persönliche Zuweisungszeiträume. Details finden Sie im
[Archivinhalt](https://github.com/splattner/openzev/blob/main/docs/specs/2026-12-participant-data-export.md).

### Zuweisungen und ausgestellte Verträge prüfen

Klicken Sie auf den Pfeil oder die Adresse in einer Zeile. **Messpunktzuweisungen** zeigt den
Zeitraum jeder Zuweisung zusammen mit der aktuellen ID und dem Standort des Zählers. Wählen Sie die
ID, um unter **Messpunkte** danach zu suchen.

Unter **Ausgestellte Verträge** finden Sie Dokumentnummer, Version und Datum. Jede Person mit
Zugriff auf die Seite kann exakt dieses PDF herunterladen, ohne eine neue Version auszustellen oder
etwas zu versenden.

## Kontozugang für Teilnehmer

Teilnehmer können ihre Messwerte ansehen, zugestellte Rechnungen herunterladen und ihr Kontoprofil
bearbeiten. Ein Teilnehmer-Link allein gewährt keinen Zugriff auf Daten anderer Teilnehmer,
Gemeinschaftseinstellungen, Tarifbearbeitung oder Rechnungserstellung.

Neue Teilnehmer erhalten ein Konto. Für **reine Teilnehmer-Konten** verwalten Sie den Einladungslink
über **⋯** in der Zeile. Eine Einladung ist für die Rechnungszustellung optional.

- **Einladungslink senden** erfordert eine E-Mail-Adresse. **Einladungslink kopieren** funktioniert
  auch ohne.
- Erneutes Senden oder Kopieren verwendet den Link bis zu 30 Tage weiter. Ein abgelaufener Link wird
  automatisch ersetzt.
- **Einladungslink widerrufen** verlangt eine Bestätigung und macht den Link sofort ungültig. Das
  Konto bleibt unverändert.

Geben Sie die vollständige Einladung nur an den Teilnehmer weiter. Kopieren Sie auch den Teil
nach dem `#`. openZEV entfernt ihn beim Öffnen aus der Adresszeile. Verwenden Sie für die nächste
Anmeldung die ursprüngliche Einladung.

Das Symbol **Einladung** zeigt *Nicht eingeladen*, *Eingeladen* (mit Ablaufdatum), *Einladungslink
benutzt*, *Abgelaufen* oder *Widerrufen*. Die Einladungsseite zeigt den
[Datenschutzhinweis](14-admin-console.md#datenschutz) der Betreiber. Nach direkter Anmeldung wählen
Sie **Mein Konto öffnen**, um fortzufahren. Teilnehmer können unter **Konto → Sicherheit** ein
Passwort festlegen. Dies widerruft den Einladungslink. Spätere Bearbeitungen des Eintrags und
Anmeldungen per Link behalten ein selbst gewähltes Passwort bei. Hat eine ältere Version es
entfernt, muss ein neues gesetzt werden. Verwalter pflegen die E-Mail-Adresse im
Teilnehmer-Datensatz.

[Konten mit eigenständigem Zugriff](11-roles-and-permissions.md#einem-teilnehmer-eigenständigen-zugriff-erteilen)
nutzen ihre normale Anmeldemethode. Für sie können Sie keinen Einladungslink senden oder kopieren.

Admins können über **Vorhandenes verknüpfen** ein Nicht-Admin-Konto verbinden, auch wenn es in einer
anderen Gemeinschaft genutzt wird. **Trennen** widerruft auch den alten Einladungslink. **Plattform
→ Konten** listet die Gemeinschaften jedes Kontos.

Schlägt das Senden oder Kopieren fehl, weil sich der Teilnehmer inzwischen geändert hat,
aktualisieren Sie die Liste und versuchen Sie es erneut. Wurde der Teilnehmer entfernt, erscheint er
nicht mehr.

Schlägt das Trennen fehl, erscheint eine Fehlermeldung, auch wenn Sie die Bestätigung während der
Verarbeitung geschlossen haben. Öffnen Sie **Trennen** erneut, um es zu wiederholen.

Ein Eintrag zeigt auch die Rollen, die der Teilnehmer heute in der Gemeinschaft innehat: **Rechnungssteller**
(Rechnungen und Verträge stammen von ihm), **Vertretung** (gegenüber dem Netzbetreiber) und **Grundeigentümer**.
Der Eintrag des Rechnungsstellers steht zuerst.

### Passwort vergessen

**Per E-Mail.** Wählen Sie **Passwort vergessen?** für ein aktives Konto mit Passwort oder
eigenständigem Zugriff. Eigenständige Konten können den
[Reset-Link](12-troubleshooting.md#passwort-vergessen) auch nutzen, bevor sie ein erstes Passwort
gesetzt haben. Er funktioniert einmalig während einer Stunde. Das Zurücksetzen meldet den Teilnehmer
auf allen Geräten ab. Die erneute Anmeldung erfolgt mit dem neuen Passwort und einem allfälligen
zweiten Faktor.

**Über einen Teilnehmer-Link.** Für reine Teilnehmer-Konten senden oder kopieren Sie über **⋯**
einen Einladungslink. Teilnehmer können auch über den
[QR-Code auf ihrer Rechnung](02-zev-setup.md#teilnehmer-zugang-über-die-rechnung) einen Anmeldelink
anfordern, falls verfügbar. Nach der Anmeldung und einer allfälligen Zwei-Faktor-Prüfung bleiben **15
Minuten**, um ein bestehendes Passwort unter **Konto → Sicherheit → Passwort zurücksetzen** zu
ändern. Danach ist erneut eine Anmeldung über einen Teilnehmer-Link nötig. Das Zurücksetzen lässt
das aktuelle Gerät angemeldet und meldet andere Geräte ab.

Hat ein Admin eine Passwortänderung erzwungen, löscht die Anmeldung über einen Teilnehmer-Link das
alte Passwort. Wählen Sie **Passwort festlegen** unter **Konto → Sicherheit**. Richten Sie
das erste Passwort oder den ersten Passkey innerhalb von 15 Minuten nach der Anmeldung ein.

Beide Methoden widerrufen offene Einladungs- und Rechnungs-Anmeldelinks in allen Gemeinschaften des
Kontos. Für externe Anmeldung oder Wiederherstellung ohne E-Mail siehe
[Rollen und Berechtigungen](11-roles-and-permissions.md#eine-person-kann-sich-nicht-anmelden).

### Eigenständigen Zugriff erteilen

Über Teilnehmer-Links erstellte Zugangsdaten reichen für einen eigenständigen Zugriff nicht aus. Die
Vergabe von Verwaltungs- oder Einsichtsrechten sendet eine Einladung, sofern noch kein
eigenständiges Login existiert; siehe
[Hochstufung und Wiederherstellung](11-roles-and-permissions.md#einem-teilnehmer-eigenständigen-zugriff-erteilen)
für die erforderlichen Schritte und Upgrade-Auswirkungen.

## Teilnahmevertrag

Mit Schreibrechten stellt **Vertrags-PDF** einen Teilnahmevertrag mit den Angaben des Teilnehmers,
Tarifen und ZEV-Einstellungen (einschliesslich der Vertragshinweise im Tab **Dokumente & E-Mails**)
aus und lädt ihn herunter. Haben sich Inhalte geändert, erstellt der nächste Download eine neue
nummerierte Version; sonst wird das bestehende PDF geliefert.

Bei einem Netzbetreiber aus der Liste und erfasster Anschluss-PLZ öffnet
**Vertrags-PDF** zuerst den [ElCom-Vergleich](07-tariff-configuration.md#preis-mit-elcom-vergleichen).
Beim Schliessen entsteht keine neue Version. Ein ausgestellter Vertrag
kann auch nach einem Tarifwechsel die ursprünglichen Preise behalten.

Für Einsicht-Rollen und archivierte Mitgliedschaften lädt **Vertrags-PDF** die zuletzt ausgestellte
Version herunter. Eine bestimmte Version finden Sie nach dem Aufklappen der Zeile unter
[Ausgestellte Verträge](#zuweisungen-und-ausgestellte-verträge-prüfen).

## Angaben bearbeiten

1. Öffnen Sie **Teilnehmer**
2. Klicken Sie auf den Namen des Teilnehmers (oder **Bearbeiten** im Menü **⋯**)
3. Aktualisieren Sie die gewünschten Felder
4. Klicken Sie auf **Teilnehmer speichern**

Name, Kontakt und Adresse gehören zur Partei des Teilnehmers. Hat diese mehrere Teilnahmen,
erscheint die Änderung bei allen.

### Gültigkeitsdauer aktualisieren

So markieren Sie eine Teilnahme als aktiv oder inaktiv:

- **Laufende Mitgliedschaft:** **Gültig bis** leer lassen
- **Mitgliedschaft beenden:** **Gültig bis** auf den letzten aktiven Tag setzen

Beide Daten zählen mit. **Gültig bis** muss am oder nach **Gültig ab** liegen. Sind diese Daten bei
einem älteren Eintrag vertauscht, überspringt die Sammelabrechnung den Teilnehmer. Korrigieren Sie
die Daten vor der Rechnungserstellung.

> **Wichtig:** Das Ändern von Gültigkeitsdaten ändert bestehende Rechnungen nicht automatisch. Das
> erneute Generieren eines **Entwurfs** berechnet ihn mit den neuen Daten neu; bereits freigegebene,
> versandte oder bezahlte Rechnungen bleiben unverändert.

## Zuteilungsgewicht

Das **Zuteilungsgewicht** bestimmt, welchen Anteil an gemeinsamen Kosten ein Teilnehmer trägt. Es
wird verwendet für:

- [Gemeinschaftszähler (Allgemeinstrom)](04-metering-points.md#geteilte-allgemeinstrom-messpunkte) —
  immer
- Geteilte Gebühren, deren Aufteilungsschlüssel auf *Nach Gewicht* steht (siehe
  [Tarifkonfiguration](07-tariff-configuration.md#wie-eine-geteilte-gebühr-aufgeteilt-wird))

![Zuteilungsgewicht im Teilnehmer-Formular](../screenshots/03b-participant-allocation-weight.png)

Es ist eine **einfache relative Zahl, kein Prozentsatz.** Gewichte von `1`, `1`, `2` bedeuten, dass
der dritte Teilnehmer doppelt so viel trägt wie jeder der anderen — die Anteile ergeben 25 % / 25 %
/ 50 %. Gewichte von `10`, `10`, `20` liefern exakt dasselbe Ergebnis. Die Gewichte müssen keine
bestimmte Summe ergeben.

> **Keine Wertquote.** Das Zuteilungsgewicht ist keine rechtliche Wertquote gemäss Art. 712e ZGB,
> und openZEV behandelt es nicht als solche. Wenn Ihre Gemeinschaft vereinbart hat, Allgemeinkosten
> nach Wertquote abzurechnen, können Sie diese Werte als Gewichte erfassen — dies ist jedoch Ihre
> Entscheidung, hier als einfache Zahl hinterlegt.

Der Standardwert ist `1`. Lassen Sie das Feld leer, teilen alle Mitglieder gemeinsame Kosten zu
gleichen Teilen — das Verhalten, das gilt, wenn Sie diese Einstellung nie ändern.

Die Spalte **Zuteilungsgewicht** zeigt den heutigen Anteil jedes aktuellen Teilnehmers nach
Zuteilungsgewicht, mit Gewicht und Summe darunter. Bei drei aktuellen Teilnehmern mit Gewichten `1`,
`1` und `2` zeigen die ersten beiden Zeilen beispielsweise `25 %` über `1 / 4`.

Anteile nutzen die heute in Schweizer Zeit gültigen Mitgliedschaften, einschliesslich des ersten und
letzten Tages. Beendete und künftige Mitgliedschaften zeigen `–` über ihrem Gewicht. Suche und
Filter beeinflussen die Summe nicht.

Rechnungsanteile können abweichen: Allgemeinstrom nutzt die Mitgliedschaft am Tag jedes Messwerts,
während geteilte Fixgebühren die Berechtigung für jeden abgerechneten Monat prüfen.

### Gewichte wählen

Übliche Grundlagen, auf die sich eine Gemeinschaft einigt:

| Grundlage | Beispielgewichte |
| --- | --- |
| Gleichverteilung (Standard) | `1` für alle |
| Wohnfläche (m²) | `85`, `120`, `64` |
| Zimmerzahl | `2.5`, `4.5`, `3.5` |
| Vereinbarte Wertquote | `142`, `210`, `98` |

Verwenden Sie die Grundlage aus Ihrem Gemeinschaftsreglement. Es wird nur ein Gewicht pro Teilnehmer
unterstützt — Sie können den Lift nicht nach Wertquote und die Waschküche nach Wohnfläche abrechnen.

> **Änderungen wirken beim Neugenerieren rückwirkend.** Das Ändern eines Gewichts verändert keine
> bereits versandten Rechnungen. Wenn Sie aber einen **Entwurf** für eine frühere Periode neu
> generieren, wird er mit dem *neuen* Gewicht neu berechnet. Legen Sie Gewichte vor einem
> Abrechnungslauf fest, nicht währenddessen.

## Messpunkte des Teilnehmers

Messpunkte werden den Teilnehmern auf der Seite **Messpunkte** zugewiesen, jeweils mit eigener
Gültigkeitsdauer. Ein Teilnehmer ohne Messpunkt wird mit **Handlungsbedarf** markiert. Siehe
[Messpunkte](04-metering-points.md).

## Karte

Die Karte zeigt die [Gebäude](04-metering-points.md#gebäude) der Gemeinschaft. Ein Admin kann sie
unter **Plattform → Einstellungen → Funktionen** aktivieren; standardmässig ist sie ausgeschaltet.
Wenn Sie eine Gebäudeadresse hinzufügen oder ändern, sucht die aktivierte Karte ihren Umriss über
OpenStreetMap. Rechnungsadressen der Teilnehmer werden nie gesendet. Siehe
[Datenschutz](14-admin-console.md#datenschutz) für die mit externen Diensten geteilten Daten.

- Klicken Sie auf einen Umriss für Gebäudename, Adresse und die aktuell zugewiesenen Teilnehmer
  (oder «Hier hat kein Teilnehmer Zähler»). Zwei Gebäude am selben Ort teilen sich einen Umriss.
- Eine Adresse, die nicht gefunden werden kann (Tippfehler, unvollständig oder noch nicht erfasst),
  wird einfach weggelassen — ein Hinweis darunter nennt die Anzahl ausgeblendeter Gebäude. Manuelles
  Platzieren von Stecknadeln wird nicht unterstützt.
- Das Auffinden eines Gebäudes nach dem Speichern einer neuen oder geänderten Adresse kann etwas
  dauern, da es im Hintergrund läuft — laden Sie die Seite neu, falls ein neu angelegtes Gebäude
  noch nicht erscheint.

Schlägt das Laden der Karte fehl, können Sie Teilnehmer dennoch verwalten. Nutzen Sie **Erneut
versuchen**, falls verfügbar, oder speichern Sie Ihre Arbeit und laden die Seite neu.

## Teilnehmer entfernen

Wenn jemand die Gemeinschaft verlässt, **beenden Sie die Mitgliedschaft, statt den Eintrag zu
löschen**:

1. Öffnen Sie **Teilnehmer**
2. Klicken Sie auf den Namen (oder **Bearbeiten** im Menü **⋯**)
3. Setzen Sie **Gültig bis** auf den letzten aktiven Tag
4. Klicken Sie auf **Teilnehmer speichern**

Vergangene Rechnungen und Daten bleiben erhalten. Rechnungsperioden nach **Gültig bis** überspringen
den Teilnehmer.

Beenden Sie auch die zugehörigen Zuweisungen unter **Messpunkte**. Das Beenden einer Mitgliedschaft
lässt den Zugriff auf vergangene Dokumente bestehen.

### Versehentlich angelegten Eintrag löschen

Nutzen Sie **⋯ → Löschen** nur für versehentlich angelegte Einträge. Dies entfernt die
Mitgliedschaft dauerhaft. Kontakt und Login-Konto bleiben bestehen. openZEV verweigert das Löschen
einer Mitgliedschaft mit einer Rechnung (auch Entwurf oder storniert), Gutschrift, Zählerzuweisung,
persönlichen Energiequelle, ausgestelltem Vertrag oder Postfach-Dokument. Auch eine Belastung
verhindert das Löschen, wenn sie den Teilnehmer nennt oder während der Mitgliedschaft für alle gilt.

### Kontaktdaten nach Austritt entfernen

Verwalter und Plattform-Administratoren können die Kontaktdaten einer beendeten Mitgliedschaft
entfernen. **Dies kann nicht rückgängig gemacht werden.** Sie können für diese Mitgliedschaft keine
Rechnungen mehr erstellen oder Zuweisungen ändern.
[Einige Datensätze identifizieren die Person weiterhin](#aufbewahrung-von-teilnehmerdaten).

1. Warten Sie bis zum Tag nach **Gültig bis**. Beenden Sie jede Zuweisung innerhalb der
   Mitgliedschaftsdaten.
2. Schliessen Sie die Abrechnung ab. Bezahlte Rechnungen müssen persönliche und gemeinsame
   Zählerzuweisungen sowie wiederkehrende Gebühren abdecken. Das Stornieren eines Entwurfs lässt
   diese Daten offen. openZEV verrechnet offene Gutschriften bei der Erstellung der Schlussrechnung.
   Bleibt ein Guthaben, zahlen Sie es aus und
   [erfassen die Rückerstattung](09-invoice-management.md#gutschrift-rückerstatten).
3. Prüfen Sie [einmalige Belastungen](07-tariff-configuration.md#zusatzkosten). Ein auf CHF 0.00
   gerundeter Anteil benötigt keine Rechnung. Jeder positive Anteil braucht eine eigene geprüfte
   Zeile auf einer bezahlten Rechnung. Älteren Rechnungen fehlt eventuell die Verknüpfung zur
   ursprünglichen Belastung. Ohne diesen Nachweis kann das Entfernen dauerhaft blockiert bleiben.
   Behalten Sie die Mitgliedschaft und prüfen Sie die Unterlagen. Rechnen Sie nicht erneut ab.
4. Übergeben Sie jede Rechnungssteller- oder Vertretungsrolle, die von dieser Mitgliedschaft
   abhängt.
5. Öffnen Sie **Teilnehmer → Beendet** und wählen Sie **⋯ → Kontaktdaten entfernen**. Lesen Sie die
   Warnung, tippen Sie den angezeigten Namen ein und bestätigen Sie.

Die Zeile zeigt **Archiviert**, ein Datum und eine kurze Kennung. openZEV löscht
Mitgliedschaftsnotizen, trennt das Konto und widerruft Einladungs- und Rechnungslinks. Persönliche
Energiequellen werden getrennt. Zugriffe über diese Mitgliedschaft enden, einschliesslich des
Postfachs. Separate Rollen, Freigaben und andere Mitgliedschaften funktionieren weiterhin.

openZEV bricht ausstehende Teilnehmer-Daten-ZIPs für diese Mitgliedschaft ab und blockiert neue
Anfragen und Downloads, auch durch Administratoren. Fertige ZIPs werden nach dem Speichern gelöscht;
fehlgeschlagene Löschungen werden wiederholt. Bereits laufende Downloads können noch enden.

## Kommunikation mit Teilnehmern

### Einladungs-E-Mail

**Einladungslink senden** (im Menü **⋯** des Eintrags) sendet dem Teilnehmer seinen Einladungslink
per E-Mail. Beim Anlegen eines Teilnehmers wird nichts automatisch gesendet. Der E-Mail-Text ist
eine vom Admin verwaltete Vorlage — siehe [E-Mail-Konfiguration](10-email-configuration.md).

### Rechnungs-E-Mails

Ein Teilnehmer erhält eine E-Mail mit dem Rechnungs-PDF, wenn Sie die Rechnung versenden (Status **Versandt**).
Beim Markieren als bezahlt wird keine E-Mail versendet. Wie oft Rechnungen verschickt werden, hängt
vom [Abrechnungsintervall](02-zev-setup.md#abrechnungsintervall) Ihres ZEV ab.

## Aufbewahrung von Teilnehmerdaten

Prüfen Sie vor der Beantwortung eines Löschantrags, was bestehen bleibt.

- openZEV ersetzt Name, Adresse und andere Kontaktfelder durch eine Kennung und löscht die
  Kontaktnotizen, sofern nur diese Mitgliedschaft den Kontakt nutzt. Nutzt ihn eine andere
  Mitgliedschaft, eine datierte Rolle oder eine separate Kontoverknüpfung, behält openZEV den
  Kontakt und gibt dieser Mitgliedschaft einen eigenen Platzhalter. Das Login-Konto und seine
  Angaben bleiben bestehen.
- Mitgliedschaftsdaten, Gewichte, Zählerzuweisungen und Messwerte bewahren die Grundlage
  historischer Berechnungen auf. Rechnungen, Gutschriften, Zahlungen und ihre gespeicherten
  Empfängerdaten bewahren die Buchhaltungsnachweise auf.
- Ausgestellte PDFs, Verträge, zugestellte Dokumente und deren Titel bleiben wie zugestellt. Sie
  können die Person weiterhin identifizieren. Berechtigte Personen behalten Zugriff darauf.
- Das Audit-Log protokolliert, wer die Aktion wann ausgeführt hat. Ältere Logs, Nachrichten,
  Jahresexporte, Sicherungen und bereits heruntergeladene oder versandte Kopien können weiterhin
  Namen enthalten.

openZEV entscheidet nicht, welche Unterlagen Sie wie lange aufbewahren müssen. Prüfen Sie diese
verbleibenden Datensätze und separate Zugriffsrechte nach Ihrer eigenen Richtlinie.

## Fehlerbehebung

**Teilnehmer können sich nicht anmelden**
- Prüfen Sie, ob die E-Mail-Adresse stimmt — sie ist der Anmeldename
- Fahren Sie über das Symbol **Einladung** in der Spalte **Status**, um den Status des Links zu
  prüfen: *Abgelaufen* oder *Widerrufen* funktioniert nicht mehr; senden Sie einen neuen
- Bei vergessenem Passwort siehe [oben](#passwort-vergessen)

**Rechnungen eines Teilnehmers stimmen nicht**
- Prüfen Sie die Gültigkeitsdauer (**Gültig ab/bis**)
- Prüfen Sie, ob die Messpunkte korrekt zugewiesen sind
- Prüfen Sie die Datenqualität unter [Messdatenanalyse](06-metering-analysis.md)

## Nächste Schritte

- **Messpunkte zuweisen:** [Messpunkte](04-metering-points.md)
- **Verbrauchsdaten importieren:** [Messdaten importieren](05-metering-import.md)
- **Abrechnung prüfen:**
  [So funktionieren Energieaufteilung und Abrechnung](08-billing-allocation-explained.md)
