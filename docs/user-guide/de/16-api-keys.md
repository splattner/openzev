# API-Schlüssel

Verwenden Sie einen API-Schlüssel, um openZEV aus einem Skript aufzurufen, ohne Ihr Passwort zu
speichern oder ein Sitzungs-Token zu erneuern. Jeder Schlüssel hat einen eigenen Namen im Audit-Log
und lässt sich unabhängig widerrufen.

![Tab API-Schlüssel im Konto](../screenshots/16c-account-api-keys.png)

!!! note "Token & Schlüssel"
    **Konto → Token & Schlüssel** listet API-Schlüssel, [Strompreis-Feed-Tokens](23-price-feed.md),
    [Analyse-Tokens](21-analytics-and-grafana.md#analyse-tokens) und
    [Energiedaten-Tokens](20-energy-data.md#daten-selbst-senden-push-oder-datei). Prüfen Sie hier
    Berechtigungen, letzte Nutzung und Ablauf oder widerrufen Sie Zugangsdaten. Wählen Sie einen Typ
    zum Filtern. **Alle** oder **Filter zurücksetzen** stellt die Liste wieder her.

## Schlüssel erstellen

1. Öffnen Sie **Konto → Token & Schlüssel**.
2. Wählen Sie **Neuer API-Schlüssel**.
3. Benennen Sie Skript oder Aufgabe, z. B. `nightly consumption export`.
4. Wählen Sie ein Ablaufdatum. Standard ist ein Jahr.
5. Aktivieren Sie **Nur-Lese-Schlüssel**, wenn das Skript nur liest (siehe unten).
6. Wählen Sie **Schlüssel erstellen**.
7. Bestätigen Sie Ihre Identität mit einem vorhandenen Passkey oder Ihrem Passwort
   und dem gegebenenfalls verlangten zweiten Faktor.

Der Schlüssel wird **einmalig** angezeigt:

```text
ozv_3f9a1c04b7e2_kR8vN2pQ...
```

Kopieren Sie ihn sofort. openZEV speichert nur einen Hash, sodass er nicht erneut angezeigt werden
kann — bei Verlust widerrufen Sie den Schlüssel und erstellen einen neuen.

## Schlüssel verwenden

Senden Sie ihn im Header `Authorization` mit dem Schema `Api-Key`:

```bash
curl -H "Authorization: Api-Key ozv_3f9a1c04b7e2_kR8vN2pQ..." \
     https://your-openzev.example.com/api/v1/zev/zevs/
```

Ein vollständiges Beispiel — die für Sie sichtbaren ZEVs und die Rechnungen eines davon:

```bash
#!/usr/bin/env bash
set -euo pipefail

OPENZEV_URL="https://your-openzev.example.com"
OPENZEV_KEY="ozv_3f9a1c04b7e2_kR8vN2pQ..."

api() {
  curl -sS -H "Authorization: Api-Key ${OPENZEV_KEY}" "${OPENZEV_URL}/api/v1/$1"
}

# Welche ZEVs sieht dieser Schlüssel?
api "zev/zevs/" | jq -r '.results[] | "\(.id)  \(.name)"'

# Rechnungen, auf einen ZEV eingeschränkt
ZEV_ID=$(api "zev/zevs/" | jq -r '.results[0].id')
api "invoices/invoices/" \
  | jq -r --arg zev "$ZEV_ID" \
      '.results[] | select(.zev == $zev) | "\(.invoice_number)  \(.status)  CHF \(.total_chf)"'
```

Beachten Sie, dass die Filterung in `jq` erfolgt, nicht im Query-String. Die Listen-Endpunkte
liefern alles zurück, was Ihr Konto sehen darf, und **ignorieren unbekannte Query-Parameter**, statt
sie abzulehnen — `?zev_id=...` sieht also aus, als würde es funktionieren, liefert aber
stillschweigend ungefilterte Ergebnisse. Filtern Sie clientseitig oder schränken Sie per Seitenabruf
ein.

Antworten sind auf 50 Einträge paginiert (`count`, `next`, `previous`, `results`); folgen Sie
`next`, wenn Sie mehr erwarten.

Ein API-Schlüssel wird auch von einem KI-Assistenten genutzt, um Ihre openZEV-Daten zu lesen — siehe
[KI-Assistenten (MCP)](19-ai-assistants.md), wenn Sie Claude, Cursor oder n8n Fragen zu einem ZEV
stellen möchten, statt die API von Hand aufzurufen.

Für Diagramme beschreibt [Analysen und Grafana](21-analytics-and-grafana.md) den schreibgeschützten
Analyse-Endpunkt und die enger begrenzten Analyse-Tokens, die sich besser für ein Dashboard eignen
als ein Schlüssel mit vollem Kontozugriff.

## Endpunkte finden

Das OpenAPI-Schema unter `/api/schema/` auf Ihrer Installation listet die Endpunkte mit ihren
Anfrage- und Antwortfeldern. Es wird aus dem Code generiert und lässt einige Filter und
Antwortkörper weg. Zum Lesen ist kein Schlüssel nötig. Laden Sie es als JSON herunter (ohne
`?format=json` erhalten Sie YAML):

```bash
curl -fsS -o openzev-schema.json \
     "https://your-openzev.example.com/api/schema/?format=json"

# Alle Endpunkte auflisten
jq -r '.paths | to_entries[] | .key as $path | .value | keys[]
       | ascii_upcase + " " + $path' openzev-schema.json
```

Um Felder zu durchsuchen und Aufrufe auszuprobieren, importieren Sie die Datei auf Ihrem Computer in
einen API-Client, der OpenAPI 3.0 liest. Setzen Sie die Basis-URL des Clients auf Ihre Installation,
z. B. `https://your-openzev.example.com`: Die Datei nennt keinen Server, und ihre Pfade enthalten
bereits `/api/v1/`. Fügen Sie keinen Schlüssel in eine Schema-Anzeige-Website oder in Swagger UI
ein, falls Ihr Betreiber es aktiviert hat: Skripte von Dritten könnten ihn dort verwenden.

## Was ein Schlüssel darf und was nicht

Ein Schlüssel **handelt mit Ihren Berechtigungen**. Der Schlüssel eines Teilnehmers sieht nur dessen
Daten; der Schlüssel einer Verwaltung sieht die ZEVs, auf die sie Zugriff hat. Ein Schlüssel gewährt
nie Rechte, die Sie nicht bereits besitzen.

### Nur-Lese-Schlüssel

Die REST-API lehnt `POST`, `PUT`, `PATCH` und `DELETE` mit einem Nur-Lese-Schlüssel ab
(`403 This API key is read-only.`). Der [MCP-Endpunkt](19-ai-assistants.md) akzeptiert `POST` mit
einem Nur-Lese-Schlüssel, weil alle seine Werkzeuge nur Daten lesen.

Ein Nur-Lese-Schlüssel kann Namen, Adressen, E-Mail-Adressen und Verbrauchsprofile im Bereich Ihres
Kontos offenlegen. Schützen Sie ihn genauso sorgfältig wie einen Export dieser Daten.

### Für Schlüssel gesperrte Endpunkte

Einige Endpunkte verweigern die Schlüssel-Authentifizierung unabhängig von Ihrer Rolle und liefern
`403` mit `This endpoint cannot be used with an API key. Sign in instead.`:

| Endpunkt | Warum |
| --- | --- |
| `auth/token/refresh/` | Ein Schlüssel darf nicht zu einer Browsersitzung hochgestuft werden |
| `auth/me/change-password/`, `auth/me/set-initial-password/`, `auth/me/reset-password/` | Wer Ihren Schlüssel kennt, könnte Sie sonst aus Ihrem Konto aussperren |
| `auth/me/` (PATCH), `auth/me/email-change/` | Nach einer Änderung der E-Mail-Adresse gehen Links zum Zurücksetzen des Passworts an die neue Adresse |
| `auth/me/sessions/revoke/`, `auth/users/<id>/revoke-sessions/` | Niemand soll Sie mit Ihrem Schlüssel abmelden können |
| `auth/users/`-Schreibzugriffe, `auth/users/<id>/impersonate/` | Ein Admin-Schlüssel darf sich nicht als jemand anderes ausgeben |
| `auth/me/api-keys/` | Ein Schlüssel, der neue Schlüssel ausstellen kann, macht den Widerruf sinnlos |
| `auth/me/reauth/` | Nur eine angemeldete Person kann ihre Identität mit vorhandenen Zugangsdaten bestätigen |

Mit einem Admin-Schlüssel mit Schreibzugriff können Sie `zev/zevs/create-with-owner/`
für ein bestehendes Konto verwenden. Beim Erstellen eines **neuen Kontos** erhalten
Sie mit dem Schlüssel `403 reauth_unavailable`. Melden Sie sich als Administrator
an und schliessen Sie den Assistenten im Browser ab.

Die Regel hinter der Liste: Ein Schlüssel darf Zugangsdaten oder Sitzungen nicht berühren. Dadurch
bleibt ein geleakter Schlüssel ein widerrufbares Zugangsmerkmal statt einer dauerhaften
Kontoübernahme.

Lesen bleibt offen, wo es nützlich ist — `GET auth/me/` funktioniert für jeden Schlüssel.
`GET auth/users/` ist die instanzweite Benutzerliste und auf Admin-Schlüssel beschränkt; ein
Nicht-Admin-Schlüssel wird dort abgelehnt.

## Ratenlimits

Für Anfragen mit API-Schlüssel gilt standardmässig ein Limit von **600 Anfragen pro Stunde und
Schlüssel**. Ihr Administrator kann es über `API_KEY_THROTTLE_RATE` ändern. Bei einer
Überschreitung antwortet der Server mit HTTP 429 sowie
`"code": "throttled"` und einer lesbaren `detail`-Meldung.

Dieses allgemeine Limit gilt pro Schlüssel. Audit-Liste und JSON-Export teilen sich standardmässig
ein separates Limit von 60 Anfragen pro Minute und Konto über alle Schlüssel und Browsersitzungen
(`AUDIT_LIST_THROTTLE_RATE`). Browsersitzungen sind vom allgemeinen Schlüssel-Limit ausgenommen.
Für Anmeldung, Registrierung, Token-Erneuerung und Bestätigung sowie für den Start der
OAuth-Anmeldung und das Einlösen des OAuth-Codes gelten eigene Limits pro IP-Adresse
(siehe `AUTH_*_THROTTLE_RATE`).

Kann der Server die Wartezeit schätzen, nennen der Header `Retry-After` und `params.wait_seconds`
dieselbe Sekundenzahl. Warten Sie so lange vor dem nächsten Versuch. Fehlen beide, nutzen Sie die
übliche Verzögerung Ihres Skripts.

## Ablaufdatum

Jeder Schlüssel zeigt sein Ablaufdatum in der Liste und wird in den letzten 14 Tagen als **Läuft
bald ab** markiert. Ein abgelaufener Schlüssel wird wie ein widerrufener mit `401` abgelehnt.

Es gibt keine automatische Verlängerung: Erstellen Sie einen neuen Schlüssel, stellen Sie das Skript
um und widerrufen dann den alten. In dieser Reihenfolge entsteht keine Lücke.

## Schlüssel widerrufen

Wählen Sie **Widerrufen** neben dem Schlüssel. Dies wirkt sofort ab der **nächsten Anfrage** —
nichts ist zwischengespeichert.

Widerrufen Sie einen Schlüssel, wenn:
- das zugehörige Skript ausser Betrieb genommen wird
- er offengelegt worden sein könnte — in ein Repository committet, in ein Ticket kopiert oder im
  Chat gesendet
- eine Person mit Zugriff darauf ausscheidet

Ein Widerruf lässt sich nicht rückgängig machen. Klären Sie deshalb vorher, welche Skripte den
Schlüssel verwenden. Die Spalte **Zuletzt verwendet** zeigt, wann er zuletzt zum Einsatz kam.
Jede weitere Anfrage mit diesem Schlüssel schlägt mit `401` fehl.

### Ein Administrator kann Ihren Schlüssel widerrufen

Unter **Plattform → Konten → Token & Schlüssel** (`/admin/accounts/tokens`) können Admins Inhaber,
Präfix, Bereich, letzte Nutzung und Ablauf jedes Schlüssels einsehen und ihn widerrufen. Das
Audit-Log protokolliert Schlüssel und Admin. Nur Sie können einen Schlüssel für Ihr Konto unter **Konto
→ Token & Schlüssel** erstellen. Ein Schlüssel kann eine Anmeldesitzung überdauern, und Anfragen
werden Ihrem Konto zugerechnet.

### Das Ändern Ihres Passworts widerruft Ihre Schlüssel nicht

Eine Passwortänderung meldet Ihre anderen Browsersitzungen ab, Schlüssel sind jedoch separate
Zugangsdaten. Das ist gewollt, damit ein Routine-Passwortwechsel keine Automatisierung lahmlegt.
Wenn Sie Ihr Passwort ändern, **weil Sie einen unbefugten Zugriff auf Ihr Konto vermuten**,
sollten Sie auch Ihre Schlüssel widerrufen. Wer einen Ihrer Schlüssel kennt, kann ihn auch nach
der Passwortänderung weiterverwenden.

## Audit-Pfad

Audit-Einträge identifizieren die Quelle als **API-Schlüssel** und nennen den Namen des Schlüssels.
Ein Widerruf erhält den Eintrag, sodass vergangene Aktionen nachvollziehbar bleiben.

## Fehlerbehebung

| Symptom | Ursache |
| --- | --- |
| `401 Invalid or expired API key.` | Falscher, widerrufener, abgelaufener oder abgeschnittener Schlüssel; oder das zugehörige Konto wurde deaktiviert. Die Meldung ist in jedem Fall absichtlich identisch. |
| `403 This API key is read-only.` | Der Schlüssel wurde schreibgeschützt erstellt und die Anfrage ist kein `GET`/`HEAD`/`OPTIONS`. Erstellen Sie einen neuen Schlüssel ohne diese Option. |
| `403 This endpoint cannot be used with an API key.` | Siehe [Für Schlüssel gesperrte Endpunkte](#für-schlüssel-gesperrte-endpunkte). |
| `429 Request was throttled.` | Über dem Stundenlimit. Auf `Retry-After` warten oder das Skript verlangsamen. |
| `401` bei einem Schlüssel, der gestern funktionierte | Prüfen Sie das Ablaufdatum. Melden Sie sich nach einer Rechteänderung oder der Einführung der Zwei-Faktor-Pflicht mit zwei Faktoren an. Ersetzen Sie entsprechend markierte Schlüssel und aktualisieren Sie Ihr Skript. |

## Sicherheitshinweise

- **Wie ein Passwort behandeln.** In einer Umgebungsvariable oder einem Secret Store ablegen, nie in
  einer committeten Datei. Das Präfix `ozv_` hilft Secret-Scannern, geleakte Schlüssel zu erkennen.
- **Ein Schlüssel pro Einsatzzweck.** Separate Schlüssel lassen sich einzeln widerrufen, und das
  Audit-Log zeigt, welches Skript was getan hat.
- **Nur-Lese bevorzugen**, wann immer das Skript nur liest.
- **Ablaufdatum setzen**, damit ungenutzte Zugangsdaten automatisch auslaufen.
