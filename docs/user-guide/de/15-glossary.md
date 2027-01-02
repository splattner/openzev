# Glossar

## A

**Abdeckung**
Prozentsatz vollständiger Tage eines Messpunkts, abgerundet. Die erwartete Anzahl Messwerte hängt
vom gespeicherten Intervall und der Länge des Schweizer Kalendertags ab. Siehe
[Wie Lücken erkannt werden](06-metering-analysis.md#wie-lücken-erkannt-werden).

**Abrechnungsintervall**
Häufigkeit, mit der Rechnungen erstellt werden: monatlich, quartalsweise, halbjährlich oder
jährlich. Eingestellt in den [ZEV-Einstellungen](02-zev-setup.md#abrechnungsintervall).

**Abrechnungsperiode**
Durch eine Rechnung abgedeckter Zeitraum (z. B. 1.–31. Januar, Q1 Jan–Mär usw.).

**Admin**
Systemadministratorrolle mit uneingeschränktem Zugriff auf alle ZEVs, Einstellungen und
Benutzerkonten. Siehe [Rollen und Berechtigungen](11-roles-and-permissions.md).

**Aktiver Teilnehmer**
Ein Teilnehmer, dessen Datum **Gültig ab** erreicht ist und dessen Datum **Gültig bis** heute,
später oder leer ist. Siehe [Teilnehmer verwalten](03-participant-management.md).

**Allgemeinstrom**
Gemeinschaftsstrom: Treppenhausbeleuchtung, Lift, Waschküche, gemeinsame Wärmepumpe. In openZEV wird
er abgerechnet, indem die Zuweisung des Zählers auf **Gemeinschaft** gesetzt wird. Siehe
[Messpunkte](04-metering-points.md#geteilte-allgemeinstrom-messpunkte).

**Auflösung**
Aggregationsstufe eines Messdatendiagramms: stündlich, täglich oder monatlich. Die Messwerte selbst
sind meist 15-Minuten- oder Stundenwerte. Siehe [Messdatenanalyse](06-metering-analysis.md).

**Aufteilungsschlüssel**
Einstellung an einem geteilten Gebührentarif, die festlegt, wie der Betrag aufgeteilt wird: zu
gleichen Teilen auf die Teilnehmer (Standard) oder nach Zuteilungsgewicht. Siehe
[Tarifkonfiguration](07-tariff-configuration.md#wie-eine-geteilte-gebühr-aufgeteilt-wird).

## B

**Bidirektionaler Zähler**
Ein bidirektionaler Zähler misst Bezug und Einspeisung am Messpunkt getrennt. Liegt die Solaranlage
hinter dem Zähler, erfasst dieser nur den Überschuss als Einspeisung.

## C

**camt.054**
Detailanzeige der Bank zu eingegangenen Zahlungen, als XML-Datei im E-Banking erhältlich.
Siehe [Zahlungen von der Bank importieren](09-invoice-management.md#zahlungen-von-der-bank-importieren).

## D

**Datenqualität**
Bewertung der Vollständigkeit und des Zustands von Messdaten. Grün (vollständig), Gelb (teilweise
Lücken), Rot (grosse Lücken). Siehe [Messdatenanalyse](06-metering-analysis.md).

## E

**Eigenverbrauch / Autarkiegrad**
Der **Eigenverbrauch** misst, wie viel der Produktion lokal genutzt wird. Der **Autarkiegrad**
(Eigenversorgung) misst, wie viel des Verbrauchs durch diese Produktion gedeckt wird. Nutzt die
Gemeinschaft 60 von 80 kWh ihrer Produktion bei 100 kWh Gesamtverbrauch, beträgt die
Eigenverbrauchsquote 75 % und der Autarkiegrad 60 %.

**Einheitstarif**
Konstanter Preis pro kWh über den ganzen Tag / die gesamte Periode. Gegensatz zu HT/NT
(zeitabhängig).

**Einsicht (nur lesen)**
Eine Person mit Lesezugriff auf die Verwaltungsdaten der Gemeinschaft. Siehe
[Rollen und Berechtigungen](11-roles-and-permissions.md).

**Einspeisetarif**
Preis pro kWh, der für zurückgespeiste Produktion gutgeschrieben wird.

**Einspeisung**
Von einem Teilnehmer erzeugte Energie (z. B. aus Solaranlagen), die in die Gemeinschaft oder ins
externe Netz zurückgespeist wird. Typischerweise tiefer vergütet als der Lokalstrompreis. Siehe
[Tarifkonfiguration](07-tariff-configuration.md).

**Energietarif**
Preis pro kWh für lokalen oder Netzbezug bzw. Gutschrift für Produktion. Siehe
[Tarifkonfiguration](07-tariff-configuration.md).

**Entwurfsrechnung**
Rechnung im Anfangszustand, noch nicht freigegeben. Kann nicht bearbeitet, aber neu generiert oder
gelöscht werden. Siehe [Rechnungsverwaltung](09-invoice-management.md).

**Export / ExportedEnergy (Netzeinspeisung)**
Der Teil der Produktion, den die Gemeinschaft im selben Intervall nicht nutzt und ins Netz abgibt.

## F

**Fixgebühr**
Feste monatliche oder jährliche Gebühr (unabhängig vom Verbrauch), z. B. Verwaltungsgebühr oder
Zählergebühr. Wird je Teilnehmer, je Messpunkt oder geteilt auf die Gemeinschaft berechnet — siehe **Geteilte
Gebühr** und [Tarifkonfiguration](07-tariff-configuration.md).

## G

**Gemeinschaft**
Siehe **ZEV**.

**Gemeinschaftsanteil**
Diese Kennzeichnung auf der Rechnung unterscheidet den gewichteten Anteil eines Teilnehmers an
einem Gemeinschaftsmesspunkt von seinem persönlichen Verbrauch.

**Gemeinschaftsmesspunkt**
Ein Messpunkt mit Zuteilungsmodus **Gemeinschaft**: Energie und Messpunktgebühren werden nach
Zuteilungsgewicht auf alle berechtigten Teilnehmer verteilt statt dem Inhaber allein belastet. Der
eingetragene Inhaber bleibt unverändert. Siehe
[Messpunkte](04-metering-points.md#geteilte-allgemeinstrom-messpunkte).

**Geteilte Gebühr**
Eine Fixgebühr, bei der der konfigurierte Betrag jener für die **gesamte Gemeinschaft** ist,
aufgeteilt auf die im jeweiligen Monat aktiven Teilnehmer — nicht der Betrag pro Person. Für
gemeinsam getragene Kosten wie Hauswartvertrag oder Versicherung.

**Grundeigentümer**
Eigentümer eines Grundstücks oder Gebäudes in der Gemeinschaft. Ein ZEV kann mehrere haben, wie bei
einem vZEV üblich. Die Rolle verleiht allein keinen Zugriff in openZEV. Siehe
[Personen & Zugang](02-zev-setup.md#tab-personen--zugang).

**Gültigkeitsdauer**
Datumsbereich, in dem ein Teilnehmer oder eine Messpunktzuweisung aktiv ist. Festgelegt durch **Gültig
ab** und **Gültig bis**.

## H

**HT (Hochtarif)**
Höherer Preis pro kWh während Spitzenzeiten (z. B. 06:00–22:00). Verwendet in zeitabhängigen
Tarifen. Gegensatz zu **NT**.

## I

**Import**
Hochladen von Messdaten (CSV, Excel, SDAT-CH) in openZEV. Siehe
[Messdaten importieren](05-metering-import.md).

## L

**Lokalenergie**
Von einem Teilnehmer verbrauchte Energie aus der Eigenproduktion des ZEV (nicht aus dem externen
Netz). Typischerweise günstiger als Netzenergie. Siehe
[Abrechnung](08-billing-allocation-explained.md).

**Lokaler Pool**
Gesamte innerhalb des ZEV zu einem Zeitstempel verfügbare Energie = min(Produktion, Verbrauch).
Siehe [Abrechnung](08-billing-allocation-explained.md).

**Lokaltarif**
Preis pro kWh für verbrauchte Lokalenergie.

**Lücke**
Ein oder mehrere aufeinanderfolgende Tage ohne Messwerte (fehlend) oder mit unvollständigen
Messwerten (teilweise). Die [Datenqualität](06-metering-analysis.md#wie-lücken-erkannt-werden) weist
beide Arten getrennt aus.

## M

**Messpunkt**
Ort, an dem ein Energiefluss gemessen wird, einem Teilnehmer für einen Gültigkeitszeitraum
zugewiesen. Misst Verbrauch, Produktion oder beides. Seine ID ordnet importierte Messwerte anhand
der Kennung der Datenquelle zu, die auch eine Geräteseriennummer sein kann. Messpunkt und physisches
Gerät sind verschieden. Siehe [Messpunkte](04-metering-points.md).

**Messwert**
Einzelmessung von Energieverbrauch oder -produktion zu einem bestimmten Zeitstempel. Einheit: kWh.

**MSID**
Messpunktkennung zum Zuordnen importierter Messwerte zu einem Messpunkt. Siehe [Messpunkt](#m).

**MWST**
Mehrwertsteuer. In der Schweiz 8.1 % (Normalsatz seit 2024). Die Anwendung hängt von der
MWST-Behandlung des ZEV ab. Siehe
[ZEV-Einrichtung → MWST-Konfiguration](02-zev-setup.md#mwst-konfiguration).

## N

**Netzenergie**
Aus dem externen Netz bezogene Energie (nicht durch ZEV-Produktion gedeckt). Typischerweise teurer
als Lokalenergie. Siehe [Abrechnung](08-billing-allocation-explained.md).

**Netztarif**
Preis pro kWh für verbrauchte Netzenergie.

**NT (Niedertarif)**
Tieferer Preis pro kWh während Schwachlastzeiten (z. B. 22:00–06:00). Verwendet in zeitabhängigen
Tarifen. Gegensatz zu **HT**.

## P

**Partei**
Eine Person oder Organisation, mit der eine Gemeinschaft zu tun hat: ein Teilnehmer,
Rechnungssteller, Vertretung, Grundeigentümer oder ein weiterer Kontakt. Eine Partei kann mehrfach
teilnehmen (nach Umzug innerhalb der Gemeinschaft) und mehrere Rollen innehaben. Siehe
[Personen & Zugang](02-zev-setup.md#tab-personen--zugang).

**Periode**
Zeitfenster für Abrechnung oder Analyse (Tag, Woche, Monat, Quartal, Jahr).

**Produktion**
Von einem Teilnehmer erzeugte Energie (z. B. Solar), die in die Gemeinschaft oder ins Netz
eingespeist wird. Gemessen durch Produktions- oder bidirektionale Zähler.

**Produktionszähler**
Siehe **Messpunkt**, Typ *Produktion*.

## R

**Rechnung**
Für einen Teilnehmer erstellte Abrechnung über eine Abrechnungsperiode. Enthält Energiekosten und
Fixgebühren. Siehe [Rechnungsverwaltung](09-invoice-management.md).

**Rechnungssteller**
Die Partei, von der Rechnungen, Verträge und Jahresabrechnungen eines ZEV stammen: Ihr Name und ihre
Adresse stehen im Dokumentkopf, und sie ist Zahlungsempfänger der QR-Rechnung. Die Rolle ist datiert —
ein früheres Dokument nennt weiterhin den damaligen Rechnungssteller — und ihr Konto verwaltet den
ZEV in openZEV. Siehe [Personen & Zugang](02-zev-setup.md#tab-personen--zugang).

## S

**SDAT-CH**
Schweizer Standard für den Messdatenaustausch. openZEV importiert E66-`ValidatedMeteredData`-Dateien
für die ZEV-/vZEV-Abrechnung (manueller XML-/gzip-Upload) — keinen vollständigen Austausch für alle
Marktrollen. Siehe [Messdaten importieren](05-metering-import.md).

## T

**Tarif**
Preisregel für Energie oder Fixgebühren: Energietarif (pro kWh) oder Fixgebühr (monatlich/jährlich,
pro Messpunkt oder geteilt). Siehe [Tarifkonfiguration](07-tariff-configuration.md).

**Tarifperiode**
Ein Preis eines kWh-Tarifs mit Zeiten, Wochentagen und Monaten der Gültigkeit (Einheitstarif, HT, NT
oder benanntes Zeitband). Siehe [Tarifkonfiguration](07-tariff-configuration.md#tarifperioden).

**Teilnehmer**
Mitglied einer ZEV-Gemeinschaft mit Messpunkten sowie Energieverbrauch/-produktion. Siehe
[Teilnehmer verwalten](03-participant-management.md).

## U

**Überschussmessung (Net Metering)**
Liegt die Erzeugung hinter einem bidirektionalen Zähler, erfasst dieser nur Überschusseinspeisung
und restlichen Netzbezug. Der direkt im Gebäude verbrauchte Strom überquert den Zähler nie. Eine
Bruttomessung nutzt einen separaten Zähler für die gesamte Erzeugung. Bei Überschussmessung blendet
openZEV den zählerbasierten Autarkiegrad aus; [eigene Energiedaten](20-energy-data.md) können die
fehlenden Zahlen liefern. Siehe
[Erzeugung hinter dem Zähler](04-metering-points.md#erzeugung-hinter-dem-zähler).

## V

**Verbrauch**
Aus dem Netz oder der ZEV-Produktion bezogene Energie. Gemessen durch Verbrauchs- oder
bidirektionale Zähler.

**Versandte Rechnung**
Eine per E-Mail versandte oder nach anderer Zustellung als versendet markierte Rechnung. Siehe
[Rechnungsverwaltung](09-invoice-management.md).

**Vertretung**
Wer die Gemeinschaft gegenüber dem Netzbetreiber vertritt, z. B. eine Liegenschaftsverwaltung. Die
Rolle ist datiert, und ihr Konto verwaltet den ZEV in openZEV. Siehe
[Personen & Zugang](02-zev-setup.md#tab-personen--zugang).

**Verwaltung**
Eine Person, die Einstellungen, Abrechnung und Zugriff eines ZEV verwaltet. Rechnungssteller und
Vertretung besitzen diesen Zugriff während ihrer Amtszeit. Weitere Verwalter erhalten ihn unter **Personen
& Zugang**. Siehe [Rollen und Berechtigungen](11-roles-and-permissions.md).

## W

**Wertquote**
Die rechtliche Wertquote eines Stockwerkeigentumsanteils nach Art. 712e ZGB. openZEV bildet sie **nicht**
ab: Das Zuteilungsgewicht ist eine einfache relative Zahl, die die Gemeinschaft selbst festlegt. Sie
dürfen Wertquoten als Gewichte eintragen, dies ist jedoch eine Entscheidung der Gemeinschaft und
keine vom System erzwungene rechtliche Abbildung.

## Z

**Zeitstempel**
Spezifischer Zeitpunkt, zu dem ein Messwert erfasst wurde (z. B. 2026-01-15 14:00:00).

**Zeitzone**
Offset zur Interpretation eines Zeitstempels. Messwerte werden als exakte Zeitpunkte gespeichert;
Tage, Abrechnungsperioden, Tarifstunden und Diagramme nutzen Schweizer Zeit (CET/CEST). Zeitstempel
ohne Offset in einer Importdatei werden als Schweizer Zeit gelesen, ausser der Import gibt *UTC* an.
Siehe [Messdaten importieren](05-metering-import.md#umgang-mit-zeitstempeln).

**ZEV / vZEV**
Zusammenschluss zum Eigenverbrauch (Eigenverbrauchsgemeinschaft) nach Schweizer Recht: Mitglieder
teilen lokal erzeugte Energie. In einem ZEV sitzen sie hinter einem gemeinsamen Netzanschluss; in
einem virtuellen ZEV (vZEV) behalten sie ihre eigenen Anschlüsse. Siehe
[ZEV-Einrichtung](02-zev-setup.md).

**ZEV-Geltungsbereich**
openZEV trennt die Daten der einzelnen ZEVs. Personen mit der Rolle **Verwaltung** oder
**Einsicht** sehen nur Daten der Gemeinschaften, für die sie eine Zugriffsberechtigung haben.
Teilnehmer sehen ihre eigenen Daten und bei Erreichen der Datenschutzschwelle auch die Gesamtwerte
ihres ZEV.

**Zusatzkosten**
Einmalige Kosten wie Porto oder eine Reparatur. Sie erscheinen unter *Weitere Kosten* auf den
entsprechenden Rechnungen und bleiben bei einer Neugenerierung erhalten. Siehe
[Zusatzkosten](07-tariff-configuration.md#zusatzkosten).

**Zuteilung**
Aufteilen lokal verbrauchter Energie proportional zum Verbrauch jedes Teilnehmers im selben
Intervall. Siehe
[So funktionieren Energieaufteilung und Abrechnung](08-billing-allocation-explained.md).

**Zuteilungsgewicht**
Eine einfache relative Zahl pro Teilnehmer, die festlegt, welchen Anteil an gemeinsamen Kosten er
trägt — kein Prozentsatz und keine Wertquote. Standardwert ist `1`, wodurch gemeinsame Kosten
gleichmässig aufgeteilt werden. Siehe
[Teilnehmer verwalten](03-participant-management.md#zuteilungsgewicht).

**Zuteilungsmodus**
Einstellung an einer Messpunktzuweisung, die festlegt, wer den Zähler bezahlt: **Persönlich**
(allein der zugewiesene Teilnehmer, Standard) oder **Gemeinschaft** (nach Zuteilungsgewicht auf alle
Teilnehmer verteilt). Siehe [Messpunkte](04-metering-points.md#geteilte-allgemeinstrom-messpunkte).

---

## Verwandte Konzepte

### Abrechnungsmodell

Für jedes Intervall teilt openZEV den Verbrauch zwischen Lokal- und Netzenergie auf und wendet die
dann gültigen Tarife an. Es summiert die Beträge über die Abrechnungsperiode und addiert allfällige
Fixgebühren. Siehe
[So funktionieren Energieaufteilung und Abrechnung](08-billing-allocation-explained.md).

### Datenschutz

Der Datenzugriff hängt von der Rolle und der Gemeinschaft ab. Teilnehmer sehen ihre eigenen
Daten und bei Erreichen der Datenschutzschwelle auch die Gesamtwerte ihres ZEV. Wer eine Gemeinschaft
verwaltet oder Einsichtsrechte hat, sieht die Daten dieser Gemeinschaft. Admins haben Zugriff auf alle Gemeinschaften. Siehe
[Rollen und Berechtigungen](11-roles-and-permissions.md).

### Audit-Pfad

Protokoll von Aktionen, Daten und Änderungen. Admins sehen alle Ereignisse. Verwaltung und Einsicht
sehen Ereignisse ihrer Gemeinschaften. Siehe
[Rollen und Berechtigungen](11-roles-and-permissions.md).

## Funktionsmatrix nach Rolle

Jedes Konto hat die Plattformrolle **Admin** oder **Benutzer**. Admins können alle Gemeinschaften
verwalten. Für Benutzer legt jede Gemeinschaft die Berechtigungen separat fest — als Verwaltung,
Einsicht oder Teilnehmer. Die vollständige Zugriffsmatrix finden Sie unter
[Rollen und Berechtigungen](11-roles-and-permissions.md#zugriffskontrollmatrix).
