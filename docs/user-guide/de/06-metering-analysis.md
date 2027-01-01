# Messdatenanalyse

Nutzen Sie **Analyse**, um Verbrauchsmuster zu erkennen und Zeiträume zu vergleichen. Nutzen Sie **Messdaten**,
um einzelne Zähler zu untersuchen oder die Datenqualität zu prüfen.

## Analyse

Öffnen Sie **Energiebilanz → Analyse** als Admin, Verwaltung oder Einsicht-Rolle. Wählen Sie einen
Teilnehmer, um dessen gemessenen Verbrauch zu fokussieren. Als Teilnehmer öffnen Sie **Dashboard →
Analyse**, um Ihre eigenen Messwerte einschliesslich Ihres Anteils an Gemeinschaftszählern zu sehen.
Direkt hinter dem Zähler verbrauchter Strom ist ausgeschlossen.

![Analyse mit abgeglichenem Vergleich, ZEV-Einspeisung und Wochentags-Heatmap](../screenshots/02e-analysis.png)

### Zeiträume vergleichen

Die Analyse startet mit den **letzten 28 Tagen** bis gestern, sofern Sie noch keine Daten gewählt
haben. Beide Tabs teilen Datumsauswahl und Teilnehmer-Filter. Ein Gemeinschaftswechsel setzt sie
zurück. Im Kalender können Sie 1–100 Tage wählen.

Wählen Sie **Letzter Monat**, **Letztes Quartal** oder bei monatlicher oder
vierteljährlicher Abrechnung **Letzte Abrechnungsperiode**. Dasselbe gilt,
wenn Sie im Kalender einen abgeschlossenen Monat oder ein abgeschlossenes
Quartal wählen. Die **Vorperiode** zum November umfasst den ganzen Oktober.
Beachten Sie bei unterschiedlicher Länge den Tagesdurchschnitt und die
Abdeckung. Jeder Tag mit Messwerten zählt, auch wenn Stunden fehlen.

Die Schnellwahl für **7**, **28** oder **91** Tage vergleicht Stunden an gleichen
Wochentagen, selbst wenn die Daten einem ganzen Monat oder Quartal entsprechen.
Bei anderen freien Zeiträumen beginnt die Analyse mit dem nächsten früheren
Zeitraum mit denselben Wochentagen ohne Überschneidung. **5 Wochen zuvor**
vergleicht den November stundenweise mit dem 27. September bis 26. Oktober.
Mit **52 Wochen zuvor** vergleichen Sie dieselben Wochentage vor rund einem Jahr.

### Wann beziehe ich aus dem Netz?

Ihre persönliche Ansicht startet mit Ihrem Durchschnittstag. Vergleichen Sie den Netzbezug mit den
Stunden, in denen Sie aus dem ZEV bezogen haben. Die Balken nutzen alle erfassten Stunden des
gewählten Zeitraums, auch wenn der Vergleichszeitraum leer ist. Die Zeit mit dem höchsten mittleren
Netzbezug nennt ihre Stichprobengrösse.

In der Gemeinschaftsansicht reiht **Einspeisung · gesamter ZEV** die Stunden nach der mittleren
Einspeisung (Median), einschliesslich gemessener Nullwerte. Sie umfasst immer die ganze
Gemeinschaft, auch wenn ein einzelner Teilnehmer ausgewählt ist. Stunden mit Produktion, aber ohne
Verbrauchsmessung, werden als Ausschlüsse aufgeführt. Diese Muster sagen nicht aus, wie viel
zusätzlicher Bedarf gedeckt werden könnte oder was er kosten würde.

Die **Lastdauerlinie** ordnet erfasste Stunden nach der mittleren Leistung.
Steht bei Stunde 100 der Wert 3 kW, betrug das Stundenmittel in mindestens
100 Stunden 3 kW oder mehr. Beide Herbststunden um 02:00 zählen. Fehlende und
unvollständige Stunden entfallen. Bei Tagessummen wählen Sie einen anderen
Zeitraum oder den Monatsverlauf. Fehlt ein Zähler,
kann die Leistung zu tief erscheinen. Für die Abrechnung können kürzere
Intervalle massgebend sein.

### Was hat sich bei meinem Netzbezug geändert?

Prüfen Sie beim Stundenvergleich beide Zeiträume und die abgeglichenen Stunden. Ein einzelner Messwert
zählt für diese Stunde, auch wenn andere Zähler oder Intervalle fehlen. Nicht abgeglichene Stunden
werden ausgeschlossen. Der Kalender umfasst auch Tage ausserhalb einer Mitgliedschaft. Bei sehr
wenigen Paaren öffnen Sie **Änderung**, um die verfügbaren Daten zu prüfen.

In der Gemeinschaftsansicht trennt die Zusammenfassung Änderungen des Verbrauchs und des
Versorgungsmixes. Sinkt beispielsweise der Verbrauch von 100 auf 80 kWh, ergibt ein konstanter
Netzanteil von 60 % einen Rückgang von 12 kWh. Fügt der Mix 8 kWh hinzu, beträgt die Nettoänderung **4
kWh weniger** aus dem Netz.

Wählen Sie eine Zeit unter **Grösste Änderungen beim Netzbezug**, um die Daten, beide Werte und jede
Differenz zu sehen. Die Liste zeigt **Summen**, die Heatmap zeigt **Durchschnitte** nach Wochentag
und Stunde. Wählen Sie eine Stunde oder nutzen Sie Tab, Pfeiltasten und Eingabe. Escape kehrt zu
Ihrer Auswahl zurück. Unter der Karte steht eine Tabelle bereit.

Haben drei Montage um 08:00 Uhr Messwerte von 2, 4 und 0 kWh und fehlt der vierte, beträgt der
Durchschnitt **2 kWh**. Streifen und Striche zeigen Lücken an. Die Schweizer
Frühlings-Zeitumstellung überspringt eine Stunde. Die zweite Herbst-Stunde 02:00 kann nur mit einer
anderen zweiten 02:00 gepaart werden.

Öffnen Sie **Stundenprofile vergleichen** für abgeglichene Stunden oder **Letzte 12 abgeschlossene
Monate** für den längeren Trend. Prüfen Sie, wie viele Tage Messwerte hatten, bevor Sie tiefe Summen
interpretieren.

## Ersparnis schätzen

Öffnen Sie **Dashboard → Ersparnis** oder, falls Sie die Gemeinschaft auch verwalten, **Energiebilanz
→ Ersparnis**. Standardmässig öffnet sich die vorherige Abrechnungsperiode. Sie können auch das
letzte Jahr, die letzten 12 abgeschlossenen Monate oder einen benutzerdefinierten Zeitraum von bis
zu 366 Tagen wählen. Zahlen Sie etwa getrennt für eine Wohnung und einen Parkplatz, wählen Sie,
welche **Verbrauchsstelle** verglichen werden soll. Die Schätzung umfasst alle persönlichen Zähler
und den Anteil an Gemeinschaftszählern.

![Ersparnisschätzung bei CHF 0.32 pro kWh im Vergleich zwischen erfasstem ZEV-Mix, Netzbezug und 20 zusätzlichen Prozentpunkten lokaler Energie](../screenshots/02f-participant-savings.png)

1. Wählen Sie den **Preis ohne ZEV**. Prüfen Sie den vorgeschlagenen Preis und das Jahr oder wählen
   Sie **Eigener Preis**. Passt keine Referenz zu Ort und Zeitraum, geben Sie den Preis direkt ein.
   Schliessen Sie variable Netznutzung, Abgaben und MWST ein; lassen Sie Fixgebühren weg. Für 32
   Rappen pro kWh geben Sie **0.32** ein.
2. Wählen Sie, wie viele Prozentpunkte Sie Ihrem Lokalanteil hinzufügen möchten. Der Standardwert **20**
   hebt einen Anteil von 25 % auf 45 % an und begrenzt 95 % auf 100 %. Dies setzt voraus, dass
   selbst nachts zusätzliche lokale Energie verfügbar wäre.
3. Wählen Sie **Ersparnis schätzen**. Nach Änderungen an Daten oder Feldern wählen Sie erneut **Ersparnis
   schätzen**.

Jede Zeile zeigt einen Monat. Bei längeren Zeiträumen zeigt die letzte Zeile das Total. Im Beispiel
oben betragen die geschätzten Kosten mit dem ZEV CHF 230.93. Derselbe Strom zum Netztarif hätte CHF
292.20 gekostet; Sie sparten also **CHF 61.27**. Mit mehr lokalem Strom sinken die geschätzten
Kosten auf CHF 213.50, eine zusätzliche Ersparnis von **CHF 17.43**. Eine negative Ersparnis
bedeutet höhere Kosten.

Öffnen Sie auf dem Smartphone **Mit mehr lokalem Strom**, um den Monatsvergleich zu sehen. Geben Sie **0**
zusätzliche Prozentpunkte ein, um nur die Kosten mit und ohne ZEV zu vergleichen. Öffnen Sie **Strombezug
in kWh**, um zu sehen, wie viel Strom aus dem Netz und wie viel aus dem ZEV stammte.

Fehlen Messwerte, listet die Schätzung die betroffenen Monate auf. Sie zählt nur erfasste Bezüge.
Fixgebühren, Leistungspreise, einmalige Kosten und Einspeisevergütungen können dazu führen, dass
Ihre Rechnung abweicht.

### Referenzpreis wählen

Öffnen Sie **Preis ohne ZEV**, um den Preis jedes Jahres in CHF/kWh zu sehen. Die Eidgenössische
Elektrizitätskommission [ElCom](https://energy.ld.admin.ch/elcom/electricityprice) vergleicht Preise
für Beispielhaushalte (H1–H8) und Gewerbebetriebe (C1–C7). **C1** ist etwa ein Kleinstbetrieb mit
8'000 kWh Jahresverbrauch.

Wählen Sie ein Profil mit ähnlichem Jahresverbrauch und prüfen Sie die Beschreibung. **H3** und
**H4** gehen beide von 4'500 kWh pro Jahr aus. H3 setzt einen Elektroboiler für die
Wassererwärmung voraus, H4 einen Tumbler, aber keinen Elektroboiler. Für die Schätzung verwendet
openZEV Ihre gemessenen Bezüge, auch wenn der Beispielhaushalt mehr oder weniger verbraucht.

openZEV schlägt **H4** vor, sofern verfügbar. Wählen Sie **Eigener Preis** für Ihren tatsächlichen
Tarif. Es erscheinen nur Profile, die den gesamten Zeitraum abdecken. Jeder Monat nutzt den Satz
seines Jahres, inklusive MWST und ohne Fix-, Mess- und Leistungsgebühren. Die angezeigten Preise
sind zur besseren Lesbarkeit gerundet.

### Kosten für einen Teilnehmer vergleichen

Admins und Verwalter können **Energiebilanz → Ersparnis** öffnen und einen Teilnehmer nach Name und
Verbrauchsstelle wählen. Die Schätzung nutzt nur offizielle Messwerte. Nehmen Sie selbst am ZEV
teil, wählen Sie Ihren eigenen Eintrag mit der Markierung **Sie**, um Ihre Solardaten zu sehen.

Ist die Liste leer, öffnen Sie **Teilnehmer**. Fehlen Preise, wählen Sie **Tarife**.
Fehlen Messwerte oder lassen sie sich nicht eindeutig zuordnen, öffnet sich
**Datenqualität** mit demselben Zeitraum. Nur Admins und Verwalter sehen diese Links.

![Admin vergleicht Bens Wohnung mit dem ElCom-Profil H4](../screenshots/02g-managed-savings.png)

### Wenn Sie eigene Solarmodule haben

**Ohne ZEV** behält Ihren solaren Eigenverbrauch unverändert. Es bewertet den Strom, den Sie
weiterhin bezogen haben, zu Ihrem Netztarif. Mit [Ihren eigenen Energiedaten](20-energy-data.md)
können Sie zusätzlich den durch direkten Solarverbrauch vermiedenen Netzbezug schätzen. Für längere
Zeiträume öffnen Sie **PV-Eigenverbrauch**, um Daten und Abdeckung jedes Monats zu prüfen, sofern
Solardaten verfügbar sind. Ihre Solar-Messwerte können andere Intervalle als der offizielle Zähler
abdecken, daher werden beide Schätzungen getrennt angezeigt.

Die standardmässige Mindestabdeckung beträgt 95 % der erwarteten Intervalle in jedem Quellfenster.
Fehlende oder unzureichende Daten ersetzen den monatlichen Solarwert und das Solartotal durch einen
Strich. Sie können weiterhin Bezüge vergleichen und andere Monate prüfen.

## Netzabgleich

Bei einem physischen ZEV vergleicht **Energiebilanz → Netzabgleich** den Zähler des Netzbetreibers mit
allen internen Zählern. Eine anhaltende Differenz kann auf einen fehlenden Zähler, eine falsche Richtung
oder ein falsches Betriebsdatum hinweisen. Der Abgleich verändert keine Rechnungen und blockiert keine
Freigabe. Er verwendet immer die neuesten Messwerte, auch für abgeschlossene Perioden.

- **Periodensummen** braucht nur die beiden Werte aus der Abrechnung des Netzbetreibers. Der Zeitraum muss
  genau übereinstimmen und alle internen Messwerte müssen vollständig sein.
- **Viertelstundenwerte** braucht einen CSV-Import und zeigt, an welchen Tagen die Differenz entsteht.

Die Differenz beträgt **(Netzbezug − Einspeisung) − (Verbrauch − Produktion)**. Bei 10 kWh Verbrauch und
6 kWh Produktion geht die Rechnung mit 4 kWh Netzbezug genau auf. Bei 6 kWh bleiben 2 kWh ungeklärt, also
ein Drittel des Netzaustauschs. Ein Hinweis erscheint nur, wenn die Differenz sowohl 2 % des Netzaustauschs als
auch 1 kWh überschreitet. Sie können höchstens ein Jahr auf einmal prüfen.

![Netzabgleich mit 2 kWh Differenz über 96 Viertelstunden](../screenshots/02e-grid-balance.png)

### Netzmesswerte importieren

Wandeln Sie die Datei des Netzbetreibers, auch SDAT-CH, in diese fünf Spalten um:

```csv
meter_id,start,import_kwh,export_kwh,quality
CH123,2026-01-01T00:00:00+01:00,1.25,0,W
CH123,2026-01-01T00:15:00+01:00,0,0.1,E
```

Tragen Sie für gemessene Nullwerte 0 ein und lassen Sie Intervalle mit unbekannten Werten weg. Verwenden Sie
`end` statt `start`, wenn der Netzbetreiber das Ende jeder Viertelstunde angibt. Der UTC-Versatz ist nötig,
weil sich bei der Umstellung auf Winterzeit eine Stunde wiederholt. Eine Datei darf bis zu 8 MiB gross sein,
das entspricht rund drei Jahren. Zusätzlich gilt die Zeilengrenze der Installation (standardmässig 200’000).

Erfassen Sie den Netzzähler nicht zusätzlich unter **Messpunkte**, sonst zählt seine Energie doppelt.
Importieren Sie nach einem Zählerwechsel die Datei des neuen Zählers. Er übernimmt die Viertelstunden, die
sie enthält.

Wenn Sie einen Import entfernen, bleibt eine Lücke. Zuvor ersetzte Werte kommen nicht zurück. Importieren Sie
deshalb die richtige Datei erneut. Entfernen Sie vor dem Wechsel zum vZEV alle Netzimporte und setzen Sie die
internen Zähler zurück.

### Interne Zähler

Der Abgleich erwartet von jedem internen Zähler für jede Viertelstunde einen Messwert. Geben Sie Betriebsdaten
an, wenn ein Zähler während der Periode ein- oder ausgebaut wurde. Ein bidirektionaler Zähler braucht IN und OUT.
Wählen Sie **Ein Messwert mit Vorzeichen** nur, wenn die Quelle pro Viertelstunde einen einzigen Nettowert
liefert. Diese Einstellungen gelten nur für den Netzabgleich.

## Datenvisualisierung

Öffnen Sie **Messdaten**, um Verbrauch und Produktion jedes Messpunkts als Diagramm darzustellen.

![Messdatendiagramme](../screenshots/05-metering-data.png)

### Ansicht filtern

Nutzen Sie die Auswahlfelder über dem Diagramm:

| Auswahlfeld | Zweck | Standard |
| --- | --- | --- |
| **Messpunkt** | Ein Zähler oder **Gesamt (alle Zähler)** | Gesamt für Admins, Verwalter und Einsicht-Rollen. Teilnehmer mit einem Zähler sehen ihn automatisch. |
| **Datumsbereich** | Anzuzeigende Periode | Aktuelle Abrechnungsperiode (entspricht dem Abrechnungsintervall des ZEV) |
| **Auflösung** | Aggregationsstufe (`Stündlich`, `Täglich`, `Monatlich`) | Täglich |

Teilnehmer mit einem Zähler sehen dessen ID und Typ unter **Messpunkt**. Teilnehmer mit mehreren
Zählern müssen einen wählen. Hat die Gemeinschaft noch keine Zähler, sehen Admins, Verwalter und
Einsicht-Rollen einen Link zu **Messpunkte**. Die Rohdatentabelle erscheint nur für einzelne Zähler.

Diagramme einzelner Zähler zeigen alle gespeicherten Messwerte. Gemeinschaftssumme, Dashboards und
Jahresbericht lassen Messwerte in der falschen Richtung weg, genau wie die Abrechnung. Weichen
Summen ab, prüfen Sie den Zählertyp und die erfassten Richtungen.

Setzen Sie ein Lesezeichen oder teilen Sie die Diagramm-URL, um Zeitraum und Zählerauswahl
einschliesslich der Gemeinschaftssumme beizubehalten. Links verwenden `period_start` und
`period_end`. Ältere Links mit `from` und `to` funktionieren weiterhin. Wenn Sie einen neuen
Zeitraum wählen, aktualisiert openZEV den Link. Benutzerdefinierte Zeiträume bleiben beim Neuladen,
beim Zurückblättern im Browser und beim Wechsel zwischen **Diagramme** und **Datenqualität** erhalten.
Auch beim Wechsel der Gemeinschaft bleibt der Zeitraum erhalten. Sobald die neue Zählerliste geladen
ist, hebt openZEV die Auswahl auf, falls der gewählte Zähler in der neuen Gemeinschaft fehlt.

Hat der gewählte Messpunkt im eingestellten Zeitraum gar keine Messwerte, besitzt aber anderswo
Daten, bietet der leere Zustand eine Schaltfläche für den direkten Sprung zum tatsächlich
abgedeckten Zeitraum.

#### Zeitraum-Schnellwahl

Schnellwahl und Vorauswahl wechseln um Mitternacht Schweizer Zeit, auch wenn Sie im Ausland sind.
Daten, die Sie selbst gewählt oder über einen Link geöffnet haben, bleiben unverändert.

**Aktueller Zeitraum** umfasst die ganze Abrechnungsperiode, auch künftige Tage. **Dieser Monat**,
**Dieses Quartal** und **Dieses Jahr** reichen bis heute. **Letzter Monat**, **Letztes Quartal** und
**Letztes Jahr** umfassen jeweils den ganzen vorherigen Zeitraum.

Scrollen Sie in der Auswahl, um den Kalender zu erreichen und eigene Daten zu wählen. Drücken Sie
**Escape**, um sie ohne Datumsänderung zu schliessen.

Die Wahl eines Zeitraums aktualisiert die Seiten-URL, sodass sich ein Link zu einem bestimmten
Messpunkt und Zeitraum teilen oder speichern lässt.

#### Auflösung

Wählen Sie **Stündlich**, **Täglich** oder **Monatlich** für jeden Zeitraum. Das Diagramm öffnet in
der Ansicht **Täglich** und behält Ihre Wahl beim Datumswechsel bei.

### Diagrammdarstellung

Das Diagramm zeigt Energie in kWh. Würden Balken zu schmal, wechselt es auf Linien. Fehlende
Intervalle werden übersprungen und unterbrechen die Linie. Bewegen Sie den Mauszeiger darüber oder
tippen Sie, um exakte Werte zu sehen. Zoomen Sie hinein, um mehr Messwerte zu sehen.

- **Grün** zeigt Verbrauch (`IN`).
- **Gold** zeigt die Rücklieferung (`OUT`). Ein bidirektionaler Zähler
  erfasst unter Umständen nur den Überschuss nach dem Verbrauch vor Ort.

Die Produktion des ZEV umfasst auch lokal genutzte Energie. Als Netzeinspeisung
zählt die Energiebilanz nur den verbleibenden Überschuss je Messintervall.

Anzahl, Durchschnitt und höchster Verbrauch umfassen nur Stunden, Tage oder Monate mit Messwerten.

### Zoom

Ziehen Sie über das Diagramm, um einen Bereich vorab anzuzeigen. Lassen Sie los zum Zoomen oder
drücken Sie **Esc** zum Abbrechen. Um Endpunkte ohne Ziehen zu wählen, nutzen Sie **Bereich
wählen**, passen **Anfang** und **Ende** mit den Pfeilen oder Schiebereglern an und klicken auf **Übernehmen**.

Die Lupen zoomen hinein und heraus. Die Pfeile neben den Daten verschieben den Ausschnitt zu
früheren oder späteren Messwerten. **Alles zeigen** stellt das gesamte Diagramm wieder her.

Zoomen belässt Zusammenfassung und Rohdaten auf dem gesamten Zeitraum. Ein Wechsel von Zähler,
Zeitraum oder Auflösung setzt den Zoom zurück.

### Rohdatentabelle

Wählen Sie einen einzelnen Zähler, um **Rohdaten nach Tag** zu sehen. Jede Zeile zeigt Verbrauch,
allfällige Produktion oder Rücklieferung sowie die Anzahl Messwerte. Balken vergleichen jede Summe mit
dem Periodenmaximum dieser Richtung. Jede Seite umfasst bis zu 31 Tage.

Beide CSV-Downloads umfassen alle Seiten für den gewählten Zähler und Zeitraum. Teilnehmer sehen nur
Messwerte aus ihren Zuweisungszeiträumen.

- **Tageswerte als CSV herunterladen** speichert Datum, Verbrauch, Rücklieferung oder Produktion und
  Messwertanzahl für jeden Tag mit Messwerten.
- **Messwerte als CSV herunterladen** speichert eine Zeile pro akzeptiertem Messwert für bis zu
  3'660 Tage am Stück. Jede Zeile enthält den Intervallbeginn in Schweizer Zeit mit UTC-Offset,
  Richtung (`in` für Verbrauch, `out` für Rücklieferung oder Produktion), kWh, ursprüngliche
  Auflösung, Importquelle und Bedingung. Bedingung `56` bedeutet geschätzt; leer bedeutet ohne
  Kennzeichnung. [Zurückgehaltene Werte](#zurückgehaltene-werte) sind ausgeschlossen.

Setzt Excel alle Werte in eine Spalte, nutzen Sie **Daten → Aus Text/CSV** und wählen das Komma als
Trennzeichen.

Für die Aufteilung zwischen Lokal- und Netzenergie nutzen Sie das CSV der
[Analysedaten](21-analytics-and-grafana.md).

Neben dem Datum eines Tages können zwei Markierungen erscheinen:

- **Kein Verbrauch** — der Tag hat einen Zuweisungsinhaber, aber gar keinen aufgezeichneten
  Energieverbrauch, was meist auf ein Zähler- oder Importproblem hindeutet. Nur Admins, Verwalter
  und Einsicht-Rollen sehen diese Markierung: Zuweisungsinhaber werden Teilnehmern nicht angezeigt.
  Produktionszähler zeigen sie nie.
- **Negativer Wert** — die Tagessumme für Verbrauch oder Rücklieferung liegt unter null, was bei normalen
  Messwerten nicht vorkommen sollte.

Summen weit ausserhalb des üblichen Zählerbereichs erscheinen **fett**. Auf Smartphones steht **Hoch**
oder **Tief** statt des Balkens unter der Summe. Die Liste über der Tabelle deckt alle Seiten ab.
Fallen mehr als drei Tage auf, klappen Sie die Anzahl aus, um alle zu sehen. Wählen Sie ein Datum,
um zu seinen Messwerten zu springen und den Median jedes markierten Werts zu sehen.

Verbrauch und Rücklieferung (oder Produktion) werden getrennt verglichen. Die Markierungen ändern
weder die Abrechnung noch CSV-Downloads. Jeder Vergleich benötigt mindestens 14 Tage mit positiven
Summen und ähnlicher Messwertanzahl. Null- und negative Summen werden übersprungen. Die Anzahl
Messwerte kann nicht jede Lücke aufdecken. Eine Änderung des Zeitraums kann die Markierungen
verändern, insbesondere über Jahreszeiten hinweg.

Sie können mehrere Tage gleichzeitig öffnen. Tageswerte lassen sich nicht nach Stunden aufschlüsseln.
Bei kürzeren Messintervallen sehen Sie ein Diagramm und eine Tabelle mit einer Zeile pro Stunde. Bei
15-Minuten-Daten hat die Tabelle eine Spalte pro Viertelstunde plus die Stundensumme (Σ).
Halbstundenwerte haben Spalten für :00 und :30. Eine leere Zelle bedeutet kein Messwert. So erkennen
Sie einzelne Ausreisser, die das aggregierte Diagramm verbirgt. Erfasst der Zähler sowohl Verbrauch
als auch Produktion oder Rücklieferung, erscheinen beide Tagessummen oben, und zwei Schaltflächen über der
Tabelle wählen die angezeigte Richtung. Der offene Tag markiert zudem allfällige negative
Einzelmesswerte und Duplikate (Zeitstempel, Richtung).

Messwerte sind nach ihrem Schweizer Kalendertag gruppiert — demselben Tag wie für
Abrechnungsperioden und Tarife. Am Tag der Zeitumstellung im Frühjahr gibt es 92 Viertelstunden und
eine leere 02-Uhr-Zeile. Im Herbst sind es 100, und jede wiederholte Zeit von 02:00 bis 02:45 teilt
sich eine Zelle; öffnen Sie die Zelle, um beide Messwerte mit ihren UTC-Offsets zu sehen.

### Messwertqualität

Jede Viertelstundenzelle zeigt ihre gespeicherte Qualität im Intervalldetail. Geschätzte Intervalle
werden einzeln markiert, auch innerhalb gemischter Stunden:

| Markierung | Bedeutung |
| --- | --- |
| *(kein ≈-Zeichen)* | Keine Markierung als Schätzwert; prüfen Sie das Intervalldetail für die gespeicherte Qualität |
| **≈** | Der Messwert ist ein geschätzter Ersatzwert (SDAT-CH-Bedingung `56`); er zählt weiterhin für die Abrechnung |
| **·2** | Die Zelle enthält mehr als einen Messwert für dieselbe Schweizer Zeit — etwa 02:00–02:45 am Tag der Zeitumstellung im Herbst — und zeigt deren Summe |

Klicken Sie auf eine Zelle, um die **Intervall-Details** zu öffnen. Sie listen jeden enthaltenen
Messwert mit Schweizer Zeitstempel und UTC-Offset, Wert, übersetzter Qualität (**Ohne
Kennzeichnung**, **Geschätzt**, **Vorläufig** oder **Condition `<code>`** bei unbekanntem Code) und
dem gespeicherten Code selbst. Nichts in dieser Tabelle verändert, was die Abrechnung nutzt: Sie
zeigt die gespeicherte Qualität und interpretiert sie nicht neu.

### Zurückgehaltene Werte

Einige SDAT-CH-Werte sind nicht abrechenbar — vorläufige (`21`) oder reine Informationswerte. Sie
werden **zurückgehalten** statt als Messwerte gespeichert. Unter der Rohdatentabelle öffnet **Zurückgehaltene
Werte** eine paginierte Liste für den gewählten Zähler und Zeitraum. Der eingeklappte Abschnitt ist
bei leerer Liste ausgeblendet:

| Spalte | Bedeutung |
| --- | --- |
| **Intervallbeginn** | Zähler und Schweizer Zeitstempel mit UTC-Offset, damit wiederholte Herbstintervalle unterscheidbar bleiben |
| **Richtung** | Verbrauch (IN) oder Rücklieferung (OUT) |
| **Zurückgehalten (kWh)** | Der zurückgehaltene Wert |
| **Qualität** | Die gespeicherte Bedingung und ihre Bedeutung |
| **Aktuell anerkannter Messwert** | Der aktuell anerkannte Wert für dasselbe Intervall oder **Kein anerkannter Messwert**. Ein anerkanntes `0.0000` wird als null angezeigt, nicht als fehlend |
| **Lieferzweck** | Abrechnungsenergie (`E88`) oder reine Informationslieferung (`C38`); die Qualität wird separat angezeigt |
| **Quelle** | Liefer- und Dokumentidentitäten, sofern verfügbar, sowie Erstellungszeit der Lieferung |
| **Erfasst** | Wann openZEV den zurückgehaltenen Datensatz angelegt hat; bleibt bei Aktualisierung durch eine spätere Lieferung erhalten |

Zurückgehaltene Werte zählen nie zu den anerkannten Verbrauchs-, Einspeise- oder Abrechnungssummen,
und ein zurückgehaltener Wert ersetzt keinen anerkannten Messwert für dasselbe Intervall: Wenn beide
existieren, werden beide angezeigt. Spätere Lieferungen können zurückgehaltene Zeilen ersetzen oder
hochstufen. Das Importprotokoll zeigt nur jene aus seinem Batch, die noch übrig sind, neben
historischen Zählern — siehe
[Zurückgehaltene (nicht abrechenbare) Werte](05-metering-import.md#zurückgehaltene-nicht-abrechenbare-werte).

## Ansicht Datenqualität

Nutzen Sie den Tab **Datenqualität**, um Vollständigkeit und Zustand der Messdaten zu prüfen. Anders
als im Tab Diagramme ist die Auswahl eines Messpunkts hier optional — lassen Sie das Feld leer, um
alle zugänglichen Messpunkte zu sehen.

### Übersichtskarten

Verteilen sich die Zähler auf mehrere Gruppen, sehen Sie für jede Gruppe mit mindestens
einem Zähler eine Filterkarte.

| Karte | Anteil vollständiger Tage |
| --- | --- |
| Vollständig | 100 % |
| Teilweise | Mindestens 50 %, aber unter 100 % |
| Grosse Lücken | Unter 50 %, einschliesslich Zählern ohne Messwerte |

Der Prozentsatz misst **vollständige Tage**. Ein Zähler, der jeden Tag 95 von 96 erwarteten
Messwerten sendet, hat 0 % vollständige Tage. Unter **Datenlücken** gelten alle diese Tage als unvollständig.

Wählen Sie eine Karte, um nur Zähler dieser Gruppe anzuzeigen. Wählen Sie die aktive Karte
erneut, um den Filter zu löschen. Das geht auch, wenn die Gruppe inzwischen leer ist. Die
Farbe der Zahl zeigt den Schweregrad an. Ein Rahmen markiert den aktiven Filter. Mit **Tab**
erreichen Sie die Karte, mit **Eingabe** oder **Leertaste** schalten Sie den Filter um.

Enthält die Auswahl keine Messpunkte, nutzen Sie den Link **Messpunkte**, um sie zu prüfen.
Verwalter können dort Punkte anlegen; Einsicht-Rollen können eine Verwaltung darum bitten. Ein Punkt
ohne Messwerte erscheint unter **Grosse Lücken**.

### Statustabelle

Bei mindestens zwei Zeilen klicken Sie auf einen Spaltenkopf zum Sortieren. **Status** zeigt den
schlimmsten Schweregrad zuerst. **Datenlücken** sortiert nach der Summe aus fehlenden und unvollständigen
Tagen, grösste zuerst. Beim Filtern auf eine einzelne Zeile werden Sortiersteuerungen ausgeblendet,
die Reihenfolge bleibt aber erhalten.

| Spalte | Zeigt |
| --- | --- |
| **Messpunkt-ID** | Gerätekennung — ein Klick springt zum Tab Diagramme dieses Zählers mit demselben Zeitraum |
| **Teilnehmer** | Den Teilnehmer, dem der Messpunkt im gewählten Zeitraum zuletzt zugewiesen war, oder **Ohne Zuweisung**, wenn es in diesem Zeitraum keine Zuweisung gab |
| **Vollständige Tage** | Den auf ganze Prozent abgerundeten Anteil der Tage mit genügend Messwerten |
| **Status** | Vollständig, Teilweise, Grosse Lücken |
| **Datenlücken** | Klicken Sie auf die Zahlen, um die fehlenden oder unvollständigen Tage zu sehen. Ein Strich bedeutet, dass alle Tage vollständig sind. |

Der Dialog zeigt den Messpunkt, den zuletzt zugewiesenen Teilnehmer im gewählten Zeitraum und die
ersten drei Lückenbereiche. Klicken Sie auf **N weitere Lücken**, um den Rest zu sehen.
**Zu den Importen** öffnet den Tab **Import-Verlauf** mit dem aktuellen Zeitraum und den gewählten
Filtern. Als Verwalter können Sie die Messwerte für die betroffenen Tage für mehrere Zähler in
einer einzigen Datei importieren. Mit der Rolle «Einsicht» können Sie den Verlauf prüfen und die
Verwaltung um den Import bitten.

Unter **Status** können auch bei vollständigen Messdaten Warnungen erscheinen. Mit
Schreibrechten starten Sie über die Warnung eine Suche nach der Messpunkt-ID unter
**Messpunkte**. Prüfen Sie bei mehreren Treffern die vollständige ID.

- **Überlappende Zuweisungsfenster** — der Zähler hat zwei zeitlich überlappende Zuweisungen, ein
  Datenproblem, das vor einer verlässlichen Abrechnung behoben werden muss. Weisen Sie den
  betroffenen Zähler neu zu.
- **N Messwerte an M Tagen ohne Zuweisung — nicht verrechnet** — an diesen Tagen war der
  Messpunkt keinem Teilnehmer zugewiesen. Diese Messwerte werden niemandem verrechnet. Siehe
  [Abrechnungsauswirkung von Datenqualitätsproblemen](#abrechnungsauswirkung-von-datenqualitätsproblemen).

### Wie Lücken erkannt werden

Die Datenqualität prüft jeden gewählten Schweizer Kalendertag, einschliesslich nicht zugewiesener
Tage. Ein **fehlender Tag** hat keine anerkannten Messwerte. Ein **unvollständiger Tag** hat zu wenige
Messwerte oder gemischte Intervalle. Eine gemessene Null zählt als Messwert. Die Abdeckung basiert
auf Zählungen. Ein zusätzlicher Messwert zu einer unerwarteten Zeit kann ein fehlendes Intervall
verdecken.

| Gespeichertes Intervall | Normaler Tag | Zeitumstellung Frühjahr | Zeitumstellung Herbst |
| --- | ---: | ---: | ---: |
| 15 Minuten | 96 | 92 | 100 |
| 30 Minuten | 48 | 46 | 50 |
| 1 Stunde | 24 | 23 | 25 |
| 1 Tag | 1 | 1 | 1 |

Sendet ein Viertelstundenzähler beispielsweise 48 Messwerte am 6. Januar und keinen am 7. Januar bei
sonst vollständigen Tagen, zeigt der Januar **93 %** (29 von 31 Tagen). Öffnen Sie **Datenlücken**,
um den 6. Januar als unvollständigen und den 7. Januar als fehlenden Tag zu sehen.

Ein bidirektionaler Zähler kann einen Wert pro Intervall melden, wobei sich die Richtung bei
Flussumkehr ändert. Haben beide Richtungen an einem Tag gleichzeitig einen Messwert, benötigt jede
Richtung ihre volle Anzahl für diesen Tag. Erscheint den ganzen Tag nur eine Richtung, kann openZEV
nicht erkennen, ob auch Messwerte für die Gegenrichtung zu erwarten waren. Prüfen Sie die
Originaldatei, wenn Sie Messwerte für beide Richtungen erwarten.

**Stündliche CSV-Importe**, die als 15-Minuten-Intervall gespeichert wurden, erscheinen als
unvollständige Tage (24 von 96 an einem normalen Tag). Wählen Sie den Zähler, klicken Sie auf
[Messwerte als CSV herunterladen](#rohdatentabelle) und vergleichen Sie die Spalte `resolution` mit
der Quelldatei. Ist das Intervall falsch, siehe
[Ältere stündliche Importe reparieren](05-metering-import.md#ältere-stündliche-importe-reparieren).

### Benachrichtigungen für die Verwaltung

Täglich um 08:00 Uhr Schweizer Zeit prüft openZEV, ob für ganze Tage Messwerte fehlen, und
meldet neue Lücken über die [Glocke](22-notifications.md#tage-ohne-messwerte). Sie können
täglich, wöchentlich oder monatlich importieren.

- **Ein Messpunkt hat eine Lücke.** openZEV meldet sie, wenn für denselben oder einen späteren
  Tag ein Messwert eines geprüften Messpunkts der Gemeinschaft vorliegt. Auch ein späterer
  Messwert desselben Messpunkts zählt. Nach dem betroffenen Tag bleiben Ihnen mindestens zwei
  volle Tage für den Import.
- **In der ganzen Gemeinschaft fehlen neue Messwerte.** Nach 45 Tagen meldet openZEV die
  ausstehende Lieferung als überfällig.

Die Prüfung umfasst rund zwei Monate und berücksichtigt nur Tage, an denen der Messpunkt einem
abrechenbaren Teilnehmer zugewiesen war. Schon ein Messwert genügt, damit der Tag für diesen
Messpunkt als abgedeckt gilt. Die Tabelle kann deshalb mehr Lücken zeigen. Prüfen Sie vor der
Abrechnung unter **Datenqualität** auch die unvollständigen Tage.

Sie erhalten eine Meldung pro Gemeinschaft mit allen betroffenen Messpunkten. Fortdauernde
Lücken meldet openZEV nur einmal.

Für zusätzliche E-Mails aktivieren Sie unter der Tabelle auf dem Tab **Datenqualität** die
Option **Mich bei neuen Datenlücken in dieser Gemeinschaft per E-Mail benachrichtigen**.
Sie gilt ab der nächsten neuen Lücke nur für Ihr Konto in dieser Gemeinschaft. Aktivieren
Sie die Option nach einem Wechsel Ihrer E-Mail-Adresse erneut. openZEV versendet die E-Mails
in der Rechnungssprache der Gemeinschaft, sofern der
[E-Mail-Versand eingerichtet ist](10-email-configuration.md#warnmeldungen-bei-messdatenlücken).

## Datenqualitäts-Fehlerbehebung

### Viele Zähler mit grossen Lücken

**Ursachen:**
- Messdaten noch nicht importiert
- Der Zähler hat noch nie einen Messwert erhalten (z. B. neu angelegt, noch keinem Import
  zugeordnet)
- Messwerte mit falschem Intervall gespeichert

**Behebung:**
1. Prüfen Sie **Messpunkte** — ist der Zähler angelegt und aktiv?
2. Prüfen Sie den [Importstatus](05-metering-import.md) — wurden Messwerte importiert?
3. Vergleichen Sie das Intervall in den Rohdaten mit der Originaldatei.

### Unvollständige Abdeckung mit Lücken

**Ursachen:**
- Zählerausfall oder Stromausfall
- Unvollständiger Datei-Upload
- Zeitstempel-Fehler beim Import (falsche Formatinterpretation)

**Behebung:**
1. Bitten Sie Teilnehmer, den Zählerstatus zu prüfen
2. Prüfen Sie im Importprotokoll auf Parse-Fehler
3. Importieren Sie die betroffenen Messwerte mit dem korrekten Zeitstempelformat erneut.

### Plötzliche Spitzen oder Einbrüche

Öffnen Sie den Tag in der [Rohdatentabelle](#rohdatentabelle) und vergleichen Sie die Intervalle mit
benachbarten Tagen. Eine markierte Summe kann eine echte Veränderung widerspiegeln, etwa das Laden
eines Autos oder einen sonnigen Tag. Eine kurze Spitze kann auch in einer Tagessumme verschwinden.
Prüfen Sie unerwartete Messwerte gegen die Messquelle, bevor Sie Korrekturen vornehmen.

## Abrechnungsauswirkung von Datenqualitätsproblemen

Fehlende Messwerte lösen eine Warnung aus. Sie können dennoch Rechnungen erstellen. **Gemischte
Intervalle blockieren die Abrechnung**, wenn die für die Energieverteilung relevanten Verbrauchs-
und Produktionsmesswerte der Periode unterschiedliche Intervalle haben. Dazu zählen auch Messwerte
nicht zugewiesener Messpunkte. Bereitschaft und Rechnungstabelle prüfen nur zugewiesene Tage auf
Lücken. Die Datenqualität prüft den gesamten Zeitraum.

Prüfen Sie die Lücken vor der Freigabe. Fehlender Verbrauch kann die Rechnung eines Teilnehmers
senken. Fehlende Produktion kann den Anteil lokaler Energie für alle verringern. Wenn Sie
Korrekturen importieren, prüfen Sie die betroffenen Rechnungen.

## Nächste Schritte

- **Importprobleme beheben:** [Messdaten importieren](05-metering-import.md)
- **Messpunkt-Details festlegen:** [Messpunkte](04-metering-points.md)
- **Tarife konfigurieren:** [Tarifkonfiguration](07-tariff-configuration.md)
- **Rechnungen erstellen:** [Rechnungsverwaltung](09-invoice-management.md)
