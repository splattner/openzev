# Guida utente di openZEV

Le schermate mostrano l’interfaccia in tedesco. Nelle istruzioni trova i nomi delle funzioni
in italiano.

## Primi passi

- **[Installare openZEV](01-getting-started.md)** — Installazione della demo e dell’ambiente di produzione
  (Docker Compose, Kubernetes), primo account amministratore e account demo
- **[Ruoli e autorizzazioni](11-roles-and-permissions.md)** — Ruoli sulla piattaforma e diritti
  di accesso alle singole comunità
- **[Notifiche](22-notifications.md)** — Eventi segnalati dalla campanella e durata di conservazione
  delle notifiche

## Pianificazione

- **[Calcolatore di fattibilità RCPv](13-feasibility-calculator.md)** — Stima del risparmio, del tempo
  di ammortamento, del rendimento e della ripartizione dei benefici tra produttori e consumatori
  prima di costituire un RCP

## Configurazione della comunità

- **[Configurazione del RCP](02-zev-setup.md)** — Creazione e configurazione del suo primo RCP
- **[Gestione dei partecipanti](03-participant-management.md)** — Aggiunta, modifica e gestione dei
  membri della comunità
- **[Punti di misura](04-metering-points.md)** — Tipi, configurazione e convalida

## Esercizio e gestione dei dati

- **[Importazione dei dati di misura](05-metering-import.md)** — Importazione da CSV, Excel e SDAT-CH
- **[Analisi dei dati di misura](06-metering-analysis.md)** — Grafici, filtri e controlli della qualità dei dati
- **[Configurazione delle tariffe](07-tariff-configuration.md)** — Impostazione di tariffe, periodi
  e prezzi o importazione dal gestore di rete

## Fatturazione

- **[Ripartizione dell’energia e fatturazione](08-billing-allocation-explained.md)** — Come ogni
  lettura del contatore contribuisce all’importo della fattura
- **[Gestione delle fatture](09-invoice-management.md)** — Ciclo di vita, generazione dei PDF,
  monitoraggio, link di accesso per i partecipanti, elettricità fatturata, conteggi annuali e
  panoramiche fiscali
- **[Configurazione della posta elettronica](10-email-configuration.md)** — Modelli, consegna e nuovi
  tentativi di invio

## Amministrazione

- **[Amministrazione della piattaforma](14-admin-console.md)** — Comunità, account, impostazioni
  regionali, IVA, modelli e attivazione delle funzioni
- **[Esportazione e importazione di un RCP](17-zev-transfer.md)** — Trasferimento di un’intera
  comunità da un’istanza all’altra tramite un archivio
- **[Backup](18-backups.md)** — Copie cifrate e verificabili dell’istanza o di una singola comunità,
  in locale o su S3

## Automazione

- **[Chiavi API](16-api-keys.md)** — Credenziali di lunga durata per chiamare l’API da uno script
- **[Dati energetici personali](20-energy-data.md)** — Collegamento di Solar Manager o invio dei
  dati del proprio impianto fotovoltaico a valle del contatore per conoscere il grado di
  autosufficienza effettivo
- **[Dati di analisi e Grafana](21-analytics-and-grafana.md)** (beta) — Consultazione dei dati di
  misura (energia locale, prelievo e immissione) da Grafana, da un foglio di calcolo o da uno
  script, nei limiti delle proprie autorizzazioni
- **[Prezzi dell’elettricità](23-price-feed.md)** — Collegamento di evcc, Home Assistant o un altro
  dispositivo ai prezzi per kWh della comunità
- **[Assistenti IA (MCP)](19-ai-assistants.md)** — Collegamento di Claude Code, Codex, n8n o un altro
  client MCP compatibile per interrogare i dati di openZEV

## Consultazione

- **[Risoluzione dei problemi](12-troubleshooting.md)** — Problemi frequenti e soluzioni
- **[Glossario](15-glossary.md)** — Termini e concetti usati in openZEV

## Orientarsi nell’interfaccia

I suoi diritti di accesso possono variare da una comunità all’altra. Per i dettagli consulti
[Ruoli e autorizzazioni](11-roles-and-permissions.md).

- Gli **amministratori** gestiscono gli account, le impostazioni della piattaforma e tutte le comunità.
- I **gestori** (**Gestione**) si occupano di partecipanti, letture, tariffe e fatturazione nelle
  proprie comunità.
- Chi ha accesso in **Consultazione (sola lettura)** può vedere i dati della comunità senza modificarli.
- I **partecipanti** possono verificare le proprie letture e scaricare le fatture ricevute da
  **I miei documenti**.
