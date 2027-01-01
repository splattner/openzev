# vZEV-Wirtschaftlichkeitsrechner

Schätzen Sie Kosten und Einsparungen eines geplanten vZEV und sehen Sie, wie sie sich zwischen
Produzenten und Verbrauchern aufteilen. Sie können auch ohne Messwerte starten. Der Rechner lässt
Ihren ZEV unverändert.

![Wirtschaftlichkeitsrechner mit Eingaben und Ergebnissen](../screenshots/18-feasibility-calculator.png)

## Zugriff und Navigation

- In der Seitenleiste verfügbar für **Admins**, **Verwaltung** und **Einsicht**.
- Öffnen Sie **Wirtschaftlichkeit** in der Seitenleiste. Sie können ein Szenario eingeben,
  ohne Daten aus einem bestehenden ZEV zu laden.
- Er ist **standardmässig ausgeschaltet**. Fehlt der Eintrag in der Seitenleiste, schaltet ihn ein
  Admin unter **Plattform → Einstellungen → Funktionen** (`feasibility_calculator_enabled`) ein.

## Womit er vergleicht (Referenzszenario)

Das Referenzszenario nimmt an, dass Produzenten ihre gesamte Produktion zur Einspeisevergütung ins
Netz verkaufen und Verbraucher ihren gesamten Strom zum Netzstrompreis beziehen. Einsparungen,
Amortisationsdauer, Rendite (ROI) und Kapitalwert (NPV) vergleichen Ihren vZEV mit dieser Basis.

## Szenario eingeben

### Anlage & Energie

- **Gesamt** — ein Total für die ganze Gemeinschaft:
  - **Jährliche PV-Produktion** — kWh direkt eingeben oder zu **aus kWp** wechseln und Anlagengrösse
    sowie spezifischen Ertrag eingeben (in der Schweiz grob 850–1050 kWh/kWp/Jahr je nach
    Ausrichtung und Standort).
  - **Jahresverbrauch aller Teilnehmer (kWh)** — das Total der Gemeinschaft.
- **Teilnehmer** — tragen Sie bei fehlender Produktion oder fehlendem Verbrauch null ein.
  Ein leeres Mengenfeld in einer Zeile mit Namen unterbricht die Berechnung.
  - Löschen Sie den letzten Namen, erscheinen Ihre bisherigen Gesamtsummen und die gewählte
    Einheit (kWh oder kWp) wieder.
  - Gleiche Namen erhalten Nummern in der Eingabereihenfolge. Diese bleiben beim Sortieren
    der Tabelle erhalten.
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

Geben Sie den internen Energiepreis in **CHF/kWh** oder als **% des Netzstrompreises** ein.
Bei positivem Netzstrompreis bleibt der effektive Preis beim Umschalten bis auf Rundungen gleich.
Ist der Netzstrompreis null, prüfen Sie den Wert nach dem Umschalten. Für Lokalenergie fällt im
vZEV keine separate Netznutzungsgebühr an.

### Kosten & Annahmen

- **Jährliche Betriebskosten** — Messdienst, Verwaltung, Plattform.
- **Einrichtungskosten** — die einmaligen Mess-/Verwaltungskosten zur Gründung des vZEV.
- **Betrachtungszeitraum (Jahre)** und **Diskontsatz (%)** — zur Berechnung des Kapitalwerts (NPV).

## Aus einem ZEV vorausfüllen

Zum Vorausfüllen benötigen Sie Zugriff auf einen ZEV. Beim Laden ersetzt der Rechner die
Teilnehmerzeilen in Ihrem Szenario.

- **Teilnehmer** — der Rechner schätzt die jährliche Produktion und den Verbrauch anhand der
  Messwerte jedes aktiven Mitglieds. Die Meldung nach dem Laden nennt die Anzahl der Mitglieder,
  für die der Rechner mangels Messwerten Standardwerte verwendet hat.
- **Eigenverbrauchsquote** — der Rechner bestätigt die Quote, wenn er sie aus Messwerten ableiten
  kann.
- **Tarife** — der Netzstrompreis umfasst Energie, Netznutzung und Abgaben. Beim internen
  Energiepreis und bei der Einspeisevergütung berücksichtigt der Rechner auch Energietarife,
  die als Prozentsatz des Netzstrompreises festgelegt sind.

Bei dynamischen Tarifen verwendet der Rechner wie die Tarifübersicht den zeitgewichteten
Durchschnitt der Intervalle, für die Preise vorliegen. Bei einem festen Produzentenanteil
übernimmt er den heutigen Durchschnittspreis nur, wenn für den ganzen Tag Preise vorliegen.
Prüfen Sie, ob sich diese Preise für Ihre Jahresschätzung eignen.

Tageswerte zeigen nicht, wann Produktion und Verbrauch zusammenfallen.
Fehlt ein Preis oder die Eigenverbrauchsquote, behält der Rechner Ihre Einstellung bei.
Bleibt der interne Energiepreis als Prozentsatz eingetragen, gilt dieser für den aktualisierten
Netzstrompreis. Liefert der ZEV einen internen Energiepreis, wechselt der Rechner zu CHF/kWh.
Das gilt auch für einen Preis von null.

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

Das Diagramm erscheint, sobald mindestens eine Zeile mit Namen eine Produktion oder einen
Verbrauch über null aufweist. Es zeigt Eigenverbrauch, Einspeisung und Netzbezug.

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
