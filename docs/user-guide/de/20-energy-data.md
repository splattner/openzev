# Eigene Energiedaten

Ein [Zähler mit Erzeugung dahinter](04-metering-points.md#erzeugung-hinter-dem-zähler) erfasst nur
Überschusseinspeisung und Netzbezug. Den Solarstrom, den Sie direkt verbrauchen, sieht er nicht.
Verbinden Sie Solar Manager oder senden Sie Messwerte aus Ihrem eigenen System, um Produktion,
Verbrauch, Eigenverbrauch und Autarkie zu sehen.

![Statistik Ihres eigenen Systems](../screenshots/24-energy-data-dashboard.png)

!!! note "Nur für die Statistik"
    Für die Abrechnung verwendet openZEV die Messwerte des Netzbetreibers. Fehlende oder falsche
    Werte aus Ihrem eigenen System können keine Rechnung verändern.

Die Funktion ist eingeschaltet, sobald die Plattformadministration den Schlüssel für Integrationen
(`INTEGRATION_ENCRYPTION_KEYS`) eingerichtet hat. Unter **Plattform → Einstellungen → Funktionen**
lässt sie sich mit `supplementary_energy_data_enabled` wieder ausschalten. Solange sie ausgeschaltet
ist, ist nichts vom Folgenden sichtbar.

## Wer was verbinden kann

Was Sie verbinden können, hängt von der **Art der Daten** ab und davon, **wem der Messpunkt zugewiesen ist**.

| Art der Daten | Voraussetzung beim Zähler | Wer verbindet |
|---|---|---|
| **Verlauf** (15-Minuten-Werte, für Produktion und Autarkie) | Ihnen persönlich zugewiesen **und** mit **Erzeugung hinter dem Zähler** markiert | der Inhaber |
| **Live** (aktuelle Werte) | jeder Zähler, der Ihnen persönlich zugewiesen ist, auch ein reiner Verbrauchszähler oder eine Ladestation | der Inhaber |
| **Prognose** (erwartete Produktion) | ein produzierender oder bidirektionaler Zähler, dessen Anlage Dachflächen und einen Gebäudestandort hat (siehe [Produktionsprognose](#produktionsprognose)) | der Inhaber |

Als Inhaber des Zählers können Sie eine persönliche Quelle verbinden oder ihren Schlüssel ändern.
Die Plattformadministration kann dies für Sie tun, Verwalter der Gemeinschaft nicht. Ein Anteil an
einem Gemeinschaftszähler macht Sie nicht zu dessen Inhaber. Bitten Sie für den Verlauf die
Verwaltung, **Erzeugung hinter dem Zähler** zu aktivieren.

Von der Gemeinschaft betriebene Quellen, etwa nicht zugewiesene Zähler und den Netzanschlusspunkt,
verbinden Verwalter unter **Einstellungen → Energiedaten**. Siehe
[Quellen der Gemeinschaft](#quellen-der-gemeinschaft-verwaltung).

| | Inhaber (eigene Quelle) | Verwaltung | Einsicht | Andere Teilnehmer |
|---|---|---|---|---|
| Verbinden, testen, synchronisieren, Schlüssel ersetzen, importieren bei einem **persönlich zugewiesenen** Zähler | ja | nein | nein | nein |
| Verbinden, testen, Schlüssel ersetzen bei einem **von der Gemeinschaft betriebenen** Zähler oder dem Netzanschlusspunkt | – | ja | nein | nein |
| Zustand und Werte sehen | ja | ja | ja (nur lesen) | nein |
| Quelle eines **Teilnehmers** ein- oder ausschalten, ihre Daten löschen oder sie entfernen | ja | ja | nein | nein |
| Quelle eines **Teilnehmers** trennen | ja | nur über die API | nein | nein |

Jeder Messpunkt auf dieser Seite hat zwei Teile. **Zähler des Netzbetreibers** enthält die
Schaltfläche **Zählerdaten ansehen**; sie öffnet das Diagramm der Messwerte, auf denen die
Abrechnung beruht. **Eigene Energiedaten** enthält, was Sie hier verbinden (Verlauf, Live,
Prognose). Diese Daten werden nur angezeigt und für die Statistik verwendet, nie für die Abrechnung;
die Schaltfläche zeigt sie deshalb nicht.

Auch als Verwalter verbinden Sie einen Ihnen persönlich zugewiesenen Messpunkt über
**Meine Messpunkte**. Beim Verbinden der Prognose Ihrer eigenen Anlage führt Sie eine
Schaltfläche zu den Messpunkten, wo Sie Dachflächen und Gebäudestandort eintragen.
Teilnehmer werden gebeten, sich an ihre Verwaltung zu wenden.

Endet Ihre Zuweisung zum Messpunkt, wird die Verbindung automatisch
ausgeschaltet, der Schlüssel gelöscht und nichts Neues mehr gesammelt. Bereits gesammelte Daten
bleiben, bis Sie oder die Verwaltung sie löschen.

## Solar Manager verbinden

![Meine Messpunkte](../screenshots/24-energy-data-metering-points.png)

1. Erstellen Sie in Ihrem Solar-Manager-Konto einen **API-Schlüssel**.
2. Öffnen Sie in openZEV **Meine Messpunkte**. Bei den Messpunkten, die Ihnen persönlich zugewiesen sind, finden
   Sie die Einrichtung der Energiedaten. Für den **Verlauf** muss der Zähler zusätzlich mit *Erzeugung
   hinter dem Zähler* markiert sein; Live-Daten und Prognose brauchen diese Markierung nicht.
3. Wählen Sie beim Messpunkt **Verbinden**.
4. Wählen Sie **Solar Manager**, geben Sie Ihre **Solar-Manager-ID** (3 bis 24 Buchstaben oder
   Ziffern) und den **API-Schlüssel** ein und lesen Sie, wozu Sie Ihre Einwilligung geben.
5. Aktivieren Sie das Kästchen zur Einwilligung und wählen Sie **Verbinden**.

openZEV prüft den Schlüssel bei Solar Manager, **bevor** etwas gespeichert wird. Ein falscher
Schlüssel hinterlässt daher nie eine halb eingerichtete Quelle. Der Schlüssel wird verschlüsselt
gespeichert, nur zum Abrufen Ihrer Daten verwendet und nie wieder angezeigt. Die ersten Daten
treffen innert weniger Minuten ein. Danach ruft openZEV stündlich neue Daten ab und liest die
letzten zwei Tage erneut, um nachträgliche Korrekturen zu übernehmen.

Solar Manager ersetzt Ihren Schlüssel bei jeder Verwendung durch einen neuen, und openZEV speichert
den neuen. Zeigt die Verbindung den Status **Neu verbinden**, funktioniert der Schlüssel nicht mehr
(zum Beispiel, weil Sie ihn widerrufen haben): Wählen Sie die Schaltfläche **Neu verbinden** und
geben Sie einen neuen Schlüssel ein.

### Live-Daten von Solar Manager

Dieselbe Solar-Manager-Verbindung kann auch **Live-Daten** liefern: Wählen Sie beim Verbinden *Live*
(allein oder zusammen mit dem Verlauf), oder nutzen Sie bei einer bestehenden Verbindung **Mit
dieser Quelle auch Live-Daten senden**. Der gespeicherte Schlüssel wird weiterverwendet; Sie
bestätigen nur die Einwilligung für Live-Daten. openZEV liest dann die **aktuelle Leistung** aus
Ihrem Solar-Manager-Konto, aber **nur, solange jemand die Live-Seite des ZEV geöffnet hat** (etwa
alle 30 Sekunden; kurz nachdem die letzte Person sie verlässt, hört es auf). Schaut niemand zu,
belastet das Ihr Konto mit keiner Anfrage. Live-Werte werden angezeigt und nie als Verlauf
gespeichert. Begrenzt Solar Manager die Anfragen, wartet openZEV und versucht es selbst erneut.
Live-Daten eines vom ZEV betriebenen Zählers oder des Netzanschlusspunkts stammen weiterhin aus
einer Push-Quelle: Ein Solar-Manager-Schlüssel gehört zu Ihren persönlichen Zugangsdaten, daher
können Verwalter keinen für Sie verbinden.

### Live-Daten aus Ihrem eigenen System

Ein Zähler, der nur seine aktuelle Leistung meldet, braucht keinen Verlauf: Unter **Meine
Messpunkte** steht in seiner Zeile *Live (jetzt)* und *Nicht verbunden*, mit einer eigenen
Schaltfläche **Verbinden**. Wählen Sie **Eigenes System / Datei**; Ihr System (Home Assistant,
Shelly, ein Skript) sendet dann die aktuelle Leistung mit einem Push-Token, wie unter
[Live-Leistung senden](#live-leistung-senden-push) beschrieben. Kann ein Messpunkt Verlauf und
Live-Daten liefern und ist noch keines von beiden verbunden, richtet eine einzige Schaltfläche **Energiedaten
verbinden** unten in der Karte beides zusammen ein. Fehlt nur eines, gibt es nur **Verbinden** in
dessen Zeile. Live-Daten für Zähler, die niemandem persönlich zugewiesen sind, und für den Netzanschlusspunkt
verbinden Verwalter in den Einstellungen auf dem Tab **Energiedaten** (siehe unten).

### Was gespeichert wird

Vier Werte pro Viertelstunde: **Verbrauch**, **Produktion**, **Netzbezug** und **Netzeinspeisung**,
in kWh. Sonst wird nichts aus Ihrem Solar-Manager-Konto gelesen. openZEV speichert nur Messwerte für den
Zeitraum, in dem Ihnen der Messpunkt persönlich zugewiesen war.

## Daten selbst senden (Push oder Datei)

Verwenden Sie nicht Solar Manager, sondern zum Beispiel Home Assistant, n8n oder ein Skript, wählen
Sie beim Verbinden **Eigenes System / Datei**. Sie erhalten ein **Push-Token**, das **einmal**
angezeigt wird: Kopieren Sie es, bevor Sie **Fertig** wählen. Senden Sie die Daten an die darunter
angezeigten Adressen. **Fertig** schliesst das Fenster und öffnet die neue Quelle. openZEV speichert
nur einen Hash. Verlieren Sie das Token, stellen Sie ein neues aus (**Neues Push-Token**); das alte
funktioniert dann sofort nicht mehr.

Unter **Konto → Token & Schlüssel** können Sie ein neues Token ausstellen oder das
bestehende widerrufen. Bei einem Widerruf bleiben die Quelle und ihre Messwerte erhalten.
Das Gerät benötigt ein neues Token, um wieder Daten zu senden.

Senden Sie Messwerte mit einem HTTP-`POST`:

```bash
curl -X POST "https://your-openzev.example.com/api/v1/metering/supplementary/ingest/" \
  -H "Authorization: Bearer ozs_abcd1234_yourtoken" \
  -H "Content-Type: application/json" \
  -d '{"readings": [
        {"timestamp": "2026-07-01T10:00:00+02:00",
         "consumption_kwh": 0.42, "production_kwh": 1.31,
         "import_kwh": 0.05, "export_kwh": 0.94}
      ]}'
```

Diese Regeln sorgen dafür, dass nichts unbemerkt falsch ist:

- **Ein Messwert pro Viertelstunde**, mit dem Zeitstempel des **Beginns** des Intervalls (`10:00`
  bedeutet 10:00 bis 10:15) auf einer Viertelstundengrenze (`:00`, `:15`, `:30`, `:45`) und mit
  UTC-Offset.
- **kWh in dieser Viertelstunde**, kein fortlaufender Zählerstand und keine Watt. Meldet Ihr System
  einen Zählerstand, der nur steigt, senden Sie die Differenz.
- Keine negativen Werte, keine Zeitstempel in der Zukunft, höchstens 2000 Messwerte pro Anfrage und
  rund 120 Anfragen pro Stunde.
- Senden Sie denselben Zeitstempel erneut, ersetzt der neue Wert den früheren. Eine Wiederholung
  schadet also nicht.
- Ein fehlerhafter Messwert wird einzeln abgelehnt, mit Position und Grund; die gültigen Werte
  derselben Anfrage werden trotzdem gespeichert.

### Beispiel für Home Assistant

Mit einem `utility_meter` pro Wert (Zyklus `quarter-hourly`) kann eine Automation kurz nach Beginn jeder
Viertelstunde die Messwerte der letzten vollständigen Viertelstunde senden. Die Entitätsnamen unten sind Platzhalter für Ihre
eigenen Sensoren:

```yaml
rest_command:
  openzev_push:
    url: "https://your-openzev.example.com/api/v1/metering/supplementary/ingest/"
    method: POST
    headers:
      Authorization: "Bearer ozs_abcd1234_yourtoken"
      Content-Type: "application/json"
    payload: >
      {"readings": [{
        "timestamp": "{{ timestamp }}",
        "consumption_kwh": {{ consumption }}, "production_kwh": {{ production }},
        "import_kwh": {{ import_kwh }}, "export_kwh": {{ export }}
      }]}

automation:
  - alias: Send energy data to openZEV
    trigger:
      - platform: time_pattern
        minutes: "/15"
        seconds: 30
    action:
      - service: rest_command.openzev_push
        data:
          timestamp: >
            {{ (now().replace(second=0, microsecond=0, minute=(now().minute // 15) * 15) - timedelta(minutes=15)).isoformat() }}
          consumption: "{{ state_attr('sensor.house_consumption_quarter_hour', 'last_period') | float(0) }}"
          production: "{{ state_attr('sensor.pv_production_quarter_hour', 'last_period') | float(0) }}"
          import_kwh: "{{ state_attr('sensor.grid_import_quarter_hour', 'last_period') | float(0) }}"
          export: "{{ state_attr('sensor.grid_export_quarter_hour', 'last_period') | float(0) }}"
```

### CSV-Datei hochladen

Für einen einmaligen Import oder um eine Lücke zu füllen, wählen Sie bei der Quelle **CSV
importieren**. Die Spalten lauten:

```text
timestamp,consumption_kwh,production_kwh,import_kwh,export_kwh
2026-07-01T10:00:00+02:00,0.42,1.31,0.05,0.94
```

Benennen Sie jede Spalte eindeutig und geben Sie in jeder Zeile alle fünf Werte an.
Trennen Sie bei Dezimalkommas die Spalten mit Semikolons oder setzen Sie den Wert in einer
kommagetrennten Datei in Anführungszeichen (`"0,25"`). Mit **Datei prüfen** sehen Sie, welche
Zeilen Sie korrigieren müssen, ohne Daten zu importieren. Wählen Sie anschliessend
**Importieren**. openZEV speichert die Messwerte nur, wenn
**alle** Zeilen gültig sind.

## Live-Leistung senden (Push)

Eine Live-Quelle meldet die **aktuelle Leistung** statt kWh pro Viertelstunde. Wählen Sie beim
Verbinden *Live* und **Eigenes System / Datei**; das Push-Token wird einmal angezeigt, genau wie
oben beim Verlauf. Senden Sie alle 10 Sekunden einen Wert (der Server nimmt alle 5 Sekunden einen an
und antwortet mit `429` und einem Header `Retry-After`, wenn Sie schneller sind):

```bash
curl -X POST "https://your-openzev.example.com/api/v1/metering/live/ingest/" \
  -H "Authorization: Bearer ozs_abcd1234_yourtoken" \
  -H "Content-Type: application/json" \
  -d '{"meter_power_w": -3120.5}'
```

- **`meter_power_w`** (Pflicht) ist die Leistung an **Ihrem Zähler in Watt, mit dem Vorzeichen des
  Zählers**: positiv, solange Sie aus dem Netz oder dem ZEV beziehen, **negativ, solange Sie
  einspeisen**. Eine produzierende Anlage sendet also eine negative Zahl, eine Wohnung eine positive
  und ein Haushalt mit PV hinter dem Zähler den Saldo aus beidem. Beim **Netzanschlusspunkt** ist es
  die Nettoleistung dort: positiv, solange der ZEV insgesamt bezieht.
- `timestamp` (optional, mit UTC-Offset) ist der Zeitpunkt der Messung; ohne Angabe gilt die
  Empfangszeit des Servers. Ein Wert, der älter als 60 Sekunden ist, wird abgelehnt. Wird ein Wert
  nicht innert 60 Sekunden erneuert, gilt er auf der Seite als fehlend.
- `production_w` und `consumption_w` (optional, nicht negativ) sind die Bruttowerte Ihres eigenen
  Systems für die Ansicht *Ihr eigenes System*; die Werte des ZEV beruhen nur auf `meter_power_w`.
- Die Werte werden nur kurz für die Kurve des heutigen Tages behalten und **nicht als Verlauf
  gespeichert**. Sie dienen nie der Abrechnung.

### Home Assistant: Leistung senden

Verwenden Sie den Sensor, der die Leistung an Ihrem Zähler in Watt zeigt, positiv für Bezug, negativ
für Einspeisung (der Name unten ist ein Platzhalter). Die Bedingung überspringt einen Takt, solange
der Sensor nicht verfügbar ist; eine Lücke erscheint so als Lücke statt als null:

```yaml
rest_command:
  openzev_live:
    url: "https://your-openzev.example.com/api/v1/metering/live/ingest/"
    method: POST
    headers:
      Authorization: "Bearer ozs_abcd1234_yourtoken"
      Content-Type: "application/json"
    payload: '{"meter_power_w": {{ power }}}'

automation:
  - alias: Send live power to openZEV
    trigger:
      - platform: time_pattern
        seconds: "/10"
    condition:
      - condition: template
        value_template: "{{ states('sensor.grid_power') | is_number }}"
    action:
      - service: rest_command.openzev_live
        data:
          power: "{{ states('sensor.grid_power') | float }}"
```

### Shelly (Gen2 und neuer): Leistung per Skript senden

Öffnen Sie auf einem Shelly Pro 3EM **Scripts**, erstellen Sie ein Skript, fügen Sie Folgendes ein
und aktivieren Sie *Run on startup*. Das Skript liest alle 10 Sekunden die gesamte Wirkleistung des
Zählers (positiv für Bezug, negativ für Einspeisung):

```javascript
let URL = "https://your-openzev.example.com/api/v1/metering/live/ingest/";
let TOKEN = "ozs_abcd1234_yourtoken";

Timer.set(10000, true, function () {
  let em = Shelly.getComponentStatus("em:0");
  if (!em || typeof em.total_act_power !== "number") {
    return; // nothing to report: send nothing rather than a zero
  }
  Shelly.call("HTTP.Request", {
    method: "POST",
    url: URL,
    headers: { "Authorization": "Bearer " + TOKEN, "Content-Type": "application/json" },
    body: JSON.stringify({ meter_power_w: em.total_act_power }),
    timeout: 5,
  });
});
```

Andere Geräte melden denselben Wert unter einem anderen Namen: Bei einem Shelly EM Gen3 oder Pro EM
ist es `em1:0` mit `act_power`, bei einem Plug oder Pro 1PM `switch:0` mit `apower` (ein
Verbraucher, nie negativ). Prüfen Sie das Vorzeichen einmal: Läuft die Anlage und sonst nichts, muss
der Wert negativ sein. Ist es umgekehrt, senden Sie `-em.total_act_power`. Der Shelly braucht
`https` mit einem öffentlichen Zertifikat, wie openZEV es ausliefert.

## Daten auslesen: Automatisierungen

Um ein Gerät bei überschüssiger Leistung einzuschalten, lesen Sie die eigene Live-Ansicht mit einem
[persönlichen API-Schlüssel](16-api-keys.md) (ein **Nur-Lese-Schlüssel** genügt):

```bash
curl -H "Authorization: Api-Key ozv_3f9a1c04b7e2_kR8vN2pQ..." \
     https://your-openzev.example.com/api/v1/metering/live/me/
```

```json
{"zevs": [{
  "zev_id": "…", "zev_name": "ZEV Sonnenhof", "tier": "exact", "as_of": "2026-11-03T11:02:10Z",
  "production_w": 8000.0, "surplus_w": 3000.0, "local_share_pct": 100.0,
  "own_consumption_w": 1200.0, "own_local_w": 1200.0,
  "forecast_next_peak": {"from": "2026-11-03T10:00:00Z", "to": "2026-11-03T14:00:00Z", "peak_w": 7900.0}
}]}
```

Sie erhalten einen Eintrag pro ZEV, an dem Sie teilnehmen. `surplus_w`, `local_share_pct` und
`own_local_w` sind `null`, ausser `tier` ist `exact`; `production_w` ist bei `tier` `none` ebenfalls
`null`. Behandeln Sie eine fehlende Zahl nicht als null Watt: **Prüfen Sie `tier`**.
`forecast_next_peak` ist das nächste Zeitfenster mit der höchsten erwarteten Produktion, ohne
Prognose `null`. Ein Schlüssel darf 720 Anfragen pro Stunde stellen; alle 30 Sekunden reicht völlig.

### Home Assistant: Überschuss lesen

```yaml
rest:
  - resource: https://your-openzev.example.com/api/v1/metering/live/me/
    scan_interval: 30
    headers:
      Authorization: "Api-Key ozv_3f9a1c04b7e2_kR8vN2pQ..."
    sensor:
      - name: openZEV surplus
        unique_id: openzev_surplus
        value_template: "{{ value_json.zevs[0].surplus_w }}"
        unit_of_measurement: W
        device_class: power
        json_attributes_path: "$.zevs[0]"
        json_attributes: [tier, local_share_pct, production_w, own_local_w, forecast_next_peak, as_of]
```

Der Sensor ist `unknown`, solange der Überschuss nicht exakt bekannt ist. Eine Automation, die die
Waschmaschine startet oder das Auto lädt, soll daher einen `numeric_state`-Trigger auf dem Sensor
verwenden, zum Beispiel über 2000 W während zwei Minuten, und
`state_attr('sensor.openzev_surplus', 'tier') == 'exact'` prüfen. In n8n verwenden Sie einen
HTTP-Request-Node mit demselben Header. Verwalter und Einsicht-Rollen können dasselbe einen
[KI-Assistenten](19-ai-assistants.md) fragen (Werkzeug `live_energy`).

## Was Sie sehen

### Mein Energiesystem

Alles, was Ihre eigenen Geräte melden, finden Sie auf der Seite **Mein Energiesystem** in der
Seitenleiste. Für Verwalter und Einsicht-Rollen heisst dieselbe Seite **Live-Energie**: Sie sehen
dort die ganze Gemeinschaft und wählen für die Ansichten des eigenen Systems eine Person. Ihr
Dashboard (für Verwalter **Energiebilanz**) zeigt weiterhin die offiziellen Werte des Netzbetreibers
und verweist nur auf diese Seite, mit einem Link auf denselben Zeitraum.

Zuoberst steht **Jetzt**: was Ihre Gemeinschaft in diesem Moment produziert und verbraucht, live von
Ihren Geräten gemessen und nie für die Abrechnung verwendet. Haben Sie eine Live-Quelle, kommen Ihr
eigener Verbrauch und Ihre Produktion zuerst, mit der Angabe, wie viel davon lokal war und wie viel
aus dem Netz kam oder ins Netz ging. Es folgen **ZEV-Produktion**, **ZEV-Verbrauch**, **Jetzt
übrig** und **Lokalanteil** des ZEV, alle als Kacheln in einer Reihe (auf schmalen Bildschirmen
umbrochen). Ist der Verbrauch des ZEV nicht bekannt, sagt die Kachel in einem Hinweis hinter dem
Info-Symbol, dass der Verbrauch der übrigen Teilnehmer unbekannt ist. Nichts wird geschätzt: Ein
Zähler, der nichts meldet, fehlt einfach. Meldet Ihre eigene Quelle nichts mehr, weist unter **Jetzt**
eine Warnung darauf hin, mit einem Link zu **Meine Messpunkte**, wo Sie die Verbindung prüfen
können. Gibt es keine Live-Quelle, können Verwalter mit Schreibzugriff die Energiedaten in den
Einstellungen der Gemeinschaft öffnen. Teilnehmer können eine Quelle verbinden, wenn ihnen
in dieser Gemeinschaft ein geeigneter Messpunkt ohne Live-Quelle zugewiesen ist.
Ist schon eine Live-Quelle verbunden, prüfen Sie diese unter **Meine Messpunkte**.

Verwalter und Einsicht-Rollen erhalten zusätzlich **Live-Werte pro Messpunkt**: eine Tabelle (auf
dem Smartphone eine kleine Karte pro Messpunkt) mit Leistung, Alter des Werts und Zustand. Die
Leistung steht in Worten da (*6.2 kW erzeugt*, *2.0 kW ins Netz*), nicht mit dem Minuszeichen des
Zählers. Die Tabelle ist immer geöffnet. Bei einem Messpunkt der Gemeinschaft ohne Quelle
können Verwalter mit Schreibzugriff **Verbinden** wählen. Bei einem persönlichen Messpunkt
steht, wer die Quelle verbinden kann.

Darunter wählen Sie die Ansicht mit den Tabs **Heute**, **Morgen** (wenn es dafür eine Prognose
gibt), **7 Tage** und **Periode** (die Abrechnungsperiode, mit der üblichen Periodenauswahl).
Teilnehmer ohne Anlage hinter dem Zähler sehen **Heute** und, wenn eine Prognose vorliegt,
auch **Morgen**.

Verwalter und Einsicht-Rollen wählen über den Tabs die Person, deren System sie sehen möchten.
Verwalter, die selbst mit einer verbundenen Quelle oder einem Live-Zähler teilnehmen, sehen zuerst
ihre eigenen Daten. Ist die Person aus einem gespeicherten Link nicht mehr in der Liste, wählen
Sie eine andere aus, um deren Messwerte zu sehen.

Hat die Gemeinschaft keine Quelle, die Verlauf, Live-Werte oder Prognose liefern könnte,
gibt es weder Tabs noch Auswahl, sondern nur den Hinweis, wie Sie eine verbinden. Betrachten
Verwalter eine andere Person, sprechen Diagramm und Hinweise von dieser Person statt von «Ihnen».

**Heute** zeichnet Ihren eigenen Verbrauch (und bei einer PV-Anlage die Produktion) in einer Linie:
bis zur letzten Synchronisierung aus dem **Verlauf** Ihrer Quelle (durchgezogene Linie), danach aus **Live**-Werten
(gestrichelte Linie). Eine Markierung zeigt den Übergang. Wo beide keinen Wert haben, hat die Linie
eine Lücke; nichts wird geschätzt. Die Summen des ZEV im selben Diagramm sind nur live. Gibt es eine
Produktionsprognose, erscheint die erwartete Produktion als ein Balken pro Stunde (wie bei **Morgen**),
und der höchste erwartete Wert des Tages steht über dem Diagramm. Ist Ihre eigene Linie viel kleiner
als jene des ZEV, erhält sie rechts eine eigene Achse, die in der Legende genannt wird. **7 Tage**
und **Periode** zeigen die unten beschriebene Karte. Auf schmalen Bildschirmen lässt das
7-Tage-Diagramm einige Datumsangaben weg, damit es lesbar bleibt.

Mit einer verbundenen Quelle zeigt die Karte **Ihr eigenes System** Produktion, Verbrauch,
Eigenverbrauch, Netzbezug und Netzeinspeisung, Ihre Quoten **Autarkie** und **Eigenverbrauch** sowie
ein Diagramm. Sie nennt immer den Zeitraum und weist darauf hin, dass die Werte **von Ihrem eigenen
System gemeldet** und nicht am Zähler abgelesen sind.

- **Autarkie** — der Anteil Ihres Verbrauchs, der nicht aus dem Netz stammt: eins minus Netzbezug
  geteilt durch Verbrauch.
- **Eigenverbrauch** — der Anteil Ihrer Produktion, den Sie direkt genutzt haben.

Beide werden nur aus den Zahlen Ihres eigenen Systems berechnet, sodass Zähler und Nenner des Bruchs
gleich gemessen sind. Der Stromzähler dient nur zur *Kontrolle*.

Das **24-Stunden-Verbrauchsprofil** unter den Karten erhält eine gestrichelte Linie **Verbrauch
(eigenes System)** mit dem durchschnittlichen Verbrauch Ihres eigenen Systems pro Stunde des Tages,
neben den am Zähler gemessenen Balken. Ein Hinweis unter dem Diagramm erklärt, dass Ihr eigenes
System die Linie meldet. Wie die Quoten erscheint sie nur bei genügend Daten im Zeitraum.

Das Badge **Überschussmessung** erklärt, woher die Werte stammen: Ohne verbundene Quelle steht dort,
dass sich keine Quote anzeigen lässt; mit einer Quelle, dass der Zähler nur Überschuss und Netzbezug
misst und Verbrauch, Produktion und Quote aus Ihrem eigenen System stammen.

### Lücken erscheinen als Striche, nicht als tiefe Quoten

Standardmässig zeigt openZEV Quoten nur, wenn mindestens **95 %** der erwarteten Viertelstundenwerte
vorhanden sind. Gezählt werden nur Intervalle im Zeitraum der Quelle, in denen Ihnen der Zähler
persönlich zugewiesen war. Unterhalb dieser Schwelle sehen Sie **—** mit einer Erklärung. Die Energiesummen
bleiben sichtbar.

### Berichte und Abrechnungen der Gemeinschaft

- Die **Energiebilanz** der Verwaltung zeigt dieselbe Quote in der Teilnehmer-Tabelle, mit einem
  Info-Symbol markiert. Die Spalten **Verbrauch** und **Produktion/Export** behalten den Zählerwert
  und zeigen bei genügend Daten darunter einen zweiten Wert (**Eigenes System: x kWh**, ebenfalls
  mit Info-Symbol). Der Balken zeigt die Aufteilung des gemessenen Verbrauchs. Der Prozentsatz stammt aus dem
  eigenen System der Person und kann daher vom ZEV-Anteil des Balkens abweichen. Wählen Sie eine
  Person, erscheint die Linie ihres eigenen Systems im 24-Stunden-Profil. Die vollständige Karte
  finden Sie unter **Live-Energie** (für Teilnehmer **Mein Energiesystem**); das Dashboard verlinkt
  darauf. Bei Verwaltern, die selbst teilnehmen, ist die eigene Zeile mit **Sie** markiert. Ein
  erneuter Klick auf eine Zeile hebt die Auswahl auf.
- Der **Jahresbericht** zeigt die Quote pro Person. Im Dashboard und im Jahresbericht
  erklärt ein Hinweis unter der Tabelle, welche Werte aus den eigenen Systemen der
  Teilnehmer stammen.
- Das PDF der **Jahresabrechnung** zeigt Ihre Autarkie für jeden Monat mit genügend Daten, für die
  übrigen **—**, und den Hinweis, dass die Werte aus Ihrem eigenen System stammen.
- Die [Werkzeuge für KI-Assistenten](19-ai-assistants.md) liefern die Quoten als
  `gross_self_sufficiency_pct` und `gross_self_consumption_pct`.

## Produktionsprognose

openZEV schätzt, wann die Produktion heute und morgen in Schweizer Zeit am höchsten ist. Eine hohe
Produktion bedeutet nicht zwingend einen Überschuss. Prognosen haben keinen Einfluss auf die
Abrechnung.

Richten Sie die folgenden drei Punkte ein.

1. **Dachflächen** der Anlage: Leistung (kWp), Neigung und Ausrichtung. Öffnen Sie in der
   Messpunktliste das Menü des produzierenden Messpunkts und wählen Sie **Dachflächen**. Eine Anlage
   auf einem Ost- und einem Westdach hat zwei. Die Ausrichtung ist 0 für Süden, 90 für Westen, -90
   für Osten und 180 für Norden. Jede Fläche hat eine Schaltfläche zum Bearbeiten (Stift) und eine
   zum Löschen (Papierkorb); vor dem Löschen werden Sie um Bestätigung gebeten.
2. **Der Standort des Gebäudes.** Geben Sie Breiten- und Längengrad in den Gebäudeeinstellungen ein
   oder wählen Sie **Aus Adresse ermitteln** für eine
   [externe Abfrage](14-admin-console.md#datenschutz). Fehlt der Standort, verlinkt der Dialog der
   Dachflächen auf das Gebäude.
3. **Eine Prognosequelle** am produzierenden Messpunkt: **Prognose verbinden** nutzt den kostenlosen
   öffentlichen Dienst forecast.solar, ohne Anmeldung. Gesendet werden nur der auf etwa einen
   Kilometer gerundete Standort sowie Leistung, Neigung und Ausrichtung der Dachflächen. Hat die
   Anlage bereits eine Verbindung zu Solar Manager, können Sie stattdessen dessen Prognose
   einschalten (**Auch die Solar-Manager-Prognose nutzen**).

Bei vom ZEV betriebenen Anlagen verbinden Verwalter die Prognose. Teilnehmer verbinden sie für einen
Zähler, der ihnen persönlich zugewiesen ist. Dachflächen und Standort trägt die Verwaltung ein. Nach dem Verbinden wird
die Prognose stündlich abgerufen. **Morgen** erscheint auf der Seite, sobald es dafür eine Prognose
gibt.

## Stimmen die Werte mit dem Zähler überein?

![Zustand der Quelle mit Zählervergleich](../screenshots/24-energy-data-status.png)

Nach jeder Synchronisierung vergleicht openZEV Ihre Einspeisung und Ihren Bezug mit dem Zähler des
Netzbetreibers, und zwar für die neuesten Tage, die in beiden vorhanden sind. Das ist nur eine
Kontrolle — massgebend ist immer der Zähler, und nichts wird korrigiert. Das Ergebnis steht bei der
Quelle:

- **Stimmt mit dem Zähler überein** — die Abweichungen bei Bezug und Einspeisung liegen höchstens
  beim eingestellten Grenzwert (standardmässig 10 %). Es wurde keine Zeitverschiebung erkannt.
- **Weicht vom Zähler ab** — mindestens eine Abweichung überschreitet den Grenzwert oder die
  Zeitstempel scheinen verschoben. Prüfen Sie, ob Ihr Push-Client Wh statt kWh gesendet hat.
- **Die Zeitstempel scheinen verschoben** — Ihre Werte passen eine oder zwei Viertelstunden früher
  oder später besser zum Zähler. Meist wurden Beginn und Ende des Intervalls verwechselt.
- **Zu wenig zum Vergleichen** — weniger als zwei Tage sind in beiden vorhanden, zum Beispiel weil
  die Zählerdaten noch nicht importiert wurden.

## Quelle öffnen

Wählen Sie unter **Meine Messpunkte** eine Quelle auf der Karte eines Zählers (oder **Öffnen** unter **Meine
Verbindungen**; dieser Abschnitt erscheint ab zwei Verbindungen), öffnen sich ihre Details **neben
den Karten**. Auf schmalen Bildschirmen ersetzen sie die Karten, bis Sie sie mit dem X oder der
Zurück-Schaltfläche des Browsers schliessen. Die Karte der geöffneten Quelle ist umrandet. Die
Adresse merkt sich die Auswahl; ein Neuladen oder ein geteilter Link öffnet dieselbe Quelle. Die
Details zeigen einen Block pro Datenart der Quelle (Verlauf, Live, Prognose), die wichtigste
Schaltfläche (**Jetzt synchronisieren**, oder **Neu verbinden**, wenn der Schlüssel nicht mehr
funktioniert) und ein Menü **⋯** mit dem Rest: Verbindung testen, Schlüssel ersetzen, neues
Push-Token ausstellen, eine Datenart ein- oder ausschalten, trennen, Daten löschen oder die Quelle
entfernen. Solar-Manager-ID, Token und Adressen zum Senden stehen unter **Technische Angaben**.
Solange eine Quelle funktioniert, ist nichts farbig; nur ein Problem, etwa eine verstummte Quelle,
wird farbig angezeigt. Haben Sie einen neuen Solar-Manager-Schlüssel eingegeben und nicht
gespeichert, fragt openZEV beim Schliessen nach. Nach dem Verbinden öffnet sich eine Quelle dort von
selbst.

## Quellen der Gemeinschaft (Verwaltung)

Die Messpunktliste zeigt nichts zu Energiedaten. Was die Verwaltung betreut, steht in den **Einstellungen**
auf dem Tab **Energiedaten**: alle Quellen der Gemeinschaft in einer Liste, der Netzanschlusspunkt
zuerst, mit Inhaber und gelieferten Daten. Solange eine Quelle funktioniert, ist nichts farbig; bei
einer verstummten oder fehlerhaften Quelle steht das Problem in roter Schrift. Wählen Sie eine
Quelle, um ihre Details neben der Liste zu öffnen.

Sind Live-Daten aktiviert und ist ein Anschluss verfügbar, können Verwalter mit
Schreibzugriff **Quelle verbinden** wählen. Für einen Ihnen persönlich zugewiesenen
Messpunkt öffnen Sie **Meine Messpunkte**.

Der Tab erscheint nur, solange die Funktion Energiedaten eingeschaltet ist; ohne sie zeigen die
Einstellungen sechs Tabs. Ein leerer Tab mit Anleitung würde nicht helfen, denn nur die
Plattformadministration kann die Funktion einschalten (**Plattform → Einstellungen → Funktionen**).

- **Eigene Quellen Ihrer Gemeinschaft.** Gibt es nur eine Möglichkeit, zeigt **Quelle verbinden**
  sie direkt an. Bei mehreren wählen Sie den Netzanschlusspunkt oder einen Messpunkt, der
  niemandem persönlich zugewiesen ist, etwa für den Allgemeinstrom. Wählen Sie dann je nach
  Verfügbarkeit Live-Daten oder eine Produktionsprognose. Hat ein anderer Verwalter die Quelle
  inzwischen verbunden, sehen Sie mit **Zurück** die verbleibenden Möglichkeiten.
  Kopieren Sie bei einer neuen Push-Quelle das Token, bevor Sie **Fertig** wählen. Es wird nur
  einmal angezeigt. Sie haben dieselben Möglichkeiten wie Teilnehmer bei ihrer eigenen Quelle.
- **Quelle eines Teilnehmers.** Sie sehen den Zustand und können die Quelle **ausschalten** (oder
  wieder einschalten), **ihre Daten löschen** oder sie **entfernen**. Die Verbindung testen, den
  Schlüssel ersetzen oder ein neues Push-Token ausstellen können Sie nicht. Über die API können
  Verwalter die Quelle auch trennen. Dies löscht den gespeicherten Schlüssel oder das Token und
  behält die Messwerte. Ist Ihnen der Zähler selbst zugewiesen, verweisen die Details auf **Meine
  Messpunkte**.
- **Einsicht-Rollen** sehen Liste und Zustand, ohne Aktionen.

## Trennen, löschen, entfernen

| Aktion | Stoppt neue Daten | Löscht Daten | Behält die Verbindung |
|---|---|---|---|
| **Trennen** | ja | nein (sie zählen weiterhin für die Statistik) | nein (Schlüssel und Token werden gelöscht) |
| **Daten löschen** | nein | ja, alle Messwerte | ja |
| **Quelle entfernen** | ja | ja, alle Messwerte | nein |

Jede Aktion verlangt eine Bestätigung. Sind mehrere Aktionen verfügbar, stehen diese in den Details
der Quelle im letzten Abschnitt von **⋯**. Ist **Quelle entfernen** die einzige Aktion, hat sie eine
eigene Schaltfläche.

Eine verknüpfte Quelle verhindert das Löschen von Teilnehmern.
[Werden die Kontaktdaten nach dem Austritt entfernt](03-participant-management.md#kontaktdaten-nach-austritt-entfernen),
werden die Quellen der Person getrennt und ihre Messwerte behalten. Sie können diese Quellen danach
nicht mehr neu verbinden und kein neues Push-Token ausstellen. Verwalter können die Daten weiterhin
löschen oder eine Quelle separat entfernen. Der Zähler und seine frühere Zuweisung bleiben erfasst.

## Fehlerbehebung

**Bei meinem Messpunkt fehlt die Schaltfläche «Verbinden».** Die Funktion ist ausgeschaltet, oder
der Messpunkt ist Ihnen nicht persönlich zugewiesen. Ein Anteil an einem Gemeinschaftszähler zählt
nicht als persönliche Zuweisung. Für **Live**-Daten genügt die persönliche Zuweisung. Für den
**Verlauf** (Produktion und Autarkie) muss der Zähler zusätzlich mit *Erzeugung
hinter dem Zähler* markiert sein. Diese Markierung können nur Verwalter setzen; wenden Sie sich an
sie (**Meine Messpunkte** weist unter den Zählern ebenfalls darauf hin). Einen Zähler, der niemandem
persönlich zugewiesen ist, verbindet die Verwaltung in den **Einstellungen** auf dem Tab **Energiedaten**.

**Der Schlüssel wird beim Verbinden nicht akzeptiert.** Der Schlüssel oder die Solar-Manager-ID ist
falsch. Gemeint ist die ID Ihrer Installation, nicht Ihr Anmeldename.

**Live-Daten von Solar Manager zeigen «Keine Daten».** Werte werden nur abgerufen, solange jemand
die Live-Seite geöffnet hat. Öffnen Sie sie und warten Sie eine halbe Minute. Zeigt die Verbindung
den Status **Neu verbinden**, funktioniert der Schlüssel weder für den Verlauf noch für Live-Daten:
Wählen Sie **Neu verbinden** und geben Sie einen neuen Schlüssel ein. **Verbindung testen** liest
einen aktuellen Leistungswert, um die Verbindung zu prüfen.

**Ein Push an den Live-Endpunkt ergibt `429`.** Sie senden häufiger als alle 5 Sekunden oder aus
mehreren Skripten mit demselben Token. Senden Sie alle 10 Sekunden von einer Stelle aus. `403`
bedeutet, dass die Quelle ausgeschaltet ist oder der Zähler nicht mehr Ihnen zugewiesen ist. `400`
mit dem Hinweis, der Wert sei älter als 60 Sekunden, bedeutet, dass die Uhr des Geräts falsch geht.

**Der Server meldet, dass der Schlüssel nicht gespeichert werden kann.** Die Plattformadministration
hat den Schlüssel für Integrationen (`INTEGRATION_ENCRYPTION_KEYS`) nicht eingerichtet. Push und
Dateiimport funktionieren trotzdem.

**Die Quote bleibt ein Strich.** Prüfen Sie *Daten von–bis* bei der Quelle. Fehlen Messwerte, füllen
Sie die Lücken mit **Jetzt synchronisieren** oder **CSV importieren**.

**«Jetzt synchronisieren» verlangt, zu warten.** Erlaubt ist eine manuelle Synchronisierung alle
fünf Minuten; die stündliche läuft ohnehin.

## Nächste Schritte

- [Messpunkte](04-metering-points.md) — Erzeugung hinter dem Zähler markieren
- [Messdatenanalyse](06-metering-analysis.md) — Diagramme und Ansicht Datenqualität
- [Rollen und Berechtigungen](11-roles-and-permissions.md)
