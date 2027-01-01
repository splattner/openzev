# Rollen und Berechtigungen

## Konten und Zugriff

**Admins** betreiben die Plattform und können jede Gemeinschaft verwalten. Alle anderen besitzen die
Plattformrolle **Benutzer**. Ein Benutzer kann eine Gemeinschaft verwalten, eine andere einsehen und
in einer dritten teilnehmen. [Konten ohne Gemeinschaft](#konten-ohne-gemeinschaft) können sich
dennoch anmelden.

![Tab «Personen & Zugang»](../screenshots/06d-zev-people.png)

## Zugriffskontrollmatrix

| Funktion | Admin | Verwaltung | Einsicht | Teilnehmer |
| --- | --- | --- | --- | --- |
| **Teilnehmer** | In allen ZEVs verwalten | Im ZEV verwalten | Im ZEV ansehen | Nur eigenes Kontoprofil |
| [**Teilnehmerdaten-ZIP**](03-participant-management.md#teilnehmerdaten-exportieren) | Für jede Gemeinschaft erstellen | In aktiver Gemeinschaft erstellen | — | — |
| **Messpunkte** | In allen ZEVs verwalten | Im ZEV verwalten | Im ZEV ansehen | Eigene Zähler ansehen |
| **Messdaten** | In allen ZEVs importieren & ansehen | Im ZEV importieren & ansehen | Im ZEV ansehen | Eigene Messwerte ansehen |
| [**Ersparnis**](06-metering-analysis.md#ersparnis-schätzen) | Offizielle Messwerte in aktiven ZEVs | Offizielle Messwerte im ZEV, eigene Solardaten als Teilnehmer | Nur eigene Teilnahme | Nur eigene Teilnahme |
| **Tarife** | In allen ZEVs verwalten | Im ZEV erstellen/bearbeiten | Ansehen, Übersicht herunterladen | Preise auf Rechnungen und zugestellten Tarifübersichten |
| **Rechnungen** | In allen ZEVs verwalten | Im ZEV erstellen, freigeben, senden | Ansehen, PDFs herunterladen | Zugestellte Kopien unter Meine Dokumente |
| **E-Mail-Vorlagen** | Standards verwalten | Im ZEV anpassen | Ansehen | — |
| **Einstellungen** | Globale und ZEV-Einstellungen | ZEV-Einstellungen, Zugang erteilen | Ansehen | Kontoprofil |
| **Plattformverwaltung** | Vollzugriff | — | — | — |

### Zugang erteilen

Verwalter und Admins erteilen anderen Personen Verwaltungs- oder Einsichtsrechte unter
[Konfiguration → Einstellungen → Personen & Zugang](02-zev-setup.md#tab-personen--zugang). **Rechnungssteller**
und **Vertretung gegenüber dem Netzbetreiber** besitzen ebenfalls Verwaltungszugriff, solange sie
diese Rollen innehaben. Grundeigentum allein gewährt keinen Zugriff.

Geben Sie Prüfern den Zugriff **Einsicht (nur lesen)**, damit sie das Audit-Log lesen oder Berichte
und Transferarchive herunterladen können. Die Seite zeigt *Einsicht (nur lesen)* neben dem
Gemeinschaftsnamen. Ein Teilnehmerdaten-ZIP erfordert eine Verwaltung oder einen Admin.

Für einen **Teilnehmer**
[verknüpfen Sie die Mitgliedschaft mit einem Konto](#einem-teilnehmer-ein-konto-geben). Wer zugleich
eine Gemeinschaft verwaltet oder einsieht, findet die eigenen Dokumente unter **Persönlich**.

### Gemeinschaften wechseln

Wählen Sie den Gemeinschaftsnamen über dem Seitentitel, um zu wechseln. Die Liste zeigt Ihre
Beziehung zu jeder Gemeinschaft. Navigation und Berechtigungen folgen Ihrer Auswahl. Bei nur einer
Gemeinschaft ist der Name normaler Text.

### Ehemalige Teilnehmer

Nach dem Ende Ihrer Mitgliedschaft können Sie zugestellte Rechnungen, Gutschriften,
Jahresabrechnungen, Verträge und Mitteilungen weiterhin unter **Meine Dokumente** öffnen, sofern die
Gemeinschaft sie nicht zurückzieht. Den Zugriff auf die Messwerte der Gemeinschaft über diese
Mitgliedschaft verlieren Sie. Siehe auch [deaktivierte Gemeinschaften](#zev-trennung).

## Teams

Ein Team erlaubt mehreren Personen, mit eigenen Logins für dieselben Gemeinschaften zu arbeiten.
Öffnen Sie **Konto → Teams** und wählen **Link kopieren** neben der Team-ID. Teilen Sie den Link mit
der Gemeinschaftsverwaltung, die dem [Team Zugang erteilt](02-zev-setup.md#teamzugang). Sehen Sie
Ihr Team nicht, bitten Sie dessen Admin, die E-Mail-Adresse Ihres Logins hinzuzufügen.

![Teammitgliedschaft und Gemeinschaftszugriff](../screenshots/16d-account-teams.png)

Prüfen Sie Gemeinschaft, Absender, Stufe und Dauer. Ein Team-Admin kann **Zugang annehmen** oder **Ablehnen**
bis zum angezeigten Datum wählen. Mit der Annahme gilt das Angebot für aktuelle und künftige
Mitglieder. Eine Organisationsverknüpfung umfasst auch künftige Amtszeiten als Rechnungssteller oder
Vertretung. Solange der Zugriff aktiv ist, sehen Gemeinschaftsverwaltungen Namen und E-Mail-Adressen
der Mitglieder.

**Teamzugang beenden** entzieht alle Freigaben, Verknüpfungen und offenen Angebote dieses Teams in
der betreffenden Gemeinschaft. Persönlicher Zugriff und andere Teams bleiben unabhängig. Ist die
Gemeinschaft deaktiviert, können Sie ein Angebot weiterhin ablehnen. Nur ein Plattform-Admin kann
den Zugriff beenden, bis die Gemeinschaft wieder aktiviert wird.

- **Plattform-Admins** können Teams erstellen, umbenennen und löschen. Zum Erstellen geben Sie den
  Namen und die E-Mail des ersten Team-Admins ein (ein aktives Konto mit eigenem Login).
  Plattform-Admins können keinem Team beitreten.
- **Team-Admins** wählen **Mitglied hinzufügen**, geben eine E-Mail-Adresse ein und wählen **Mitglied**
  oder **Team-Admin**. Ein bestehendes Konto mit eigenem Login tritt sofort bei und erhält eine
  E-Mail. Eine neue Person erhält eine siebentägige Einladung. Nutzen Sie das Mitgliedermenü zum
  erneuten Senden oder zum Rollenwechsel. Bitten Sie bei Personen, die sich nur über
  Teilnehmer-Links anmelden, einen Plattform-Admin um Hilfe.
- **Mitglieder und Team-Admins** erhalten über das Team denselben Gemeinschaftszugriff. Jede Aktion
  wird unter dem eigenen Namen protokolliert.

Zum Austritt wählen Sie **Team verlassen** neben dem Teamnamen. Team-Admins finden diese Aktion im
Menü ihrer eigenen Zeile. Um jemand anderen zu entfernen, wählen Sie **Mitglied entfernen** in
dessen Menü. Beides beendet sofort den Zugriff über dieses Team in jeder Gemeinschaft; anderer
Zugriff bleibt bestehen.

Wenn Ihr Konto erstmals eine eigenständige Anmeldung benötigt, meldet openZEV Sie auf allen Geräten
ab und widerruft bestehende API-Schlüssel, [Strompreis-Feed-Tokens](23-price-feed.md) und
Teilnehmer-Anmeldelinks. Das Verlassen eines Teams stellt sie nicht wieder her.

Um die letzte Admin-Rolle abzugeben, wählen Sie zuerst **Zum Team-Admin machen** bei einem anderen
aktiven Mitglied. Eine offene Einladung zählt nicht. Sorgen Sie für eine Ersatzverwaltung, bevor Sie
den Zugriff beenden oder ein Team löschen, das die einzige Verwaltung einer Gemeinschaft ist. Das
Löschen eines Teams entfernt seine Mitgliederliste; beendete Freigaben bleiben im Zugriffsverlauf
erhalten.

## Rolle «Admin»

Reservieren Sie Admin-Zugriff für Plattform-Betreiber. Die
[Plattformverwaltung](14-admin-console.md) umfasst Kontoverwaltung, Plattformeinstellungen,
Vorlagen, Systemintegrität und Audit-Logs.

### Plattform-Übersicht

**Plattform → Übersicht** zeigt Anzahl ZEVs und Teilnehmer, Gesamtumsatz, Rechnungsanzahl und -anteile
nach Status sowie E-Mail-Zustellstatistiken über alle Gemeinschaften hinweg.

![Admin-Dashboard](../screenshots/10-admin-dashboard.png)

## Rolle «Teilnehmer»

Nutzen Sie [Dashboard → Analyse](06-metering-analysis.md#analyse), um den Stromverbrauch nach
Stunde, Quelle und Zeitraum zu vergleichen. **Meine Messpunkte** führt zu Ihren
[Messwerten](06-metering-analysis.md). **Mein Energiesystem** erscheint, wenn die entsprechenden
Funktionen verfügbar sind. **Jahresabrechnung** zeigt für Sie ausgestellte Abrechnungen und
Steuerübersichten.

[Dashboard → Ersparnis](06-metering-analysis.md#ersparnis-schätzen) vergleicht Ihre Stromkosten mit
und ohne ZEV. Haben Sie in derselben Gemeinschaft auch Verwaltungs- oder Einsichtsrechte, öffnen Sie **Energiebilanz
→ Ersparnis**.

Hilfe zur Anmeldung finden Sie unter
[Passwort einrichten und zurücksetzen](03-participant-management.md#passwort-vergessen).

### Teilnehmer ohne Konto erreichen

Ist der [Teilnehmer-Rechnungszugang](02-zev-setup.md#teilnehmer-zugang-über-die-rechnung) aktiviert,
kann jede Person mit dem aufgedruckten QR-Code diese eine Rechnung öffnen. Das Scannen meldet sie
nicht an. Verwaltung oder Admin können den
[Link widerrufen](09-invoice-management.md#zugangslinks-für-teilnehmer).

**Anmeldelink senden** fordert einen Einmal-Link an die hinterlegte Adresse an. Öffnen Sie ihn
innerhalb von 10 Minuten nach der Anfrage. Ist er abgelaufen, fordern Sie einen neuen Link an.
Konten, die eine
[eigenständige Anmeldung erfordern](#einem-teilnehmer-eigenständigen-zugriff-erteilen), müssen ihre
normale Anmeldemethode nutzen.

## Identitätswechsel (Admin)

Admins können nach Abschluss der Passworteinrichtung im Namen eines aktiven Nicht-Admin-Kontos handeln. Ein goldener Streifen oben nennt
das Konto und bleibt beim Scrollen sichtbar. Wählen Sie **Beenden**, um zu Ihrem Admin-Konto
zurückzukehren. Ist Ihre Admin-Sitzung abgelaufen, melden Sie sich erneut an. Das andere Konto wird
auf anderen Geräten nicht abgemeldet.

Die Admin-Sitzung läuft während des Identitätswechsels weiter ab. Speichern Sie Ihre Arbeit
und beenden Sie den Wechsel vor Ablauf der verbleibenden Inaktivitätsfrist von höchstens
30 Minuten. **Abmelden** meldet das andere Konto überall ab und beendet diese Admin-Sitzung.

![Identitätswechsel beim Ansehen von Teilnehmer-Dokumenten](../screenshots/08l-my-documents.png)

Während des Identitätswechsels können Sie keine Zugangsdaten erstellen, Tokens rotieren,
Kontosicherheitseinstellungen ändern oder eine neue Energiedatenquelle verbinden. Schaltflächen für
Token-Erstellung/-Rotation und Energiedaten-Verbindungen bleiben sichtbar, aber deaktiviert, mit
Erklärung beim Darüberfahren. Sie können weiterhin Profilnamen bearbeiten, bestehende Energiedaten
verwalten sowie API-Schlüssel, Analyse-Tokens, [Strompreis-Feed-Tokens](23-price-feed.md) oder
Energiedaten-Push-Tokens widerrufen.

## Konten ohne Gemeinschaft

Ohne Gemeinschaftszugriff können Sie sich dennoch anmelden und Ihr Profil unter **Konto** verwalten.
Berechtigte Benutzer können [ihren eigenen ZEV einrichten](02-zev-setup.md). Bitten Sie andernfalls
eine Gemeinschaftsverwaltung unter **Konfiguration → Einstellungen → Personen & Zugang** um Zugriff
oder einen Admin um Verknüpfung mit einem Teilnehmer. Das Trennen widerruft bestehende
Einladungslinks, sodass eventuell ein neuer nötig ist.

Laden Sie die Seite neu, nachdem jemand Ihren Zugriff in einer anderen Sitzung geändert hat.

## Konten verwalten

**Nur Admins** verwalten Konten und Plattformrollen. Verwalter erteilen Zugriff auf ihre eigene
Gemeinschaft unter **Konfiguration → Einstellungen → Personen & Zugang**.

### Die Kontenliste

![Admin-Kontenseite](../screenshots/11-admin-accounts.png)

**Plattform → Konten → Benutzer** listet jedes Konto der Plattform als eine Zeile:

- **Konto** — Name, Benutzername, E-Mail und **Plattformrolle**. Inaktive Konten haben eine graue
  Zeile und das Label **Inaktiv**; ihre Aktionen bleiben verfügbar, einschliesslich **Aktivieren**
  im Menü.
- **Gemeinschaften** — ein Chip pro Gemeinschaft, zu der das Konto gehört, mit *Verwaltung*, *Einsicht*, *Teilnehmer*
  oder *Ehemals Teilnehmer/in*. Bei Verwaltung über eine Rolle steht welche: *Verwaltung ·
  Rechnungssteller* oder *Verwaltung · Vertretung*. Ein Konto in mehreren Gemeinschaften behält eine
  Zeile. Ein Klick auf einen Chip öffnet die Seite Teilnehmer dieser Gemeinschaft.
- **Sicherheit** — zeigt die eingerichteten zweiten Faktoren (Authenticator-App, Passkey) oder
  *Kein Zwei-Faktor* sowie die letzte Anmeldung oder *Noch nie angemeldet*. Bei einer
  Zwei-Faktor-Pflicht sehen Sie auch, ob die Übergangsfrist noch läuft oder bereits abgelaufen ist.

Grenzen Sie die Liste mit **Suche** und **Plattformrolle** ein. **Gemeinschaft** zeigt alle
Konten mit Zugriff oder Teilnahme in der gewählten Gemeinschaft. **Zwei-Faktor** zeigt, wer
noch einen zweiten Faktor einrichten muss. Die Kennzahl **Noch nie angemeldet** gibt Hinweise
auf veraltete Einladungen. Prüfen Sie bei **Konten ohne Gemeinschaft**, ob der Zugriff oder
die Verknüpfung mit einem Teilnehmer fehlt.

> **Plattformrolle vs. Gemeinschaftszugriff.** Die Plattformrolle (Admin oder Benutzer) gehört zum *Konto*.
> Zu welchen Gemeinschaften ein Konto gehört und wie, wird in jeder Gemeinschaft festgelegt — unter **Konfiguration
> → Einstellungen → Personen & Zugang** für Verwaltung/Einsicht und auf **Teilnehmer** für
> Teilnehmer —, nicht hier.

### Rolle eines Kontos ändern

1. Öffnen Sie **Plattform → Konten → Benutzer**
2. Klicken Sie beim Konto auf **Bearbeiten**
3. Ändern Sie die **Plattformrolle** zwischen Admin und Benutzer (und bei Bedarf Name oder E-Mail)
4. Klicken Sie auf **Konto speichern**

Änderungen wirken sofort. Ihre eigene Rolle können Sie nicht ändern.

### Neues Konto erstellen

Klicken Sie unter **Plattform → Konten → Benutzer** auf **Neues Konto** für ein Konto ohne
Gemeinschaftsbezug — einen zweiten Administrator, ein Dienstkonto oder ein Konto auf Vorrat. Geben
Sie Benutzername, E-Mail, Vor- und Nachname sowie Plattformrolle ein und klicken auf **Konto
erstellen**. Bestätigen Sie anschliessend Ihre Identität. Diese Bestätigung ist auch nötig,
wenn Sie eine Plattformrolle oder Anmeldedaten ändern, ein Konto reaktivieren oder die
Zwei-Faktor-Authentifizierung zurücksetzen.

openZEV zeigt das temporäre Passwort nur einmal an. Wählen Sie **Kopieren**,
geben Sie es der Person auf sicherem Weg weiter und wählen Sie **Gespeichert,
entfernen**. Das Passwort gilt **24 Stunden ab Kontoerstellung**. Die Person
muss ein anderes Passwort wählen. Nach Ablauf kann sie einen
[Link zum Zurücksetzen anfordern](12-troubleshooting.md#passwort-vergessen).

Solange der Passwortwechsel aussteht, sind bestehende API-Schlüssel,
Analyse-Tokens und Strompreis-Feeds gesperrt. Bei der
[Migration](../../credential-provenance-upgrade.md#initial-password-setup)
widerrufene Zugangsdaten müssen nach der Einrichtung ersetzt werden.

Um ein Konto **für einen bestimmten Teilnehmer** anzulegen, nutzen Sie stattdessen die Seite
Teilnehmer der Gemeinschaft — siehe unten.

### Einem Teilnehmer ein Konto geben

Wechseln Sie in die Gemeinschaft, öffnen Sie **Teilnehmer** und wählen **⋯** in der Zeile des
Teilnehmers.

- Wählen Sie **Einladungslink senden** oder **Einladungslink kopieren**, um einem reinen
  Teilnehmer-Konto einen Anmeldelink zu geben.
- Als Admin wählen Sie **Vorhandenes verknüpfen**, um ein Nicht-Admin-Konto zu verknüpfen. Wer in
  zwei Gemeinschaften mietet, kann in beiden dasselbe Konto nutzen.
- Als Admin wählen Sie **Verknüpfung aufheben** und bestätigen mit **Trennen**. openZEV
  widerruft dabei den Einladungslink. Das Konto bleibt erhalten.

### Einem Teilnehmer eigenständigen Zugriff erteilen

Konten mit eigenständigem Zugriff sind Admins, Konten mit Erlaubnis zur Gemeinschaftsgründung,
Teammitglieder sowie aktuelle/ehemalige Inhaber von Verwaltungs-/Einsichtsfreigaben oder
Rechnungssteller-/Vertretungsrollen. Sie nutzen ihr normales Login; Teilnehmer-Links werden
abgelehnt, auch nachdem angenommener Zugriff entzogen oder Admin-/Selbstgründungsrechte entfernt
wurden.

Ein bestehendes verknüpftes Konto ohne eigenständig eingerichtetes Passwort, aktivierten
Anmeldeanbieter oder Passkey benötigt vor Zuweisung einer Verwaltungsrolle eine Zugangseinladung.
Über Teilnehmer-Links eingerichtete Zugangsdaten zählen nicht. Eine Partei ohne Konto kann eine
Rolle innehaben; laden Sie sie ein, um die Anmeldung zu aktivieren.

Das Erteilen von Verwaltungs- oder Einsichtsrechten sendet diese Einladung und beendet frühere
Teilnehmer-Links, Sitzungen und API-Schlüssel. Es entfernt auch über Teilnehmer-Links eingerichtete
Passwörter, Authenticator-Einrichtungen, Passkeys und Wiederherstellungscodes. Der Teilnehmer öffnet
die Einladung im eigenen Postfach und richtet frische Zugangsdaten ein.

Eigenständig eingerichtete Logins überleben die Hochstufung; externe Anbieter mit bestätigter
Konto-E-Mail zählen auch, wenn sie im reinen Teilnehmer-Zustand verknüpft wurden. Die Verknüpfung
aus einer Teilnehmer-Sitzung erfordert diesen Nachweis; eine nicht zugehörige Anbieter-Identität
kann den Kontobesitz nicht belegen.

Das Upgrade meldet bestehende reine Teilnehmer-Konten einmalig ab. Ihre älteren lokalen Zugangsdaten
benötigen vor einer Hochstufung eine Einladung, sofern keine eigenständige Identität qualifiziert
ist; bestehende Konten mit eigenständigem Zugriff behalten ihr Login. Auch über Teilnehmer-Links
erstellte Wiederherstellungscodes werden entfernt, selbst wenn ein eigenständiger Faktor überlebt.
Melden Sie sich mit diesem Faktor an und generieren Sie neue Wiederherstellungscodes, bevor Sie sich
wieder darauf verlassen.

Verwalter können diesen Ablauf nur für Teilnehmer-Konten starten, die auf ihre Gemeinschaft
beschränkt sind; bitten Sie für andere Konten einen Admin. Bei fehlgeschlagenem Versand bleibt die
Einladung ausstehend: Nutzen Sie **Einladung erneut senden** in der Zugriffszeile.

Das Abbrechen einer nie angenommenen Einladung stellt den Teilnehmer-Login wieder her, sofern keine
andere Freigabe, Verwaltungsrolle oder Pflicht zum eigenständigen Login verbleibt — auch wenn sie an
einem früheren Tag gesendet wurde. Senden Sie einen neuen Einladungslink. Verbleibende geschützte
Beziehungen halten das Konto im Einladungsablauf. Das Abbrechen einer erneuten Einladung stellt den
aktiven Zustand eines zuvor geschützten Kontos wieder her, wenn kein offener Zugriff verbleibt;
Teilnehmer-Links bleiben abgelehnt. Nutzen Sie die
[Kontowiederherstellung](#eine-person-kann-sich-nicht-anmelden), falls es keine eigenständigen
Zugangsdaten besitzt.

### Weitere Kontoaktionen

Öffnen Sie **Mehr** in einer Kontozeile für:

- **Imitieren** — die Plattform aus Sicht dieses Kontos betrachten, in jeder Gemeinschaft, der es
  angehört (aktive Nicht-Admin-Konten mit abgeschlossener Passworteinrichtung).
- **Zwei-Faktor zurücksetzen** — entfernt Passkeys, Authenticator-App und Wiederherstellungscodes,
  damit sich eine ausgesperrte Person wieder mit Passwort anmelden kann.
- **Aktivität anzeigen** — öffnet das Plattform-Audit-Log gefiltert auf Aktionen dieses Kontos.
- **Überall abmelden** — beendet alle Sitzungen des Kontos auf allen Geräten und in allen
  Browsern. Nutzen Sie diese Aktion bei Verdacht auf fremden Zugriff. openZEV protokolliert
  sie im Audit-Log. Für Ihr eigenes Konto nutzen Sie **Andere Sitzungen abmelden** auf Ihrer
  Kontoseite.
- **Deaktivieren** — beendet sofort alle Sitzungen und verhindert weitere Anmeldungen. Daten
  und Verlauf bleiben erhalten. Mit **Aktivieren** können Sie das Konto später wieder freigeben.
  Ihr eigenes Konto können Sie nicht deaktivieren.
- **Löschen** — nur für Konten ohne Gemeinschaftszugehörigkeit; andernfalls verlangt das Menü, das
  Konto zuerst aus allen Gemeinschaften zu entfernen. Trennen Sie es zuerst vom Teilnehmer. Auch die
  letzte Verwaltung einer Gemeinschaft kann nicht gelöscht werden: Geben Sie zuerst jemand anderem
  Verwaltungszugriff. Ändern sich die Beziehungen während des Wartens auf die Löschung, lehnt
  openZEV sie ab; prüfen Sie den Zugriff und versuchen es erneut.

## Datenschutz und Abgrenzung

### Datenschutz für Teilnehmer

Teilnehmer sehen ihre eigenen Messwerte und zugestellten Dokumente. API-Schlüssel erben die
Berechtigungen des Kontos. Der [Analyse-Endpunkt](21-analytics-and-grafana.md#wer-was-sieht) kann
bei erfüllter Datenschutzschwelle auch Gemeinschaftssummen zeigen.

### ZEV-Trennung

Die Verwaltung oder Einsicht einer Gemeinschaft gewährt keinen Zugriff auf Tarife, Zähler oder
Rechnungen einer anderen Gemeinschaft. Der Zugriff wird für jede Gemeinschaft separat vergeben.
Admins können alle Gemeinschaften einsehen.

Ist eine Gemeinschaft deaktiviert, behalten Verwaltung und Einsicht Lesezugriff. Teilnehmer können
zugestellte Dokumente unter **Meine Dokumente** weiter öffnen, verlieren aber den Zugriff auf übrige
Gemeinschaftsdaten. Nur Admins können Einstellungen ändern oder sie wieder aktivieren. Verwalter
können Rechnungszugangslinks weiterhin widerrufen. Die Sammellöschung des Import-Verlaufs schlägt
fehl, wenn eine deaktivierte Gemeinschaft in der Auswahl liegt.

### Audit-Pfad

openZEV protokolliert, wer eine Aktion ausgeführt hat, wann sie stattfand und — soweit verfügbar —
was sich änderte. Abgelehnte und fehlgeschlagene Aktionen tragen eine Statusmarkierung.

- **Plattform → Übersicht → Audit-Logs** zeigt Admins alle Ereignisse.
- **Konfiguration → Einstellungen → Audit-Log** zeigt Admins, Verwaltern und Einsicht-Rollen
  Ereignisse der gewählten Gemeinschaft.

Suchen oder filtern Sie nach Kategorie, Akteur, Status oder Daten. Wählen Sie ein Ereignis für
Details. **Technische Details** enthält Codes, IDs und gespeicherten Logtext. Admins können das
Plattform-Log zusätzlich nach Aktionscode, Objekttyp oder ID filtern.

## Bewährte Vorgehensweisen

- Geben Sie jeder Person ein eigenes Konto, damit Aktionen im Audit-Log nachvollziehbar bleiben.
- Vergeben Sie nur den jeweils nötigen Zugriff. Prüfen Sie ihn regelmässig und entfernen ihn bei
  Zuständigkeitswechseln.
- Verwenden Sie ein starkes Passwort und aktivieren Sie die Zwei-Faktor-Authentifizierung unter **Konto
  → Sicherheit**.

## Passwörter

Unter **Konto → Sicherheit** können Sie eine Passphrase einfügen oder einen
Passwortmanager verwenden. Leerzeichen am Anfang und Ende zählen. Falls ein
früher gespeichertes Passwort nicht funktioniert, versuchen Sie es ohne diese
Leerzeichen. Ältere Versionen entfernten sie teilweise.

openZEV prüft neue Passwörter lokal auf häufige und aus Datenlecks bekannte
Passwörter sowie auf Anmeldebegriffe und Ihre Kontodaten. Wählen Sie unabhängige
Wörter oder lassen Sie ein neues Passwort erstellen. Ein vorläufiges Passwort
können Sie nicht beibehalten.

## Zwei-Faktor-Authentifizierung

Endet die Sitzung während der Einrichtung oder wechselt sie in einem anderen Tab,
melden Sie sich erneut an.

Jede Person kann ihr Konto mit einem **Passkey**, einer **Authenticator-App** oder beidem schützen.
Einzurichten unter **Mein Konto → Sicherheit → Zwei-Faktor-Authentifizierung**.

![Tab Sicherheit im Konto](../screenshots/16b-account-security.png)

### Erweiterte Rechte

Zwei Faktoren sind Pflicht für Administratoren, Personen mit dem Recht,
Gemeinschaften anzulegen, Teamadministratoren und alle, die eine ganze
Gemeinschaft verwalten oder einsehen dürfen. Dazu zählen auch Rechte über
Teams und aktive Rollen als Rechnungssteller oder Vertretung. Die Pflicht gilt
für das gesamte Konto, auch beim Lesen von Rechnungen. Für reine
Teilnehmerkonten ändert sich nichts.

1. Melden Sie sich bei geänderten Rechten erneut an. Legen Sie auf Aufforderung
   zuerst ein neues Passwort fest. Ab Anmeldung haben Sie 15 Minuten Zeit.
2. Fügen Sie einen Passkey oder eine Authenticator-App hinzu und sichern Sie die
   Wiederherstellungscodes offline. Nach Ablauf der Frist melden Sie sich erneut
   an. Fehlt das erste Passwort noch, wählen Sie **Passwort vergessen?**.
   Mindestens ein Faktor muss eingerichtet bleiben.
3. Melden Sie sich mit dem Passkey erneut an. Alternativ verwenden Sie Ihr
   Passwort oder einen externen Anbieter und danach einen App- oder
   Wiederherstellungscode. Auch der Anbieter kann einen zweiten Faktor verlangen.
   Warten Sie nach dem Einrichten der App auf den nächsten Code.

Melden Sie sich nur über einen externen Anbieter an, wählen Sie **Passkey
hinzufügen** und bestätigen Sie mit dem Code an Ihre verifizierte E-Mail-Adresse.
Möchten Sie zuerst eine Authenticator-App einrichten, legen Sie vor dem
Stichtag ein Passwort fest.

**Vor dem Upgrade** testen Sie Passkeys unter der genauen HTTPS-Adresse oder
richten `MFA_ENCRYPTION_KEYS` für Authenticator-Apps ein. Prüfen Sie Anmeldung
und Wiederherstellung für ein zweites Administratorkonto. Ohne funktionierendes
Verfahren können Sie sich aussperren. Die Pflicht gilt standardmässig sofort.
Für eine Übergangszeit setzen Sie `PRIVILEGED_MFA_ENFORCE_AT` auf allen Servern
auf denselben Zeitpunkt mit Zeitzone, etwa `2027-01-15T09:00:00+01:00`.
Bis dahin bleibt die Anmeldung mit einem Faktor möglich. Prüfen Sie nach der
Migration den Stand mit `python manage.py privileged_mfa_status`. Richten Sie
unter **Konto → Sicherheit** zwei Faktoren ein, melden Sie sich damit erneut an
und ersetzen Sie bisherige API-Schlüssel, auch für Lesezugriff und MCP.
Ersetzen Sie auch Analyse-Tokens für ganze Gemeinschaften oder andere Teilnehmer.
Unter **Plattform → Konten → Benutzer** zeigt der Zwei-Faktor-Filter auch
Konten mit erweiterten Rechten, wenn die allgemeine Pflicht deaktiviert ist.
Ab dem Stichtag benötigen Konten mit erweiterten Rechten Schlüssel aus einer
Anmeldung mit zwei Faktoren. Die separate Django-Administration wird gesperrt.
Nutzen Sie **Plattform** in openZEV.

### Identität bestätigen

Bevor Sie Anmeldemethoden oder die Zwei-Faktor-Authentifizierung ändern,
Wiederherstellungscodes ersetzen oder einen API-Schlüssel erstellen, fordert
openZEV Sie auf, Ihre Identität zu bestätigen. Verwenden Sie einen vorhandenen
Passkey oder geben Sie Ihr aktuelles Passwort und bei Bedarf einen Code aus
der Authenticator-App oder einen Wiederherstellungscode ein. Jeder
Wiederherstellungscode gilt nur einmal. Beim Ändern der E-Mail-Adresse oder
des Passworts brauchen Sie weiterhin Ihr aktuelles Passwort.

Schliessen Sie die Änderung innerhalb von fünf Minuten im selben Browser ab.
Wenn die Sitzung erneuert wird oder Sie das Konto wechseln, beginnen Sie erneut.
Sind seit der Aktivierung per Einladung oder Registrierung mehr als 15 Minuten
vergangen und fehlt Ihnen noch das erste Passwort, wählen Sie auf der Anmeldeseite
**Passwort vergessen?**.

Melden Sie sich ausschliesslich über einen externen Anbieter an, richten Sie
unter **Sicherheit** zuerst ein Passwort oder einen Passkey ein. Fordern Sie
einen Code an Ihre bestätigte E-Mail-Adresse an und geben Sie ihn innerhalb
von fünf Minuten ein. Falls Sie keinen Code erhalten können, wenden Sie sich
an Ihre Administration. Um einen Anbieter hinzuzufügen, melden Sie sich wie
gewohnt an und verknüpfen den Anbieter auf Ihrer Kontoseite. Richten Sie eine
weitere Anmeldemethode ein, bevor Sie die letzte entfernen.

### Passkeys (ohne Passwort)

Ein Passkey erlaubt die Anmeldung mit Fingerabdruck, Gesicht oder Geräte-PIN — ohne Passwort. Er ist
phishing-resistent und funktioniert nur unter der echten openZEV-Adresse.

1. Klicken Sie auf **Passkey hinzufügen**, vergeben einen Namen (z. B. «MacBook Touch ID»), wählen **Weiter**
   und bestätigen auf Ihrem Gerät
2. Fügen Sie einen zweiten auf einem anderen Gerät hinzu, damit ein verlorenes Telefon Sie nicht
   aussperrt
3. Speichern Sie die **Wiederherstellungscodes**, die beim ersten Faktor einmalig erscheinen

Zum Anmelden klicken Sie auf der Anmeldeseite auf **Mit Passkey anmelden** (nur sichtbar in Browsern
mit Passkey-Unterstützung).

### Authenticator-App

1. Klicken Sie auf **Zwei-Faktor-Authentifizierung einrichten**, scannen den QR-Code mit Ihrer
   Authenticator-App (Google Authenticator, Aegis, 1Password, …) oder tippen den Schlüssel von Hand
   ein
2. Geben Sie den 6-stelligen Code der App zur Bestätigung ein
3. Speichern Sie die zehn **Wiederherstellungscodes**, falls Sie noch keinen anderen Faktor haben —
   jeder funktioniert genau einmal

Danach fragt die Passwortanmeldung nach dem 6-stelligen Code als zweitem Schritt. Nutzen Sie **Stattdessen
einen Wiederherstellungscode verwenden**, falls Ihr Telefon nicht griffbereit ist. Derselbe Code
wird bei Anmeldung über einen gemailten Rechnungs- oder Einladungslink abgefragt.
Bei erweiterten Rechten und eingerichtetem Faktor verlangt openZEV den Code
auch nach der Anmeldung über einen externen Anbieter, selbst während der
Umstellung. Ein Administrator kann zusätzlich eine Prüfung beim Anbieter verlangen.

Falls Sie den letzten Faktor entfernen dürfen, werden dadurch die
Wiederherstellungscodes gelöscht, alle Sitzungen beendet und die nach einer
Zwei-Faktor-Anmeldung erstellten API-Schlüssel und Analyse-Tokens widerrufen.

Wird ein neuer Code direkt nach dem Wechsel abgelehnt, warten Sie einige Sekunden und
geben Sie den angezeigten Code ein. Lassen Sie die Uhrzeit auf Ihrem Telefon automatisch
einstellen. Bei weiteren Problemen bitten Sie die Administration, die Serverzeit zu prüfen.

Neue Wiederherstellungscodes bestehen aus vier Gruppen mit je fünf Zeichen. Geben Sie den
ganzen Code einschliesslich der ersten beiden Ziffern ein. Die Bindestriche können Sie weglassen.
Unbenutzte ältere Codes mit zwei Gruppen funktionieren weiterhin. Wenn der Reiter
**Sicherheit** auf eine ältere Liste hinweist, ersetzen Sie diese über
**Codes neu generieren** unter **Wiederherstellungscodes**. Sobald Sie bestätigen, werden alle
bisherigen Codes ungültig. Speichern Sie die neue Liste an einem sicheren Ort. Sie wird nur
einmal angezeigt.

Standardmässig haben Sie insgesamt zehn Versuche pro Stunde, um eine Authenticator-App zu
bestätigen, einen Passkey fertig einzurichten oder Wiederherstellungscodes neu zu generieren.
Während der Wartezeit können Sie sich mit Ihren bestehenden Faktoren weiterhin anmelden.

> **Hinweis:** Sobald Sie einen Passkey hinzufügen, verlangt openZEV bei der Anmeldung mit
> Passwort oder E-Mail-Link einen zweiten Schritt. Wenn Sie ausschliesslich Passkeys eingerichtet
> haben, geben Sie einen Wiederherstellungscode ein. Nutzen Sie zusätzlich eine Authenticator-App,
> geben Sie den sechsstelligen Code ein. Die Anmeldeseite bietet auch **Stattdessen mit Passkey
> anmelden** an. Bewahren Sie Ihre Wiederherstellungscodes sicher auf. Damit können Sie sich mit
> Ihrem Passwort anmelden, wenn Sie Ihren Passkey nicht verwenden können.

### Für alle vorschreiben (Administratoren)

Aktivieren Sie unter **Plattform → Einstellungen → Sicherheit** **Zwei-Faktor-Authentifizierung für
jedes Konto verlangen** und legen Sie eine Übergangsfrist in Tagen fest. Auf der Kontoseite
erscheint eine Erinnerung. Die Einrichtung lässt sich bis zum Fristende aufschieben.
Für bestehende Konten beginnt die Frist mit der letzten Änderung der Richtlinie, für später
erstellte Konten mit der Kontoerstellung. Solange die Pflicht gilt, kann niemand den letzten
Faktor entfernen.

Unter **Plattform → Konten → Benutzer** zeigt der Filter **Zwei-Faktor** die Konten, die noch
einen zweiten Faktor einrichten müssen. In der Spalte **Sicherheit** steht während der Frist
«2FA erforderlich · fällig am `<Datum>`», danach «2FA überfällig». Die Kennzahl
**Benötigt Zwei-Faktor** oben auf der Seite zählt diese Konten.

Nach Ablauf der Frist sperrt diese Einstellung die meisten Änderungen auch
über die API. Lesen und vorhandene API-Schlüssel bleiben für gewöhnliche Konten
verfügbar. Die strengeren Regeln für erweiterte Rechte gelten unabhängig von
dieser Einstellung und ihrer Frist.

### Ausgesperrt?

Geben Sie im zweiten Schritt der Passwortanmeldung einen Ihrer Wiederherstellungscodes ein. Haben
Sie Geräte und Codes verloren, bitten Sie einen Administrator: **Plattform → Konten → Benutzer →
Mehr → Zwei-Faktor zurücksetzen** entfernt alle Passkeys, die Authenticator-App und alle
Wiederherstellungscodes und protokolliert dies im Audit-Log. Ein Administrator kann Ihre Geheimnisse
nie sehen oder wiederherstellen und keinen Faktor in Ihrem Namen einrichten.

Administratoren können die eigenen Faktoren nicht selbst zurücksetzen.
Das Zurücksetzen beendet Sitzungen und widerruft API-Schlüssel und Analyse-Tokens, die nach
Zwei-Faktor-Anmeldung erstellt wurden. Sind alle Administratoren ausgesperrt,
kann der autorisierte Serverbetreiber die Identität separat prüfen, die Freigabe
dokumentieren und für ein aktives Administratorkonto
`python manage.py recover_password USER --reset-mfa` ausführen. Geben Sie das
neue Passwort auf Aufforderung ein und übermitteln Sie es sicher. Der Vorgang
wird protokolliert und löst eine Sicherheitsmeldung aus. Richten Sie sofort
zwei Faktoren ein und prüfen Sie das Audit-Log. Ohne `--reset-mfa` bleiben
die Faktoren erhalten.

Wenn openZEV meldet «Codes aus Ihrer Authenticator-App können zurzeit nicht geprüft werden»,
liegt es nicht an Ihrem Code. Der Server kann die Konfiguration Ihrer Authenticator-App nicht
lesen. Bleiben Sie auf dieser Seite und geben Sie einen Wiederherstellungscode ein oder melden
Sie sich mit einem Passkey an. Haben Sie einen Link aus einer E-Mail geöffnet, wählen Sie für
die Anmeldung mit Passkey zuerst **Zurück zur Anmeldung**. Steht Ihnen beides nicht zur
Verfügung, wenden Sie sich an die Administration.

> **Für Betreiber:** Nach einer Wiederherstellung oder einem Schlüsselwechsel kann
> `MFA_ENCRYPTION_KEYS` fehlen, fehlerhaft formatiert sein oder den ursprünglichen Schlüssel
> nicht mehr enthalten. Im Backend-Log steht dann `Could not read authenticator secret` mit
> dem Fehlercode `mfa_key_missing`, `mfa_key_invalid` oder `mfa_key_mismatch`. Den Grund finden
> Sie auch im Audit-Log beim Ereignis *Zwei-Faktor-Prüfung fehlgeschlagen*. Korrigieren Sie
> die Einstellung so, dass sie den ursprünglichen Schlüssel enthält, und starten Sie das
> Backend neu. Setzen Sie die Zwei-Faktor-Authentifizierung eines Kontos nur zurück, wenn
> der Server die Konfiguration der Authenticator-App weiterhin nicht lesen kann.

Der Server benötigt einen Verschlüsselungsschlüssel (`MFA_ENCRYPTION_KEYS`), bevor
Authenticator-Apps eingerichtet oder die optionale Pflicht für alle aktiviert werden können. Die
Passkey-Domaineinstellungen (`WEBAUTHN_RP_ID`, `WEBAUTHN_ORIGIN`) müssen zur genutzten
openZEV-Adresse passen. Fehlt der MFA-Schlüssel, erklären die Sicherheitseinstellungen dies über den
deaktivierten Steuerungen. Siehe `backend/.env.example` und die Helm-Chart-README.

## E-Mail-Adresse und Sitzungen

### E-Mail-Adresse ändern

Ihre E-Mail-Adresse ist Ihr Anmeldename und das Ziel für Anmeldelinks; eine Änderung erfordert daher
einige zusätzliche Schritte. Unter **Mein Konto → Profil → E-Mail-Adresse**:

1. Klicken Sie auf **E-Mail ändern** und geben neue Adresse und Ihr **aktuelles Passwort** ein
2. Öffnen Sie den Bestätigungslink an der **neuen** Adresse (24 Stunden gültig)
3. Melden Sie sich mit der neuen Adresse erneut an — die Änderung meldet Sie überall ab

Die alte Adresse wird danach informiert, damit unbefugte Änderungen auffallen. Der Link funktioniert
einmalig und wird ungültig, falls sich Passwort oder Adresse vor der Nutzung ändern.

E-Mail-Adressen reiner Teilnehmer-Konten bleiben auch nach Passwortwahl durch die Verwaltung
gepflegt. Auch andere Konten ohne eigenständig eingerichtetes Passwort können ihre E-Mail nicht
selbst ändern. Ein Administrator kann die Adresse unter **Plattform → Konten → Bearbeiten** ändern.

### Sitzungen prüfen und beenden

Öffnen Sie **Mein Konto → Sicherheit → Sitzungen**. Geben Sie Ihr Passwort ein und wählen
Sie **Sitzungen prüfen** oder verwenden Sie einen registrierten Passkey. Falls Sie sich über
einen Anbieter anmelden und beides fehlt, richten Sie unter **Sicherheit** eine der Methoden ein.

Browsername, Beginn und letzte Aktivität helfen, die Sitzung zu erkennen. Der Browsername
ist ein Anhaltspunkt.

- **Abmelden** beendet diese Sitzung in allen Tabs. Achten Sie vorher auf **Diese Sitzung**.
- **Andere Sitzungen abmelden** lässt nur diese Sitzung offen. Bestätigen Sie für jede
  weitere Änderung erneut Ihre Identität.

Falls die Abmeldung fehlschlägt, versuchen Sie es erneut, bevor Sie das Gerät verlassen.
Bei einem Kontowechsel in einem anderen Tab laden Sie die Seite neu und prüfen Sie das aktive Konto.

Sitzungen enden nach 30 Minuten Inaktivität oder spätestens nach 12 Stunden.
Aktualisierungen im Hintergrund verlängern sie nicht. Speichern Sie Ihre Arbeit, sobald
die Warnung zwei Minuten vor Ablauf erscheint. Melden Sie sich nach dem Update auf jedem
Gerät neu an. Bei einem externen Anbieter bleiben Sie möglicherweise angemeldet.

Nach einer Anmeldung mit Wiederherstellungscode teilt Ihnen openZEV per E-Mail mit, wie viele
Codes übrig sind. Falls Sie sich nicht selbst angemeldet haben, melden Sie andere Geräte
ab, ändern Sie Ihr Passwort, sofern vorhanden, ersetzen Sie die Liste und informieren Sie
Ihren Administrator.

openZEV mailt Ihnen ausserdem bei jeder Änderung Ihrer Kontosicherheit — Passkey oder
Authenticator-App hinzugefügt/entfernt, Wiederherstellungscodes neu generiert,
API-Schlüssel erstellt, externes Konto verknüpft oder getrennt, Passwort geändert
oder Admin-Zurücksetzung der Zwei-Faktor-Authentifizierung bzw. Abmeldung überall. Diese Nachricht
geht immer an Ihre eigene Adresse, nennt Ereignis und Zeitpunkt und lässt sich nicht abschalten.
Wenn eine eintrifft, die Sie nicht ausgelöst haben, ändern Sie Ihr Passwort und informieren Sie
Ihren Administrator.

Bei eigenen Änderungen und Anmeldungen mit einem Wiederherstellungscode enthält die
Nachricht die IP-Adresse, sofern sie bekannt ist.
Bei Änderungen durch einen Administrator wird dessen IP-Adresse weggelassen.

Sitzungen auf anderen Geräten enden auch automatisch, wenn:
- Sie Ihr Passwort ändern (auf dem genutzten Gerät bleiben Sie angemeldet),
- Sie eine E-Mail-Änderung bestätigen oder
- ein Administrator Ihre Zwei-Faktor-Authentifizierung zurücksetzt oder Ihr Konto deaktiviert.

**Abmelden** im Benutzermenü meldet das Konto auf allen Geräten ab, einschliesslich des aktuellen.
Sie müssen sich danach auf allen Geräten erneut anmelden. API-Schlüssel sind separate
Zugangsdaten und bleiben gültig — siehe [API-Schlüssel](16-api-keys.md).

## Fehlerbehebung

### «Kein Zugriff auf [Funktion]» (Berechtigungsfehler)

Bitten Sie einen Admin, **Plattformrolle** und Gemeinschaften unter **Plattform → Konten →
Benutzer** zu prüfen. Stimmt die Rolle nicht, kann er sie dort ändern.

### «Ich sehe andere ZEVs nicht»

**Erwartetes Verhalten:** Sie sehen nur die Gemeinschaften, die Sie verwalten, einsehen oder in
denen Sie teilnehmen — sonst nichts.

**Falls Sie Zugriff brauchen:** Bitten Sie die Verwaltung dieses ZEV (oder einen Admin), Ihnen unter **Konfiguration
→ Einstellungen → Personen & Zugang** Zugriff zu erteilen.

### Eine Person kann sich nicht anmelden

Prüfen Sie unter **Plattform → Konten → Benutzer**, ob das Konto aktiv ist und sich die Person
früher schon angemeldet hat. Wählen Sie bei aktiven Konten die passende Wiederherstellungsmethode:

1. **Teilnehmer-Link.** Bei reinen Teilnehmer-Konten kann eine Verwaltung über **⋯** in der Zeile
   einen Einladungslink senden oder kopieren. Öffnen Sie nach Anmeldung und allfälliger
   Zwei-Faktor-Prüfung **Konto → Sicherheit**. Nutzen Sie **Passwort zurücksetzen** innerhalb von 15
   Minuten zum Ersetzen eines bestehenden Passworts. Nach Ablauf melden Sie sich erneut über den
   Link an. Die gleiche Frist gilt für ein erstes Passwort über **Passwort festlegen**.
2. **E-Mail.** Konten mit Passwort oder eigenständigem Zugriff können auf der Anmeldeseite **Passwort
   vergessen?** nutzen — auch nach Aktivierung ohne gewähltes Passwort. Der Link erfordert
   funktionierenden [E-Mail-Versand](10-email-configuration.md).
3. **Externer Anbieter.** Bei einem externen Konto nutzen Sie die Passwortwiederherstellung des
   Anbieters.
4. **Wiederherstellung durch Betreiber.** Stehen E-Mail und andere Methoden nicht zur Verfügung,
   muss eine Person mit Serverzugriff die Identität des Kontoinhabers prüfen, bevor sie ein neues
   Passwort setzt. Beim Zwei-Container-Quellcode-Build ersetzen Sie `app` durch `backend`:

   ```bash
   docker compose exec app python manage.py recover_password <username>
   ```

   Der Benutzername steht in der Spalte **Konto** der Kontenliste. Diese Aktion setzt ein
   eigenständiges Passwort und meldet bestehende Sitzungen ab. Bei einer offenen Registrierung oder
   Einladung muss das Konto zuerst aktiviert werden. Das Zurücksetzen des Passworts einer anderen
   Person über die Benutzerliste im Django-Admin hat dieselbe Wirkung wie der Befehl.
   Für Ihr eigenes Konto gelangen Sie zum Formular, das Ihr aktuelles Passwort verlangt. Wenn Sie Ihr eigenes Passwort über das
   Django-Admin-Menü ändern, bleibt die aktuelle Admin-Sitzung offen. Diese Aktion und
   `changepassword` beenden die openZEV-Sitzungen und widerrufen Anmeldelinks für Teilnehmer.
   Die bisherigen Anmeldebeschränkungen und eine allfällige Pflicht zur Passwortänderung bleiben bestehen.
   `changepassword` verlängert die Gültigkeitsdauer nicht. Ist das temporäre Passwort
   abgelaufen, prüfen Sie die Identität der Person und verwenden Sie `recover_password`.
5. **Durch Zwei-Faktor ausgesperrt:** siehe [Ausgesperrt?](#ausgesperrt)

## Nächste Schritte

- **Benutzerverwaltung:** Admin-Steuerung unter **Plattform → Konten**
- **ZEV-Einstellungen:** [ZEV-Einrichtung und Konfiguration](02-zev-setup.md)
- **Teilnehmer verwalten:** [Teilnehmer verwalten](03-participant-management.md)
