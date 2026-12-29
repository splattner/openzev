# Punti di misura

## Che cos’è un punto di misura?

Un **punto di misura** identifica il luogo in cui si misura un flusso di energia, indipendentemente
dal contatore fisico che fornisce le letture.

- Viene assegnato a un partecipante per un determinato [periodo di
  validità](#periodi-di-validità-delle-assegnazioni). L’assegnazione non implica la proprietà del
  contatore.
- Misura il consumo o la produzione di energia.
- Registra le letture a intervalli regolari, in genere ogni 15 minuti.
- Fornisce i dati per il calcolo delle fatture.

![Pagina dei punti di misura](../screenshots/04-metering-points.png)

Un partecipante può avere più punti di misura, ad esempio per l’impianto fotovoltaico sul tetto e
per il consumo domestico.

Ogni punto di misura appartiene a un [edificio](#edifici). Il campo della posizione indica quale
unità dell’edificio viene misurata. La pagina raggruppa i punti per edificio. Se ce n’è più di uno,
la barra degli strumenti propone il filtro **Edificio**.

Le schede sopra l’elenco indicano il numero di punti di misura per vista. Scelga **Tutti**,
**Attivi**, **Inattivi**, **Da verificare** o **Non assegnati** (nessun partecipante alla data
odierna). Per tornare all’elenco completo selezioni di nuovo la scheda attiva. Il conteggio in oro
di **Da verificare** include anche gli avvisi. La scheda comprende i punti attivi senza letture, con
lacune confermate o con letture ma senza assegnazione attuale. La semplice indisponibilità dei dati
sulla qualità o sull’assegnazione non conta come problema confermato. Gli avvisi sul caricamento e
sui nuovi tentativi segnalano eventuali risultati incompleti.

La vista riguarda l’inventario attivo. Per sapere se può fatturare, consulti la panoramica della
fatturazione. I problemi dei dati appaiono in rosso o ambra in **Qualità dei dati**. Selezioni lo
stato sottolineato per esaminarli. In **Assegnazione** sono segnalate le assegnazioni mancanti.
Queste indicazioni corrispondono ai punti conteggiati in **Da verificare**. Gli ID restano testo
semplice.

Le schede vuote sono nascoste. Può cercare per ID principale o secondario del contatore, posizione,
edificio o partecipante. Combini le parole in qualsiasi ordine, anche senza accenti, ad esempio il
nome di un edificio e parte dell’ID. Se la comunità usa contatori di più tipi, una seconda fila di
schede permette di filtrare per tipo.

Se i filtri nascondono tutti i risultati, scelga **Mostra i punti di misura corrispondenti** per
rimuovere i filtri mantenendo la ricerca. Con **Reimposta filtri** azzera anche la ricerca. In
entrambi i casi l’ordinamento resta invariato.

Nel menu **Ordina** scelga **ID contatore** (impostazione predefinita), **Assegnazione**,
**Posizione** o **Ultima lettura**. In quest’ultimo caso compaiono prima i contatori che non hanno
mai trasmesso dati, poi quelli con le letture meno recenti. Può invertire ciascun ordinamento.

Anche sul telefono può selezionare le intestazioni **Punto di misura**, **Assegnazione** o **Ultima
lettura**. Al primo clic compare una freccia e le righe vengono ordinate in senso crescente. Un
secondo clic inverte l’ordine. L’ordinamento si applica all’interno di ciascun edificio. Se c’è un
solo contatore, le intestazioni sono semplici diciture. L’URL conserva i filtri e l’ordinamento,
così un segnalibro o un link condiviso apre la stessa vista.

Se un aggiornamento non riesce, l’ultimo elenco caricato e qualsiasi modulo aperto rimangono
disponibili. Usi **Riprova** nell’avviso per aggiornare l’elenco.

Per i punti di misura inattivi la riga e l’indicazione **Inattivo** sono grigie. Le azioni restano
disponibili.

![Punto di misura inattivo](../screenshots/04c-metering-point-inactive.png)

## Azioni su più contatori

I gestori e gli amministratori possono aggiornare i contatori ed esportare l’inventario della
comunità selezionata. In una comunità disattivata solo gli amministratori possono farlo.

1. Filtri l’elenco, apra il menu **…** accanto a **Nuovo punto di misura** e scelga **Seleziona**.
   Spunti la casella accanto all’ID del contatore o faccia clic sulla riga. **Seleziona tutti i
   punti visibili** comprende tutti gli edifici. Un trattino indica che è selezionata solo una
   parte dei contatori visibili. Se nasconde una riga, il contatore viene escluso dalla selezione.
   Con **Annulla** o Esc azzera la selezione e nasconde le caselle.
2. Scelga **Attiva** o **Disattiva**, verifichi il numero di contatori e confermi. openZEV ignora
   i contatori già nello stato richiesto.
3. Se un aggiornamento non riesce, il motivo compare accanto all’ID del contatore. Le altre
   modifiche riuscite restano salvate. I contatori da aggiornare restano selezionati se ancora
   visibili, così può riprovare.

I contatori inattivi non compaiono più nei dati in tempo reale e nelle previsioni di produzione.
Assegnazioni e fatturazione restano invariate. Per interrompere la fatturazione, [termini
l’assegnazione](#messa-fuori-servizio-di-un-contatore).

Con **Esporta CSV** nello stesso menu **…** scarica i dati di tutti i contatori visibili
nell’ordine dell’elenco, indipendentemente dalla selezione. Il file contiene ID, tipo, stato,
posizione, titolare attuale, date di assegnazione e modalità di ripartizione. Se il caricamento
dei dati non riesce, scelga **Riprova**.

Se Excel mostra tutto in una sola colonna, importi il file con **Dati → Da testo/CSV**. Scelga la
codifica UTF-8, la virgola come separatore e il formato testo per i campi di testo. **Se salva e
riapre il CSV, può perdere la protezione contro l’esecuzione di formule nel foglio elettronico.**

## Tipi di punti di misura

openZEV supporta tre tipi di punti di misura:

| Tipo | Energia misurata | Esempio |
| --- | --- | --- |
| **Consumo** | Elettricità prelevata dalla rete o fornita dalla comunità | Economia domestica, ufficio |
| **Produzione** | Elettricità immessa in rete o fornita alla comunità | Impianto fotovoltaico |
| **Bidirezionale** | Consumo e produzione rilevati dallo stesso contatore | Economia domestica con impianto fotovoltaico proprio |

## Edifici

Un **edificio** identifica l’ubicazione dei punti di misura. Ha un nome, un indirizzo e, se
disponibile, un identificatore federale degli edifici (**EGID**). L’indirizzo di fatturazione del
partecipante può essere diverso da quello dell’edificio in cui si trovano i contatori. openZEV
registra entrambi. Può gestire gli edifici in questa pagina.

- Un nuovo RCP comprende inizialmente un edificio. Se il numero postale d’avviamento (NPA)
  dell’emittente coincide con quello dell’allacciamento alla rete, openZEV riprende il suo
  indirizzo. Con un solo edificio non occorre selezionarlo nel modulo del contatore.
- Per creare un edificio scelga **Aggiungi edificio** accanto a **Nuovo punto di misura**. Può
  copiare l’indirizzo di un partecipante o di un altro contatto. I proprietari associati
  all’edificio in [Persone e accesso](02-zev-setup.md#scheda-persone-e-accesso) figurano
  nell’intestazione.
- I punti di misura sono **raggruppati per edificio**. Gli edifici sono ordinati per nome e
  ciascuno ha una scheda, anche se la comunità ne ha uno solo. L’intestazione indica l’indirizzo,
  l’EGID, i proprietari e il numero di punti di misura. Accanto alla matita **Modifica edificio**
  trova **Aggiungi punto di misura**, che preseleziona l’edificio. Se non ci sono ancora punti di
  misura, compare **Ancora nessun punto di misura in questo edificio.** La ricerca e gli altri
  filtri si applicano all’interno dei gruppi.
  Con il filtro **Edificio** può visualizzare un solo gruppo.
- Per eliminare un edificio, sposti o elimini prima tutti i suoi contatori. Solo allora compare
  il cestino **Elimina edificio** nell’intestazione. I proprietari restano registrati, senza
  collegamento all’edificio eliminato.

> **Verifichi gli edifici delle comunità già esistenti.** Con l’introduzione degli edifici, openZEV
> ne ha creati automaticamente uno o più per ogni comunità. Per un RCP ha riunito tutti i punti di
> misura in un edificio. Per un RCPv ha creato un edificio per ogni indirizzo distinto dei
> partecipanti e vi ha attribuito i rispettivi punti di misura. I contatori senza un titolare
> identificabile sono stati attribuiti all’edificio dell’emittente. Gli indirizzi di fatturazione
> possono differire dall’ubicazione dei contatori, ad esempio per un appartamento vuoto o una
> casa di vacanza. Controlli i raggruppamenti, sposti i punti di misura se necessario e infine
> elimini gli edifici rimasti vuoti.

## Creazione di un punto di misura

I **gestori** possono creare punti di misura per la comunità selezionata nella pagina **Punti di
misura**. Se la comunità è disattivata, i gestori possono solo consultare i dati. Gli
amministratori possono ancora modificarli. Se l’elenco delle comunità non si carica, scelga
**Riprova** prima di intervenire sui contatori.

1. Scelga **Nuovo punto di misura** oppure, se la pagina non contiene ancora né gruppi di edifici
   né punti di misura, **Crea punto di misura**.
2. Compili i campi del modulo.
   - **ID contatore** — identificatore univoco obbligatorio per attribuire le letture importate al
     punto di misura. Usi l’ID fornito dalla fonte dei dati.
   - **ID secondario del contatore** — eventuale secondo ID dello stesso contatore fisico. Ad
     esempio, in SDAT-CH il consumo e l’immissione di uno stesso contatore possono avere ID
     diversi. Nei file SDAT-CH possono figurare entrambi gli ID. Nei file CSV ed Excel usi l’ID
     principale. Lasci vuoto il campo se esiste un solo ID o per eliminare quello secondario.
   - **Tipo di contatore** — **Consumo**, **Produzione** o **Bidirezionale**.
   - **Attivo** — stato nell’inventario. La casella è selezionata per impostazione predefinita.
   - **Edificio** — se la comunità comprende un solo [edificio](#edifici), l’assegnazione è
     automatica. Altrimenti selezioni l’edificio.
   - **Unità nell’edificio** — facoltativa, ad esempio «Appartamento 3», «Parti comuni» o
     «Impianto fotovoltaico sul tetto».
   - **Produzione dietro il contatore** — solo per i tipi **Bidirezionale** e **Produzione**. Si veda
     [Produzione dietro il contatore](#produzione-dietro-il-contatore).
3. Scelga **Crea punto di misura**.
4. Per includere il contatore nella fatturazione, scelga **Assegna partecipante** sulla riga del
   contatore e indichi il periodo di validità dell’assegnazione come descritto più avanti.

Gli ID principali e secondari devono essere univoci fra tutte le comunità dell’istanza. openZEV
rifiuta i duplicati sia alla creazione o modifica di un contatore sia nella procedura guidata di
configurazione della comunità. Se un’importazione SDAT segnala un ID ambiguo nei dati
preesistenti, chieda a un amministratore di risolvere il conflitto prima di ripetere
l’importazione.

> **Suggerimento:** Per interrompere la fatturazione di un contatore, [concluda
> l’assegnazione](#messa-fuori-servizio-di-un-contatore). La disattivazione del contatore lascia
> invariata la fatturazione.

## Produzione dietro il contatore

In un RCPv l’impianto fotovoltaico di un produttore si trova di solito **dietro il contatore**
bidirezionale del suo allacciamento alla rete. Questo contatore registra solo l’energia che
attraversa il punto di allacciamento, ossia l’**eccedenza immessa in rete** dopo aver coperto il
fabbisogno dell’economia domestica e il **prelievo dalla rete** quando la produzione non basta.
Si parla di **misurazione dell’eccedenza** (*Überschussmessung*). Per la **misurazione della
produzione lorda** occorre invece un contatore di produzione separato che registri tutta l’energia
prodotta dall’impianto fotovoltaico.

Il contatore dell’allacciamento non registra l’elettricità solare consumata direttamente sul posto.
Nelle statistiche di openZEV quest’energia non figura quindi né come produzione né come autoconsumo.
La fatturazione rimane corretta, perché in un RCPv si può condividere solo l’energia che attraversa
il punto di allacciamento. Il grado di autosufficienza del produttore può invece risultare
troppo basso. Al numeratore figura infatti l’energia locale che riceve dal RCP, mentre manca quasi
tutto il suo autoconsumo solare.

In questo caso selezioni **Produzione dietro il contatore (misurazione dell’eccedenza)** per il
punto di misura di tipo **Bidirezionale** o **Produzione**. La casella non compare per il tipo
**Consumo**. L’impostazione ha i seguenti effetti.

- Se nel periodo scelto almeno una lettura del contatore è attribuita al partecipante con
  ripartizione **Personale**, al posto del grado di autosufficienza compare **—** con una breve
  spiegazione. Il solo fatto di essere titolare di un contatore con ripartizione **Comunitaria**
  non basta. Questo vale nel **Bilancio energetico**, nella panoramica personale, nel **Rapporto
  annuale** e nel PDF del **conteggio annuale**, salvo che il partecipante colleghi il proprio
  sistema (si veda sotto).
- I totali in kWh e gli indicatori del RCP **restano invariati**. L’energia misurata serve per
  la fatturazione. Se nel RCP è presente almeno un contatore così contrassegnato, accanto ai
  dati della comunità compare una nota esplicativa.
- Negli elenchi e nelle tabelle dei punti di misura compare **Misurazione dell’eccedenza** accanto
  all’ID del contatore.

Per un contatore separato che misura la produzione lorda lasci la casella deselezionata.

Per visualizzare il proprio grado di autosufficienza effettivo, il partecipante può collegare il
sistema dietro il contatore (Solar Manager oppure dati propri tramite push o file). I dati sono
mostrati come li trasmette il sistema del partecipante e servono solo per le statistiche, mai per
la fatturazione. Si veda [Dati energetici personali](20-energy-data.md). I collegamenti non
figurano nell’elenco dei punti di misura. Come gestore può consultarli nella scheda **Dati
energetici** delle impostazioni e, se necessario, disattivare una fonte, eliminarne i dati o
rimuoverla. Non può visualizzare né inserire la chiave del partecipante.

## Periodi di validità delle assegnazioni

I campi `valid_from` e `valid_to` riguardano l’**assegnazione del punto di misura a un
partecipante**. Non fanno parte dei dati del punto di misura.

- **Valido dal** — primo giorno dell’assegnazione, ad esempio 2026-01-01.
- **Valido al** — ultimo giorno dell’assegnazione. Per un’assegnazione a tempo indeterminato lasci
  vuoto il campo.

![Finestra di assegnazione di un punto di misura a un partecipante](../screenshots/04b-metering-points-assign.png)

In caso di cambio di partecipante, scelga **Modifica assegnazione** nell’avviso. Salvi la data
di fine dell’assegnazione esistente prima di assegnare il punto di misura al nuovo partecipante.

Le date determinano a chi è assegnato il contatore in un dato giorno e se è possibile attribuire
le letture importate a quel partecipante. Per la fatturazione contano solo i giorni del periodo in
cui l’assegnazione è valida.

Se cambia account, comunità o autorizzazioni di scrittura, i moduli dei punti di misura e delle
assegnazioni si chiudono senza salvare le modifiche in corso. Se un aggiornamento della stessa
comunità non riesce, il modulo resta aperto. La disattivazione della comunità chiude le finestre
di dialogo dei gestori. Il passaggio a un’altra comunità non annulla un salvataggio già avviato.
Ne verifichi l’esito nella comunità di origine.

### Esempi di validità

**Esempio 1. Nuovo impianto solare a metà anno**

Il contatore è installato il 2026-06-15. Crei un’assegnazione con **Valido dal** = 2026-06-15 e
lasci vuoto **Valido al**. La fatturazione include la produzione solare a partire dal 15 giugno.

**Esempio 2. Cambio di identificatore nella fonte dei dati**

La fonte trasmette il vecchio identificatore per l’ultima volta il 2026-12-31 e quello nuovo per
la prima volta il 2027-01-01. Crei un punto di misura per il nuovo identificatore e imposti le
date come segue.

- Assegnazione precedente — **Valido al** = 2026-12-31.
- Nuova assegnazione — **Valido dal** = 2027-01-01.

In questo modo la fatturazione prosegue senza lacune né sovrapposizioni.

Se sostituisce solo il contatore fisico e la fonte continua a usare lo stesso identificatore, non
occorre creare un nuovo punto di misura né una nuova assegnazione.

## Punti di misura comuni (parti comuni)

Un contatore delle parti comuni misura l’elettricità utilizzata dall’intera comunità
(*Allgemeinstrom*), ad esempio per illuminare le scale o alimentare l’ascensore, la lavanderia o
la pompa di calore. Anche l’allacciamento comune alla rete può avere un contatore condiviso.
L’impostazione **Ripartizione** di ciascuna assegnazione determina chi sostiene i costi.

| Ripartizione | Chi paga |
| --- | --- |
| **Personale** (predefinita) | Solo il partecipante a cui è assegnato il contatore. Prima dell’introduzione di questa opzione era la regola per tutti i contatori. |
| **Comunitaria** | Tutti i partecipanti al RCP, ciascuno in proporzione al proprio [peso di ripartizione](03-participant-management.md#peso-di-ripartizione). |

> **Il partecipante assegnato non cambia.** Anche un contatore comune ha un titolare, di solito
> l’amministrazione (*Verwaltung*) o il custode. Rimane responsabile del contatore nell’interfaccia,
> nei controlli della qualità dei dati e nel registro di audit. L’opzione **Comunitaria** modifica solo **a chi
> vengono fatturati i consumi**. Il titolare paga la sua quota ponderata come tutti gli altri.

Nell’elenco dei punti di misura, la dicitura **Comunitario** contrassegna le assegnazioni con
ripartizione comunitaria. Ne trova un esempio nella [schermata a inizio
capitolo](#che-cosè-un-punto-di-misura).

### Passaggio alla ripartizione comunitaria

1. Apra **Punti di misura**.
2. Sulla riga del contatore scelga **⋯ → Modifica assegnazione**.
3. In **Ripartizione** selezioni **Comunitaria**.
4. Scelga **Salva assegnazione**.

Per applicare la modifica, rigeneri le **bozze** delle fatture dei periodi interessati. Le fatture
già inviate sono protette e restano invariate. Si veda [Gestione delle
fatture](09-invoice-management.md).

### Cambio di modalità durante il periodo

Per stabilire la ripartizione fa stato **la data di ogni lettura**. Se la ripartizione è personale
in gennaio e comunitaria da febbraio, i consumi di gennaio sono
interamente a carico del titolare. Da febbraio sono ripartiti fra tutti i partecipanti. Ogni
lettura viene fatturata una sola volta.

### Che cosa viene ripartito

Per un contatore con ripartizione comunitaria si applicano gli stessi pesi a tutte
le voci seguenti.

- Energia consumata, sia locale (ad esempio solare) sia di rete, compresi eventuali tributi e
  tariffe percentuali.
- Energia prodotta, se il contatore è bidirezionale o di produzione. Gli accrediti sono ripartiti
  come gli addebiti.
- Canoni per punto di misura (si veda [Configurazione delle tariffe](07-tariff-configuration.md)).

In fattura la dicitura **Quota comunitaria** (*Gemeinschaftsanteil*, *Community share* o *Part
communautaire* nelle altre lingue) distingue queste voci dal consumo personale del partecipante.

### Verifica del diritto giorno per giorno

Ogni partecipante condivide solo le letture dei giorni in cui ha fatto parte della comunità. Chi
aderisce a periodo già iniziato non paga per i consumi comuni misurati prima dell’adesione. Chi
lascia la comunità partecipa alla ripartizione fino al giorno di uscita incluso.

Un triangolo segnala avvisi sulla qualità dei dati come **Nessuna lettura** e **Lacune nei dati**.
I gestori, gli amministratori e gli utenti con accesso in lettura possono selezionare il messaggio
sottolineato per aprire **Qualità dei dati**. I partecipanti vedono il messaggio senza link.

> **Nota:** **Attivo** indica lo stato nell’inventario. Disattivare un punto di misura comune o
> personale non interrompe la fatturazione dell’energia o dei canoni per punto. Fanno stato le date
> dell’assegnazione. Le letture storiche restano disponibili.

## Informazioni nella riga di un punto di misura

Ogni riga mostra l’ID del contatore, il tipo, la posizione e qualsiasi ID secondario. La legenda
sotto l’elenco spiega le icone del tipo e il triangolo **Da verificare**. È possibile copiare l’ID e
i nomi dei partecipanti dalla riga.

**Ultima lettura** e **Prima lettura** indicano data e ora. Se mancano le letture compare un
trattino. **Qualità dei dati** mostra lo stato degli ultimi 30 giorni completi (**In ordine**,
**Lacune nei dati**, **Dati a rischio**, **Nessuna lettura** o **Non disponibile**) e il numero
totale di letture del contatore. Gli amministratori, i gestori e gli utenti con accesso in lettura
possono selezionare lo stato per verificare la qualità dei dati. Scelga **Grafico** per vedere
l’andamento delle letture.

**Assegnazione** e **Validità** indicano il titolare attuale e quello successivo. La dicitura
**Comunitario** segnala la ripartizione fra tutti i partecipanti. I partecipanti vedono le proprie
letture senza le colonne relative alle assegnazioni.

Se c’è una sola assegnazione precedente, il titolare e le date figurano sulla riga. Se ce ne sono
più di una, scelga **Cronologia** per consultarle a partire dalla più recente. Può cercare per
nome o per anno. Ad esempio, `2024` trova tutte le assegnazioni valide anche solo per una parte
del 2024. Sugli schermi stretti la cronologia sostituisce l’elenco. Per tornare al contatore
scelga **Chiudi** o torni indietro nel browser.

I gestori e gli amministratori possono aggiungere un’assegnazione con **⋯ → Assegna partecipante**
o modificare quella in corso con **⋯ → Modifica assegnazione**. L’assegnazione precedente visibile
sulla riga ha un proprio menu **⋯**. Per le assegnazioni future e le voci in **Cronologia** sono
disponibili le icone della matita e del cestino. Con **Rimuovi assegnazione** deve confermare il
partecipante, il contatore e le date prima dell’eliminazione. Se un inquilino lascia l’alloggio,
indichi la data di fine per conservare la cronologia.

## Manutenzione dei contatori

### Aggiornamento di un punto di misura

1. Apra **Punti di misura**.
2. Scelga **⋯ Altro → Modifica**.
3. Aggiorni i dati che sono cambiati, ad esempio l’ID principale o secondario, il tipo, lo stato,
   la posizione o l’impostazione [Produzione dietro il
   contatore](#produzione-dietro-il-contatore).
4. Scelga **Salva modifiche**.

Se l’ID secondario coincide con l’ID principale o secondario di un altro contatore, il campo
indica il valore in conflitto e openZEV non salva le modifiche. Per rimuovere l’ID secondario
svuoti il campo. Se presente, l’ID secondario compare sulla riga del contatore e può essere usato
per la ricerca come l’ID principale.

> **Attenzione:** Se cambia l’ID, cambia anche l’abbinamento delle letture importate al punto di
> misura. Se la fonte inizia a trasmettere un altro identificativo, crei un nuovo punto e adegui i
> periodi di assegnazione. Se cambia solo l’apparecchio e l’identificativo resta invariato, non
> occorre un nuovo punto.

Se un punto di misura ha letture fatturabili o valori trattenuti, non può eliminarlo, trasferirlo
in un’altra comunità o cambiarne il tipo. Finché esistono letture, valori trattenuti o fonti
di dati energetici collegate, la voce **Elimina** del menu **⋯** è disattivata e il sistema ne
indica il motivo. Questa misura tutela lo storico della fatturazione.

Se intende davvero eliminare i dati, usi prima la procedura di eliminazione delle importazioni con
i relativi controlli oppure chieda a un amministratore di usare **Elimina dati**. Quando si
eliminano letture, openZEV segnala le fatture interessate per la verifica. Per mettere fuori
servizio un contatore conservandone la cronologia, termini l’assegnazione e disattivi il contatore
come descritto di seguito.

L’assegnazione passata a un [partecipante
archiviato](03-participant-management.md#rimozione-dei-dati-di-contatto-dopo-luscita) resta
associata al contatore per documentare la fatturazione. Non può modificare o rimuovere
l’assegnazione né eliminare il contatore, anche se non ci sono letture.

### Messa fuori servizio di un contatore

Per concludere la fatturazione relativa al contatore, indichi la fine dell’assegnazione.

1. Sulla riga del contatore scelga **⋯ → Modifica assegnazione**.
2. Nel campo **Valido al** inserisca l’ultimo giorno da fatturare.
3. Scelga **Salva assegnazione**.

Se il contatore è stato rimosso fisicamente, apra **⋯ Altro → Modifica**, deselezioni **Attivo** e
scelga **Salva modifiche**. La disattivazione esclude il contatore dalla vista **Da verificare**.
Per interrompere la fatturazione dell’energia e dei canoni per punto di misura occorre comunque
indicare la data di fine dell’assegnazione. I dati storici rimangono disponibili.

## Punti di misura e fatturazione

Quando genera una fattura, openZEV esegue questi passaggi.

1. Determina quali punti di misura sono assegnati a ciascun partecipante in base alla data.
2. Carica le letture dei singoli punti per il periodo di fatturazione.
3. Distingue l’energia locale da quella di rete (si veda [Ripartizione dell’energia e
   fatturazione](08-billing-allocation-explained.md)).
4. Genera le voci della fattura in base al tipo di punto di misura.

**Se mancano letture, openZEV non stima i consumi.** Per gli intervalli mancanti contabilizza zero
kWh. Nella **Panoramica** il controllo preliminare del periodo segnala le lacune prima della
generazione delle fatture. Importi prima i dati mancanti. Si veda [Qualità dei
dati](06-metering-analysis.md).

## Passi successivi

- [Importazione dei dati di misura](05-metering-import.md)
- [Analisi dei dati di misura](06-metering-analysis.md)
- [Configurazione delle tariffe](07-tariff-configuration.md)
- [Ripartizione dell’energia e fatturazione](08-billing-allocation-explained.md)
