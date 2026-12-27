# Strompreise für evcc und Home Assistant

openZEV liefert aktuelle und kommende Strompreise an externe Werkzeuge. Jedes Token liest die Preise **einer
Gemeinschaft**. Es kann weder Zähler auslesen noch Einstellungen ändern.

Bei einem [festen Produzentenanteil](07-tariff-configuration.md#fester-produzentenanteil) braucht
`component=local` den Netzpreis, die Grundvergütung für die Einspeisung und alle Zuschläge, die der
Tarif einbezieht. Solange ein Quartalspreis nicht veröffentlicht ist, kann die lokale Prognose leer
bleiben.

## Gerät verbinden

1. Bitten Sie einen Administrator, **price_feed_enabled** unter **Plattform → Einstellungen →
   Funktionen** zu aktivieren. Damit können Mitglieder **jeder aktiven Gemeinschaft** Tokens
   ausstellen.
2. Öffnen Sie **Konto → Token & Schlüssel → Neues Preisfeed-Token**. Benennen Sie die Verbindung,
   wählen Sie Ihre Gemeinschaft und ein Ablaufdatum und klicken Sie auf **Token erstellen**.
3. Kopieren Sie das Token, solange es sichtbar ist. Verwenden Sie pro Werkzeug ein eigenes Token und
   halten Sie es geheim. Senden Sie es über HTTPS im Header `Authorization`. Schreiben Sie es nie in
   eine URL und geben Sie keine Konfiguration weiter, die es enthält.
4. Ersetzen Sie unten die Platzhalter für Host und Token. Verwenden Sie das vollständige Token samt
   Präfix `ozp_`.

Mit **Widerrufen** auf demselben Tab trennen Sie ein Werkzeug. Auch ein Administrator kann ein Token
widerrufen. Die nächste Anfrage schlägt fehl, wenn das Token abläuft, Ihr Zugriff endet oder der
Administrator die Gemeinschaft oder den Feed deaktiviert. Ersetzen Sie ein verlorenes oder bekannt
gewordenes Token und widerrufen Sie das alte.

## evcc

Fügen Sie diese
[benutzerdefinierten Tarife](https://docs.evcc.io/de/reference/configuration/tariffs/) in Ihre
evcc-Konfiguration ein. Verwenden Sie für beide Tarife dasselbe evcc-Token. Lassen Sie `feedin` weg,
wenn Sie keinen Einspeisetarif haben. **Behalten Sie die jq-Zeile bei**, damit evcc jeden `price`
als `value` liest. Ein fehlender `value` kann als null erscheinen.

```yaml
tariffs:
  currency: CHF
  grid:
    type: custom
    interval: 15m  # Prognose alle 15 Minuten aktualisieren
    forecast:
      source: http
      jq: 'map({start, end, value: .price}) | tostring'
      uri: "https://openzev.example.org/api/v1/price-feed/series/?component=grid&vat=incl&resolution=15m"
      headers:
        - Authorization: "Bearer ozp_REPLACE_ME"
  feedin:
    type: custom
    interval: 15m  # Prognose alle 15 Minuten aktualisieren
    forecast:
      source: http
      jq: 'map({start, end, value: .price}) | tostring'
      uri: "https://openzev.example.org/api/v1/price-feed/series/?component=feed_in&vat=incl&resolution=15m"
      headers:
        - Authorization: "Bearer ozp_REPLACE_ME"
```

Die Option `resolution=15m` liefert nur volle Viertelstunden mit einem einheitlichen Preis. Ändert
sich der Preis um 12:05, erhält evcc für 12:00–12:15 keinen Preis. Ohne diese Option können kürzere
Intervalle verhindern, dass evcc die Prognose lädt.

Führen Sie `evcc tariff` aus und vergleichen Sie ein veröffentlichtes Intervall mit openZEV. Beide
Werte sind in CHF pro kWh. Prüfen Sie, ob die benötigten Stunden vorhanden sind: evcc kann eine
leere oder unvollständige Prognose laden, ohne einen Fehler zu melden. Erfassen Sie bei diesen
Tarifen keine zusätzlichen Steuern und Abgaben, sonst werden sie doppelt gezählt.

## Home Assistant

Stellen Sie die Währung von Home Assistant auf **CHF**. Speichern Sie den Header in `secrets.yaml`.

```yaml
openzev_price_header: "Bearer ozp_REPLACE_ME"
```

Fügen Sie in `configuration.yaml` einen
[REST-Sensor](https://www.home-assistant.io/integrations/rest/) hinzu. Haben Sie bereits eine
`rest`-Liste, hängen Sie diesen Eintrag an.

```yaml
rest:
  - resource: "https://openzev.example.org/api/v1/price-feed/current/?component=grid&vat=incl"
    headers:
      Authorization: !secret openzev_price_header
    scan_interval: 60
    sensor:
      - name: "openZEV grid price"
        unique_id: openzev_grid_price
        unit_of_measurement: "CHF/kWh"
        value_template: "{{ value_json.price | default(none) if value_json is defined else none }}"
```

1. Laden Sie unter **Einstellungen → Werkzeuge → YAML** die **REST-Entitäten und -Benachrichtigungsdienste**
   neu oder starten Sie Home Assistant neu. Prüfen Sie unter **Einstellungen → Werkzeuge →
   Zustände** (in älteren Versionen **Entwicklerwerkzeuge → Zustände**), ob
   `sensor.openzev_grid_price` einen Zahlenwert mit der Einheit `CHF/kWh` zeigt.
2. Öffnen Sie **Einstellungen → Dashboards → Energie** und dort den Tab **Strom**. Wählen Sie **Netzanschluss
   hinzufügen** oder bearbeiten Sie einen bestehenden Netzanschluss. Wählen Sie unter **Aus dem Netz
   bezogene Energie** Ihren bestehenden kWh-Zähler.
3. Wählen Sie unter **Kostenerfassung** die Option **Eine Entität mit dem aktuellen Preis
   verwenden** und dann den neuen Sensor **openZEV grid price**. Speichern Sie.
4. Für die Einspeisung fügen Sie einen zweiten REST-Eintrag mit `component=feed_in`, einem anderen
   Namen und einer eigenen `unique_id` hinzu. Wählen Sie unter **Einspeisevergütung** die Option **Eine
   Entität mit der aktuellen Vergütung verwenden** und dann diesen Sensor.

Antwortet openZEV wegen eines fehlenden Preises mit HTTP 404, zeigt der Sensor `unknown`, und das
Energie-Dashboard meldet bis zur nächsten erfolgreichen Abfrage möglicherweise einen nicht
numerischen Preis. Behalten Sie das Abfrageintervall von einer Minute bei, um das Limit des Tokens
nicht zu überschreiten.

Ein Netzpreis an einem Zähler, der auch Lokalenergie erfasst, ergibt nur eine Schätzung Ihrer
Kosten. Die tatsächliche Aufteilung für die Abrechnung bestimmt openZEV.

## Preise und Verfügbarkeit

- `component=grid` (Standard) ist der Bezugspreis, `local` der Energiepreis der Gemeinschaft und
  `feed_in` die Einspeisevergütung. Eine negative Einspeisevergütung bedeutet, dass Einspeisen Geld
  kostet.
- Das Total summiert alle geltenden Tarife pro kWh, einschliesslich Tarifperioden, Prozentsätzen,
  Gebühren und Abgaben. Fixgebühren und einmalige Zusatzkosten sind nicht enthalten. Die Preise
  gelten für die ganze Gemeinschaft.
- `vat=incl` (Standard) wendet die MWST-Regeln der Gemeinschaft für den jeweiligen Schweizer
  Kalendertag an. `vat=excl` verwendet die erfassten Preise vor der MWST-Anpassung. Wegen der
  Rundung und des MWST-Satzes am Ende der Abrechnungsperiode kann die endgültige Rechnung abweichen.
- `GET /api/v1/price-feed/current/` liefert `price`, `unit`, `valid_from`, `valid_until`,
  `component` und `vat`. Mit `?format=plain` erhalten Sie nur die Zahl. Ist kein aktueller Preis
  verfügbar, lautet die Antwort HTTP 404.
- `GET /api/v1/price-feed/series/` liefert eine flache Liste von Einträgen mit `start`, `end` und
  numerischem `price`. Sie beginnt bei der aktuellen Viertelstunde und umfasst standardmässig 48
  Stunden. Für einen Schweizer Kalendertag verwenden Sie `?from=2026-10-25&to=2026-10-26`. Das Ende
  ist nicht eingeschlossen. Zeitstempel mit Offset funktionieren ebenfalls. Kodieren Sie ein
  Pluszeichen als `%2B`. Das Limit beträgt 168 tatsächlich verstrichene Stunden. Teilen Sie eine
  Anfrage über sieben Tage auf, wenn sie die Zeitumstellung im Herbst enthält.
- Nicht veröffentlichte Preise werden weggelassen. Eine Reihe mit Lücken ergibt trotzdem HTTP 200
  mit `X-Price-Feed-Complete: false`, sogar bei einer leeren Liste. Auch ein noch nicht
  veröffentlichter Quartals-Referenzpreis kann dazu führen, dass Einspeisepreise fehlen. Vermeiden
  Sie Automatisierungen, die einen unbekannten Preis durch null ersetzen.
- HTTP 401 bedeutet, dass das Token oder der zugehörige Zugriff nicht mehr gültig ist. HTTP 429
  bedeutet, dass das Werkzeug seltener abfragen soll. Das Standardlimit beträgt 240 Anfragen pro
  Stunde und Token über beide Endpunkte zusammen.
