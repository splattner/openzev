# Manual dad openZEV

Per leger er l'applicaziun en rumantsch grischun, tscherni Voss num u Vossas inizialas
giudim la trav laterala e cliccai sin **RM** sut **Lingua**. Il navigatur memorisescha
Vossa tscherna. Las illustraziuns en quest manual mussan l'interfatscha tudestga.
La **Lingua dals quints** vegn definida separadamain per mintga cuminanza.

## Emprims pass

- **[Emprims pass cun openZEV](01-getting-started.md)** — empruvai la versiun da demonstraziun cun ils contos d'exempel,
  installai openZEV cun Docker Compose u Kubernetes e creai l'emprim conto d'administratur.
- **[Rollas e dretgs d'access](11-roles-and-permissions.md)** — tge dretgs avais Vus sin la
  plattafurma ed en mintga cuminanza?
- **[Communicaziuns](22-notifications.md)** — tge eveniments annunzia il sain e quant ditg restan
  las communicaziuns visiblas?

## Planisaziun

- **[Calculatur da rentabilitad per in vZEV](13-feasibility-calculator.md)** — stimai ils
  respargns, l'amortisaziun, la rendita e la repartiziun tranter producents e
  consuments avant che fundar il ZEV.

## Endrizzar Voss ZEV

- **[Endrizzar e configurar il ZEV](02-zev-setup.md)** — creai Voss emprim ZEV e defini la configuraziun.
- **[Administrar ils participants](03-participant-management.md)** — agiuntai commembras e commembers,
  modifitgai lur datas ed administrai lur participaziun.
- **[Puncts da mesiraziun](04-metering-points.md)** — tips, configuraziun e controlla.

## Manaschi ed administraziun da las datas

- **[Importar datas da mesiraziun](05-metering-import.md)** — importai datotecas CSV, Excel e SDAT-CH.
- **[Analisar datas da mesiraziun](06-metering-analysis.md)** — utilisai diagrams e filters e
  controllai la qualitad da las datas.
- **[Atgnas datas d'energia](20-energy-data.md)** — cun ina colliaziun a Solar Manager u a Voss agen sistem
  mussa openZEV il grad d'autonomia effectiv d'in implant fotovoltaic davos il quintader.
- **[Configurar las tariffas](07-tariff-configuration.md)** — defini las tariffas, lur periodas ed ils
  pretschs u importai quests dal gestiunari da la rait.

## Repartiziun e facturaziun

- **[Co funcziunan la repartiziun da l'energia e la facturaziun](08-billing-allocation-explained.md)** —
  suandai mintga valur mesirada fin al quint.
- **[Administrar ils quints](09-invoice-management.md)** — creai PDFs, suandai il stadi dals quints,
  administrai ils links d'access per ils participants e preparai ils rapports annuals
  (quint annual e survista fiscala).
- **[Configurar ils e-mails](10-email-configuration.md)** — adattai ils models e tramettai ils
  messadis per l'emprima giada u danovamain.

## Administraziun

- **[Administrar la plattafurma](14-admin-console.md)** — administrai cuminanzas, contos, preferenzas
  regiunalas, taglia sin la plivalur (TPV), models ed interrutturs da funcziuns.
- **[Exportar ed importar in ZEV](17-zev-transfer.md)** — transferi ina cuminanza entira dad ina
  instanza a l'autra cun agid d'in archiv.
- **[Copias da segirezza](18-backups.md)** — creai copias criptadas e controllablas da l'instanza u
  d'ina singula cuminanza, localmain u sin S3.

## Automatisaziun

- **[Clavs API](16-api-keys.md)** — generai clavs che permettan a scripts d'acceder a l'API sur
  in temp pli lung.
- **[Datas d'analisa e Grafana](21-analytics-and-grafana.md)** (beta) — consultai las datas da mesiraziun
  (energia locala, retratga da la rait ed alimentaziun) cun Grafana, in program da calculaziun da tabellas
  u in script. I valan Voss dretgs d'access.
- **[Pretschs da l'electricitad per evcc e Home Assistant](23-price-feed.md)** — cun ina colliaziun ad
  openZEV retschaivan evcc, Home Assistant u in auter apparat ils pretschs da la cuminanza per kWh.
- **[Assistents d'intelligenza artifiziala (MCP)](19-ai-assistants.md)** — colliai Claude Code,
  Codex, n8n u in auter client MCP cumpatibel per consultar Vossas datas en openZEV.

## Per consultar

- **[Schliar problems](12-troubleshooting.md)** — problems frequents e soluziuns.
- **[Glossari](15-glossary.md)** — noziuns e concepts dad openZEV.

## Sa chattar a dretg en l'applicaziun

Voss dretgs d'access pon variar d'ina cuminanza a l'autra. Dapli infurmaziuns chattais Vus en il
chapitel [Rollas e dretgs d'access](11-roles-and-permissions.md).

- Las **administraturas ed ils administraturs da la plattafurma** administreschan ils contos, la
  configuraziun da la plattafurma e tut las cuminanzas.
- Tgi che ha la rolla **Administraziun** administrescha ils participants, las valurs mesiradas,
  las tariffas e la facturaziun da la cuminanza respectiva.
- La rolla **Invista (mo leger)** permetta da consultar las datas da la cuminanza senza las pudair modifitgar.
- Las **participantas ed ils participants** pon controllar lur atgnas valurs mesiradas e telechargiar
  ils quints tramess sut **Mes documents**.
