# Amministrazione della piattaforma

Gli amministratori possono aprire **Piattaforma** dalla barra laterale. Le impostazioni di queste
pagine valgono per tutte le comunità. Per tornare a una comunità scelga **Panoramica → RCP →
Gestisci**. openZEV ricorda la selezione precedente.

![Panoramica della piattaforma](../screenshots/10-admin-dashboard.png)

- **Panoramica** (`/admin`) — Panoramica · RCP · Fatture · Prezzi dinamici · Registro di audit ·
  Stato del sistema
- **Account** (`/admin/accounts`) — Utenti · Token e chiavi
- **Modelli** (`/admin/templates`) — Modelli PDF · Modelli e-mail
- **Impostazioni** (`/admin/system-settings`) — Impostazioni regionali · Funzioni · OAuth ·
  Sicurezza · Privacy · IVA · Backup

Gli indirizzi `/admin/zevs` e `/admin/invoices` aprono le rispettive schede in Panoramica. Anche i
vecchi indirizzi (`/admin/audit-logs`, `/admin/api-keys`, `/admin/pdf-templates`,
`/admin/email-templates`) rimandano alla scheda corrispondente.

Per informazioni generali sul ruolo, si veda [Ruoli e autorizzazioni](11-roles-and-permissions.md).

La **Panoramica** mostra i totali per tutte le comunità. Per ogni stato sono indicati il numero e la
percentuale sul totale delle fatture, comprese quelle annullate. Le statistiche delle e-mail
conteggiano ogni tentativo separatamente. **Esito sconosciuto** indica che almeno un messaggio
potrebbe essere arrivato al destinatario senza conferma. Apra **Fatture** per consultare le singole
voci o **Stato del sistema** per esaminare eventuali problemi di consegna.

Negli elenchi dei RCP, degli account, dei fornitori OAuth e delle aliquote IVA la matita indica
**Modifica** e il cestino **Elimina**, se disponibile. Usi **⋯** per le altre azioni.

## Gestione dei RCP

1. Apra **Piattaforma → Panoramica → RCP**.
2. Per ogni RCP vede nome, tipo, persona responsabile e stato. **IBAN mancante o non valido**
   indica che non è ancora possibile emettere QR-fatture pagabili. L’avviso riguarda solo l’IBAN e
   non indica se la configurazione è completa o se il periodo è pronto per la fatturazione.
3. Scelga **Gestisci** sulla riga del RCP per aprirne la panoramica.

### Creazione guidata di un RCP con il responsabile

Con la procedura guidata può creare un RCP e affidarne la gestione a un account nuovo o esistente.

![Gestione dei RCP nella piattaforma](../screenshots/15-admin-zevs.png)

1. Faccia clic su **Nuovo RCP**.
2. **Passo 1** — compili i dati del RCP, tra cui nome, data di inizio, tipo e intervallo di
   fatturazione.
3. **Passo 2** — inserisca nome, indirizzo e indirizzo e-mail della persona responsabile oppure
   scelga **Account esistente**. In questo caso scelga un account senza diritti di amministratore
   con un metodo di accesso indipendente o un invito in sospeso.

   La sezione relativa ai pagamenti si riferisce alla persona responsabile. Il nome e l’indirizzo
   del creditore sulle QR-fatture provengono dalla sua scheda di partecipante. Nei campi
   facoltativi **Nome della banca** e **IBAN bancario** inserisca i dati del conto su cui i
   partecipanti effettuano i versamenti. Se omette l’IBAN, nell’elenco compare **IBAN mancante o
   non valido**. L’avviso relativo al codice QR rimane in **Panoramica** finché non completa i
   dati in **Impostazioni del RCP → Fatturazione e pagamento**.

4. **Passo 3** — aggiunga almeno un punto di misura per la persona responsabile.
5. **Passo 4** — verifichi i dati e faccia clic su **Crea RCP**.

openZEV crea la comunità, una scheda di partecipante per l’emittente e i punti di misura indicati.
L’account dell’emittente può gestire la comunità.

Per un **nuovo account**, confermi la sua identità prima di creare la comunità.
Copi la password temporanea, visibile una sola volta alla fine della
procedura, e la comunichi alla persona responsabile tramite un canale sicuro. La persona ha
**24 ore** per accedere e scegliere una password diversa. Se la password temporanea scade,
può [richiedere un link per reimpostarla](12-troubleshooting.md#password-dimenticata).

Un **account esistente** conserva il nome e l’indirizzo e-mail e non riceve una
password temporanea. Un eventuale invito in sospeso deve ancora essere accettato.

Quando per la prima volta un account richiede un accesso indipendente per la gestione, openZEV
conserva i metodi di accesso indipendenti, elimina le credenziali configurate tramite link per
partecipanti, chiude le sessioni e revoca le chiavi API, i [token del flusso
prezzi](23-price-feed.md) e i link di accesso per partecipanti.

Gli amministratori possono anche creare un RCP tramite l’API senza usare la procedura guidata. In
tal caso il RCP rimane senza gestore finché un amministratore non concede l’accesso in
**Configurazione → Impostazioni → Persone e accesso**.

L’elenco dei RCP indica l’**emittente** delle fatture e dei contratti di ogni comunità.

## Fonti di prezzi dinamici

In **Piattaforma → Panoramica → Prezzi dinamici** (`/admin/dynamic-sources`) può gestire tutte le
fonti tariffarie dinamiche, comprese le serie di prezzi recuperati e i prezzi di riferimento
trimestrali descritti in [Configurazione delle tariffe](07-tariff-configuration.md#tariffe-dinamiche).
Una fonte è **comune all’intera piattaforma**. Per tutte le comunità che usano lo stesso prodotto
dello stesso gestore di rete basta un solo recupero dei prezzi.

![Gestione delle fonti di prezzi dinamici](../screenshots/17b-admin-dynamic-sources.png)

Nell’elenco vuoto scelga **Nuova fonte** per aggiungere la prima fonte. In seguito troverà
lo stesso pulsante sopra la tabella. Se un recupero non è riuscito, sopra l’elenco compare il
numero di errori. Per ogni fonte la tabella indica la versione del protocollo, la componente o
il prodotto fatturato, lo stato e l’ora dell’ultimo recupero, il numero di valori salvati e
l’utilizzo. **Utilizzo sulla piattaforma** conta tutte le versioni tariffarie che usano la
fonte, anche per il prezzo di riferimento trimestrale. Ogni comunità viene conteggiata una
sola volta anche se usa più versioni. Faccia clic sull’intestazione della colonna per ordinare
le righe in base al totale, in ordine decrescente.

Nei dettagli di una tariffa, **Gestisci la fonte nell’amministrazione della piattaforma** apre
questa scheda limitando l’elenco alla fonte in questione. Il filtro rimane attivo anche se
ricarica la pagina. Con **Mostra tutte le fonti** torna all’elenco completo. Se la fonte non
esiste più, trova una spiegazione e lo stesso pulsante. I dati sull’utilizzo riguardano tutte
le comunità della piattaforma.

In **Visualizza registro recuperi** scelga **Visualizza l’attività della fonte** per aprire
il registro di audit della piattaforma. Il tipo e l’ID dell’oggetto sono già impostati sulla
fonte e restano tali anche se ricarica la pagina. **Cancella filtri** li rimuove conservando
gli altri parametri del segnalibro. Se non riesce a caricare l’attività, scelga **Riprova**.
Se un aggiornamento non riesce, gli ultimi eventi caricati restano visibili insieme a un avviso.

Nel menu di ogni riga trova le azioni seguenti.

- **Visualizza prezzi** mostra la cronologia dei prezzi per intervallo, con un grafico per il
  periodo scelto, una tabella degli intervalli, i prezzi minimo, massimo e medio, il numero di
  prezzi negativi e le eventuali lacune.
- **Visualizza registro recuperi** limita gli eventi del registro di audit alla fonte selezionata,
  compresi gli esiti dei recuperi, le modifiche e le eliminazioni.
- **Recupera ora** mette in coda un aggiornamento immediato. **Recupera cronologia disponibile**
  richiede tutti i dati storici ancora disponibili e compare solo se l’endpoint permette di
  specificare un intervallo di date.
- **Riverifica capacità** interroga nuovamente l’endpoint per stabilire quali richieste accetta,
  in particolare quelle per intervallo e per i dati storici. L’URL, la versione del protocollo
  e la componente fatturata rimangono invariati. È utile se **Recupera cronologia disponibile**
  manca perché al momento della creazione l’endpoint non conteneva ancora dati.
- **Modifica** consente di cambiare l’etichetta della fonte. Per cambiare endpoint, versione del
  protocollo, componente o prodotto fatturato crei una nuova fonte. Evita così di mescolare
  due serie di prezzi sotto la stessa etichetta.
- **Elimina prezzi recuperati** elimina i valori salvati e conserva la fonte. Al prossimo recupero
  pianificato openZEV acquisisce nuovamente i prezzi. Usi questa funzione se ha configurato un
  endpoint o un prodotto errato.
- **Elimina fonte** rimuove la fonte. Finché una tariffa la utilizza, l’azione resta disattivata
  e l’etichetta ne indica il motivo.

Per entrambe le eliminazioni deve digitare l’etichetta esatta della fonte prima di confermare.
La legga sulla riga corrispondente per evitare di scegliere la fonte sbagliata. Non deve indicare
separatamente il motivo. Entrambe le operazioni sono bloccate durante il recupero dei prezzi.
Inoltre, non può eliminare prezzi se una fattura non annullata si basa su una tariffa collegata
alla fonte. openZEV conserva quei prezzi come giustificativi della fattura.

<span id="system-settings"></span>

## Impostazioni

**Piattaforma → Impostazioni** raggruppa i formati regionali, le funzioni, i fornitori OAuth e le
aliquote IVA.

Per configurare i backup apra **Piattaforma → Impostazioni → Backup** (si veda
[Backup](18-backups.md)).

### Impostazioni regionali

Configuri le impostazioni di visualizzazione regionali in **Piattaforma → Impostazioni →
Impostazioni regionali**:

![Impostazioni regionali](../screenshots/12-admin-regional-settings.png)

- **Formato data breve** — Visualizzazione compatta della data (ad es. `DD.MM.YYYY`)
- **Formato data esteso** — Visualizzazione della data estesa (ad es. `D MMMM YYYY`)
- **Formato data/ora** — Visualizzazione combinata di data e ora

> **Nota.** Il vecchio indirizzo `/admin/settings/regional` rimanda a questa scheda.

### Funzioni

In **Piattaforma → Impostazioni → Funzioni** può attivare o disattivare singole funzioni. Consulti
[Opzioni delle funzionalità](#opzioni-delle-funzionalità).

### OAuth

Il server usa `CREDENTIAL_ENCRYPTION_KEYS` per salvare e usare i segreti dei
client. Se perde una chiave, la ripristini o configuri una nuova chiave e
sostituisca il segreto interessato. Consulti [Backup](18-backups.md).
Verifichi l’URL del token prima di salvarlo. Se modifica l’URL lasciando
vuoto il segreto, openZEV invia il segreto esistente al nuovo indirizzo.

Configuri i fornitori OAuth per l’accesso tramite account esterni in **Piattaforma → Impostazioni →
OAuth**.

- **Identificativo del fornitore (slug)** — ad esempio `github`.
- **Nome visualizzato** — nome che compare nella pagina di accesso.
- **Client ID** e **Client Secret** — credenziali ottenute dal fornitore. Dopo il salvataggio il
  segreto non è più visibile. Lo inserisca alla creazione del fornitore. Durante una modifica
  lasci vuoto il campo per conservare il segreto esistente.
- **URL di autorizzazione**, **URL del token** e **URL userinfo** — indirizzi degli endpoint del
  fornitore.
- **URL di reindirizzamento** — indirizzo di callback registrato presso il fornitore, ad esempio
  `https://app.example.com/api/v1/auth/oauth/callback/github/`. Il percorso deve essere
  `/api/v1/auth/oauth/callback/<slug>/` sull’host API da cui è iniziato l’accesso.
  In produzione il cookie vale per l’intero host. Se manca al momento del callback,
  l’accesso fallisce con `invalid_state`.
- **Scope** — ambiti OIDC separati da spazi (valore predefinito `openid email profile`).
- **Abilitato** — attiva o disattiva il fornitore.

**Prima di aggiornare**, verifichi nella documentazione del fornitore che
supporti PKCE con `S256` per l’accesso e il collegamento degli account.
Quando openZEV invia una richiesta con `code_challenge`, il fornitore deve
controllare il valore di `code_verifier`. Un accesso riuscito non basta a confermarlo.

Sospenda OAuth e aggiorni insieme tutte le istanze del backend con lo stesso
`SECRET_KEY`. Rimuova `code_verifier` dagli URL dei token nella console
**aggiornata**. Solo allora, se possibile, renda PKCE obbligatorio per il client
e riattivi OAuth. Ripeta le operazioni interrotte. Se torna a una versione
senza PKCE, tale obbligo può impedire l’accesso. Consulti le
[istruzioni per Helm](https://github.com/splattner/openzev/blob/main/charts/openzev/README.md#oauth-upgrades).

Per creare un account o ricevere un codice via e-mail per la prima password o passkey,
di norma occorre `email_verified: true`. Attivi **Consenti l’assenza dell’indicazione di
verifica e-mail** solo se il fornitore verifica la titolarità dell’indirizzo ma omette il campo.
Un valore esplicito `false` non è sufficiente. Neppure un indirizzo verificato collega
automaticamente un account esistente. L’utente accede con un metodo esistente e conferma
il collegamento nella pagina dell’account. Se richiede un secondo fattore al fornitore, questi
deve confermarlo sia per l’accesso sia per il collegamento.

Una password o passkey locale continua a funzionare anche dopo il blocco dell’accesso presso
il fornitore. Quando una persona lascia l’organizzazione, disattivi anche il suo account openZEV.

Per token e userinfo usi gli URL HTTPS finali. openZEV rifiuta i reindirizzamenti, controlla tutti
gli indirizzi di ogni endpoint, si collega direttamente a uno degli indirizzi verificati e
controlla il certificato TLS rispetto al nome host del fornitore. In produzione, per impostazione
predefinita sono ammessi solo indirizzi pubblici.

**Prima dell’aggiornamento.** Queste regole possono impedire la creazione di account tramite
fornitori che omettono l’indicazione di verifica e bloccare l’accesso tramite endpoint privati,
HTTP o con reindirizzamento. Per le identità già collegate openZEV non ripete il controllo
previsto alla creazione dell’account. Anche in questo caso gli endpoint devono essere ammessi e
raggiungibili.

Prima di aggiornare, controlli gli URL HTTPS finali del fornitore e l’opzione relativa alla
verifica e-mail. Verifichi che almeno un amministratore disponga di un metodo di accesso
alternativo funzionante. Se usa un fornitore privato attendibile con Compose, imposti
`OAUTH_ALLOW_PRIVATE_HOSTS=True` in `.env` della release (`backend/.env` per le immagini create
dai sorgenti). Con Helm usi `backend.extraEnv.OAUTH_ALLOW_PRIVATE_HOSTS: "True"`. L’opzione si
applica a tutti i fornitori e non autorizza l’uso di HTTP in produzione.

Controlli le [impostazioni del proxy in
uscita](01-getting-started.md#proxy-per-le-connessioni-in-uscita) per gli host degli endpoint
token e userinfo, anche per i fornitori privati.

> **Nota:** I percorsi legacy `/admin/features`, `/admin/oauth` e `/admin/settings/vat`
> reindirizzano alla scheda corrispondente nella pagina Impostazioni.

### Sicurezza

Il periodo di tolleranza generale non modifica i requisiti per l’[accesso con privilegi](11-roles-and-permissions.md#accesso-con-privilegi).

In **Piattaforma → Impostazioni → Sicurezza** può rendere obbligatoria l’autenticazione a due
fattori per tutti gli account e stabilire il periodo di tolleranza. Consulti [Ruoli e
autorizzazioni → Autenticazione a due fattori obbligatoria per
tutti](11-roles-and-permissions.md#obbligo-per-tutti-gli-utenti-amministratori).

Se il caricamento iniziale delle impostazioni non riesce, i comandi rimangono disattivati. Scelga
**Riprova** nell’avviso di errore per caricarle di nuovo senza ricaricare la pagina.

### Privacy

L’allegato B del [contratto di
partecipazione](03-participant-management.md#contratto-di-partecipazione) standard riguarda la
partecipazione, la misurazione e la fatturazione. In **Piattaforma → Impostazioni → Privacy**
spieghi come il portale tratta i dati per l’accesso, i registri di sicurezza e gli eventuali
servizi esterni. Mantenga coerenti le due informative. Una modifica dell’informativa pubblica
lascia invariato il contratto.

Indichi chi è il titolare del trattamento, come contattarlo, per quali scopi tratta i dati e a chi
li comunica. L’informativa è pubblica. Non inserisca dati degli account né credenziali.

Se la piattaforma è gestita in Svizzera, può scrivere «Questa piattaforma è gestita in Svizzera»
(in tedesco «Diese Plattform wird in der Schweiz betrieben»). Se comunica dati personali
all’estero, indichi i Paesi di destinazione e le eventuali garanzie o eccezioni applicabili.
Verifichi separatamente dove i servizi esterni trattano i dati.

Inserisca fino a 4’000 caratteri di testo semplice per lingua e scelga **Salva**. Negli inviti
l’informativa segue la lingua del lettore, nelle fatture quella della fattura. Se manca una
traduzione, openZEV cerca nell’ordine inglese, tedesco, francese e italiano. Se tutti i campi sono
vuoti, un messaggio indica che il gestore dell’istanza deve ancora pubblicare l’informativa.
Verifichi ogni traduzione tramite **Informativa sulla privacy** in fondo alla pagina di accesso o
nel menu dell’account.

In **Riquadri della mappa degli edifici** inserisca un modello di URL HTTPS come
`https://tiles.example.org/{z}/{x}/{y}.png` e l’attribuzione richiesta dal fornitore. Il
sottodominio `{s}.` e il suffisso `{r}` sono facoltativi. Chi consulta la mappa vede l’URL. Non
inserisca chiavi segrete. Il fornitore vede l’indirizzo IP di chi consulta la mappa e l’area
visualizzata. Scelga un fornitore che accetti un’attribuzione in testo semplice accanto a quella
di OpenStreetMap. Non sono supportati link o loghi personalizzati.

Per ripristinare l’impostazione predefinita scelga **Usa OpenStreetMap** per svuotare entrambi i
campi, poi **Salva**. Le mappe già aperte recepiscono la modifica al prossimo aggiornamento delle
impostazioni. Per vederla subito, ricarichi la pagina dei partecipanti.

Attivi la [mappa dei partecipanti](03-participant-management.md#mappa) in **Funzioni**. Quando la
mappa è attiva, la ricerca automatica invia via, NPA e località dell’edificio a OpenStreetMap
Nominatim, indipendentemente dal fornitore dei riquadri. **Trova dall’indirizzo** invia gli stessi
dati anche con la mappa disattivata. Se desidera evitare questa richiesta, inserisca le coordinate
manualmente. Escluda dati personali o riservati dalle [richieste al servizio pubblico
Nominatim](https://operations.osmfoundation.org/policies/nominatim/).

Le **Statistiche dell’installazione** contano separatamente ogni rapporto
di fatturazione, anche quando più rapporti fanno capo alla stessa parte.
Per aggiornare i conteggi, chiuda e riapra l’anteprima. Chi ha accesso alla
shell del backend può ottenere lo stesso JSON con
`python manage.py preview_installation_statistics`.

### IVA

Configuri le aliquote in **Piattaforma → Impostazioni → IVA**. Per la procedura e le regole sui
periodi di validità, consulti [Impostazioni IVA](#impostazioni-iva).

## Registro di audit

Il registro di audit raccoglie gli eventi relativi alle operazioni privilegiate, alle azioni che
incidono sulla fatturazione e alle operazioni distruttive. Le nuove voci si aggiungono in coda. Le
voci esistenti sono di sola lettura.

- In **Piattaforma → Panoramica → Registro di audit** (`/admin/audit`) gli amministratori possono
  vedere **tutti** gli eventi della piattaforma.
- In **Configurazione → Impostazioni → Registro di audit** (`/zev-settings/audit`) gli
  amministratori, i gestori e gli utenti con accesso in lettura vedono gli eventi della comunità
  selezionata. I gestori e gli utenti con accesso in lettura non vedono gli eventi globali né
  quelli di altre comunità a cui non hanno accesso. Fa stato la comunità scelta sopra il titolo
  della pagina. Non c’è un secondo selettore nella scheda. Il vecchio indirizzo `/audit-logs`
  rimanda a questa scheda.

La barra degli strumenti offre la ricerca e i filtri per categoria, autore, stato e intervallo di
date. Nella vista della piattaforma trova anche un selettore del RCP e, sotto la barra, la sezione
espandibile **Filtri tecnici** con **Codice azione**, **Tipo di oggetto** e **ID oggetto**.

La ricerca considera il riepilogo, l’oggetto e il tipo di azione, senza distinguere maiuscole e
minuscole. Inserisca al massimo 50 caratteri. I filtri di testo si applicano quando preme
**Invio** o esce dal campo. Cambiando comunità in **Configurazione → Impostazioni → Registro di
audit** si azzera la ricerca. Il filtro della comunità nella vista della piattaforma la conserva.
**Cancella filtri** elimina anche il testo non ancora confermato. Se raggiunge il [limite di
richieste](16-api-keys.md#limiti-di-richieste), attenda il tempo indicato prima di riprovare.

Per aprire un evento, faccia clic sul riepilogo oppure lo selezioni con la tastiera e prema
**Invio** o la barra spaziatrice. Un riquadro mostra ora, stato, categoria, azione, autore,
oggetto, ID della richiesta e dell’evento, motivo, campi modificati e metadati. Se la finestra è
larga, accanto ai dettagli restano visibili le colonne che identificano ciascun evento. Selezioni
un’altra riga per passare ai dettagli dell’evento corrispondente. Nelle finestre strette i
dettagli occupano lo spazio del registro finché non li chiude con **×** o **Esc**.

Per consultare l’attività di un account, in **Piattaforma → Account → Utenti** scelga **Visualizza
attività** sulla riga dell’account. Il registro si apre con il filtro già impostato.

Per trovare gli accessi completati, filtri per account e per codice azione `auth.login`. I
metadati indicano il metodo e l’eventuale secondo fattore. La verifica dell’e-mail, il callback
OAuth e l’uso di un link generano eventi separati. Per gli accessi meno recenti potrebbe figurare
solo uno di questi eventi.

Per individuare gli invii non riusciti dopo una richiesta di cambio dell’indirizzo e-mail, filtri
per codice azione `auth.email_change.failed` e stato **Non riuscito**. I metadati riportano
`mail_failed`.

La conferma di registrazione o di reimpostazione della password non indica se l’e-mail
è stata inviata. Cerchi `Could not queue account link` nei log dell’API. Se la cache non
è disponibile, la registrazione restituisce `503` e la reimpostazione della password
il consueto `202`. Imposti un avviso se l’attesa in coda si avvicina a cinque minuti
o se `accounts.tasks.deliver_account_link` segnala più volte richieste mancanti o
scadute. Riservi capacità per queste attività anche durante i backup e la fatturazione.
Se l’e-mail non arriva, chieda alla persona di riprovare 15 minuti dopo l’ultima richiesta.

### Scaricare il registro di audit filtrato

Imposti **Dal** e **Al** per selezionare giornate intere secondo l’ora svizzera, incluse entrambe
le date. Può lasciare vuoto uno dei campi o entrambi. Applichi i filtri e scelga **Scarica JSON**.
Il file contiene tutti gli eventi corrispondenti, dal più recente al più vecchio. Nella vista
della comunità l’esportazione riguarda solo il RCP selezionato. Nella vista della piattaforma, per
ottenere lo stesso risultato selezioni un RCP.

Se i risultati superano **5’000 eventi**, restringa il periodo o aggiunga filtri. Non viene
generato un file parziale. Il download rimane disattivato finché ci sono filtri da applicare o se
non vi sono risultati.

Il file contiene gli ID degli eventi, degli account e delle comunità, la data e l’ora, i ruoli e i
codici. Sono esclusi nomi, ID degli oggetti, testo libero, dati di rete, modifiche e metadati.
Tratti gli identificativi come dati riservati. Alla preparazione del file, openZEV registra ogni
esportazione non vuota.

L’API offre `GET /api/v1/audit/events/` per l’elenco, `GET /api/v1/audit/events/export/` per il
download JSON e `GET /api/v1/audit/events/{id}/` per il dettaglio. Per il modello dei dati e le
regole di oscuramento consulti la specifica
[2026-05-audit-log-and-operational-traceability.md](../../specs/2026-05-audit-log-and-operational-traceability.md).

### Conservazione degli indirizzi IP

Per ogni evento vengono registrati l’indirizzo IP e il browser (user agent) della richiesta che lo
ha generato. Questi dati personali non servono più quando non è più possibile indagare
sull’accaduto. Una procedura giornaliera li cancella dopo 365 giorni. L’evento resta nel registro
con l’indicazione di chi ha eseguito l’azione, su quale oggetto e quando.

Dopo 730 giorni la stessa procedura cancella l’indirizzo del destinatario e il testo degli errori
dai tentativi di invio delle fatture per e-mail. Lo stato dell’invio rimane visibile. I link di
accesso, verifica e invito usati, revocati o scaduti vengono eliminati 30 giorni dopo aver cessato
di funzionare.

Chi gestisce l’istanza può configurare i termini di conservazione tramite le variabili d’ambiente.
Il valore `0` disattiva il passaggio corrispondente.

| Impostazione | Oggetto |
|---|---|
| `PRIVACY_AUDIT_NETWORK_RETENTION_DAYS` | Giorni di conservazione dell’indirizzo IP e dello user agent di un evento (di norma 365). |
| `PRIVACY_EMAIL_LOG_RETENTION_DAYS` | Giorni di conservazione del destinatario e del testo di errore delle e-mail di fatturazione (di norma 730). |
| `PRIVACY_TOKEN_GRACE_DAYS` | Giorni prima dell’eliminazione di un link monouso non più valido (di norma 30). |
| `PRIVACY_NOTIFICATION_READ_RETENTION_DAYS` | Giorni di conservazione di una notifica dopo la lettura (di norma 30). |
| `PRIVACY_NOTIFICATION_UNREAD_RETENTION_DAYS` | Giorni di conservazione di una notifica non letta dal momento della ricezione (di norma 180). |

Per vedere quali dati verrebbero rimossi dalla procedura giornaliera, esegua `manage.py
openzev_privacy_sweep --dry-run`. Se il servizio di pianificazione non è attivo, può eseguire la
procedura manualmente con `manage.py openzev_privacy_sweep`. **La cancellazione è irreversibile.**
Se il destinatario è stato cancellato dal registro, non può ripetere un tentativo di invio non
riuscito. Avvii un nuovo invio della fattura.

## Stato del sistema

**Piattaforma → Panoramica → Stato del sistema** (`/admin/health`) mostra un’istantanea di sola
lettura dell’infrastruttura della piattaforma:

![Stato del sistema](../screenshots/10b-admin-health.png)

- **OAuth e link di accesso** — indica se le chiavi del server sono configurate correttamente. Per le credenziali salvate usi la [verifica offline](18-backups.md#protezione-di-oauth-e-dei-link-riutilizzabili).
- **Banca dati** — motore (PostgreSQL/SQLite) e dimensioni; `degraded` se la sonda fallisce
- **Celery** — worker che rispondono al ping e messaggi in attesa nella coda predefinita. Zero
  indica una coda vuota. Se manca il conteggio, non è stato possibile leggere il numero di
  messaggi. Se il ping non riesce, lo stato è `unknown`.
- **E-mail** — backend configurato (SMTP, console, memoria o backend personalizzato).
- **Dati energetici** — se sono attivi i [dati energetici personali](20-energy-data.md), indica il
  numero di fonti configurate (comprese quelle scollegate), se è impostata la chiave di cifratura e
  quali fonti non sono sincronizzate da tempo. Lo stato `unknown` indica che la funzione è
  disattivata o che non è stato possibile eseguire il controllo. La scheda ne indica il motivo.
  Il controllo riguarda solo le fonti di previsioni con aggiornamenti pianificati.
  Con le impostazioni predefinite, tra due aggiornamenti di forecast.solar possono passare fino a quattro ore.

La pagina rileva lo stato all’apertura della scheda, senza aggiornamenti automatici. Se un singolo
controllo non riesce, gli altri risultati restano disponibili.

### Avvisi sulle attività critiche

[Attivi gli avvisi per e-mail](10-email-configuration.md#avvisi-per-il-gestore-dellistanza) per
gli errori definitivi di backup, ripristino, fatturazione, invio di e-mail, esportazione,
cancellazione dei dati personali, aggiornamento delle fonti di dati e ricezione SDAT. Tra i [casi
segnalati](https://github.com/splattner/openzev/blob/main/docs/specs/2026-09-observability-logging-and-metrics.md#61-critical-job-alerts)
rientrano anche gli errori di eliminazione dei file di backup e di esportazione e i flussi di
prezzi malformati. Le attività saltate e i rifiuti di sovrascrivere prezzi già fatturati non
generano avvisi.

Ogni e-mail indica l’ora UTC, il tipo di attività, l’ID da cercare nei log dei worker e un
controllo consigliato. Non contiene argomenti, testo dell’errore, dati dei clienti o file. Prima
di ripetere la fatturazione controlli il [registro di audit](#registro-di-audit), le bozze
salvate, i PDF e la cronologia degli invii. Il destinatario potrebbe aver già ricevuto la fattura.

I worker che condividono la cache mettono in coda al massimo un avviso per tipo di attività ogni
15 minuti, o ogni 24 ore per le tariffe, le fonti di dati energetici e il ritiro delle consegne
SDAT. Se l’inserimento in coda non riesce, un nuovo avviso dello stesso tipo è possibile dopo
un minuto. Per ogni combinazione di
ID e tipo di attività viene effettuato un solo tentativo di consegna in 24 ore. La rimozione di
voci dalla cache può azzerare questi limiti. L’e-mail può arrivare in ritardo. Non è previsto un
nuovo invio.

**Se l’e-mail non arriva**, controlli il destinatario, la cache condivisa, il broker e il server
SMTP. Cerchi `Could not queue job failure alert` o `Could not deliver job failure alert` nei log
dei worker. Se il processo principale del worker è ancora attivo, può segnalare l’arresto di un
processo figlio. Se si arresta l’intero worker, l’avviso può partire solo al successivo recupero
delle attività bloccate. Monitori questi servizi anche separatamente.

## Chiavi API

Le integrazioni automatiche, come le importazioni e gli script di monitoraggio, si autenticano
con chiavi API personali.

- In **Account → Token e chiavi** ogni utente può creare una chiave con nome e scadenza o
  revocarla. Si veda [Chiavi API](16-api-keys.md).
- In **Piattaforma → Account → Token e chiavi** (`/admin/accounts/tokens`) gli amministratori
  possono filtrare le credenziali per utente, tipo o stato e revocarle singolarmente con
  **Revoca**. Se non vi sono credenziali, non compaiono conteggi né filtri. Se i filtri
  escludono tutte le credenziali, scelga **Cancella filtri** per rivedere l’elenco. Solo i
  titolari possono creare le proprie credenziali. I vecchi link alle chiavi API rimandano qui.

> **Sicurezza:** Le chiavi API conferiscono gli stessi diritti di accesso dell’account a cui
> appartengono. Le protegga come le password e revochi subito quelle inutilizzate o esposte a terzi.

## Impostazioni IVA

Gli amministratori configurano le aliquote IVA in **Piattaforma → Impostazioni → IVA**.

![Impostazioni IVA](../screenshots/13-admin-vat-settings.png)

Scelga **Aggiungi aliquota IVA** o la matita sulla riga di un’aliquota esistente. Indichi
l’aliquota e la data **Valida dal**. La percentuale viene salvata con due decimali. Per aprire
il calendario selezioni il campo della data. Se l’aliquota è valida a tempo indeterminato,
lasci vuoto il campo **Data di fine (facoltativa)**.

La tabella contrassegna l’aliquota attuale con **In vigore oggi**. Se sono configurate aliquote ma
nessuna è in vigore oggi, sopra la tabella compare un avviso. Per le fatture fa stato l’aliquota in
vigore l’ultimo giorno del periodo di fatturazione.

### Come funziona l’IVA

1. Il gestore sceglie il **Trattamento IVA** nelle [Impostazioni del
   RCP](02-zev-setup.md#configurazione-delliva). Per *Soggetto a IVA* occorre anche il **Numero IVA**.
2. Un amministratore configura le aliquote applicabili in **Piattaforma → Impostazioni → IVA**.
3. Quando genera le fatture, openZEV cerca l’aliquota in vigore alla data di fine del periodo
   di fatturazione.

Per un RCP con l’opzione *Non soggetto a IVA* le fatture sono emesse senza IVA. Se per un periodo
di fatturazione non è in vigore alcuna aliquota, il valore predefinito è **0%** in tutte le modalità.

## Modelli PDF delle fatture

Gli amministratori possono gestire il modello HTML/CSS utilizzato per la generazione di fatture PDF
in **Piattaforma → Modelli → Modelli PDF** (`/admin/templates/pdf`).

![Modelli PDF](../screenshots/14-admin-pdf-templates.png)

- Selezioni la scheda del modello da modificare (fattura, contratto di partecipazione, conteggio
  annuale o nota di credito).
- Il riquadro **Campi disponibili** elenca i campi supportati con esempi. Nella vista del codice
  sorgente può cercare un campo per segnaposto o descrizione. Faccia clic sul segnaposto per
  inserirlo in corrispondenza del cursore. Se tiene premuto Maiusc mentre fa clic, il cursore
  resta nella posizione originale. I tag per i cicli inseriscono un blocco da completare.
- **Anteprima** mostra un PDF con dati di esempio generato con lo stesso procedimento usato per i
  documenti emessi. Può anche visualizzare il codice sorgente del modello.
- **Predefinito integrato** indica che sulla piattaforma non è stata salvata alcuna variante del
  modello. **Personalizzato** indica che ne è stata salvata una. **Modifiche non salvate** si
  riferisce invece alle modifiche ancora aperte nell’editor.
- **Ripristina il predefinito integrato** compare per i modelli personalizzati salvati. Se conferma,
  elimina subito la versione personalizzata e sostituisce le modifiche in corso con il modello
  fornito con la versione attuale di openZEV. Se annulla, l’editor rimane invariato.
- Le modifiche si applicano ai PDF generati in seguito. I PDF già salvati restano invariati finché
  non li **rigenera**. Può rigenerare il PDF di una singola fattura. Gli amministratori possono
  rigenerare i PDF di un intero periodo di fatturazione.

In un conteggio annuale personalizzato, inserisca `{{ cross_year_warning }}`
sopra la tabella delle fatture per indicare i periodi esclusi dai totali.
L’anteprima mostra un esempio. Se tutte le fatture rientrano nell’anno,
il campo rimane vuoto.

Sugli schermi stretti, negli editor dei PDF e delle e-mail, l’elenco dei campi compare sotto
l’editor. L’anteprima del PDF è più bassa per facilitare la consultazione dei campi.

Apra l’anteprima del PDF con lo zoom al 100% per verificare l’impaginazione in formato A4.
L’anteprima non include la sezione pagamento della QR-fattura. Per avvisare gli utenti quando
in una bozza mancano dati di pagamento, inserisca `{% if draft_payment_warning %}{{
tr.draft_payment_warning }}{% endif %}` nei modelli di fattura personalizzati.

Il modello PDF predefinito include l’eventuale seconda riga dell’indirizzo del destinatario. Se
usa un modello personalizzato, aggiunga il codice seguente dopo la prima riga dell’indirizzo
oppure ripristini il modello predefinito.

```html
{% if participant.address_line2 %}{{ participant.address_line2 }}<br>{% endif %}
```

Usi `producer_credit_chf` con il relativo segno per le vendite locali e le immissioni in rete
escluse dalla base imponibile memorizzata. Per i rimborsi spese (partite di giro) usi
`pass_through_chf`. Se almeno uno dei due importi è diverso da zero, mostri il subtotale delle
forniture. Ripristini il modello predefinito oppure usi le righe seguenti.

```html
<tr>
  {% if producer_credit_chf or pass_through_chf %}
  <td>{{ tr.supplies_subtotal }}</td><td>CHF {{ invoice.vat_base_chf|floatformat:2 }}</td>
  {% else %}
  <td>{{ tr.subtotal }}</td><td>CHF {{ invoice.subtotal_chf|floatformat:2 }}</td>
  {% endif %}
</tr>
{% if invoice.vat_rate > 0 %}
<tr><td>{{ tr.vat }} ({{ vat_rate_percent|floatformat:1 }}%)</td><td>CHF {{ invoice.vat_chf|floatformat:2 }}</td></tr>
{% endif %}
{% if pass_through_chf %}
<tr><td>{{ tr.pass_through }}</td><td>CHF {{ pass_through_chf|floatformat:2 }}</td></tr>
{% endif %}
{% if producer_credit_chf %}
<tr><td>{{ tr.producer_credit }}</td><td>CHF {{ producer_credit_chf|floatformat:2 }}</td></tr>
{% endif %}
```

## Modelli di e-mail

Gli amministratori gestiscono i modelli di e-mail predefiniti per l’intera piattaforma in
**Piattaforma → Modelli → Modelli e-mail** (`/admin/templates/email`).

> **Nota.** I gestori possono personalizzare l’e-mail della fattura in **Impostazioni del RCP →
> Documenti ed e-mail**. Consulti [Configurazione del RCP](02-zev-setup.md#modelli-di-e-mail) per
> le personalizzazioni della comunità e [Configurazione della posta
> elettronica](10-email-configuration.md) per le impostazioni SMTP e il controllo degli invii.

### Panoramica

openZEV usa otto modelli di e-mail.

| Modello | Quando viene usato |
| --- | --- |
| **E-mail fattura** | Accompagna la fattura inviata a un partecipante. |
| **E-mail di invito** | Contiene un link di invito riutilizzabile. Parte quando un gestore sceglie **Invia link di invito** sulla riga del partecipante. |
| **E-mail di verifica** | Permette di verificare l’indirizzo e-mail. |
| **E-mail con link di accesso** | Il partecipante richiede un link di accesso tramite il codice QR della fattura (si veda [Accesso del partecipante tramite fattura](02-zev-setup.md#accesso-del-partecipante-tramite-fattura)). |
| **Invito al team** | Invita un nuovo membro a creare il proprio account. Usi `{team_name}`, `{link_url}` e `{valid_days}`. |
| **E-mail di invito all’accesso** | Chi riceve diritti di gestione o consultazione di una comunità e non dispone di credenziali indipendenti può configurare l’accesso e impostare una password tramite il link, valido 7 giorni. |
| **E-mail di avviso di accesso** | Informa chi dispone già di credenziali indipendenti che ha ottenuto l’accesso a una comunità. |
| **E-mail documento consegnato** | Se durante la consegna di un documento il gestore seleziona **Avvisa anche i partecipanti per e-mail**, il messaggio contiene un link a **I miei documenti**, senza allegati (si veda [Documenti consegnati](09-invoice-management.md#documenti-consegnati)). |

Per impostazione predefinita, le e-mail con la fattura o il link di accesso, l’invito e l’avviso
relativi all’accesso alla comunità e la notifica di consegna di un documento usano la lingua di
fatturazione della comunità. Gli inviti al team usano la lingua scelta dal mittente in openZEV.
Gli inviti ai partecipanti e le e-mail di verifica della registrazione sono in francese o in
italiano se chi avvia l’operazione usa openZEV in una di queste lingue, altrimenti in inglese.
L’editor mostra il modello predefinito in inglese. Un modello personalizzato
sostituisce tutte le traduzioni del messaggio.

Se modifica solo l’oggetto di un modello predefinito, anche il testo inglese
diventa quello predefinito per tutte le lingue.

Anche le e-mail per reimpostare la password, quelle relative al cambio di indirizzo e-mail e gli
avvisi di sicurezza seguono la lingua di chi avvia l’operazione (francese o italiano, altrimenti
inglese).
Questi testi non sono personalizzabili.

L’**E-mail con link di accesso** serve unicamente a trasmettere `{link_url}`. Il destinatario non
riceve copie di altri documenti. Se nel testo personalizzato usa un segnaposto inesistente,
openZEV invia il testo predefinito con un link funzionante.

Gli amministratori possono modificare l’oggetto e il testo predefiniti di ogni modello. Per
l’e-mail della fattura, i gestori possono personalizzare separatamente i due campi per la propria
comunità.

### Accesso ai modelli di e-mail

1. Apra **Piattaforma → Modelli → Modelli e-mail**.
2. Scelga una delle otto schede, una per tipo di modello.

![Modelli di e-mail nell’amministrazione della piattaforma](../screenshots/14b-admin-email-templates.png)

### Modifica di un modello

1. Selezioni la scheda del modello da modificare, ad esempio **E-mail fattura**.
2. Modifichi l’**Oggetto** o il **Messaggio**. Il limite di 500 caratteri per l’oggetto comprende i segnaposto.
3. Faccia clic su **Salva**.

L’editor usa un carattere a spaziatura fissa per agevolare la lettura e la modifica dei
segnaposto.

### Variabili del modello

In tutti i modelli può inserire segnaposto nel formato `{variable_name}` nell’oggetto o nel corpo
del messaggio. All’invio openZEV li sostituisce con i valori effettivi.

Il riquadro **Campi disponibili** elenca le variabili del modello selezionato con descrizioni
tradotte, valori di esempio e numero di occorrenze. Può raggiungere e scorrere il riquadro con la
tastiera. Usi la ricerca per filtrare l’elenco per segnaposto o descrizione. Faccia clic su un
segnaposto per inserirlo in corrispondenza del cursore. Se tiene premuto **Maiusc** durante il
clic, il cursore resta nella posizione originale.

#### Variabili per le fatture

Consulti [Configurazione della posta elettronica → Modelli di
e-mail](10-email-configuration.md#modelli-di-e-mail) per i segnaposto delle e-mail di fatturazione.

#### Variabili per le e-mail di benvenuto

| Variabile | Descrizione |
| --- | --- |
| `{participant_name}` | Nome completo del partecipante |
| `{inviter_name}` | Nome della persona che ha aggiunto il partecipante |
| `{zev_name}` | Nome del RCP |
| `{link_url}` | Link di invito riutilizzabile |
| `{expiry_date}` | Data di scadenza del link di invito nel formato previsto |

#### Variabili per la consegna dei documenti

| Variabile | Descrizione |
| --- | --- |
| `{participant_name}` | Nome completo del partecipante |
| `{zev_name}` | Nome del RCP |
| `{title}` | Titolo del documento consegnato |
| `{inbox_url}` | Link alla pagina **I miei documenti** del partecipante |

#### Variabili per le e-mail di verifica

| Variabile | Descrizione |
| --- | --- |
| `{verify_url}` | URL del link di verifica e-mail |

#### Variabili per i link di accesso

| Variabile | Descrizione |
| --- | --- |
| `{participant_name}` | Nome completo del partecipante |
| `{zev_name}` | Nome del RCP |
| `{link_url}` | Link di accesso monouso |
| `{valid_minutes}` | Durata di validità del link in minuti |

Se il salvataggio non riesce, l’editor mantiene le modifiche e mostra il messaggio di convalida del
server quando disponibile, in modo da poter correggere il modello e riprovare.

### Indicatore di personalizzazione

Se per la piattaforma non è stata salvata una versione personalizzata, l’editor mostra
**Predefinito integrato**. In caso contrario mostra **Personalizzato**. **Modifiche non salvate**
indica che ha modificato il testo nell’editor. La modifica ha effetto solo dopo il salvataggio.

### Ripristino dei valori predefiniti

Se ha salvato una personalizzazione, accanto a **Salva** compare **Ripristina il predefinito
integrato**. La finestra di conferma indica il modello selezionato. Se conferma, openZEV elimina
subito la personalizzazione della piattaforma, scarta le modifiche in corso e carica il testo
predefinito della versione attuale. Le personalizzazioni dell’e-mail della fattura dei singoli RCP
e i messaggi già inviati restano invariati.

Per i modelli senza personalizzazioni il pulsante di ripristino non compare.

## Gestione delle fatture

Gli amministratori possono visualizzare e gestire tutte le fatture su tutti i RCP in **Piattaforma →
Panoramica → Fatture** (`/admin/invoices`).

![Gestione delle fatture nella vista dell’amministratore](../screenshots/17-admin-invoices.png)

### Panoramica

La tabella comprende **tutte le fatture della piattaforma**, indipendentemente dal RCP. Può
cercare le fatture e ordinare le righe.

| Colonna | Descrizione |
|---|---|
| **Numero** | Link alla fattura (ad esempio `INV-00001`). Tornando indietro si riapre la scheda Fatture della piattaforma. |
| **RCP** | Comunità a cui appartiene la fattura |
| **Partecipante** | Nome del partecipante |
| **Periodo** | Periodo di fatturazione |
| **Totale (CHF)** | Totale della fattura. La valuta figura nell’intestazione e le celle riportano solo l’importo. |
| **Stato** | Bozza, Approvata, Inviata, Pagata o Annullata |
| **Azioni** | Icona del cestino se la fattura può essere eliminata |

### Ricerca e filtri

- Nel campo di **ricerca** sopra la tabella inserisca il numero della fattura, il RCP, il
  partecipante o il periodo.
- Nel menu **Stato** accanto al campo di ricerca scelga lo stato da visualizzare.
- Faccia clic sull’intestazione di una colonna per ordinare le righe secondo quella colonna.

### Eliminazione delle fatture

Gli amministratori possono eliminare direttamente da questa pagina le fatture senza pagamenti
registrati né note di credito. Se ci sono pagamenti o note di credito, il pulsante **Elimina** non
compare. Per correggere la fattura usi una nota di credito.

1. Selezioni l’icona del cestino nella colonna **Azioni**.
2. Controlli il numero di fattura, la comunità e il partecipante prima di confermare la cancellazione.

> **Attenzione:** L’eliminazione di una fattura è permanente e non può essere annullata. La fattura
> e il relativo PDF associato vengono rimossi.

## Opzioni delle funzionalità

In **Piattaforma → Impostazioni → Funzioni** può attivare o disattivare singole funzioni per
l’intera istanza. Le impostazioni valgono sia per l’interfaccia sia per l’API.

### Opzioni attuali

| Nome della funzione | Valore predefinito | Effetto |
| --- | --- | --- |
| `zev_self_registration_enabled` | `true` | Consente di registrarsi autonomamente dalla pagina di accesso e creare un proprio RCP. |
| `feasibility_calculator_enabled` | `false` | Rende disponibile il [calcolatore di fattibilità](13-feasibility-calculator.md) ad amministratori, gestori e utenti con accesso in lettura. |
| `participant_geocoding_enabled` | `false` | Cerca i perimetri degli edifici su OpenStreetMap per la [mappa dei partecipanti](03-participant-management.md#mappa). Invia gli indirizzi degli edifici al servizio pubblico Nominatim. |
| `supplementary_energy_data_enabled` | `true` se è impostata `INTEGRATION_ENCRYPTION_KEYS`, altrimenti `false` | I partecipanti con un impianto fotovoltaico a valle del contatore possono collegare i [dati energetici personali](20-energy-data.md) tramite Solar Manager, invio diretto o file. I dati servono solo a fini statistici e non incidono sulla fatturazione. Solar Manager accede al cloud del fornitore e richiede la chiave di cifratura. |
| `live_energy_data_enabled` | `false` | Abilita i dati in tempo reale, le previsioni di produzione e le fonti gestite dalla comunità. Richiede anche `supplementary_energy_data_enabled`. Questi dati non incidono sulla fatturazione. |
| `analytics_tokens_enabled` | `false` | I [token di analisi](21-analytics-and-grafana.md) in sola lettura trasmettono dati di misura a strumenti esterni. Gli amministratori e chi ha accesso in gestione o consultazione possono condividere i dati dell’intera comunità. I partecipanti possono condividere i propri. |
| `price_feed_enabled` | `false` | Consente ai membri delle comunità abilitate di creare [token per il flusso dei prezzi](23-price-feed.md) in sola lettura per una comunità. Disattivando la funzione, ne blocca la creazione e l’uso. Può ancora vedere e revocare i token esistenti. |
| `mcp_server_enabled` | `false` | Permette agli assistenti IA di leggere i dati di openZEV tramite l’[endpoint MCP](19-ai-assistants.md) con la chiave API di un utente. Le risposte vengono inviate al fornitore del modello linguistico (LLM) dell’assistente. |

### Determinazione dello stato

Per ogni funzione openZEV verifica le impostazioni nel seguente ordine di precedenza.

1. Variabile d’ambiente `FEATURE_<FLAG_NAME_IN_UPPERCASE>`.
2. Valore salvato nella banca dati tramite **Piattaforma → Impostazioni → Funzioni**.
3. Valore predefinito nel codice. Per `supplementary_energy_data_enabled`, finché non modifica
   l’impostazione in **Funzioni**, il valore è attivo se è impostata
   `INTEGRATION_ENCRYPTION_KEYS`.
4. In assenza di altre impostazioni, `false`.

Per `zev_self_registration_enabled`, la variabile di ambiente è:

```dotenv
FEATURE_ZEV_SELF_REGISTRATION_ENABLED=true
```

### Gestione delle opzioni nell’interfaccia

Apra **Piattaforma → Impostazioni → Funzioni**. Per ogni funzione trova il nome, la descrizione e
un interruttore per attivarla o disattivarla. Le modifiche hanno effetto immediato.

### Precedenza delle variabili d’ambiente

Usi una variabile d’ambiente per imporre un valore che abbia la precedenza sull’impostazione
nell’interfaccia. In **Funzioni** compare il nome della variabile. L’interruttore è disattivato
perché una modifica non avrebbe effetto.

Esempio:

```dotenv
FEATURE_ZEV_SELF_REGISTRATION_ENABLED=false
```

Per applicare una modifica a `.env` ricrei i container dell’applicazione e del worker Celery. Un semplice
riavvio con `docker compose restart` mantiene i valori precedenti. Nella cartella della release
esegua:

```bash
docker compose up -d
```

Se usa le immagini create dai sorgenti, modifichi `backend/.env` ed esegua il comando nella
cartella principale del progetto. Per l’immagine fullstack usi
`docker compose -f docker-compose.fullstack.yml -f docker-compose.override.yml up -d`.
Ometta `-f docker-compose.override.yml` se non usa un file di override.

### Esempio di disattivazione della registrazione autonoma dei RCP

Quando disattiva `zev_self_registration_enabled`, la registrazione autonoma non è più disponibile
né nell’interfaccia né tramite l’API.

- Verifichi che sulla pagina di accesso non compaia più **Crea account**.
- Controlli che `GET /api/v1/auth/registration-enabled/` restituisca `{"enabled": false}`.
- Il backend blocca `POST /api/v1/auth/register/` (HTTP 403).

### Accesso alle API

#### Lettura delle opzioni

- `GET /api/v1/auth/feature-flags/`
- Riservato agli amministratori. Restituisce l’elenco completo delle opzioni usato nelle
  impostazioni della piattaforma.

#### Consultazione pubblica dello stato della registrazione autonoma

- `GET /api/v1/auth/registration-enabled/`
- Pubblico. Restituisce solo `{"enabled": bool}` per la pagina di accesso, senza elencare le altre
  opzioni.

#### Aggiornamento di un’opzione

- `PATCH /api/v1/auth/feature-flags/<id>/`
- Riservato agli amministratori

Esempio di payload:

```json
{
  "enabled": false
}
```

### Uso per lo sviluppo

Le opzioni delle funzioni sono registrate nel codice del backend e sincronizzate con la banca
dati.

Aggiunga una funzione in `backend/accounts/models.py`.

```python
FeatureFlag.register(
    "my_new_feature",
    default=False,
    description="Explain what this feature controls.",
)
```

Per verificare il valore di un’opzione nel backend usi il codice seguente.

```python
if FeatureFlag.is_enabled("my_new_feature"):
    # codice eseguito quando la funzione è attiva
    ...
```

Le pagine di amministrazione del frontend leggono l’elenco completo tramite `GET
/api/v1/auth/feature-flags/`, riservato agli amministratori. Il codice che non richiede
autenticazione, ad esempio quello della pagina di accesso, deve usare l’endpoint pubblico `GET
/api/v1/auth/registration-enabled/`.
