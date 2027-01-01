# Ruoli e autorizzazioni

## Account e accesso

Gli **amministratori** gestiscono la piattaforma e possono amministrare tutte le comunità. Tutti gli
altri account hanno il ruolo **Utente** sulla piattaforma. Una stessa persona può gestire una
comunità, avere accesso in lettura a un’altra e partecipare a una terza. Anche un [account senza
comunità](#account-senza-comunità) può accedere alla piattaforma.

![Scheda Persone e accesso](../screenshots/06d-zev-people.png)

## Tabella dei diritti di accesso

| Funzionalità | Amministratore | Gestore | Utente con accesso in lettura | Partecipante |
| --- | --- | --- | --- | --- |
| **Partecipanti** | Gestione in tutti i RCP | Gestione nel proprio RCP | Consultazione nel proprio RCP | Solo profilo del proprio account |
| [**Archivio ZIP dei dati del partecipante**](03-participant-management.md#esportazione-dei-dati-di-un-partecipante) | Preparazione per qualsiasi comunità | Preparazione nelle comunità attive | — | — |
| **Punti di misura** | Gestione in tutti i RCP | Gestione nel proprio RCP | Consultazione nel proprio RCP | Consultazione dei propri contatori |
| **Dati di misura** | Importazione e consultazione in tutti i RCP | Importazione e consultazione nel proprio RCP | Consultazione nel proprio RCP | Letture dei propri contatori |
| [**Risparmio**](06-metering-analysis.md#stima-del-risparmio) | Letture ufficiali nei RCP attivi | Letture ufficiali nel proprio RCP e dati fotovoltaici personali come partecipante | Solo per la propria partecipazione | Solo per la propria partecipazione |
| **Tariffe** | Gestione in tutti i RCP | Creazione e modifica nel proprio RCP | Consultazione e download della panoramica | Prezzi nelle fatture e nelle panoramiche ricevute |
| **Fatture** | Gestione in tutti i RCP | Creazione, approvazione e invio nel proprio RCP | Consultazione e download dei PDF | Copie ricevute in I miei documenti |
| **Modelli di e-mail** | Gestione dei modelli predefiniti | Personalizzazione nel proprio RCP | Consultazione | — |
| **Impostazioni** | Impostazioni globali e dei RCP | Impostazioni del RCP e concessione dell’accesso | Consultazione | Profilo dell’account |
| **Pannello di amministrazione** | Accesso completo | — | — | — |

### Concessione dell’accesso

In [Configurazione → Impostazioni → Persone e accesso](02-zev-setup.md#scheda-persone-e-accesso),
i gestori e gli amministratori possono concedere diritti di gestione o di sola lettura. Anche
l’**emittente** e il **rappresentante presso il gestore di rete** possono gestire la comunità per
la durata del loro mandato. Essere proprietari di un fondo non conferisce di per sé alcun diritto
di accesso.

Conceda ai revisori l’accesso in **Consultazione (sola lettura)** per leggere il registro di audit o
scaricare rapporti e archivi di trasferimento. Il livello *Consultazione (sola lettura)* compare
accanto al nome della comunità. Solo i gestori e gli amministratori possono preparare un archivio
ZIP dei dati di un partecipante.

Per un **partecipante** [colleghi la partecipazione a un
account](#creazione-di-un-account-per-un-partecipante). Chi dispone anche di diritti di gestione o
consultazione trova i propri documenti in **Personale**.

### Passaggio da una comunità all’altra

Per cambiare comunità, selezioni il nome sopra il titolo della pagina. L’elenco indica i suoi
diritti di accesso in ciascuna comunità. Il menu e le autorizzazioni si adattano alla selezione. Se
ha accesso a una sola comunità, il nome non è selezionabile.

### Ex partecipanti

Anche dopo la fine della partecipazione può consultare in **I miei documenti** le fatture, le note
di credito, i conteggi, i contratti e le comunicazioni ricevute, a meno che la comunità non li
ritiri. Cessa invece il diritto di consultare le letture della comunità in qualità di
partecipante. Si veda anche la sezione sulle [comunità disattivate](#separazione-tra-rcp).

## Team

Un team permette a più persone di lavorare per le stesse comunità, ciascuna con il proprio account.
Apra **Account → Team** e scelga **Copia link** accanto all’ID del team. Trasmetta il link al
gestore della comunità che [concederà l’accesso al team](02-zev-setup.md#accesso-del-team). Se non
vede il suo team, chieda all’amministratore del team di aggiungere l’indirizzo e-mail con cui
accede.

![Iscrizione al team e accesso alla comunità](../screenshots/16d-account-teams.png)

Prima di accettare un’offerta verifichi la comunità, il mittente, il livello di accesso e la
durata. Entro la data indicata, un amministratore del team può scegliere **Accetta accesso** o
**Rifiuta**. Se accetta, tutti i membri attuali e futuri ricevono l’accesso. Se il team è
collegato a un’organizzazione, il collegamento vale anche per i futuri mandati dell’organizzazione
come emittente o rappresentante. Finché l’accesso è attivo, i gestori della comunità possono
vedere i nomi e gli indirizzi e-mail dei membri.

**Termina accesso** revoca tutte le autorizzazioni, i collegamenti e le offerte in sospeso per il
team nella comunità in questione. L’accesso personale e quello degli altri team rimangono invariati.
Se la comunità è disattivata può comunque rifiutare un’offerta. Fino alla riattivazione solo un
amministratore della piattaforma può porre fine all’accesso.

- Gli **amministratori della piattaforma** possono creare, rinominare ed eliminare i team. Per
  creare un team, indichi il nome del team e l’indirizzo e-mail del primo amministratore del team.
  Scelga un account attivo con credenziali proprie. Gli amministratori della piattaforma non
  possono far parte di un team.
- Gli **amministratori del team** possono aggiungere membri. Scelga **Aggiungi membro**, inserisca
  l’indirizzo e-mail e selezioni **Membro** o **Amministratore del team**. Chi ha già un account
  con credenziali proprie entra subito nel team e riceve un’e-mail. Chi non ha ancora un account
  riceve un invito valido sette giorni. Dal menu del membro può inviare di nuovo l’invito o
  cambiare il ruolo. Se una persona accede solo tramite i link per i partecipanti, chieda aiuto a
  un amministratore della piattaforma.
- **Membri e amministratori del team** ricevono gli stessi diritti di accesso alle comunità
  tramite il team. Ogni azione è registrata a nome di chi la esegue.

Per uscire dal team scelga **Lascia il team** accanto al nome del team. Se è amministratore del
team, trova questa azione nel menu della propria riga. Per escludere un’altra persona scelga
**Rimuovi membro** nel suo menu. In entrambi i casi la persona perde subito l’accesso conferito
dal team a tutte le comunità. Gli altri diritti di accesso restano invariati.

La prima volta che il suo account richiede un accesso indipendente, openZEV chiude tutte le sessioni
su tutti i dispositivi e revoca le chiavi API esistenti, i [token del flusso
prezzi](23-price-feed.md) e i link di accesso per i partecipanti. Queste credenziali non vengono
ripristinate se lascia il team.

Prima di rinunciare all’ultimo ruolo di amministratore del team, scelga **Nomina amministratore del
team** sulla riga di un altro membro attivo. Un invito in sospeso non basta. Se il team è l’unico
gestore di una comunità, nomini prima un altro gestore, poi revochi l’accesso o elimini il team.
Eliminando un team si rimuove l’elenco dei membri. Le autorizzazioni scadute restano nella
cronologia degli accessi.

## Ruolo di amministratore

Riservi i diritti di amministratore agli operatori della piattaforma. La [console di
amministrazione](14-admin-console.md) copre la gestione degli account, le impostazioni della
piattaforma, i modelli, lo stato del sistema e i registri di audit.

### Panoramica della piattaforma

In **Piattaforma → Panoramica** trova i dati complessivi di tutte le comunità, tra cui il numero
di RCP e di partecipanti, le entrate totali, il numero e la percentuale di fatture per stato e le
statistiche di consegna delle e-mail.

![Panoramica della piattaforma](../screenshots/10-admin-dashboard.png)

## Ruolo di partecipante

In [Pannello di controllo → Analisi](06-metering-analysis.md#analisi) può confrontare il consumo
di elettricità per ora, fonte e periodo. Da **I miei punti di misura** può consultare le [letture
dei suoi contatori](06-metering-analysis.md). **Il mio sistema energetico** compare se le relative
funzioni sono disponibili. In **Conteggio annuale** trova i conteggi e le panoramiche fiscali che
ha ricevuto.

In [Pannello di controllo → Risparmio](06-metering-analysis.md#stima-del-risparmio) può
confrontare i costi dell’elettricità con e senza RCP. Se nella stessa comunità ha anche diritti di
gestione o di sola lettura, apra **Bilancio energetico → Risparmio**.

Per informazioni sull’accesso, si veda [Configurazione e recupero della
password](03-participant-management.md#password-dimenticata-da-un-partecipante).

### Come raggiungere un partecipante senza account

Se è attivo l’[accesso dei partecipanti alle
fatture](02-zev-setup.md#accesso-del-partecipante-tramite-fattura), chiunque disponga del codice
QR stampato può aprire la fattura corrispondente. La scansione del codice non dà accesso
all’account. Un gestore o un amministratore può [revocare il
link](09-invoice-management.md#link-di-accesso-per-i-partecipanti).

Con **Invia il link di accesso** il partecipante può richiedere un link monouso all’indirizzo
e-mail registrato. Apra il link entro 10 minuti dalla richiesta. Se scade, ne richieda uno nuovo.
Se l’account [richiede un accesso
indipendente](#concedere-a-un-partecipante-un-accesso-indipendente), il titolare deve usare il
proprio metodo di accesso.

## Accesso dell’amministratore a nome di un utente

Gli amministratori possono agire a nome di un utente se il suo account è attivo, non ha diritti
di amministrazione e non richiede un cambio di password. Una barra color oro in alto identifica
l’account e rimane visibile anche scorrendo la pagina. Selezioni **Termina** per tornare al
suo account di amministratore. Se la sessione di
amministrazione è scaduta, acceda di nuovo. Le sessioni dell’altro account sugli altri dispositivi
restano attive.

Il tempo residuo della sessione amministrativa continua a scorrere. Salvi il lavoro e termini
l’accesso per conto di altri prima della scadenza del tempo di inattività residuo, al massimo
30 minuti. **Esci** disconnette l’altro account ovunque e termina questa sessione amministrativa.

![Consultazione dei documenti di un partecipante a nome dell’utente](../screenshots/08l-my-documents.png)

Quando opera a nome di un altro utente, non può creare credenziali, sostituire token, modificare
le impostazioni di sicurezza dell’account o collegare una nuova fonte di dati energetici. I
pulsanti per creare o sostituire token e collegare fonti rimangono visibili ma disattivati. Al
passaggio del mouse compare una spiegazione. Può ancora modificare i nomi nei profili, gestire i
dati energetici esistenti e revocare le chiavi API, i token di analisi, i [token per i prezzi
dell’elettricità](23-price-feed.md) e i token push per i dati energetici.

## Account senza comunità

Anche senza accesso a una comunità può accedere a openZEV e gestire il suo profilo in **Account**.
Se soddisfa i requisiti, può [configurare il proprio RCP](02-zev-setup.md). Altrimenti chieda a un
gestore di concederle l’accesso in **Configurazione → Impostazioni → Persone e accesso** o a un
amministratore di collegare l’account a un partecipante. Se il collegamento viene rimosso, i link
di invito esistenti vengono revocati. Il partecipante potrebbe quindi aver bisogno di un nuovo invito.

Ricarichi la pagina dopo che qualcuno ha cambiato l’accesso in un’altra sessione.

## Gestione degli account

**Solo gli amministratori** gestiscono gli account e i ruoli sulla piattaforma. I gestori
concedono l’accesso alla propria comunità in **Configurazione → Impostazioni → Persone e
accesso**.

### Elenco degli account

![Elenco degli account nella piattaforma](../screenshots/11-admin-accounts.png)

In **Piattaforma → Account → Utenti** trova una riga per ogni account, anche se la persona
appartiene a più comunità.

- **Account** mostra nome, nome utente, indirizzo e-mail e **ruolo sulla piattaforma**. Gli
  account inattivi sono contrassegnati dalla dicitura **Inattivo** su una riga grigia. Le azioni
  restano disponibili, compresa **Attiva** nel menu.
- **Comunità** mostra un’etichetta per ogni comunità con la dicitura *Gestione*, *Consultazione*,
  *Partecipante* o *Ex partecipante*. Se i diritti di gestione derivano da un ruolo, compare
  *Gestione · Emittente* o *Gestione · Rappresentante*. Selezioni l’etichetta per aprire la pagina
  **Partecipanti** di quella comunità.
- **Sicurezza** indica il secondo fattore configurato (app di autenticazione o passkey) oppure
  *Nessun secondo fattore*. Se l’autenticazione a due fattori è obbligatoria, indica anche se il
  periodo di tolleranza è ancora in corso o è scaduto. Mostra inoltre la data dell’ultimo accesso
  o *Mai acceduto*.

Per restringere l’elenco usi **Cerca**, **Ruolo sulla piattaforma**, **Comunità** e **Secondo
fattore**. Il filtro per comunità comprende sia chi ha diritti di accesso sia chi vi partecipa. Il
filtro sul secondo fattore mostra gli account per i quali manca ancora la configurazione
richiesta.

In alto, **Mai acceduto** indica il numero di account mai utilizzati. Può così individuare inviti
in sospeso da tempo e account eventualmente da eliminare. **Account senza comunità** indica quanti
account necessitano ancora di un’autorizzazione o del collegamento a un partecipante.

> **Ruolo sulla piattaforma e accesso alla comunità.** Il ruolo sulla piattaforma (**Amministratore** o **Utente**) è
> una proprietà dell’*account*. L’accesso si configura separatamente in ogni comunità. Per i gestori
> e gli utenti con accesso in lettura apra **Configurazione → Impostazioni → Persone e accesso**.
> Per i partecipanti usi la pagina **Partecipanti**.

### Modifica del ruolo di un account

1. Vada a **Piattaforma → Account → Utenti**
2. Faccia clic su **Modifica** sull’account
3. In **Ruolo sulla piattaforma** scelga **Amministratore** o **Utente**. Se necessario modifichi
   anche il nome o l’indirizzo e-mail.
4. Faccia clic su **Salva account**

I cambiamenti hanno effetto immediato. Non può cambiare il suo ruolo.

### Creazione di un account

Per creare un account senza associarlo a una comunità, ad esempio per un secondo amministratore,
per un servizio o in vista di un uso futuro, apra **Piattaforma → Account → Utenti** e scelga
**Nuovo account**. Inserisca nome utente, indirizzo e-mail, nome, cognome e ruolo sulla
piattaforma, quindi scelga **Crea account** e confermi la sua identità. La conferma è richiesta anche
per modificare il ruolo o i dati di accesso, riattivare un account o reimpostare il secondo fattore.

openZEV mostra la password temporanea una sola volta. Selezioni **Copia**, la comunichi al
titolare dell’account tramite un canale sicuro e scelga **Salvato, rimuovi**. Il titolare ha
**24 ore dalla creazione dell’account** per scegliere una password diversa. Se la password
temporanea scade, può [richiedere un link per reimpostarla](12-troubleshooting.md#password-dimenticata).

Finché il cambio di password è in sospeso, le chiavi API, i token di analisi e i token per i
prezzi dell’elettricità sono disabilitati. Dopo il cambio di password occorre sostituire le
credenziali revocate durante la [migrazione](../../credential-provenance-upgrade.md#initial-password-setup).

Per creare un account **per un partecipante specifico** usi la pagina **Partecipanti** della
comunità, come descritto di seguito.

### Creazione di un account per un partecipante

Passi alla comunità, apra **Partecipanti** e selezioni **⋯** nella riga del partecipante.

- Con **Invia link di invito** o **Copia link di invito** fornisce un link di accesso a chi
  dispone di un account riservato ai partecipanti.
- Se è amministratore, con **Collega esistente** può associare un account privo di diritti di
  amministrazione. Chi affitta un alloggio in due comunità può usare lo stesso account in
  entrambe.
- Se è amministratore, con **Scollega** può rimuovere il collegamento e revocare il link di invito
  senza eliminare l’account.

### Concedere a un partecipante un accesso indipendente

Devono accedere con credenziali proprie gli amministratori, chi è autorizzato a creare una
comunità, i membri di un team e chi ha o ha avuto diritti di gestione o di consultazione o un
mandato di emittente o rappresentante. Per questi account i link di accesso per partecipanti non
funzionano più, anche dopo la revoca di un accesso già accettato o la perdita dei diritti di
amministrazione o di creazione autonoma di una comunità.

Prima di attribuire un ruolo di gestione a un account già collegato, verifichi se dispone di una
password impostata in modo indipendente, di un fornitore di identità abilitato o di una passkey
indipendente. Le credenziali configurate tramite un link per partecipanti non bastano. Se manca un
metodo indipendente, occorre prima un invito di accesso. Una parte può ricoprire un ruolo anche
senza account. Per consentirle di accedere, le invii un invito.

Quando concede diritti di gestione o di consultazione, openZEV invia l’invito, chiude le sessioni
e revoca le chiavi API e i precedenti link per partecipanti. Rimuove anche le password, le
configurazioni delle app di autenticazione, le passkey e i codici di recupero creati tramite tali
link. Il partecipante apre l’invito nella propria casella di posta e configura nuove credenziali.

I metodi di accesso indipendenti restano validi. Conta anche un fornitore esterno che abbia
verificato l’indirizzo e-mail dell’account, persino se collegato quando l’account era riservato ai
partecipanti. Per collegare un fornitore durante una sessione da partecipante occorre questa
verifica. Un’identità esterna estranea all’account non ne dimostra la titolarità.

Al momento dell’aggiornamento, openZEV chiude una sola volta le sessioni degli account già
esistenti riservati ai partecipanti. Per estendere i diritti di questi account le vecchie
credenziali locali non bastano. Occorre un invito, salvo che sia già disponibile un’identità
indipendente valida. Gli account che disponevano già di accesso indipendente mantengono il proprio
metodo di accesso. I codici di recupero creati tramite link per partecipanti vengono rimossi anche
se resta valido un fattore indipendente. Acceda con quel fattore e rigeneri i codici prima di
farvi nuovamente affidamento.

I gestori possono avviare la procedura solo per gli account dei partecipanti associati
esclusivamente alla loro comunità. Per gli altri account si rivolga a un amministratore. Se la
consegna non riesce, l’invito resta in sospeso. Sulla riga dell’autorizzazione scelga **Invia di
nuovo l’invito**.

Se annulla un invito mai accettato, anche se inviato in un giorno precedente, l’accesso tramite
link per partecipanti torna disponibile solo se non restano altre autorizzazioni, ruoli di
gestione o obblighi di accesso indipendente. Invii un nuovo link di invito al partecipante. Se
rimangono rapporti che richiedono un accesso protetto, occorre proseguire con l’invito all’accesso
indipendente.

Se annulla un nuovo invito per un account già protetto e non rimangono autorizzazioni aperte,
l’account torna attivo. I link per partecipanti restano esclusi. Se mancano credenziali
indipendenti, segua la procedura di [recupero dell’account](#un-utente-non-riesce-ad-accedere).

### Altre azioni sugli account

Nel menu **Altro** sulla riga dell’account trova le azioni seguenti.

- **Impersona** permette di visualizzare la piattaforma come la vede il titolare dell’account in
  ciascuna delle sue comunità. L’account deve essere attivo, senza diritti di amministrazione
  e senza un cambio di password in sospeso.
- **Reimposta secondo fattore** rimuove le passkey, la configurazione dell’app di autenticazione e
  i codici di recupero. Chi non riesce più ad accedere può così usare nuovamente la password.
- **Visualizza attività** — apre il registro di audit della piattaforma filtrato per le azioni di
  questo account.
- **Disconnetti ovunque** — chiude tutte le sessioni dell’account su ogni browser e dispositivo.
  L’utente dovrà accedere di nuovo. Usi questa funzione se sospetta un accesso da parte di terzi.
  L’operazione figura nel registro di audit. Per il proprio account usi invece **Disconnetti le
  altre sessioni** nella pagina dell’account.
- **Disattiva** impedisce l’accesso e termina immediatamente tutte le sessioni dell’account.
  I dati e la cronologia sono conservati. Può riattivare l’account in seguito con **Attiva**.
  Non può disattivare il proprio account, perché per accedere di nuovo avrebbe bisogno
  dell’intervento di un altro amministratore.
- **Elimina** è disponibile solo per gli account che non appartengono a nessuna comunità.
  In caso contrario il menu invita a rimuovere prima l’account da tutte le comunità.
  Scolleghi anche l’account dal partecipante. Se si tratta dell’ultimo gestore di una comunità,
  conceda prima i diritti di gestione a un’altra persona. Se i collegamenti dell’account cambiano
  durante l’operazione, openZEV rifiuta l’eliminazione. Verifichi gli accessi alle comunità e riprovi.

## Protezione dei dati e limiti di accesso

### Riservatezza dei dati dei partecipanti

I partecipanti possono consultare le proprie letture e i documenti ricevuti. Le chiavi API
ereditano le autorizzazioni dell’account. L’[endpoint di
analisi](21-analytics-and-grafana.md#chi-vede-quali-dati) può mostrare anche i totali della
comunità quando è raggiunta la soglia prevista per la protezione dei dati.

### Separazione tra RCP

La gestione o la visualizzazione di una comunità non dà accesso a tariffe, contatori o fatture di
un’altra comunità. L’accesso è concesso separatamente per ogni comunità. Gli amministratori possono
visualizzare tutte le comunità.

Se una comunità viene disattivata, i gestori e gli utenti con diritti di consultazione conservano
l’accesso in sola lettura. I partecipanti possono ancora aprire i documenti ricevuti in **I miei
documenti**, ma perdono l’accesso agli altri dati della comunità. Solo gli amministratori possono
modificare le impostazioni o riattivare la comunità. I gestori possono ancora revocare i link di
accesso alle fatture. Se una selezione comprende una comunità disattivata, l’eliminazione in
blocco delle importazioni non riesce.

### Registro di audit

openZEV registra chi ha eseguito un’azione, quando è avvenuta e, ove disponibile, cosa è cambiato.
Le azioni rifiutate e fallite portano un’etichetta di stato.

- **Piattaforma → Panoramica → Registro di audit** mostra tutti gli eventi agli amministratori.
- In **Configurazione → Impostazioni → Registro di audit** gli amministratori, i gestori e gli
  utenti con accesso in lettura possono consultare gli eventi della comunità selezionata.

Cerchi gli eventi o li filtri per categoria, autore, stato o data. Selezioni un evento per aprirne
i dettagli. In **Dettagli tecnici** trova i codici, gli ID e il testo registrato. Gli
amministratori possono filtrare il registro della piattaforma anche per codice dell’azione, tipo
di oggetto o ID.

## Buone pratiche

- Assegni un account personale a ciascun utente per poter risalire all’autore delle azioni nel
  registro di audit.
- Conceda solo i diritti necessari. Li verifichi regolarmente e li revochi quando cambiano le
  responsabilità.
- Usi una password sicura e attivi l’autenticazione a due fattori in **Account → Sicurezza**.

## Password

In **Account → Sicurezza** può incollare una frase o usare un gestore di
password. Contano anche gli spazi iniziali e finali. Se una password salvata
in precedenza non funziona, riprovi senza questi spazi. Alcune versioni
precedenti li eliminavano.

openZEV confronta la nuova password in locale con password comuni o esposte
in fughe di dati, termini di accesso e dati dell’account. Scelga parole non
correlate o generi una nuova password. Non può mantenere la password temporanea.

## Autenticazione a due fattori

Se la sessione termina o cambia in un’altra scheda durante la configurazione, acceda di nuovo.

Può proteggere il suo account con una **passkey**, un’**app di autenticazione** o entrambe. Le
configuri in **Account → Sicurezza → Autenticazione a due fattori**.

![Scheda Sicurezza dell’account](../screenshots/16b-account-security.png)

### Accesso con privilegi

L’accesso con due fattori è obbligatorio per gli amministratori della piattaforma e dei team,
per chi può creare comunità e per chi può gestire o consultare un’intera comunità, anche tramite
un team o un ruolo attivo di emittente o rappresentante. La regola vale per l’intero account,
anche per leggere le fatture. Per i soli partecipanti non cambia nulla.

1. Se i diritti sono cambiati, acceda di nuovo. Se richiesto, imposti o cambi prima la password.
   Ha 15 minuti dall’accesso per completare la configurazione. Se non ha ancora impostato
   la prima password e il termine è scaduto, scelga **Password dimenticata?**.
2. Registri una passkey o un’app di autenticazione e salvi i codici di recupero offline.
   Deve mantenere almeno un fattore. Se il tempo scade acceda di nuovo.
3. Acceda con la passkey oppure con la password o un fornitore esterno e un codice dell’app
   o di recupero. Attenda il prossimo codice se ha appena configurato l’app.

Se accede solo tramite un fornitore esterno, scelga **Aggiungi una passkey**
e confermi con il codice inviato al suo indirizzo e-mail verificato. Se
preferisce iniziare con un’app di autenticazione, imposti una password prima
che entri in vigore l’obbligo.

**Prima di aggiornare**, provi le passkey all’indirizzo HTTPS esatto o configuri
`MFA_ENCRYPTION_KEYS`. Verifichi l’accesso e il recupero con un secondo amministratore.
La regola entra in vigore subito. Per concedere tempo agli utenti, imposti
`PRIVILEGED_MFA_ENFORCE_AT` su tutti i server con lo stesso valore, ad esempio
`2027-01-15T09:00:00+01:00`. Fino a quel momento è possibile accedere con un solo fattore.
Dopo la migrazione esegua `python manage.py privileged_mfa_status`. Configuri i fattori in
**Account → Sicurezza**, acceda con due fattori e sostituisca le chiavi API esistenti,
anche quelle di sola lettura e MCP, e i token di analisi per comunità intere o altri
partecipanti. Alla scadenza queste credenziali devono provenire da un accesso con due fattori.
L’amministrazione separata di Django chiude. Usi **Piattaforma** in openZEV.
In **Piattaforma → Account → Utenti** il filtro del secondo fattore include gli
account con privilegi anche se l’obbligo generale è disattivato.

### Conferma dell’identità

Per modificare i metodi di accesso o l’autenticazione a due fattori, sostituire i codici di
recupero o creare una chiave API, confermi la sua identità con una passkey già registrata oppure
con la password e l’eventuale codice dell’app o di recupero. Ogni codice di recupero vale una sola
volta. Per modificare l’e-mail o la password occorre comunque la password attuale.

Completi la modifica entro cinque minuti nello stesso browser. Se la sessione viene rinnovata
o cambia account, ripeta la procedura. Se sono trascorsi 15 minuti dall’attivazione tramite invito
o registrazione e non ha ancora una password, scelga **Password dimenticata?** nella pagina di accesso.

Se accede solo tramite un fornitore esterno, configuri prima una password o una passkey in
**Sicurezza**. Richieda un codice al suo indirizzo e-mail verificato e lo inserisca entro cinque
minuti. Se non riesce a riceverlo, contatti il suo amministratore. Per collegare un fornitore,
acceda con un metodo esistente e lo colleghi dalla pagina dell’account. Aggiunga un altro metodo
di accesso prima di rimuovere l’ultimo.

### Passkey (senza password)

Una passkey consente di accedere con l’impronta digitale, il riconoscimento facciale o il PIN del
dispositivo, senza password. Protegge dal phishing perché funziona solo all’indirizzo autentico di
openZEV.

1. Faccia clic su **Aggiungi una passkey**, le assegni un nome (ad esempio «MacBook Touch ID»),
   scelga **Continua** e confermi sul dispositivo.
2. Aggiunga una seconda passkey su un altro dispositivo per poter accedere anche in caso di
   smarrimento del telefono.
3. Salvi i **codici di recupero**. Compaiono una sola volta, quando aggiunge il primo fattore.

Per accedere, faccia clic su **Accedi con una passkey** nella pagina di accesso. Il pulsante viene
visualizzato solo nei browser che supportano le passkey.

### App di autenticazione

1. Faccia clic su **Configura l’autenticazione a due fattori**. Scansioni il codice QR con l’app di
   autenticazione (Google Authenticator, Aegis, 1Password ecc.) oppure inserisca manualmente la
   chiave.
2. Per confermare inserisca il codice a 6 cifre mostrato dall’app.
3. Se non dispone ancora di un altro fattore, salvi i dieci **codici di recupero**. Ciascuno può
   essere usato una sola volta.

Da questo momento, dopo la password le verrà richiesto il codice a 6 cifre. Se non ha il telefono
con sé, scelga **Usa invece un codice di recupero**. La verifica è richiesta anche per l’accesso
tramite il link di invito o il link monouso richiesto dalla pagina della fattura e ricevuto
per e-mail. Il codice QR da solo apre soltanto la fattura. Per gli account con privilegi
che hanno configurato un fattore, anche con un fornitore esterno occorre il codice di openZEV,
già durante la transizione. L’amministratore può richiedere anche la verifica del fornitore.

Se il codice viene rifiutato subito dopo il cambio, attenda qualche secondo e inserisca
il codice visualizzato. Attivi l’ora automatica sul telefono. Se il problema persiste,
chieda al suo amministratore di controllare l’ora del server.

I nuovi codici di recupero sono composti da quattro gruppi di cinque caratteri. Inserisca
il codice completo, comprese le prime due cifre. I trattini sono facoltativi. I vecchi
codici inutilizzati di due gruppi restano validi. Se la scheda **Sicurezza** segnala un
vecchio elenco, scelga **Rigenera codici** in **Codici di recupero**. Appena conferma,
i codici precedenti non sono più validi. Conservi il nuovo elenco in un luogo sicuro.
Viene mostrato una sola volta.

Per impostazione predefinita ha a disposizione dieci tentativi all’ora in totale per
confermare un’app di autenticazione, completare la registrazione di una passkey o
rigenerare i codici. Nel frattempo può accedere con i fattori già configurati.

> **Nota:** Aggiungendo una passkey protegge anche la password. Per accedere con la password o con
> un link ricevuto tramite e-mail occorre un secondo fattore. Se ha solo una passkey, usi un codice
> di recupero. Se ha anche un’app di autenticazione, usi il codice a 6 cifre. A questo punto la
> pagina di accesso propone anche **Accedi invece con una passkey**. Conservi i codici di recupero
> in un luogo sicuro. Le permettono di accedere con la password se non può usare la passkey.

Se può rimuovere l’ultimo fattore, la rimozione elimina i codici di recupero, chiude tutte
le sessioni e revoca le chiavi API e i token di analisi emessi dopo l’accesso con due fattori.

### Obbligo per tutti gli utenti (amministratori)

In **Piattaforma → Impostazioni → Sicurezza** selezioni **Richiedi l’autenticazione a due fattori
per ogni account** e imposti il periodo di tolleranza in giorni. Gli utenti vedono un promemoria
nella pagina dell’account e possono rinviare la configurazione fino al termine del periodo di
tolleranza. Il termine decorre dalla data più recente tra la creazione dell’account e l’ultima
modifica della regola. Se imposta 0 giorni, le restrizioni si applicano subito a chi non ha
ancora configurato un secondo fattore. Finché l’obbligo è in vigore non è possibile rimuovere
l’ultimo fattore.

Per vedere chi non ha ancora configurato un secondo fattore, apra **Piattaforma → Account →
Utenti**. Per gli account interessati la colonna Sicurezza indica «2FA richiesta · scadenza il
`<data>`» durante il periodo di tolleranza e «Termine per configurare la 2FA scaduto» dopo la scadenza. Il filtro **Secondo
fattore** limita l’elenco a questi account. In alto compare anche il numero di account che devono
ancora configurare un secondo fattore.

Dopo la scadenza la regola blocca la maggior parte delle modifiche anche tramite API.
La lettura dei dati e le chiavi API rimangono disponibili per gli account ordinari.
Per l’accesso con privilegi continuano a valere le regole più restrittive.

### Accesso bloccato?

Gli amministratori non possono reimpostare i propri fattori. La reimpostazione chiude le
sessioni e revoca le chiavi API e i token di analisi emessi dopo l’accesso con due fattori.
Se tutti gli amministratori sono bloccati, un operatore autorizzato verifica separatamente
l’identità di un amministratore attivo, registra l’autorizzazione ed esegue
`python manage.py recover_password USER --reset-mfa`. Imposta la nuova password al prompt e la
consegna in modo sicuro. L’operazione viene registrata e genera una notifica di sicurezza.
Configuri subito i fattori e controlli il registro di audit. Senza `--reset-mfa` i fattori rimangono.

Al secondo passaggio dell’accesso con password inserisca uno dei codici di recupero. Se ha perso
sia i dispositivi sia i codici, si rivolga a un amministratore. Con **Piattaforma → Account →
Utenti → Altro → Reimposta secondo fattore** l’amministratore può rimuovere tutte le passkey, la
configurazione dell’app di autenticazione e i codici di recupero. L’operazione figura nel registro
di audit. L’amministratore non può visualizzare né recuperare i suoi segreti di autenticazione o
configurare un fattore per suo conto.

Se compare il messaggio **Al momento non è possibile verificare i codici della sua app di
autenticazione**, il server non riesce a leggere la configurazione dell’app. Resti sulla stessa
schermata e usi un codice di recupero oppure acceda con una passkey.
Se ha aperto un link ricevuto per e-mail, scelga prima **Torna all’accesso** per usare la passkey.
Se non dispone né di una passkey né di un codice di recupero, contatti un amministratore.

> **Per il gestore dell’istanza.** Dopo un ripristino o un cambio di chiave,
> `MFA_ENCRYPTION_KEYS` può mancare, avere un formato errato o non contenere più la chiave
> originale. Nei log del backend cerchi `Could not read authenticator secret` e il codice
> `mfa_key_missing`, `mfa_key_invalid` o `mfa_key_mismatch`. Il codice figura anche nell’evento
> *Verifica a due fattori non riuscita* del registro di audit. Corregga la configurazione
> includendo la chiave originale e riavvii il backend. Reimposti il secondo fattore dell’account
> solo se la configurazione dell’app rimane illeggibile.

Per registrare app di autenticazione o rendere obbligatorio il secondo fattore, il server deve
disporre di una chiave di cifratura (`MFA_ENCRYPTION_KEYS`). Le impostazioni del dominio per le
passkey (`WEBAUTHN_RP_ID`, `WEBAUTHN_ORIGIN`) devono corrispondere all’indirizzo usato per aprire
openZEV. Se manca la chiave, nelle impostazioni di sicurezza compare una spiegazione sopra i
comandi disattivati. Consulti `backend/.env.example` e il README del chart Helm.

## Indirizzo e-mail e sessioni

### Modifica dell’indirizzo e-mail

Il suo indirizzo e-mail serve sia per accedere sia per ricevere i link di accesso. Per modificarlo
apra **Account → Profilo → Indirizzo e-mail** e proceda come segue.

1. Faccia clic su **Modifica e-mail** e inserisca il nuovo indirizzo e la **password attuale**.
2. Apra il link di conferma inviato da openZEV al **nuovo** indirizzo. Il link è valido per 24 ore.
3. Acceda di nuovo con il nuovo indirizzo. La modifica chiude tutte le sessioni su tutti i
   dispositivi.

Una volta effettuata la modifica, openZEV invia un avviso al vecchio indirizzo per permetterle di
riconoscere eventuali modifiche non autorizzate. Il link è monouso e perde validità se la password o
l’indirizzo cambiano prima della conferma.

Per gli account riservati ai partecipanti, il gestore continua ad amministrare gli indirizzi e-mail
anche dopo la scelta di una password. Anche gli altri account senza una password impostata in modo
indipendente non possono modificare autonomamente l’indirizzo. Un amministratore può modificarlo in
**Piattaforma → Account → Modifica**.

### Verificare e chiudere le sessioni

Apra **Account → Sicurezza → Sessioni**. Inserisca la password e scelga **Verifica le sessioni**
oppure usi una passkey registrata. Se accede tramite un fornitore e non dispone di nessuna delle
due, ne configuri una in **Sicurezza**.

Per riconoscere la sessione, controlli il nome indicativo del browser, l’ora di inizio
e l’ultima attività.

- **Disconnetti** termina la sessione in tutte le schede. Prima di confermare, controlli
  la dicitura **Questa sessione**.
- **Disconnetti le altre sessioni** mantiene aperta solo questa sessione. Per ogni altra
  modifica, confermi di nuovo la sua identità.

Se la disconnessione non riesce, riprovi prima di lasciare il dispositivo. Se l’account è
cambiato in un’altra scheda, ricarichi la pagina e verifichi quale account è attivo.

Le sessioni terminano dopo 30 minuti di inattività o al massimo 12 ore. Gli aggiornamenti in
background non le prolungano. Salvi il lavoro quando appare l’avviso due minuti prima della
scadenza. Dopo l’aggiornamento, acceda di nuovo su ogni dispositivo. La sessione presso un
fornitore esterno potrebbe restare attiva.

Dopo un accesso con un codice di recupero, openZEV le comunica per e-mail quanti codici
inutilizzati restano. Se non ha effettuato lei l’accesso, disconnetta gli altri dispositivi,
cambi la password se ne ha una, rigeneri i codici e contatti il suo amministratore.

openZEV le invia un’e-mail a ogni modifica che riguarda la sicurezza dell’account. Riceve un avviso
quando viene aggiunta o rimossa una passkey o un’app di autenticazione, quando vengono rigenerati i
codici di recupero, quando viene creata una chiave API, quando viene collegato o scollegato
un account esterno, quando cambia la password o quando un amministratore reimposta l’autenticazione
a due fattori o chiude tutte le sessioni. Questi avvisi vengono sempre inviati al suo indirizzo,
indicano che cosa è successo e quando e non possono essere disattivati. Se non riconosce
l’operazione, cambi la password e contatti il suo amministratore.

Per le modifiche che effettua personalmente e gli accessi con un codice di recupero,
l’avviso riporta l’indirizzo IP quando è noto.
Se interviene un amministratore, l’avviso omette l’indirizzo IP dell’amministratore.

Le sessioni sugli altri dispositivi terminano automaticamente anche nei seguenti casi.

- Cambia la password. Sul dispositivo utilizzato per la modifica la sessione resta aperta.
- Conferma la modifica del suo indirizzo e-mail.
- Un amministratore reimposta l’autenticazione a due fattori o disattiva il suo account.

**Esci** nel menu utente chiude tutte le sessioni dell’account su tutti i dispositivi, compreso
quello in uso. Dovrà quindi accedere di nuovo su ogni dispositivo. Le chiavi API sono credenziali
separate e restano valide. Si veda [Chiavi API](16-api-keys.md).

## Risoluzione dei problemi

### Accesso negato a una funzione (errore di autorizzazione)

Chieda a un amministratore di verificare il **Ruolo sulla piattaforma** e le comunità del suo
account in **Piattaforma → Account → Utenti**. Se il ruolo è errato, l’amministratore può
correggerlo nella stessa pagina.

### Altri RCP non visibili

Vede solo le comunità che gestisce, quelle per cui ha diritti di consultazione e quelle a cui
partecipa. Per accedere a un altro RCP chieda a un suo gestore o a un amministratore di concederle
l’accesso in **Configurazione → Impostazioni → Persone e accesso**.

### Un utente non riesce ad accedere

Verifichi se l’account è attivo in **Piattaforma → Account → Utenti** e se la persona ha effettuato
l’accesso in precedenza. Per gli account attivi, scelga un metodo di recupero in base a come si
accede.

1. **Link per partecipanti.** Per un account riservato ai partecipanti, il gestore può inviare o
   copiare un link di invito dal menu **⋯** della riga del partecipante. Per sostituire una password esistente, salvi la
   nuova password in **Account → Sicurezza → Reimposta password** entro 15 minuti dal completamento
   dell’accesso, compresa l’eventuale verifica del secondo fattore. Se il termine è scaduto,
   acceda di nuovo tramite il link. Lo stesso termine vale per la prima password
   con **Imposta password**.
2. **E-mail.** Chi dispone di una password o di un accesso indipendente può scegliere **Password
   dimenticata?** nella pagina di accesso. Questo vale anche per chi ha attivato un account
   indipendente ma ha interrotto la procedura prima di scegliere una password. È necessario che
   funzioni l’[invio delle e-mail](10-email-configuration.md).
3. **Fornitore esterno.** Per un account esterno segua la procedura di recupero della password del
   fornitore.
4. **Recupero da parte del gestore del server.** Se non sono disponibili né l’e-mail né altri
   metodi di accesso, chi ha accesso al server deve verificare l’identità del titolare prima di
   impostare una nuova password. Se ha creato le immagini dai sorgenti con due container,
   sostituisca `app` con `backend` nel comando seguente.

   ```bash
   docker compose exec app python manage.py recover_password <username>
   ```

   Il nome utente figura nella colonna **Account** dell’elenco degli account. L’operazione imposta
   una password indipendente e chiude le sessioni esistenti. Per una registrazione o un invito in sospeso,
   occorre prima attivare l’account. La reimpostazione della password di un altro utente
   dall’elenco utenti dell’amministrazione Django ha lo stesso effetto del comando.
   Per il proprio account si apre il modulo che richiede la password attuale. Se cambia la propria password dal menu di
   amministrazione Django, la sessione di amministrazione corrente resta aperta. Sia questa azione
   sia `changepassword` chiudono le sessioni di openZEV e revocano i link di accesso dei partecipanti.
   Le restrizioni di accesso e gli eventuali obblighi di modifica della password restano in vigore.
   `changepassword` mantiene la scadenza originale. Se la password temporanea è scaduta,
   verifichi l’identità del titolare dell’account e usi `recover_password`.
5. **Problemi con il secondo fattore.** Si veda [Accesso bloccato?](#accesso-bloccato)

## Passi successivi

- Gestione degli utenti in **Piattaforma → Account** (amministratori)
- [Configurazione del RCP](02-zev-setup.md)
- [Gestione dei partecipanti](03-participant-management.md)
