# Messpunkte

## Was ist ein Messpunkt?

Ein **Messpunkt** bezeichnet den Ort, an dem ein Energiefluss gemessen wird — unabhängig vom
physischen Zähler, der die Messwerte liefert:

- Wird einem Teilnehmer für einen Gültigkeitszeitraum zugewiesen und gehört ihm nicht fest — siehe
  [Gültigkeitszeiträume von Zuweisungen](#gültigkeitszeiträume-von-zuweisungen) unten
- Misst Energieverbrauch oder -produktion
- Erfasst Messwerte in regelmässigen Abständen (typischerweise alle 15 Minuten)
- Bildet die Grundlage für Rechnungsberechnungen

![Messpunkte-Seite](../screenshots/04-metering-points.png)

Einem einzelnen Teilnehmer können mehrere Messpunkte zugewiesen werden (z. B. PV auf dem Dach +
Haushaltsverbrauch).

Jeder Messpunkt gehört ausserdem zu einem **Gebäude**, also dem Standort, an dem er sich befindet —
siehe [Gebäude](#gebäude). Der eigene Standorttext des Messpunkts beschreibt die Einheit innerhalb
des Gebäudes. Die Seite gruppiert die Messpunkte nach Gebäude; bei mehreren Gebäuden bietet die
Symbolleiste einen Filter **Gebäude**.

Die Tabs über der Liste zählen die Messpunkte und zeigen jeweils eine Ansicht: **Alle**, **Aktiv**, **Inaktiv**, **Handlungsbedarf**
und **Ohne Zuweisung** (heute ohne Teilnehmer); klicken Sie erneut auf den aktiven Tab, um alle
anzuzeigen. Der goldene Zähler **Handlungsbedarf** umfasst auch Warnungen, nicht nur schwere Fehler. **Handlungsbedarf**
enthält aktive Punkte ohne Messwerte, bestätigte Datenlücken oder Messwerte ohne aktuelle Zuweisung.
Nicht verfügbare Qualitäts- oder Zuweisungsinformationen werden nicht als bestätigtes Problem
gezählt; Lade- und Wiederholungshinweise erklären, wenn Ergebnisse unvollständig sein können. Diese
Ansicht betrifft den aktiven Bestand, nicht die Abrechnungsbereitschaft. Datenprobleme erscheinen
als roter oder bernsteinfarbener Text unter **Datenqualität**. Wählen Sie den unterstrichenen
Status, um das Problem zu prüfen. Eine fehlende aktuelle Zuweisung wird unter **Zuweisung**
markiert. Diese markieren dieselben Punkte wie **Handlungsbedarf**, während die Punkt-IDs normaler
Text bleiben.

Leere Tabs werden ausgeblendet. Suchen Sie nach primärer oder sekundärer Messpunkt-ID, Standort,
Gebäude oder Teilnehmer. Kombinieren Sie Wörter in beliebiger Reihenfolge und ohne Akzente — zum
Beispiel einen Gebäudenamen und einen Teil einer Messpunkt-ID. Verwendet die Gemeinschaft mehrere
Zählertypen, filtert eine zweite Tab-Reihe nach Typ.

Blenden Filter alle Suchtreffer aus, wählen Sie **Passende Messpunkte anzeigen**, um die Suche
beizubehalten und die übrigen Filter zu entfernen. **Filter zurücksetzen** löscht auch die Suche.
Beide behalten die Sortierreihenfolge bei.

Das Menü **Sortieren** ordnet die Liste nach **Messpunkt-ID** (Standard), **Zuweisung**, **Standort**
oder **Letzte Messung** (ältester zuerst, Zähler ohne Messwerte ganz oben). Jede Reihenfolge lässt
sich umkehren. Sie können auch auf **Messpunkt**, **Zuweisung** oder **Letzte Messung** über der
Liste klicken, auch auf Smartphones. Bis Sie eine Reihenfolge wählen, erscheint kein Pfeil. Der
erste Klick sortiert aufsteigend; ein weiterer kehrt um. Die Sortierung gilt innerhalb jedes
Gebäudes, und eine Gruppe mit nur einem Zähler zeigt normale Überschriften. Filter und Sortierung
bleiben in der Seitenadresse erhalten, sodass ein Lesezeichen oder geteilter Link dieselbe Ansicht
öffnet.

Schlägt eine Aktualisierung fehl, bleiben die zuletzt geladene Liste und jedes offene Formular
verfügbar. Nutzen Sie **Erneut versuchen** in der Warnung, um die Liste zu aktualisieren.

Inaktive Messpunkte nutzen eine graue Zeile und ein graues Badge **Inaktiv**. Ihre Aktionen bleiben
verfügbar:

![Inaktiver Messpunkt](../screenshots/04c-metering-point-inactive.png)

## Sammelaktionen für Messpunkte

Verwalter und Admins können Messpunkte aktualisieren und den Bestand der ausgewählten Gemeinschaft
exportieren. In einer deaktivierten Gemeinschaft dürfen dies nur Admins.

1. Filtern Sie die Liste, öffnen Sie das Menü **…** neben **Neuer Messpunkt** und wählen Sie **Auswählen**,
   um Kontrollkästchen anzuzeigen. Aktivieren Sie das Kontrollkästchen neben einer Messpunkt-ID oder
   klicken Sie auf die Zeile. **Alle sichtbaren Messpunkte auswählen** wirkt gebäudeübergreifend.
   Ein Strich bedeutet, dass nur einige sichtbare Messpunkte ausgewählt sind. Das Ausblenden einer
   Zeile entfernt sie aus der Auswahl. **Abbrechen** oder Escape hebt die Auswahl auf und blendet
   die Kontrollkästchen aus.
2. Wählen Sie **Aktivieren** oder **Deaktivieren**. Prüfen Sie die Anzahl und bestätigen Sie.
   Bereits im gewünschten Zustand befindliche Messpunkte werden übersprungen.
3. Schlagen Aktualisierungen fehl, prüfen Sie die Gründe neben den Messpunkt-IDs. Erfolgreiche
   Änderungen werden gespeichert. Weiterhin sichtbare fehlgeschlagene Messpunkte bleiben für einen
   erneuten Versuch ausgewählt.

Inaktive Messpunkte fallen aus Live-Daten und Produktionsprognosen heraus. Zuweisungen und
Abrechnung bleiben unverändert. Um die Abrechnung zu beenden,
[beenden Sie die Zuweisung](#messpunkt-ausser-betrieb-nehmen).

**CSV exportieren** im selben Menü **…** lädt alle sichtbaren Messpunkte in Listenreihenfolge
herunter, unabhängig von der Auswahl. Die Datei enthält ID, Typ, Status, Standort, aktuellen
Inhaber, Zuweisungsdaten und Zuteilungsmodus. Nutzen Sie **Erneut versuchen**, falls erforderliche
Daten nicht geladen werden konnten.

Zeigt Excel nur eine Spalte an, importieren Sie über **Daten → Aus Text/CSV** und wählen UTF-8 und
Komma. Importieren Sie Textfelder als Text. Das Speichern und erneute Öffnen einer CSV kann den
Schutz gegen Tabellenkalkulationsformeln entfernen.

## Messpunkttypen

openZEV unterstützt drei Messpunkttypen:

| Typ | Zweck | Verwendung |
| --- | --- | --- |
| **Verbrauch** | Misst aus Netz/Gemeinschaft bezogene Energie | Haushalte, Büros |
| **Produktion** | Misst ins Netz/in die Gemeinschaft eingespeiste Energie | Solaranlagen |
| **Bidirektional** | Kombinierter Zähler (Verbrauch und Produktion) | Haushalt mit eigener PV an einem Zähler |

## Gebäude

Ein **Gebäude** ist der Standort von Messpunkten: ein Name, eine Adresse und optional die
eidgenössische Gebäudeidentifikationsnummer (**EGID**). Es ist ein Standort, keine Rechnungsadresse:
Ein Teilnehmer kann an einer anderen Adresse abgerechnet werden als dort, wo seine Zähler stehen —
beides wird gespeichert. Gebäude werden auf dieser Seite verwaltet.

- Ein neuer ZEV startet mit einem Gebäude und übernimmt die Adresse des Rechnungsstellers, sofern
  dieser in der Postleitzahl des Netzanschlusses liegt. Bei einem einzelnen Gebäude fragt das
  Messpunktformular nicht nach einem Gebäude.
- **Gebäude hinzufügen** (neben **Neuer Messpunkt**) legt ein Gebäude an; Sie können die Adresse
  eines Teilnehmers oder eines anderen Kontakts übernehmen. Mit einem Gebäude verknüpfte
  Grundeigentümer (siehe [Personen & Zugang](02-zev-setup.md#tab-personen--zugang)) werden im Kopf
  genannt.
- Die Messpunkte sind **nach Gebäude gruppiert**, nach Namen sortiert, jedes Gebäude in einer
  eigenen Karte — unabhängig davon, ob es ein Gebäude gibt oder mehrere. Der Kopf zeigt Adresse,
  EGID, Grundeigentümer und Anzahl Messpunkte. Der Kopf beginnt mit dem Stift **Gebäude
  bearbeiten**, gefolgt von **Messpunkt hinzufügen** (mit vorausgewähltem Gebäude). Ein Gebäude ohne
  Messpunkte zeigt «Noch keine Messpunkte in diesem Gebäude». Suche und andere Filter wirken
  innerhalb der Gruppen; der Filter **Gebäude** zeigt eine einzelne Gruppe.
- Ein Gebäude kann erst gelöscht werden, wenn es leer ist: verschieben oder löschen Sie zuerst seine
  Messpunkte, danach erscheint der Papierkorb **Gebäude löschen** im Kopf. Grundeigentümer-Zeilen,
  die auf ein gelöschtes Gebäude verwiesen, bleiben ohne Gebäude erhalten.

> **Prüfen Sie die Gebäude einer bestehenden Gemeinschaft.** Als openZEV Gebäude einführte, erhielt
> jede bestehende Gemeinschaft automatisch welche. Ein ZEV erhielt ein Gebäude mit allen
> Messpunkten. Ein vZEV erhielt ein Gebäude pro unterschiedlicher Teilnehmer-Adresse, wobei jeder
> Messpunkt im Gebäude seines zugewiesenen Teilnehmers landete; Zähler ohne eindeutigen Inhaber
> kamen zum Gebäude des Rechnungsstellers. Das ist eine **Schätzung** anhand von Rechnungsadressen,
> die nicht immer dem Zählerstandort entsprechen (Vermieter mit leerer Wohnung, Ferienhaus). Prüfen
> und korrigieren Sie die Gruppen: verschieben Sie Messpunkte und löschen Sie dann das leere
> Gebäude.

## Messpunkt erstellen

**Verwalter** erstellen Messpunkte unter **Messpunkte** für die ausgewählte Gemeinschaft. Eine
deaktivierte Gemeinschaft ist für Verwalter schreibgeschützt; Admins behalten Schreibzugriff. Lässt
sich die Gemeinschaftsliste nicht laden, nutzen Sie zuerst **Erneut versuchen**.

1. Klicken Sie auf **Neuer Messpunkt**, oder auf **Messpunkt erstellen**, falls die Seite noch keine
   Gebäudegruppen oder Messpunkte hat.
2. Erfassen Sie die Angaben:
   - **Messpunkt-ID** — Pflichtfeld, eindeutige Kennung zum Zuordnen importierter Messwerte.
     Verwenden Sie die Kennung aus Ihrer Datenquelle. Das kann auch die Seriennummer des
     Zählers sein, wenn die Quelle sie als Messpunkt-ID verwendet.
   - **Sekundäre Messpunkt-ID** — zweite ID desselben physischen Zählers, falls vorhanden (SDAT-CH
     liefert Verbrauch und Einspeisung unter unterschiedlichen IDs eines Zählers). Optional; leer
     lassen bei nur einer ID oder zum Löschen einer bestehenden. Beide IDs dürfen in Importdateien
     erscheinen.
   - **Typ** — **Verbrauch**, **Produktion** oder **Bidirektional**
   - **Aktiv** — Bestandsstatus (Standard: an)
   - **Gebäude** — wird nur abgefragt, wenn die Gemeinschaft mehr als ein [Gebäude](#gebäude) hat;
     bei einem Gebäude wird der Zähler dort angelegt
   - **Einheit im Gebäude** (optional, z. B. «Wohnung 3», «Allgemeinstrom», «PV-Anlage Dach»)
   - **Erzeugung hinter dem Zähler** — nur bei **Bidirektional** oder **Produktion** sichtbar; siehe
     [Erzeugung hinter dem Zähler](#erzeugung-hinter-dem-zähler) unten

3. Klicken Sie auf **Messpunkt erstellen**

4. Um diesen Zähler abzurechnen, weisen Sie einen Teilnehmer zu: Klicken Sie in seinem Eintrag auf **Teilnehmer
   zuweisen** und legen Sie die Gültigkeitsdauer der Zuweisung fest — siehe unten.

Messpunkt-IDs müssen in allen Gemeinschaften der Instanz eindeutig sein, einschliesslich sekundärer IDs
anderer Zähler. Ein Duplikat wird beim Erstellen oder Bearbeiten eines Zählers oder im
Einrichtungsassistenten abgelehnt. Meldet ein SDAT-Import eine mehrdeutige ID in älteren Daten,
bitten Sie einen Admin, die kollidierenden IDs vor einem erneuten Import zu bereinigen.

> **Tipp:** Um die Abrechnung eines Zählers zu beenden,
> [beenden Sie seine Zuweisung](#messpunkt-ausser-betrieb-nehmen). Das Deaktivieren lässt die
> Abrechnung unverändert.

## Erzeugung hinter dem Zähler

In einem vZEV liegt die PV-Anlage eines Produzenten meist **hinter** seinem eigenen
Netzanschlusszähler, der bidirektional ist. Dieser Zähler erfasst nur, was den Anschlusspunkt
überquert — den **Überschuss**, der nach Deckung des Haushaltsverbrauchs eingespeist wird, und den
restlichen **Netzbezug** für Zeiten ohne Überschuss. Dies heisst **Überschussmessung** und
unterscheidet sich von der **Bruttomessung** (Produktion), die einen eigenen, separaten
Produktionszähler benötigt und die gesamte erzeugte PV-Energie misst.

Alles, was der Haushalt direkt von der eigenen PV verbraucht, erreicht einen Überschusszähler nie
und erscheint daher in openZEVs Statistiken nie als «Produktion» oder «Eigenverbrauch». Die
Abrechnung ist nicht betroffen — ein vZEV kann nur Energie teilen, die den Anschlusspunkt
tatsächlich überquert. Der persönliche Autarkiegrad eines Produzenten erscheint jedoch zu tief.
Für diese Kennzahl teilt openZEV den Bezug aus dem gemeinsamen Strompool durch den gemessenen
Verbrauch. Der direkt verbrauchte eigene Solarstrom bleibt dabei weitgehend unberücksichtigt.

Aktivieren Sie **Erzeugung hinter dem Zähler (Überschussmessung)** bei einem Messpunkt vom Typ **Bidirektional**
oder **Produktion**, wenn dies zutrifft (bei **Verbrauch** ist das Kontrollkästchen ausgeblendet, da
ein reiner Verbrauchszähler keine Erzeugung dahinter haben kann). Ist es aktiviert:

- Für den Teilnehmer, dem dieser Messpunkt persönlich zugewiesen ist, zeigt openZEV keinen
  Autarkiegrad auf Basis der Messwerte mehr an. In der **Energiebilanz**, auf dem eigenen
  Dashboard, im **Jahresbericht** und im PDF der **Jahresabrechnung** erscheint stattdessen
  **—** mit einer kurzen Erklärung, sofern der Teilnehmer keine eigene Anlage verbindet (siehe unten).
- Die kWh-Summen und Quoten des ZEV werden **nicht** verändert oder ausgeschlossen — die Energie ist
  real, und die Abrechnung hängt davon ab. Stattdessen erscheint überall dort, wo ein ZEV einen
  markierten Zähler hat, ein erläuternder Hinweis neben den ZEV-weiten Zahlen.
- Messpunktlisten und -tabellen zeigen neben der Messpunkt-ID ein Badge **Überschussmessung**.

Wenn Sie später einen echten Produktionszähler hinzufügen (der die gesamte PV-Erzeugung misst, nicht
nur den Überschuss), lassen Sie dieses Kontrollkästchen bei diesem separaten Zähler deaktiviert.

Um die echte Autarkie eines solchen Teilnehmers anzuzeigen, kann er die Anlage hinter dem Zähler
verbinden (Solar Manager oder eigene Daten per Push oder Datei). Die Werte dienen nur der Statistik,
nie der Abrechnung, und werden wie vom eigenen System gemeldet angezeigt. Siehe
[Eigene Energiedaten](20-energy-data.md). Die Verbindungen selbst stehen nicht in der
Messpunktliste: Sie sehen sie — und können als Verwaltung eine Verbindung ausschalten, deren Daten
löschen oder sie entfernen — im Tab **Energiedaten** der Einstellungen. Den Schlüssel des
Teilnehmers sehen oder erfassen Sie nie.

## Gültigkeitszeiträume von Zuweisungen

Messpunkte selbst besitzen keine Felder `valid_from`/`valid_to`. Die zeitliche Gültigkeit wird auf
der **Messpunktzuweisung** zu einem Teilnehmer definiert:

- **Gültig ab:** Startdatum der Zuweisung (z. B. 2026-01-01)
- **Gültig bis:** Enddatum der Zuweisung (optional; für laufende Zuweisung leer lassen)

![Dialog «Teilnehmer zuweisen»](../screenshots/04b-metering-points-assign.png)

Wählen Sie bei einem Wechsel im Hinweis **Zuweisung bearbeiten**. Speichern Sie das Enddatum
der bisherigen Zuweisung, bevor Sie den Messpunkt dem nächsten Teilnehmer zuweisen.

Die Gültigkeit der Zuweisung beeinflusst:
- Welcher Teilnehmer an einem bestimmten Tag dem Zähler zugeordnet ist
- Ob importierte Messwerte für die Abrechnung zugeordnet werden können
- Die Abrechnung — nur aktive Zuweisungszeiträume in der Abrechnungsperiode werden genutzt

Nicht gespeicherte Messpunkt- und Zuweisungsformulare schliessen sich, wenn sich Ihr Konto, die
ausgewählte Gemeinschaft oder Ihre Schreibrechte ändern. Eine fehlgeschlagene Aktualisierung
derselben Gemeinschaft hält Ihren Entwurf offen. Das Deaktivieren der Gemeinschaft schliesst
ebenfalls Dialoge der Verwaltung. Ein Gemeinschaftswechsel bricht einen abgesendeten Speichervorgang
nicht ab; prüfen Sie das Ergebnis in der ursprünglichen Gemeinschaft.

### Beispielszenarien für Gültigkeit

**Szenario 1: Neue Solaranlage mitten im Jahr**
- Zähler installiert: 2026-06-15
- Zuweisung anlegen mit **Gültig ab** = 2026-06-15
- **Gültig bis** leer lassen (laufend)
- Ergebnis: Die Abrechnung berücksichtigt Solarproduktion ab Juni

**Szenario 2: Neue Quellkennung**
- Die Quelle meldet die alte Kennung letztmals am 2026-12-31
- Legen Sie einen Punkt für die neue Kennung an, erstmals gemeldet am 2027-01-01
- Alte Zuweisung: **Gültig bis** = 2026-12-31
- Neue Zuweisung: **Gültig ab** = 2027-01-01
- Ergebnis: Keine Abrechnungslücken oder Überschneidungen

Der reine Austausch eines physischen Zählers erfordert keinen neuen Messpunkt und keine neue
Zuweisung, solange die Datenquelle dieselbe Punktkennung weitermeldet.

## Geteilte (Allgemeinstrom-)Messpunkte

Ein Allgemeinstromzähler — Treppenhausbeleuchtung, Lift, Waschküche, Wärmepumpe, gemeinsamer
Netzanschluss — misst Energie, die die ganze Gemeinschaft nutzt, nicht ein einzelner Haushalt. Jede
Zuweisung besitzt eine Einstellung **Zuteilung**, die bestimmt, wer dafür zahlt:

| Zuteilung | Wer zahlt |
| --- | --- |
| **Persönlich** (Standard) | Allein der zugewiesene Teilnehmer. So verhielt sich jeder Zähler vor Einführung dieser Einstellung. |
| **Gemeinschaft** | Alle Teilnehmer des ZEV, aufgeteilt nach ihrem [Zuteilungsgewicht](03-participant-management.md#zuteilungsgewicht). |

> **Der zugewiesene Teilnehmer ändert sich nicht.** Ein Gemeinschaftszähler hat weiterhin einen
> eingetragenen Inhaber — meist die *Verwaltung* oder ein Hauswart-Teilnehmer —, der in der
> Oberfläche, bei Datenqualitätsprüfungen und im Audit-Log verantwortlich bleibt. **Gemeinschaft**
> ändert nur, **wer abgerechnet wird**, nicht, wer ihn hält. Der Inhaber zahlt seinen eigenen
> gewichteten Anteil wie alle anderen, ohne Sonderfall.

Auf **Gemeinschaft** eingestellte Zuweisungen sind in der Messpunktliste mit einem Badge **Gemeinschaft**
markiert — sichtbar beim Allgemeinstromzähler im [Screenshot oben](#was-ist-ein-messpunkt).

### Einen Zähler auf Gemeinschaft umstellen

1. Öffnen Sie **Messpunkte**
2. Wählen Sie beim Zähler **⋯ → Zuweisung bearbeiten**
3. Setzen Sie **Zuteilung** auf **Gemeinschaft**
4. Klicken Sie auf **Zuweisung speichern**

Generieren Sie betroffene **Entwürfe** neu, um die Änderung zu übernehmen. Bereits versandte
Rechnungen sind geschützt und ändern sich nicht — siehe
[Rechnungsverwaltung](09-invoice-management.md).

### Umstellen mitten in der Periode ist sicher

Die Zuteilung wird **pro Messwert** aufgelöst, nicht pro Rechnung. Ein Zähler, der im Januar auf **Persönlich**
und ab Februar auf **Gemeinschaft** steht, wird auf beiden Seiten korrekt abgerechnet: Die Messwerte
vom Januar gehen voll an den Inhaber, jene ab Februar werden auf die Gemeinschaft verteilt. Keine
Messwerte gehen verloren und keine werden doppelt abgerechnet.

### Was aufgeteilt wird

Bei einem Gemeinschaftszähler wird Folgendes nach Zuteilungsgewicht verteilt:

- Verbrauchte Energie (sowohl Lokal-/Solaranteil als auch Netzanteil), einschliesslich aller Abgaben
  und prozentualer Tarife darauf
- Produzierte Energie, falls es ein Produktions- oder bidirektionaler Zähler ist — Gutschriften
  folgen denselben Gewichten wie Belastungen
- Messpunktgebühren (siehe [Tarifkonfiguration](07-tariff-configuration.md))

Je nach Rechnungssprache erkennen Sie den gemeinschaftlichen Anteil an der Bezeichnung
**Gemeinschaftsanteil**, *Community share*, *Part communautaire* oder *Quota comunitaria*.
So können Sie ihn vom eigenen Verbrauch unterscheiden.

### Berechtigung ist tagesgenau

Einem Teilnehmer wird nur für die Tage ein Anteil am Gemeinschaftsverbrauch zugewiesen, an
denen er Mitglied der Gemeinschaft war. Bei einem Ein- oder Austritt während der Abrechnungsperiode
zählen nur die Messwerte ab dem Eintrittstag bis und mit dem Austrittstag.

Datenqualitätsmeldungen wie **Keine Messwerte** und **Datenlücken** nutzen ein Warndreieck.
Verwalter, Admins und Einsicht-Rollen können auf eine unterstrichene Meldung klicken, um **Datenqualität**
zu öffnen. Teilnehmer sehen die Meldung als normalen Text.

> **Hinweis:** **Aktiv** ist ein Bestandsstatus. Das Deaktivieren eines Gemeinschafts- oder
> persönlichen Messpunkts stoppt weder die Energieabrechnung noch Messpunktgebühren. Zuweisungsdaten
> steuern das Abrechnungsfenster; historische Messwerte bleiben verfügbar.

## Was eine Messpunktzeile zeigt

Jede Zeile zeigt Messpunkt-ID, Typ, Standort und eine allfällige zweite ID. Die Legende unter der
Liste erklärt die Typsymbole und das Dreieck für **Handlungsbedarf**. ID und Teilnehmernamen lassen
sich aus der Zeile kopieren.

**Letzte Messung** und **Erste Messung** nennen Datum und Uhrzeit. Ein Strich bedeutet, dass es
keinen Messwert gibt. **Datenqualität** zeigt den Status der letzten 30 vollständigen Tage
(`In Ordnung`, `Datenlücken`, `Daten gefährdet`, `Keine Messwerte` oder `Nicht verfügbar`) und wie
viele Messwerte der Zähler insgesamt hat. Admins, Verwalter und Einsicht-Rollen können den Status
wählen, um die Datenqualität des Zählers zu prüfen. **Diagramm** zeigt die Messwerte im Zeitverlauf.

**Zuweisung** und **Gültigkeit** zeigen, wer den Zähler heute hält und wer ihn als Nächstes
übernimmt. **Gemeinschaft** kennzeichnet eine geteilte Zuweisung. Teilnehmer sehen ihre Zählerdaten
ohne die Zuweisungsspalten.

Gibt es eine frühere Zuweisung, stehen Inhaber und Daten direkt in der Zeile. Ab zwei wählen Sie **Verlauf**,
um frühere Inhaber zu sehen, die neuesten zuerst. Suchen Sie nach Name oder Jahr: `2024` findet jede
Zuweisung, die einen Teil von 2024 umfasste. Auf schmalen Bildschirmen ersetzt der Verlauf die
Liste. Mit **Schliessen** oder Browser-Zurück kehren Sie zum Zähler zurück.

Verwalter und Admins fügen mit **⋯ → Teilnehmer zuweisen** eine Zuweisung hinzu oder ändern mit **⋯
→ Zuweisung bearbeiten** die aktuelle. Eine frühere Zuweisung in der Zeile hat ein eigenes Menü **⋯**.
Künftige Zuweisungen und Einträge im **Verlauf** haben Schaltflächen mit Stift und Papierkorb. **Zuweisung
entfernen** lässt Sie Teilnehmer, Zähler und Daten bestätigen, bevor der Datensatz gelöscht wird.
Bei einem Mieterwechsel setzen Sie ein Enddatum, damit der Verlauf erhalten bleibt.

## Zählerpflege

### Messpunkt aktualisieren

1. Öffnen Sie **Messpunkte**
2. Öffnen Sie **⋯ Mehr → Bearbeiten**
3. Aktualisieren Sie ID, sekundäre ID, Typ, Aktiv-Status, Standort oder die Option
   [Erzeugung hinter dem Zähler](#erzeugung-hinter-dem-zähler)
4. Klicken Sie auf **Änderungen speichern**

Eine sekundäre ID, die mit der primären oder sekundären ID eines anderen Zählers kollidiert, wird
mit einem Feldfehler abgelehnt — der kollidierende Wert wird genannt, nichts wird gespeichert. Das
Leeren des Felds entfernt die sekundäre ID. Die Messpunktzeile zeigt eine gesetzte sekundäre ID an,
und die Suche findet sowohl die primäre als auch die sekundäre ID.

> **Warnung:** Das Ändern einer ID ändert, welche importierten Messwerte dem Punkt zugeordnet
> werden. Meldet die Quelle künftig eine andere Punktkennung, legen Sie deren Punkt an und passen
> die Zuweisungszeiträume an. Ein Hardwaretausch bei unveränderter Quellkennung benötigt keinen
> neuen Punkt.

Ein Punkt mit abrechenbaren oder gehaltenen Messwerten kann nicht gelöscht, in eine andere
Gemeinschaft verschoben oder auf einen anderen Zählertyp geändert werden. Solange er Messwerte oder
eine verbundene Energiequelle hat, ist **Löschen** unter **⋯** nicht verfügbar und nennt den Grund.
Dies schützt historische Abrechnungen. Nutzen Sie den geschützten Import-Löschablauf oder bitten Sie
einen Admin, vorher **Daten löschen** auszuführen, wenn eine Entfernung beabsichtigt ist. Das
Löschen von Messwerten markiert betroffene Rechnungen zur Prüfung. Um einen Zähler stillzulegen und
seinen Verlauf zu erhalten, beenden Sie seine Zuweisung und deaktivieren ihn wie unten beschrieben.

Die vergangene Zuweisung eines
[archivierten Teilnehmers](03-participant-management.md#kontaktdaten-nach-austritt-entfernen) bleibt
für die Abrechnungshistorie am Zähler erhalten. Sie können diese Zuweisung weder bearbeiten noch
entfernen und den Zähler nicht löschen, auch wenn er keine Messwerte hat.

### Messpunkt ausser Betrieb nehmen

So stoppen Sie die Abrechnung eines Zählers:

1. Wählen Sie beim Zähler **⋯ → Zuweisung bearbeiten**
2. Setzen Sie **Gültig bis** auf den letzten abzurechnenden Tag
3. Klicken Sie auf **Zuweisung speichern**

Falls der Zähler physisch entfernt wurde, öffnen Sie danach das Menü **⋯ Mehr**, klicken auf **Bearbeiten**,
schalten **Aktiv** aus und klicken auf **Änderungen speichern**. Das Deaktivieren nimmt ihn aus der
Ansicht **Handlungsbedarf** dieser Seite heraus. Es stoppt weder Energieabrechnung noch
Messpunktgebühren; beenden Sie dazu die Zuweisung ab dem jeweiligen Datum. Historische Daten bleiben
in beiden Fällen verfügbar.

## Messpunkt und Abrechnung

Während der Rechnungserstellung:

1. Ermittelt openZEV die Messpunktzuweisungen jedes Teilnehmers nach Datum
2. Lädt Messwerte jedes Punkts in der Rechnungsperiode
3. Teilt Energie zwischen lokal und Netz auf (siehe
   [Abrechnungsaufteilung](08-billing-allocation-explained.md))
4. Erstellt Positionen je Messpunkttyp

Fehlen einem Messpunkt in einer Rechnungsperiode **Messwerte**, wird nichts geschätzt: Die fehlenden
Intervalle zählen schlicht als keine Energie. Die Bereitschaftsprüfung der Periode auf der **Übersicht**
meldet die Lücke vor dem Generieren, sodass Sie die fehlenden Daten zuerst importieren können —
siehe [Datenqualität](06-metering-analysis.md).

## Nächste Schritte

- **Messwerte importieren:** [Messdaten importieren](05-metering-import.md)
- **Datenqualität prüfen:** [Messdatenanalyse](06-metering-analysis.md)
- **Tarife konfigurieren:** [Tarifkonfiguration](07-tariff-configuration.md)
- **Abrechnung verstehen:**
  [So funktionieren Energieaufteilung und Abrechnung](08-billing-allocation-explained.md)
