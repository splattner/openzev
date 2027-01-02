# ZEV-Einrichtung und Konfiguration

![ZEV-Einstellungen](../screenshots/06-zev-settings.png)

## Was ist ein ZEV?

Ein ZEV oder vZEV ist eine Eigenverbrauchsgemeinschaft gemäss Schweizer Energierecht:
- Mitglieder (Teilnehmer) teilen lokal produzierten Solarstrom
- Die Energie wird fair mithilfe eines zeitstempelgenauen Zuteilungsmodells aufgeteilt
- Die Abrechnung ist transparent und für die Gemeinschaft nachvollziehbar

Sie können mit openZEV einen oder mehrere ZEVs betreiben. Jeder ZEV hat eigene Teilnehmer,
Messpunkte, Tarife und Abrechnungsintervalle.

Es gibt zwei Typen:
- **ZEV** — Zusammenschluss zum Eigenverbrauch: Die Mitglieder befinden sich hinter einem
  gemeinsamen Netzanschluss
- **vZEV** — virtueller Zusammenschluss zum Eigenverbrauch: Die Mitglieder behalten ihre eigenen
  Netzanschlüsse und werden über die Zähler des Netzbetreibers zusammengefasst

## Einen ZEV erstellen

Es gibt zwei Möglichkeiten, einen ZEV zu erstellen:

### Option A: Selbstregistrierung

Neue Personen können sich selbst registrieren und ihren ZEV ohne Beteiligung eines Admins anlegen.

**Schritt 1: Auf der Anmeldeseite registrieren**

1. Wählen Sie auf der Anmeldeseite **Konto erstellen**.
2. Geben Sie Ihre **E-Mail-Adresse** ein. Sie dient als Anmeldename.
3. Wählen Sie **Bestätigungslink anfordern**.

Der Dialog zeigt bei jeder angenommenen Anfrage dieselbe Bestätigung.
Die E-Mail kann einige Minuten später eintreffen. Eine offene Registrierung
kann einen neuen Bestätigungslink erhalten. openZEV sendet normalerweise höchstens einen Link pro
Adresse alle 15 Minuten. Bestehende Konten erhalten keine Registrierungs-E-Mail.

**Konto erstellen** erscheint nur, solange die Selbstregistrierung aktiviert ist (ein Admin kann sie
unter **Plattform → Einstellungen → Funktionen** ausschalten).

**Schritt 2: E-Mail bestätigen**

1. Öffnen Sie die Bestätigungs-E-Mail. Der Standardbetreff lautet «Verify your openZEV account». Nutzen
   Sie openZEV auf Französisch oder Italienisch, ist er übersetzt. Die Administration kann den Betreff anpassen.
2. Klicken Sie auf den Bestätigungslink (24 Stunden gültig)
3. openZEV führt Sie zu **Passwort festlegen**. Meldet es einen unvollständigen Link, öffnen Sie den
   ursprünglichen Link direkt aus der E-Mail.

Falls Ihr Konto nach der Bestätigung nicht geladen wird, wählen Sie **Erneut versuchen**.
Falls das nicht hilft, wählen Sie **Passwort zurücksetzen** und geben Sie dieselbe E-Mail-Adresse
ein. Melden Sie sich mit dem neuen Passwort an, um den ZEV einzurichten. Sie müssen den
Bestätigungslink nicht erneut öffnen.

**Schritt 3: Passwort festlegen (Schritt 1 von 2)**

1. Geben Sie ein neues Passwort ein.
2. Bestätigen Sie das Passwort
3. Klicken Sie auf **Passwort setzen**.

Falls Sie dazu aufgefordert werden, richten Sie unter **Konto → Sicherheit**
die Zwei-Faktor-Authentifizierung ein. Wählen Sie im Konto **Ihren ZEV einrichten**,
auch wenn Sie bereits an einer anderen Gemeinschaft teilnehmen. Warten Sie
auf Zugang zu einer bestehenden Gemeinschaft, gelangen Sie über
**Kontoeinstellungen** zurück. Sie müssen den E-Mail-Link nicht nochmals öffnen.

**Schritt 4: ZEV erstellen (Schritt 2 von 2)**

1. Füllen Sie die Angaben zum ZEV aus:
   - **ZEV-Name** — Bezeichnung der Gemeinschaft (Pflichtfeld)
   - **Startdatum** — Wann der ZEV den Betrieb aufnimmt (Standard: heute)
   - **ZEV-Typ** — `ZEV` oder `vZEV`
   - **Abrechnungsintervall** — Monatlich, quartalsweise, halbjährlich oder jährlich
   - **Postleitzahl** — Postleitzahl des Netzanschlusses (optional); schlägt den Netzbetreiber unten
     aus dem offiziellen ElCom-Register vor
   - **Netzbetreiber** — Name Ihres VNB (optional)
   - **Bankname** — Bank des Zahlungskontos (optional)
   - **Bank-IBAN** — Konto, auf das Teilnehmer einzahlen (optional; erforderlich für
     QR-Zahlungsdaten)
   - **Adresse des Zahlungsempfängers** — steht als Gläubigeradresse auf der QR-Rechnung.
2. Klicken Sie auf **ZEV erstellen & fertigstellen**
3. Sie werden als Rechnungssteller und Verwaltung Ihres neuen ZEV auf das Dashboard weitergeleitet

> **Hinweis:** Wenn Sie sich selbst registrieren, können Sie einen eigenen ZEV einrichten
> und verwalten. Auf diesem Weg können Sie nur einen ZEV erstellen. Weitere ZEVs kann ein Admin
> für Sie erstellen. Eine andere Verwaltung kann Ihnen auch Zugriff auf bestehende ZEVs geben.
>
> Die IBAN gehört zum Konto, auf dem die Zahlungen der Teilnehmer eingehen. Wenn Sie eine eingeben,
> hinterlegen Sie auch die Adresse des Zahlungsempfängers, damit QR-Rechnungen erstellt werden
> können. Lassen Sie sie weg, haben Rechnungen keine Zahlungsangaben, bis Sie sie in den
> ZEV-Einstellungen unter **Abrechnung & Zahlung** nachtragen.

### Option B: Vom Admin erstellter ZEV (mit Assistent für verantwortliche Person)

Admins können einen ZEV zusammen mit einem neuen Konto für die verantwortliche Person in einem
einzigen Assistenten erstellen. Details finden Sie unter
[Plattform → Übersicht → ZEVs](14-admin-console.md#zev-verwaltung).

## ZEV-Einstellungen

**Verwalter** konfigurieren ihre Gemeinschaft in den **ZEV-Einstellungen** (Seitenleiste **Konfiguration
→ Einstellungen**, `/zev-settings`). Die Einstellungen sind in Tabs gegliedert:

- **Allgemein** — Name, Startdatum, ZEV-Typ, Netzanschluss
- **Personen & Zugang** — wer Rechnungen ausstellt, wer den ZEV gegenüber dem Netzbetreiber
  vertritt, die Grundeigentümer, wer den ZEV verwalten oder einsehen darf, sowie weitere Kontakte
  (siehe [Tab «Personen & Zugang»](#tab-personen--zugang))
- **Abrechnung & Zahlung** — Abrechnungsintervall, Rechnungssprache, Zahlungsziel,
  Rechnungsdarstellung, Teilnehmer-QR-Code, Rechnungspräfix, Bankdaten, MWST
- **Dokumente & E-Mails** — Rechnungs-E-Mail-Vorlage, Notizen, Vertragshinweise
- **Energiedaten** — bei aktivierter Funktion die [Energiedatenquellen verwalten](20-energy-data.md).
- **Audit-Log** — die Audit-Ereignisse dieses ZEV (siehe
  [Audit-Logs](14-admin-console.md#audit-logs))
- **Export / Transfer** — Exportarchiv des gesamten ZEV (siehe
  [ZEV-Export und -Import](17-zev-transfer.md))

Eine gemeinsame Speicherleiste gilt für die Tabs Allgemein, Abrechnung & Zahlung sowie Dokumente &
E-Mails. Ein Punkt auf einem Tab markiert nicht gespeicherte Änderungen, und die Leiste nennt die
betroffenen Tabs. Beim Tab-Wechsel bleiben Ihre Änderungen erhalten; **Speichern** prüft alle
Einstellungen und öffnet das erste ungültige Feld. Beim Wechsel der Gemeinschaft oder Verlassen der
Einstellungen wird bei ungespeicherten Änderungen um Bestätigung gebeten. Die Tabs Personen & Zugang
sowie Energiedaten speichern jede Aktion sofort. Mit reinen Leserechten werden die Felder als
schreibgeschützte Werte angezeigt.

### Tab «Allgemein»

Name, Startdatum und ZEV-Typ stehen zuerst in einer Zeile, ohne eigene Überschrift (der Tab heisst
bereits Allgemein). Das Startdatum ist ein Pflichtfeld und besitzt daher keine Löschen-Schaltfläche.

| Einstellung | Zweck | Erforderlich |
| --- | --- | --- |
| **Name** | Bezeichnung der Gemeinschaft | Ja |
| **Startdatum** | Wann der ZEV den Betrieb aufnimmt | Ja |
| **ZEV-Typ** | `ZEV` oder `vZEV` | Ja |

#### Netzanschluss

Unter **Netzanschluss** steht die Erklärung zu jedem Feld direkt darunter.

| Einstellung | Zweck | Erforderlich |
| --- | --- | --- |
| **Postleitzahl** | Die Postleitzahl des Netzanschlusses hilft, einen Netzbetreiber und eine Tarif-URL vorzuschlagen. Sie hilft auch beim [Vergleich importierter Tarife mit ElCom](07-tariff-configuration.md#ihre-auswahl-mit-elcom-vergleichen) | Nein |
| **Netzbetreiber** | Name des VNB (Verteilnetzbetreiber) | Nein |
| **URL der Tarifdatei** | Wo dieser Betreiber seine maschinenlesbaren Tarife veröffentlicht (Art. 7b StromVV). Wird vom [Tarifimport](07-tariff-configuration.md#tarife-vom-netzbetreiber-importieren) genutzt; der Hilfetext des Felds endet mit einem Link dorthin (für Nur-Lese-Rollen ausgeblendet) | Nein |
| **Netzanschlusspunkt** | Verknüpfungspunkt / EAN-Kennung | Nein |

> **Tipp:** Geben Sie eine **Postleitzahl** ein, und openZEV schlägt den zuständigen Netzbetreiber
> aus dem offiziellen ElCom-Register vor. Klicken Sie auf den Vorschlag, um **Netzbetreiber**
> auszufüllen. Wenn dieser Betreiber eine registrierte URL der Tarifdatei besitzt, bietet ein
> zweiter Vorschlag an, auch **URL der Tarifdatei** auszufüllen — jedoch erst, nachdem **Diese URL
> testen** bestätigt hat, dass die Adresse tatsächlich ein Tarifdokument ausliefert. Betreiber
> verschieben die Datei manchmal, ohne den ElCom-Eintrag zu aktualisieren; daher wird ein
> ungeprüfter Vorschlag nie automatisch gespeichert und eine bereits eingetragene Adresse nie
> überschrieben.

### Tab «Personen & Zugang»

**Personen & Zugang** zeigt auf einer Seite, mit wem die Gemeinschaft zu tun hat und was jede Person
in openZEV tun darf — in derselben Zeile: ob sie die Gemeinschaft verwaltet, nur lesen darf oder
keinen Zugang hat, samt den Schaltflächen zum Ändern. Schauen Sie unter **Rollen**, **Teams** und **Weitere
Personen**. Personen mit Einsichtsrecht können den Tab lesen. Nur Verwalter und Plattform-Admins
können hier Team-Mitgliederlisten einsehen oder Zugriffe ändern.

![Tab «Personen & Zugang»](../screenshots/06d-zev-people.png)

#### Rollen

Jede Rolle besitzt ein Startdatum (und nach ihrem Ende ein Enddatum), damit Dokumente immer genau
jene Partei nennen, die an diesem Stichtag zuständig war:

| Rolle | Aufgabe | Massgebliches Datum |
|---|---|---|
| **Rechnungssteller** | Rechnungen, Verträge und Jahresabrechnungen stammen von dieser Partei: Ihr Name und ihre Adresse stehen im Dokumentkopf, und sie ist Zahlungsempfänger auf der QR-Rechnung. Ihr Login verwaltet die Gemeinschaft | Rechnung: letzter Tag der Periode. Vertrag: Ausstellungsdatum. Jahresabrechnung: 31. Dezember |
| **Vertretung gegenüber dem Netzbetreiber** | Handelt für die Gemeinschaft gegenüber dem Netzbetreiber (VNB). Ihr Login verwaltet die Gemeinschaft | — |
| **Grundeigentümer** | Eigentümer der Grundstücke oder Gebäude in der Gemeinschaft — mehrere, wenn sie sich über mehrere Grundstücke erstreckt, wie bei einem vZEV üblich. Jeder Grundeigentümer kann mit dem [Gebäude](04-metering-points.md#gebäude) verknüpft werden, das ihm gehört | — |

- **Rechnungssteller ändern** und **Vertretung wechseln** (**Rechnungssteller festlegen** / **Vertretung
  festlegen**, solange niemand die Rolle innehat) öffnen ein Formular zur Auswahl einer Partei und
  eines Datums. Die bisherige Partei endet am Vortag. Rechnungen früherer Perioden nennen weiterhin
  den früheren Rechnungssteller, und eine bereits freigegebene Rechnung ändert sich nie.
- **Rechnungssteller und Vertretung verwalten die Gemeinschaft.** Solange eine Partei eine dieser
  Rollen innehat, besitzt ihr Login — das eigene oder jenes ihres Teilnehmer-Eintrags —
  Verwaltungszugriff, angezeigt in ihrer Zeile (siehe [Zugang je Zeile](#zugang-je-zeile)), und
  verliert ihn mit dem Ende der Rolle. Vor dem Wirksamwerden nennt eine Bestätigung das Login, das
  Zugriff erhält, oder weist darauf hin, dass niemand Zugriff erhält, weil die Partei kein Login
  hat. Eine Änderung, die die Gemeinschaft ohne Verwaltung zurückliesse, wird verweigert: Geben Sie
  zuerst jemand anderem Verwaltungszugriff. Ein Teilnehmer ohne Passwort benötigt vor der
  Rollenzuweisung eine Zugangseinladung; siehe
  [Teilnehmer-Konto](11-roles-and-permissions.md#einem-teilnehmer-ein-konto-geben).
- **Grundeigentümer erhalten keinen Zugriff** durch ihre Rolle: Ein Grundeigentümer sieht keine
  Daten anderer Teilnehmer.
- Ohne Rechnungssteller tragen Dokumente nur den Namen der Gemeinschaft. Die Seite weist darauf hin,
  bis einer festgelegt ist.
- **Grundeigentümer hinzufügen** fügt eine Partei ab einem Datum hinzu, optional mit dem zugehörigen
  Gebäude; **Gebäude festlegen** / **Gebäude ändern** in der Zeile eines Grundeigentümers verknüpft
  es oder ändert die Verknüpfung (Gebäude im Dialog wählen, dann **Speichern**), und **Beenden**
  fragt nach dem letzten Tag und einer Bestätigung. **Beenden** erscheint als Schaltfläche oder
  unter **⋯**, wenn die Zeile auch Zugriffsaktionen hat. Eine Partei mit zwei Gebäuden hat zwei
  Grundeigentümer-Zeilen. Das Beenden einer Rolle vor ihrem Startdatum entfernt sie.
- Die Person, für die der ZEV bei der Selbstregistrierung oder über den Admin-Assistenten
  erstellt wird, ist ab dem Startdatum Rechnungssteller und Grundeigentümer. Über die Rolle des
  Rechnungsstellers verwaltet sie den ZEV. Liegt das Startdatum in der Zukunft, erhält sie bis
  dahin Verwaltungszugriff, um den ZEV vorab einzurichten.

#### Zugang je Zeile

Jede Person im Tab zeigt ihren Zugriff auf openZEV in der eigenen Zeile:

- **Rechnungssteller und Vertretung** — das Login, das verwaltet, solange die Rolle besteht; dieser
  Zugriff ändert sich mit der Rolle. Bei einem Inhaber ohne Login wird dies vermerkt, und **Einladen**
  sendet eine Einladung zur Einrichtung (als Verwaltung).
- **Grundeigentümer und weitere Personen** — **Verwaltet in openZEV** (über eine Rolle), **Verwaltung**
  oder **Nur lesen** mit Login, oder **Kein Zugang zu openZEV**. Ohne Zugriff klicken Sie auf **Zugang
  erteilen** (oder **Einladen**, falls noch kein Login existiert — die Einladung geht an die
  hinterlegte E-Mail-Adresse): Ein Dialog öffnet sich mit der vorausgewählten Person und fragt nach
  der Stufe (**Verwaltung** oder **Nur lesen**) sowie optional einem Enddatum. Bei bestehendem
  Zugriff bietet das Menü **⋯** in der Zeile **Zur Verwaltung machen** / **Auf «Nur lesen» setzen**
  (Herabstufen erfordert eine Bestätigung), **Einladung erneut senden** für noch nicht angenommene
  Einladungen sowie **Zugang entziehen** nach Bestätigung.

Eine Änderung der Stufe behält geplante Start- und Enddaten bei. Um einen künftigen Start
vorzuziehen, wählen Sie **Heute starten** im Menü **⋯** und bestätigen.

**Einladung offen** markiert ein noch nicht eingerichtetes Login. Ein ZEV behält mindestens eine
Verwaltung — per Zugriff oder über eine Rolle —, ausser ein Admin deaktiviert dieses Konto. Das
Entfernen oder Herabstufen der letzten Verwaltung wird verweigert, ebenso alles andere, was die
letzte Verwaltung entfernen würde: Beenden oder Übergeben der Rechnungssteller-Rolle, Aufheben der
Verknüpfung zwischen dem Benutzerkonto und dem Teilnehmereintrag des Rechnungsstellers, Löschen
dieses Teilnehmereintrags oder Löschen des Benutzerkontos. Geben Sie zuerst
jemand anderem Verwaltungszugriff. Bevor Sie Ihren eigenen Verwaltungszugriff entfernen, stellen Sie
sicher, dass sich eine andere Verwaltung anmelden kann. Falls Sie diese eingeladen haben, warten
Sie, bis sie annimmt. Jede Änderung wird im Audit-Log des ZEV protokolliert.

#### Teamzugang

1. Öffnen Sie den [Team-Link](11-roles-and-permissions.md#teams) und prüfen Sie die ausgewählte
   Gemeinschaft. Oder wählen Sie unter **Weitere Personen** die Aktion **Zugang erteilen → Team**
   und wählen das Team oder fügen den Link ein.
2. Wählen Sie **Nur lesen** oder **Verwaltung** und eine Dauer. Für eine Liegenschaftsverwaltung
   wählen Sie **Gemäss Organisationsrolle** und wählen die Organisation aus. Mitglieder verwalten
   die Gemeinschaft dann immer, wenn diese Organisation Rechnungssteller oder Vertretung ist,
   einschliesslich künftiger Amtszeiten.
3. Wählen Sie **Angebot senden**. Bitten Sie den Team-Admin, das Angebot unter **Konto → Teams** bis
   zum angezeigten Datum anzunehmen. Es wird keine E-Mail versandt. Solange es offen ist, können Sie **Angebot
   zurückziehen**.

Mit der Annahme gilt das Angebot für **alle aktuellen und künftigen Mitglieder**. Klappen Sie die
Mitgliederzahl aus, um zu sehen, wer Zugriff hat. Vertrauen Sie darauf, dass die Team-Admins
entscheiden, wer die persönlichen Daten der Bewohner sehen darf.

Eine Änderung der Stufe einer Freigabe behält die geplanten Daten bei. Eine Höherstufung oder ein
früherer Team-Start erfordert eine erneute Annahme. **Auf «Nur lesen» setzen** und **Zugang
entziehen** wirken sofort. **Team trennen** beendet nur die Organisationsverknüpfung und behält die
Rollen der Organisation bei. Überschneiden sich mehrere Quellen, entfernt **Teamzugang beenden** sie
gemeinsam. Persönliche Freigaben und Zugriffe über andere Teams bleiben erhalten.

#### Weitere Personen

**Weitere Personen** listet Kontakte auf, die keine Teilnehmer sind — etwa eine
Liegenschaftsverwaltung, die die Gemeinschaft vertritt —, sowie alle anderen mit Zugriff: einen
Teilnehmer mit Nur-Lese-Zugriff oder ein per E-Mail hinzugefügtes Login (z. B. Buchhaltung). **Kontakt
hinzufügen** legt einen Kontakt an (eine Person oder eine Organisation mit Kontaktperson); der Stift
in der Zeile bearbeitet ihn, und ein Kontakt ohne Rolle und ohne Zugriff kann über das
Papierkorb-Symbol **Löschen** in der Zeile entfernt werden. In der Parteienauswahl einer Rolle legt **Neuer
Kontakt…** direkt einen neuen an.

**Zugang erteilen** im Kopf öffnet denselben Dialog. Um jemanden hinzuzufügen, wählen Sie eine **Partei
der Gemeinschaft** oder geben eine **E-Mail-Adresse** ein, wählen **Verwaltung** oder **Nur lesen**
und optional einen letzten Tag. Wer bereits ein openZEV-Login besitzt, erhält sofort Zugriff und
eine E-Mail-Mitteilung; alle anderen erhalten eine Einladungs-E-Mail zur Kontoeinrichtung — eine
Partei an ihre eigene E-Mail-Adresse, woraufhin das neue Login zu dieser Partei gehört.

### Tab «Abrechnung & Zahlung»

![Einstellungen zu Abrechnung und Zahlung](../screenshots/06b-zev-billing-settings.png)

Der Tab besitzt drei Abschnitte.

#### Rechnungen

| Einstellung | Zweck | Erforderlich |
| --- | --- | --- |
| **Abrechnungsintervall** | Häufigkeit der Rechnungsstellung (siehe unten) | Ja |
| **Rechnungssprache** | Sprache für generierte PDFs (de/fr/it/en) | Ja |
| **Zahlungsziel (Tage)** | Tage ab Rechnungsdatum bis zur Fälligkeit (Standard 30, 1–365). Das Rechnungsdatum ist der Tag, an dem Sie die Rechnung freigeben. | Ja |
| **Rechnungsnummern-Präfix** | Präfix für Rechnungsnummern (Standard: `INV`); 1–10 Grossbuchstaben, Ziffern oder Bindestriche | Nein |
| **Gutschriftsnummern-Präfix** | Präfix für Gutschriftsnummern | Nein |
| **Tarifperioden auf der Rechnung einzeln ausweisen** | Jede Preisstufe eines mehrstufigen Tarifs als eigene Zeile anzeigen (siehe [unten](#tarifperioden-auf-der-rechnung)) | Nein |
| **QR-Code für Teilnehmer auf der Rechnung** | Einen QR-Code aufdrucken, der die Rechnung online öffnet (siehe [unten](#teilnehmer-zugang-über-die-rechnung)) | Nein |

#### Zahlungsempfänger

| Einstellung | Zweck | Erforderlich |
| --- | --- | --- |
| **Bankname** | Interne Referenz für das Zahlungskonto (wird nie gedruckt) | Nein |
| **Bank-IBAN** | Konto, auf das Teilnehmer einzahlen; ohne sie enthalten Rechnungen keine Zahlungsdaten und keinen QR-Zahlteil. Eine ungültige IBAN wird neben dem Feld markiert und verhindert das Speichern | Nein |

Bei einer gewöhnlichen Schweizer oder Liechtensteiner IBAN druckt **Zahlungsreferenz für neue
Rechnungen erstellen** eine RF-Referenz auf den QR-Zahlteil, um den Zahlungsabgleich zu erleichtern.
Die Einstellung ist bei neuen ZEVs standardmässig aktiv. Bestehende ZEVs behalten ihre Einstellung.

Eine QR-IBAN verwendet immer eine QR-Referenz (QRR). Falls Ihnen Ihre Bank ein sechsstelliges Präfix
gibt, erfassen Sie es samt führender Nullen.

Nach einer Änderung des Rechnungsstellers oder Bankkontos prüfen Sie unter **Übersicht**, ob
Entwürfe vor der Freigabe neu generiert werden müssen.

Eine strukturierte Referenz erfordert beide Adressen vor der Freigabe. Bearbeiten Sie die Adresse
des Rechnungsstellers unter **Personen & Zugang** und jene des Empfängers im Teilnehmer-Datensatz.

#### MWST und Rundung

| Einstellung | Zweck | Erforderlich |
| --- | --- | --- |
| **MWST-Behandlung** | Wie die MWST bei der Abrechnung der Teilnehmer angewendet wird (siehe [unten](#mwst-konfiguration)) | Nein |
| **MWST-Nummer** | Schweizer UID — wird nur angezeigt, wenn die MWST-Behandlung *MWST-pflichtig* ist | Bei Pflicht |
| **Rundung der Beträge** | Beträge für Teilnehmer auf 5 Rappen runden (siehe [unten](#rundung-auf-5-rappen)) | Nein |

#### Dokumentnummerierung

Rechnungs- und Teilnahmevertragsnummern werden automatisch vergeben. Ihre Zähler lassen sich weder
über die Einstellungen noch über die Standard-API zurücksetzen.

### Tab «Dokumente & E-Mails»

Drei Abschnitte:

- **Rechnungs-E-Mail** — Betreff und Text der E-Mail, die jede Rechnung begleitet (siehe
  [E-Mail-Vorlagen](#e-mail-vorlagen) unten). Bis Sie sie anpassen, wird der mitgelieferte Text in
  der Rechnungssprache der Gemeinschaft verwendet.
- **Vertrags-PDF** — Freitextfelder, die im Teilnahmevertrag der Teilnehmer erscheinen:

  | Einstellung | Zweck |
  | --- | --- |
  | **Hinweise zum lokalen Tarif** | Freitextbedingungen für den Lokaltarif |
  | **Zusätzliche Vertragshinweise** | Zusatztext für den Teilnahmevertrag |

- **Notizen** — Ihre eigenen Notizen zur Gemeinschaft. Sie erscheinen auf keinem Dokument.

### Abrechnungsintervall

Wählen Sie, wie oft Rechnungen erstellt werden:

- **Monatlich** — Eine Rechnung pro Monat
- **Quartalsweise** — Eine Rechnung pro 3 Monate
- **Halbjährlich** — Eine Rechnung alle 6 Monate
- **Jährlich** — Eine Rechnung pro Jahr

> **Tipp:** Monatlich ist für Gemeinschaften am gebräuchlichsten; jährlich eignet sich für kleinere
> Gemeinschaften oder Genossenschaften mit Jahresabrechnung.

### MWST-Konfiguration

**MWST-Behandlung** hat drei Optionen:

- **Nicht MWST-pflichtig** (Standard) — Tarifpreise werden exakt so abgerechnet, wie Sie sie
  eingegeben haben. Es erscheint keine MWST-Zeile. Verwenden Sie dies, wenn die eingegebenen Preise
  bereits die Endbeträge für die Teilnehmer sind.

- **MWST-pflichtig** — geben Sie Ihre **MWST-Nummer** (UID-Format) ein und bitten Sie einen Admin,
  die MWST-Sätze zu konfigurieren
  ([Plattform → Einstellungen → MWST](14-admin-console.md#mwst-einstellungen)). openZEV wendet den
  gültigen Satz auf die Leistungen des ZEV an den Teilnehmer an. Siehe die
  [Abrechnungsbeispiele](08-billing-allocation-explained.md#rundung-und-mwst).

- **Nicht pflichtig – MWST in die Preise einrechnen** — für den häufigen Fall eines kleinen ZEV, der *nicht*
  MWST-pflichtig ist, dessen Netzbetreiber ihm aber **mit MWST abrechnet, die er nicht als Vorsteuer
  abziehen kann**. Erfassen Sie die Tarifpreise netto, genau wie sie der Netzbetreiber
  veröffentlicht (das schreibt auch der
  [Tarifimport](07-tariff-configuration.md#tarife-vom-netzbetreiber-importieren)). Bei der
  Rechnungserstellung rechnet openZEV Netzenergie, Netznutzung, Abgaben und Messung mit dem gültigen
  MWST-Satz brutto hoch. Ihre eigenen Lokal-(Solar-)Strom- und Einspeisepreise bleiben unverändert.
  In jeder Tarifkategorie belastet ein negativer Einspeisepreis den Produzenten zum Nettosatz. Es
  erscheint keine MWST-Zeile — ein nicht pflichtiger Rechnungssteller darf keine ausweisen —, aber
  die abgerechneten Beträge sind brutto, sodass Sie die Belastung des Netzbetreibers weitergeben.
  Die eingerechnete MWST wird pro Rechnung für Ihre Buchhaltung festgehalten.

  Damit dies wirkt, muss ein Admin dennoch den MWST-Satz konfigurieren; ohne gültigen Satz werden
  die Preise unverändert abgerechnet.

Ist für eine Rechnungsperiode kein MWST-Satz aktiv, gilt in jedem Modus standardmässig **0 %**.

### Rundung auf 5 Rappen

In der Schweiz gibt es keine Münze unter 5 Rappen. Stellen Sie **Rundung der Beträge** auf *Auf 5
Rappen runden*, werden die zu zahlenden Beträge auf die nächsten CHF 0.05 gerundet:

- das **Rechnungstotal**,
- der **offene Betrag**, nachdem eine Gutschrift mit der Rechnung verrechnet wurde, und
- jede **Gutschrift**.

Eine Nettoauszahlung an einen Produzenten (ein negatives Total) wird genauso gerundet.

Positionen und MWST bleiben exakt wie berechnet. Die Differenz (höchstens CHF 0.02) erscheint als
eigene Zeile **Rundung** auf Rechnung und Gutschrift, sodass nie MWST darauf berechnet wird.
QR-Zahlteil und Zahlungen verwenden den gerundeten Betrag. Die Einstellung ist standardmässig aus,
und eine Änderung betrifft nur künftig erstellte Rechnungen und Gutschriften.

### Tarifperioden auf der Rechnung

Ein Tarif kann mehrere Preisstufen enthalten — Hoch- und Niedertarif, einen Wochenendtarif oder
einen anderen Winterpreis. Standardmässig erscheint ein solcher Tarif auf der Rechnung als **eine
Zeile** mit einem Durchschnittspreis. Dabei wird der Preis jeder Stufe nach dem Verbrauch des
Teilnehmers in dieser Stufe gewichtet.

Dieser Durchschnitt entspricht keinem veröffentlichten Tarif. Er unterscheidet sich auch von Person
zu Person: Wer nachts wäscht, erhält einen tieferen Wert als der Nachbar — beim selben Tarif.
Niemand kann die Rechnung direkt gegen das erhaltene Tarifblatt prüfen.

Aktivieren Sie **Tarifperioden auf der Rechnung einzeln ausweisen**, und jede genutzte Stufe erhält
eine eigene Zeile zu ihrem eigenen Tarif:

```
Netznutzung – HT (Hochtarif)    412.0000 kWh × 0.28400   117.01
Netznutzung – NT (Niedertarif)  638.0000 kWh × 0.19100   121.86
```

Die Stufen heissen genauso wie in Ihren Teilnahmeverträgen, sodass beide Dokumente übereinstimmen.

Die Rechnung kostet in beiden Fällen genau gleich viel — die Summe eines Tarifs wird zuerst
berechnet und dann auf seine Stufenzeilen verteilt, nie umgekehrt. Ein Tarif mit nur einer Stufe
wird nie aufgeteilt.

Fixe Monats- und Jahresgebühren sind nicht betroffen: Sie haben keine Stufen. Ebenso wenig
prozentuale Energietarife, deren Preis sich vom Netztarif ableitet statt von einer eigenen Stufe.

Dies ändert Rechnungen, die **ab jetzt erstellt werden**. Bereits erstellte Rechnungen bleiben
unverändert; generieren Sie sie neu (nur solange sie noch Entwürfe sind), falls Sie die neue
Darstellung wünschen.

### Teilnehmer-Zugang über die Rechnung

Aktivieren Sie **QR-Code für Teilnehmer auf der Rechnung** unter **Einstellungen → Abrechnung &
Zahlung**, um neu erstellten Rechnungen einen zweiten QR-Code hinzuzufügen. Die Einstellung ist
standardmässig aus. Bestehende PDFs bleiben unverändert.

**Bevor Sie echte Links ausgeben**, bitten Sie den Betreiber, einen Test-Rechnungslink
auszuprobieren. Behandeln Sie den vollständigen Link vertraulich. Ältere QR-Codes funktionieren
weiterhin, übermitteln den geheimen Teil aber bei der ersten Seitenanfrage. Bei neuen Codes steht
er hinter dem `#`. Proxys müssen den Header `Authorization` an die API weiterleiten. Lassen Sie
private Links, Header und Anfrageinhalte auch bei Fehlern aus Protokollen und Monitoring weg.
Deaktivieren Sie die Klickverfolgung für diese Links in E-Mails.

Der Zugangscode erscheint im Rechnungs-PDF auf der Seite «Weitere Informationen», getrennt vom
Zahlungs-QR-Code. Reine Gebührenrechnungen ohne Verbrauch und Rechnungen anonymisierter Teilnehmer
haben keinen Zugangscode.

**Jede Person mit einer Kopie des Codes kann diese Rechnung ohne Anmeldung öffnen.** Sie sieht
Betrag, Zahlungsstatus, Positionen, Verbrauch und Diagramme. Über **Rechnung als PDF** kann sie die
Datei herunterladen, falls vorhanden. Beim Öffnen entfernt der Browser den geheimen Teil des Links.
Scannen Sie den Code nach dem Neuladen der Seite erneut. Sie kann die Rechnung nicht ändern und keine anderen Rechnungen öffnen. Der Link hat kein
Ablaufdatum. Das Deaktivieren der Gemeinschaft oder das Ausschalten des Teilnehmer-Rechnungszugangs
blockiert den Link, solange die Einstellung aus ist. Um einen geteilten Code dauerhaft zu sperren,
bevor Sie den Zugang wieder einschalten,
[widerrufen Sie den Link](09-invoice-management.md#zugangslinks-für-teilnehmer).

**Anmeldelink senden** fordert einen Einmal-Link für den Teilnehmer an. openZEV sendet ihn nur an
die hinterlegte Adresse und nur, wenn das Konto Teilnehmer-Links nutzen kann. Die Seite gibt in
beiden Fällen dieselbe Antwort. Ist Zwei-Faktor-Authentifizierung aktiviert, muss diese vor dem
Öffnen des Portals abgeschlossen werden.

### E-Mail-Vorlagen

**Verwalter** können Rechnungs-E-Mail-Vorlagen unter **ZEV-Einstellungen → Dokumente & E-Mails**
anpassen:

![Einstellungen zu Dokumenten und E-Mails](../screenshots/06c-zev-documents-settings.png)

- **Betreffzeile** — Betreff der mit Rechnungen versandten E-Mail
- **E-Mail-Text** — Nachrichtentext mit dem Rechnungs-PDF im Anhang

Beide Felder unterstützen Platzhalter wie `{invoice_number}`, `{zev_name}`, `{participant_name}`,
`{period_start}`, `{period_end}`, `{total_chf}` und `{amount_due_chf}`. Die vollständige Übersicht
finden Sie unter
[E-Mail-Konfiguration → E-Mail-Vorlagen](10-email-configuration.md#e-mail-vorlagen).

Betreff und Text können unabhängig voneinander die Plattformvorlage erben oder Ihren eigenen Text
nutzen. Ihre Badges zeigen die gespeicherte Wahl; **Ungespeicherte Änderungen** markiert eine
vorgemerkte Änderung. **Plattform-Standard verwenden** wirkt erst nach **Speichern**. Details finden
Sie unter [E-Mail-Konfiguration](10-email-configuration.md#e-mail-vorlagen).

Enthält eine Vorlage einen ungültigen Platzhalter, fällt das System automatisch auf den Standard
zurück.

Weitere Details zum E-Mail-Versand finden Sie unter
[E-Mail-Konfiguration](10-email-configuration.md). Systemweite Standardvorlagen für Admins sind
unter [Plattform → Vorlagen → E-Mail-Vorlagen](14-admin-console.md#e-mail-vorlagen) beschrieben.

## Zugriffskontrolle

Der Zugriff auf einen ZEV wird pro Gemeinschaft vergeben:

| Beziehung | Zugriff |
| --- | --- |
| **Admin** | Globaler Zugriff auf alle ZEVs, Konten und Einstellungen |
| **Verwaltung** | Vollständige operative Verwaltung dieses ZEV (wer ihn erstellt hat, verwaltet ihn als Rechnungssteller) |
| **Einsicht (nur lesen)** | Liest Gemeinschaftsdaten und kann Berichte sowie Transferarchive herunterladen. Teilnehmer-Daten-ZIPs erfordern Verwaltungszugriff. |
| **Teilnehmer** | Lesezugriff auf eigene Messdaten und Rechnungen |

Wer einen ZEV verwalten oder einsehen darf, legen Sie im
[Tab «Personen & Zugang»](#tab-personen--zugang) fest.

Admins verwalten Benutzerkonten unter **Plattform → Konten**.

Teilnehmer sehen automatisch nur ihre eigenen Messdaten und Rechnungen (ZEV-bezogener Zugriff).

## Datenhoheit und Datenschutz

- Alle Messdaten sind auf den ZEV beschränkt — Teilnehmer sehen keine Messwerte anderer Teilnehmer
- Rechnungen sind nur für den Empfänger sowie Verwaltung und Einsicht der Gemeinschaft sichtbar
- Admins haben globalen Lesezugriff für Überwachung und Compliance

## Mehrere ZEVs verwalten

Wenn Sie mehrere ZEVs betreiben:

1. **ZEV wählen:** Die ausgewählte Gemeinschaft steht auf jeder Seite über dem Seitentitel; klicken
   Sie auf den Namen (bei mehr als einer Gemeinschaft mit kleinem Pfeil) und wählen Sie eine andere
   aus der Liste. Plattformseiten (`/admin/*`) zeigen dort stattdessen **Plattformverwaltung** —
   wechseln Sie über **Plattform → Übersicht → ZEVs → Verwalten** in einen ZEV
2. **Jeder ZEV ist unabhängig:** Tarife, Teilnehmer und Rechnungen sind voneinander getrennt
3. **Ein Konto, mehrere Gemeinschaften:** Ein Konto kann mehrere ZEVs verwalten oder einsehen und an
   anderen teilnehmen; die Liste hinter dem Gemeinschaftsnamen zeigt jeden mit Ihrer Beziehung dazu

## Nächste Schritte

- **Teilnehmer hinzufügen:** [Teilnehmer verwalten](03-participant-management.md)
- **Messpunkte konfigurieren:** [Messpunkte](04-metering-points.md)
- **Messwerte importieren:** [Messdaten importieren](05-metering-import.md)
- **Tarife einrichten:** [Tarifkonfiguration](07-tariff-configuration.md)
- **E-Mail-Versand einrichten:** [E-Mail-Konfiguration](10-email-configuration.md)
