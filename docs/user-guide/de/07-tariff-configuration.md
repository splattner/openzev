# Tarifkonfiguration

Öffnen Sie **Tarifbestandteile**, um einzelne Tarife zu verwalten, oder **Preisverlauf**, um ihre
kombinierten Preise über die Zeit zu sehen.

![Tarifseite](../screenshots/07-tariffs.png)

Klicken Sie auf eine Spaltenüberschrift, um innerhalb jeder Kategorie zu sortieren. **Preis** nutzt
den tiefsten aufgeführten CHF-Ansatz über alle Tarifperioden, wobei nicht verfügbare Preise zuletzt
stehen. **Einheit** sortiert nach kWh, Monat oder Jahr. **Gilt** kann mehrere Zeitpläne zeigen und
wird nicht sortiert.

In der Kartenansicht erscheint **Sortieren nach** nur, wenn eine Kategorie der Gruppe
mindestens zwei Tarife enthält.

Wenn Sie die Importvorschau sortieren, bleiben Ihre Auswahl und Abrechnungswahl erhalten.

## Preis mit ElCom vergleichen

Wählen Sie in den Einstellungen der Gemeinschaft den Netzbetreiber aus der
Liste und geben Sie die Anschluss-PLZ ein. Beachten Sie bei der Profilwahl
auch Geräte und Anschluss. H3 und H4 verbrauchen beide 4500 kWh pro Jahr,
aber nur H3 hat einen Elektroboiler.

Das [ElCom-Standardprodukt](https://energy.ld.admin.ch/elcom/electricityprice)
enthält Jahreskosten. Eine Differenz beim variablen Preis allein belegt
keine fehlende Abgabe. Prüfen Sie das Tarifblatt. Auch ohne Jahresvergleich
ist ein Hinweis zum lokalen Einheitstarif am gewählten Tag möglich.
Gewichten Sie wechselnde Preise nach dem tatsächlichen Verbrauch. Prüfen Sie
bei Miete und Pacht die Vereinbarung und alle internen Kosten anhand der
Kosten für dieselbe Menge ohne Teilnahme.

## Was ist ein Tarif?

Ein **Tarif** ist eine Preisregel, die festlegt, wie Energie gegenüber Teilnehmern abgerechnet wird.

Jeder Tarif besitzt:
- eine **Kategorie** — `Energie`, `Netznutzung`, `Abgaben` oder `Messtarif` (gruppiert die Zeilen
  auf der Rechnung)
- einen **Abrechnungsmodus** — pro kWh (*Nach Energie*), ein *Prozentsatz der Energietarife*, ein
  *fester Produzentenanteil* für Lokalenergie oder eine Fixgebühr (monatlich, jährlich, pro
  Messpunkt oder gemeinschaftlich geteilt)
- bei kWh-Tarifen einen **Energietyp** — welche Energie er bepreist:
  - **Intern** — innerhalb der Gemeinschaft gelieferte Energie (Solar)
  - **Netz** — aus dem externen Netz bezogene Energie
  - **Einspeisung** — Gutschrift für zurückgespeiste Produktion

Die Liste zeigt aktuelle, bevorstehende und beendete Tarife, mit einer Zeile pro Tarif:

- Die erste Gruppe ohne eigene Überschrift zeigt die heute gültige Version jedes Tarifs.
- **Bevorstehend** zeigt Tarife, die noch nicht gültig sind, aber eine später startende Version
  besitzen (z. B. den importierten Netztarif fürs nächste Jahr).
- **Beendete Tarife** ist eingeklappt und zeigt vollständig beendete Tarife. Klappen Sie sie aus, um
  einen versehentlich beendeten Tarif anzusehen oder zu bearbeiten. Die Gruppe öffnet sich
  automatisch, wenn Sie einem Link zur vergangenen Version eines beendeten Tarifs folgen.

Hat ein gültiger Tarif eine spätere Version, nennt seine Zeile dies unter der Gültigkeit. Ein Klick
darauf öffnet die spätere Version:

- *Ab 01.01.2027: 0.315 pro kWh (+6.8 %)*, wenn dieselben Tarifperioden neue Preise erhalten. In
  Klammern steht die Veränderung, ein Wert pro Tarifperiode in der Reihenfolge der Preise.
- *Preise und Zeitplan ändern sich ab 01.01.2027*, wenn sich die Tarifperioden selbst ändern.

Bei der Einstellung **Nicht pflichtig – MWST in die Preise einrechnen** erklärt ein Hinweis
neben den Aktionen, dass die Preise netto ausgewiesen sind. Auf der Rechnung kommt die MWST
auf Netzstrom, Netznutzung, Abgaben und Messwesen hinzu.
Gibt es einen Tarif mit festem Produzentenanteil, erläutert der Hinweis stattdessen, dass die
Netzkomponenten netto ausgewiesen sind, der Netzpreis im Tagesmittel für diesen Tarif aber die
anfallende Vorsteuer bereits enthält.

Jede Kategorie ist eine Tarifkarte im Stil der Tarifübersichts-PDF mit einer Zeile pro Tarif:

- **Tarif** — der Name, mit einem kleinen Symbol für den Energietyp (Stecker für Netz, Solarpanel
  für Intern, Pfeil für Einspeisung; darüberfahren für den Namen) und der ersten Zeile seiner Notiz
- **Gilt** — wann jede Tarifperiode gilt (z. B. *Hochtarif (HT) Mo–Fr, 07:00–21:00*, eine Zeile pro
  Tarifperiode), der Prozentsatz und der als Basis dienende Netzpreis (mit «unvollständiger
  Basisdurchschnitt» bei teilweiser dynamischer Abdeckung) oder die Verteilungsgrundlage einer
  Gebühr
- **Preis (CHF)** und **Einheit** — der Satz der angezeigten Version pro kWh, pro Monat oder pro
  Jahr
- **Gültig** — seit wann die Version gilt (*seit 01.07.2026*), bis wann (*bis …*), ab wann sie
  gelten wird (*ab 01.01.2027*) oder wann sie endete. Bei einem künftigen Start ist das Jahr fett
  gedruckt, bei einem Start im laufenden Jahr zusätzlich der Monat.

Eine unbenannte Tarifperiode zeigt ihr Zeitfenster einmal. Eine Hochtarif-, Niedertarif- oder
Zeitband-Periode **ohne Zeitfenster** (beide Zeiten leer) gilt für **alle übrigen Zeiten**: Sie
bepreist jede Stunde, die die anderen Tarifperioden ihrer Monate und Wochentage nicht abdecken,
sodass «HT Mo–Fr 07:00–21:00, NT der Rest» nur das HT-Fenster braucht. Pro Saison und Wochentag kann
dies nur eine Tarifperiode tun.

Stunden, die keine Tarifperiode abdeckt und keine solche Rest-Periode auffängt, werden als eine der
anderen Tarifperioden dieser Saison abgerechnet (oder des Tarifs, falls keine Saison passt). Der
Detailbereich und das Formular nennen die betroffenen Stunden und die Tarifperiode, als die sie
abgerechnet werden — z. B. *Keine Tarifperiode deckt 00:00–07:00, 21:00–24:00; 07:00–21:00 · Sa–So
ab. Diese Stunden werden als Hochtarif (HT) 07:00–21:00 zu CHF 0.295/kWh abgerechnet* — und warnen,
wenn mehr als eine Tarifperiode dieselbe Stunde trifft (der erste Treffer gilt).
Ist die Reihenfolge noch offen, prüfen Sie den Ersatzpreis nach dem Speichern.

Verwalter können unter der Warnung **Tarifperiode für diese Stunden hinzufügen** wählen und dann
einen Preis eingeben: Das Formular wählt die Wochentage und Monate mit Lücke vor und lässt die
Zeiten leer, sodass die Tarifperiode alle übrigen Stunden bepreist. Die Schaltfläche wird nicht
angeboten, wenn eine solche Tarifperiode mit einer anderen ohne Zeiten kollidieren würde; legen Sie
sie dann manuell an oder passen Sie sie an. Während des Ausfüllens zeigt das Formular, ob alle
Tarifperioden zusammen jede Stunde des Jahres abdecken. Eine Version von wenigen Wochen wird nur
gegen die Tage geprüft, die sie enthalten kann.

Warnungen neben dem Namen weisen auf eine Lücke zwischen Versionen, einen fehlgeschlagenen
Preisabruf oder **Stunden ohne Tarifperiode** hin — manche Stunden des Jahres haben keine eigene
Tarifperiode und werden zur Fallback-Periode abgerechnet (siehe unten). Zeilen unter **Beendete
Tarife** sind grau, aber lesbar. Klicken Sie auf eine Zeile, um den Detailbereich neben der Liste zu
öffnen, wo **Bearbeiten** und die übrigen Aktionen stehen; aus **Bevorstehend** öffnet sich die
bevorstehende Version. Auf einem schmalen Bildschirm (Smartphone oder kleines Fenster) nimmt der
Detailbereich die ganze Fläche ein und die Liste wird ausgeblendet, bis Sie ihn mit **X** oder der **Zurück**-Schaltfläche
des Browsers schliessen.

Die Liste wartet, bis die gewählte Gemeinschaft geladen ist. Schlägt das Laden fehl, nutzen Sie **Erneut
versuchen**; eine fehlgeschlagene Aktualisierung behält den geladenen Bereich und Ihren offenen
Entwurf bei.

## Tarifdaten für eine Abrechnungsperiode vergleichen

Scrollen Sie unter **Tarifbestandteile** unter die Liste zu **Gültigkeit pro Abrechnungsperiode**.
Das Diagramm folgt der aktuellen Abrechnungsperiode nach Schweizer Zeit, bis Sie eine Periode wählen.
Nutzen Sie die Pfeile zum Wechseln oder wählen Sie eine kürzliche Periode aus dem Menü. Die Liste
oben bleibt unverändert.

Jeder Tarif hat einen eigenen Balken, sodass Sie eine fehlende Abgabe auch dann erkennen, wenn eine
andere Abgabe weiterläuft. Streifen und die Beschriftung **Lücke** markieren Daten zwischen
Versionen. Leerer Raum vor Start oder nach Ende eines Tarifs ist normal. Scrollen Sie seitwärts,
wenn die Balken mehr Platz für kurze Versionen brauchen.

Wählen Sie einen unterstrichenen Namen oder Zeitraum, um Preise und Tarifperioden dieser Version zu
prüfen. Füllt eine Lücke die gesamte Periode, öffnet **Vorherige Version anzeigen** die letzte
Version vor der Lücke.

## Tarif erstellen

**Verwalter** erstellen Tarife unter **Tarife**.

Beim Wechsel der Gemeinschaft fragt openZEV zuerst nach, wenn ein Tarifformular ungespeicherte
Änderungen enthält oder ein Speichervorgang läuft. Ein Gemeinschaftswechsel oder der Verlust von
Schreibrechten schliesst den offenen Tarifbereich, sein Formular sowie allfällige Importdialoge oder
Löschbestätigungen.

Die Formulare zum Erstellen und Ändern von Tarifen öffnen sich im Detailbereich genau dort, wo Sie
den Tarif betrachtet haben; die Liste bleibt daneben stehen. Verlassen Sie ein Formular mit
ungespeicherten Eingaben — **X**, **Abbrechen**, **Escape**, Browser-**Zurück**, Wahl eines anderen
Tarifs oder einer anderen Version oder Neuladen —, fragt openZEV, ob sie verworfen werden sollen; **Weiter
bearbeiten** lässt Ihre Eingaben und Auswahl unverändert.

1. Klicken Sie auf **Neuer Tarif**
2. Geben Sie die Details ein:
   - **Name** — Bezeichnung des Tarifs, auf Rechnungszeilen gedruckt (z. B. «Lokal Solar»)
   - **Kategorie**, **Abrechnungsmodus** und — bei kWh-Tarifen — **Energietyp** (siehe oben)
   - **Notizen** (optional)

3. Setzen Sie die **Gültigkeitsdauer**:
   - **Gültig ab** — Startdatum
   - **Gültig bis** — Enddatum (für laufenden Tarif leer lassen)

   > **Tipp:** Lassen Sie **Gültig bis** leer. Wenn sich der Preis ändert, erstellen Sie mit
   > **Preisänderung planen** eine neue Version desselben Tarifs. Siehe
   > [Tarifversionen](#tarifversionen).

4. Konfigurieren Sie den Preis: den [festen Produzentenanteil](#fester-produzentenanteil), den
   Fixbetrag für eine Gebühr, den **anfänglichen Prozentsatz** für einen Prozenttarif (der Tarif
   startet mit einer flachen Tarifperiode zu diesem Prozentsatz — später können Sie sie in
   Zeitbänder aufteilen, siehe
   [Prozentsatz der Energietarife](#prozentsatz-der-energietarife)) oder — bei einem kWh-Tarif —
   eine [dynamische Preisquelle](#dynamische-tarife), falls vorhanden

5. Für einen Tarif **Nach Energie** ohne dynamische Quelle fügen Sie seine **Tarifperioden** direkt
   im Formular hinzu. Wählen Sie **Tarifperiode hinzufügen** und geben Sie Preis und Monate an.
   Ausser beim **Einheitstarif** können Sie auch Wochentage und Zeiten wählen.
   Wählen Sie **Tarifperiode übernehmen**. Das Formular warnt vor Stunden ohne Tarifperiode
   (siehe [Tarifperioden](#tarifperioden))

   ![Erstellungsformular mit einer HT- und einer NT-Tarifperiode vor dem Speichern](../screenshots/07f-tariff-create-bands.png)

6. Klicken Sie auf **Tarif erstellen**; Tarif und alle Tarifperioden werden gemeinsam erstellt —
   oder bei Ablehnung einer Periode durch den Server gar nicht. Die abgelehnte Tarifperiode wird mit
   dem Grund in der Liste markiert; korrigieren Sie sie und speichern Sie erneut. Der neue Tarif
   öffnet sich im Detailbereich.

   Ein ohne Tarifperiode erstellter kWh-Tarif bepreist nichts, bis Sie später eine
   [Tarifperiode](#tarifperioden) hinzufügen; ein Prozenttarif startet mit seiner einen
   Einheitstarif-Periode und nimmt später weitere auf.

## Tarife vom Netzbetreiber importieren

Schweizer Netzbetreiber veröffentlichen ihre Tarife jedes Jahr in maschinenlesbarer Form (Art. 7b
StromVV). Statt die Preise des nächsten Jahres von Hand abzutippen, verweisen Sie openZEV auf diese
Datei, und es zeigt Ihnen genau, was erstellt würde.

### Import ausführen

1. Öffnen Sie **Tarife** und klicken Sie auf **Vom Netzbetreiber importieren**.
2. Fügen Sie die **URL der Tarifdatei** ein — meist eine `.json`-Datei von der Tarifseite Ihres
   Netzbetreibers. Haben Sie sie unter **Einstellungen → Netzanschluss → URL der Tarifdatei**
   gespeichert, ist sie bereits vorausgefüllt.
3. Klicken Sie auf **Datei einlesen**. **Zu diesem Zeitpunkt wird noch nichts gespeichert.** Sie
   erhalten eine Tabelle mit allem, was das Dokument anbietet, samt **Status** je Zeile.
4. Haken Sie an, was Sie möchten. **Standardtarife auswählen** markiert nur, was der Betreiber
   selbst als Standardprodukt kennzeichnet — ein Dokument kann 35 Zeilen enthalten, wenn Ihre
   Gemeinschaft vier braucht, daher wird nichts pauschal vorab angehakt. Deckt das Dokument mehrere
   Jahre ab — Betreiber veröffentlichen oft die Preise des nächsten Jahres neben den aktuellen —,
   wählen Sie im Jahresfilter ein Jahr, um nur die darin gültigen Tarife zu sehen. Ein Jahreswechsel
   setzt die Häkchen auf die Standardtarife dieses Jahres zurück.
5. Klicken Sie auf **N Tarife importieren**.

Lassen Sie **Adresse für die Tarife des nächsten Jahres merken** angehakt, damit die URL am ZEV
gespeichert wird und die Aktualisierung im nächsten Jahr mit einem Klick gelingt.

### Ihre Auswahl mit ElCom vergleichen

Die Vorschau vergleicht Ihre Auswahl mit dem [von der ElCom veröffentlichten Preis](https://energy.ld.admin.ch/elcom/electricityprice)
des Standardprodukts Ihres Netzbetreibers für das Verbrauchsprofil H4 in Ihrer Gemeinde.
Monatliche Grundpreise werden auf 4'500 kWh pro Jahr verteilt.
Beide Preise sind ohne MWST und Messung.

Die Zuschlagsprüfung vergleicht Energie- und Netzkosten ohne regionale Abgaben. Eine Lücke nahe dem
eidgenössischen Netzzuschlag jenes Jahres kann bedeuten, dass er im Netzpreis fehlt. Die Vorschau
verändert importierte Preise nie.

Der Vergleich benötigt einen passenden Betreiber, eine Postleitzahl und ein Tarifjahr mit
uneingeschränkten Einheitstarifen für das ganze Jahr.

### Ein veröffentlichter Tarif kann zu zwei Tarifen werden

Ein veröffentlichter Tarif enthält oft sowohl einen monatlichen **Grundpreis** als auch einen **Arbeitspreis**
pro kWh. Ein openZEV-Tarif wird entweder nach dem einen oder dem anderen abgerechnet, nie nach
beidem; daher wird ein solcher Eintrag als **zwei Tarife** importiert:

```
Netznutzung Basis (Grundpreis)     CHF 7.00/Monat
Netznutzung Basis (Arbeitspreis)   CHF 0.284/kWh
```

openZEV ergänzt den Tarifnamen beim Import um «Grundpreis» oder «Arbeitspreis». Diese Zusätze
erscheinen auch auf den Rechnungszeilen.

### Abrechnungsart einer Gebühr wählen

Das Dokument sagt, ein Grundpreis betrage CHF pro Monat. Es kann nicht wissen, *wer* ihn zahlt — das
hängt davon ab, wie Ihre Gemeinschaft zum Netzbetreiber steht. Jede Gebührenzeile hat daher ein
Auswahlfeld **Verrechnet als**, und die Wahl liegt bei Ihnen:

| Verrechnet als | Wann richtig |
| --- | --- |
| **Monatsgebühr, auf die Teilnehmer aufgeteilt** *(Standard)* | Der übliche ZEV: Der Betreiber stellt den Anschluss der Gemeinschaft einmal in Rechnung, und die Gebühr wird auf die Teilnehmer aufgeteilt |
| **Monatliche Gebühr** | Jeder Teilnehmer zahlt den vollen Betrag, etwa für individuelle Verwaltungskosten |
| **Monatliche Gebühr pro Messpunkt** | Eine Gebühr pro Messpunkt — typischerweise eine Messgebühr |

Wählt man dies falsch, wird derselbe Anschluss mehrfach abgerechnet; das Auswahlfeld rät daher nie
über den Standard hinaus.

### Bedeutung der Statuswerte

| Status | Bedeutung | Importiert? |
| --- | --- | --- |
| **Neu** | In dieser Gemeinschaft existiert noch nichts Vergleichbares | Ja |
| **Neue Version** | Sie haben diesen Tarif bereits; das Dokument enthält einen späteren Preis. Siehe [Tarifversionen](#tarifversionen) | Ja |
| **Bereits importiert** | Zu diesem Datum beginnt bereits eine Version, etwa aus einem früheren Import | Nein |
| **Namenskonflikt** | Ein Tarif dieses Namens existiert, meint aber etwas anderes (andere Kategorie oder Energietyp), was sich nicht automatisch zusammenführen lässt | Nein |
| **Nicht unterstützt** | Der Eintrag lässt sich nicht abbilden — die Zeile nennt den Grund | Nein |

Nur Zeilen mit Status **Neu** oder **Neue Version** können angehakt werden.

### Dokument des nächsten Jahres importieren

Erneutes Importieren ist der normale jährliche Ablauf und lässt sich gefahrlos zweimal ausführen:

- Bereits importierte Zeilen erscheinen als **Bereits importiert** und bleiben unangetastet. Nichts
  wird überschrieben.
- Ein neuerer Preis erscheint als **Neue Version**. Würde sich die bestehende Version überschneiden,
  endet sie am Tag vor dem Start der neuen.
- **Wenn Sie einen Tarif nach dem Import umbenannt haben**, landet die neue Version trotzdem darin.
  openZEV speichert, aus welchem veröffentlichten Preis jeder Tarif stammt, erkennt Ihren
  umbenannten Tarif wieder, schreibt *Wird zu «Ihr Name» hinzugefügt* und behält Ihren Namen bei.
- **Ihre gewählte Abrechnungsart einer Gebühr wird gemerkt.** Das Dokument des nächsten Jahres
  schlägt zwar erneut den Standard vor, der Import gleicht ihn aber mit Ihrer früheren Entscheidung
  ab, statt die Zeile abzulehnen.

### Monatliche Netzleistung

Wählen Sie beim Import den **Leistungspreis** selbst oder erfassen Sie bei den
Netzentgelten die monatliche Netzleistung. Öffnen Sie für jeden abgeschlossenen
Schweizer Kalendermonat **Monatsleistung prüfen**. Massgebend sind die Bedingungen
und die Nettorechnung des Netzbetreibers. Bei CHF 7/kW, einer Spitze von 18 kW
und einem Minimum von 30 kW entstehen CHF 210.

Verwenden Sie die gemessene Spitze des Netzbetreibers oder eine vollständige CSV
des Bezugs am physischen oder virtuellen Anschluss. Geben Sie den Intervallbeginn
mit Zeitversatz an, auch für beide Herbststunden. Beispiel nach der Kopfzeile
`C1,2026-01-01T00:00+01:00,1.25,measured`. Verwenden Sie `substitute` nur für
freigegebene Ersatzwerte. Bewahren Sie den Export auf. Die Summe der internen
Zähler eignet sich nicht als Ersatz.

Ein Monatspreis kann eine Jahresspitze, Zeitfenster oder einen Freibetrag
enthalten. Lassen Sie diese Produkte abgewählt. Die Verwaltung bestätigt
die Verteilung nach Netzbezug nur, wenn kein anderer Tarif diese Kosten
enthält. Fragen Sie bei Rundungsdifferenzen nach den genauen Messwerten.

Prüfen Sie nach Korrekturen den ganzen Monat, auch für ausgezogene Personen.
Stornieren Sie betroffene offene Rechnungen oder schreiben Sie bezahlte
vollständig gut. Prüfen Sie die Vorschau erneut, bestätigen Sie den Monat
und erstellen Sie betroffene Entwürfe neu. Bestätigen Sie nach einem
Transfer jeden Monat mit derselben Anschluss-ID erneut. Eine geänderte
Rechnungsreferenz allein lässt ausgestellte Rechnungen unverändert.
Erstellen Sie Entwürfe mit den alten Angaben neu.

### Was nicht importiert wird

Folgendes wird in der Vorschau gemeldet statt stillschweigend übersprungen — eine nicht
importierbare Zeile nennt immer den Grund:

- In der Datei als jährlich, kapazitätsbezogen, saisonal oder zeitlich eingeschränkt ausgewiesene Leistungspreise.
- **Blindenergiegebühren** (CHF/kVarh).
- **Rückerstattungen der Netznutzung für Speicher.**
- Ein **dynamischer Tarif ohne abrufbare URL** oder ein Bestandteil ohne abrechenbaren Energiewert
  in CHF/kWh. V2-Messbestandteile werden unterstützt, sofern sie einen Energiepreis veröffentlichen.
- Preise in nicht abrechenbaren Einheiten — ein Energiepreis nicht in CHF/kWh oder ein Grundpreis
  nicht in CHF/Monat — sowie negative Preise.

Ist ein veröffentlichter Preis genauer als openZEV speichert, wird er gerundet und die Zeile weist
darauf hin.

### Dynamische Tarife

Manche Betreiber veröffentlichen gar keinen Fixpreis mehr — sie veröffentlichen eine URL, die jede
Viertelstunde einen neuen Preis liefert. Beim Import eines solchen Tarifs wird er mit dieser
Preisquelle statt mit festen Tarifperioden verknüpft; openZEV ruft sie planmässig ab und bepreist
jeden Messwert zum jeweiligen Preis der Reihe, einschliesslich negativer Preise.

![Detailbereich eines dynamischen Tarifs mit Angaben zur Quelle](../screenshots/07d-tariff-dynamic-source.png)

- Die Importvorschau markiert eine dynamische Zeile mit dem Badge **Dynamisch** und zeigt die
  Abruf-URL statt einer Preisliste — es gibt noch nichts aufzulisten.
- Das Dokument nennt nie, welches *Produkt* die Quelle nutzen soll (ein Betreiber wie Groupe E
  veröffentlicht mehrere mit deutlich unterschiedlichen Preisen). Geben Sie den richtigen
  Produktnamen vor dem Import in der Vorschau ein. Ein leer gelassenes sichtbares Produktfeld
  bestätigt ausdrücklich den Standardwert des Endpunkts. Durch die Erkennung zurückgegebene
  V2-Produktnamen werden bei der Quelle gespeichert.
- Auf der Tarifseite zeigt ein dynamischer Tarif **Dynamisch, Durchschnitt** und unter **Gilt** die
  Daten, die der Durchschnitt abdeckt (die letzten 30 Tage), neben dem Durchschnittspreis. Diese
  Daten sind nicht die Gültigkeit des Tarifs, welche die Spalte **Gültig** zeigt. Schlug der letzte
  geplante Abruf der Quelle fehl, erscheint **Preisabruf fehlgeschlagen** neben dem Namen, mit der
  Fehlerursache im Tooltip.
- Sie können einen normalen Energietarif im Bearbeitungsformular auch manuell mit einer bestehenden
  dynamischen Quelle verknüpfen — praktisch, sobald eine Quelle bereits durch einen früheren Import
  angelegt wurde.

Verwalter können im Energietarif-Formular eine bestehende geteilte Quelle wählen oder eine neue
anlegen. Einsicht-Rollen können verknüpfte Quellen und den Preisverlauf einsehen. Klicken Sie auf
einen dynamischen Tarif, um Quellennamen, Abrufstatus und letzten erfolgreichen Abruf sowie
Endpunkt, Protokoll, Produkt, gespeicherte Abdeckung und Nutzung zu sehen. Die Nutzungszähler
umfassen die gesamte Plattform.

Unter der Quelle zeigt der Bereich die abgerufenen Preise der letzten 30 Tage innerhalb der
Tarifgültigkeit als Diagramm. Je nach Breite erscheinen bis zu sechs Daten in Schweizer Zeit. Hat
die Quelle **keinen Preis für bereits vergangene Zeit**, nennt die Zusammenfassung die Daten (z. B. *Keine
Preise für 03.10.2026 – 05.10.2026*). Das Diagramm schattiert diese Abschnitte rot und unterbricht
dort die Linie. Die Rechnungserstellung stoppt für eine Periode mit fehlendem Preis; rufen Sie die
Preise erneut ab oder warten Sie, bis sie vorliegen. Zukünftige Daten werden nicht gemeldet, da
Preise eventuell noch nicht veröffentlicht sind. Ändern Sie den Zeitraum über dem Diagramm, um
weiter zurückzublicken. Liegen Preise für den Zeitraum vor, öffnen Sie über **Abgerufene
Intervallpreise** die Statistik und die Intervalltabelle mit zwölf Zeilen pro Seite.
Nutzen Sie die Pfeile unter der Tabelle oder geben Sie eine Seitenzahl ein und drücken Sie
**Los**, um zu einem späteren Intervall zu springen. Der Diagramm-Tooltip zeigt Intervallpreise auf fünf
Nachkommastellen, z. B. `CHF 0.08450/kWh`. Administratoren können über **Quelle in der
Plattformverwaltung öffnen** zur operativen Zeile wechseln; Verwalter legen Quellen im Tarifformular
an und nutzen sie weiter.

### Den Preis eines dynamischen Tarifs lesen

Der abgerufene Preis eines Betreibers kann sich jede Viertelstunde ändern; daher zeigt die
Tarifseite einen **repräsentativen Durchschnitt** statt eines festen Satzes: `Ø CHF 0.123/kWh`, mit
einem Tooltip zum Referenzfenster. Er ist über die letzten 30 Tage innerhalb der Tarifgültigkeit
nach Intervalldauer gewichtet — kein Fixpreis, worauf Vertrag und Tarifübersicht in einer Fussnote
hinweisen.

Für die Quartalsreihe veröffentlicht das BFE den Referenzmarktpreis spätestens am zehnten Arbeitstag
nach Quartalsende um 12 Uhr. Der 30-Tage-Durchschnitt endet am letzten Tag mit vollständigen
Preisen. Die Daten neben dem Durchschnitt zeigen den abgedeckten Zeitraum.

Für die
[Einspeisung mit gesetzlicher Prämie](#einspeisung-mit-gesetzlicher-prämie)
lesen Sie Quartal und Daten neben dem Durchschnitt. Der Durchschnitt deckt ein Quartal innerhalb der
Tarifgültigkeit ab und enthält die Prämie jenes Quartals. Der Preisverlauf zeigt die Marktpreise vor
der Prämie. Die Rechnung verwendet die in jedem Intervall tatsächlich eingespeiste Menge, sodass der
realisierte Satz vom zeitgewichteten Durchschnitt auf der Tarifseite abweichen kann.

Bei einem Prozenttarif nutzt die Basis Netztarife und Preise von heute, begrenzt auf die Gültigkeit
der angezeigten Version. Eine historische Prozentversion nutzt daher ihre historische Basis, nicht
den neuesten Durchschnitt eines laufenden Netztarifs.

- **Teilweise** bedeutet, dass das Fenster Lücken hat; der Durchschnitt umfasst nur die abgerufenen
  Werte.
- **Kein Preis verfügbar** bedeutet, auch beim Netzpreis als Basis eines Prozenttarifs, dass für das
  Fenster nichts abgerufen wurde. Es wird keine Ersatzzahl angezeigt, und ein darauf aufbauender
  Prozenttarif hat ebenfalls keine Basis — eine Teilsumme würde den Satz zu tief darstellen.

Rechnungen verlangen einen Preis für das gesamte Messwertintervall. Ein Stundenmesswert kann etwa
einen Stundenpreis oder vier lückenlose Viertelstundenpreise mit demselben abgerechneten Satz
nutzen. Die
[Einspeisung mit gesetzlicher Prämie](#einspeisung-mit-gesetzlicher-prämie)
verlangt immer 15-Minuten-Messwerte. Ändert sich der Preis während des Messwerts, importieren Sie
Messwerte passend zu den Preiswechseln. Fehlt für einen Teil des Intervalls ein Preis, aktualisieren
Sie die Quelle oder warten Sie auf die Veröffentlichung. Sind keine feineren Messwerte verfügbar,
nutzen Sie einen zu Ihren Messwerten kompatiblen Tarif.

Die Tarifbereitschaft prüft die Preisabdeckung. Bei gesetzlicher Prämie prüft sie
zusätzlich die Abrechnungsbestätigung und die Messwertintervalle. Die Rechnungserstellung prüft den
Preis für jeden Messwert. openZEV prüft die ungerundeten Energieanteile, bevor es einen Batch
einreiht. Selbst wenn Gesamtproduktion und -verbrauch übereinstimmen, kann ein Teilnehmer einen
kleinen Netzanteil haben, der einen Preis braucht, auf der Rechnung aber auf null gerundet wird. Ein
fehlender Einspeisepreis blockiert die Abrechnung, wenn ein Teilnehmer Energie einspeist. Ein fester
Produzentenanteil braucht die Grundvergütung zudem immer, wenn Lokalenergie geteilt wird, auch ohne
Einspeisung.

### Einspeisung zum BFE-Referenzmarktpreis

Nutzen Sie dieses Modell, wenn Ihr Betreiber **den höheren Wert** aus einem garantierten
Mindestpreis und dem eidgenössischen Referenzmarktpreis für die Periode zahlt. Prüfen Sie Produkt
und Gültigkeitsdatum in Ihrer Vereinbarung. Für einen 15-Minuten-Marktpreis mit Quartalsprämie siehe
[Einspeisung mit gesetzlicher Prämie](#einspeisung-mit-gesetzlicher-prämie).

Die Einrichtung erfolgt in zwei Schritten:

1. **Referenzpreis als Quelle hinzufügen.** Wählen Sie im Dialog für dynamische Quellen die Art **BFE-Referenzmarktpreis**
   statt eines Betreiber-Endpunkts. Wählen Sie die Reihe, die zum Meldeintervall Ihrer Anlage passt
   (**vierteljährlich** oder **monatlich**), und die **Technologie** (Photovoltaik für einen Dach-ZEV). Es ist
   keine URL einzugeben und nichts abzufragen: openZEV lädt die Bundespublikation herunter und
   speichert ihre gesamte Historie bis zurück zu Q3 2023 sofort beim Speichern.
2. **Einen Einspeisetarif damit verknüpfen und das Minimum eingeben.** Bei einem Einspeisetarif mit
   dieser Quelle zeigt das Formular **Mindestpreis (CHF/kWh)**. Lassen Sie es leer, falls Ihr
   Betreiber den reinen Referenzpreis zahlt.

Jede eingespeiste kWh wird dann zum jeweils höheren Wert vergütet. Die Tarifseite zeigt den
Referenzdurchschnitt mit `min. CHF 0.080/kWh` daneben (bis zu fünf Nachkommastellen wie eingegeben;
der Preisverlauf-Hinweis zeigt das Minimum genauso), und die Tarifübersichts-PDF druckt den Satz
zusammen mit dem garantierten Minimum.

- **Bei der Quartalsreihe warten Sie mit der Abrechnung, bis das BFE den Quartalspreis veröffentlicht
  hat.** Bis dahin zeigt die Vorprüfung die betroffenen Tage an und openZEV blockiert die
  Rechnungserstellung. Eine vorläufige Abrechnung zum Minimum könnte Produzenten benachteiligen,
  wenn der Referenzpreis höher ausfällt.
- Das Minimum ist Teil einer Tarif-*Version*. Eine Neuverhandlung bedeutet eine neue Version ab dem
  Änderungsdatum, genau wie bei jedem anderen Preis.
- Die Zahlen sind offene Bundesdaten (`Opendata BY`). Eine Weiterverwendung ausserhalb von openZEV —
  etwa in einem Newsletter oder eigenen Bericht — erfordert die Quellenangabe: Bundesamt für Energie
  (BFE).

### Einspeisung mit gesetzlicher Prämie

> **Vorschau.** Die Abrechnung mit BFE-Viertelstundenpreisen bleibt bis zum
> offiziellen Import und zur Prüfung der Abrechnung gesperrt. Auch nach einer
> Wiederherstellung bleiben Abrechnung und Freigabe betroffener Entwürfe gesperrt.
> Referenzmarktpreise und Prognosen können die Viertelstundenpreise nicht ersetzen.

Verwenden Sie den vereinbarten Tarif, falls Netzbetreiber und Produzent einen Satz festgelegt haben.
Ohne Vereinbarung gilt ab 1. Januar 2027 der Schweizer Day-Ahead-Marktpreis für das jeweilige
Einspeiseintervall. Anlagen ohne intelligentes Messsystem am 1. Januar 2027 behalten den
[vierteljährlichen Referenzpreis mit Minimum](#einspeisung-zum-bfe-referenzmarktpreis) bis zum
Zählereinbau, längstens bis 31. Dezember 2027.

**Prüfen Sie zuerst, wer die Zahlung erhält.** Nutzen Sie diesen Tarif nur, wenn der Netzbetreiber
zugestimmt hat, an den ZEV zu zahlen, dieselbe Technologie und Minimalvergütung für alle erfassten
Anlagen gelten und die Produzenten mit der Aufteilung durch openZEV einverstanden sind. Zahlt der
Betreiber direkt an einen Produzenten, würde eine Gutschrift hier doppelt vergüten.

Bei **Marktpreis plus gesetzliche Prämie** erhält jedes 15-Minuten-Intervall seinen eigenen
Marktpreis plus dieselbe Prämie pro kWh über das gesamte Quartal. Die Prämie ist die gesetzliche
Minimalvergütung abzüglich des Quartals-Referenzpreises, mindestens null. Sie wird nach Quartalsende
berechnet und garantiert das Minimum nicht für jede Viertelstunde. Halten Sie allfällige vereinbarte
Zuschläge getrennt von der Minimalvergütung.

![Beispiel-Solar-Einspeisetarif mit BFE-Marktpreis, Quartalsreferenz Solar und Minimalvergütung](../screenshots/07h-tariff-feed-in-premium.png)

1. Wählen Sie unter **Neuer Tarif** **Nach Energie (kWh)** und setzen den **Energietyp** auf **Einspeisung**.
   Wählen Sie über der Quellenauswahl **Marktpreis plus gesetzliche Prämie**.
2. Wählen Sie die BFE-**Marktpreisquelle** für die 15-Minuten-Preise.
3. Wählen Sie unter **BFE-Referenzmarktpreis (vierteljährlich)** **Photovoltaik** oder **Wasserkraft**
   für Ihre Anlage. Fehlt die Technologie, wählen Sie **Quartalsreferenz hinzufügen**, geben eine
   Anzeige-Bezeichnung ein, wählen die Technologie und speichern.
4. Geben Sie die geprüfte **Minimalvergütung (CHF/kWh)** direkt ein oder nutzen Sie den optionalen
   Rechner darunter. Der Wechsel zur Prämienbepreisung löscht eine allfällige vertragliche
   Untergrenze. Prüfen Sie den vorgeschlagenen Betrag gegen die Bedingungen des Netzbetreibers und
   passen Sie ihn bei Bedarf an.
5. Setzen Sie die Daten und bestätigen Sie die Vereinbarung vor jedem Speichern, auch bei
   Bearbeitungen, Kopien und neuen Versionen. Eine Änderung der Minimalvergütung oder einer Quelle
   löscht das Häkchen.

**Minimalvergütung berechnen.** Prüfen Sie jede anerkannte Anlage separat, bevor Sie einen
gemeinsamen Satz anwenden. openZEV speichert nur die Minimalvergütung, auf fünf Nachkommastellen.

| Anlage | Einzugeben | Vorgeschlagene Minimalvergütung in CHF/kWh |
|---|---|---|
| Solar unter 30 kWp | Vorderseitige DC-Spitzenleistung in kWp | 0.06000 |
| Solar von 30 bis unter 150 kWp | Dieselbe DC-Leistung und ob die Anlage einen Teil ihrer Produktion selbst verbraucht | Mit Eigenverbrauch: 1.80 geteilt durch kWp. Bei Volleinspeisung: 0.06200 |
| Wasserkraft unter 150 kW | Mittlere mechanische Bruttoleistung in kW | 0.12000 |

Beispielsweise ergibt eine 70-kWp-Solaranlage mit Eigenverbrauch CHF 0.02571/kWh. Ab 150 kW lehnt
der Rechner die Prämienbepreisung ab. Für den reinen Marktpreis wählen Sie **Abgerufener Preis,
optionaler Mindestpreis**, wählen die Marktpreisquelle und lassen den Mindestpreis leer. Der Wechsel
auf dieses Modell löscht die Quartalsreferenz. Ein im Feld belassenes Minimum wirkt als
Preisuntergrenze.

Ein Prämientarif zahlt die **Grundvergütung**. Beenden Sie den vorherigen Grundtarif am Tag vor dem
Start des neuen.

#### Festen Zuschlag für eingespeisten Strom hinzufügen

Legen Sie pro Zuschlag einen eigenen Tarif an, z. B. für Herkunftsnachweise (HKN). Prüfen Sie vor
der Wahl eines Einheitstarifs, ob er auch bei negativen Preisen gilt.

1. Wählen Sie **Neuer Tarif**, vergeben Sie einen eindeutigen Namen wie **HKN** und wählen **Nach
   Energie (kWh)** sowie **Einspeisung**.
2. Lassen Sie **Abgerufener Preis, optionaler Mindestpreis** ausgewählt und wählen **Feste
   Tarifperioden verwenden**. Setzen Sie den **Vergütungsanteil** auf **Zuschlag**.
3. Setzen Sie die Daten, an denen der Zuschlag gilt. Wählen Sie **Tarifperiode hinzufügen** und **Einheitstarif**.
   Für 2 Rp./kWh geben Sie **0.02** in CHF/kWh ein. Wählen Sie **Tarifperiode übernehmen** und
   speichern Sie.

Bei einer Minimalvergütung von 6 Rp./kWh und einer Quartalsreferenz von 4 Rp./kWh beträgt die Prämie
2 Rp./kWh. Bei einem Marktpreis von 3 Rp./kWh erhält der Produzent **3 + 2 + 2 = 7 Rp./kWh**
(Marktpreis + Prämie + HKN-Zuschlag). Der Zuschlag bleibt bei 2 Rp./kWh, auch wenn sich der
Marktpreis ändert.

Der Abrechnungsmodus **Prozentsatz der Energietarife** bezieht sich auf Netzenergiepreise.
Damit können Sie keinen Prozentsatz der Einspeisevergütung festlegen.

#### Prämientarif ändern und abrechnen

Nutzen Sie **Preisänderung planen**, um zum vereinbarten Datum von festen Sätzen oder einem
Betreiberpreis umzustellen. Wählen Sie Marktpreis und Quartalsreferenz für die neue Version. Frühere
Preise bleiben unverändert. **Duplizieren** lässt das Original aktiv; beenden Sie den ursprünglichen
Grundtarif also, bevor die Kopie startet. Der Wechsel zurück auf **Abgerufener Preis, optionaler
Mindestpreis** stellt die ursprünglichen Tarifperioden oder die ursprüngliche Quelle wieder her.
Prüfen Sie die Untergrenze, besonders wenn dieselbe Marktquelle gewählt bleibt.

Sie können eine bestätigte Version speichern, auch wenn die vorherige unbestätigt ist. Bestätigen
Sie die vorherige Version separat, bevor Sie deren Periode abrechnen.

Eine Korrektur kann eine deaktivierte Marktquelle behalten. Für eine neue Version oder ein Duplikat
wählen Sie eine aktive Quelle oder bitten Ihren Plattform-Administrator um Hilfe. Eine deaktivierte
Quartalsreferenz behält ihre gespeicherten Preise und stoppt automatische Aktualisierungen.

Für die Abrechnung importieren Sie die originalen 15-Minuten-Verbrauchs- und Produktionsmesswerte
für den gesamten ZEV, einschliesslich Zählern ohne Zuweisung, die zu den Gemeinschaftssummen
beitragen. Beide Preise müssen vor der Abrechnung verfügbar sein. Siehe
[Abrechnungsbereitschaft](09-invoice-management.md#abrechnungsaufgaben-nach-periode-übersicht) für
fehlende Preise oder Messwerte.

### Eine Preisquelle betreiben (Administratoren)

Quellen liegen unter **Plattform → Übersicht → Dynamische Preise** und werden über Gemeinschaften
hinweg geteilt: Zwei ZEVs mit demselben Betreiberprodukt rufen gemeinsam einmal ab.

- **Status** ist `In Ordnung`, `Fehlgeschlagen` (mit nutzersicherer Fehlerursache),
  `Noch nicht abgerufen` oder `Deaktiviert`. Eine Quelle mit einem ungelösten älteren Fenster zeigt
  `Wiederholung ab <Datum>` — den frühesten Bereich, den eine Aktualisierung noch füllen muss.
- **Deaktivieren** Sie einen toten Endpunkt über den Schalter **Geplante Abrufe aktivieren**, statt
  ihn zu löschen: Gespeicherte Preise bleiben als Abrechnungsnachweis erhalten, der Zeitplan
  überspringt ihn, und der Tarif rechnet weiterhin aus der Historie ab.
- Aktualisierungen laufen **alle 4 Stunden** für gestern → zwei Tage voraus (Betreiber
  veröffentlichen untertags neu; Day-Ahead-Preise kommen nachmittags). Eine neue aktive Quelle ruft
  zusätzlich einmalig direkt nach dem Import bis zu 400 Tage Historie ab. Deaktivierte Quellen
  starten keine automatischen Abrufe; ein expliziter Administrator-Abruf bleibt möglich. Das
  Reaktivieren einer alten Quelle ruft bei einem geplanten Lauf höchstens 14 Tage ab; nutzen Sie
  Backfill für ältere fehlende Historie.
- **404 ist standardmässig ein Fehler.** Dokumentiert der Betreiber, dass diese URL 404 für eine
  leere Publikation verwendet, kann ein Administrator im Django-Admin **empty_on_not_found** auf der
  Quelle aktivieren. Diese Option behandelt jedes 404 als leer, auch ein entferntes Produkt; prüfen
  Sie die URL bei anhaltenden Lücken. Ein erneutes Prüfen der Fähigkeiten behält diese Einstellung
  bei. **410** schlägt immer fehl.

Erklärungen zu Abruffehlern nutzen in Tarifdetails, Status-Tooltips und Quellenverwaltung Ihre
gewählte Oberflächensprache. Ältere gespeicherte Fehler zeigen eventuell eine allgemeine Meldung,
bis der nächste Abruf eine spezifische Ursache erfasst; die Originalmeldung bleibt unter **Technische
Details** verfügbar.

### Eine abgelehnte Preisreihe wiederherstellen

- **BilledPriceChanged:** Ein Betreiber hat einen bereits für eine Rechnung gespeicherten Preis oder
  ein Intervall geändert. Das Original bleibt gespeichert. Prüfen Sie die Veröffentlichung des
  Betreibers und betroffene Rechnungen, bevor Sie Rechnungen korrigieren oder stornieren; erneute
  Versuche können widersprüchliche Abrechnungsnachweise nicht auflösen.
  Auch bei einem fehlgeschlagenen Abruf der **BFE-Referenzmarktpreise** kann
  openZEV andere Quartale speichern. Prüfen Sie die Preisabdeckung und
  vergleichen Sie den strittigen Preis mit den betroffenen Rechnungen.
  Solange eine Rechnung die Preise als Nachweis benötigt, bleiben sie geschützt.
- **PriceIntervalConflict:** Ein Ersatz überlappt oder ist unvollständig. Holen Sie den
  vollständigen noch nicht abgerechneten Bereich nach. Ein vollständiger Ersatz kann die
  Intervallauflösung atomar ändern und dabei abgerechnete historische Intervalle bewahren. Ein
  teilweiser Ersatz mit Preisänderung wird abgelehnt, ohne eine Grenze zu beschneiden. Eine
  preisgleiche Antwort, die an einer Abrufgrenze abgeschnitten ist, erweitert sicher nur den nicht
  abgedeckten Teil und behält die bestehende gespeicherte Grenze. Liefert der Endpunkt das
  vollständige Intervall nicht mehr, behalten Sie die alte Reihe und erstellen eine
  Ersatzquelle/-version für künftige Preise.
- **PriceSeriesConflict:** Der Lauf meldet eine oder mehrere solche Ablehnungen. Unabhängige gültige
  Intervalle wurden möglicherweise gespeichert, die Quelle bleibt aber fehlgeschlagen. Prüfen Sie
  Preisverlauf und ersten gemeldeten Konflikt und wiederholen Sie manuell, sobald die Ursache
  behoben ist. Deterministische Schema-/Produktfehler erfordern ebenfalls eine Konfigurations- oder
  Quellkorrektur; Celery wiederholt sie nicht als Ausfälle.
- **Abgerufene Preise löschen** ist nur verfügbar, solange keine nicht stornierte Rechnung die
  Quelle referenziert. Entwürfe zählen mit. Das Bearbeiten oder Löschen eines Tarifs kann die
  gespeicherte Herkunft seiner Rechnung nicht freigeben. Das Löschen wartet auf laufende
  Rechnungserstellungen mit dieser Quelle, bevor der Schutz erneut geprüft wird.

Das erneute Veröffentlichen derselben Preise in einer anderen Intervallauflösung ist harmlos: die
ursprünglichen Zeilen bleiben als Nachweis erhalten. Stornierte Rechnungen geben den Preisschutz
frei, behalten aber die Quelle selbst; deaktivieren Sie eine veraltete Quelle, statt
Rechnungsherkunft zu löschen. Der Nachweis deckt anwendbare Tariffenster konservativ ab,
einschliesslich Tarifen ohne Rechnungszeile. Von mehreren ZEVs geteilte Quellen serialisieren
Rechnungserstellung und Wartung; eine lange Rechnungstransaktion kann Abruf oder Löschung verzögern.

### Wenn Migration 0014 bestehende Intervalle ablehnt

1. Lassen Sie das vorherige Release bei pausierter Rechnungserstellung und Preisabrufen laufen.
   Erstellen Sie eine Datenbanksicherung, bevor Sie gespeicherte Preise korrigieren.
2. Nutzen Sie die Zeilen-/Quellen-IDs im Fehler, um die betroffene Quelle zu untersuchen. Lesen Sie
   zum Beispiel in `python manage.py shell` nach Import des Modells aus `tariffs.dynamic.models` und
   Setzen von `source_id` auf die gemeldete UUID
   `DynamicPricePoint.objects.filter(source_id=source_id).order_by("valid_from").values("pk", "valid_from", "valid_to", "price_chf_per_kwh")`.
   Bei Fehlern mit ungültigem Bereich, die nur Zeilen-IDs nennen, untersuchen Sie zuerst diese
   Zeilen, um ihre Quelle zu finden.
3. Vergleichen Sie die überlappenden oder umgekehrten Intervalle mit der ursprünglichen
   Veröffentlichung des Betreibers und den aufbewahrten Rechnungen. Führen Sie keine
   Massenlöschung bereits abgerechneter Preisdaten durch und kürzen Sie keine abgerechneten
   Intervalle, um die Migration abzuschliessen. Lassen sich die korrekten historischen Eingangsdaten nicht
   feststellen, behalten Sie die Sicherung und klären Sie die Rechnungsnachweise mit dem Betreiber,
   bevor Sie fortfahren. Es gibt keine allgemein sichere Korrektur.
4. Lassen Sie bei verifizierten, noch nicht abgerechneten Daten den Administrator die geprüfte
   Korrektur bei pausierten Schreibprozessen anwenden. Protokollieren Sie die ursprünglichen Zeilen
   und die Korrektur.
   Wiederholen Sie `python manage.py migrate` (im Produktivbetrieb mit Compose
   `docker compose up -d migrate`). Die Vorabprüfung läuft erneut, bevor Constraints
   hinzugefügt werden. Setzen Sie Jobs erst nach erfolgreicher Migration fort.

Migration 0015 kann ebenso eine Exakt-URL-Quelle ablehnen, die fälschlich
Bereichsabfrage-Unterstützung angibt. Ihr Fehler nennt UUID und URL der Quelle. Prüfen Sie, ob der
Endpunkt wörtlich abgerufen werden muss, setzen Sie `supports_range=False` für diese Quelle und
wiederholen Sie die Migration; ändern Sie weder Quellen-URL noch Tarifidentität.

Version-2-Quellen benötigen einen expliziten Betreiber-Produktnamen, auch wenn der Endpunkt noch
keine Preise veröffentlicht hat. Eine alte leere v2-Quelle muss deaktiviert und durch eine benannte
Quelle ersetzt werden. Fehlende Produkt-Metadaten in einer v2-Antwort sind ein
Anbieter-/Schemafehler und verschieden von einem abweichenden zurückgegebenen Produkt.

Transfers bewahren Rechnungssummen und Quellenherkunft, enthalten aber nicht die ursprünglichen
Preispunkte. Behalten Sie eine Datenbanksicherung, wenn die abgerufenen Abrechnungsgrundlagen
aufbewahrt werden müssen; ein Betreiber veröffentlicht diese Historie möglicherweise nicht mehr.

> **Tipp:** Importieren Sie Preise genau wie veröffentlicht — sie sind ohne MWST. Zahlt Ihre
> Gemeinschaft MWST, die sie nicht als Vorsteuer abziehen kann, stellen Sie die MWST-Behandlung in
> den [ZEV-Einstellungen](02-zev-setup.md#mwst-konfiguration) ein. So vermeiden Sie manuelle
> Anpassungen bei jeder neu importierten Version.

### Prüfungen ausgehender URLs

Tarif-Downloads benötigen öffentliche Adressen. Für jede URL, einschliesslich Weiterleitungen, prüft
openZEV jede Adresse und verbindet sich direkt mit einer davon. Dies gilt für Importe und geplante
Preisaktualisierungen.

Schlägt ein Download nach einem Upgrade fehl, prüfen Sie die
[Einstellungen für ausgehende Proxys](01-getting-started.md#ausgehende-proxys) für jedes
Weiterleitungsziel sowohl auf der App als auch auf dem Worker.

## Energietarif-Typen

### Lokaler Energietarif

Berechnet Energie, die aus der eigenen Produktion des ZEV verbraucht wird.

**Preisoptionen:**
- **Einheitstarif** — Ein einzelner Preis pro kWh (z. B. CHF 0.12/kWh)
- **Zeitabhängig (HT/NT)** — Unterschiedliche Sätze nach Tageszeit
  - HT (Hochtarif) — Spitzenzeiten (z. B. 06:00–22:00)
  - NT (Niedertarif) — Schwachlastzeiten (z. B. 22:00–06:00)

Beispiel:
```
Lokaler Energietarif «Sommer lokal»
├─ HT (06:00–22:00): CHF 0.10/kWh
├─ NT (22:00–06:00): CHF 0.05/kWh
```

### Fester Produzentenanteil

Ein fester Anteil teilt die Differenz zwischen Netzpreis und Einspeisepreis in jedem Intervall mit
geteilter Energie auf. Bei einem Netzpreis von 27.6 Rp./kWh und einem Einspeisepreis von 8 Rp./kWh
ergibt ein Anteil von **50 %** 8 + 9.8 = **17.8 Rp./kWh**. Null Prozent entspricht dem
Einspeisepreis, 100 % dem Netzpreis.

1. Behalten Sie einen Einspeisetarif als Grundvergütung. Markieren Sie separate Vergütungen wie HKN
   als **Zuschlag** und beenden Sie jede andere überschneidende Grundvergütung.
2. Beenden Sie den bisherigen lokalen Energietarif am Tag vor dem Wechsel. Klicken Sie dann auf
   **Neuer Tarif**, wählen Sie die Kategorie **Energie** und den Abrechnungsmodus **Fester
   Produzentenanteil** und geben Sie den Anteil des Produzenten mit höchstens zwei Nachkommastellen
   ein.
3. Aktivieren Sie **Einspeisezuschläge in den Referenzpreis einbeziehen**, wenn dem Produzenten
   diese Vergütungen beim lokalen Verkauf entgehen. Eine HKN-Vergütung von 2 Rp./kWh erhöht den
   Lokalpreis im Beispiel auf **18.8 Rp./kWh**. Jeder aktive Zuschlag zählt und braucht einen Preis.
   Die Vergütung für eingespeiste Energie ändert sich nicht.
4. Lassen Sie **Lokalpreis auf mindestens null begrenzen** ausgeschaltet, wenn negative Preise
   erlaubt sein sollen.
5. Tragen Sie unter **Preisobergrenze (% des Netzpreises)** den gewünschten Prozentsatz ein.
   Bei **100 %** kostet die Lokalenergie nach diesem Tarif höchstens so viel wie die Netzenergie.
   Separate lokale Gebühren kommen hinzu. Lassen Sie das Feld leer, wenn Sie keine Obergrenze wünschen.

Um diese Einstellungen später zu ändern, nutzen Sie **Preisänderung planen**.

Der Netzpreis umfasst direkte Netznutzungsgebühren, Abgaben und Messkosten pro kWh sowie die
Vorsteuer, wenn Ihr ZEV inklusive MWST abrechnet.

Die Obergrenze gilt in jedem Intervall sowohl für den Preis, den Käufer zahlen, als auch für die
Vergütung, die Produzenten erhalten. Bei einem Einspeisepreis von 30 Rp./kWh, einem Netzpreis von
20 Rp./kWh und einem Produzentenanteil von 50 % beträgt der Lokalpreis ohne Obergrenze 25 Rp./kWh,
bei einer Obergrenze von 100 % **20 Rp./kWh** und bei 80 % **16 Rp./kWh**. Ohne Obergrenze kann
auch die Nullgrenze den Lokalpreis über den Netzpreis anheben. Sind beide Grenzen aktiv, hat die
Obergrenze Vorrang. Bei einem negativen Netzpreis ist dann auch der Lokalpreis negativ.

Der Teilnahmevertrag nennt die gewählte Obergrenze oder hält fest, dass keine festgelegt ist.
Prüfen Sie separat, welche Obergrenzen für Ihre Gemeinschaft gelten.

Die Tarifliste zeigt den Durchschnitt des angegebenen Tages, und nur, wenn für den ganzen Tag Preise
vorliegen. Rechnungen verwenden die kWh jedes Intervalls. Prüfen Sie in der **Übersicht**, ob Preise
fehlen: Beide Preise sind auch dann nötig, wenn nichts eingespeist wird. Quartalspreise des BFE
können eine Monatsrechnung bis nach Quartalsende verzögern.

### Netzenergietarif

Berechnet Energie, die aus dem externen Netz bezogen wird (nicht durch lokale Produktion gedeckt).

Üblicherweise höher als der Lokaltarif, um die Netzkosten abzubilden.

Beispiel:
```
Netztarif «Netz 2026»
├─ HT: CHF 0.28/kWh (inkl. Verteilung)
├─ NT: CHF 0.18/kWh
```

### Einspeisetarif

Der Einspeisetarif vergütet den ins öffentliche Netz eingespeisten Überschuss. Für Verkäufe an
andere Teilnehmer des ZEV gilt der Lokaltarif.

Oft tiefer als der Lokaltarif (fördert den Eigenverbrauch der eigenen Produktion).

Beispiel:
```
Einspeisetarif «Solargutschrift»
├─ Einheitstarif: CHF 0.08/kWh
```

### Prozentsatz der Energietarife

Ein Prozenttarif leitet seinen Preis von anderen aktiven Tarifen ab, statt einen festen CHF/kWh-Satz
festzulegen.

Geben Sie einen **Prozentsatz** (0–100 %) ein. openZEV summiert für jedes Intervall die gültigen
Netztarife pro kWh einschliesslich Netznutzung, Abgaben und Messkosten pro kWh. Fixgebühren und
andere Prozenttarife bleiben unberücksichtigt. Der Prozentsatz dieser Summe ergibt den Preis pro kWh.

Rechnet die Gemeinschaft die Vorsteuer in die Preise ein, verwendet ein Lokaltarif der Kategorie
**Energie** den Netzpreis inklusive MWST. Bei 8,1 % MWST und einem Nettonetzpreis von CHF 0.2000/kWh
ergeben 65 % somit CHF 0.1405/kWh statt CHF 0.1300/kWh. Die Rechnung zeigt die Basis mit MWST
(z. B. «65 % von CHF 0.2162/kWh»). Auf die Lokalenergie kommt keine weitere MWST. Fällt auf den
Prozenttarif selbst Vorsteuer an, wendet openZEV den Prozentsatz auf den Nettopreis an und schlägt
die Vorsteuer einmal auf.

Bei **Einspeisung** ergeben 50 % eines Netzpreises von CHF 0.20/kWh bei 10 eingespeisten kWh eine
Gutschrift von CHF 1.00. Netzpreis und Prozentperiode jedes Messwerts gelten für persönliche
Einspeisungen und Ihren Anteil an Gemeinschaftseinspeisungen. Negative Sätze erzeugen Belastungen.
Rechnet die Gemeinschaft die MWST in ihre Preise ein, gilt in der Kategorie **Energie** der
Netzpreis inklusive MWST.

Prüfen Sie alle Bestandteile des Netzpreises. Läuft der Energietarif ab,
kann eine Netzgebühr weiterhin als Basis dienen. Bei einem Messwert mit
einem Prozentsatz ungleich null stoppt die Erstellung nur dann wegen
fehlender Preisbasis, wenn kein Bestandteil einen Preis hat. Ein Netzpreis
von null ist gültig. Ein Preisband mit 0 % braucht keine Basis. Erstellen
Sie betroffene Entwürfe nach der Korrektur neu. Die Freigabe übernimmt
die gespeicherten Beträge.

Ein prozentualer Einspeisetarif kann kein Zuschlag sein und sich nicht mit einem gesetzlichen
Prämientarif überschneiden. Passen Sie die Gültigkeitsdaten bei einer Überschneidung an.

**Konfiguration:**
- **Abrechnungsmodus** — `Prozentsatz der Energietarife` wählen
- **Energietyp** — `Intern`, `Netz` oder `Einspeisung` (legt fest, für welchen Energiestrom der Tarif
  gilt)
- **Anfänglicher Prozentsatz** — Der Start-Prozentsatz (z. B. 50 %), nur beim Erstellen abgefragt

Beim Speichern wird der Tarif mit einer Einheitstarif-Prozentperiode angelegt. Wie ein kWh-Tarif
lässt sich ein Prozenttarif in mehrere **zeitabhängige Tarifperioden** aufteilen. Ändern Sie die erste
Periode auf das erste Zeitfenster und wählen Sie für die übrigen **Tarifperiode hinzufügen**. Prüfen
Sie, dass kein Einheitstarif mehr den ganzen Tag abdeckt. Geben Sie jeweils einen **Prozentsatz**
statt eines CHF/kWh-Preises ein. Ein Lokalstrom-Aufschlag, der mittags
günstiger und morgens/abends teurer ist, lässt sich etwa als drei Perioden (00:00–10:00 zu 90 %,
10:00–16:00 zu 60 %, 16:00–00:00 zu 90 %) statt eines einzelnen Satzes abbilden — siehe
[Tarifperioden](#tarifperioden) zum Zusammenspiel von Perioden, Wochentagen und Monaten; alles dort
gilt identisch für Prozenttarife.

Beispiel:
```
Prozenttarif «Lokalenergie 50 %»
├─ Energietyp: Intern
├─ Tarifperiode: Einheitstarif, 50 %
├─ Effektiver Preis: 50 % des Netzenergiepreises
│   (bei Netz HT = CHF 0.28/kWh → Lokal = CHF 0.14/kWh)
│   (bei Netz NT = CHF 0.18/kWh → Lokal = CHF 0.09/kWh)
```

Beispiel mit zeitabhängigen Perioden:
```
Prozenttarif «Lokaler Solarstrom»
├─ Energietyp: Intern
├─ Zeitband «Morgen»: 00:00–10:00, 90 %
├─ Zeitband «Mittag»: 10:00–16:00, 60 %
├─ Zeitband «Abend»:  16:00–00:00, 90 %
```

> **Den ganzen Tag abdecken.** Die Tarifperioden sollten zusammen alle 24 Stunden abdecken. Geben
> Sie jeder Periode ein Zeitfenster, oder lassen Sie bei einer Periode beide Zeiten leer, damit sie
> für **alle übrigen Zeiten** («den Rest des Tages») gilt. Ohne eine solche Periode wird eine nicht
> abgedeckte Stunde stattdessen als eine der anderen Tarifperioden abgerechnet, was meist nicht
> beabsichtigt ist. Die Warnung im Detailbereich nennt diese Periode.

Dies ist praktisch, wenn Sie lokale Energiepreise als Anteil des Netzpreises festlegen möchten,
damit Änderungen des Netztarifs automatisch übernommen werden.

### Fixgebühren-Tarif

Fixgebühren sind unabhängig vom Energieverbrauch. Bei **Monatliche Gebühr** und **Jahresgebühr auf
Monatsbasis** berechnet openZEV einen vollen Monat, wenn der Teilnehmer an mindestens einem Tag
Mitglied war, der sowohl in der Rechnungsperiode als auch in der Tarifversion liegt. Gibt es keine
Überschneidung, erscheint die Gebühr nicht.

Bei CHF 12 pro Monat für Januar bis März zahlt ein Mitglied, das am 15. Januar austritt, CHF 12.
Startet der Tarif am 16. Januar, zahlt es nichts.

**Gebührenarten:**

- **Monatliche Gebühr** — CHF X pro Monat und Mitglied
- **Jahresgebühr auf Monatsbasis** — CHF X pro Jahr und Mitglied, monatlich zu CHF X/12 abgerechnet
- **Monatliche Gebühr pro Messpunkt** — CHF Y pro zugewiesenem Messpunkt und Monat. Ein
  [Gemeinschaftsmesspunkt](04-metering-points.md#geteilte-allgemeinstrom-messpunkte) wird einmal
  belastet und nach Zuteilungsgewicht auf die Gemeinschaft aufgeteilt, statt seinem Inhaber allein
  belastet zu werden.
- **Jahresgebühr pro Messpunkt auf Monatsbasis** — CHF Y pro zugewiesenem Messpunkt und Jahr, in monatlichen
  Raten (CHF Y/12) abgerechnet. Aufgeteilt wie die monatliche Variante.
- **Monatsgebühr, auf die Teilnehmer aufgeteilt** — CHF X pro Monat für die *gesamte Gemeinschaft*,
  aufgeteilt auf die Teilnehmer
- **Jahresgebühr, auf die Teilnehmer aufgeteilt, auf Monatsbasis** — CHF X pro Jahr für die gesamte
  Gemeinschaft, monatlich aufgeteilt und abgerechnet

Beispiel:
```
Fixgebühren 2026
├─ Verwaltungsgebühr:  CHF 50/Monat           (pro Teilnehmer/in)
├─ Zählerunterhalt:    CHF 5 pro Zähler/Monat
├─ Hauswartvertrag:    CHF 90/Monat, geteilt  (3 Teilnehmer → je CHF 30)
```

### Geteilte Gebühren

Verwenden Sie eine geteilte Gebühr für Kosten, die die Gemeinschaft **gemeinsam** trägt — ein
Hauswartvertrag, eine Versicherungsprämie, die eigene ZEV-Verwaltung — statt für Kosten, die dem
Verbrauch oder den Zählern einer einzelnen Person zugeordnet sind.

> **Geben Sie bei geteilten Gebühren den Gesamtbetrag für den ZEV ein.** Monats- und Jahresgebühren
> gelten pro Teilnehmer, Messpunktgebühren pro zugewiesenem Messpunkt. Bei einer geteilten
> Monatsgebühr von CHF 20 zahlt der ganze ZEV zusammen CHF 20. Für CHF 20 pro Person und Monat
> wählen Sie **Monatliche Gebühr**.

#### Wie eine geteilte Gebühr aufgeteilt wird

- Der Betrag wird auf die Teilnehmer aufgeteilt, die **im jeweiligen abgerechneten Monat aktiv**
  waren.
- Die Aufteilung wird jeden Monat neu berechnet; wer im Februar eintritt, verändert also den Januar
  nicht.
- Jede Person zahlt nur für die Monate, in denen sie tatsächlich Mitglied war.

**Aufteilungsschlüssel.** Wählen Sie einen der beiden geteilten Abrechnungsmodi, erscheint ein
Auswahlfeld **Aufteilungsschlüssel** mit zwei Optionen:

![Auswahlfeld für den Aufteilungsschlüssel bei einem geteilten Gebührentarif](../screenshots/07c-tariff-split-key.png)

| Aufteilungsschlüssel | Teilt den Betrag nach |
| --- | --- |
| **Gleichmässig (pro Kopf)** (Standard) | Kopfzahl — alle zahlen denselben Anteil |
| **Nach Gewicht** | Dem [Zuteilungsgewicht](03-participant-management.md#zuteilungsgewicht) jedes Teilnehmers |

*Gleichmässig (pro Kopf)* ist das ursprüngliche Verhalten und bleibt Standard, sodass bestehende
geteilte Gebühren unverändert bleiben. Wählen Sie *Nach Gewicht*, wenn die Gemeinschaft vereinbart
hat, gemeinsame Kosten nach demselben Schlüssel wie Allgemeinstrom zu verteilen — etwa den
Hauswartvertrag nach Wohnfläche statt pro Kopf.

Bleiben alle Teilnehmer beim Standardgewicht `1`, ergeben beide Schlüssel exakt dieselben Beträge.

> **Ein Wechsel des Schlüssels kann die Beträge verändern.** Das Auswahlfeld erscheint nur bei den beiden
> geteilten Modi, und die Änderung wird samt den übrigen Tarifänderungen im Audit-Log protokolliert.
> Generieren Sie Entwurfsrechnungen neu, um sie anzuwenden.

Der Aufteilungsschlüssel gilt **nur** für die beiden geteilten Gebührenmodi. Messpunktgebühren eines
[Gemeinschaftsmesspunkts](04-metering-points.md#geteilte-allgemeinstrom-messpunkte) werden immer
nach Zuteilungsgewicht verteilt — hier gibt es nichts zu konfigurieren, da die Kosten zu einem
geteilten *Zähler* gehören.

Ein Rechenbeispiel zur Aufteilung bei Ein- und Austritten sowie zur Rundung finden Sie unter
[So funktionieren Energieaufteilung und Abrechnung](08-billing-allocation-explained.md#geteilte-gebühren-bei-wechselnder-mitgliedschaft).

**Hinweis zum Rechnungssteller:** Der Rechnungssteller zählt wie alle anderen mit, sofern er einen
Teilnehmer-Eintrag im ZEV hat. Ein Rechnungssteller ohne Teilnahme (z. B. eine
Liegenschaftsverwaltung) zählt nicht mit und wird nicht belastet.

**Gutschriften:** Geben Sie einen negativen Betrag ein, um eine gemeinschaftsweite *Rückerstattung*
auf die Teilnehmer zu verteilen. Sie erscheint als Gutschriftszeile auf den Rechnungen.

## Tarifperioden

**Tarifperioden** enthalten die Preise eines kWh-Tarifs. Es gibt keine Standardperioden: Ein neuer
kWh-Tarif hat keine, bis Sie eine hinzufügen. Ein [Prozenttarif](#prozentsatz-der-energietarife)
nutzt dieselben Perioden und dasselbe Formular **Tarifperiode hinzufügen**, gibt aber einen **Prozentsatz**
statt eines **CHF/kWh**-Preises ein. Jede Periode hat einen Typ:

| Periodentyp | Verwendung |
| --- | --- |
| **Einheitstarif** | Ein Preis rund um die Uhr an jedem Tag der gewählten Monate |
| **Hochtarif (HT)** / **Niedertarif (NT)** | Der übliche Zweizeittarif, z. B. HT 06:00–22:00 und NT für den Rest |
| **Zeitband** | Jeder weitere Preis — ein Wochenendtarif, ein Winterpreis — mit eigener Bezeichnung im Feld **Name der Tarifperiode** |

So fügen Sie eine hinzu:

1. Klicken Sie auf den Tarif, um seinen Detailbereich zu öffnen
2. Klicken Sie unter den Perioden der Version auf **Tarifperiode hinzufügen**
3. Geben Sie ein:
   - **Periodentyp** (siehe oben) und bei einem Zeitband der **Name der Tarifperiode**
   - **Monate** (alle gewählt = ganzjährig)
   - Ausser beim **Einheitstarif** auch **Wochentage** und optional **Zeit von** / **Zeit bis**
     in HH:MM (24-Stunden-Format) in Schweizer Zeit (CET/CEST). 06:00
     bedeutet 06:00 Uhr in der Schweiz, winter- wie sommerzeitunabhängig, egal in welchem Format die
     Messwerte importiert wurden
   - **CHF/kWh** (kWh-Tarif) oder **Prozentsatz** (Prozenttarif)
4. Klicken Sie auf **Tarifperiode speichern**

Bei älteren Einheitstarifen können noch Zeiten oder Wochentage gespeichert sein.
Sie haben die Abrechnung nie eingeschränkt.

> **Über Mitternacht:** Liegt die Endzeit nicht nach der Startzeit, reicht die Periode über
> Mitternacht: 22:00–06:00 deckt die Nacht ab, und eine Endzeit von 00:00 bedeutet das Tagesende
> (16:00–00:00 ist der Abend). Die gewählten Wochentage beziehen sich auf den Tag jeder einzelnen
> Stunde; eine Periode Mo–Fr 22:00–06:00 deckt also Freitagnacht bis Mitternacht und die frühen
> Morgenstunden von Montag bis Freitag ab, aber nicht den Samstagmorgen.

## Multi-Tarif-Konfiguration

Die meisten ZEVs nutzen mehrere Tarife gleichzeitig:

| Tarif | Zweck | Typischer Preis |
| --- | --- | --- |
| Lokalenergie (HT) | Gemeinschaftsversorgung, tagsüber | CHF 0.10/kWh |
| Lokalenergie (NT) | Gemeinschaftsversorgung, nachts | CHF 0.05/kWh |
| Netzenergie (HT) | Externes Netz, tagsüber | CHF 0.28/kWh |
| Netzenergie (NT) | Externes Netz, nachts | CHF 0.18/kWh |
| Einspeisung | Solargutschriften für Teilnehmer | CHF 0.08/kWh |
| Fixgebühr | Monatliche Verwaltungskosten pro Teilnehmer | CHF 50/Monat |
| Geteilte Gebühr | Gemeinsame Kosten, verteilt auf die Teilnehmer | CHF 90/Monat gesamt |

Während der Abrechnung wählt openZEV automatisch den richtigen Tarif für jeden Zeitstempel und
Energietyp.

## Tarifversionen

Preise ändern sich — meist jedes Jahr. Statt jedes Mal einen neuen Tarif anzulegen, fügen Sie dem
bestehenden eine **Version** hinzu.

Alle Versionen eines Tarifs teilen seinen **Namen**. Das macht sie zu Versionen: Der Name
identifiziert den Tarif, und die Gültigkeitsfenster sagen, welche Version wann galt.

```
Lokalenergie                                    ← ein Tarif, drei Versionen
├─ 2025-01-01 → 2025-12-31   0.10 CHF/kWh
├─ 2026-01-01 → 2026-12-31   0.11 CHF/kWh
└─ 2027-01-01 → (offen)      0.12 CHF/kWh       ← aktiv
```

### Neue Version hinzufügen

1. Klicken Sie auf den Tarif, um seinen Detailbereich zu öffnen, und klicken Sie auf **Preisänderung
   planen**
2. Geben Sie das Datum ein, ab dem die neuen Preise gelten (Standard: heute)
3. Passen Sie die aus der ausgewählten Version vorausgefüllten Preise an. Wechseln Sie zur
   [Einspeisung mit gesetzlicher Prämie](#einspeisung-mit-gesetzlicher-prämie),
   wählen Sie die BFE-Quellen und geben die geltende Minimalvergütung ein.
4. Klicken Sie auf **Preisänderung planen**

Würde die vorherige Version überlappen, beendet openZEV sie am Tag vor der Änderung. Endete sie
früher, zeigt das Formular die Daten, die ungedeckt blieben.

**Prüfen Sie Lücken vor der Abrechnung.** Belastungen oder Gutschriften für diesen Tarif können auf
der Rechnung fehlen. Andere Tarife gelten möglicherweise weiter. Eine Fixgebühr kann dennoch einen
ganzen Monat abdecken, wenn die Version für einen Teil davon gilt.

Finden Sie die Daten unter
[Gültigkeit pro Abrechnungsperiode](#tarifdaten-für-eine-abrechnungsperiode-vergleichen). Sollte der
alte Satz weitergelten, wählen Sie **Vorherige Version bearbeiten** neben der Lücke im Detailbereich
und passen **Gültig bis** an. Änderte sich der Preis, planen Sie den neuen Satz ab dem ersten
fehlenden Tag.

Sie können eine Version auch *zwischen* zwei bestehende einfügen; openZEV begrenzt sie auf beiden
Seiten.

### Versionen vergleichen

Die Tarifseite zeigt **einen Eintrag pro Tarif** mit der von der aktuellen Listenansicht gewählten
Version, statt jede Version einzeln aufzulisten. Klicken Sie darauf, um den Detailbereich daneben zu
öffnen.

Jede aktuelle oder geplante Version hat eine eigene Karte. Wählen Sie die
angezeigte Version über den Tarifnamen, die geplante Änderung über ihren
Link oder eine frühere Version im **Verlauf**.

**Preisänderung planen** und **Duplizieren** übernehmen die Werte der
ausgewählten Version. Bei mehreren Versionen kennzeichnet ein dickerer
linker Rand die Auswahl. Eine andere Karte aufzuklappen oder den **Verlauf**
zuzuklappen ändert die Auswahl nicht. **Umbenennen** gilt für alle Versionen.

![Aktuelle Version eines Tarifs und geplante Änderung](../screenshots/07e-tariff-scheduled-change.png)

- Die Karte startet mit ihrem Status — **Aktuell** oder **Bevorstehend** — und ihrem
  Gültigkeitsfenster, damit Sie eine künftige Version nicht mit der aktuellen verwechseln, und hat
  ihren eigenen Stift (**Bearbeiten**). Bewegen Sie den Mauszeiger über den Stift oder setzen Sie
  den Tastaturfokus darauf, um die Aktion und den Gültigkeitszeitraum zu sehen.
  Darunter stehen die dynamische Quelle, falls vorhanden, oder
  die Tarifperioden mit je einem Stift und **Tarifperiode hinzufügen** darunter. Notizen erscheinen
  auf einer Karte nur, wenn sie sich von jenen der Listenzeile unterscheiden.
- Eine **geplante** Version startet als einzelne Zeile — ihre Preise, die Änderung gegenüber der
  Vorversion (z. B. *−1.7 % / −2.2 %*) und ein rotes Badge **Stunden ohne Tarifperiode** bei
  ungedeckten Stunden. Klicken Sie darauf, um die Karte zu öffnen und ihre Perioden zu bearbeiten.
  Sie ist von Anfang an offen, wenn Sie über die Listenzeile *Ab 01.01.2027: …* kamen.
- Neben jedem Periodenpreis zeigt eine geplante Karte die Veränderung gegenüber der abgelösten
  Version (*−0.005 (−1.7 %)*); eine Fixgebühr zeigt ihren Betrag.

**Verlauf** ist unter den Karten eingeklappt. Öffnen Sie ihn für das Preisdiagramm und die Liste
vergangener Versionen mit Zeitraum und Preis; ein Klick zeigt die Karte darunter. Ein Tarif ohne
beendete Versionen hat keinen Verlauf. Das Wechseln von Versionen im Bereich ändert nicht die in der
Liste angezeigte Version.

![Tarifversionsverlauf und Preisdiagramm](../screenshots/07b-tariff-versions.png)

Nutzen Sie den Stift zum Bearbeiten oder den Papierkorb zum Löschen. Prüfen Sie bei
gleichnamigen Tarifperioden das Zeitfenster und die Gültigkeitsdaten, indem Sie mit
der Maus oder **Tab** zum Symbol wechseln. **F2** blendet die Beschriftung aus,
ohne den Fokus zu verschieben. Prüfen Sie vor dem Löschen die Tarifperiode oder
Version in der Bestätigung. Bestehende Rechnungen werden nicht neu berechnet.
Sie können jede Version bearbeiten, auch das Enddatum einer abgelösten Version.

Der Detailbereich bleibt beim Neuladen oder über einen geteilten Link offen. Mit Fokus im Bereich
schliessen Sie ihn mit **Escape** oder **X**. Haben Sie ihn aus der Liste oder dem Vergleich
geöffnet, funktioniert auch **Zurück**. Der Fokus kehrt zum auslösenden Steuerelement zurück, auch
nach Versionswechsel. Entfernte der Periodenwechsel dieses Steuerelement, kehrt der Fokus zu **Gültigkeit
pro Abrechnungsperiode** zurück. In Kontrastmodi markiert ein Rahmen den gewählten Tarif neben dem
Bereich.

Beim Bearbeiten schliesst **Escape** zuerst einen offenen Kalender, dann bricht es die Bearbeitung
ab. Haben Sie Änderungen vorgenommen, können Sie weiter bearbeiten oder sie verwerfen.

### Preisverlauf (Einzeltarif)

Der **Verlauf** erscheint, sobald eine Version abgelaufen ist. Hat der Tarif mehrere Versionen,
öffnen Sie den **Verlauf** im Detailbereich, um das Diagramm zu sehen.

- Bei Tarifperioden mit festem Preis ist die Linie **stufenförmig**. Der Preis bleibt während
  der gesamten Gültigkeitsdauer einer Version konstant.
- HT und NT sind **getrennte Linien**, sodass Sie die Spreizung erkennen.
- Der Tooltip zeigt gespeicherte Periodenpreise auf drei bis fünf Nachkommastellen, genau wie der
  Detailbereich (z. B. `CHF 0.295/kWh`).
- **Rote Schattierung und ein Linienbruch** markieren eine Lücke zwischen Versionen dieses Tarifs.
  Dieselbe Lücke erscheint in Liste und Datumsvergleich. Bei Prozenttarifen schattiert das Diagramm
  auch Abschnitte, in denen alle berechneten Periodenpreise null sind.
- Bei einem **Prozenttarif** zeigt das Diagramm eine Linie pro Periode, jeweils den *effektiven*
  Preis, abgeleitet aus den jeweils gültigen Netztarifen — sie bewegt sich also, wenn sich jene
  bewegen, selbst in Monaten, in denen sich dieser Tarif nicht änderte. Ein Hinweis unter dem Titel
  erklärt dies. Ein Tarif mit nur einer Einheitstarif-Periode zeigt weiterhin eine Linie.

### Preisverlauf (Gesamtpreis)

Der Preisverlauf oben verfolgt **einen** Tarif. Für den kombinierten Preis pro kWh über die Zeit
wählen Sie **Preisverlauf**. Dieser schreibgeschützte Tab summiert die anwendbaren kWh-Tarife nach
denselben Preisregeln wie Rechnungen.

![Die Seite Preisverlauf](../screenshots/07g-tariff-progression.png)

- **Ein Energietyp auf einmal.** Wählen Sie **Netz**, **Intern** oder **Einspeisung**. openZEV
  summiert die Preise für Energie, Netzgebühren, Abgaben und Messtarife nur für den gewählten Typ.
  Die Einspeisevergütung hat eine eigene Ansicht.
- **Eine Linie pro Periode.** Die Summe hängt davon ab, wann die Energie verbraucht wird; daher ist
  jede unterschiedliche Nutzungszeit (z. B. *Mo–Fr 07:00–20:00* und *alle übrigen Zeiten*) eine
  eigene Stufenlinie. Ändert ein Tarif seine Zeiten, endet die alte Linie und eine neue startet.
- **Netto und brutto.** Die MWST-Einstellung der Gemeinschaft bestimmt die verfügbare Umschaltung. *MWST-pflichtig:* **Exkl.
  MWST** und **Inkl. MWST**. Beide Ansichten zeigen denselben **Einspeise**-Preis, weil openZEV
  Einspeisung von der MWST-Basis des Teilnehmers ausnimmt. Das Umschalten ändert dennoch steuerbare
  Fixgebühren. Der Lokalpreis zeigt, was ein Verbraucher zahlt. *Nicht pflichtig, MWST in die Preise
  eingerechnet:* **Publizierter Preis** und **Verrechneter Preis (inkl. MWST)**, wobei nur Tarife
  mit MWST (Netzenergie, Netznutzung, Abgaben, Messung) hochgerechnet werden. *Nicht pflichtig:* ein
  Wert, da Preise wie eingegeben abgerechnet werden. Es gilt der MWST-Satz des jeweiligen Tages;
  eine Satzänderung kann also einen Sprung bei Bruttopreisen verursachen, auch ohne Tarifänderung.
- **Der Preis an einem Tag.** Unter dem Diagramm gliedert die Tabelle eine Linie an einem gewählten
  Tag in **Zwischensummen pro Kategorie** und die dahinterstehenden Tarife. Klicken Sie ins Diagramm
  oder wählen Sie die Linie, um die Anzeige zu wechseln. Ein Prozenttarif nennt seinen Anteil und
  den zugrunde liegenden Netzpreis.
- **Fehlendes ist markiert.** Ein Abschnitt mit einer Lücke in einer Kategorie (nichts gültig
  zwischen zwei Versionen) oder einem hier nicht bepreisbaren Tarif wird rot schattiert und unter
  dem Diagramm erklärt. Die angezeigte Summe kann vom tatsächlichen Preis abweichen. Eine Kategorie,
  die erst später startet oder eingestellt wurde, ist keine Lücke.
- **Dynamische Tarife fliessen als Monatsdurchschnitt ein.** Ein dynamischer Tarif hat einen
  abgerufenen Preis alle 15 Minuten oder jede Stunde statt fester Perioden; daher nutzt der
  Preisverlauf den **Durchschnitt der abgerufenen Preise pro Linie und Monat**. Die Tagestabelle
  gibt dies und den abgedeckten Stundenanteil an. Ein Monat mit nur teilweisen Preisen wird markiert
  und über das Abgerufene gemittelt; ein Monat ganz ohne Preise wird markiert und ausgelassen. Ein
  auf einem dynamischen Netzpreis basierender Prozenttarif nutzt seinen Anteil dieses Durchschnitts.
  Ein für eine ganze Periode gültiger Preis wie ein Quartals-Referenzmarktpreis gilt für jeden Monat
  der Periode. Bis zur Veröffentlichung erscheint der Preis als fehlend.
- **Fixgebühren sind separat.** Monatliche, jährliche, Messpunkt- und geteilte Gebühren sind nicht
  pro kWh und stehen daher mit eigener Einheit darunter, ohne zum Preis addiert zu werden. Eine
  geteilte Gebühr zeigt, was die **gesamte Gemeinschaft** zahlt (aufgeteilt nach Kopfzahl oder
  Gewicht), nicht den Anteil einer Person.

Die Ansicht bleibt in der Adresse erhalten, sodass Sie einen Link teilen können, und ein
Datumsbereich grenzt Diagramm und Fixgebühren ein.

### Umbenennen

Umbenennen gilt für den **gesamten Tarif**, nicht für eine einzelne Version — der Name hält die
Versionen zusammen. Das Umbenennen einer einzelnen würde ihn in zwei unverbundene Tarife spalten.
Klicken Sie oben im Detailbereich auf **Umbenennen**, um die Anzahl betroffener Versionen zu sehen.

### Duplizieren

Nutzen Sie **Duplizieren** (ebenfalls oben im Detailbereich), um einen *anderen* Tarif auf Basis
eines bestehenden zu erstellen. Es fragt nach einem neuen Namen und lässt das Original unangetastet.
(Nutzen Sie stattdessen **Preisänderung planen**, wenn sich die Preise *desselben* Tarifs geändert
haben.)

### Welche Version wird abgerechnet?

Für Energie wählt openZEV die Version, die **zum Zeitpunkt jedes Messwerts** gilt. Ändert sich der
Preis am 1. Februar, nutzt eine Rechnung von Januar–März den alten Preis für Januar und den neuen ab
Februar.

Für alle Fixgebühren zählt openZEV Monate separat pro Version. Eine Preisänderung mitten im Monat
kann denselben Monat zweimal belasten, einmal zu jedem Preis. Planen Sie Gebührenänderungen für den
Monatsersten, um dies zu vermeiden.

## Tarifvalidierung

Beim Speichern eines Tarifs prüft openZEV:

| Prüfung | Anforderung |
| --- | --- |
| **Gültig ab ≤ Gültig bis** | Gültigkeitszeitraum muss geordnet sein |
| **Keine überlappenden Fenster bei gleichem Namen** | Zwei Tarife *mit demselben Namen* dürfen nicht am selben Datum gelten — siehe unten |
| **Eine Grund-Einspeisevergütung mit Prämie** | Ein Tarif mit [gesetzlicher Prämie](#einspeisung-mit-gesetzlicher-prämie) darf einen Einspeisezuschlag überlappen, aber keinen anderen Grund-Einspeisetarif. |
| **Versionen stimmen in ihrer Identität überein** | Alle Versionen eines Namens teilen Kategorie, Abrechnungsmodus und Energietyp |
| **Preisformat** | Numerisch, bis zu 5 Nachkommastellen (z. B. `0.12345` CHF/kWh) |
| **Pflichtfelder** | Name, Kategorie, Abrechnungsmodus, Startdatum und modusspezifische Felder. Bei einem kWh-Tarif ohne dynamische Quelle braucht es eine Tarifperiode, damit ein Preis gilt. |

Schlägt die Validierung fehl, sehen Sie eine klare Fehlermeldung. Korrigieren und erneut versuchen.

### Mehrere Tarife gleichzeitig sind normal

Mehrere Tarife können gleichzeitig gelten, auch in derselben Kategorie, mit demselben
Abrechnungsmodus und demselben Energietyp. Das ist die übliche Form eines Schweizer Tarifblatts:

```
Netznutzung
├─ Netznutzung Arbeit         0.09000 CHF/kWh
└─ Systemdienstleistung SDL   0.00750 CHF/kWh

Abgaben
├─ Netzzuschlag               0.02300 CHF/kWh
└─ Kantonale Abgabe           0.00500 CHF/kWh
```

Alle vier gelten gleichzeitig, und jeder erhält seine eigene Rechnungszeile, damit Teilnehmer sehen,
wofür sie zahlen, statt einer einzigen Zahl.

openZEV behandelt Tarife mit **demselben Namen** als Versionen desselben Tarifs. Es blockiert
überlappende Daten, damit nicht zwei Versionen denselben Tag belasten.

```
✗ Lokalenergie   2026-01-01 → (offen)     ← alte Version, nie beendet
  Lokalenergie   2026-04-01 → (offen)     ← neue Version
    Überschneidung abgelehnt, da beide Versionen dieselbe Energie verrechnen würden.

✓ Lokalenergie   2026-01-01 → 2026-03-31  ← automatisch beendet
  Lokalenergie   2026-04-01 → (offen)
```

Nutzen Sie **Preisänderung planen**, um das alte Fenster automatisch zu schliessen. Geben Sie
getrennten Bestandteilen unterschiedliche Namen, damit Teilnehmer sie auf der Rechnung erkennen. Die
Regel für die Grund-Einspeisevergütung gilt auch über unterschiedliche Namen hinweg.

Weil ein gemeinsamer Name zwei Tarife zu Versionen macht, müssen sie auch **darin übereinstimmen,
was der Tarif ist** — dieselbe Kategorie, derselbe Abrechnungsmodus, derselbe Energietyp. openZEV
lehnt eine abweichende Version ab und nennt den Wert der übrigen. Meinten Sie wirklich einen anderen
Tarif, geben Sie ihm einen anderen Namen.

## Tarife in eine andere Gemeinschaft kopieren

Der reine Tarif-JSON-Export wurde durch einen Ganz-ZEV-Transfer ersetzt. Um eine Tarifstruktur auf
eine andere Instanz zu übertragen, wählen Sie beim Export des ZEV **nur den Bereich Tarife** aus und
importieren Sie ihn dort — das Ergebnis ist ein neuer ZEV nur mit der Preisstruktur. Siehe
[ZEV-Export und -Import](17-zev-transfer.md).

## Tarife bearbeiten und deaktivieren

### Tarif aktualisieren

Tariffehler erscheinen, wo unterstützt, in Ihrer gewählten Sprache. Ungültige Tarifperioden werden
mit ihrer Nummer genannt, und fehlgeschlagene Speicherungen behalten Ihre Eingaben. Auch Fehler auf
der Seite **Preisverlauf** nutzen, wo unterstützt, Ihre gewählte Sprache.

Klicken Sie auf den Tarif, um seinen Detailbereich zu öffnen.

- Für einen festen kWh-Preis oder die Zeiten klicken Sie auf den Stift der betreffenden Tarifperiode.
- Für Gültigkeitsdaten oder Notizen klicken Sie auf der Karte der Version auf **Bearbeiten**.
  Ändern Sie die Felder und klicken Sie auf **Speichern**.

Änderungen gelten **nur für neue Rechnungen**. Vergangene Rechnungen behalten ihre ursprünglichen
Tarife.

**Bearbeiten** wirkt auf eine einzelne **Version**: Das Formular trägt den Titel *Diese Version
korrigieren* mit Tarifnamen und Gültigkeitsfenster darunter und erinnert daran, dass bestehende
Rechnungen nicht neu berechnet werden. Die identifizierenden Felder — Name, Kategorie,
Abrechnungsmodus, Energietyp — sind im Formular gar nicht enthalten: Sie gelten für alle Versionen,
sodass eine Änderung an einer einzelnen die Reihe brechen würde. Nutzen Sie **Umbenennen** für den
Namen; für eine andere Kategorie, einen anderen Abrechnungsmodus oder Energietyp legen Sie einen
separaten Tarif an. Der Cursor startet im ersten Feld, und **Notizen** ist ein mehrzeiliges Feld.

> **Preise ab einem bestimmten Datum geändert?** Nutzen Sie **Preisänderung planen** statt zu
> bearbeiten. Bearbeiten schreibt um, was die *aktuelle* Version immer berechnet hat; eine neue
> Version protokolliert die Änderung, bewahrt die alten Preise auf und lässt Rechnungen über den
> Stichtag hinweg beide Teile korrekt abrechnen. Siehe [Tarifversionen](#tarifversionen).

### Tarif deaktivieren

Prüfen Sie neben der aktuellen Version auch die geplanten Versionen.

1. Klicken Sie auf den Tarif, um seinen Detailbereich zu öffnen
2. Klicken Sie auf der Karte der Version auf **Bearbeiten**
3. Setzen Sie **Gültig bis** auf den letzten Tag, an dem der Tarif gelten soll
4. Klicken Sie auf **Speichern**

> **Wichtig.** Bewahren Sie bereits abgerechnete Versionen auf, damit die Abrechnung nachvollziehbar bleibt.

**Diese Version löschen** kann eine Lücke hinterlassen und zu fehlenden Belastungen oder
Gutschriften führen. Reservieren Sie diese Aktion für eine versehentlich angelegte, nie abgerechnete
Version.

## Tarifanwendung bei der Abrechnung

Wenn openZEV eine Rechnung erstellt:

1. **Für jeden Zeitstempel der Abrechnungsperiode:**
   - Energietyp ermitteln (lokal vs. Netz)
   - Gültigen Tarif nach Gültigkeitsdatum finden
   - Gültige Tarifperiode (HT vs. NT) nach Zeitstempel finden
   - Energie × Preis multiplizieren

2. **Fixgebühren:**
   - [Mitgliedschaftsmonate](#fixgebühren-tarif) für Gebühren pro Teilnehmer zählen
   - Zugewiesene Messpunkte zählen und geteilte Kosten für jeden abgerechneten Monat aufteilen

3. **Schlussrechnung:**
   - Alle Rechnungspositionen summieren
   - MWST anwenden, falls konfiguriert
   - Rechnungs-PDF erstellen

> **Siehe auch:**
> [So funktionieren Energieaufteilung und Abrechnung](08-billing-allocation-explained.md) für die
> detaillierte Abrechnungslogik.

## Tarifübersicht drucken

Klicken Sie in der Symbolleiste der Tarifseite auf **Tarifübersicht (PDF)** und wählen Sie **Gültig an
einem Datum…**. Wählen Sie das Datum (heute ist vorausgewählt), um alle an diesem Tag gültigen Tarife
herunterzuladen. Für die Preise des nächsten Jahres wählen Sie ein Datum in jenem Jahr. Die Kategorien **Energie**, **Netzgebühren**,
**Abgaben** und **Messtarif** erscheinen in derselben Reihenfolge wie auf der Rechnung.

Der ElCom-Vergleich folgt dem gewählten Datum für Download oder Zustellung
ins Postfach. Er prüft beim Download aller Versionen nicht jede Version.

- Jede Tarifperiode wird auf einer eigenen Zeile mit exakt demselben Wortlaut wie im
  Teilnahmevertrag aufgeführt (HT/NT, Monatsbereich einer Saisonperiode oder Zeitfenster einer
  einfachen Periode) — beide Dokumente beschreiben einen Tarif identisch.
- Ein **Prozenttarif** druckt eine Zeile pro Periode — ein Tarif mit nur einer Einheitstarif-Periode
  druckt eine Formel (z. B. `18.00 % × 29.50 Rp./kWh`), ein Tarif mit mehreren Zeitbändern eine
  Zeile pro Periode, jeweils wie eine kWh-Periode benannt. Alle werden aus denselben Netztarifen wie
  im Teilnahmevertrag berechnet. Hat der zugrunde liegende Netztarif mehrere Perioden, erklärt eine
  Fussnote, dass die Zahl der Basissatz ist, nicht zwingend der Satz eines einzelnen Messwerts.
- Eine **geteilte Gebühr** nennt ihren Aufteilungsschlüssel (gleichmässig oder nach Gewicht) — der
  gedruckte Betrag ist das, was die gesamte Gemeinschaft zahlt, nicht der Anteil einer einzelnen
  Person.
- Das Dokument nennt die MWST-Behandlung des ZEV. Rechnet der ZEV die MWST in die Preise ein,
  zeigt die Übersicht die Netzkomponenten netto. Rechnen Sie die MWST hinzu, um diese Preise mit
  den Bruttopreisen auf der Rechnung zu vergleichen. Beim festen Produzentenanteil enthält der
  Netzpreis im Tagesmittel die anfallende Vorsteuer bereits.
- **Alle Versionen, auch abgelöste und künftige** ergänzt heute nicht gültige Versionen, ausgegraut
  mit voller Gültigkeitsdauer statt «ab …». Bei abgelaufenen oder künftigen Prozenttarifen ist jeder
  gezeigte Preis beispielhaft und basiert auf den Netztarifen am Dokumentdatum.

Liegt das **Datum in der Zukunft**, zeigt ein dynamischer Tarif keinen Preis, weil die Preisdaten für
diesen Tag noch nicht existieren. Stattdessen erklärt das Dokument, wie die dynamische Bepreisung
funktioniert. Das gilt auch für Prozentpreise und Produzentenanteile, die auf einem dynamischen Tarif
beruhen.

Um zu erklären, was die Preise allein nicht zeigen, etwa dass Ihr Netzbetreiber mehrere Tarife
zusammengelegt hat, erfassen Sie im selben Dialog einen **Hinweis zur Übersicht** (höchstens 1000
Zeichen). Er steht so, wie Sie ihn geschrieben haben, über den Preisen und wird für die nächste Übersicht
gespeichert, auch für eine, die Sie [den Teilnehmenden
zustellen](09-invoice-management.md#zugestellte-dokumente). Passen Sie ihn an oder leeren Sie ihn, wenn er
nicht mehr zutrifft. Die Übersicht «Alle Versionen» enthält ihn nicht.

Nur
Verwaltung, Einsicht und Admins können sie herunterladen; sie enthält nichts, was Teilnehmer nicht
schon auf ihrem eigenen Teilnahmevertrag oder ihrer Rechnung aufgeschlüsselt sehen.

## Zusatzkosten

Ein Tarif beschreibt einen wiederkehrenden Preis. Kosten, die **einmalig** anfallen — Porto für den
Rechnungslauf, eine Reparatur, eine einmalige Gebühr — sind kein Tarif. Erfassen Sie sie als **Zusatzkosten**
im Abschnitt **Zusatzkosten** unter den Rechnungen der Periode (**Abrechnung → Rechnungen**, Periode
wählen), und openZEV fügt sie als eigene Zeile unter **Weitere Kosten** auf den passenden Rechnungen
hinzu.

![Abschnitt Zusatzkosten unter den Rechnungen einer Periode mit dem Hinweis, dass eine freigegebene Rechnung ihn einfriert](../screenshots/08j-period-charges.png)

Weil die Zusatzkosten getrennt von der Rechnung gespeichert sind, **überleben sie eine
Neugenerierung**: Generieren Sie einen Entwurf so oft neu, wie Sie möchten — die Zeile erscheint
wieder.

### Zusatzkosten hinzufügen

Wählen Sie **Zusatzkosten hinzufügen** und füllen Sie aus:

| Feld | Bedeutung |
| --- | --- |
| **Beschreibung** | Text auf der Rechnungszeile, z. B. *Porto, Rechnungslauf März* |
| **Gesamtbetrag (CHF)** | Gesamtkosten, grösser als null |
| **Datum** | Entscheidet, wer zahlt (siehe unten); auf die aktuelle Periode begrenzt |
| **Wer zahlt** | *Alle Teilnehmer* oder *Ausgewählte Teilnehmer* |
| **Aufteilung** | *Gleichmässig* oder *Nach Gewicht* ([Zuteilungsgewicht](03-participant-management.md#zuteilungsgewicht)); erscheint nur, wenn mehrere Personen zahlen |
| **MWST** | *Steuerbar* oder *Durchlaufend* (siehe unten) |

Eine Live-Tabelle **Wer zahlt was** unter dem Formular zeigt vor dem Speichern den Anteil jeder
Person mit derselben Berechnung wie die Rechnung.

### Das Datum entscheidet

Zusatzkosten werden auf der Rechnung jener Periode belastet, die ihr **Datum** enthält, und es
zahlen die **an diesem Tag** aktiven Mitglieder. Wer später eintritt oder früher austritt, zahlt
nichts. Einzelrechnung und Sammellauf stimmen daher immer überein.

Umfasst **Alle Teilnehmer** jemanden, dessen Mitgliedschaft
[archiviert](03-participant-management.md#kontaktdaten-nach-austritt-entfernen) wurde, blockiert
openZEV die neuen Zusatzkosten. Wählen Sie **Ausgewählte Teilnehmer**, falls die Kosten andere
Mitglieder betreffen. Bestehende Zusatzkosten behalten ihre ursprüngliche Aufteilung.

### Rundung

Jeder Anteil wird einzeln auf den Rappen gerundet, genau wie bei
[geteilten Gebühren](#geteilte-gebühren). CHF 10.00 geteilt durch drei ergibt CHF 3.33 pro Person,
also CHF 9.99 insgesamt. Das Formular meldet, wenn die Rundung einen Teilbetrag offen lässt oder
leicht über dem Gesamtbetrag liegt. Ein auf null gerundeter Anteil entfällt.

### MWST

| Behandlung | Verwendung | Wirkung bei MWST-pflichtiger Gemeinschaft |
| --- | --- | --- |
| **Steuerbar** (Standard) | Eigene Leistung oder Kosten | Teil der MWST-Basis: MWST kommt oben drauf |
| **Durchlaufend** | Auslage im Namen und auf Rechnung des Teilnehmers, separat zum Selbstkostenpreis weitergegeben | Der ZEV schlägt keine MWST auf |

> **Prüfen Sie mit Ihrer Steuerberatung**, ob Kosten wirklich als durchlaufender Posten gelten,
> bevor Sie die Option nutzen. openZEV wendet Ihre Wahl an, beurteilt sie aber nicht.

Ist die Gemeinschaft nicht MWST-pflichtig oder rechnet sie MWST in die Preise ein, werden die
Zusatzkosten wie eingegeben abgerechnet.

### Ändern und Löschen

Bearbeiten oder löschen Sie Zusatzkosten über das Aktionsmenü der Zeile. Entwurfsrechnungen behalten
ihre alte Zeile, bis Sie sie neu generieren — die
[Übersicht](09-invoice-management.md#abrechnungsaufgaben-nach-periode-übersicht) listet diese
Entwürfe unter dem Schritt **Zusatzkosten**, damit nichts vergessen geht.

### Die Periode wird mit der ersten Freigabe gesperrt

Sobald **irgendeine** Rechnung der Periode freigegeben (oder versandt oder bezahlt; stornierte
zählen nicht) ist, werden die Zusatzkosten der Periode **eingefroren**: Sie können keine hinzufügen,
bearbeiten oder löschen, und die Schaltfläche **Zusatzkosten hinzufügen** wird durch eine Warnung
ersetzt. Das gilt für die ganze Gemeinschaft, nicht nur für jene, die zahlen, damit die Periode
immer mit einem einzigen Stand abgerechnet wird. Für spätere Änderungen korrigieren Sie die Rechnung
(siehe
[Bezahlte Rechnung korrigieren](09-invoice-management.md#bezahlte-rechnung-mit-einer-gutschrift-korrigieren))
oder erfassen die Kosten in einer späteren Periode.

Erfassen Sie alle Zusatzkosten, **bevor** Sie die erste Rechnung der Periode freigeben, und
generieren Sie danach die Entwürfe neu.

Zusatzkosten sind Teil eines [ZEV-Exportarchivs](17-zev-transfer.md) und von Sicherungen.

## Tarif-Tipps

**Einheitliche Benennung nutzen:** Hilft Betreibern, den richtigen Tarif zu finden.
- ❌ Schlecht: `Tarif1`, `GebührX`, `neuer_preis`
- ✓ Gut: `Lokalenergie HT 2026-Q2`, `Netzenergie 2026`, `Fixgebühren monatlich`

**Vorausplanen:** Erstellen Sie Saisontarife vor Saisonbeginn.

**Mit Entwurfsrechnungen testen:** Generieren Sie Testrechnungen vor der Finalisierung.

**Nach jedem Quartal prüfen:** Stimmen die Tarife mit den tatsächlichen ZEV-Kosten überein?

## Nächste Schritte

- **Datenqualität prüfen:** [Messdatenanalyse](06-metering-analysis.md)
- **Aufteilung verstehen:**
  [So funktionieren Energieaufteilung und Abrechnung](08-billing-allocation-explained.md)
- **Einmalige Kosten abrechnen:** [Zusatzkosten](#zusatzkosten)
- **Rechnungen erstellen:** [Rechnungsverwaltung](09-invoice-management.md)

## Importdiagnose

Normale Importhinweise folgen der gewählten Oberflächensprache. Seltene technische Details sind
unter **Technische Details** verfügbar und können auf Englisch bleiben.
