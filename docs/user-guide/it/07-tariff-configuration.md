# Configurazione delle tariffe

In **Componenti tariffarie** può [creare una tariffa](#creazione-di-una-tariffa) o
[importare il tariffario del gestore di rete](#importazione-delle-tariffe-del-gestore-di-rete).
Prima di fatturare, [verifichi le date di validità](#confronto-delle-date-di-validità-nel-periodo-di-fatturazione)
e controlli il prezzo complessivo in **Andamento dei prezzi**.

![Pagina delle tariffe](../screenshots/07-tariffs.png)

Selezioni l’intestazione di una colonna per ordinare le tariffe di ogni categoria. **Prezzo**
considera il prezzo in CHF più basso tra le fasce e colloca in fondo le tariffe senza prezzo
disponibile. **Unità** ordina per kWh, mese o anno. **Applicazione** può indicare più orari e non
consente l’ordinamento.

Nella vista a schede, **Ordina per** appare solo se una categoria del gruppo contiene
almeno due tariffe.

Se ordina l’anteprima di un’importazione, le selezioni e le modalità di fatturazione scelte
rimangono invariate.

## Confrontare un prezzo con ElCom

Nelle impostazioni della comunità scelga il gestore di rete dall’elenco e
inserisca il codice postale dell’allacciamento. Consideri anche apparecchi
e allacciamento. H3 e H4 consumano entrambi 4500 kWh all’anno, ma solo
H3 ha un boiler elettrico.

Il [prodotto standard ElCom](https://energy.ld.admin.ch/elcom/electricityprice)
include le spese annue. Uno scarto nel prezzo variabile da solo non dimostra
che manchi un tributo. Verifichi il tariffario. Anche senza confronto annuo
è possibile un avviso sulla tariffa locale fissa del giorno scelto.
Ponderi i prezzi variabili in base al consumo effettivo. Per locatari e
affittuari verifichi l’accordo e tutti i costi interni rispetto al costo
della stessa quantità senza partecipazione.

## Che cos’è una tariffa?

Una **tariffa** stabilisce come fatturare l’energia ai partecipanti.

Ogni tariffa ha le seguenti caratteristiche.
- **Categoria** — raggruppa le voci della fattura in **Energia**, **Costi di rete**, **Tributi** o
  **Tariffa di misura**.
- **Modalità di fatturazione** — per kWh (*Per energia*), in *Percentuale delle tariffe
  energetiche*, con una *Quota fissa del produttore* per l’energia locale oppure con un canone fisso
  mensile o annuale, per punto di misura o ripartito tra i partecipanti.
- **Tipo di energia** — nelle tariffe per kWh determina a quale energia si applica il prezzo.
  - **Locale** — energia fornita all’interno della comunità (solare)
  - **Rete** — energia prelevata dalla rete esterna
  - **Immissione** — remunerazione per l’energia prodotta e immessa in rete

Nell’elenco compare una riga per tariffa. Il primo gruppo, senza intestazione, mostra le versioni in
vigore oggi. **In arrivo** raggruppa le tariffe con una versione futura ma senza versione in vigore, ad
esempio una tariffa di rete già importata per l’anno prossimo. Apra **Tariffe concluse** per
consultare o correggere una tariffa terminata, anche per errore. La sezione è normalmente chiusa e
si apre automaticamente se segue un link a una vecchia versione di una tariffa conclusa.

Se è già prevista una nuova versione, sotto la validità compare *Dal 01.01.2027: 0.315 per kWh (+6.8
%)* se cambiano solo i prezzi. Tra parentesi figura la variazione per fascia, nello stesso ordine
dei prezzi. Se cambiano le fasce, compare *Prezzi e orari cambiano dal 01.01.2027*. Un clic sulla
riga apre la versione futura.

Se la comunità include in fattura l’IVA sugli acquisti, una nota accanto ai comandi indica che i
prezzi visualizzati sono netti.

Come nel PDF della panoramica tariffaria, ogni categoria contiene una riga per tariffa.

- **Tariffa** — nome, icona del tipo di energia (spina per la rete, pannello solare per l’energia
  locale, freccia per l’immissione) e prima riga della nota. Passi il puntatore sull’icona per
  leggere il tipo.
- **Applicazione** — orario di ogni fascia, ad esempio *Tariffa alta (HT) lun–ven, 07:00–21:00*,
  percentuale e prezzo di rete di riferimento (con indicazione di media di base incompleta se la
  copertura dinamica è parziale) oppure criterio di ripartizione del canone.
- **Prezzo (CHF)** e **Unità** — prezzo della versione visualizzata per kWh, al mese o all’anno.
- **Validità** — da quando si applica (*dal 01.07.2026*), fino a quando (*fino al …*), quando
  entrerà in vigore (*dal 01.01.2027*, con l’anno in grassetto e anche il mese se inizia quest’anno)
  o quando è terminata.

Per una fascia senza nome l’orario compare una sola volta. Una fascia alta, bassa o oraria con
**entrambi gli orari vuoti** copre **tutte le altre ore** dei mesi e dei giorni della settimana
selezionati. Per «HT lun–ven 07:00–21:00, NT nelle altre ore» basta quindi specificare l’orario HT.
È ammessa una sola fascia senza orari per stagione e giorno della settimana.

In assenza di una simile fascia, le ore scoperte sono fatturate secondo un’altra fascia della
stagione o, se nessuna stagione corrisponde, della tariffa. Il dettaglio e il modulo indicano le ore
interessate e la fascia applicata. Ad esempio, *Nessuna fascia copre 00:00–07:00, 21:00–24:00 e
07:00–21:00 sab–dom. Per queste ore si applica la tariffa alta (HT) 07:00–21:00 a CHF 0.295/kWh*. Se
più fasce coprono la stessa ora compare un avviso e si applica la prima.
Se l’ordine non è ancora definito, verifichi il prezzo di riserva dopo il salvataggio.

Sotto l’avviso i gestori possono scegliere **Aggiungi una fascia tariffaria per queste ore** e
inserire il prezzo. Il modulo preseleziona giorni e mesi con lacune e lascia vuoti gli orari. Se ciò
creasse un conflitto con un’altra fascia senza orari, il pulsante non compare. In tal caso aggiunga
o modifichi una fascia manualmente. Il modulo indica se tutte le ore dell’anno sono coperte. Per una
versione di poche settimane verifica solo i giorni compresi nel periodo.

Accanto al nome possono comparire avvisi se tra due versioni rimangono giorni scoperti o se il
recupero dei prezzi non è riuscito. **Ore senza fascia tariffaria** indica che per alcune ore
dell’anno manca una fascia specifica e si applica una fascia di riserva. Le righe di **Tariffe
concluse** appaiono in grigio, ma restano leggibili.

Selezioni una riga per aprire il riquadro dei dettagli accanto all’elenco. Qui trova **Modifica**
e le altre azioni. Da **In arrivo** si apre la prossima versione. Sugli schermi stretti il
riquadro occupa tutto lo spazio disponibile. Per tornare all’elenco, lo chiuda con **X** o con il
pulsante **Indietro** del browser.

L’elenco compare dopo il caricamento della comunità selezionata. Se il caricamento non riesce,
scelga **Riprova**. Se invece non riesce un aggiornamento, rimangono disponibili i dati già
caricati e la bozza aperta.

## Confronto delle date di validità nel periodo di fatturazione

In **Componenti tariffarie** scorra sotto l’elenco fino a **Validità per periodo di
fatturazione**. Finché non sceglie un periodo, il grafico segue quello di fatturazione corrente
secondo l’ora svizzera. Usi le frecce per cambiare periodo o ne scelga uno recente dal menu.
L’elenco sopra il grafico resta invariato.

Ogni tariffa ha una barra. Può quindi individuare un tributo mancante anche se ne è ancora in vigore
un altro. Il tratteggio e la dicitura **Lacuna** segnalano le date scoperte tra due versioni. È
normale che la barra sia vuota prima dell’inizio o dopo la fine della tariffa. Scorra
orizzontalmente per distinguere le versioni brevi.

Selezioni un nome o un periodo sottolineato per verificare prezzi e fasce. Se la lacuna copre tutto
il periodo, **Mostra la versione precedente** apre l’ultima versione prima della lacuna.

## Creazione di una tariffa

I **gestori** creano le tariffe in **Tariffe**.

Quando cambia comunità, se ci sono modifiche non salvate o un salvataggio in corso, openZEV chiede
conferma. Se cambia comunità o perde i diritti di scrittura, si chiudono il dettaglio della tariffa,
il modulo e le eventuali finestre di importazione o conferma dell’eliminazione.

Il modulo di creazione o modifica si apre al posto del dettaglio e l’elenco rimane visibile a
fianco. Se esce con dati non salvati tramite **X**, **Annulla**, **Esc**, **Indietro** del browser,
selezionando un’altra tariffa o versione o ricaricando la pagina, openZEV chiede se vuole scartare
le modifiche. **Continua a modificare** mantiene sia i dati inseriti sia la selezione.

1. Faccia clic su **Nuova tariffa**.
2. Inserisca i dati della tariffa.
   - **Nome** identifica la tariffa e compare nelle posizioni della fattura (ad esempio «Local
     Solar»).
   - Scelga **Categoria**, **Modalità di fatturazione** e, per le tariffe per kWh, **Tipo di
     energia** (si veda sopra).
   - Aggiunga eventuali **Note**.
3. Imposti il **Periodo di validità**.
   - **Valido dal** indica la data di inizio.
   - **Valido al** indica la data di fine. Lasci vuoto il campo se non è prevista una scadenza.

   > **Suggerimento.** Lasci vuoto **Valido al**. Quando il prezzo cambia, usi **Pianifica una
   > modifica di prezzo** per creare una nuova versione della stessa tariffa. Si veda
   > [Versioni di una tariffa](#versioni-di-una-tariffa).

4. Configuri la [quota fissa del produttore](#quota-fissa-del-produttore), l’importo del canone o la
   **percentuale iniziale**. Una tariffa percentuale parte con un’unica fascia che può suddividere
   in seguito (si veda [Percentuale delle tariffe
   energetiche](#percentuale-delle-tariffe-energetiche)). Per una tariffa per kWh, se pertinente,
   specifichi la [fonte di prezzi dinamici](#tariffe-dinamiche).

5. Per una tariffa **Per energia (kWh)** senza fonte dinamica, configuri le **Fasce tariffarie**
   direttamente nel modulo. Scelga **Aggiungi fascia tariffaria** e indichi il prezzo e i mesi.
   Tranne che per la **Tariffa unica**, può scegliere anche i giorni della settimana e gli orari.
   Scelga **Conferma fascia tariffaria**. Il modulo segnala eventuali ore scoperte (si veda [Fasce
   tariffarie](#fasce-tariffarie)).

   ![Modulo di creazione con le fasce HT e NT prima del
   salvataggio](../screenshots/07f-tariff-create-bands.png)

6. Faccia clic su **Crea tariffa**. Il server salva insieme la tariffa e tutte le fasce. Se rifiuta
   una fascia non salva nulla e indica il motivo accanto alla fascia. La corregga e salvi di nuovo.
   La nuova tariffa si apre nel riquadro dei dettagli.

   Una tariffa per kWh senza fasce non genera addebiti finché non aggiunge una [fascia
   tariffaria](#fasce-tariffarie). Una tariffa percentuale parte invece con una fascia unica e può
   aggiungerne altre in seguito.

## Importazione delle tariffe del gestore di rete

Ogni anno i gestori di rete svizzeri pubblicano le tariffe in formato leggibile meccanicamente (art.
7b OAEl). Indichi a openZEV il file del gestore per vedere in anteprima che cosa verrebbe creato
senza dover trascrivere i prezzi dell’anno successivo.

### Avvio dell’importazione

1. Vada a **Tariffe** e faccia clic su **Importa dal gestore di rete**.
2. Incolli l’**URL del file tariffario**. Di solito è il link a un file `.json` sulla pagina delle
   tariffe del gestore di rete. Se lo ha memorizzato sotto **Impostazioni → Allacciamento alla rete
   → URL del file tariffario**, il campo è già compilato.
3. Faccia clic su **Leggi il file**. **In questa fase non viene salvato nulla.** La tabella elenca
   le voci del documento con uno **Stato** per ogni riga.
4. Selezioni le tariffe da importare. **Seleziona le tariffe standard** contrassegna solo i prodotti
   che il gestore indica come standard. Un documento può contenere 35 righe anche se alla comunità
   ne servono solo quattro. Se sono presenti i prezzi di più anni, scelga l’anno nel filtro. Vedrà
   le tariffe valide per quell’anno e la selezione tornerà alle relative tariffe standard.
5. Faccia clic su **Importa N tariffe**.

Se lascia selezionato **Ricorda questo indirizzo per le tariffe del prossimo anno**, openZEV salva
l’URL nel RCP. L’anno prossimo basterà un clic per aggiornare le tariffe.

### Confronto della selezione con i dati ElCom

L’anteprima confronta le tariffe selezionate con il [prodotto standard H4
dell’ElCom](https://energy.ld.admin.ch/elcom/electricityprice) per il gestore di rete e il Comune.
Ripartisce i canoni mensili su un consumo annuo di 4’500 kWh. Entrambi i prezzi escludono l’IVA e i
costi di misura.

Il controllo del supplemento rete confronta i costi dell’energia e della rete al netto dei tributi
regionali. Una differenza vicina al supplemento rete per l’anno in questione può indicare che il
prezzo di rete non lo include. L’anteprima non modifica mai i prezzi importati.

Il confronto richiede la corrispondenza di gestore, NPA e anno tariffario, con tariffe uniche senza
restrizioni per tutto l’anno.

### Quando una tariffa pubblicata ne genera due

Spesso una tariffa pubblicata comprende un **prezzo base** mensile (Grundpreis) e un **prezzo
dell’energia** per kWh (Arbeitspreis). In openZEV ogni tariffa ha una sola modalità di fatturazione.
Una voce di questo tipo genera quindi **due tariffe**.

```
Netznutzung Basis (Grundpreis)     CHF 7.00/mese
Netznutzung Basis (Arbeitspreis)   CHF 0.284/kWh
```

I termini tra parentesi sono quelli del gestore di rete e compaiono nelle posizioni della fattura.
I partecipanti possono così confrontare la fattura con il tariffario pubblicato.

### Scelta della modalità di fatturazione di un canone

Il documento indica il prezzo base in CHF al mese. Non specifica *chi* deve sostenerlo, perché
questo dipende dal contratto tra la comunità e il gestore di rete. Per ogni canone scelga l’opzione
adatta nel campo **Fatturato come**.

| Fatturato come | Quando scegliere questa opzione |
| --- | --- |
| **Canone mensile ripartito tra i partecipanti** *(predefinito)* | Caso tipico di un RCP. Il gestore di rete fattura un solo allacciamento alla comunità, che ripartisce il canone tra i partecipanti |
| **Canone mensile** | Solo se il canone è dovuto da ciascun partecipante |
| **Canone mensile per punto di misura** | Importo dovuto per ogni contatore, ad esempio per la misurazione |

Anche per un RCPv il gestore di rete può fatturare un solo prezzo di base per l’utilizzazione
della rete. Per ripartirlo scelga **Canone mensile ripartito tra i partecipanti**.

Con una scelta errata rischia di fatturare più volte lo stesso allacciamento. Verifichi la
modalità proposta. openZEV seleziona sempre quella predefinita senza cercare di dedurla dal
documento.

### Significato degli stati

| Stato | Significato | Importato? |
| --- | --- | --- |
| **Nuova** | Nella comunità non esiste ancora una tariffa corrispondente. | Sì |
| **Nuova versione** | La tariffa esiste già e il documento riporta un prezzo valido da una data successiva. Consulti [Versioni di una tariffa](#versioni-di-una-tariffa). | Sì |
| **Già importata** | Una versione inizia già in quella data. Il documento è già stato importato. | No |
| **Conflitto di nome** | Esiste una tariffa omonima di un’altra categoria o per un altro tipo di energia. Non si possono unire automaticamente. | No |
| **Non supportata** | openZEV non può importare la voce. La riga ne indica il motivo. | No |

Solo le righe **Nuova** e **Nuova versione** possono essere selezionate.

### Importazione del documento per l’anno successivo

Ogni anno può ripetere l’importazione. Anche se importa due volte lo stesso documento, non crea
doppioni.

- Le righe già importate compaiono come **Già importata** e restano invariate.
- Un nuovo prezzo compare come **Nuova versione**. In caso di sovrapposizione, openZEV fa
  terminare la versione precedente il giorno prima dell’inizio della nuova.
- **Se ha rinominato una tariffa dopo l’importazione**, openZEV la riconosce comunque grazie al
  riferimento al prezzo pubblicato. La riga indica *Verrà aggiunto a «nome»*. La nuova versione
  conserva il nome scelto da lei.
- **La modalità di fatturazione del canone rimane memorizzata.** Anche se l’anno successivo il
  documento propone di nuovo quella predefinita, l’importazione accetta la riga e mantiene la
  scelta precedente.

### Potenza mensile di rete

Seleziona **Leistungspreis** durante l’importazione oppure crea una tariffa di
potenza mensile tra i costi di rete. Per ogni mese civile svizzero concluso apri
**Verifica la potenza mensile**. Controlla le condizioni del gestore e la fattura
netta. Con CHF 7/kW, un picco di 18 kW e un minimo di 30 kW il costo è CHF 210.

Usa il picco misurato dal gestore o un CSV completo dei prelievi al punto di
allacciamento fisico o virtuale. Specifica l’inizio degli intervalli con lo
scarto orario, anche per entrambe le ore ripetute in autunno. Esempio dopo
l’intestazione `C1,2026-01-01T00:00+01:00,1.25,measured`. Usa `substitute` solo
per valori sostitutivi approvati. Conserva il file originale. La somma dei
contatori interni non può sostituire il dato del gestore.

Un prezzo mensile può nascondere un picco annuale, fasce orarie o una
franchigia. Lascia deselezionati questi prodotti. Chi gestisce la comunità
conferma la ripartizione per kWh di rete solo se nessun’altra tariffa include
questo costo. In caso di arrotondamenti chiedi i valori precisi al gestore.

Dopo una correzione verifica tutto il mese, incluse le persone già uscite.
Annulla le fatture interessate non pagate o accredita integralmente quelle
pagate. Ricontrolla l’anteprima, conferma il mese e rigenera le bozze
interessate. Dopo un trasferimento riconferma ogni mese con lo stesso ID
del punto di allacciamento. Se cambia solo il riferimento della fattura,
le fatture emesse restano invariate. Rigenera le bozze con i dati precedenti.

### Elementi esclusi dall’importazione

L’anteprima segnala le voci escluse e indica sempre il motivo sulla riga interessata.

- Prezzi della potenza indicati nel file come annuali, basati sulla capacità, stagionali o per fasce orarie.
- **Supplementi per l’energia reattiva** (CHF/kVarh).
- **Rimborso del corrispettivo per l’utilizzazione della rete per gli impianti di stoccaggio.**
- **Tariffe dinamiche prive di un URL utilizzabile** e componenti senza un prezzo fatturabile
  in CHF/kWh. Le componenti di misurazione della versione 2 sono supportate se specificano un
  prezzo per l’energia.
- Prezzi espressi in unità non supportate (diverse da CHF/kWh per l’energia o da CHF/mese per il
  prezzo di base) e prezzi negativi.

Se il prezzo pubblicato ha più decimali di quanti openZEV possa memorizzare, il sistema lo
arrotonda e lo segnala sulla riga corrispondente.

### Tariffe dinamiche

Alcuni gestori di rete pubblicano un URL da cui è possibile ottenere un nuovo prezzo ogni quarto
d’ora. L’importazione crea una tariffa collegata a questa fonte di prezzi senza fasce fisse.
openZEV recupera i prezzi a intervalli regolari e fattura ogni lettura al prezzo valido in quel
momento, anche se negativo.

![Dettaglio di una tariffa dinamica con i dati della fonte](../screenshots/07d-tariff-dynamic-source.png)

- L’anteprima dell’importazione indica **Dinamica** sulla riga e mostra l’URL da cui verranno
  recuperati i prezzi. In questa fase non sono ancora disponibili prezzi da elencare.
- Il documento non specifica quale *prodotto* usare. Un gestore come Groupe E ne pubblica diversi,
  con notevoli differenze di prezzo. Prima di importare, inserisca nell’anteprima il nome del
  prodotto corretto. Se il campo è visibile e lo lascia vuoto, conferma esplicitamente il prodotto
  predefinito dell’endpoint. Per la versione 2 openZEV salva insieme alla fonte i nomi dei
  prodotti rilevati.
- Nella pagina **Tariffe**, accanto al prezzo medio, la colonna **Applicazione** riporta
  **Dinamico, media** e le date a cui si riferisce la media (gli ultimi 30 giorni). Il periodo di
  validità della tariffa figura invece nella colonna **Validità**. Se l’ultimo recupero pianificato
  non è riuscito, accanto al nome compare **Recupero dei prezzi non riuscito**. Il suggerimento
  spiega l’errore.
- Nel modulo di modifica può anche collegare manualmente una tariffa energetica semplice a una
  fonte dinamica già creata, ad esempio durante un’importazione precedente.

I gestori possono scegliere una fonte condivisa esistente o crearne una nel modulo della tariffa
energetica. Gli utenti con accesso in lettura possono consultare le fonti collegate e la cronologia
dei prezzi. Selezioni una tariffa dinamica per vedere il nome della fonte, lo stato del recupero
e la data dell’ultimo recupero riuscito, seguiti da endpoint, protocollo, prodotto, copertura dei
dati salvati e utilizzo. I conteggi relativi all’utilizzo riguardano l’intera piattaforma.

Sotto i dati della fonte, un grafico mostra i prezzi recuperati negli ultimi 30 giorni di validità
della tariffa. A seconda dello spazio disponibile il grafico mostra fino a sei date, in ora
svizzera. Se **mancano prezzi per un periodo già trascorso**, il riepilogo della fonte indica le
date (ad esempio *Nessun prezzo per 03.10.2026 – 05.10.2026*). In questi intervalli la linea del
grafico si interrompe e lo sfondo diventa rosso. Se per il periodo da fatturare occorre uno dei
prezzi mancanti, la generazione delle fatture si blocca. Ripeta il recupero o attenda che i prezzi
siano disponibili. Le date future non vengono segnalate, poiché i prezzi potrebbero non essere
ancora stati pubblicati.

Per consultare dati meno recenti cambi l’intervallo di date sopra il grafico. Se sono disponibili
prezzi per il periodo selezionato, scelga **Prezzi importati per intervallo** per aprire le
statistiche e la tabella degli intervalli, con dodici righe per pagina.
Usi le frecce sotto la tabella oppure inserisca un numero di pagina e prema **Vai**. Il suggerimento
del grafico mostra il prezzo di ogni intervallo con cinque decimali, ad esempio `CHF 0.08450/kWh`.
Gli amministratori possono aprire la riga corrispondente con **Gestisci la fonte
nell’amministrazione della piattaforma**. I gestori creano e riutilizzano le fonti nel modulo
della tariffa.

### Come leggere il prezzo di una tariffa dinamica

Il prezzo pubblicato dal gestore di rete può cambiare ogni quarto d’ora. La pagina **Tariffe**
mostra quindi una **media rappresentativa**, ad esempio `Media CHF 0.123/kWh`. Il suggerimento
indica il periodo di riferimento. La media è ponderata in base alla durata degli intervalli e si
riferisce agli ultimi 30 giorni compresi nel periodo di validità della tariffa. Nel contratto e
nella panoramica delle tariffe una nota a piè di pagina precisa che il prezzo non è fisso.

L’UFE pubblica il prezzo di mercato di riferimento *trimestrale* solo alcune settimane dopo la
fine del trimestre. Per gli ultimi 30 giorni non ci sarebbero quindi mai dati. Per questa fonte
il periodo di riferimento termina con l’ultimo giorno per cui sono disponibili tutti i prezzi.
Le date accanto al valore indicano il periodo considerato.

Per l’[immissione con premio legale](#immissione-con-premio-legale) controlli il trimestre e le
date indicate accanto alla media. La media copre un trimestre compreso nel periodo di validità
della tariffa e include il premio di quel trimestre. La cronologia indica i prezzi di mercato prima
del premio. Per la fattura conta la quantità effettivamente immessa in rete in ciascun intervallo.
Il prezzo medio effettivo può quindi differire dalla media ponderata nel tempo che vede in
**Tariffe**.

Per una tariffa percentuale il calcolo della base considera le tariffe e i prezzi di rete alla
data odierna, entro i limiti di validità della versione visualizzata. Per una vecchia versione
fa quindi stato la base storica, anche se per la tariffa di rete attuale è disponibile una media
più recente.

- **Serie incompleta** indica lacune nel periodo di riferimento. La media tiene conto solo dei
  prezzi disponibili.
- **Prezzo non disponibile** indica che non è stato recuperato alcun prezzo per il periodo. Per
  una tariffa percentuale che dipende da quel prezzo manca quindi anche la base di calcolo.
  openZEV non mostra un valore sostitutivo perché una somma parziale sottostimerebbe il prezzo.

Per fatturare una lettura il prezzo deve coprire l’intero intervallo. Per una lettura oraria, ad
esempio, è sufficiente un prezzo orario oppure una serie di quattro prezzi consecutivi al quarto
d’ora che danno tutti lo stesso prezzo fatturato. L’[immissione con premio
legale](#immissione-con-premio-legale) richiede sempre letture ogni 15 minuti. Se il prezzo cambia
nel corso di un intervallo, importi letture che coincidano con i cambi di prezzo. Se manca il prezzo
per una parte dell’intervallo, aggiorni la fonte o attenda la pubblicazione dei prezzi mancanti. Se
non dispone di letture più frequenti, scelga una tariffa compatibile con gli intervalli di misura disponibili.

La verifica delle tariffe controlla la copertura dei prezzi. Per il premio legale verifica anche la
conferma dell’accordo e gli intervalli di misura. Durante la generazione delle fatture viene
controllato il prezzo di ogni lettura. Prima di mettere in coda una generazione in blocco, openZEV
controlla le quote di energia non arrotondate. Anche se la produzione totale coincide con il
consumo, un partecipante può avere una piccola quota di energia di rete che richiede un prezzo pur
risultando pari a zero dopo l’arrotondamento in fattura. Se manca il prezzo di immissione, le
immissioni non possono essere fatturate. Con una quota fissa del produttore occorre il prezzo di
immissione di base ogni volta che si condivide energia locale, anche senza immissioni.

### Immissione al prezzo di mercato di riferimento dell’UFE

Usi questo modello se il gestore di rete paga **il maggiore tra il minimo garantito e il prezzo
di mercato di riferimento** della Confederazione per il periodo in questione. Verifichi il prodotto
e la data di entrata in vigore nell’accordo. Per un prezzo di mercato al quarto d’ora con un
premio trimestrale consulti [Immissione con premio legale](#immissione-con-premio-legale).

1. **Aggiunga il prezzo di riferimento come fonte.** Nella finestra di dialogo per le fonti
   dinamiche scelga **Prezzo di mercato di riferimento UFE** al posto dell’endpoint del gestore
   di rete. Selezioni la serie che corrisponde alla periodicità della comunicazione dei dati
   dell’impianto (**Trimestrale** o **Mensile**) e la **Tecnologia** (fotovoltaico per il tipico
   impianto sul tetto di un RCP). Non occorre inserire un URL né avviare il rilevamento. Al
   salvataggio openZEV scarica la pubblicazione della Confederazione e memorizza tutta la serie
   storica a partire dal terzo trimestre del 2023.
2. **Colleghi una tariffa di immissione e indichi il minimo.** Quando seleziona questa fonte per
   una tariffa di immissione, nel modulo compare **Prezzo minimo (CHF/kWh)**. Lasci vuoto il campo
   se il gestore paga il prezzo di riferimento senza minimo garantito.

Per ogni kWh immesso in rete il produttore riceve il maggiore dei due prezzi validi in quel momento.
Nella pagina **Tariffe**, accanto alla media di riferimento, compare ad esempio `min. CHF 0.080/kWh`.
Il minimo è indicato con il numero di decimali inseriti, fino a cinque, anche nella nota della
cronologia dei prezzi. La panoramica delle tariffe in PDF riporta il prezzo e il minimo garantito.

- **Può fatturare un trimestre solo dopo che l’UFE ha pubblicato il prezzo**, circa dieci giorni
  lavorativi dopo la fine del trimestre. Fino ad allora il prezzo risulta mancante. Il controllo
  preliminare indica i giorni interessati e la generazione delle fatture si blocca. Applicando
  il minimo si rischierebbe infatti di accreditare troppo poco al produttore se il prezzo di
  riferimento risultasse più alto.
- Il minimo fa parte di una *versione* della tariffa. Per modificarlo crei una nuova versione
  a partire dalla data della modifica, come per qualsiasi altro prezzo.
- I dati aperti della Confederazione sono pubblicati con la licenza `Opendata BY`. Se li riutilizza
  al di fuori di openZEV, ad esempio in una newsletter o in un rapporto, indichi come fonte
  l’Ufficio federale dell’energia (UFE).

### Immissione con premio legale

> **Anteprima.** La fatturazione con i prezzi di mercato dell’UFE al quarto d’ora resta
> disattivata finché openZEV non potrà importare i dati ufficiali e il conteggio non sarà
> stato verificato. Il ripristino dei prezzi da un backup non abilita la
> fatturazione né l’approvazione delle bozze. I prezzi medi di riferimento e le previsioni
> non possono sostituire i prezzi al quarto d’ora.

Se il gestore di rete e il produttore hanno concordato un prezzo, usi la tariffa convenuta. In
assenza di accordo, dal 2027 si applica il prezzo di mercato al momento dell’immissione. Per gli
impianti esistenti senza contatore intelligente continua a valere il [prezzo di riferimento
trimestrale con un minimo](#immissione-al-prezzo-di-mercato-di-riferimento-dellufe) fino
all’installazione del contatore, al più tardi fino al 31 dicembre 2027.

**Verifichi prima chi riceve il pagamento.** Usi questa tariffa solo se il gestore di rete ha
accettato di versare la remunerazione al RCP, se per tutti gli impianti interessati valgono la
stessa tecnologia e lo stesso minimo e se i produttori accettano la ripartizione dell’accredito
prevista da openZEV. Se il gestore di rete paga direttamente un produttore, un ulteriore accredito
in openZEV comporterebbe un doppio pagamento.

Con **Prezzo di mercato più premio legale**, al prezzo di mercato di ogni quarto d’ora si aggiunge
un premio per kWh uguale per tutto il trimestre. Il premio corrisponde alla differenza tra la
remunerazione minima legale e il prezzo di riferimento trimestrale e non può essere negativo. Tenga
separati dal minimo legale gli eventuali supplementi concordati.

![Esempio di tariffa di immissione solare con un prezzo di mercato UFE, riferimento solare trimestrale e minimo legale](../screenshots/07h-tariff-feed-in-premium.png)

1. In **Nuova tariffa** scelga **Per energia (kWh)** e imposti **Tipo di energia** su
   **Immissione**. Sopra il campo per la scelta della fonte selezioni **Prezzo di mercato più premio
   legale**.
2. In **Fonte del prezzo di mercato** selezioni la fonte dell’UFE per i prezzi al quarto d’ora.
3. In **Prezzo di mercato di riferimento UFE (trimestrale)** scelga **Fotovoltaico** o **Forza
   idrica** secondo il tipo di impianto. Se manca la tecnologia, scelga **Aggiungi riferimento
   trimestrale**, inserisca il nome da visualizzare, selezioni la tecnologia e salvi.
4. Inserisca il valore verificato in **Remunerazione minima (CHF/kWh)** oppure usi il calcolatore
   facoltativo descritto sotto. Passando al modello con premio si cancella l’eventuale prezzo minimo
   contrattuale. Confronti l’importo proposto con le condizioni del gestore di rete e lo adegui se
   necessario.
5. Imposti le date e confermi l’accordo prima di ogni salvataggio, anche per modifiche, copie e
   nuove versioni. Se modifica il minimo o una fonte, dovrà selezionare di nuovo la casella di
   conferma.

**Calcolo del minimo.** Prima di applicare una tariffa comune verifichi separatamente ogni impianto
riconosciuto. openZEV salva solo il minimo con cinque cifre decimali.

| Impianto | Dati da inserire | Minimo proposto in CHF/kWh |
|---|---|---|
| Fotovoltaico sotto i 30 kWp | Potenza di picco in corrente continua sul lato frontale, in kWp | 0.06000 |
| Fotovoltaico da 30 a meno di 150 kWp | La stessa potenza in corrente continua e l’indicazione se vi è consumo proprio | Con consumo proprio, 1.80 diviso per i kWp. Con immissione integrale, 0.06200 |
| Idroelettrico sotto i 150 kW | Potenza meccanica lorda media in kW | 0.12000 |

Ad esempio, per un impianto fotovoltaico di 70 kWp con consumo proprio risultano CHF 0.02571/kWh. A
partire da 150 kW il calcolatore esclude il premio. Per applicare soltanto il prezzo di mercato,
scelga **Prezzo recuperato, minimo facoltativo**, selezioni la fonte del prezzo di mercato e lasci
vuoto il minimo. Il passaggio a questo modello cancella il riferimento trimestrale. Se lascia un
importo nel campo del minimo, tale importo funge da limite inferiore del prezzo.

Una tariffa con premio costituisce la **Remunerazione di base**. Imposti come ultimo giorno della
tariffa di base precedente il giorno prima dell’inizio della nuova.

#### Aggiunta di un supplemento fisso per l’energia immessa

Crei un supplemento separato per ogni componente aggiuntiva, ad esempio per le garanzie di origine
(GO). Prima di usare una tariffa fissa, verifichi che sia applicabile anche in caso di prezzi
negativi.

1. Scelga **Nuova tariffa**, assegni un nome distinto, ad esempio **HKN** (GO), e selezioni **Per
   energia (kWh)** e **Immissione**.
2. Se compare **Modello di remunerazione**, mantenga **Prezzo recuperato, minimo facoltativo**.
   In **Fonte di prezzi dinamici** scelga **— Usa fasce fisse —**.
   Imposti **Componente della remunerazione** su **Supplemento**.
3. Imposti le date di validità del supplemento. Scelga **Aggiungi fascia tariffaria** e **Tariffa
   unica**. Per 2 ct./kWh inserisca **0.02** in CHF/kWh. Scelga **Conferma fascia tariffaria** e
   salvi.

Con un minimo di 6 ct./kWh e un riferimento trimestrale di 4 ct./kWh, il premio è di 2 ct./kWh. Se
il prezzo di mercato è di 3 ct./kWh, il produttore riceve **3 + 2 + 2 = 7 ct./kWh** (prezzo di
mercato + premio + supplemento per le GO). Il supplemento rimane di 2 ct./kWh anche se il prezzo di
mercato cambia.

**Percentuale delle tariffe energetiche** si basa sul prezzo dell’energia di rete. Non consente di
calcolare una percentuale della remunerazione per l’immissione.

#### Modifica e fatturazione di una tariffa con premio

Usi **Pianifica una modifica di prezzo** per passare dalle fasce fisse o da un prezzo del gestore di
rete al nuovo modello alla data concordata. Per la nuova versione selezioni il prezzo di mercato e
il riferimento trimestrale. I prezzi precedenti restano invariati. **Duplica** lascia attivo
l’originale. Faccia quindi terminare la tariffa di base originale prima dell’entrata in vigore della
copia. Tornando a **Prezzo recuperato, minimo facoltativo** si ripristinano le fasce o la fonte
originale. Verifichi il prezzo minimo, soprattutto se resta selezionata la stessa fonte dei prezzi
di mercato.

Può salvare una versione confermata anche se la precedente non è ancora confermata. Confermi
separatamente la versione precedente prima di fatturare il periodo corrispondente.

Quando corregge una tariffa può mantenere una fonte dei prezzi di mercato disattivata. Per una nuova
versione o una copia selezioni una fonte attiva o chieda aiuto all’amministratore della piattaforma.
Se il riferimento trimestrale è disattivato, i prezzi memorizzati restano disponibili ma non vengono
più aggiornati automaticamente.

Per la fatturazione importi le letture originali di consumo e di produzione con intervalli di 15
minuti per tutto il RCP. Includa anche i contatori senza assegnazione che contribuiscono ai totali
della comunità. Prima di fatturare devono essere disponibili entrambi i prezzi. Se mancano prezzi
o letture,
consulti [Attività di fatturazione per
periodo](09-invoice-management.md#attività-di-fatturazione-per-periodo-panoramica).

### Gestione di una fonte di prezzi (amministratori)

In **Piattaforma → Panoramica → Prezzi dinamici** può gestire le fonti condivise tra le comunità.
Se due RCP utilizzano lo stesso prodotto dello stesso gestore di rete, openZEV recupera i prezzi
una sola volta per entrambi.

- Nella colonna **Stato** compare **Operativa**, **Non riuscita** (con una spiegazione dell’errore
  adatta all’utente), **Non ancora recuperata** o **Disattivata**. Se mancano ancora dati per un
  periodo precedente, **Nuovo tentativo dal …** indica la prima data da cui riprendere il recupero.
- Se un endpoint non è più disponibile, disattivi **Abilita recuperi pianificati** senza eliminare
  la fonte. openZEV conserva i prezzi già acquisiti come giustificativi e continua a usarli per
  la fatturazione, ma esclude la fonte dagli aggiornamenti automatici.
- **Ogni 4 ore** openZEV aggiorna i prezzi da ieri a dopodomani. I gestori di rete possono
  ripubblicarli nel corso della giornata. I prezzi per l’indomani sono disponibili nel pomeriggio.
  Subito dopo l’importazione di una nuova fonte attiva, openZEV recupera una tantum anche i dati
  degli ultimi 400 giorni, se disponibili. L’amministratore può avviare il recupero manualmente
  anche per una fonte disattivata. Se riattiva una fonte, ogni aggiornamento pianificato recupera
  al massimo 14 giorni. Per colmare lacune più vecchie usi **Recupera cronologia disponibile**.
- **Per impostazione predefinita il codice 404 segnala un errore.** Se la documentazione del gestore
  indica che per questo URL il codice 404 equivale a una pubblicazione vuota, l’amministratore
  può attivare **empty_on_not_found** per la fonte nell’interfaccia di amministrazione di Django.
  In tal caso openZEV considera vuota qualsiasi risposta 404, anche se il gestore ha ritirato
  il prodotto. Se le lacune persistono, verifichi l’URL. **Riverifica capacità** mantiene questa
  impostazione. Il codice **410** segnala sempre un errore.

Nei dettagli della tariffa, nei suggerimenti sullo stato e nella gestione delle fonti, openZEV
spiega gli errori di recupero nella lingua dell’interfaccia. Per gli errori meno recenti può
comparire un messaggio generico finché un nuovo tentativo non registra la causa precisa. Il
messaggio originale resta disponibile in **Dettagli tecnici**.

### Recupero di una serie di prezzi rifiutata

- **BilledPriceChanged** indica che il gestore ha modificato un prezzo o un intervallo già usato
  per una fattura. openZEV conserva il dato originale. Verifichi la pubblicazione del gestore e
  le fatture interessate prima di correggerle o annullarle. Ripetere il recupero non risolve
  l’incongruenza tra i giustificativi. Anche se l’aggiornamento della fonte **Prezzo di mercato
  di riferimento UFE** non riesce, openZEV può memorizzare i prezzi degli altri trimestri.
  Verifichi la copertura e confronti il prezzo contestato con le fatture interessate.
  openZEV protegge i prezzi originali finché sono associati a una fattura.
- **PriceIntervalConflict** segnala che i dati sostitutivi si sovrappongono o sono incompleti.
  Recuperi l’intero periodo non ancora fatturato. Una sostituzione completa può cambiare la durata
  degli intervalli in un’unica operazione, preservando gli intervalli già fatturati. Se una
  sostituzione parziale cambia un prezzo, openZEV la rifiuta senza modificare gli estremi
  dell’intervallo. Se invece il periodo richiesto tronca la risposta ma il prezzo resta invariato,
  openZEV aggiunge solo la parte mancante e conserva il limite già registrato. Se l’endpoint non
  fornisce più l’intero intervallo, conservi la vecchia serie e crei una nuova fonte o versione
  per i prezzi futuri.
- **PriceSeriesConflict** segnala uno o più rifiuti di questo tipo. openZEV può aver salvato altri
  intervalli validi e indipendenti, ma lo stato della fonte rimane **Non riuscita**. Esamini la
  cronologia dei prezzi e il primo conflitto segnalato. Una volta risolta la causa, riprovi
  manualmente. Anche gli errori sistematici di schema o di prodotto richiedono una correzione
  della configurazione o un intervento del fornitore. In questi casi Celery non ripete il
  tentativo come farebbe per un’interruzione del servizio.
- **Elimina prezzi recuperati** è disponibile solo se nessuna fattura ancora valida, nemmeno una
  bozza, fa riferimento alla fonte. La fattura conserva l’indicazione della provenienza dei prezzi
  anche se modifica o elimina la tariffa. Prima di ricontrollare se è possibile eliminare i
  prezzi, openZEV attende che si concludano le eventuali operazioni di generazione delle fatture
  che utilizzano la fonte.

Se il gestore ripubblica gli stessi prezzi per intervalli di durata diversa, openZEV conserva
le righe originali come giustificativi. Una fattura annullata non protegge più i prezzi, ma conserva
il riferimento alla fonte. Se la fonte è obsoleta, la disattivi per preservare la tracciabilità.
Per precauzione la protezione copre tutti i periodi tariffari applicabili, anche se una tariffa non
ha generato alcuna voce in fattura. Per una fonte condivisa da più RCP, openZEV esegue in sequenza
la generazione delle fatture e la manutenzione. Un’operazione di fatturazione lunga può quindi
ritardare il recupero o l’eliminazione dei prezzi.

### Se la migrazione 0014 rifiuta intervalli esistenti

1. Lasci in esecuzione la versione precedente, ma sospenda la generazione delle fatture e il
   recupero dei prezzi. Prima di correggere i prezzi salvati esegua un backup della banca dati.
2. Individui la fonte tramite gli ID delle righe e della fonte indicati nell’errore. Ad esempio,
   in `python manage.py shell`, importi il modello da `tariffs.dynamic.models`, assegni a
   `source_id` l’UUID indicato ed esegua la query
   `DynamicPricePoint.objects.filter(source_id=source_id).order_by("valid_from").values("pk", "valid_from", "valid_to", "price_chf_per_kwh")`.
   Se l’errore relativo a un intervallo non valido indica solo gli ID delle righe, consulti prima
   queste ultime per risalire alla fonte.
3. Confronti gli intervalli sovrapposti o con gli estremi invertiti con la pubblicazione originale
   del gestore e le fatture conservate. **Non elimini in blocco e non tronchi i dati storici già
   fatturati per consentire la migrazione.** Se non riesce a ricostruire i dati corretti, conservi
   il backup e chiarisca con il gestore quali giustificativi fanno stato prima di procedere.
   Non esiste una procedura di correzione sicura valida per tutti i casi.
4. Per i dati verificati e non ancora fatturati chieda all’amministratore di applicare la correzione
   concordata mentre i processi di scrittura sono ancora sospesi. Documenti le righe originali e
   la correzione. Ripeta `python manage.py migrate` (in produzione con Compose,
   `docker compose up -d migrate`). Prima di aggiungere i vincoli, il sistema
   esegue di nuovo i controlli preliminari. Riavvii i processi solo a migrazione riuscita.

Anche la migrazione 0015 può rifiutare una fonte se questa richiede un URL esatto ma risulta
erroneamente compatibile con le richieste per intervallo. L’errore indica l’UUID e l’URL della
fonte. Verifichi che l’endpoint richieda l’URL invariato, imposti `supports_range=False` per
quella fonte e ripeta la migrazione. Non modifichi l’URL della fonte né l’identità della tariffa.

Le fonti della versione 2 richiedono il nome esplicito del prodotto del gestore anche se non sono
ancora stati pubblicati prezzi. Disattivi le vecchie fonti v2 senza nome del prodotto e le
sostituisca con fonti che lo specificano. Se in una risposta v2 mancano i metadati del prodotto,
si tratta di un errore del fornitore o dello schema, distinto dal caso in cui il fornitore
restituisce un altro prodotto.

Il trasferimento conserva i totali delle fatture e le informazioni sulla provenienza dei prezzi,
ma non i prezzi originali. Se deve conservare i prezzi recuperati per la fatturazione, tenga un
backup della banca dati. Il gestore potrebbe smettere di pubblicare i dati storici.

> **Suggerimento:** I prezzi sono importati come pubblicati, IVA esclusa. Se la comunità non può
> recuperare l’IVA pagata, configuri il trattamento IVA nelle [Impostazioni del
> RCP](02-zev-setup.md#configurazione-delliva). Eviti di adeguare manualmente i prezzi perché la
> prossima importazione annullerebbe la modifica.

### Controlli degli URL in uscita

I download delle tariffe richiedono indirizzi pubblici. Per ogni URL, inclusi i reindirizzamenti,
openZEV controlla ogni indirizzo e si connette direttamente a uno di essi. Questo vale per le
importazioni e gli aggiornamenti dei prezzi programmati.

Se dopo un aggiornamento un download non riesce, controlli le [impostazioni del proxy in
uscita](01-getting-started.md#proxy-per-le-connessioni-in-uscita) sia per l’app sia per il worker,
per ogni destinazione dei reindirizzamenti.

## Tipi di tariffe energetiche

### Tariffa per l’energia locale

Questa tariffa si applica all’energia prodotta e consumata all’interno del RCP.

**Opzioni di prezzo**

- **Tariffa unica** — un solo prezzo per kWh (ad esempio CHF 0.12/kWh).
- **Fasce orarie (HT/NT)** — prezzi diversi a seconda dell’ora.
  - HT (tariffa alta) nelle ore di punta, ad esempio 06:00–22:00.
  - NT (tariffa bassa) nelle altre ore, ad esempio 22:00–06:00.

Esempio:
```
Tariffa per l’energia locale "Summer Local"
├─ HT (06:00–22:00): CHF 0.10/kWh
├─ NT (22:00–06:00): CHF 0.05/kWh
```

### Quota fissa del produttore

Per ogni intervallo in cui si condivide energia, la quota fissa ripartisce la differenza tra il
prezzo di rete e il prezzo di immissione. Con un prezzo di rete di 27.6 ct./kWh e un prezzo di
immissione di 8 ct./kWh, una quota del **50%** dà 8 + 9.8 = **17.8 ct./kWh**. Lo 0% corrisponde al
prezzo di immissione e il 100% al prezzo di rete.

1. Mantenga un’unica tariffa di immissione di base. Contrassegni le remunerazioni separate, ad
   esempio per le GO, come **Supplemento** e faccia terminare eventuali altre tariffe di base
   sovrapposte.
2. Faccia terminare la tariffa locale precedente il giorno prima del cambiamento. In **Energia**
   scelga **Nuova tariffa**, poi **Quota fissa del produttore** e inserisca la quota con un massimo
   di due decimali.
3. Attivi **Includi i supplementi di immissione nel prezzo di riferimento** se il produttore
   rinuncia a questi importi vendendo l’energia sul posto. Nell’esempio, con una remunerazione delle
   GO di 2 ct./kWh il prezzo locale sale a **18.8 ct./kWh**. Ogni supplemento attivo viene
   conteggiato e necessita di un prezzo. La remunerazione dell’energia immessa in rete resta
   invariata.
4. Per consentire prezzi negativi lasci disattivata l’opzione **Limita il prezzo locale a un minimo
   di zero**.
5. Per fissare un limite massimo, inserisca il **Tetto di prezzo** in percentuale del prezzo di rete.
   Con il **100%** il prezzo di questa tariffa non supera quello di rete. Eventuali oneri locali
   separati si aggiungono a tale importo. Lasci vuoto il campo se non vuole fissare un tetto.

Per modificare queste impostazioni in seguito, usi **Pianifica una modifica di prezzo**.

Il prezzo di rete comprende gli oneri e i tributi direttamente legati ai kWh prelevati dalla rete e,
se il RCP fattura a prezzi comprensivi di IVA, l’imposta precedente.

Il tetto vale in ogni intervallo sia per chi acquista sia per chi produce. Con un prezzo di
immissione di 30 ct./kWh, un prezzo di rete di 20 ct./kWh e una quota del 50%, il prezzo locale
è di 25 ct./kWh senza tetto, di **20 ct./kWh** con un tetto del 100% e di **16 ct./kWh** con
un tetto dell’80%. Anche il minimo di zero può portare il prezzo locale sopra quello di rete
in assenza di un tetto. Se imposta entrambi, il tetto prevale sul minimo. Se il prezzo di rete
è negativo, anche quello locale sarà quindi negativo.

Il contratto di partecipazione indica il tetto concordato o precisa che non è previsto alcun
tetto. Verifichi separatamente quali limiti si applicano alla sua comunità.

L’elenco delle tariffe mostra la media della giornata indicata solo se i prezzi coprono l’intera
giornata. Per la fatturazione contano i kWh di ogni intervallo. Verifichi in **Panoramica** se
mancano prezzi. Sono necessari entrambi i prezzi anche senza immissioni. Se occorrono i prezzi
trimestrali dell’UFE, può essere necessario attendere la fine del trimestre per emettere una fattura
mensile.

### Tariffa per l’energia di rete

Questa tariffa si applica all’energia prelevata dalla rete esterna per coprire il fabbisogno che
supera la produzione locale. Di norma è più elevata della tariffa locale perché tiene conto dei
costi di rete.

Esempio:
```
Tariffa di rete "Grid 2026"
├─ HT: CHF 0.28/kWh (distribuzione inclusa)
├─ NT: CHF 0.18/kWh
```

### Tariffa di immissione

Remunera l’eccedenza immessa nella rete esterna. Per l’energia venduta all’interno del RCP il
produttore riceve invece il prezzo locale, spesso più elevato.

Esempio:
```
Tariffa di immissione "Solar Credit"
├─ Tariffa unica: CHF 0.08/kWh
```

### Percentuale delle tariffe energetiche

Il prezzo di una tariffa percentuale dipende dalle altre tariffe attive.

Imposti una **percentuale** (0–100%) al posto di un prezzo. Per ogni intervallo openZEV somma le
tariffe attive per l’**energia di rete** e moltiplica il risultato per la percentuale. Ottiene così
il prezzo effettivo per kWh da applicare in fattura.

Se la comunità include l’IVA nei prezzi, la percentuale si applica al prezzo di rete **IVA
inclusa**, ossia quanto pagherebbe altrimenti il partecipante. Ad esempio, con un prezzo netto di
CHF 0.2000/kWh, il 65% corrisponde a CHF 0.1405/kWh anziché a CHF 0.1300/kWh. Alla voce dell’energia
locale non si aggiunge altra IVA. In fattura figura il prezzo di rete IVA inclusa su cui si calcola
la percentuale (ad esempio «65% di CHF 0.2162/kWh»).

Per l’**immissione**, il 50% di un prezzo di rete di CHF 0.20/kWh dà un accredito di CHF 1.00 per 10
kWh immessi in rete. A ogni lettura si applicano il prezzo di rete e la fascia percentuale in
vigore, sia per le immissioni personali sia per la propria quota di quelle comuni. I prezzi negativi
comportano addebiti. Nella categoria **Energia**, le comunità che includono l’IVA nei prezzi usano
il prezzo di rete IVA inclusa.

Verifichi tutte le componenti del prezzo di rete. Se scade la tariffa
dell’energia, un corrispettivo per l’uso della rete può ancora fornire
la base di calcolo. Per una lettura con percentuale diversa da zero,
la fatturazione si ferma se nessuna componente ha un prezzo. Un prezzo
di rete pari a zero è valido. Una fascia allo 0% non richiede una base.
Dopo la correzione rigeneri le bozze interessate prima di approvarle.
L’approvazione usa gli importi già salvati.

Una tariffa di immissione percentuale non può essere un supplemento né sovrapporsi a una tariffa con
premio legale. In caso di sovrapposizione modifichi le date di validità.

**Configurazione:**
- **Modalità di fatturazione** — selezioni **Percentuale delle tariffe energetiche**.
- **Tipo di energia** — **Locale**, **Rete** o **Immissione**. Determina a quale flusso di
  energia si applica la tariffa.
- **Percentuale iniziale** — valore iniziale, ad esempio 50%. Occorre solo alla creazione della
  tariffa.

Al salvataggio viene creata una tariffa con una percentuale unica. Come per le tariffe per kWh, può
suddividerla in più **fasce orarie**. Apra la voce della tariffa e usi **Aggiungi fascia
tariffaria** per creare una fascia alta, bassa o con un nome a scelta. Inserisca una **percentuale**
al posto di un prezzo in CHF/kWh.

Per un supplemento sull’energia locale più basso a mezzogiorno e più alto al mattino e alla sera, ad
esempio, può impostare tre fasce (00:00–10:00 al 90%, 10:00–16:00 al 60%, 16:00–00:00 al 90%). La
combinazione di orari, giorni della settimana e mesi descritta in [Fasce
tariffarie](#fasce-tariffarie) segue le stesse regole per le tariffe percentuali e quelle per kWh.

Esempio:
```
Tariffa percentuale "Local Energy 50%"
├─ Tipo di energia: energia locale
├─ Fascia: tariffa unica, 50%
├─ Prezzo effettivo: 50% del prezzo dell’energia di rete
│   (se rete HT = CHF 0.28/kWh → locale = CHF 0.14/kWh)
│   (se rete NT = CHF 0.18/kWh → locale = CHF 0.09/kWh)
```

Esempio con fasce orarie:
```
Tariffa percentuale "Local Solar Surcharge"
├─ Tipo di energia: energia locale
├─ Fascia "Mattina":     00:00–10:00, 90%
├─ Fascia "Mezzogiorno": 10:00–16:00, 60%
├─ Fascia "Sera":        16:00–00:00, 90%
```

> **Copra l’intera giornata.** Le fasce dovrebbero coprire tutte le 24 ore. Indichi un orario per
> ogni fascia oppure lasci vuoti entrambi i campi dell’orario in una fascia per applicarla a **tutte
> le altre ore**. In assenza di questa fascia, le ore scoperte sono fatturate secondo una delle
> altre fasce. Verifichi che il risultato sia quello desiderato. L’avviso nel riquadro dei dettagli
> indica quale fascia viene applicata.

Questa modalità permette di esprimere il prezzo dell’energia locale come frazione del prezzo
dell’energia di rete. Ogni variazione del prezzo di rete si ripercuote automaticamente su quello
locale.

### Canone fisso

I canoni fissi sono indipendenti dal consumo di energia. Per il **Canone mensile** e il **Canone
annuale ripartito per mese** openZEV addebita il mese intero se la partecipazione, il periodo di
fatturazione e la validità della versione tariffaria coincidono per almeno un giorno. Se non
coincidono mai, il canone non figura in fattura.

Ad esempio, con un canone di CHF 12 al mese da gennaio a marzo, chi lascia la comunità il 15 gennaio
paga CHF 12. Se la tariffa entra in vigore il 16 gennaio, la stessa persona non paga nulla.

**Tipi di addebito:**

- **Canone mensile** — CHF X al mese per partecipante.
- **Canone annuale ripartito per mese** — CHF X all’anno per partecipante, fatturati in rate mensili
  di CHF X/12.
- **Canone mensile per punto di misura** — CHF Y al mese per punto di misura assegnato. Per un [punto di
  misura comune](04-metering-points.md#punti-di-misura-comuni-parti-comuni) il canone si applica una
  sola volta ed è ripartito tra i partecipanti in base al peso di ripartizione. Non è a carico del
  solo titolare.
- **Canone annuale per punto di misura ripartito per mese** — CHF Y all’anno per punto di misura assegnato,
  fatturati in rate mensili di CHF Y/12. La ripartizione segue la stessa regola del canone mensile.
- **Canone mensile ripartito tra i partecipanti** — CHF X al mese per *tutta la comunità*, da
  ripartire tra i partecipanti.
- **Canone annuale ripartito tra i partecipanti, per mese** — CHF X all’anno per l’intera comunità,
  ripartiti e fatturati mensilmente.

Esempio:
```
Canoni fissi 2026
├─ Amministrazione della comunità: CHF 50/mese a partecipante
├─ Manutenzione dei contatori:     CHF 5 al mese per contatore
├─ Servizio di custodia:           CHF 90/mese da ripartire (3 partecipanti → 30 ciascuno)
```

### Canoni condivisi

Usi un canone condiviso per le spese che la comunità sostiene **collettivamente**, ad esempio il
servizio di custodia, un premio assicurativo o l’amministrazione del RCP. Per i costi imputabili al
consumo o ai contatori di un singolo partecipante scelga la modalità corrispondente.

> **Presti attenzione all’importo.** Per un canone individuale inserisca l’importo per partecipante,
> per un canone per punto di misura l’importo per punto e per un canone condiviso il totale per
> **l’intera comunità**. Se per un canone condiviso inserisce CHF 20 pensando al costo per persona,
> alla comunità verranno fatturati complessivamente solo CHF 20.

#### Ripartizione di un canone condiviso

- Il canone è ripartito tra i partecipanti **attivi in ciascun mese fatturato**.
- Il calcolo viene ripetuto ogni mese. Chi aderisce in febbraio non modifica quindi le quote di
  gennaio.
- A ciascun partecipante sono addebitate solo le quote dei mesi in cui ha fatto parte della
  comunità.

**Chiave di ripartizione.** Per entrambe le modalità con canone condiviso, il campo **Chiave di
ripartizione** offre due opzioni.

![Scelta della chiave di ripartizione di un canone condiviso](../screenshots/07c-tariff-split-key.png)

| Chiave di ripartizione | Calcolo delle quote |
| --- | --- |
| **Uguale (per partecipante)** (predefinita) | L’importo è diviso per il numero di partecipanti. Tutti pagano la stessa quota. |
| **In base al peso** | La quota è proporzionale al [peso di ripartizione](03-participant-management.md#peso-di-ripartizione) di ciascun partecipante. |

La ripartizione in parti uguali rimane l’impostazione predefinita per mantenere
invariate le spese comuni esistenti. Scelga **In base al peso** se la comunità ha deciso di
applicare la stessa chiave usata per l’energia delle parti comuni, ad esempio per ripartire i
costi del servizio di custodia in base alla superficie.

Se tutti i partecipanti hanno il peso predefinito `1`, le due opzioni danno lo stesso risultato.

> **La chiave di ripartizione incide sull’importo a carico di ciascuno.** La scelta è disponibile
> solo per le due modalità di ripartizione condivisa. La modifica viene annotata nel registro di
> audit insieme alle altre modifiche della tariffa. Per applicarla rigeneri le bozze delle fatture.

La chiave di ripartizione si applica **solo** alle due modalità con canone condiviso. I canoni per
punto di misura relativi a un [punto di misura
comune](04-metering-points.md#punti-di-misura-comuni-parti-comuni) si ripartiscono sempre in base al
peso. Non occorre configurare nulla perché la spesa riguarda un *contatore* comune e non l’intera
comunità.

Per esempi di arrotondamento e di ripartizione dei canoni in caso di entrata o uscita di
partecipanti, consulti [Ripartizione dell’energia e
fatturazione](08-billing-allocation-explained.md#canoni-condivisi-e-variazioni-dei-partecipanti).

**Emittente.** Se ha una scheda di partecipante nel RCP, l’emittente è conteggiato come ogni altro
partecipante. Se non partecipa al RCP, come può essere il caso di un’amministrazione immobiliare,
non rientra nel calcolo e non paga alcuna quota.

**Accrediti.** Per ripartire uno *sconto* concesso all’intera comunità, inserisca un importo
negativo. In fattura comparirà una posizione di accredito.

## Fasce tariffarie

Le **fasce tariffarie** definiscono i prezzi di una tariffa per kWh. Una nuova tariffa non ha
fasce predefinite. Per una [tariffa percentuale](#percentuale-delle-tariffe-energetiche) usi le
stesse fasce e lo stesso modulo **Aggiungi fascia tariffaria**, inserendo una **percentuale** al
posto del prezzo in **CHF/kWh**.

| Tipo di fascia | Quando usarla |
| --- | --- |
| **Tariffa unica** | Un solo prezzo 24 ore su 24, ogni giorno dei mesi selezionati |
| **Tariffa alta (HT)** / **Tariffa bassa (NT)** | Doppia tariffa, ad esempio HT dalle 06:00 alle 22:00 e NT nelle altre ore |
| **Fascia oraria** | Altri prezzi, ad esempio per il fine settimana o l’inverno, identificabili con un **Nome della fascia** |

Per aggiungere una fascia proceda come segue.

1. Faccia clic sulla tariffa per aprire il riquadro dei dettagli.
2. Scelga **Aggiungi fascia tariffaria** sotto le fasce della versione.
3. Compili i campi seguenti.
   - **Tipo di fascia** e, per una fascia oraria, l’eventuale **Nome della fascia**.
   - **Mesi**. Se seleziona tutti i mesi, la fascia vale tutto l’anno.
   - Tranne che per la **Tariffa unica**, **Giorni della settimana** e, se necessario,
     **Orario inizio** e **Orario fine** in formato HH:MM (24 ore) secondo l’ora svizzera
     (CET/CEST). Le 06:00 corrispondono alle sei del mattino in Svizzera sia d’inverno sia
     d’estate, indipendentemente dal formato delle letture importate.
   - **CHF/kWh** per una tariffa per kWh o **Percentuale** per una tariffa percentuale.
4. Faccia clic su **Salva fascia tariffaria**.

Per le tariffe uniche meno recenti potrebbero essere ancora memorizzati orari o giorni
della settimana. Questi dati non hanno mai limitato la fatturazione.

> **Fasce a cavallo della mezzanotte.** Se l’ora di fine è uguale o anteriore all’ora di inizio, la
> fascia prosegue oltre la mezzanotte. Ad esempio, 22:00–06:00 copre la notte. Come ora di fine,
> 00:00 indica la fine della giornata (16:00–00:00 copre la sera). Per ogni ora conta il giorno
> della settimana in cui cade. Una fascia 22:00–06:00 dal lunedì al venerdì comprende la sera del
> venerdì fino a mezzanotte e le prime ore dal lunedì al venerdì, ma esclude il sabato mattina.

## Configurazione di più tariffe

openZEV applica tutte le tariffe in vigore per il tipo di energia e l’intervallo considerati.
Per ciascuna tariffa sceglie la [fascia oraria](#fasce-tariffarie) corrispondente.
**Configuri HT e NT come fasce della stessa tariffa.** Se crea due tariffe distinte per lo
stesso periodo, rischia di addebitarle entrambe.

| Tariffa | Fascia o modalità di addebito | Prezzo indicativo |
| --- | --- | --- |
| Energia locale | HT di giorno, NT di notte | HT CHF 0.10/kWh, NT CHF 0.05/kWh |
| Energia di rete | HT di giorno, NT di notte | HT CHF 0.28/kWh, NT CHF 0.18/kWh |
| Immissione | Accrediti ai partecipanti per l’energia solare immessa in rete | CHF 0.08/kWh |
| Canone fisso | Spese amministrative mensili per partecipante | CHF 50/mese |
| Canone condiviso | Costo comune ripartito tra i partecipanti | CHF 90/mese in totale |

## Versioni di una tariffa

I prezzi cambiano, di solito ogni anno. Invece di creare una nuova tariffa ogni volta, aggiunga una
**versione** a quella esistente.

Tutte le versioni di una tariffa hanno lo stesso **nome**. Il nome identifica la tariffa e le date
di validità determinano quale versione si applica in un dato momento.

```
Energia locale                                  ← una tariffa, tre versioni
├─ 2025-01-01 → 2025-12-31   0.10 CHF/kWh
├─ 2026-01-01 → 2026-12-31   0.11 CHF/kWh
└─ 2027-01-01 → (senza fine) 0.12 CHF/kWh       ← attiva
```

### Aggiunta di una nuova versione

1. Selezioni la tariffa per aprire il riquadro dei dettagli, poi scelga **Pianifica una modifica
   di prezzo**.
2. Indichi da quando valgono i nuovi prezzi. Il modulo propone la data odierna.
3. Adegui i prezzi ripresi dalla versione selezionata. Se passa all’[immissione con premio
   legale](#immissione-con-premio-legale), scelga le fonti dell’UFE e inserisca il minimo
   applicabile.
4. Faccia clic su **Pianifica una modifica di prezzo**.

In caso di sovrapposizione, openZEV fa terminare la versione precedente il giorno prima del
cambiamento. Se termina prima, il modulo indica le date che rimarrebbero scoperte.

**Verifichi le lacune prima della fatturazione.** In fattura potrebbero mancare addebiti o
accrediti relativi a questa tariffa. Le altre tariffe possono comunque applicarsi. Un canone fisso
può coprire un mese intero anche se la versione è in vigore solo per una parte del mese.

Trova le date in [Validità per periodo di
fatturazione](#confronto-delle-date-di-validità-nel-periodo-di-fatturazione). Se la tariffa
precedente doveva restare in vigore, scelga **Modifica la versione precedente** accanto alla
lacuna nel riquadro dei dettagli e adegui **Valido al**. Se il prezzo cambia, pianifichi la
modifica a partire dal primo giorno scoperto.

Può anche inserire una versione *tra* due versioni esistenti. openZEV ne delimita la validità su
entrambi i lati.

### Confronto tra versioni

In **Tariffe** compare **una voce per tariffa**, con la versione pertinente per la vista
selezionata. Faccia clic sulla voce per aprire accanto all’elenco il riquadro dei dettagli con le
altre versioni.

Ogni versione in vigore o pianificata ha una propria scheda. Selezioni la
versione in elenco tramite il nome della tariffa, la modifica pianificata
tramite il relativo link o una versione precedente nella **Cronologia**.

**Pianifica una modifica di prezzo** e **Duplica** partono dalla versione
selezionata. Se ci sono più versioni, un bordo sinistro più spesso indica
la selezione. Aprire un’altra scheda o chiudere la **Cronologia** non
cambia la selezione. **Rinomina** si applica a tutte le versioni.

![La versione attuale di una tariffa e la modifica programmata](../screenshots/07e-tariff-scheduled-change.png)

- All’inizio della scheda trova lo stato (**In vigore** o **In arrivo**), il periodo di validità e
  la matita per **Modifica**. Passi il puntatore sulla matita o la selezioni con la tastiera per
  vedere l’azione e le date di validità. Seguono la fonte dinamica, se presente, oppure le fasce
  tariffarie, ciascuna con la propria matita e sotto il pulsante **Aggiungi fascia tariffaria**.
  Le note compaiono solo se diverse da quelle già visibili nell’elenco.
- Una versione **pianificata** occupa inizialmente una sola riga. Vede i prezzi, la variazione
  rispetto alla versione precedente (ad esempio *−1.7 % / −2.2 %*) e, se ci sono ore scoperte,
  l’avviso rosso **Ore senza fascia tariffaria**. Faccia clic per aprire la scheda e modificare le
  fasce. Se ha seguito il link *Dal 01.01.2027: …* nell’elenco, la scheda è già aperta.
- Accanto al prezzo di ogni fascia della versione pianificata compare la variazione rispetto alla
  versione che sostituirà (*−0.005 (−1.7 %)*). Per un canone fisso compare l’importo.

Sotto le schede apra **Cronologia** per vedere il grafico dei prezzi e le versioni precedenti con
periodi di validità e prezzi. Selezioni una versione per aprirne la scheda più in basso. Se
nessuna versione è ancora terminata, la cronologia non compare. Cambiando versione nel riquadro,
la versione mostrata nell’elenco resta invariata.

![Cronologia delle versioni tariffarie e grafico dei prezzi](../screenshots/07b-tariff-versions.png)

Usi la matita per modificare e il cestino per eliminare. Per le fasce con lo stesso
nome, passi il puntatore sull’icona o la selezioni con **Tab** per controllare gli
orari e le date di validità. **F2** nasconde l’etichetta mantenendo la selezione.
Prima di confermare l’eliminazione, verifichi la fascia o la versione indicata.
Le fatture esistenti non vengono ricalcolate.
Può modificare qualsiasi versione, anche la data di fine di una versione sostituita.

Il riquadro rimane aperto anche se ricarica la pagina o apre un link condiviso. Per chiuderlo, con
il cursore nel riquadro prema **Esc** o scelga **X**. Se lo ha aperto dall’elenco o dal confronto,
può anche usare **Indietro**. La selezione torna al comando di apertura anche se ha cambiato
versione. Se dopo un cambio di periodo il comando non è più presente, torna a **Validità per
periodo di fatturazione**. In modalità a colori forzati, un bordo evidenzia la tariffa selezionata
accanto al riquadro.

Durante la modifica, **Esc** chiude prima un calendario aperto, quindi annulla la modifica. Se ha
apportato modifiche, può continuare a modificarle o scartarle.

### Storico dei prezzi

Per le tariffe con **più versioni** apra **Cronologia** nel riquadro dei dettagli per vedere
l’evoluzione del prezzo.

- La linea è **a gradini**. Il prezzo rimane costante per l’intero periodo di validità e cambia di
  colpo alla data prevista. Una linea inclinata suggerirebbe un cambiamento graduale tra un
  gennaio e l’altro.
- HT e NT hanno **linee separate** che permettono di vedere se la differenza aumenta o diminuisce.
- Passando il puntatore sul grafico vede i prezzi salvati per le fasce con tre, quattro o cinque
  decimali, come nel riquadro dei dettagli (ad esempio `CHF 0.295/kWh`).
- **Lo sfondo rosso e l’interruzione della linea** indicano una lacuna tra due versioni della
  tariffa, visibile anche nell’elenco e nel confronto delle date. Per le tariffe percentuali lo
  sfondo rosso evidenzia anche i periodi in cui tutti i prezzi calcolati per le fasce sono pari a
  zero.
- Per una **tariffa percentuale** ogni linea indica il prezzo *effettivo* di una fascia, calcolato
  in base alle tariffe di rete in vigore in quel momento. Come precisa la nota sotto il titolo, il
  prezzo cambia al variare delle tariffe di rete anche se la percentuale rimane invariata. Con
  un’unica fascia compare una sola linea, come prima dell’introduzione delle fasce.

### Andamento dei prezzi

La cronologia riguarda **una sola tariffa**. Per seguire il prezzo complessivo per kWh nel tempo,
selezioni **Andamento dei prezzi**. Questa scheda di sola lettura somma le tariffe applicabili per
kWh secondo le stesse regole delle fatture.

![Andamento dei prezzi](../screenshots/07g-tariff-progression.png)

- **Un tipo di energia alla volta.** Scelga rete, energia locale o immissione. Il totale comprende
  energia, costi di rete, tributi e tariffe di misura solo per il tipo scelto. Gli accrediti per
  l’immissione hanno quindi una vista separata.
- **Una linea per fascia.** Il totale dipende dall’orario di consumo. Per ogni fascia (ad esempio
  *lun–ven 07:00–20:00* e *tutte le altre ore*) compare una linea a gradini distinta. Quando
  cambiano gli orari di una tariffa, la vecchia linea termina e ne inizia una nuova.
- **Netto e lordo.** Le viste disponibili dipendono dal trattamento IVA della comunità. Per un RCP
  *soggetto a IVA* può scegliere **IVA esclusa** o **IVA inclusa**. Per l’**immissione** il prezzo è
  identico nelle due viste perché è escluso dalla base imponibile del partecipante. Cambiano invece
  i canoni fissi imponibili. Il prezzo locale indica quanto paga il consumatore.

  Per un RCP *non soggetto che include l’IVA nei prezzi* può confrontare il **prezzo pubblicato**
  con il **prezzo fatturato**. L’IVA è inclusa solo nelle tariffe interessate (energia di rete,
  utilizzazione della rete, tributi e misurazione). Per un RCP *non soggetto a IVA* che fattura i
  prezzi così come inseriti compare un solo valore. Fa stato l’aliquota in vigore ogni giorno. Una
  sua variazione può quindi modificare i prezzi IVA inclusa anche se la tariffa resta invariata.
- **Prezzo in un dato giorno.** La tabella sotto il grafico scompone il prezzo della linea
  selezionata per il giorno scelto, con **totali parziali per categoria** e singole tariffe.
  Faccia clic sul grafico o scelga una linea per cambiare la selezione. Per una tariffa
  percentuale vede la percentuale e il prezzo di rete su cui è calcolata.
- **Le lacune sono segnalate.** Lo sfondo rosso indica un periodo in cui manca una versione
  valida tra due versioni di una categoria o non è possibile calcolare il prezzo di una tariffa.
  Sotto il grafico trova una spiegazione. In quel periodo il totale è **sottostimato**. Se una
  categoria inizia più tardi o è stata soppressa, non si tratta di una lacuna.
- **Per le tariffe dinamiche vale la media mensile.** Invece di fasce orarie, queste tariffe
  prevedono un prezzo per ogni quarto d’ora o per ogni ora. Il grafico mostra quindi per ogni
  linea la **media mensile dei prezzi recuperati**. La tabella del giorno lo precisa e indica
  quante ore del mese sono coperte. Se mancano alcuni prezzi, il mese viene segnalato e la media
  si basa sui dati disponibili. Un mese senza prezzi è segnalato ed escluso. Per una tariffa
  percentuale basata su un prezzo di rete dinamico si applica la percentuale a questa media.
  Un prezzo valido per un intero periodo, come il prezzo di mercato di riferimento trimestrale,
  vale per ogni mese del periodo. Se un prezzo non è ancora stato pubblicato, risulta mancante.
  Ad esempio, i dati dell’ultimo trimestre sono pubblicati alcune settimane dopo la fine del
  trimestre.
- **I costi fissi sono indicati separatamente.** I canoni mensili, annuali, per punto di misura
  e condivisi non dipendono dai kWh. Sono elencati sotto il grafico con la propria unità e non
  vengono sommati al prezzo dell’energia. Per i canoni condivisi vede l’importo dovuto
  dall’**intera comunità**, prima della ripartizione in parti uguali o in base al peso dei
  partecipanti.

L’URL conserva la vista selezionata e permette di condividerla tramite un link. L’intervallo di
date scelto si applica sia al grafico sia ai costi fissi.

### Rinominare una tariffa

Il nuovo nome si applica all’**intera tariffa**. Il nome collega infatti le diverse versioni.
Rinominarne una sola creerebbe due tariffe distinte. **Rinomina**, nella parte superiore del
riquadro dei dettagli, indica quante versioni saranno interessate.

### Duplicare una tariffa

Per creare una tariffa *distinta* a partire dai valori esistenti, scelga **Duplica** in alto nel
riquadro dei dettagli e inserisca un nuovo nome. L’originale resta invariato. Se cambiano i prezzi
della *stessa* tariffa, usi **Pianifica una modifica di prezzo**.

### Quale versione si applica in fattura

Per l’energia, openZEV sceglie la versione in vigore **al momento di ogni lettura**. Se il prezzo
cambia il 1° febbraio, la fattura del primo trimestre applica il vecchio prezzo in gennaio e
quello nuovo da febbraio.

Per tutti i canoni fissi, openZEV conta i mesi separatamente per ogni versione. Se il prezzo
cambia a metà mese, lo stesso mese può essere addebitato due volte, una volta per ciascun prezzo.
Per evitarlo, faccia entrare in vigore le modifiche il primo giorno del mese.

## Convalida delle tariffe

Quando si salva una tariffa, openZEV controlla:

| Verifica | Requisito |
| --- | --- |
| **Valido dal ≤ Valido al** | La data di fine non può precedere quella di inizio. |
| **Nessuna sovrapposizione a parità di nome** | Due tariffe con lo stesso nome non possono essere in vigore nello stesso giorno (si veda sotto). |
| **Una sola remunerazione di base in presenza di un premio** | Una tariffa con [premio legale](#immissione-con-premio-legale) può sovrapporsi a un supplemento di immissione, ma non a un’altra tariffa di immissione di base. |
| **Coerenza tra le versioni** | Tutte le versioni della stessa tariffa hanno in comune categoria, modalità di fatturazione e tipo di energia. |
| **Formato prezzo** | Numerico, fino a 5 decimali (ad esempio, `0.12345` CHF/kWh) |
| **Campi obbligatori** | Nome, tipo, periodo di validità, prezzi |

Se la convalida non riesce, legga il messaggio di errore, corregga i dati e riprovi.

### Applicazione simultanea di più tariffe

Più tariffe possono applicarsi contemporaneamente anche se hanno la stessa categoria, la stessa
modalità di fatturazione e lo stesso tipo di energia. Ecco un esempio tipico di un tariffario
svizzero.

```
Costi di rete
├─ Netznutzung Arbeit         0.09000 CHF/kWh
└─ Systemdienstleistung SDL   0.00750 CHF/kWh

Tributi
├─ Netzzuschlag               0.02300 CHF/kWh
└─ Kantonale Abgabe           0.00500 CHF/kWh
```

Le quattro tariffe si applicano contemporaneamente. Ciascuna figura su una riga separata della
fattura affinché i partecipanti vedano come si compone l’importo.

openZEV considera le tariffe con lo **stesso nome** come versioni di un’unica tariffa. Impedisce
le sovrapposizioni di date per evitare un doppio addebito per lo stesso giorno.

```
✗ Energia locale   2026-01-01 → (senza fine)  ← vecchia versione mai chiusa
  Energia locale   2026-04-01 → (senza fine)  ← nuova versione
    Si applicano entrambe. Ogni partecipante paga due volte.

✓ Energia locale   2026-01-01 → 2026-03-31    ← chiusa automaticamente
  Energia locale   2026-04-01 → (senza fine)
```

Usi **Pianifica una modifica di prezzo** per far terminare automaticamente la versione precedente.
Assegni nomi diversi alle singole componenti affinché i partecipanti possano riconoscerle in
fattura. La regola sulla remunerazione di base per l’immissione si applica anche a tariffe con
nomi diversi.

Le versioni con lo stesso nome devono avere **la stessa categoria, la stessa modalità di
fatturazione e lo stesso tipo di energia**. In caso di discordanza, openZEV rifiuta la versione e
indica il valore usato nelle altre. Se si tratta di una tariffa distinta, le assegni un altro
nome.

## Copia delle tariffe in un’altra comunità

Il trasferimento del RCP ha sostituito l’esportazione delle sole tariffe in JSON. Per trasferire
la struttura tariffaria in un’altra istanza, esporti il RCP selezionando **solo la sezione
Tariffe** e lo importi nell’altra istanza. Otterrà un nuovo RCP con i soli prezzi. Consulti
[Esportazione e importazione di un RCP](17-zev-transfer.md).

## Modifica e disattivazione delle tariffe

### Aggiornamento di una tariffa

Quando è disponibile la traduzione, i messaggi di errore delle tariffe e della pagina **Andamento
dei prezzi** compaiono nella lingua selezionata. Le fasce non valide sono indicate con il loro
numero. Se il salvataggio non riesce, i dati inseriti restano nel modulo.

Può modificare liberamente le tariffe **future**.

1. Selezioni la tariffa per aprire il riquadro dei dettagli.
2. Faccia clic su **Modifica** nella scheda della versione.
3. Adegui prezzi, fasce e date di validità.
4. Faccia clic su **Salva**.

Le modifiche si applicano **solo alle nuove fatture**. Le fatture esistenti mantengono le tariffe
originali.

**Modifica** riguarda una sola **versione**. Sotto il titolo *Correggi questa versione* vede il
nome della tariffa, il periodo di validità e un promemoria che le fatture esistenti non vengono
ricalcolate. Nel modulo mancano i campi comuni a tutte le versioni che identificano la tariffa.
Per cambiare il nome usi **Rinomina**. Per una categoria, una modalità di fatturazione o un tipo
di energia diversi, crei una tariffa separata. Il cursore si trova inizialmente nel primo campo.
In **Note** può inserire più righe.

> **I prezzi cambiano a partire da una certa data?** Usi **Pianifica una modifica di prezzo**.
> Modificare direttamente la versione *attuale* cambia il prezzo per tutto il suo periodo di
> validità. Una nuova versione conserva i prezzi precedenti e permette di fatturare correttamente
> ciascun periodo. Si veda [Versioni di una tariffa](#versioni-di-una-tariffa).

### Disattivazione di una tariffa

Per escludere la tariffa dalle fatture dei periodi successivi, indichi fino a quando è valida.

1. Selezioni la tariffa per aprire il riquadro dei dettagli.
2. Faccia clic su **Modifica** nella scheda della versione.
3. In **Valido al** inserisca la data odierna o l’ultimo giorno di applicazione della tariffa.
4. Faccia clic su **Salva**.

> **Importante:** Non elimini mai una tariffa. Indichi sempre la data di fine nel campo **Valido
> al** per garantire la tracciabilità delle fatture.

**Elimina questa versione** può lasciare un periodo scoperto e far mancare addebiti o accrediti.
Usi questa opzione solo per una versione creata per errore e mai usata per fatturare.

## Applicazione delle tariffe in fattura

Quando openZEV genera una fattura:

1. **Per ogni intervallo del periodo di fatturazione**, openZEV
   - identifica il tipo di energia (locale o di rete),
   - determina la tariffa in base alle date di validità,
   - individua la fascia tariffaria applicabile (HT o NT) in base all’orario,
   - moltiplica la quantità di energia per il prezzo.

2. **Per i costi fissi**, openZEV
   - conta i [mesi di partecipazione](#canone-fisso) per i canoni individuali,
   - conta i punti di misura assegnati e ripartisce i costi comuni per ogni mese fatturato.

3. **Per la fattura finale**, openZEV
   - somma tutte le voci,
   - applica l’IVA se prevista,
   - crea il PDF della fattura.

> Per i dettagli del calcolo consulti [Ripartizione
> dell’energia](08-billing-allocation-explained.md).

## Stampa della panoramica delle tariffe

Nella barra degli strumenti di **Tariffe**, scelga **Panoramica tariffe (PDF)** e poi **Valide a una
data…**. Scelga la data (è preselezionata quella odierna) per scaricare le tariffe valide quel giorno, raggruppate per categoria (Energia, Costi di rete,
Tributi, Tariffa di misura) nello stesso ordine delle posizioni in fattura.

Il confronto ElCom segue la data scelta per il download o l’invio alla
casella. Se scarica tutte le versioni, il confronto non le valuta singolarmente.

- Ogni fascia occupa una riga. Le diciture coincidono con quelle del contratto di partecipazione,
  comprese le indicazioni HT/NT, i mesi delle fasce stagionali e gli orari delle altre fasce.
- Per le **tariffe percentuali** compare una formula per fascia (ad esempio `18.00 % × 29.50
  ct/kWh`). Se ci sono più fasce orarie, i nomi seguono le stesse regole delle tariffe per kWh.
  Il calcolo usa le stesse tariffe di rete del contratto di partecipazione. Se la tariffa di rete
  comprende più fasce, una nota precisa che l’importo indicato è il prezzo di base. Il prezzo
  effettivo applicato a una singola lettura può essere diverso.
- Per ogni **canone condiviso** è indicata la ripartizione in parti uguali o in base al peso.
  L’importo si riferisce all’intera comunità, prima della ripartizione.
- Il documento indica il trattamento IVA del RCP. Con **IVA inclusa**, una nota precisa che i
  prezzi riportati sono netti e che l’IVA viene aggiunta in fattura. Il prezzo indicato differisce
  quindi da quello fatturato al partecipante.
- **Tutte le versioni, anche sostituite e future** include anche le versioni non in vigore oggi.
  Compaiono in grigio con l’intero periodo di validità al posto di «dal …». Per le tariffe
  percentuali scadute o future, i prezzi indicativi si basano sulle tariffe di rete alla data del
  documento.

Per una **data futura**, una tariffa dinamica non riporta alcun prezzo, perché i dati per quel giorno non
esistono ancora. Il documento spiega invece come funziona il prezzo dinamico. Lo stesso vale per i prezzi
percentuali e le quote fisse basati su una tariffa dinamica. Per i prezzi dell’anno prossimo scelga una
data di quell’anno.

Per spiegare ciò che i prezzi da soli non dicono, ad esempio che il gestore di rete ha unito più tariffe in
una, inserisca nella stessa finestra una **Nota sulla panoramica** (al massimo 1000 caratteri). Compare
sopra i prezzi, così come l’ha scritta, ed è salvata per la prossima panoramica, anche per una
[consegnata ai partecipanti](09-invoice-management.md#documenti-consegnati). La aggiorni o la cancelli quando
non è più valida. La panoramica con tutte le versioni non la riporta.

Solo i gestori e gli utenti con accesso in lettura della comunità e gli amministratori
possono scaricarla. I partecipanti trovano già queste informazioni nel contratto di partecipazione
o nella fattura.

## Costi una tantum

Le tariffe si applicano a costi ricorrenti. Per una spesa **una tantum**, ad esempio l’affrancatura
di un invio di fatture, una riparazione o una tassa unica, registri un **costo aggiuntivo**. Apra
**Fatturazione → Fatture**, scelga il periodo e scorra fino alla sezione **Costi aggiuntivi** sotto
le fatture. openZEV inserisce la spesa su una riga separata delle fatture interessate, alla voce
**Altri costi**.

![Costi aggiuntivi del periodo con avviso di blocco dopo l’approvazione di una fattura](../screenshots/08j-period-charges.png)

Il costo è registrato separatamente dalla fattura e **viene mantenuto anche dopo la rigenerazione**.
Ogni volta che rigenera la bozza, la voce ricompare.

### Aggiunta di un costo

Scelga **Aggiungi costi aggiuntivi** e compili i campi seguenti.

| Campo | Significato |
| --- | --- |
| **Descrizione** | Testo che compare in fattura, ad esempio *Spese postali, invio fatture di marzo* |
| **Importo totale (CHF)** | L’intero costo, maggiore di zero |
| **Data** | Determina chi paga (si veda sotto). Deve rientrare nel periodo selezionato |
| **Chi paga** | *Tutti i partecipanti* o *Partecipanti selezionati* |
| **Ripartizione** | *In parti uguali* o *In base al peso* ([peso di ripartizione](03-participant-management.md#peso-di-ripartizione) dei partecipanti). Compare solo se pagano più persone |
| **IVA** | *Imponibile* o *Partita di giro* (si veda sotto) |

Sotto il modulo, la tabella **Chi paga cosa** mostra la quota di ogni partecipante prima del
salvataggio. Il calcolo si aggiorna in tempo reale ed è identico a quello usato per la fattura.

### Quale data fa stato

Il costo figura nella fattura del periodo in cui cade la **data** indicata. Lo sostengono i
partecipanti che facevano parte della comunità **in quella data**. Chi ha aderito dopo o è uscito
prima non paga. La ripartizione è la stessa sia per una singola fattura sia per la generazione in
blocco.

Se tra **Tutti i partecipanti** figura una persona la cui partecipazione è stata
[archiviata](03-participant-management.md#rimozione-dei-dati-di-contatto-dopo-luscita), openZEV
blocca il nuovo addebito. Scelga **Partecipanti selezionati** se il costo riguarda altri
partecipanti. Per le spese già registrate rimane valida la ripartizione originale.

### Arrotondamento

Come per i [canoni condivisi](#canoni-condivisi), ogni quota è arrotondata separatamente al
centesimo. Dividendo CHF 10.00 tra tre persone si fatturano CHF 3.33 a testa, ossia CHF 9.99 in
totale. Il modulo segnala se per effetto dell’arrotondamento si fattura un po’ meno o un po’ più del
totale. Le quote arrotondate a zero sono omesse.

### IVA

| Trattamento | Quando usarlo | Effetto per una comunità soggetta a IVA |
| --- | --- | --- |
| **Imponibile** (predefinito) | Prestazione o spesa propria | L’importo rientra nella base imponibile e si aggiunge l’IVA |
| **Partita di giro** | Spesa sostenuta in nome e per conto del partecipante, indicata separatamente e rifatturata al prezzo di costo | Non si aggiunge l’IVA |

> Prima di scegliere **Partita di giro**, verifichi con il suo consulente fiscale se la spesa
> soddisfa i requisiti. openZEV applica la sua scelta senza verificarne la conformità fiscale.

Se la comunità non è soggetta a IVA, anche quando include l’IVA nei prezzi, il costo viene fatturato
per l’importo inserito.

### Modifica ed eliminazione

Può modificare o eliminare un costo dal menu delle azioni della riga. Le bozze che lo contengono
mantengono la voce precedente fino alla rigenerazione. La
[Panoramica](09-invoice-management.md#attività-di-fatturazione-per-periodo-panoramica) elenca le
bozze interessate nel passo **Costi aggiuntivi**.

### Blocco del periodo alla prima approvazione

Non appena **una sola fattura** del periodo è approvata, inviata o pagata, i costi del periodo sono
**bloccati**. Le fatture annullate non contano. Non è più possibile aggiungere, modificare o
eliminare costi. Al posto del pulsante **Aggiungi costi aggiuntivi** compare un avviso. Il blocco
vale per tutta la comunità, anche per chi non sostiene la spesa. Tutte le fatture del periodo si
basano così sullo stesso elenco di costi. Per modifiche successive [corregga la fattura
pagata](09-invoice-management.md#correzione-di-una-fattura-pagata-con-una-nota-di-credito) oppure
registri il costo in un periodo successivo.

Registri tutti i costi **prima** di approvare la prima fattura del periodo, poi rigeneri le bozze.

I costi aggiuntivi sono inclusi nell’[archivio di esportazione del RCP](17-zev-transfer.md) e nei
backup.

## Consigli sulle tariffe

**Usi nomi coerenti** per facilitare la ricerca delle tariffe.

- ❌ Poco chiari — `Tariff1`, `FeeX`, `new_rate`
- ✓ Descrittivi — `Local Energy HT 2026-Q2`, `Grid Energy 2026`, `Fixed Fees Monthly`

**Pianifichi per tempo.** Crei le tariffe stagionali prima dell’inizio della stagione.

**Verifichi i risultati sulle bozze.** Generi fatture di prova prima di rendere definitive le
tariffe.

**Controlli le tariffe ogni trimestre.** Verifichi che rispecchino i costi effettivi del RCP.

## Passi successivi

- [Analisi dei dati di misura](06-metering-analysis.md)
- [Ripartizione dell’energia](08-billing-allocation-explained.md)
- [Costi una tantum](#costi-una-tantum)
- [Gestione delle fatture](09-invoice-management.md)

## Diagnostica dell’importazione

Gli avvisi di importazione più comuni compaiono nella lingua selezionata per l’interfaccia. Apra
**Dettagli tecnici** per le informazioni più specifiche, che possono essere ancora in inglese.
