# Rechnungsverwaltung

## Abrechnungsaufgaben nach Periode (Übersicht)

Die **Übersicht** für Verwalter listet offene Abrechnungsperioden, älteste zuerst. Jede Karte zeigt
die nächste Aktion und allfällige Warnungen.

Mit Leserechten können Sie über den Link auf der Periodenkarte die betroffenen
Daten prüfen. Zum Erstellen und Versenden von Rechnungen brauchen Sie Schreibrechte.

![Verwaltungs-Übersicht](../screenshots/02-dashboard.png)

- **Gold** markiert korrigierte Messwerte, Datenlücken, veraltete Entwürfe, Zusatzkosten ohne
  Empfänger, überfällige Zahlungen und Probleme mit der Gültigkeit von Teilnehmern.
- **Rot** markiert fehlgeschlagene Zustellungen, Tarif- oder Preisprobleme, nicht zugewiesene
  Messwerte und Erstellungskonflikte.

Öffnen Sie **Periodendetails**, um zu sehen, was fehlt.

- **Messwerte** — Bis zu drei Messpunkt-IDs mit getrennten Zahlen für fehlende und teilweise Tage.
  Jeder Eintrag zeigt das erste und letzte Datum mit Lücken. Tage dazwischen können vollständig
  sein. Wählen Sie **Messlücken beheben**, um die genauen Tage zu prüfen.
- **Tarife** — Bis zu vier Datumsbereiche mit fehlender Abdeckung oder unvollständiger Bepreisung.
- **Rechnungen** — Bis zu drei Teilnehmer, die noch eine Rechnung benötigen.

Längere Listen geben an, wie viele weitere Einträge vorhanden sind. Nutzen Sie die Aktion oder den
Warnlink der Karte. Weitere verfügbare Aktionen sind in den **Periodendetails** verlinkt. Klappen
Sie **Geprüft und erledigt** aus, um bestandene Prüfungen zu sehen.

Messwertwarnungen zeigen getrennte Zahlen für **fehlende Tage** (keine Messwerte) und **teilweise
Tage** (zu wenige Messwerte oder gemischte Intervalle). Öffnen Sie
[Datenqualität](06-metering-analysis.md#wie-lücken-erkannt-werden), um die Daten zu prüfen. Fehlende
Messwerte allein verhindern die Erstellung nicht. **Gemischte Intervalle blockieren die
Abrechnung**, bis alle Verbrauchs- und Produktionsmesswerte der Periode dasselbe Intervall haben.

**Laufende Abrechnungsperiode** erscheint unter den Karten, sofern keine Rechnungswarnung diese
Periode zu den offenen Aufgaben verschiebt. Details zu Zählern, Tarifen und fehlenden Rechnungen
erscheinen erst nach Periodenende. **Abgeschlossene Perioden** listet vergangene Perioden, neueste
zuerst. Wählen Sie **Rechnungen öffnen** neben den jeweiligen Daten.

Die Erstellung stoppt, wenn ein erforderlicher dynamischer Preis fehlt. Prüfen Sie vor der
Rechnungserstellung die Abdeckung statischer Tarife. Ein statischer Energietarif ohne Tarifperioden
rechnet mit null ab.

Überlappen gesperrte Rechnungen die Periode, verlinkt die Karte auf sie. Bezahlte Monatsrechnungen
können eine neue Quartalsrechnung blockieren. Reicht ein Entwurf über die Periode hinaus, generieren
Sie dessen gesamte Periode neu oder löschen Sie ihn.

Für die
[Einspeisung mit gesetzlicher Prämie](07-tariff-configuration.md#einspeisung-mit-gesetzlicher-prämie)
listet die Karte die gefundenen Probleme auf. Brauchen sowohl Messwerte als auch Preise
Aufmerksamkeit, öffnet die Schaltfläche zuerst den Messwertimport.

- Ein abgeschlossener Monat kann zu einem offenen Quartal gehören. Fehlen Preise, ist die
  Abrechnung der betroffenen Einspeisung gesperrt.
- Fehlen beide Preise, prüfen Sie nach Quartalsende die [Veröffentlichung des BFE](https://www.bfe.admin.ch/de/referenz-marktpreise).
  Ist der angekündigte Termin verstrichen, prüfen Sie, ob eine Verzögerung vorliegt.
  Ohne bestätigten Termin führt openZEV ab Quartalsende beide fehlenden Preise auf.
- Fehlt ein Preis oder ist ein Import fehlgeschlagen, lassen Sie die betroffene Quelle von der
  Administration prüfen. Der letzte Fehler kann ein früheres Quartal betreffen. Gespeicherte Preise bleiben verfügbar.
- Solange die Abrechnung mit BFE-Viertelstundenpreisen gesperrt ist, können Sie betroffene
  Rechnungen weder erstellen noch freigeben.
- Sind Messwerte zu grob, öffnen Sie **Messwerte importieren** und beschaffen die originalen
  15-Minuten-Werte für Verbrauch und Produktion im gesamten ZEV — einschliesslich Zählern ohne
  Zuweisung. Das Aufteilen stündlicher Werte kann tatsächliche Viertelstunden-Einspeisungen nicht
  wiederherstellen.
- Ist die Abrechnung unbestätigt, prüfen Sie Zahlungsvereinbarung und Aufteilung mit den
  Produzenten, bevor Sie [den Tarif bestätigen](07-tariff-configuration.md).

Eine Periode bleibt offen, solange sie Entwurfs- oder freigegebene Rechnungen enthält oder ein
Teilnehmer, der auch nur einen Tag Mitglied war, noch eine Rechnung benötigt. Das Versenden der
Rechnung des Zählerinhabers lässt beispielsweise die Erstellung für ein anderes Mitglied mit Anteil
an diesem Zähler offen. Auch eine stornierte Rechnung kann einen Ersatz erforderlich machen.
Freigabe, Versand und Zahlung verfolgen die bestehenden Rechnungen der Periode; eine vollständig
versandte Periode kann also noch eine offene Zahlung oder fehlgeschlagene Zustellung anzeigen.

Eine mitten in einer Periode gegründete Gemeinschaft hat keine verkürzte erste Periode:
Abrechnungsperioden richten sich am Kalender aus, sodass die erste abrechenbare Periode an der
nächsten passenden Grenze nach dem Startdatum beginnt.

Drei «derzeit nichts zu tun»-Zustände sehen ähnlich aus, verhalten sich aber unterschiedlich:

- **Erster Start** — eine Gemeinschaft ohne Teilnehmer oder Zähler sieht eine
  Einrichtungs-Checkliste oder, falls Rechnungen Arbeit erfordern, einen Einrichtungslink neben der
  Periode. Die Übersicht hält Zahlungslinks und nicht abgerechnete Zusatzkosten auch nach einem
  Wechsel des Abrechnungsintervalls sichtbar.
- **Warten auf erste Periode** — Teilnehmer und Zähler sind vorhanden, aber die erste
  Abrechnungsperiode ist noch nicht beendet. Fehlende Zählerzuweisungen, eine leere IBAN und ein
  fehlender Rechnungssteller (oder einer ohne vollständige Adresse) bleiben über der Wartemeldung
  als Warnungen sichtbar.
- **Auf dem aktuellen Stand** — keine beendete Periode erfordert derzeit Arbeit (nichts im Status
  Entwurf/Freigegeben, alle berechtigten Teilnehmer abgerechnet); die Übersicht zeigt ruhig **Keine
  offenen Abrechnungsaufgaben** und hält abgeschlossene Perioden darunter eingeklappt.

Hat die Gemeinschaft Zähler, aber kein aktiver Teilnehmer hält eine aktuelle Zuweisung, verlinkt die
Übersicht auf die Zählerzuweisung. Ohne Zähler verlinkt sie auf das Hinzufügen eines Zählers. Sie
können Rechnungen dennoch generieren. Eine fehlende IBAN sowie ein fehlender Rechnungssteller oder
einer ohne vollständige Adresse bleiben neben der normalen Periodenarbeit sichtbar, ohne die
Erstellung zu blockieren. Die Einrichtungswarnung verlinkt auf
[ZEV-Einstellungen → Personen & Zugang](02-zev-setup.md#tab-personen--zugang).

Der Freigabeschritt meldet fehlende Rechnungssteller und korrekturbedürftige Adressen. Er zeigt bis
zu drei Empfängernamen und zählt weitere. Zudem zählt er Entwürfe, die noch ein früheres Bankkonto
verwenden; generieren Sie sie neu, um das neue zu nutzen.

Die Periodenkarte nennt die Anzahl abrechenbarer Teilnehmer, die noch eine Rechnung brauchen.
Rechnungswarnungen erscheinen in der passenden Periodenkarte: ungelöste fehlgeschlagene
Rechnungs-E-Mails (ein späterer erfolgreicher Versuch hebt den Eintrag auf) und überfällige
versandte Rechnungen. Warnungen ohne Abrechnungsperiode, etwa endende Mitgliedschaften mit noch
aktiven Zählerzuweisungen, erscheinen unter **Hinweise zur Gemeinschaft**. Tarifabdeckung,
Messlücken, nicht zugewiesene Messwerte und Einrichtungsstatus sind bereits durch
Bereitschaftsschritte oder Einrichtungshinweise abgedeckt.

### Abschnitt und Schritt «Zusatzkosten»

Unter der Rechnungstabelle listet der Abschnitt **Zusatzkosten** die einmaligen Zusatzkosten der
Periode und bietet bis zur ersten Freigabe **Zusatzkosten hinzufügen**. Scrollen Sie die Tabelle
seitwärts für weitere Spalten. Ab zwei Einträgen können Sie die Zusatzkosten per Klick auf einen
Spaltenkopf sortieren. **Getragen von** zeigt zuerst die Zusatzkosten für alle Teilnehmer. Danach
folgen die übrigen Zusatzkosten, alphabetisch nach den Namen der ausgewählten Teilnehmer in der
aktuellen Sprache sortiert. Fehlt ein Name, verwendet openZEV die Teilnehmer-ID.

Enthält eine Periode [einmalige Zusatzkosten](07-tariff-configuration.md#zusatzkosten), erhält die
Periodenkarte einen Schritt **Zusatzkosten** zwischen Erstellen und Freigeben. Er markiert Entwürfe
mit veralteten Zusatzkosten und nennt Zusatzkosten, die niemandem belastet werden können. Wählen Sie **Rechnungen
prüfen**, um veraltete Entwürfe zu prüfen. Generieren Sie sie neu, falls die Mitgliedschaftsdaten
weiterhin gelten.

## Ansicht für Teilnehmer: Meine Dokumente

Unter **Meine Dokumente** (`/me/documents`) finden Teilnehmer alles, was ihnen die Gemeinschaft
zugestellt hat — Rechnungen inklusive —, neueste zuerst, in derselben Tabelle wie andere Listen:
versandte Rechnungen, Gutschriften, Jahresabrechnungen, Steuerübersichten, Tarifübersichten, der
Teilnahmevertrag und Mitteilungen der Verwaltung. Jede Zeile zeigt Typ, Jahr, Zustelldatum und die
Schaltfläche **Herunterladen**. Nutzen Sie die Typ-Tabs, den Jahresfilter bei mehreren Jahren und
den Gemeinschaftsfilter bei mehreren Mitgliedschaften. Ein Gemeinschaftswechsel entfernt ein nicht
verfügbares Jahr. Hat der gewählte Typ keine Treffer, nutzen Sie **Alle** oder **Filter
zurücksetzen**. Auf dem Smartphone brechen die Tabs über den Dokumentkarten um.

![Meine Dokumente der Teilnehmer](../screenshots/08l-my-documents.png)

Eine **Rechnungszeile** zeigt ihr Total und, sofern eine Gutschrift verrechnet wurde, den offenen
Betrag darunter sowie ob die Zahlung **fällig**, **überfällig** oder **bezahlt** ist. Eine **Gutschriftszeile**
zeigt ihren Betrag, den Restbetrag und womit sie verrechnet wurde. Diese Werte stammen live aus
Rechnung bzw. Gutschrift; das PDF ist die unveränderte Kopie, die versandt wurde. Eine Rechnung
erscheint, sobald sie versandt wurde (Entwürfe und noch nicht versandte freigegebene Rechnungen
bleiben bei der Verwaltung), eine Gutschrift, sobald ihr PDF existiert. Es gibt keine separate
Einzelseite pro Rechnung: Das PDF enthält die Details, und ein alter Link auf eine Rechnung oder die
frühere Seite **Meine Rechnungen** führt hierher.

- Ein Dokument ist eine **Kopie des Zugestellten**. Das Öffnen einer Rechnung zeigt exakt das
  versandte Dokument, auch wenn das PDF später neu generiert wurde.
- Dokumente laufen nicht ab und werden beim Austritt nicht entfernt: Ehemalige Teilnehmer können
  Zugestelltes weiterhin öffnen.
- Ein **vor der Kontoverknüpfung zugestelltes Dokument** erscheint, sobald das Konto verknüpft ist.
- Ein durch ein neueres ersetztes Dokument (z. B. neu ausgestellte Jahresabrechnung) bleibt als **Ersetzt**
  aufgelistet. Eine stornierte versandte Rechnung bleibt als **Storniert** aufgelistet. Eine von der
  Verwaltung **zurückgezogene** Mitteilung verschwindet aus der Liste.

## Preise nach Angebot und Nachfrage prüfen

Multiplizieren Sie die lokalen kWh je Position mit dem gewichteten Preis.
Durch Rundung können kleine Abweichungen entstehen. Bitten Sie die
Verwaltung, einen Tag oder Betrag vertraulich zu prüfen. Die Verwaltung
öffnet auf der Rechnung die Viertelstundenprüfung und wählt den Tag.
Die Prüfung verwendet auch nach Tarifänderungen die gespeicherte Berechnung.
Leere Tage enthalten keinen lokalen Handel.

Prüfen Sie bei Korrekturen Bezug und Verkauf zusammen. Ersetzen Sie
berechtigte unbezahlte Rechnungen oder erstellen Sie Entwürfe neu.
Erfolgte Auszahlungen bleiben bestehen. Ziehen Sie den neu berechneten
Betrag inklusive Einspeisung vom ursprünglichen Betrag ab. Bei CHF −1.78
minus CHF −2.27 verbleiben CHF 0.49 beim ZEV. Lassen Sie die Prüfung
bis zum manuellen Ausgleich offen. Zugestellte Kopien bleiben unverändert.

## Rechnungs-Lebenszyklus

Rechnungen durchlaufen einen kontrollierten Ablauf:

```
Entwurf → Freigegeben → Versandt → Bezahlt
```

- **Entwurf** — frisch generiert; kann geprüft, freigegeben, neu generiert oder gelöscht werden.
- **Freigegeben** — gesperrt; kann per E-Mail versandt oder als versendet markiert werden. Die
  Beträge ändern sich nicht mehr.
- **Versandt** — per E-Mail versandt (oder als versendet markiert); kann erneut versandt werden,
  Zahlungen erhalten und als bezahlt markiert werden. Eine teilweise bezahlte versandte Rechnung
  zeigt **Teilweise bezahlt**.
- **Bezahlt** — die Zahlungen decken das Total; nur das PDF kann noch neu generiert werden.
- **Storniert** — aus dem aktiven Ablauf entfernt. Eine stornierte Rechnung zählt für ihre Periode
  nicht als generiert: Die Periodenkarte verlangt weiterhin einen Ersatz. Stornieren ist nur über
  die API verfügbar — in der Oberfläche gibt es keine Stornieren-Schaltfläche, und Rechnungen mit
  Zahlungen können nicht storniert werden.

Die Plattform-Rechnungsliste zeigt **Datenprüfung** getrennt vom Rechnungsstatus an: Sie weist auf
Prüfbedarf hin.

Eine freigegebene Rechnung behält ihre Nummer auch nach einer Stornierung. Generieren Sie die
Periode erneut, erstellt openZEV eine neue Rechnung. Die stornierte Rechnung bleibt mit ihrer
ursprünglichen Nummer erhalten. Nur ein Entwurf oder eine nie freigegebene stornierte Rechnung
wird ersetzt oder kann von Verwaltern gelöscht werden. Admins können auch andere Rechnungen löschen,
ausser solchen mit Zahlungen oder Gutschriften.

Die Freigabe friert Rechnungssteller- und Empfängerdaten ein und verwirft das Entwurfs-PDF. Nutzen
Sie **PDF generieren**, um das freigegebene Dokument anzusehen. Beim E-Mail-Versand wird ein
fehlendes PDF automatisch erstellt. **Als versendet markieren** protokolliert eine manuelle
Zustellung ohne PDF-Erstellung; Sie können es danach generieren. Spätere Adress- oder
Bankdatenänderungen verändern das freigegebene Dokument nicht.

## Abrechnungs-Hub (Rechnungen · Zahlungseingänge · E-Mails)

Der Seitenleisteneintrag **Abrechnung** (`/billing/invoices`) öffnet den Abrechnungs-Hub. Seine Tabs
sind eigene Routen und direkt verlinkbar:

- **Rechnungen** (`/billing/invoices`) — die periodenbasierte Rechnungsansicht (unten).
- **Zahlungseingänge** (`/billing/payments`) — Bankdateien importieren und
  [offene Zahlungen zuordnen](#zahlungen-von-der-bank-importieren).
- **E-Mails** (`/billing/emails`) — freigegebene, versandte und bezahlte Rechnungen nach
  Zustellstatus filtern, [Versuche ansehen](#e-mail-verlauf) und fehlgeschlagene Zustellungen
  wiederholen.

![E-Mail-Versand und Wiederholungen](../screenshots/08e-billing-emails.png)

Was die Gemeinschaft ihren Teilnehmern zugestellt hat, hat einen eigenen Seitenleisteneintrag **Dokumente**
(siehe [Zugestellte Dokumente](#zugestellte-dokumente)).

Das jährliche ZIP mit allen Jahresabrechnungen des ZEV befindet sich unter **Berichte** (siehe
[Berichte: Jahresbericht, Jahresabrechnungen und Steuerübersichten](#berichte-jahresbericht-jahresabrechnungen-und-steuerübersichten)).
Die frühere Adresse `/billing/statements` leitet dorthin weiter.

Die periodenbezogenen Aufgabenkarten stehen auf der **Übersicht**. Die laufende Periode ist als **Laufende
Abrechnungsperiode** getrennt, mit dem Hinweis, dass sie noch offen ist, und zeigt nie
Bereitschaftsaktionen. Beendete Perioden mit offener Arbeit bleiben als Karten sichtbar; vollständig
abgeschlossene Perioden sind eingeklappt. Die Hauptaktion folgt dem vom Backend gewählten nächsten
Schritt. **Rechnungen öffnen** verlinkt direkt mit vorausgewählter Periode in die Abrechnung
(`/billing/invoices?period_start=…&period_end=…`). Perioden aus einem früheren Abrechnungsintervall
behalten nach einem Wechsel ihre exakten Einträge, sodass eine Januar-Monatsrechnung neben ihrem
Jan–Mär-Quartal erreichbar bleibt.

Das frühere Lesezeichen `/billing/periods` leitet auf die Übersicht weiter (siehe
[Screenshot oben](#abrechnungsaufgaben-nach-periode-übersicht)).

Die Kartenaktion öffnet den jeweils relevanten Bereich, etwa Datenqualität oder Tarife. **Rechnungen
öffnen** öffnet die Rechnungen dieser Periode.

Zeigt eine freigegebene Rechnung **E-Mail-Zustellung unklar**, wählen Sie **Zustellung prüfen** und
[klären, ob die E-Mail angekommen ist](10-email-configuration.md#zustellung-unklar), bevor Sie
erneut senden.

## Zugestellte Dokumente

Die Seite **Dokumente** (`/documents`, in der Seitenleiste direkt nach **Abrechnung**) beantwortet
die Frage «Hat Anna ihre Abrechnung erhalten?». Sie listet jedes den Teilnehmern der gewählten
Gemeinschaft zugestellte Dokument — samt Teilnehmer, Typ, Zustelldatum, zustellender Person und dem
Badge **Noch kein Konto** bei fehlender Kontoverknüpfung (das Dokument wird sichtbar, sobald ein
Konto verknüpft ist). Filtern Sie nach Teilnehmer, Typ und Jahr; **Herunterladen** öffnet exakt die
zugestellte Datei.

![Zugestellte Dokumente](../screenshots/08k-delivered-documents.png)

Rechnungen landen hier automatisch beim Versand per E-Mail oder über **Als versendet markieren**.
Alles andere stellen Sie gezielt zu:

- **Dokument hochladen** — senden Sie ein statisches PDF an alle oder einzelne aktuelle
  Teilnehmer. Wer später eintritt, erhält es nicht. Standardmässig sind bis zu 10 MiB
  und 500 Seiten erlaubt. Exportieren Sie eine unsignierte `.pdf`-Datei ohne Verschlüsselung,
  Formulare, Skripte, Multimedia oder Anhänge. Verwenden Sie direkte Seitenverweise,
  vollständige HTTP- oder HTTPS-Adressen oder E-Mail-Links.
  Ist die Zustellung unklar, entfernen Sie die Filter und warten Sie, bis **Dokumente**
  aktualisiert ist. Prüfen Sie die Liste nochmals. Erneuter Versand führt zur doppelten Zustellung.
- **Dokumente ausstellen** — die **Jahresabrechnung** erhält, wer eine versandte,
  nicht stornierte Rechnung mit einer Abrechnungsperiode vollständig im gewählten Jahr hat.
  Die **Steuerübersicht** ist für Produzenten mit Einspeisung oder Gutschriften für lokale
  Energie in diesem Jahr bestimmt. Die **Tarifübersicht** zeigt die am gewählten Datum
  (standardmässig heute) gültigen Tarife für alle aktuellen Teilnehmer. Stellen Sie die
  Jahresdokumente erst aus, wenn alle Rechnungen endgültig sind. Bei erneuter Ausstellung
  für dasselbe Jahr bzw. dasselbe Datum bleibt die frühere Version als **Ersetzt** sichtbar.
  Übersichten für verschiedene Daten bleiben nebeneinander gültig, sodass Sie die Preise des
  nächsten Jahres ausstellen können, ohne die diesjährigen zu ersetzen.

Wenn Sie die Empfängerliste erneut laden, bleiben Ihre Eingaben erhalten. Es wird nichts versandt.
Mit **Nicht verfügbare Empfänger entfernen** behalten Sie die übrigen Empfänger in der Auswahl.

Jahr und Empfänger in einem offenen Formular bleiben auch über Mitternacht hinaus ausgewählt.

Teilnehmer mit Konto erhalten immer eine Benachrichtigung in der App. Beide Dialoge bieten zudem **Teilnehmer
zusätzlich per E-Mail benachrichtigen** (standardmässig aus): Es sendet eine kurze E-Mail mit einem
Link auf **Meine Dokumente** ohne Anhang, und das Ergebnis nennt die Anzahl eingereihter E-Mails und
übersprungener Teilnehmer ohne E-Mail-Adresse. Den Text bearbeiten Admins unter **Plattform →
Vorlagen → E-Mail-Vorlagen**.

Auch wenn eine E-Mail übersprungen wird oder ihr Warteschlangenstatus unklar ist,
liegt das Dokument bereits unter **Meine Dokumente**. Erneutes Hochladen oder
Ausstellen kann eine zweite Zustellung auslösen.

- **Zurückziehen** neben **Herunterladen** nimmt eine hochgeladene Mitteilung von den Teilnehmern
  zurück (z. B. an die falsche Person gesandt). Eintrag und Datei bleiben hier als zurückgezogen
  erhalten. Rechnungen, Abrechnungen und andere ausgestellte Dokumente werden durch erneutes
  Ausstellen korrigiert, nie zurückgezogen.
- **Vertrag ins Postfach zustellen** — im Aktionsmenü eines Teilnehmers auf der Seite **Teilnehmer**.
  Es stellt den zuletzt ausgestellten Vertrag zu; dies geschieht nie automatisch, da der Vertrag
  auch bei Vorschau oder Druck ausgestellt wird. Wurde noch kein Vertrag ausgestellt, laden Sie ihn
  zuerst herunter.

Mit Lesezugriff können Sie die zugestellten Dokumente einsehen und herunterladen. Zum Hochladen,
Ausstellen, Zurückziehen und Zustellen benötigen Sie Schreibzugriff.

## Periodenbasierte Rechnungsansicht

Der Tab **Rechnungen** zeigt jeweils eine Abrechnungsperiode. Sie wechseln zwischen Perioden und
können innerhalb einer Periode nach Status oder Problemen filtern.

### Periodennavigation

Die Befehlsleiste oben im Tab zeigt:

- Den **Periodennamen** — `September 2026` bei Monatsperioden, `Juli – September 2026` bei
  Quartalen. Darüberfahren zeigt die exakten Daten; ein Klick öffnet die Auswahl kürzlicher Perioden
  mit ihren Daten.
- **‹** und **›** links und rechts zum Wechseln zur vorherigen bzw. nächsten Periode.
- Rechts die **Sammelaktionen** der Periode (siehe
  [Zeilen- und Sammelaktionen](#zeilen--und-sammelaktionen)).

![Rechnungsübersicht einer Periode](../screenshots/08-invoices.png)

Ein Bereich, der keine vollständige Abrechnungsperiode der Gemeinschaft bildet (etwa aus einem alten
Lesezeichen oder einem Monat nach Wechsel auf Quartalsabrechnung), zeigt seine Daten mit dem
Warn-Badge **Keine Abrechnungsperiode** und einem Hinweis über der Tabelle. Bestehende Rechnungen
können weiterhin freigegeben, versandt, bezahlt und neu als PDF erstellt werden, neue Rechnungen
erstellt diese Seite hier aber nicht: Die Schaltfläche im Hinweis (z. B. **Juli – September 2026
anzeigen**) öffnet die ganze Periode, und **‹** / **›** wechseln zu den nächsten vollen Perioden.

Die Periode wird automatisch anhand des Abrechnungsintervalls des gewählten ZEV gesetzt.

**Wie die Periode gewählt und konsistent gehalten wird:**

- **Standard:** Ohne eigene Auswahl zeigt openZEV die zuletzt **abgeschlossene** Abrechnungsperiode
  nach Schweizer Zeit. Gewählte Perioden bleiben unverändert. Während Sie eine Zahlung erfassen oder
  Zusatzkosten bearbeiten, wechselt die Standardperiode erst, wenn Sie das Formular schliessen.
- **Neue Gemeinschaft:** ohne abgeschlossene Periode öffnet die Seite die **erste ausgerichtete
  Periode** der Gemeinschaft statt einer leeren.
- **Deep Links:** ein Link mit Periode (`?period_start=…&period_end=…` — aus einer Übersichtskarte,
  einem Hinweis oder eigenem Lesezeichen) zeigt exakt diese **Periode**, auch historische Perioden
  eines früheren Abrechnungsintervalls. Bereiche vor Bestehen der Gemeinschaft werden ignoriert: Es
  öffnet sich die Standardperiode und die Adresszeile wird aktualisiert.
- **Grenze:** **Zurück** stoppt bei der frühesten abrechenbaren Periode; das Auswahlmenü bietet
  nichts Älteres. Nach einem Intervallwechsel bleiben bereits abgeschlossene Perioden (vollständig
  bezahlt unter dem früheren Intervall) geschlossen und verlinken auf die abdeckende Rechnung statt
  Generieren anzubieten, während teilweise überlappende gesperrte Rechnungen als Erstellungskonflikt
  mit Link auf die blockierenden Rechnungen erscheinen.

Ein Wechsel von Periode, Gemeinschaft oder Konto leert Suche und Statusfilter. Beim Periodenwechsel
bleiben sonstige URL-Parameter erhalten. Neuladen und Browser-Zurück lesen die Periode aus der URL.
Beim Gemeinschaftswechsel bleibt die Periode nach Möglichkeit erhalten. Bei abweichendem Intervall
landen Sie in der Periode, die das Ende der vorherigen enthält (September monatlich wird zu Juli –
September quartalsweise und umgekehrt); ein Datum vor dem Start der Gemeinschaft fällt auf den
Standard zurück. Eine fehlgeschlagene Aktualisierung behält die geladenen Zeilen mit **Erneut
versuchen**.

### Periodenübersichts-Tabelle

Die Tabelle zeigt alle, die in der Periode Mitglied waren. Mitglieder ohne Zähler können
Gemeinschaftsenergie oder Gebühren erhalten — oder einen Null-Entwurf, falls keine Kosten anfallen.
Verschieben sich Mitgliedschaftsdaten später aus der Periode hinaus, können Sie die bestehende
Rechnung weiterhin öffnen und Versand oder Zahlung verwalten. Ein Entwurf ausserhalb der
Mitgliedschaftsdaten erscheint unter **Probleme**. Wählen Sie **Entwurf prüfen**, korrigieren Sie
die Mitgliedschaftsdaten oder löschen Sie den überholten Entwurf. **Alle freigeben** bleibt
ausgeblendet, bis diese Entwürfe geklärt sind.

| Spalte | Beschreibung |
|---|---|
| **Teilnehmer** | Aktueller Name, Rechnungslink und relevante Mitgliedschaftsdaten. Zählerstandorte unterscheiden mehrere Teilnahmen derselben Partei. Probleme erscheinen unter dem Namen. |
| **Fortschritt** | Messdaten → Rechnung → Freigegeben → Versandt → Bezahlt. Häkchen markieren erledigte Schritte, Spinner laufende Arbeit und rote Warnzeichen Probleme. |
| **Betrag (CHF)** | Rechnungsbetrag; *-* ohne aktive Rechnung. |
| **Aktionen** | Nächster Schritt und **Mehr**. Einsicht-Rollen und Verwalter deaktivierter Gemeinschaften behalten **Konflikt prüfen**, **PDF öffnen** und **E-Mail-Verlauf anzeigen**. |

- Die Tabelle zeigt die aktuellen Namen der Teilnehmer. Das PDF behält den ursprünglichen
  Rechnungsempfänger. **Eintritt** und **Austritt** zeigen Änderungen innerhalb der Periode.
- Die Rechnungsnummer öffnet die Details und behält die Periode für die Rücknavigation. Zeilen ohne
  Rechnung zeigen **Nicht erstellt** oder **Rechnung wird erstellt…**; stornierte Rechnungen
  behalten ihren Link und zeigen keinen Betrag. Wurde eine Rechnung storniert und die Periode neu
  generiert, zeigt die Zeile die neue Rechnung und darunter **Ersetzt OZV-00014 (Storniert)** mit
  Link auf die stornierte.
- Probleme listen jeden betroffenen Zähler mit fehlenden und teilweisen Tagen, eine blockierende
  überlappende Rechnung (eine ausgestellte oder ein über die Periode hinausreichender Entwurf), ein
  fehlgeschlagenes PDF, eine fehlgeschlagene E-Mail, eine E-Mail mit unklarer Zustellung oder eine
  freigegebene Rechnung ohne E-Mail-Adresse (selbst zustellen, dann **Als versendet markieren**).
  Der Messdatenschritt zeigt an, wenn ein Teilnehmer in der Periode keine zugewiesenen Zähler hat.
  Nur die Zeile des Inhabers listet einen Gemeinschaftszähler und seine Lücken. Wechselt ein Zähler
  von **Persönlich** zu **Gemeinschaft**, zählt ihn die Zeile einmal und addiert die Lücken beider
  Zuweisungen. Nach einer Übertragung prüft jede Zeile nur ihre eigenen Tage.
- **Bereits abgerechnet** bedeutet, dass eine oder mehrere versandte/bezahlte Rechnungen die Periode
  abdecken, z. B. Monatsrechnungen über ein Quartal. Es ist keine neue Rechnung nötig. Der Link
  öffnet eine zugehörige Rechnung.

Auf schmalen Bildschirmen wird jede Zeile zu einer Karte: Name und Betrag (mit *CHF*) zuerst, dann
Fortschritt und Aktionen.

### Leerer Zustand

Hat die Periode weder aktive Teilnehmer noch bestehende Rechnungen, verlinkt die Seite auf:

- **Teilnehmer** — um Datensätze hinzuzufügen oder zu prüfen.
- **Messpunkte** — um Zuweisungen zu prüfen.
- **Tarife** — um Preise zu konfigurieren.

## Zeilen- und Sammelaktionen

Jede Zeile zeigt ihren nächsten Schritt als umrandete Schaltfläche — **Rechnung generieren**, **Freigeben**, **E-Mail
senden** oder **Als bezahlt markieren**, je nach Status. Steht eine weitere Aktion bereit, erscheint
sie ebenfalls als Schaltfläche; bei mehreren erscheinen sie unter **Mehr**.

| Status | Nächster Schritt | Weitere Aktionen |
| --- | --- | --- |
| *(keine)* / Storniert | **Rechnung generieren** / **Erneut generieren** | Rechnung löschen (storniert), PDF öffnen, PDF generieren/neu generieren |
| Entwurf | **Freigeben** | Rechnung neu generieren (oder Konflikt prüfen / Abdeckende Rechnung ansehen, siehe unten), Rechnung löschen, PDF öffnen, PDF generieren/neu generieren |
| Freigegeben | **E-Mail senden** oder **Zustellung prüfen**, solange unklar ist, ob eine E-Mail angekommen ist | Als versendet markieren, PDF öffnen, PDF generieren/neu generieren |
| Versandt | **Als bezahlt markieren** / **Rest als bezahlt markieren** | Zahlung erfassen, PDF öffnen, PDF generieren/neu generieren, E-Mail erneut senden |
| Bezahlt | — | PDF öffnen, PDF generieren/neu generieren |

**Mehr** gruppiert zuerst Rechnungsaktionen, dann PDF- und E-Mail-Aktionen. **PDF öffnen**
erscheint, sobald die Rechnung ein gespeichertes Dokument hat.

Admins sehen **Rechnung löschen** auch bei freigegebenen, versandten und bezahlten Rechnungen ohne
Zahlungen oder Gutschriften. Eine früher freigegebene, stornierte Rechnung bietet Verwaltern kein **Rechnung
löschen**: Sie bleibt mit ihrer Nummer archiviert.

Bei mehreren Zeilen suchen Sie nach Name, Rechnungsnummer oder fehlender Messpunkt-ID. Bei Teilnehmern
mit mehreren Zeilen können Sie auch nach Zählerstandort suchen. Wörter dürfen in beliebiger
Reihenfolge stehen, z. B. findet `muller 014` Müllers Rechnung `OZV-00014`.

Kombinieren Sie die Suche mit **Entwürfe**, **Freigegeben**, **Versandt** oder **Probleme**. **Probleme**
listet Zeilen mit Problemen, einschliesslich freigegebener Rechnungen ohne E-Mail-Adresse und
bezahlter Rechnungen mit korrigierten Messwerten. Die Anzahl bleibt sichtbar, solange Probleme
bestehen, auch wenn der Filter aktiv ist. Wählen Sie **Alle** oder erneut den aktiven Filter, um nur
die Suche zu behalten. Blendet der Filter alle Treffer aus, bewirkt **Passende Zeilen anzeigen**
dasselbe. **Alle Zeilen anzeigen** setzt beides zurück.

Zähler und **Sammelaktionen** gelten für die gesamte Periode, einschliesslich ausgeblendeter Zeilen.
Die ausgefüllte Schaltfläche zeigt die empfohlene Aktion und ihren Umfang, etwa *4 Rechnungen
freigeben*. Weitere Aktionen stehen daneben oder unter **Weitere Sammelaktionen**. **Alle senden**
zählt freigegebene Rechnungen mit E-Mail-Adresse. Es bleibt deaktiviert, solange ein Versand läuft
oder geprüft wird. Die Zeilenaktion **E-Mail senden** bleibt während ihrer eigenen Zustellprüfung
deaktiviert.

**Alle PDFs herunterladen** enthält das verfügbare PDF jeder Periodenzeile.
Fehlt das PDF einer Ersatzrechnung noch, überspringt die ZIP-Datei diese Zeile.
Öffnen Sie die ursprüngliche Rechnung über die Zeile der Ersatzrechnung, um ihr
PDF separat herunterzuladen.

### Rechnungspositionen als CSV exportieren

Wählen Sie unter **Abrechnung → Rechnungen** eine Periode und klicken Sie auf **Positionen (CSV)**.
Die Datei enthält die jeweils neueste Rechnung jedes Teilnehmers für diese Daten, einschliesslich
Entwürfen, unabhängig von Filtern. Sie nutzt aktuelle Namen, die vom PDF abweichen können.
Stornierte Rechnungen, frühere Versionen und separate Gutschriften sind ausgeschlossen. Gutschriften
auf der Rechnung behalten ihr Vorzeichen.

Dieser Schnappschuss enthält weder Zahlungen noch Rundungen auf Rechnungsebene. Registrierte MWST
wird der Rechnung separat hinzugefügt; inklusive MWST ist bereits in den betroffenen Zeilen
enthalten. Die Summe der Zeilensummen kann daher vom Rechnungstotal abweichen.

Importieren Sie als UTF-8 mit Komma und Dezimalpunkt. Setzen Sie Kennungen und Rechnungsnummern auf **Text**,
damit führende Nullen erhalten bleiben. Formelähnlicher Text kann mit einem schützenden Apostroph
beginnen.

Wählen Sie **Erneut versuchen**, falls die Erstellung in einen Timeout läuft oder die Übersicht
unvollständige Daten meldet. Sobald die aktualisierte Übersicht vollständige Positionsdaten hat,
können Sie die aktuellen Rechnungen der Periode exportieren, auch wenn einzelne Ersatzrechnungen nie
ankamen.

### Verrechnete Stromkosten als Excel exportieren

Admins, Verwalter und Einsicht-Rollen können unter **Berichte → Jahresdokumente** die Datei
**Stromkosten (XLSX)** herunterladen. Nutzen Sie das gewählte Jahr oder wählen Sie **Eigener
Zeitraum**, etwa für 1. Juli bis 30. Juni. Für die aktuelle Abrechnungsperiode nutzen Sie
**Abrechnung → Rechnungen**. Ist die Schaltfläche nicht sichtbar, öffnen Sie **Weitere
Sammelaktionen**. Die Arbeitsmappe umfasst unabhängig von Filtern die ganze Gemeinschaft.

- **Verrechnete Stromkosten** enthält auch Verkauf, Einspeisung und Zusatzkosten. Belasten Sie
  separat verrechnete Beträge nicht ein zweites Mal. Gleichen Sie Zuweisungen und aktuelle
  Zählerbezeichnungen mit Ihren Mietunterlagen ab. Prüfen Sie überlappende Rechnungen und **Davon
  nicht zugeordnet**, bevor Sie Totale verwenden. Bei mehreren Verbrauchszählern, einem
  Zählerwechsel während der Abrechnungsperiode, Lücken oder widersprüchlichen Zuweisungen bleibt der
  ganze Betrag zusammen und muss manuell zugeordnet werden. Ein separater Produktionszähler löst
  dies nicht aus: Seine Erlöse und Gebühren stehen in der Zeile des Verbrauchszählers.
- Filtern Sie **Perioden** nach Abrechnungsdaten. Es zählen nur ganze, ausgestellte und nicht
  stornierte Rechnungen. Eine Rechnung über den Jahreswechsel fehlt in beiden Jahrestotalen. Wählen
  Sie einen Zeitraum, der die ganze Rechnung umfasst, um sie einzubeziehen. Filter ändern die Totale
  nicht.
- Prüfen Sie im **Belegabgleich** ausgeschlossene Rechnungen und Gutschriften. Eine Gutschrift von
  CHF 15 senkt die ursprüngliche Rechnung von CHF 100 auf CHF 85, auch wenn sie später ausgestellt
  wird. In der späteren Periode erscheint sie mit null. Gutschriften ändern nur CHF-Beträge.
  Zahlungen und Rückerstattungen ändern die verrechneten Kosten nicht. Bewahren Sie die beim
  Abschluss verwendete Datei auf, um spätere Korrekturen und Stornierungen damit zu vergleichen.

## Rechnungen generieren

1. Navigieren Sie zur gewünschten Abrechnungsperiode.
2. Prüfen Sie den Filter **Probleme** (nur sichtbar bei vorhandenen Problemen) — stellen Sie sicher,
   dass die Messdaten für die abzurechnenden Teilnehmer vollständig sind.
3. Klicken Sie in einer Zeile auf **Rechnung generieren** oder nutzen Sie die Sammelaktion. Prüfen
   Sie zuerst beide Zahlen. *1 Rechnung generieren und 2 Entwürfe ersetzen* berechnet beide Entwürfe
   neu und vergibt neue Rechnungsnummern. Um die Entwürfe zu behalten, generieren Sie die fehlende
   Rechnung einzeln.

Jede eingereihte Zeile zeigt *Rechnung wird erstellt…*, bis die neue Rechnung erscheint.
Währenddessen können Sie diesen Entwurf in der Liste weder freigeben noch löschen, und
Sammelerstellung und -freigabe sind deaktiviert.

Das System überwacht eingereihte Rechnungen und ihre PDFs bis zu 90 Sekunden lang, auch solange der
Worker noch keine Rechnung angelegt hat. Dauert es länger, wählen Sie **Erneut versuchen**, um das
Ergebnis vor erneutem Generieren zu prüfen. Ein Perioden- oder Gemeinschaftswechsel beendet die
Überwachung der vorherigen Periode.

Das System berechnet die Energieaufteilung, wendet die Tarife an und erstellt einen **Entwurf**.

Verbrauchs- und Produktionsmesswerte einer Gemeinschaft müssen über die gesamte Abrechnungsperiode
dasselbe Intervall verwenden. Die gesetzliche Einspeiseprämien-Abrechnung erfordert
Viertelstundenmesswerte. Tagessummen verrechnen Produktion und Verbrauch über den ganzen Tag, auch
wenn sie zu unterschiedlichen Zeiten anfielen. Statische Tarife nutzen den Satz zum Messwertbeginn
für das gesamte Intervall. Nutzen Sie feinere Messwerte für Zeitbänder oder gleichzeitigen
Verbrauch.

Für ältere stündliche Importe siehe
[Ältere stündliche Importe reparieren](05-metering-import.md#ältere-stündliche-importe-reparieren).

Gleichzeitige Generierungsanfragen für denselben Teilnehmer laufen nacheinander. Die
Regenerierungsregeln unten gelten für überlappende Abrechnungsperioden.

Preisquellen- und Abrechnungsfehler bieten **Tarife prüfen**. Unverträgliche Prämienmesswerte bieten **Messwerte
importieren**. Verarbeitungs-Timeouts bieten eine Statusaktualisierung. Ein Batch mit einem
bekannten
[dynamischen Preisproblem](07-tariff-configuration.md#den-preis-eines-dynamischen-tarifs-lesen) wird
vor dem Einreihen gestoppt.

### Bestehende Rechnung neu generieren

Solange eine Rechnung ein **Entwurf** ist, ersetzt **Mehr → Rechnung neu generieren** sie durch eine
frisch berechnete. Nutzen Sie dies nach Korrekturen an Messdaten oder Tarifen. Freigegebene,
versandte und bezahlte Rechnungen sind gesperrt und können nicht neu generiert werden. Blockiert
eine andere Rechnung (eine ausgestellte oder ein über die Periode reichender Entwurf), bietet das
Menü stattdessen **Konflikt prüfen**; decken versandte oder bezahlte Rechnungen anderer Perioden den
Zeitraum bereits ab, bietet es **Abdeckende Rechnung ansehen**.

Die Neugenerierung behält einmalige [Zusatzkosten](07-tariff-configuration.md#zusatzkosten): Sie
werden separat gespeichert und dem neuen Entwurf wieder hinzugefügt.

> **Tipp:** Sie können Rechnungen auch bei unvollständigen Messdaten generieren, die Summen können
> dann jedoch ungenau sein. Beheben Sie fehlende Daten am besten zuerst.

### Messwertkorrekturen an ausgestellten Rechnungen

Eine übernommene Messwertkorrektur (oder eine Importlöschung) schreibt eine Rechnung nie um —
Beträge, PDFs und Zustellprotokolle bleiben wie ausgestellt. Stattdessen bleiben betroffene
Rechnungen im Filter **Probleme**. Ihr Messdatenschritt unter **Fortschritt** zeigt ein rotes
Ausrufezeichen. **Korrekturen prüfen** unter **Aktionen** öffnet die Belege der Rechnung und die
verfügbare Aktion. Verwalter und Einsicht-Rollen sehen auf der Detailseite Quellbelege (Liefer-ID
oder CSV-Dateiname, geänderte Intervalle). Die Bereitschaftsprüfung auf der **Übersicht** erhält
einen Schritt **Datenkorrekturen** mit Link zur Abrechnungsseite der Periode.

Über den Link **Importprotokoll öffnen →** gelangen Sie zu den
[protokollierten Messwertänderungen](05-metering-import.md#protokollierte-messwertänderungen) des
Quellimports mit den betroffenen Daten als Kontext. Sie sehen weiterhin den gesamten gespeicherten
Verlauf des Imports. Das Ansehen entfernt die Markierung der Rechnung nicht.

| Rechnungsstatus | Vorgehen |
| --- | --- |
| **Entwurf** | **Rechnung neu generieren** erstellt nach Bestätigung einen neuen Entwurf mit den korrigierten Werten. |
| **Freigegeben / Versandt** | Ohne Zahlungen storniert **Ersatzrechnung erstellen** das Original und legt in einem bestätigten Schritt einen neuen Entwurf an. Eine versandte Rechnung mit Zahlungen braucht zuerst **Rechnung korrigieren → Rechnung stornieren**. |
| **Bezahlt** | Nutzen Sie **Rechnung korrigieren → Rechnung stornieren**, dann **Ersatzrechnung erstellen**. Zahlungen und Teilgutschriften lassen die Prüfmarkierung offen. |

Schliessen Sie Korrekturen ab, bevor Sie die
[Kontaktdaten eines ausgetretenen Teilnehmers entfernen](03-participant-management.md#kontaktdaten-nach-austritt-entfernen).
Danach können Sie die Originalrechnung noch ansehen, aber keine Neuberechnung vorschauen, die
Rechnung nicht neu generieren und keinen Ersatz erstellen.

Vor **Rechnung neu generieren** oder **Ersatzrechnung erstellen** zeigt die Detailseite die
erwartete Änderung von Total und Energie auf Basis aktueller Messwerte und Tarife — auf breiten
Bildschirmen neben der Schaltfläche, auf Smartphones darüber. Aktueller Betrag, erwarteter Betrag
und Differenz mit Vorzeichen stehen als Klartext; ein unveränderter Betrag erscheint nur einmal.
Eine Verschiebung zwischen Lokal- und Netzenergie wird in einer Zeile gezeigt; andere
Energieänderungen zeigen alte und neue Mengen. Der Link zum Quellimport bleibt unter der Aktion. Ein
ladender oder fehlgeschlagener Rechenvorgang verhindert das Absenden; eine fehlgeschlagene Vorschau
bietet **Erneut versuchen**, bei Preisquellenfehlern **Tarife prüfen**. Diese Vorschau ändert weder
Rechnung noch Rechnungsnummer. Beim Bestätigen wird neu berechnet; zwischenzeitliche Änderungen
können das Ergebnis beeinflussen.

Das gespeicherte PDF eines markierten Entwurfs trägt die Kennzeichnung **Gespeichertes PDF –
Änderungen noch nicht eingerechnet**. Das PDF einer ausgestellten Rechnung trägt **Ausgestellte
Rechnung – Original**: Es bleibt das ausgestellte Dokument. Ein Abbruch oder Fehler lässt diesen
Kontext sichtbar; der erfolgreich neu berechnete Entwurf trägt die Kennzeichnung nicht mehr.

Das ausgestellte Original bleibt mit Originalbetrag und -PDF archiviert. Bei einem unbezahlten
Ersatz bleibt es bei einem Rechenfehler gültig. Der Ersatz öffnet sich zur Prüfung vor Freigabe oder
Versand. Seine Ergebnismeldung vergleicht alten und neuen Betrag als Klartext, vermerkt ausdrücklich
unveränderte Beträge und listet geänderte Energiesummen. Einsicht-Rollen und Verwalter deaktivierter
Gemeinschaften sehen die Belege ohne Schreibaktionen.

Eine Vollstornierung ist für positive Rechnungen mit nicht gutgeschriebenen Zahlungen oder
angewendeter Gutschrift verfügbar. Bleibt keines von beiden, bleibt die Markierung offen.
Nullrechnungen und Auszahlungen können nicht storniert werden.

Teilnehmer sehen die Prüfmarkierung auf ihren eigenen versandten und bezahlten Rechnungen, ohne
interne Importbelege oder Verwaltungsaktionen.

## Rechnungen prüfen

Klicken Sie auf die unterstrichene Rechnungsnummer in der Spalte **Teilnehmer**, um die
Rechnungsdetailseite zu öffnen.

### Rechnungsdetailseite

Nutzen Sie **Kopieren** neben **Zahlungsreferenz**, um eine Zahlung abzugleichen. Es entfernt
Leerzeichen und behält führende Nullen. Im PDF erscheint die Referenz nur auf dem QR-Zahlteil.

![Rechnungsdetailseite](../screenshots/08b-invoice-detail.png)

Die Detailseite bietet zudem die nächste Rechnungsaktion: **Freigeben** bei einem Entwurf, dann **E-Mail
senden** bei einer freigegebenen Rechnung. Es wird jeweils nur ein Workflow-Schritt rechtsbündig
angeboten, wie die Korrekturaktion; versandte Rechnungen behalten **Als bezahlt markieren** in der
Zahlungskarte. Solange die E-Mail eingereiht ist, bleibt die Senden-Schaltfläche beschäftigt; eine
fehlgeschlagene Zustellung macht sie mit sichtbarem Fehler wieder verfügbar. Offene Korrekturen
haben Vorrang vor diesen normalen Aktionen. Nur-Lese-Benutzer und Verwalter deaktivierter
Gemeinschaften sehen keine Schreibaktionen; das PDF lässt sich weiterhin öffnen.

Lässt sich ein gespeichertes PDF nicht laden, lädt **Erneut versuchen** es erneut, ohne die Rechnung
neu zu generieren. Nur-Lese-Benutzer erhalten keine Aufforderung, ein Dokument zu erstellen.

Der Seitenkopf nennt die Rechnung und neben Empfänger und Abrechnungsperiode ihren aktuellen **Status**
als Klartext: Entwurf und **Teilweise bezahlt** in Dunkelgold, freigegeben, versandt und bezahlt in
Grün und **Storniert** in rotem Fehlertext (Teilnehmer sehen stattdessen, ob fällig, überfällig oder
bezahlt). Das Rechnungs-PDF selbst druckt keine Statuszeile mehr; nur ein Entwurf oder eine
stornierte Rechnung trägt die Kennzeichnung **Entwurf** oder **Storniert**. Darunter fassen zwei
Reihen Kennzahlenkacheln die Rechnung wie das PDF zusammen:

- **Total CHF** (die dunkle Kachel) — der endgültige Rechnungsbetrag.
- **Zwischensumme CHF** — Betrag vor MWST.
- **MWST CHF** — die auf der Rechnung erfasste MWST. Bei einem MWST-pflichtigen ZEV zeigt das PDF
  eine Zwischensumme der Leistungen, wenn es eine Produzentenvergütung oder durchlaufende Auslage
  separat nach der MWST aufführt. Diese Aufschlüsselung folgt der gespeicherten MWST-Basis.
  Gutschriften nutzen ebenfalls die ursprüngliche MWST.

Hat Ihr MWST-pflichtiger ZEV Entwürfe von vor der Änderung der Einspeise-MWST, generieren Sie jene
mit Einspeisung vor der Einzel- oder Sammelfreigabe neu. Die Freigabe allein wendet die aktuellen
[Abrechnungsregeln](08-billing-allocation-explained.md#rundung-und-mwst) nicht an.

Rundet der ZEV auf 5 Rappen ([Einrichtung](02-zev-setup.md#rundung-auf-5-rappen)), vermerkt die
Total-Kachel die enthaltene Rundung, z. B. *inkl. Rundung CHF -0.01*.

**Zahlungen** (Verwaltung und Einsicht) — was für die Rechnung eingegangen ist: erhaltener und noch
offener Betrag sowie eine Zeile pro Zahlung mit Datum, Betrag, Notiz und erfassender Person. Bei
einer versandten Rechnung sehen Verwalter hier **Zahlung erfassen** und **Als bezahlt markieren**
(siehe [Zahlungen erfassen](#zahlungen-erfassen)). Teilnehmer sehen den Rechnungsstatus, nicht die
Zahlungszeilen.

**Energietotale:**

| Kennzahl | Beschreibung |
|---|---|
| Lokal kWh | Aus lokaler (Solar-)Produktion verbrauchte Energie. |
| Netz kWh | Aus dem externen Netz bezogene Energie. |
| Einspeisung kWh | Ins Netz zurückgespeiste Energie. |

**Das Rechnungsdokument** — das gespeicherte PDF ist unter den Kennzahlenkacheln in einer
vollständigen Dokumentvorschau eingebettet (dieselbe Datei, die Teilnehmer per E-Mail erhalten). Es
enthält die Positionen, gruppiert nach **Tarifkategorie** (z. B. Energie, Gebühr), mit Typ,
Beschreibung, Menge, Einheitspreis (CHF) und Total sowie einer Zwischensumme pro Gruppe. Wurde noch
kein PDF erstellt, zeigt die Seite stattdessen **PDF erstellen** (nur Verwalter und Admins —
Teilnehmer sehen eine einfache Meldung, dass kein Dokument verfügbar ist, da die API ihren
Erstellungsversuch ablehnt); die Vorschau erscheint, sobald das Dokument existiert.

> **Hinweis:** Rechnungen können nicht direkt bearbeitet werden. Korrigieren Sie die
> zugrundeliegenden Daten und generieren Sie den Entwurf neu. Ist ein Teilnehmer während der Periode
> ein- oder ausgetreten, prüfen Sie ältere Entwürfe auf
> [Monats- oder Jahresgebühren](07-tariff-configuration.md#fixgebühren-tarif) für zusätzliche
> Monate. Generieren Sie betroffene Entwürfe vor der Freigabe neu. Ausgestellte Rechnungen behalten
> ihre ursprünglichen Beträge.

## Rechnungen freigeben

Die Freigabe sperrt eine Rechnung und signalisiert, dass sie geprüft wurde.

1. Suchen Sie den Entwurf in der Periodenübersicht.
2. Klicken Sie in der Zeile oder auf der Detailseite auf **Freigeben**. Klicken Sie auf **Alle
   freigeben**, um alle Entwürfe der Periode freizugeben.

Während eine einzelne Freigabe läuft, können Sie die Ansicht wechseln. Eine Bestätigung oder einen
Fehler sehen Sie nur, wenn Sie auf derselben Rechnung oder Periode bleiben.

Der Tag der Freigabe ist das Rechnungsdatum. An diesem Tag beginnt die Zahlungsfrist. Versenden
Sie die Rechnung deshalb möglichst bald nach der Freigabe. Im Entwurf sind das Rechnungsdatum und
das Fälligkeitsdatum vorläufig.

**Alle freigeben** zeigt, wie viele Rechnungen freigegeben wurden, und erklärt jeden blockierten
Entwurf. Ein Entwurf mit unvollständigen Zahlungsdaten lässt sich dennoch öffnen; sein PDF zeigt
eine Warnung anstelle des QR-Zahlteils.

- Korrigieren Sie fehlende oder ungültige Adressen und geben Sie erneut frei.
- Generieren Sie den Entwurf neu, wenn sich Rechnungssteller oder Konto hinter seiner Referenz
  geändert haben oder wenn der Entwurf eine QR-IBAN ohne QR-Referenz hat.

## PDFs generieren und verwalten

Die PDF-Erstellung ist ein eigener Schritt getrennt von der Rechnungserstellung.

- **PDF generieren** — erstellt das PDF für eine Rechnung, die noch keines besitzt.
- **Neu generieren** — ersetzt ein bestehendes PDF (z. B. nach Aktualisierung der HTML-Vorlage).
- **PDF öffnen** — öffnet das generierte PDF in einem neuen Browser-Tab.

Diese Aktionen stehen bei Bedarf in der Rechnungszeile. **Alle PDFs herunterladen** in der
Befehlsleiste lädt alle Dokumente der Periode gemeinsam herunter.

Ändern sich Dokumentdetails während des Renderns fortlaufend, kann die Erstellung mit **PDF fehlt**
abbrechen. Nutzen Sie **PDF generieren** erneut, sobald diese Änderungen abgeschlossen sind. Der
E-Mail-Versand wiederholt solche Konflikte automatisch; sind alle Versuche erschöpft, erscheint der
Fehler im Audit-Log.

Bei eigenen Vorlagen, die die zweite Adresszeile auslassen, bitten Sie einen Admin, die
[PDF-Vorlage zu aktualisieren](14-admin-console.md#rechnungs-pdf-vorlagen), und generieren Sie
danach die betroffenen PDFs neu.

## Zugangslinks für Teilnehmer

Der optionale [Teilnehmer-QR-Code](02-zev-setup.md#teilnehmer-zugang-über-die-rechnung) öffnet eine
einzelne Rechnung ohne Anmeldung. Die öffentliche Seite zeigt den
[Datenschutzhinweis der Betreiber](14-admin-console.md#datenschutz) in der Rechnungssprache, sofern
verfügbar.

Für eine Rechnung mit nicht widerrufenem Link sehen Verwalter und Admins auf der Detailseite die
Karte **Zugangslink für Teilnehmer**.

- **Gedruckt seit** zeigt, wann openZEV den Link erstellt hat.
- **Zuletzt geöffnet** zeigt den letzten protokollierten Aufruf oder **Nie geöffnet**. openZEV
  protokolliert höchstens einen Aufruf pro Stunde, auch wenn Sie den Link selbst öffnen.
  Das alleinige Öffnen eines Diagramms oder PDFs zählt nicht.
- **Link widerrufen** deaktiviert den Teilnehmer-QR-Code auf allen Kopien dieser Rechnung,
  auch wenn die Gemeinschaft den Teilnehmer-Zugang später wieder einschaltet.

### Link widerrufen

Der Link läuft nicht automatisch ab. Wählen Sie **Link widerrufen**, wenn die Rechnung an die
falsche Adresse ging, eine Kopie verloren ging oder der Link in einem geteilten Log erschien.
Andere Rechnungen behalten ihre Links. openZEV protokolliert den Widerruf im
[Audit-Log](14-admin-console.md#audit-logs). Sie können das gespeicherte PDF weiterhin
herunterladen. Der Teilnehmer kann die zugestellte Kopie nach der Anmeldung unter
**Meine Dokumente** öffnen.

Prüfen Sie nach der
[Wiederherstellung einer Gemeinschaft](18-backups.md#was-sie-sonst-noch-wissen-sollten) die Links,
die zum Sicherungszeitpunkt aktiv waren. Widerrufen Sie gefährdete Links erneut.

Beim erneuten Versand des gespeicherten PDFs senden Sie den alten Code mit. Soll der Teilnehmer
weiter Zugang haben, erstellen Sie das PDF bei aktiviertem Teilnehmer-Zugang neu und senden
Sie die neue Kopie.

## Rechnungen per E-Mail versenden

Sobald eine Rechnung freigegeben ist, können Sie sie dem Teilnehmer per E-Mail senden.

1. Klicken Sie in der Zeile einer freigegebenen Rechnung auf **E-Mail senden** (oder auf **Alle
   senden**).
2. openZEV reiht die E-Mail ein und prüft das Ergebnis bis zu fünf Minuten lang, einschliesslich der
   Wartezeit zwischen automatischen Wiederholungen. **Alle senden** verfolgt jede eingereihte
   E-Mail.
3. Während es wartet, zeigt die Schaltfläche **Wird gesendet…** und ist deaktiviert.
4. Der Schritt **Versandt** der Zeile aktualisiert sich automatisch bei Erfolg oder Fehler; ein
   Fehler erscheint zusätzlich rot unter dem Teilnehmer.

Bei einer `Versandt`-Rechnung sendet **Mehr → E-Mail erneut senden** eine weitere Kopie.

Wenn Sie eine Rechnung stornieren oder ersetzen, stoppt openZEV eine noch
wartende E-Mail. Sobald die Übergabe an den Mailserver begonnen hat, kann die
E-Mail noch ankommen. Fragen Sie im Zweifel vor dem Versand der Ersatzrechnung
beim Empfänger nach.

Haben Sie die Rechnung anders zugestellt (gedruckt, persönlich übergeben), wählen Sie bei der
freigegebenen Rechnung stattdessen **Mehr → Als versendet markieren**: Sie wechselt ohne E-Mail zu
`Versandt`.

### E-Mail-Verlauf

Nach einem E-Mail-Versuch wählen Sie **E-Mail-Verlauf anzeigen** in der Rechnungszeile oder unter **Mehr**,
um Empfänger, Zeit, Status und allfällige Fehler zu prüfen.

**Zu den E-Mails** öffnet genau diese Rechnung. Wählen Sie dort **Verlauf anzeigen**, um einen
[fehlgeschlagenen Versuch zu wiederholen](10-email-configuration.md#e-mail-verlauf). **Rechnungsfilter
entfernen** stellt die Zustellliste wieder her. Beim Zurückkehren zu **Rechnungen** bleibt Ihre
Abrechnungsperiode erhalten.

## Zahlungen erfassen

Hat ein Teilnehmer die ganze Rechnung bezahlt, klicken Sie in der Zeile auf **Als bezahlt
markieren** (sichtbar bei `Versandt`-Rechnungen). Dies bucht eine Zahlung über den offenen Betrag
mit heutigem Datum und setzt den Status auf `Bezahlt`. Es genügt ein Klick. Wurde bereits ein
Teilbetrag erfasst, heisst dieselbe Aktion **Rest als bezahlt markieren** und bucht nur den Rest.

Um Betrag oder Zahlungsdatum anzugeben, wählen Sie **Zahlung erfassen** im Menü **Mehr** der Zeile
oder in der Karte **Zahlungen** der Rechnung:

![Dialog Zahlung erfassen](../screenshots/08h-record-payment-dialog.png)

1. Geben Sie den Betrag (beginnt beim offenen Betrag und darf ihn nicht übersteigen), das
   Zahlungsdatum (nicht in der Zukunft) und optional eine Notiz wie die Bankreferenz ein.
2. Klicken Sie auf **Zahlung erfassen**.

Während eine Zahlung gespeichert wird, sind Zahlungsaktionen in der genutzten Tabelle oder Karte
deaktiviert, auch wenn Sie den Dialog schliessen. Nach dem Speichern zeigt die Detailseite die
aktualisierten Zahlungen, den Saldo und den Status.

Eine Teilzahlung belässt die Rechnung auf **Teilweise bezahlt**: So lautet ihr Status, und der
Zahlungsschritt in der Periodentabelle zeigt sie als laufend. Sobald die Zahlungen das Total decken,
wechselt sie zu `Bezahlt`. **Rest als bezahlt markieren** bucht den gesamten Restbetrag auf einmal.

![Zahlungskarte einer teilweise bezahlten Rechnung](../screenshots/08f-invoice-payments.png)

Eine Auszahlungsrechnung an einen Produzenten (negatives Total) besitzt kein **Zahlung erfassen**: **Als
bezahlt markieren** bucht die Auszahlung vollständig.

Um eine versehentlich erfasste Zahlung zu korrigieren, entfernen Sie sie über das Papierkorb-Symbol
in der Karte **Zahlungen**. Eine bezahlte Rechnung, deren verbleibende Zahlungen das Total nicht
mehr decken, kehrt zu `Versandt` zurück. Zahlungen einer stornierten Rechnung lassen sich nicht
entfernen.

Rechnungen, die vor der Zahlungserfassung als bezahlt markiert wurden, haben eine Zahlung über ihr
Total mit dem damaligen Datum.

## Zahlungen von der Bank importieren

Unter **Abrechnung → Zahlungseingänge** können Sie eine Datei aus dem E-Banking importieren.
Stimmen Konto und Referenz überein, bucht openZEV eingegangene CHF-Zahlungen auf versandte
Rechnungen. Mögliche Doppelbuchungen bleiben zur Prüfung offen.

> Prüfen Sie vor dem Import, wer Zugriff auf diese Gemeinschaft hat. Auch Personen mit
> Leserechten sehen den Namen und die Mitteilung der zahlenden Person. Bei privaten oder
> gemeinsam genutzten Konten können auch fremde Zahlungen erscheinen, besonders wenn die
> Referenz fehlt.

### Vor dem ersten Import

Falls Sie Zahlungen bereits von Hand erfasst haben, beginnen Sie mit dem Zeitraum nach der
letzten Buchung. Frühere Zahlungen müssen Sie unter Umständen einzeln prüfen.

- **Zahlungsreferenz.** Bei einer QR-IBAN ist die Referenz immer dabei. Aktivieren Sie bei einer
  gewöhnlichen IBAN in den [Abrechnungseinstellungen](02-zev-setup.md#zahlungsempfänger)
  die Option **Zahlungsreferenz für neue Rechnungen erstellen**.
- **Bankdatei.** Laden Sie im E-Banking die detaillierte Anzeige der Zahlungseingänge als
  **camt.054** herunter (XML, Version 04 oder 08, bis 8 MB pro Datei). Bei manchen Banken
  müssen Sie diese zuerst für Ihr Konto bestellen. Wählen Sie die Variante mit den einzelnen
  Zahlungen. PostFinance nennt sie *Detailavisierung*, Raiffeisen *Sammelbuchungsauflösung*.
  Ein Kontoauszug (**camt.053**) lässt sich nicht importieren. Entpacken Sie ZIP-Dateien zuerst.

### Datei importieren

1. Klicken Sie auf **Bankdatei importieren**, wählen Sie eine oder mehrere Dateien und
   klicken Sie auf **Importieren**.
2. Prüfen Sie, wie viele Zahlungen gebucht wurden. Die Anzahl der zu prüfenden Zahlungen
   umfasst alle nach der letzten Datei noch offenen Fälle dieser Gemeinschaft.

![Zahlungen, die Sie noch prüfen müssen](../screenshots/08n-bank-payments.png)

openZEV überspringt bekannte Zahlungen und prüft bisher ungeklärte Referenzen erneut.
Nach einem Abbruch können Sie dieselbe Datei nochmals importieren. openZEV bewahrt die
Datei nicht auf.

Verwenden Sie das Konto, das auf Ihren Rechnungen steht. openZEV überspringt unter anderem
vorgemerkte Zahlungen, gewöhnliche Belastungen und Zahlungen für andere Gemeinschaften.

> Viele Banken melden nur Zahlungen mit dem QR-Zahlteil. Überweist jemand Geld direkt auf
> Ihr Konto und lässt die Referenz weg, sehen Sie die Zahlung möglicherweise nur auf dem
> Kontoauszug. Vergleichen Sie die Buchungen mit dem Kontoauszug und
> [erfassen Sie fehlende Zahlungen von Hand](#zahlungen-erfassen).

### Was mit der Zahlung geschieht

| Zahlung | Ergebnis |
|---|---|
| Entspricht dem offenen Betrag | Die Rechnung wechselt zu `Bezahlt`. |
| Kleiner als der offene Betrag | Die Rechnung ist **Teilweise bezahlt**. |
| Grösser als der offene Betrag | Die Rechnung wechselt zu `Bezahlt`. Der Rest bleibt unter **Zu prüfen**. |
| Referenz fehlt oder gehört zu einem anderen Konto | **Zu prüfen** |
| Mögliches Duplikat, auch bei einer gleich hohen Zahlung von Hand | Prüfen Sie den Kontoauszug. Erledigen Sie ein Duplikat ohne Rechnung oder ordnen Sie die zweite Zahlung zu. |
| Rechnung bereits bezahlt, storniert oder noch nicht versandt | **Zu prüfen** |
| Andere Währung als CHF | **Zu prüfen**. Erfassen Sie den gutgeschriebenen Betrag von Hand auf der Rechnung. |
| Rückbuchung der Bank | openZEV entfernt eine passende Zahlung und öffnet die Rechnung wieder. Vergleichen Sie ungeklärte Rückbuchungen mit dem Kontoauszug und allfälligen Rückerstattungen. |

### Offene Zahlungen bearbeiten

Unter **Zu prüfen** sehen Sie, weshalb eine Zahlung offen ist. Enthält eine Sammelbuchung nur das
Total, mehrere Währungen oder Einzelbeträge, die in der Summe vom Total abweichen, können
Sie den Eintrag nur erledigen. Importieren Sie die Detailavisierung, um die einzelnen
Zahlungen zuzuordnen. Das geht auch nach dem Erledigen des Totals.

Verknüpft die Bank nachträglich zwei bereits gebuchte Einträge, prüfen Sie beide Rechnungen
und den Kontoauszug. Entfernen Sie die doppelte Buchung vor dem nächsten Import. Meldet die
Bank für dieselbe Zahlung unterschiedliche Beträge, Währungen oder Referenzen, lehnt openZEV
die ganze Datei ab. Fordern Sie bei Ihrer Bank eine korrigierte Datei an.

- **Zuordnen** erscheint ab dem Buchungsdatum der Bank. Die Liste zeigt zuerst Rechnungen
  aus der Mitteilung, danach solche mit passendem offenem Betrag. Deckt die Zahlung mehrere
  Rechnungen, reduzieren Sie den Betrag und ordnen Sie den Rest anschliessend zu. Ändert sich
  der Saldo bei geöffnetem Dialog, schliessen Sie den Dialog und prüfen Sie die Buchungen.
- **Ohne Rechnung erledigen** verwenden Sie für Zahlungen, die zu keiner Rechnung gehören.
  **Rest erledigen** behält bisherige Buchungen bei. Beide Aktionen löschen den Namen und die
  Mitteilung der zahlenden Person endgültig.

Entfernen Sie eine gebuchte Zahlung von einer Rechnung, erscheint sie wieder in dieser
Liste. openZEV bucht sie nicht nochmals automatisch.

Nutzen mehrere Gemeinschaften dasselbe Konto, importieren Sie die Datei in jeder Gemeinschaft.
Das Ergebnis nennt weitere von Ihnen verwaltete Gemeinschaften, für die Zahlungen vorliegen.
Eine Zahlung ohne Referenz kann in mehreren Gemeinschaften erscheinen. Jede zeigt den nach
allen Buchungen noch verfügbaren Betrag. Sobald er aufgebraucht ist, verschwindet **Zuordnen**.
Siehe [Gemeinschaften mit gemeinsamem Konto übertragen](17-zev-transfer.md#bankzahlungen-auf-einem-gemeinsamen-konto).

openZEV löscht den Namen und die Mitteilung der zahlenden Person standardmässig nach 730 Tagen
oder früher, wenn die Personendaten des Teilnehmers entfernt werden. Vermeiden Sie persönliche
Angaben in Notizen und Dateinamen. Diese bleiben im Verlauf erhalten.

## Bezahlte Rechnung mit einer Gutschrift korrigieren

Eine bezahlte Rechnung (oder eine versandte mit Zahlungen) wird nicht storniert oder gelöscht,
sondern mit einer **Gutschrift** korrigiert. Öffnen Sie die Rechnung, klicken Sie in der Karte **Gutschriften**
auf **Rechnung korrigieren** und wählen Sie:

- **Rechnung stornieren** — schreibt alles Erhaltene gut und storniert die Rechnung. Die stornierte
  Rechnung bleibt mit ihrer Nummer bestehen. Generieren Sie danach die Periode neu, um einen Ersatz
  auszustellen. Beide Rechnungen verlinken aufeinander: Der Ersatz zeigt **Ersetzt …** unter dem
  Titel, die stornierte **Ersetzt durch …**.
- **Teilbetrag gutschreiben** — schreibt einen Betrag gut (höchstens den erhaltenen, noch nicht
  gutgeschriebenen Teil) und lässt die Rechnung bestehen. Nutzen Sie dies für eine Ermässigung auf
  die gesamte Rechnung.

![Dialog Rechnung korrigieren](../screenshots/08i-correct-invoice-dialog.png)

Teilgutschriften teilen die MWST proportional auf die gesamte Rechnung auf. Eine reine
Durchlaufposten-Rechnung ergibt eine Gutschrift ohne MWST. Um einzelne Positionen auf einer
gemischten Rechnung zu korrigieren, stornieren Sie sie, korrigieren die Eingangsdaten und erstellen
einen Ersatz.

Geben Sie einen **Grund** ein; er wird auf die Gutschrift gedruckt. Gutschriften erhalten eigene
Nummern (Präfix **CN** als Standard, änderbar in den Gemeinschaftseinstellungen unter *Abrechnung &
Zahlung*) und ein PDF, das Sie auf der Karte **Gutschriften** öffnen können. Es basiert auf der
**Gutschrifts-PDF-Vorlage**, die Admins unter *Vorlagen* bearbeiten. Teilnehmer finden ihre
Gutschriften unter **Meine Dokumente** (Typ *Gutschrift*), sobald
das PDF existiert, und werden benachrichtigt. Diese Kopie ist fix: Ein späteres erneutes Rendern
ändert das Zugestellte nicht. Zeigt die Karte **PDF fehlgeschlagen**, klicken Sie daneben auf **PDF
erstellen**.

![Gutschrift auf einer stornierten Rechnung](../screenshots/08g-invoice-credit-note.png)

Sobald eine Gutschrift existiert, können die Zahlungen der Rechnung nicht mehr entfernt und die
Rechnung nicht mehr gelöscht werden. Rechnungen ohne einzuziehenden Betrag (Produzentenauszahlung)
lassen sich so nicht korrigieren. Eine Korrekturgutschrift erscheint auch als negative Zeile in der
Jahresabrechnung des Teilnehmers.

Um die MWST früherer Korrekturen zu prüfen, öffnen Sie die Originalrechnung und ihre Gutschriften.
Vergleichen Sie die MWST dieser Gutschriften mit dem Anteil der ursprünglichen MWST, der ihren
summierten Gutschriftsbeträgen vor Rundung entspricht. Bei einer Abweichung übergeben Sie Ihrer
Buchhaltung Rechnungsnummer, Gutschriftsnummern und MWST-Beträge zur Abstimmung. Die ausgestellten
Gutschriften behalten ihre erfassten Zahlen.

### Gutschrift auf der nächsten Rechnung

Eine Gutschrift wird standardmässig nicht ausgezahlt: **Die nächste Rechnung des Teilnehmers zieht
sie ab.** Bei der Rechnungserstellung verrechnet openZEV offene Gutschriften des Teilnehmers,
älteste zuerst, **nach der MWST**. Positionen, Zwischensumme, MWST und Total bleiben wie berechnet.
Die Rechnung weist die Gutschrift aus («Gutschrift CN-00001 verrechnet») und zeigt einen Betrag **Zu
zahlen**, den QR-Zahlteil, E-Mail und **Zahlung erfassen** verwenden:

| | |
| --- | --- |
| Total | CHF 108.10 |
| Gutschrift CN-00001 verrechnet | CHF -50.00 |
| **Zu zahlen** | **CHF 58.10** |

Ist die Gutschrift grösser als die Rechnung, beträgt der offene Betrag CHF 0.00 (der QR-Zahlteil
entfällt) und der Rest wird auf die nächste Rechnung vorgetragen. Eine vollständig durch Gutschrift
gedeckte Rechnung muss dennoch weiterbewegt werden: Klicken Sie auf **Als bezahlt markieren** (bucht
keine Zahlung).

- **Entwürfe reservieren Gutschriften.** Eine auf einem Entwurf verrechnete Gutschrift ist
  verbraucht, solange der Entwurf existiert. Neugenerieren, Löschen oder Stornieren gibt die
  Gutschrift frei, und der Ersatz nutzt sie erneut.
- **Stornieren gibt Gutschriften frei.** **Rechnung stornieren** gibt die genutzte Gutschrift für
  die nächste Rechnung frei, auch wenn die Rechnung bereits bezahlt ist. Die stornierte Rechnung
  zeigt weiterhin ihren ursprünglichen Stand.
- **Beim Stornieren einer Rechnung mit verrechneter Gutschrift** schreibt openZEV nur die
  eingegangenen Zahlungen abzüglich früherer Teilgutschriften gut. Die verrechnete Gutschrift steht
  wieder zur Verfügung. Wurde die Rechnung **allein durch Gutschrift** beglichen, gibt openZEV
  diese frei, ohne eine neue Gutschrift auszustellen.
- **Teilgutschriften** sind nur bis zur Höhe der eingegangenen Zahlungen abzüglich früherer
  Teilgutschriften möglich. Wurde die Rechnung allein durch Gutschrift beglichen, stornieren Sie
  sie und generieren Sie sie neu.

### Gutschrift rückerstatten

Zahlen Sie den Restbetrag ausserhalb von openZEV aus. Wählen Sie auf der ursprünglichen
Rechnung **Gutschriften → Gutschrift zurückerstatten**. Geben Sie das Auszahlungsdatum
und optional eine Notiz ein und bestätigen Sie. openZEV bucht den gesamten **Restbetrag**
als rückerstattet.

Auf einem Entwurf verrechnete Gutschriften gelten als verbraucht. Sie können sie erst
nach dem Löschen oder Stornieren des Entwurfs rückerstatten. Eine Gutschrift zeigt
ihren Status (**Offen**, **Verbraucht** oder **Rückerstattet**),
ihren Restbetrag und auf welche Rechnungen sie angewendet wurde.

Ein offenes Guthaben verhindert, dass Sie die
[Kontaktdaten eines ehemaligen Teilnehmers entfernen](03-participant-management.md#kontaktdaten-nach-austritt-entfernen),
selbst wenn die letzte Rechnung bezahlt ist.

## Rechnungen löschen

Rechnungen können gelöscht werden, um fehlerhafte oder Testdaten zu bereinigen.

1. Öffnen Sie **Mehr** in der Zeile und klicken Sie auf **Rechnung löschen**.
2. Bestätigen Sie im Löschdialog.

**Sichtbarkeitsregeln für das Löschen:**

- **Entwurfs**-Rechnungen und **Stornierte** Rechnungen, die nie freigegeben wurden — **Mehr →
  Rechnung löschen** steht Verwaltern zur Verfügung.
- **Jeder Status** — Admins können löschen, solange keine Zahlungen oder Gutschriften existieren.

Die Löschung ist endgültig; die Rechnung wird aus der Datenbank entfernt.

## Berichte: Jahresbericht, Jahresabrechnungen und Steuerübersichten

Öffnen Sie **Berichte** (`/reports`) und wählen Sie oben ein Jahr. Standard ist das zuletzt
abgeschlossene Kalenderjahr nach Schweizer Zeit. Ein von Ihnen gewähltes Jahr bleibt ausgewählt.

![Berichte-Seite](../screenshots/23-reports.png)

**Admins, Verwalter und Einsicht-Rollen** sehen zuerst den Jahresbericht des gewählten ZEV:

- **Kennzahlen** — **Eigenverbrauchsquote** des Jahres (Anteil der ZEV-Produktion, der im ZEV
  genutzt wurde), **Autarkiegrad** (Anteil des ZEV-Verbrauchs, der durch eigene Produktion gedeckt
  wurde), Gesamtproduktion und -verbrauch, gesamte Ersparnis der Teilnehmer und gesamter Mehrerlös
  der Produzenten gegenüber dem Einspeisetarif. Hat das Vorjahr Messdaten, erscheinen seine Quoten
  zum Vergleich darunter.
- **Verlauf über das Jahr** — beide Quoten Monat für Monat. Das Vorjahr ist gestrichelt gezeichnet;
  Monate ohne Daten bleiben leer.
- **Nutzen pro Teilnehmer** — Verbrauch jedes Teilnehmers, Anteil aus dem ZEV, Autarkiegrad und
  Ersparnis: wie viel der ZEV-Strom kostete, was dieselben kWh zum durchschnittlichen Netztarif
  ihrer Rechnungen gekostet hätten und die Differenz. Jahresbericht und ZIP enthalten
  freigegebene, nicht stornierte Rechnungen. Die zugestellte Jahresabrechnung berechnet die
  Ersparnis gleich, berücksichtigt aber nur bereits versandte Rechnungen. Deshalb können
  die Beträge abweichen.
- **Lokaler Verkauf vs. Einspeisevergütung** — für Produzenten: was der Verkauf im ZEV einbrachte,
  was dieselben kWh als Netzeinspeisung gebracht hätten und die Differenz (der **Mehrerlös**). Der
  Vergleich berücksichtigt alle anwendbaren Einspeisetarife jedes Intervalls, einschliesslich
  Prozentperioden auf Basis des Netzpreises, vertraglicher Minima und abgerufener Preise. Ein
  negativer Mehrerlös bedeutet, dass der ZEV-Preis unter dem Einspeisetarif lag. Ein **—** bedeutet,
  der Vergleich ist für diese Person nicht verfügbar: Eine der Rechnungen für dieses Jahr wurde
  ausgestellt, bevor openZEV diese Kennzahl speicherte (generieren Sie Entwürfe neu, um sie zu
  ergänzen), oder ein benötigter Tarif, eine Prozentperiode oder ein Preis fehlte. Fehlende Preise
  nur für den Vergleich blockieren die Abrechnung nicht.

Die Quoten nutzen dieselben Definitionen wie die **Energiebilanz**, sodass die Zahlen
übereinstimmen. Ein Jahr ohne Messdaten zeigt stattdessen einen kurzen Hinweis.

Wählen Sie das Download-Symbol neben einer Diagramm- oder Tabellenüberschrift, um diesen Bereich als
CSV zu speichern. **Verlauf über das Jahr** exportiert die monatlichen Energiemengen in kWh für das
gewählte Jahr sowie die monatlichen Eigenverbrauchsquoten und Autarkiegrade für das gewählte Jahr
und das Vorjahr. Monate
ohne Messwerte haben null kWh und leere Quoten. Tabellendownloads enthalten Namen und Teilnehmer-IDs
in der gezeigten Reihenfolge ohne Summen. Fehlende Vergleiche bleiben leer.

Nutzen Sie in Excel **Daten → Aus Text/CSV** mit **UTF-8** und **Komma**. Behalten Sie Namen als
Text. Erwartet Excel Dezimalkommas, deaktivieren Sie die automatische Typerkennung und wählen **Daten
transformieren**. Das CSV nutzt Dezimalpunkte. Für Zahlenspalten nutzen Sie
[**Typ ändern → Mit Gebietsschema**](https://learn.microsoft.com/en-us/power-query/data-types#document-or-project-locale)
mit **Dezimalzahl** und **Englisch (Vereinigte Staaten)**.

Ist ein Messpunkt als **Erzeugung hinter dem Zähler** markiert (siehe
[Messpunkte](04-metering-points.md#erzeugung-hinter-dem-zähler)), stammt der Autarkiegrad des
Teilnehmers aus seinem eigenen System, sofern genug Daten vorliegen. Das CSV kennzeichnet diese
Quelle als `own_system`. Andernfalls zeigt die Tabelle **—** und das CSV lässt die Quote leer.
Verbrauchs- und Produktions-kWh bleiben unberührt. Bei diesen Zählern zählen die ZEV-Kennzahlen nur
den in die Gemeinschaft eingespeisten Überschuss. Die Quoten beschreiben den Energieaustausch am
Anschlusspunkt und schliessen direkt hinter dem Zähler verbrauchten Strom aus.

Unter dem Bericht, unter **Jahresdokumente**:

- **Steuerübersicht** — lädt ein neu erstelltes PDF für das Jahr herunter. Es zeigt
  lokale Verkäufe und Bezüge sowie Netzeinspeisungen auch ohne Tarif in kWh mit
  einem Betrag von CHF 0.00. Diese Mengen allein reichen für eine Zustellung unter
  **Meine Dokumente** nicht aus. Stellen Sie die Übersicht erneut aus, um eine
  korrigierte Fassung zuzustellen.
- **Verrechnete Stromkosten** — lädt die
  [Excel-Arbeitsmappe](#verrechnete-stromkosten-als-excel-exportieren) für ein Jahr oder einen
  eigenen Zeitraum herunter.
- **Jahresabrechnung** — erstellt ein ZIP mit den Jahresabrechnungen aller Teilnehmer des gewählten
  ZEV. Laden Sie es herunter, sobald es bereit ist. Wählen Sie nach einem Neuladen dasselbe Jahr,
  damit openZEV den Stand des ZIP weiter prüft. Links laufen nach 24 Stunden ab. Teilweise Exporte
  enthalten eine Datei `omitted.txt` mit Abrechnungen, die nicht erstellt werden konnten.

Jahresübergreifende Rechnungen und zugehörige Gutschriften zählen in keinem
Jahr zu den Rechnungstotalen. Messwerte bleiben im jeweiligen Kalenderjahr.
Wählen Sie zur Prüfung unter **Verrechnete Stromkosten** einen eigenen
Zeitraum, der die ganze Rechnung umfasst. Neue Standard-PDFs nennen die
ausgeschlossenen Zeiträume. In älteren Dokumenten und eigenen Vorlagen
kann der Hinweis fehlen.

Unter **Jahresabrechnung** (`/me/statement`) finden Sie die zuletzt für Sie ausgestellte
Jahresabrechnung und Steuerübersicht für das gewählte Jahr. Frühere Versionen bleiben
unter **Meine Dokumente** als **Ersetzt** sichtbar.

Ihre Jahresabrechnung umfasst versandte, nicht stornierte Rechnungen, auch wenn sie noch offen sind.
Der Jahresbericht, die Abrechnungen im ZIP-Archiv und die Steuerübersicht berücksichtigen
auch freigegebene Rechnungen, die noch nicht versandt wurden. Die Beträge können daher
abweichen.

Die Steuerübersicht zeigt die Nettoerlöse der Produzenten aus Lokalenergie und Einspeisevergütung.
Sie berücksichtigt alle freigegebenen, nicht stornierten Rechnungen, ob bezahlt oder offen.
Negative Einspeisepreise mindern den Monats- und Jahreserlös. Gilt ein Zuschlag für 100 von
150 eingespeisten kWh, zeigen die Tarifzeilen 150 und 100 kWh. Die Netzeinspeisung bleibt bei
150 kWh. Der Durchschnittspreis je Zeile beruht auf den gerundeten Rechnungsbeträgen.

Die Übersicht übernimmt die gespeicherte Netzeinspeisung. Bei frühen Rechnungen kann diese
auch lokale Verkäufe enthalten. Fehlt die Gesamtmenge beim Import, zählt sie als null,
auch wenn die Tarifzeilen Mengen ausweisen.

Neue Rechnungen weisen lokale Verkäufe und Käufe in der Steuerübersicht auch bei einem Preis von
null oder darunter getrennt aus. Bei einem negativen Preis zahlt der Produzent dem Käufer.

![Jährliche Dokumente der Teilnehmer mit eingebetteter Abrechnung](../screenshots/23b-participant-annual-statement.png)

## Fehlerbehebung

### In der Periodenübersicht erscheinen keine Teilnehmer

**Ursachen:**
- Keine Mitgliedschaftsdaten überlappen die gewählte Periode, und es gibt keine Rechnungen für exakt
  diese Daten.
- Es ist der falsche ZEV ausgewählt (prüfen Sie den Gemeinschaftsnamen über dem Seitentitel).

**Behebung:**
1. Prüfen Sie den Gemeinschaftsnamen über dem Seitentitel (klicken Sie darauf, um einen anderen zu
   wählen).
2. Prüfen Sie, dass Start- und Enddatum des Teilnehmers mindestens einen Tag in der Periode
   umfassen. Siehe [Teilnehmer verwalten](03-participant-management.md).

### Rechnungstotale wirken falsch

1. Prüfen Sie, ob die [Tarifpreise](07-tariff-configuration.md) für die Periode stimmen.
2. Prüfen Sie die Vollständigkeit der [Messdaten](06-metering-analysis.md) — fehlende Messwerte
   führen zu zu tief berechneter Energie.
3. Prüfen Sie die [Abrechnungslogik](08-billing-allocation-explained.md) zur Aufteilung zwischen
   Lokal- und Netzenergie.
4. Korrigieren Sie bei Bedarf die Daten und generieren Sie die Rechnung neu, solange sie ein Entwurf
   ist.

### E-Mail beim Teilnehmer nicht angekommen

Prüfen Sie den [E-Mail-Verlauf](#e-mail-verlauf) und befolgen Sie dann die
[Schritte bei Zustellfehlern](10-email-configuration.md#e-mail-fehlgeschlagen-oder-nicht-erhalten).

## Bewährte Vorgehensweisen

- **Prüfen Sie die Messwertvollständigkeit**, bevor Sie Rechnungen generieren — der Filter **Probleme**
  listet alle Teilnehmer mit fehlenden Daten, und jede Zeile nennt die betroffenen Zähler und die
  Anzahl fehlender Tage.
- **Freigeben nach Prüfung** — öffnen Sie die Rechnungsdetailseite und prüfen Sie das eingebettete
  Rechnungsdokument (Positionen und Totale), bevor Sie freigeben.
- **PDFs vor dem Versand generieren** — zwar nicht zwingend nötig, aber so können Sie das Dokument
  vor dem E-Mail-Versand prüfen.
- **Erst freigeben, wenn endgültig** — sobald eine Rechnung freigegeben ist, kann sie nicht mehr neu
  generiert werden. Korrigieren Sie Daten und Tarife, solange sie ein Entwurf ist.

## Nächste Schritte

- **E-Mail-Versand konfigurieren:** [E-Mail-Konfiguration](10-email-configuration.md)
- **Abrechnungslogik verstehen:**
  [So funktionieren Energieaufteilung und Abrechnung](08-billing-allocation-explained.md)
- **Tarife verwalten:** [Tarifkonfiguration](07-tariff-configuration.md)

Auch wenn Zeitstempel aus älteren CSV-Importen korrigiert werden, markiert openZEV die betroffenen
Rechnungen zur Prüfung. Verschiebt sich ein Messwert über Mitternacht (Schweizer Zeit) in eine
andere Abrechnungsperiode, markiert openZEV die Rechnungen beider Perioden. Der Prüfhinweis nennt
als Grund die Korrektur der CSV-Zeitstempel.

Der Hinweis zur Datenprüfung listet anfangs die neuesten 20 Korrekturen. Öffnen Sie die
Rechnungsdetails und wählen **Alle anzeigen**, um einen längeren offenen Verlauf zu prüfen; **Neueste
20 anzeigen** klappt ihn wieder ein. Die Periodenübersicht behält die vollständige Zahl, liefert
aber nur die neuesten 20 Belegeinträge pro Rechnung.
