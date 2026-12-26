# So funktionieren Energieaufteilung und Abrechnung

## Grundprinzip: Faire Aufteilung

openZEV teilt den verfügbaren Solarstrom proportional zum Verbrauch jedes Teilnehmers im selben
Messintervall auf. Das Netz liefert den Rest. Ein Intervall kann 15 Minuten, 30 Minuten, eine Stunde
oder ein Tag sein.

![Energiebilanz: Wie Solar- und Netzstrom zu den Teilnehmern gelangt](../screenshots/02c-energy-balance.png)

## Eingangsdaten für eine Rechnung

Für jedes Intervall der Abrechnungsperiode summiert openZEV Verbrauch (`IN`) und Produktion (`OUT`)
aller relevanten Zähler der Gemeinschaft. Ein Zähler ohne Zuweisung in diesem Intervall trägt
dennoch zu den Summen bei.

Bei einem persönlichen Zähler geht der Messwert an den Teilnehmer, dessen Zuweisung das **Schweizer
Kalenderdatum** des Messwerts abdeckt — einschliesslich des ersten und letzten Tages der Zuweisung.
Deckt keine Zuweisung diesen Tag ab, wird niemand für diesen Messwert abgerechnet.
[Allgemeinstromverbrauch](#gemeinschaftszähler-allgemeinstrom) wird aufgeteilt. openZEV wendet die
Tarife der Gemeinschaft für die Abrechnungsperiode an.

## Zeitstempelgenaue Aufteilung

Zu jedem Zeitpunkt $t$ (z. B. einer Stunde) berechnet openZEV:

### 1) Lokaler Pool

Der lokale Pool ist der kleinere Wert aus Produktion und Verbrauch im selben Intervall.

$$L(t) = \min(P_z(t), C_z(t))$$

Dabei gilt:
- $P_z(t)$ = gesamte ZEV-Produktion zum Zeitstempel $t$
- $C_z(t)$ = gesamter ZEV-Verbrauch zum Zeitstempel $t$
- $L(t)$ = lokaler Pool

### 2) Lokaler Energieanteil pro Teilnehmer

Entfallen in einem Intervall 20 % des gesamten Stromverbrauchs des ZEV auf einen Teilnehmer,
erhält er 20 % des lokalen Pools, höchstens jedoch so viel, wie er selbst verbraucht.

$$E_{local,p}(t) = \begin{cases}
\min\left(C_p(t),\; L(t) \cdot \frac{C_p(t)}{C_z(t)}\right) & \text{falls } C_z(t) > 0 \\
0 & \text{falls } C_z(t) = 0
\end{cases}$$

Dabei gilt:
- $C_p(t)$ = Verbrauch des Teilnehmers zur Zeit $t$
- $C_z(t)$ = gesamter ZEV-Verbrauch zur Zeit $t$
- $E_{local,p}(t)$ = lokaler Energieanteil des Teilnehmers

### 3) Netzenergie pro Teilnehmer

Das Netz liefert den Rest des Verbrauchs jedes Teilnehmers.

$$E_{grid,p}(t) = C_p(t) - E_{local,p}(t)$$

Die Produktion fliesst in den Gemeinschaftspool. Benötigt der ZEV in einem Intervall Strom aus dem
Netz, kann openZEV auch Teilnehmern Netzstrom verrechnen, die mehr produzieren als sie verbrauchen.

## Aggregation über die Periode

Über eine vollständige Abrechnungsperiode (z. B. einen Kalendermonat) werden die Messwerte summiert:

- **Lokalenergie der Periode:** Summe von $E_{local,p}(t)$ über alle Zeitstempel
- **Netzenergie der Periode:** Summe von $E_{grid,p}(t)$ über alle Zeitstempel
- **Einspeisung der Periode:** Anteil des Teilnehmers am ins Netz exportierten Überschuss, summiert
  über alle Intervalle

Beispiel: Über den Januar (744 Stunden)
- Alice bezog: 168 kWh lokal + 98 kWh Netz = 266 kWh gesamt
- Bob bezog: 240 kWh lokal + 147 kWh Netz = 387 kWh gesamt

## Tarifanwendung

Sobald die Energie aufgeteilt ist, werden die Tarife je Energietyp angewendet:

| Energietyp | Angewendeter Tarif | Preis |
| --- | --- | --- |
| Lokalenergie | Lokaltarif, zum Beispiel HT/NT oder fester Produzentenanteil | z. B. 0.10–0.12 CHF/kWh |
| Netzenergie | Netztarif (HT/NT nach Stunde) | z. B. 0.18–0.28 CHF/kWh |
| Eingespeiste Produktion | Einspeisetarif oder [Prozentsatz des Netzpreises](07-tariff-configuration.md#prozentsatz-der-energietarife) | z. B. 0.08 CHF/kWh |

Bei einem [festen Produzentenanteil](07-tariff-configuration.md#fester-produzentenanteil) entspricht
der Lokalpreis zunächst dem Einspeisereferenzpreis plus dem Produzentenanteil mal (Netzpreis minus
Einspeisereferenzpreis). Je nach Einstellung enthält der Referenzpreis auch Zuschläge. Je Intervall
wendet openZEV zuerst die optionale Untergrenze von null und dann die optionale Obergrenze an.
Bei diesem Tarif zahlen Käufer und erhalten Produzenten vor separaten Gebühren denselben Preis.
Rechnungszeilen zeigen den nach den eigenen kWh gewichteten Durchschnitt.
Zwei Teilnehmer können deshalb unterschiedliche Durchschnitte sehen.

**Fortsetzung des Beispiels:**

Alices Belastungen (Januar, Beispielsätze):
- Lokalenergie: 168 kWh × 0.11 CHF/kWh (Durchschnitt HT/NT) = **CHF 18.48**
- Netzenergie: 98 kWh × 0.23 CHF/kWh (Durchschnitt HT/NT) = **CHF 22.54**
- Einspeisevergütung (falls vorhanden): 5 kWh × 0.08 CHF/kWh = **CHF −0.40**
- Fixgebühr: CHF 50/Monat = **CHF 50.00**

**Zwischensumme Rechnung:** 18.48 + 22.54 − 0.40 + 50.00 = **CHF 90.62**

Bei einem MWST-pflichtigen ZEV mit 8.1 % reduziert die Einspeisegutschrift von CHF 0.40 den
Zahlbetrag von Alice. Ihre MWST-Basis umfasst die verbrauchte Energie und die Gebühr.

- **MWST-Basis** = 18.48 + 22.54 + 50.00 = **CHF 91.02**
- **MWST** = 91.02 × 0.081 = **CHF 7.37** (gerundet)
- **Rechnungstotal** = 90.62 + 7.37 = **CHF 97.99** vor einer allfälligen 5-Rappen-Rundung

## Verhalten von Fixgebühren

Bei teilnehmerbezogenen und geteilten [Gebühren](07-tariff-configuration.md#fixgebühren-tarif) zählt
ein einziger Tag Überschneidung zwischen Mitgliedschaft, Abrechnungsperiode und Tarifversion als
ganzer Monat. Geteilte Gebühren werden auf die berechtigten Mitglieder aufgeteilt. Bei
Jahresgebühren beträgt der Monatsbetrag ein Zwölftel des Jahrespreises. Negative Preise erscheinen
als Gutschriften.

| Gebühr gilt für | Monatstarif | Jahrestarif |
| --- | --- | --- |
| Jeden Teilnehmer | `monthly_fee` | `yearly_fee` |
| Jeden im abrechenbaren Teil des Monats zugewiesenen Messpunkt | `per_metering_point_monthly_fee` | `per_metering_point_yearly_fee` |
| Die ganze Gemeinschaft, gleichmässig oder nach Gewicht | `shared_monthly_fee` | `shared_yearly_fee` |

**Beispiel:** ZEV mit 3 Teilnehmern, jeweils 1 Zähler

Januar, pro Teilnehmer:
- Monatliche Verwaltungsgebühr: CHF 50 → **CHF 50 pro Person**
- Zählergebühr (1 Zähler pro Person): CHF 5 → **CHF 5 pro Person**
- Geteilte Hauswartgebühr, CHF 90 für die Gemeinschaft → **CHF 30 pro Person**

Jede Januarrechnung enthält also CHF 85 Fixgebühren, und der ZEV nimmt 3 × 50 + 3 × 5 + 90 = **CHF
255** ein.

Beachten Sie den Unterschied: Eine **monatliche Gebühr** von CHF 50 bedeutet CHF 50 *pro Teilnehmer*
(CHF 150 Einnahmen), während eine **geteilte** Gebühr von CHF 90 insgesamt CHF 90 für die
Gemeinschaft bedeutet, unabhängig von der Mitgliederzahl.

### Geteilte Gebühren bei wechselnder Mitgliedschaft

openZEV berechnet die Aufteilung **jeden Monat** für jede Tarifversion neu. Ist niemand berechtigt,
zahlt niemand die Gebühr dieses Monats.

**Beispiel — CHF 60/Monat geteilt, abgerechnet Januar bis März:**

| | Jan | Feb | Mär | Total |
|---|---|---|---|---|
| Alice (gesamte Periode) | 20.00 | 20.00 | 20.00 | 60.00 |
| Bob (gesamte Periode) | 20.00 | 20.00 | 20.00 | 60.00 |
| Carol (Eintritt 1. Feb) | — | 20.00 | 20.00 | 40.00 |
| Dave (Austritt 31. Jan) | 20.00 | — | — | 20.00 |
| **Eingezogen** | 60.00 | 60.00 | 60.00 | **180.00** |

Dave erhält eine Rechnung für Januar, seinen einzigen Mitgliedsmonat, sofern seine Mitgliedschaft
nicht archiviert wurde. Die Gebühr wird jeden Monat auf drei Personen verteilt. Ab Februar tritt
Carol an Daves Stelle.

Geht der Betrag nicht glatt auf, rundet openZEV den Anteil auf jeder Rechnung einzeln auf den
nächsten Rappen. Dadurch nimmt die Gemeinschaft einige Rappen mehr oder weniger ein. Bei CHF 100
und 3 Teilnehmern sind es je CHF 33.33 (Total CHF 99.99), bei 6 Teilnehmern je CHF 16.67
(Total CHF 100.02). Siehe
[Rundung und MWST](#rundung-und-mwst) unten.

Eine geteilte Gebühr kann auch nach **Zuteilungsgewicht** statt pro Kopf aufgeteilt werden — siehe
[Aufteilungsschlüssel](07-tariff-configuration.md#wie-eine-geteilte-gebühr-aufgeteilt-wird).
Multiplizieren Sie für jeden Monat die Gebühr mit dem Gewicht des Teilnehmers und teilen Sie das
Ergebnis durch die Summe der Gewichte aller in diesem Monat beteiligten Teilnehmer.

## Gemeinschaftszähler (Allgemeinstrom)

Ein Allgemeinstromzähler misst gemeinsamen Verbrauch, z. B. in Treppenhaus, Lift, Waschküche oder an
einer gemeinsamen Wärmepumpe.

Bei einer [Gemeinschaftszuweisung](04-metering-points.md#geteilte-allgemeinstrom-messpunkte) teilt
openZEV den Verbrauch des Zählers in Lokal- und Netzenergie auf. Es verteilt jeden Anteil nach
[Zuteilungsgewicht](03-participant-management.md#zuteilungsgewicht) auf die berechtigten Teilnehmer
und wendet die üblichen Tarife auf jeden Anteil an. Der Zählerinhaber zahlt seinen Anteil wie alle
anderen.

**Beispiel — 12 kWh Allgemeinstrom an einem Tag, vier Teilnehmer:**

| Teilnehmer | Gewicht | Anteil | Abgerechnet |
| --- | --- | --- | --- |
| Alice | 1 | 12.5 % | 1.5 kWh |
| Bob | 1 | 12.5 % | 1.5 kWh |
| Carol | 2 | 25.0 % | 3.0 kWh |
| Dave | 4 | 50.0 % | 6.0 kWh |
| **Total** | **8** | **100 %** | **12 kWh** |

Diese kWh werden zu den eigenen Werten `total_local_kwh` / `total_grid_kwh` jedes Teilnehmers
addiert, und ihre Rechnungszeilen tragen die Markierung **Gemeinschaftsanteil**, damit der geteilte
Teil neben dem persönlichen Verbrauch sichtbar ist.

### Berechtigung wird tagesgenau geprüft

Gemeinschaftsenergie nutzt das **Datum** des Messwerts, nicht den Monat. Wer am 16. Februar
eintritt, zahlt nichts für Allgemeinstrom vom 15. Februar, und der Anteil austretender Mitglieder
endet an ihrem Austrittsdatum.

> **Messpunktgebühren werden monatlich berechnet.** Der aktuelle Status des Messpunkts spielt keine
> Rolle. Bei mehreren Zuweisungen im abrechenbaren Teil des Monats bestimmt diejenige mit dem
> spätesten Beginn, wer die Gebühr zahlt und ob sie aufgeteilt wird. Für die Energie bestimmt openZEV
> anhand des Schweizer Datums des Messwerts, wer an der Aufteilung der kWh je Intervall teilnimmt.

### Produktion wird symmetrisch geteilt

Misst ein Gemeinschaftszähler die Produktion oder beide Richtungen, schreibt openZEV den
berechtigten Teilnehmern die gemessene Produktion gut. Für die Aufteilung gelten dieselben Gewichte
und Berechtigungsregeln wie beim Verbrauch.

### Ein Zähler kann mitten in der Periode wechseln

Die Zuteilung wird pro Messwert aufgelöst; ein Zähler, der im Januar auf **Persönlich** und ab
Februar auf **Gemeinschaft** steht, wird also auf beiden Seiten korrekt abgerechnet: Der Inhaber
zahlt den Januar allein, und der Februar wird aufgeteilt. Nichts geht verloren und nichts wird
doppelt abgerechnet.

## Rundung und MWST

**Genauigkeit:**
- Energiemengen: 4 Nachkommastellen (0.0001 kWh), kaufmännisch (half-up) gerundet
- Einheitspreise: 5 Nachkommastellen (z. B. 0.12345 CHF/kWh)
- Positionsbeträge: openZEV rundet die Summe je Tarif und Positionsart auf Rappen und verteilt
  Rundungsdifferenzen auf die Tarifperioden.
- Die Zwischensumme ist die Summe der Positionsbeträge.

**MWST** richtet sich nach der [MWST-Behandlung](02-zev-setup.md#mwst-konfiguration) des ZEV.

- **MWST-pflichtig** — openZEV fügt MWST auf die Leistungen des ZEV an den Teilnehmer hinzu.
  Verbrauch, Gebühren und steuerbare Zusatzkosten zählen zur MWST-Basis. Rabatte auf diese
  Leistungen mindern sie. Produzentenvergütungen und
  [durchlaufende Auslagen](07-tariff-configuration.md#mwst) bleiben ausserhalb.
- **Nicht pflichtig – MWST in die Preise einrechnen** — Netzenergie, Netznutzung, Abgaben und
  Messung werden mit dem Satz hochgerechnet; keine MWST-Zeile
- **Nicht MWST-pflichtig** — überhaupt keine MWST
- Massgeblich ist der am Enddatum der Rechnungsperiode gültige Satz aus
  [Plattform → Einstellungen → MWST](14-admin-console.md#mwst-einstellungen)
- Ist kein Satz aktiv, gilt standardmässig 0 % MWST

Persönliche und geteilte Einspeisung bleiben ausserhalb der MWST-Basis des Teilnehmers, auch wenn
ein negativer Einspeisepreis eine Belastung erzeugt. Prüfen Sie Ihren Netzvertrag und allfällige
MWST-Pflichten von Produzenten mit Ihrer Treuhand- oder Steuerberatung.

**Endbetrag**

$$\text{Rechnungstotal} = \text{Zwischensumme} + \text{MWST} + \text{Rundungsdifferenz}$$

## Ablaufdiagramm der Abrechnung

```mermaid
flowchart TD
  A[Rechnungserstellung starten] --> B[IN/OUT-Messwerte der Teilnehmer in der Periode laden]
  B --> C[ZEV-Gesamtwerte IN/OUT je Zeitstempel laden]
  C --> D[Aktive Tarife + Tarifperioden laden]
  D --> E[Für jedes Verbrauchs- oder Produktionsintervall]
  E --> F[Lokalen Pool berechnen = min ZEV-Produktion, ZEV-Verbrauch]
  F --> G[Lokalen Anteil proportional zuweisen]
  G --> H[Verbleibenden Netzbezug berechnen]
  H --> I[Lokal-/Netztarife zum Zeitstempel anwenden]
  I --> J[Lokalverkäufe gutschreiben und Einspeisung zum Einspeisetarif bewerten]
  J --> K[Fixgebührentarife nach Monats-/Messpunktregeln anwenden]
  K --> P[Zusatzkosten nach Datum aufteilen]
  P --> L[Beträge runden und Rundungsdifferenzen auf Positionen verteilen]
  L --> M[MWST gemäss MWST-Behandlung des ZEV anwenden]
  M --> Q[Optionale Schlussrundung anwenden]
  Q --> N[Rechnung + Positionen erstellen]
  N --> O[Ende]
```

Implementierungsreferenz: `backend/invoices/engine.py` (`generate_invoice`).

## Vertrauen und Überprüfbarkeit

Prüfen Sie die Abrechnungsperiode und vergleichen Sie dann Messwerte und Tarife mit der Rechnung.

1. Lokalenergie plus Netzenergie ergibt den Verbrauch. Prüfen Sie die Einspeisung separat.
2. Preise entsprechen den anwendbaren Tarifen. Ein positiver Einspeisepreis ergibt eine Gutschrift,
   ein negativer eine Belastung.
3. Positionssummen und MWST sind auf Rappen gerundet. Zwischensumme plus allfällig separat
   ausgewiesene MWST und Rundungsdifferenz ergibt das Rechnungstotal.

## Warum zeitstempelgenaue Aufteilung?

Zwei Haushalte können im Monat gleich viel verbrauchen und unterschiedlich viel zahlen. Mit
Viertelstunden-, Halbstunden- oder Stundenmesswerten versorgt mittags erzeugter Solarstrom Geräte,
die dann laufen. Nach Sonnenuntergang kann er den Verbrauch nicht decken. Tagesmesswerte fassen den
ganzen Tag zusammen, sodass selbst Abendverbrauch einen Anteil der Mittagsproduktion erhält.

## Sonderfälle

### Kein Gemeinschaftsverbrauch

Wenn niemand Energie verbraucht, ist der lokale Pool null. Die gesamte Produktion geht ins Netz und
wird zum Einspeisetarif abgerechnet.

### Teilweise Messung

Fehlen am Zähler eines Teilnehmers Messwerte in einer Periode:
- Nichts wird geschätzt — die fehlenden Intervalle zählen als keine Energie
- Die Bereitschaftsprüfung der Periode auf der **Übersicht** meldet die Lücke vor dem Generieren
- Fehlende Daten importieren und dann die (Entwurfs-)Rechnung neu generieren

### Zählerwechsel

Zuweisungsdaten umfassen beide Randtage. Startet der neue Zähler am 1. Februar, setzen Sie **Gültig
bis** der alten Zuweisung auf den 31. Januar und **Gültig ab** der neuen auf den 1. Februar.

## Rechenbeispiel mit zwei einstündigen Intervallen

| Intervall | Produktion | Verbrauch | Lokaler Pool | Alice (lokal + Netz) | Bob (lokal + Netz) |
| --- | ---: | ---: | ---: | ---: | ---: |
| Vormittag | 10 kWh | 20 kWh | 10 kWh | 4 + 4 kWh | 6 + 6 kWh |
| Nachmittag | 30 kWh | 12 kWh | 12 kWh | 6 + 0 kWh | 6 + 0 kWh |
| **Total** | **40 kWh** | **32 kWh** | **22 kWh** | **10 + 4 kWh** | **12 + 6 kWh** |

Am Nachmittag exportiert die Gemeinschaft die übrigen 18 kWh. Teilnehmer zahlen nur für die 12 kWh,
die sie verbrauchen.

Bei CHF 0.10/kWh für Lokalenergie und CHF 0.30/kWh für Netzenergie zahlt Alice 10 × 0.10 + 4 × 0.30 = **CHF
2.20** für Energie.
