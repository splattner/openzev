# Gestione dei partecipanti

## Chi è un partecipante?

Un **partecipante** è una persona o un’organizzazione che consuma o produce energia in una comunità.
Le assegnazioni dei contatori determinano quali letture rientrano nella sua fattura.

![Elenco dei partecipanti con i dettagli delle assegnazioni dei contatori e dei contratti emessi](../screenshots/03-participants.png)

## Aggiunta di un partecipante

Se gestisce la comunità, apra **Partecipanti** nella comunità interessata. Se l’elenco non si
carica, selezioni **Riprova**. In caso di errore durante l’aggiornamento, la selezione e la bozza
restano invariate.

![Modulo per la registrazione di un’organizzazione](../screenshots/03c-participant-organisation.png)

Salvi le modifiche prima di cambiare comunità. Se cambia comunità o perde i diritti di scrittura, i
moduli e le finestre di conferma si chiudono. Un salvataggio in corso può concludersi nella comunità
di origine senza chiudere una nuova bozza aperta altrove.

1. Faccia clic su **Nuovo partecipante** o, se l’elenco è vuoto, su **Crea primo partecipante**.
2. Inserisca i dati del partecipante.
   - **Tipo** — **Persona** o **Organizzazione** (ad esempio una società o un’associazione). Per
     un’organizzazione la fattura è intestata al **Nome dell’organizzazione**. In questo caso il
     nome e il cognome si riferiscono alla persona di contatto e sono facoltativi.
   - **Titolo** (facoltativo), **Nome** e **Cognome** (obbligatori per una persona).
   - **Seconda riga del nome** (facoltativa) — un altro componente dell’economia domestica oppure
     «c/o …». Compare sotto il nome nelle fatture, nei contratti e nella QR-fattura.
   - **E-mail** (obbligatoria) — indirizzo a cui inviare i link di invito e le e-mail di fatturazione.
   - **Telefono** (opzionale)
   - **Indirizzo** — indirizzo postale, NPA e località per la fattura. L’indirizzo di fatturazione
     può essere diverso da quello dell’[edificio](04-metering-points.md#edifici) in cui si trovano i
     contatori. Se per un edificio della comunità è già registrato un indirizzo, **Copia l’indirizzo
     da un edificio** permette di riprenderlo.
   - **Note** (facoltative, per uso interno).

3. Imposti il **Periodo di validità**.
   - **Valido dal** — data di entrata del partecipante. Il modulo propone la data odierna.
   - **Valido al** — data di uscita. Lasci vuoto il campo se la partecipazione continua.

   > **Suggerimento.** Le date di validità limitano la fatturazione al periodo di partecipazione.

4. Imposti il **Peso di ripartizione** oppure lasci vuoto il campo per usare il valore predefinito
   `1`. Consulti [Peso di ripartizione](#peso-di-ripartizione).
5. Faccia clic su **Salva partecipante**.

Se la persona o l’organizzazione fa già parte della comunità, con **Stessa persona o
organizzazione di** in alto nel modulo può aggiungere una seconda partecipazione, ad esempio in
caso di trasloco in un altro appartamento della comunità. Le due partecipazioni condividono nome,
recapiti e indirizzo. Se modifica questi dati in una scheda, la modifica vale per tutte le
partecipazioni della stessa persona o organizzazione.

Con **Qualcuno di nuovo** ritrova i dati di contatto già inseriti.

Il partecipante viene aggiunto all’elenco. Ogni riga mostra nome, ruoli, recapiti, indirizzo, date
di partecipazione e quattro icone di stato. Per **E-mail**, **Indirizzo** e **Punto di misura**
compare un segno di spunta verde se il dato è presente e un simbolo rosso se manca. Per **Invito**
compare un segno di spunta quando il partecipante ha utilizzato il link di invito (si veda sotto).

La dicitura **Da verificare** indica che manca un indirizzo e-mail, un indirizzo postale o un punto
di misura. Se ha diritti di scrittura, selezioni l’avviso sottolineato per aggiungere il dato
mancante.

Le schede sopra l’elenco indicano il numero di righe e permettono di filtrarle. Può scegliere
**Attuali e futuri** (impostazione predefinita), **Da verificare**, **Senza punto di misura** o
**Terminata**. Le partecipazioni concluse compaiono solo in **Terminata**. Per tornare all’elenco
iniziale, selezioni di nuovo la scheda attiva oppure scelga **Attuali e futuri**.

Se una persona ha più partecipazioni, nelle righe con un solo contatore compare sotto il nome
anche l’ubicazione o l’ID del contatore. Può così distinguere, ad esempio, l’appartamento dal
posteggio fatturato separatamente.

Nella scheda selezionata può cercare per nome, e-mail, indirizzo postale o dicitura del contatore
visibile sulla riga. Può inserire località e cognome in qualsiasi ordine, con o senza accenti. Se
solo un’altra scheda contiene risultati, scelga **Mostra terminati** o **Mostra i partecipanti
attuali e futuri** per mantenere la ricerca. **Cancella filtri** ripristina l’elenco iniziale
oppure apre **Terminata** se tutte le partecipazioni sono concluse.

## Importazione di partecipanti da un file CSV

I gestori e gli amministratori possono aggiungere fino a 100 partecipanti alla volta.

1. In **Partecipanti** verifichi il nome della comunità e scelga **Importa CSV**.
2. Scelga **Scarica CSV di esempio** e sostituisca le righe di esempio. Mantenga i nomi delle
   colonne. Può eliminare le colonne facoltative che non le servono. Se una colonna non ha
   un’intestazione, tutte le sue celle devono essere vuote.
3. Selezioni il file e scelga **Anteprima**. In questa fase non viene creato alcun partecipante.
   Le righe con errori compaiono per prime. Le date hanno lo stesso formato dell’elenco dei
   partecipanti. Corregga eventuali errori nel file e lo selezioni di nuovo.
4. Verifichi gli indirizzi e-mail. Chi ha già un account con uno di questi indirizzi avrà accesso
   alla relativa partecipazione. Spunti la casella e scelga **Crea partecipanti** entro 15 minuti.

| Colonne | Dati da inserire |
|---|---|
| `email`, `valid_from` | Obbligatori. Per le date usi il formato `2026-01-31` o `31.01.2026`. |
| `kind`, `last_name`, `first_name`, `organisation_name` | Per una persona è obbligatorio `last_name`. Per un’organizzazione inserisca `organisation` in `kind` e compili `organisation_name`. In questo caso il cognome e il nome si riferiscono alla persona di contatto. |
| `valid_to` | Data di fine facoltativa. Lasci vuoto il campo se la partecipazione è a tempo indeterminato. |
| `title`, `name_addition` | Titolo (`mr`, `mrs`, `ms`, `dr` o `prof`) e seconda riga del nome, entrambi facoltativi. |
| `phone`, `address_line1`, `address_line2`, `postal_code`, `city`, `notes` | Dati di contatto, indirizzo di fatturazione e note interne facoltativi. |

Per `kind` e `title` non si distingue tra maiuscole e minuscole. Può quindi scrivere, ad esempio,
`Person` e `Dr`.

In Excel formatti come testo i numeri di telefono e i numeri postali di avviamento per conservare
gli zeri iniziali. Salvi il file come **CSV UTF-8**. La dimensione massima è di 256 KiB.

openZEV importa tutte le righe o nessuna. Per i nuovi indirizzi crea un account senza password
e non invia inviti. Se un indirizzo appartiene a un account con accesso indipendente,
l’importazione deve essere eseguita da un amministratore.

Nella stessa comunità la combinazione di indirizzo e-mail e data di inizio deve essere univoca.
Per aggiungere una seconda partecipazione usi **Nuovo partecipante** e **Stessa persona o
organizzazione di**. Se la connessione si interrompe, verifichi l’elenco prima di riprovare.
Infine [assegni i punti di misura](04-metering-points.md) e
[invii i link di benvenuto](#e-mail-di-benvenuto).

## Esportazione dei dati di un partecipante

Gli amministratori e i gestori possono preparare un archivio ZIP per una singola partecipazione.
Se la comunità è disattivata, possono farlo solo gli amministratori. Per scaricare lo ZIP deve
usare lo stesso account e disporre ancora dell’autorizzazione necessaria. Se le serve lo ZIP di un
ex partecipante, lo scarichi prima di [rimuovere i dati di
contatto](#rimozione-dei-dati-di-contatto-dopo-luscita).

1. In **Partecipanti**, controlli le date di partecipazione. Per un ex partecipante apra
   **Terminata**.
2. Scelga **Altro** (⋯) → **Esporta i dati del partecipante** → **Prepara ZIP**. Riapra lo stesso
   menu per verificare lo stato di avanzamento.
3. Scelga **Scarica ZIP** prima della scadenza indicata (24 ore per impostazione predefinita). Se
   i dati sono cambiati, prepari un nuovo archivio.
4. Consulti **manifest.json** per verificare quali campi e documenti sono stati omessi. Verifichi
   l’identità del destinatario e controlli le note e i PDF prima di trasmettere i file in modo
   sicuro.

Se le assegnazioni si sovrappongono, corregga le date in **Punti di misura**. Per le letture
non valide, in **Misure** selezioni il punto di misura del partecipante e il periodo. Scelga
**Scarica le letture (CSV)** per controllare le marche temporali, gli intervalli e le direzioni.
Dopo la correzione torni alla stessa partecipazione e scelga **Prepara nuovo ZIP**.

Lo ZIP esclude i dati dell’account e di accesso. Verifichi separatamente se la richiesta comprende
anche questi dati. Le letture riguardano solo i periodi di assegnazione personale. Per i dettagli
consulti il [contenuto
dell’archivio](https://github.com/splattner/openzev/blob/main/docs/specs/2026-12-participant-data-export.md).

### Verifica delle assegnazioni e dei contratti emessi

Selezioni la freccia o faccia clic sull’indirizzo nella riga del partecipante. In **Assegnazioni
dei contatori** vede le date di ogni assegnazione, con l’ID e l’ubicazione attuali del contatore.
Selezioni l’ID per cercarlo in **Punti di misura**.

In **Contratti emessi** trova il numero del documento, la versione e la data. Chiunque abbia
accesso alla pagina può scaricare il PDF originale senza emettere una nuova versione né inviare
nulla al partecipante.

## Accesso del partecipante all’account

I partecipanti possono vedere le proprie letture, scaricare le fatture ricevute e modificare il
profilo del proprio account. Un link per partecipanti da solo non consente di accedere ai dati
altrui o alle impostazioni della comunità, modificare le tariffe o generare fatture.

I nuovi partecipanti ricevono un account. Per gli **account riservati ai partecipanti** usi il menu
**⋯** sulla riga del partecipante per gestire il link di invito. L’invito è facoltativo per la
consegna delle fatture.

- **Invia link di invito** richiede un indirizzo e-mail. **Copia link di invito** funziona anche
  senza indirizzo.
- Se invia di nuovo il link o lo copia, viene riutilizzato lo stesso link per un massimo di 30
  giorni. Un link scaduto viene sostituito automaticamente.
- **Revoca link di invito** richiede una conferma e invalida subito il link. L’account rimane
  invariato.

Condivida l’invito completo solo con il partecipante. Copi anche la parte dopo il simbolo `#`.
openZEV la rimuove dalla barra degli indirizzi all’apertura. Per accedere di nuovo usi l’invito
originale.

L’icona **Invito** indica lo stato dell’invito (*Non invitato*, *Invitato* con scadenza, *Link
d’invito usato*, *Scaduto* o *Revocato*). La pagina di invito mostra l’[informativa sulla
privacy](14-admin-console.md#privacy) del gestore. Dopo l’accesso diretto scelga **Apri il mio
account** per continuare. I partecipanti possono impostare una password in **Account → Sicurezza**.
In questo modo il link di invito viene revocato. Le successive modifiche dei dati del partecipante e
i link di accesso non cancellano la password scelta. Se una versione precedente l’ha cancellata, il
partecipante deve impostarne una nuova. I gestori aggiornano l’indirizzo e-mail nella scheda del
partecipante.

Gli [account con accesso
indipendente](11-roles-and-permissions.md#concedere-a-un-partecipante-un-accesso-indipendente) usano
il consueto metodo di accesso. Per questi account non è possibile inviare o copiare un link di
invito.

Con **Collega esistente** gli amministratori possono collegare un account privo di diritti di
amministratore, anche se già in uso in un’altra comunità. **Scollega** revoca anche il vecchio
link di invito. In **Piattaforma → Account** sono elencate le comunità di ciascun account.

Se non riesce a inviare o copiare un link perché nel frattempo sono cambiati i dati del
partecipante, aggiorni l’elenco e riprovi. Se il partecipante è stato rimosso, non comparirà più
nell’elenco.

Se non è possibile scollegare l’account, riceve una notifica di errore anche se ha già chiuso la
finestra di conferma. Per riprovare scelga nuovamente **Scollega**.

Nell’elenco vede anche i ruoli attuali del partecipante nella comunità. L’**Emittente** emette le
fatture e i contratti. Il **Rappresentante** cura i rapporti con il gestore di rete. Il terzo
ruolo è **Proprietario del fondo**. La riga dell’emittente compare per prima.

### Password dimenticata da un partecipante

**Per e-mail.** Per un account attivo con password o accesso indipendente scelga **Password
dimenticata?**. Chi ha un accesso indipendente può usare il [link per reimpostare la
password](12-troubleshooting.md#password-dimenticata) anche se non ha ancora impostato una prima
password. Il link è valido per un’ora e si può usare una sola volta. La reimpostazione chiude tutte
le sessioni del partecipante, che dovrà accedere di nuovo con la nuova password e l’eventuale
secondo fattore.

**Tramite un link per partecipanti.** Per gli account riservati ai partecipanti, invii o copi un
link di invito dal menu **⋯**. Se disponibile, il partecipante può anche richiedere un link di
accesso tramite il [codice QR sulla
fattura](02-zev-setup.md#accesso-del-partecipante-tramite-fattura). Dopo l’accesso e l’eventuale
verifica a due fattori ha **15 minuti** per reimpostare una password esistente in **Account →
Sicurezza → Reimposta password**. Trascorso questo tempo deve accedere di nuovo tramite un link per
partecipanti. La reimpostazione mantiene aperta la sessione sul dispositivo in uso e chiude quelle
sugli altri dispositivi.

Se un amministratore ha richiesto un cambio di password, l’accesso tramite un link per
partecipanti cancella la vecchia password. Scelga **Imposta password** in **Account →
Sicurezza**. Imposti la prima password o passkey entro 15 minuti dall’accesso tramite link.

Entrambi i metodi revocano i link di invito e i link di accesso richiesti tramite fattura ancora
validi in tutte le comunità dell’account. Per l’accesso esterno o il recupero senza e-mail,
consulti [Ruoli e autorizzazioni](11-roles-and-permissions.md#un-utente-non-riesce-ad-accedere).

### Concedere un accesso indipendente

Le credenziali create tramite un link per partecipanti non bastano per l’accesso indipendente.
Quando concede diritti di gestione o di consultazione, openZEV invia un invito, salvo se la
persona dispone già di un accesso indipendente. Per la procedura e gli effetti dell’aggiornamento
consulti [Concessione e recupero dell’accesso
indipendente](11-roles-and-permissions.md#concedere-a-un-partecipante-un-accesso-indipendente).

## Contratto di partecipazione

Se ha diritti di modifica, con **PDF contratto** emette e scarica il contratto di partecipazione.
openZEV usa i dati del partecipante, le tariffe e le impostazioni del RCP, comprese le note
contrattuali nella scheda **Documenti ed e-mail**. Se il contenuto cambia, al prossimo download
viene emessa una nuova versione numerata. Altrimenti riceve il PDF esistente.

Se ha scelto un gestore dall’elenco e inserito il codice postale
dell’allacciamento, **PDF contratto** apre prima il [confronto ElCom](07-tariff-configuration.md#confrontare-un-prezzo-con-elcom).
Chiudere l’anteprima non crea una nuova versione. Un contratto già emesso
può mantenere i prezzi originali anche dopo un cambio di tariffa.

Per chi ha accesso in lettura e per le partecipazioni archiviate, **PDF contratto** scarica
l’ultima versione emessa. Per recuperare una versione specifica, espanda la riga e consulti
[Contratti emessi](#verifica-delle-assegnazioni-e-dei-contratti-emessi).

## Modifica dei dati di un partecipante

1. Apra **Partecipanti**.
2. Faccia clic sul nome del partecipante o scelga **Modifica** nel menu **⋯**.
3. Aggiorni i campi interessati.
4. Faccia clic su **Salva partecipante**.

Nome, recapiti e indirizzo appartengono alla persona o all’organizzazione. Se ha più
partecipazioni, ogni modifica si applica a tutte.

### Aggiornamento dei periodi di validità

- **Partecipazione in corso** — lasci vuoto il campo **Valido al**.
- **Fine della partecipazione** — in **Valido al** inserisca l’ultimo giorno di partecipazione.

Entrambe le date sono incluse. La data **Valido al** non può precedere **Valido dal**. Se in una
vecchia scheda le date sono invertite, il partecipante viene escluso dalla fatturazione in blocco.
Corregga le date prima di generare le fatture.

> **Importante:** La modifica delle date di validità lascia invariate le fatture esistenti. Se
> rigenera una **bozza**, openZEV la ricalcola con le nuove date. Le fatture approvate, inviate o
> pagate rimangono invariate.

## Peso di ripartizione

Il **Peso di ripartizione** determina la quota di spesa a carico di ciascun partecipante. Si
applica nei casi seguenti.

- Per i [punti di misura delle parti
  comuni](04-metering-points.md#punti-di-misura-comuni-parti-comuni) si applica sempre.
- Per i canoni condivisi si applica se la chiave di ripartizione è impostata su *In base al peso*
  (si veda [Configurazione delle
  tariffe](07-tariff-configuration.md#ripartizione-di-un-canone-condiviso)).

![Peso di ripartizione nel modulo del partecipante](../screenshots/03b-participant-allocation-weight.png)

Il peso è un **valore relativo**, senza unità. Ad esempio, con i pesi `1`, `1` e `2`, il terzo
partecipante paga il doppio di ciascuno degli altri due. Le quote sono quindi del 25%, 25% e 50%.
I pesi `10`, `10` e `20` danno lo stesso risultato. La somma dei pesi è libera.

> **Peso di ripartizione e quota di valore.** Il peso di ripartizione è un semplice numero. openZEV
> non gli attribuisce il valore giuridico di una quota di valore (*Wertquote*) ai sensi dell’art.
> 712e CC. Se la comunità ha deciso di ripartire le spese delle parti comuni secondo tali quote, può
> inserirle come pesi.

Il valore predefinito è `1`. Se lascia vuoto il campo per ogni nuovo partecipante, i costi
comuni vengono ripartiti in parti uguali.

La colonna **Peso di ripartizione** indica la quota odierna di ogni partecipante attivo e, sotto
la percentuale, il suo peso e il peso totale. Ad esempio, se i tre partecipanti hanno pesi `1`,
`1` e `2`, nelle prime due righe compare `25 %` sopra `1 / 4`.

Il calcolo comprende le partecipazioni valide alla data odierna secondo l’ora svizzera, inclusi il
primo e l’ultimo giorno. Per le partecipazioni concluse o future compare `–` sopra il peso.
La ricerca e i filtri non influiscono sul totale.

Le quote in fattura possono differire. Per l’energia delle parti comuni conta chi partecipa alla
data di ogni lettura. Per i costi fissi condivisi si verifica invece chi è tenuto a contribuire
in ciascun mese fatturato.

### Scelta dei pesi

La comunità può concordare ad esempio uno dei criteri seguenti.

| Criterio | Esempi di pesi |
| --- | --- |
| Ripartizione in parti uguali (predefinita) | `1` per tutti |
| Superficie (m²) | `85`, `120`, `64` |
| Numero di locali | `2.5`, `4.5`, `3.5` |
| Quota di valore concordata | `142`, `210`, `98` |

Applichi il criterio previsto dal regolamento della sua comunità. Può definire un solo peso per
partecipante. Non può quindi ripartire i costi dell’ascensore secondo le quote di valore e quelli
della lavanderia secondo la superficie.

> **Effetto retroattivo in caso di rigenerazione.** La modifica del peso lascia invariate le fatture
> già inviate. Se però rigenera una **bozza** per un periodo passato, openZEV la ricalcola con il
> *nuovo* peso. Concordi i pesi prima di iniziare la fatturazione.

## Punti di misura del partecipante

Nella pagina **Punti di misura** assegni i punti ai partecipanti indicando per ogni assegnazione
il periodo di validità. Per un partecipante senza punti di misura compare **Da verificare**.
Consulti [Punti di misura](04-metering-points.md).

## Mappa

La mappa mostra gli [edifici](04-metering-points.md#edifici) della comunità. Per impostazione
predefinita è disattivata. Un amministratore può attivarla in **Piattaforma → Impostazioni →
Funzioni**. Se la mappa è attiva, ogni volta che aggiunge o modifica l’indirizzo di un edificio,
openZEV ne cerca il perimetro su OpenStreetMap. Gli indirizzi di fatturazione dei partecipanti non vengono
mai inviati. Consulti [Privacy](14-admin-console.md#privacy) per i dati condivisi con servizi
esterni.

- Faccia clic sul perimetro per vedere nome, indirizzo e partecipanti a cui sono attualmente
  assegnati i contatori dell’edificio (oppure «Nessun partecipante ha contatori qui»). Due edifici
  nella stessa posizione hanno un solo contorno.
- Se manca l’indirizzo o se è incompleto o errato e non può essere localizzato, l’edificio non
  compare sulla mappa. Una nota sotto la mappa indica quanti edifici non sono visualizzati. Per
  ora non è possibile posizionarli manualmente.
- Dopo il salvataggio di un indirizzo nuovo o modificato, la ricerca della posizione avviene in
  background e può richiedere un po’ di tempo. Se il nuovo edificio non compare ancora, aggiorni
  la pagina.

Se la mappa non viene caricata, può comunque gestire i partecipanti. Usi **Riprova** se disponibile,
oppure salvi il suo lavoro e ricarichi la pagina.

## Rimozione di un partecipante

Quando una persona lascia la comunità, **indichi la fine della partecipazione e conservi la
scheda**.

1. Apra **Partecipanti**.
2. Faccia clic sul nome del partecipante o scelga **Modifica** nel menu **⋯**.
3. In **Valido al** inserisca l’ultimo giorno di partecipazione.
4. Faccia clic su **Salva partecipante**.

Le fatture e i dati storici restano invariati. Per i periodi di fatturazione successivi alla data
**Valido al**, il partecipante è escluso dalla fatturazione.

Indichi anche la fine delle relative assegnazioni in **Punti di misura**. Al termine della
partecipazione l’ex partecipante conserva l’accesso ai documenti già ricevuti.

### Eliminazione di una voce inserita per errore

Usi **⋯ → Elimina** solo per una voce creata per errore. L’operazione elimina definitivamente la
partecipazione e conserva il contatto e l’account di accesso.

openZEV impedisce l’eliminazione in presenza di fatture (anche bozze o fatture annullate),
crediti, assegnazioni di contatori, fonti di dati energetici personali, contratti emessi o
documenti ricevuti. Anche un costo aggiuntivo impedisce l’eliminazione se è attribuito al
partecipante o se riguarda tutti i partecipanti in una data compresa nel suo periodo di
partecipazione.

### Rimozione dei dati di contatto dopo l’uscita

I gestori e gli amministratori della piattaforma possono rimuovere i dati di contatto di chi ha
terminato la partecipazione. **L’operazione è irreversibile.** Per questa partecipazione non sarà
più possibile emettere fatture o modificare le assegnazioni. [Alcuni documenti permettono ancora
di identificare la persona](#conservazione-dei-dati-dei-partecipanti).

1. Attenda il giorno successivo alla data **Valido al**. Faccia terminare tutte le assegnazioni
   entro il periodo di partecipazione.
2. Concluda la fatturazione. Le fatture pagate devono coprire le assegnazioni individuali e
   condivise dei contatori e i canoni ricorrenti. Se elimina una bozza, le date corrispondenti
   restano scoperte. openZEV deduce gli accrediti ancora disponibili dalla fattura finale.
   Se rimane un saldo a favore del partecipante, glielo versi e [registri il
   rimborso](09-invoice-management.md#rimborso-di-una-nota-di-credito).
3. Verifichi i [costi una tantum](07-tariff-configuration.md#costi-una-tantum). Una quota
   arrotondata a CHF 0.00 non richiede una fattura. Per ogni quota positiva deve invece esistere
   una voce verificabile in una fattura pagata. Le fatture meno recenti possono essere prive del
   collegamento al costo originale. In mancanza di questo riscontro la rimozione può rimanere
   bloccata a tempo indeterminato. Conservi la partecipazione e verifichi la documentazione.
   Non fatturi di nuovo la stessa quota.
4. Trasferisca gli eventuali ruoli di emittente o rappresentante legati alla partecipazione.
5. Apra **Partecipanti → Terminata** e scelga **⋯ → Rimuovi i dati di contatto**. Legga l’avviso,
   digiti il nome visualizzato e confermi.

Sulla riga compaiono **Archiviata**, una data e un identificativo breve. openZEV cancella le note
sulla partecipazione, scollega l’account e revoca i link di invito e di accesso alle fatture.
Vengono scollegate anche le fonti di dati energetici personali. Terminano i diritti di accesso
legati a questa partecipazione, compreso l’accesso ai documenti ricevuti. Restano validi gli altri
ruoli, le autorizzazioni separate e le altre partecipazioni.

openZEV annulla le richieste di archivi ZIP in sospeso per questa partecipazione e blocca nuove
richieste e download, anche da parte degli amministratori. Una volta salvata la modifica, elimina
gli archivi già pronti e ripete i tentativi di eliminazione non riusciti. I download già in corso
possono giungere a termine.

## Comunicazione con i partecipanti

### E-mail di benvenuto

Scelga **Invia link di invito** nel menu **⋯** del partecipante per inviargli l’invito per e-mail.
L’aggiunta di un partecipante non comporta alcun invio automatico. L’amministratore gestisce il
modello del messaggio. Si veda [Configurazione della posta elettronica](10-email-configuration.md).

### Invio delle fatture per e-mail

Quando invia una fattura (stato **Inviata**), il partecipante riceve un’e-mail con la fattura in
formato PDF. Quando la contrassegna come pagata, il sistema non invia alcuna e-mail. La frequenza
di emissione dipende dall’[intervallo di fatturazione](02-zev-setup.md#intervallo-di-fatturazione)
del RCP.

## Conservazione dei dati dei partecipanti

Prima di rispondere a una richiesta di cancellazione dei dati personali, verifichi quali dati
restano disponibili.

- Se il contatto serve solo per questa partecipazione, openZEV sostituisce il nome, l’indirizzo e
  gli altri recapiti con un identificativo e cancella le note del contatto. Se il contatto è usato
  anche per un’altra partecipazione, un ruolo con date di validità o un collegamento separato a un
  account, openZEV conserva il contatto condiviso e assegna a questa partecipazione un
  identificativo sostitutivo. L’account di accesso e i relativi dati rimangono invariati.
- Le date di partecipazione, i pesi, le assegnazioni e le letture dei contatori permettono di
  ricostruire i calcoli precedenti. Fatture, note di credito, pagamenti e dati del destinatario
  assicurano la tracciabilità contabile.
- I PDF emessi, i contratti, i documenti consegnati e i relativi titoli restano invariati e
  possono ancora identificare la persona. Il personale autorizzato continua ad avervi accesso.
- Il registro di audit indica chi ha eseguito l’operazione e quando. Registri precedenti,
  messaggi, esportazioni annuali, backup e copie già scaricate o inviate possono ancora contenere
  nomi.

openZEV non stabilisce quali dati occorre conservare né per quanto tempo. Esamini i dati rimanenti
e gli eventuali diritti di accesso separati secondo le disposizioni della sua organizzazione.

## Risoluzione dei problemi

**Il partecipante non riesce ad accedere**

- Verifichi l’indirizzo e-mail del partecipante, che serve da nome di accesso.
- Passi il puntatore sull’icona **Invito** nella colonna **Stato**. Se il link è scaduto o
  revocato, ne invii uno nuovo.
- Se il partecipante ha dimenticato la password, consulti la [procedura di
  recupero](#password-dimenticata-da-un-partecipante).

**Le fatture del partecipante sono errate**

- Controlli il periodo di partecipazione (**Valido dal** e **Valido al**).
- Verifichi che i punti di misura siano assegnati correttamente.
- Consulti [Analisi dei dati di misura](06-metering-analysis.md) per verificare la qualità dei
  dati.

## Passi successivi

- [Punti di misura](04-metering-points.md)
- [Importazione dei dati di misura](05-metering-import.md)
- [Ripartizione dell’energia](08-billing-allocation-explained.md)
