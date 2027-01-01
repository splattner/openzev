# Messdaten importieren

## Import-Übersicht

- **CSV oder Excel** — Laden Sie die Datei hoch und prüfen Sie Spaltenzuordnung und Vorschau.
  openZEV schreibt Messwerte erst, nachdem Sie bestätigen.
- **SDAT-CH** — Über **Neuer Import** importiert openZEV die ebIX-XML-Datei sofort. Werden
  Daten übersprungen oder tritt ein Fehler auf, öffnet sich das Importprotokoll automatisch.
- **[SDAT-Eingang](#sdat-eingang)** — Prüfen Sie den Status eingegangener Lieferungen oder
  reichen Sie eine Datei zur Prüfung ein. openZEV verarbeitet die Messwerte anschliessend.

![Import-Seite](../screenshots/09-imports.png)

Jeder Import besitzt ein Protokoll im Import-Verlauf. Ein Wechsel der Gemeinschaft oder der Verlust
von Schreibrechten setzt den Assistenten zurück und schliesst Lösch- und Überschreib-Bestätigungen.
Ein bereits laufender Import oder Löschvorgang kann in der ursprünglichen Gemeinschaft abgeschlossen
werden, ohne Dialoge in der neuen zu beeinflussen.

Ein deaktivierter ZEV ist für seine Verwalter schreibgeschützt: Die CSV-Vorschau bleibt verfügbar,
aber CSV-/Excel- und SDAT-CH-Importe werden abgelehnt, bis ein Administrator den ZEV wieder
aktiviert. Administratoren können über **Neuer Import** weiterhin in einen deaktivierten ZEV
importieren. Für Uploads im **SDAT-Eingang** muss der ZEV auch für Administratoren aktiv sein.

## CSV-/Excel-Import

### Beispieldateien

Der Import-Assistent bietet zwei Beispieldateien zum Herunterladen, die zu den Demodaten passen
(`CH-DEMO-CONS-0001`, `CH-DEMO-CONS-0002`, `CH-DEMO-PROD-0001`):

- `standard-readings.csv` — 15-Minuten-Messwerte, ein Wert pro Zeile
  (`meter_id,timestamp,energy_kwh,direction`)
- `daily-15min-profile.csv` — ein Tag pro Zeile mit 96 Viertelstundenwerten; setzen Sie **Erste
  Intervallspalte** nach der Auswahl auf `00:00`

Alte `.xls`-Dateien werden abgelehnt — speichern Sie sie zuerst als `.xlsx` oder CSV. Die maximale
Dateigrösse beträgt 50 MB.

### Einheiten prüfen

- Wählen Sie **kWh pro Intervall**, wenn die Datei die in jedem Intervall bezogene oder
  eingespeiste Energie enthält. Ein Wert von 4 kWh bleibt 4 kWh. Tagessummen müssen in kWh
  vorliegen.
- Wählen Sie **kW (Intervallmittel)** nur, wenn der Datenlieferant bestätigt, dass es sich um
  Mittelwerte handelt. Wählen Sie das tatsächliche Intervall. Ein Mittelwert von 4 kW ergibt zum
  Beispiel 1 kWh in 15 Minuten oder 2 kWh in 30 Minuten. Lücken fügen keine Energie hinzu.
- Enthält die Datei Momentanleistungen oder Zählerstände, fordern Sie einen Export mit
  Intervallwerten an. Die Angabe kW allein belegt keinen Mittelwert.
- Importieren Sie verschiedene Wertespalten und Intervalle getrennt. Jeder Tagesblock muss eine
  einzige Einheit verwenden. In einer Reihe mit Vorzeichen gilt für positive und negative Werte
  dieselbe Einheit.
- Belassen Sie die Einheiten im Export. openZEV prüft benannte Einheitenspalten und in Dateien ohne
  Kopfzeile alleinstehende Einheiten wie `KWH` neben einem OBIS-Code. Fehlende oder
  widersprüchliche Angaben in einer Einheitenspalte blockieren die Datei. Prüfen Sie die erkannte
  Wertespalte. In deutschsprachigen Exporten kann `KW` Kalenderwoche bedeuten. Eine Überschrift wie
  `kWh/15min` erfordert das passende Intervall.
- Verwenden Sie Lastgänge wie `1.29.0` und `2.29.0`. Maximalleistung, Momentanleistung und
  Registercodes wie `1.6.0`, `1.7.0` und `1.8.0` lassen sich nicht als Intervallwerte importieren.

### Dateiformat

Bereiten Sie Ihre Daten als CSV oder Excel vor. Es werden zwei Zeilenlayouts unterstützt (Auswahl
unter **Zeilenformat** im Assistenten):

**Standard — ein Messwert pro Zeile**

Bei kWh pro Intervall können Sie **Intervall** unter **Optionen** auf **Automatisch** belassen. Die
Vorschau prüft die gesamte Datei pro Zähler und Richtung. Vorzeichenbehaftete Messwerte eines
bidirektionalen Zählers bilden eine Reihe. Zeilen dürfen ausser bei der wiederholten Herbststunde
ungeordnet sein.

- Hat eine Reihe Lücken oder nur einen einzelnen Zeitstempel, prüfen Sie die Quelle und wählen **15
  Minuten**, **30 Minuten** oder **1 Stunde**. Fehlende Messwerte bleiben fehlend. Ihre Wahl muss
  dem kürzesten Abstand in jeder Reihe mit zwei oder mehr Zeitstempeln entsprechen. Längere Lücken
  müssen ganze Vielfache dieses Intervalls sein.
- Importieren Sie unterschiedliche Intervalle getrennt. Für Tagessummen nutzen Sie **Tagesprofil**
  mit einem Wert pro Tag und **1 Tag**.
- Manche Portale von Netzbetreibern beschriften jeden Wert mit dem **Ende** seines Intervalls: Ein
  Tag reicht dann von 00:15 bis 00:00 statt von 00:00 bis 23:45. Setzen Sie **Zeitstempel
  stehen für** unter **Optionen** auf **Intervallende** — siehe
  [Umgang mit Zeitstempeln](#umgang-mit-zeitstempeln).

| Spalte | Erforderlich | Format | Beispiel |
| --- | --- | --- | --- |
| `meter_id` | ✓ | Messpunkt-ID als Text | `CH-DEMO-CONS-0001` |
| `timestamp` | ✓ | ISO 8601 oder **Datums-/Zeitformat** unten | `2026-01-15 14:00:00` |
| `energy_kwh` oder `Average [kW]` | ✓ | Eine Wertespalte. Ihre Überschrift muss zur gewählten Einheit passen. `,` wird auch als Dezimaltrennzeichen akzeptiert. | `1.2500` |
| `direction` | ✗ | `in`, `out` oder OBIS-Code (bei leerem Feld vom Zählertyp abgeleitet) | `in` |

**Tagesprofil — ein Tag pro Zeile mit N Intervallwerten:**

| Spalte | Erforderlich | Format | Beispiel |
| --- | --- | --- | --- |
| `meter_id` | ✓ | Messpunkt-ID als Text | `CH-DEMO-CONS-0001` |
| `date` | ✓ | Kalenderdatum (siehe **Datums-/Zeitformat**) | `15.01.2026` |
| `direction` | ✗ | `in`, `out` oder OBIS-Code — gilt für die gesamte Zeile | `1-1:1.29.0*255` |
| `00:00` … `23:45` | ✓ | N dezimale Intervallwerte (Standard: 96 × 15 Min.) | `0.2500` |

Verwenden Sie aufeinanderfolgende Startzeiten, Endzeiten oder Zeitspannen als Uhrzeit-Überschriften.
Zum Beispiel können `00:00 Uhr` und `00:00-00:15` jeweils die erste Viertelstunde bezeichnen. Beginn
und Ende einer Zeitspanne müssen zum Intervall passen. Beschriften Sie eine nachgestellte Summe
(z. B. `Total` oder `Summe`) oder entfernen Sie sie in Dateien ohne Kopfzeile. Zusätzliche
Zahlenwerte ausserhalb der gewählten Intervalle führen zu einem Zeilenfehler.

Leere Intervallzellen werden übersprungen. Eine Tageszeile ganz ohne Werte wird sowohl in der
Vorschau als auch beim Import mit `Row contains no interval values.` abgelehnt. Als Trennzeichen ist
jedes einzelne Zeichen (z. B. `,`, `;`, `|` oder Tabulator) oder `\t` (als Escape für Tabulator)
erlaubt.

### Schritt-für-Schritt-Import

1. **Import-Verlauf öffnen** (Seitenleiste **Messdaten** → Tab **Import-Verlauf**, oder direkt
   `/metering/imports`). Wählen Sie den Ziel-ZEV über den Gemeinschaftsnamen über dem Seitentitel —
   CSV-Vorschau und -Import benötigen ihn (`zev_id`, sonst API-Fehler 400), und es werden nur Zähler
   dieses ZEV importiert; andere Zähler werden als fehlend gemeldet.

2. **Datei hochladen**
   - Wählen Sie **Neuer Import** neben den Filtern oder im leeren Verlauf. Einsicht-Rollen können
     Protokolle lesen, aber keine Importe starten oder löschen.
   - Wählen Sie Ihre CSV- oder Excel-Datei aus — oder mehrere auf einmal (Strg-/Shift-Klick im
     Dateidialog). Jede Datei erhält eine eigene Karte mit einer Schaltfläche **Entfernen**
   - Klicken Sie auf **Weiter: Konfiguration**.

   Alle ausgewählten Dateien werden mit **denselben Einstellungen** (Spaltenzuordnung, Datumsformat,
   Überschreibmodus) importiert; wählen Sie daher Dateien mit identischem Layout. Jede Datei erhält
   einen eigenen Eintrag im Import-Verlauf und ein eigenes Protokoll. Eine erneute Dateiauswahl
   ersetzt die aktuelle Auswahl.

3. **Erkannte Einstellungen prüfen**
   - openZEV liest die erste Datei und füllt die Einstellungen automatisch aus: Trennzeichen,
     Kopfzeile, ein Wert pro Zeile oder ein Tag pro Zeile (mit Intervall und Anzahl Werte),
     Messpunkt-ID-, Datums-/Zeit- und Richtungsspalte sowie das Datumsformat. Ein Hinweis über den
     Einstellungen zeigt, was erkannt wurde.
   - Prüfen Sie alle Einstellungen, die der Assistent nicht erkennen konnte. Bei Tagesprofilen
     wählen Sie das Quellintervall, falls **Intervall** leer ist.
   - Ändern Sie falsche Werte; Ihre Änderungen bleiben beim Vor- und Zurückgehen erhalten. **Erneut
     erkennen** verwirft sie und liest die Datei neu ein.
   - Bei mehreren Dateien stammen die Einstellungen aus der ersten Datei. Importieren Sie
     unterschiedliche Intervalle getrennt. Die Vorschau prüft jede Datei auf widersprüchliche
     Uhrzeit-Überschriften und zusätzliche Intervallspalten.

   **Zuordnung konfigurieren** (nur nötig, wo die Erkennung nicht stimmt)
   - Ordnen Sie die Spalten Ihrer Datei den openZEV-Feldern zu:
     - `Messpunkt-ID-Spalte` → welche Spalte?
     - `Zeitstempel-/Datumsspalte` → welche Spalte?
     - `Wertespalte` oder `Erste Intervallspalte` → welche Spalte?
     - `Richtungsspalte` (optional) → welche Spalte unterscheidet Verbrauch und Einspeisung?
   - Geben Sie für jede Pflichtzuordnung einen Spaltennamen oder Index ein. Einträge, die nur aus
     Leerzeichen bestehen, gelten in der Vorschau als fehlend.
   - Geben Sie **Datums-/Zeitformat** als Python-`strptime`-Muster ein (z. B. `%d.%m.%Y`,
     `%Y-%m-%dT%H:%M:%S%z`), oder lassen Sie das Feld für automatische Erkennung leer. Das Format
     muss das vollständige Kalenderdatum enthalten (Jahr + Monat + Tag); `%d.%m` wird abgelehnt. Der
     Tag des Jahres (`%Y-%j`) wird akzeptiert.
   - Setzen Sie **Zeitstempel ohne Zeitzone sind** auf *Schweizer Zeit (MEZ/MESZ)* (Standard) oder *UTC* —
     siehe [Umgang mit Zeitstempeln](#umgang-mit-zeitstempeln).
   - Setzen Sie bei Tagesprofilen **Intervalle pro Zeile** und **Intervall**. Wählen Sie **15
     Minuten**, **30 Minuten**, **1 Stunde** oder **1 Tag**. Eine Tagessumme gehört in die erste
     Intervallspalte. Setzen Sie **Intervalle pro Zeile** auf **1** oder lassen Sie alle anderen
     Intervallzellen leer. Bei der Schweizer Frühlings-Zeitumstellung benötigt eine Datei mit 23
     Stundenwerten ohne Uhrzeit-Überschriften die explizite Wahl **1 Stunde**.
   - Prüfen Sie den Export und wählen Sie unter **Einheiten der Quelldaten** die Einheit jeder
     Datei. Gilt für alle Dateien dieselbe Einheit, wählen Sie sie bei der ersten Datei und klicken
     Sie auf **Einheit für alle Dateien übernehmen**. Laden Sie eine Vorschau, um unter **Einheiten
     nach Messpunkt und Richtung** Ausnahmen festzulegen. Diese bleiben erhalten, wenn Sie die
     Einheit der Datei ändern. Eine geänderte Spaltenzuordnung löscht sie.

   Native Excel-Datumszellen ignorieren **Datums-/Zeitformat** — sie werden unverändert in der oben
   gewählten Zeitzone gelesen. Das Format gilt nur für Textzellen.

4. **Vorschau (erforderlich für CSV und Excel)**
   - Klicken Sie auf **Vorschau laden**. Konfigurationsänderungen, einschliesslich des Umschaltens
     der Überschreiboption, machen die Vorschau ungültig — laden Sie sie vor dem Import erneut. Auch
     die Auswahl neuer Dateien erfordert eine neue Vorschau. Entfernen Sie eine Datei, bleiben die
     Vorschauen der anderen gültig. Bei mehreren Dateien
     erhält jede einen eigenen Vorschauabschnitt; eine Datei mit Fehlern blockiert den gesamten
     Import, und jeder fehlende Zähler wird einmal aufgeführt.
   - Auf schmalen Bildschirmen scrollen Sie in der Vorschautabelle seitwärts.
     Mit der Tastatur drücken Sie **Tab**, bis die Tabelle den Fokus hat, und nutzen
     dann die Pfeiltasten nach links und rechts.
   - Prüfen Sie bei den Beispielen Quellwert, Intervall und umgerechnete Energie. Die Summen zeigen
     Bezug und Einspeisung in der Datei. Die Änderung zeigt, wie stark jede Summe in openZEV steigt
     oder sinkt, nachdem bestehende Messwerte übersprungen oder ersetzt wurden.
   - Bei Leistungswerten im Tagesprofil ohne Uhrzeit-Überschriften erscheint eine Warnung, wenn die
     Werte nur einen Teil des Tages abdecken. Prüfen Sie das Intervall und die Anzahl Spalten.
     Fahren Sie nur fort, wenn das kürzere Profil beabsichtigt ist.
   - Prüfen Sie **Intervall** für jede Datei gegen den Originalexport. Die automatische Erkennung
     warnt, wenn der zuletzt gespeicherte Messwert ein anderes Intervall verwendet. Ein
     Viertelstundenexport, bei dem drei von vier Messwerten fehlen, wirkt wie stündlich. Ist das
     Intervall falsch, fordern Sie einen vollständigen Export an.
   - Vergleichen Sie bei Standarddateien **Datum/Zeitstempel** aus Ihrer Datei mit **Intervall
     (Schweizer Zeit)**, dem Zeitraum, für den openZEV den Wert speichert.
   - Prüfen Sie **Messpunkt vorhanden** pro Zeile; fehlende IDs werden mit Kopier-/Download-Aktionen
     aufgelistet und blockieren **Import starten**, bis die Zähler existieren.
   - Prüfen Sie **Richtung**. Verbrauchszähler akzeptieren `in`, Produktionszähler `out` und
     bidirektionale Zähler beides. Enthält eine Zeile einen Wert ungleich null in der falschen
     Richtung, lehnt openZEV die ganze Zeile ab. Bei einem Tagesprofil betrifft das alle Intervalle
     des Tages. **Import starten** bleibt für alle ausgewählten Dateien gesperrt.
     Prüfen Sie die Zuordnung der **Richtungsspalte** und den Zählertyp
     und laden Sie dann die Vorschau neu. Zeilen in der falschen Richtung, die nur Nullen enthalten,
     überspringt openZEV.
   - Prüfen Sie **Bestehende Daten**: Die Datenbank enthält diesen Messwert bereits (Standardzeilen)
     oder der Tag enthält bereits Messwerte für diesen Zähler/diese Richtung (Tageszeilen). Ist
     Überschreiben aktiv, zeigt die Vorschau, wie viele bestehende Messwerte übereinstimmen.
     Überschreiben ersetzt geänderte Werte oder Intervalle. Messwerte ersetzen auch gleich hohe
     Schätzwerte. Bei unveränderter Aufteilung bleibt der ursprüngliche Import erhalten.
   - Prüfen Sie **Fehler**: Parse-Fehler und leere Tageszeilen. Werte über 99999999.9999 kWh werden
     abgelehnt: sie können nicht gespeichert werden. Teilweise doppelte Tageszeilen zeigen keinen
     Fehler — vorhandene Slots werden übersprungen und fehlende importiert (Lückenfüllung).

5. **Importoptionen prüfen**
   - **Zeitstempel stehen für** (Standarddateien): siehe
     [Umgang mit Zeitstempeln](#umgang-mit-zeitstempeln).
   - **Bestehende Messwerte überschreiben** für denselben Messpunkt + Zeitstempel + Richtung
     (standardmässig deaktiviert). Ist die Option aktiv, ersetzt ein Re-Import geänderte bestehende
     Messwerte; ist sie deaktiviert, bleiben bestehende Messwerte erhalten und Duplikate werden pro
     Slot übersprungen. Überschreibungen erscheinen als **Hinweis** im Protokoll
     (`Overwrote N existing readings.`), nicht als Fehler.
   - Laden Sie nach Änderung dieser Option die Vorschau neu. Vollständig vorhandene Tageszeilen
     werden standardmässig übersprungen und bei aktiviertem Überschreiben ersetzt. Ungültige Werte
     blockieren den Import in beiden Modi.

6. **Import bestätigen**
   - Vorschauen laufen nach 30 Minuten ab. Wird eine Datei abgelehnt oder ändern sich Messwerte,
     laden Sie die Vorschau neu und prüfen die Summen. Eine abgelehnte Datei ändert keine Messwerte.
   - Bleibt die Antwort aus, behalten Sie die Einstellungen bei und wählen erneut **Import
     starten**. War der Upload erfolgreich, erhalten Sie das ursprüngliche Ergebnis. Bei mehreren
     Dateien bleiben nur die nicht importierten übrig. Sie können die Vorschau abgelehnter Dateien
     neu laden, ohne die ursprüngliche Bestätigung für einen erneuten Versuch zu verlieren.
   - Klicken Sie auf **Import starten** (blockiert, solange die Vorschau fehlt, veraltet ist, Fehler
     enthält oder fehlende Zähler auflistet)
   - Bei aktiviertem Überschreiben nennt eine Bestätigung die Dateien, die Gemeinschaft und die
     passenden Messwerte der Vorschau; klicken Sie auf **Importieren und überschreiben**, um
     fortzufahren
   - Das System schreibt die Daten und zeigt eine Ergebnismeldung. Importe mit Fehlern oder
     Überschreib-Hinweisen öffnen ausserdem das **Importprotokoll**; andere Protokolle lassen sich
     aus der Verlaufstabelle öffnen.

### Ältere stündliche Importe reparieren

Ältere Importe haben stündliche Messwerte eventuell als Viertelstundenwerte gespeichert. Nutzen Sie
nach Prüfung des Originalexports denselben ZEV, dasselbe Zeilenformat, dieselbe Spaltenzuordnung,
Richtung und Zeitzone. Wählen Sie **1 Stunde**, aktivieren Sie **Bestehende Messwerte
überschreiben** und laden Sie die Vorschau neu. Prüfen Sie die passenden Messwerte vor dem
Bestätigen.

Überschreiben korrigiert nur übereinstimmende Zeitstempel. Bei Standarddateien blockiert ein nicht
passender Messwert mit anderem Intervall am selben Schweizer Tag, Zähler und in derselben Richtung
den Import. Eine stündliche Datei kann beispielsweise keinen gespeicherten 00:15-Messwert entfernen.
Prüfen Sie den ursprünglichen Batch und bereinigen Sie diese Messwerte separat.

Beim selben Zähler und in derselben Richtung überschneidet sich ein Stundenwert
ab 10:30 Uhr mit einem ab 10:00 Uhr, auch bei unterschiedlichen Zeilenformaten.

Prüfen Sie vor dem erneuten Abrechnen die gesamte Abrechnungsperiode auf gemischte Intervalle. Der
Import markiert betroffene Rechnungen zur
[Prüfung](09-invoice-management.md#messwertkorrekturen-an-ausgestellten-rechnungen). Ein geänderter
SDAT-Messwert wird zu einer CSV-Korrektur, die künftige SDAT-Importe nicht ersetzen können.

### Importprotokoll

Wählen Sie **Protokoll öffnen** (Augensymbol) in der Verlaufstabelle. Drücken Sie **Escape** zum
Schliessen.

![SDAT-CH-Importprotokoll mit strukturiertem Korrekturergebnis](../screenshots/09b-import-protocol.png)

Das **Importprotokoll** zeigt Summen (**Gesamtzeilen / Importierte Zeilen / Übersprungene
Zeilen**), einen Abschnitt **Hinweise** (z. B. Anzahl Überschreibungen) und eine Tabelle **Gründe
für übersprungene Zeilen** (Zeile, Messpunkt, Grund). Überschreibungen zeigen eine Erfolgsmeldung; nur
echte Fehler zeigen eine Fehlermeldung. Sowohl Fehler als auch Überschreib-Hinweise öffnen das
Protokoll automatisch.

Bei SDAT-CH-Dateien zeigt das Protokoll statt der Zeilensummen eines der folgenden Ergebnisse:

- **Angenommen — abrechenbare Daten importiert**
- **Angenommen — als nicht abrechenbar zurückgehalten** (nur zurückgehaltene Werte gespeichert)
- **Angenommen — keine Änderungen** (gültige Wiederholung)
- **Angenommen — Korrekturen angewendet** (nur Überschreibungen, keine neuen Zeilen)
- **Abgewiesen — nichts geschrieben**

Eine Beobachtungsbilanz zählt neue, überschriebene, zurückgehaltene, hochgestufte, doppelte,
veraltete, ausgeschlossene und abgelehnte Beobachtungen — hochgestufte Werte sind eine Teilmenge der
neuen/überschriebenen Zeilen, keine zusätzliche Energie. Jeder Befund trägt seine stabile Ursache
sowie Quellzähler, Block/Dokument, Lieferung und Position, und die Lieferidentität (Liefer-ID,
Erstellungszeit, Sender/Empfänger) wird zur Nachvollziehbarkeit angezeigt.

Duplikatbehandlung: Derselbe Messpunkt + Zeitstempel + Richtung wird einmal gespeichert. Vollständig
vorhandene Tageszeilen zeigen einen nicht blockierenden Vorschauhinweis, sodass eine Datei mit
bestehenden und neuen Tagen gemeinsam importiert werden kann. Ein Re-Import ohne Überschreiben
überspringt vorhandene Slots und importiert fehlende; vollständig doppelte Zeilen werden mit dem
Fehler `Duplicate reading` übersprungen.

## SDAT-Eingang

Unter **Messdaten → Import-Verlauf → SDAT-Eingang** sehen Sie die Lieferungen der gewählten
Gemeinschaft. Der Eingang erscheint, sobald Belege vorliegen oder ein Übermittlungsweg für
den Upload verfügbar ist. Mit Einsichtsrechten können Sie den Status prüfen. Verwalter und
Administratoren können über einen eingerichteten Übermittlungsweg Dateien für aktive
Gemeinschaften einreichen.

1. Wählen Sie **Absender und SDAT-Profil** sowie den ersten und letzten Tag der Lieferung.
   Beide Tage zählen mit. Wurde bei einer verspäteten Einreichung ein früherer Empfang
   nachgewiesen, geben Sie die **Belegreferenz** des Betreibers ein.
2. Wählen Sie eine XML-Datei, die nur Daten dieser Gemeinschaft enthält (höchstens 500 MB
   unkomprimiert, bei gzip zusätzlich höchstens 50 MB komprimiert). Klicken Sie auf
   **Zur Prüfung hochladen**.
3. Wählen Sie nach einer Unterbrechung dieselbe Datei und **Hochladen fortsetzen**. Sind alle
   Daten angekommen, wählen Sie **Zur Prüfung einreichen**. Prüfen Sie die Kurzreferenz,
   bevor Sie **Übermittlung abbrechen** bestätigen. Der Abbruch löscht die hochgeladenen Daten
   und Zuordnungen dieser Übermittlung. Falls angeboten, wählen Sie nach fehlgeschlagener
   Prüfung **Prüfung wiederholen**, bei einem Importfehler **Verarbeitung wiederholen**.
4. Müssen Sie eine Messpunktzuordnung bestätigen, prüfen Sie zuerst Quelle und Richtung.
   Wählen Sie einen bestehenden Messpunkt der Gemeinschaft und klicken Sie auf **Zuordnung
   prüfen**. Vergleichen Sie beide vollständigen Kennungen und wählen Sie **Zuordnung bestätigen**.
   Die Zuordnung gilt nur für diese Lieferung.

Mit **Status aktualisieren** suchen Sie nach neuen Lieferungen. Nach dem Import aktualisiert
openZEV den Import-Verlauf. **Protokoll öffnen** zeigt bei **Verarbeitet** das Ergebnis und
bei **Abgewiesen — nichts geschrieben** den Grund für die Ablehnung. Die LEG-Abrechnung
erfolgt separat.

- **Wartet auf Freigabe** — Die Freigabe der Gemeinschaft für diesen Übermittlungsweg fehlt oder
  ist abgelaufen. Ist der Übermittlungsweg aktiv, versucht openZEV die Verarbeitung innerhalb
  einer Stunde nach Erneuerung der Freigabe erneut. Ist der Übermittlungsweg selbst abgelaufen
  oder widerrufen worden, bitten Sie den Betreiber um eine neue Lieferung der fehlenden Messwerte.
- **Angehalten** — Darf die Person, die die Datei hochgeladen hat, die Gemeinschaft nicht mehr
  verwalten, wählen Sie **Übermittlung abbrechen** und laden Sie die Datei erneut hoch. Hat sich
  seit dem Empfang eine Messpunkt-ID oder Richtung geändert, prüfen Sie die Messpunkte und wählen
  Sie **Verarbeitung wiederholen**. Der Eingang fragt dann nach allen nicht gefundenen Messpunkten.
- Ist der Eingang voll, schliessen Sie offene Übermittlungen ab oder brechen Sie sie ab. Pro
  Gemeinschaft sind gleichzeitig vier unvollständige Uploads und 1 GB gespeicherte Dateien möglich.
- Enthält die Lieferung mehr als 100 MB Messwerte für diese Gemeinschaft, ist sie zu gross.
  Das entspricht etwa einem Monat mit Viertelstundenwerten für 370 Messpunkte. Bitten Sie den
  Absender, die Lieferung auf kürzere Zeiträume aufzuteilen.
- Verwenden Sie für Dateien mit Austauschmesspunkten **Neuer Import**.

openZEV löscht die Originaldatei nach vollständigem Import, andernfalls nach 30 Tagen.
Liegt dann kein Ergebnis vor, können Sie die Datei erneut hochladen.

## SDAT-CH-Format

Über **Neuer Import** importiert openZEV **E66-`ValidatedMeteredData`-Dateien für die
ZEV-/vZEV-Abrechnung** sofort. Laden Sie validierte Wirkenergiedaten von Kunden oder Produzenten
als XML (`.xml`) oder gzip-komprimiertes XML (`.xml.gz`, `.gz`) hoch. Der [SDAT-Eingang](#sdat-eingang)
nimmt Lieferungen separat entgegen. Marktquittungen und LEG-Abrechnung sind nicht Teil des
Importassistenten.

1. Öffnen Sie **Messdaten → Import-Verlauf** und klicken Sie auf **Neuer Import**
2. Wählen Sie das Format **SDAT-CH (ebIX XML)**
3. Laden Sie Ihre SDAT-CH-Datei oder mehrere gleichzeitig hoch (ein Import pro Datei)
4. openZEV liest die Messpunkt-IDs, UTC-Zeitstempel (mit `Z` am Ende) und Werte (kWh)
5. Es gibt keine Vorschau: Der Import läuft sofort, und das Importprotokoll öffnet sich automatisch,
   falls Zeilen übersprungen wurden oder fehlgeschlagen sind. Mehrere Dateien werden nacheinander
   importiert; schlagen einzelne fehl, bleiben die übrigen importiert und nur die fehlgeschlagenen
   Dateien bleiben für einen erneuten Versuch ausgewählt.

### Unterstütztes Profil

openZEV erkennt beide E66-Ausgaben. Die
[VSE-Austauschdaten](https://www.strom.ch/de/media/13631/download) sind 24. März 2026 bis 12. April
2027 für **SDAT-CH 2025 (1p6)** und ab 13. April 2027 für **SDAT-CH 2026 (2p0)**. Sie können nach
der Umstellung weiterhin historische Messwerte und Korrekturen in beiden Formaten importieren.

| Aspekt | Über **Neuer Import** unterstützt | Von **Neuer Import** ausgeschlossen |
| --- | --- | --- |
| Nachricht | E66 Original (`9`) oder Ersatz (`5`) | Stornierungen (`1`), E31-Aggregate, Quittungen, Fehlermeldungen, andere Root-Elemente |
| Sender und Sektor | MDR, ASP oder DEC mit Stromdaten (`23`) | Andere Senderrollen oder Sektoren |
| Geschäftsvorfall | `E88` Abrechnung, `C38` Information | `C40` Gemeinschaftsverwaltung, Abfragen, Wechsel, Stammdaten |
| Produkt / Einheit | Wirkenergie (`8716867000030`) in kWh | Blindenergie, LEG-Produkte, andere Einheiten |
| Richtung | Kunden-/Produzentenverbrauch (`IN`) und -produktion (`OUT`) | Netzkuppel-(Austausch-)Punkte |
| Auflösung | 15-Minuten-Intervalle | Stündliche und andere Auflösungen |
| Qualität | Unmarkierte und geschätzte (`56`) E88-Werte sind abrechenbar | Vorläufige (`21`) und alle C38-Werte werden zurückgehalten |
| Transport | Manueller Datei-Upload (XML, gzip) | Automatisierter Austausch, ACK-/Fehlermeldungen |

Beide Ausgaben verlangen eine Dokument-ID von 1 bis 35 Zeichen für die Lieferung und jeden Block.
Dateien mit einer Dokumenttyp-Deklaration (`DOCTYPE`) werden abgelehnt. Meldet das Protokoll eine
ungültige ID, einen ungültigen Sender oder Sektor, bitten Sie den Netzbetreiber um einen
korrigierten Export.

Nicht unterstützte Nachrichtentypen, Gründe, Produkte und Einheiten führen zur Ablehnung der Datei;
Blindenergie-, LEG- und Austauschblöcke werden als bewusste Auslassungen protokolliert.
Automatisierter Austausch, Quittungen und andere Marktrollen werden vom manuellen Import nicht
unterstützt.

Echte VNB-Produktivdatei-Varianten und das volle 50-MB-Austauschvolumen wurden im Produktivbetrieb
noch nicht erprobt.

### Vollständige Intervalle und atomare Ablehnung

Jeder Abrechnungsblock muss **jede Position seines deklarierten Intervalls** enthalten und in die
`ReportPeriod` der Lieferung passen. Seine IN/OUT-Richtung muss zum konfigurierten Zählertyp passen;
bidirektionale Punkte akzeptieren beides. Eine Datei mit einem Fehler (unbekannter oder mehrdeutiger
Zähler, inkompatible Einheit, fehlende Position oder Position ausserhalb des Bereichs,
widersprüchliche Werte, unbekanntes Produkt) wird **als Ganzes** abgelehnt: Es werden keine
Beobachtungen geschrieben, bestehende Daten bleiben unverändert, und das Protokoll nennt die Ursache
samt betroffenem Zähler, Block und Position. Blindenergie-, LEG- und Austauschblöcke werden
absichtlich übersprungen und als Hinweise statt Fehler gemeldet. Einzelne Dateien eines
Mehrfach-Uploads behalten unabhängige Ergebnisse.

### Korrekturen

Ein blosser Wechsel der Schemaversion hat keine Auswirkung auf bestehende Messwerte.

Eine Ersatzlieferung (`Status 5`) mit neuerem `Creation` überschreibt die genannten abrechenbaren
Werte; eine identische Wiederholung ist idempotent und ändert nichts, während ein abweichender Wert
bei gleichem `Creation` zur Ablehnung der Datei führt; das Protokoll nennt beide
Dokumentidentitäten. Bei Überschneidungen mit CSV-/manuellen Messwerten wird die Datei abgelehnt,
und die bestehenden Daten bleiben erhalten. Korrekturen in bereits abgerechneten Perioden markieren
diese Rechnungen zur Prüfung, statt sie zu ändern — siehe
[Rechnungsverwaltung](09-invoice-management.md#messwertkorrekturen-an-ausgestellten-rechnungen).

Stornierungslieferungen (`Status 1`) werden mit einem Stornierungsfehler im Importprotokoll
abgelehnt, ohne Messwerte oder Rechnungen zu ändern oder die Abrechnung zu blockieren. Für
korrigierte Messwerte fordern Sie eine Ersatzlieferung (`Status 5`) bei Ihrem Netzbetreiber an.

Bei **Neuer Import** öffnet sich das SDAT-CH-Ergebnisprotokoll auch bei Dateien mit
ausschliesslich zurückgehaltenen Werten und unveränderten Wiederholungen. Seine Zähler unterscheiden abrechenbare Schreibvorgänge,
zurückgehaltene Werte und absichtliche Auslassungen. Ein Mehrfach-Upload öffnet ein Protokoll; die
übrigen Dateien bleiben im Verlauf verfügbar.

### Protokollierte Messwertänderungen

Öffnen Sie das **Protokoll** eines Imports und wechseln Sie zu **Messwertänderungen**. Der Verlauf
zeigt Zähler, Zeitstempel, Richtung, Energiewerte und das Quelldokument, sofern verfügbar.
Auflösungskorrekturen zeigen altes und neues Intervall, sofern protokolliert. Eine Hochstufung
bedeutet, dass ein zurückgehaltener Messwert abrechenbar wurde.

Seiten zeigen bis zu 50 Ereignisse und die gespeicherte Gesamtanzahl. Eine Unvollständigkeitswarnung
bedeutet, dass zusätzliche Ereignisse nicht gespeichert wurden; ihre Zahl ist unbekannt und Blättern
kann sie nicht wiederherstellen. Leere historische Logs beweisen nicht, dass es keine Änderungen
gab; bestätigte unveränderte Importe und reine Metadaten-Verläufe werden separat gekennzeichnet.

Schlägt das Laden fehl, nutzen Sie **Erneut versuchen**. Zuvor geladener Verlauf bleibt nach einem
vorübergehenden Aktualisierungsfehler sichtbar, wird aber ausgeblendet, wenn der Import gelöscht
oder der Zugriff verweigert wird. Die Ansicht steht Admins, Verwaltern und Einsicht-Rollen zur
Verfügung.

### Zurückgehaltene (nicht abrechenbare) Werte

Werte aus reinen Informationslieferungen (`C38`) und vorläufige Werte (Bedingung `21`) werden **in
Quarantäne zurückgehalten** und von Abrechnung, Diagrammen und Rechnungen ausgeschlossen. Eine Datei
mit ausschliesslich zurückgehaltenen Werten gilt weiterhin als erfolgreicher Import (`held`, kein
Fehler). Eine validierte Lieferung kann abrechenbare Daten für einen zurückgehaltenen Slot
schreiben, wenn sie neu genug ist, und entfernt dabei den zurückgehaltenen Vorgänger. Eine neuere
zurückgehaltene Beobachtung kann bestehen bleiben.

Sie können die zurückgehaltenen Werte selbst einsehen:

- **Im Importprotokoll.** **Verbleibende zurückgehaltene Werte** listet aktuelle Zeilen dieses
  Imports auf. Seine Zähler beschreiben den ursprünglichen Import; spätere Lieferungen können
  zurückgehaltene Zeilen ersetzen oder hochstufen, sodass weniger Zeilen — oder keine — übrig
  bleiben. Auch der daneben angezeigte anerkannte Messwert ist der aktuelle, nicht jener zum
  Importzeitpunkt.
- **In der Rohdatentabelle.** Öffnen Sie **Messdaten → Diagramme**, wählen Sie Zähler und Periode
  und nutzen Sie **Zurückgehaltene Werte** unter der Rohdatentabelle — siehe
  [Messwertqualität und zurückgehaltene Werte](06-metering-analysis.md#messwertqualität).

Zurückgehaltene Werte erscheinen nie in anerkannten Verbrauchs-, Einspeise- oder Abrechnungssummen,
und ein zurückgehaltener Wert ersetzt keinen anerkannten Messwert für dasselbe Intervall.
Zurückgehaltene Werte lassen sich nicht in der Oberfläche verwalten: Für eine Korrektur braucht es
eine validierte Ersatzlieferung Ihres Netzbetreibers. Die Liste ist schreibgeschützt und steht
Admins, Verwaltern und Einsicht-Rollen zur Verfügung; Teilnehmer sehen sie nicht.

Bei **Neuer Import** dürfen XML- und gzip-Dateien höchstens 50 MB gross sein. Nach dem Entpacken
gilt eine Obergrenze von 100 MB. Für den [SDAT-Eingang](#sdat-eingang) gelten eigene Grenzen.

## Vollständige Messwerte für Angebot und Nachfrage

Prüfen Sie unter **Datenqualität** auch die nicht zugeordneten Messpunkte.
Erfassen Sie bei Anschluss oder Ausbau den Beleg des Betreibers sowie
Beginn und Ende mit UTC-Versatz. Jede angebrochene Viertelstunde zählt.
Die Zuordnung bleibt unverändert. Bei bidirektionalen Zählern sind Bezug
und Einspeisung auch mit dem Wert null erforderlich.

Fordern Sie zuerst eine Nachlieferung an. Laden Sie bei dauerhaften Lücken
die fehlenden Intervalle herunter. Wählen Sie bei zu vielen Zeilen einen
kürzeren Zeitraum. Füllen Sie alle leeren Felder mit den
vereinbarten kWh und importieren Sie die Standard-CSV mit dem Verweis auf
die Genehmigung. Die Zeiten bezeichnen den Beginn der Viertelstunde.
Leere, zurückgehaltene oder bereits belegte Werte blockieren die Datei.
Ziehen Sie den Import vor dem Ersatz zurück. Ohne Einigung rechnen Sie
manuell ab. Rechnungen weisen auf Schätzwerte hin.

Enthält der Herbsttag nur 96 Werte, vergleichen Sie die Summe mit dem
Zählerstand. Lassen Sie **Eine Stunde fehlt** ausgewählt. Nur wenn die Quelle
beide Stunden addiert hat, wählen Sie **Beide Stunden addiert** und laden die
Vorschau erneut. openZEV verteilt die vier Summen gleichmässig auf beide
Stunden und markiert alle acht Werte als geschätzt. Die kWh bleiben gleich,
die Preise können sich ändern. Überschreiben Sie zur Korrektur beide
Stunden zusammen. Ein Rückzug entfernt den ganzen Import.

## Umgang mit Zeitstempeln

openZEV speichert jeden Messwert als exakten Zeitpunkt und führt alle Kalenderarbeiten — Tage,
Abrechnungsperioden, Tarifstunden, Diagramme — in **Schweizer Zeit** aus. Beim Import zählt, wie ein
Zeitstempel in Ihrer Datei gelesen wird:

- Ein Zeitstempel **mit** Zeitzone (`2026-01-15T14:00:00+01:00`, wie in SDAT-CH-Dateien, oder `…Z`
  für UTC) wird exakt wie angegeben gelesen.
- Ein Zeitstempel **ohne** Zeitzone (`2026-01-15 14:00:00`) wird in der unter **Zeitstempel ohne
  Zeitzone sind** gewählten Zeitzone gelesen: standardmässig *Schweizer Zeit (MEZ/MESZ)*, was
  Schweizer Zähler- und VNB-Exporte verwenden. Wählen Sie *UTC* nur für Quellen, die wirklich UTC
  ohne Angabe exportieren.
- Eine Tagesprofilzeile deckt ihren Schweizer Kalendertag ab: Das erste Intervall beginnt um 00:00
  Schweizer Zeit.

**Beginn oder Ende des Intervalls.** openZEV speichert jeden Messwert mit dem Beginn seines
Intervalls. Verwendet eine Standarddatei das Ende, wählen Sie unter **Zeitstempel stehen für** die
Option **Intervallende**. Bei Viertelstundenwerten gilt der Wert bei `01.02.2026 00:00` für 23:45–00:00 am 31. Januar und
gehört damit zur Januar-Abrechnung. `31.01.2026 24:00` bedeutet dasselbe. Eine falsche Wahl
verschiebt jeden Wert um ein Intervall. Das Importprotokoll hält die Wahl fest.

Um frühere Importe zu korrigieren, [löschen Sie zuerst alle betroffenen
Importe](#importe-löschen) und importieren die Dateien danach erneut. Ein Import, der Messwerte
überschrieben hat, lässt sich nicht löschen.
Beim Überschreiben müssen Zähler, Zeitstempel und Richtung übereinstimmen. Nach einer
Korrektur können an Lücken, bei Richtungswechseln und an Periodengrenzen alte Messwerte
bleiben, auch nach dem Import des Folgezeitraums. Vergleichen Sie vor der Abrechnung
beide Richtungen und die angrenzenden Zeiträume mit der Quelle und klären Sie Abweichungen.

Die **Sommer-/Winterzeit** wird für Schweizer-Zeit-Dateien korrekt behandelt:

- Am letzten Sonntag im **Oktober** tritt 02:00–02:59 zweimal auf. Listet eine Datei diese Stunde
  für einen Zähler zweimal, wird das erste Auftreten als Sommerzeit und das zweite als Winterzeit
  gelesen — beide werden importiert.
  Ist die Stunde in einer Standarddatei mit Viertelstundenwerten nur einmal aufgeführt,
  prüfen Sie den Zählerstand vor der Wahl zwischen **Eine Stunde fehlt** und
  **Beide Stunden addiert**. Allein wegen dieser Lücke brauchen Sie das Intervall
  nicht manuell zu wählen.
- Am letzten Sonntag im **März** existiert 02:00–02:59 nicht. Zeilen zu diesen Zeiten mit Energie 0
  werden mit einer Warnung im Importprotokoll übersprungen; eine Zeile mit Energie wird als Fehler
  gemeldet.
- Eine Tagesprofilzeile hat am März-Tag 92 Viertelstunden, an normalen Tagen 96 und am Oktober-Tag 100.
  Am März-Tag darf eine 96-Spalten-Zeile die fehlende Stunde 02:00 leer (oder 0) lassen oder die
  letzten vier Spalten leer lassen. Bei Halbstundenwerten sind es entsprechend 46, 48 oder 50
  Intervalle. Ein vollständiger Oktober-Tag benötigt 100 Viertelstunden-, 50 Halbstunden- oder
  25 Stundenspalten in chronologischer Reihenfolge, einschliesslich beider 02:00-Stunden. Lassen Sie
  für jeden fehlenden Messwert eine leere Zelle. Eine Tagessumme wie `Summe` kann kein fehlendes
  Intervall ersetzen.
- Besitzt die Oktober-Zeile geordnete Uhrzeit-Überschriften wie `02:00 CEST` gefolgt von `02:00 CET`
  in einer Stundendatei, können Sie die normale Einstellung für **Intervalle pro Zeile**
  beibehalten. Bei Dateien ohne Uhrzeit-Überschriften prüfen Sie, ob die Oktober-Zeile alle
  Intervalle enthält, und importieren Sie sie separat mit **Intervalle pro Zeile** auf 100, 50
  oder 25. Behalten Sie eine deklarierte Summenspalte in ihrem eigenen Feld, auch wenn ihr Wert leer ist.

Das Importprotokoll zeigt, welche Zeitzone jeder CSV-Import verwendet hat. Prüfen Sie unter
**Messwertänderungen** bei **Einheiten der Quelldaten** die gewählte Messgrösse und das Intervall.
Bei mehreren Reihen klappen Sie den Eintrag auf.

Das Feld **Datums-/Zeitformat** ist ein Python-`strptime`-Muster für das Einlesen von
Text-Zeitstempeln; leer bedeutet automatische Erkennung (zuerst ISO, dann europäischer Fallback mit
Tag zuerst wie `07.01.2026`). Das Muster muss das vollständige Datum enthalten — `%d.%m.%Y`,
`%Y-%m-%dT%H:%M:%S%z`, `%Y-%j` —, während `%d.%m` oder `%H:%M` abgelehnt werden.

Wählen Sie die Zeitzone pro Datei passend zum Inhalt: Eine als Schweizer Zeit importierte UTC-Datei
landet ein oder zwei Stunden zu früh, eine als UTC importierte Schweizer-Zeit-Datei ein oder zwei
Stunden zu spät.

### Importe von vor Oktober 2026

Ältere Versionen lasen Zeitstempel ohne Zeitzone als UTC. Lagen Ihre Dateien in Schweizer Zeit,
sitzen diese Messwerte eine Stunde (Winter) oder zwei Stunden (Sommer) zu spät: Die ersten Stunden
eines Monats erscheinen am letzten Tag des Vormonats, und Tarifstunden sowie Periodengrenzen sind um
denselben Betrag verschoben. Das Protokoll eines solchen Imports zeigt *UTC (Import vor Oktober 2026)*.

Ihr Serverbetreiber kann diese Importe mit einem Management-Befehl auf die richtige Zeit
verschieben. Er listet die betroffenen Importe auf, zeigt unverbindlich, was sich ändern würde, und
wendet Änderungen erst auf Anfrage an:

```bash
python manage.py reanchor_readings --list
python manage.py reanchor_readings --batch <batch-id> --batch <batch-id>
python manage.py reanchor_readings --batch <batch-id> --batch <batch-id> --apply
```

Wählen Sie alle Monate eines Zählers zusammen — die ersten Stunden eines Monats verschieben sich auf
die letzten Stunden des Vormonats. Jeder Import kann nur einmal verschoben werden. Decken bereits
freigegebene, versandte oder bezahlte Rechnungen die verschobenen Messwerte ab, verlangt der Befehl
`--allow-invoiced`; diese Rechnungen selbst ändern sich nie. Generieren Sie Entwurfsrechnungen
danach neu.

## Häufige Importszenarien

### Szenario 1: Stündliche Solar- und Verbrauchsdaten

**Datei:** `readings_2026-01.csv`

```
meter_id,timestamp,energy_kwh
CH12345-solar,2026-01-15 00:00:00,0.000
CH12345-solar,2026-01-15 01:00:00,0.000
CH12345-solar,2026-01-15 12:00:00,2.150
CH12346-load,2026-01-15 00:00:00,0.750
CH12346-load,2026-01-15 01:00:00,0.630
```

1. Datei hochladen
2. Spalten zuordnen (meter_id, timestamp, energy_kwh)
3. **kWh pro Intervall** wählen. **1 Stunde** wählen, weil die Solarmesswerte eine Lücke haben.
   Zeitstempelformat und Vorschau prüfen (2 Zähler, eine Zeile pro Messwert).
4. Importieren

### Szenario 2: SDAT-CH-Export des Netzbetreibers

Der Netzbetreiber liefert die Datei `20260315_metering.xml` (oder `.xml.gz`)

1. Auf **Neuer Import** klicken und **SDAT-CH (ebIX XML)** wählen (zuerst den Ziel-ZEV auswählen)
2. openZEV liest die Metadaten automatisch aus
3. Der Import läuft ohne Vorschau; Protokoll auf übersprungene Zeilen prüfen

## Umgang mit Importfehlern

### «Metering point not found»

Die CSV-Datei verweist auf eine Messpunkt-ID, die im ausgewählten ZEV nicht existiert. Lösungen:
1. Schreibweise der Messpunkt-ID in der CSV prüfen
2. Fehlende Messpunkte unter **Messpunkte** anlegen — das Vorschaubanner bietet
   Kopieren/Herunterladen der fehlenden IDs und einen direkten Link dorthin
3. Import erneut ausführen (zuerst Vorschau — **Import starten** bleibt blockiert, solange Zähler
   fehlen)

### «Duplicate reading for metering_point + timestamp + direction»

Der Messwert existiert bereits. Ohne Überschreiben werden vollständig doppelte Zeilen übersprungen;
teilweise doppelte Tageszeilen füllen die fehlenden Slots auf. Bei aktiviertem **Bestehende
Messwerte überschreiben** werden passende Messwerte mit abweichenden Werten aktualisiert, und das
Protokoll vermerkt `Overwrote N existing readings.`

**Zwei Dateien für denselben Zähler, einmal Verbrauch und einmal Einspeisung?** Netzbetreiber
liefern einen Profilexport oft als eine Datei pro OBIS-Code — Netzbezug als `1.29.0`, Einspeisung
als `2.29.0` — mit derselben Messpunkt-ID und positiven Werten in beiden. Werden sie ohne **Richtungsspalte**
importiert, sieht die zweite Datei wie ein Duplikat der ersten aus und jede Zeile wird übersprungen.

Ordnen Sie bei einem bidirektionalen Zähler die OBIS-Spalte als **Richtungsspalte** zu (in diesen
Exporten ist es die zweite Spalte, Index `1`). Prüfen Sie, dass die Vorschau für eine Datei
Verbrauch und für die andere Einspeisung zeigt.

Verwenden Sie **Bestehende Messwerte überschreiben** **nicht**, um die zweite Datei durchzuzwingen:
Es ersetzt die Messwerte der ersten Datei durch jene der zweiten unter der Richtung der ersten Datei
und zerstört damit stillschweigend die bereits importierten Daten.

### «Row contains no interval values.»

Eine Tagesprofilzeile enthielt gar keine Intervallwerte. Füllen Sie mindestens einen Slot aus —
Vorschau und Import lehnen die leere Zeile beide ab.

### «Date is out of range for a daily profile»

Der Tag der Zeile oder eine ihrer Intervallzeiten liegt ausserhalb des unterstützten
Zeitstempelbereichs. Die ganze Datei wird abgelehnt. Korrigieren Sie das Datum in der Quelldatei und
laden Sie vor dem erneuten Import eine neue Vorschau.

### «Invalid numeric value»

Ein Wert wie `N/A` blockiert die ganze Datei. Prüfen Sie die in der Vorschau angezeigte Zeile und
korrigieren Sie den Messwert anhand des Quellexports. Geben Sie null nur ein, wenn tatsächlich null
gemessen wurde. Lassen Sie im Tagesprofil die Zelle eines fehlenden Messwerts leer und behalten Sie
mindestens einen Messwert in der Zeile. Laden Sie eine neue Vorschau und prüfen Sie die Summen,
bevor Sie bestätigen.

## Erneut importieren (Korrekturen & Updates)

Wenn Sie Fehler in importierten Daten finden:

1. Korrigierte CSV vorbereiten
2. **Messdaten → Import-Verlauf** öffnen
3. **Bestehende Messwerte überschreiben** nur aktivieren, um passende Messwerte zu ersetzen
   (gleicher Messpunkt + Zeitstempel + Richtung). Deaktiviert (Standard, sicher): neue Messwerte
   werden hinzugefügt, bestehende behalten, Duplikate pro Slot übersprungen.
4. Hochladen und Vorschau prüfen
5. Bestätigen

> **Empfehlung:** Lassen Sie Überschreiben ausgeschaltet, ausser Sie wollen gezielt den Verlauf
> ändern. Um fehlerhafte Importe vollständig zu entfernen, löschen Sie das Importprotokoll (einzeln
> oder per Perioden-Sammellöschung) — die Periodenlöschung nutzt die **Schweizer Kalendertage**, an
> denen die Importe erstellt wurden, dieselben Tage, die der Verlauf anzeigt.

## Importe löschen

Wählen Sie in einer Zeile **Import löschen**, um das Protokoll und alle noch mit dem Batch
verknüpften Messwerte zu entfernen, einschliesslich zurückgehaltener SDAT-CH-Werte. Eine
Sammellöschung entfernt dieselben Daten für jeden gewählten Import. Beide aktualisieren die
Messdaten und markieren betroffene Rechnungen zur
[Prüfung](09-invoice-management.md#messwertkorrekturen-an-ausgestellten-rechnungen).

**Importe, die abrechenbare oder zurückgehaltene Werte ersetzt haben, können nicht gelöscht
werden.** openZEV kann die vorherigen Werte nicht wiederherstellen. Das Protokoll erklärt, warum die
Löschaktion nicht verfügbar ist. Um die Messwerte zu korrigieren, importieren Sie korrigierte Werte
mit aktiviertem Überschreiben oder fordern Sie eine neuere SDAT-CH-Korrektur beim Anbieter an.

- Ein geschützter Import blockiert die gesamte Sammellöschung. Der Dialog listet bis zu fünf
  blockierende Dateien mit Erstellungszeit und zählt den Rest. Wählen Sie einen Zeitraum, der alle
  geschützten Importe ausschliesst. Tabellenfilter schränken den Löschbereich nicht ein.
- Vorschau und Löschung nutzen beide das Erstellungsdatum des Imports in Schweizer Zeit,
  einschliesslich des ersten und letzten gewählten Tages.
- Verwalter können keine Importe aus einer deaktivierten Gemeinschaft löschen.

## Datenqualitätsprüfungen

Prüfen Sie nach dem Import unter **Messdaten → Datenqualität** (`/metering/quality`):
- Abdeckung pro Messpunkt
- Fehlende Messwerte
- Lücken im Vergleich zu Zuweisungs-/Mitgliedschaftszeiträumen
- Nicht zugewiesene Messwerte / Warnungen zu überlappenden Zuweisungen

Details finden Sie unter [Messdatenanalyse](06-metering-analysis.md).

## Beispieldaten generieren (CLI)

Verwenden Sie den folgenden Management-Befehl, um Beispielmesswerte mit täglichen Verbrauchsmustern
zu erzeugen.

### Verwendung

```bash
python manage.py generate_metering_data <meter_id> <type> --start <date> --days <n> [--interval <interval>]
```

| Argument | Erforderlich | Beschreibung |
| --- | --- | --- |
| `meter_id` | ✓ | Messpunkt-ID (z. B. `CH1234567890120000000006666665030`) oder Messpunkt-UUID |
| `type` | ✓ | `consumption`, `production` oder `bidirectional` |
| `--start` | ✓ | Startdatum im Format `YYYY-MM-DD` |
| `--days` | ✓ | Anzahl der zu erzeugenden Tage |
| `--interval` | | `15min` (Standard) oder `hourly` |
| `--peak-kwh` | | Automatisch skalierte Spitze in kWh pro Intervall überschreiben |
| `--net-metering` | | Netzanschlusszähler simulieren: Die Produktion wird mit dem Verbrauch verrechnet. Für `bidirectional` automatisch aktiviert |
| `--dry-run` | | Statistiken ohne Schreiben in die Datenbank anzeigen |

### Beispiele

```bash
# 30 Tage Verbrauch in 15-Minuten-Intervallen
python manage.py generate_metering_data CH1234567890120000000006666665030 consumption \
    --start 2026-01-01 --days 30 --interval 15min

# 90 Tage Solarproduktion in Stundenintervallen
python manage.py generate_metering_data CH9876543210987000000000044440859 production \
    --start 2026-01-01 --days 90 --interval hourly

# 60 Tage bidirektionale Daten (Überschussmessung automatisch aktiv)
python manage.py generate_metering_data CH1234567890120000000006666665030 bidirectional \
    --start 2026-01-01 --days 60

# Verbrauchszähler hinter einer Solaranlage (Netzanschlusszähler)
python manage.py generate_metering_data CH1234567890120000000006666665030 consumption \
    --start 2026-01-01 --days 30 --net-metering

# Vorschau ohne Schreiben
python manage.py generate_metering_data CH1234567890120000000006666665030 consumption \
    --start 2026-01-01 --days 7 --dry-run
```

Verwenden Sie für die Demo den gespeicherten Projektnamen. Für die Entwicklung
nutzen Sie stattdessen `docker compose -f docker-compose.dev.yml exec backend`.

```bash
(
  unset COMPOSE_PROJECT_NAME OPENZEV_DB_SECRETS_DIR
  docker compose --env-file .db-secrets-demo/compose.env -f docker-compose.yml \
    exec backend python manage.py generate_metering_data \
    CH1234567890120000000006666665030 consumption --start 2026-01-01 --days 30
)
```

### Datenprofile

Die erzeugten Daten nutzen realistische Muster:

- **Verbrauch:** Haushaltslastprofil mit Morgen- und Abendspitzen, tiefem Nachtverbrauch und
  Werktag-/Wochenend-Variation.
- **Produktion:** Glockenkurve der Solarerzeugung mit Spitze um 13:00 Uhr, saisonaler Variation
  (höher im Sommer) und zufälligen Wolkeneffekten.
- **Bidirektional:** Erzeugt sowohl Verbrauchs- als auch Produktionsmesswerte mit Überschussmessung
  (automatisch aktiv).
- **Überschussmessung (`--net-metering`):** Simuliert einen Netzanschlusszähler, bei dem die lokale
  Solarproduktion direkt mit dem Verbrauch verrechnet wird. Nur der Überschuss wird aufgezeichnet —
  `IN`-Messwerte spiegeln Netzbezug wider (Verbrauch grösser als Produktion), `OUT`-Messwerte
  Netzeinspeisung (Produktion grösser als Verbrauch).

Doppelte Messwerte (gleicher Messpunkt, Zeitstempel und Richtung) werden automatisch übersprungen.

## Nächste Schritte

- **Datenqualität prüfen:** [Messdatenanalyse](06-metering-analysis.md)
- **Tarife einrichten:** [Tarifkonfiguration](07-tariff-configuration.md)
- **Rechnungen erstellen:** [Rechnungsverwaltung](09-invoice-management.md)

### Geschützte Korrekturpfade

Einzelne Messwerte und Import-Herkünfte sind über API und Django-Admin schreibgeschützt. Korrigieren
Sie Mengen über ein explizites CSV-Überschreiben oder eine neuere SDAT-Ersatzlieferung. Eine neuere
Originallieferung kann bestehende Werte nicht ersetzen; das Protokoll meldet diese übersprungenen
Originale getrennt von Wiederholungen. Das SDAT-Protokoll zeigt übersetzte Befunde sowie relevante
Kennungen, Werte und XML-Fehlerorte, sofern protokolliert. Ältere Logs können weniger Details
enthalten. Der ursprüngliche Diagnosetext bleibt im API-Log; er wird nicht auf Englisch an die
übersetzte Meldung angehängt. Unbekannte Befundcodes haben einen übersetzten Fallback mit dem Code.
Dateiname und Ergebnis stehen zuerst; eine akzeptierte Korrektur ist ein erfolgreicher Import.
Messwertänderungen erscheinen vor der Messwertzusammenfassung, den technischen Kennungen und den
Befunden.

Stornierungslieferungen bleiben nicht unterstützt. Für eine ausnahmsweise Entfernung kann ein Admin
die Messwerte eines Punkts für einen Zeitraum mit **Daten löschen** entfernen; dies ist eine
Löschung, kein Rückgängigmachen einer Ersetzung, und betroffene Rechnungen müssen weiterhin geprüft
werden. Fordern Sie korrigierte Quelldaten vor dem Re-Import an.

Das unterstützte E66-Profil verlangt eine explizite 15-Minuten-Auflösung und vollständige
Intervallpositionen. Andere schemagültige E66-Volumina ohne Auflösung, Stundenreihen und
Messwerte nach Tarifperioden werden nicht unterstützt. openZEV speichert zurückgehaltene
Messwerte vorläufig als Nachweis. Sie fliessen nicht in die Abrechnung ein. Prüfen Sie die
hochgeladene Quelldatei oder das Gemeinschaftsarchiv. Eine validierte Lieferung kann diese
Werte für die Abrechnung freigeben. Eine manuelle Freigabe ist nicht möglich.

Direkte Erstellungs-, Aktualisierungs- und Löschoperationen auf Messwerten via API geben `405`
zurück; Korrekturen laufen über Importe oder den geschützten Löschablauf. PostgreSQL ist für die
Garantien im Produktivbetrieb bei Messwertkorrekturen und gleichzeitigen Änderungen an
Zählerkennungen erforderlich.

Überschreibt ein CSV-Import Messwerte mit identischer Energie und Auflösung, bleiben Quellennachweis
und Zuordnung zum ursprünglichen Import erhalten. Wird Energie oder Auflösung eines SDAT-Messwerts
geändert, gilt er neu als CSV-Messwert: Die SDAT-Herkunft wird gelöscht und das Intervall vor dem
Ersetzen durch SDAT geschützt. Die Bestätigung erklärt dies vor dem Import. Die CSV-Zählersuche
nutzt primäre IDs; sekundäre SDAT-Aliase sind keine CSV-Kennungen.

Die Abschlussmeldung unterscheidet neue Messwerte, Korrekturen, zurückgehaltene Werte und
unveränderte Dateien. Batch-Meldungen zählen diese getrennt. Messwertänderungen und Löschungen
aktualisieren Rechnungsprüfungs- und Abrechnungsbereitschaftsstatus. **Daten löschen** entfernt
abrechenbare und zurückgehaltene Beobachtungen im gewählten Zeitraum und meldet beide Zahlen.

Die [Zeitraum-Schnellwahl](06-metering-analysis.md#zeitraum-schnellwahl) richtet sich nach Schweizer
Datum. Die gewählten Daten bleiben unverändert. Prüfen Sie sie, bevor Sie die Löschung bestätigen.

Historische Zuweisungsänderungen bleiben eine separate Verwaltungsoperation: Die hier beschriebenen
Korrekturmarkierungen verfolgen Importe, geschützte Löschung und Zeitstempelreparatur, nicht jede
Änderung an Zuweisungszeiträumen. Prüfen Sie betroffene Abrechnungsperioden, wenn Sie historische
Zuweisungen ändern.
