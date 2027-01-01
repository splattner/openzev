# Configurazione del RCP

![Impostazioni del RCP](../screenshots/06-zev-settings.png)

## Che cos’è un RCP?

In un raggruppamento ai fini del consumo proprio (RCP) i partecipanti condividono l’energia
prodotta sul posto. Per ogni intervallo di misura openZEV [ripartisce l’energia
locale](08-billing-allocation-explained.md) in proporzione al consumo di ciascuno.

Può gestire più RCP, ciascuno con i propri partecipanti, punti di misura, tariffe e periodi di
fatturazione.

La differenza tra i due tipi di RCP riguarda l’allacciamento alla rete.
- **RCP** (*ZEV* in tedesco) — i partecipanti hanno un allacciamento comune.
- **RCPv** (*vZEV* in tedesco) — i partecipanti mantengono i propri allacciamenti. Il gestore di
  rete li raggruppa virtualmente tramite i suoi contatori.

## Creazione di un RCP

Ci sono due modi per creare un RCP:

### Opzione A. Registrazione autonoma

I nuovi utenti possono registrarsi e creare il loro RCP senza il coinvolgimento dell’amministratore.

**Passo 1. Registrazione dalla pagina di accesso**

1. Nella pagina di accesso selezioni **Crea account**.
2. Inserisca il suo **Indirizzo e-mail**. È il suo nome di accesso.
3. Selezioni **Richiedi il link di verifica**.

La finestra di dialogo mostra la stessa conferma per tutte le richieste accettate.
L’e-mail può impiegare qualche minuto ad arrivare. Per una
registrazione in sospeso è possibile ricevere un nuovo link. Di norma openZEV invia al massimo un
link per indirizzo ogni 15 minuti. Gli account già attivi non ricevono l’e-mail di registrazione.

Il pulsante **Crea account** compare solo se la registrazione autonoma è attiva. Un amministratore
può disattivarla in **Piattaforma → Impostazioni → Funzioni**.

**Passo 2. Verifica dell’indirizzo e-mail**

1. Apra l’e-mail di verifica. L’oggetto predefinito in italiano è «Verifichi il suo account openZEV».
2. Faccia clic sul link di verifica, valido per 24 ore.
3. openZEV apre **Imposta la password**. Se il link risulta incompleto, lo apra di nuovo
   direttamente dall’e-mail originale.

Se dopo la verifica l’account non si carica, scelga **Riprova**. Se il problema persiste,
scelga **Reimposta la password** e inserisca lo stesso indirizzo e-mail. Acceda con la nuova
password per proseguire la configurazione del RCP senza riaprire il link di verifica.

**Passo 3. Impostazione della password (passaggio 1 di 2)**

1. Inserisca una nuova password.
2. Confermi la password
3. Faccia clic su **Imposta password**.

Se richiesto, configuri l’autenticazione a due fattori in **Account → Sicurezza**.
Per proseguire, scelga **Configura il RCP** in **Account**, anche se partecipa già a
un’altra comunità. Se attende di essere aggiunto a una comunità esistente, può tornare
alle **Impostazioni account**. Non occorre riaprire il link nell’e-mail.

**Passo 4. Creazione del RCP (passaggio 2 di 2)**

1. Inserisca i dettagli del RCP:
   - **Nome RCP** — nome che identifica la comunità (obbligatorio)
   - **Data di inizio** — inizio dell’attività del RCP (per impostazione predefinita oggi)
   - **Tipo RCP** — **RCP** o **RCPv** (`ZEV` e `vZEV` in tedesco)
   - **Intervallo di fatturazione** — mensile, trimestrale, semestrale o annuale
   - **NPA** — numero postale d’avviamento del punto di allacciamento (facoltativo). Serve a
     suggerire il gestore di rete in base al registro ufficiale dell’ElCom.
   - **Gestore di rete** — nome del gestore (facoltativo)
   - **Nome della banca** — banca presso cui è aperto il conto (facoltativo).
   - **IBAN per la QR-fattura** — conto su cui i partecipanti versano gli importi dovuti
     (facoltativo, ma necessario per la sezione pagamento della QR-fattura).
   - **Indirizzo del beneficiario** — figura come indirizzo del creditore sulla QR-fattura.
2. Faccia clic su **Crea RCP e termina**.
3. Si apre la panoramica. Ora è l’emittente e il gestore del nuovo RCP.

> **Nota:** Con la registrazione autonoma può creare un solo RCP e ne diventa il gestore. Per
> gestirne altri, un amministratore deve crearli o un altro gestore deve concederle l’accesso.
> Indichi l’IBAN del conto su cui confluiscono i pagamenti dei partecipanti. Se specifica l’IBAN,
> indichi anche l’indirizzo del beneficiario per generare le QR-fatture. Se omette l’IBAN, le
> fatture rimangono prive delle coordinate di pagamento finché non lo inserisce in **Fatturazione e
> pagamento** nelle impostazioni del RCP.

### Opzione B. Creazione da parte dell’amministratore con procedura guidata per il responsabile

Gli amministratori possono creare in un’unica procedura guidata il RCP e l’account del responsabile.
Si veda [Piattaforma → Panoramica → RCP](14-admin-console.md#gestione-dei-rcp).

## Impostazioni del RCP

I **gestori** configurano la comunità nelle **Impostazioni del RCP** (barra laterale
**Configurazione → Impostazioni**, `/zev-settings`). Le impostazioni sono organizzate in schede.

- **Generale** — nome, data di inizio, tipo RCP, allacciamento alla rete
- **Persone e accesso** — emittente, rappresentante presso il gestore di rete, proprietari fondiari,
  persone con diritti di gestione o consultazione e altri contatti (si veda [Scheda Persone e
  accesso](#scheda-persone-e-accesso))
- **Fatturazione e pagamento** — intervallo di fatturazione, lingua della fattura, termine di
  pagamento, presentazione della fattura, codice QR del partecipante, prefisso della fattura,
  coordinate bancarie, IVA
- **Documenti ed e-mail** — modello dell’e-mail della fattura, note interne e note contrattuali
- **Dati energetici** — se la funzione è attiva, qui può configurare le
  [fonti dei dati energetici](20-energy-data.md)
- **Registro di audit** — gli eventi di audit di questo RCP (si veda [Registro di
  audit](14-admin-console.md#registro-di-audit))
- **Esportazione / trasferimento** — archivio di esportazione RCP (si veda [Esportazione e
  importazione di un RCP](17-zev-transfer.md))

Le schede **Generale**, **Fatturazione e pagamento** e **Documenti ed e-mail** hanno una barra di
salvataggio comune. Un punto identifica le schede con modifiche non salvate, elencate anche nella
barra. Può passare da una scheda all’altra senza perdere le modifiche. **Salva** verifica tutte le
impostazioni e porta al primo campo non valido. Se cambia comunità o esce dalle impostazioni con
modifiche non salvate, openZEV chiede conferma.

Le schede **Persone e accesso** e **Dati energetici** salvano ogni operazione man mano che la
esegue. Se ha accesso in sola lettura, vede i valori senza campi modificabili.

### Scheda Generale

Nella prima riga della scheda, senza un titolo aggiuntivo, trova il nome, la data di inizio e il
tipo di RCP. La data di inizio è obbligatoria. Per questo il campo non ha un pulsante per
cancellarla.

| Impostazione | Oggetto | Obbligatorio |
| --- | --- | --- |
| **Nome** | Nome che identifica la comunità | Sì |
| **Data di inizio** | Inizio dell’attività del RCP | Sì |
| **Tipo di RCP** | RCP (`ZEV`) o RCPv (`vZEV`) | Sì |

#### Allacciamento alla rete

In **Allacciamento alla rete**, la guida di ogni campo appare direttamente sotto di esso.

| Impostazione | Oggetto | Obbligatorio |
| --- | --- | --- |
| **NPA** | Il numero postale d’avviamento dell’allacciamento permette a openZEV di proporre il gestore di rete e l’URL delle tariffe. Serve anche a [confrontare le tariffe importate con i dati dell’ElCom](07-tariff-configuration.md#confronto-della-selezione-con-i-dati-elcom). | No |
| **Gestore di rete** | Nome del gestore della rete di distribuzione (Verteilnetzbetreiber) | No |
| **URL del file tariffario** | Indirizzo a cui il gestore pubblica le tariffe in formato leggibile meccanicamente (art. 7b OAEl). L’[importazione delle tariffe](07-tariff-configuration.md#importazione-delle-tariffe-del-gestore-di-rete) usa questo indirizzo. Il link all’importazione sotto il campo è visibile solo a chi può modificare i dati. | No |
| **Punto di allacciamento alla rete** | Identificativo del punto di allacciamento (Verknüpfungspunkt / EAN) | No |

> **Suggerimento:** Inserisca un **NPA**. openZEV propone il gestore di rete della zona in base al
> registro ufficiale dell’ElCom. Faccia clic sulla proposta per compilare **Gestore di rete**. Se
> nel registro figura anche l’indirizzo del documento tariffario, una seconda proposta permette di
> compilare **URL del file tariffario**. Prima occorre verificare con **Testa questa URL** che
> all’indirizzo indicato sia disponibile un documento tariffario. A volte i gestori spostano il file
> prima che il registro sia aggiornato. openZEV non salva automaticamente un indirizzo non
> verificato e non sovrascrive mai un indirizzo già inserito.

### Scheda Persone e accesso

Nella scheda **Persone e accesso** trova le sezioni **Ruoli**, **Team** e **Altre persone**.
Per ogni persona vede se può gestire la comunità, se può solo consultare i dati o se non ha
accesso a openZEV. Sulla stessa riga può modificare i diritti. La scheda è visibile anche a chi
ha accesso in lettura, ma solo i gestori e gli amministratori della piattaforma possono consultare
l’elenco dei membri di un team o modificare i diritti di accesso.

![Scheda Persone e accesso](../screenshots/06d-zev-people.png)

#### Ruoli

Ogni ruolo ha una data di inizio e, quando termina, una data di fine. I documenti riportano
quindi il nome del titolare del ruolo alla data determinante.

| Ruolo | Compiti e diritti | Data determinante |
|---|---|---|
| **Emittente** | Emette fatture, contratti e conteggi annuali. Il nome e l’indirizzo figurano nell’intestazione dei documenti. È il creditore della QR-fattura e può gestire la comunità tramite il proprio account. | Per le fatture, l’ultimo giorno del periodo di fatturazione. Per i contratti, la data di emissione. Per i conteggi annuali, il 31 dicembre. |
| **Rappresentante presso il gestore di rete** | Rappresenta la comunità nei rapporti con il gestore di rete e può gestirla tramite il proprio account. | — |
| **Proprietari del fondo** | Possiedono i fondi o gli edifici della comunità. Un RCPv comprende spesso più fondi con proprietari diversi. Può associare ogni proprietario all’[edificio](04-metering-points.md#edifici) che gli appartiene. | — |

- Con **Cambia emittente** o **Cambia rappresentante** scelga la parte e la data di inizio del
  mandato. Se il ruolo è vacante, usi **Definisci emittente** o **Definisci rappresentante**.
  Il mandato del titolare attuale termina il giorno prima. Le fatture per periodi precedenti
  riportano ancora il nome del vecchio emittente. Le fatture già approvate restano invariate.
- **L’emittente e il rappresentante possono gestire la comunità.** I diritti di gestione sono
  associati all’account della parte o a quello collegato alla sua partecipazione e decadono al
  termine del mandato. Si veda [Diritti di accesso per riga](#diritti-di-accesso-per-riga).
  Prima di confermare la modifica vede quale account riceverà i diritti o, se la parte non ha un
  account, che nessuno li riceverà. Se la modifica lascerebbe la comunità senza gestori, occorre
  prima concedere l’accesso a qualcun altro. Se l’account del partecipante non dispone di
  credenziali indipendenti, gli invii prima un [invito per l’accesso
  indipendente](11-roles-and-permissions.md#concedere-a-un-partecipante-un-accesso-indipendente).
  Una password impostata tramite un link per partecipanti non basta.
- **Il ruolo di proprietario non conferisce diritti di accesso** ai dati degli altri partecipanti.
- Finché non designa un emittente, la pagina segnala che sui documenti figura solo il nome della
  comunità.
- Con **Aggiungi proprietario** indichi la parte, la data di inizio ed eventualmente l’edificio
  di sua proprietà. Per collegare un edificio o modificare il collegamento usi **Imposta edificio**
  o **Cambia edificio** sulla riga del proprietario, scelga l’edificio e prema **Salva**.
  Per terminare il ruolo scelga **Termina**, indichi l’ultimo giorno e confermi. Se sulla stessa
  riga sono disponibili anche azioni relative all’accesso, trova **Termina** nel menu **⋯**.
  Se una parte possiede due edifici, figura su due righe. Se termina un ruolo prima della data
  d’inizio, openZEV lo rimuove.
- Dalla data d’inizio del RCP, chi si registra autonomamente o la persona designata
  dall’amministratore nella procedura guidata è l’emittente e uno dei proprietari del RCP.
  Il ruolo di emittente conferisce i diritti di gestione. Se la data d’inizio è futura,
  questa persona può già gestire il RCP per configurarlo.

#### Diritti di accesso per riga

- Per l’**emittente** e il **rappresentante** la riga indica l’account con diritti di gestione per
  la durata del mandato. Se il titolare non ha un account, compare un avviso. Con **Invita**
  può invitarlo a configurare il proprio account di gestione.
- Per i **proprietari** e le **altre persone** vede **Gestisce in openZEV** se l’accesso deriva
  dal ruolo, **Gestione** o **Consultazione (sola lettura)** se è stato concesso direttamente, altrimenti **Nessun
  accesso a openZEV**. In quest’ultimo caso scelga **Dare accesso** o, se la persona non ha
  ancora un account, **Invita**. Il destinatario riceve l’invito al proprio indirizzo e-mail.
  Nella finestra di dialogo la persona è già selezionata. Scelga il livello di accesso e, se
  necessario, una data di fine. Per chi ha già accesso, il menu **⋯** offre **Passa a gestione**,
  **Passa a consultazione** (con conferma), **Invia di nuovo l’invito** per gli inviti non ancora
  accettati e **Rimuovi accesso** (con conferma).

Se cambia il livello di accesso, le date di inizio e di fine restano invariate. Per anticipare
l’inizio dell’accesso scelga **Inizia oggi** nel menu **⋯** e confermi.

**Invito in sospeso** indica che l’account non è ancora configurato. Ogni RCP conserva almeno un
gestore, per accesso diretto o in virtù di un ruolo, salvo disattivazione dell’account da parte
di un amministratore. Non può rimuovere l’ultimo gestore né limitarne l’accesso alla sola lettura.
Lo stesso vincolo vale se termina o trasferisce il mandato di emittente, scollega l’account del
partecipante che funge da emittente o elimina il partecipante o l’account. Conceda prima i diritti
di gestione a un’altra persona. Prima di rinunciare ai propri diritti si assicuri che un altro
gestore possa accedere. Se gli ha inviato un invito, attenda che lo accetti. Ogni modifica figura
nel registro di audit del RCP.

#### Accesso del team

1. Apra il [link del team](11-roles-and-permissions.md#team) e verifichi la comunità selezionata.
   In alternativa, in **Altre persone** scelga **Dare accesso → Team** e selezioni il team o
   incolli il link.
2. Scelga **Consultazione (sola lettura)** o **Gestione** e la durata dell’accesso. Per un’amministrazione
   immobiliare scelga **Secondo il ruolo di un’organizzazione** e selezioni l’organizzazione.
   I membri del team potranno gestire la comunità per ogni mandato dell’organizzazione in qualità
   di emittente o rappresentante, anche in futuro.
3. Scelga **Invia offerta**. Chieda all’amministratore del team di accettare l’offerta in
   **Account → Team** entro la data indicata. Il sistema non invia e-mail. Finché l’offerta è
   in sospeso può ritirarla con **Ritira offerta**.

L’accettazione estende l’accesso a **tutti i membri attuali e futuri**. Faccia clic sul numero di
membri per vedere chi ha accesso. Conceda l’accesso solo se si fida degli amministratori del team,
che decidono chi potrà consultare i dati personali dei residenti.

Se cambia il livello di un’autorizzazione, le date previste restano invariate. Se amplia i diritti
del team o anticipa la data di inizio, il team deve accettare nuovamente. **Passa a consultazione**
e **Rimuovi accesso** hanno effetto immediato. **Scollega team** rimuove solo il collegamento con
l’organizzazione, che conserva i propri ruoli. Se l’accesso del team deriva da più fonti, **Termina
accesso** le rimuove tutte insieme. Le autorizzazioni personali e l’accesso tramite altri team
restano validi.

#### Altre persone

In **Altre persone** trova i contatti che non partecipano al RCP, ad esempio l’amministrazione
immobiliare che rappresenta la comunità. Qui figurano anche le altre persone con accesso, come un
partecipante con diritti di consultazione o un contabile aggiunto tramite indirizzo e-mail.
Con **Aggiungi contatto** può registrare una persona o un’organizzazione con una persona di
contatto. Per modificare i dati usi la matita. Se il contatto non ha ruoli né diritti di accesso,
può eliminarlo con il cestino **Elimina**. Quando sceglie la parte a cui assegnare un ruolo,
**Nuovo contatto…** permette di creare un contatto direttamente nel modulo.

Anche **Dare accesso** nell’intestazione apre la finestra di dialogo per le autorizzazioni.
Scelga **Una parte della comunità** o **Un indirizzo e-mail**, indichi **Gestione** o
**Consultazione (sola lettura)** e, se necessario, l’ultimo giorno di accesso. Chi dispone già
di un account attivo con credenziali indipendenti riceve un avviso per e-mail. Negli altri casi
può essere necessario un invito a configurare l’accesso indipendente o l’intervento di un
amministratore. Se ha selezionato una parte, openZEV invia l’invito all’indirizzo e-mail di
quella parte e le associa l’eventuale nuovo account.

### Scheda Fatturazione e pagamento

![Impostazioni di fatturazione e pagamento](../screenshots/06b-zev-billing-settings.png)

La scheda ha tre sezioni.

#### Fatture

| Impostazione | Oggetto | Obbligatorio |
| --- | --- | --- |
| **Intervallo di fatturazione** | Frequenza delle fatture (si veda sotto) | Sì |
| **Lingua della fattura** | Lingua dei PDF generati (de/fr/it/en) | Sì |
| **Termine di pagamento (giorni)** | Giorni dalla data della fattura alla scadenza (da 1 a 365, 30 per impostazione predefinita). La data della fattura coincide con il giorno dell’approvazione. | Sì |
| **Prefisso dei numeri di fattura** | Da 1 a 10 lettere maiuscole, cifre o trattini (valore predefinito `INV`) | No |
| **Prefisso dei numeri di nota di credito** | Prefisso per la numerazione delle note di credito | No |
| **Dettagliare le fasce tariffarie sulla fattura** | Se una tariffa ha più fasce, indica ciascuna su una riga separata (si veda [sotto](#fasce-tariffarie-in-fattura)). | No |
| **Codice QR per i partecipanti sulla fattura** | Stampa un codice QR che apre la fattura online (si veda [sotto](#accesso-del-partecipante-tramite-fattura)) | No |

#### Beneficiario

| Impostazione | Oggetto | Obbligatorio |
| --- | --- | --- |
| **Nome della banca (solo interno)** | Riferimento interno per il conto, mai stampato | No |
| **IBAN bancario** | Conto su cui i partecipanti effettuano i versamenti. Senza IBAN le fatture non riportano coordinate bancarie né la sezione pagamento della QR-fattura. Un IBAN non valido genera un avviso accanto al campo e impedisce di salvare. | No |

Con un IBAN ordinario svizzero o del Liechtenstein, l’opzione **Aggiungi un riferimento di
pagamento alle nuove fatture** aggiunge un riferimento RF sulla ricevuta e nella sezione pagamento
della QR-fattura. Il riferimento facilita l’abbinamento dei pagamenti alle fatture. Per i nuovi RCP
l’opzione è attiva. I RCP esistenti mantengono la propria impostazione.

Un QR-IBAN utilizza sempre un riferimento QR (QRR). Se la sua banca le dà un prefisso a sei cifre,
lo inserisca con eventuali zeri iniziali.

Dopo un cambio di emittente o di conto bancario, controlli in **Panoramica** quali bozze occorre
rigenerare prima dell’approvazione.

Per usare un riferimento strutturato occorre indicare entrambi gli indirizzi prima di approvare la
fattura. Modifichi l’indirizzo dell’emittente in **Persone e accesso** e quello del destinatario
nella relativa scheda di partecipante.

#### IVA e arrotondamento

| Impostazione | Oggetto | Obbligatorio |
| --- | --- | --- |
| **Trattamento IVA** | Modalità di applicazione dell’IVA sulle fatture dei partecipanti (si veda [sotto](#configurazione-delliva)) | No |
| **Numero IVA** | Numero d’identificazione delle imprese (IDI), visibile solo con **Soggetto a IVA** | Se il RCP è assoggettato all’IVA |
| **Arrotondamento degli importi** | Arrotondamento ai 5 centesimi degli importi dovuti dai partecipanti (si veda [sotto](#arrotondamento-a-5-centesimi)) | No |

#### Numerazione dei documenti

openZEV numera automaticamente le fatture e i contratti di partecipazione. Non è possibile
azzerare i contatori dalle impostazioni o tramite l’API standard.

### Scheda Documenti ed e-mail

La scheda comprende tre sezioni.

- **E-mail della fattura** — oggetto e testo del messaggio che accompagna ogni fattura (si veda
  [Modelli di e-mail](#modelli-di-e-mail)). Finché non li personalizza, openZEV usa il modello
  predefinito nella lingua di fatturazione della comunità.
- **Note** — appunti interni del RCP, visibili a chi può consultare le impostazioni.
  Non figurano sui documenti.
- **PDF del contratto** — testi liberi stampati nel contratto che ricevono i partecipanti, secondo
  la tabella seguente.

| Impostazione | Contenuto |
| --- | --- |
| **Note sulla tariffa locale** | Condizioni della tariffa locale |
| **Note contrattuali aggiuntive** | Testo supplementare per il contratto di partecipazione |

### Intervallo di fatturazione

Scelga la frequenza con cui vengono generate le fatture:

- **Mensile** — Una fattura al mese
- **Trimestrale** — Una fattura ogni 3 mesi
- **Semestrale** — Una fattura ogni 6 mesi
- **Annuale** — Una fattura all’anno

> **Suggerimento:** La fatturazione mensile è la più comune. Quella annuale si presta anche alle
> comunità più piccole e alle cooperative con conteggio annuo.

### Configurazione dell’IVA

In **Trattamento IVA** può scegliere tra tre opzioni.

- **Non soggetto a IVA — i prezzi sono definitivi come inseriti** (impostazione predefinita).
  openZEV fattura i prezzi inseriti senza una voce separata per l’IVA. Scelga questa opzione se i
  prezzi corrispondono già agli importi finali a carico dei partecipanti.

- **Soggetto a IVA — l’IVA si aggiunge ai prezzi netti**. Inserisca il **Numero IVA** nel formato
  IDI e chieda a un amministratore di configurare le aliquote in [Piattaforma → Impostazioni →
  IVA](14-admin-console.md#impostazioni-iva). openZEV applica l’aliquota in vigore alle forniture
  del RCP al partecipante. Consulti gli [esempi di
  fatturazione](08-billing-allocation-explained.md#arrotondamento-e-iva).

- **Non soggetto — includere l’IVA nei prezzi**. È il caso frequente di un piccolo RCP che non è
  soggetto a IVA ma paga al gestore di rete **un’IVA che non può recuperare**. Inserisca i prezzi
  netti pubblicati dal gestore. Anche l’[importazione delle
  tariffe](07-tariff-configuration.md#importazione-delle-tariffe-del-gestore-di-rete) riprende
  questi prezzi.

  In fattura openZEV aggiunge l’IVA all’aliquota in vigore ai costi dell’energia di rete,
  dell’utilizzazione della rete, dei tributi e della misurazione. I prezzi dell’energia locale
  (solare) e dell’immissione in rete restano invariati. Indipendentemente dalla categoria
  tariffaria, un prezzo di immissione negativo dà luogo a un addebito al produttore al prezzo netto.

  L’emittente non soggetto a IVA non può esporla separatamente. Gli importi fatturati sono lordi e
  permettono di recuperare quanto addebitato dal gestore di rete. A fini contabili, per ogni fattura
  viene registrata l’IVA inclusa nei prezzi.

  Un amministratore deve configurare l’aliquota IVA. In assenza di un’aliquota attiva, i prezzi
  restano invariati.

Se per il periodo di fatturazione non è in vigore alcuna aliquota, openZEV applica lo **0%** in
tutte le modalità.

### Arrotondamento a 5 centesimi

In Svizzera la moneta di taglio più piccolo è quella da 5 centesimi. Se imposta **Arrotondamento
degli importi** su *Arrotonda a 5 centesimi*, openZEV arrotonda ai 5 centesimi più vicini (CHF 0.05)
gli importi seguenti.

- Il **totale della fattura**
- L’**importo dovuto** dopo la deduzione di una nota di credito
- Ogni **nota di credito**

Un pagamento netto a un produttore (un totale negativo) è arrotondato allo stesso modo.

Le singole voci e l’IVA rimangono invariate. La differenza (al massimo CHF 0.02) figura nella
fattura e nella nota di credito alla voce **Arrotondamento** ed è esclusa dal calcolo dell’IVA. Per
la sezione pagamento della QR-fattura e per i pagamenti fa stato l’importo arrotondato. L’opzione è
disattivata per impostazione predefinita. Le modifiche si applicano solo alle fatture e alle note di
credito create in seguito.

### Fasce tariffarie in fattura

Una tariffa può prevedere più fasce, ad esempio tariffa alta e bassa, un prezzo per il fine
settimana o un prezzo invernale. Per impostazione predefinita la tariffa figura su **una sola
riga** della fattura. Il prezzo è la media dei prezzi delle fasce utilizzate, ponderata in base ai
kWh consumati dal partecipante in ciascuna fascia.

La media può differire dai prezzi pubblicati e variare da un partecipante all’altro. Chi usa la
lavatrice di notte, ad esempio, può pagare in media meno del vicino.

Selezioni **Dettagliare le fasce tariffarie sulla fattura**. Ogni fascia utilizzata figurerà su una
riga separata con il proprio prezzo. Ecco un esempio tratto da una fattura in tedesco.

```
Netznutzung – HT (Hochtarif)    412.0000 kWh × 0.28400   117.01
Netznutzung – NT (Niedertarif)  638.0000 kWh × 0.19100   121.86
```

Le fasce hanno gli stessi nomi che figurano nel contratto di partecipazione, così da facilitare il
confronto tra i due documenti.

Il totale della fattura è identico nei due casi. openZEV calcola prima il totale per tariffa e poi
lo ripartisce tra le singole fasce. Una tariffa con una sola fascia non viene mai suddivisa.

Anche per le [tariffe percentuali](07-tariff-configuration.md#percentuale-delle-tariffe-energetiche)
ogni fascia utilizzata ha una riga con la propria percentuale. I canoni fissi non hanno fasce.

La modifica vale per le fatture **generate d’ora in poi**. Le fatture già generate rimangono
invariate. Per applicare la nuova presentazione a una fattura esistente può rigenerarla solo se è
ancora in bozza.

### Accesso del partecipante tramite fattura

Abiliti **Codice QR per i partecipanti sulla fattura** sotto **Impostazioni → Fatturazione e
pagamento** per aggiungere un secondo codice QR alle fatture appena generate. L’impostazione è
disattivata per impostazione predefinita. I PDF esistenti rimangono invariati.

**Prima di distribuire link reali**, chieda al gestore dell’istanza di provare un link fittizio a
una fattura. Mantenga riservato il link completo. I vecchi codici QR funzionano ancora, ma
trasmettono il codice segreto nella prima richiesta della pagina. Nei nuovi codici si trova dopo
il simbolo `#`. Verifichi che i proxy inoltrino l’intestazione `Authorization` all’API. Escluda
link privati, intestazioni e corpi delle richieste dai registri e dal monitoraggio anche in caso
di errore. Disattivi il tracciamento dei clic su questi link nelle e-mail.

Il codice di accesso compare nella pagina di approfondimento della fattura, separato dal codice QR
per il pagamento. Non compare sulle fatture che comprendono solo canoni e nessun consumo, né sulle
fatture di partecipanti i cui dati sono stati anonimizzati.

**Chiunque abbia una copia del codice può aprire la fattura senza effettuare l’accesso.** Può
vedere l’importo, lo stato del pagamento, le singole posizioni, i consumi e i grafici. Se disponibile, scarichi il
file con **Fattura in PDF**. Il browser rimuove la parte privata del link all’apertura della pagina.
Dopo aver ricaricato la pagina, scansioni di nuovo il codice QR. Non può modificare la fattura né aprirne altre. Il link non scade. Rimane
bloccato finché la comunità o l’accesso dei partecipanti alle fatture sono disattivati. Per
evitare che un codice già condiviso torni a funzionare alla riattivazione, [revochi il
link](09-invoice-management.md#link-di-accesso-per-i-partecipanti).

**Invia il link di accesso** permette di richiedere un link monouso per il partecipante. openZEV
lo invia solo all’indirizzo registrato e solo se l’account può usare i link per partecipanti. La
pagina mostra la stessa risposta anche se non viene inviata alcuna e-mail. Se è attiva
l’autenticazione a due fattori, il partecipante deve completarla prima di aprire il portale.

### Modelli di e-mail

I **gestori** possono personalizzare l’e-mail che accompagna la fattura in **Impostazioni del RCP
→ Documenti ed e-mail**.

![Impostazioni per documenti ed e-mail](../screenshots/06c-zev-documents-settings.png)

- **Oggetto** — oggetto del messaggio inviato con la fattura
- **Messaggio** — corpo del messaggio con la fattura in PDF allegata

Entrambi i campi supportano segnaposto variabili come `{invoice_number}`, `{zev_name}`,
`{participant_name}`, `{period_start}`, `{period_end}`, `{total_chf}` e `{amount_due_chf}`. Consulti
[Configurazione della posta elettronica → Modelli di
e-mail](10-email-configuration.md#modelli-di-e-mail) per l’elenco completo dei segnaposto.

Per l’oggetto e il testo può scegliere separatamente se usare il modello della piattaforma o un
testo personalizzato. Le etichette indicano la scelta salvata. **Modifiche non salvate** segnala
una modifica ancora da confermare. **Usa lo standard della piattaforma** ha effetto solo dopo
**Salva**. Consulti [Configurazione della posta
elettronica](10-email-configuration.md#modelli-di-e-mail) per i dettagli.

Se il modello contiene un segnaposto non valido, openZEV usa automaticamente quello predefinito.

Per ulteriori dettagli sulla consegna via e-mail, si veda [Configurazione della posta
elettronica](10-email-configuration.md). Per i modelli di posta elettronica predefiniti a livello di
sistema gestiti dagli amministratori, si veda [Piattaforma → Modelli → Modelli
e-mail](14-admin-console.md#modelli-di-e-mail).

## Controllo degli accessi

L’accesso è definito separatamente per ogni comunità.

| Relazione | Accesso |
| --- | --- |
| **Amministratore** | Accesso globale a tutti i RCP, utenti e impostazioni |
| **Gestore** | Gestione operativa completa del RCP. Chi crea il proprio RCP lo gestisce in qualità di emittente. |
| **Utente con accesso in lettura** | Può consultare i dati della comunità e scaricare rapporti e archivi di trasferimento. Per scaricare lo ZIP con i dati di un partecipante servono diritti di gestione. |
| **Partecipante** | Può consultare le proprie letture e i documenti ricevuti, comprese le fatture. |

Nella [scheda Persone e accesso](#scheda-persone-e-accesso) può definire chi gestisce il RCP e chi
ne consulta i dati.

Gli amministratori gestiscono gli account utente in **Piattaforma → Account**.

In alcuni casi i partecipanti vedono anche dati aggregati della comunità. Si veda
[Riservatezza dei dati dei partecipanti](11-roles-and-permissions.md#riservatezza-dei-dati-dei-partecipanti).

## Titolarità e protezione dei dati

- I partecipanti vedono i dati dei contatori a loro assegnati e non le letture degli altri
  partecipanti.
- I partecipanti possono consultare le proprie fatture. I gestori e gli utenti con accesso in
  lettura vedono le fatture dell’intera comunità. Chiunque disponga di un link valido a una
  fattura può consultarla senza effettuare l’accesso.
- Per la vigilanza e i controlli di conformità gli amministratori hanno accesso in lettura a tutti
  i dati.

## Gestione di più RCP

1. **Scelta del RCP.** Sopra il titolo di ogni pagina trova il nome della comunità selezionata. Se
   ha accesso a più comunità, accanto al nome compare una freccia. Faccia clic sul nome e scelga
   un’altra comunità dall’elenco. Nelle pagine della piattaforma (`/admin/*`) compare invece
   **Amministrazione della piattaforma**. Per entrare in un RCP scelga **Piattaforma → Panoramica
   → RCP → Gestisci**.
2. **Indipendenza dei RCP.** Ogni comunità ha tariffe, partecipanti e fatture propri.
3. **Un account per più comunità.** Con lo stesso account può gestire o consultare più RCP e
   partecipare ad altri. L’elenco delle comunità indica il suo ruolo in ciascuna.

## Passi successivi

- [Gestione dei partecipanti](03-participant-management.md)
- [Punti di misura](04-metering-points.md)
- [Importazione dei dati di misura](05-metering-import.md)
- [Configurazione delle tariffe](07-tariff-configuration.md)
- [Configurazione della posta elettronica](10-email-configuration.md)
