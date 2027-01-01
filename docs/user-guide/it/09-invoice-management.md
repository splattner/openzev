# Gestione delle fatture

Per fatturare un periodo, [generi le bozze](#generazione-delle-fatture),
[le verifichi](#verifica-delle-fatture) e [le approvi](#approvazione-delle-fatture).
Può quindi [inviare le fatture](#invio-delle-fatture-per-e-mail) e
[registrare i pagamenti](#registrazione-dei-pagamenti).

## Attività di fatturazione per periodo (Panoramica)

Nella **Panoramica** del gestore i periodi di fatturazione aperti sono elencati dal meno recente al
più recente. Ogni scheda mostra il prossimo passo e gli eventuali avvisi.

Con l’accesso in sola lettura, segua il collegamento sulla scheda del periodo per verificare
i dati interessati. Per generare e inviare fatture occorrono diritti di scrittura.

![Panoramica del gestore](../screenshots/02-dashboard.png)

- **Giallo oro** per letture corrette, lacune nei dati, bozze da aggiornare, addebiti senza
  destinatario, pagamenti scaduti e problemi con le date di validità dei partecipanti.
- **Rosso** per invii non riusciti, problemi di tariffe o prezzi, letture senza assegnazione e
  conflitti nella generazione delle fatture.

Apra **Dettagli del periodo** per vedere cosa manca.

- **Letture** — Fino a tre ID di punti di misura con conteggi separati di giorni mancanti e
  parziali. Ogni voce mostra la prima e l’ultima data con lacune. I giorni intermedi possono essere
  completi. Scelga **Correggere le lacune di misura** per controllare i giorni esatti.
- **Tariffe** — Fino a quattro intervalli di date con copertura mancante o prezzo incompleto.
- **Fatture** — Fino a tre partecipanti che hanno ancora bisogno di una fattura.

Se l’elenco è più lungo, compare il numero di voci rimanenti. Usi l’azione sulla scheda o il link
dell’avviso. Altre azioni sono disponibili in **Dettagli del periodo**. Espanda **Verificato e
completato** per vedere i controlli superati.

Gli avvisi distinguono tra **giorni mancanti** (nessuna lettura) e **giorni parziali** (letture
insufficienti o intervalli diversi). Apra [Qualità dei
dati](06-metering-analysis.md#rilevamento-delle-lacune) per controllare le date. Le sole lacune non
impediscono di generare le fatture. **Intervalli diversi bloccano la fatturazione**. Per fatturare
il periodo, tutte le letture di consumo e di produzione devono avere lo stesso intervallo.

Il **Periodo di fatturazione corrente** compare sotto le schede, salvo che un avviso relativo a una
fattura lo faccia figurare tra le attività aperte. I dettagli sui contatori, sulle tariffe e sulle
fatture mancanti appaiono solo alla fine del periodo. In **Periodi completati** i periodi più
recenti figurano per primi. Scelga **Apri fatture** accanto alle date desiderate.

Se manca un prezzo dinamico necessario, la generazione si interrompe. Prima di generare le fatture
verifichi anche la copertura delle tariffe statiche. Una tariffa energetica statica senza fasce
tariffarie comporta un addebito pari a zero.

Se vi sono fatture bloccate che si sovrappongono al periodo, la scheda contiene un link per aprirle.
Ad esempio, fatture mensili già pagate possono impedire la generazione di una fattura trimestrale.
Se una bozza si estende oltre il periodo, la rigeneri per l’intero periodo che copre o la elimini.

Il [premio legale](07-tariff-configuration.md#immissione-con-premio-legale) è la differenza tra
la remunerazione minima e il prezzo di mercato di riferimento trimestrale. Se il prezzo raggiunge o
supera il minimo, il premio è pari a zero.

La scheda elenca i problemi rilevati. Se occorre verificare sia le letture sia i prezzi, il pulsante
apre dapprima l’importazione delle letture.

- Un mese di fatturazione concluso può rientrare in un trimestre ancora in corso. Senza i
  prezzi necessari non può fatturare l’energia immessa in rete.
- Se mancano entrambi i prezzi, alla fine del trimestre consulti la
  [pagina dell’UFE](https://www.bfe.admin.ch/it/prezzi-di-mercato-di-riferimento).
  Se il termine annunciato è trascorso, verifichi eventuali ritardi. In assenza di un termine
  confermato, openZEV segnala entrambi i prezzi mancanti alla chiusura del trimestre.
- Se manca un solo prezzo o un’importazione non è riuscita, chieda all’amministrazione della
  piattaforma di controllare la fonte interessata. L’ultimo errore può riguardare un trimestre
  precedente. I prezzi memorizzati restano disponibili.
- Finché la fatturazione con i prezzi di mercato dell’UFE al quarto d’ora è disattivata,
  non può generare né approvare le fatture che utilizzano questi prezzi.
- Se gli intervalli di misura sono troppo lunghi, apra **Importa letture** e si procuri i dati
  originali di consumo e produzione con una risoluzione di 15 minuti per l’intero RCP. Includa anche i contatori senza
  partecipante assegnato. Suddividere i valori orari non permette di ricostruire le immissioni
  effettive di ogni quarto d’ora.
- Se il conteggio non è confermato, verifichi con i produttori l’accordo di pagamento e la
  ripartizione prima di [confermare la tariffa](07-tariff-configuration.md).

Il periodo resta aperto finché ci sono fatture in bozza o approvate o manca la fattura di un
partecipante attivo anche solo per un giorno. Ad esempio, dopo l’invio della fattura al titolare del
contatore può ancora mancare quella di chi ne condivide il consumo. Anche una fattura annullata può
richiedere una sostituzione. Approvazione, invio e pagamento si riferiscono alle fatture esistenti.
Anche se sono state inviate tutte, può quindi comparire un pagamento in sospeso o una consegna non
riuscita.

Se la comunità è costituita a periodo già iniziato, non si fattura un primo periodo parziale. I
periodi seguono il calendario. Il primo periodo fatturabile è il primo periodo intero che inizia
dopo la data di costituzione della comunità.

Quando non ci sono attività immediate si distinguono tre situazioni.

- **Prima configurazione** — se mancano i partecipanti o i punti di misura compare una lista di controllo
  oppure, se occorre intervenire sulle fatture, un link alla configurazione accanto al periodo.
  Anche dopo un cambio dell’intervallo di fatturazione, la panoramica mostra i link ai pagamenti e i
  costi non fatturati.
- **In attesa del primo periodo** — sono già presenti partecipanti e punti di misura, ma il primo periodo
  non si è ancora concluso. Sopra il messaggio di attesa restano gli avvisi per assegnazioni, IBAN o
  emittente mancanti o per un indirizzo incompleto dell’emittente.
- **Tutto in ordine** — per i periodi conclusi non ci sono più fatture in bozza o approvate e tutti
  gli aventi diritto hanno ricevuto una fattura. In Panoramica compare **Nessuna attività di
  fatturazione in sospeso**. Sotto, la sezione dei periodi completati resta chiusa.

Se nessun punto di misura è assegnato a un partecipante attivo, la panoramica rimanda alle
assegnazioni. Se non vi sono punti di misura, propone di aggiungerne uno. È comunque
possibile generare le fatture. Gli avvisi per IBAN o emittente mancanti o per un indirizzo
incompleto dell’emittente restano visibili accanto al periodo senza bloccare la generazione.
L’avviso di configurazione rimanda a [Configurazione → Impostazioni → Persone e
accesso](02-zev-setup.md#scheda-persone-e-accesso).

In fase di approvazione sono segnalati gli emittenti e gli indirizzi mancanti. Compaiono i nomi di
un massimo di tre destinatari e il numero di quelli rimanenti. È indicato anche il numero di bozze
che riportano ancora il vecchio conto bancario. Le rigeneri per utilizzare il nuovo conto.

La scheda del periodo indica per quanti partecipanti occorre ancora generare la fattura. Qui
compaiono gli avvisi per le fatture inviate e scadute e per gli invii tramite e-mail non riusciti.
L’avviso scompare quando un nuovo tentativo va a buon fine. Gli avvisi indipendenti dal periodo, ad
esempio per partecipanti la cui validità scade ma che hanno ancora contatori assegnati, figurano in
**Avvisi della comunità**. I controlli preliminari e le indicazioni per la configurazione trattano
già la copertura tariffaria, le lacune nei dati di misura, le letture senza assegnazione e lo stato
della configurazione.

### Sezione e fase dei costi aggiuntivi

Sotto la tabella delle fatture, **Costi aggiuntivi** elenca i costi una tantum del periodo. Finché
nessuna fattura del periodo è approvata, è disponibile **Aggiungi costi aggiuntivi**. Scorra la
tabella in orizzontale per vedere le altre colonne. Se ci sono almeno due voci, faccia clic
sull’intestazione di una colonna per ordinarle. **A carico di** mostra prima i costi per tutti, poi
i partecipanti selezionati in ordine alfabetico secondo la lingua corrente. Se manca il nome compare
l’ID.

Se per il periodo sono previsti [costi una tantum](07-tariff-configuration.md#costi-una-tantum),
sulla scheda del periodo compare il passo **Costi aggiuntivi** tra la generazione e l’approvazione.
Segnala le bozze con importi non aggiornati e indica quali costi non possono essere addebitati a
nessuno. Scelga **Verifica fatture** per controllare le bozze. Se le date di adesione sono ancora
valide, le rigeneri.

## Vista del partecipante in I miei documenti

In **I miei documenti** (`/me/documents`) il partecipante trova in una tabella, dal più recente al
meno recente, tutti i documenti che la comunità gli ha inviato. Vi figurano fatture, note di
credito, conteggi annuali, panoramiche fiscali, panoramiche tariffarie, contratto di
partecipazione e comunicazioni del gestore. Ogni riga mostra tipo, anno, data di consegna e il
pulsante **Scarica**.

Usi le schede per tipo di documento e, se sono disponibili più anni o comunità, i relativi filtri.
Cambiando comunità, l’anno selezionato viene deselezionato se non è disponibile. Se il tipo
selezionato non dà risultati, scelga **Tutti** o **Cancella filtro**. Sul telefono le schede per
tipo si dispongono su più righe sopra i documenti.

![I miei documenti](../screenshots/08l-my-documents.png)

Per ogni **fattura** sono indicati il totale, l’eventuale saldo dopo la deduzione di una nota di
credito e lo stato del pagamento (**Da pagare**, **Scaduta** o **Pagata**). Per ogni **nota di
credito** figurano l’importo, il credito residuo e la fattura su cui è stato computato. Gli importi
sono sempre aggiornati, mentre il PDF rimane quello inviato.

Una fattura compare dopo l’invio. Le bozze e le fatture approvate ma non ancora inviate restano
visibili solo al gestore. Una nota di credito compare appena è disponibile il PDF. I dettagli della
fattura si trovano nel PDF. Anche i vecchi link alle singole fatture o a **Le mie fatture** portano
a questa pagina.

- Ogni documento è una **copia di quanto consegnato**. Anche se il PDF di una fattura viene
  rigenerato in seguito, qui si apre sempre la versione inviata.
- I documenti non scadono e non vengono rimossi quando si lascia una comunità: un ex partecipante
  può ancora aprire ciò che gli è stato consegnato.
- Un **documento consegnato prima del collegamento dell’account** compare non appena l’account viene
  collegato.
- Se un documento è sostituito da una nuova versione (ad esempio un conteggio annuale riemesso),
  resta nell’elenco con la dicitura **Sostituito**. Anche una fattura annullata dopo l’invio resta
  nell’elenco con la dicitura **Annullato**. Una comunicazione **ritirata** dal gestore scompare
  dall’elenco.

## Verificare i prezzi secondo domanda e offerta

Moltiplichi i kWh locali di ogni voce per il prezzo medio ponderato.
Gli arrotondamenti possono causare piccole differenze. Chieda a chi
gestisce la comunità una verifica riservata di una data o del totale.
Dalla fattura il gestore apre la verifica per quarto d’ora e sceglie il
giorno. Anche dopo modifiche tariffarie si usa il calcolo salvato.
Un giorno vuoto indica che non ci sono stati scambi locali.

In caso di rettifica verifichi insieme acquisti e vendite. Sostituisca le
fatture non pagate idonee o rigeneri le bozze. Un versamento già effettuato
resta invariato. Sottragga il nuovo totale, immissione compresa, da quello
emesso. Con CHF −1.78 meno CHF −2.27 restano CHF 0.49 al RCP fino alla
riconciliazione manuale. Tenga aperta la verifica. Le copie consegnate
restano invariate.

## Ciclo di vita della fattura

Una fattura passa attraverso i seguenti stati.

```
Bozza → Approvata → Inviata → Pagata
```

- **Bozza** — la fattura appena generata può essere verificata, approvata, rigenerata o eliminata.
- **Approvata** — gli importi sono bloccati. La fattura può essere inviata tramite e-mail o
  contrassegnata come inviata.
- **Inviata** — la fattura è stata inviata tramite e-mail o contrassegnata come inviata. È possibile
  inviarla di nuovo, registrare pagamenti e contrassegnarla come pagata. Se è stata versata solo una
  parte dell’importo compare **Pagata in parte**.
- **Pagata** — i pagamenti coprono il totale. Si può ancora rigenerare il PDF.
- **Annullata** — la fattura esce dal ciclo attivo e non conta più tra quelle generate per il
  periodo. La scheda propone di generarne una sostitutiva. L’annullamento è possibile solo tramite
  API. Non esiste un pulsante nell’interfaccia e una fattura con pagamenti registrati non può essere
  annullata.

Nell’elenco delle fatture della piattaforma, **Controllo dati** segnala che è necessaria una
verifica. È indipendente dallo stato della fattura.

Dopo l’approvazione la fattura conserva il suo numero anche in caso di annullamento. Se si ripete la
generazione per il periodo, alla fattura annullata se ne affianca una nuova. Così non si creano
lacune nella numerazione. Il gestore può eliminare o sostituire solo le bozze e le fatture annullate
che non sono mai state approvate. Gli amministratori possono eliminare anche altre fatture, purché
non vi siano pagamenti registrati né note di credito associate.

L’approvazione blocca i dati dell’emittente e del destinatario ed elimina il PDF della bozza. Usi
**Genera PDF** per vedere la fattura approvata. Se il PDF manca, viene generato automaticamente
all’invio tramite e-mail. **Segna come inviata** registra la consegna manuale senza generare un PDF.
Può generarlo in seguito. Eventuali modifiche successive dell’indirizzo o delle coordinate bancarie
non incidono sul documento approvato.

## Fatturazione (Fatture ed e-mail)

Nella barra laterale scelga **Fatturazione** (`/billing/invoices`). Ogni scheda ha un proprio
indirizzo a cui può accedere direttamente.

- **Fatture** (`/billing/invoices`) — vista delle fatture per periodo descritta sotto.
- **E-mail** (`/billing/emails`) — filtri le fatture approvate, inviate e pagate per stato di
  consegna, [consulti i tentativi](#cronologia-delle-e-mail) e ripeta gli invii non riusciti.

![Consegna e-mail e tentativi](../screenshots/08e-billing-emails.png)

In **Documenti** trova i [documenti consegnati](#documenti-consegnati) ai partecipanti.
In [**Rapporti**](#rapporti-e-conteggi-annuali) può scaricare l’archivio ZIP dei conteggi annuali
del RCP. Anche il vecchio indirizzo `/billing/statements` rimanda a questa pagina.

Le schede con le attività per periodo si trovano in **Panoramica**. Il **Periodo di fatturazione
corrente** è indicato separatamente come ancora aperto e non presenta azioni di verifica
preliminare. Le schede dei periodi conclusi con attività in sospeso rimangono visibili. I periodi
completati sono raggruppati in una sezione chiusa. L’azione principale corrisponde al passo
successivo indicato dal backend.

**Apri fatture** apre la pagina di fatturazione con il periodo esatto già selezionato
(`/billing/invoices?period_start=…&period_end=…`). Anche dopo un cambio dell’intervallo di
fatturazione restano disponibili i periodi precedenti. Ad esempio si può ancora aprire la fattura
mensile di gennaio accanto a quella del trimestre gennaio–marzo.

Il vecchio indirizzo `/billing/periods` rimanda alla **Panoramica** (si veda la [schermata
precedente](#attività-di-fatturazione-per-periodo-panoramica)).

Il pulsante della scheda porta alla sezione che richiede un intervento, ad esempio la qualità dei
dati di misura o le tariffe. **Apri fatture** mostra le fatture del periodo.

Se una fattura approvata riporta **Consegna e-mail incerta**, scelga **Verifica invio** e [controlli se
l’e-mail è arrivata](10-email-configuration.md#esito-della-consegna-sconosciuto) prima di inviarla
di nuovo.

## Documenti consegnati

Per sapere, ad esempio, se Anna ha ricevuto il conteggio, apra **Documenti** (`/documents`, nella
barra laterale subito dopo **Fatturazione**). La pagina elenca i documenti consegnati ai
partecipanti della comunità selezionata. Per ogni documento indica il destinatario, il tipo,
la data di consegna e, se disponibile, il nome di chi l’ha consegnato.
La dicitura **Ancora nessun account** indica che il partecipante potrà
consultare il documento appena gli verrà collegato un account. Può filtrare per partecipante, tipo
e anno. **Scarica** apre la versione consegnata.

![Documenti consegnati](../screenshots/08k-delivered-documents.png)

Le fatture compaiono automaticamente nell’elenco quando le invia per e-mail o sceglie **Segna come
inviata**. Per gli altri documenti è lei a decidere quando effettuare la consegna.

- **Carica documento** permette di inviare un PDF statico a tutti i partecipanti attuali
  o solo ad alcuni. Chi aderisce in seguito non lo riceve. Il limite predefinito è di
  10 MiB e 500 pagine. Esporti un file `.pdf` senza firme, cifratura, moduli, script,
  contenuti multimediali o allegati. Usi link diretti alle pagine, indirizzi HTTP o HTTPS
  completi o link e-mail. Se la consegna non è confermata, rimuova i filtri e attenda
  che **Documenti** si aggiorni. Ricontrolli l’elenco prima di riprovare. Se invia lo stesso
  file due volte, i destinatari lo ricevono due volte.
- Con **Emetti documenti** può emettere il **conteggio annuale** per chi ha ricevuto almeno una
  fattura non annullata il cui periodo di fatturazione rientra interamente nell’anno scelto.
  Può anche emettere la **panoramica fiscale** per i produttori con immissioni in rete o accrediti
  per energia locale nell’anno scelto e la **panoramica delle tariffe** in vigore alla data scelta
  (di default oggi) per tutti i partecipanti attuali. Se emette di nuovo un conteggio per lo stesso
  anno, o una panoramica per la stessa data, la versione precedente resta visibile al partecipante
  con la dicitura **Sostituito**. Le panoramiche per date diverse restano attuali in parallelo. I conteggi e le panoramiche vengono generati
  al momento dell’emissione. Attenda quindi che le fatture dell’anno siano definitive.

L’anno e i destinatari scelti in un modulo aperto restano selezionati anche dopo la mezzanotte.
Se riprova a caricare l’elenco dei destinatari, i dati inseriti restano invariati e non viene
inviato nulla. Con **Rimuovi i destinatari non disponibili** gli altri restano selezionati.

I partecipanti con un account ricevono sempre una notifica nell’app. In entrambe le finestre può
attivare **Avvisa anche i partecipanti per e-mail**, disattivato per impostazione predefinita.
openZEV invia una breve e-mail con un link a **I miei documenti**, senza allegati. Il risultato
indica quante e-mail sono in coda e quanti partecipanti sono stati esclusi perché privi di
indirizzo e-mail. Gli amministratori possono modificare il testo in **Piattaforma → Modelli →
Modelli e-mail**.

Anche se un’e-mail viene saltata o il suo inserimento in coda è incerto, il documento
è già disponibile in **I miei documenti**. Caricarlo o emetterlo di nuovo può
causare una seconda consegna.

- **Ritira**, accanto a **Scarica**, rende inaccessibile ai partecipanti un avviso caricato, ad
  esempio se lo ha inviato alla persona sbagliata. I dati e il file vengono conservati. La riga
  rimane nell’elenco con l’indicazione del ritiro. Per correggere fatture, conteggi e altri
  documenti emessi occorre emetterli di nuovo. Non è possibile ritirarli.
- **Consegna il contratto nella casella**, nel menu delle azioni della pagina **Partecipanti**,
  consegna al partecipante l’ultimo contratto emesso a suo nome. La consegna richiede sempre
  un’azione esplicita, perché il contratto viene emesso anche quando lo scarica per consultarlo o
  stamparlo. Se non ha ancora emesso alcun contratto, lo scarichi prima.

Gli utenti con accesso in lettura possono consultare questa pagina, ma non caricare, emettere,
ritirare o consegnare documenti.

## Fatture per periodo

La scheda **Fatture** mostra un periodo di fatturazione alla volta. Può cambiare periodo,
visualizzare le fatture in una determinata fase o limitare l’elenco alle righe che richiedono un
intervento.

### Navigazione tra i periodi

Nella barra dei comandi in alto trova i seguenti elementi.

- Il **nome del periodo**, ad esempio `Settembre 2026` per un mese o `Luglio – settembre 2026` per
  un trimestre. Passi il puntatore sul nome per vedere le date esatte. Faccia clic per scegliere
  uno dei periodi recenti, ciascuno con le rispettive date.
- I pulsanti **‹** e **›** ai lati del nome per passare al periodo precedente o successivo.
- A destra, le **azioni di gruppo** per il periodo (si veda [Azioni singole e
  collettive](#azioni-singole-e-collettive)).

![Panoramica del periodo di fatturazione](../screenshots/08-invoices.png)

Se le date selezionate non corrispondono a un periodo di fatturazione completo, accanto alle date
compare **Non è un periodo di fatturazione** e sopra la tabella appare un avviso. Può succedere
con un vecchio segnalibro o aprendo una fattura mensile dopo il passaggio alla fatturazione
trimestrale. Può ancora approvare e inviare le fatture esistenti, registrarne il pagamento e
rigenerare i PDF. Da questa pagina non può però creare nuove fatture per l’intervallo indicato.

Il pulsante nell’avviso (ad esempio **Mostra luglio – settembre 2026**) apre il periodo completo
che comprende le date selezionate. I pulsanti **‹** e **›** portano al periodo completo più vicino
nella direzione scelta.

Il periodo predefinito dipende dalla frequenza di fatturazione del RCP selezionato.

**Selezione del periodo**

- Per impostazione predefinita appare l’ultimo periodo di fatturazione **concluso** secondo l’ora
  svizzera. I periodi scelti da lei restano invariati. Se sta registrando un pagamento o modificando
  un costo aggiuntivo, il periodo predefinito si aggiorna solo dopo la chiusura del modulo.
- Se la comunità è nuova e nessun periodo si è ancora concluso, la pagina mostra il **primo
  periodo** che corrisponde all’intervallo di fatturazione della comunità.
- Un link con le date del periodo (`?period_start=…&period_end=…`), ad esempio da una scheda
  della panoramica, da una segnalazione o da un segnalibro, apre **esattamente quel periodo**.
  Questo vale anche per i periodi precedenti a una modifica dell’intervallo di fatturazione.
  Se la data di inizio precede la costituzione della comunità, la pagina mostra invece il periodo
  predefinito e aggiorna l’URL nella barra degli indirizzi.
- **Periodo precedente** si ferma al primo periodo fatturabile della comunità. Anche il menu dei periodi
  predefiniti rispetta questo limite. Se cambia l’intervallo di fatturazione, i periodi già
  interamente pagati secondo il vecchio intervallo restano chiusi. Al posto di **Genera** trova un
  link alla fattura corrispondente. Se una fattura bloccata si sovrappone al nuovo periodo solo in
  parte, openZEV segnala il conflitto e mostra un link alle fatture che impediscono la generazione.

Se cambia periodo, comunità o account, la ricerca e il filtro sullo stato di elaborazione si
azzerano. La selezione di un periodo conserva gli altri parametri dell’URL. Quando ricarica la
pagina o torna indietro nel browser, openZEV legge il periodo dall’URL. Se cambia comunità, il
periodo resta lo stesso ove possibile. Se la nuova comunità ha un intervallo di fatturazione
diverso, si apre il periodo che comprende l’ultimo giorno di quello precedente. Ad esempio, da
settembre in una comunità con fatturazione mensile passa a luglio–settembre in una con
fatturazione trimestrale, e viceversa. Se il periodo precede l’inizio della comunità, si apre
quello predefinito. Se l’aggiornamento non riesce, restano visibili le righe già caricate e il
pulsante **Riprova**.

### Tabella riepilogativa del periodo

La tabella include tutti coloro che hanno partecipato al RCP durante il periodo. Anche senza un
contatore personale si può ricevere una quota di energia o di spese comuni, oppure una bozza a
importo zero se non ci sono addebiti. Se una successiva modifica delle date di partecipazione
esclude il periodo, può comunque aprire la fattura esistente e gestirne la consegna o il pagamento.
Una bozza fuori dal periodo di partecipazione compare in **Problemi**. Scelga **Verifica bozza**
e corregga le date o elimini la bozza superata. **Approva tutte** rimane nascosto finché non ha
risolto tutti questi casi.

| Colonna | Descrizione |
|---|---|
| **Partecipante** | Nome attuale, link alla fattura e date di partecipazione rilevanti. L’ubicazione dei contatori distingue più partecipazioni della stessa persona. Eventuali problemi figurano sotto il nome. |
| **Avanzamento** | Dati di misura → Fattura → Approvata → Inviata → Pagata. I segni di spunta indicano le fasi concluse, gli indicatori animati le attività in corso e i simboli rossi i problemi. |
| **Importo (CHF)** | Importo della fattura o *–* se non ci sono fatture valide. |
| **Azioni** | Prossimo passo e menu **Altro**. Per gli utenti con accesso in lettura e i gestori delle comunità disattivate rimangono disponibili **Esamina il conflitto**, **Apri PDF** e **Mostra cronologia e-mail**. |

- La tabella mostra i nomi attuali dei partecipanti. Il PDF conserva il destinatario al momento
  della fatturazione. Le date **Entrata il** e **Uscita il** indicano i cambiamenti nel periodo.
- Selezioni il numero della fattura per aprirne i dettagli. Quando torna alla tabella, il periodo
  resta selezionato. Per le righe senza fattura vede se la fattura deve ancora essere creata o se
  la creazione è in corso. Le fatture annullate mantengono il link ma non mostrano alcun importo
  fatturato. Se dopo l’annullamento rigenera le fatture del periodo, sotto la nuova fattura trova
  il link alla precedente, ad esempio **Sostituisce OZV-00014 (annullata)**.
- L’elenco dei problemi indica i contatori interessati con i giorni mancanti o parziali, eventuali
  sovrapposizioni che bloccano la generazione (fattura emessa o bozza che supera il periodo), errori
  nella creazione del PDF, invii non riusciti o dall’esito incerto e fatture approvate per
  partecipanti senza indirizzo e-mail. In quest’ultimo caso consegni la fattura manualmente e scelga
  **Segna come inviata**. La verifica delle letture segnala se nel periodo non è stato assegnato
  alcun contatore a un partecipante. Un contatore comune e le sue lacune figurano solo sulla riga
  del titolare. Se passa da **Personale** a **Comunitaria**, il contatore viene conteggiato una volta
  sola e le lacune delle due assegnazioni vengono sommate. Dopo un cambio di titolare, ogni riga
  considera solo i giorni della rispettiva assegnazione.
- **Già fatturato** indica che una o più fatture inviate o pagate coprono il periodo. Ad esempio,
  tre fatture mensili possono coprire un intero trimestre. Non occorre una nuova fattura. Il link
  apre una delle fatture interessate.

Sugli schermi stretti ogni riga diventa una scheda. In alto compaiono nome e importo (in *CHF*),
seguiti dall’avanzamento e dalle azioni.

### Nessun risultato

Se nel periodo non ci sono né partecipanti attivi né fatture, la pagina propone tre link.

- **Aggiungi partecipanti** per aggiungere o controllare le schede dei partecipanti.
- **Assegna punti di misura** per verificare le assegnazioni.
- **Verifica tariffe** per configurare i prezzi.

## Azioni singole e collettive

Su ogni riga il pulsante con il bordo evidenziato indica il passo successivo, a seconda dello
stato della fattura. Se è disponibile una sola azione aggiuntiva, compare un secondo pulsante. Se
ce ne sono diverse, le trova sotto **Altro**.

| Stato | Passo successivo | Altre azioni |
| --- | --- | --- |
| *(nessuna)* / Annullata | **Genera fattura** / **Genera di nuovo** | Elimina fattura (se annullata), Apri PDF, Genera/Rigenera PDF |
| Bozza | **Approva** | Rigenera fattura (oppure Esamina il conflitto / Vedi la fattura di copertura, si veda sotto), Elimina fattura, Apri PDF, Genera/Rigenera PDF |
| Approvata | **Invia e-mail** oppure **Verifica invio** se l’esito è incerto | Segna come inviata, Apri PDF, Genera/Rigenera PDF |
| Inviata | **Segna come pagata** / **Segna il resto come pagato** | Registra pagamento, Apri PDF, Genera/Rigenera PDF, Invia nuovamente e-mail |
| Pagata | — | Apri PDF, Genera/Rigenera PDF |

Il menu **Altro** raggruppa prima le azioni relative alla fattura, poi quelle per il PDF e infine
quelle per l’e-mail. **Apri PDF** compare appena il documento è stato salvato.

Gli amministratori vedono **Elimina fattura** anche per le fatture approvate, inviate e pagate
senza pagamenti né note di credito. I gestori non possono eliminare una fattura annullata che era
già stata approvata. La fattura resta in archivio con il suo numero.

Se il periodo comprende più righe, può cercare per nome, numero di fattura o ID del contatore per
cui mancano dati. Per un partecipante con più righe può cercare anche per ubicazione del
contatore. L’ordine delle parole è libero. Ad esempio, `muller 014` trova la fattura `OZV-00014`
di Müller.

Combini la ricerca con **Bozze**, **Approvate**, **Inviate** o **Problemi**. Quest’ultimo filtro
comprende anche le fatture approvate senza indirizzo e-mail e quelle pagate con letture corrette
in seguito. Finché ci sono problemi, il numero resta visibile anche con il filtro attivo. Per
mantenere solo la ricerca, scelga **Tutte** o selezioni di nuovo il filtro attivo. Se il filtro
nasconde tutti i risultati, **Mostra le righe corrispondenti** ha lo stesso effetto. **Mostra
tutte le righe** azzera sia la ricerca sia il filtro.

I conteggi e le **azioni di gruppo** riguardano l’intero periodo, comprese le righe nascoste. Il
pulsante con sfondo colorato indica l’azione consigliata e il numero di fatture interessate, ad
esempio *Approva 4 fatture*. Le altre azioni compaiono accanto o sotto **Altre azioni di gruppo**.
**Invia tutte** conta le fatture approvate con un indirizzo e-mail. Rimane disattivato finché è in
corso un invio o una verifica. Sulla singola riga **Invia e-mail** resta disattivato durante la
verifica dell’invio di quella fattura.

**Scarica tutti i PDF** include il PDF disponibile per ciascuna riga del periodo.
Se manca ancora il PDF di una fattura sostitutiva, lo ZIP omette la riga.
Per scaricare il PDF originale separatamente, apra la fattura originale dalla
riga della fattura sostitutiva.

### Esportazione delle righe di fattura in CSV

In **Fatturazione → Fatture**, scelga un periodo e selezioni **Posizioni di fattura (CSV)**. Il
file comprende l’ultima fattura di ciascun partecipante per le date selezionate, incluse le bozze,
indipendentemente dai filtri. Riporta i nomi attuali dei partecipanti, che possono differire da
quelli nel PDF. Sono escluse le fatture annullate, le versioni precedenti e le note di credito
separate. Gli accrediti sulla fattura mantengono il loro segno.

L’esportazione esclude i pagamenti e gli arrotondamenti sul totale della fattura. Per i RCP
assoggettati all’IVA, l’IVA viene aggiunta separatamente sulla fattura. Se il prezzo comprende
l’IVA, l’imposta è già inclusa nelle posizioni interessate. La somma delle posizioni può quindi
differire dal totale della fattura.

Importi il file in formato UTF-8 con la virgola come separatore e il punto decimale. Imposti gli
identificatori e i numeri di fattura su **Testo** per conservare gli zeri iniziali. I testi che
assomigliano a formule possono iniziare con un apostrofo di protezione.

Se la generazione delle fatture supera il tempo previsto o la panoramica segnala dati incompleti,
scelga **Riprova**. Non appena la panoramica aggiornata contiene tutte le posizioni, può esportare
le fatture attuali del periodo anche se alcune fatture sostitutive non sono mai state generate.

### Esportazione dell’elettricità fatturata in Excel

Gli amministratori, i gestori e gli utenti con accesso in lettura possono scaricare **Elettricità
(XLSX)** in **Rapporti → Documenti annuali**. Usi l’anno selezionato oppure scelga **Periodo
personalizzato**, ad esempio dal 1° luglio al 30 giugno. Per il periodo di fatturazione attuale
passi da **Fatturazione → Fatture**. Se il pulsante non è visibile, apra **Altre azioni di gruppo**.
La cartella di lavoro riguarda sempre l’intera comunità, indipendentemente dai filtri.

- **Elettricità fatturata** comprende anche vendite, immissione e costi aggiuntivi. Non addebiti una
  seconda volta gli importi già fatturati separatamente. Confronti le assegnazioni e le
  denominazioni attuali dei contatori con i contratti di locazione. Prima di usare i totali,
  verifichi le fatture sovrapposte e la riga **Di cui non assegnato**. In presenza di più contatori
  di consumo, di un contatore sostituito durante il periodo di fatturazione, di lacune o di
  assegnazioni in conflitto, l’intero importo resta unito e va attribuito manualmente. Un contatore
  di produzione separato non ha questo effetto: i suoi ricavi e i suoi costi fissi figurano nella riga del
  contatore di consumo.
- Filtri **Periodi** in base alle date di fatturazione. Contano solo le fatture intere, emesse e non
  annullate. Una fattura a cavallo di due anni è esclusa da entrambi i totali annuali. Per
  includerla, scelga un intervallo che la comprenda per intero. I filtri non modificano i totali.
- In **Riconciliazione** verifichi le fatture escluse e le note di credito. Una nota di credito di
  CHF 15 riduce la fattura originaria da CHF 100 a CHF 85, anche se viene emessa più tardi. Nel
  periodo successivo compare con importo zero. Le note di credito modificano solo gli importi in
  CHF. I pagamenti e i rimborsi non cambiano i costi fatturati. Conservi il file usato per la
  chiusura, così potrà confrontarlo con correzioni e annullamenti successivi.

## Generazione delle fatture

1. Selezioni il periodo di fatturazione desiderato.
2. Controlli il filtro **Problemi**, visibile solo in presenza di problemi. Verifichi che i dati
   di misura dei partecipanti a cui intende fatturare i consumi siano completi.
3. Scelga **Genera fattura** sulla singola riga oppure usi l’azione di gruppo. Controlli prima
   entrambi i numeri. Ad esempio, *Genera 1 fattura e sostituisci 2 bozze* ricalcola anche le due
   bozze e assegna loro nuovi numeri di fattura. Per conservarle, generi la fattura mancante
   singolarmente.

Ogni riga in coda mostra *Creazione della fattura…* finché non compare la nuova fattura. Nel
frattempo non può approvare o eliminare la bozza dall’elenco. Anche la generazione e
l’approvazione collettive sono disattivate.

La pagina controlla per un massimo di 90 secondi lo stato delle fatture in coda e dei relativi
PDF, anche se il processo in background non ha ancora creato alcuna fattura. Se l’elaborazione
dura più a lungo, scelga **Riprova** per verificare l’esito prima di avviare una nuova
generazione. Se cambia periodo o comunità, la pagina smette di controllare il periodo precedente.

openZEV ripartisce l’energia e applica le tariffe per creare una fattura in **bozza**.

Le letture di consumo e di produzione della comunità devono avere lo stesso intervallo per tutto
il periodo di fatturazione. Per il premio legale sull’energia immessa in rete servono letture ogni
quarto d’ora. Con i totali giornalieri, il calcolo abbina produzione e consumo dell’intera
giornata anche se avvenuti in momenti diversi. Per le tariffe statiche il prezzo all’inizio
dell’intervallo vale per tutta la sua durata. Usi intervalli più brevi per distinguere le fasce
orarie o tenere conto della simultaneità di produzione e consumo.

Per le importazioni orarie più vecchie, si veda [Correzione delle vecchie importazioni
orarie](05-metering-import.md#correzione-delle-vecchie-importazioni-orarie).

Le richieste di generazione contemporanea per lo stesso partecipante vengono eseguite in sequenza.
Le seguenti regole di rigenerazione si applicano ai periodi di fatturazione sovrapposti.

Per errori relativi alla fonte dei prezzi o all’accordo di remunerazione, scelga **Verifica
tariffe**. Per letture incompatibili con il premio, scelga **Importa letture**. Se l’elaborazione
supera il tempo previsto, può aggiornare lo stato. Se è già noto un [problema con i prezzi
dinamici](07-tariff-configuration.md#come-leggere-il-prezzo-di-una-tariffa-dinamica), la generazione
in blocco viene interrotta prima dell’inserimento in coda.

### Rigenerazione di una fattura esistente

Finché la fattura è in **Bozza**, scelga **Altro → Rigenera fattura** per sostituirla con una
nuova bozza ricalcolata, ad esempio dopo aver corretto i dati di misura o le tariffe. Le fatture
approvate, inviate e pagate sono bloccate e non si possono rigenerare.

Se una fattura già emessa o una bozza che si estende oltre il periodo impedisce la rigenerazione,
il menu propone **Esamina il conflitto**. Se fatture inviate o pagate di altri periodi coprono già
il periodo scelto, propone **Vedi la fattura di copertura**.

I [costi aggiuntivi](07-tariff-configuration.md#costi-una-tantum) una tantum sono salvati
separatamente e vengono riaggiunti alla nuova bozza.

> **Suggerimento:** Può generare fatture anche con dati di misura incompleti, ma i totali
> potrebbero essere imprecisi. Colmi prima le lacune.

### Correzioni delle letture dopo l’emissione

Quando conferma una correzione delle letture o elimina un’importazione, le fatture restano
invariate, compresi importi, PDF e dati di consegna. Le fatture interessate rimangono visibili con
il filtro **Problemi**. Nella colonna **Avanzamento** un punto esclamativo rosso contrassegna la
fase dei dati di misura.

In **Azioni**, scelga **Verificare le correzioni** per vedere il motivo della segnalazione e
l’intervento possibile. Nel dettaglio della fattura i gestori e gli utenti con accesso in lettura
vedono l’ID della consegna o il nome del file CSV e gli intervalli modificati. In **Panoramica**,
tra i controlli preliminari compare la fase **Correzioni dei dati**, con un link alla pagina di
fatturazione del periodo.

Il link **Apri il protocollo di importazione**, indicato da una freccia, apre le [modifiche delle
letture registrate](05-metering-import.md#modifiche-delle-letture-registrate) per l’importazione
di origine. Le date interessate servono da riferimento. Resta visibile l’intera cronologia
conservata per l’importazione. La sola consultazione non elimina la segnalazione sulla fattura.

| Stato della fattura | Cosa fare |
| --- | --- |
| **Bozza** | Dopo la conferma, **Rigenera fattura** crea una nuova bozza con i valori corretti. |
| **Approvata / Inviata** | In assenza di pagamenti, scelga **Creare una fattura sostitutiva**. Con un’unica conferma annulla l’originale e crea una nuova bozza. Per una fattura inviata con pagamenti registrati, scelga prima **Correggi fattura → Storna la fattura**. |
| **Pagata** | Scelga **Correggi fattura → Storna la fattura**, poi **Creare una fattura sostitutiva**. I pagamenti e gli accrediti parziali lasciano aperta la segnalazione. |

Esegua le correzioni prima di [rimuovere i dati di contatto di un ex
partecipante](03-participant-management.md#rimozione-dei-dati-di-contatto-dopo-luscita). In seguito
potrà ancora consultare la fattura originale, ma non potrà più vedere l’anteprima di un ricalcolo,
rigenerare la fattura o emetterne una sostitutiva.

Prima della rigenerazione o della sostituzione, il dettaglio della fattura mostra il totale
previsto e le variazioni delle quantità di energia in base alle letture e alle tariffe attuali.
L’anteprima compare accanto al pulsante sugli schermi grandi e sopra il pulsante sui telefoni.

L’importo attuale, quello previsto e la differenza con il relativo segno compaiono in chiaro. Se
l’importo non cambia, compare una sola volta. Una sola riga indica gli eventuali spostamenti tra
energia locale e di rete. Per le altre variazioni sono indicate le quantità precedenti e quelle
nuove. Sotto il pulsante resta il link all’importazione di origine.

Durante il caricamento o se il calcolo non riesce, non può confermare. Se l’anteprima non è
disponibile, scelga **Riprova**. In caso di errori della fonte dei prezzi, trova anche **Verifica
tariffe**. L’anteprima lascia invariati la fattura e il suo numero. Alla conferma openZEV ripete
il calcolo, tenendo conto di eventuali modifiche intervenute nel frattempo.

Il PDF di una bozza segnalata reca l’indicazione **PDF salvato – modifiche non ancora incluse**.
Per una fattura emessa compare **Fattura emessa – originale**. Il documento resta quello emesso.
Se interrompe il ricalcolo o il calcolo non riesce, l’indicazione rimane visibile. Sulla nuova
bozza ricalcolata non compare più l’avviso delle modifiche in sospeso.

La fattura originale resta in archivio con il suo importo e il suo PDF. Se il calcolo della
fattura sostitutiva per una fattura non pagata non riesce, l’originale resta valido. La fattura
sostitutiva si apre per la verifica prima dell’approvazione o dell’invio. Il messaggio confronta
il vecchio e il nuovo importo, indica esplicitamente se l’importo è invariato ed elenca le
variazioni dei totali energetici. Gli utenti con accesso in lettura e i gestori delle comunità
disattivate possono consultare i dettagli senza modificarli.

Lo storno integrale è possibile per una fattura di importo positivo se vi sono pagamenti non
ancora accreditati o un credito applicato. In assenza di entrambi, la segnalazione resta aperta.
Non si possono stornare le fatture di importo zero né i versamenti a favore dei partecipanti.

I partecipanti vedono la segnalazione sulle proprie fatture inviate e pagate, senza i dettagli
interni dell’importazione né le azioni di gestione.

## Verifica delle fatture

Per aprire il dettaglio, faccia clic sul numero sottolineato della fattura nella colonna
**Partecipante**.

### Dettaglio della fattura

Per abbinare un pagamento usi **Copia** accanto a **Riferimento di pagamento**. Il riferimento
viene copiato senza spazi e con gli zeri iniziali. Se il PDF include una QR-fattura, il riferimento
compare sia sulla ricevuta sia nella sezione pagamento.

![Pagina di dettaglio della fattura](../screenshots/08b-invoice-detail.png)

A destra, nella stessa posizione dell’azione di correzione, compare il prossimo passo da compiere.
Per una bozza è **Approva**, per una fattura approvata **Invia e-mail**. Per le fatture inviate
trova **Segna come pagata** nella scheda dei pagamenti. Finché l’e-mail è in coda, il pulsante di
invio è occupato. Se l’invio non riesce, compare un errore e il pulsante torna disponibile. Le
correzioni in sospeso hanno la precedenza sulle azioni ordinarie.

Gli utenti con accesso in lettura e i gestori di comunità disattivate possono aprire il PDF, ma
non apportare modifiche. Se il caricamento di un PDF salvato non riesce, scelga **Riprova** per
ricaricarlo senza rigenerare la fattura. A chi ha accesso in sola lettura non viene chiesto di
generare il documento.

L’intestazione indica la fattura, il destinatario, il periodo di fatturazione e lo **stato**.
**Bozza** e **Pagata in parte** compaiono in giallo scuro, **Approvata**, **Inviata** e **Pagata**
in verde, **Annullata** in rosso. I partecipanti vedono se la fattura è da pagare, scaduta o
pagata. Sul PDF non figura più una riga di stato. Solo le bozze e le fatture annullate recano la
dicitura **Bozza** o **Annullata**.

Sotto l’intestazione, due file di riquadri riepilogano i dati del PDF.

- **Totale CHF** (riquadro scuro) indica l’importo finale fatturato.
- **Subtotale CHF** indica l’importo prima dell’IVA.
- **IVA CHF** indica l’IVA sulla fattura. Se il RCP è assoggettato all’IVA e il PDF riporta
  separatamente, dopo l’IVA, un compenso a un produttore o una partita di giro, il PDF indica anche il subtotale delle prestazioni. La suddivisione rispecchia la
  base imponibile salvata per quella fattura. Anche le note di credito riprendono l’IVA originale.

Se il RCP è assoggettato all’IVA, controlli le bozze create prima della modifica del trattamento
IVA dell’immissione in rete. Rigeneri quelle che comprendono immissioni prima dell’approvazione
singola o collettiva. La sola approvazione non applica le [regole di
fatturazione](08-billing-allocation-explained.md#arrotondamento-e-iva) attuali.

Se il RCP arrotonda ai 5 centesimi
([configurazione](02-zev-setup.md#arrotondamento-a-5-centesimi)), il riquadro del totale indica
anche l’arrotondamento incluso, ad esempio *incl. arrotondamento CHF -0.01*.

In **Pagamenti**, i gestori e gli utenti con accesso in lettura vedono l’importo ricevuto, il
saldo aperto e una riga per ogni pagamento con data, importo, nota e nome di chi l’ha registrato.
Per le fatture inviate i gestori trovano qui **Registra pagamento** e **Segna come pagata** (si
veda [Registrazione dei pagamenti](#registrazione-dei-pagamenti)). I partecipanti vedono lo stato
della fattura, senza i dettagli dei pagamenti.

**Totali energetici:**

| Indicatore | Descrizione |
|---|---|
| Locale kWh | Energia consumata dalla produzione locale (solare). |
| Rete kWh | Energia prelevata dalla rete esterna. |
| Immissione in rete kWh | Energia reimmessa nella rete. |

**Documento della fattura** — sotto i totali, il visualizzatore integrato mostra il PDF salvato,
lo stesso file che il partecipante riceve per e-mail. Le posizioni sono raggruppate per
**categoria tariffaria** (ad esempio energia o tasse), con un totale parziale per gruppo. Ogni
posizione riporta il tipo, la descrizione, la quantità, il prezzo unitario in CHF e il totale.

Se il PDF non esiste ancora, i gestori e gli amministratori vedono **Genera PDF**. I partecipanti
vedono un messaggio che indica che il documento non è disponibile, poiché l’API non consente loro
di generarlo. Il visualizzatore compare appena il documento è pronto.

> **Nota:** Le fatture non sono modificabili direttamente. Corregga i dati di base e rigeneri la
> bozza. Se qualcuno ha aderito alla comunità o l’ha lasciata durante il periodo, verifichi se nelle
> bozze precedenti figurano [canoni mensili o annui](07-tariff-configuration.md#canone-fisso) per
> mesi in eccesso. Rigeneri le bozze interessate prima dell’approvazione. Gli importi delle fatture
> emesse restano invariati.

## Approvazione delle fatture

Con l’approvazione conferma di aver verificato la fattura e ne blocca gli importi.

1. Individui la bozza nella panoramica del periodo.
2. Scelga **Approva** sulla riga o nel dettaglio della fattura. Con **Approva tutte** può approvare
   tutte le bozze del periodo.

Durante l’approvazione di una singola fattura può cambiare vista. Il messaggio di conferma o di
errore compare solo se rimane sulla stessa fattura o sullo stesso periodo.

La data di approvazione diventa la data della fattura. Da quel giorno decorre il termine di
pagamento. Invii quindi la fattura al più presto. Le date indicate sulla bozza sono provvisorie.

**Approva tutte** indica il numero di fatture approvate e spiega perché le altre bozze sono
bloccate. Può aprire anche una bozza con dati di pagamento incompleti. Nel PDF compare un avviso
al posto della sezione pagamento della QR-fattura.

- Corregga gli indirizzi mancanti o non validi e ripeta l’approvazione.
- Rigeneri la bozza se è cambiato l’emittente o il conto associato al riferimento oppure se la
  bozza riporta un QR-IBAN senza riferimento QR.

## Generazione e gestione dei PDF

La fattura e il relativo PDF vengono generati separatamente.

- **Genera PDF** crea il documento se la fattura ne è ancora sprovvista.
- **Rigenera PDF** sostituisce il PDF esistente, ad esempio dopo un aggiornamento del modello
  HTML.
- **Apri PDF** — apre il PDF generato in una nuova scheda del browser.

Queste azioni sono disponibili nella riga della fattura quando applicabile. **Scarica tutti i PDF**
nella barra dei comandi scarica insieme i documenti del periodo.

Se i dati del documento continuano a cambiare durante la generazione, la procedura può
interrompersi con l’indicazione **PDF mancante**. Quando le modifiche sono concluse, scelga di
nuovo **Genera PDF**. In caso di invio per e-mail, openZEV riprova automaticamente. Esauriti i
tentativi, l’errore compare nel registro di audit.

Se in un modello personalizzato manca la seconda riga dell’indirizzo, chieda a un amministratore
di [aggiornare il modello PDF](14-admin-console.md#modelli-pdf-delle-fatture). Rigeneri quindi i
PDF interessati.

## Link di accesso per i partecipanti

L’opzione [Codice QR del partecipante](02-zev-setup.md#accesso-del-partecipante-tramite-fattura)
apre una fattura senza effettuare l’accesso. La pagina pubblica include l’[Informativa sulla privacy
dell’operatore](14-admin-console.md#privacy) nella lingua della fattura quando disponibile.

Se il link non è stato revocato, nel dettaglio della fattura i gestori e gli amministratori vedono la
scheda **Link di accesso per i partecipanti**.

- **Stampato dal** indica quando openZEV ha creato il link.
- **Ultima apertura** indica la data dell’ultima visita registrata oppure **Mai aperto**. openZEV
  registra al massimo una visita all’ora. Anche l’apertura del link da parte sua conta come visita.
  L’apertura del solo grafico o PDF non conta come visita.
- **Revoca il link** disattiva il codice QR del partecipante su tutte le copie stampate di questa
  fattura, anche se la comunità riattiva in seguito l’accesso per i partecipanti.

### Revoca di un link

Il link non scade. Scelga **Revoca il link** se la fattura è stata recapitata all’indirizzo
sbagliato, se una copia è andata persa o se il link è finito in un registro condiviso.
I link delle altre fatture restano validi. openZEV annota la revoca nel
[registro di audit](14-admin-console.md#registro-di-audit). Il PDF salvato resta disponibile per
il download. Dopo aver effettuato l’accesso, il partecipante può ancora aprire la copia ricevuta
in **I miei documenti**.

Dopo il [ripristino di una comunità](18-backups.md#altre-informazioni-utili), controlli i link
attivi al momento del backup. Revochi nuovamente quelli a cui potrebbero aver avuto accesso
persone non autorizzate.

Se invia di nuovo il PDF salvato, la copia contiene il vecchio codice. Se il partecipante deve
mantenere l’accesso, rigeneri il PDF con l’accesso per i partecipanti attivo e invii la nuova copia.

## Invio delle fatture per e-mail

Una volta approvata una fattura, può inviarla via e-mail al partecipante.

1. Faccia clic su **Invia e-mail** sulla riga di una fattura approvata (o **Invia tutte**).
2. openZEV mette l’e-mail in coda e ne controlla l’esito per un massimo di cinque minuti, comprese
   le pause tra i tentativi automatici. Con **Invia tutte**, il controllo riguarda ogni e-mail
   messa in coda.
3. Durante l’attesa il pulsante è disattivato e mostra **Invio in corso…**.
4. Nella riga della fattura, la fase **Inviata** si aggiorna automaticamente in base all’esito. In
   caso di errore compare anche un messaggio in rosso sotto il nome del partecipante.

Per inviare un’altra copia di una fattura già inviata, scelga **Altro → Invia nuovamente
e-mail**.

Se annulla o sostituisce una fattura, openZEV interrompe l’invio delle e-mail
ancora in coda. Se il trasferimento al server di posta è già iniziato, l’e-mail
potrebbe comunque arrivare. In caso di dubbio, chieda al destinatario prima
di inviare la fattura sostitutiva.

Se ha già consegnato la fattura in altro modo, ad esempio su carta, scelga **Altro → Segna come
inviata** sulla fattura approvata. Lo stato passa a **Inviata** senza che venga spedita
un’e-mail.

### Cronologia delle e-mail

Dopo un tentativo di invio, scelga **Mostra cronologia e-mail** sulla riga della fattura o nel
menu **Altro** per controllare il destinatario, l’ora, lo stato ed eventuali errori.

**Vai a E-mail** limita la vista alla fattura selezionata. Scelga **Mostra cronologia** per
[ripetere un invio non riuscito](10-email-configuration.md#cronologia-delle-e-mail). **Rimuovi
filtro fattura** ripristina l’elenco degli invii. Quando torna a **Fatture**, il periodo di
fatturazione resta selezionato.

## Registrazione dei pagamenti

Quando un partecipante salda l’intera fattura, scelga **Segna come pagata** sulla riga della
fattura inviata. Con un solo clic registra il saldo in data odierna e la fattura passa
allo stato **Pagata**. Se ha già registrato un acconto, l’azione si chiama **Segna il
resto come pagato** e registra soltanto l’importo residuo.

Per specificare l’importo o la data del pagamento scelga **Registra pagamento** nel menu **Altro**
della riga o nella scheda **Pagamenti** della fattura.

![Finestra di registrazione di un pagamento](../screenshots/08h-record-payment-dialog.png)

1. Indichi l’importo, la data del pagamento ed eventualmente una nota, ad esempio il riferimento
   bancario. Il valore proposto corrisponde al saldo ancora dovuto e non può essere superato.
   La data non può essere futura.
2. Faccia clic su **Registra pagamento**.

Durante il salvataggio, le azioni relative ai pagamenti sono disattivate nella tabella o nella
scheda utilizzata, anche se chiude la finestra di dialogo. Al termine dell’operazione, nel
dettaglio della fattura vede i pagamenti, il saldo e lo stato aggiornati.

Se l’importo versato non copre il totale, lo stato della fattura è **Pagata in parte** e la tabella
dei periodi indica che il pagamento è in corso. Quando i pagamenti coprono l’intero importo, lo
stato passa a **Pagata**. Con **Segna il resto come pagato** registra in una volta sola
tutto il saldo residuo.

![Pagamenti di una fattura saldata in parte](../screenshots/08f-invoice-payments.png)

Per una fattura a favore del produttore (totale negativo) non è disponibile **Registra pagamento**.
Con **Segna come pagata** registra il versamento integrale al produttore.

Se ha registrato un pagamento per errore, lo rimuova con l’icona del cestino sulla riga
corrispondente nella scheda **Pagamenti**. Se i pagamenti rimanenti non coprono più il totale,
la fattura torna allo stato **Inviata**. Non può rimuovere pagamenti da fatture annullate.

Per le fatture contrassegnate come pagate prima dell’introduzione della registrazione dei pagamenti
figura un unico pagamento per il totale, con la data in cui la fattura è stata segnata come pagata.

## Correzione di una fattura pagata con una nota di credito

Una fattura pagata o una fattura inviata per la quale ha già ricevuto pagamenti non può essere
eliminata né annullata direttamente. Per correggerla emetta una **nota di credito** (*Gutschrift*).
Apra la fattura e scelga **Correggi fattura** nella scheda **Note di credito**.

- **Storna la fattura** accredita l’intero importo ricevuto e annulla la fattura. La fattura
  annullata conserva il proprio numero. Ripeta poi la generazione per il periodo per emettere una
  fattura sostitutiva. Le due fatture rimandano l’una all’altra. Sotto il titolo della nuova
  compare **Sostituisce…** e sotto quello della fattura annullata **Sostituita da…**.
- **Accredita una parte** accredita l’importo che indica e lascia invariata la fattura. L’importo
  non può superare quanto ha già ricevuto e non ancora accreditato. Scelga questa opzione per una
  riduzione che riguarda l’intera fattura.

![Finestra di correzione della fattura](../screenshots/08i-correct-invoice-dialog.png)

Per un accredito parziale, openZEV ripartisce l’IVA in proporzione sull’intera fattura. Se la
fattura comprende soltanto partite di giro, la nota di credito non riporta alcuna IVA. Per
correggere singole voci di una fattura mista, storni la fattura, corregga i dati di fatturazione
ed emetta una fattura sostitutiva.

Indichi il **motivo**, che verrà stampato sulla nota di credito. Le note di credito hanno una
numerazione propria. Può modificare il prefisso predefinito **CN** nelle impostazioni della
comunità, in *Fatturazione e pagamento*. Dalla scheda può aprire il PDF. Gli amministratori
possono modificare il **modello PDF della nota di credito** in *Modelli*. Non appena il PDF è
pronto, il partecipante riceve una notifica e trova la nota in **I miei documenti** (tipo *Nota di
credito*). Anche se rigenera il PDF in un secondo tempo, la copia consegnata resta invariata.
Se compare **PDF non riuscito**, faccia clic su **Genera PDF** accanto al messaggio.

![Nota di credito su una fattura stornata](../screenshots/08g-invoice-credit-note.png)

Dopo l’emissione di una nota di credito non può più rimuovere i pagamenti né eliminare la fattura.
Le fatture senza importi da incassare, ad esempio i versamenti ai produttori, non si possono
correggere in questo modo. L’accredito di rettifica figura anche come voce negativa nel conteggio
annuale del partecipante.

Per verificare l’IVA su correzioni precedenti, apra la fattura originale e le relative note di
credito. Confronti l’IVA delle note con la quota dell’IVA originale corrispondente alla somma degli
accrediti prima dell’arrotondamento. Se rileva una differenza, comunichi al suo contabile il numero
della fattura, i numeri delle note di credito e gli importi IVA per la riconciliazione. Le note di
credito emesse mantengono gli importi registrati.

### Accredito sulla fattura successiva

Di norma openZEV **deduce l’accredito dalla fattura successiva** del partecipante, senza effettuare
un rimborso. Alla generazione della fattura, openZEV deduce dal totale le note di credito ancora
aperte, a partire dalla più vecchia, **dopo il calcolo dell’IVA**. Le singole voci, il subtotale,
l’IVA e il totale restano invariati. La fattura indica la nota di credito applicata e l’**Importo
dovuto**. È questo l’importo che figura nella QR-fattura, nell’e-mail e in **Registra pagamento**.

| | |
| --- | --- |
| Totale | CHF 108.10 |
| Nota di credito CN-00001 applicata | CHF -50.00 |
| **Importo dovuto** | **CHF 58.10** |

Se l’accredito supera il totale, l’importo dovuto è CHF 0.00. La sezione pagamento della QR-fattura
viene omessa e il credito residuo passa alla fattura successiva. Anche se il credito copre l’intera
fattura, occorre comunque completare la procedura. Scelga **Segna come pagata**. In questo caso
openZEV non registra alcun pagamento.

- **Le bozze riservano il credito.** Finché la bozza esiste, il credito che le è stato imputato
  risulta utilizzato. Se rigenera, elimina o annulla la bozza, il credito torna disponibile e viene
  imputato alla fattura sostitutiva.
- **L’annullamento e lo storno liberano il credito** a favore della fattura successiva. La fattura
  annullata continua a riportare i dati originali.
- **Se storna una fattura saldata in parte con un credito**, openZEV emette una nota di credito
  solo per l’importo effettivamente versato dal partecipante e rende nuovamente disponibile il
  credito utilizzato. Il partecipante recupera così esattamente quanto ha versato e utilizzato.
  Può stornare anche una fattura saldata interamente con un credito. La fattura viene annullata e
  il credito torna disponibile. Poiché non è stato versato denaro, non viene emessa un’altra nota
  di credito.
- **L’accredito parziale non può superare l’importo versato.** Se la fattura è stata saldata
  interamente con un credito, non è possibile un accredito parziale. La storni e la generi di nuovo.

### Rimborso di una nota di credito

Versi il saldo residuo al di fuori di openZEV. Nella fattura di origine scelga **Note di
credito → Rimborsa la nota di credito**. Indichi la data del versamento, aggiunga
un’eventuale nota e confermi. openZEV registra il rimborso dell’intero **saldo residuo**.

Un credito imputato a una bozza risulta utilizzato. Per rimborsarlo deve prima eliminare o
annullare la bozza. Ogni nota di credito indica lo stato (**Aperta**, **Utilizzata** o
**Rimborsata**), il saldo residuo e le fatture a cui è stata imputata.

Un credito ancora aperto impedisce di [rimuovere i dati di contatto di un ex
partecipante](03-participant-management.md#rimozione-dei-dati-di-contatto-dopo-luscita), anche se
la sua ultima fattura è stata pagata.

## Eliminazione delle fatture

Per eliminare dati errati o di prova, scelga **Altro → Elimina fattura** sulla riga della fattura
e confermi nella finestra di dialogo.

- I gestori possono eliminare le fatture in **Bozza** e le fatture **Annullate** che non sono mai
  state approvate.
- Gli amministratori possono eliminare le fatture in **qualsiasi stato**, purché non vi siano
  pagamenti o note di credito.

**L’eliminazione è definitiva.** La fattura viene rimossa dalla banca dati.

## Rapporti e conteggi annuali

Apra **Rapporti** (`/reports`) e selezioni un anno in alto. Per impostazione predefinita compare
l’ultimo anno civile concluso secondo l’ora svizzera. L’anno scelto da lei resta selezionato.

![Pagina dei rapporti](../screenshots/23-reports.png)

Gli **amministratori**, i **gestori** e gli **utenti con accesso in lettura** vedono dapprima il
rapporto annuale del RCP selezionato.

- **Indicatori principali** — **tasso di autoconsumo** annuo (quota della produzione del RCP
  consumata al suo interno), **grado di autosufficienza** (quota del consumo del RCP coperta dalla
  propria produzione), produzione e consumo totali, risparmio complessivo dei partecipanti e maggior
  ricavo complessivo dei produttori rispetto all’immissione in rete. Se sono disponibili i dati di
  misura dell’anno precedente, le relative percentuali compaiono sotto quelle dell’anno selezionato.
- **Andamento nell’anno** — le due percentuali mese per mese. Le linee tratteggiate indicano i
  valori dell’anno precedente. I mesi senza dati rimangono vuoti.
- **Vantaggio per partecipante** — consumo di ciascun partecipante, quota fornita dal RCP, grado di
  autosufficienza e risparmio. Il risparmio è la differenza tra quanto sarebbero costati gli stessi
  kWh al prezzo medio di rete delle sue fatture e l’importo fatturato per l’energia del RCP.
  Il rapporto considera le fatture approvate, inviate o pagate. Esclude le bozze e le fatture
  annullate. Se il partecipante non ha fatture per quell’anno, non compare alcun risparmio.
- **Vendita locale vs. remunerazione immissione** — per ogni produttore indica il ricavo della
  vendita nel RCP, quanto avrebbero reso gli stessi kWh immessi in rete e la differenza (**maggior
  ricavo**). Il confronto considera tutte le tariffe di immissione applicabili in ogni intervallo,
  comprese le fasce percentuali basate sul prezzo di rete, i minimi contrattuali e i prezzi
  recuperati. Un maggior ricavo negativo indica che il prezzo del RCP era inferiore alla tariffa di
  immissione.

  Un trattino **—** indica che il confronto non è disponibile. Può mancare una tariffa, una fascia
  percentuale o un prezzo, oppure una fattura può risalire a prima che openZEV memorizzasse il
  valore di confronto. Può [rigenerare solo le bozze](#rigenerazione-di-una-fattura-esistente).
  Per le fatture già emesse il valore mancante non può essere aggiunto a posteriori. I prezzi
  necessari solo per il confronto non bloccano la fatturazione.

Le percentuali seguono le stesse definizioni del **Bilancio energetico**, quindi i dati coincidono.
Se per un anno mancano i dati di misura, compare un breve avviso.

Selezioni l’icona di download accanto a un grafico o all’intestazione di una tabella per salvare la
sezione in formato CSV. **Andamento nell’anno** esporta i kWh e le percentuali mensili per entrambi
gli anni. Per i mesi senza letture i kWh sono pari a zero e le percentuali rimangono vuote. I file
delle tabelle includono nomi e ID dei partecipanti nell’ordine visualizzato, senza i totali. I campi
relativi ai confronti mancanti restano vuoti.

In Excel usi **Dati → Da testo/CSV** con **UTF-8** e **Virgola**. Mantenga i nomi in formato testo.
Il CSV usa il punto decimale. Se Excel si aspetta la virgola decimale, disattivi il rilevamento
automatico del tipo e scelga **Trasforma dati**. Per le colonne numeriche usi [**Cambia tipo → Usa
impostazioni
locali**](https://learn.microsoft.com/en-us/power-query/data-types#document-or-project-locale) con
**Numero decimale** e **Inglese (Stati Uniti)**.

Per un punto di misura contrassegnato con **Produzione dietro il contatore** (si veda [Punti di
misura](04-metering-points.md#produzione-dietro-il-contatore)), il grado di autosufficienza del
partecipante proviene dal suo impianto se i dati sono sufficienti. Nel CSV questa fonte è indicata
con `own_system`. Altrimenti nella tabella compare **—** e nel CSV la percentuale rimane vuota. I
kWh di consumo e produzione restano invariati. Per questi contatori gli indicatori del RCP
comprendono solo la produzione in eccesso immessa nella comunità. Le percentuali descrivono
l’energia scambiata al punto di allacciamento ed escludono l’energia consumata direttamente dietro
il contatore.

### Conteggi annuali e panoramiche fiscali

Sotto il rapporto trova la sezione **Documenti annuali**.

- **Panoramica fiscale** — scarichi il PDF aggiornato per l’anno scelto. Anche in assenza di
  una tariffa, il PDF riporta le vendite e gli acquisti locali e le immissioni in rete in kWh,
  con un importo di CHF 0.00. Queste quantità da sole non danno luogo alla consegna in
  **I miei documenti**. Per consegnare una copia corretta, emetta nuovamente la panoramica.
- **Elettricità fatturata** — scarichi la
  [cartella di lavoro Excel](#esportazione-dellelettricità-fatturata-in-excel) per un anno o un
  periodo personalizzato.
- **Conteggio annuale** — prepari un archivio ZIP con i conteggi annuali di tutti i partecipanti al
  RCP selezionato. Lo scarichi appena è pronto. Se ricarica la pagina, selezioni lo stesso anno per
  riprendere il controllo dello stato dello ZIP. I link scadono dopo 24 ore. In caso di esportazione
  parziale, il file `omitted.txt` elenca i conteggi che non è stato possibile generare.

Le fatture a cavallo di più anni e le relative note di credito sono escluse
dai totali delle fatture di ogni anno. Le letture restano nel rispettivo anno
civile. Per verificare una fattura, scarichi **Elettricità fatturata** per
un periodo personalizzato che copra l’intera fattura. I nuovi PDF standard
elencano i periodi esclusi. Le copie precedenti e i modelli personalizzati
possono omettere questo avviso.

In **Conteggio annuale** (`/me/statement`) trova le ultime versioni del conteggio annuale e
della panoramica fiscale emessi a suo nome per l’anno scelto. Le versioni precedenti rimangono
in **I miei documenti** con la dicitura **Sostituito**.

Il **conteggio annuale consegnato al partecipante** comprende solo le fatture già inviate e
non annullate, anche se ancora da pagare. Il rapporto annuale, i conteggi nell’archivio ZIP e la
**panoramica fiscale** includono anche le fatture approvate ma non ancora inviate. Gli importi
possono quindi differire. La panoramica fiscale indica il ricavo netto dei produttori dall’energia
locale e la remunerazione per l’immissione in rete. Verifichi il trattamento fiscale degli
importi con l’autorità fiscale competente.

I prezzi negativi per l’immissione in rete riducono i ricavi mensili e annuali. Se un supplemento
si applica a 100 dei 150 kWh immessi in rete, le due righe tariffarie riportano 150 e 100 kWh.
Il totale rimane di 150 kWh. Il prezzo medio di ogni riga si basa sugli importi arrotondati in fattura.

La panoramica riprende le quantità immesse in rete registrate nelle fatture. Nelle prime fatture
queste quantità possono includere anche le vendite locali. Se il totale manca al momento
dell’importazione, vale zero anche se le righe tariffarie riportano delle quantità.

Per le nuove fatture la panoramica fiscale distingue le vendite dagli acquisti locali anche quando
il prezzo è nullo o negativo. Se il prezzo è negativo, il produttore paga l’acquirente.

![Documenti annuali del partecipante con anteprima del conteggio](../screenshots/23b-participant-annual-statement.png)

## Risoluzione dei problemi

### Nessun partecipante nella panoramica del periodo

**Cause:**
- Nel periodo selezionato non c’erano partecipanti attivi e non risultano fatture per quelle date
  esatte.
- È selezionato un altro RCP.

**Correzione:**
1. Controlli il nome della comunità sopra il titolo della pagina. Faccia clic sul nome per
   scegliere un’altra comunità.
2. Verifichi che la partecipazione comprenda almeno un giorno del periodo. Consulti [Gestione dei
   partecipanti](03-participant-management.md).

### Totali delle fatture inattesi

1. Controlli che i [prezzi delle tariffe](07-tariff-configuration.md) siano corretti per il periodo.
2. Verifichi che i [dati di misura](06-metering-analysis.md) siano completi. Se mancano letture,
   l’energia viene sottostimata.
3. Consulti la [spiegazione del calcolo](08-billing-allocation-explained.md) per capire come viene
   ripartito il consumo tra energia locale e di rete.
4. Se necessario, corregga i dati e rigeneri la fattura finché è ancora in bozza.

### Il partecipante non ha ricevuto l’e-mail

Controlli la [cronologia delle e-mail](#cronologia-delle-e-mail), poi segua le [istruzioni per gli
invii non riusciti](10-email-configuration.md#invio-non-riuscito-o-e-mail-non-ricevuta).

## Buone pratiche

- **Controlli che i dati di misura siano completi** prima di generare le fatture. Il filtro
  **Problemi** elenca i partecipanti con dati incompleti. Per ciascuno indica i contatori
  interessati e il numero di giorni mancanti.
- **Verifichi le fatture prima di approvarle**. Apra il dettaglio e controlli le posizioni e i
  totali nel documento visualizzato.
- **Generi il PDF prima di inviare la fattura**. Questo passaggio è facoltativo, ma le consente di
  verificare il documento prima dell’invio per e-mail.
- **Approvi solo le fatture definitive**. Corregga i dati e le tariffe finché la fattura è in
  bozza. Dopo l’approvazione non potrà più rigenerarla.

## Passi successivi

- [Configurazione della posta elettronica](10-email-configuration.md)
- [Calcolo e ripartizione dei costi](08-billing-allocation-explained.md)
- [Configurazione delle tariffe](07-tariff-configuration.md)

Anche la correzione delle indicazioni temporali nei vecchi file CSV può comportare una verifica
delle fatture. Se una lettura passa da un giorno all’altro secondo l’ora svizzera, la segnalazione
può riguardare entrambi i periodi. I dettagli distinguono queste correzioni da una consegna SDAT o
dall’eliminazione di un’importazione.

L’avviso mostra inizialmente le 20 correzioni più recenti. Se ce ne sono di più in sospeso, nel
dettaglio della fattura scelga **Mostra tutte le … correzioni** per consultare l’elenco completo e
**Mostra le ultime 20** per ridurlo. La panoramica del periodo indica sempre il numero totale di
correzioni, ma riporta solo le ultime 20 per fattura.
