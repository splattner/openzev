# Analysedaten und Grafana

!!! warning "Beta"
    Spalten, Abfragelimits, Token-Einrichtung und das Beispiel-Dashboard können sich ändern. Lesen
    Sie bei einem Upgrade die Versionshinweise und melden Sie Probleme im
    [Issue-Tracker](https://github.com/splattner/openzev/issues/1058).

Über den schreibgeschützten Endpunkt für **Analyse-Zeitreihen** verbinden Sie Grafana, eine
Tabellenkalkulation oder ein Skript. openZEV wendet Ihre Berechtigungen an und teilt Messwerte in
Lokalenergie, Netzenergie und Einspeisung auf.
[Direkte Datenbankverbindungen](#grafana-direkt-auf-der-datenbank-nicht-unterstützt) werden nicht
unterstützt.

## Aufbau der Daten

Jede Zeile umfasst ein Zeitintervall und eine Richtung, gruppiert nach Messpunkt, Teilnehmer/in oder
ZEV.

| Spalte | Bedeutung |
| --- | --- |
| `bucket_start` | Beginn des Intervalls, Schweizer Zeit mit Offset (`2026-06-10T12:00:00+02:00`) |
| `metering_point` | Messpunkt-ID (nur bei Gruppierung nach Messpunkt) |
| `participant`, `participant_id` | Wem die Energie zugerechnet wird |
| `direction` | `in` ist Verbrauch, `out` ist Produktion |
| `total_kwh` | Energie im Intervall |
| `local_kwh` | `in`: durch die eigene Produktion der Gemeinschaft gedeckt. `out`: innerhalb der Gemeinschaft genutzt |
| `grid_kwh` | nur `in`: aus dem Netz bezogen |
| `feed_in_kwh` | nur `out`: ins Netz eingespeist |
| `source` | `metering` |

Bei stündlichem Verbrauch pro Teilnehmer oder ZEV enthält JSON zusätzlich
`hourly_load_coverage`. Verwenden Sie für die mittlere Stundenleistung nur
Zeilen mit `complete`. `partial` kennzeichnet lückenhafte oder überlappende
Intervalle. Wählen Sie bei Tagessummen Tage oder längere Zeitintervalle. Fehlt ein
Zähler ganz, kann die Leistung trotzdem zu tief erscheinen.

Tage, Wochen, Monate und Jahre folgen dem Schweizer Kalender; die Tage der Zeitumstellung haben
daher 23 oder 25 Stunden. Ein von der ganzen Gemeinschaft geteilter Zähler (Allgemeinstrom, nach
Gewicht zugeteilt) wird genau wie auf den Rechnungen nach Gewicht auf die Teilnehmer aufgeteilt.

## Wer was sieht

- **Admins, Verwalter und Einsicht-Rollen** eines ZEV sehen alle Zeilen dieses ZEV.
- **Teilnehmer** sehen nur ihre eigenen Zeilen. Ein Anteil an einem Zähler, der einer Nachbarin oder
  einem Nachbarn zugewiesen ist, zählt zu ihrem Verbrauch, der Zähler wird aber nicht genannt.
- **Summen für den ganzen ZEV** (`group_by=zev`) erhalten Teilnehmer nur, wenn die Gemeinschaft an
  jedem Tag des Zeitraums den Datenschutz-Schwellenwert erreicht. So kann ein Haushalt in einer
  Gemeinschaft mit zwei Mitgliedern den Verbrauch des anderen nicht durch Subtraktion ermitteln.

Der Schwellenwert liegt standardmässig bei fünf Teilnehmern. Admins können ihn unter **Plattform →
Einstellungen → Sicherheit → Datenschutz bei Analysen** anpassen. Bleibt das Feld leer, gilt
`ANALYTICS_MIN_PARTICIPANTS_FOR_ZEV_AGGREGATE`. Das Minimum ist drei.

Daten Ihres eigenen Systems hinter dem Zähler (siehe [Eigene Energiedaten](20-energy-data.md))
gehören nicht zu diesem Datensatz.

## Limits

- `insufficient_resolution` (422) bedeutet, dass das Zeitraster kürzer als
  ein Messintervall ist. Wählen Sie bei Tageswerten mindestens einen Tag.
- `inconsistent_readings` (422) bedeutet, dass keine verlässliche Aufteilung
  möglich ist. Prüfen Sie negative Werte und Zuordnungen. Alle Zähler müssen
  pro Schweizer Kalendertag dasselbe Messintervall verwenden. Bei Tageswerten
  muss auch der Startzeitpunkt übereinstimmen.

Die Werte werden erst bei der Abfrage berechnet. Deshalb ist jede Anfrage begrenzt:

| Granularität | Längster Zeitraum |
| --- | --- |
| 15 Minuten | 14 Tage |
| Stunde | 100 Tage |
| Tag | 400 Tage |
| Woche, Monat, Jahr | 10 Jahre |

Standardmässig lehnt openZEV Anfragen ab, die mehr als 300'000 Messwerte des ZEV umfassen oder mehr
als 200'000 Zeilen liefern würden. Bei 15-Minuten-Intervallen erreichen 25 Zähler mit einem Messwert
pro Intervall das erste Limit nach rund vier Monaten. Fragen Sie in diesem Fall kürzere Zeiträume
ab, auch für Monats- oder Jahresdiagramme.

## Daten mit Ihrem Konto oder einem API-Schlüssel lesen

Verwenden Sie Ihre normale Anmeldung oder einen [API-Schlüssel](16-api-keys.md) (ein
Nur-Lese-Schlüssel genügt):

```bash
curl -H "Authorization: Api-Key ozv_3f9a1c04b7e2_kR8vN2pQ..." \
  "https://your-openzev.example.com/api/v1/analytics/series/?zev=<zev-id>&from=2026-01-01&to=2026-12-31&granularity=month&group_by=zev&direction=in"
```

Mit `&format=csv` erhalten Sie eine CSV-Datei, zum Beispiel für eine Tabellenkalkulation.

| Parameter | Werte |
| --- | --- |
| `zev` | die ID des ZEV (siehe `GET /api/v1/zev/zevs/`) |
| `from`, `to` | erster und letzter Tag, `YYYY-MM-DD` |
| `granularity` | `15min`, `hour`, `day` (Standard), `week`, `month`, `year` |
| `group_by` | `metering_point` (Standard), `participant`, `zev` |
| `direction` | `in` oder `out`; ohne Angabe beide |
| `participant`, `metering_point` | nur diese Zeilen (IDs) |

## Analyse-Tokens

Sobald die Zwei-Faktor-Pflicht für erweiterte Rechte gilt, melden Sie sich mit
zwei Faktoren an und ersetzen Sie Tokens für ganze Gemeinschaften oder andere
Teilnehmer. Aktualisieren Sie das Token auch im Dashboard. Ein Token für die
eigene aktive Teilnahme bleibt gültig. Beim Zurücksetzen der Faktoren werden
Analyse-Tokens aus Zwei-Faktor-Anmeldungen widerrufen.

Ein API-Schlüssel hat dieselben Rechte wie Ihr ganzes Konto. Erstellen Sie für ein Werkzeug, das nur
Diagramme zeichnet, stattdessen ein **Analyse-Token**. Es kann nur diesen einen Endpunkt für einen
ZEV (oder einen Teilnehmer darin) lesen, läuft ab und lässt sich einzeln widerrufen.

![Tab «Token & Schlüssel» mit einem Analyse-Token](../screenshots/16c-account-api-keys.png)

Ein Administrator schaltet zuerst unter **Plattform → Einstellungen → Funktionen** die
Analyse-Tokens ein, weil Daten mit einem Token openZEV verlassen und dorthin gelangen, wo das
Werkzeug läuft.

Öffnen Sie **Konto → Token & Schlüssel → Neues Analyse-Token**, geben Sie einen Namen ein und wählen
Sie, was das Token lesen darf (eine ganze Gemeinschaft, die Sie einsehen können, oder nur Ihre
eigenen Daten darin), sowie ein Ablaufdatum. Admins können jede Gemeinschaft wählen. Das Token wird **einmal**
angezeigt:

```text
oza_3f9a1c04b7e2_kR8vN2pQ...
```

Kopieren Sie es sofort; openZEV speichert nur einen Hash. Verwenden Sie es als Bearer-Token:

```bash
curl -H "Authorization: Bearer oza_3f9a1c04b7e2_kR8vN2pQ..." \
  "https://your-openzev.example.com/api/v1/analytics/series/?from=2026-06-01&to=2026-06-30"
```

Das Token bestimmt den ZEV; den Parameter `zev` können Sie weglassen. Ihre eigenen Tokens sehen und
widerrufen Sie unter **Konto → Token & Schlüssel** oder über `GET /api/v1/analytics/tokens/` und
`DELETE /api/v1/analytics/tokens/<id>/`. Admins können alle Tokens sehen und widerrufen. Erstellung
und Widerruf stehen im Audit-Log. Ein Token funktioniert nicht mehr, wenn die Person, die es
erstellt hat, den nötigen Zugriff auf die Gemeinschaft oder die Teilnahme verliert.

## Grafana

1. Installieren Sie die
   [Infinity-Datenquelle](https://grafana.com/grafana/plugins/yesoreyeram-infinity-datasource/)
   (`GF_INSTALL_PLUGINS=yesoreyeram-infinity-datasource`).
2. Erstellen Sie ein Analyse-Token wie oben beschrieben.
3. Fügen Sie die Datenquelle hinzu. Provisionieren Sie sie entweder aus
   [`deploy/grafana/provisioning/datasources/openzev.yaml`](https://github.com/splattner/openzev/blob/main/deploy/grafana/provisioning/datasources/openzev.yaml)
   (setzen Sie `OPENZEV_URL` und `OPENZEV_ANALYTICS_TOKEN` in der Umgebung von Grafana), oder
   erfassen Sie sie in der Oberfläche: Authentifizierung **Bearer token** und Ihre openZEV-Adresse
   unter **Allowed hosts**.
4. Importieren Sie das Beispiel-Dashboard
   [`deploy/grafana/dashboards/openzev-analytics.json`](https://github.com/splattner/openzev/blob/main/deploy/grafana/dashboards/openzev-analytics.json)
   und setzen Sie die Variable `baseUrl` auf Ihre Adresse, oder provisionieren Sie den ganzen Ordner
   `deploy/grafana/`.

Die Monatsdiagramme zu Autarkie und Verbrauch pro Teilnehmer folgen dem Zeitraum des Dashboards. Das
Stundendiagramm vergleicht Lokal- und Netzenergie der **letzten 7 Tage**. Legen Sie beide Daten
ausdrücklich fest, verwenden alle drei Diagramme diesen Zeitraum. Das
[Limit für Stundenwerte](#limits) beträgt **100 Tage**, erster und letzter Tag eingeschlossen.

Um ein bereits importiertes Dashboard anzupassen, setzen Sie beim Stundendiagramm **Query options →
Relative time** auf `7d`. Bei einem provisionierten Dashboard ergänzen Sie `"timeFrom": "7d"` bei
Panel 3 in der JSON-Quelldatei.

Wählen Sie für eigene Panels den Abfragetyp **JSON**, die Quelle **URL** und als **Root selector**
`results`. Fragen Sie `https://your-openzev.example.com/api/v1/analytics/series/` mit `from` =
`${__from:date:YYYY-MM-DD}`, `to` = `${__to:date:YYYY-MM-DD}` sowie `granularity`, `group_by` und
`direction` ab. Grafana formatiert Daten in der Zeitzone Ihres Browsers. openZEV liest sie als
Schweizer Kalendertage.

Ordnen Sie `bucket_start` als Spalte vom Typ **Timestamp** und die kWh-Spalten als **Number** zu.
Für eine Linie pro Teilnehmer wenden Sie *Partition by values* auf `participant` an.

### Grafana direkt auf der Datenbank (nicht unterstützt)

Ein direkter PostgreSQL-Zugriff umgeht die Berechtigungen der Gemeinschaften in openZEV. Zudem
berechnet erst die API die Aufteilung in Lokal- und Netzenergie und gruppiert Messwerte nach dem
Schweizer Kalender. Verwenden Sie für beides den Analyse-Endpunkt.

## Datenschutz

Jede Diagrammabfrage sendet Ihre Daten an das abfragende Werkzeug. Bei Grafana ist das Ihr eigener
Server oder Grafana Cloud — prüfen Sie, wo Ihre Installation läuft, bevor Sie einen ZEV mit
Verbrauchsdaten anderer Personen verbinden.
