# Plattformverwaltung

Admins können in der Seitenleiste **Plattform** öffnen. Diese Seiten gelten
gemeinschaftsübergreifend. Um in einer Gemeinschaft weiterzuarbeiten, wählen Sie **Übersicht → ZEVs
→ Verwalten**. openZEV merkt sich Ihre vorherige Auswahl.

![Admin-Dashboard](../screenshots/10-admin-dashboard.png)

- **Übersicht** (`/admin`) — Übersicht · ZEVs · Rechnungen · Dynamische Preise · Audit-Logs ·
  Systemintegrität
- **Konten** (`/admin/accounts`) — Benutzer · Token & Schlüssel
- **Vorlagen** (`/admin/templates`) — PDF · E-Mail
- **Einstellungen** (`/admin/system-settings`) — Regionale Einstellungen · Funktionen · OAuth ·
  Sicherheit · Datenschutz · MWST · Datensicherung

Die bestehenden Adressen `/admin/zevs` und `/admin/invoices` öffnen die passenden Tabs unter
Übersicht. Ältere Routen (`/admin/audit-logs`, `/admin/api-keys`, `/admin/pdf-templates`,
`/admin/email-templates`) leiten zum jeweiligen Hub-Tab weiter.

Allgemeine Rolleninformationen finden Sie unter
[Rollen und Berechtigungen](11-roles-and-permissions.md).

**Übersicht** zeigt Summen über alle Gemeinschaften. Jeder Rechnungsstatus zeigt Anzahl und Anteil
an allen Rechnungen, inklusive stornierter. Die E-Mail-Statistik zählt jeden Versuch einzeln. **Zustellung
unklar** erscheint, wenn mindestens ein Versuch ohne Bestätigung angekommen sein könnte. Öffnen Sie **Rechnungen**
für einzelne Datensätze oder **Systemintegrität** zur Prüfung von E-Mail-Zustellproblemen.

In den Listen für ZEVs, Konten, OAuth-Anbieter und MWST-Sätze steht der Stift für **Bearbeiten** und
der Papierkorb für **Löschen**, wo Löschen angeboten wird. Nutzen Sie **⋯** für weitere Aktionen.

## ZEV-Verwaltung

1. Öffnen Sie **Plattform → Übersicht → ZEVs**
2. Die Liste zeigt alle ZEVs mit Name, Typ, verantwortlicher Person und Status. Ein Badge **IBAN
   fehlt oder ist ungültig** markiert ZEVs ohne gültige IBAN — für sie lassen sich noch keine
   zahlbaren QR-Rechnungen erstellen. Das Badge meldet nur den IBAN-Status, nicht die allgemeine
   Einrichtung oder Periodenbereitschaft.
3. Klicken Sie in einer Zeile auf **Verwalten**, um in den Arbeitsbereich dieses ZEV zu wechseln
   (wählt den ZEV aus und öffnet dessen Dashboard)

### ZEV erstellen (mit Assistent für verantwortliche Person)

Legen Sie einen ZEV an und weisen ein neues oder bestehendes Konto zu seiner Verwaltung zu.

![Admin ZEV-Verwaltung](../screenshots/15-admin-zevs.png)

1. Klicken Sie auf **Neuer ZEV**
2. **Schritt 1** — ZEV-Angaben ausfüllen (Name, Startdatum, Typ, Abrechnungsintervall usw.).
3. **Schritt 2** — Angaben der verantwortlichen Person ausfüllen (Name, Adresse, E-Mail) oder **Bestehendes
   Konto** wählen, um jemanden mit bestehendem Konto verantwortlich zu machen. Wählen Sie ein
   Nicht-Admin-Konto mit eigenständiger Anmeldemethode oder offener Einladung. Der Zahlungsabschnitt
   gehört zu dieser Person, weil ihr Teilnehmer-Eintrag Name und Adresse des Zahlungsempfängers auf
   QR-Rechnungen liefert. Erfassen Sie optional **Bankname** und **Bank-IBAN** des Empfangskontos.
   Ohne IBAN bleiben das Badge **IBAN fehlt oder ist ungültig** und die QR-Warnung auf der Übersicht
   bestehen, bis die Felder unter ZEV-Einstellungen → Abrechnung & Zahlung ergänzt werden.
4. **Schritt 3** — mindestens einen Messpunkt für die verantwortliche Person anlegen
5. **Schritt 4** — prüfen und auf **ZEV erstellen** klicken

openZEV erstellt die Gemeinschaft, einen Teilnehmer-Eintrag für den Rechnungssteller und die
aufgeführten Messpunkte. Das Konto des Rechnungsstellers kann die Gemeinschaft verwalten.

Bei einem **neuen Konto** bestätigen Sie Ihre Identität, bevor Sie die Gemeinschaft erstellen.
Kopieren Sie das am Ende einmalig angezeigte temporäre Passwort und
übergeben es der verantwortlichen Person auf sicherem Weg. Sie hat **24 Stunden** Zeit,
sich anzumelden und ein anderes Passwort zu wählen. Nach Ablauf kann sie einen
[Link zum Zurücksetzen anfordern](12-troubleshooting.md#passwort-vergessen).
Ein **bestehendes
Konto** behält Namen und E-Mail-Adresse und erhält kein temporäres Passwort. Eine offene Einladung
muss weiterhin angenommen werden. Schützt openZEV ein Konto erstmals für Verwaltungszugriff, behält
es eigenständige Anmeldemethoden, entfernt über Teilnehmer-Links eingerichtete Zugangsdaten, beendet
Sitzungen und widerruft API-Schlüssel, [Strompreis-Feed-Tokens](23-price-feed.md) und
Teilnehmer-Anmeldelinks.

Admins können über die API auch einen leeren ZEV (ohne Assistent) anlegen. Niemand verwaltet ihn,
bis ein Admin unter **ZEV-Einstellungen → Personen & Zugang** Zugriff erteilt.

Die ZEV-Liste zeigt den **Rechnungssteller** jeder Gemeinschaft — von wem Rechnungen und Verträge
stammen.

## Dynamische Preisquellen

**Plattform → Übersicht → Dynamische Preise** (`/admin/dynamic-sources`) ist die Betriebskonsole für
dynamische Tarifquellen — die abgerufenen Viertelstunden-Preisreihen aus
[Tarifkonfiguration](07-tariff-configuration.md#dynamische-tarife). Eine Quelle ist **global**: Sie
gehört keinem einzelnen ZEV, und beliebig viele Gemeinschaften auf demselben Betreiberprodukt teilen
sich einen Abruf. Nur hier können Sie alle Quellen gemeinsam einsehen und verwalten.

![Admin dynamische Preisquellen](../screenshots/17b-admin-dynamic-sources.png)

Nutzen Sie **Neue Quelle** in der leeren Liste für die erste Quelle. Sobald eine existiert,
erscheint dieselbe Aktion über der Tabelle. Schlug ein Abruf fehl, erscheint ein Zähler über der
betroffenen Liste. Die Tabelle zeigt jede Quelle mit Protokollversion, abgerechneter
Komponente/Produkt, Abrufstatus, letztem Abruf, Anzahl gespeicherter Punkte und Nutzung. **Plattformweite
Nutzung** zählt jede Tarifversion, die die Quelle verwendet, einschliesslich
Quartalsreferenzpreisen. Jede Gemeinschaft zählt einmal, auch bei mehreren Versionen. Klicken Sie
auf den Spaltenkopf, um nach der Gesamtzahl absteigend zu sortieren.

Aus den Details eines Tarifs öffnet **Quelle in der Plattformverwaltung öffnen** diesen Tab
gefiltert auf diese Quelle. **Alle Quellen anzeigen** kehrt zur vollständigen Liste zurück. Der
Filter überlebt ein Neuladen. Bei fehlender Quelle erscheinen eine Erklärung und dieselbe
Schaltfläche. Nutzungszähler gelten plattformweit.

Der Dialog **Abrufprotokoll anzeigen** verlinkt auf **Aktivitäten der Quelle anzeigen**, was den
Plattform-Audit-Tab mit vorausgefülltem Zieltyp und Ziel-ID öffnet. Diese Filter überleben ein
Neuladen; **Filter zurücksetzen** entfernt sie, ohne anderen Lesezeichen-Kontext zu löschen. Kann
die Aktivität nicht geladen werden, nutzen Sie **Erneut versuchen**. Eine fehlgeschlagene
Aktualisierung hält die zuletzt geladenen Ereignisse mit einer Warnung sichtbar.

Das Menü jeder Zeile bietet:

- **Preise anzeigen** — den abgerufenen Intervallverlauf: Zeitraumdiagramm, Intervalltabelle,
  Min/Max/Durchschnitt-Statistik, Anzahl negativer Preise und allfällige Lücken.
- **Abrufprotokoll anzeigen** — Audit-Ereignisse nur für diese Quelle (Abrufergebnisse,
  Bearbeitungen und destruktive Aktionen).
- **Jetzt abrufen** / **Verfügbare Historie abrufen** — plant eine sofortige Aktualisierung oder
  den Abruf aller noch verfügbaren historischen Preise ein. **Verfügbare Historie abrufen**
  erscheint nur, wenn der Endpunkt Abfragen für Zeiträume unterstützt.
- **Fähigkeiten neu prüfen** — prüft erneut, ob der Endpunkt unter anderem Abfragen für Zeiträume
  unterstützt. URL, Protokollversion und abgerechnete Komponente bleiben unverändert. Nutzen Sie
  diese Aktion, wenn **Verfügbare Historie abrufen** fehlt, weil der Endpunkt beim Anlegen der
  Quelle vorübergehend keine Daten lieferte.
- **Bearbeiten** — ändert den Anzeigenamen der Quelle. Für einen anderen Endpunkt, eine andere
  Protokollversion, eine andere abgerechnete Komponente oder ein anderes Produkt legen Sie eine
  neue Quelle an. So bleiben die Preisreihen getrennt.
- **Abgerufene Preise löschen** — entfernt beispielsweise Preise, die über einen falschen Endpunkt
  oder für das falsche Produkt abgerufen wurden. Die Quelle bleibt unverändert und wird beim
  nächsten geplanten Abruf erneut befüllt.
- **Quelle löschen** — entfernt die Quelle vollständig. Deaktiviert und entsprechend beschriftet,
  solange ein Tarif sie noch nutzt.

Zum Löschen von Preisen oder Quellen geben Sie den Anzeigenamen der Quelle erneut ein.
Eine Begründung ist nicht erforderlich. Während eines Abrufs sind beide Aktionen gesperrt.
Sie können die Preise auch dann nicht löschen, wenn eine nicht stornierte Rechnung auf
einem verknüpften Tarif beruht. Die Preise dienen als Beleg.

<span id="system-settings"></span>

## Einstellungen

Regionale Anzeigeinstellungen, Feature-Flags, OAuth-Anbieter und MWST-Sätze sind unter **Plattform →
Einstellungen** zusammengefasst.

Sicherungen werden unter **Plattform → Einstellungen → Datensicherung** konfiguriert; siehe
[Sicherungen](18-backups.md).

### Regional

Konfigurieren Sie regionale Anzeigeinstellungen unter **Plattform → Einstellungen → Regional**:

![Regionale Einstellungen](../screenshots/12-admin-regional-settings.png)

- **Kurzes Datumsformat** — Kompakte Datumsanzeige (z. B. `DD.MM.YYYY`)
- **Langes Datumsformat** — Ausführliche Datumsanzeige (z. B. `D MMMM YYYY`)
- **Datums-/Zeitformat** — Kombinierte Datums- und Zeitanzeige

> **Hinweis:** Die ältere Route `/admin/settings/regional` leitet hierher weiter.

### Funktionen

Feature-Flags werden unter **Plattform → Einstellungen → Funktionen** verwaltet. Siehe
[Feature-Flags](#feature-flags) unten.

### OAuth

Der Server benötigt `CREDENTIAL_ENCRYPTION_KEYS`, um Client-Secrets zu speichern
und zu verwenden. Stellen Sie einen fehlenden Schlüssel wieder her oder richten
Sie einen neuen Schlüssel ein und ersetzen Sie das Client-Secret.
Siehe [Sicherungen](18-backups.md).
Prüfen Sie die Token-URL vor dem Speichern beim Anbieter. Wenn Sie beim Ändern
dieser URL das Secret-Feld leer lassen, sendet openZEV das bisherige Secret
beim nächsten Austausch an den neuen Endpunkt.

Konfigurieren Sie externe OAuth-Anmeldeanbieter unter **Plattform → Einstellungen → OAuth**:

- **Anbieter-Slug** — Anbieterkennung in URLs (z. B. `github`)
- **Anzeigename** — Auf der Anmeldeseite angezeigter Name
- **Client-ID** und **Client-Secret** — Zugangsdaten des Anbieters. Das Secret wird nach dem Speichern nie
  mehr angezeigt: Beim Erstellen eingeben, beim Bearbeiten leer lassen, um es zu behalten.
- **Autorisierungs-URL**, **Token-URL** und **Userinfo-URL** — Endpunkte des Anbieters
- **Redirect-URL** — Beim Anbieter registrierte Callback-URL (z. B.
  `https://app.example.com/api/v1/auth/oauth/callback/github/`). Die Callback-URL muss
  `/api/v1/auth/oauth/callback/<slug>/` auf dem API-Host verwenden, auf dem die
  Anmeldung begann. Im Produktivbetrieb gilt das Cookie für den ganzen Host.
  Fehlt es beim Callback, scheitert die Anmeldung mit `invalid_state`.
- **Scope** — Leerzeichengetrennte OIDC-Scopes (Standard: `openid email profile`)
- **Aktiv** — Schalter zum Aktivieren oder Deaktivieren des Anbieters

Prüfen Sie **vor dem Upgrade** in der Dokumentation des Anbieters, ob er
PKCE mit `S256` für Anmeldung und Kontoverknüpfung unterstützt. Er muss den
Verifier prüfen, wenn openZEV eine Challenge sendet. Eine erfolgreiche
Anmeldung allein belegt das nicht.

Pausieren Sie OAuth und aktualisieren Sie alle Backend-Instanzen zusammen
mit demselben `SECRET_KEY`. Entfernen Sie `code_verifier` aus Token-URLs in
der **aktualisierten** Konsole. Aktivieren Sie erst dann die PKCE-Pflicht für
diesen Client, falls verfügbar, und geben Sie OAuth wieder frei. Starten Sie
unterbrochene Vorgänge neu. Bei einer Rückkehr zu einer Version ohne PKCE
kann die PKCE-Pflicht die Anmeldung verhindern. Siehe [Helm-Upgrades](https://github.com/splattner/openzev/blob/main/charts/openzev/README.md#oauth-upgrades).

Neue Konten und E-Mail-Codes für das erste Passwort oder den ersten Passkey erfordern
normalerweise `email_verified: true`. Aktivieren Sie **Fehlende E-Mail-Verifizierungsangabe
zulassen** nur, wenn der Anbieter den E-Mail-Besitz prüft, den Claim aber weglässt.
Ein ausdrückliches `false` reicht nie aus. Auch eine bestätigte Adresse verknüpft bestehende
Konten nie automatisch. Benutzer melden sich wie gewohnt an und bestätigen die Verknüpfung
auf ihrer Kontoseite. Ein verlangter zweiter Faktor muss sowohl bei der Anmeldung als auch
beim Verknüpfen vom Anbieter bestätigt werden.

Lokale Passwörter und Passkeys funktionieren auch nach der Sperrung beim Anbieter.
Deaktivieren Sie bei einem Austritt deshalb auch das openZEV-Konto.

Nutzen Sie die endgültigen HTTPS-URLs für Token und Userinfo. openZEV lehnt Weiterleitungen ab,
prüft jede Adresse jedes Endpunkts und verbindet sich direkt mit einer geprüften Adresse. Es prüft
das TLS-Zertifikat gegen den Anbieter-Hostnamen. Der Produktivbetrieb verlangt standardmässig
öffentliche Adressen.

**Bei Upgrades:** Diese Regeln können neue Kontenerstellungen über Anbieter ohne
Verifizierungs-Claim sowie Anmeldungen über private, HTTP- oder weiterleitende Endpunkte stoppen.
Bereits verknüpfte Identitäten umgehen die Provisionierungs-Prüfung, benötigen aber weiterhin
erreichbare, erlaubte Endpunkte. Prüfen Sie vor dem Upgrade die endgültigen HTTPS-URLs und die
Vertrauensoption und stellen Sie sicher, dass ein Admin ein funktionierendes alternatives Login
besitzt. Für einen vertrauenswürdigen privaten Anbieter setzen Compose-Deployments
`OAUTH_ALLOW_PRIVATE_HOSTS=True` in der Release-`.env` (`backend/.env` bei Quellcode-Builds). Helm
nutzt `backend.extraEnv.OAUTH_ALLOW_PRIVATE_HOSTS: "True"`. Die Option gilt für alle Anbieter und
erlaubt im Produktivbetrieb kein HTTP.

Prüfen Sie die [Einstellungen für ausgehende Proxys](01-getting-started.md#ausgehende-proxys) für
Token- und Userinfo-Hosts, auch bei privaten Anbietern.

> **Hinweis:** Die älteren Routen `/admin/features`, `/admin/oauth` und `/admin/settings/vat` leiten
> zum passenden Tab der Einstellungsseite weiter.

### Sicherheit

Legen Sie unter **Plattform → Einstellungen → Sicherheit** fest, ob jedes Konto
Zwei-Faktor-Authentifizierung nutzen muss und welche Übergangsfrist gilt. Siehe
[Rollen und Berechtigungen → Für alle vorschreiben](11-roles-and-permissions.md#für-alle-vorschreiben-administratoren).
Die Übergangsfrist hat keinen Einfluss auf [erweiterte Rechte](11-roles-and-permissions.md#erweiterte-rechte).

Kann die Richtlinie anfangs nicht geladen werden, bleiben die Steuerungen deaktiviert. Wählen Sie **Erneut
versuchen** in der Fehlermeldung, um sie ohne Neuladen der Seite erneut zu laden.

### Datenschutz

Anhang B des Standard-[Teilnahmevertrags](03-participant-management.md#teilnahmevertrag) deckt
Mitgliedschaft, Messung und Abrechnung ab. Nutzen Sie **Plattform → Einstellungen → Datenschutz**,
um zu erklären, wie das Portal Daten für Anmeldung, Sicherheitslogs und allfällige externe Dienste
verarbeitet. Halten Sie beide Hinweise konsistent. Das Bearbeiten des öffentlichen Hinweises lässt
den Vertrag unverändert.

Nennen Sie Verantwortliche, Kontakt, Zweck und Empfänger. Jede Person kann den Hinweis lesen. Lassen
Sie Kontodaten und Zugangsdaten weg.

Läuft Ihre Installation in der Schweiz, können Sie schreiben: «Diese Plattform wird in der Schweiz
betrieben.» Prüfen Sie externe Dienste separat. Übermitteln Sie Personendaten ins Ausland, nennen
Sie die Zielländer und anwendbare Garantien oder Ausnahmen.

Erfassen Sie bis zu 4'000 Zeichen Klartext pro Sprache und klicken auf **Speichern**. Einladungen
nutzen die Sprache des Lesers, Rechnungen die Rechnungssprache. Fehlt eine Übersetzung, versucht
openZEV Englisch, Deutsch, Französisch, dann Italienisch. Sind alle Felder leer, sehen Leser, dass
der Betreiber noch keinen Hinweis veröffentlicht hat. Prüfen Sie jede Übersetzung über **Datenschutzhinweis**
in der Anmelde-Fusszeile oder im Kontomenü.

Unter **Kartenkacheln für Gebäude** geben Sie eine HTTPS-Vorlage wie
`https://tiles.example.org/{z}/{x}/{y}.png` und die Quellenangabe des Anbieters ein. Subdomain
`{s}.` und Suffix `{r}` sind optional. Betrachter sehen die URL; lassen Sie geheime Schlüssel weg.
Der Anbieter sieht IP-Adresse und Kartenausschnitt. Wählen Sie einen Anbieter, der neben
OpenStreetMap eine Klartext-Quellenangabe erlaubt. Eigene Links und Logos werden nicht unterstützt.

Für den Standard wählen Sie **OpenStreetMap verwenden**, um beide Felder zu leeren, dann **Speichern**.
Offene Karten übernehmen Änderungen beim nächsten Aktualisieren der Einstellungen; laden Sie die
Teilnehmer-Seite neu für sofortige Wirkung.

Aktivieren Sie die [Teilnehmer-Karte](03-participant-management.md#karte) unter **Funktionen**. Ist
sie aktiv, sendet die automatische Suche Strasse, Postleitzahl und Ort des Gebäudes unabhängig vom
Kartenanbieter an OpenStreetMap Nominatim. **Aus Adresse ermitteln** sendet dieselben Daten auch bei
ausgeschalteter Karte. Geben Sie Koordinaten manuell ein, um diese Anfrage zu vermeiden. Halten Sie
personenbezogene und vertrauliche Daten aus
[öffentlichen Nominatim-Abfragen](https://operations.osmfoundation.org/policies/nominatim/) fern.

Die **Installationsstatistik** zählt jedes Abrechnungsverhältnis einzeln,
auch wenn mehrere zur selben Partei gehören. Schliessen und öffnen Sie die
Vorschau, um die Zahlen zu aktualisieren. Betreiber mit Shell-Zugriff auf
das Backend erhalten mit `python manage.py preview_installation_statistics`
dieselben JSON-Daten.

### MWST

Konfigurieren Sie MWST-Sätze unter **Plattform → Einstellungen → MWST**. Siehe
[MWST-Einstellungen](#mwst-einstellungen) für Gültigkeitsfenster und Ablauf.

## Audit-Logs

Das Audit-Log ist der übergreifende, nur anfügbare Ereignisstrom privilegierter,
abrechnungsrelevanter und destruktiver Aktionen.

- **Plattform → Übersicht → Audit-Logs** (`/admin/audit`) — Admins sehen **alle** Ereignisse der
  gesamten Plattform.
- **Konfiguration → Einstellungen → Audit-Log** (`/zev-settings/audit`) — Admins, Verwalter und
  Einsicht-Rollen sehen die Ereignisse der gewählten Gemeinschaft. Verwalter und Einsicht-Rollen
  sehen nur Gemeinschaften mit eigenem Zugriff; globale oder fremde Ereignisse sind unsichtbar. Hier
  gibt es keine Gemeinschaftsauswahl (sie folgt der Auswahl über dem Titel). Die Symbolleiste bietet
  Suche, Kategorie, Akteur, Status und Zeitraum. (Die ältere Route `/audit-logs` leitet hierher
  weiter.)

Unter **Plattform → Übersicht → Audit-Logs** können Sie zusätzlich nach **ZEV** filtern. Klappen
Sie unter der Symbolleiste **Technische Filter** auf, um nach **Aktionscode**, **Objekttyp** oder
**Objekt-ID** zu filtern. Die Suche berücksichtigt die Zusammenfassung, den Anzeigenamen des Objekts
und den Aktionscode unabhängig von der Gross- und Kleinschreibung. Sie können bis zu 50 Zeichen
eingeben. Alle Textfilter werden mit der **Eingabetaste** oder beim Verlassen des Felds angewendet.
Ein Gemeinschaftswechsel unter **Konfiguration → Einstellungen → Audit-Log** leert die Suche.
Beim Wechsel über den ZEV-Filter der Plattform bleibt sie erhalten. **Filter zurücksetzen**
verwirft auch noch nicht angewendete Eingaben. Ereignisse sind schreibgeschützt. Bei einer
Ratenbegrenzung warten Sie die angezeigte Zeit ab, bevor Sie es erneut versuchen. Siehe
[Ratenlimits](16-api-keys.md#ratenlimits).

Öffnen Sie die Zusammenfassung eines Ereignisses per Klick, **Eingabetaste** oder **Leertaste**.
Der Detailbereich zeigt Zeit, Status, Kategorie, Aktion, Akteur, Objekt, Request- und Event-IDs,
Grund, Feldänderungen und Metadaten. In breiten Fenstern können Sie daneben eine andere Zeile
auswählen. In schmalen Fenstern ersetzt der Detailbereich das Log, bis Sie ihn mit **×** oder
**Esc** schliessen.

Am schnellsten gelangen Sie direkt vom Konto hierher: **Aktivität anzeigen** in einer Zeile unter **Plattform
→ Konten → Benutzer** öffnet das Audit-Log vorgefiltert auf dieses Konto.

Filtern Sie nach Konto und **Aktionscode** `auth.login`, um abgeschlossene Anmeldungen zu finden.
Die Metadaten zeigen die Anmeldemethode und einen allfälligen zweiten Faktor.
Für E-Mail-Bestätigungen, OAuth-Callbacks und die Nutzung von Links gibt es separate Ereignisse.
Bei älteren Anmeldungen ist unter Umständen nur eines dieser Ereignisse protokolliert.

Um fehlgeschlagene Zustellungen bei E-Mail-Änderungen zu finden, filtern Sie nach **Aktionscode**
`auth.email_change.failed` und dem Status **Fehlgeschlagen**. Die Metadaten nennen `mail_failed`.

Die Bestätigung bei Registrierung und Passwortzurücksetzung sagt nichts über den
Versand aus. Achten Sie in den API-Logs auf `Could not queue account link`. Bei
Cache-Ausfällen meldet die Registrierung `503`, die Passwortzurücksetzung wie gewohnt
`202`. Richten Sie einen Alarm ein, wenn die Wartezeit in der Queue fünf Minuten
erreicht oder `accounts.tasks.deliver_account_link` wiederholt fehlende oder abgelaufene
Anfragen meldet. Halten Sie auch bei Backups und Rechnungsläufen Worker-Kapazität frei.
Bleibt die E-Mail aus, bitten Sie die betroffene Person, es 15 Minuten nach der letzten
Anfrage erneut zu versuchen.

### Gefiltertes Audit-Log herunterladen

Setzen Sie **Von** und **Bis** auf ganze Schweizer Kalendertage einschliesslich beider Randdaten.
Lassen Sie bei Bedarf eine Seite offen. Wenden Sie Ihre Filter an und wählen **JSON herunterladen**.
Die Datei enthält alle passenden Ereignisse, neueste zuerst. Die Gemeinschaftsansicht exportiert nur
die gewählte Gemeinschaft; in der Plattformansicht wählen Sie dazu einen ZEV.

Treffen mehr als **5'000 Ereignisse** zu, verkürzen Sie den Zeitraum oder setzen Filter. Eine
unvollständige Datei wird nicht erstellt. Der Download ist bei ausstehenden Filtern oder ohne
Treffer deaktiviert.

Die Datei enthält Ereignis-, Konto- und Gemeinschafts-IDs, Zeitstempel, Rollen und Codes. Sie lässt
Namen, Objekt-IDs, Freitext, Netzwerkdetails, Änderungen und Metadaten weg. Behandeln Sie die
Kennungen vertraulich. openZEV protokolliert jeden nicht leeren Export bei der Erstellung.

Die API bietet `GET /api/v1/audit/events/` (Liste), `GET /api/v1/audit/events/export/`
(JSON-Download) und `GET /api/v1/audit/events/{id}/` (Detail). Siehe die Zugriffsspezifikation
[2026-05-audit-log-and-operational-traceability.md](../../specs/2026-05-audit-log-and-operational-traceability.md)
für Datenmodell und Schwärzungsregeln.

### Wie lange IP-Adressen aufbewahrt werden

Jedes Ereignis speichert IP-Adresse und Browser (User-Agent) der auslösenden Anfrage. Diese
personenbezogenen Daten werden nicht mehr benötigt, sobald ein Vorfall nicht mehr untersucht werden
kann. Ein täglicher Job entfernt sie daher nach 365 Tagen. Wer wann was an welchem Datensatz getan
hat, bleibt im Ereignis vermerkt. Derselbe Job entfernt nach 730 Tagen die Empfängeradresse aus
den Versandversuchen für Rechnungs-E-Mails. Der Zustellstatus bleibt erhalten. Ebenfalls nach
730 Tagen entfernt er Namen und Mitteilung der zahlenden Person aus
[importierten Bankzahlungen](09-invoice-management.md#zahlungen-von-der-bank-importieren).
Datum, Betrag und Referenz bleiben erhalten. Anmelde-, Bestätigungs- und Einladungslinks löscht
der Job 30 Tage, nachdem sie durch Nutzung, Widerruf oder Ablauf ungültig geworden sind.

Betreiber setzen die Fristen über Umgebungsvariablen; `0` schaltet einen Schritt aus:

| Einstellung | Zweck |
|---|---|
| `PRIVACY_AUDIT_NETWORK_RETENTION_DAYS` | Tage bis IP-Adresse und User-Agent eines Audit-Ereignisses geleert werden. Standard 365. |
| `PRIVACY_EMAIL_LOG_RETENTION_DAYS` | Tage bis Empfänger und Fehlertext eines Rechnungs-E-Mail-Versuchs geleert werden. Standard 730. |
| `PRIVACY_BANK_PAYER_RETENTION_DAYS` | Tage bis Name und Mitteilung der zahlenden Person bei einer importierten Bankzahlung gelöscht werden. Standard 730. |
| `PRIVACY_TOKEN_GRACE_DAYS` | Tage nach Ungültigkeit eines Einmal-Links bis zu dessen Löschung. Standard 30. |
| `PRIVACY_NOTIFICATION_READ_RETENTION_DAYS` | Tage nach Lesen einer Benachrichtigung bis zu deren Löschung. Standard 30. |
| `PRIVACY_NOTIFICATION_UNREAD_RETENTION_DAYS` | Tage nach Eintreffen einer ungelesenen Benachrichtigung bis zu deren Löschung. Standard 180. |

Um vorab zu prüfen, was der tägliche Job entfernen würde, oder ihn ohne Scheduler auszuführen,
nutzen Sie `manage.py openzev_privacy_sweep --dry-run` und `manage.py openzev_privacy_sweep`. Das
Leeren ist endgültig. Eine fehlgeschlagene Rechnungs-E-Mail mit geleertem Empfänger kann nicht
wiederholt werden; versenden Sie die Rechnung stattdessen erneut.

## Systemintegrität

**Plattform → Übersicht → Systemintegrität** (`/admin/health`) zeigt eine schreibgeschützte
Momentaufnahme der Plattforminfrastruktur:

![Systemintegrität](../screenshots/10b-admin-health.png)

- **OAuth und Zugangslinks** — ob die Schlüssel auf dem Server gültig konfiguriert sind. Prüfen Sie die gespeicherten Zugangsdaten mit der [Offline-Prüfung](18-backups.md#oauth-und-wiederverwendbare-links-schützen).
- **Datenbank** — Engine (PostgreSQL/SQLite) und Grösse; `degraded`, falls die Prüfung fehlschlägt
- **Celery** — auf Ping antwortende Worker und wartende Nachrichten in der Standardwarteschlange.
  Null bedeutet leer. Eine fehlende Zahl bedeutet, dass die Tiefe nicht gelesen werden konnte. Bei
  fehlgeschlagenem Ping lautet der Status `unknown`.
- **E-Mail** — konfigurierter Backend-Modus (SMTP, Konsole, In-Memory, benutzerdefiniert)
- **Energiedaten** — ob [eigene Energiedaten](20-energy-data.md) der Teilnehmer aktiv sind, wie
  viele Quellen konfiguriert sind (inkl. getrennter), ob der Verschlüsselungsschlüssel gesetzt ist
  und Quellen ohne Synchronisation seit längerem; `unknown` bedeutet entweder ausgeschaltet oder
  fehlgeschlagene Prüfung (die Karte nennt den Grund).
  Die Prüfung berücksichtigt nur Prognosequellen mit geplanten Aktualisierungen.
  Bei forecast.solar sind standardmässig bis zu vier Stunden zwischen Aktualisierungen normal.

Die Momentaufnahme wird beim Öffnen des Tabs erstellt und nicht automatisch aktualisiert.
Auch wenn eine einzelne Prüfung fehlschlägt, zeigt die Seite die übrigen Ergebnisse an.

### Warnmeldungen bei kritischen Jobs

[Aktivieren Sie die Betreiber-E-Mail](10-email-configuration.md#betreiber-warnmeldungen) für
endgültige Fehler bei Sicherungen, Wiederherstellungen, Abrechnung, E-Mail-Versand, Exporten,
Datenschutzbereinigung, Datenquellen-Updates und SDAT-Empfang. Die
[Job-Abdeckung](https://github.com/splattner/openzev/blob/main/docs/specs/2026-09-observability-logging-and-metrics.md#61-critical-job-alerts)
umfasst fehlgeschlagene Sicherungs-/Export-Dateibereinigungen und fehlerhafte Preis-Feeds.
Auslassungen und Ablehnungen zum Überschreiben abgerechneter Preise bleiben stumm.

Jede E-Mail nennt UTC-Zeit, Jobtyp, Task-ID für die Worker-Logs und eine empfohlene Prüfung. Sie
lässt Argumente, Fehlertexte, Kundendaten und Dateien weg. Prüfen Sie vor erneutem Ausführen der
Abrechnung das [Audit-Log](#audit-logs), gespeicherte Entwürfe, PDFs und den Zustellverlauf — ein
Empfänger könnte die Rechnung bereits erhalten haben.

Worker mit gemeinsamem Cache senden höchstens eine Warnung pro Jobtyp alle 15 Minuten
(24 Stunden bei Tarif- und Energiequellen-Jobs sowie beim SDAT-Abruf). Scheitert das Einreihen
der Warnung, bleibt der Versand für diesen Jobtyp eine Minute gesperrt.
Pro Task-ID und Jobtyp wird innerhalb von 24 Stunden einmal ein Versand versucht.
Cache-Verdrängung kann diese Grenzen zurücksetzen. E-Mails können verspätet eintreffen. Es gibt
keine Wiederholung.

**Kommt keine E-Mail an**, prüfen Sie Empfänger, gemeinsamen Cache, Broker und SMTP. Suchen Sie in
Worker-Logs nach `Could not queue job failure alert` oder `Could not deliver job failure alert`.
Bricht nur ein Unterprozess ab, kann der übergeordnete Worker-Prozess dies noch melden. Stoppt der
gesamte Worker, kann erst die spätere Wiederherstellung liegengebliebener Jobs warnen. Überwachen
Sie diese Dienste unabhängig.

## API-Schlüssel

Automatisierte Integrationen (Importe, Monitoring-Skripte) authentifizieren sich über
benutzerbezogene API-Schlüssel.

- **Konto → Token & Schlüssel** — ein Benutzer verwaltet seine eigenen Schlüssel (mit Name und
  Ablaufdatum erstellen sowie widerrufen). Siehe [API-Schlüssel](16-api-keys.md).
- **Plattform → Konten → Token & Schlüssel** (`/admin/accounts/tokens`) — Admins können Zugangsdaten
  über der Liste nach Benutzer, Typ oder Status filtern und jede **widerrufen**. Ein leerer Bestand
  zeigt keine Zähler oder Filter. Schliesst ein Filter alle Einträge aus, stellt **Filter
  zurücksetzen** die Liste wieder her. Nur die Inhaber erstellen ihre eigenen Zugangsdaten. Ältere
  API-Schlüssel-Routen leiten hierher weiter.

> **Sicherheit:** API-Schlüssel gewähren höchstens die Berechtigungen des zugehörigen Kontos. Behandeln Sie
> sie wie Passwörter und widerrufen Sie ungenutzte oder offengelegte Schlüssel umgehend.

## MWST-Einstellungen

Admins konfigurieren MWST-Sätze unter **Plattform → Einstellungen → MWST**.

![MWST-Einstellungen](../screenshots/13-admin-vat-settings.png)

Wählen Sie **MWST-Satz hinzufügen** oder den Stift einer bestehenden Zeile für den Dialog. Erfassen
Sie Satz, **Gültig ab** und optional **Gültig bis**. Wählen Sie ein Datumsfeld für seinen Kalender.
Lassen Sie **Gültig bis** für einen unbefristeten Satz leer.

Die Tabelle markiert den heutigen Satz mit **Heute gültig**. Sind Sätze konfiguriert, aber keiner
gilt heute, erscheint ein Hinweis über der Tabelle. Rechnungen nutzen den am Periodenenddatum
gültigen Satz.

### So funktioniert die MWST

1. Eine Verwaltung wählt die **MWST-Behandlung** des ZEV in den
   [ZEV-Einstellungen](02-zev-setup.md#mwst-konfiguration) (*MWST-pflichtig* benötigt zudem die **MWST-Nummer**)
2. Ein Admin konfiguriert die gültigen MWST-Sätze unter **Plattform → Einstellungen → MWST**
3. Bei der Rechnungserstellung sucht das System den am Periodenenddatum aktiven Satz heraus

Bei einem *nicht MWST-pflichtigen* ZEV weisen Rechnungen keine separate MWST aus. Gilt am letzten Tag
der Abrechnungsperiode kein Satz, verwendet openZEV in jedem Modus **0 %**.

## Rechnungs-PDF-Vorlagen

Admins verwalten HTML-/CSS-Vorlagen für Rechnungs-PDFs unter **Plattform → Vorlagen → PDF**
(`/admin/templates/pdf`).

![PDF-Vorlagen](../screenshots/14-admin-pdf-templates.png)

- Bearbeiten Sie die Vorlage für die PDF-Erstellung (Tabs für Rechnung, Teilnahmevertrag,
  Jahresabrechnung und Gutschrift)
- Das Panel **Verfügbare Felder** listet unterstützte Felder mit Vorschaubeispielen. In der
  Quellansicht suchen Sie nach Token oder Beschreibung und klicken ein Token an, um es an der
  Cursorposition einzufügen. Shift-Klick belässt den Cursor an Ort und Stelle. Schleifen-Tags fügen
  einen fertigen Block ein.
- **Vorschau** zeigt ein echtes Beispiel-PDF aus derselben Pipeline wie ausgestellte Dokumente; ein
  Quell-Umschalter zeigt den rohen Vorlagen-Code
- **Integrierter Standard** bedeutet keine gespeicherte Plattform-Überschreibung; **Angepasst**
  bedeutet, es existiert eine. **Ungespeicherte Änderungen** kennzeichnet lokale Bearbeitungen
  getrennt.
- **Auf integrierten Standard zurücksetzen** erscheint bei gespeicherter Überschreibung. Nach
  Bestätigung wird sie sofort entfernt und der Editor mit der mitgelieferten Vorlage gefüllt.
  Abbrechen lässt den Editor unverändert.
- Vorlagenänderungen wirken nur auf künftige PDFs. Bereits gespeicherte PDFs bleiben unverändert,
  bis sie **neu generiert** werden — einzeln oder durch Administratoren für eine ganze
  Abrechnungsperiode.

Fügen Sie in einer eigenen Jahresabrechnung `{{ cross_year_warning }}` über
der Rechnungstabelle ein. Die Vorschau zeigt einen Beispielhinweis zu
ausgeschlossenen Perioden. Liegen alle Rechnungen im Jahr, bleibt das Feld leer.

Auf schmalen Bildschirmen stehen PDF- und E-Mail-Editoren über der Feldreferenz. PDF-Vorschauen sind
kürzer, damit die Referenz leichter erreichbar bleibt.

Öffnen Sie die Vorschau bei 100 % Zoom, um das A4-Layout zu prüfen. Die Vorschau lässt den
QR-Zahlteil weg. Um bei Entwürfen mit unvollständigen Zahlungsdaten zu warnen, fügen Sie
`{% if draft_payment_warning %}{{ tr.draft_payment_warning }}{% endif %}` in eigene
Rechnungsvorlagen ein.

Das Standard-Rechnungs-PDF enthält die optionale zweite Adresszeile des Empfängers. Bei eigenen
Vorlagen fügen Sie dies nach der ersten Adresszeile ein oder setzen die Vorlage zurück:

```html
{% if participant.address_line2 %}{{ participant.address_line2 }}<br>{% endif %}
```

Nutzen Sie das vorzeichenbehaftete `producer_credit_chf` für Lokalverkäufe und Einspeisung
ausserhalb der gespeicherten MWST-Basis und `pass_through_chf` für durchlaufende Auslagen. Zeigen
Sie die Zwischensumme der Leistungen, sofern einer der beiden Beträge ungleich null ist. Setzen Sie
die Vorlage zurück oder nutzen Sie folgende Zeilen:

```html
<tr>
  {% if producer_credit_chf or pass_through_chf %}
  <td>{{ tr.supplies_subtotal }}</td><td>CHF {{ invoice.vat_base_chf|floatformat:2 }}</td>
  {% else %}
  <td>{{ tr.subtotal }}</td><td>CHF {{ invoice.subtotal_chf|floatformat:2 }}</td>
  {% endif %}
</tr>
{% if invoice.vat_rate > 0 %}
<tr><td>{{ tr.vat }} ({{ vat_rate_percent|floatformat:1 }}%)</td><td>CHF {{ invoice.vat_chf|floatformat:2 }}</td></tr>
{% endif %}
{% if pass_through_chf %}
<tr><td>{{ tr.pass_through }}</td><td>CHF {{ pass_through_chf|floatformat:2 }}</td></tr>
{% endif %}
{% if producer_credit_chf %}
<tr><td>{{ tr.producer_credit }}</td><td>CHF {{ producer_credit_chf|floatformat:2 }}</td></tr>
{% endif %}
```

## E-Mail-Vorlagen

Admins verwalten systemweite Standard-E-Mail-Vorlagen unter **Plattform → Vorlagen → E-Mail** (`/admin/templates/email`).

> **Hinweis:** Verwalter können E-Mail-Vorlagen auch für ihren eigenen ZEV unter **ZEV-Einstellungen
> → Dokumente & E-Mails** anpassen. Siehe [ZEV-Einrichtung](02-zev-setup.md#e-mail-vorlagen) für
> gemeinschaftsspezifische Anpassungen und [E-Mail-Konfiguration](10-email-configuration.md) für
> SMTP-Einrichtung und Zustellverfolgung.

### Übersicht

openZEV nutzt acht E-Mail-Vorlagen.

| Vorlage | Zweck |
| --- | --- |
| **Rechnungs-E-Mail** | Wird beim Versand von Rechnungen an Teilnehmer gesendet |
| **Einladungs-E-Mail** | Wird gesendet, wenn eine Verwaltung **Einladungslink senden** bei einem Teilnehmer wählt (wiederverwendbarer Link) |
| **Verifizierungs-E-Mail** | Zur E-Mail-Adressbestätigung |
| **Anmeldelink-E-Mail** | Wird gesendet, wenn ein Teilnehmer über den QR-Code seiner Rechnung einen Anmeldelink anfordert (siehe [Teilnehmer-Zugang über die Rechnung](02-zev-setup.md#teilnehmer-zugang-über-die-rechnung)) |
| **Teameinladung** | Lädt ein neues Mitglied zur Kontoeinrichtung ein. Nutzen Sie `{team_name}`, `{link_url}` und `{valid_days}`. |
| **E-Mail Zugangseinladung** | Wird gesendet, wenn jemand ohne Konto Zugriff als Verwaltung oder Einsicht erhält; der 7 Tage gültige Link aktiviert das Konto und fragt nach einem Passwort |
| **E-Mail Zugangsmitteilung** | Wird gesendet, wenn ein bestehendes Konto Zugriff auf eine Gemeinschaft erhält |
| **E-Mail Dokument zugestellt** | Wird gesendet, wenn eine Verwaltung bei der Dokumentenzustellung **Teilnehmer zusätzlich per E-Mail benachrichtigen** anhakt (siehe [Zugestellte Dokumente](09-invoice-management.md#zugestellte-dokumente)); ein Link zu **Meine Dokumente** ohne Datei |

Rechnungs-E-Mails, Anmeldelinks, Zugangs- und Dokumentenmitteilungen verwenden standardmässig
die Rechnungssprache der Gemeinschaft. Teameinladungen verwenden die in openZEV gewählte
Sprache des Absenders. Einladungen zur Teilnahme und Bestätigungsanfragen bei der Registrierung
sind bei französischer oder italienischer Oberfläche in dieser Sprache, sonst auf Englisch.

Ändern Sie bei einer Standardvorlage nur den Betreff, wird auch der englische Text
zum Standard für alle Sprachen. Eigene Vorlagen ersetzen alle Übersetzungen der jeweiligen Nachricht.

Beim Zurücksetzen des Passworts, bei Änderungen der E-Mail-Adresse und für Sicherheitshinweise
gilt die Sprache der Person, die den Vorgang auslöst (Französisch oder Italienisch, sonst Englisch).
Diese Texte sind vorgegeben.

Die **Anmeldelink-E-Mail** ist die einzige Vorlage, deren Empfänger sonst keine Kopie erhält — sie
dient allein dazu, `{link_url}` zu übermitteln. Enthält Ihre Bearbeitung einen nicht existierenden
Platzhalter, sendet openZEV den mitgelieferten Standard, damit der Link garantiert funktioniert.

Administratoren können Betreff und Text jeder Vorlage bearbeiten. Verwalter können Betreff und Text
der Rechnungs-E-Mail unabhängig voneinander für ihre Gemeinschaft überschreiben.

### E-Mail-Vorlagen aufrufen

1. Öffnen Sie **Plattform → Vorlagen → E-Mail**
2. Die Zeile **E-Mail** zeigt acht Tabs — einen pro Vorlagentyp

![Admin E-Mail-Vorlagen](../screenshots/14b-admin-email-templates.png)

### Vorlage bearbeiten

1. Wählen Sie den Tab der gewünschten Vorlage (z. B. **Rechnungs-E-Mail**)
2. Bearbeiten Sie **Betreff** oder **Nachricht**. Im Betreff zählen Platzhalter zu den maximal 500 Zeichen.
3. Klicken Sie auf **Speichern**

Der Texteditor nutzt eine Monospace-Schrift, damit Platzhalter leicht lesbar sind.

### Vorlagenvariablen

Jede Vorlage unterstützt Platzhalter im Format `{variable_name}` in Betreff oder Text — beim Versand
werden sie durch echte Werte ersetzt.

Das Panel **Verfügbare Felder** listet die unterstützten Variablen der gewählten Vorlage mit
übersetzten Beschreibungen, Beispielwerten und Nutzungszähler. Es ist per Tastatur fokussierbar und
scrollbar. Suchen Sie nach Token oder Beschreibung. Klicken Sie ein Token an, um es am Cursor
einzufügen; Shift-Klick behält die Cursorposition.

#### Variablen der Rechnungs-E-Mail

Siehe [E-Mail-Konfiguration → E-Mail-Vorlagen](10-email-configuration.md#e-mail-vorlagen) für die
Platzhalter der Rechnungs-E-Mail.

#### Variablen der Einladungs-E-Mail

| Variable | Beschreibung |
| --- | --- |
| `{participant_name}` | Vollständiger Name des Teilnehmers |
| `{inviter_name}` | Name der Person, die den Teilnehmer hinzugefügt hat |
| `{zev_name}` | Name des ZEV |
| `{link_url}` | Wiederverwendbarer Einladungslink |
| `{expiry_date}` | Formatiertes Ablaufdatum des Einladungslinks |

#### Variablen der Dokumentenzustellungs-E-Mail

| Variable | Beschreibung |
| --- | --- |
| `{participant_name}` | Vollständiger Name des Teilnehmers |
| `{zev_name}` | Name des ZEV |
| `{title}` | Titel des zugestellten Dokuments |
| `{inbox_url}` | Link zu **Meine Dokumente** des Teilnehmers |

#### Variablen der Verifizierungs-E-Mail

| Variable | Beschreibung |
| --- | --- |
| `{verify_url}` | Bestätigungslink-URL |

#### Variablen der Anmeldelink-E-Mail

| Variable | Beschreibung |
| --- | --- |
| `{participant_name}` | Vollständiger Name des Teilnehmers |
| `{zev_name}` | Name des ZEV |
| `{link_url}` | Einmaliger Anmeldelink |
| `{valid_minutes}` | Gültigkeit des Anmeldelinks in Minuten |

Schlägt das Speichern fehl, behält der Editor Ihre Änderungen und zeigt die Validierungsmeldung des
Servers, sofern verfügbar.

### Anpassungsanzeige

Jeder Editor zeigt **Integrierter Standard**, wenn keine Plattform-Überschreibung gespeichert ist,
oder **Angepasst**, wenn eine existiert. **Ungespeicherte Änderungen** markiert lokale
Bearbeitungen; Tippen allein ändert die gespeicherte Quelle nicht.

### Auf Standard zurücksetzen

Besitzt eine Vorlage eine gespeicherte Überschreibung, erscheint **Auf integrierten Standard
zurücksetzen** neben Speichern. Eine Bestätigung nennt die gewählte Vorlage. Bestätigen entfernt die
Plattform-Überschreibung sofort, verwirft aktuelle Bearbeitungen und lädt den aktuellen integrierten
Text. Eigene Rechnungs-E-Mail-Überschreibungen eines ZEV oder bereits versandte Nachrichten bleiben
unberührt.

Nicht angepasste Vorlagen zeigen keine Zurücksetzen-Schaltfläche.

## Rechnungsverwaltung

Admins können alle Rechnungen über alle ZEVs hinweg unter **Plattform → Übersicht → Rechnungen**
(`/admin/invoices`) einsehen und verwalten.

![Admin Rechnungsverwaltung](../screenshots/17-admin-invoices.png)

### Übersicht

Die Admin-Rechnungsseite bietet eine durchsuch- und sortierbare Tabelle **jeder Rechnung im
System**, unabhängig vom zugehörigen ZEV.

| Spalte | Beschreibung |
|---|---|
| **Nummer** | Verlinkte Rechnungsnummer (z. B. `INV-00001`); Details führen zurück in den Plattform-Rechnungstab |
| **ZEV** | Zugehöriger ZEV |
| **Teilnehmer** | Name des Teilnehmers |
| **Periode** | Zeitraum der Abrechnungsperiode |
| **Total (CHF)** | Rechnungstotal; die Spaltenüberschrift nennt die Währung, daher zeigen die Zellen nur den Betrag |
| **Status** | Badge mit `Entwurf`, `Freigegeben`, `Versandt`, `Bezahlt` oder `Storniert` |
| **Aktionen** | Papierkorb-Symbol, wo die Rechnung gelöscht werden kann |

### Suchen und Filtern

- Nutzen Sie das **Suchfeld** über der Tabelle für Nummer, ZEV, Teilnehmer oder Periode.
- Nutzen Sie das **Status**-Dropdown daneben für einen einzelnen Status.
- Klicken Sie auf einen Spaltenkopf, um nach dieser Spalte zu **sortieren**.

### Rechnungen löschen

Admins können eine Rechnung direkt auf dieser Seite löschen, sofern dafür weder Zahlungen erfasst
noch Gutschriften ausgestellt wurden. Andernfalls fehlt die Löschen-Schaltfläche. Korrigieren Sie
die Rechnung in diesem Fall per Gutschrift.

1. Klicken Sie auf das Papierkorb-Symbol in der Spalte **Aktionen**.
2. Prüfen Sie Rechnungsnummer, Gemeinschaft und Teilnehmer vor der Bestätigung.

> **Warnung:** Das Löschen einer Rechnung ist endgültig und kann nicht rückgängig gemacht werden.
> Rechnung und zugehöriges PDF werden entfernt.

## Feature-Flags

Feature-Flags sind Laufzeitschalter, mit denen sich bestimmte Funktionen ohne Codeänderung ein- oder
ausschalten lassen.

Sie können gesteuert werden über:

1. Code-Standards (im Backend-Code definiert)
2. Umgebungsvariablen-Überschreibungen
3. Plattform-Schalter (Einstellungen → Funktionen)

Backend und Frontend lesen denselben Feature-Flag-Status.

### Aktuelle Feature-Flags

| Flag-Name | Standard | Zweck |
| --- | --- | --- |
| `zev_self_registration_enabled` | `true` | Erlaubt Selbstregistrierung (eigenen ZEV gründen) auf der Anmeldeseite |
| `feasibility_calculator_enabled` | `false` | Zeigt den [Wirtschaftlichkeitsrechner](13-feasibility-calculator.md) für die Rollen Admin, Verwaltung und Einsicht |
| `participant_geocoding_enabled` | `false` | Sucht Gebäudeumrisse auf OpenStreetMap für die [Teilnehmer-Karte](03-participant-management.md#karte); sendet Gebäudeadressen an den öffentlichen Nominatim-Dienst |
| `supplementary_energy_data_enabled` | `true` sobald `INTEGRATION_ENCRYPTION_KEYS` gesetzt ist, sonst `false` | Erlaubt Teilnehmern mit PV-Anlage hinter dem Zähler, ihre [eigenen Energiedaten](20-energy-data.md) zu verbinden (Solar Manager, Push oder Datei) — nur für Statistiken, nie für die Abrechnung; Solar-Manager-Quellen rufen die Hersteller-Cloud auf und benötigen `INTEGRATION_ENCRYPTION_KEYS`. Hier ausgeschaltet bleibt es unabhängig vom Schlüssel aus |
| `live_energy_data_enabled` | `false` | Aktiviert Live-Energie, Produktionsprognosen und von der Gemeinschaft verwaltete Quellen. Erfordert `supplementary_energy_data_enabled`. Die Daten haben keinen Einfluss auf die Abrechnung. |
| `analytics_tokens_enabled` | `false` | Schreibgeschützte [Analyse-Tokens](21-analytics-and-grafana.md) geben externen Anwendungen Zugriff auf Messdaten. Admins und Personen mit Verwaltung oder Einsicht können die Daten der ganzen Gemeinschaft freigeben, Teilnehmer ihre eigenen. |
| `price_feed_enabled` | `false` | Erlaubt Mitgliedern jeder aktiven Gemeinschaft, schreibgeschützte [Strompreis-Feed-Tokens](23-price-feed.md) für eine Gemeinschaft auszustellen. Ausschalten blockiert Erstellung und Nutzung. Bestehende Tokens bleiben sichtbar und widerrufbar. |
| `mcp_server_enabled` | `false` | Erlaubt KI-Assistenten, openZEV-Daten über den [MCP-Endpunkt](19-ai-assistants.md) mit dem API-Schlüssel eines Benutzers zu lesen; Antworten werden an den LLM-Anbieter des Assistenten gesendet |

### Statusauflösung

Für jedes Flag bestimmt openZEV den endgültigen Status in dieser Reihenfolge:

1. Umgebungsvariable `FEATURE_<FLAG_NAME_IN_UPPERCASE>`
2. In der Datenbank gespeicherter Wert (über Plattform → Einstellungen → Funktionen gesetzt)
3. Code-Standard (bei `supplementary_energy_data_enabled`: an, wenn `INTEGRATION_ENCRYPTION_KEYS`
   gesetzt ist, bis Sie es unter Funktionen ändern)
4. Fallback `false`

Für `zev_self_registration_enabled` lautet der Schlüssel der Umgebungsvariable:

```dotenv
FEATURE_ZEV_SELF_REGISTRATION_ENABLED=true
```

### Flags über die Oberfläche verwalten

Verwalten Sie Flags unter **Plattform → Einstellungen → Funktionen**.

Jedes Flag besitzt:

- Name
- Beschreibung
- Umschalter (Ein/Aus)

Nach dem Umschalten wendet openZEV den neuen Wert sofort an.

### Überschreibung per Umgebungsvariable

Nutzen Sie Umgebungsvariablen für eine Betriebs-Überschreibung, die Vorrang vor UI-Einstellungen
hat. Ein so gesetztes Flag zeigt den Variablennamen unter **Funktionen** und sein Schalter ist
deaktiviert, da eine Änderung dort wirkungslos bliebe.

Beispiel:

```dotenv
FEATURE_ZEV_SELF_REGISTRATION_ENABLED=false
```

Übernehmen Sie Änderungen an `.env` für die Anwendung und den Celery-Worker. Bei einem
Neustart bleiben die alten Werte erhalten. Erstellen Sie die betroffenen Container im
Release-Verzeichnis neu.

```bash
docker compose up -d
```

### Beispiel: Selbstregistrierung deaktivieren

Ist `zev_self_registration_enabled` deaktiviert:

- Blendet die Anmeldeseite den Bereich «Neu hier?» aus
- Erscheinen Registrierungs-Schaltfläche und -Dialog nicht
- Blockiert das Backend `POST /api/v1/auth/register/` (HTTP 403)

So ist die Funktion in UI und API deaktiviert.

### API-Zugriff

#### Feature-Flags lesen

- `GET /api/v1/auth/feature-flags/`
- Nur Admin (liefert die vollständige Flag-Liste; genutzt von den Plattform-Einstellungen)

#### Selbstregistrierungs-Status lesen (öffentlich)

- `GET /api/v1/auth/registration-enabled/`
- Öffentlich, liefert nur `{"enabled": bool}` (genutzt von der Anmeldeseite; gibt nicht die
  Flag-Tabelle preis)

#### Feature-Flag aktualisieren

- `PATCH /api/v1/auth/feature-flags/<id>/`
- Nur Admin

Payload-Beispiel:

```json
{
  "enabled": false
}
```

### Entwicklerhinweise

Feature-Flags werden im Backend-Code registriert und in die Datenbank synchronisiert.

Neues Flag in `backend/accounts/models.py` hinzufügen:

```python
FeatureFlag.register(
    "my_new_feature",
    default=False,
    description="Explain what this feature controls.",
)
```

Flag im Backend-Code prüfen:

```python
if FeatureFlag.is_enabled("my_new_feature"):
    # feature-on path
    ...
```

Frontend-Adminseiten lesen die vollständige Liste über `GET /api/v1/auth/feature-flags/` (nur
Admin). Öffentlicher, nicht authentifizierter Code (z. B. Anmeldeseite) muss stattdessen den
minimalen Endpunkt `GET /api/v1/auth/registration-enabled/` nutzen.
