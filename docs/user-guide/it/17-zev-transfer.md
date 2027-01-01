# Esportazione e importazione di un RCP

Può trasferire una comunità da un’istanza di openZEV a un’altra tramite un archivio. Per trasferire
solo le tariffe, selezioni **Tariffe**.

![Finestra di esportazione con la scelta delle sezioni da includere](../screenshots/06e-zev-export.png)

## A che cosa serve

- **Spostare una comunità tra le istanze** — da un’installazione di prova a una di produzione, o tra
  i fornitori di hosting.
- **Conservare una copia fuori dall’istanza** — l’archivio offre una copia leggibile dei dati della
  comunità. Per impostazione predefinita comprende la struttura (impostazioni, partecipanti, punti
  di misura, tariffe e costi). Per una copia completa con la cronologia di fatturazione selezioni
  anche le letture e le fatture. Includa i PDF delle fatture se le servono i documenti originali
  emessi anziché una ristampa.
- **Riutilizzare le tariffe di una comunità** — esporti solo le tariffe. Dopo l’importazione
  aggiunga i partecipanti e i punti di misura del nuovo RCP.

Un’importazione crea un **nuovo RCP** con nuovi identificatori interni. I segnalibri, le voci del
registro di audit e i riferimenti in altri sistemi rimandano ancora all’originale. Per
ripristinare i dati nella comunità esistente, usi la funzione [Backup](18-backups.md).

## Esportazione

1. Apra **Configurazione → Impostazioni → Esportazione / trasferimento** per la comunità.
2. Nella scheda **Archivio di trasferimento**, faccia clic su **Esporta RCP**.
3. Scelga le sezioni da includere. **Le sezioni relative alla struttura sono preselezionate**
   (impostazioni del RCP, partecipanti, punti di misura, tariffe e costi). Le letture, le fatture, i
   PDF delle fatture e i documenti dei partecipanti sono inizialmente deselezionati perché occupano
   gran parte del file e il trasferimento può richiedere tempo.
4. Faccia clic su **Scarica archivio**.

Controlli il nome della comunità nel riquadro di esportazione. Se passa da una scheda all’altra, le
impostazioni non salvate rimangono disponibili insieme al pulsante **Salva**. Gli amministratori, i
gestori e gli utenti con accesso in lettura possono esportare anche quando la comunità è
disattivata. Solo gli amministratori possono importare un archivio dall’elenco dei RCP della
piattaforma.

Con **Disattiva**, nella stessa scheda, conserva i dati della comunità. I gestori e gli utenti con
accesso in lettura possono ancora consultarli. I partecipanti possono aprire i documenti già
ricevuti in **I miei documenti**, ma perdono l’accesso agli altri dati della comunità. Solo un
amministratore può riattivare la comunità.

Il file esportato si chiama `openzev-export-<community>-<date>.zip`.

> **L’esportazione contiene dati personali.** In un unico file sono raccolti nomi, indirizzi postali
> ed e-mail e profili di consumo completi dei partecipanti. Protegga il file come l’elenco dei
> partecipanti. Lo cifri durante la trasmissione e lo elimini una volta concluso il trasferimento.
> Il registro di audit riporta ogni esportazione e le sezioni esportate dall’istanza.

### Sezioni

| Sezione | Dati trasferiti |
|---|---|
| **Impostazioni RCP** | Nome, tipo, gestore di rete, intervallo di fatturazione, prefisso e lingua della fattura, termine di pagamento, coordinate bancarie, numero IVA, note, modello dell’e-mail della fattura e note per il PDF del contratto |
| **Partecipanti** | Nomi, indirizzi, recapiti e periodi di validità |
| **Punti di misura e assegnazioni** | Edifici della comunità, contatori con il rispettivo edificio e assegnazioni ai partecipanti con le relative date |
| **Tariffe** | Tutte le tariffe con le rispettive versioni e fasce |
| **Costi aggiuntivi** | [Costi una tantum](07-tariff-configuration.md#costi-una-tantum) della comunità e partecipanti a cui sono addebitati. Richiede **Partecipanti**. |
| **Letture del contatore** | Letture fatturabili e valori SDAT-CH trattenuti con informazioni sulla provenienza e sulla qualità della consegna, in file CSV distinti per contatore e per tipo di dato. Include anche le letture di rete e le impostazioni di confronto. |
| **Dati energetici propri (statistica)** | Fonti personali e fonti gestite dalla comunità con lo storico disponibile a intervalli di 15 minuti. Da selezionare esplicitamente (si veda sotto). |
| **Fatture** | Fatture e singole posizioni, comprese le segnalazioni di correzioni delle letture da verificare e i dati che ne documentano l’origine |
| **PDF delle fatture** | PDF originali delle fatture e delle note di credito, se disponibili. Richiede **Fatture**. |
| **Documenti dei partecipanti** | Contenuto delle caselle dei partecipanti (fatture, contratti, conteggi e documenti del gestore), con i file esattamente come sono stati consegnati. Richiede **Partecipanti**. |

### Dati energetici personali

Per trasferire le fonti e la loro cronologia, selezioni esplicitamente [Dati energetici propri
(statistica)](20-energy-data.md). Occorre selezionare anche **Partecipanti** e **Punti di misura e
assegnazioni**. Una richiesta senza elenco di sezioni esclude i dati energetici personali.

L’archivio contiene dati identificativi della fonte come l’ID di Solar Manager o il nome. Esclude
le chiavi, i token push e le connessioni attive. Dopo l’importazione le fonti sono scollegate.

Le letture conservate restano associate alla fonte originale anche dopo un
cambio di fonte o la disattivazione del punto di misura.
Riattivi il punto di misura prima di ricollegare i dati in tempo reale o le previsioni.
Se include il punto di allacciamento alla rete, viene creato un RCP fisico anche senza
le impostazioni del RCP.

- I partecipanti ricollegano le proprie fonti in **I miei punti di misura**.
- I gestori ricollegano le fonti della comunità, compreso il punto di allacciamento alla rete, in
  **Impostazioni → Dati energetici**.

La finestra di dialogo disattiva le sezioni per cui mancano i prerequisiti e spiega che cosa
selezionare. Ad esempio, **PDF delle fatture** richiede **Fatture**.

**Nella comunità importata i codici QR per l’accesso dei partecipanti tramite fattura sono
inizialmente disattivati.** Se necessario, li attivi nella nuova istanza.

Le tariffe e le fatture sono **indipendenti**. Ogni fattura conserva gli importi addebitati senza
dipendere dalle tariffe attuali. Può quindi trasferire la cronologia delle fatture senza la
struttura tariffaria e viceversa.

### Dati esclusi dal trasferimento

- **Team e autorizzazioni di accesso.** Le appartenenze ai team e i collegamenti tra
  organizzazioni e team restano nell’istanza originale. Verifichi gli accessi dopo l’importazione.
- **Account utente.** I partecipanti vengono esportati senza collegamenti agli account. L’archivio
  da solo non conferisce alcun diritto di accesso.
- **PDF originali delle fatture, salvo selezione esplicita di PDF delle fatture.** Se omette la
  sezione, il PDF della fattura importata risulta ancora da generare. Il nuovo PDF sarà creato con
  il modello *attuale* e potrà differire dal documento ricevuto dal partecipante. Se ha l’obbligo
  di conservare gli originali o se alla chiusura della comunità desidera conservare i documenti
  esattamente come sono stati emessi, selezioni la sezione per includere i file originali
  nell’archivio.
- **Modelli di e-mail e PDF** salvati nell’amministrazione della piattaforma. Queste
  personalizzazioni valgono per l’intera istanza. La sezione **Impostazioni RCP** include invece
  il modello dell’e-mail della fattura del singolo RCP e le note del contratto.
- **Eventi di audit, registri delle importazioni e impostazioni di sistema.** Questi dati
  riguardano l’intera istanza.

## Importazione

L’importazione di un archivio crea un nuovo RCP ed è **riservata agli amministratori**.

1. Apra **Piattaforma → Panoramica → RCP**.
2. Faccia clic su **Importa RCP**.
3. Scelga l’archivio `.zip`. openZEV ne legge il manifesto e mostra il contenuto con il numero di
   voci per sezione.
4. Se lo desidera, modifichi il nome della nuova comunità.
5. Deselezioni le sezioni che non vuole importare.
6. Faccia clic su **Importa**.

L’amministratore che importa l’archivio diventa gestore del nuovo RCP. La sezione **Partecipanti**
comprende anche le persone e le organizzazioni della comunità che non sono partecipanti. Indica
chi ha ricoperto i ruoli di emittente, rappresentante e proprietario fondiario e da quando. Gli
archivi delle versioni precedenti di openZEV privi di emittente danno luogo a documenti intestati
alla comunità finché non definisce un emittente.

> **Ogni importazione riuscita crea una nuova comunità.** In caso di dubbio sull’esito, controlli
> l’elenco dei RCP prima di riprovare.

### Partecipanti senza collegamento all’account

I partecipanti importati **non sono collegati ad alcun account**, anche se nell’istanza esiste già
un account con lo stesso indirizzo e-mail. Un abbinamento automatico permetterebbe a chiunque
possa modificare l’archivio di concedere a un account esistente l’accesso ai dati della comunità.
Dopo l’importazione colleghi gli account manualmente (si veda [Gestione dei
partecipanti](03-participant-management.md)).

### Numerazione delle fatture

La numerazione riprende dal numero successivo al più alto fra quelli delle fatture importate.
Se non importa fatture, la numerazione inizia da 1.

Le fatture importate conservano i riferimenti di pagamento e i conti dei creditori. Se
nell’istanza di destinazione lo stesso riferimento è già utilizzato per lo stesso conto, openZEV
indica la fattura interessata e annulla l’intera importazione. Per creare una copia di prova sulla
stessa istanza deselezioni **Fatture**. Viene deselezionato anche **PDF delle fatture**. Verifichi
inoltre l’[unicità degli ID dei contatori](#unicità-degli-id-dei-contatori-nellistanza).
Per mantenere la cronologia completa importi l’archivio in un’istanza separata.

## Quando un’importazione viene rifiutata

Un errore di convalida annulla l’intera importazione. La finestra di dialogo raggruppa i problemi
per sezione e voce e spiega ciascun errore.

### Sovrapposizione delle fasce tariffarie

Se per lo stesso mese una tariffa prevede sia un prezzo unico sia fasce orarie, openZEV indica
la tariffa e i mesi interessati. Corregga le fasce nella comunità di origine in modo che i due
modelli si applichino a mesi diversi oppure usi solo fasce orarie per quei mesi. Esporti di
nuovo la comunità e importi il nuovo archivio.

### Unicità degli ID dei contatori nell’istanza

È il motivo più frequente di rifiuto. Ogni ID identifica un contatore fisico e deve essere univoco
nell’intera istanza. Non può quindi importare una comunità se gli stessi contatori sono già
registrati in un’altra comunità dell’istanza.

```
Metering point 'CH-DEMO-CONS-0001' already exists on this instance.
Meter ids are unique instance-wide, so this ZEV cannot be imported
alongside the one that already holds this meter.
```

La finestra di dialogo elenca tutti i contatori in conflitto. Per creare una copia di prova
deselezioni **Punti di misura e assegnazioni**. Per conservare i contatori e le loro letture
importi l’archivio in un’altra istanza.

### Versioni del formato

Ogni archivio indica la versione del formato utilizzato. Se il formato dell’archivio è più recente
di quelli supportati dall’istanza di destinazione, openZEV **rifiuta l’intero archivio**.

```
Unsupported archive format version 2. This instance reads version(s): 1.
```

Aggiorni l’istanza di destinazione e riprovi.

**Archivi senza edifici.** È possibile importare anche gli archivi creati prima dell’introduzione
degli edifici (formato 5 e precedenti). Come per le comunità già esistenti al momento
dell’introduzione, openZEV crea un edificio per ogni RCP e, per i RCPv, uno per ogni indirizzo
distinto dei partecipanti. Poiché l’attribuzione è una **stima** basata sugli indirizzi di
fatturazione, verifichi gli [edifici](04-metering-points.md#edifici) dopo l’importazione. Se omette
la sezione dei punti di misura, viene creato un unico edificio.

### Archivi danneggiati o incoerenti

Se il file non è uno ZIP, il manifesto è danneggiato o un file di letture è illeggibile,
openZEV rifiuta l’archivio e ne indica il motivo. Non crea alcun dato prima di aver convalidato
tutto l’archivio. Verifica anche che il numero di voci in ciascuna sezione coincida con quello
dichiarato nel manifesto. In caso di discrepanze, l’archivio viene rifiutato.

### Nomi dei file delle letture

Per ogni contatore l’archivio contiene un file di letture che prende il nome dall’ID del contatore.
Un breve codice di controllo alla fine del nome distingue anche gli ID che diventerebbero uguali
dopo la sostituzione dei caratteri speciali, ad esempio `A/B` e `A_B`.

## Contenuto dell’archivio

Può aprire l’archivio come un normale file ZIP per controllare i dati prima di trasferirli.

```
openzev-export-demo-community-2026-08-04.zip
  manifest.json          versione del formato, data e ora di esportazione, sezioni, conteggi
  zev.json               impostazioni della comunità
  participants.json
  buildings.json         edifici della comunità
  metering_points.json   assegnazioni e edificio di ciascun contatore inclusi
  tariffs.json           versioni e fasce tariffarie
  invoices.json          fatture e singole posizioni
  boundary_config.json   contatori di rete e impostazioni dei contatori interni
  boundary_readings.csv  letture di rete, comprese le versioni sostituite
  readings/<meter>.csv   letture fatturabili, un file per contatore (nome con una breve somma di controllo)
  quarantine/<meter>.csv valori SDAT-CH trattenuti, solo per i contatori interessati
  supplementary_sources.json            fonti di dati energetici, se selezionate
  supplementary_readings/<meter>.csv    letture ogni 15 minuti per i contatori con dati storici
  invoices/pdf/<invoice>.pdf   se selezionato, un file per fattura con PDF già generato
  delivered_documents.json     documenti dei partecipanti, se selezionati
  delivered_documents/<id>.pdf file consegnati, uno per documento
```

I file delle due cartelle hanno le stesse colonne. Oltre a quelle dell’[importazione dei dati di
misura](05-metering-import.md) (`meter_id`, `timestamp`, `energy_kwh`, `direction`), l’archivio
conserva la risoluzione (`resolution`), la fonte (`import_source`) e i dati sulla provenienza e
sulla qualità delle letture SDAT-CH.

Se le interessano solo le letture fatturabili di un contatore, può importare il singolo file di
`readings/` tramite la [normale importazione da CSV](05-metering-import.md#importazione-da-csv-o-excel).
Verifichi la durata degli intervalli. openZEV registra le letture come dati CSV e non conserva
le informazioni sulla provenienza e sulla qualità dei dati SDAT-CH.

> **Non importi i file di `quarantine/` come normali CSV.** I valori trattenuti potrebbero
> essere registrati come letture fatturabili.

## Dimensioni e durata

Le letture contengono molti dati ripetitivi e si comprimono bene. Ad esempio, per tre contatori
con quattro mesi di dati al quarto d’ora (34’848 letture) si ottiene un archivio di 180 KB.
L’esportazione richiede circa un secondo e l’importazione circa sette.

Un archivio può contenere fino a 2’000 PDF e 500 altri file. Una fattura emessa e la sua
copia nella casella del partecipante contano come due file. Il limite per il caricamento
è di 50 MiB. Dopo la decompressione il limite predefinito è di 500 MiB.

Se l’esportazione supera un limite o richiede troppo tempo, deselezioni le sezioni
di cui può fare a meno.
Per conservare la provenienza e la qualità dei dati SDAT-CH e i valori trattenuti, trasferisca
la struttura e le letture nello stesso archivio. **Non importi un secondo archivio per aggiungere
le letture.** Ogni archivio crea un nuovo RCP e l’importazione viene rifiutata se gli ID dei
contatori esistono già. Se i dati necessari non entrano in un unico archivio,
mantenga accessibile l’istanza originale.

## Per approfondire

- [Configurazione del RCP](02-zev-setup.md) — creare una comunità da zero
- [Gestione dei partecipanti](03-participant-management.md) — collegare gli account dopo
  un’importazione
- [Importazione dei dati di misura](05-metering-import.md) — importare solo le letture
- [Amministrazione della piattaforma](14-admin-console.md) — accedere all’importazione dal gruppo
  **Piattaforma** della barra laterale

## Diagnostica dell’importazione

Gli avvisi di importazione più comuni compaiono nella lingua selezionata per l’interfaccia. Apra
**Dettagli tecnici** per le informazioni più specifiche, che possono essere ancora in inglese.
