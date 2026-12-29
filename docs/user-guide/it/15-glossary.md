# Glossario

## A

**Allgemeinstrom**
Termine tedesco per l’elettricità delle parti comuni, ad esempio scale, ascensore, lavanderia o
pompa di calore comune. Per fatturarla scelga la ripartizione **Comunitaria** nell’assegnazione
del contatore. Si veda [Punti di misura](04-metering-points.md#punti-di-misura-comuni-parti-comuni).

**Ambito del RCP**
Delimita i dati accessibili. I gestori e gli utenti con diritti di consultazione vedono solo i RCP
per cui sono autorizzati. Nel proprio RCP i partecipanti vedono solo i dati che li riguardano.

**Amministratore**
Ha accesso a tutti i RCP, alle impostazioni e agli account della piattaforma.
Si veda [Ruoli e autorizzazioni](11-roles-and-permissions.md).

**Autoconsumo e autosufficienza**
Il **tasso di autoconsumo** indica quanta energia prodotta viene consumata sul posto.
Il **grado di autosufficienza** indica quanta parte del consumo è coperta dalla produzione locale.
Se la comunità utilizza 60 degli 80 kWh prodotti e consuma in tutto 100 kWh, il tasso di
autoconsumo è del 75% e il grado di autosufficienza del 60%.

## C

**Canone condiviso**
Importo fisso dovuto dall’intera comunità, ripartito per ciascun mese fatturato tra i partecipanti
attivi in quel mese. Si usa ad esempio per il servizio di custodia dello stabile o per un’assicurazione.

**Canone fisso**
Importo mensile o annuale indipendente dai kWh, ad esempio per l’amministrazione o la manutenzione
dei contatori. Può essere addebitato per partecipante, per punto di misura o ripartito tra i
partecipanti. Si vedano **Canone condiviso** e [Configurazione delle tariffe](07-tariff-configuration.md).

**Chiave di ripartizione**
Stabilisce se il canone condiviso è suddiviso in parti uguali (impostazione predefinita) o in base
al peso di ripartizione. Si veda [Ripartizione di un canone condiviso](07-tariff-configuration.md#ripartizione-di-un-canone-condiviso).

**Comunità**
Si veda **RCP e RCPv**.

**Consultazione (sola lettura)**
Permette di consultare i dati di gestione della comunità senza modificarli.
Si veda [Ruoli e autorizzazioni](11-roles-and-permissions.md).

**Consumo**
Energia prelevata dalla rete o fornita dalla produzione del RCP. La registra un contatore di
consumo o bidirezionale.

**Contatore bidirezionale**
Misura sia il consumo sia la produzione (immissione). È frequente nelle abitazioni con un
impianto solare proprio e un solo contatore.

**Contatore di produzione**
Si veda **Punto di misura**, tipo *Produzione*.

**Copertura**
Percentuale di giorni completi per un punto di misura, arrotondata per difetto. Il numero di
letture attese dipende dall’intervallo memorizzato e dalla durata del giorno civile in Svizzera.
Si veda [Rilevamento delle lacune](06-metering-analysis.md#rilevamento-delle-lacune).

**Costo aggiuntivo**
Spesa una tantum come l’affrancatura o una riparazione. Compare tra gli *Altri costi* delle
fatture interessate e rimane anche se la fattura viene rigenerata.
Si veda [Costi una tantum](07-tariff-configuration.md#costi-una-tantum).

## E

**Emittente** (*Rechnungssteller*)
La persona o l’organizzazione che emette fatture, contratti e conteggi annuali del RCP. Il nome e
l’indirizzo figurano nell’intestazione dei documenti. È il beneficiario della QR-fattura. Il suo
account gestisce il RCP. Il ruolo ha un periodo di validità e i documenti precedenti mantengono
il nome dell’emittente di allora. Si veda [Persone e accesso](02-zev-setup.md#scheda-persone-e-accesso).

**Energia di rete**
Energia fornita dalla rete esterna per coprire il consumo che la produzione del RCP non soddisfa.
Di norma costa più dell’energia locale. Si veda [Fatturazione](08-billing-allocation-explained.md).

**Energia esportata** (`ExportedEnergy`)
Quota della produzione che la comunità non utilizza nello stesso intervallo e immette in rete.

**Energia locale**
Energia consumata da un partecipante e fornita dalla produzione del RCP. Di norma costa meno
dell’energia di rete. Si veda [Fatturazione](08-billing-allocation-explained.md).

**Energia locale disponibile**
In ogni intervallo corrisponde al minore tra i due valori di produzione e consumo del RCP.
Si veda [Fatturazione](08-billing-allocation-explained.md).

## F

**Fascia tariffaria**
Prezzo di una tariffa per kWh con orari, giorni della settimana e mesi di applicazione. Può essere
una tariffa unica, alta (HT), bassa (NT) o una fascia oraria con un nome.
Si veda [Fasce tariffarie](07-tariff-configuration.md#fasce-tariffarie).

**Fattura**
Conteggio per un partecipante e un periodo di fatturazione. Comprende costi dell’energia e costi
fissi. Si veda [Gestione delle fatture](09-invoice-management.md).

**Fattura in bozza**
Fattura nello stato iniziale, in attesa di approvazione. Si può rigenerare o eliminare, ma non
modificare direttamente. Si veda [Gestione delle fatture](09-invoice-management.md).

**Fattura inviata**
Fattura inviata per e-mail o contrassegnata come inviata dopo la consegna con un altro mezzo.
Si veda [Gestione delle fatture](09-invoice-management.md).

**Fuso orario**
Determina lo scarto rispetto all’ora UTC. Le letture sono memorizzate come istanti precisi.
Giorni, periodi di fatturazione, orari tariffari e grafici seguono l’ora svizzera (CET/CEST).
Se una marca temporale nel file non specifica lo scarto, vale l’ora svizzera salvo che per
l’importazione sia selezionato *UTC*. Si veda [Gestione delle marche temporali](05-metering-import.md#gestione-delle-marche-temporali).

## G

**Gestore**
Gestisce le impostazioni, la fatturazione e gli accessi di un RCP. L’emittente e il rappresentante
dispongono di questi diritti per la durata del mandato. Per concederli ad altri gestori, apra
[Persone e accesso](02-zev-setup.md#scheda-persone-e-accesso). Si veda [Ruoli e
autorizzazioni](11-roles-and-permissions.md).

## H

**HT (tariffa alta)**
Prezzo per kWh più elevato nelle ore di punta, ad esempio dalle 06:00 alle 22:00.
Si veda anche **NT**.

## I

**Immissione**
Energia prodotta da un partecipante, ad esempio con pannelli solari, e ceduta alla comunità o
alla rete esterna. La remunerazione dell’immissione in rete è solitamente inferiore al prezzo
dell’energia locale. Si veda [Configurazione delle tariffe](07-tariff-configuration.md).

**Importazione**
Caricamento dei dati di misura da CSV, Excel o SDAT-CH in openZEV.
Si veda [Importazione dei dati di misura](05-metering-import.md).

**Intervallo di fatturazione**
Frequenza mensile, trimestrale, semestrale o annuale di generazione delle fatture.
Si configura nelle [Impostazioni del RCP](02-zev-setup.md#intervallo-di-fatturazione).

**IVA**
Imposta sul valore aggiunto. In Svizzera l’aliquota normale dal 2024 è dell’8.1%. L’applicazione
in openZEV dipende dal [trattamento IVA del RCP](02-zev-setup.md#configurazione-delliva).

## L

**Lacuna**
Uno o più giorni consecutivi senza letture o con letture parziali.
[Qualità dei dati](06-metering-analysis.md#rilevamento-delle-lacune) distingue i due casi.

**Lettura**
Valore del consumo o della produzione di energia in kWh associato a una marca temporale.

## M

**Marca temporale**
Istante a cui si riferisce una lettura, ad esempio 2026-01-15 14:00:00.

**Misurazione dell’eccedenza** (*Überschussmessung*)
Se l’impianto si trova a valle di un [contatore bidirezionale](04-metering-points.md#produzione-dietro-il-contatore),
il contatore registra solo l’eccedenza in uscita e il prelievo residuo. Parte di questa eccedenza
può essere consumata da altri partecipanti del RCP. L’energia consumata direttamente sul posto non
passa dal contatore. Nella misurazione della produzione lorda, un contatore separato registra
l’intera produzione. Con la misurazione dell’eccedenza openZEV non mostra il grado di
autosufficienza ricavato dalle sole letture del contatore. I [dati energetici
personali](20-energy-data.md) possono fornire le informazioni mancanti.

**Modalità di ripartizione**
Nell’assegnazione di un punto di misura stabilisce chi paga. Con **Personale** (impostazione
predefinita) paga il partecipante assegnatario. Con **Comunitaria** il costo si ripartisce tra
i partecipanti in base ai loro pesi. Si veda [Punti di misura](04-metering-points.md#punti-di-misura-comuni-parti-comuni).

**MSID**
Identificativo che permette di associare le letture importate al [punto di misura](#p).

## N

**NT (tariffa bassa)**
Prezzo per kWh più basso nelle ore fuori punta, ad esempio dalle 22:00 alle 06:00.
Si veda anche **HT**.

## P

**Parte** (*Partei*)
Persona od organizzazione con cui la comunità ha rapporti, ad esempio un partecipante, l’emittente,
il rappresentante, un proprietario fondiario o un altro contatto. Una parte può avere più ruoli
e più partecipazioni, ad esempio dopo un trasloco all’interno del RCP.
Si veda [Persone e accesso](02-zev-setup.md#scheda-persone-e-accesso).

**Partecipante**
Membro del RCP che consuma o produce energia. I punti di misura assegnati determinano le letture
da fatturare. Si veda [Gestione dei partecipanti](03-participant-management.md).

**Partecipante attivo**
Partecipante per cui la data **Valido dal** è già trascorsa o coincide con oggi e il campo
**Valido al** è vuoto oppure indica oggi o una data successiva. Si veda [Gestione dei
partecipanti](03-participant-management.md).

**Periodo**
Intervallo di fatturazione o di analisi, ad esempio giorno, settimana, mese, trimestre o anno.

**Periodo di fatturazione**
Intervallo coperto da una fattura, ad esempio dal 1° al 31 gennaio o il primo trimestre (gennaio–marzo).

**Periodo di validità**
Intervallo tra **Valido dal** e **Valido al** in cui è attiva una partecipazione o l’assegnazione
di un punto di misura a un partecipante.

**Peso di ripartizione**
Numero relativo assegnato a un partecipante per stabilire la sua quota dei costi comuni.
Il valore predefinito `1` divide i costi in parti uguali. Il peso non indica una percentuale
né una quota di valore. Si veda [Gestione dei partecipanti](03-participant-management.md#peso-di-ripartizione).

**Produzione**
Energia prodotta da un partecipante e ceduta alla comunità o alla rete. La misura un contatore
di produzione o bidirezionale.

**Proprietario fondiario** (*Grundeigentümer*)
Proprietario di un fondo o di un edificio della comunità. Un RCP può averne diversi, come spesso
avviene per i RCPv. La proprietà da sola non dà accesso a openZEV.
Si veda [Persone e accesso](02-zev-setup.md#scheda-persone-e-accesso).

**Punto di misura** (*Messpunkt*)
Punto in cui si misura un flusso di energia (consumo, produzione o entrambi), assegnato a un
partecipante per un periodo di validità. È distinto dal dispositivo fisico. L’ID per abbinare
le letture è quello della fonte dei dati e può essere il numero di serie del dispositivo.
Si veda [Punti di misura](04-metering-points.md).

**Punto di misura comune**
Con la ripartizione **Comunitaria**, l’energia e i canoni per punto di misura vengono suddivisi
tra tutti i partecipanti aventi diritto in base al peso di ripartizione. L’intestatario rimane
lo stesso. Si veda [Punti di misura](04-metering-points.md#punti-di-misura-comuni-parti-comuni).

## Q

**Qualità dei dati**
Valutazione della completezza e dell’affidabilità dei dati di misura. Il verde indica dati
completi, il giallo alcune lacune e il rosso lacune importanti.
Si veda [Analisi dei dati di misura](06-metering-analysis.md).

**Quota comunitaria** (*Gemeinschaftsanteil*)
Dicitura che identifica in fattura la parte attribuita al partecipante, in base al suo peso,
per un punto di misura comune. La distingue dal consumo personale.

**Quota di valore** (*Wertquote*)
Nella proprietà per piani, quota che esprime il valore di una parte in rapporto al valore
dell’intero immobile (art. 712e CC). openZEV usa un peso relativo stabilito
dalla comunità. La comunità può usare come pesi le quote di valore, ma il sistema non impone
questa corrispondenza.

## R

**Rappresentante** (*Vertretung*)
Rappresenta la comunità presso il gestore di rete, ad esempio un’amministrazione immobiliare.
Per la durata del mandato il suo account gestisce il RCP in openZEV.
Si veda [Persone e accesso](02-zev-setup.md#scheda-persone-e-accesso).

**RCP e RCPv** (*ZEV* e *vZEV*)
Raggruppamento ai fini del consumo proprio secondo il diritto svizzero. I membri condividono
l’energia prodotta sul posto. Nel RCP hanno un allacciamento alla rete comune. Nel RCP virtuale
(RCPv) mantengono i propri allacciamenti. Si veda [Configurazione del RCP](02-zev-setup.md).

**Ripartizione**
Suddivisione dell’energia consumata sul posto in proporzione al consumo di ogni partecipante
nello stesso intervallo. Si veda [Ripartizione dell’energia](08-billing-allocation-explained.md).

**Risoluzione**
Livello di aggregazione dei grafici (orario, giornaliero o mensile). Le singole letture sono
di solito al quarto d’ora o orarie. Si veda [Analisi dei dati di misura](06-metering-analysis.md).

## S

**SDAT-CH**
Standard svizzero per lo scambio di dati di misura. Per la fatturazione di RCP e RCPv è possibile
importare manualmente in openZEV i file E66 `ValidatedMeteredData` in formato XML o gzip. openZEV
non copre lo scambio SDAT-CH per tutti i ruoli. Si veda [Importazione dei dati di
misura](05-metering-import.md).

## T

**Tariffa**
Regola di prezzo per l’energia (per kWh) o per un canone fisso (mensile o annuale, per punto
di misura o condiviso). Si veda [Configurazione delle tariffe](07-tariff-configuration.md).

**Tariffa di immissione**
Importo accreditato per kWh immesso in rete dal partecipante.

**Tariffa di rete**
Prezzo per kWh di energia prelevata dalla rete.

**Tariffa energetica**
Prezzo per kWh addebitato per il consumo di energia locale o di rete oppure accreditato per
la produzione. Si veda [Configurazione delle tariffe](07-tariff-configuration.md).

**Tariffa locale**
Prezzo per kWh di energia locale consumata.

**Tariffa unica**
Prezzo per kWh costante nell’arco della giornata o del periodo, senza distinzione tra HT e NT.

## Concetti correlati

### Modello di fatturazione

Per ogni intervallo openZEV ripartisce il consumo tra energia locale e di rete, applica le tariffe
in vigore in quel momento, somma gli importi del periodo e aggiunge i costi fissi.
Si veda [Ripartizione dell’energia e fatturazione](08-billing-allocation-explained.md).

### Protezione dei dati

Ogni partecipante vede i propri dati, i gestori e chi ha diritti di consultazione vedono le comunità
a cui hanno accesso e gli amministratori vedono tutti i dati.
Si veda [Ruoli e autorizzazioni](11-roles-and-permissions.md).

### Registro di audit

Registra azioni, date e modifiche. Gli amministratori vedono tutti gli eventi, i gestori e chi ha
diritti di consultazione solo quelli delle rispettive comunità.
Si veda [Ruoli e autorizzazioni](11-roles-and-permissions.md).

## Funzioni per ruolo

Consulti la [tabella dei diritti di accesso](11-roles-and-permissions.md#tabella-dei-diritti-di-accesso).
A livello di piattaforma un account è amministratore o utente. Per ogni comunità l’utente può avere
diritti di gestione, di consultazione o di partecipazione.
