# Backup

Può salvare un backup dell’intera istanza o di una singola comunità in una cartella locale o in
uno spazio di archiviazione compatibile con S3. Gli amministratori gestiscono i backup in
**Piattaforma → Impostazioni → Backup** (`/admin/system-settings?tab=backup`).

> Dalla scheda Backup può [ripristinare una comunità](#ripristino-di-una-singola-comunità). Per
> [ripristinare un’intera istanza](#ripristino-di-unistanza) usi la riga di comando del server.
> [Pianifichi backup regolari](#pianificazione-e-conservazione-dei-backup) e [verifichi gli
> archivi](#verifica-di-un-backup).

**Stato del sistema** mostra la situazione attuale. **Attività del sistema** apre il registro di
audit della piattaforma filtrato per gli eventi di sistema, compresi i backup e i ripristini. Se
una sezione non si carica, scelga **Riprova** in quella sezione. Se un aggiornamento non riesce,
resta visibile l’ultimo stato noto con un avviso.

In **Backup** e **Ripristini** [ordini le righe](01-getting-started.md#ordinamento-delle-tabelle)
per **Stato** o, dove disponibile, per **Integrità** per vedere prima gli errori. Le tabelle
mostrano fino a 100 righe per pagina. In **Ripristini** le righe sono inizialmente ordinate per
**Quando**. Selezioni **Backup del** per vedere prima i backup più recenti e per ultimi gli
archivi senza data.

## Contenuto di un backup

Un backup completo include i dati di tutte le comunità e i dati condivisi della piattaforma.

| Dati della piattaforma | Dati della comunità |
|---|---|
| Account, chiavi API, passkey e dispositivi per l’autenticazione a due fattori | Impostazioni, diritti di accesso, soggetti, ruoli, partecipanti e link di invito |
| Impostazioni regionali, funzioni attivate, aliquote IVA, fornitori OAuth | Edifici, punti di misura, falde del tetto e assegnazioni |
| Modelli per PDF ed e-mail | Tariffe, fasce tariffarie e costi una tantum |
| Serie di prezzi dinamici e fonti | Letture, valori trattenuti e cronologia delle importazioni |
| Eventi di audit senza comunità | Fonti e letture supplementari, token di analisi |
| Contratti emessi da comunità eliminate | Fatture, pagamenti, note di credito, PDF, link di accesso e cronologia e-mail |
|  | Contratti emessi, documenti consegnati e registro di audit della comunità |

openZEV copia nell’archivio i PDF delle fatture e delle note di credito e i file consegnati. Un
semplice `pg_dump` non comprende i file del volume multimediale.

Sono esclusi dai backup le sessioni, i token di accesso e di verifica di breve durata, i file di
esportazione temporanei, le notifiche, le destinazioni e le pianificazioni dei backup e le chiavi di
cifratura. Custodisca le chiavi separatamente per poter ripristinare l’archivio.
Dopo un ripristino i gestori devono riattivare gli [avvisi per e-mail sulle letture
mancanti](06-metering-analysis.md#avvisi-per-i-gestori).

I backup comprendono le letture importate, tutte le versioni delle letture di rete e le impostazioni
di confronto. Il ripristino di un backup precedente all’introduzione del bilancio di rete
cancella i dati di rete delle comunità ripristinate. Crei prima un nuovo backup.

Sono esclusi i file, le
ricevute, i canali, i mandati e le prove di ricezione della [casella SDAT](05-metering-import.md#ricezione-sdat).
Prima del ripristino chieda al gestore dell’istanza di verificare le consegne in sospeso e di
conservare gli originali necessari per recuperare i dati.

## Cifratura dei backup

**Il backup è il file più sensibile che openZEV possa produrre.** Senza cifratura sono leggibili gli
hash delle password, i nomi, gli indirizzi e i profili di consumo dei partecipanti e le fatture
con i link di accesso nei codici QR. I vecchi backup possono contenere anche segreti OAuth e
link in chiaro.

> **Nota per l’aggiornamento.** Nelle installazioni di produzione (`DEBUG=False`) la cifratura è ora
> **obbligatoria per impostazione predefinita**. Senza una chiave non si possono creare nuovi
> backup. Gli archivi esistenti rimangono invariati. Per un ripristino che richiede una nuova copia
> di sicurezza occorre comunque una chiave. Nelle installazioni di sviluppo (`DEBUG=True`) la
> cifratura rimane facoltativa salvo configurazione esplicita.
> 1. Generi una chiave di backup con il comando seguente. Mantenga le eventuali chiavi già
>    configurate. Per adottare questa regola non occorre sostituirle.
> 2. Salvi una copia protetta al di fuori del server, ad esempio nel gestore di password del
>    responsabile dell’installazione. Le istruzioni di ripristino devono rimanere accessibili anche
>    in caso di perdita del server.
> 3. Configuri lo stesso elenco di chiavi e le stesse regole per il backend, i worker, beat e gli
>    strumenti di amministrazione da riga di comando. Ricrei o riavvii i processi interessati
>    secondo la procedura abituale. Modificare il file env non aggiorna i processi già in
>    esecuzione. Aggiorni tutte le definizioni di questi ambienti (file Compose, valori Helm) per
>    mantenere le modifiche alla prossima installazione.
> 4. Esegua un backup, controlli che risulti `encrypted` e ne verifichi l’integrità. Prima di farvi
>    affidamento, segua le istruzioni per la prova di ripristino su un’istanza temporanea.
> 5. Conservi i vecchi backup fino alla verifica di una copia sostitutiva. La modifica
>    dell’impostazione non cifra i file esistenti.
>
> Per consentire esplicitamente i backup in chiaro imposti `BACKUP_REQUIRE_ENCRYPTION=False`. Per un
> singolo backup in chiaro senza modificare le impostazioni del server web o dei worker, limiti
> l’impostazione al comando seguente. Il responsabile dell’installazione deve aver protetto la
> cartella di destinazione.
>
> ```bash
> BACKUP_REQUIRE_ENCRYPTION=False python manage.py openzev_backup --path /secure/backups
> ```
>
> In ogni processo a cui si applica, questa eccezione consente anche copie di sicurezza in chiaro.
> Se sono configurate chiavi valide, i backup vengono comunque cifrati. Le chiavi rifiutate
> continuano a provocare un errore.

Per attivare la cifratura, imposti `BACKUP_ENCRYPTION_KEYS` sul server. Generi una chiave con il
comando seguente.

```bash
python -c "import base64, os; print(base64.urlsafe_b64encode(os.urandom(32)).decode())"
```

- Quando sono consentiti backup in chiaro, la pagina segnala l’assenza di cifratura sotto
  l’eventuale avviso urgente di ritardo. Se una chiave è richiesta ma manca o è inutilizzabile, il
  backup resta bloccato. Per ogni backup viene registrato se è cifrato.
- openZEV cifra i backup con AES-256-GCM. Può indicare più chiavi separate da virgole. La prima
  serve per cifrare, tutte possono servire per decifrare. Per la rotazione aggiunga la nuova
  chiave **all’inizio dell’elenco** ed esegua nuovi backup. Rimuova la vecchia chiave solo quando
  non serve più né per aprire i backup da conservare né per leggere le credenziali salvate delle
  destinazioni. La creazione di nuovi backup non cifra nuovamente le credenziali esistenti.
- **Conservi una copia della chiave al di fuori del server.** Senza la chiave nessuno, nemmeno il
  team di openZEV, può aprire un backup cifrato. Questa chiave è distinta da `MFA_ENCRYPTION_KEYS`,
  `INTEGRATION_ENCRYPTION_KEYS`, `SECRET_KEY` e `JWT_SIGNING_KEY` e non è inclusa nel backup.
- Conservi anche i valori originali di `MFA_ENCRYPTION_KEYS` per le app di autenticazione e di
  `INTEGRATION_ENCRYPTION_KEYS` per le credenziali salvate delle fonti di dati energetici. Il
  [ripristino di un’istanza](#ripristino-di-unistanza) può concludersi anche senza queste chiavi.
  In tal caso openZEV non può più leggere i segreti delle app di autenticazione o le credenziali
  delle fonti interessate.

### Protezione di OAuth e dei link riutilizzabili

**Custodisca le chiavi separatamente dai backup.** Un solo segreto OAuth o
link illeggibile, anche se revocato, blocca la rotazione e l’intero ripristino
interessato, incluse fatture, contratti e letture. Nemmeno `--force` evita
il controllo. La creazione del backup e la verifica dell’integrità possono
comunque riuscire. Simuli il ripristino. Le impronte indicate nell’errore
aiutano a trovare le chiavi mancanti, ma possono omettere quelle più vecchie.

#### Aggiornamento

1. Blocchi l’accesso, attenda la conclusione dei processi e sospenda gli invii.
   Crei e verifichi un backup nativo cifrato della banca dati e una copia dei
   file multimediali corrispondenti.
2. Generi una chiave indipendente come indicato nella [guida iniziale](01-getting-started.md).
   Imposti le stesse `CREDENTIAL_ENCRYPTION_KEYS` per migrazione, backend e worker.
3. Arresti i vecchi processi. Per lo stack Compose pubblicato esegua
   `docker compose stop app worker beat` con la vecchia configurazione.

Al primo passaggio ai ruoli PostgreSQL separati, segua le istruzioni per
[aggiornare la banca dati](12-troubleshooting.md#aggiornare-postgresql)
o [trasferirla su nuovi volumi](12-troubleshooting.md#trasferimento-della-banca-dati-compose-e-dei-file-multimediali-su-nuovi-volumi)
fino al comando `adopt` incluso. **Non avvii ancora l’applicazione.**

##### Migrazione e verifica delle chiavi con Compose

Dopo `adopt` rimanga nella stessa shell e nella cartella di destinazione.
Esegua `export COMPOSE_PROJECT_NAME="$old"` se ha mantenuto i volumi o
`export COMPOSE_PROJECT_NAME="$new"` dopo il trasferimento.

Usi il file Compose della nuova versione e imposti `CREDENTIAL_ENCRYPTION_KEYS`
nel relativo file `.env`. Il servizio `migrate` usa il ruolo proprietario delle
tabelle. I due comandi successivi verificano che l’applicazione e il worker possano
leggere le credenziali salvate. Al primo errore si fermi e ne corregga la causa
prima di riprovare.

```bash
docker compose pull &&
docker compose up -d --wait --wait-timeout 120 db valkey &&
docker compose run --rm migrate &&
docker compose run --rm --no-deps app python manage.py rotate_credential_key --check-only &&
docker compose run --rm --no-deps worker python manage.py rotate_credential_key --check-only
```

Avvii i servizi solo se **entrambe le verifiche hanno avuto esito positivo**.

```bash
docker compose up -d app worker beat
```

##### Helm

Con Helm porti a zero le repliche di backend, worker e scheduler. Esegua
la migrazione e le due verifiche come job singoli con la nuova immagine e
le impostazioni di ciascun servizio. Avvii i pod dopo entrambe le verifiche.

#### Rotazione e ripristino

Controlli le chiavi ogni anno e le cambi se sospetta una divulgazione.
Sostituisca separatamente le credenziali esposte. La nuova cifratura
mantiene validi i link esistenti.

1. Sospenda le scritture e i ripristini. Inserisca prima la nuova chiave
   e poi le vecchie chiavi necessarie, separate da virgole. Ricrei i processi.
2. Esegua una volta `python manage.py rotate_credential_key` sul backend.
   In caso di errore i dati restano invariati.
3. Imposti l’elenco definitivo e ricrei backend e worker. Prima di riaprire
   l’accesso esegua `python manage.py rotate_credential_key --check-only`
   su entrambi. Conservi offline le vecchie chiavi per gli archivi esistenti.

Il ripristino verifica le credenziali dell’archivio e, quando sostituisce una
comunità, quelle della copia di sicurezza. La cifratura originale rimane invariata.
**Dopo un ripristino con vecchie chiavi, ripeta la rotazione prima di rimuoverle.**
La rotazione riguarda l’intera istanza anche se ha ripristinato una sola comunità.
Lasci le chiavi configurate fino alla manutenzione. Verifichi le revoche successive.
Ripristini i backup precedenti all’aggiornamento in un’installazione isolata della
versione originale. Aggiorni e crei un nuovo backup. Per una comunità devono
corrispondere anche gli account e le fonti dei prezzi.

#### Perdita definitiva della chiave

Usi una copia verificata della banca dati e dei file multimediali. Una nuova
chiave non recupera i vecchi link né ripara un archivio logico. Lavori su una
copia isolata oppure blocchi l’accesso e salvi lo stato attuale. Ripristini prima
tutte le chiavi disponibili. La verifica indica le righe illeggibili e le fatture
o i partecipanti interessati. Imposti una nuova chiave primaria e sostituisca i
segreti OAuth interessati nella console di amministrazione. **Solo in caso di
perdita confermata**, sostituisca `LINK_ID` con l’UUID di un link illeggibile e
scelga il comando corrispondente.

```bash
python manage.py retire_unreadable_link invoice LINK_ID --confirm-key-loss
python manage.py retire_unreadable_link onboarding LINK_ID --confirm-key-loss
```

Il comando rifiuta i link leggibili, mantiene le revoche precedenti e registra la
revoca definitiva. Rigeneri i PDF interessati e i link di invito. Ripeta il
controllo, crei un nuovo backup e ne provi il ripristino.

#### Ritorno alla versione precedente

Usi la versione precedente con le copie della banca dati e dei file multimediali
create prima dell’aggiornamento. I backup logici omettono le registrazioni e gli
inviti in sospeso. Verifichi le modifiche, gli invii, gli utilizzi dei link e le
revoche successivi. Elimini la copia in modo sicuro alla scadenza del periodo
di conservazione. Cifri lo spazio di archiviazione. File, registri, repliche e
backup fisici possono contenere dati in chiaro. In PostgreSQL 19
[REPACK](https://www.postgresql.org/docs/19/sql-repack.html) sostituisce
`VACUUM FULL`, deprecato. La riscrittura richiede blocchi esclusivi e spazio
aggiuntivo e non garantisce la cancellazione sicura.

### Aggiornamento e ritorno alla versione precedente

Prima di tornare a una versione precedente, controlli la
[compatibilità dei link](01-getting-started.md#6-eseguire-il-backup-e-aggiornare).
Rigenerare una fattura non modifica un PDF già consegnato. Se la versione precedente non legge il
nuovo codice QR, fornisca al partecipante una copia sostitutiva separata e, se necessario, invii
nuovi link per e-mail.

**Codici di recupero MFA.** Per i backup precedenti a `accounts.0036_wrap_recovery_codes`,
ripristini i dati in un’installazione separata con la versione che ha creato il backup.
Aggiorni tale installazione seguendo la [procedura di manutenzione](../../credential-provenance-upgrade.md).
Non riporti la banca dati attuale alla versione precedente. I codici usati o sostituiti
dopo il backup possono tornare validi. Verifichi le modifiche e
[invalidi i codici interessati](../../credential-provenance-upgrade.md#rollback-after-traffic-has-resumed)
prima di riaprire l’accesso.

Per **una sola comunità**, ripristini prima un backup dell’istanza corrispondente
oppure predisponga gli account e le fonti dei prezzi necessari. Verifichi nell’anteprima
che non manchino collegamenti prima di ripristinare la comunità. Aggiorni l’installazione
separata, crei un nuovo backup della comunità e controlli l’anteprima sul sistema di
destinazione. Su un’installazione vuota i collegamenti facoltativi agli account possono
andare persi.

I nuovi backup cifrati, comprese le copie di sicurezza, usano il formato **OZBK2**. Per ogni
backup viene generata una chiave di cifratura specifica derivata dalla chiave di backup esistente.
Il nome del file termina sempre con `.zip.enc`. Con le chiavi originali openZEV può verificare e
ripristinare anche i backup precedenti in formato **OZBK1**. Può mantenere invariati l’elenco
delle chiavi e le credenziali S3 salvate.

1. **Prima dell’aggiornamento** esegua e verifichi un backup con la vecchia versione. Fino a
   quando potrebbe essere necessario tornare alla versione precedente, conservi una copia protetta
   al di fuori della gestione automatica dei termini di conservazione. Custodisca la chiave
   separatamente. Le versioni che leggono solo OZBK1 non possono verificare né ripristinare i file
   OZBK2.
2. Aggiorni insieme il backend, i worker e le eventuali installazioni separate per la riga di
   comando o il ripristino in caso di emergenza. Eviti che un worker della vecchia versione
   verifichi o ripristini backup creati da un worker già aggiornato.
3. **Dopo l’aggiornamento** esegua un nuovo backup, [ne verifichi
   l’integrità](#verifica-di-un-backup) e provi a ripristinarlo. Tenga a disposizione la versione
   aggiornata per ripristinare i backup più recenti. Se ripristina la copia precedente
   all’aggiornamento, perde le modifiche successive.

## Destinazioni

Usi la matita per modificare una destinazione, **Verifica** per controllarla o l’icona del cestino
per eliminarla.

La destinazione indica dove salvare i backup completati. Per definirne una scelga **Aggiungi
destinazione**.

**Cartella locale** — indichi un percorso assoluto sul server, esterno alla cartella dei file
multimediali. Gli archivi contengono dati privati e i file multimediali sono accessibili dal
browser. Se la cartella non esiste, openZEV la crea. Solo l’utente del server può leggere i file.
Se usa un container, monti un volume in questa posizione per evitare che i backup vadano persi
quando rimuove il container. Il worker scrive l’archivio e lo legge al momento del ripristino,
mentre il processo web gestisce il download. Il worker e il processo web devono quindi accedere
allo **stesso volume condiviso**. Due cartelle separate con lo stesso percorso in due container
non bastano. Se il ripristino segnala che *il file di backup non è più disponibile*, verifichi
prima di tutto questo punto.

**Storage compatibile con S3** — Amazon S3, MinIO, Garage, Wasabi, Backblaze B2 e servizi analoghi.
Indichi il bucket ed eventualmente un prefisso e una regione. Per i servizi diversi da Amazon S3
indichi anche l’URL dell’endpoint.

Per le credenziali S3 vale il seguente ordine di precedenza.

1. **Ambiente del server** — `BACKUP_S3_ACCESS_KEY_ID` e `BACKUP_S3_SECRET_ACCESS_KEY` hanno la
   precedenza su ogni altra impostazione e permettono di tenere il segreto fuori dalla banca dati.
2. **Credenziali salvate nella destinazione** — il segreto è cifrato con `BACKUP_ENCRYPTION_KEYS`
   e dopo il salvataggio non è più visibile. Può salvarlo solo se ha configurato la chiave.
3. **Ruolo dell’istanza** — lasci vuoti entrambi i campi delle credenziali, ad esempio se usa
   ruoli IAM per gli account di servizio su Kubernetes.

Prima di affidarsi a una destinazione, usi **Verifica** per scrivervi un piccolo oggetto di prova
ed eliminarlo. Per salvare i prossimi backup altrove, aggiunga una nuova destinazione
e disattivi quella precedente. Gli archivi restano leggibili e continuano a valere
le regole di conservazione e scadenza. Se cambia l’endpoint o la regione S3, la nuova
connessione deve consentire l’accesso a tutti i backup conservati. Per una nuova copia di
sicurezza scelga una destinazione attiva.

## Creazione di un backup

In **Backup** scelga **Esegui backup ora**, selezioni *Intera istanza* o *Una comunità*, indichi
la destinazione e confermi. Il backup viene eseguito in background e l’elenco si aggiorna man mano
che procede. In **Dettagli** può consultare il contenuto di un backup completato e vedere se
mancano PDF di fatture a cui i dati fanno riferimento. Per gli archivi in una cartella locale è
disponibile **Scarica**. Per quelli su S3 prelevi il file dal bucket.

**Da riga di comando.** I comandi seguenti non richiedono un worker in background. Può quindi
eseguirli anche tramite cron.

```bash
python manage.py openzev_backup --destination nightly
python manage.py openzev_backup --path /var/backups/openzev
python manage.py openzev_backup --destination nightly --zev "Sonnenhof"
```

Se l’archivio non è cifrato, il comando scrive un avviso sullo standard error. Mostra il percorso,
le dimensioni e l’impronta SHA-256 dell’archivio e in caso di errore termina con un codice diverso
da zero.

Il backup usa un’istantanea coerente della banca dati. Riservi nella cartella temporanea del
server spazio sufficiente per un archivio completo oppure imposti `BACKUP_WORK_DIR` per usare
un’altra cartella.

## Verifica di un backup

Verifichi l’archivio dopo averlo copiato nella posizione da cui prevede di ripristinarlo.

**Dall’app.** Scelga **Verifica** sulla riga del backup. openZEV rilegge il file dalla cartella
locale o lo scarica da S3. Registra l’esito sul backup, indicando *Integro* con la data oppure
*Verifica non riuscita* con il motivo.

openZEV confronta il file con la somma di controllo registrata al momento della creazione. Può
così rilevare danni al file o manomissioni anche quando non riesce a decifrarlo. Poi decifra il
file e controlla ogni componente, verificando che non sia stato aggiunto o rimosso nulla e che
siano presenti tutte le sezioni obbligatorie. La verifica non modifica i dati.

**Da riga di comando.** Per verificare una copia del file usi il comando seguente.

```bash
python manage.py openzev_backup_verify /var/backups/openzev/openzev-backup-….zip.enc
```

Per rilevare problemi sia di trasmissione sia di archiviazione, verifichi una copia che abbia
seguito lo stesso percorso previsto in caso di emergenza, ad esempio scaricata dal bucket o
copiata dal server.

## Pianificazione e conservazione dei backup

### Pianificazione

In **Backup → Pianificazione** attivi i backup automatici giornalieri o settimanali. Scelga l’ora
in base al fuso orario del server indicato accanto al campo. A ogni esecuzione openZEV salva
**l’intera istanza in ogni destinazione attiva**. Se è ancora in corso il backup precedente per
una destinazione, openZEV la salta senza mettere in coda un nuovo backup.

La pagina segnala due aspetti da verificare.

- **Oltre al worker deve essere attivo il servizio di pianificazione (Celery Beat).** Altrimenti
  la pianificazione viene salvata ma nessun backup si avvia. Se il servizio si arresta, compare un
  avviso rosso nella pagina dei backup e nella scheda *Stato del sistema* (si veda sotto).
- **Imposti prima `BACKUP_ENCRYPTION_KEYS`.** Senza una chiave, i backup pianificati non riescono
  se la cifratura è obbligatoria e vengono salvati in chiaro dove ciò è consentito. Se è attiva
  una pianificazione, la pagina segnala il problema e `python manage.py check --database default`
  restituisce l’avviso `backups.W001`.

Le modifiche hanno effetto senza riavvio.

### Numero di backup da conservare

Per ogni destinazione può impostare **Conserva gli ultimi**. Se indica `7`, dopo ogni nuovo
backup openZEV conserva i sette backup più recenti dell’intera istanza e i sette più recenti
di ciascuna comunità separatamente. Elimina i file più vecchi.
Anche le comunità eliminate definitivamente vengono conteggiate separatamente.

- **Il valore predefinito `0` conserva tutti i backup.** Finché non imposta un limite, openZEV
  non elimina alcun file in base a questa regola.
- L’eliminazione avviene *dopo* il completamento del nuovo backup. Anche se sceglie di conservarne
  uno solo, avrà quindi sempre almeno un backup a disposizione.
- openZEV non elimina mai il backup più recente di ogni tipo né un backup in uso per un
  ripristino o una verifica.
- Dopo l’eliminazione del file, il backup **rimane nell’elenco** per documentarne la cronologia
  («File rimosso perché è stato superato il limite di conservazione»). Non può più ripristinarlo,
  scaricarlo o verificarlo.
- I backup creati con `--path` senza una destinazione salvata restano sotto la sua responsabilità.
  openZEV non conosce i limiti di conservazione di quella cartella e non vi elimina alcun file.

Per vedere in anticipo quali file verrebbero eliminati esegua una simulazione.

```bash
python manage.py openzev_backup_sweep --dry-run
```

La pulizia avviene automaticamente ogni ora e all’inizio e alla fine di ogni backup. Se non
dispone di un servizio di pianificazione, esegua `openzev_backup_sweep` tramite cron.

Le **copie di sicurezza** create subito prima di ripristinare una comunità non rientrano nel
conteggio dei backup ordinari. **Scadono dopo 30 giorni**. Per conservarle senza scadenza imposti
`BACKUP_SAFETY_RETENTION_DAYS` su `0`. Con una copia di sicurezza può recuperare i dati della
comunità. Le credenziali degli account, le chiavi API, i token per i prezzi dell’elettricità e le
sessioni revocati durante il ripristino restano invece revocati.

### Eliminazione manuale di un file

Con **Elimina file**, dopo la conferma, rimuove il file dalla destinazione e conserva la voce
nell’elenco. Non può eliminare un file durante un ripristino o una verifica. Per eliminare una
destinazione deve prima rimuovere tutti i file di backup che contiene. In alternativa può
semplicemente disattivare la destinazione.

### Verificare se i backup sono aggiornati

Nella pagina dei backup e in **Panoramica → Stato del sistema** può verificare se l’istanza è
protetta. Se è attiva una pianificazione, i backup risultano **in ritardo** quando dall’ultimo
backup completo è trascorso più del **doppio dell’intervallo previsto** o quando non è mai stato
completato un backup. Il sistema tollera quindi un’esecuzione mancata, ma ne segnala due.

L’indicatore è rosso anche se l’ultimo tentativo dopo un backup riuscito è fallito oppure se una
destinazione è attiva ma nessun backup è mai riuscito. Se non ci sono destinazioni attive,
l’indicatore è grigio (configurazione assente). Con una destinazione attiva, la scheda distingue
i casi in cui la creazione di backup è bloccata da quelli in cui i backup potrebbero non essere
cifrati.

Contano solo i backup dell’intera istanza. Il backup di un singolo RCP e la copia di sicurezza
proteggono ciascuno una sola comunità.

## Ripristino di un’istanza

Il ripristino dell’intera istanza ricostruisce tutto il contenuto del backup mantenendo invariati
gli identificatori. Comprende account, impostazioni, modelli, serie di prezzi, tutte le comunità
con le relative letture, fatture **e relativi PDF**, contratti emessi e registro di audit.
Può usarlo per **configurare una nuova installazione a partire da un backup** o **riportare
un’installazione a uno stato precedente**.

L’operazione richiede un comando sul server perché sostituisce tutti gli account, compreso quello
dell’amministratore che avvia il ripristino.

Dopo il ripristino usi nuove [chiavi di firma](01-getting-started.md#rotazione-delle-chiavi-di-firma)
e mantenga le chiavi di cifratura originali per decifrare i dati.
Ripristinare una versione precedente della sessione con la vecchia chiave
di firma può rendere nuovamente validi i JWT non ancora scaduti.

### Su una nuova installazione

1. **Installi openZEV e crei una banca dati vuota.** Se possibile, usi la versione che ha creato
   il backup. `openzev_backup_verify` indica la versione. Il comando di ripristino verifica
   la compatibilità. Se richiede un’installazione separata, ripristini lì il backup
   e poi aggiorni quell’installazione.
2. **Configuri le chiavi necessarie** nell’ambiente della nuova installazione.
   - `BACKUP_ENCRYPTION_KEYS` — la chiave usata per cifrare il backup, se cifrato.
   - `CREDENTIAL_ENCRYPTION_KEYS` — tutte le chiavi originali necessarie per OAuth e link riutilizzabili.
   - `MFA_ENCRYPTION_KEYS` — le chiavi originali per le app di autenticazione dei membri.
     Se ha eseguito una rotazione, per un vecchio backup può servire una chiave precedente.
   - `INTEGRATION_ENCRYPTION_KEYS` — le chiavi originali per le fonti di dati energetici collegate.
     In loro assenza gli utenti devono reinserire le chiavi API per riprendere la sincronizzazione.
3. **Crei solo la struttura della banca dati.**

   ```bash
   python manage.py migrate
   ```

   Con Compose in produzione configuri i [segreti](01-getting-started.md#segreti-di-postgresql)
   ed esegua invece `docker compose up -d valkey migrate`. Verifichi con `docker compose ps -a`
   che `bootstrap` e `migrate` siano terminati con codice 0. Lasci fermi app, worker e Beat.
   Per il ripristino usi il ruolo di esecuzione con l’archivio accessibile all’UID 10001.
   Per le immagini separate usi `backend` al posto di `app`. Al passo 6 ometta `--dry-run`.

   ```bash
   docker compose run --rm --no-deps -v "$PWD/recovery:/recovery:ro" app \
       python manage.py openzev_restore --mode instance --from /recovery/backup.zip.enc --dry-run
   ```
   Non crei utenti o comunità. Se ha già creato un superutente per la configurazione, gli account
   del backup lo sostituiranno.
4. **Copi l’archivio sul server** oppure lo legga direttamente dallo spazio di archiviazione
   compatibile con S3 (passo 6).

   Se usa il chart Helm, copi l’archivio nel pod del backend, l’unico con le chiavi di
   autenticazione. Fino al termine del ripristino mantenga in esecuzione un solo pod del backend.
   Se lo riavvia, la copia viene eliminata. Per la release e lo spazio dei nomi `openzev` usi
   questo comando.

   ```bash
   kubectl -n openzev exec -i deploy/openzev-backend -- \
       sh -c 'cat > /tmp/backup.zip.enc' < openzev-backup-….zip.enc
   ```
5. **Simuli prima il ripristino.** La simulazione esegue tutti i passaggi senza scrivere dati.

   ```bash
   python manage.py openzev_restore --mode instance \
       --from /var/backups/openzev/openzev-backup-….zip.enc --dry-run
   ```

   Il comando verifica l’archivio e la compatibilità con l’installazione, legge ogni record ed
   elenca i dati che verrebbero ripristinati. Se rileva un problema, si ferma e ne indica la
   causa. Su Kubernetes esegua il comando nel pod del backend.

   ```bash
   kubectl -n openzev exec -it deploy/openzev-backend -- python manage.py openzev_restore \
       --mode instance --from /tmp/backup.zip.enc --dry-run
   ```

   Un avviso indica quanti segreti delle app di autenticazione sono illeggibili. Questo non
   impedisce il ripristino. Per renderli leggibili aggiunga le chiavi originali a
   `MFA_ENCRYPTION_KEYS` e riavvii il backend, prima o dopo il ripristino. Se le chiavi sono
   andate perse, gli utenti interessati devono usare un codice di recupero o chiedere a un
   amministratore di reimpostare l’autenticazione a due fattori.
6. **Esegua il ripristino.** Arresti prima i processi web e worker, poi esegua lo stesso comando
   senza `--dry-run`.

   ```bash
   python manage.py openzev_restore --mode instance \
       --from /var/backups/openzev/openzev-backup-….zip.enc
   ```

   Su Kubernetes lasci in esecuzione il pod del backend per eseguire il comando. Blocchi il
   traffico esterno e riduca a zero le repliche di `openzev-beat`. Al termine delle attività
   in corso riduca a zero anche le repliche di `openzev-worker`.

   Per il ripristino da uno spazio di archiviazione compatibile con S3 indichi l’indirizzo
   dell’oggetto. Le credenziali provengono da `BACKUP_S3_ACCESS_KEY_ID` e
   `BACKUP_S3_SECRET_ACCESS_KEY` oppure dal ruolo del server.

   ```bash
   python manage.py openzev_restore --mode instance \
       --from s3://my-bucket/openzev/openzev-backup-….zip.enc \
       --region eu-central-1 [--endpoint-url https://s3.example.com]
   ```
7. Se l’archivio richiede chiavi precedenti,
   [esegua la rotazione sull’intera istanza](#rotazione-e-ripristino)
   prima di rimuoverle. Verifichi le revoche successive.
8. **Imposti nuovi valori per `SECRET_KEY` e `JWT_SIGNING_KEY`.** Conservi
   tutte le chiavi di cifratura. Ricrei i container o i pod dell’applicazione
   e ripristini il numero di repliche. Acceda con un account ripristinato.
   Prima di riaprire il traffico, controlli quali chiavi API sono state
   revocate dopo il backup e [le revochi di nuovo](16-api-keys.md#revoca-di-una-chiave).

Il ripristino avviene in un’unica operazione. In caso di errore i dati restano invariati e i PDF
delle fatture già scritti durante il ripristino vengono rimossi. Al termine, il comando indica
quanti record di ogni tipo ha ripristinato e annota il ripristino dell’istanza nel registro di audit.

### Che cosa aspettarsi

- **L’istanza torna allo stato in cui si trovava al momento del backup**, compresa l’intera
  cronologia del registro di audit. Il backup non contiene i dati creati in seguito.
- **I PDF delle fatture conservano i nomi originali.** Il comando indica quanti PDF mancavano già
  al momento del backup e non sono quindi recuperabili. Per ricrearli rigeneri i relativi PDF.
- **Può creare nuovi record come di consueto.** Il ripristino aggiorna i contatori della banca
  dati affinché un nuovo utente o una nuova tariffa non ricevano un identificatore già utilizzato.
- **Il ripristino dell’intera istanza svuota la casella SDAT ed elimina i canali di ricezione.**
  Verifichi le consegne con il gestore dell’istanza prima di riconfigurare i canali.
- **I [token per i prezzi dell’elettricità](23-price-feed.md) sono esclusi.** Dopo il ripristino
  emetta nuovi token.
- **Le destinazioni e le pianificazioni non vengono ripristinate.** Le destinazioni fanno parte
  della configurazione dell’istanza e possono contenere credenziali del vecchio ambiente.
  Le aggiunga nuovamente in **Backup**.

### Sostituzione di un’installazione con dati esistenti

Per impostazione predefinita il comando rifiuta di ripristinare un’installazione che contiene già
comunità o account. **Il ripristino dell’intera istanza sostituisce tutti i dati.** Verifichi di
essere sul server giusto. Se intende procedere, aggiunga `--force`. Esegua prima una simulazione
con `--dry-run --force` per sapere quanti record esistenti verranno eliminati.

Se pensa di aver ancora bisogno dei dati attuali, ne faccia prima un backup.

### Quando il comando rifiuta il ripristino

| Messaggio | Significato | Come procedere |
|---|---|---|
| *not a backup* | Archivio di trasferimento di una comunità | Lo importi da **Piattaforma → Panoramica → RCP**. |
| *single community* | Backup di una sola comunità | Per l’intera istanza occorre un backup completo. Per la singola comunità usi **Backup → Ripristinare una comunità**. |
| *newer version of openZEV* | Backup creato con una versione più recente | Aggiorni openZEV ed esegua il ripristino. |
| *has not applied migrations* | Schema della banca dati precedente a quello del backup | Esegua `python manage.py migrate` o il servizio Compose `migrate`. |
| *lacks migrations required by stored credential protection* | Manca una migrazione necessaria | Ripristini l’archivio con la versione originale in isolamento, aggiorni e crei un nuovo backup. |
| *Cannot read stored provider or link credentials* | Una credenziale è danneggiata o manca una chiave | Verifichi le `CREDENTIAL_ENCRYPTION_KEYS` originali e [provi il ripristino](#protezione-di-oauth-e-dei-link-riutilizzabili). |
| *predates migrations required by SDAT reception* | Il ritorno allo schema del backup eliminerebbe la casella SDAT e i canali di ricezione | Ripristini il backup in un’installazione separata con la versione di openZEV che ha creato il backup, poi aggiorni quell’installazione. |
| *predates the MFA recovery code upgrade* o *remove MFA recovery code storage* | Gli schemi dei codici di recupero sono incompatibili | [Ripristini i dati con la versione originale](#aggiornamento-e-ritorno-alla-versione-precedente), poi aggiorni l’installazione durante la manutenzione. |
| *predates migrations required by browser sessions* | Il ritorno allo schema precedente eliminerebbe le tabelle delle sessioni | Ripristini il backup in un’installazione separata con la versione originale, poi la aggiorni. |
| *schema is newer than the backup* | Schema della banca dati più recente di quello del backup | Ripristini il backup su volumi isolati con la release originale e aggiorni in seguito. Non annulli le migrazioni sul posto. |
| *already has data* | L’installazione contiene già dati | Usi un’installazione vuota o aggiunga `--force` se intende sostituire i dati esistenti. |
| *encrypted under a key this instance does not have* | In `BACKUP_ENCRYPTION_KEYS` manca la chiave necessaria | Aggiunga la chiave identificata dall’impronta indicata nel messaggio. |
| *failed verification* | File danneggiato o incompleto | Consulti l’elenco dei problemi e usi un’altra copia. |

### Prova di ripristino

Provi a ripristinare un backup recente su un’installazione temporanea. Annoti quanto tempo occorre,
quali chiavi servono e dove reperirle se il server originale non è disponibile.

## Ripristino di una singola comunità

Può ripristinare una singola comunità dopo un’importazione, una modifica o un’eliminazione in
blocco eseguita per errore. Il ripristino conserva il registro di audit e lascia invariati i dati
delle altre comunità. Se la comunità ha un emittente o un rappresentante, consulti prima
[Gestione degli account](#gestione-degli-account).

Per i backup precedenti a `invoices.0040`, usi un’installazione separata della versione
originale. Riportare la banca dati condivisa alla versione precedente può disattivare
i link stampati di altre comunità. Nell’anteprima risolva le corrispondenze degli
account mancanti o ambigue e aggiunga le fonti di prezzi mancanti con gli ID originali.
Ripristini la comunità, aggiorni l’installazione e crei un nuovo backup della comunità.
Verifichi le corrispondenze anche sul sistema di destinazione affinché i partecipanti
mantengano l’accesso a **I miei documenti**.

Il ripristino svuota la casella SDAT della comunità e ne revoca i mandati. Le caselle e i
mandati delle altre comunità restano invariati. Chieda al gestore dell’istanza di rinnovare i
mandati e di richiedere nuovamente le consegne che mancano tra le letture ripristinate.

Può avviare il ripristino da **Piattaforma → Impostazioni → Backup → Ripristinare una comunità**
o dalla riga di comando (si veda più avanti). Occorre un backup completato che contenga la
comunità interessata. Il backup dell’istanza comprende tutte le comunità, quello di un RCP
solo la comunità scelta.

### Procedura passo per passo

1. Selezioni il **backup** e la **comunità** al suo interno e prema **Anteprima del ripristino**.
   L’anteprima non modifica nulla. Confronta i dati del backup con quelli attuali e indica il
   numero di record per ciascun tipo di dati. Il registro di audit viene solo integrato, mai
   sostituito.
2. **Esamini i problemi segnalati.** Ci sono due categorie.
   - *Richiede conferma* — il ripristino eliminerebbe una **fattura inviata o pagata** o ne
     cambierebbe lo stato, oppure eliminerebbe un **contratto emesso** o un **documento
     consegnato**. Confermi solo se accetta queste perdite.
   - *Impedisce il ripristino* — ad esempio un **ID di contatore** del backup ora appartiene a
     un’altra comunità, una fonte di prezzi citata nel backup non esiste più oppure per la
     comunità è in corso **un’esportazione o un altro ripristino**. Risolva prima il problema e
     poi riapra l’anteprima.
3. **Scelga la destinazione della copia di sicurezza.** Prima di apportare modifiche, openZEV
   salva lo stato attuale della comunità. Se il backup non riesce, il ripristino non ha luogo.
   Se le impostazioni di cifratura impediscono il backup, il pulsante di ripristino resta
   disattivato finché la configurazione del server non viene corretta. Per l’anteprima e per
   ricreare una comunità eliminata non occorre una copia di sicurezza. Con questa copia può
   recuperare i dati della comunità, ma le modifiche alla sicurezza degli account descritte
   di seguito restano in vigore.
4. **Digiti il nome della comunità** e prema **Ripristina ora**. L’intero ripristino avviene
   in un’unica operazione. In caso di errore la comunità rimane invariata.
5. Se l’archivio richiede chiavi precedenti,
   [esegua la rotazione sull’intera istanza](#rotazione-e-ripristino)
   prima di rimuoverle. Verifichi le revoche successive.

### Gestione degli account

openZEV cerca un account esistente per ogni persona, prima tramite l’indirizzo e-mail e poi, se
non trova corrispondenze, tramite il nome utente. Verifichi nell’anteprima tutte le corrispondenze
mancanti o ambigue. I collegamenti facoltativi restano vuoti. Se manca un account obbligatorio,
ad esempio quello di chi ha creato un token di analisi, il ripristino può fallire anche se
l’anteprima ha avuto esito positivo. Il ripristino di una comunità non crea né elimina account.

Le autorizzazioni esistenti e le offerte in sospeso dei team rimangono valide. Se nell’anteprima
figura un’organizzazione collegata a un team, la scolleghi in **Configurazione → Impostazioni →
Persone e accesso** prima del ripristino. Se necessario nomini prima un altro gestore. Dopo il
ripristino verifichi i ruoli e ricolleghi le organizzazioni. Il ripristino dell’intera istanza
comprende team, membri, offerte e collegamenti alle organizzazioni.

Una comunità ricreata non ha inizialmente autorizzazioni esplicite. Un ruolo di **emittente** o
**rappresentante** ripristinato può conferire diritti di gestione all’account collegato. Verifichi
il risultato in **Configurazione → Impostazioni → Persone e accesso**.

Un account che ottiene diritti di gestione deve disporre di un metodo di accesso indipendente o di
un invito in sospeso. Se l’anteprima segnala che manca un metodo di accesso, risolva prima il
problema. Quando un account richiede per la prima volta un accesso indipendente per la gestione,
openZEV conserva i metodi di accesso indipendenti ed elimina le credenziali configurate tramite
link per partecipanti, comprese le password e i dispositivi per l’autenticazione a due fattori.
Chiude inoltre le sessioni e revoca le chiavi API, i [token del flusso prezzi](23-price-feed.md) e
i link di accesso per partecipanti in tutte le comunità dell’account.

### Altre informazioni utili

- **Controlli i link e i token ripristinati.** Il ripristino di una comunità revoca i token di analisi
  emessi dopo un accesso con due fattori, evitando di riattivarli dopo una reimpostazione dei fattori.
  Li sostituisca nei pannelli collegati. Verifichi anche le altre credenziali, i link di invito e i link
  alle fatture, in particolare dopo il ripristino dell’istanza. Revochi quelli tornati attivi.
- **Una comunità eliminata viene ricreata** con tutti i dati presenti nel backup. Gli eventi
  precedenti rimangono invariati nel registro di audit.
- **I PDF delle fatture vengono ripristinati con i nomi originali.** I file delle fatture che non
  esistono più restano nello spazio di archiviazione.
- **Non esegua il ripristino durante la generazione in blocco delle fatture** della comunità. Spetta
  a lei verificare che non sia in corso, perché il sistema non la rileva. Un’esportazione annuale in
  corso viene invece rilevata e blocca il ripristino.
- Il ripristino figura nella sezione **Ripristini** della stessa pagina e nel registro di audit
  (`restore.created`, `restore.started`, `zev.restored` o `restore.failed`). Un’anteprima viene
  registrata come `restore.previewed`.

### Da riga di comando

```bash
# Simulazione (codice di uscita diverso da zero in caso di rifiuto del ripristino)
python manage.py openzev_restore --mode zev --from /var/backups/openzev/openzev-backup-….zip.enc \
    --zev "Sonnenhof" --dry-run

# Ripristino con copia di sicurezza in una cartella a scelta
python manage.py openzev_restore --mode zev --from /var/backups/openzev/openzev-backup-….zip.enc \
    --zev "Sonnenhof" --path /var/backups/openzev/safety
```

Con `--zev` indichi il nome o l’ID della comunità. Per una comunità **eliminata** occorre l’ID. Il
comando `openzev_backup_verify` elenca gli ID presenti nel backup. Per una destinazione salvata
usi `--destination NAME` al posto di `--path`. Con `--force` può procedere nonostante i problemi
che *richiedono conferma*. Come per il [ripristino di un’istanza](#ripristino-di-unistanza),
`--from` accetta anche un indirizzo `s3://`.

### Quando il ripristino viene rifiutato

| Testo del messaggio | Significato | Come procedere |
|---|---|---|
| *does not contain that community* | Il backup riguarda altre comunità. | Scelga un altro backup. |
| *predates invoice link cleanup* | Ripetendo la pulizia si possono disattivare i link stampati di altre comunità. | [Aggiorni il backup separatamente](#ripristino-di-una-singola-comunità) e verifichi le corrispondenze degli account prima di creare un nuovo backup. |
| *would delete or roll back N issued record(s)* | Fatture inviate o pagate, contratti emessi o documenti consegnati andrebbero persi o tornerebbero allo stato precedente. | Verifichi l’elenco nell’anteprima e proceda solo se accetta le conseguenze. |
| *cannot be overridden* | Vi è un impedimento al ripristino (passo 2). | Risolva il problema e apra di nuovo l’anteprima. |
| *safety backup failed* | Non è stato possibile scrivere la copia di sicurezza. | Corregga la destinazione e usi **Verifica** in **Destinazioni**. Non è stato ripristinato nulla. |
| *Backups require encryption* / *BACKUP_ENCRYPTION_KEYS entry is shorter* | Le impostazioni attuali delle chiavi impediscono di creare la copia di sicurezza. | Imposti un valore valido per `BACKUP_ENCRYPTION_KEYS` e riavvii il backend e i worker. Non è stato ripristinato nulla. |
| *newer version* / *migrations* | Il backup proviene da una versione diversa. | Segua le indicazioni per il [ripristino di un’istanza](#quando-il-comando-rifiuta-il-ripristino). |

## Limiti di un backup

- **Per i dati sostituiti dal ripristino, le modifiche successive al backup vanno perse.** Backup
  più frequenti riducono questa perdita. Per ripristinare la banca dati a un istante preciso,
  configuri anche il recupero point-in-time con archiviazione WAL, ad esempio tramite pgBackRest o
  wal-g.
- **La verifica non garantisce il successo del ripristino.** L’esito *Integro* conferma solo
  l’integrità dell’archivio. Prima di farvi affidamento, [provi a
  ripristinarlo](#prova-di-ripristino).
- **La pianificazione non viene ripristinata.** Dopo il ripristino di un’intera istanza aggiunga
  di nuovo le destinazioni e riattivi la pianificazione e le regole di conservazione.

## Riferimento delle impostazioni

| Impostazione | Oggetto |
|---|---|
| `BACKUP_ENCRYPTION_KEYS` | Chiavi separate da virgole, ciascuna di almeno 32 caratteri. La prima serve per cifrare, tutte possono servire per decifrare. In produzione, senza chiavi openZEV rifiuta la creazione di nuovi backup, salvo autorizzazione esplicita dei backup in chiaro. |
| `CREDENTIAL_ENCRYPTION_KEYS` | Chiavi per OAuth e link riutilizzabili, la più recente per prima. Conservi le chiavi precedenti per gli archivi. |
| `BACKUP_REQUIRE_ENCRYPTION` | Impedisce di creare nuovi backup senza una chiave utilizzabile. Il valore predefinito è `True` in produzione (`DEBUG=False`) e `False` in sviluppo. In entrambi i casi un valore esplicito ha la precedenza. |
| `BACKUP_S3_ACCESS_KEY_ID`, `BACKUP_S3_SECRET_ACCESS_KEY` | Credenziali S3 definite nell’ambiente. Hanno la precedenza su quelle salvate nella destinazione. |
| `BACKUP_WORK_DIR` | Cartella di preparazione degli archivi. Occorre spazio per un archivio completo. |
| `BACKUP_RUNNER_TIMEOUT_S` | Tempo disponibile per un backup, di norma 10800 secondi (3 ore). Se un’attività resta nello stato `running` ben oltre questo limite, la procedura di pulizia la contrassegna come non riuscita. |
| `BACKUP_SAFETY_RETENTION_DAYS` | Giorni di conservazione delle copie di sicurezza create prima di ripristinare una comunità. Il valore predefinito è 30. Con `0` le copie restano disponibili fino all’eliminazione manuale. |
