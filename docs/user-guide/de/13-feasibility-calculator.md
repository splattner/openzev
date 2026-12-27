# vZEV-Wirtschaftlichkeitsrechner

Schätzen Sie Kosten und Einsparungen eines geplanten vZEV und sehen Sie, wie sie sich zwischen
Produzenten und Verbrauchern aufteilen. Sie können auch ohne Messwerte starten. Der Rechner lässt
Ihren ZEV unverändert.

![Wirtschaftlichkeitsrechner mit Eingaben und Ergebnissen](../screenshots/18-feasibility-calculator.png)

## Zugriff und Navigation

- In der Seitenleiste verfügbar für **Admins**, **Verwaltung** und **Einsicht**.
- Öffnen Sie **Wirtschaftlichkeit** in der Seitenleiste. Er funktioniert eigenständig — Sie brauchen
  keinen bestehenden ZEV.
- Er ist **standardmässig ausgeschaltet**. Fehlt der Eintrag in der Seitenleiste, schaltet ihn ein
  Admin unter **Plattform → Einstellungen → Funktionen** (`feasibility_calculator_enabled`) ein.

Lässt sich die Verfügbarkeit nicht prüfen, wählen Sie **Erneut versuchen**. Eine Meldung über die
Deaktivierung bedeutet, dass der Rechner auf dieser Instanz ausgeschaltet ist.

## Womit er vergleicht (Referenzszenario)

Das Referenzszenario nimmt an, dass Produzenten ihre gesamte Produktion zur Einspeisevergütung ins
Netz verkaufen und Verbraucher ihren gesamten Strom zum Netzstrompreis beziehen. Einsparungen,
Amortisationsdauer, Rendite (ROI) und Kapitalwert (NPV) vergleichen Ihren vZEV mit dieser Basis.

## Szenario eingeben

Auf breiten Bildschirmen stehen die Eingaben links neben den Ergebnissen, auf schmalen stehen die
Ergebnisse darunter. Die drei Eingabebereiche sind unten beschrieben; Ergebnisse aktualisieren sich
live während der Eingabe.

### Anlage & Energie

Ein Umschalter oben wechselt zwischen **Gesamt** und **Teilnehmer**.

- **Gesamt** — ein Total für die ganze Gemeinschaft:
  - **Jährliche PV-Produktion** — kWh direkt eingeben oder zu **aus kWp** wechseln und Anlagengrösse
    sowie spezifischen Ertrag eingeben (in der Schweiz grob 850–1050 kWh/kWp/Jahr je nach
    Ausrichtung und Standort).
  - **Jahresverbrauch aller Teilnehmer (kWh)** — das Total der Gemeinschaft.
- **Teilnehmer** — fügen Sie für jeden Produzenten, Verbraucher oder Prosumer (beides) eine benannte
  Zeile hinzu. Die Szenario-Summen nutzen nur die benannten Zeilen, und die Ergebnisse zeigen eine
  Aufschlüsselung pro Mitglied.
- **Eigenverbrauchsquote** — der Anteil der Produktion, der zeitgleich vor Ort verbraucht wird. Dies
  ist der grösste Treiber des Ergebnisses; ein typischer Bereich liegt bei 30–70 %. Beim Vorausfüllen
  kann der Rechner die Quote aus Messwerten bestimmen — siehe unten.

### Tarife

Alle Preise sind in CHF/kWh.

| Feld | Bedeutung |
| --- | --- |
| **Netzstrompreis, gesamt** | Was ein Verbraucher dem Netz zahlt: Energie + Netznutzung + Abgaben |
| **Einspeisevergütung** | Was das Netz für eingespeisten Überschuss zahlt |
| **Interner Energiepreis** | Was Verbraucher dem Produzenten innerhalb des vZEV für Lokalenergie zahlen |

Der interne Energiepreis kann als **CHF/kWh** oder als **% des Netzstrompreises** («Lokal = 60 % des
Netzstrompreises») eingegeben werden. Beim Umschalten bleibt der effektive Preis gleich. In einem
vZEV wird Lokalenergie nur als Energie bepreist — es gibt keine separate interne Netznutzungsgebühr.

### Kosten & Annahmen

- **Jährliche Betriebskosten** — Messdienst, Verwaltung, Plattform.
- **Einrichtungskosten** — die einmaligen Mess-/Verwaltungskosten zur Gründung des vZEV.
- **Betrachtungszeitraum (Jahre)** und **Diskontsatz (%)** — zur Berechnung des Kapitalwerts (NPV).

## Aus einem echten ZEV vorausfüllen

Wählen Sie unter **Aus einem echten ZEV vorausfüllen** einen für Sie sichtbaren ZEV und klicken Sie
auf **Laden**. Prüfen Sie diese Schätzungen, bevor Sie sich auf die Ergebnisse verlassen.

- **Teilnehmer** — eine Zeile pro aktivem Mitglied, mit Produktion und Verbrauch hochgerechnet aus
  der vorhandenen Messhistorie. Mitglieder ohne Messwerte werden markiert und erhalten einen groben
  Standardwert.
- **Eigenverbrauchsquote** — der Rechner bestätigt die Quote, wenn er sie aus Messwerten ableiten
  kann.
- **Tarife** — der Netzstrompreis umfasst Energie, Netznutzung und Abgaben. Beim internen
  Energiepreis und bei der Einspeisevergütung berücksichtigt der Rechner auch Energietarife,
  die als Prozentsatz des Netzstrompreises festgelegt sind.

Bei dynamischen Tarifen verwendet der Rechner wie die Tarifübersicht den zeitgewichteten
Durchschnitt der Intervalle, für die Preise vorliegen. Bei einem festen Produzentenanteil
übernimmt er den heutigen Durchschnittspreis nur, wenn für den ganzen Tag Preise vorliegen.
Prüfen Sie, ob sich diese Preise für Ihre Jahresschätzung eignen.

Fehlt ein Preis, behält der Rechner Ihre aktuelle Einstellung bei. Fehlt beispielsweise der
interne Energiepreis und haben Sie ihn als Prozentsatz festgelegt, berechnet der Rechner ihn
aus dem aktualisierten Netzstrompreis. Einen Preis von null übernimmt der Rechner.

Ist ein Preis negativ oder beträgt er mindestens 1’000 CHF/kWh, blendet der Rechner die Ergebnisse
aus, bis Sie den Planwert oder den Prozentsatz anpassen. Ihre Tarife und Rechnungen bleiben
unverändert.

## Ergebnisse lesen

### Kennzahlen

| Kennzahl | Bedeutung |
| --- | --- |
| **Jährlicher Nettonutzen** | Der jährliche Wert, den der vZEV nach Betriebskosten schafft |
| **Amortisationsdauer** | Jahre, bis der Nettonutzen die Einrichtungskosten deckt |
| **Rendite (ROI)** | Jährlicher Nettonutzen ÷ Einrichtungskosten |
| **Kapitalwert (NPV)** | Abgezinster Wert über den Betrachtungszeitraum abzüglich Einrichtungskosten |
| **Eigenverbrauch** | Lokal produzierte und verbrauchte kWh |
| **Autarkiegrad** | Anteil des Verbrauchs, der durch Lokalenergie gedeckt wird |

### Wer profitiert

Teilt den Jahreswert zwischen **Verbrauchern** (Ersparnis gegenüber Netzbezug) und **Produzenten**
(Mehrerlös gegenüber Netzeinspeisung) auf. Der lokale Beitrag jedes Mitglieds folgt seinem Anteil an
der Gemeinschaftsproduktion, sein Bezug aus dem Pool seinem Anteil am Gemeinschaftsverbrauch.

### Energiefluss

Ein Sankey-Diagramm zeigt, wohin die Energie fliesst: Produzenten → gesamte Lokalproduktion →
Eigenverbrauch vs. Einspeisung sowie Netzbezug → Verbraucher. Sichtbar im Modus Teilnehmer.

### Diagramme

- **Sensitivität Eigenverbrauchsquote** — zeigt, wie sich der jährliche Nettonutzen ändert, wenn der
  Eigenverbrauch von Ihrer Schätzung abweicht. Das Diagramm markiert Ihr Szenario und — sofern
  erreichbar — die geschätzte Quote zur Deckung der jährlichen Betriebskosten (ohne
  Einrichtungskosten).
- **Fairness des internen Preises** — wie sich der Wert zwischen Produzent und Verbrauchern bei
  wechselndem internem Energiepreis aufteilt, mit empfohlenem Bereich und Markierung «Gleichverteilung».
  Eine gleiche Aufteilung ist nicht zwingend fair: Der Produzent trägt allein
  Einrichtungskosten und Betriebsverantwortung; der empfohlene Bereich stellt daher sicher, dass
  sein Gewinn auch seinen Anteil an den laufenden Kosten deckt.
- **Kumulierter Cashflow** — der laufende Saldo über den Betrachtungszeitraum; startet negativ bei
  den Einrichtungskosten und überschreitet null bei der Amortisation.

## Gut zu wissen

- Alles hier ist eine **Planungsschätzung**, kein abgerechneter Wert. Der Rechner verändert nichts
  in Ihrem ZEV.
- Der interne Energiepreis *verteilt* den Nutzen nur zwischen Produzent und Verbrauchern — er
  verändert nicht den Gesamtwert des vZEV.
- Der NPV nimmt über den Betrachtungszeitraum einen konstanten Jahresnutzen an (ohne PV-Degradation
  oder Tarifsteigerung).
- Das Vorausfüllen nähert Hoch-/Niedertarife (HT/NT) mit einem repräsentativen Satz an und behandelt
  den internen Preis als reine Energie; prüfen Sie daher die vorausgefüllten Werte sorgfältig.

## Verwandtes

- [Tarifkonfiguration](07-tariff-configuration.md) — die Tarife, aus denen das Vorausfüllen liest
- [So funktionieren Energieaufteilung und Abrechnung](08-billing-allocation-explained.md) — das
  Eigenverbrauchsmodell, das der Rechner spiegelt
- [Glossar](15-glossary.md) — Begriffe wie vZEV, Eigenverbrauch und Autarkiegrad
