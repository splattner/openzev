# openZEV User Guide

## Getting Started

- **[Getting Started](01-getting-started.md)** — Demo and production installation (Docker Compose, Kubernetes), creating the first admin account, and demo accounts
- **[Roles and Permissions](11-roles-and-permissions.md)** — Understand platform roles and access to each community
- **[Notifications](22-notifications.md)** — See which events appear under the bell and how long they stay there

## Planning

- **[vZEV Feasibility Calculator](13-feasibility-calculator.md)** — Estimate savings, payback, ROI, and the producer/consumer split before founding a ZEV

## Setting Up Your ZEV Community

- **[ZEV Setup and Configuration](02-zev-setup.md)** — Create and configure your first ZEV
- **[Managing Participants](03-participant-management.md)** — Add, edit, and manage community members
- **[Metering Points](04-metering-points.md)** — Types, configuration, and validation

## Operations and Data Management

- **[Metering Imports](05-metering-import.md)** — CSV/Excel and SDAT-CH import workflows
- **[Metering Analysis](06-metering-analysis.md)** — Charting, filtering, and data quality checks
- **[Tariff Configuration](07-tariff-configuration.md)** — Set up tariffs, periods, and pricing, or import them from your grid operator

## Billing and Invoicing

- **[How Energy Allocation and Billing Work](08-billing-allocation-explained.md)** — Check how each meter reading contributes to an invoice
- **[Invoice Management](09-invoice-management.md)** — Lifecycle, PDF generation, tracking, participant access links, billed electricity costs, annual statements and tax overviews
- **[Email Configuration](10-email-configuration.md)** — Templates, delivery, and resend behavior

## Administration

- **[Platform Administration](14-admin-console.md)** — Manage communities, accounts, regional settings, VAT, templates and feature flags
- **[ZEV Export and Import](17-zev-transfer.md)** — Move a whole community between instances as an archive
- **[Backups](18-backups.md)** — Back up the instance or one community to local or S3 storage, encrypted and verifiable

## Automation

- **[API Keys](16-api-keys.md)** — Long-lived credentials for calling the API from a script
- **[Your Own Energy Data](20-energy-data.md)** — Connect Solar Manager or push your own system's data so a PV system behind the meter shows its real self-sufficiency
- **[Analytics and Grafana](21-analytics-and-grafana.md)** (beta) — Read your metering data (local, grid, feed-in) from Grafana, a spreadsheet or a script, scoped to what you may see
- **[Electricity Price Feed](23-price-feed.md)** — Connect evcc, Home Assistant or another device to the community’s prices per kWh
- **[AI Assistants (MCP)](19-ai-assistants.md)** — Connect Claude Code, Codex, n8n or another compatible MCP client to query your openZEV data

## Reference

- **[Troubleshooting](12-troubleshooting.md)** — Common issues and solutions
- **[Glossary](15-glossary.md)** — Terms and concepts used in openZEV

## Navigating the Interface

Your access can differ between communities. See [Roles and Permissions](11-roles-and-permissions.md) for details.

- **Admins** manage accounts, platform settings and all communities.
- **Managers** manage participants, readings, tariffs and billing in their communities.
- **Viewers** can inspect community data without changing it.
- **Participants** can review their own readings and download delivered invoices from **My documents**.
