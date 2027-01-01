# Importazione dei dati di misura

## Panoramica delle importazioni

- **CSV o Excel** — carichi il file, verifichi l’abbinamento delle colonne e controlli l’anteprima.
  openZEV salva le letture solo dopo la sua conferma.
- **SDAT-CH tramite Nuova importazione** — openZEV importa subito il file XML ebIX. Se alcuni
  dati vengono ignorati o si verifica un errore, si apre automaticamente il protocollo d’importazione.

![Pagina delle importazioni](../screenshots/09-imports.png)

Nella cronologia trova un protocollo per ogni importazione. Se cambia comunità o perde i diritti di
scrittura, la procedura guidata riparte dall’inizio e le finestre di conferma dell’eliminazione e
della sovrascrittura si chiudono. Un’importazione o un’eliminazione in corso può concludersi nella
comunità di origine senza incidere sulle finestre aperte nella nuova comunità.

Un RCP disattivato è di sola lettura per i suoi gestori: l’anteprima CSV rimane disponibile, ma le
importazioni CSV/Excel e SDAT-CH vengono rifiutate fino a quando un amministratore non riattiva il
RCP. Gli amministratori possono ancora importare in un RCP disattivato.

## Importazione da CSV o Excel

### File di esempio

Dalla procedura guidata può scaricare due file di esempio che corrispondono ai dati della demo
(`CH-DEMO-CONS-0001`, `CH-DEMO-CONS-0002`, `CH-DEMO-PROD-0001`).

- `standard-readings.csv` — una lettura ogni 15 minuti, una per riga
  (`meter_id,timestamp,energy_kwh,direction`).
- `daily-15min-profile.csv` — un giorno per riga con 96 valori al quarto d’ora. Dopo aver scelto il
  file, imposti **Prima colonna dell’intervallo** su `00:00`.

Il vecchio formato `.xls` non è accettato. Salvi prima il file in formato `.xlsx` o CSV. La
dimensione massima è di 50 MB.

### Verifica delle unità

- Scelga **kWh per intervallo** se il file riporta l’energia prelevata o immessa in ciascun
  intervallo. Un valore di 4 kWh resta 4 kWh. I totali giornalieri devono essere in kWh.
- Scelga **kW (media dell’intervallo)** solo se il fornitore dei dati conferma che si tratta di
  valori medi. Selezioni l’intervallo effettivo. Una media di 4 kW, ad esempio, corrisponde a
  1 kWh in 15 minuti o a 2 kWh in 30 minuti. Le lacune non aggiungono energia.
- Se il file contiene potenze istantanee o letture cumulative del contatore, chieda
  un’esportazione dei valori per intervallo. La sola indicazione kW non dimostra che si tratti di
  una media.
- Importi separatamente le diverse colonne di valori e i diversi intervalli. Ogni blocco
  giornaliero deve usare una sola unità. In una serie con segno, i valori positivi e negativi
  hanno la stessa unità.
- Mantenga le unità nell’esportazione. openZEV controlla le colonne delle unità con intestazione e,
  nei file senza intestazioni, i simboli isolati come `KWH` accanto a un codice OBIS. Indicazioni
  mancanti o contraddittorie in una colonna delle unità bloccano il file. Verifichi la colonna dei
  valori rilevata. Nelle esportazioni in tedesco `KW` può indicare la settimana del calendario.
  Un’intestazione come `kWh/15min` richiede l’intervallo corrispondente.
- Usi profili di carico come `1.29.0` e `2.29.0`. La potenza massima, la potenza istantanea e i
  codici dei registri come `1.6.0`, `1.7.0` e `1.8.0` non possono essere importati come letture per
  intervallo.

### Formato del file

Prepari un file CSV o Excel. In **Formato righe** scelga uno dei due formati seguenti.

**Standard — una lettura per riga**

Per i valori in kWh per intervallo può lasciare **Intervallo** su **Automatico** in **Opzioni**.
Durante l’anteprima openZEV esamina l’intero file, per contatore e direzione. Per un contatore
bidirezionale i valori con segno positivo o negativo costituiscono un’unica serie. Le righe possono
essere in ordine sparso, tranne quelle dell’ora che si ripete in autunno.

- Se una serie presenta lacune o contiene una sola marca temporale, verifichi i dati di origine e
  selezioni **15 minuti**, **30 minuti** o **1 ora**. Le letture mancanti non vengono ricostruite.
  Per ogni serie con almeno due marche temporali, l’intervallo scelto deve coincidere con la
  distanza minima tra due letture. Le lacune più lunghe devono essere multipli interi di tale
  intervallo.
- Importi separatamente le serie con intervalli diversi. Per i totali giornalieri scelga **Profilo
  giornaliero**, un valore al giorno e **1 giorno**.
- Alcuni portali dei gestori di rete indicano per ogni valore la **fine** dell’intervallo. Un giorno
  va quindi dalle 00:15 alle 00:00 anziché dalle 00:00 alle 23:45. In **Opzioni**
  imposti **Le marche temporali indicano** su **Fine dell’intervallo**. Si veda
  [Gestione delle marche temporali](#gestione-delle-marche-temporali).

| Colonna | Obbligatoria | Formato | Esempio |
| --- | --- | --- | --- |
| `meter_id` | ✓ | ID del contatore in formato testo | `CH-DEMO-CONS-0001` |
| `timestamp` | ✓ | ISO 8601 o formato indicato in **Formato data/ora** | `2026-01-15 14:00:00` |
| `energy_kwh` o `Average [kW]` | ✓ | Una sola colonna di valori. L’intestazione deve corrispondere all’unità scelta. Il separatore decimale può essere `.` o `,`. | `1.2500` |
| `direction` | ✗ | `in`, `out` o codice OBIS. Se il campo è vuoto, la direzione viene dedotta dal tipo di contatore. | `in` |

**Profilo giornaliero — un giorno per riga, con un valore per ciascuno degli N intervalli**

| Colonna | Obbligatoria | Formato | Esempio |
| --- | --- | --- | --- |
| `meter_id` | ✓ | ID del contatore in formato testo | `CH-DEMO-CONS-0001` |
| `date` | ✓ | Data (si veda **Formato data/ora**) | `15.01.2026` |
| `direction` | ✗ | `in`, `out` o codice OBIS valido per l’intera riga | `1-1:1.29.0*255` |
| `00:00` … `23:45` | ✓ | N valori decimali, uno per intervallo (di norma 96 × 15 minuti) | `0.2500` |

Come intestazioni usi gli orari consecutivi di inizio o di fine degli intervalli oppure le fasce
orarie. Ad esempio, sia `00:00 Uhr` sia `00:00-00:15` possono indicare il primo quarto d’ora.
L’inizio e la fine di una fascia devono corrispondere all’intervallo. Se l’ultima colonna riporta un
totale, le dia un nome (ad esempio `Total` o `Summe`). Nei file senza intestazioni elimini la
colonna del totale. Eventuali valori numerici al di fuori degli intervalli selezionati causano un
errore sulla riga.

openZEV ignora le celle vuote. Se manca il valore di tutti gli intervalli di una giornata, rifiuta
la riga sia nell’anteprima sia nell’importazione con il messaggio `Row contains no interval
values.` Come delimitatore può usare un singolo carattere (ad esempio `,`, `;`, `|` o una
tabulazione). Per la tabulazione può anche digitare `\t`.

### Importazione passo per passo

1. **Apra Misure → Cronologia delle importazioni** (`/metering/imports`). Selezioni il RCP sopra
   il titolo. openZEV importa solo le letture dei suoi contatori e segnala gli altri come mancanti.
   Per l’anteprima e l’importazione CSV tramite API specifichi `zev_id` (senza questo parametro
   l’API restituisce 400).

2. **Carichi i file.**
   - Scelga **Nuova importazione** accanto ai filtri o nella cronologia vuota. Gli utenti con
     accesso in lettura possono consultare i protocolli, ma non avviare o eliminare importazioni.
   - Selezioni un file CSV o Excel oppure più file tenendo premuto Ctrl o Maiusc mentre fa clic.
     Ogni file ha una scheda con il pulsante **Rimuovi**.
   - Scelga **Avanti: Configurazione**.

   A tutti i file si applicano **le stesse impostazioni** per l’assegnazione delle colonne, il
   formato della data e la sovrascrittura. Selezioni quindi file con la stessa struttura. Ogni
   file avrà una propria voce nella cronologia e un proprio protocollo. Una nuova selezione
   sostituisce quella precedente.

3. **Verifichi le impostazioni rilevate.**
   - In base al primo file openZEV determina il delimitatore, la presenza di intestazioni, il
     formato delle righe (una lettura o un giorno per riga, con intervallo e numero di valori), le
     colonne per l’ID del contatore, la data, l’ora e la direzione e il formato della data. Una
     nota sopra le impostazioni riepiloga i dati rilevati.
   - Completi le impostazioni mancanti. Per i profili giornalieri, se **Intervallo** è vuoto,
     indichi l’intervallo usato nella fonte.
   - Corregga i valori errati. Le modifiche si conservano quando passa da un passo all’altro. Con
     **Rileva di nuovo** le annulla e fa rileggere il file.
   - Importi separatamente i file con intervalli diversi. Per ciascun file l’anteprima verifica se
     ci sono orari incoerenti nelle intestazioni o colonne di intervalli in eccesso.

   **Assegnazione delle colonne** (solo se il rilevamento non è corretto)

   - Indichi quali colonne del file corrispondono ai campi di openZEV.
     - **Colonna ID contatore** per l’identificatore.
     - **Colonna timestamp** o **Colonna data** per la marca temporale o la data.
     - **Colonna dei valori** o **Prima colonna dell’intervallo** per i valori.
     - **Colonna direzione** (facoltativa) per distinguere il prelievo dall’immissione.
   - Per ogni campo obbligatorio inserisca il nome o l’indice della colonna. Nell’anteprima i
     campi contenenti solo spazi risultano vuoti.
   - In **Formato data/ora** inserisca un modello Python `strptime` (ad esempio `%d.%m.%Y` o
     `%Y-%m-%dT%H:%M:%S%z`) oppure lasci vuoto il campo per il rilevamento automatico. Occorre una
     data completa con anno, mese e giorno. Il formato `%d.%m` non è ammesso. È ammesso l’anno con
     il numero progressivo del giorno (`%Y-%j`).
   - In **Marche temporali senza fuso orario in** scelga *Ora svizzera (CET/CEST)* (predefinita) o
     *UTC*. Si veda [Gestione delle marche temporali](#gestione-delle-marche-temporali).
   - Per i profili giornalieri imposti **Intervalli per riga** e **Intervallo** (**15 minuti**, **30
     minuti**, **1 ora** o **1 giorno**). Inserisca il totale giornaliero nella prima colonna degli
     intervalli e imposti **Intervalli per riga** su **1** oppure lasci vuote tutte le altre celle
     degli intervalli. Per il giorno del passaggio all’ora legale in Svizzera, se il file contiene
     23 valori orari senza orari nelle intestazioni, selezioni esplicitamente **1 ora**.
   - In **Unità dei dati di origine** scelga l’unità di ogni file dopo aver verificato
     l’esportazione. Se è uguale per tutti, la scelga per il primo file e faccia clic su **Applica
     questa unità a tutti i file**. Carichi l’anteprima per impostare eventuali eccezioni in **Unità
     per punto di misura e direzione**. Le eccezioni restano valide se cambia l’unità del file, ma
     vengono eliminate se cambia l’assegnazione delle colonne.

   **Formato data/ora** si applica solo alle celle di testo. Per le celle Excel di tipo data e
   ora, openZEV legge direttamente il valore nel fuso orario selezionato.

4. **Controlli l’anteprima** (obbligatoria per i file CSV ed Excel).
   - Scelga **Carica anteprima**. Se cambia le impostazioni, compresa la sovrascrittura, o se
     seleziona nuovi file, ricarichi l’anteprima prima di importare. Se rimuove un file, le
     anteprime degli altri restano valide. Ogni file ha una sezione distinta. Un errore in un solo
     file blocca l’intera importazione. Ogni contatore mancante è elencato una sola volta.
   - Su uno schermo stretto, scorra la tabella di anteprima in orizzontale.
     Con la tastiera, prema **Tab** fino a selezionare la tabella, poi usi le frecce
     sinistra e destra.
   - Controlli i valori di origine, l’intervallo e l’energia convertita negli esempi. I totali
     indicano il prelievo e l’immissione nel file. La variazione indica di quanto aumenterà o
     diminuirà ciascun totale in openZEV dopo aver saltato o sostituito le letture esistenti.
   - Per i valori di potenza giornalieri senza orari nelle intestazioni, un avviso segnala se i
     valori coprono solo parte della giornata. Verifichi l’intervallo e il numero di colonne.
     Prosegua solo se il profilo più breve è intenzionale.
   - Per ciascun file confronti **Intervallo** con l’esportazione originale. Il rilevamento
     automatico segnala se l’ultima lettura salvata ha un intervallo diverso. Se in
     un’esportazione al quarto d’ora mancano tre letture su quattro, i dati possono sembrare
     orari. Se l’intervallo è errato, chieda un’esportazione completa.
   - Per i file standard confronti **Data/ora**, il valore riportato nel file, con **Intervallo (ora
     svizzera)**, il periodo per cui openZEV salva la lettura.
   - Verifichi per ogni riga se il punto di misura è presente. Può copiare o scaricare l’elenco
     degli ID mancanti. **Avvia importazione** resta disattivato finché non ha creato i contatori.
   - Verifichi la **Direzione**. I contatori di consumo accettano `in`, quelli di produzione `out`
     e quelli bidirezionali entrambe le direzioni. Un valore diverso da zero nella direzione
     errata comporta il rifiuto dell’intera riga, compresi tutti gli intervalli della giornata, e
     blocca **Avvia importazione** per tutti i file selezionati. Controlli **Colonna direzione** e
     il tipo di contatore, poi ricarichi l’anteprima. Se tutti i valori nella direzione errata
     sono pari a zero, openZEV salta la riga.
   - Verifichi **Dati esistenti**. Per le righe standard indica che la lettura è già presente
     nella banca dati. Per quelle giornaliere indica che esistono già letture per il giorno,
     il contatore e la direzione in questione. Se attiva la sovrascrittura, l’anteprima indica il
     numero di letture corrispondenti. La sovrascrittura sostituisce i valori o gli intervalli
     modificati. Una misura sostituisce una stima anche a parità di valore. Una ripartizione
     invariata conserva il lotto originale.
   - Esamini gli **Errori** di lettura del file e le righe giornaliere vuote. I valori superiori
     a 99999999.9999 kWh non possono essere salvati e vengono rifiutati. Le righe giornaliere
     parzialmente duplicate non causano errori. openZEV salta gli intervalli già presenti e
     importa quelli mancanti.

5. **Verifichi le opzioni di importazione**
   - **Le marche temporali indicano** (file standard): si veda
     [Gestione delle marche temporali](#gestione-delle-marche-temporali).
   - **Sovrascrivi le letture esistenti** è disattivato per impostazione predefinita. Se lo
     attiva, una nuova importazione aggiorna le letture modificate per cui coincidono punto di
     misura, marca temporale e direzione. Altrimenti openZEV conserva le letture esistenti e
     ignora i duplicati per ciascun intervallo. Il protocollo segnala le sovrascritture come
     **Nota** (`Overwrote N existing readings.`), senza classificarle come errori.
   - Dopo aver modificato l’opzione aggiorni l’anteprima. Se tutte le letture di una riga
     giornaliera sono già presenti, openZEV salta la riga a meno che non sia attiva la
     sovrascrittura. I valori non validi bloccano l’importazione in entrambe le modalità.

6. **Confermi l’importazione**
   - Le anteprime scadono dopo 30 minuti. Se un file viene rifiutato o le letture cambiano,
     ricarichi l’anteprima e controlli i totali. Un file rifiutato non modifica alcuna lettura.
   - Se non riceve risposta, mantenga le impostazioni e scelga di nuovo **Avvia importazione**. Se
     il caricamento era riuscito, ottiene il risultato originale. Se ha caricato più file, restano
     solo quelli non importati. Può aggiornare l’anteprima dei file rifiutati senza perdere la
     conferma originale necessaria per riprovare.
   - Scelga **Avvia importazione**. Il pulsante è disattivato se l’anteprima manca, non è
     aggiornata, presenta errori o segnala contatori mancanti.
   - Se ha attivato la sovrascrittura, la finestra di conferma indica i file, la comunità e le
     letture corrispondenti trovate nell’anteprima. Scelga **Importa e sovrascrivi**.
   - openZEV salva i dati e comunica l’esito. In caso di errori o note di sovrascrittura si apre
     anche il **Protocollo di importazione**. Può aprire gli altri protocolli dalla cronologia.

### Correzione delle vecchie importazioni orarie

In passato alcune importazioni potrebbero aver salvato letture orarie come letture di 15 minuti.
Verifichi l’esportazione originale e usi lo stesso RCP, lo stesso formato di riga, la stessa
mappatura delle colonne, la stessa direzione e lo stesso fuso orario. Selezioni **1 ora**, attivi
**Sovrascrivi le letture esistenti** e aggiorni l’anteprima. Controlli le letture corrispondenti
prima di confermare.

La sovrascrittura corregge solo le letture con la stessa marca temporale. Con i file standard,
se per lo stesso giorno (ora svizzera), contatore e direzione esiste una lettura con un intervallo
diverso che non trova corrispondenza nel file, l’importazione si blocca. Ad esempio, un file
orario non può rimuovere una lettura salvata alle 00:15. Controlli il lotto originale e corregga
separatamente queste letture.

Per lo stesso contatore e la stessa direzione, una lettura oraria delle 10:30
si sovrappone a quella delle 10:00 anche se i formati delle righe sono diversi.

Prima di ripetere la fatturazione verifichi se nell’intero periodo di fatturazione vi sono
intervalli di durata diversa. L’importazione segnala le [fatture da
verificare](09-invoice-management.md#correzioni-delle-letture-dopo-lemissione). Una lettura SDAT
modificata diventa una correzione CSV che le future importazioni SDAT non possono sostituire.

### Protocollo di importazione

Nella cronologia scelga **Apri protocollo** (icona dell’occhio). Per chiudere il protocollo prema
**Esc**.

![Protocollo di importazione SDAT-CH con l’esito di una correzione](../screenshots/09b-import-protocol.png)

Il **Protocollo di importazione** mostra i totali (**Righe totali / Righe importate / Righe
saltate**), le **Note** (ad esempio il numero di sovrascritture) e la tabella **Motivi delle righe
saltate** con riga, contatore e motivo. Per le sovrascritture compare un messaggio di conferma. Solo
gli errori effettivi generano un avviso di errore. In entrambi i casi il protocollo si apre
automaticamente.

Per i file SDAT-CH, al posto dei totali delle righe compare uno dei seguenti esiti.

- **Accettato — dati fatturabili importati**. Sono state salvate nuove letture fatturabili.
- **Accettato — valori trattenuti**. I valori sono stati messi in quarantena.
- **Accettato — nessuna modifica**. Il file è valido, ma nessuna lettura è stata aggiunta o
  modificata. Consulti il riepilogo e i rilievi per verificarne il motivo.
- **Accettato — correzioni applicate**. Sono state sovrascritte letture senza aggiungerne di nuove.
- **Rifiutato — nulla scritto**. Non è stato salvato alcun dato.

Il riepilogo distingue osservazioni nuove, sovrascritte, trattenute, promosse, duplicate, superate,
escluse e rifiutate. I valori promossi sono già inclusi nelle righe create o sovrascritte e non
rappresentano energia supplementare. Per ogni rilievo il protocollo indica il motivo e i dati
utili a localizzarla (contatore, blocco o documento, consegna e posizione). Per la
tracciabilità figurano anche l’ID e la data di creazione della consegna, il mittente e il
destinatario.

**Doppioni.** Ogni combinazione di punto di misura, marca temporale e direzione viene salvata una
sola volta. Per le righe giornaliere già complete compare un avviso non bloccante nell’anteprima.
Può quindi importare un file con giorni già presenti e giorni nuovi. Senza sovrascrittura openZEV
salta gli intervalli già presenti e importa quelli mancanti. Le righe interamente duplicate vengono
saltate con l’errore `Duplicate reading`.

## Ricezione SDAT

In **Misure → Cronologia delle importazioni → Ricezione SDAT** può controllare le consegne
per la comunità selezionata. La sezione compare se esistono ricevute o se è disponibile un
canale di caricamento. Gli utenti con accesso in lettura possono consultare lo stato delle
consegne. I gestori e gli amministratori possono inviare file se la comunità è attiva e dispone
di un canale configurato.

1. Scelga il mittente e il profilo SDAT. Indichi il primo e l’ultimo giorno del periodo di
   consegna, entrambi inclusi. Per un caricamento tardivo, se è già stata verificata una
   ricezione precedente, usi il riferimento della ricevuta fornito dal gestore dell’istanza.
2. Selezioni un solo file XML contenente esclusivamente i dati di questa comunità. Il limite è
   di 500 MB prima della compressione e di 50 MB per il file compresso con gzip. Scelga
   **Carica per la verifica**.
3. Se il caricamento si interrompe, selezioni lo stesso file nell’invio incompleto e scelga
   **Riprendi il caricamento**. Se il file è già arrivato per intero, scelga **Invia per la verifica**.
   Per annullare l’invio, verifichi il riferimento breve prima di confermare **Annulla l’invio**.
   Questa operazione elimina i dati caricati e le associazioni dell’invio. In caso di errore
   può riprovare se compare il pulsante **Ripeti la verifica** (verifica non riuscita) o
   **Riprova l’elaborazione** (importazione delle letture non riuscita).
4. Se occorre confermare un punto di misura, controlli la fonte e la direzione del flusso
   prima di scegliere un punto di misura esistente nella comunità. Scelga **Verifica associazione**,
   controlli entrambi gli identificativi per intero e scelga **Conferma l’associazione**.
   L’associazione vale solo per questa consegna.

La sezione mostra le letture in attesa e aggiorna la cronologia delle importazioni al termine
dell’elaborazione. Scelga **Aggiorna stato** per verificare se ci sono nuove consegne.
**Elaborazione completata** indica che l’importazione è terminata. Per conoscerne l’esito
scelga **Apri protocollo**.

**Rifiutato — nulla scritto** indica che non è stata importata alcuna lettura. Il protocollo
ne indica il motivo. Il conteggio delle comunità locali di energia elettrica (CLE, in tedesco LEG) è separato.

Se una consegna viene rifiutata o l’elaborazione si interrompe, la sezione ne indica il motivo.

- **In attesa di autorizzazione** — manca l’autorizzazione della comunità per il canale scelto
  oppure è scaduta. Se il canale è attivo, openZEV riprova entro un’ora dal rinnovo. Se è il
  canale a essere scaduto o revocato, chieda al gestore dell’istanza di organizzare una nuova
  consegna delle letture mancanti.
- **In sospeso** — se chi ha caricato il file non può più gestire la comunità, scelga
  **Annulla l’invio** e carichi di nuovo il file. Se dopo la ricezione è cambiato l’ID di un
  punto di misura o la direzione del flusso, controlli i punti di misura e scelga **Riprova
  l’elaborazione**. openZEV le chiederà di associare i punti che non trova.
- Se il file originale è stato eliminato dopo 30 giorni senza che l’elaborazione si sia
  conclusa, può caricarlo di nuovo.
- Se la casella SDAT è piena, completi o annulli gli invii aperti. Ogni comunità può avere
  al massimo quattro caricamenti incompleti e conservare fino a 1 GB di file.
- Se la consegna contiene più di 100 MB di letture per la comunità, è troppo grande. Il limite
  corrisponde a circa un mese di letture al quarto d’ora per 370 punti di misura. Chieda al
  mittente di inviare i dati per periodi più brevi.
- Per i file con punti di misura di scambio usi **Nuova importazione**.

openZEV elimina il file originale appena tutte le letture sono state importate, altrimenti dopo
30 giorni.

## Formato SDAT-CH

openZEV importa **file E66 `ValidatedMeteredData` per la fatturazione di RCP e RCPv**. Si tratta
di dati convalidati sull’energia attiva di consumatori e produttori. Può caricarli manualmente in
formato XML (`.xml`) o XML compresso con gzip (`.xml.gz`, `.gz`). Questa sezione descrive
l’importazione immediata tramite **Nuova importazione**. La [ricezione SDAT](#ricezione-sdat)
è gestita separatamente. La procedura guidata non comprende le conferme di ricezione tra
operatori di mercato né il conteggio delle comunità locali di energia elettrica (CLE).

1. Apra **Misure → Cronologia delle importazioni** e scelga **Nuova importazione**.
2. Scelga il formato **SDAT-CH (ebIX XML)**.
3. Carichi uno o più file SDAT-CH. Ogni file viene importato separatamente.
4. openZEV legge gli ID dei punti di misura, le marche temporali UTC (con `Z` finale) e i valori
   in kWh.
5. L’importazione inizia subito, senza anteprima. Se vengono saltate delle righe o si verificano
   errori, il protocollo si apre automaticamente. I file sono elaborati uno dopo l’altro. I dati
   importati con successo restano salvati. Solo i file che hanno causato errori restano
   selezionati per un nuovo tentativo.

### Profilo supportato

openZEV riconosce entrambe le versioni di E66. Secondo il [calendario degli scambi dell’AES
(VSE)](https://www.strom.ch/de/media/13631/download), **SDAT-CH 2025 (1p6)** si applica dal 24
marzo 2026 al 12 aprile 2027 e **SDAT-CH 2026 (2p0)** dal 13 aprile 2027. Anche dopo il passaggio
alla nuova versione può importare letture storiche e correzioni in entrambi i formati.

| Aspetto | Supportato | Escluso / differito |
| --- | --- | --- |
| Messaggio | E66 originale (`9`) o sostitutivo (`5`) | Annullamenti (`1`), aggregati E31, conferme di ricezione, rapporti di errore e altri elementi radice XML |
| Mittente e settore | MDR, ASP o DEC per i dati sull’elettricità (`23`) | Altri ruoli del mittente o altri settori |
| Motivo dello scambio | `E88` fatturazione, `C38` informazione | `C40` gestione della comunità, interrogazioni, cambio di fornitore e dati di base |
| Prodotto / unità | Energia attiva (`8716867000030`) in kWh | Energia reattiva, prodotti CLE, altre unità |
| Direzione | Consumo di clienti/produttori (`IN`) e produzione (`OUT`) | Punti di interconnessione della rete (scambio) |
| Risoluzione | Intervalli di 15 minuti | Risoluzioni orarie e altre risoluzioni |
| Qualità | Per E88 sono fatturabili i valori senza contrassegno e quelli stimati (`56`) | Sono trattenuti i valori provvisori (`21`) e tutti i valori C38 |
| Trasmissione | Caricamento manuale dei file (XML, gzip) | Scambio automatico, conferme (ACK) e messaggi di errore |

Entrambe le versioni richiedono un ID documento da 1 a 35 caratteri per la consegna e per ciascun
blocco. I file con una dichiarazione del tipo di documento (`DOCTYPE`) vengono rifiutati. Se il
protocollo segnala un ID, un mittente o un settore non valido, chieda al gestore di rete
un’esportazione corretta.

Se il tipo di messaggio, il motivo dello scambio, il prodotto o l’unità non sono supportati,
openZEV rifiuta il file. Fanno eccezione i blocchi relativi all’energia reattiva, alle CLE e agli
scambi tra reti, che vengono ignorati e segnalati nel protocollo. L’importazione manuale non
comprende gli scambi automatici, le conferme di ricezione o altri ruoli di mercato.

Non sono ancora stati testati in produzione né i diversi formati di file effettivamente
utilizzati dai gestori di rete né le consegne che raggiungono il limite di 50 MB.

### Intervalli completi e rifiuto dell’intera importazione

Ogni blocco di fatturazione deve comprendere **tutte le posizioni dell’intervallo dichiarato** e
rientrare nel `ReportPeriod` della consegna. La direzione IN/OUT deve corrispondere al tipo di
contatore configurato. I punti bidirezionali accettano entrambe le direzioni.

Se un contatore è sconosciuto o ambiguo, un’unità è incompatibile, una posizione manca o è fuori
intervallo, i valori sono in conflitto o un prodotto è sconosciuto, openZEV rifiuta **l’intero
file**. Non salva alcuna lettura e lascia invariati i dati esistenti. Il protocollo indica la
causa, il contatore, il blocco e la posizione. Per i blocchi ignorati intenzionalmente (energia
reattiva, CLE e scambi tra reti) compare una nota, senza segnalazione di errore. Se carica più
file insieme, l’esito di ciascun file è indipendente dagli altri.

### Correzioni

La sola modifica dello schema non ha alcun effetto sulle letture esistenti.

Una consegna sostitutiva (`Status 5`) con una `Creation` più recente sovrascrive i valori
fatturabili indicati. Ripetere una consegna identica non cambia nulla. Se a parità di `Creation` un
valore è diverso, il file viene rifiutato e vengono segnalati entrambi i documenti. Anche le
sovrapposizioni con letture CSV o manuali comportano il rifiuto del file. I dati esistenti restano
invariati. Se una correzione riguarda periodi già fatturati, openZEV segnala le fatture da
verificare senza modificarle. Si veda [Gestione delle
fatture](09-invoice-management.md#correzioni-delle-letture-dopo-lemissione).

openZEV rifiuta le consegne di annullamento (`Status 1`) e segnala l’errore nel protocollo. Le
letture e le fatture restano invariate e la fatturazione non viene bloccata. Per correggere le
letture chieda al gestore di rete una consegna sostitutiva (`Status 5`).

Per SDAT-CH il protocollo si apre anche se il file contiene solo valori trattenuti o ripete una
consegna senza modifiche. I conteggi distinguono le letture fatturabili salvate, i valori trattenuti
e i dati ignorati intenzionalmente. Se carica più file insieme, si apre un solo protocollo. Gli
altri rimangono consultabili nella cronologia.

### Modifiche delle letture registrate

Apra il **Protocollo** dell’importazione e selezioni **Modifiche delle letture**. La cronologia
indica il contatore, la marca temporale, la direzione, i valori energetici e, se disponibile, il
documento di origine. Per le correzioni della risoluzione mostra il vecchio e il nuovo intervallo,
se registrati. Una promozione indica che una lettura trattenuta è diventata fatturabile.

Ogni pagina mostra fino a 50 eventi e il numero complessivo di eventi conservati. Se compare un
avviso di cronologia incompleta, altri eventi non sono stati salvati. Il loro numero è sconosciuto
e non è possibile recuperarli passando alle pagine successive. Se un vecchio registro è vuoto, non
si può concludere che non ci siano state modifiche. Il sistema distingue le importazioni per cui è
confermata l’assenza di modifiche dalle cronologie contenenti solo metadati.

Se il caricamento non riesce, scelga **Riprova**. In caso di errore temporaneo durante
l’aggiornamento, la cronologia già caricata resta visibile. Se l’importazione viene eliminata o
l’accesso viene negato, la cronologia viene nascosta. Possono consultarla gli amministratori, i
gestori e gli utenti con accesso in lettura.

### Valori trattenuti (non fatturabili)

I valori delle consegne a titolo informativo (`C38`) e i valori provvisori (condizione `21`) sono
**trattenuti in quarantena** ed esclusi dalla fatturazione, dai grafici e dalle fatture. Anche un
file che contiene solo questi valori è importato con successo (`held`). Una consegna convalidata
sufficientemente recente può fornire una lettura fatturabile per lo stesso intervallo e rimuovere il
valore trattenuto che sostituisce. Può rimanere un’osservazione più recente.

Può consultare i valori trattenuti in due punti.

- **Nel protocollo di importazione.** **Valori trattenuti rimanenti** elenca le righe ancora
  associate all’importazione. I conteggi si riferiscono all’importazione originale. Le consegne
  successive possono sostituire o promuovere i valori trattenuti, quindi le righe rimanenti possono
  essere meno numerose o mancare del tutto. Anche l’eventuale lettura accettata corrispondente è
  quella attuale.
- **Nella tabella delle letture grezze.** Apra **Misure → Grafici**, selezioni il contatore e il
  periodo e usi **Valori trattenuti** sotto la tabella. Si veda [Qualità delle letture e valori
  trattenuti](06-metering-analysis.md#qualità-delle-letture).

I valori trattenuti sono sempre esclusi dai totali di consumo, immissione e fatturazione. Non
sostituiscono mai una lettura accettata per lo stesso intervallo. Per correggerli occorre una
consegna sostitutiva convalidata dal gestore di rete. Nell’interfaccia l’elenco è di sola lettura ed
è accessibile ad amministratori, gestori e utenti con accesso in lettura. I partecipanti non lo
vedono.

I caricamenti XML e gzip sono limitati a 50 MB, con un limite di 100 MB dopo la decompressione.

## Letture complete per domanda e offerta

In **Qualità dei dati** controlli anche i punti senza assegnazione.
Per un allacciamento o una rimozione indichi il riferimento del gestore,
l’inizio e la fine con scarto UTC. Ogni quarto d’ora anche parziale conta.
L’assegnazione resta invariata. I contatori bidirezionali richiedono sia
il prelievo sia l’immissione anche quando il valore è zero.

Chieda prima un nuovo invio. Se il file supera il limite di righe, scelga
un periodo più breve. Per lacune permanenti scarichi gli intervalli
mancanti, compili tutte le celle vuote con i kWh concordati e importi il
CSV standard indicando il riferimento dell’approvazione. Gli orari indicano
l’inizio del quarto d’ora. Un valore vuoto, sospeso o già presente blocca
l’intero file. Ritiri l’importazione prima della sostituzione. Senza accordo
proceda manualmente. Le fatture segnalano le stime.

Se il giorno del cambio di ora autunnale contiene 96 valori, confronti
il totale con il registro. Mantenga **Manca un’ora**. Solo se la fonte ha
sommato le due ore, scelga **Due ore sommate** e ricarichi l’anteprima.
openZEV divide le quattro somme tra le due ore e marca tutti gli otto
valori come stimati. I kWh totali restano uguali, i prezzi possono cambiare.
Per correggere la divisione sovrascriva entrambe le ore insieme. Il ritiro
elimina l’intera importazione.

## Gestione delle marche temporali

openZEV registra l’istante esatto di ogni lettura. Per determinare i giorni, i periodi di
fatturazione e le fasce tariffarie e per visualizzare i grafici usa l’**ora svizzera**.
All’importazione interpreta le marche temporali come segue.

- Se la marca temporale **indica lo scarto rispetto all’UTC**, ad esempio
  `2026-01-15T14:00:00+01:00` o `…Z` per l’UTC come nei file SDAT-CH, fa stato lo scarto indicato.
- Se la marca temporale **non indica lo scarto** (`2026-01-15 14:00:00`), vale il fuso selezionato
  in **Marche temporali senza fuso orario in**. L’impostazione predefinita è *Ora svizzera
  (CET/CEST)*, normalmente usata dai contatori e dai gestori di rete svizzeri. Scelga *UTC* solo
  se la fonte esporta dati in UTC senza specificarlo.
- Nel profilo giornaliero ogni riga corrisponde a un giorno civile nel fuso orario selezionato.
  Il primo intervallo inizia alle 00:00 in quel fuso.

**Inizio o fine dell’intervallo.** openZEV salva ogni lettura con l’inizio del suo intervallo. Se un
file standard indica la fine, scelga **Fine dell’intervallo** in **Le marche temporali indicano**. Per le letture ogni 15 minuti,
il valore con marca temporale `01.02.2026 00:00` vale allora per l’intervallo 23:45–00:00 del 31 gennaio
e rientra quindi nella fattura di gennaio. `31.01.2026 24:00` ha lo stesso significato. Una scelta
errata sposta ogni valore di un intervallo. Il protocollo di importazione registra la scelta.

Per correggere importazioni precedenti, [elimini prima tutte quelle
interessate](#eliminazione-delle-importazioni) e poi importi di nuovo i file. Un’importazione che ha
sovrascritto letture non si può eliminare.
La sovrascrittura aggiorna solo le letture con lo stesso contatore, la stessa marca temporale
e la stessa direzione. Dopo la correzione possono restare vecchie letture in corrispondenza
di lacune, cambi di direzione e confini del periodo, anche dopo aver importato il periodo
successivo. Prima di fatturare, confronti entrambe le direzioni e i periodi adiacenti
con i dati originali e risolva eventuali discrepanze.

**Passaggio dall’ora solare all’ora legale e viceversa**

Le regole seguenti si applicano agli orari espressi nell’ora locale svizzera. Se il file riporta
orari in UTC, non elimini le letture delle 02:00 in marzo e non le raddoppi in ottobre.

- L’ultima domenica di **ottobre** l’ora dalle 02:00 alle 02:59 si ripete. Se per un contatore
  compaiono due serie di letture per quell’ora, openZEV importa la prima in ora legale e la
  seconda in ora solare.
  Se un file standard al quarto d’ora riporta quell’ora una sola volta, verifichi il totale
  prima di scegliere tra **Manca un’ora** e **Due ore sommate**. Per questa sola lacuna
  non occorre impostare manualmente l’intervallo.
- L’ultima domenica di **marzo** l’ora dalle 02:00 alle 02:59 non esiste. Per quell’ora openZEV
  salta le righe con energia pari a zero e lo segnala nel protocollo. Una riga con energia diversa
  da zero genera un errore.
- Il profilo giornaliero comprende 92 quarti d’ora il giorno del cambio di marzo, 96 nei giorni
  normali e 100 il giorno del cambio di ottobre. A marzo, su una riga di 96 colonne, lasci vuote o a
  zero le quattro celle dell’ora mancante oppure lasci vuote le ultime quattro colonne. Con
  intervalli di mezz’ora le letture sono rispettivamente 46, 48 e 50. A ottobre, per l’intera
  giornata occorrono 100 colonne al quarto d’ora, 50 ogni mezz’ora o 25 orarie in ordine
  cronologico, comprese entrambe le ore che iniziano alle 02:00. Per ogni lettura mancante lasci una
  cella vuota. Un totale giornaliero come `Summe` non può sostituire un valore mancante.
- Se a ottobre le intestazioni indicano gli orari in sequenza, ad esempio `02:00 CEST` seguito da
  `02:00 CET` in un file orario, può mantenere il valore abituale di **Intervalli per riga**. Se
  mancano le intestazioni orarie, verifichi che la riga contenga tutti gli intervalli e la importi
  separatamente impostando **Intervalli per riga** su 100, 50 o 25. Mantenga la colonna del totale
  nella posizione dichiarata anche se la cella è vuota.

Il protocollo indica il fuso orario usato per ogni importazione CSV. In **Modifiche delle letture**
controlli **Unità dei dati di origine** per verificare la grandezza e l’intervallo scelti. Se ci
sono più serie, espanda la voce per esaminarle.

Il campo **Formato data/ora** usa la sintassi Python `strptime` per interpretare le marche
temporali in formato testo. Se lo lascia vuoto, openZEV prova prima il formato ISO e poi quello
europeo con il giorno al primo posto, ad esempio `07.01.2026`. Il modello deve comprendere la data
completa. Sono ammessi `%d.%m.%Y`, `%Y-%m-%dT%H:%M:%S%z` e `%Y-%j`, mentre `%d.%m` e `%H:%M`
vengono rifiutati.

Scelga il fuso in base al contenuto di ciascun file. Se importa dati UTC come ora svizzera, le
letture risulteranno anticipate di una o due ore. Se importa dati in ora svizzera come UTC,
risulteranno posticipate di una o due ore.

### Importazioni anteriori a ottobre 2026

Le versioni precedenti interpretavano come UTC le marche temporali senza scarto orario. Se i file
usavano l’ora svizzera, le letture risultano posticipate di un’ora in inverno e di due in estate.
Le ultime ore del mese possono figurare il primo giorno del mese successivo. Lo scarto interessa
anche le fasce tariffarie e i limiti dei periodi. Nel protocollo compare *UTC (importazione
precedente a ottobre 2026)*.

Chi gestisce il server può riallineare le letture con un comando di gestione. Il comando elenca le
importazioni interessate e simula lo spostamento senza scrivere dati. Applica le modifiche solo su
richiesta esplicita.

```bash
python manage.py reanchor_readings --list
python manage.py reanchor_readings --batch <batch-id> --batch <batch-id>
python manage.py reanchor_readings --batch <batch-id> --batch <batch-id> --apply
```

Selezioni insieme le importazioni dello stesso contatore solo dopo aver verificato che i file
originali riportavano l’ora svizzera senza indicare lo scarto. Escluda i file in UTC o con scarto
esplicito. Il riallineamento può spostare le marche temporali in UTC dalle prime ore del mese
alle ultime del mese precedente. Ogni importazione può essere riallineata una sola volta.
Se le letture interessano fatture già approvate, inviate o pagate, il comando richiede
`--allow-invoiced`. Tali fatture restano invariate. Dopo la correzione rigeneri **solo le bozze**
interessate. Per le fatture già emesse segua la [procedura di
correzione](09-invoice-management.md#correzioni-delle-letture-dopo-lemissione).

## Casi tipici di importazione

### Caso 1. Produzione solare e consumo orari

**File:** `readings_2026-01.csv`

```
meter_id,timestamp,energy_kwh
CH12345-solar,2026-01-15 00:00:00,0.000
CH12345-solar,2026-01-15 01:00:00,0.000
CH12345-solar,2026-01-15 12:00:00,2.150
CH12346-load,2026-01-15 00:00:00,0.750
CH12346-load,2026-01-15 01:00:00,0.630
```

1. Carichi il file.
2. Abbini le colonne `meter_id`, `timestamp` ed `energy_kwh`.
3. Scelga **kWh per intervallo**. Selezioni **1 ora** perché la serie delle letture solari presenta
   una lacuna. Controlli il formato della marca temporale e l’anteprima (2 contatori, una riga per
   lettura).
4. Avvii l’importazione.

### Caso 2. Esportazione SDAT-CH del gestore di rete

Il gestore di rete fornisce il file `20260315_metering.xml` (o `.xml.gz`).

1. Selezioni il RCP di destinazione, apra **Nuova importazione** e scelga **SDAT-CH (ebIX XML)**.
2. openZEV legge automaticamente i metadati e avvia l’importazione senza anteprima.
3. Controlli nel protocollo se sono state saltate righe.

## Gestione degli errori di importazione

### Punto di misura non trovato

`Metering point '…' not found or not accessible.` — L’ID del contatore nel CSV non esiste nel RCP
selezionato o non è accessibile.

1. Controlli che l’ID nel CSV sia scritto correttamente.
2. Crei i punti mancanti in **Punti di misura**. L’avviso nell’anteprima contiene un link diretto
   alla pagina e consente di copiare o scaricare gli ID mancanti.
3. Ricarichi l’anteprima e ripeta l’importazione. **Avvia importazione** rimane disattivato finché
   mancano contatori.

### Lettura duplicata per metering_point + timestamp + direction

`Duplicate reading for metering_point + timestamp + direction.`

La lettura è già presente. Senza sovrascrittura openZEV salta le righe interamente duplicate. Se
una riga giornaliera è solo parzialmente duplicata, importa gli intervalli mancanti. Se attiva
**Sovrascrivi le letture esistenti**, aggiorna le letture corrispondenti con valori diversi e
aggiunge la nota `Overwrote N existing readings.` al protocollo.

**Ha ricevuto due file per lo stesso contatore, uno per il prelievo e uno per l’immissione?** I
gestori di rete esportano spesso un file per codice OBIS, ad esempio `1.29.0` per il prelievo e
`2.29.0` per l’immissione. Entrambi riportano lo stesso ID del punto di misura e valori positivi.
Se non specifica la **Colonna direzione**, il secondo file sembra un duplicato del primo e tutte
le righe vengono saltate.

Per un contatore bidirezionale assegni la colonna OBIS a **Colonna direzione**. In queste
esportazioni è la seconda colonna, con indice `1`. Verifichi che l’anteprima mostri il prelievo
per un file e l’immissione per l’altro.

**Non usi «Sovrascrivi le letture esistenti» per forzare l’importazione del secondo file.** I
valori del secondo file sostituirebbero quelli del primo mantenendo la direzione del primo.
Perderebbe i dati già importati senza ricevere alcun avviso.

### Riga senza valori di intervallo

`Row contains no interval values.`

La riga del profilo giornaliero è vuota. Inserisca almeno un valore. Sia l’anteprima sia
l’importazione rifiutano le righe prive di valori.

### Data fuori dall’intervallo del profilo giornaliero

`Date '…' is out of range for a daily profile.`

La data della riga o di uno dei suoi intervalli è fuori dai limiti ammessi per le marche
temporali. L’intero file viene rifiutato. Corregga la data nel file di origine e carichi una nuova
anteprima prima di ripetere l’importazione.

### Valore numerico non valido

`Invalid numeric value`

Un valore come `N/A` blocca l’intero file. Controlli la riga indicata nell’anteprima e corregga la
lettura in base all’esportazione originale. Inserisca zero solo se il valore misurato è
effettivamente zero. Nei profili giornalieri lasci vuota la cella di una lettura mancante e mantenga
almeno una lettura nella riga. Carichi una nuova anteprima e controlli i totali prima di confermare.

## Nuova importazione per correzioni e aggiornamenti

Se trova errori nei dati importati, proceda come segue.

1. Prepari il CSV corretto.
2. Apra **Misure → Cronologia delle importazioni**.
3. Attivi **Sovrascrivi le letture esistenti** solo per sostituire le letture per cui coincidono
   punto di misura, marca temporale e direzione. Per precauzione l’opzione è disattivata per
   impostazione predefinita. In tal caso openZEV aggiunge le nuove letture, conserva quelle
   esistenti e ignora i duplicati per ciascun intervallo.
4. Carichi il file e controlli l’anteprima.
5. Confermi l’importazione.

> **Raccomandazione:** Lasci disattivata la sovrascrittura a meno che non intenda correggere i dati
> storici. Per rimuovere completamente un’importazione errata, elimini la relativa voce di registro,
> singolarmente o per periodo. L’eliminazione per periodo si basa sui **giorni civili secondo l’ora
> svizzera** in cui sono state create le importazioni, gli stessi che figurano nella cronologia.

## Eliminazione delle importazioni

Con **Elimina importazione** sulla riga rimuove la voce dalla cronologia e tutte le letture ancora
collegate al lotto, compresi i valori SDAT-CH trattenuti. L’eliminazione in blocco rimuove gli
stessi dati per ogni importazione selezionata. In entrambi i casi openZEV aggiorna i dati di
misura e segnala le [fatture da
verificare](09-invoice-management.md#correzioni-delle-letture-dopo-lemissione).

**Non è possibile eliminare importazioni che hanno sostituito valori fatturabili o trattenuti.**
openZEV non può ripristinare i valori precedenti. Il protocollo spiega perché l’eliminazione non è
disponibile. Per correggere le letture importi i dati corretti con la sovrascrittura attivata oppure
richieda al fornitore una correzione SDAT-CH più recente.

- Basta un’importazione protetta per bloccare l’intera eliminazione. La finestra di dialogo elenca
  fino a cinque file che la impediscono, con data e ora di creazione, e indica quanti altri ce ne
  sono. Scelga un intervallo di date che escluda tutte le importazioni protette. I filtri della
  tabella non limitano l’eliminazione.
- Sia l’anteprima sia l’eliminazione si basano sulla data di creazione dell’importazione in ora
  svizzera. Il primo e l’ultimo giorno sono inclusi.
- I gestori non possono eliminare le importazioni da una comunità disattivata.

## Controlli della qualità dei dati

Dopo l’importazione apra **Misure → Qualità dei dati** (`/metering/quality`) e verifichi i punti
seguenti.

- Copertura per punto di misura e letture mancanti.
- Lacune rispetto ai periodi di validità delle assegnazioni e delle partecipazioni.
- Letture senza assegnazione e avvisi di sovrapposizione delle assegnazioni.

Consulti [Analisi dei dati di misura](06-metering-analysis.md) per i dettagli.

## Generazione di dati di esempio da riga di comando

Con il seguente comando di gestione può generare letture di esempio che simulano i profili di
consumo giornalieri.

### Utilizzo

```bash
python manage.py generate_metering_data <meter_id> <type> --start <date> --days <n> [--interval <interval>]
```

| Argomento | Obbligatorio | Descrizione |
| --- | --- | --- |
| `meter_id` | ✓ | ID del contatore (ad es. `CH1234567890120000000006666665030`) o UUID del punto di misura |
| `type` | ✓ | `consumption`, `production` o `bidirectional` |
| `--start` | ✓ | Data d’inizio in formato `YYYY-MM-DD` |
| `--days` | ✓ | Numero di giorni da generare |
| `--interval` | | `15min` (predefinito) o `hourly` |
| `--peak-kwh` | | Imposta il valore di picco in kWh per intervallo al posto di quello calcolato automaticamente |
| `--net-metering` | | Simula un contatore al punto di allacciamento alla rete. La produzione compensa il consumo. L’opzione si attiva automaticamente per il tipo `bidirectional`. |
| `--dry-run` | | Mostra le statistiche senza scrivere nella banca dati |

### Esempi

```bash
# 30 giorni di consumo a intervalli di 15 minuti
python manage.py generate_metering_data CH1234567890120000000006666665030 consumption \
    --start 2026-01-01 --days 30 --interval 15min

# 90 giorni di produzione solare a intervalli di un’ora
python manage.py generate_metering_data CH9876543210987000000000044440859 production \
    --start 2026-01-01 --days 90 --interval hourly

# 60 giorni di dati bidirezionali (misurazione netta attivata automaticamente)
python manage.py generate_metering_data CH1234567890120000000006666665030 bidirectional \
    --start 2026-01-01 --days 60

# Contatore di consumo con impianto fotovoltaico a valle (contatore al punto di allacciamento alla rete)
python manage.py generate_metering_data CH1234567890120000000006666665030 consumption \
    --start 2026-01-01 --days 30 --net-metering

# Anteprima senza salvare i dati
python manage.py generate_metering_data CH1234567890120000000006666665030 consumption \
    --start 2026-01-01 --days 7 --dry-run
```

Per la demo usi il progetto salvato. Per lo sviluppo usi invece
`docker compose -f docker-compose.dev.yml exec backend`.

```bash
(
  unset COMPOSE_PROJECT_NAME OPENZEV_DB_SECRETS_DIR
  docker compose --env-file .db-secrets-demo/compose.env -f docker-compose.yml exec backend python manage.py generate_metering_data \
    CH1234567890120000000006666665030 consumption --start 2026-01-01 --days 30
)
```

### Profili dei dati

I dati generati simulano profili realistici.

- **Consumo** — il profilo di carico di un’economia domestica presenta picchi mattutini e serali,
  consumi ridotti di notte e differenze tra giorni feriali e fine settimana.
- **Produzione** — la curva a campana della produzione solare raggiunge il massimo verso le 13:00.
  Il modello considera le variazioni stagionali (maggiore produzione in estate) e simula
  l’effetto della nuvolosità in modo casuale.
- **Bidirezionale** — genera letture di consumo e di produzione e attiva automaticamente la
  misurazione netta.
- **Misurazione netta (`--net-metering`)** — simula un contatore al punto di allacciamento alla
  rete. La produzione solare locale compensa il consumo. Si registra solo la differenza. Le
  letture `IN` indicano il prelievo dalla rete quando il consumo supera la produzione, quelle
  `OUT` l’immissione in rete quando la produzione supera il consumo.

Le letture duplicate (stesso punto di misura, marca temporale e direzione) vengono ignorate
automaticamente.

## Passi successivi

- [Analisi dei dati di misura](06-metering-analysis.md)
- [Configurazione delle tariffe](07-tariff-configuration.md)
- [Gestione delle fatture](09-invoice-management.md)

### Procedure di correzione protette

Nell’API e nell’interfaccia di amministrazione di Django può solo consultare le singole letture e
i dati sulla loro provenienza. Per correggere i valori, attivi esplicitamente la sovrascrittura
CSV oppure importi una consegna sostitutiva SDAT con una data di creazione più recente.
Una consegna originale più recente non può sostituire i valori esistenti. Il protocollo distingue le consegne originali ignorate da quelle
identiche ricevute più volte.

Il protocollo SDAT mostra il nome del file e l’esito, poi le modifiche alle letture, il riepilogo
delle letture, gli identificatori tecnici e le segnalazioni. Una correzione accettata è
un’importazione riuscita. Le segnalazioni sono tradotte e riportano, se disponibili, gli
identificatori, i valori e le posizioni degli errori XML. I vecchi registri possono contenere meno
dettagli. Il testo diagnostico originale rimane nel registro dell’API senza essere aggiunto in
inglese al messaggio tradotto. Per un codice sconosciuto compare un messaggio generico tradotto
con il codice.

Le consegne di annullamento non sono supportate. In casi eccezionali un amministratore può usare
**Elimina dati** per rimuovere le letture di un punto in un intervallo di date. L’operazione
elimina i dati senza ripristinare i valori precedenti a una sostituzione. Le fatture interessate
vanno comunque verificate. Prima di ripetere l’importazione chieda i dati corretti alla fonte.

Il profilo E66 supportato richiede una risoluzione esplicita di 15 minuti e tutte le posizioni
dell’intervallo. Sono esclusi i dati E66 senza risoluzione, anche se conformi allo schema, le
serie orarie e i valori per fascia tariffaria. I valori trattenuti documentano i dati ricevuti, ma
non sono fatturabili. Può consultarli nel file caricato o nell’archivio della comunità. Solo una
consegna convalidata può renderli fatturabili. Non è previsto lo sblocco manuale.

L’API restituisce `405` se si tenta di creare, modificare o eliminare direttamente una lettura.
Usi l’importazione o la procedura protetta di eliminazione. In produzione è necessario PostgreSQL
per garantire la correttezza delle rettifiche dei dati di misura e l’univocità degli
identificatori in caso di operazioni simultanee.

Con la sovrascrittura CSV, se l’energia e la risoluzione non cambiano, la lettura conserva la
provenienza e il collegamento all’importazione originale. Se cambia l’energia o la risoluzione di
una lettura SDAT, questa viene associata al CSV, perde l’indicazione della provenienza SDAT e non
può più essere sostituita tramite SDAT. La conferma lo spiega prima dell’importazione. Nei CSV usi
gli ID principali dei contatori. Gli ID secondari SDAT non sono validi per questa ricerca.

Il messaggio conclusivo distingue le nuove letture, le correzioni, i valori trattenuti e i file
invariati. Per più file indica i conteggi separatamente. Se modifica o elimina letture, openZEV
aggiorna le segnalazioni relative alle fatture e alla fatturazione. **Elimina dati** rimuove sia
le letture fatturabili sia i valori trattenuti nell’intervallo scelto e indica entrambi i
conteggi.

Gli [intervalli di date predefiniti](06-metering-analysis.md#intervalli-di-date-predefiniti) seguono
la data svizzera. Le date selezionate restano invariate. Le verifichi prima di confermare
l’eliminazione.

Le assegnazioni storiche si modificano separatamente. Le segnalazioni descritte qui riguardano le
importazioni, le eliminazioni protette e la correzione delle marche temporali. Non coprono tutte
le modifiche dei periodi di assegnazione. Se modifica un’assegnazione passata, verifichi i periodi
di fatturazione interessati.
