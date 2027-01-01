# Risoluzione dei problemi

## Problemi generali

### L’applicazione non si avvia

**Problema:** I servizi di openZEV non si avviano o si interrompono all’avvio.

**Diagnosi:**
```bash
docker compose logs
```

**Cause comuni:**

| Sintomo | Causa | Correzione |
| --- | --- | --- |
| Porta già in uso | Un’altra applicazione usa la porta 8080 (nello stack di sviluppo 5173, 8001, 5432, 6379) | Con `lsof -i :8080` individui il processo e lo arresti oppure modifichi la mappatura della porta nel file Compose. |
| Nei log della migrazione o dell’app compare `accounts.E0xx`, `SECRET_KEY` o `JWT_SIGNING_KEY` | Un’impostazione di produzione manca o non è valida | Verifichi la [configurazione](01-getting-started.md#2-configurare-env) e le [chiavi di firma](01-getting-started.md#rotazione-delle-chiavi-di-firma). Sostituisca le chiavi di firma riutilizzate e conservi le chiavi di cifratura. |
| Errore di connessione alla banca dati | PostgreSQL non è in esecuzione | Controlli il servizio `db` con `docker compose ps`. |
| «Autorizzazione negata» | Permessi dei file | Individui nei log il file o il volume interessato e ne controlli il proprietario e i diritti di accesso. Dopo la correzione, se necessario, riavvii i servizi con `docker compose down && docker compose up -d` |

### Il frontend non è raggiungibile

**Problema:** La pagina http://localhost:8080 non si carica.

**Controlli:**
1. Il container dell’applicazione è in esecuzione e `healthy`? `docker compose ps` — consulti
   [Riavvii e stato dei servizi](01-getting-started.md#riavvii-e-stato-dei-servizi)
2. Provi a riavviare: `docker compose restart app`
3. Controlli i registri: `docker compose logs app`
4. Verifichi con `lsof -i :8080` se un altro processo usa la porta 8080.

### L’API non è raggiungibile

**Problema.** Le richieste all’API restituiscono un errore o non si riesce a stabilire la
connessione.

**Diagnosi.** Interroghi un endpoint che legge la banca dati senza richiedere l’accesso.

```bash
curl -i https://your-openzev.example.com/api/v1/auth/privacy-notice/
```

Se il backend e la banca dati funzionano, l’endpoint restituisce `200` e una voce per lingua, ad
esempio `{"en":"","de":"","fr":"","it":""}`. In produzione usi l’indirizzo pubblico. Con
`localhost` riceve `400`, a meno che `localhost` non figuri in `ALLOWED_HOSTS`. Lo stack demo
risponde a `http://localhost:8080`, quello di sviluppo (`docker-compose.dev.yml`) a
`http://localhost:8001`.

Se riceve una risposta diversa, proceda come segue.

1. Verifichi con `docker compose ps` che il backend sia in esecuzione.
2. Controlli i log con `docker compose logs app` (usi `backend` per la versione a due container
   creata dai sorgenti).
3. Verifichi la connessione alla banca dati con `docker compose logs db`.
4. Se il problema persiste, controlli la connessione di Celery a Valkey.

## Autenticazione e accesso

### Accesso non riuscito

| Sintomo | Causa probabile | Soluzione |
| --- | --- | --- |
| «Accesso non riuscito» | Credenziali errate o breve pausa dopo vari tentativi | Controlli l’indirizzo e-mail e la password. Dopo diversi tentativi attenda 30 secondi anche se la password è corretta. Verifichi gli [account demo](01-getting-started.md#account-demo). Su una nuova istanza di produzione [crei il primo account amministratore](01-getting-started.md#creazione-del-primo-account-amministratore) |
| Il partecipante non ha mai impostato una password | Il link di invito è scaduto o non è stato usato | Se l’account è riservato ai partecipanti, un gestore può inviare un nuovo link dal menu **⋯** sulla riga del partecipante. Se sono stati aggiunti diritti di gestione o consultazione, usi l’invito per tale accesso |
| «Link alla fattura non disponibile» o «Questo link non è più valido» | Il link potrebbe essere incompleto oppure l’accesso potrebbe essere terminato. I link di invito scadono inoltre dopo 30 giorni | Scansioni di nuovo il codice QR di accesso sulla fattura o riapra l’e-mail di invito originale. Se il link continua a non funzionare, contatti chi ha emesso la fattura o un gestore. Non condivida il link completo |
| Il partecipante ha dimenticato la password | La password corrente è sconosciuta | Se l’account è riservato ai partecipanti, acceda con il link di invito o con il link monouso richiesto dalla pagina della fattura e ricevuto per e-mail e completi l’eventuale verifica a due fattori. Entro 15 minuti dal completamento dell’accesso, salvi la nuova password in **Account → Sicurezza → Reimposta password**. Consulti [recupero password](03-participant-management.md#password-dimenticata-da-un-partecipante) |
| Reimpostazione della password scaduta | Sono trascorsi più di 15 minuti dall’accesso tramite link | Acceda di nuovo con un link per partecipanti e riprovi. Chi ha un accesso indipendente deve usare il metodo di accesso abituale |
| Password salvata, ma i dati dell’account non si aggiornano | Il salvataggio della password è riuscito ma l’aggiornamento della pagina non è andato a buon fine | Ricarichi la pagina. Se le viene chiesto di accedere, usi la nuova password |
| «Accesso negato» | Il suo account non ha accesso alla comunità oppure ha solo diritti di consultazione | Chieda a un gestore del RCP o a un amministratore di concederle l’accesso in **Configurazione → Impostazioni → Persone e accesso** |
| Impossibile verificare i codici dell’app di autenticazione | Il server non riesce a leggere la configurazione, di solito dopo un ripristino o un cambio di chiave | Usi un codice di recupero o una passkey oppure si rivolga a un amministratore. Si veda [Accesso bloccato?](11-roles-and-permissions.md#accesso-bloccato). |
| Tutte le sessioni si sono chiuse senza che lei abbia effettuato la disconnessione | La password o l’indirizzo e-mail sono cambiati, l’autenticazione a due fattori è stata reimpostata oppure qualcuno ha scelto **Disconnetti ovunque** per il suo account | Acceda di nuovo. Se non si aspettava la modifica, cambi la password e contatti l’amministratore |
| Il link per cambiare indirizzo e-mail non funziona | Il link è già stato usato, sono trascorse più di 24 ore oppure la password o l’indirizzo sono cambiati dopo la richiesta. | Richieda nuovamente la modifica in **Account → Profilo**. |
| Dopo aver ricaricato la pagina, la fattura o l’invito non si apre | Il browser ha rimosso la parte privata dell’indirizzo. | Scansioni di nuovo il codice QR o riapra l’invito completo, inclusa la parte dopo `#`. Se ha già usato il link monouso, ne richieda uno nuovo. |
| L’accesso richiede molto tempo | Un tentativo precedente nella stessa scheda è ancora in attesa di risposta. | Verifichi la connessione, chiuda la scheda, riapra il link e controlli con quale account ha effettuato l’accesso. |
| Indirizzo e-mail verificato, ma password non ancora impostata | La configurazione è stata interrotta. | Se ha già effettuato l’accesso, scelga **Apri il mio account**. Altrimenti usi **Password dimenticata?**. |
| Il link per reimpostare la password non funziona | Il link è già stato usato, è trascorsa più di un’ora oppure la password o l’indirizzo sono cambiati dopo la richiesta. | Richieda un nuovo link con **Password dimenticata?** nella pagina di accesso. |
| «La richiesta non è riuscita. Riprovi.» | Un problema di connessione o del server ha interrotto la richiesta. | Controlli la connessione. Se ha già usato un link ricevuto per e-mail, torni alla pagina di accesso o richieda un nuovo link. |
| «Troppe richieste» (HTTP 429) | Troppi tentativi in poco tempo | Attenda il tempo indicato o riprovi più tardi. Se si tratta di un link di accesso o di conferma, lo riapra dall’e-mail dopo l’attesa. Se account diversi su reti diverse raggiungono lo stesso limite, chieda al gestore dell’istanza di [controllare le impostazioni del proxy](#errori-429-condivisi). |
| «L’accesso è temporaneamente indisponibile» | La verifica della password non è disponibile | Riprovi più tardi o usi una passkey registrata |
| Registrazione temporaneamente non disponibile | Il servizio che limita i tentativi di registrazione non è disponibile. | Riprovi a registrarsi più tardi. |

Dopo diversi tentativi non riusciti, openZEV sospende la verifica della
password per un massimo di 30 secondi, anche se cambia rete.
Può comunque usare una passkey registrata o scegliere
**Password dimenticata?**. Reimpostare la password non riduce il tempo di
attesa indicato. Il limite di rete può comportare un’attesa più
lunga.

### Password dimenticata

Nella pagina di accesso scelga **Password dimenticata?**, inserisca l’indirizzo e-mail del suo
account e selezioni **Invia il link**. Il link è monouso e scade dopo un’ora. Può usarlo anche se
ha attivato l’account tramite registrazione o invito e ha interrotto la procedura prima di
impostare una password. Il link funziona anche se la password temporanea è scaduta. Se l’account non ha un
indirizzo e-mail, chieda al gestore del server di [recuperare
l’account](11-roles-and-permissions.md#un-utente-non-riesce-ad-accedere).

Se openZEV rifiuta la password, provi un’altra frase
con lo stesso link prima che scada.

Quando imposta una nuova password, tutte le sessioni vengono chiuse su tutti i dispositivi. Acceda
di nuovo con la nuova password e con il consueto secondo fattore, se previsto.

La conferma è la stessa per ogni indirizzo.
Se dopo qualche minuto non riceve l’e-mail, verifichi l’indirizzo e
controlli la cartella della posta indesiderata. Se ha già richiesto un link negli ultimi 15
minuti, usi quel link o attenda prima di richiederne un altro. Se non ha ancora attivato
l’account, usi l’e-mail di verifica o di invito originale.

- **Account riservato a un partecipante senza password:** chieda al gestore della comunità di
  inviare di nuovo il link di invito (**Partecipanti → ⋯ → Invia link di invito**). Il link permette
  di accedere e scegliere una password. Se sulla fattura figura un codice QR per il partecipante,
  può anche richiedere un link di accesso dalla pagina che si apre con il codice.
- **Accesso esclusivamente tramite un fornitore esterno.** Acceda tramite quel fornitore.

### Errori «Unauthorized» o «403 Forbidden»

**Problema:** Non è possibile aprire una pagina o eseguire un’azione.

**Causa:** Il suo accesso a questa comunità non lo consente (ad esempio, ha solo accesso in lettura).

**Correzione:**
1. Chieda a un gestore del RCP o a un amministratore di verificare i suoi diritti in
   **Configurazione → Impostazioni → Persone e accesso**.
2. Se necessario, richieda le autorizzazioni mancanti.
3. Verifichi di trovarsi nel RCP corretto. Se disponibile, usi il selettore della comunità.

### Altri RCP non visibili

Vede solo le comunità a cui ha accesso o a cui partecipa. Per accedere a un altro RCP chieda
a un suo gestore o a un amministratore di concederle l’accesso.

### Errori 429 condivisi

Chi usa lo stesso router in ufficio condivide spesso un indirizzo IP pubblico e quindi i limiti
ai tentativi di accesso e di registrazione. Per l’accesso con password, chi usa la stessa
rete IPv6 (/64) condivide il limite di rete. Se presente, l’intestazione `Retry-After` indica il
tempo di attesa in secondi. Se account diversi su reti diverse raggiungono insieme il limite, è possibile
che openZEV attribuisca tutte le richieste all’indirizzo di un proxy.

Se amministra la piattaforma, confronti il valore `ip_address` degli eventi `auth.login` recenti
provenienti da reti diverse nell’[API di audit](14-admin-console.md#registro-di-audit).
Se vede l’IP di un proxy, l’indirizzo del client potrebbe mancare o non essere verificabile.
Un indirizzo di connessione non valido appare come `null`.

Per le connessioni dirette mantenga `NUM_PROXIES=0`. Con [Compose in produzione](01-getting-started.md#4-configurare-laccesso-https)
controlli entrambi i proxy attendibili e `TRUSTED_PROXY_CIDRS` dopo ogni modifica alla rete.
Con [Kubernetes](../../../charts/openzev/README.md#reverse-proxies-and-num_proxies)
verifichi l’IP di origine dell’Ingress e il numero di indirizzi inoltrati.

Cerchi `proxy-chain-rejected` nei registri JSON del backend. L’avviso riporta il motivo in
`error.code` e la posizione del proxy a partire dal backend in `openzev.proxy_hop`, al massimo
una volta al minuto per istanza del middleware. In caso di reindirizzamenti ciclici senza
avvisi verifichi che il proxy TLS invii `X-Forwarded-Proto: https`. Un valore esplicito `http`
causa un reindirizzamento senza avviso. Mantenga attivi i limiti e non registri le intestazioni
originali.

## Importazione dei dati e misure

### Punto di misura non trovato durante l’importazione

L’importazione non riesce perché un ID punto di misura nel file non esiste. Consulti [Importazione
dei dati di misura → Gestione degli errori di
importazione](05-metering-import.md#gestione-degli-errori-di-importazione).

### Letture importate ma non fatturate

L’importazione non verifica i periodi di assegnazione. Una lettura relativa a un giorno in cui il
contatore non è assegnato viene salvata ma non fatturata. In **Misure → Qualità dei dati** trova
un avviso sulle letture senza assegnazione. Corregga le date seguendo le istruzioni in [Punti di
misura → Validità dell’assegnazione](04-metering-points.md#periodi-di-validità-delle-assegnazioni)
e rigeneri le bozze delle fatture interessate.

### Caricamento di un archivio non riuscito

Se il file è troppo grande, carichi un archivio più piccolo. Se la richiesta non riesce, controlli
la connessione e riprovi ad aprire l’anteprima. Se ha già avviato l’importazione, controlli
l’elenco dei RCP prima di inviare nuovamente l’archivio.

### Importazione bloccata o tempo scaduto

**Problema:** Il caricamento di file di grandi dimensioni rimane bloccato.

**Cause:**
- File troppo grande (il limite è di 50 MB per file)
- Timeout della rete
- Elaborazione backend lenta

**Correzione:**
1. Suddivida i file di grandi dimensioni per mese
2. Verifichi che la connessione a Internet sia stabile.
3. Controlli i log con `docker compose logs app`.
4. Se necessario, riavvii il servizio con `docker compose restart app`. Se usa il frontend e il
   backend separati, sostituisca `app` con `backend` in entrambi i comandi.

### La qualità dei dati indica soprattutto letture mancanti

Se per molti contatori mancano letture, prima di ripetere l’importazione individui le lacune
seguendo le istruzioni in [Analisi dei dati di misura](06-metering-analysis.md).

## Fatturazione

### Impossibile generare le fatture

**Problema.** Il comando per generare la fattura non compare o restituisce un errore.

1. Verifichi in **Misure → Grafici** che i dati di misura siano stati importati.
2. In **Tariffe** controlli la configurazione dei prezzi.
3. In **Partecipanti** verifichi che vi siano partecipanti attivi.
4. Controlli **Misure → Qualità dei dati**.
5. Verifichi se la riga segnala una fattura che copre il periodo o si sovrappone ad esso. Le
   fatture emesse con la frequenza di fatturazione precedente possono bloccare la generazione.
   Segua il link alla fattura che la blocca.

### Totali delle fatture inattesi

1. Consulti il [modello di ripartizione dell’energia](08-billing-allocation-explained.md) per
   capire il calcolo.
2. Controlli i prezzi in **Tariffe**.
3. In **Qualità dei dati** verifichi se ci sono lacune.
4. Ricalcoli a mano una posizione di esempio.
   - Moltiplichi l’energia (kWh) per il prezzo (CHF/kWh) per ottenere il totale della posizione
     (CHF).
   - Confronti il risultato con quello in fattura.

Se la differenza persiste, comunichi all’assistenza o a chi sviluppa il software il **numero della
fattura e il periodo di fatturazione**. Fornisca le letture originali e la configurazione
tariffaria del periodo.

### Impossibile inviare la fattura o errore di invio

Controlli il destinatario e l’errore nella [cronologia delle
e-mail](09-invoice-management.md#cronologia-delle-e-mail). Segua le [istruzioni per gli invii non
riusciti](10-email-configuration.md#invio-non-riuscito-o-e-mail-non-ricevuta) per riprovare, usare
un indirizzo corretto o consegnare il PDF manualmente.

### La fattura è visibile ma il partecipante non ha ricevuto l’e-mail

**Problema.** La fattura risulta **Inviata**, ma il partecipante non ha ricevuto l’e-mail.

1. Chieda al partecipante di controllare la cartella della posta indesiderata.
2. Verifichi che l’indirizzo e-mail sia corretto in **Partecipanti**.
3. Controlli lo stato dell’invio in **Fatturazione → E-mail**.
4. Se compare **Fallito**, verifichi l’indirizzo. Se è corretto, apra **Mostra cronologia** e scelga
   **Rispedisci**. Se è errato, lo corregga e avvii un nuovo invio all’indirizzo aggiornato.

## Prestazioni

### L’applicazione è lenta

**Problema.** Le pagine si caricano lentamente o le operazioni superano il tempo limite.

1. Controlli lo spazio occupato dalla banca dati con `docker compose exec db du -sh
   /var/lib/postgresql/data`.
2. Verifichi l’uso della memoria con `docker stats`.
3. Riavvii i servizi con `docker compose restart`.

### Visualizzazione lenta dei grafici

Se la visualizzazione del grafico richiede molto tempo, provi le soluzioni seguenti.

1. Riduca il periodo, ad esempio da un anno a 7 giorni.
2. Scelga una risoluzione meno dettagliata, ad esempio giornaliera invece di oraria.
3. Selezioni un singolo punto di misura al posto del totale del RCP.

## Banca dati

### La banca dati non si avvia

```bash
docker compose ps -a
docker compose logs db bootstrap migrate
```

Verifichi il progetto, i volumi, i [segreti](01-getting-started.md#segreti-di-postgresql) e i
permessi dei file. PostgreSQL legge la password iniziale solo se il volume è vuoto. In caso di
errore di migrazione mantenga ferme le scritture, corregga la causa e ripeta `docker compose up -d`.
Non elimini i volumi e non conceda diritti di amministrazione all’applicazione.

### Aggiornare PostgreSQL

Se cambia la versione principale di PostgreSQL (ad esempio da 18 a 19) o il percorso di montaggio,
[trasferisca entrambi i volumi](#trasferimento-della-banca-dati-compose-e-dei-file-multimediali-su-nuovi-volumi).
Per un cluster dedicato standard con lo stesso `PGDATA` e la stessa versione principale,
esegua i passi 1 e 2 del trasferimento con la vecchia configurazione. Verifichi il backup in un
ambiente isolato e conservi anche le chiavi. **Si fermi al primo errore. Non esegua `down -v`.**

Nella stessa shell con `old` verificato installi il nuovo file Compose, rimuova `OPENZEV_VERSION`
da `.env` e crei i [segreti](01-getting-started.md#segreti-di-postgresql). Verifichi le immagini
prima di scaricarle. Per i sorgenti usi `build` al posto di `pull`.

```bash
unset OPENZEV_VERSION OPENZEV_DB_SECRETS_DIR
docker compose -p "$old" config --images
docker compose -p "$old" pull
docker compose -p "$old" run --rm --no-deps bootstrap python compose_postgres.py check
```

Avvii solo PostgreSQL. Verifichi il volume `${old}_postgres_data` montato su
`/var/lib/postgresql/data`, le comunità, i ruoli e le autorizzazioni.

```bash
docker compose -p "$old" up -d --wait db
docker inspect -f '{{range .Mounts}}{{.Name}} {{.Destination}}{{println}}{{end}}' "$(docker compose -p "$old" ps -q db)"
docker compose -p "$old" exec -T db psql -X -U openzev -c 'SELECT name FROM zev_zev ORDER BY name'
docker compose -p "$old" exec -T db psql -X -U openzev -c '\l' -c '\du' -c '\dn+' -c '\dp public.*'
```

In caso di ruoli, viste, estensioni o permessi personalizzati si rivolga prima all’amministratore.
Disattivi la traccia della shell. Con l’autenticazione locale standard reimposti la password
dell’amministratore e trasferisca la proprietà delle tabelle e delle sequenze al ruolo di migrazione.

```bash
awk '{print; print}' .db-secrets/openzev |
  docker compose -p "$old" exec -T db psql -X -v ON_ERROR_STOP=1 -U openzev -c '\password openzev'
docker compose -p "$old" run --rm --no-deps bootstrap python compose_postgres.py adopt
```

Se questo aggiornamento cifra anche i segreti OAuth e i link riutilizzabili,
dopo `adopt` torni alle [verifiche delle chiavi](18-backups.md#migrazione-e-verifica-delle-chiavi-con-compose).
Avvii l’applicazione, il worker e lo scheduler solo dopo il successo di entrambe le verifiche.

Solo dopo il successo esegua `docker compose -p "$old" up -d`. Verifichi con
`docker compose -p "$old" ps -a` che entrambi i servizi di configurazione siano terminati con
codice 0. Controlli accesso, comunità, worker, PDF e backup prima di riaprire il traffico.

**In caso di interruzione.** I ruoli e la proprietà delle tabelle cambiano in un’unica
transazione. Controlli `\du` e `\dt+` in `psql`. Se le tabelle appartengono già a
`openzev_migrate`, prosegua dal passo successivo ad `adopt`. Altrimenti corregga
l’errore e ripeta `adopt`. La password dell’amministratore cambia separatamente.

**Ritorno alla versione precedente.** Prima della migrazione può riavviare la vecchia
versione in un ambiente isolato impostando la nuova password dell’amministratore nella
configurazione e negli URL di connessione. Dopo la migrazione ripristini la banca dati,
i file e le chiavi su volumi separati con la versione precedente e una password univoca.
Non riutilizzi la password pubblicata. Ripristinare solo il file Compose lascia invariati
ruoli, password e schema.

### Sostituire le password di PostgreSQL

Pianifichi un’interruzione, verifichi il backup e selezioni il progetto e il file effettivi.

```bash
old=openzev
export COMPOSE_FILE=docker-compose.yml
if [ -f docker-compose.override.yml ]; then
  COMPOSE_FILE="$COMPOSE_FILE:docker-compose.override.yml"
fi
docker compose -p "$old" ps -a
docker volume inspect "${old}_postgres_data" "${old}_backend_media"
```

Blocchi il traffico, attenda la fine delle attività ed esegua `docker compose -p "$old" stop`.
Conservi al sicuro la vecchia cartella dei segreti, se disponibile, e crei tre nuovi file
come descritto nella [guida](01-getting-started.md#segreti-di-postgresql). Mantenga la stessa release.

```bash
unset OPENZEV_DB_SECRETS_DIR
docker compose -p "$old" run --rm --no-deps bootstrap python compose_postgres.py check
docker compose -p "$old" up -d --wait --force-recreate db
docker inspect -f '{{range .Mounts}}{{.Name}} {{.Destination}}{{println}}{{end}}' "$(docker compose -p "$old" ps -q db)"
docker compose -p "$old" exec -T db psql -X -U openzev -c 'SELECT name FROM zev_zev ORDER BY name'
docker compose -p "$old" exec -T db psql -X -U openzev -c '\du'
```

Si fermi in caso di errore o di volumi, comunità o ruoli inattesi. Disattivi la traccia della shell.

```bash
awk '{print; print}' .db-secrets/openzev |
  docker compose -p "$old" exec -T db psql -X -v ON_ERROR_STOP=1 -U openzev -c '\password openzev'
docker compose -p "$old" run --rm --no-deps bootstrap python compose_postgres.py rotate
```

Esegua `docker compose -p "$old" up -d --force-recreate app worker beat` (per le immagini separate
usi `backend worker beat frontend`). Verifichi lo stato e un backup. Se la procedura si interrompe,
la ripeta con gli stessi file.

### Backup della banca dati

Usi la funzione di backup integrata, che comprende la banca dati **e** i PDF delle fatture e
permette di cifrare e verificare gli archivi. Si veda [Backup](18-backups.md). Per recuperare i
dati in un’installazione nuova o esistente consulti [Ripristino di
un’istanza](18-backups.md#ripristino-di-unistanza) o [Ripristino di una singola
comunità](18-backups.md#ripristino-di-una-singola-comunità).

Se la pagina segnala che **i backup sono in ritardo**, verifichi nell’ordine i seguenti punti.

1. Il **worker** Celery è in esecuzione in **Panoramica → Stato del sistema**?
2. Il servizio di pianificazione (**Celery beat**) è attivo?
3. L’ultimo tentativo è fallito? In caso affermativo, la riga corrispondente indica il motivo.
4. La destinazione è raggiungibile? Usi **Verifica**.

Se un backup o un ripristino segnala che *il file di backup non è più disponibile*, il worker e
il processo web non accedono alla stessa cartella locale. Usi un volume condiviso o una
destinazione S3. Si veda [Pianificazione e conservazione dei
backup](18-backups.md#pianificazione-e-conservazione-dei-backup).

### Trasferimento della banca dati Compose e dei file multimediali su nuovi volumi

Usi questa procedura per spostare un’installazione tra due progetti Compose sullo stesso host
Docker. Il solo dump SQL non comprende i PDF delle fatture. Per un backup creato in openZEV segua
invece le istruzioni per il [ripristino di un’istanza](18-backups.md#ripristino-di-unistanza).

I comandi presuppongono la banca dati, l’utente e i volumi con nome della configurazione
predefinita. Li esegua tutti nella stessa shell. **Si fermi al primo errore.** Tenga a
disposizione il file Compose, l’ambiente, la versione di PostgreSQL e il percorso di montaggio
originali. Trasferisca nella nuova configurazione i segreti e le chiavi di cifratura
dell’applicazione originale.

#### 1. Verificare l’origine e interrompere le scritture

Nella cartella del progetto originale selezioni il file usato per avviarlo. Sostituisca i nomi di
progetto di esempio con i suoi. Controlli dapprima `docker compose ls -a` e `docker volume ls`. I
volumi di origine devono esistere. Il nome del nuovo progetto ed entrambi i volumi di destinazione
devono essere ancora inutilizzati.

Per entrambi i progetti imposti `COMPOSE_FILE` sui file effettivamente in uso. Con l’override
di rete usi `docker-compose.yml:docker-compose.override.yml` nella shell qui sotto. La rete
precedente resta attiva dopo l’arresto dei container. Scelga una sottorete libera per il
nuovo progetto e adegui gli [indirizzi dei proxy](01-getting-started.md#riservare-gli-indirizzi-dei-proxy).

```bash
old=openzev
new=openzev-migrated
export COMPOSE_FILE=docker-compose.yml
if [ -f docker-compose.override.yml ]; then
  COMPOSE_FILE="$COMPOSE_FILE:docker-compose.override.yml"
fi
docker compose ls -a
docker volume ls
docker volume inspect "${old}_postgres_data" "${old}_backend_media"
docker compose -p "$old" ps -a
```

Blocchi il traffico in entrata e arresti tutti i processi esterni che scrivono dati. Arresti lo
stack e avvii solo la banca dati originale. Attenda che `pg_isready` segnali che la banca dati
accetta connessioni.

```bash
docker compose -p "$old" stop
docker compose -p "$old" start db
docker compose -p "$old" exec -T db pg_isready -h 127.0.0.1 -U openzev -d openzev
```

#### 2. Eseguire il backup di entrambi i volumi

Prima di eseguire il dump verifichi che i nomi delle comunità corrispondano a quelli previsti.
Conservi insieme il dump SQL e l’archivio dei file multimediali in una cartella privata fuori dai
volumi.

```bash
docker compose -p "$old" exec -T db psql -U openzev -c 'SELECT name FROM zev_zev ORDER BY name'
umask 077
backup=$(mktemp -d "$HOME/openzev-move.XXXXXXXX")
docker compose -p "$old" exec -T db pg_dump --no-owner --no-privileges -U openzev openzev > "$backup/database.sql"
docker run --rm -v "${old}_backend_media:/media:ro" postgres:19-alpine \
  tar -C /media -cf - . > "$backup/media.tar"
ls -lh "$backup"
docker compose -p "$old" stop db
```

#### 3. Ripristinare nel nuovo progetto

Passi alla cartella con la nuova configurazione e imposti `COMPOSE_FILE` sul nome del nuovo file.
Crei nuovi [segreti](01-getting-started.md#segreti-di-postgresql), rimuova `OPENZEV_VERSION`
da `.env` e verifichi le immagini prima di scaricarle. Avvii solo la banca dati. Prima di avviare qualsiasi worker, crei il volume dei file multimediali
con le etichette del progetto in modo che Compose possa riutilizzarlo.

```bash
export COMPOSE_FILE=docker-compose.yml
if [ -f docker-compose.override.yml ]; then
  COMPOSE_FILE="$COMPOSE_FILE:docker-compose.override.yml"
fi
unset OPENZEV_VERSION OPENZEV_DB_SECRETS_DIR
docker compose -p "$new" config --images
docker compose -p "$new" pull
docker compose -p "$new" run --rm --no-deps bootstrap python compose_postgres.py check
docker compose -p "$new" up -d --wait db
docker volume create --label "com.docker.compose.project=$new" \
  --label com.docker.compose.volume=backend_media "${new}_backend_media"
docker volume inspect "${new}_postgres_data" "${new}_backend_media"
docker compose -p "$new" exec -T db pg_isready -h 127.0.0.1 -U openzev -d openzev
```

Attenda che la banca dati accetti connessioni. Verifichi che i volumi appartengano al nuovo
progetto, che nella banca dati non vi siano tabelle e che il volume dei file multimediali sia
vuoto.

```bash
docker compose -p "$new" exec -T db psql -U openzev -c '\dt'
docker run --rm -v "${new}_backend_media:/media:ro" postgres:19-alpine ls -A /media
```

Se uno dei due volumi contiene dati, si fermi e scelga un altro nome di progetto. Altrimenti
ripristini entrambi i backup e confronti l’elenco delle comunità con quello originale.

```bash
docker compose -p "$new" exec -T db psql -X -v ON_ERROR_STOP=1 -U openzev openzev < "$backup/database.sql"
docker run --rm -i -v "${new}_backend_media:/media" postgres:19-alpine \
  tar -C /media -xf - < "$backup/media.tar"
docker compose -p "$new" exec -T db psql -U openzev -c 'SELECT name FROM zev_zev ORDER BY name'
```

Solo se le comunità corrispondono, assegni le tabelle ripristinate al ruolo di migrazione.

```bash
docker compose -p "$new" run --rm --no-deps bootstrap python compose_postgres.py adopt
```

Se questo aggiornamento cifra anche i segreti OAuth e i link riutilizzabili,
dopo `adopt` torni alle [verifiche delle chiavi](18-backups.md#migrazione-e-verifica-delle-chiavi-con-compose).
Avvii l’applicazione, il worker e lo scheduler solo dopo il successo di entrambe le verifiche.

Cifri le copie da conservare ed elimini i file temporanei in chiaro dopo la verifica.

#### 4. Verificare l’applicazione ripristinata

Avvii il nuovo stack con `docker compose -p "$new" up -d`. Prima di riaprire il traffico, acceda,
controlli le fatture recenti e apra diversi PDF. Per i successivi comandi Compose continui a usare
il nuovo nome di progetto. Conservi i vecchi volumi finché non ha verificato la migrazione. Se i
controlli non riescono, arresti il nuovo progetto e riavvii quello originale con il file, il nome
di progetto e l’ambiente originali.

## E-mail e attività asincrone

### Le e-mail non partono

Per gli stati **In attesa**, **Fallito** o **Consegna incerta**, consulti [Configurazione
della posta elettronica → Gestione degli errori di
invio](10-email-configuration.md#gestione-degli-errori-di-invio). Spesso il problema è dovuto al
mancato funzionamento del worker Celery. Controlli i log con `docker compose logs worker`.

### Attività in background bloccate

**Problema.** L’importazione o la generazione delle fatture non si conclude.

openZEV rileva automaticamente l’arresto improvviso di un worker durante l’esecuzione di
un’attività, spesso dovuto all’esaurimento della memoria del server. Segnala le attività già
avviate dopo circa mezz’ora e quelle in attesa dopo almeno quattro ore. Non ripete automaticamente
le operazioni interrotte.

| Segnalazione | Intervento |
| --- | --- |
| **PDF non riuscito** per una fattura | Scelga **Genera PDF** per la singola fattura o **Rigenera tutti i PDF** per l’intero periodo. |
| **PDF non riuscito** per una nota di credito | Scelga **Genera PDF** accanto alla nota di credito nella pagina della fattura. |
| Notifica di generazione delle fatture non riuscita | Apra il periodo e generi di nuovo le fatture mancanti. |
| E-mail con esito **Fallito**, *Interrotta prima dell’invio* | In **Fatturazione → E-mail** apra **Mostra cronologia** e scelga **Rispedisci**. |
| E-mail con **Consegna incerta** | [Chieda al destinatario se l’ha ricevuta prima di ripetere l’invio](10-email-configuration.md#esito-della-consegna-sconosciuto). |

Per questo controllo deve essere attivo il servizio di pianificazione (Celery Beat).

**Se la situazione non cambia**
1. Riavvii il servizio worker: `docker compose restart worker`
2. Verifichi Valkey: `docker compose logs valkey`
3. Controlli lo stato del worker e dello scheduler sotto **Piattaforma → Panoramica → Stato del
   sistema**

## Come ottenere assistenza

### Log

La maggior parte dei problemi può essere diagnosticata dai registri:

```bash
# Tutti i servizi
docker compose logs

# Singoli servizi della release
docker compose logs app
docker compose logs worker
docker compose logs db

# Con frontend e backend separati
docker compose logs backend
docker compose logs frontend

# Con marche temporali
docker compose logs -t

# In tempo reale (release)
docker compose logs -f app
```

### Esportazione dei log per l’assistenza

```bash
docker compose logs > openzev_logs.txt
```

Prima di condividere il file, rimuova le credenziali, i dati personali di fatturazione e i link
privati. Chiunque disponga di un [link valido alla fattura di un
partecipante](02-zev-setup.md#accesso-del-partecipante-tramite-fattura) può aprirla senza
effettuare l’accesso. Se un link è stato divulgato, [lo
revochi](09-invoice-management.md#revoca-di-un-link) nella fattura interessata.

### Informazioni di sistema

Quando segnala un problema, includa le informazioni seguenti.

- Versione di Docker (`docker --version`)
- Versione di Docker Compose (`docker compose --version`)
- Sistema operativo (Linux, Mac o Windows)
- Quantità di dati (numero di partecipanti, fatture e punti di misura)
- Frequenza e circostanze in cui si presenta il problema (sempre, occasionalmente o dopo
  un’importazione)

## Passi successivi

- Consulti la guida relativa al problema, ad esempio [Importazione dei dati di
  misura](05-metering-import.md).
- Per i problemi di posta consulti [Configurazione della posta
  elettronica](10-email-configuration.md).
- Nelle [segnalazioni su GitHub](https://github.com/splattner/openzev/issues) cerchi il problema o
  apra una nuova segnalazione.
