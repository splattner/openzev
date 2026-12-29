# ZEV-Export und -Import

Übertragen Sie eine Gemeinschaft mit einem einzigen Archiv von einer openZEV-Instanz auf eine
andere. Um nur Tarife zu übertragen, wählen Sie **Tarife**.

![Exportdialog mit den wählbaren Bereichen](../screenshots/06e-zev-export.png)

## Wann sich ein Export lohnt

- **Eine Gemeinschaft auf eine andere Instanz verschieben** — von einer Testinstallation auf die
  produktive oder von einem Hosting-Anbieter zum anderen.
- **Eine Kopie ausserhalb der Instanz aufbewahren** — ein Archiv ist eine lesbare Aufzeichnung einer
  Gemeinschaft. Der Standardexport umfasst die Struktur (Einstellungen, Teilnehmer, Messpunkte,
  Tarife und Zusatzkosten). Wählen Sie für eine vollständige Kopie samt Abrechnungshistorie auch
  Messwerte und Rechnungen, und zusätzlich die Rechnungs-PDFs, wenn Sie die ausgestellten Originale
  statt eines Nachdrucks benötigen.
- **Eine neue Gemeinschaft aus einer bestehenden aufbauen** — exportieren Sie Tarife und
  Messpunktstruktur, importieren Sie sie und erfassen Sie die Teilnehmer danach von Hand.

Ein Import erstellt einen **neuen ZEV** mit neuen internen Kennungen. Lesezeichen,
Audit-Log-Einträge und Verweise in anderen Systemen zeigen weiterhin auf das Original. Um Daten an
Ort und Stelle wiederherzustellen, nutzen Sie [Sicherungen](18-backups.md).

## Exportieren

1. Öffnen Sie **Konfiguration → Einstellungen → Export / Transfer** der Gemeinschaft.
2. Klicken Sie in der Karte **Transfer-Archiv** auf **ZEV exportieren**.
3. Wählen Sie die gewünschten Bereiche. Die **Strukturbereiche sind vorausgewählt** —
   ZEV-Einstellungen, Teilnehmer, Messpunkte & Zuweisungen, Tarife und Zusatzkosten. Zählerstände,
   Rechnungen, Rechnungs-PDFs und Teilnehmerdokumente sind zunächst nicht ausgewählt, weil sie den
   grössten Teil der Datei ausmachen und der Download länger dauern kann.
4. Klicken Sie auf **Archiv herunterladen**.

Prüfen Sie den Namen der Gemeinschaft im Export-Bereich. Ein Tab-Wechsel behält nicht gespeicherte
Einstellungen bei, und **Speichern** bleibt verfügbar. Admins, Verwalter und Einsicht-Rollen können
auch dann exportieren, wenn die Gemeinschaft deaktiviert ist. Nur Admins können ein Archiv
importieren, und zwar über die ZEV-Liste der Plattform.

**Deaktivieren** auf demselben Tab behält die Daten der Gemeinschaft. Verwalter und Einsicht-Rollen
behalten den Lesezugriff. Teilnehmer können zugestellte Dokumente weiterhin unter **Meine
Dokumente** öffnen, verlieren aber den Zugriff auf die übrigen Daten der Gemeinschaft. Nur ein Admin
kann die Gemeinschaft wieder aktivieren.

Sie erhalten eine Datei namens `openzev-export-<community>-<date>.zip`.

> **Ein Export enthält Personendaten.** In einer einzigen Datei stehen Namen, Adressen,
> E-Mail-Adressen und die vollständigen Verbrauchsprofile der Teilnehmer. Behandeln Sie sie wie die
> Teilnehmerliste selbst: Übertragen Sie sie verschlüsselt und löschen Sie sie, sobald der Transfer
> abgeschlossen ist. Jeder Export wird im Audit-Log festgehalten, samt den Bereichen, die die
> Instanz verlassen haben.

### Bereiche

| Bereich | Was übertragen wird |
|---|---|
| **ZEV-Einstellungen** | Name, Typ, Netzbetreiber, Abrechnungsintervall, Rechnungspräfix und -sprache, Zahlungsfrist, Bankverbindung, MWST-Nummer, Notizen, die Vorlage der Rechnungs-E-Mail und die Hinweise für das Vertrags-PDF |
| **Teilnehmer** | Namen, Adressen, Kontaktangaben und Gültigkeitszeiträume |
| **Messpunkte & Zuweisungen** | Gebäude der Gemeinschaft, die zugehörigen Zähler und die Zuordnung der Zähler zu den Teilnehmern mit den jeweiligen Zeiträumen |
| **Tarife** | Jeder Tarif mit allen Versionen und Tarifperioden |
| **Zusatzkosten** | Die [einmaligen Zusatzkosten](07-tariff-configuration.md#zusatzkosten) der Gemeinschaft und wem sie belastet werden — benötigt «Teilnehmer» |
| **Zählerstände** | Abrechenbare und zurückgehaltene SDAT-CH-Messwerte mit Herkunft der Lieferung und Qualität, als CSV-Dateien pro Zähler. Enthält auch Netzmesswerte und Einstellungen für den Netzabgleich. |
| **Eigene Energiedaten (Statistik)** | Persönliche und von der Gemeinschaft betriebene Quellen sowie vorhandene 15-Minuten-Verläufe — nur auf ausdrückliche Auswahl, siehe unten |
| **Rechnungen** | Rechnungen, Rechnungspositionen, Zahlungen (auch aus [Bankdateien](09-invoice-management.md#zahlungen-von-der-bank-importieren)) und Prüfmarkierungen wegen Messwertkorrekturen samt Nachweis der Quelle |
| **Rechnungs-PDFs** | Die Original-PDFs von Rechnungen und Gutschriften, soweit vorhanden — benötigt «Rechnungen» |
| **Teilnehmerdokumente** | Alles aus den Dokumentablagen der Teilnehmer — Rechnungen, Verträge, Abrechnungen und Dokumente der Verwaltung, mit genau den zugestellten Dateien — benötigt «Teilnehmer» |

### Bankzahlungen auf einem gemeinsamen Konto

Exportieren Sie alle Gemeinschaften mit demselben Konto, bevor Sie wieder Zahlungen
importieren. Das Archiv hält fest, wie viel zum Zeitpunkt des Exports bereits gebucht
war. Übertragen Sie eine zweite Gemeinschaft mit demselben Datenstand, übernimmt openZEV
deren Buchungen, ohne die Beträge doppelt abzuziehen.

Getrennte Installationen erfahren nichts von späteren Buchungen auf der jeweils anderen
Installation. Würde eine Zahlung doppelt verwendet, lehnt openZEV die Übertragung ab.
Vergleichen Sie die Buchungen mit dem Kontoauszug und klären Sie Änderungen zwischen den
Exporten.

Frühere Buchungen finden Sie unter **Abrechnung → Zahlungseingänge** mit dem Filter
**Gebucht**. Der Verlauf der Dateiimporte bleibt auf der bisherigen Installation.

### Eigene Energiedaten

Wählen Sie [Eigene Energiedaten](20-energy-data.md) ausdrücklich aus, um Quellen und ihren Verlauf
zu übertragen. Dafür braucht es **Teilnehmer** und **Messpunkte & Zuweisungen**. Eine Anfrage ohne
Bereichsliste lässt sie weg.

Das Archiv enthält Angaben zur Quelle wie die Solar-Manager-ID oder den Namen. Es enthält keine
Schlüssel, Push-Tokens oder aktiven Verbindungen. Importierte Quellen sind zunächst getrennt.

Gespeicherte Messwerte bleiben auch nach einem Quellenwechsel oder der
Stilllegung des Messpunkts ihrer ursprünglichen Quelle zugeordnet.
Aktivieren Sie den Messpunkt wieder, bevor Sie Live-Daten oder Prognosen neu verbinden.
Mit einem Netzanschlusspunkt entsteht auch ohne ZEV-Einstellungen ein physischer ZEV.

- Teilnehmer verbinden ihre eigenen Quellen unter **Meine Messpunkte** neu.
- Verwalter verbinden die von der Gemeinschaft betriebenen Quellen, einschliesslich des
  Netzanschlusspunkts, unter **Einstellungen → Energiedaten** neu.

Der Dialog sperrt Bereiche, deren Voraussetzungen fehlen, und erklärt, was auszuwählen ist. **Rechnungs-PDFs**
benötigt zum Beispiel **Rechnungen**.

**Die QR-Codes auf den Rechnungen der Teilnehmer sind** in einer importierten Gemeinschaft **zunächst
deaktiviert**. Aktivieren Sie sie bei Bedarf auf der neuen Instanz.

Tarife und Rechnungen sind bewusst **unabhängig** voneinander: Eine Rechnung hält fest, was belastet
wurde, statt auf einen aktiven Tarif zu verweisen. Die Abrechnungshistorie lässt sich daher ohne
Preisstruktur übertragen und umgekehrt.

### Was bewusst nicht übertragen wird

- **Teams und Zugriffsrechte.** Mitgliedschaften und Verknüpfungen zwischen Organisationen und Teams
  bleiben auf der ursprünglichen Instanz. Prüfen Sie den Zugriff nach dem Import.
- **Benutzerkonten.** Teilnehmer werden ohne Verknüpfung zu einem Login exportiert. Ein Archiv kann
  daher nie jemandem Zugriff auf etwas geben.
- **Erzeugte Rechnungs-PDFs — ausser Sie wählen «Rechnungs-PDFs» ausdrücklich aus.** Ohne diese
  Auswahl gilt das PDF einer importierten Rechnung als «nicht erzeugt», bis es das nächste Mal
  erstellt wird. Dabei kommt die *aktuelle* Vorlage zum Einsatz; das Ergebnis ist nicht bytegenau
  identisch mit dem Dokument, das der Teilnehmer erhalten hat. Müssen Sie die Originale aufbewahren
  (oder lösen Sie die Gemeinschaft auf und möchten genau das Ausgestellte behalten), wählen Sie den
  Bereich aus; dann werden die Originaldateien mit dem Archiv übertragen.
- **E-Mail- und PDF-Vorlagen** aus der Plattformverwaltung. Das sind Anpassungen der ganzen Instanz,
  keine ZEV-Daten. Die Rechnungs-E-Mail-Vorlage und die Vertragshinweise des einzelnen ZEV werden
  hingegen *übertragen*, und zwar im Bereich ZEV-Einstellungen.
- **Audit-Ereignisse, Importprotokolle und Systemeinstellungen.** Sie gehören zur Instanz.

## Importieren

Bei jedem Import legt openZEV einen neuen ZEV an. **Nur Admins** dürfen einen ZEV aus einem
Archiv importieren.

1. Öffnen Sie **Plattform → Übersicht → ZEVs**.
2. Klicken Sie auf **ZEV importieren**.
3. Wählen Sie das `.zip`-Archiv. openZEV liest das Manifest und zeigt den Inhalt mit der Anzahl
   Einträge pro Bereich.
4. Benennen Sie die neue Gemeinschaft bei Bedarf um.
5. Wählen Sie ab, was Sie nicht übernehmen möchten.
6. Klicken Sie auf **Importieren**.

Der importierende Admin erhält die Verwaltung des neuen ZEV. Der Bereich Teilnehmer bringt auch die
Personen und Organisationen der Gemeinschaft mit (auch jene, die nicht teilnehmen) sowie die Angabe,
wer seit wann Rechnungssteller, Vertretung und Grundeigentümer war. Ein Archiv aus einer älteren
openZEV-Version enthält keinen Rechnungssteller; die Dokumente tragen dann den Namen der
Gemeinschaft, bis einer festgelegt ist.

> **Jeder erfolgreiche Import erstellt eine neue Gemeinschaft.** Sind Sie nicht sicher, ob ein
> Import durchgelaufen ist, prüfen Sie die ZEV-Liste, bevor Sie es erneut versuchen.

### Teilnehmer kommen ohne verknüpftes Konto an

Selbst wenn auf der Instanz bereits ein Konto mit derselben E-Mail-Adresse besteht, werden
importierte Teilnehmer **nicht** damit verknüpft. Würde openZEV nach einer E-Mail-Adresse aus einer
hochgeladenen Datei zuordnen, könnte jede Person, die diese Datei bearbeiten kann, einem bestehenden
Konto Zugriff auf die Daten einer Gemeinschaft verschaffen. Verknüpfen Sie die Konten danach von
Hand — siehe [Teilnehmer verwalten](03-participant-management.md).

### Rechnungsnummern

Die Nummerierung wird oberhalb der höchsten importierten Rechnungsnummer fortgesetzt. Ohne
importierte Rechnungen beginnt sie bei 1.

Importierte Rechnungen behalten ihre Zahlungsreferenzen und Empfangskonten. Gibt es auf der
Zielinstanz für dieses Konto bereits dieselbe Referenz, nennt der Import die betroffene Rechnung und
macht alles rückgängig. Für eine Testkopie auf derselben Instanz wählen Sie **Rechnungen** ab. Damit
wird auch **Rechnungs-PDFs** abgewählt. Prüfen Sie zusätzlich, ob
[Messpunkt-IDs doppelt vorkommen](#messpunkt-ids-sind-auf-der-ganzen-instanz-eindeutig). Um die
ganze Historie zu behalten, importieren Sie in eine separate Instanz.

## Wenn ein Import abgelehnt wird

Ein Validierungsfehler macht den gesamten Import rückgängig. Der Dialog gruppiert die gefundenen
Probleme nach Bereich und Eintrag und erklärt jeden Fehler.

### Überlappende Tarifperioden

Hat ein Tarif für denselben Monat einen Einheitstarif und einen zeitabhängigen Preis, nennt der
Import den Tarif und die überlappenden Monate. Korrigieren Sie die Tarifperioden in der
ursprünglichen Gemeinschaft, sodass die beiden Preise verschiedene Monate abdecken, oder verwenden
Sie für diese Monate zeitabhängige Perioden. Exportieren Sie die Gemeinschaft danach erneut und
importieren Sie das neue Archiv.

### Messpunkt-IDs sind auf der ganzen Instanz eindeutig

Dies ist der häufigste Ablehnungsgrund. Eine Messpunkt-ID bezeichnet einen physischen Zähler und
darf pro Instanz nur einmal vorkommen. Eine Gemeinschaft lässt sich daher nicht neben einer anderen
importieren, die bereits dieselben Zähler enthält:

```
Metering point 'CH-DEMO-CONS-0001' already exists on this instance.
Meter ids are unique instance-wide, so this ZEV cannot be imported
alongside the one that already holds this meter.
```

Der Dialog nennt jeden betroffenen Zähler. Für eine Testkopie wählen Sie **Messpunkte &
Zuweisungen** ab. Um Zähler und Messwerte zu behalten, importieren Sie in eine andere Instanz.

### Formatversionen

Jedes Archiv hält fest, mit welcher Formatversion es geschrieben wurde. Stammt ein Archiv aus einer
neueren openZEV-Version als jener der Zielinstanz, wird es **vollständig abgelehnt** statt nur
teilweise verstanden:

```
Unsupported archive format version 2. This instance reads version(s): 1.
```

Aktualisieren Sie die Zielinstanz und versuchen Sie es erneut.

**Archive ohne Gebäude.** Archive aus der Zeit vor den Gebäuden (Format 5 und älter) lassen sich
problemlos importieren. Ihre Messpunkte werden so zugeordnet, wie openZEV bestehende Gemeinschaften
bei der Einführung der Gebäude zugeordnet hat: Ein ZEV erhält ein Gebäude, ein vZEV ein Gebäude pro
unterschiedlicher Adresse der Teilnehmer. Das ist eine **Vermutung** anhand der Rechnungsadressen;
prüfen Sie nach dem Import die [Gebäude](04-metering-points.md#gebäude). Importieren Sie ohne den
Bereich Messpunkte, erhält die neue Gemeinschaft ein einziges Gebäude.

### Beschädigte oder widersprüchliche Archive

Ein Archiv, das sich nicht lesen lässt — keine echte ZIP-Datei, ein beschädigtes Manifest, eine
unlesbare Messwertdatei —, wird mit einer klaren Meldung abgelehnt, statt mittendrin zu scheitern.
Es wird nichts angelegt, solange nicht alles gültig ist. Der Import prüft zudem, ob jeder Bereich
tatsächlich so viele Einträge enthält, wie das Manifest angibt. Weichen Angabe und Inhalt
voneinander ab, wird das Archiv als widersprüchlich abgelehnt.

### Dateinamen der Messwerte

Im Archiv liegen die Messwerte jedes Zählers in einer Datei, die nach der Messpunkt-ID benannt ist.
Ein kurzes Prüfsummen-Suffix sorgt dafür, dass zwei IDs, die nach der Bereinigung ähnlich aussehen
(z. B. `A/B` und `A_B`), trotzdem getrennte Dateien erhalten.

## Inhalt des Archivs

Das Archiv ist eine gewöhnliche ZIP-Datei. Sie können sie öffnen, um zu prüfen, was Sie übertragen.

```
openzev-export-demo-community-2026-08-04.zip
  manifest.json          Formatversion, Exportzeit, Bereiche, Anzahl Einträge
  zev.json               Einstellungen der Gemeinschaft
  participants.json
  buildings.json         Gebäude der Gemeinschaft
  metering_points.json   mit Zuweisungen und dem Gebäude jedes Zählers
  tariffs.json           Versionen und Tarifperioden
  invoices.json          Rechnungen, Rechnungspositionen und Zahlungen
  bank_transactions.json Bankzahlungen, gemeinsame Salden und Kennungen aufgeschlüsselter Sammelbuchungen
  boundary_config.json   Netzzähler und Einstellungen der internen Zähler für den Netzabgleich
  boundary_readings.csv  Netzmesswerte einschliesslich früherer Versionen
  readings/<meter>.csv   eine Datei pro Zähler (Name mit kurzer Prüfsumme)
  supplementary_sources.json            Energiedatenquellen, falls ausgewählt
  supplementary_readings/<meter>.csv    15-Minuten-Werte, eine Datei pro Zähler mit Verlauf
  invoices/pdf/<invoice>.pdf   eine Datei pro Rechnung mit PDF, falls ausgewählt
  delivered_documents.json     Teilnehmerdokumente, falls ausgewählt
  delivered_documents/<id>.pdf die zugestellten Dateien, eine pro Dokument
```

Die Messwerte verwenden dieselben Spalten, die der [Messdatenimport](05-metering-import.md) liest —
`meter_id`, `timestamp`, `energy_kwh`, `direction` —, ergänzt um `resolution` und `import_source`,
damit beim Export und erneuten Import nichts verloren geht. Eine einzelne CSV-Datei lässt sich daher
auch mit dem normalen Messdatenimport einlesen, wenn Sie nur die Daten eines Zählers benötigen.

## Grösse und Dauer

Archive lassen sich gut komprimieren, weil sich Messwerte stark wiederholen. Als Anhaltspunkt: Eine
Gemeinschaft mit drei Zählern und vier Monaten 15-Minuten-Daten (34’848 Messwerte) ergibt in etwa
einer Sekunde ein Archiv von 180 KB; der Import dauert rund sieben Sekunden.

Ein Archiv kann bis zu 2’000 PDFs und 500 weitere Dateien enthalten. Eine ausgestellte
Rechnung und ihre Kopie in der Dokumentablage zählen einzeln. Für den Upload gelten
50 MiB, nach dem Entpacken standardmässig 500 MiB.

Überschreitet der Export eine Grenze oder dauert er zu lange, wählen Sie entbehrliche
Bereiche ab. **Jeder Import erstellt eine neue Gemeinschaft.** Übertragen Sie alles,
was Sie brauchen, in einem Archiv. Mit einem zweiten Import können Sie keine Dateien
ergänzen. Passt der vollständige Datenbestand nicht in ein Archiv, halten Sie die
ursprüngliche Instanz weiterhin verfügbar.

## Verwandte Themen

- [ZEV-Einrichtung](02-zev-setup.md) — eine Gemeinschaft von Grund auf anlegen
- [Teilnehmer verwalten](03-participant-management.md) — Konten nach einem Import verknüpfen
- [Messdaten importieren](05-metering-import.md) — nur Messwerte laden
- [Plattformverwaltung](14-admin-console.md) — dort befindet sich der Import (Gruppe **Plattform**
  in der Seitenleiste)

## Importhinweise

Gewöhnliche Importhinweise erscheinen in der gewählten Sprache der Oberfläche. Seltenere technische
Einzelheiten finden Sie unter **Technische Details**; sie können auf Englisch erscheinen.
