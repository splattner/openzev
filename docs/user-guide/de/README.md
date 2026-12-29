# openZEV Benutzerhandbuch

## Erste Schritte

- **[openZEV installieren](01-getting-started.md)** — Demo- und Produktivinstallation (Docker Compose,
  Kubernetes), erstes Admin-Konto anlegen und Demo-Konten
- **[Rollen und Berechtigungen](11-roles-and-permissions.md)** — Plattformrollen und Zugriff je
  Gemeinschaft verstehen
- **[Benachrichtigungen](22-notifications.md)** — Welche Ereignisse unter der Glocke erscheinen und
  wie lange sie dort bleiben

## Planung

- **[vZEV-Wirtschaftlichkeitsrechner](13-feasibility-calculator.md)** — Einsparungen, Amortisation,
  Rendite und Aufteilung zwischen Produzenten und Verbrauchern vor der ZEV-Gründung schätzen

## ZEV-Gemeinschaft einrichten

- **[ZEV-Einrichtung und Konfiguration](02-zev-setup.md)** — Ihren ersten ZEV anlegen und
  konfigurieren
- **[Teilnehmer verwalten](03-participant-management.md)** — Mitglieder der Gemeinschaft hinzufügen,
  bearbeiten und verwalten
- **[Messpunkte](04-metering-points.md)** — Typen, Konfiguration und Validierung

## Betrieb und Datenverwaltung

- **[Messdaten importieren](05-metering-import.md)** — CSV-/Excel- und SDAT-CH-Importabläufe
- **[Messdatenanalyse](06-metering-analysis.md)** — Diagramme, Filter und Datenqualitätsprüfungen
- **[Tarifkonfiguration](07-tariff-configuration.md)** — Tarife, Tarifperioden und Preise einrichten
  oder vom Netzbetreiber importieren

## Abrechnung und Rechnungen

- **[So funktionieren Energieaufteilung und Abrechnung](08-billing-allocation-explained.md)** —
  Nachvollziehen, wie jeder Messwert in eine Rechnung einfliesst
- **[Rechnungsverwaltung](09-invoice-management.md)** — Lebenszyklus, PDF-Erstellung,
  Nachverfolgung, Zugangslinks für Teilnehmer, verrechnete Stromkosten, Jahresabrechnungen und
  Steuerübersichten
- **[E-Mail-Konfiguration](10-email-configuration.md)** — Vorlagen, Versand und erneuter Versand

## Verwaltung

- **[Plattformverwaltung](14-admin-console.md)** — Gemeinschaften, Konten, regionale Einstellungen,
  MWST, Vorlagen und Feature-Flags verwalten
- **[ZEV-Export und -Import](17-zev-transfer.md)** — Eine ganze Gemeinschaft als Archiv zwischen
  Instanzen verschieben
- **[Sicherungen](18-backups.md)** — Die Instanz oder eine einzelne Gemeinschaft lokal oder auf S3
  sichern, verschlüsselt und überprüfbar

## Automatisierung

- **[API-Schlüssel](16-api-keys.md)** — Langlebige Zugangsdaten für API-Aufrufe aus Skripten
- **[Eigene Energiedaten](20-energy-data.md)** — Solar Manager verbinden oder eigene Anlagendaten
  senden, damit eine PV-Anlage hinter dem Zähler ihre echte Autarkie zeigt
- **[Analysen und Grafana](21-analytics-and-grafana.md)** (Beta) — Messdaten (lokal, Netz,
  Einspeisung) aus Grafana, einer Tabellenkalkulation oder einem Skript abrufen, begrenzt auf Ihre
  Berechtigungen
- **[Strompreis-Feed](23-price-feed.md)** — evcc, Home Assistant oder ein anderes Gerät mit den
  Preisen pro kWh der Gemeinschaft verbinden
- **[KI-Assistenten (MCP)](19-ai-assistants.md)** — Claude Code, Codex, n8n oder einen anderen
  kompatiblen MCP-Client verbinden, um Ihre openZEV-Daten abzufragen

## Referenz

- **[Fehlerbehebung](12-troubleshooting.md)** — Häufige Probleme und Lösungen
- **[Glossar](15-glossary.md)** — Begriffe und Konzepte in openZEV

## Navigation in der Oberfläche

Ihr Zugriff kann sich je nach Gemeinschaft unterscheiden. Details finden Sie unter
[Rollen und Berechtigungen](11-roles-and-permissions.md).

- **Administratoren** verwalten Konten, Plattformeinstellungen und alle Gemeinschaften.
- **Verwalter** (**Verwaltung**) verwalten Teilnehmer, Messwerte, Tarife und die Abrechnung in ihren
  Gemeinschaften.
- **Einsicht (nur lesen)** erlaubt das Ansehen von Gemeinschaftsdaten ohne Änderungen.
- **Teilnehmer** können ihre eigenen Messwerte prüfen und zugestellte Rechnungen unter **Meine
  Dokumente** herunterladen.
