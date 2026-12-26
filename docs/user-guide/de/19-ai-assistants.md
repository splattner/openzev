# KI-Assistenten verbinden

Fragen Sie einen KI-Assistenten über das [Model Context Protocol](https://modelcontextprotocol.io)
(MCP) nach Abrechnungsbereitschaft, Rechnungsänderungen oder Importfehlern. openZEV unterstützt
reine Leseabfragen von Clients wie Claude Code, Claude Desktop, Codex, Cursor und n8n. Die Werkzeuge
halten sich an Ihre Berechtigungen in den Gemeinschaften, und openZEV protokolliert ihre Aufrufe im
Audit-Log.

## Hinweis zum Datenschutz

Ihr Assistent kann Namen von Teilnehmern, Verbrauch, Rechnungsbeträge und Audit-Verlauf an den
Anbieter seines Modells senden, möglicherweise ins Ausland. Prüfen Sie, wo der Anbieter Daten
bearbeitet und ob Ihre Gemeinschaft damit einverstanden ist, bevor Sie MCP aktivieren oder einen
Schlüssel weitergeben.

## Funktion aktivieren

Ein Administrator muss die Funktion zuerst einschalten — standardmässig ist sie ausgeschaltet:

1. Öffnen Sie **Plattform → Einstellungen → Funktionen**.
2. Aktivieren Sie `mcp_server_enabled`.

Solange die Funktion ausgeschaltet ist, existiert der MCP-Endpunkt für alle Aufrufer nicht (`404`,
ob angemeldet oder nicht).

## Schlüssel für den Assistenten erstellen

1. Öffnen Sie **Konto → Token & Schlüssel → Neuer API-Schlüssel**.
2. Geben Sie dem Schlüssel einen aussagekräftigen Namen wie `claude-code-mcp` und ein Ablaufdatum.
3. Aktivieren Sie **Nur-Lese-Schlüssel**. Damit funktionieren alle MCP-Werkzeuge, während der
   Schlüssel in der übrigen API eingeschränkt ist.
4. Wählen Sie **Schlüssel erstellen** und kopieren Sie den Wert. openZEV zeigt ihn nur einmal.

Nur Admins und Konten, die eine Gemeinschaft verwalten oder einsehen, können den MCP-Endpunkt
verwenden. Der Schlüssel eines reinen Teilnehmer-Kontos wird mit `403` abgelehnt.

## Client verbinden

Der Endpunkt lautet `https://<your-openzev-host>/api/v1/mcp/` und verwendet den MCP-Transport *Streamable
HTTP*. Senden Sie den Schlüssel als Bearer-Token.

### Claude Code

```bash
claude mcp add --transport http openzev \
  https://your-openzev.example.com/api/v1/mcp/ \
  --header "Authorization: Bearer ozv_3f9a1c04b7e2_kR8vN2pQ..."
```

### Allgemeine MCP-Client-Konfiguration

Die meisten Desktop-Clients (Claude Desktop über eine lokale HTTP-zu-stdio-Brücke, Cursor usw.)
erwarten einen JSON-Block mit dem Namen des Servers:

```json
{
  "mcpServers": {
    "openzev": {
      "url": "https://your-openzev.example.com/api/v1/mcp/",
      "headers": {
        "Authorization": "Bearer ozv_3f9a1c04b7e2_kR8vN2pQ..."
      }
    }
  }
}
```

### n8n

Fügen Sie einen Node **MCP Client** hinzu. Wählen Sie unter **Server Transport** die Option
*Streamable HTTP*. Geben Sie unter **MCP Endpoint URL** `https://your-openzev.example.com/api/v1/mcp/`
ein. Wählen Sie unter **Authentication** die Authentifizierung per Header mit dem Wert
`Authorization: Bearer ozv_3f9a1c04b7e2_kR8vN2pQ...`.

Die Bezeichnungen können je nach n8n-Version variieren.

## Was Sie fragen können

Stellen Sie Ihre Frage in Alltagssprache. Der Assistent kann diese Werkzeuge verwenden:

| Werkzeug | Beantwortet |
| --- | --- |
| `list_zevs` | Welche ZEVs kann ich sehen? (zuerst aufrufen, um die ID eines ZEV zu erhalten) |
| `list_participants` | Wer gehört seit wann zu diesem ZEV, und welche Messpunkte sind zugewiesen? Das Werkzeug liefert Namen, Zeiträume, Teilnehmer-IDs, Zuweisungen, Zähler-IDs und Zählertypen. Es zeigt auch, ob ein Konto besteht und wie weit die Einrichtung fortgeschritten ist. E-Mail-Adressen, Postadressen, Telefonnummern und IBANs bleiben ausgeschlossen. |
| `period_readiness` | Lässt sich diese Abrechnungsperiode verrechnen, und was steht dem im Weg? |
| `find_invoices` | Welche Rechnungen passen zu dieser Person, Periode oder diesem Status? |
| `explain_invoice` | Eine Rechnung in ihre Positionen aufschlüsseln und mit der vorherigen Rechnung derselben Person vergleichen |
| `import_triage` | Was ist bei den letzten Messdatenimporten passiert, und was ging schief? |
| `consumption_summary` | Verbrauch, Produktion und Eigenverbrauch über einen Zeitraum, nach Monat, Tag oder Stunde (stundenweise für höchstens eine Woche). Für den gesamten ZEV zeigt die Auswertung zusätzlich für jeden aufgeführten Teilnehmer, wie viel Strom er verbraucht hat und wie viel davon aus dem ZEV stammte |
| `consumption_profile` | Der durchschnittliche Tag einer Person: wie viel sie in jeder Stunde verbraucht und wie viel davon aus dem Solarstrom des ZEV stammt |
| `data_gaps` | Bei welchen Messpunkten fehlen Messwerte, und wo? |
| `live_energy` | Was der ZEV gerade produziert und verbraucht, wie viel übrig ist, welche Messpunkte Werte liefern und wann die Produktion voraussichtlich am höchsten ist (nur bei eingeschalteten Live-Energiedaten; Richtwerte, nie für die Abrechnung) |
| `audit_query` | Wer hat wann was getan? |

Fragen Sie zum Beispiel: «Ist Q2 für den ZEV Sonnenhof bereit zur Abrechnung?», «Warum ist die
Rechnung OZV-00013 höher als im letzten Quartal?» oder «Welche Zähler haben in den letzten 30 Tagen
Lücken?»

## Grenzen

- **Nur lesen.** Der Assistent kann keine Daten ändern und keine Rechnungen freigeben oder
  versenden.
- **Zusammengefasster Verbrauch.** Die Werkzeuge fassen Messwerte nach Monat, Tag oder Stunde
  zusammen. Stundenwerte gibt es für höchstens eine Woche. Die einzelnen 15-Minuten-Messwerte sind
  nicht verfügbar.
- **API-Schlüssel erforderlich.** Der Client muss einen API-Schlüssel im Header `Authorization`
  unterstützen (`Bearer` oder `Api-Key`). Clients, die nur OAuth beherrschen, können sich nicht
  verbinden.
- **Begrenzte Ergebnislisten.** Die Rechnungssuche nach Namen prüft die 500 neuesten Rechnungen.
  Für ältere Rechnungen grenzen Sie den Zeitraum ein oder geben die Teilnehmer-ID an.
  Bei Importen prüft der Assistent die 250 neuesten Importe über alle für Sie sichtbaren
  Gemeinschaften hinweg. Meldet er Teilergebnisse, prüfen Sie den
  [Importverlauf](05-metering-import.md) auch dann, wenn er keine Probleme gefunden hat.

## Zugriff widerrufen

Wählen Sie **Konto → Token & Schlüssel → Widerrufen**. Der Assistent verliert den Zugriff bei der
nächsten Anfrage.
[Auch ein Admin kann den Schlüssel widerrufen](16-api-keys.md#ein-administrator-kann-ihren-schlüssel-widerrufen).

## Audit-Pfad

openZEV protokolliert das Werkzeug, die Argumente, das Präfix des Schlüssels und, sofern bekannt,
die Gemeinschaft. Suchen Sie im Audit-Log der Plattform nach **Abfrage durch KI-Assistent** mit der
Quelle **KI-Assistent**. Admins können unter **Technische Filter** nach `mcp.tool.call` filtern. Sie
können den Assistenten das Log auch mit `audit_query` prüfen lassen.

## Fehlerbehebung

| Symptom | Ursache |
| --- | --- |
| `404` am Endpunkt | Bitten Sie einen Administrator, `mcp_server_enabled` zu prüfen. |
| `401` | Der Schlüssel fehlt, ist falsch, widerrufen oder abgelaufen. Die Ursachen sind dieselben wie bei jedem API-Schlüssel — siehe [API-Schlüssel → Fehlerbehebung](16-api-keys.md#fehlerbehebung). |
| `403` | Das Konto des Schlüssels verwaltet oder sieht keine Gemeinschaft ein (es nimmt zum Beispiel nur teil), oder der Zugriff wurde entzogen. Nur Admins, Verwalter und Einsicht-Rollen können MCP verwenden. |
| Der Assistent meldet «Permission denied» oder «not found» | Prüfen Sie die ID der Gemeinschaft oder Rechnung und Ihren Zugriff auf diese Gemeinschaft. |
| Antworten wirken veraltet | Bitten Sie den Assistenten, das Werkzeug erneut aufzurufen — MCP-Aufrufe lesen immer die aktuellen Daten, ohne eigenen Zwischenspeicher. |
